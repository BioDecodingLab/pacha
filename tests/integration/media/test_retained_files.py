"""The move of a file marked «retener» to the coordinators' folder (UC-10 V7.2, D-956).

Each test acts on one imported card of invented photos, whose files lie in a fake cloud store.
The photo ``IMG_0003.JPG`` carries GPS, so its original lies in the coordinators' folder and its
copy without tags in the shared one.
"""

import contextlib
import dataclasses
import hashlib
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from pacha.media.retained_files import RetainedFiles
from pacha.media.shared_copies import shared_copy_of
from pacha.media.tables import CardMediumRow, FileStateChangeRow, RowRecordRow
from pacha.shared_kernel.dtos import MediaSelection
from pacha.shared_kernel.enumerations import FileState, FolderKind, Role
from pacha.shared_kernel.file_standing import NamedAct
from pacha.shared_kernel.files import Module, to_column
from pacha.shared_kernel.identifiers import CardId, MediaId, RecordId
from pacha.shared_kernel.records import Record, Verdict
from pacha.shared_kernel.views import MediaView, OwnerFile
from pacha.shared_kernel.work import WorkApart
from pacha.synchronisation.card_changes import ChangedCards
from pacha.synchronisation.failed_uploads import FailedUploads
from pacha.synchronisation.media_upload import MediaUpload, UploadParts
from pacha.synchronisation.tables import open_own_file
from tests.support.bus import arrival
from tests.support.clock import FakeClock
from tests.support.media_downloads import SignedInReach
from tests.support.media_exchange import LAPTOP_KEY, TwoComputers
from tests.support.media_upload import (
    FOLDERS,
    CardRecords,
    InlineApart,
    KeptFailureReports,
    StoreHashes,
    UploadWork,
)
from tests.support.media_world import MediaWorld, jpeg, local
from tests.support.restores import GPS_PHOTO, RestoreScene, restore_scene_in
from tests.support.store_check import StoreScene
from tests.support.synchronisation import FakeCloudStore

_PLAIN = "IMG_0002.JPG"
_SHARED = FolderKind.SHARED_FOLDER
_COORDINATORS = FolderKind.COORDINATORS_FOLDER


class _Running(InlineApart):
    """Runs apart whose move of an earlier call is still going on."""

    def runs(self, name: str) -> bool:
        del name
        return True


@pytest.fixture
def scene(tmp_path: Path) -> Iterator[StoreScene]:
    with restore_scene_in(tmp_path) as made:
        yield _over(made)


def _over(restore: RestoreScene) -> StoreScene:
    store = StoreScene.over(restore.world)
    store.upload()
    store.record_whole()
    return store


def _receive(world: MediaWorld, record: Record, verdict: Verdict = Verdict.COUNTS) -> None:
    history = world.outbox.waiting.history
    history.land(arrival(record, len(history.arrivals) + 1, verdict))
    world.outbox.bus.catch_up()


def _act(scene: StoreScene, name: str, state: FileState) -> None:
    world = scene.world
    selection = MediaSelection(media=frozenset({scene.medium(name)}), card=None, deployment=None)
    world.service.change_file_state(world.coordinator, selection, state, "orden de un juez")
    world.shell.later()


def _retain(scene: StoreScene, name: str, *, arrived: bool = True) -> None:
    world = scene.world
    _act(scene, name, FileState.RETAINED)
    if arrived:
        _receive(world, world.outbox.appended[-1])


def _start(mover: RetainedFiles, world: MediaWorld, apart: WorkApart | None = None) -> bool:
    reach = SignedInReach(world.cloud)
    return mover.start(apart or InlineApart(), reach, lambda: world.cloud)


def _move(scene: StoreScene) -> bool:
    world = scene.world
    return _start(RetainedFiles(world.own, world.ports), world)


def _share_the_path(world: MediaWorld, medium: MediaId, other: MediaId) -> None:
    """Give the other medium the path of the first, as a second import of the folder does."""
    with world.own.transaction():
        path = CardMediumRow.get_by_id(str(medium)).store_path
        # pylint: disable-next=no-value-for-parameter  # Pylint cannot infer Peewee's query classes.
        CardMediumRow.update(store_path=path).where(CardMediumRow.id == str(other)).execute()


