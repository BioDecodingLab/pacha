"""A backup onto local folders through rclone's remote control, with the real outbox file (UC-15).

rclone treats a local folder as a remote, so one test plays both kinds of place: a disk, whose
copies are read back, and a cloud account, whose copies rclone checks by the provider's hash
(D-584). The coordinators' part lies under rclone's crypt layer, and the plain part holds the
members' copy of a photo with GPS (D-861, D-881).
"""

import dataclasses
import datetime as dt
import shutil
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path

import pytest

from pacha.media.backup_destination import (
    COORDINATORS_FOLDER,
    MEDIA_FOLDER,
    RcloneBackupDestination,
)
from pacha.media.service import MediaService
from pacha.media.shared_copies import shared_copy_of
from pacha.media.tables import BackupPlaceRow, MediaRow
from pacha.shared_kernel.dtos import NewBackupPlace, RestoreRequest
from pacha.shared_kernel.enumerations import (
    BackupPlaceKind,
    DestinationProblemKind,
    FileState,
    FolderKind,
    TaskKind,
    TaskState,
)
from pacha.shared_kernel.identifiers import BackupPlaceId, MediaId
from pacha.synchronisation.adapters.rclone import RcloneControl, RcloneDaemon
from pacha.synchronisation.ports import CloudStoreUnreachableError
from tests.contract_bindings.media.backups import PASSWORD, BackupScene
from tests.support.media_world import MediaWorld
from tests.support.rclones import rclone_that_ends
from tests.support.restores import GPS_PHOTO, RestoreScene


@pytest.fixture(scope="module")
def control(tmp_path_factory: pytest.TempPathFactory) -> Iterator[RcloneControl]:
    binary = shutil.which("rclone")
    assert binary is not None, "the backup's tests need rclone on the PATH (D-263)"
    folder = tmp_path_factory.mktemp("rclone")
    with RcloneDaemon(Path(binary), folder / "rclone.conf") as started:
        yield started


@pytest.fixture
def scene(tmp_path: Path, control: RcloneControl) -> Iterator[BackupScene]:
    with _scene_over(tmp_path, control) as made:
        yield made


@contextmanager
def _scene_over(tmp_path: Path, control: RcloneControl) -> Iterator[BackupScene]:
    """Open Media with a card and the backup password, over the rclone of a control."""
    with MediaWorld.open(tmp_path / "pacha", real_outbox=True) as world:
        destination = RcloneBackupDestination(
            control,
            tmp_path / "pacha" / "backup_places.json",
            local_store=tmp_path / "pacha",
            cloud_store="cloud:pacha",
        )
        world.ports = dataclasses.replace(world.ports, destination=destination)
        world.service = MediaService(world.own, world.ports)
        made = BackupScene(world)
        made.import_card()
        made.password()
        yield made


def _place(scene: BackupScene, folder: Path, kind: BackupPlaceKind) -> BackupPlaceId:
    new_place = NewBackupPlace(
        name=folder.name, kind=kind, location=str(folder), keeper=scene.world.coordinator
    )
    scene.world.service.create_backup_place(scene.world.coordinator, new_place)
    with scene.world.own.bound():
        row = BackupPlaceRow.get(BackupPlaceRow.name == folder.name)
    return BackupPlaceId(uuid.UUID(row.id))


def _ids(scene: BackupScene) -> dict[str, str]:
    return {row.file_name: row.id for row in scene.world.card_media()}


@pytest.mark.parametrize("kind", list(BackupPlaceKind))
def test_a_backup_writes_plain_photos_and_locks_the_original_with_gps(
    scene: BackupScene, tmp_path: Path, kind: BackupPlaceKind
) -> None:
    folder = tmp_path / "place"
    place = _place(scene, folder, kind)
    ids = _ids(scene)

    scene.world.service.back_up_media(scene.world.coordinator, scene.request(place))

    plain = {path.name for path in (folder / MEDIA_FOLDER).iterdir()}
    locked = [path for path in (folder / COORDINATORS_FOLDER).rglob("*") if path.is_file()]
    original = scene.world.store.read(MediaId(uuid.UUID(ids["IMG_0003.JPG"])))
    members = (folder / MEDIA_FOLDER / ids["IMG_0003.JPG"]).read_bytes()
    assert plain == set(ids.values())
    assert members == shared_copy_of(original)
    assert len(locked) == 1
    assert original not in locked[0].read_bytes()
    assert all(row.counts_as_verified for row in scene.copies())
    assert scene.world.cards()[0].backed_up
    assert PASSWORD not in (tmp_path / "pacha" / "backup_places.json").read_text()


