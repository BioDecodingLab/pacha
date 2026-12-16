"""Unit tests of the upload of a card's files once its import finished (D-574, D-584, D-227).

Each test arranges the files that Media's view gives, a fake store with the storage's hashes
and Synchronisation's own file in the test's folder, then runs one upload. Every card, file and
folder is invented.
"""

import threading
import uuid
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

from pacha.local_api.core_thread import ThreadsApart
from pacha.shared_kernel.enumerations import FolderKind, TaskKind, TaskState
from pacha.shared_kernel.files import OwnFile
from pacha.shared_kernel.identifiers import CardId, PersonId, RecordId, TaskId
from pacha.shared_kernel.work import BackgroundWork
from pacha.synchronisation.card_changes import ChangedCards
from pacha.synchronisation.media_upload import (
    UPLOAD_WORK,
    MediaUpload,
    UploadedMedia,
    UploadParts,
    UploadTasks,
)
from pacha.synchronisation.ports import HashKind
from pacha.synchronisation.tables import open_own_file
from tests.support.clock import FakeClock
from tests.support.desktop_shell import shell_in
from tests.support.media_upload import (
    FOLDERS,
    CardRecords,
    DeferredApart,
    FakeMediaFiles,
    InlineApart,
    StoreHashes,
    UploadWork,
    cloud_path,
    medium_file,
    note_cards,
    paths_of,
    upload_over,
)
from tests.support.synchronisation import FakeCloudStore

SHARED = FolderKind.SHARED_FOLDER
COORDINATORS = FolderKind.COORDINATORS_FOLDER
PERSON = PersonId(uuid.UUID(int=7))


@pytest.fixture
def own(tmp_path: Path) -> Iterator[OwnFile]:
    with open_own_file(tmp_path) as opened:
        yield opened


def _card(media: FakeMediaFiles, label: str, count: int) -> list[bytes]:
    card = CardId(uuid.uuid4())
    contents = [f"{label} photo {number}".encode() for number in range(count)]
    for number, content in enumerate(contents, start=1):
        media.add(medium_file(card, f"{label}/DCIM/0515{number:04}.JPG", content), content)
    return contents


def test_a_card_s_files_keep_their_card_folder_and_camera_names_in_the_shared_folder(
    own: OwnFile,
) -> None:
    media, cloud = FakeMediaFiles(), FakeCloudStore()
    contents = _card(media, "CAM03_R1", 3)

    upload_over(own, media, cloud, StoreHashes(cloud), UploadWork()).upload_waiting(PERSON)

    assert cloud.files == {
        f"PACHA · Ridge Trust/compartida/media/CAM03_R1/DCIM/0515{number:04}.JPG": content
        for number, content in enumerate(contents, start=1)
    }
    assert UploadedMedia(own).uploaded() == {medium.medium for medium in media.files}


def test_each_card_is_one_task_counted_in_files(own: OwnFile) -> None:
    media, cloud, work = FakeMediaFiles(), FakeCloudStore(), UploadWork()
    _card(media, "CAM03_R1", 3)
    _card(media, "CAM09_R2", 2)

    upload_over(own, media, cloud, StoreHashes(cloud), work).upload_waiting(PERSON)

    assert [(task.kind, task.total, task.done, task.state) for task in work.tasks] == [
        (TaskKind.UPLOAD, 3, [1, 2, 3], "finished"),
        (TaskKind.UPLOAD, 2, [1, 2], "finished"),
    ]


def test_a_second_upload_writes_nothing_and_lists_no_task(own: OwnFile) -> None:
    media, cloud = FakeMediaFiles(), FakeCloudStore()
    _card(media, "CAM03_R1", 2)
    upload_over(own, media, cloud, StoreHashes(cloud), UploadWork()).upload_waiting(PERSON)
    cloud.writes_allowed = 0
    work = UploadWork()

    upload_over(own, media, cloud, StoreHashes(cloud), work).upload_waiting(PERSON)

    assert not work.tasks


