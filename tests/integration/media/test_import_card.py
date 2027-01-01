"""The import of a card against the real SQLite file, the bus, the shell's list and the outbox fake.

Each test arranges a card of invented photos in a world of its own and imports it through the
service, so the rows that follow come only from the records that the import appended (D-1056).
"""

import dataclasses
import datetime as dt
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from pacha.media.adapters import CardFolder, LocalMediaStore
from pacha.media.card_files import CardContents
from pacha.media.errors import DeploymentChangedMeanwhile, NoRoomForCard
from pacha.media.local_copy import stored_paths
from pacha.media.rules import MINIMUM_FREE_BYTES
from pacha.media.service import MediaService
from pacha.shared_kernel.dtos import ArrivalPhotoAnswer, CardVisit, ControlPhotoTime, FilePlacement
from pacha.shared_kernel.enumerations import (
    CaptureMethod,
    DeploymentState,
    FileState,
    FilesWithoutTimeChoice,
    TaskKind,
    TaskState,
    VisitAction,
)
from pacha.shared_kernel.identifiers import DeploymentId, StationId, VisitId
from pacha.shared_kernel.work import Progress
from tests.support.card_queries import plain_request
from tests.support.media import deny_reading
from tests.support.media_samples import exif, photo
from tests.support.media_world import (
    CAMERA,
    DEPLOYMENT,
    FIRST_PHOTO,
    RETRIEVAL,
    UTC_MINUS_5,
    MediaWorld,
    burst,
    deployment_view,
    jpeg,
    local,
)

if TYPE_CHECKING:
    from pacha.shared_kernel.records import Record

CARD = "/cards/CAM03_R4"


@pytest.fixture
def world(tmp_path: Path) -> Iterator[MediaWorld]:
    """Open a world in the test's own folder."""
    with MediaWorld.open(tmp_path) as opened:
        yield opened


def test_an_import_records_the_card_its_media_and_its_sequences(world: MediaWorld) -> None:
    # Arrange: five photos, the last three within 30 seconds of the one before.
    world.source.add_card(CARD, burst(FIRST_PHOTO, [10, 60, 10, 20]))
    # Act
    world.import_card(CARD)
    # Assert
    [card] = world.cards()
    media = world.card_media()
    assert (card.label, len(media), len(world.sequences())) == ("CAM03_R4", 5, 2)
    assert {row.sequence for row in media[:2]} != {row.sequence for row in media[2:]}
    assert {row.card for row in media} == {card.id}
    assert len(world.store.copies) == 5
    assert {row.file_state for row in world.media()} == {FileState.AVAILABLE.value}
    assert {row.capture_method for row in media} == {CaptureMethod.ACTIVITY_DETECTION.value}


def test_a_gap_equal_to_the_interval_opens_a_new_sequence(world: MediaWorld) -> None:
    world.source.add_card(CARD, burst(FIRST_PHOTO, [30, 29]))

    world.import_card(CARD)

    sequences = [row.sequence for row in world.card_media()]
    assert sequences[0] != sequences[1]
    assert sequences[1] == sequences[2]


def test_each_time_lapse_photo_is_a_sequence_of_its_own(world: MediaWorld) -> None:
    world.source.add_card(CARD, burst(FIRST_PHOTO, [1, 1]))

    world.import_card(CARD, time_lapse=True, grouping_interval=None)

    assert len(world.sequences()) == 3
    assert {row.capture_method for row in world.card_media()} == {CaptureMethod.TIME_LAPSE.value}
    assert world.cards()[0].grouping_interval is None


def test_the_camera_time_keeps_the_deployments_offset(world: MediaWorld) -> None:
    world.source.add_card(CARD, burst(FIRST_PHOTO, []))

    world.import_card(CARD)

    [medium] = world.card_media()
    # The camera wrote 10:00 local, at UTC-5, which is 15:00 UTC (QA-7).
    assert dt.datetime.fromisoformat(medium.timestamp).hour == 15


def test_a_file_already_recorded_is_never_recorded_twice(world: MediaWorld) -> None:
    world.source.add_card(CARD, burst(FIRST_PHOTO, [10, 60]))
    world.import_card(CARD)
    before = world.snapshot(with_list=False)

    world.import_card(CARD)

    # The second import lists its own task, which finishes at once with nothing to copy.
    assert world.snapshot(with_list=False) == before
    assert [task.state for task in world.tasks()] == [TaskState.FINISHED, TaskState.FINISHED]


