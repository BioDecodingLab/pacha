"""Unit tests of the restart of a cancelled upload, as Media's record of the restart gives it.

Each test keeps an invented card's upload task in one computer's file of Synchronisation and
membership, lands Media's record of a restart as the bus hands it to the subscriber, then reads
the card's row (UC-50 V5; C52 of D-1079, D-1091). The tests of a dismissed upload also run the
upload over fakes and the Desktop shell's real list, since the list decides which card waits.
"""

import tempfile
import uuid
from pathlib import Path
from typing import Final

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.shared_kernel.enumerations import TaskState
from pacha.shared_kernel.identifiers import CardId, PersonId, TaskId
from pacha.shared_kernel.records import Record, Verdict, new_record_id
from pacha.shared_kernel.values import ArrivalKey
from pacha.synchronisation.card_changes import CARD_MEDIUM, ChangedCards
from pacha.synchronisation.media_upload import UploadTasks, UploadTaskState
from pacha.synchronisation.subscriber import SynchronisationSubscriber
from pacha.synchronisation.tables import open_own_file
from pacha.synchronisation.transfer_restarts import TransferRestartHandler
from tests.support.bus import arrival, stamp_at
from tests.support.clock import START
from tests.support.desktop_shell import ShellSetup, shell_in
from tests.support.media_upload import (
    FakeMediaFiles,
    InlineApart,
    StoreHashes,
    medium_file,
    restart_of,
    upload_over,
)
from tests.support.synchronisation import FakeCloudStore
from tests.support.weights import LAPTOP, Computer, computer

MEMBER: Final = PersonId(uuid.UUID(int=51))
CARD: Final = CardId(uuid.UUID(int=61))
TASK: Final = TaskId(uuid.UUID(int=71))
SECOND_CARD: Final = CardId(uuid.UUID(int=63))
SECOND_TASK: Final = TaskId(uuid.UUID(int=73))
PHOTOS: Final = 6


def _record(record_type: str, body: dict[str, object]) -> Record:
    return Record.model_validate(
        {
            "identifier": new_record_id(START),
            "type": record_type,
            "version": 1,
            "author": MEMBER,
            "key": LAPTOP,
            "time": START,
            "superseded_record": None,
            "body": body,
        }
    )


def _restart(task: object = str(TASK)) -> Record:
    return restart_of(task, MEMBER)


def _state(here: Computer) -> str:
    row = here.own.connection.execute(
        "SELECT state FROM upload_task WHERE card = ?", (str(CARD),)
    ).fetchone()
    return str(row[0])


def _cancelled_card(here: Computer) -> None:
    UploadTasks(here.own).keep(CARD, TASK, UploadTaskState.CANCELLED)


class _ClosingApart(InlineApart):
    """Runs the upload on the test's thread, and PACHA closes once the store holds some files.

    Attributes:
        closes_at: The count of files in the store at which PACHA closes, or None for never.
    """

    def __init__(self, cloud: FakeCloudStore, closes_at: int | None) -> None:
        super().__init__()
        self._cloud = cloud
        self.closes_at = closes_at

    @property
    def stopping(self) -> bool:
        """Tell whether PACHA closes, which stops the run before its next file."""
        return self.closes_at is not None and len(self._cloud.files) >= self.closes_at


def _photos(media: FakeMediaFiles) -> None:
    for number in range(1, PHOTOS + 1):
        content = f"CAM03_R3 photo {number}".encode()
        media.add(medium_file(CARD, f"CAM03_R3/DCIM/0516{number:04}.JPG", content), content)


def _dismissed(here: Computer, shell: ShellSetup, ended: TaskState) -> TaskId:
    """Dismiss the card's task, which the list then shows cancelled (UC-50 V4.2)."""
    task = UploadTasks(here.own).task_of(CARD)
    assert task is not None
    assert shell.task(task).state is ended
    shell.service.dismiss_task(MEMBER, task)
    assert shell.task(task).state is TaskState.CANCELLED
    return task