def test_a_file_already_in_the_store_with_its_hash_is_noted_without_a_write(own: OwnFile) -> None:
    media, cloud = FakeMediaFiles(), FakeCloudStore()
    [content] = _card(media, "CAM03_R1", 1)
    [medium] = media.files
    cloud.files[cloud_path(SHARED, medium)] = content
    cloud.writes_allowed = 0

    upload_over(own, media, cloud, StoreHashes(cloud), UploadWork()).upload_waiting(PERSON)

    assert UploadedMedia(own).uploaded() == {medium.medium}


@pytest.mark.parametrize("kind", list(HashKind))
def test_a_file_whose_reported_hash_differs_is_not_noted_and_goes_up_again(
    own: OwnFile, kind: HashKind
) -> None:
    media, cloud = FakeMediaFiles(), FakeCloudStore()
    _card(media, "CAM03_R1", 2)
    damaged = cloud_path(SHARED, media.files[1])
    hashes = StoreHashes(cloud, frozenset({kind}), wrong={damaged})

    upload_over(own, media, cloud, hashes, UploadWork()).upload_waiting(PERSON)
    hashes.wrong.clear()
    del cloud.files[damaged]
    upload_over(own, media, cloud, hashes, UploadWork()).upload_waiting(PERSON)

    assert damaged in cloud.files
    assert UploadedMedia(own).uploaded() == {medium.medium for medium in media.files}


def test_a_file_whose_reported_hash_differs_waits_for_the_next_upload(own: OwnFile) -> None:
    media, cloud = FakeMediaFiles(), FakeCloudStore()
    _card(media, "CAM03_R1", 2)
    hashes = StoreHashes(cloud, wrong={cloud_path(SHARED, media.files[1])})

    upload_over(own, media, cloud, hashes, UploadWork()).upload_waiting(PERSON)

    assert UploadedMedia(own).uploaded() == {media.files[0].medium}


def test_a_storage_without_hashes_is_read_back(own: OwnFile) -> None:
    media, cloud = FakeMediaFiles(), FakeCloudStore()
    _card(media, "CAM03_R1", 2)
    hashes = StoreHashes(cloud, frozenset())

    upload_over(own, media, cloud, hashes, UploadWork()).upload_waiting(PERSON)

    assert UploadedMedia(own).uploaded() == {medium.medium for medium in media.files}


def test_a_photo_with_gps_sends_its_original_to_the_coordinators_and_its_copy_to_all(
    own: OwnFile,
) -> None:
    media, cloud = FakeMediaFiles(), FakeCloudStore()
    original, copy = b"photo with its place", b"photo without tags"
    medium = media.add(
        medium_file(CardId(uuid.uuid4()), "CAM03_R1/05150001.JPG", original, gps=True, shared=copy),
        original,
    )

    upload_over(
        own, media, cloud, StoreHashes(cloud), UploadWork(), shared_copy_of=lambda _: copy
    ).upload_waiting(PERSON)

    assert cloud.files == {
        cloud_path(COORDINATORS, medium): original,
        cloud_path(SHARED, medium): copy,
    }


def test_a_photo_with_gps_and_no_shared_copy_goes_to_the_coordinators_alone(own: OwnFile) -> None:
    media, cloud = FakeMediaFiles(), FakeCloudStore()
    original = b"clip with its place"
    medium = media.add(
        medium_file(CardId(uuid.uuid4()), "CAM03_R1/05160024.MP4", original, gps=True), original
    )

    upload_over(own, media, cloud, StoreHashes(cloud), UploadWork()).upload_waiting(PERSON)

    assert cloud.files == {cloud_path(COORDINATORS, medium): original}
    assert UploadedMedia(own).uploaded() == {medium.medium}


