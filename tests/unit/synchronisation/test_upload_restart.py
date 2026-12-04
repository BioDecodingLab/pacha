"""Unit tests of the upload of a card whose cancelled task the person started again (UC-50 V5).

Each test cancels an invented card's upload, lands Media's record of the restart through the
module's handler, then runs the next upload over a fake store and a fake list of background
work (D-575, D-936).
"""

import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Final

import pytest

from pacha.shared_kernel.files import OwnFile
from pacha.shared_kernel.identifiers import CardId, PersonId, TaskId
from pacha.shared_kernel.records import Verdict
from pacha.shared_kernel.values import ArrivalKey
from pacha.synchronisation.media_upload import MediaUpload, UploadTasks
from pacha.synchronisation.tables import open_own_file
from pacha.synchronisation.transfer_restarts import TransferRestartHandler
from tests.support.bus import stamp_at
from tests.support.media_upload import (
    CardRecords,
    FakeMediaFiles,
    StoreHashes,
    UploadWork,
    medium_file,
    restart_of,
    upload_over,
)
from tests.support.synchronisation import FakeCloudStore

PERSON: Final = PersonId(uuid.UUID(int=7))


@pytest.fixture
def own(tmp_path: Path) -> Iterator[OwnFile]:
    with open_own_file(tmp_path) as opened:
        yield opened


def _card(media: FakeMediaFiles, count: int) -> CardId:
    card = CardId(uuid.uuid4())
    for number in range(1, count + 1):
        content = f"CAM03_R3 photo {number}".encode()
        media.add(medium_file(card, f"CAM03_R3/DCIM/0516{number:04}.JPG", content), content)
    return card


def _restart(own: OwnFile, task: TaskId) -> None:
    record = restart_of(str(task), PERSON).model_copy(update={"verdict": Verdict.COUNTS})
    with own.connection:
        TransferRestartHandler(own).handle(record, ArrivalKey(stamp_at(1), record.identifier))


def _cancelled(
    own: OwnFile,
    media: FakeMediaFiles,
    cloud: FakeCloudStore,
    work: UploadWork,
    records: CardRecords | None = None,
) -> tuple[MediaUpload, TaskId]:
    """Run the first upload, which the person cancels, and give its task."""
    upload = upload_over(own, media, cloud, StoreHashes(cloud), work, records=records)
    upload.upload_waiting(PERSON)
    assert [task.state for task in work.tasks] == ["stopped"]
    return upload, work.tasks[0].task


def test_a_restarted_upload_skips_the_photos_already_up_and_finishes_its_task(
    own: OwnFile,
) -> None:
    media, cloud, work = FakeMediaFiles(), FakeCloudStore(), UploadWork(cancel_at=2)
    card = _card(media, 6)
    upload, task = _cancelled(own, media, cloud, work)
    work.cancel_at = None
    _restart(own, task)
    # Four writes are left, so a second write of either photo already up would fail the task.
    cloud.writes_allowed = 4

    started = upload.upload_waiting(PERSON)

    assert started
    # The run resumes the same task twice: once to end her cancel, once to go on (UC-50 V5.2).
    assert [(listed.state, listed.resumed, listed.total) for listed in work.tasks] == [
        ("finished", 2, 6)
    ]
    assert work.tasks[0].done == [1, 2, 3, 4, 5, 6]
    assert cloud.writes_allowed == 0
    assert UploadTasks(own).task_of(card) is None


def test_a_restarted_upload_whose_photos_are_all_up_finishes_with_no_write(
    own: OwnFile,
) -> None:
    media, cloud, work = FakeMediaFiles(), FakeCloudStore(), UploadWork(cancel_at=2)
    card = _card(media, 2)
    upload, task = _cancelled(own, media, cloud, work)
    _restart(own, task)
    cloud.writes_allowed = 0

    started = upload.upload_waiting(PERSON)

    assert not started
    assert [(listed.state, listed.resumed) for listed in work.tasks] == [("finished", 1)]
    assert UploadTasks(own).task_of(card) is None


def test_a_restarted_upload_whose_photos_this_computer_lacks_stays_cancelled(
    own: OwnFile,
) -> None:
    media, cloud, work = FakeMediaFiles(), FakeCloudStore(), UploadWork(cancel_at=2)
    card = _card(media, 3)
    upload, task = _cancelled(own, media, cloud, work)
    _restart(own, task)
    media.contents.clear()

    started = upload.upload_waiting(PERSON)

    # The third photo is not in the store, so the task keeps its daily reminder (D-936).
    assert not started
    assert [(listed.state, listed.resumed) for listed in work.tasks] == [("stopped", 0)]
    assert UploadTasks(own).restarted() == {card}


def test_a_restarted_card_whose_photos_are_all_up_finishes_its_task_with_its_record(
    own: OwnFile,
) -> None:
    media, cloud, work, records = (
        FakeMediaFiles(),
        FakeCloudStore(),
        UploadWork(cancel_at=2),
        CardRecords(),
    )
    card = _card(media, 2)
    upload, task = _cancelled(own, media, cloud, work, records)
    # The cancel came with the last photo, which UC-10 V3.2 records at once.
    assert records.written == [(card, PERSON)]
    _restart(own, task)

    upload.upload_waiting(PERSON)

    # A restarted row no longer tells whether PACHA's closing dropped that record, so the
    # restart writes it again, and the task finishes (UC-50 V5.2).
    assert records.written == [(card, PERSON), (card, PERSON)]
    assert [listed.state for listed in work.tasks] == ["finished"]
    assert UploadTasks(own).task_of(card) is None


def test_a_restarted_run_writes_the_card_upload_record_after_its_last_photo(
    own: OwnFile,
) -> None:
    media, cloud, work, records = (
        FakeMediaFiles(),
        FakeCloudStore(),
        UploadWork(cancel_at=2),
        CardRecords(),
    )
    card = _card(media, 4)
    upload, task = _cancelled(own, media, cloud, work, records)
    work.cancel_at = None
    _restart(own, task)

    upload.upload_waiting(PERSON)

    assert records.written == [(card, PERSON)]


def test_a_restarted_card_whose_photos_this_computer_lacks_writes_no_record(
    own: OwnFile,
) -> None:
    media, cloud, work, records = (
        FakeMediaFiles(),
        FakeCloudStore(),
        UploadWork(cancel_at=2),
        CardRecords(),
    )
    _card(media, 3)
    upload, task = _cancelled(own, media, cloud, work, records)
    _restart(own, task)
    media.contents.clear()

    upload.upload_waiting(PERSON)

    # The third photo is not in the store, so a coordinator's computer must not look for it.
    assert not records.written


def test_a_cancelled_upload_whose_restart_has_not_arrived_stays_held(own: OwnFile) -> None:
    media, cloud, work = FakeMediaFiles(), FakeCloudStore(), UploadWork(cancel_at=2)
    card = _card(media, 3)
    upload, _task = _cancelled(own, media, cloud, work)
    work.cancel_at = None

    started = upload.upload_waiting(PERSON)

    assert not started
    assert [(listed.state, listed.resumed) for listed in work.tasks] == [("stopped", 0)]
    assert UploadTasks(own).cancelled() == {card}
