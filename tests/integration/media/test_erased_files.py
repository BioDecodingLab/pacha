"""The files of an erased photo leave every computer and the cloud store (UC-10 V7.2, D-956).

rclone treats a local folder as a remote, so the tests delete real files in the shared folder and
the coordinators' folder of their own. Every photo is invented.
"""

import dataclasses
from collections.abc import Iterator
from enum import Enum
from pathlib import Path, PurePosixPath

import pytest

from pacha.media import store_marks
from pacha.media.adapters import LocalMediaStore, recorded_paths
from pacha.media.backup_destination import MEDIA_FOLDER
from pacha.media.card_files import fingerprint_of
from pacha.media.cloud_store import RcloneCloudStore
from pacha.media.domain import CardMedium
from pacha.media.erased_files import ErasedFiles
from pacha.media.local_copy import stored_paths
from pacha.media.ports import CloudStore
from pacha.media.records import DISCARDED_CARD, RECORD_VERSION
from pacha.media.shared_copies import shared_copy_of
from pacha.media.store_check import StoreCheck
from pacha.media.store_rules import Finding, StoreProblem
from pacha.media.tables import CardMediumRow, MediaRow
from pacha.shared_kernel.dtos import MediaSelection, RestoreRequest
from pacha.shared_kernel.enumerations import (
    FileState,
    FolderKind,
    LostMediumSequenceDecision,
    TaskKind,
    TaskState,
)
from pacha.shared_kernel.files import to_column
from pacha.shared_kernel.identifiers import ComputerKeyId, MediaId
from pacha.shared_kernel.records import Record, Verdict, make_record
from pacha.synchronisation.adapters.rclone import RcloneControl
from tests.contract_bindings.media.backups import PASSWORD
from tests.support.backup_places import silent_rclone_control
from tests.support.bus import arrival
from tests.support.media import FakeComputers
from tests.support.media_upload import InlineApart
from tests.support.media_world import MediaWorld, jpeg, local
from tests.support.restores import GPS_PHOTO, RestoreScene, restore_scene_in
from tests.support.store_check import StoreScene, rclone_control, store_folders

SHARED, COORDINATORS = FolderKind.SHARED_FOLDER, FolderKind.COORDINATORS_FOLDER
OTHER_KEY = ComputerKeyId("d" * 64)


@pytest.fixture(scope="module")
def control(tmp_path_factory: pytest.TempPathFactory) -> Iterator[RcloneControl]:
    with rclone_control(tmp_path_factory.mktemp("rclone")) as daemon:
        yield daemon


@pytest.fixture
def folders(tmp_path: Path) -> dict[FolderKind, Path]:
    return store_folders(tmp_path)


@pytest.fixture
def restore(tmp_path: Path) -> Iterator[RestoreScene]:
    with restore_scene_in(tmp_path / "world") as made:
        yield made


def _store(
    control: RcloneControl, folders: dict[FolderKind, Path], world: MediaWorld
) -> RcloneCloudStore:
    roots = {kind: str(root) for kind, root in folders.items()}
    return RcloneCloudStore(control, roots, recorded_paths(world.own))


def _in_store(folders: dict[FolderKind, Path]) -> dict[FolderKind, set[str]]:
    return {
        kind: {
            path.relative_to(root / MEDIA_FOLDER).as_posix()
            for path in (root / MEDIA_FOLDER).rglob("*")
            if path.is_file()
        }
        for kind, root in folders.items()
    }


def _erase(scene: RestoreScene, medium: MediaId | None = None) -> Record:
    """Erase a medium with «Borrar el archivo», the photo with GPS when none is named."""
    world = scene.world
    media = frozenset({scene.medium(GPS_PHOTO) if medium is None else medium})
    selection = MediaSelection(media=media, card=None, deployment=None)
    world.service.change_file_state(
        world.coordinator, selection, FileState.ERASED, "pedido de la persona"
    )
    world.shell.later()
    return world.outbox.appended[-1]