def _change(world: MediaWorld, medium: MediaId, state: FileState, act: NamedAct | None) -> None:
    """Keep a counted change of a medium's file, as the handler of its record does."""
    now = to_column(world.shell.clock.now())
    with world.own.bound():
        # pylint: disable-next=no-value-for-parameter  # Pylint cannot infer Peewee's query classes.
        FileStateChangeRow.insert(
            record=str(uuid.uuid4()),
            media=str(medium),
            file_state=state.value,
            file_state_since=now,
            changed_at=now,
            is_import=False,
            computer=str(world.ports.key),
            counts=True,
            act=None if act is None else act.value,
        ).execute()


def _lies(world: MediaWorld, medium: MediaId) -> set[FolderKind]:
    return {folder for found, folder in world.cloud.restored if found == medium}


def test_the_signer_copies_a_retained_file_and_removes_the_shared_one(scene: StoreScene) -> None:
    medium = scene.medium(_PLAIN)
    _retain(scene, _PLAIN)

    started = _move(scene)

    assert started
    assert _lies(scene.world, medium) == {_COORDINATORS}
    assert scene.world.ports.store.held_among({medium}), "a coordinator keeps her copy"


def test_an_original_in_the_coordinators_folder_stays_and_its_shared_copy_leaves(
    scene: StoreScene,
) -> None:
    medium = scene.medium(GPS_PHOTO)
    original = scene.world.cloud.restored[medium, _COORDINATORS]
    scene.world.cloud.written.clear()
    _retain(scene, GPS_PHOTO)

    _move(scene)

    assert _lies(scene.world, medium) == {_COORDINATORS}
    assert scene.world.cloud.restored[medium, _COORDINATORS] == original
    assert scene.world.cloud.written == []


def test_a_stop_between_the_copy_and_the_removal_loses_no_file(scene: StoreScene) -> None:
    medium = scene.medium(_PLAIN)
    _retain(scene, _PLAIN)
    scene.world.cloud.refuses_deletes = True

    _move(scene)
    stopped = _lies(scene.world, medium)
    scene.world.cloud.refuses_deletes = False
    _move(scene)

    assert stopped == {_SHARED, _COORDINATORS}
    assert _lies(scene.world, medium) == {_COORDINATORS}


def test_a_copy_whose_fingerprint_differs_keeps_the_shared_file(
    scene: StoreScene, caplog: pytest.LogCaptureFixture
) -> None:
    medium = scene.medium(_PLAIN)
    _retain(scene, _PLAIN)
    scene.world.cloud.refusing.add(medium)

    _move(scene)

    assert _SHARED in _lies(scene.world, medium)
    assert scene.world.cloud.deleted == []
    assert "its copy failed the check" in caplog.text


@pytest.mark.parametrize("failing", ["the deletion", "the copy"])
def test_a_move_that_failed_runs_again_at_the_next_call(scene: StoreScene, failing: str) -> None:
    medium = scene.medium(_PLAIN)
    _retain(scene, _PLAIN)
    world = scene.world
    mover = RetainedFiles(world.own, world.ports)
    if failing == "the deletion":
        world.cloud.refuses_deletes = True
    else:
        world.cloud.refusing.add(medium)
    _start(mover, world)
    world.cloud.refuses_deletes = False
    world.cloud.refusing.clear()

    _start(mover, world)

    assert _lies(world, medium) == {_COORDINATORS}


@pytest.mark.parametrize("error", [ConnectionError, OSError])
def test_a_file_that_the_store_refuses_does_not_hold_back_the_next_one(
    scene: StoreScene, monkeypatch: pytest.MonkeyPatch, error: type[OSError]
) -> None:
    first, second = sorted((scene.medium(_PLAIN), scene.medium(GPS_PHOTO)), key=str)
    _retain(scene, _PLAIN)
    _retain(scene, GPS_PHOTO)
    asked = scene.world.cloud.hash_of

    def refuse_the_first(medium: MediaId, folder: FolderKind) -> str:
        if medium == first:
            message = "the store refuses the file"
            raise error(message)
        return asked(medium, folder)

    monkeypatch.setattr(scene.world.cloud, "hash_of", refuse_the_first)

    _move(scene)

    assert _SHARED in _lies(scene.world, first)
    assert _lies(scene.world, second) == {_COORDINATORS}


def test_a_damaged_file_in_the_coordinators_folder_gives_way_to_the_shared_original(
    scene: StoreScene,
) -> None:
    medium = scene.medium(_PLAIN)
    original = scene.world.cloud.restored[medium, _SHARED]
    scene.world.cloud.restored[medium, _COORDINATORS] = b"cut short"
    scene.world.ports.store.remove_file(medium)
    _retain(scene, _PLAIN)

    _move(scene)

    assert _lies(scene.world, medium) == {_COORDINATORS}
    assert scene.world.cloud.restored[medium, _COORDINATORS] == original