@pytest.mark.parametrize("kind", list(BackupPlaceKind))
def test_checking_again_finds_a_copy_altered_on_the_place(
    scene: BackupScene, tmp_path: Path, kind: BackupPlaceKind
) -> None:
    folder = tmp_path / "place"
    place = _place(scene, folder, kind)
    scene.world.service.back_up_media(scene.world.coordinator, scene.request(place))
    altered = folder / MEDIA_FOLDER / _ids(scene)["IMG_0001.JPG"]
    altered.write_bytes(b"altered on the disk")

    scene.world.service.back_up_media(
        scene.world.coordinator, scene.request(place, verify_again=True)
    )

    counting = {row.media for row in scene.copies() if row.counts_as_verified}
    assert counting == set(_ids(scene).values()) - {altered.name}
    assert not scene.world.cards()[0].backed_up


def _spoil_every_byte(path: Path) -> None:
    """Overwrite a file with bytes of its own length, which spoils a locked file's header."""
    path.write_bytes(b"x" * path.stat().st_size)


def _flip_one_byte(path: Path) -> None:
    """Flip one bit in the first block of a locked file, past its 32-byte header."""
    content = bytearray(path.read_bytes())
    content[100] ^= 1
    path.write_bytes(bytes(content))


@pytest.mark.parametrize("spoil", [_spoil_every_byte, _flip_one_byte])
@pytest.mark.parametrize("kind", list(BackupPlaceKind))
def test_checking_again_fails_a_locked_original_that_rclone_cannot_read(
    scene: BackupScene, tmp_path: Path, kind: BackupPlaceKind, spoil: Callable[[Path], None]
) -> None:
    folder = tmp_path / "place"
    place = _place(scene, folder, kind)
    scene.world.service.back_up_media(scene.world.coordinator, scene.request(place))
    (original,) = [path for path in (folder / COORDINATORS_FOLDER).rglob("*") if path.is_file()]
    spoil(original)

    scene.world.service.back_up_media(
        scene.world.coordinator, scene.request(place, verify_again=True)
    )

    (failed,) = [
        task
        for task in scene.world.tasks()
        if task.kind is TaskKind.BACKUP and task.state is TaskState.FAILED
    ]
    counting = {row.media for row in scene.copies() if row.counts_as_verified}
    assert "IMG_0003.JPG" in scene.world.failure_of(failed)
    assert counting == set(_ids(scene).values()) - {_ids(scene)["IMG_0003.JPG"]}
    assert not scene.world.cards()[0].backed_up


