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
from pacha.shared_kernel.views import MediumFile
from pacha.shared_kernel.work import BackgroundWork
from pacha.synchronisation.card_changes import ChangedCards
from pacha.synchronisation.failed_uploads import FailedUploads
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
    KeptFailureReports,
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
_PHOTO = b"a photo whose tags hold the camera's place"
_COPY = b"the photo without tags"


@pytest.fixture
def own(tmp_path: Path) -> Iterator[OwnFile]:
    with open_own_file(tmp_path) as opened:
        yield opened


def _photo_with_gps() -> MediumFile:
    card = CardId(uuid.uuid4())
    return medium_file(card, "CAM03_R1/DCIM/05150001.JPG", _PHOTO, gps=True, shared=_COPY)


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
def test_a_file_that_fails_its_check_goes_up_again_in_the_same_run(
    own: OwnFile, kind: HashKind
) -> None:
    media, cloud, reports = FakeMediaFiles(), FakeCloudStore(), KeptFailureReports()
    _card(media, "CAM03_R1", 2)
    damaged = cloud_path(SHARED, media.files[1])
    hashes = StoreHashes(cloud, frozenset({kind}), wrong_times={damaged: 2})

    upload_over(own, media, cloud, hashes, UploadWork(), reports=reports).upload_waiting(PERSON)

    assert hashes.checked.count(damaged) == 3
    assert UploadedMedia(own).uploaded() == {medium.medium for medium in media.files}
    assert not reports.written


def test_a_file_that_fails_its_check_three_times_goes_up_no_more_and_is_reported_once(
    own: OwnFile,
) -> None:
    media, cloud, reports = FakeMediaFiles(), FakeCloudStore(), KeptFailureReports()
    _card(media, "CAM03_R1", 2)
    failing = media.files[1]
    hashes, work = StoreHashes(cloud, wrong={cloud_path(SHARED, failing)}), UploadWork()

    for _ in range(2):
        upload_over(own, media, cloud, hashes, work, reports=reports).upload_waiting(PERSON)

    assert hashes.checked.count(cloud_path(SHARED, failing)) == 3
    assert reports.written == [(PERSON, failing.store_path, failing.medium)]
    assert UploadedMedia(own).uploaded() == {media.files[0].medium}
    assert [task.failure for task in work.tasks] == [
        "1 file failed its check three times and goes up no more"
    ]


def test_a_connection_lost_between_two_tries_keeps_the_failures_counted(own: OwnFile) -> None:
    media, cloud, reports = FakeMediaFiles(), FakeCloudStore(), KeptFailureReports()
    _card(media, "CAM03_R1", 1)
    path = cloud_path(SHARED, media.files[0])
    hashes, work = StoreHashes(cloud, wrong={path}, checks_before_cut=2), UploadWork()

    upload_over(own, media, cloud, hashes, work, reports=reports).upload_waiting(PERSON)
    before = list(reports.written)
    hashes.checks_before_cut = None
    upload_over(own, media, cloud, hashes, work, reports=reports).upload_waiting(PERSON)

    # Two failures and a check without an answer come first, so one more failure stops the file.
    assert not before
    assert hashes.checked.count(path) == 4
    assert len(reports.written) == 1


def _with_its_first_file_stopped(
    own: OwnFile, media: FakeMediaFiles, cloud: FakeCloudStore, work: UploadWork
) -> StoreHashes:
    """Run the upload of a card whose first file stops, then lose and mend the connection."""
    hashes = StoreHashes(cloud, wrong={cloud_path(SHARED, media.files[0])}, checks_before_cut=3)
    upload_over(own, media, cloud, hashes, work).upload_waiting(PERSON)
    hashes.checks_before_cut = None
    return hashes


def test_a_card_whose_file_stopped_in_an_earlier_run_ends_as_failed(own: OwnFile) -> None:
    media, cloud, work = FakeMediaFiles(), FakeCloudStore(), UploadWork()
    _card(media, "CAM03_R1", 2)
    hashes = _with_its_first_file_stopped(own, media, cloud, work)

    upload_over(own, media, cloud, hashes, work).upload_waiting(PERSON)

    assert UploadedMedia(own).uploaded() == {media.files[1].medium}
    # The list shows 1 of 2 files, since the stopped file still waits for a retry (QA-9).
    assert [(task.total, task.done[-1], task.failure) for task in work.tasks] == [
        (2, 1, "1 file failed its check three times and goes up no more")
    ]