def test_an_import_stopped_halfway_resumes_at_the_next_file(world: MediaWorld) -> None:
    # Arrange: the card reader fails after the third copy.
    files = burst(FIRST_PHOTO, [10, 10, 60, 10])
    world.source.add_card(CARD, files)

    def fail(copied: int) -> None:
        if copied == 3:
            raise OSError(5, "the reader came loose")

    world.store.after_copy = fail
    # Act: the first import stops, and the second goes on.
    with pytest.raises(OSError, match="reader came loose"):
        world.import_card(CARD)
    stopped = len(world.card_media())
    world.store.after_copy = None
    world.import_card(CARD)
    # Assert: the third file stayed recorded, no file twice, and the sequences are the whole
    # card's: three photos 10 seconds apart, then two after a minute.
    assert stopped == 3
    media = world.card_media()
    assert len(media) == 5
    assert len({row.fingerprint for row in world.media()}) == 5
    assert len({row.sequence for row in media}) == 2
    # The list holds both tasks, in no fixed order: the stopped one failed, the second finished.
    tasks = world.tasks()
    assert {t.kind for t in tasks} == {TaskKind.IMPORT}
    assert sorted(t.state for t in tasks) == [TaskState.FAILED, TaskState.FINISHED]


def test_a_cancelled_import_discards_the_card_whole(world: MediaWorld) -> None:
    world.source.add_card(CARD, burst(FIRST_PHOTO, [10] * 19))
    world.cancel_import_at(9)

    world.import_card(CARD)

    assert world.store.copies == {}
    assert world.cards() == []
    assert world.card_media() == []
    assert world.sequences() == []
    assert world.outbox.waiting.made == []
    [task] = world.tasks()
    assert task.state is TaskState.CANCELLED


def test_the_card_imported_again_after_a_cancel_starts_from_the_first_file(
    world: MediaWorld,
) -> None:
    world.source.add_card(CARD, burst(FIRST_PHOTO, [10] * 5))
    world.cancel_import_at(3)
    world.import_card(CARD)
    world.store.after_copy = None

    world.import_card(CARD)

    assert len(world.card_media()) == 6
    assert len(world.store.copies) == 6


def _cut_the_reader(copied: int) -> None:
    """Fail the way a card reader does when it comes loose, after any copy."""
    del copied
    raise OSError(5, "cut")


def test_a_cancel_after_a_resume_keeps_the_files_of_the_first_import(world: MediaWorld) -> None:
    world.source.add_card(CARD, burst(FIRST_PHOTO, [10] * 5))
    world.store.after_copy = _cut_the_reader
    with pytest.raises(OSError, match="cut"):
        world.import_card(CARD)
    world.store.after_copy = None
    world.store.copied = 0
    world.cancel_import_at(2)

    world.import_card(CARD)

    # The first import's file stays, the second import's two files go.
    assert len(world.card_media()) == 1
    assert len(world.cards()) == 1


def test_an_import_refused_for_room_changes_nothing(world: MediaWorld) -> None:
    files = burst(FIRST_PHOTO, [10])
    world.source.add_card(CARD, files)
    size = sum(len(content) for content in files.values())
    world.store.free_bytes = MINIMUM_FREE_BYTES + size - 1
    before = world.snapshot(with_list=False)

    with pytest.raises(NoRoomForCard):
        world.import_card(CARD)

    # The refusal changes no file, record or row, and the list shows why the task failed.
    assert world.snapshot(with_list=False) == before
    [task] = world.tasks()
    assert task.state is TaskState.FAILED
    assert "bytes" in world.failure_of(task)


def test_an_import_with_exactly_the_room_goes_through(world: MediaWorld) -> None:
    files = burst(FIRST_PHOTO, [10])
    world.source.add_card(CARD, files)
    world.store.free_bytes = MINIMUM_FREE_BYTES + sum(len(content) for content in files.values())

    world.import_card(CARD)

    assert len(world.card_media()) == 2


def test_an_import_into_a_deleted_deployment_changes_nothing(world: MediaWorld) -> None:
    world.source.add_card(CARD, burst(FIRST_PHOTO, [10]))
    world.reads.deployment = deployment_view(deleted_at=dt.datetime(2025, 11, 3, tzinfo=dt.UTC))
    before = world.snapshot(with_list=False)

    with pytest.raises(DeploymentChangedMeanwhile):
        world.import_card(CARD)

    assert world.snapshot(with_list=False) == before
    [task] = world.tasks()
    assert task.state is TaskState.FAILED
    assert "deleted or changed" in world.failure_of(task)


