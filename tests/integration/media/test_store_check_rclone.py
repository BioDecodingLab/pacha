"""The cloud store's media listing and the whole check, over rclone and two local folders.

rclone treats a local folder as a remote, so the adapter lists, hashes and deletes real files in
the shared folder and the coordinators' folder of the test's own (D-354). Every file is invented.
"""

import dataclasses
import hashlib
import uuid
from collections.abc import Iterator, Mapping
from pathlib import Path

import pytest

from pacha.media.adapters import recorded_paths
from pacha.media.backup_destination import MEDIA_FOLDER
from pacha.media.cloud_store import RcloneCloudStore
from pacha.media.store_check import StoreCheck
from pacha.media.store_paths import MediumPaths
from pacha.media.store_rules import StoreProblem
from pacha.shared_kernel.enumerations import FileState, FolderKind
from pacha.shared_kernel.identifiers import ComputerKeyId, MediaId
from pacha.synchronisation.adapters.rclone import RcloneControl
from pacha.synchronisation.ports import CloudStoreUnreachableError
from tests.support.backup_places import no_recorded_path, silent_rclone_control
from tests.support.media_samples import photo
from tests.support.restores import RestoreScene, restore_scene_in
from tests.support.store_check import StoreScene, rclone_control, store_folders

SHARED = FolderKind.SHARED_FOLDER
COORDINATORS = FolderKind.COORDINATORS_FOLDER


@pytest.fixture(scope="module")
def control(tmp_path_factory: pytest.TempPathFactory) -> Iterator[RcloneControl]:
    with rclone_control(tmp_path_factory.mktemp("rclone")) as daemon:
        yield daemon


@pytest.fixture
def folders(tmp_path: Path) -> dict[FolderKind, Path]:
    return store_folders(tmp_path)


def _store(
    control: RcloneControl,
    folders: dict[FolderKind, Path],
    paths: MediumPaths = no_recorded_path,
) -> RcloneCloudStore:
    return RcloneCloudStore(control, {kind: str(root) for kind, root in folders.items()}, paths)


def _uploaded(shared: Path, scene: StoreScene, name: str) -> Path:
    """Give the place of a card file's copy in the shared folder, where the upload puts it."""
    path = recorded_paths(scene.world.own)(scene.medium(name))
    assert path is not None, "the scene's import recorded a path for each of its media"
    return shared / MEDIA_FOLDER / path


def test_a_listing_gives_each_files_name_and_sha_256(
    control: RcloneControl, folders: dict[FolderKind, Path]
) -> None:
    store = _store(control, folders)
    medium, content = MediaId(uuid.uuid4()), photo("JPEG")
    store.restore_file(medium, content, SHARED)
    (folders[SHARED] / MEDIA_FOLDER / "puma.jpg").write_bytes(b"a puma")

    listed = store.listing(SHARED)

    assert [(found.name, found.sha256) for found in listed] == sorted(
        [
            (str(medium), hashlib.sha256(content).hexdigest()),
            ("puma.jpg", hashlib.sha256(b"a puma").hexdigest()),
        ]
    )


def test_a_listing_reaches_the_files_of_a_folder_below_the_media_folder(
    control: RcloneControl, folders: dict[FolderKind, Path]
) -> None:
    deep = folders[COORDINATORS] / MEDIA_FOLDER / "CAM03_R1"
    deep.mkdir(parents=True)
    (deep / "IMG_0001.JPG").write_bytes(b"a photo")

    listed = _store(control, folders).listing(COORDINATORS)

    assert [found.name for found in listed] == ["CAM03_R1/IMG_0001.JPG"]


def test_a_folder_without_a_media_folder_lists_no_file(
    control: RcloneControl, folders: dict[FolderKind, Path]
) -> None:
    assert _store(control, folders).listing(COORDINATORS) == []


def test_a_store_that_does_not_answer_lists_nothing_and_says_so(
    folders: dict[FolderKind, Path],
) -> None:
    store = _store(silent_rclone_control(), folders)

    with pytest.raises(ConnectionError):
        store.listing(SHARED)


def test_a_folder_that_this_computer_does_not_reach_cannot_be_listed(
    control: RcloneControl, folders: dict[FolderKind, Path]
) -> None:
    store = RcloneCloudStore(control, {SHARED: str(folders[SHARED])}, no_recorded_path)

    with pytest.raises(PermissionError):
        store.listing(COORDINATORS)


def test_a_deleted_file_leaves_the_folder_and_a_second_deletion_changes_nothing(
    control: RcloneControl, folders: dict[FolderKind, Path]
) -> None:
    store = _store(control, folders)
    medium = MediaId(uuid.uuid4())
    store.restore_file(medium, photo("JPEG"), SHARED)

    store.delete_file(SHARED, str(medium))
    store.delete_file(SHARED, str(medium))

    assert store.listing(SHARED) == []


def test_a_store_that_does_not_answer_deletes_nothing_and_says_so(
    folders: dict[FolderKind, Path],
) -> None:
    store = _store(silent_rclone_control(), folders)

    with pytest.raises(ConnectionError):
        store.delete_file(SHARED, str(uuid.uuid4()))