def test_a_shared_copy_that_differs_from_the_import_s_sends_nothing(own: OwnFile) -> None:
    media, cloud = FakeMediaFiles(), FakeCloudStore()
    original = b"photo with its place"
    media.add(
        medium_file(CardId(uuid.uuid4()), "CAM03_R1/05150001.JPG", original, gps=True, shared=b"a"),
        original,
    )

    upload_over(
        own, media, cloud, StoreHashes(cloud), UploadWork(), shared_copy_of=lambda _: b"b"
    ).upload_waiting(PERSON)

    assert not cloud.files
    assert UploadedMedia(own).uploaded() == set()


def test_a_card_whose_files_this_computer_lacks_lists_no_task_at_any_exchange(
    own: OwnFile,
) -> None:
    media, cloud, work = FakeMediaFiles(), FakeCloudStore(), UploadWork()
    _card(media, "CAM03_R1", 3)
    # Media's rows reach every computer of the person, while the files stay on the computer
    # that imported the card.
    media.contents.clear()
    upload = upload_over(own, media, cloud, StoreHashes(cloud), work)

    started = [upload.upload_waiting(PERSON), upload.upload_waiting(PERSON)]

    assert started == [False, False]
    assert not work.tasks
    assert not cloud.files
    assert UploadedMedia(own).uploaded() == set()


def test_only_the_files_this_computer_holds_go_up_and_the_task_counts_them(own: OwnFile) -> None:
    media, cloud, work = FakeMediaFiles(), FakeCloudStore(), UploadWork()
    _card(media, "CAM03_R1", 3)
    freed = media.files[1]
    del media.contents[freed.medium]

    upload_over(own, media, cloud, StoreHashes(cloud), work).upload_waiting(PERSON)

    assert [(task.total, task.done, task.state) for task in work.tasks] == [(2, [1, 2], "finished")]
    assert cloud_path(SHARED, freed) not in cloud.files


def test_a_damaged_local_copy_never_goes_up_and_keeps_one_failed_task(own: OwnFile) -> None:
    media, cloud, work = FakeMediaFiles(), FakeCloudStore(), UploadWork()
    _card(media, "CAM03_R1", 2)
    damaged = media.files[1]
    media.contents[damaged.medium] = b"bytes the import never read"
    upload = upload_over(own, media, cloud, StoreHashes(cloud), work)

    upload.upload_waiting(PERSON)
    upload.upload_waiting(PERSON)

    assert len(work.tasks) == 1
    task = work.tasks[0]
    assert (task.total, task.done, task.state, task.resumed) == (2, [1, 1, 1], "failed", 1)
    assert task.failure == "1 file failed its check and goes up again later"
    assert set(cloud.files) == paths_of(media.files[:1], SHARED)


def test_a_store_that_stops_answering_fails_the_task_and_keeps_what_matched(own: OwnFile) -> None:
    media, cloud, work = FakeMediaFiles(), FakeCloudStore(), UploadWork()
    _card(media, "CAM03_R1", 3)
    _card(media, "CAM09_R2", 1)
    cloud.writes_allowed = 2

    upload_over(own, media, cloud, StoreHashes(cloud), work).upload_waiting(PERSON)

    assert [task.state for task in work.tasks] == ["failed"]
    assert UploadedMedia(own).uploaded() == {medium.medium for medium in media.files[:2]}
    assert set(cloud.files) == paths_of(media.files[:2], SHARED)


def test_the_next_upload_goes_on_with_the_task_that_a_store_error_failed(own: OwnFile) -> None:
    media, cloud, work = FakeMediaFiles(), FakeCloudStore(), UploadWork()
    _card(media, "CAM03_R1", 3)
    cloud.writes_allowed = 2
    upload = upload_over(own, media, cloud, StoreHashes(cloud), work)
    upload.upload_waiting(PERSON)
    cloud.writes_allowed = None

    upload.upload_waiting(PERSON)

    assert len(work.tasks) == 1
    task = work.tasks[0]
    assert (task.total, task.done, task.state, task.resumed) == (3, [1, 2, 3], "finished", 1)
    assert set(cloud.files) == paths_of(media.files, SHARED)