def test_every_copy_keeps_counting_when_rclone_ends_while_one_is_read_back(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with (
        rclone_that_ends(tmp_path, monkeypatch) as (control, session),
        _scene_over(tmp_path, control) as scene,
    ):
        place = _place(scene, tmp_path / "place", BackupPlaceKind.DISK)
        scene.world.service.back_up_media(scene.world.coordinator, scene.request(place))
        session.end_at(f"/{MEDIA_FOLDER}/{_ids(scene)['IMG_0001.JPG']}")

        # Each copy is whole, so the run fails and no copy is judged (UC-15 V1; D-863).
        with pytest.raises(CloudStoreUnreachableError):
            scene.world.service.back_up_media(
                scene.world.coordinator, scene.request(place, verify_again=True)
            )

        assert [row.counts_as_verified for row in scene.copies()] == [True, True, True]
        assert scene.world.cards()[0].backed_up


@pytest.mark.parametrize("kind", list(BackupPlaceKind))
def test_checking_again_finds_a_copy_deleted_from_the_place(
    scene: BackupScene, tmp_path: Path, kind: BackupPlaceKind
) -> None:
    folder = tmp_path / "place"
    place = _place(scene, folder, kind)
    scene.world.service.back_up_media(scene.world.coordinator, scene.request(place))
    deleted = folder / MEDIA_FOLDER / _ids(scene)["IMG_0002.JPG"]
    deleted.unlink()

    scene.world.service.back_up_media(
        scene.world.coordinator, scene.request(place, verify_again=True)
    )

    counting = {row.media for row in scene.copies() if row.counts_as_verified}
    assert counting == set(_ids(scene).values()) - {deleted.name}


def test_a_run_that_brings_the_place_up_to_date_drops_the_erased_files(
    scene: BackupScene, tmp_path: Path
) -> None:
    folder = tmp_path / "place"
    place = _place(scene, folder, BackupPlaceKind.DISK)
    scene.world.service.back_up_media(scene.world.coordinator, scene.request(place))
    ids = _ids(scene)
    with scene.world.own.transaction():
        # «Borrar el archivo» is another task's command, so the test marks the rows as it would.
        # pylint: disable-next=no-value-for-parameter  # Peewee's update reads as a function.
        MediaRow.update(file_state=FileState.ERASED.value).where(
            MediaRow.id.in_([ids["IMG_0002.JPG"], ids["IMG_0003.JPG"]])
        ).execute()

    scene.world.service.back_up_media(
        scene.world.coordinator, scene.request(place, only_what_the_place_lacks=True)
    )

    left = [path for path in folder.rglob("*") if path.is_file()]
    assert [path.name for path in left] == [ids["IMG_0001.JPG"]]
    counting = {row.media for row in scene.copies() if row.counts_as_verified}
    assert counting == {ids["IMG_0001.JPG"]}
    assert scene.world.cards()[0].backed_up


def _new_password(scene: BackupScene) -> None:
    """Give a new coordinators' password three days later, as after a role removed (UC-15 V8.1)."""
    scene.world.shell.clock.advance(dt.timedelta(days=3))
    newer = "another invented phrase"
    scene.world.service.set_backup_password(scene.world.coordinator, newer, newer)
    scene.world.shell.clock.advance(dt.timedelta(days=1))


def test_an_original_locked_under_an_older_password_leaves_when_erased(
    scene: BackupScene, tmp_path: Path
) -> None:
    folder = tmp_path / "place"
    place = _place(scene, folder, BackupPlaceKind.DISK)
    scene.world.service.back_up_media(scene.world.coordinator, scene.request(place))
    locked = [path for path in (folder / COORDINATORS_FOLDER).rglob("*") if path.is_file()]
    _new_password(scene)
    ids = _ids(scene)
    with scene.world.own.transaction():
        # «Borrar el archivo» is another task's command, so the test marks the row as it would.
        # pylint: disable-next=no-value-for-parameter  # Peewee's update reads as a function.
        MediaRow.update(file_state=FileState.ERASED.value).where(
            MediaRow.id == ids["IMG_0003.JPG"]
        ).execute()

    scene.world.service.back_up_media(
        scene.world.coordinator, scene.request(place, only_what_the_place_lacks=True)
    )

    # The original with GPS was locked under the first password, and it leaves all the same,
    # so its exact location does not stay on the place (D-956).
    left = [path for path in (folder / COORDINATORS_FOLDER).rglob("*") if path.is_file()]
    assert len(locked) == 1
    assert left == []
    assert ids["IMG_0003.JPG"] not in {path.name for path in (folder / MEDIA_FOLDER).iterdir()}


def test_a_check_again_after_a_new_password_passes_an_intact_original(
    scene: BackupScene, tmp_path: Path
) -> None:
    folder = tmp_path / "place"
    place = _place(scene, folder, BackupPlaceKind.DISK)
    scene.world.service.back_up_media(scene.world.coordinator, scene.request(place))
    _new_password(scene)

    scene.world.service.back_up_media(
        scene.world.coordinator, scene.request(place, verify_again=True)
    )

    # The backup made before the new password keeps the older one (UC-15 V8.4).
    locked = [path for path in (folder / COORDINATORS_FOLDER).rglob("*") if path.is_file()]
    assert all(row.counts_as_verified for row in scene.copies())
    assert len(scene.copies()) == 3
    assert scene.world.cards()[0].backed_up
    assert len(locked) == 1


def test_a_disk_whose_folder_is_gone_is_named_not_connected(
    scene: BackupScene, tmp_path: Path
) -> None:
    folder = tmp_path / "place"
    place = _place(scene, folder, BackupPlaceKind.DISK)
    plan = scene.world.service.get_backup_plan(scene.world.coordinator, scene.request(place))
    shutil.rmtree(folder)

    problem = scene.world.service.get_destination_problem(
        scene.world.coordinator, scene.request(place)
    )

    assert plan.place.connected
    assert plan.place.free_space is not None
    assert plan.place.free_space > 0
    assert (problem.problem, problem.free) == (DestinationProblemKind.NOT_CONNECTED, 0)


@pytest.mark.parametrize("kind", list(BackupPlaceKind))
def test_a_restore_reads_both_parts_back_through_rclone(
    scene: BackupScene, tmp_path: Path, kind: BackupPlaceKind
) -> None:
    folder = tmp_path / "place"
    place = _place(scene, folder, kind)
    scene.world.service.back_up_media(scene.world.coordinator, scene.request(place))
    restore = RestoreScene(scene, place)
    # The photo turned out damaged after its import, whose own instant would date it (GF9).
    restore.world.shell.later()
    restore.set_state(GPS_PHOTO, FileState.UNREADABLE, "no se abre")
    gps = restore.medium(GPS_PHOTO)

    scene.world.service.restore_from_backup(scene.world.coordinator, restore.request(), PASSWORD)

    original = scene.world.store.read(gps)
    restored = scene.world.cloud.restored
    assert restored[gps, FolderKind.COORDINATORS_FOLDER] == original
    assert restored[gps, FolderKind.SHARED_FOLDER] == shared_copy_of(original)
    assert len(restored) == 4
    assert restore.row(GPS_PHOTO).file_state == FileState.AVAILABLE.value


def test_a_password_that_did_not_lock_the_original_finds_no_file(
    scene: BackupScene, tmp_path: Path
) -> None:
    place = _place(scene, tmp_path / "place", BackupPlaceKind.DISK)
    scene.world.service.back_up_media(scene.world.coordinator, scene.request(place))
    destination = scene.world.ports.destination
    gps = MediaId(uuid.UUID(_ids(scene)[GPS_PHOTO]))
    other = destination.keep_password("another invented phrase")

    locked = destination.read_file(place, gps, destination.keep_password(PASSWORD))

    assert locked == scene.world.store.read(gps)
    with pytest.raises(FileNotFoundError):
        destination.read_file(place, gps, other)
    with pytest.raises(FileNotFoundError):
        destination.read_file(place, MediaId(uuid.UUID(int=3)), None)


@pytest.mark.parametrize("kind", list(BackupPlaceKind))
def test_only_the_password_that_locked_the_originals_opens_the_coordinators_part(
    scene: BackupScene, tmp_path: Path, kind: BackupPlaceKind
) -> None:
    place = _place(scene, tmp_path / "place", kind)
    scene.world.service.back_up_media(scene.world.coordinator, scene.request(place))
    destination = scene.world.ports.destination

    assert destination.opens_coordinators_part(place, PASSWORD)
    assert not destination.opens_coordinators_part(place, "another invented phrase")


@pytest.mark.parametrize(
    "listing",
    ["place'", "coordinators'", ":crypt,"],
    ids=["the place", "the locked names", "the names that the password opens"],
)
def test_a_password_stays_unjudged_when_rclone_ends_during_one_of_the_three_listings(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, listing: str
) -> None:
    with (
        rclone_that_ends(tmp_path, monkeypatch) as (control, session),
        _scene_over(tmp_path, control) as scene,
    ):
        place = _place(scene, tmp_path / "place", BackupPlaceKind.DISK)
        scene.world.service.back_up_media(scene.world.coordinator, scene.request(place))
        destination = scene.world.ports.destination
        session.end_at(listing)

        with pytest.raises(CloudStoreUnreachableError):
            destination.opens_coordinators_part(place, "another invented phrase")

        # The next rclone lists the part, which the wrong password does not open.
        assert not destination.opens_coordinators_part(place, "another invented phrase")


def test_a_place_that_holds_no_locked_original_is_opened_by_any_password(
    scene: BackupScene, tmp_path: Path
) -> None:
    place = _place(scene, tmp_path / "place", BackupPlaceKind.DISK)
    destination = scene.world.ports.destination

    assert destination.opens_coordinators_part(place, "any invented phrase")


@pytest.mark.parametrize("password", [PASSWORD, "another invented phrase"])
def test_a_disk_whose_folder_is_gone_opens_no_part_under_any_password(
    scene: BackupScene, tmp_path: Path, password: str
) -> None:
    folder = tmp_path / "place"
    place = _place(scene, folder, BackupPlaceKind.DISK)
    scene.world.service.back_up_media(scene.world.coordinator, scene.request(place))
    shutil.rmtree(folder)
    destination = scene.world.ports.destination
    request = RestoreRequest(backup=place, deployment=None)

    with pytest.raises(ConnectionError):
        destination.opens_coordinators_part(place, password)
    with pytest.raises(ConnectionError):
        scene.world.service.get_restore_password_check(scene.world.coordinator, request, password)

    assert not destination.connected(place)


def test_checking_a_password_writes_nothing_on_the_place(
    scene: BackupScene, tmp_path: Path
) -> None:
    folder = tmp_path / "place"
    place = _place(scene, folder, BackupPlaceKind.DISK)
    scene.world.service.back_up_media(scene.world.coordinator, scene.request(place))
    before = sorted(str(path) for path in folder.rglob("*"))

    scene.world.ports.destination.opens_coordinators_part(place, "another invented phrase")

    assert sorted(str(path) for path in folder.rglob("*")) == before