def _receive(world: MediaWorld, record: Record, verdict: Verdict = Verdict.COUNTS) -> None:
    history = world.outbox.waiting.history
    history.land(arrival(record, len(history.arrivals) + 1, verdict))
    world.outbox.bus.catch_up()


def _remove(world: MediaWorld, store: RcloneCloudStore) -> bool:
    return ErasedFiles(world.own, world.ports).start(InlineApart(), lambda: store)


def _path_of(scene: RestoreScene, name: str = GPS_PHOTO) -> str:
    path = recorded_paths(scene.world.own)(scene.medium(name))
    assert path is not None, "the scene's import recorded a path for each of its media"
    return path.as_posix()


def _keeps(world: MediaWorld, medium: MediaId) -> bool:
    return bool(world.ports.store.held_among({medium}))


def test_an_erased_photo_leaves_the_store_with_both_copies_and_never_comes_back(
    control: RcloneControl, folders: dict[FolderKind, Path], restore: RestoreScene
) -> None:
    scene, medium = StoreScene.over(restore.world), restore.medium(GPS_PHOTO)
    restore.back_up()
    store = _store(control, folders, scene.world)
    scene.upload(store)
    scene.record_whole()
    before = _in_store(folders)
    _receive(scene.world, _erase(restore))

    started = _remove(scene.world, store)

    after = _in_store(folders)
    path = _path_of(restore)
    assert started
    assert before[COORDINATORS] - after[COORDINATORS] == {path}
    assert before[SHARED] - after[SHARED] == {path}
    assert not _keeps(scene.world, medium)
    # Neither the check nor a restore of the backup brings the file back or reports it missing.
    ports = dataclasses.replace(scene.world.ports, cloud=store)
    report = StoreCheck(scene.world.own, ports, store, scene.in_store, scene.notices).run()
    assert report is not None
    assert (report.removed, scene.findings()) == ((), [])
    scene.world.service.restore_from_backup(
        scene.world.coordinator, RestoreRequest(backup=restore.place, deployment=None), PASSWORD
    )
    assert (medium, SHARED) not in scene.world.cloud.restored
    assert (medium, COORDINATORS) not in scene.world.cloud.restored
    assert not _remove(scene.world, store), "the store's files went once"


def test_another_computer_drops_its_own_copy_and_leaves_the_store_to_the_signer(
    control: RcloneControl, folders: dict[FolderKind, Path], restore: RestoreScene, tmp_path: Path
) -> None:
    medium = restore.medium(GPS_PHOTO)
    with MediaWorld.open(tmp_path / "second", key=OTHER_KEY) as second:
        for record in restore.world.outbox.appended:
            _receive(second, record)
        # A coordinator works there too, so only the erasure's key leaves the store to its signer.
        computers = second.ports.computers
        assert isinstance(computers, FakeComputers)
        computers.people[OTHER_KEY] = second.coordinator
        second.store.copies.update(restore.world.store.copies)
        assert _keeps(second, medium)
        store = _store(control, folders, restore.world)
        StoreScene.over(restore.world).upload(store)
        before = _in_store(folders)
        _receive(second, _erase(restore))

        started = _remove(second, store)

        assert not started
        assert not _keeps(second, medium)
        assert _in_store(folders) == before
        assert second.ports.store.held_among({restore.medium("IMG_0001.JPG")})


@pytest.mark.parametrize("refused", [False, True], ids=["still waits", "signed without the role"])
def test_an_erasure_that_does_not_count_deletes_nothing(
    control: RcloneControl, folders: dict[FolderKind, Path], restore: RestoreScene, *, refused: bool
) -> None:
    # The arrival check refuses an erasure that a person without the role signed with an altered
    # program (QA-5, D-190), so no file goes before the check passed the act (D-896).
    store = _store(control, folders, restore.world)
    StoreScene.over(restore.world).upload(store)
    before = _in_store(folders)
    erasure = _erase(restore)
    if refused:
        _receive(restore.world, erasure, Verdict.NOT_COUNTED)

    started = _remove(restore.world, store)

    assert not started
    assert _keeps(restore.world, restore.medium(GPS_PHOTO))
    assert _in_store(folders) == before
    state = FileState(restore.row(GPS_PHOTO).file_state)
    assert state is (FileState.AVAILABLE if refused else FileState.ERASED)


