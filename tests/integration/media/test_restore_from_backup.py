"""A restore from a backup into the cloud store, with Media's real file (UC-14 V5; UC-15 V5).

The card holds two photos without GPS and one with GPS. The disk keeps the plain photos and the
members' copy in its plain part, and the original with GPS in its coordinators' part (D-861).
"""

import dataclasses
import datetime as dt
import uuid
from collections.abc import Iterator
from pathlib import Path

import peewee
import pytest

from pacha.media.domain import BackupPlace
from pacha.media.errors import NoRoomOnDestination
from pacha.media.tables import BackupPlaceRow
from pacha.shared_kernel.enumerations import (
    BackupPlaceKind,
    FileState,
    FolderKind,
    TaskKind,
    TaskState,
)
from pacha.shared_kernel.files import to_column
from pacha.shared_kernel.identifiers import BackupPlaceId, MediaId, OrganisationId, PersonId
from tests.contract_bindings.media.backups import NAME, PASSWORD
from tests.support.restores import (
    GPS_PHOTO,
    SECOND_DEPLOYMENT,
    SECOND_PHOTOS,
    RestoreScene,
    restore_scene_in,
)

LATER = "Disco B"
"""A second disk, recorded before the first and second to it by name."""

SHARED = FolderKind.SHARED_FOLDER
COORDINATORS = FolderKind.COORDINATORS_FOLDER


@pytest.fixture
def scene(tmp_path: Path) -> Iterator[RestoreScene]:
    with restore_scene_in(tmp_path) as made:
        made.back_up()
        made.world.shell.later()
        yield made


def _restore(scene: RestoreScene, password: str | None = PASSWORD, **request: bool) -> None:
    scene.world.service.restore_from_backup(
        scene.world.coordinator, scene.request(**request), password
    )


def _restore_task(scene: RestoreScene) -> TaskState:
    tasks = [task for task in scene.world.tasks() if task.kind is TaskKind.BACKUP]
    return tasks[-1].state


def _cancel_after_the_first_file(scene: RestoreScene, monkeypatch: pytest.MonkeyPatch) -> None:
    """Restore, and cancel the restore in the list once the cloud store took its first file."""
    world = scene.world
    plain = world.cloud.restore_file

    def cancel(medium: MediaId, content: bytes, folder: FolderKind) -> bool:
        written = plain(medium, content, folder)
        running = next(t for t in world.tasks() if t.state is TaskState.RUNNING)
        world.shell.service.cancel_task(world.coordinator, running.task)
        return written

    with monkeypatch.context() as patch:
        patch.setattr(world.cloud, "restore_file", cancel)
        _restore(scene)


def test_each_file_returns_to_its_folder_and_a_damaged_photo_becomes_available(
    scene: RestoreScene,
) -> None:
    scene.set_state(GPS_PHOTO, FileState.UNREADABLE, "no se abre")
    gps = scene.medium(GPS_PHOTO)
    original = scene.world.store.read(gps)

    _restore(scene)

    restored = scene.world.cloud.restored
    assert restored[gps, COORDINATORS] == original
    assert {folder for _, folder in restored} == {SHARED, COORDINATORS}
    assert len(restored) == 4
    row = scene.row(GPS_PHOTO)
    assert row.file_state == FileState.AVAILABLE.value
    assert row.file_state_reason is None
    assert row.file_state_since == to_column(scene.world.shell.clock.now())
    assert _restore_task(scene) is TaskState.FINISHED


def test_an_available_photo_returns_without_a_new_record(scene: RestoreScene) -> None:
    before = len(scene.world.outbox.appended)

    _restore(scene)

    assert len(scene.world.outbox.appended) == before
    assert scene.row("IMG_0001.JPG").file_state == FileState.AVAILABLE.value


def test_a_photo_in_the_recycle_bin_returns_and_keeps_its_state(scene: RestoreScene) -> None:
    scene.set_state("IMG_0001.JPG", FileState.IN_THE_RECYCLE_BIN, "borrosa")
    since = scene.row("IMG_0001.JPG").file_state_since

    _restore(scene)

    assert (scene.medium("IMG_0001.JPG"), SHARED) in scene.world.cloud.restored
    assert scene.row("IMG_0001.JPG").file_state == FileState.IN_THE_RECYCLE_BIN.value
    assert scene.row("IMG_0001.JPG").file_state_since == since


def test_an_erased_file_stays_out_of_the_cloud_store(scene: RestoreScene) -> None:
    scene.set_state("IMG_0002.JPG", FileState.ERASED, "duplicada")

    _restore(scene)

    erased = scene.medium("IMG_0002.JPG")
    assert all(medium != erased for medium, _ in scene.world.cloud.restored)
    assert scene.row("IMG_0002.JPG").file_state == FileState.ERASED.value