@pytest.mark.parametrize(("erased", "written"), [(False, False), (True, True)])
def test_the_move_writes_over_no_file_of_another_medium_in_use(
    scene: StoreScene, caplog: pytest.LogCaptureFixture, *, erased: bool, written: bool
) -> None:
    medium, other = scene.medium(_PLAIN), scene.medium(GPS_PHOTO)
    cloud = scene.world.cloud
    theirs = cloud.restored[other, _COORDINATORS]
    _retain(scene, _PLAIN)
    # The path is shared after the mark, whose arrival writes the rows again from the records.
    _share_the_path(scene.world, medium, other)
    # The fake keys its files by medium and lists them by path, so the one file of each folder
    # at the shared path is kept under this medium.
    cloud.restored[medium, _COORDINATORS] = theirs
    del cloud.restored[other, _COORDINATORS], cloud.restored[other, _SHARED]
    if erased:
        _change(scene.world, other, FileState.ERASED, None)

    _move(scene)

    assert (cloud.restored[medium, _COORDINATORS] != theirs) is written
    assert (_SHARED in _lies(scene.world, medium)) is not written
    assert ("another medium's file is in its way" in caplog.text) is not written


def test_a_shared_file_that_is_not_the_retained_one_stays(scene: StoreScene) -> None:
    medium = scene.medium(_PLAIN)
    original = scene.world.cloud.restored[medium, _SHARED]
    scene.world.cloud.restored[medium, _COORDINATORS] = original
    scene.spoil(_PLAIN, _SHARED)
    _retain(scene, _PLAIN)

    _move(scene)

    assert _lies(scene.world, medium) == {_SHARED, _COORDINATORS}


def test_a_file_that_never_went_up_reaches_the_coordinators_from_the_signer_s_store(
    scene: StoreScene,
) -> None:
    medium = scene.medium(_PLAIN)
    scene.world.cloud.restored.pop((medium, _SHARED))
    scene.world.cloud.files.pop(medium, None)
    _retain(scene, _PLAIN)

    _move(scene)

    assert _lies(scene.world, medium) == {_COORDINATORS}


def test_a_mark_that_waits_for_its_arrival_check_moves_nothing(scene: StoreScene) -> None:
    medium = scene.medium(_PLAIN)
    _retain(scene, _PLAIN, arrived=False)

    started = _move(scene)

    assert not started
    assert _lies(scene.world, medium) == {_SHARED}


def test_a_later_record_that_names_another_act_is_no_mark(scene: StoreScene) -> None:
    # A repair of a retained file writes its record with the state that the file has.
    _change(scene.world, scene.medium(_PLAIN), FileState.RETAINED, NamedAct.SEQUENCE_TO_REPAIR)

    assert not _move(scene)


def test_only_the_computer_that_signed_the_mark_moves_the_file(scene: StoreScene) -> None:
    medium = scene.medium(_PLAIN)
    _retain(scene, _PLAIN)
    world = scene.world
    another = dataclasses.replace(world.ports, key=LAPTOP_KEY)
    scene.computers.people[LAPTOP_KEY] = world.coordinator

    started = _start(RetainedFiles(world.own, another), world)

    assert not started
    assert _lies(world, medium) == {_SHARED}


def test_a_file_already_moved_is_not_asked_for_again(scene: StoreScene) -> None:
    world = scene.world
    _retain(scene, _PLAIN)
    mover = RetainedFiles(world.own, world.ports)
    _start(mover, world)

    assert not _start(mover, world)


def test_a_move_that_still_runs_starts_no_second_one(scene: StoreScene) -> None:
    _retain(scene, _PLAIN)
    world = scene.world

    started = _start(RetainedFiles(world.own, world.ports), world, _Running())

    assert not started
    assert _lies(world, scene.medium(_PLAIN)) == {_SHARED}


def test_a_computer_that_reaches_no_store_moves_nothing_yet(scene: StoreScene) -> None:
    _retain(scene, _PLAIN)
    world = scene.world
    reach = SignedInReach(world.cloud, signed_in=False)

    started = RetainedFiles(world.own, world.ports).start(InlineApart(), reach, lambda: world.cloud)

    assert not started
    assert _lies(world, scene.medium(_PLAIN)) == {_SHARED}