def test_a_retry_made_after_the_run_read_its_card_sends_the_stopped_photo_at_the_next_run(
    own: OwnFile,
) -> None:
    media, cloud, work = FakeMediaFiles(), FakeCloudStore(), UploadWork()
    _card(media, "CAM03_R1", 2)
    hashes = _with_its_first_file_stopped(own, media, cloud, work)
    # The run reads the card, and the person retries its task before the run begins it.
    apart = _FirstStepAfter(lambda: work.retry(work.tasks[0]))
    upload = upload_over(own, media, cloud, hashes, work, apart=apart)
    upload.upload_waiting(PERSON)
    after_her_retry = [(task.total, task.failure) for task in work.tasks]
    hashes.wrong.clear()

    upload.upload_waiting(PERSON)

    assert after_her_retry == [(2, "1 file failed its check and goes up again later")]
    assert UploadedMedia(own).uploaded() == {medium.medium for medium in media.files}
    assert [task.state for task in work.tasks] == ["finished"]


def test_a_stopped_photo_whose_task_an_update_dropped_from_the_list_goes_up_with_a_new_task(
    own: OwnFile, tmp_path: Path
) -> None:
    media, cloud = FakeMediaFiles(), FakeCloudStore()
    _card(media, "CAM03_R1", 2)
    hashes = StoreHashes(cloud, wrong={cloud_path(SHARED, media.files[1])})
    before, after = tmp_path / "before", tmp_path / "after"
    before.mkdir()
    after.mkdir()
    with shell_in(before) as shell:
        upload_over(own, media, cloud, hashes, shell.work).upload_waiting(PERSON)
    hashes.wrong.clear()

    # An update that changes the shell's tables makes its file again, so the list starts empty
    # and offers no retry of the task (S2 of D-1061).
    with shell_in(after) as shell:
        upload_over(own, media, cloud, hashes, shell.work).upload_waiting(PERSON)
        [listed] = shell.service.list_background_tasks(PERSON)

    assert UploadedMedia(own).uploaded() == {medium.medium for medium in media.files}
    assert (listed.kind, listed.state) == (TaskKind.UPLOAD, TaskState.FINISHED)


def test_a_new_task_after_an_update_counts_the_file_that_stopped_before_it(own: OwnFile) -> None:
    media, cloud, work, apart = FakeMediaFiles(), FakeCloudStore(), UploadWork(), DeferredApart()
    _card(media, "CAM03_R1", 2)
    hashes = StoreHashes(cloud, wrong={cloud_path(SHARED, media.files[0])})
    upload = upload_over(own, media, cloud, hashes, work, apart=apart)
    upload.upload_waiting(PERSON)
    # PACHA closes after the start of the task and the three failures of the first file, and the
    # update that follows empties the list.
    apart.steps = apart.steps[:4]
    apart.run_waiting()
    work.tasks.clear()

    upload.upload_waiting(PERSON)
    apart.run_waiting()

    assert [(task.total, task.done, task.state) for task in work.tasks] == [(2, [1], "failed")]


def test_a_retry_gives_the_stopped_photo_of_its_card_alone_three_new_tries_and_a_new_report(
    own: OwnFile,
) -> None:
    media, cloud, reports, work = (
        FakeMediaFiles(),
        FakeCloudStore(),
        KeptFailureReports(),
        UploadWork(),
    )
    _card(media, "CAM03_R1", 1)
    _card(media, "CAM09_R2", 1)
    retried, left_alone = (cloud_path(SHARED, medium) for medium in media.files)
    hashes = StoreHashes(cloud, wrong={retried, left_alone})
    upload = upload_over(own, media, cloud, hashes, work, reports=reports)
    upload.upload_waiting(PERSON)
    upload.upload_waiting(PERSON)
    before_her_retry = hashes.checked.count(retried)
    work.retry(work.tasks[0])

    upload.upload_waiting(PERSON)
    upload.upload_waiting(PERSON)

    assert before_her_retry == 3
    assert (hashes.checked.count(retried), hashes.checked.count(left_alone)) == (6, 3)
    assert [path for _, path, _ in reports.written].count(media.files[0].store_path) == 2
    assert [task.state for task in work.tasks] == ["failed", "failed"]