def test_a_folder_without_a_name_cannot_be_imported(world: MediaWorld) -> None:
    world.source.add_card("/", burst(FIRST_PHOTO, []))

    with pytest.raises(ValueError, match="no name of its own"):
        world.import_card("/")

    # The task joins the list before the read refuses the folder, so the list shows why (MR9).
    [task] = world.tasks()
    assert task.state is TaskState.FAILED
    assert "no name of its own" in world.failure_of(task)


def test_a_folder_mapping_is_kept_once_per_folder_name(world: MediaWorld) -> None:
    station, other = StationId(uuid.UUID(int=1)), StationId(uuid.UUID(int=2))

    world.service.save_folder_mapping(world.coordinator, "CAMX", station)
    world.service.save_folder_mapping(world.coordinator, "CAMX", other)

    [record_a, record_b] = world.outbox.waiting.made
    assert record_a.body["id"] == record_b.body["id"]
    assert record_b.body["station"] == str(other)


def test_a_copy_that_fails_its_check_is_recorded_unverified(world: MediaWorld) -> None:
    files = burst(FIRST_PHOTO, [10, 10])
    world.source.add_card(CARD, files)
    spoiled = sorted(files)[1]
    world.store.spoiled.add(spoiled)

    world.import_card(CARD)

    states = {name: row.file_state for name, row in world.media_by_name().items()}
    assert states["IMG_0002.JPG"] == FileState.UNVERIFIED.value
    assert states["IMG_0001.JPG"] == states["IMG_0003.JPG"] == FileState.AVAILABLE.value


def test_a_file_she_excludes_is_not_recorded(world: MediaWorld) -> None:
    files = burst(FIRST_PHOTO, [10])
    world.source.add_card(CARD, files)
    left = next(f for f in world.source.files(CARD).files if f.file == min(files))

    world.import_card(CARD, excluded_files=frozenset({str(left.fingerprint)}))

    assert [row.file_name for row in world.card_media()] == ["IMG_0002.JPG"]


def _left_out(world: MediaWorld, name: str) -> frozenset[str]:
    """Give the fingerprint of one file of the card, for an import that leaves it out."""
    [file] = [f for f in world.source.files(CARD).files if f.file.endswith(name)]
    return frozenset({str(file.fingerprint)})


def _groups(world: MediaWorld) -> list[list[str]]:
    """Give the file names of each sequence's media, the sequences in the order of their names."""
    by_sequence: dict[str, list[str]] = {}
    for row in world.card_media():
        by_sequence.setdefault(str(row.sequence), []).append(str(row.file_name))
    return sorted(sorted(names) for names in by_sequence.values())


def test_a_file_that_a_later_import_adds_joins_one_sequence_of_the_card(world: MediaWorld) -> None:
    # Arrange: photos at 0, 10, 30, 50 and 60 s. The first import leaves out the photo at 30 s,
    # which lies 20 s from the sequence before it and from the one after it (UC-14 E11.2).
    world.source.add_card(CARD, burst(FIRST_PHOTO, [10, 20, 20, 10]))
    world.import_card(CARD, excluded_files=_left_out(world, "IMG_0003.JPG"))
    # Act: a second import copies it.
    world.import_card(CARD)
    # Assert: the photo joins the earlier sequence, and the two sequences stay apart (UC-14 V1.3).
    assert _groups(world) == [
        ["IMG_0001.JPG", "IMG_0002.JPG", "IMG_0003.JPG"],
        ["IMG_0004.JPG", "IMG_0005.JPG"],
    ]
    assert len(world.sequences()) == 2


def test_a_file_that_a_later_import_adds_before_a_sequence_joins_it_under_its_identifier(
    world: MediaWorld,
) -> None:
    # Arrange: photos at 0, 20 and 30 s, and the first import leaves out the photo at 0 s.
    world.source.add_card(CARD, burst(FIRST_PHOTO, [20, 10]))
    world.import_card(CARD, excluded_files=_left_out(world, "IMG_0001.JPG"))
    [kept] = world.sequences()
    # Act
    world.import_card(CARD)
    # Assert: the photo joins the sequence, which keeps its identifier and every photo of the card.
    assert {row.sequence for row in world.card_media()} == {kept.id}
    assert [row.id for row in world.sequences()] == [kept.id]