def _assert_finished(
    here: Computer, cloud: FakeCloudStore, shell: ShellSetup, task: TaskId
) -> None:
    """Check that the same task sent the waiting photos and ended its reminder (UC-50 V5.2)."""
    listed = shell.task(task)
    progress = listed.progress
    assert (listed.state, listed.has_daily_reminder()) == (TaskState.FINISHED, False)
    assert (progress.units_done, progress.units_total) == (PHOTOS, PHOTOS)
    # The store allowed four writes, so neither photo already up went up a second time.
    assert cloud.writes_allowed == 0
    assert UploadTasks(here.own).task_of(CARD) is None


def test_a_restart_that_arrived_restarts_the_cancelled_card_and_notes_it(tmp_path: Path) -> None:
    restart = _restart()
    with computer(tmp_path) as here:
        _cancelled_card(here)

        here.arrive(restart)

        assert UploadTasks(here.own).restarted() == {CARD}
        assert UploadTasks(here.own).cancelled() == set()
        assert ChangedCards(here.own).noted() == {CARD: restart.identifier}


def test_a_restart_takes_up_its_own_card_and_keeps_a_second_cancelled_card_stopped(
    tmp_path: Path,
) -> None:
    restart = _restart()
    with computer(tmp_path) as here:
        _cancelled_card(here)
        UploadTasks(here.own).keep(SECOND_CARD, SECOND_TASK, UploadTaskState.CANCELLED)

        here.arrive(restart)

        # Each cancelled transfer stays stopped until its own restart (UC-50 V1.2, V5; CE-2).
        assert UploadTasks(here.own).restarted() == {CARD}
        assert UploadTasks(here.own).cancelled() == {SECOND_CARD}
        assert ChangedCards(here.own).noted() == {CARD: restart.identifier}


def test_a_restart_that_waits_for_its_arrival_restarts_nothing(tmp_path: Path) -> None:
    with computer(tmp_path) as here:
        _cancelled_card(here)

        with here.own.connection:
            TransferRestartHandler(here.own).handle(_restart(), None)

        assert UploadTasks(here.own).cancelled() == {CARD}
        assert ChangedCards(here.own).noted() == {}


def test_a_restart_that_failed_its_check_restarts_nothing(tmp_path: Path) -> None:
    with computer(tmp_path) as here:
        _cancelled_card(here)

        here.arrive(_restart(), verdict=Verdict.NOT_COUNTED)

        assert UploadTasks(here.own).cancelled() == {CARD}
        assert ChangedCards(here.own).noted() == {}


def test_a_restart_of_a_task_that_no_card_of_this_computer_has_changes_nothing(
    tmp_path: Path,
) -> None:
    with computer(tmp_path) as here:
        _cancelled_card(here)

        here.arrive(_restart(str(uuid.UUID(int=72))))

        assert UploadTasks(here.own).cancelled() == {CARD}
        assert ChangedCards(here.own).noted() == {}


def test_a_body_without_a_readable_task_restarts_nothing(tmp_path: Path) -> None:
    with computer(tmp_path) as here:
        _cancelled_card(here)

        here.arrive(_restart(None), _restart("not a task"))

        assert UploadTasks(here.own).cancelled() == {CARD}


@pytest.mark.parametrize(
    "kept",
    [UploadTaskState.FAILED, UploadTaskState.RUNNING],
    ids=["dismissed after a failure", "dismissed after an interruption"],
)
def test_a_restart_of_a_dismissed_upload_restarts_the_card_and_notes_it(
    tmp_path: Path, kept: UploadTaskState
) -> None:
    restart = _restart()
    with computer(tmp_path) as here:
        UploadTasks(here.own).keep(CARD, TASK, kept)

        here.arrive(restart)

        assert UploadTasks(here.own).restarted() == {CARD}
        assert ChangedCards(here.own).noted() == {CARD: restart.identifier}