def test_a_failed_task_with_files_freed_since_counts_only_the_files_that_wait(
    own: OwnFile,
) -> None:
    media, cloud, work = FakeMediaFiles(), FakeCloudStore(), UploadWork()
    _card(media, "CAM03_R1", 3)
    cloud.writes_allowed = 1
    upload = upload_over(own, media, cloud, StoreHashes(cloud), work)
    upload.upload_waiting(PERSON)
    # The person freed the space of the third file before the store answered again.
    del media.contents[media.files[2].medium]
    cloud.writes_allowed = None

    upload.upload_waiting(PERSON)

    assert [(task.total, task.done, task.state) for task in work.tasks] == [(2, [1, 2], "finished")]


def test_a_dismissed_task_keeps_its_card_waiting_with_no_file_sent(
    own: OwnFile, tmp_path: Path
) -> None:
    media, cloud = FakeMediaFiles(), FakeCloudStore()
    _card(media, "CAM03_R1", 3)
    cloud.writes_allowed = 1
    with shell_in(tmp_path) as shell:
        upload = upload_over(own, media, cloud, StoreHashes(cloud), shell.work)
        upload.upload_waiting(PERSON)
        task = UploadTasks(own).task_of(media.files[0].card)
        assert task is not None
        shell.service.dismiss_task(PERSON, task)
        written = dict(cloud.files)
        cloud.writes_allowed = None

        started = [upload.upload_waiting(PERSON), upload.upload_waiting(PERSON)]

        # The shell keeps a dismissed upload listed as cancelled, with its daily reminder, until
        # the person starts it again (UC-50 V4.2, V5).
        assert started == [False, False]
        assert cloud.files == written
        assert shell.task(task).state is TaskState.CANCELLED
        assert shell.task(task).has_daily_reminder()
        assert UploadTasks(own).cancelled() == {media.files[0].card}


def test_a_task_dismissed_after_the_run_read_its_card_sends_no_more_files(
    own: OwnFile, tmp_path: Path
) -> None:
    media, cloud = FakeMediaFiles(), FakeCloudStore()
    _card(media, "CAM03_R1", 3)
    cloud.writes_allowed = 1
    with shell_in(tmp_path) as shell:
        upload_over(own, media, cloud, StoreHashes(cloud), shell.work).upload_waiting(PERSON)
        task = UploadTasks(own).task_of(media.files[0].card)
        assert task is not None
        written = dict(cloud.files)
        cloud.writes_allowed = None
        # The run reads the card, and the person dismisses its task before the run begins it.
        apart = _FirstStepAfter(lambda: shell.service.dismiss_task(PERSON, task))

        upload_over(own, media, cloud, StoreHashes(cloud), shell.work, apart=apart).upload_waiting(
            PERSON
        )

        assert cloud.files == written
        assert shell.task(task).state is TaskState.CANCELLED
        assert UploadTasks(own).cancelled() == {media.files[0].card}


class _FirstStepAfter(InlineApart):
    """Runs an act of the person just before the run's first step, then every step at once."""

    def __init__(self, act: Callable[[], None]) -> None:
        super().__init__()
        self._act: Callable[[], None] | None = act

    def hand_back(self, step: Callable[[], None]) -> None:
        """Run the person's act before the first step, then the step."""
        if self._act is not None:
            act, self._act = self._act, None
            act()
        step()