def test_one_file_gives_its_sha_256_and_an_absent_one_gives_none(
    control: RcloneControl, folders: dict[FolderKind, Path]
) -> None:
    store, name = _store(control, folders), "CAM03_R1/IMG_0001.JPG"
    place = folders[SHARED] / MEDIA_FOLDER / name
    place.parent.mkdir(parents=True)
    place.write_bytes(b"a photo")

    assert store.sha256_of(SHARED, name) == hashlib.sha256(b"a photo").hexdigest()
    assert store.sha256_of(COORDINATORS, name) is None


def test_a_file_whose_sha_256_this_computer_cannot_read_is_never_taken_for_an_absent_one(
    control: RcloneControl, folders: dict[FolderKind, Path]
) -> None:
    # A removal would otherwise leave the file in the store and count it as gone (UC-10 V7.2).
    silent = _store(silent_rclone_control(), folders)
    member = RcloneCloudStore(control, {SHARED: str(folders[SHARED])}, no_recorded_path)

    with pytest.raises(ConnectionError):
        silent.sha256_of(SHARED, "CAM03_R1/IMG_0001.JPG")
    with pytest.raises(PermissionError):
        member.sha256_of(COORDINATORS, "CAM03_R1/IMG_0001.JPG")


@pytest.fixture
def restore(tmp_path: Path) -> Iterator[RestoreScene]:
    with restore_scene_in(tmp_path / "world") as made:
        yield made


def test_the_check_marks_an_altered_file_and_reports_a_planted_one_over_rclone(
    control: RcloneControl, folders: dict[FolderKind, Path], restore: RestoreScene
) -> None:
    scene = StoreScene.over(restore.world)
    store = _store(control, folders, recorded_paths(scene.world.own))
    scene.upload(store)
    scene.record_whole()
    altered = _uploaded(folders[SHARED], scene, "IMG_0002.JPG")
    altered.write_bytes(b"a puma from elsewhere")
    (folders[SHARED] / MEDIA_FOLDER / "puma.jpg").write_bytes(b"a puma")
    ports = dataclasses.replace(scene.world.ports, cloud=store)
    check = StoreCheck(scene.world.own, ports, store, scene.in_store, scene.notices)

    report = check.run()

    assert report is not None
    assert scene.state("IMG_0002.JPG") is FileState.UNVERIFIED
    assert {scene.state(name) for name in scene.files if name != "IMG_0002.JPG"} == {
        FileState.AVAILABLE
    }
    named = altered.relative_to(folders[SHARED] / MEDIA_FOLDER).as_posix()
    assert scene.findings() == [("Altered", named), ("Planted", "puma.jpg")]
    assert (folders[SHARED] / MEDIA_FOLDER / "puma.jpg").exists()


def test_the_check_deletes_the_file_of_an_erased_medium_that_came_back_over_rclone(
    control: RcloneControl, folders: dict[FolderKind, Path], restore: RestoreScene
) -> None:
    scene = StoreScene.over(restore.world)
    store = _store(control, folders, recorded_paths(scene.world.own))
    scene.upload(store)
    scene.record_whole()
    # Another coordinator's computer erased the photo and removed its file.
    scene.erase("IMG_0002.JPG", by_another=ComputerKeyId("d" * 64))
    returned = _uploaded(folders[SHARED], scene, "IMG_0002.JPG")
    content = returned.read_bytes()
    returned.unlink()
    ports = dataclasses.replace(scene.world.ports, cloud=store)
    check = StoreCheck(scene.world.own, ports, store, scene.in_store, scene.notices)
    check.run()
    returned.write_bytes(content)

    report = check.run()

    assert report is not None
    assert [finding.problem for finding in report.removed] == [StoreProblem.ERASED_AGAIN]
    assert not returned.exists()


class _ControlThatFailsTheMediaListing:
    """The daemon's remote control, whose listing of the media folder fails as a timeout would.

    A recursive listing of a season's 390,000 files can outlast the control's wait, while the
    short listing of the folder's root still answers (QA-9).
    """

    def __init__(self, control: RcloneControl) -> None:
        self._control = control

    @property
    def address(self) -> str:
        return self._control.address

    def call(self, command: str, params: Mapping[str, object]) -> dict[str, object]:
        if command == "operations/list" and params.get("remote") == MEDIA_FOLDER:
            message = "the provider did not list the media folder in time"
            raise CloudStoreUnreachableError(message)
        return self._control.call(command, params)

    def upload(self, fs: str, folder: str, name: str, content: bytes) -> None:
        self._control.upload(fs, folder, name, content)

    def download(self, fs: str, path: str) -> bytes:
        return self._control.download(fs, path)


def test_the_check_marks_nothing_when_the_media_listing_fails_while_the_store_answers(
    control: RcloneControl, folders: dict[FolderKind, Path], restore: RestoreScene
) -> None:
    scene = StoreScene.over(restore.world)
    paths = recorded_paths(scene.world.own)
    scene.upload(_store(control, folders, paths))
    scene.record_whole()
    failing = RcloneCloudStore(
        _ControlThatFailsTheMediaListing(control),
        {kind: str(root) for kind, root in folders.items()},
        paths,
    )
    ports = dataclasses.replace(scene.world.ports, cloud=failing)

    report = StoreCheck(scene.world.own, ports, failing, scene.in_store, scene.notices).run()

    assert report is None
    assert {scene.state(name) for name in scene.files} == {FileState.AVAILABLE}
    assert scene.findings() == []