def test_a_shared_copy_without_tags_never_stands_in_for_the_original(scene: StoreScene) -> None:
    medium = scene.medium(GPS_PHOTO)
    original = scene.world.cloud.restored.pop((medium, _COORDINATORS))
    _retain(scene, GPS_PHOTO)

    _move(scene)

    assert scene.world.cloud.restored[medium, _COORDINATORS] == original
    assert _lies(scene.world, medium) == {_COORDINATORS}


def test_a_computer_that_holds_no_original_keeps_the_shared_copy(
    scene: StoreScene, caplog: pytest.LogCaptureFixture
) -> None:
    medium = scene.medium(GPS_PHOTO)
    scene.world.cloud.restored.pop((medium, _COORDINATORS))
    scene.world.ports.store.remove_file(medium)
    _retain(scene, GPS_PHOTO)

    _move(scene)

    assert _lies(scene.world, medium) == {_SHARED}
    assert "no copy of its original is in reach" in caplog.text
    assert "IMG_" not in caplog.text


def test_the_signer_takes_the_file_once_the_importing_computer_sent_it(scene: StoreScene) -> None:
    # The file waits for its upload, and this computer holds no copy of it.
    medium = scene.medium(_PLAIN)
    original = scene.world.cloud.restored.pop((medium, _SHARED))
    scene.world.ports.store.remove_file(medium)
    _retain(scene, _PLAIN)
    world = scene.world
    mover = RetainedFiles(world.own, world.ports)
    _start(mover, world)
    nothing = _lies(world, medium)
    # The importing computer's upload sends the original to the coordinators' folder alone.
    world.cloud.restored[medium, _COORDINATORS] = original

    _start(mover, world)

    scene.check.run()
    assert nothing == set()
    assert _lies(world, medium) == {_COORDINATORS}
    assert scene.findings() == []


@pytest.mark.parametrize(
    ("other_state", "at_the_path", "stays"),
    [
        (None, "the other's", True),
        (None, "its own", False),
        (FileState.ERASED, "the other's", False),
        (FileState.RETAINED, "the other's", False),
    ],
)
def test_a_member_deletes_no_copy_of_another_medium_in_use(
    scene: StoreScene, other_state: FileState | None, at_the_path: str, *, stays: bool
) -> None:
    medium, other = scene.medium(_PLAIN), scene.medium(GPS_PHOTO)
    store = scene.world.ports.store
    theirs = store.read(other)
    _retain(scene, _PLAIN)
    _share_the_path(scene.world, medium, other)
    if at_the_path == "the other's":
        store.receive_file(medium, theirs)
    if other_state is not None:
        _change(scene.world, other, other_state, None)
    scene.hold_roles(Role.ANNOTATOR)

    _move(scene)

    assert bool(store.held_among({medium})) is stays


def test_a_copy_of_another_medium_at_the_path_is_read_once_a_session(
    scene: StoreScene, monkeypatch: pytest.MonkeyPatch
) -> None:
    medium, other = scene.medium(_PLAIN), scene.medium(GPS_PHOTO)
    store = scene.world.ports.store
    theirs = store.read(other)
    _retain(scene, _PLAIN)
    _share_the_path(scene.world, medium, other)
    store.receive_file(medium, theirs)
    scene.hold_roles(Role.ANNOTATOR)
    reads: list[MediaId] = []
    asked = store.read

    def counted(wanted: MediaId) -> bytes:
        reads.append(wanted)
        return asked(wanted)

    monkeypatch.setattr(store, "read", counted)
    mover = RetainedFiles(scene.world.own, scene.world.ports)

    _start(mover, scene.world)
    _start(mover, scene.world)

    assert reads == [medium]