def test_a_cancel_made_while_no_run_holds_the_card_ends_its_task_cancelled_with_no_file_sent(
    own: OwnFile, tmp_path: Path
) -> None:
    media, cloud = FakeMediaFiles(), FakeCloudStore()
    _card(media, "CAM03_R1", 3)
    with shell_in(tmp_path) as shell:
        task = _running_after_a_closing(own, media, cloud, shell.work)
        # The next start lists the task Running, and the person cancels it before an exchange
        # carries media, so the shell waits for the upload's safe point (UC-50 V3.1, E2).
        shell.service.cancel_task(PERSON, task)
        assert shell.task(task).state is TaskState.STOPPING
        written = dict(cloud.files)
        upload = upload_over(own, media, cloud, StoreHashes(cloud), shell.work)

        started = [upload.upload_waiting(PERSON), upload.upload_waiting(PERSON)]

        assert started == [False, False]
        assert cloud.files == written
        assert shell.task(task).state is TaskState.CANCELLED
        assert shell.task(task).has_daily_reminder()
        assert shell.task(task).progress.units_done == 1
        assert UploadTasks(own).cancelled() == {media.files[0].card}


def test_a_cancel_made_after_the_run_read_its_card_ends_its_task_cancelled_with_no_file_sent(
    own: OwnFile, tmp_path: Path
) -> None:
    media, cloud = FakeMediaFiles(), FakeCloudStore()
    _card(media, "CAM03_R1", 3)
    with shell_in(tmp_path) as shell:
        task = _running_after_a_closing(own, media, cloud, shell.work)
        written = dict(cloud.files)
        # The run reads the card, and the person cancels its task before the run begins it.
        apart = _FirstStepAfter(lambda: shell.service.cancel_task(PERSON, task))

        upload_over(own, media, cloud, StoreHashes(cloud), shell.work, apart=apart).upload_waiting(
            PERSON
        )

        assert cloud.files == written
        assert shell.task(task).state is TaskState.CANCELLED
        assert shell.task(task).has_daily_reminder()
        assert UploadTasks(own).cancelled() == {media.files[0].card}


def _running_after_a_closing(
    own: OwnFile, media: FakeMediaFiles, cloud: FakeCloudStore, work: BackgroundWork
) -> TaskId:
    """Run an upload that PACHA's closing stops after the first file, and give the card's task."""
    upload_over(
        own, media, cloud, StoreHashes(cloud), work, apart=_ClosesAfterFirstFile()
    ).upload_waiting(PERSON)
    task = UploadTasks(own).task_of(media.files[0].card)
    assert task is not None
    return task


class _ClosesAfterFirstFile(InlineApart):
    """Runs each step at once until the first file's step, then closes as PACHA's quit does.

    The closing drops every later step, as ``ThreadsApart.close`` does, so the card's task
    stays listed Running with one file up, as the next start finds it (UC-50 V3.1).
    """

    def __init__(self) -> None:
        super().__init__()
        self._steps = 0

    @property
    def stopping(self) -> bool:
        """True once two steps ran: the one that lists the card's task and its first file's."""
        return self._steps >= 2

    def hand_back(self, step: Callable[[], None]) -> None:
        """Run the step, unless the closing came first."""
        if self.stopping:
            return
        step()
        self._steps += 1


def test_a_cancel_stops_its_card_after_the_file_in_hand_and_the_other_cards_go_on(
    own: OwnFile,
) -> None:
    media, cloud, work = FakeMediaFiles(), FakeCloudStore(), UploadWork(cancel_at=1)
    _card(media, "CAM03_R1", 3)
    _card(media, "CAM09_R2", 1)

    upload_over(own, media, cloud, StoreHashes(cloud), work).upload_waiting(PERSON)

    assert [(task.done, task.state) for task in work.tasks] == [([1], "stopped"), ([1], "finished")]
    assert UploadedMedia(own).uploaded() == {media.files[0].medium, media.files[3].medium}