def test_a_card_whose_last_run_lost_its_end_at_a_closing_ends_as_failed(own: OwnFile) -> None:
    media, cloud, work, apart = FakeMediaFiles(), FakeCloudStore(), UploadWork(), DeferredApart()
    _card(media, "CAM03_R1", 1)
    hashes = StoreHashes(cloud, wrong={cloud_path(SHARED, media.files[0])})
    upload = upload_over(own, media, cloud, hashes, work, apart=apart)
    upload.upload_waiting(PERSON)
    # PACHA's closing drops the run's last step, which would have ended the task (D-1059).
    apart.steps.pop()
    apart.run_waiting()
    after_the_closing = work.tasks[0].state

    upload.upload_waiting(PERSON)
    upload.upload_waiting(PERSON)

    assert after_the_closing == "running"
    # Only the first exchange after the closing ends the task; the next one leaves it alone.
    assert [(task.state, task.resumed, task.failure) for task in work.tasks] == [
        ("failed", 1, "1 file failed its check three times and goes up no more")
    ]


def test_a_cancel_between_two_tries_of_a_photo_sends_it_no_more(own: OwnFile) -> None:
    media, cloud, work = FakeMediaFiles(), FakeCloudStore(), UploadWork(cancel_at=0)
    _card(media, "CAM03_R1", 1)
    path = cloud_path(SHARED, media.files[0])
    hashes = StoreHashes(cloud, wrong={path})

    upload_over(own, media, cloud, hashes, work).upload_waiting(PERSON)

    assert hashes.checked.count(path) == 1
    assert [task.state for task in work.tasks] == ["stopped"]


def test_a_photo_of_a_card_imported_again_starts_with_its_three_tries(own: OwnFile) -> None:
    media, cloud = FakeMediaFiles(), FakeCloudStore()
    _card(media, "CAM03_R1", 1)
    hashes = StoreHashes(cloud, wrong={cloud_path(SHARED, media.files[0])})
    upload_over(own, media, cloud, hashes, UploadWork()).upload_waiting(PERSON)
    # The person discards the card and imports it again under the same name.
    media.files.clear()
    _card(media, "CAM03_R1", 1)
    hashes.wrong.clear()

    upload_over(own, media, cloud, hashes, UploadWork()).upload_waiting(PERSON)

    assert UploadedMedia(own).uploaded() == {media.files[0].medium}


def test_a_failed_task_counts_the_damaged_copies_and_the_stopped_files_apart(own: OwnFile) -> None:
    media, cloud, work = FakeMediaFiles(), FakeCloudStore(), UploadWork()
    _card(media, "CAM03_R1", 4)
    for damaged in media.files[:2]:
        media.contents[damaged.medium] = b"damaged on the disk"
    hashes = StoreHashes(cloud, wrong=paths_of(media.files[2:], SHARED))

    upload_over(own, media, cloud, hashes, work).upload_waiting(PERSON)

    again = "2 files failed their check and go up again later"
    no_more = "2 files failed their check three times and go up no more"
    assert [task.failure for task in work.tasks] == [f"{again}; {no_more}"]


def test_a_photo_with_gps_whose_shared_copy_failed_sends_only_that_copy_again(
    own: OwnFile,
) -> None:
    media, cloud = FakeMediaFiles(), FakeCloudStore()
    photo = media.add(_photo_with_gps(), _PHOTO)
    original, shared = cloud_path(COORDINATORS, photo), cloud_path(SHARED, photo)
    hashes = StoreHashes(cloud, wrong_times={shared: 1})

    upload_over(
        own, media, cloud, hashes, UploadWork(), shared_copy_of=lambda _: _COPY
    ).upload_waiting(PERSON)

    assert (hashes.checked.count(original), hashes.checked.count(shared)) == (1, 2)