def test_a_copy_that_the_system_refuses_to_delete_stays_and_the_next_one_goes(
    scene: StoreScene, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    media = {scene.medium(_PLAIN), scene.medium(GPS_PHOTO)}
    _retain(scene, _PLAIN)
    _retain(scene, GPS_PHOTO)
    scene.hold_roles(Role.ANNOTATOR)
    store = scene.world.ports.store
    remove = store.remove_file
    refused: list[MediaId] = []

    def refuse_the_first_asked(medium: MediaId) -> None:
        if not refused:
            refused.append(medium)
            message = "another program holds the file open"
            raise PermissionError(message)
        remove(medium)

    monkeypatch.setattr(store, "remove_file", refuse_the_first_asked)

    _move(scene)

    assert store.held_among(media) == set(refused)
    assert "a copy of a retained file stays here: PermissionError" in caplog.text
    assert "IMG_" not in caplog.text


@pytest.mark.parametrize("state", [FileState.AVAILABLE, FileState.ERASED, FileState.RETAINED])
def test_no_act_undoes_the_mark(scene: StoreScene, state: FileState) -> None:
    _retain(scene, _PLAIN)

    with pytest.raises(ValueError, match="no file goes from retained"):
        _act(scene, _PLAIN, state)


def test_a_file_in_papelera_takes_no_mark(scene: StoreScene) -> None:
    _act(scene, _PLAIN, FileState.IN_THE_RECYCLE_BIN)
    _receive(scene.world, scene.world.outbox.appended[-1])

    with pytest.raises(ValueError, match="no file goes from in the recycle bin"):
        _act(scene, _PLAIN, FileState.RETAINED)


def test_a_computer_without_the_coordinator_role_keeps_no_copy(scene: StoreScene) -> None:
    medium, other = scene.medium(_PLAIN), scene.medium(GPS_PHOTO)
    _retain(scene, _PLAIN)
    scene.hold_roles(Role.ANNOTATOR)

    _move(scene)

    store = scene.world.ports.store
    assert not store.held_among({medium})
    assert store.held_among({other}), "a file without the mark stays"


def test_a_computer_whose_person_is_unknown_keeps_its_copies(scene: StoreScene) -> None:
    medium = scene.medium(_PLAIN)
    _retain(scene, _PLAIN)
    scene.forget_computer()

    started = _move(scene)

    assert not started
    assert scene.world.ports.store.held_among({medium})


def test_a_check_of_the_store_reports_nothing_after_the_move(scene: StoreScene) -> None:
    _retain(scene, _PLAIN)
    _retain(scene, GPS_PHOTO)
    _move(scene)

    # A missing file is told at the second run that lacks it (SC23), so the check runs twice.
    scene.check.run()
    report = scene.check.run()

    assert report is not None
    assert report.removed == ()
    assert scene.findings() == []


@pytest.mark.parametrize(
    ("signed", "keeps"),
    [
        ("its import", True),
        ("a change of it", False),
        ("a cancelled import", False),
        ("nothing", False),
    ],
)
def test_only_the_importing_computer_keeps_a_copy_that_no_card_upload_covers(
    tmp_path: Path, signed: str, *, keeps: bool
) -> None:
    with restore_scene_in(tmp_path) as made:
        scene = StoreScene.over(made.world)
        scene.upload()
        medium, world = scene.medium(_PLAIN), scene.world
        _retain(scene, _PLAIN)
        scene.hold_roles(Role.ANNOTATOR)
        key = world.ports.key if signed == "its import" else LAPTOP_KEY
        scene.computers.people[key] = world.coordinator
        if signed in {"a change of it", "a cancelled import"}:
            with world.own.bound():
                # A move or a regrouping of another computer's medium keeps no row of its file,
                # and a cancel discards the records of its import (UC-14 E16.1).
                # pylint: disable-next=no-value-for-parameter  # Peewee fills the database.
                RowRecordRow.insert(
                    record=str(uuid.uuid4()),
                    row=str(medium),
                    discarded=signed == "a cancelled import",
                    keeps_row=signed == "a cancelled import",
                    computer=str(key),
                ).execute()
        mover = RetainedFiles(world.own, dataclasses.replace(world.ports, key=key))

        _start(mover, world)
        kept = bool(world.ports.store.held_among({medium}))
        scene.record_whole()
        _start(mover, world)

        assert kept is keeps
        assert not world.ports.store.held_among({medium})


def test_a_mark_from_another_computer_sends_the_importer_s_file_to_the_coordinators(
    tmp_path: Path,
) -> None:
    with TwoComputers.open(tmp_path) as pair:
        office, laptop = pair.office, pair.laptop
        pair.add_card("/cards/RET01_R1", {"DCIM/IMG_0001.JPG": jpeg(local(2025, 11, 2, 12, 0))})
        office.import_card("/cards/RET01_R1")
        pair.synchronise(office)
        [row] = laptop.card_media()
        medium = MediaId(uuid.UUID(row.id))
        selection = MediaSelection(media=frozenset({medium}), card=None, deployment=None)
        laptop.shell.later()
        laptop.service.change_file_state(
            laptop.coordinator, selection, FileState.RETAINED, "orden de un juez"
        )

        pair.synchronise(laptop)

        # The upload reads Media's file alone, so the views of other modules stay unset.
        unset: Any = None
        files = OwnerFile.of(office.folder / "media", Module.MEDIA)
        view = MediaView(files, unset, unset, local_store=office.folder)
        [card] = view.finished_cards(office.coordinator, {CardId(uuid.UUID(row.card))})
        assert [(m.medium, m.coordinators_only, m.held_back) for m in card.files] == [
            (medium, True, False)
        ]


@dataclasses.dataclass
class _Uploading:
    """The real upload of one computer's card, over Media's view and a fake cloud store."""

    upload: MediaUpload
    cloud: FakeCloudStore
    records: CardRecords


@contextlib.contextmanager
def _uploading(world: MediaWorld, folder: Path) -> Iterator[_Uploading]:
    """Give the upload of a computer whose one card is noted, with the local files on disk."""
    local_store = folder / "local store"
    for path, content in world.store.copies.items():
        (local_store / path).parent.mkdir(parents=True, exist_ok=True)
        (local_store / path).write_bytes(content)
    # The upload reads Media's file alone, so the views of other modules stay unset.
    unset: Any = None
    files = OwnerFile.of(world.folder / "media", Module.MEDIA)
    view = MediaView(files, unset, unset, local_store=local_store)
    cloud, records = FakeCloudStore(), CardRecords()
    (folder / "synchronisation").mkdir()
    with open_own_file(folder / "synchronisation") as own:
        with own.connection:
            [card] = world.cards()
            ChangedCards(own).note(CardId(uuid.UUID(card.id)), RecordId(uuid.uuid4()))
        upload = MediaUpload(
            parts=UploadParts(media=view, shared_copy_of=shared_copy_of, apart=InlineApart()),
            cloud=cloud,
            hashes=StoreHashes(cloud),
            folders=FOLDERS,
            own=own,
            work=UploadWork(),
            clock=FakeClock(),
            records=records,
            failures=FailedUploads(own, KeptFailureReports()),
        )
        yield _Uploading(upload, cloud, records)


def _mark(world: MediaWorld, content: bytes) -> None:
    """Mark «retener» the medium of the photo whose bytes are given."""
    sha256 = hashlib.sha256(content).hexdigest()
    [medium] = [MediaId(uuid.UUID(m.id)) for m in world.media() if m.fingerprint == sha256]
    selection = MediaSelection(media=frozenset({medium}), card=None, deployment=None)
    world.shell.later()
    world.service.change_file_state(
        world.coordinator, selection, FileState.RETAINED, "orden de un juez"
    )


def test_a_retained_file_whose_path_another_photo_has_keeps_its_copy(tmp_path: Path) -> None:
    with TwoComputers.open(tmp_path) as pair:
        office, laptop = pair.office, pair.laptop
        # Neither computer knows the other's card, so both photos take one path.
        mine, hers = (jpeg(local(2025, 11, day, 12, 0)) for day in (2, 3))
        for world, photo in ((office, mine), (laptop, hers)):
            world.source.add_card("/cards/RET01_R1", {"DCIM/IMG_0001.JPG": photo})
            world.import_card("/cards/RET01_R1")
        pair.synchronise(office)
        pair.synchronise(laptop)
        _mark(office, mine)
        pair.synchronise(office)

        with _uploading(office, tmp_path) as made:
            made.upload.upload_waiting(office.coordinator)
        # Her computer is registered, and she holds the coordinator role no more.
        scene = StoreScene.over(office)
        scene.hold_roles(Role.ANNOTATOR)
        _start(RetainedFiles(office.own, office.ports), office)

        assert len({row.store_path for row in office.card_media()}) == 1
        assert (made.records.written, made.cloud.files) == ([], {})
        assert list(office.store.copies.values()) == [mine]


def test_a_mark_that_the_check_refuses_leaves_the_photo_to_reach_the_shared_folder(
    tmp_path: Path,
) -> None:
    with MediaWorld.open(tmp_path / "pacha") as world:
        photo = jpeg(local(2025, 11, 2, 12, 0))
        world.source.add_card("/cards/RET01_R1", {"DCIM/IMG_0001.JPG": photo})
        world.import_card("/cards/RET01_R1")
        _mark(world, photo)
        mark = world.outbox.appended[-1]
        with _uploading(world, tmp_path) as made:
            made.upload.upload_waiting(world.coordinator)
            waiting = (dict(made.cloud.files), list(made.records.written))
            _receive(world, mark, Verdict.NOT_COUNTED)

            made.upload.upload_waiting(world.coordinator)

        assert waiting == ({}, [])
        [path] = made.cloud.files
        assert (path.startswith(FOLDERS[_SHARED]), made.cloud.files[path]) == (True, photo)
        assert len(made.records.written) == 1