def test_a_lost_password_restores_the_members_copy_and_leaves_the_original_out(
    scene: RestoreScene,
) -> None:
    scene.set_state(GPS_PHOTO, FileState.UNREADABLE, "no se abre")

    _restore(scene, password=None)

    gps = scene.medium(GPS_PHOTO)
    assert (gps, SHARED) in scene.world.cloud.restored
    assert (gps, COORDINATORS) not in scene.world.cloud.restored
    assert scene.row(GPS_PHOTO).file_state == FileState.UNREADABLE.value
    assert _restore_task(scene) is TaskState.FINISHED


def test_a_copy_spoiled_on_the_disk_fails_and_keeps_the_photo_damaged(
    scene: RestoreScene,
) -> None:
    scene.set_state("IMG_0001.JPG", FileState.UNVERIFIED)
    assert scene.place is not None
    scene.world.destination.copies[scene.place][scene.medium("IMG_0001.JPG")] = b"spoiled"

    _restore(scene)

    task = [t for t in scene.world.tasks() if t.kind is TaskKind.BACKUP][-1]
    assert task.state is TaskState.FAILED
    assert "IMG_0001.JPG" in scene.world.failure_of(task)
    assert (scene.medium("IMG_0001.JPG"), SHARED) not in scene.world.cloud.restored
    assert scene.row("IMG_0001.JPG").file_state == FileState.UNVERIFIED.value


def test_a_file_that_the_cloud_store_spoils_fails_its_check(scene: RestoreScene) -> None:
    scene.set_state("IMG_0001.JPG", FileState.UNREADABLE)
    scene.world.cloud.refusing.add(scene.medium("IMG_0001.JPG"))

    _restore(scene)

    assert scene.row("IMG_0001.JPG").file_state == FileState.UNREADABLE.value
    assert _restore_task(scene) is TaskState.FAILED


def test_a_damaged_photo_that_no_place_holds_is_named_in_the_failed_restore(
    tmp_path: Path,
) -> None:
    with restore_scene_in(tmp_path) as scene:
        scene.set_state("IMG_0002.JPG", FileState.UNVERIFIED)

        _restore(scene, named=False)

        task = [t for t in scene.world.tasks() if t.kind is TaskKind.BACKUP][-1]
        assert task.state is TaskState.FAILED
        assert "IMG_0002.JPG" in scene.world.failure_of(task)
        assert not scene.world.cloud.restored


def test_a_restore_that_names_no_place_reads_the_place_that_holds_the_copy(
    scene: RestoreScene,
) -> None:
    scene.set_state("IMG_0002.JPG", FileState.UNVERIFIED)

    _restore(scene, named=False, whole=True)

    assert scene.row("IMG_0002.JPG").file_state == FileState.AVAILABLE.value


@pytest.mark.parametrize("number", [1, 2])
def test_a_restore_that_names_no_place_reads_the_place_first_by_name(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, number: int
) -> None:
    # A place's identifier is random, so the test fixes both: the place first by name comes
    # first by identifier in one run and last in the other. The later disk is recorded and
    # backed up first, so only the order by name picks the first disk in both runs (RS1).
    ids = {
        NAME: BackupPlaceId(uuid.UUID(int=number)),
        LATER: BackupPlaceId(uuid.UUID(int=3 - number)),
    }
    made = BackupPlace.create

    def create(
        name: str, kind: BackupPlaceKind, keeper: PersonId, organisation: OrganisationId
    ) -> BackupPlace:
        return dataclasses.replace(made(name, kind, keeper, organisation), id=ids[name])

    monkeypatch.setattr(BackupPlace, "create", create)
    with restore_scene_in(tmp_path) as scene:
        later = scene.backups.place(LATER)
        first = scene.backups.place()
        scene.backups.password()
        scene.back_up_onto(later)
        scene.back_up_onto(first)
        scene.world.shell.later()

        _restore(scene, named=False)

        assert first == ids[NAME]
        destination = scene.world.destination
        assert {medium for medium, _ in destination.read} == {
            scene.medium(name) for name in ("IMG_0001.JPG", "IMG_0002.JPG", GPS_PHOTO)
        }
        assert set(destination.read_from) == {first}


def test_a_lost_place_restores_nothing(scene: RestoreScene) -> None:
    assert scene.place is not None
    scene.world.service.record_backup_place_lost(scene.world.coordinator, scene.place)

    _restore(scene)

    assert not scene.world.cloud.restored