def test_a_file_placed_in_another_deployment_belongs_to_it(world: MediaWorld) -> None:
    files = burst(FIRST_PHOTO, [10])
    world.source.add_card(CARD, files)
    elsewhere = DeploymentId(uuid.UUID(int=1234))
    placement = FilePlacement(file=sorted(files)[1], deployment=elsewhere)

    world.import_card(CARD, file_placements=(placement,))

    deployments = {row.file_name: row.deployment for row in world.card_media()}
    assert deployments == {"IMG_0001.JPG": str(DEPLOYMENT), "IMG_0002.JPG": str(elsewhere)}


def _real(hour: int) -> dt.datetime:
    """Make a real time of 2 November 2025 at the deployment's offset."""
    return dt.datetime(2025, 11, 2, hour, 0, tzinfo=dt.timezone(UTC_MINUS_5))


def test_two_control_photos_with_one_error_correct_the_photos_between_them(
    world: MediaWorld,
) -> None:
    # Arrange: the clock ran two hours ahead; the photos show 10:00, 11:00 and 12:00.
    files = {
        f"IMG_{number}.JPG": jpeg(local(2025, 11, 2, 10 + number - 1, 0)) for number in (1, 2, 3)
    }
    world.source.add_card(CARD, files)
    controls = (
        ControlPhotoTime(control_photo="IMG_1.JPG", real_time=_real(8)),
        ControlPhotoTime(control_photo="IMG_3.JPG", real_time=_real(10)),
    )

    world.import_card(CARD, control_photo_times=controls)

    rows = {row.file_name: row for row in world.card_media()}
    # The camera wrote 11:00 on the photo between them, so it was taken at 09:00 local, 14:00 UTC.
    assert dt.datetime.fromisoformat(rows["IMG_2.JPG"].timestamp).hour == 14
    assert dt.datetime.fromisoformat(rows["IMG_2.JPG"].camera_timestamp).hour == 16
    assert all(row.time_confirmed for row in rows.values())
    assert all(row.marked_camera_setup for n, row in rows.items() if n != "IMG_2.JPG")


@pytest.mark.parametrize(
    ("error_hours", "later_confirmed"),
    [(1, False), (0, True)],
    ids=["a control photo disagrees", "the control photos agree"],
)
def test_a_photo_that_no_pair_covers_stays_unconfirmed_while_only_a_reading_disagrees(
    world: MediaWorld, error_hours: int, *, later_confirmed: bool
) -> None:
    # Arrange: three photos at 10:00, 12:00 and 13:00. The control photo of IMG_1 reads right, and
    # the one of IMG_2 reads error_hours ahead. No visit's answer or mark says the clock is wrong,
    # so only a reading disagrees. The two readings pair up with no file between them, so no pair
    # covers IMG_3, which follows the first photo.
    files = {
        "IMG_1.JPG": jpeg(local(2025, 11, 2, 10, 0)),
        "IMG_2.JPG": jpeg(local(2025, 11, 2, 12, 0)),
        "IMG_3.JPG": jpeg(local(2025, 11, 2, 13, 0)),
    }
    world.source.add_card(CARD, files)
    controls = (
        ControlPhotoTime(control_photo="IMG_1.JPG", real_time=_real(10)),
        ControlPhotoTime(control_photo="IMG_2.JPG", real_time=_real(12 - error_hours)),
    )
    # Act
    world.import_card(CARD, control_photo_times=controls)
    # Assert: UC-14 main.2 confirms the card's times only when no control photo disagrees.
    rows = {row.file_name: row for row in world.card_media()}
    assert rows["IMG_1.JPG"].time_confirmed
    assert rows["IMG_2.JPG"].time_confirmed
    assert rows["IMG_3.JPG"].time_confirmed is later_confirmed


def test_a_photo_without_a_time_is_recorded_with_the_file_system_date_or_left_out(
    world: MediaWorld,
) -> None:
    files = {
        **burst(FIRST_PHOTO, []),
        "DCIM/100MEDIA/IMG_0009.JPG": photo("JPEG", tags=exif(time=None)),
    }
    world.source.add_card(CARD, files)

    world.import_card(CARD, files_without_time=FilesWithoutTimeChoice.IMPORT_WITH_FILE_SYSTEM_DATE)

    rows = {row.file_name: row for row in world.card_media()}
    # The date of the file system is no time the camera wrote, so it never confirms the file.
    assert rows["IMG_0009.JPG"].time_unrecoverable
    assert not rows["IMG_0009.JPG"].time_confirmed
    assert not rows["IMG_0001.JPG"].time_unrecoverable
    assert dt.datetime.fromisoformat(rows["IMG_0009.JPG"].camera_timestamp).year == 2025