def test_a_removal_that_the_silent_store_missed_happens_after_the_next_exchange(
    control: RcloneControl, folders: dict[FolderKind, Path], restore: RestoreScene
) -> None:
    store = _store(control, folders, restore.world)
    StoreScene.over(restore.world).upload(store)
    path = _path_of(restore)
    _receive(restore.world, _erase(restore))
    _remove(restore.world, _store(silent_rclone_control(), folders, restore.world))
    assert path in _in_store(folders)[SHARED]

    _remove(restore.world, store)

    assert path not in _in_store(folders)[SHARED] | _in_store(folders)[COORDINATORS]


class _Second(Enum):
    """What the laptop's import of a card folder brought at the path of an earlier photo."""

    WHOLE = "another photo, which went up over the earlier one"
    WITHOUT_GPS = "another photo, which carries no GPS and has not gone up yet"
    DAMAGED = "a damaged photo, which never went up"
    LOST = "a damaged photo, which the coordinator then marked lost"
    COPY_FAILED = "a photo whose copy failed its check, so it never went up"


@dataclasses.dataclass(frozen=True)
class _OnePath:
    """Two photos that two computers recorded at one path, the first of them with GPS.

    Attributes:
        path: The path.
        media: The first photo and the second one.
        contents: The bytes of each, in the same order.
    """

    path: str
    media: tuple[MediaId, MediaId]
    contents: tuple[bytes, bytes]