@pytest.mark.parametrize(
    ("content", "copy"),
    [(b"damaged on the disk", _COPY), (None, _COPY), (_PHOTO, b"another copy")],
    ids=["damaged", "unreadable", "its shared copy differs"],
)
def test_a_photo_that_this_computer_cannot_send_counts_no_failure_and_goes_up_once_restored(
    own: OwnFile, monkeypatch: pytest.MonkeyPatch, content: bytes | None, copy: bytes
) -> None:
    media, cloud, reports = FakeMediaFiles(), FakeCloudStore(), KeptFailureReports()
    photo, work = media.add(_photo_with_gps(), _PHOTO), UploadWork()

    def upload(shared: bytes) -> None:
        upload_over(
            own,
            media,
            cloud,
            StoreHashes(cloud),
            work,
            shared_copy_of=lambda _: shared,
            reports=reports,
        ).upload_waiting(PERSON)

    with monkeypatch.context() as faulty:
        faulty.setattr(media, "local_content", lambda _: content)
        for _ in range(3):
            upload(copy)
    uploaded_before = UploadedMedia(own).uploaded()

    upload(_COPY)

    assert not uploaded_before
    assert not reports.written
    assert UploadedMedia(own).uploaded() == {photo.medium}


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


def test_a_retained_file_goes_to_the_coordinators_folder_alone(own: OwnFile) -> None:
    media, cloud = FakeMediaFiles(), FakeCloudStore()
    plain = medium_file(CardId(uuid.uuid4()), "CAM03_R1/DCIM/05150001.JPG", _COPY)
    retained = media.add(plain.model_copy(update={"coordinators_only": True}), _COPY)

    upload_over(own, media, cloud, StoreHashes(cloud), UploadWork()).upload_waiting(PERSON)

    assert cloud.files == {cloud_path(COORDINATORS, retained): _COPY}


def _hold_back(media: FakeMediaFiles, number: int, *, held: bool = True) -> None:
    changes = {"held_back": held, "coordinators_only": True}
    media.files[number] = media.files[number].model_copy(update=changes)


def test_a_held_back_file_waits_unsent_and_holds_back_its_card_s_record(own: OwnFile) -> None:
    media, cloud, records = FakeMediaFiles(), FakeCloudStore(), CardRecords()
    _card(media, "CAM03_R1", 2)
    _hold_back(media, 1)
    upload = upload_over(own, media, cloud, StoreHashes(cloud), UploadWork(), records=records)

    upload.upload_waiting(PERSON)
    upload.upload_waiting(PERSON)
    waiting = (set(cloud.files), list(records.written))
    # No record names the card again, so it goes up only if the upload kept it noted.
    _hold_back(media, 1, held=False)
    upload.upload_waiting(PERSON)

    assert waiting == (paths_of(media.files[:1], SHARED), [])
    assert cloud_path(COORDINATORS, media.files[1]) in cloud.files
    assert records.written == [(media.files[0].card, PERSON)]


def test_a_file_that_went_up_before_its_hold_holds_nothing_back(own: OwnFile) -> None:
    media, cloud, records = FakeMediaFiles(), FakeCloudStore(), CardRecords()
    _card(media, "CAM03_R1", 2)
    with own.connection:
        UploadedMedia(own).note(media.files[1].medium, FakeClock().now())
    _hold_back(media, 1)

    upload_over(
        own, media, cloud, StoreHashes(cloud), UploadWork(), records=records
    ).upload_waiting(PERSON)

    assert records.written == [(media.files[0].card, PERSON)]
    assert not ChangedCards(own).noted()


def test_a_task_left_open_for_a_held_back_file_alone_ends_without_the_record(
    own: OwnFile,
) -> None:
    media, cloud, work = FakeMediaFiles(), FakeCloudStore(), UploadWork()
    records = CardRecords()
    _card(media, "CAM03_R1", 2)
    _running_after_a_closing(own, media, cloud, work)
    _hold_back(media, 1)

    upload_over(own, media, cloud, StoreHashes(cloud), work, records=records).upload_waiting(PERSON)

    assert [task.state for task in work.tasks] == ["finished"]
    assert not records.written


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
        failures=FailedUploads(own, KeptFailureReports()),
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