@pytest.mark.parametrize("short", [0, 1])
def test_the_restore_refuses_a_cloud_store_without_room_and_changes_nothing(
    scene: RestoreScene, short: int
) -> None:
    needed = sum(int(row.size_bytes) for row in scene.world.media())
    needed += int(scene.row(GPS_PHOTO).size_bytes)
    scene.world.cloud.free = needed - short
    before = scene.snapshot()

    if short:
        with pytest.raises(NoRoomOnDestination):
            _restore(scene)
        assert scene.snapshot() == before
    else:
        _restore(scene)
        assert len(scene.world.cloud.restored) == 4


def test_the_restore_needs_the_cloud_store_and_copies_nothing_without_it(
    scene: RestoreScene,
) -> None:
    scene.world.cloud.answers = False
    before = scene.snapshot()

    with pytest.raises(ConnectionError):
        _restore(scene)

    assert scene.snapshot() == before


def test_a_restore_from_a_place_not_recorded_writes_nothing(scene: RestoreScene) -> None:
    scene.place = scene.backups.place("Disco B")
    with scene.world.own.bound():
        # pylint: disable-next=no-value-for-parameter  # Peewee's database_required fills it.
        peewee.ModelDelete(BackupPlaceRow).where(BackupPlaceRow.id == str(scene.place)).execute()

    with pytest.raises(ValueError, match="not recorded"):
        _restore(scene)


def test_a_cancel_keeps_what_the_restore_repaired(
    scene: RestoreScene, monkeypatch: pytest.MonkeyPatch
) -> None:
    for name in ("IMG_0001.JPG", "IMG_0002.JPG"):
        scene.set_state(name, FileState.UNREADABLE)

    _cancel_after_the_first_file(scene, monkeypatch)

    # The media come in the order of their file names, and each record leaves as its file
    # passes, so the stop keeps the first photo repaired (UC-15 E3.2).
    states = [scene.row(name).file_state for name in ("IMG_0001.JPG", "IMG_0002.JPG")]
    assert states == [FileState.AVAILABLE.value, FileState.UNREADABLE.value]
    assert len(scene.world.cloud.restored) == 1


def test_a_retry_reads_and_writes_only_the_files_that_the_stopped_restore_left(
    scene: RestoreScene, monkeypatch: pytest.MonkeyPatch
) -> None:
    for name in ("IMG_0001.JPG", "IMG_0002.JPG"):
        scene.set_state(name, FileState.UNREADABLE)
    _cancel_after_the_first_file(scene, monkeypatch)
    first = scene.medium("IMG_0001.JPG")
    world = scene.world
    world.destination.read.clear()
    world.cloud.written.clear()
    world.shell.clock.advance(dt.timedelta(minutes=5))

    _restore(scene)

    # A retry continues from the last file restored and verified (B3; UC-15 E3.2).
    left = {scene.medium("IMG_0002.JPG"), scene.medium(GPS_PHOTO)}
    assert {medium for medium, _ in world.destination.read} == left
    assert {medium for medium, _ in world.cloud.written} == left
    assert len(world.cloud.written) == 3
    assert first not in {medium for medium, _ in world.cloud.written}
    retry = [task for task in world.tasks() if task.kind is TaskKind.BACKUP][-1]
    assert (retry.state, retry.progress.units_total) == (TaskState.FINISHED, 2)
    assert scene.row("IMG_0002.JPG").file_state == FileState.AVAILABLE.value


def test_the_result_lists_the_files_restored_so_far_and_a_retry_lists_those_it_restored(
    scene: RestoreScene, monkeypatch: pytest.MonkeyPatch
) -> None:
    for name in ("IMG_0001.JPG", "IMG_0002.JPG"):
        scene.set_state(name, FileState.UNREADABLE)
    world = scene.world
    _cancel_after_the_first_file(scene, monkeypatch)
    stopped = world.service.get_restore_result(world.coordinator, scene.request())
    world.shell.clock.advance(dt.timedelta(minutes=5))

    _restore(scene)
    retried = world.service.get_restore_result(world.coordinator, scene.request())

    # B3 shows the files restored and verified so far; the retry restores only those left (E3.2).
    assert [r.file_name for r in stopped.restored] == ["IMG_0001.JPG"]
    assert [r.file_name for r in retried.restored] == ["IMG_0002.JPG", GPS_PHOTO]