def test_a_restart_before_the_next_run_finishes_an_upload_dismissed_after_a_failure(
    tmp_path: Path,
) -> None:
    media, cloud = FakeMediaFiles(), FakeCloudStore()
    _photos(media)
    cloud.writes_allowed = 2
    with computer(tmp_path) as here, shell_in(tmp_path) as shell:
        upload = upload_over(here.own, media, cloud, StoreHashes(cloud), shell.work)
        upload.upload_waiting(MEMBER)
        task = _dismissed(here, shell, TaskState.FAILED)
        # The exchange hands arrived records to the bus before it starts the upload, so the
        # restart meets the row that the failure left (UC-50 V5.1).
        here.arrive(_restart(str(task)))
        cloud.writes_allowed = 4

        upload.upload_waiting(MEMBER)

        _assert_finished(here, cloud, shell, task)


def test_a_restart_before_the_next_run_finishes_an_upload_dismissed_after_an_interruption(
    tmp_path: Path,
) -> None:
    media, cloud = FakeMediaFiles(), FakeCloudStore()
    _photos(media)
    apart = _ClosingApart(cloud, closes_at=2)
    with computer(tmp_path) as here, shell_in(tmp_path) as shell:
        upload = upload_over(here.own, media, cloud, StoreHashes(cloud), shell.work, apart=apart)
        upload.upload_waiting(MEMBER)
        # PACHA starts again, and the shell shows the task interrupted, since the person's
        # access is not in force (UC-50 V3.1).
        shell.service.recover_background_work(MEMBER)
        task = _dismissed(here, shell, TaskState.INTERRUPTED)
        here.arrive(_restart(str(task)))
        apart.closes_at = None
        cloud.writes_allowed = 4

        upload.upload_waiting(MEMBER)

        _assert_finished(here, cloud, shell, task)


def test_a_replay_keeps_a_card_cancelled_when_the_person_cancelled_it_again_after_the_restart(
    tmp_path: Path,
) -> None:
    other_card = _record(CARD_MEDIUM, {"card": str(uuid.UUID(int=62))})
    with computer(tmp_path) as here:
        _cancelled_card(here)
        here.arrive(_restart())
        # The next run took the card, and the person cancelled its task again.
        _cancelled_card(here)

        # A record that lands before the checkpoint makes the subscriber replay every record,
        # the restart included (pacha.shared_kernel.bus).
        here.history.land(arrival(other_card, 0))
        here.catch_up()

        assert _state(here) == UploadTaskState.CANCELLED.value


def test_a_restarted_subscriber_resumes_after_the_restart_and_hands_it_no_more(
    tmp_path: Path,
) -> None:
    restart = _restart()
    with computer(tmp_path) as here:
        _cancelled_card(here)
        here.arrive(restart)
        UploadTasks(here.own).keep(CARD, TASK, UploadTaskState.RUNNING)

        subscriber = SynchronisationSubscriber(here.own)
        here.catch_up()

        assert subscriber.checkpoint == ArrivalKey(stamp_at(1), restart.identifier)
        assert _state(here) == UploadTaskState.RUNNING.value


@given(st.lists(st.integers(min_value=1, max_value=20), min_size=1, max_size=8))
def test_a_restart_handled_again_restarts_nothing_whatever_the_order(minutes: list[int]) -> None:
    keys = [ArrivalKey(stamp_at(minute), new_record_id(START)) for minute in minutes]
    with tempfile.TemporaryDirectory() as folder, open_own_file(Path(folder)) as own:
        tasks = UploadTasks(own)
        tasks.keep(CARD, TASK, UploadTaskState.CANCELLED)
        for key in keys:
            with own.connection:
                tasks.restart(TASK, key)
            tasks.keep(CARD, TASK, UploadTaskState.CANCELLED)

        again = [tasks.restart(TASK, key) for key in keys]

        assert again == [None] * len(keys)
        assert tasks.cancelled() == {CARD}