def test_a_cancelled_card_waits_for_its_restart_and_lists_no_new_task(own: OwnFile) -> None:
    media, cloud, work = FakeMediaFiles(), FakeCloudStore(), UploadWork(cancel_at=1)
    _card(media, "CAM03_R1", 3)
    upload = upload_over(own, media, cloud, StoreHashes(cloud), work)
    upload.upload_waiting(PERSON)
    written = dict(cloud.files)

    started = upload.upload_waiting(PERSON)

    assert not started
    assert [task.state for task in work.tasks] == ["stopped"]
    assert cloud.files == written
    assert UploadTasks(own).cancelled() == {media.files[0].card}


def test_a_folder_path_that_holds_a_folder_named_media_lists_only_the_card_folder(
    own: OwnFile,
) -> None:
    media, cloud = FakeMediaFiles(), FakeCloudStore()
    _card(media, "CAM03_R1", 2)
    hashes = StoreHashes(cloud)
    folders = {kind: f"mnt/media/fotos/{folder}" for kind, folder in FOLDERS.items()}
    note_cards(own, media)

    MediaUpload(
        parts=UploadParts(media=media, shared_copy_of=lambda _: None, apart=InlineApart()),
        cloud=cloud,
        hashes=hashes,
        folders=folders,
        own=own,
        work=UploadWork(),
        clock=FakeClock(),
        records=CardRecords(),
    ).upload_waiting(PERSON)

    assert hashes.listed == [f"mnt/media/fotos/{FOLDERS[SHARED]}/media/CAM03_R1"]
    assert {path.removeprefix("mnt/media/fotos/") for path in cloud.files} == paths_of(
        media.files, SHARED
    )


def test_files_sent_before_the_core_read_a_cancel_are_noted_and_the_task_stays_stopped(
    own: OwnFile,
) -> None:
    media, cloud, work = FakeMediaFiles(), FakeCloudStore(), UploadWork(cancel_at=1)
    _card(media, "CAM03_R1", 3)
    apart = DeferredApart()
    upload_over(own, media, cloud, StoreHashes(cloud), work, apart=apart).upload_waiting(PERSON)

    apart.run_waiting()

    assert [(task.done, task.state) for task in work.tasks] == [([1], "stopped")]
    assert UploadedMedia(own).uploaded() == {medium.medium for medium in media.files}
    assert UploadTasks(own).cancelled() == {media.files[0].card}


def test_an_exchange_during_an_upload_starts_no_second_run(own: OwnFile) -> None:
    media, cloud, work = FakeMediaFiles(), FakeCloudStore(), UploadWork()
    _card(media, "CAM03_R1", 2)
    apart = DeferredApart()
    upload = upload_over(own, media, cloud, StoreHashes(cloud), work, apart=apart)
    upload.upload_waiting(PERSON)

    during = upload.upload_waiting(PERSON)
    apart.run_waiting()
    after = upload.upload_waiting(PERSON)

    assert (during, after, apart.started) == (False, False, 1)
    assert [(task.done, task.state) for task in work.tasks] == [([1, 2], "finished")]


def test_an_exchange_after_a_card_is_up_reads_none_of_its_media(own: OwnFile) -> None:
    media, cloud, work = FakeMediaFiles(), FakeCloudStore(), UploadWork()
    _card(media, "CAM03_R1", 3)
    upload = upload_over(own, media, cloud, StoreHashes(cloud), work)
    upload.upload_waiting(PERSON)
    read, looked = media.read, media.looked

    started = upload.upload_waiting(PERSON)

    assert not started
    assert (media.read, media.looked) == (read, looked)
    assert ChangedCards(own).noted() == {}


def test_a_second_computer_looks_once_at_each_card_folder_and_never_again(own: OwnFile) -> None:
    media, cloud, work = FakeMediaFiles(), FakeCloudStore(), UploadWork()
    _card(media, "CAM03_R1", 3)
    _card(media, "CAM09_R2", 2)
    media.contents.clear()
    upload = upload_over(own, media, cloud, StoreHashes(cloud), work)

    upload.upload_waiting(PERSON)
    first = (media.read, media.looked)
    upload.upload_waiting(PERSON)

    assert first == (5, 2)
    assert (media.read, media.looked) == first
    assert not work.tasks