def test_a_file_without_a_time_that_she_leaves_out_stays_out(world: MediaWorld) -> None:
    files = {
        **burst(FIRST_PHOTO, []),
        "DCIM/100MEDIA/IMG_0009.JPG": photo("JPEG", tags=exif(time=None)),
    }
    world.source.add_card(CARD, files)

    world.import_card(CARD, files_without_time=FilesWithoutTimeChoice.LEAVE_OUT)

    assert [row.file_name for row in world.card_media()] == ["IMG_0001.JPG"]


def test_a_file_that_carries_gps_keeps_the_fingerprint_of_its_shared_copy(
    world: MediaWorld,
) -> None:
    world.source.add_card(CARD, burst(FIRST_PHOTO, [], gps=True))

    world.import_card(CARD)

    [medium] = world.card_media()
    assert medium.carries_gps
    assert medium.shared_copy_fingerprint is not None
    assert len(medium.shared_copy_fingerprint) == 64


def test_the_task_is_listed_before_the_card_is_read(
    world: MediaWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Arrange: the fake source folder tells what the list held when the import read the card.
    world.source.add_card(CARD, burst(FIRST_PHOTO, [10]))
    listed: list[list[TaskState]] = []
    read = world.source.files

    def spy(card_folder: str) -> CardContents:
        listed.append([task.state for task in world.tasks()])
        return read(card_folder)

    monkeypatch.setattr(world.source, "files", spy)
    # Act
    world.import_card(CARD)
    # Assert: the read of a whole card takes minutes, and QA-9 asks for the task within a second.
    assert listed[0] == [TaskState.RUNNING]


def test_the_task_shows_the_cards_total_once_read_and_its_time_left_after_the_first_file(
    world: MediaWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Arrange: nine invented photos; the read of the card takes 5 minutes and each copy 1 minute.
    world.source.add_card(CARD, burst(FIRST_PHOTO, [10] * 8))
    read = world.source.files
    during_read: list[Progress] = []
    before_each_count: list[Progress] = []

    def slow_read(card_folder: str) -> CardContents:
        [task] = world.tasks()
        during_read.append(task.progress)
        world.shell.later(5)
        return read(card_folder)

    def slow_copy(copied: int) -> None:
        del copied  # Each copy takes the same minute.
        [task] = world.tasks()
        before_each_count.append(task.progress)
        world.shell.later(1)

    monkeypatch.setattr(world.source, "files", slow_read)
    world.store.after_copy = slow_copy
    # Act
    world.import_card(CARD)
    # Assert: no total until the read ends, then 9 files; the first file took 1 minute, so the
    # 8 files left take 8 minutes, and the 5 minutes of the read copied no file (QA-9).
    assert during_read[0].units_total is None
    assert before_each_count[0] == Progress(0, 9, dt.timedelta(0))
    assert before_each_count[1] == Progress(1, 9, dt.timedelta(minutes=1))
    assert before_each_count[1].time_left == dt.timedelta(minutes=8)
    [task] = world.tasks()
    assert (task.state, task.progress.units_done, task.progress.units_total) == (
        TaskState.FINISHED,
        9,
        9,
    )


def test_a_card_imported_again_counts_only_the_files_left_to_copy(world: MediaWorld) -> None:
    # Arrange: the first import stops after 3 of 5 files.
    world.source.add_card(CARD, burst(FIRST_PHOTO, [10, 10, 60, 10]))

    def fail(copied: int) -> None:
        if copied == 3:
            raise OSError(5, "the reader came loose")

    world.store.after_copy = fail
    with pytest.raises(OSError, match="reader came loose"):
        world.import_card(CARD)
    world.store.after_copy = None
    # Act
    world.import_card(CARD)
    # Assert: the second task copies the 2 files that the first left, and the third file again,
    # whose copy the loose reader cut (UC-14 V1.2).
    counts = sorted(
        (task.state, task.progress.units_done, task.progress.units_total) for task in world.tasks()
    )
    assert counts == [(TaskState.FAILED, 2, 5), (TaskState.FINISHED, 3, 3)]


def test_a_cancel_while_the_card_is_read_makes_nothing(
    world: MediaWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    world.source.add_card(CARD, burst(FIRST_PHOTO, [10, 10]))
    read = world.source.files

    def cancel_then_read(card_folder: str) -> CardContents:
        [running] = world.tasks()
        world.shell.service.cancel_task(world.coordinator, running.task)
        return read(card_folder)

    monkeypatch.setattr(world.source, "files", cancel_then_read)
    # The outbox takes back what a cancel discards, so the end state alone cannot tell that the
    # import never wrote. A spy counts the records that reached the outbox at any time.
    appended: list[Record] = []
    append = world.outbox.append

    def spy(*records: "Record") -> None:
        appended.extend(records)
        append(*records)

    monkeypatch.setattr(world.outbox, "append", spy)

    world.import_card(CARD)

    # V6.2: nothing is copied and nothing is recorded, so a synchronise has nothing to send.
    assert world.store.copied == 0
    assert not appended
    assert (world.cards(), world.card_media(), world.store.copies) == ([], [], {})
    [task] = world.tasks()
    assert task.state is TaskState.CANCELLED


@pytest.mark.parametrize("real_outbox", [False, True], ids=["fake outbox", "real outbox"])
def test_a_cancel_after_a_synchronise_names_the_sent_records_in_a_discarded_card(
    tmp_path: Path, *, real_outbox: bool
) -> None:
    with MediaWorld.open(tmp_path, real_outbox=real_outbox) as world:
        # Arrange: nine photos a minute apart. A synchronise sends the records of the card and of
        # the first three files while the fourth copies, and she cancels once the sixth is copied.
        world.source.add_card(CARD, burst(FIRST_PHOTO, [60] * 8))
        world.cancel_import_at(6)
        cancelling = world.store.after_copy
        assert cancelling is not None
        sent: list[Record] = []

        def synchronise_then_cancel(copied: int) -> None:
            if copied == 4:
                sent.extend(world.outbox.send(len(world.outbox.waiting.made)))
            cancelling(copied)

        world.store.after_copy = synchronise_then_cancel
        # Act
        world.import_card(CARD)
        # Assert: the records of files 4 to 6 are taken back, and one discarded card names the
        # four sent records, so no row and no copy of the card stays (UC-14 V15.2, E16.1).
        [discarded] = world.outbox.waiting.made
        assert discarded.type == "DiscardedCard"
        assert discarded.body["records"] == [str(record.identifier) for record in sent]
        assert (world.cards(), world.card_media(), world.sequences()) == ([], [], [])
        assert not world.store.copies
        [task] = world.tasks()
        assert task.state is TaskState.CANCELLED
        # The card given again copies every file from the start.
        world.store.after_copy = None
        world.import_card(CARD)
        assert len(world.card_media()) == 9
        assert len(world.store.copies) == 9


REVISION = VisitId(uuid.UUID(int=52))
"""The revision visit of the failed-clock card, at 10:00 local on 2 November 2025."""


def _real_local(day: int, hour: int, minute: int, month: int = 11) -> dt.datetime:
    """Make a real time of 2025 at the deployment's offset."""
    return dt.datetime(2025, month, day, hour, minute, tzinfo=dt.timezone(UTC_MINUS_5))


def test_the_photos_of_a_frozen_clock_are_each_a_sequence_of_their_own_and_unconfirmed(
    world: MediaWorld,
) -> None:
    # Arrange: UC-14 E4 in small. The installation photo reads right, the clock froze at
    # 1 January 2019 after IMG_0003 and wrote two photos and the arrival photo at that time, and
    # the revision and retrieval control photos read right after the team corrected the clock.
    folder = "DCIM/100MEDIA"
    taken = {
        1: local(2025, 10, 5, 9, 15),
        2: local(2025, 10, 20, 12, 0),
        3: local(2025, 10, 20, 12, 5),
        4: local(2019, 1, 1, 0, 0),
        5: local(2019, 1, 1, 0, 0),
        6: local(2019, 1, 1, 0, 0),
        7: local(2025, 11, 2, 10, 2),
        8: local(2025, 11, 2, 11, 0),
        9: local(2025, 11, 2, 11, 30),
        10: local(2025, 11, 3, 10, 5),
    }
    world.source.add_card(CARD, {f"{folder}/IMG_{n:04d}.JPG": jpeg(t) for n, t in taken.items()})
    world.reads.moments[REVISION] = CardVisit(
        visit=REVISION,
        action=VisitAction.REVISION,
        moment=dt.datetime(2025, 11, 2, 15, 0, tzinfo=dt.UTC),
        camera=CAMERA,
        deployment=DEPLOYMENT,
        deployment_state=DeploymentState.ACTIVE,
        station="CAM03",
    )
    controls = tuple(
        ControlPhotoTime(control_photo=f"{folder}/IMG_{n:04d}.JPG", real_time=real)
        for n, real in (
            (1, _real_local(5, 9, 15, 10)),
            (7, _real_local(2, 10, 2)),
            (10, _real_local(3, 10, 5)),
        )
    )
    answer = ArrivalPhotoAnswer(
        visit=REVISION, arrival_photo=f"{folder}/IMG_0006.JPG", shows_team_arriving=True
    )
    # Act
    world.import_card(CARD, control_photo_times=controls, arrival_photo_answers=(answer,))
    # Assert
    rows = {row.file_name: row for row in world.card_media()}
    frozen = [rows["IMG_0004.JPG"], rows["IMG_0005.JPG"]]
    for row in frozen:
        assert row.time_unrecoverable
        assert not row.time_confirmed
        assert row.timestamp == row.camera_timestamp
    others = {
        r.sequence for name, r in rows.items() if name not in {"IMG_0004.JPG", "IMG_0005.JPG"}
    }
    assert len({row.sequence for row in frozen} | others) == len(rows)
    arrival = rows["IMG_0006.JPG"]
    assert arrival.time_confirmed
    assert not arrival.time_unrecoverable
    assert dt.datetime.fromisoformat(arrival.timestamp) == dt.datetime(
        2025, 11, 2, 15, 0, tzinfo=dt.UTC
    )
    for name in ("IMG_0002.JPG", "IMG_0003.JPG", "IMG_0008.JPG", "IMG_0009.JPG"):
        assert rows[name].time_confirmed
        assert not rows[name].time_unrecoverable


def _service_over_the_disk(folder: Path, world: MediaWorld) -> MediaService:
    """Give Media over the real card folder and a store in the test's own folder."""
    store = LocalMediaStore(folder / "store", stored_paths(world.own))
    ports = dataclasses.replace(world.ports, source=CardFolder(), store=store)
    return MediaService(world.own, ports)


def test_a_photo_without_bytes_is_named_missing_and_a_later_import_adds_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Arrange: six photos in a card reader, the sixth refused by the disk (UC-14 main.4, V1).
    folder = tmp_path / "reader" / "CAM03_R4"
    card = burst(FIRST_PHOTO, [10, 10, 10, 10, 10])
    for file, content in card.items():
        folder.joinpath(file).parent.mkdir(parents=True, exist_ok=True)
        folder.joinpath(file).write_bytes(content)
    refused = "DCIM/100MEDIA/IMG_0006.JPG"
    deny_reading(monkeypatch, folder / refused)
    with MediaWorld.open(tmp_path / "live") as world:
        service = _service_over_the_disk(tmp_path, world)
        # Act
        previewed = service.get_card_import_preview(world.coordinator, plain_request(str(folder)))
        without_time = service.list_files_without_time(world.coordinator, str(folder))
        service.import_card(world.coordinator, world.confirmation(str(folder)))
        first = service.get_card_import_result(world.coordinator, str(folder), RETRIEVAL)
        monkeypatch.undo()
        world.shell.clock.advance(dt.timedelta(hours=1))
        service.import_card(world.coordinator, world.confirmation(str(folder)))
        second = service.get_card_import_result(world.coordinator, str(folder), RETRIEVAL)
        deny_reading(monkeypatch, folder / refused)
        refused_again = service.get_card_import_result(world.coordinator, str(folder), RETRIEVAL)
        # Assert
        assert (previewed.file_count, without_time) == (5, [])
        # Without its bytes no fingerprint tells that a medium holds the file (row MR15).
        assert [file.file for file in refused_again.missing_files] == [refused]
        assert (first.media_recorded, first.media_copied) == (5, 5)
        (missing,) = first.missing_files
        assert (missing.file, missing.time, missing.problem) == (refused, None, None)
        assert missing.size_bytes == len(card[refused])
        assert not first.files_left_out
        assert (second.media_recorded, second.added_files, second.sequence_count) == (6, 1, 1)
        assert not second.missing_files