def test_a_file_that_the_cloud_store_spoiled_after_a_restore_is_written_again(
    scene: RestoreScene,
) -> None:
    _restore(scene)
    plain = scene.medium("IMG_0001.JPG")
    scene.world.cloud.restored[plain, SHARED] = b"spoiled in the cloud store"
    scene.world.cloud.written.clear()

    _restore(scene)

    # Only a file whose SHA-256 matches its import counts as held (D-584).
    assert scene.world.cloud.written == [(plain, SHARED)]
    assert scene.world.cloud.restored[plain, SHARED] == scene.world.store.read(plain)


def test_a_retry_reads_and_needs_room_only_for_the_members_copy_left(
    scene: RestoreScene,
) -> None:
    _restore(scene)
    gps = scene.medium(GPS_PHOTO)
    scene.world.cloud.restored.pop((gps, SHARED))
    scene.world.cloud.written.clear()
    scene.world.destination.read.clear()
    scene.world.cloud.free = int(scene.row(GPS_PHOTO).size_bytes)

    _restore(scene)

    # The cloud store still holds the original, so only the members' copy takes a read, a
    # write and room (B3; MB13).
    assert scene.world.destination.read == [(gps, None)]
    assert scene.world.cloud.written == [(gps, SHARED)]
    assert _restore_task(scene) is TaskState.FINISHED


def test_a_damaged_photo_that_the_cloud_store_holds_intact_turns_available_without_a_read(
    scene: RestoreScene,
) -> None:
    plain = scene.medium("IMG_0001.JPG")
    # A restore that stopped after its write and before its record leaves the file so (B3).
    scene.world.cloud.restored[plain, SHARED] = scene.world.store.read(plain)
    scene.set_state("IMG_0001.JPG", FileState.UNREADABLE, "no se abre")
    scene.world.destination.read.clear()

    _restore(scene)

    assert plain not in {medium for medium, _ in scene.world.destination.read}
    assert scene.row("IMG_0001.JPG").file_state == FileState.AVAILABLE.value


def test_a_restore_of_one_deployment_leaves_the_other_deployment_out(tmp_path: Path) -> None:
    with restore_scene_in(tmp_path) as scene:
        scene.import_second_card()
        scene.back_up()
        scene.world.shell.later()
        second = {scene.medium(name) for name in SECOND_PHOTOS}
        rows = {row.id: row.deployment for row in scene.world.card_media()}
        assert {rows[str(medium)] for medium in second} == {str(SECOND_DEPLOYMENT)}

        _restore(scene)

        assert not second & {medium for medium, _ in scene.world.destination.read}
        assert not second & {medium for medium, _ in scene.world.cloud.written}
        assert len(scene.world.cloud.written) == 4


def test_a_whole_restore_brings_back_every_deployment(tmp_path: Path) -> None:
    with restore_scene_in(tmp_path) as scene:
        scene.import_second_card()
        scene.back_up()
        scene.world.shell.later()

        _restore(scene, whole=True)

        second = {scene.medium(name) for name in SECOND_PHOTOS}
        assert second <= {medium for medium, _ in scene.world.cloud.written}
        assert len(scene.world.cloud.written) == 6


def test_a_damaged_backup_on_a_place_in_use_fails_the_restore_by_name(
    scene: RestoreScene,
) -> None:
    scene.damage_copy("IMG_0001.JPG")
    scene.set_state("IMG_0001.JPG", FileState.UNREADABLE)
    scene.world.destination.read.clear()

    _restore(scene)

    # The copy failed its check again, so it counts no more, and the restore reads it not at
    # all (UC-14 E13; MB14).
    damaged = scene.medium("IMG_0001.JPG")
    task = [t for t in scene.world.tasks() if t.kind is TaskKind.BACKUP][-1]
    assert task.state is TaskState.FAILED
    assert "IMG_0001.JPG" in scene.world.failure_of(task)
    assert damaged not in {medium for medium, _ in scene.world.destination.read}
    assert scene.row("IMG_0001.JPG").file_state == FileState.UNREADABLE.value


def test_an_original_locked_under_an_older_password_returns_with_the_newer_one(
    scene: RestoreScene,
) -> None:
    scene.world.shell.clock.advance(dt.timedelta(days=3))
    newer = "another invented phrase"
    scene.world.service.set_backup_password(scene.world.coordinator, newer, newer)
    scene.world.shell.later()
    scene.set_state(GPS_PHOTO, FileState.UNREADABLE, "no se abre")
    gps = scene.medium(GPS_PHOTO)

    _restore(scene, password=newer)

    # Each original stays under the password of the run that copied it (MB15; UC-15 V8.4).
    assert scene.world.cloud.restored[gps, COORDINATORS] == scene.world.store.read(gps)
    assert scene.row(GPS_PHOTO).file_state == FileState.AVAILABLE.value