def test_a_card_that_gains_a_file_after_its_upload_sends_only_that_file(own: OwnFile) -> None:
    media, cloud, work = FakeMediaFiles(), FakeCloudStore(), UploadWork()
    _card(media, "CAM03_R1", 2)
    upload = upload_over(own, media, cloud, StoreHashes(cloud), work)
    upload.upload_waiting(PERSON)
    card = media.files[0].card
    added = b"a photo that the second import of the card found"
    media.add(medium_file(card, "CAM03_R1/DCIM/05150003.JPG", added), added)
    note_cards(own, media)

    upload.upload_waiting(PERSON)

    assert [(task.total, task.state) for task in work.tasks] == [(2, "finished"), (1, "finished")]
    assert cloud.files[cloud_path(SHARED, media.files[2])] == added


def test_a_card_whose_import_still_runs_waits_noted_until_it_finishes(own: OwnFile) -> None:
    media, cloud, work = FakeMediaFiles(), FakeCloudStore(), UploadWork()
    _card(media, "CAM03_R1", 2)
    media.unfinished.add(media.files[0].card)
    upload = upload_over(own, media, cloud, StoreHashes(cloud), work)
    before = upload.upload_waiting(PERSON)
    media.unfinished.clear()

    after = upload.upload_waiting(PERSON)

    assert (before, after) == (False, True)
    assert set(cloud.files) == paths_of(media.files, SHARED)


def test_a_record_that_names_the_card_during_its_upload_keeps_the_card_noted(
    own: OwnFile,
) -> None:
    media, cloud, work = FakeMediaFiles(), FakeCloudStore(), UploadWork()
    _card(media, "CAM03_R1", 2)
    apart = DeferredApart()
    upload_over(own, media, cloud, StoreHashes(cloud), work, apart=apart).upload_waiting(PERSON)
    later = RecordId(uuid.uuid4())
    with own.connection:
        ChangedCards(own).note(media.files[0].card, later)

    apart.run_waiting()

    assert ChangedCards(own).noted() == {media.files[0].card: later}


def test_closing_stops_the_upload_after_the_file_in_hand_and_keeps_its_task(
    own: OwnFile,
) -> None:
    media, cloud, work = FakeMediaFiles(), _HeldStore(), UploadWork()
    _card(media, "CAM03_R1", 3)
    _card(media, "CAM09_R2", 1)
    apart = ThreadsApart()
    upload = upload_over(own, media, cloud, StoreHashes(cloud), work, apart=apart)
    upload.upload_waiting(PERSON)
    assert cloud.waiting.wait(timeout=30), "the upload never reached the store"
    apart.run_waiting()
    closer = threading.Thread(target=apart.close)

    closer.start()
    while not apart.stopping:
        closer.join(timeout=0.01)
    cloud.held.set()
    closer.join(timeout=30)

    # PACHA's closing waited for the file in hand, wrote nothing more and began no later card;
    # the card keeps its listed task, which the next start goes on with (UC-50 E2).
    assert not closer.is_alive()
    assert set(cloud.files) == paths_of(media.files[:1], SHARED)
    assert [(task.total, task.done, task.state) for task in work.tasks] == [(3, [], "running")]
    assert UploadTasks(own).task_of(media.files[0].card) == work.tasks[0].task
    assert not apart.run_apart(UPLOAD_WORK, lambda _apart: None)


class _HeldStore(FakeCloudStore):
    """Holds the first write until the test lets it through, and tells when it waits."""

    def __init__(self) -> None:
        super().__init__()
        self.held = threading.Event()
        self.waiting = threading.Event()

    def write_file(self, path: str, content: bytes) -> None:
        """Wait for the test, then write the file."""
        self.waiting.set()
        assert self.held.wait(timeout=30), "the test never let the write through"
        super().write_file(path, content)