def _import_twice(restore: RestoreScene, store: CloudStore, second: _Second) -> _OnePath:
    """Import a card and send it up, then let a laptop import one photo at the path of another."""
    world, path = restore.world, _path_of(restore)
    scene = StoreScene.over(world)
    scene.upload(store)
    whole = jpeg(local(2025, 10, 5, 10, 2), gps=second is not _Second.WITHOUT_GPS)
    content = whole[: len(whole) // 2] if second in {_Second.DAMAGED, _Second.LOST} else whole
    if second is _Second.COPY_FAILED:
        world.store.spoiled.add(path.split("/", maxsplit=1)[1])
    first, medium = restore.medium(GPS_PHOTO), _import_over(world, path, content)
    if second is _Second.WHOLE:
        _upload(store, medium, content)
    if second is _Second.LOST:
        decision = LostMediumSequenceDecision.ANNOTATE_FROM_REMAINING_MEDIA
        world.service.mark_medium_lost(world.coordinator, medium, "sin otra copia", decision)
        world.shell.later()
    return _OnePath(path, (first, medium), (scene.files[GPS_PHOTO], content))


def _import_over(world: MediaWorld, path: str, content: bytes) -> MediaId:
    """Let a laptop import another photo at a path before it receives this computer's records.

    Each import takes a path that is free among the media that its own computer knows (MR9), so
    only an import that misses the first one's records puts two photos at one path.
    """
    card, file = path.split("/", maxsplit=1)
    with MediaWorld.open(world.folder / "laptop", key=OTHER_KEY) as laptop:
        laptop.source.add_card(f"/cards/{card}", {file: content})
        laptop.store.spoiled |= world.store.spoiled
        laptop.import_card(f"/cards/{card}")
        for record in laptop.outbox.appended:
            _receive(world, record)
    # This computer's download of the photo replaces the file that lay at the path.
    world.store.copies[PurePosixPath(path)] = content
    return CardMedium.id_of(fingerprint_of(content))


def _upload(store: CloudStore, medium: MediaId, content: bytes) -> None:
    """Put the original and the members' copy of a photo with GPS where its upload puts them."""
    members = shared_copy_of(content)
    assert members is not None, "a photo with GPS has a members' copy"
    assert store.restore_file(medium, content, COORDINATORS)
    assert store.restore_file(medium, members, SHARED)


_ERASED_ONE_THERE = pytest.mark.parametrize(
    ("second", "erased"),
    [(_Second.WHOLE, 1), (_Second.DAMAGED, 0), (_Second.LOST, 0), (_Second.COPY_FAILED, 0)],
    ids=lambda value: value.name.lower() if isinstance(value, _Second) else f"erases photo {value}",
)
"""Which of two photos at one path the coordinator erases, so that the store holds its files."""


@_ERASED_ONE_THERE
def test_an_erased_photo_leaves_the_path_that_a_photo_in_use_has_too(
    control: RcloneControl,
    folders: dict[FolderKind, Path],
    restore: RestoreScene,
    second: _Second,
    erased: int,
) -> None:
    # The original holds the exact position, and every member opens the other file (D-861, D-956).
    store = _store(control, folders, restore.world)
    photos = _import_twice(restore, store, second)
    assert all(photos.path in held for held in _in_store(folders).values())
    _receive(restore.world, _erase(restore, photos.media[erased]))
    # A store that does not answer gives no SHA-256, so the files stay owed until it does.
    _remove(restore.world, _store(silent_rclone_control(), folders, restore.world))
    assert all(photos.path in held for held in _in_store(folders).values())

    _remove(restore.world, store)

    assert not any(photos.path in held for held in _in_store(folders).values())
    assert not _remove(restore.world, store), "the store's files went once"


def test_an_erased_photo_that_never_went_up_owes_nothing_at_the_path_of_a_photo_in_use(
    control: RcloneControl, folders: dict[FolderKind, Path], restore: RestoreScene
) -> None:
    # Neither photo went up to the store that rclone reaches, so it holds no file at their path.
    world, store = restore.world, _store(control, folders, restore.world)
    photos = _import_twice(restore, world.cloud, _Second.WHOLE)
    _receive(world, _erase(restore, photos.media[0]))

    _remove(world, store)

    removals = [task.state for task in world.tasks() if task.kind is TaskKind.FILE_ERASURE]
    assert removals == [TaskState.FINISHED]
    assert not _remove(world, store), "a file that never went up is no file that stays"


def test_an_erased_photo_whose_import_was_cancelled_stays_erased_and_owes_the_store_nothing(
    control: RcloneControl, folders: dict[FolderKind, Path], restore: RestoreScene
) -> None:
    # Another computer cancels the import whose records arrived here before. The erasure keeps the
    # photo's row when the discarded card arrives, also after the grouping put the photo in
    # another photo's sequence, so no later import copies the file (UC-14 E16.1, UC-10 V7.2).
    world, store = restore.world, _store(control, folders, restore.world)
    StoreScene.over(world)
    [card], imported = world.cards(), list(world.outbox.appended)
    _receive(world, _erase(restore, restore.medium("IMG_0002.JPG")))
    discarded = make_record(
        world.shell.clock,
        record_type=DISCARDED_CARD,
        version=RECORD_VERSION,
        author=world.coordinator,
        key=OTHER_KEY,
        body={"card": card.id, "records": [str(record.identifier) for record in imported]},
    )
    _receive(world, discarded)
    assert {name: row.file_state for name, row in world.media_by_name().items()} == {
        "IMG_0002.JPG": FileState.ERASED.value
    }

    started = _remove(world, store)

    removals = [task.state for task in world.tasks() if task.kind is TaskKind.FILE_ERASURE]
    assert (started, removals) == (True, [TaskState.FINISHED])
    assert not _remove(world, store), "the next exchange would list the removal again"


def test_a_photo_that_goes_up_between_two_deletions_keeps_its_files(
    control: RcloneControl,
    folders: dict[FolderKind, Path],
    restore: RestoreScene,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # The removal of a card takes minutes, and an import and its upload go on beside it (SC25).
    world, store = restore.world, _store(control, folders, restore.world)
    StoreScene.over(world).upload(store)
    names = ("IMG_0001.JPG", GPS_PHOTO)
    paths, media = {_path_of(restore, n) for n in names}, [restore.medium(n) for n in names]
    for medium in media:
        _receive(world, _erase(restore, medium))
    content = jpeg(local(2025, 10, 5, 11, 0), gps=True)
    delete_file, went_up = store.delete_file, list[str]()

    def delete_then_upload(folder: FolderKind, name: str) -> None:
        delete_file(folder, name)
        if not went_up:
            went_up.extend(paths - {name})
            _upload(store, _import_over(world, went_up[0], content), content)

    monkeypatch.setattr(store, "delete_file", delete_then_upload)

    _remove(world, store)

    kept = {kind: (root / MEDIA_FOLDER / went_up[0]) for kind, root in folders.items()}
    assert kept[COORDINATORS].read_bytes() == content
    assert kept[SHARED].read_bytes() == shared_copy_of(content)
    assert not any((paths - set(went_up)) & held for held in _in_store(folders).values())
    assert not _remove(world, store), "both erased photos left the store"


@_ERASED_ONE_THERE
def test_the_check_deletes_an_erased_photo_that_came_back_to_the_path_of_one_in_use(
    control: RcloneControl,
    folders: dict[FolderKind, Path],
    restore: RestoreScene,
    second: _Second,
    erased: int,
) -> None:
    store, world = _store(control, folders, restore.world), restore.world
    photos = _import_twice(restore, store, second)
    medium = photos.media[erased]
    _receive(world, _erase(restore, medium))
    _remove(world, store)
    _upload(store, medium, photos.contents[erased])
    scene = StoreScene.over(world)
    ports = dataclasses.replace(world.ports, cloud=store)

    report = StoreCheck(world.own, ports, store, scene.in_store, scene.notices).run()

    assert report is not None
    assert {(found.folder, found.medium) for found in report.removed} == {
        (COORDINATORS, medium),
        (SHARED, medium),
    }
    assert not any(photos.path in held for held in _in_store(folders).values())


@pytest.mark.parametrize("altered", [False, True], ids=["whole", "altered"])
def test_the_files_of_a_photo_in_use_stay_when_the_earlier_photo_of_their_path_is_erased(
    control: RcloneControl,
    folders: dict[FolderKind, Path],
    restore: RestoreScene,
    *,
    altered: bool,
) -> None:
    store = _store(control, folders, restore.world)
    photos = _import_twice(restore, store, _Second.WHOLE)
    places = [root / MEDIA_FOLDER / photos.path for root in folders.values()]
    if altered:
        # The check tells the coordinator of this file, and she restores the photo (UC-10 E20.1).
        for place in places:
            place.write_bytes(b"a puma from elsewhere")
    before = [place.read_bytes() for place in places]
    _receive(restore.world, _erase(restore, photos.media[0]))

    _remove(restore.world, store)

    assert [place.read_bytes() for place in places] == before


class _Copy(Enum):
    """Whose bytes a computer holds at the path of two photos, the first of them erased."""

    ORIGINAL = "the original of the erased photo, as a coordinator's computer holds it"
    MEMBERS_COPY = "its members' copy, as an annotator's laptop downloaded it"
    IN_USE = "the photo in use, perhaps its only copy while its card has not gone up"
    ALTERED = "a file that fits neither photo"


@pytest.mark.parametrize(
    ("second", "held", "stays"),
    [
        (_Second.WHOLE, _Copy.ORIGINAL, False),
        (_Second.WHOLE, _Copy.MEMBERS_COPY, False),
        (_Second.WHOLE, _Copy.IN_USE, True),
        (_Second.WITHOUT_GPS, _Copy.IN_USE, True),
        (_Second.WHOLE, _Copy.ALTERED, True),
    ],
)
def test_a_computer_deletes_the_copy_of_an_erased_photo_and_never_that_of_one_in_use(
    restore: RestoreScene, tmp_path: Path, second: _Second, held: _Copy, *, stays: bool
) -> None:
    world = restore.world
    photos = _import_twice(restore, world.cloud, second)
    members = shared_copy_of(photos.contents[0])
    assert members is not None, "a photo with GPS has a members' copy"
    content = {
        _Copy.ORIGINAL: photos.contents[0],
        _Copy.MEMBERS_COPY: members,
        _Copy.IN_USE: photos.contents[1],
        _Copy.ALTERED: b"a puma from elsewhere",
    }[held]
    local_store = LocalMediaStore(tmp_path / "local media", stored_paths(world.own))
    local_store.receive_file(photos.media[0], content)
    _receive(world, _erase(restore, photos.media[0]))

    dropped = ErasedFiles(
        world.own, dataclasses.replace(world.ports, store=local_store)
    ).drop_local_copies()

    assert dropped == (0 if stays else 1)
    assert bool(local_store.held_among({photos.media[1]})) is stays


def test_a_copy_that_stays_at_a_shared_path_is_read_once_and_leaves_with_its_own_photo(
    restore: RestoreScene, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The core's thread reads the copy, and a card may hold 3,000 such photos (D-1059).
    world, read = restore.world, list[MediaId]()
    photos = _import_twice(restore, world.cloud, _Second.WHOLE)
    read_copy = world.store.read

    def counted(medium: MediaId) -> bytes:
        read.append(medium)
        return read_copy(medium)

    monkeypatch.setattr(world.store, "read", counted)
    erased_files = ErasedFiles(world.own, world.ports)
    _receive(world, _erase(restore, photos.media[0]))
    assert (erased_files.drop_local_copies(), erased_files.drop_local_copies()) == (0, 0)
    assert read == [photos.media[0]]
    _receive(world, _erase(restore, photos.media[1]))

    dropped = erased_files.drop_local_copies()

    assert dropped == 1
    assert not world.store.held_among(set(photos.media))
    assert read == [photos.media[0]], "no photo in use has the path by now, so no copy is read"


@dataclasses.dataclass(frozen=True)
class _InUse:
    """What a photo in use at the path of an erased one is, which tells where its files lie."""

    gps: bool = False
    state: FileState = FileState.AVAILABLE
    marked: bool = False

    def take_path(self, world: MediaWorld, medium: MediaId, path: str) -> None:
        """Give a medium the path, as a second import with the same card folder and name does."""
        with world.own.transaction():
            CardMediumRow.update(store_path=path, carries_gps=self.gps).where(
                CardMediumRow.id == str(medium)
            ).execute()
            MediaRow.update(file_state=self.state.value).where(MediaRow.id == str(medium)).execute()
            if self.marked:
                finding = Finding(StoreProblem.ALTERED, COORDINATORS, path, medium)
                found_at = str(to_column(world.shell.clock.now()))
                store_marks.write_finding(
                    str(medium), finding, found_at, removed=False, by_download=False
                )


@pytest.mark.parametrize(
    ("in_use", "stays"),
    [
        (_InUse(), False),
        (_InUse(gps=True), True),
        (_InUse(state=FileState.RETAINED), True),
        (_InUse(state=FileState.RETAINED, marked=True), True),
    ],
    ids=["without GPS", "with GPS", "retained", "retained and marked by the check"],
)
def test_an_altered_original_of_an_erased_photo_leaves_unless_the_photo_in_use_has_one_there(
    control: RcloneControl,
    folders: dict[FolderKind, Path],
    restore: RestoreScene,
    *,
    in_use: _InUse,
    stays: bool,
) -> None:
    # Only a photo with GPS or a retained one has a file in the coordinators' folder, so any file
    # there belongs to the erased photo alone otherwise, whatever its SHA-256 (SC24).
    store, world, path = _store(control, folders, restore.world), restore.world, _path_of(restore)
    scene = StoreScene.over(world)
    scene.upload(store)
    (folders[SHARED] / MEDIA_FOLDER / path).write_bytes(scene.files["IMG_0001.JPG"])
    (folders[COORDINATORS] / MEDIA_FOLDER / path).write_bytes(b"an altered original")
    _receive(world, _erase(restore))
    in_use.take_path(world, restore.medium("IMG_0001.JPG"), path)

    _remove(world, store)

    after = _in_store(folders)
    assert path in after[SHARED]
    assert (path in after[COORDINATORS]) is stays
    assert not _remove(world, store), "the erased photo owes the store nothing more"
