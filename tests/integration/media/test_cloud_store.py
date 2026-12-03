"""One set of contract tests for CloudStore, run on its fake, its rclone adapter and the core's.

rclone treats a local folder as a remote, so the adapter's tests give it two folders of the
test's own: the shared folder and the coordinators' folder (D-354). The running core's store
reaches the same folders by rclone's names, inside a network drive of the test (D-812). Every
file is invented.
"""

import hashlib
import shutil
import uuid
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

import pytest

from pacha.local_api.media_stores import SignedInMediaCloud
from pacha.media.backup_destination import MEDIA_FOLDER
from pacha.media.cloud_store import RcloneCloudStore
from pacha.media.domain import CardMedium
from pacha.media.ports import CloudStore
from pacha.shared_kernel.enumerations import FolderKind
from pacha.shared_kernel.identifiers import MediaId
from pacha.synchronisation.adapters.rclone import RcloneControl, RcloneDaemon
from pacha.synchronisation.adapters.signed_in_store import SignedInStore
from pacha.synchronisation.exchange_sources import FolderList, folders_in
from tests.support.backup_places import FakeMediaCloud, silent_rclone_control
from tests.support.media import card_file_of
from tests.support.media_samples import photo
from tests.support.network_drive import FakeNetworkDrives

SHARED = FolderKind.SHARED_FOLDER
COORDINATORS = FolderKind.COORDINATORS_FOLDER


class CloudWorld(Protocol):
    """A cloud store that a test arranges, over folders or in memory."""

    cloud: CloudStore

    def card(self, name: str, content: bytes) -> str:
        """Arrange a card folder with one photo at DCIM/IMG_0001.JPG, and give its path."""

    def silence(self) -> None:
        """Make the cloud store stop answering, as a lost connection does (UC-01 E9)."""


@dataclass
class _RcloneWorld:
    folder: Path
    control: RcloneControl

    def __post_init__(self) -> None:
        roots = {SHARED: self.folder / "shared", COORDINATORS: self.folder / "coordinators"}
        for root in roots.values():
            root.mkdir(parents=True)
        self.cloud: CloudStore = RcloneCloudStore(
            self.control, {kind: str(root) for kind, root in roots.items()}
        )

    def card(self, name: str, content: bytes) -> str:
        return _card_in(self.folder, name, content)

    def silence(self) -> None:
        roots = {SHARED: self.folder / "shared", COORDINATORS: self.folder / "coordinators"}
        self.cloud = RcloneCloudStore(
            silent_rclone_control(), {kind: str(root) for kind, root in roots.items()}
        )


@dataclass
class _SignedInWorld:
    """The running core's cloud store over an organisation's folder in a drive of the test.

    A coordinator's computer reads both folders, which the founding made (D-354, D-779).
    """

    folder: Path
    control: RcloneControl

    def __post_init__(self) -> None:
        root = self.folder / "PACHA · Invented Group"
        for name in ("shared", "coordinators"):
            (root / name).mkdir(parents=True)
        self._folders = FolderList(tuple(folders_in(root.as_posix().strip("/")).values()))
        self.cloud: CloudStore = self._signed_in(self.control)

    def card(self, name: str, content: bytes) -> str:
        return _card_in(self.folder, name, content)

    def silence(self) -> None:
        self.cloud = self._signed_in(silent_rclone_control())

    def _signed_in(self, control: RcloneControl) -> CloudStore:
        store = SignedInStore(control, FakeNetworkDrives([self.folder]))
        return SignedInMediaCloud(store, self._folders)


def _card_in(folder: Path, name: str, content: bytes) -> str:
    """Arrange a card folder with one photo at DCIM/IMG_0001.JPG, and give its path."""
    photo_path = folder / "cards" / name / "DCIM" / "IMG_0001.JPG"
    photo_path.parent.mkdir(parents=True)
    photo_path.write_bytes(content)
    return str(folder / "cards" / name)


@dataclass
class _MemoryWorld:
    fake: FakeMediaCloud = field(default_factory=FakeMediaCloud)

    def __post_init__(self) -> None:
        self.cloud: CloudStore = self.fake

    def card(self, name: str, content: bytes) -> str:
        self.fake.files[CardMedium.id_of(card_file_of(content).fingerprint)] = content
        return f"/cards/{name}"

    def silence(self) -> None:
        self.fake.answers = False


@pytest.fixture(scope="module")
def control(tmp_path_factory: pytest.TempPathFactory) -> Iterator[RcloneControl]:
    binary = shutil.which("rclone")
    assert binary is not None, "the cloud store's tests need rclone on the PATH (D-263)"
    with RcloneDaemon(Path(binary), tmp_path_factory.mktemp("rclone") / "rclone.conf") as daemon:
        yield daemon


@pytest.fixture(params=["fake", "adapter", "signed in"])
def world(request: pytest.FixtureRequest, tmp_path: Path) -> CloudWorld:
    if request.param == "fake":
        return _MemoryWorld()
    if request.param == "adapter":
        return _RcloneWorld(tmp_path, request.getfixturevalue("control"))
    return _SignedInWorld(tmp_path, request.getfixturevalue("control"))


def _medium() -> MediaId:
    return MediaId(uuid.uuid4())


def test_a_restored_file_reads_back_with_its_sha_256(world: CloudWorld) -> None:
    medium, content = _medium(), photo("JPEG")

    assert world.cloud.restore_file(medium, content, SHARED)

    assert world.cloud.hash_of(medium, SHARED) == hashlib.sha256(content).hexdigest()
    assert world.cloud.fetch(medium) == content


def test_a_folder_without_the_file_has_no_hash(world: CloudWorld) -> None:
    medium = _medium()
    world.cloud.restore_file(medium, photo("JPEG"), SHARED)

    with pytest.raises(FileNotFoundError):
        world.cloud.hash_of(medium, COORDINATORS)


def test_the_coordinators_original_comes_before_the_members_copy(world: CloudWorld) -> None:
    medium, original, members_copy = _medium(), photo("JPEG"), photo("PNG")
    world.cloud.restore_file(medium, members_copy, SHARED)
    world.cloud.restore_file(medium, original, COORDINATORS)

    assert world.cloud.fetch(medium) == original


def test_a_medium_that_no_folder_holds_cannot_be_fetched(world: CloudWorld) -> None:
    with pytest.raises(FileNotFoundError):
        world.cloud.fetch(_medium())


def test_a_cloud_store_that_does_not_answer_gives_no_file(world: CloudWorld) -> None:
    medium = _medium()
    world.cloud.restore_file(medium, photo("JPEG"), SHARED)
    world.silence()

    with pytest.raises(ConnectionError):
        world.cloud.fetch(medium)


def test_a_cloud_store_that_does_not_answer_takes_no_file(world: CloudWorld) -> None:
    world.silence()

    with pytest.raises(ConnectionError):
        world.cloud.restore_file(_medium(), photo("JPEG"), SHARED)


def test_a_card_file_lands_under_its_medium_in_the_folder_given(world: CloudWorld) -> None:
    content = photo("JPEG")
    card_folder = world.card("CAM07_R2", content)
    file = card_file_of(content)

    assert world.cloud.copy_file(file, card_folder, COORDINATORS)

    medium = CardMedium.id_of(file.fingerprint)
    assert world.cloud.hash_of(medium, COORDINATORS) == hashlib.sha256(content).hexdigest()
    with pytest.raises(FileNotFoundError):
        world.cloud.hash_of(medium, SHARED)


def test_the_cloud_store_answers_and_counts_its_free_bytes(world: CloudWorld) -> None:
    assert world.cloud.reachable()
    assert world.cloud.free_space() > 0


def test_a_member_who_reaches_only_the_shared_folder_gets_the_copy(
    tmp_path: Path, control: RcloneControl
) -> None:
    shared = tmp_path / "shared"
    (shared / MEDIA_FOLDER).mkdir(parents=True)
    medium, members_copy = _medium(), photo("PNG")
    (shared / MEDIA_FOLDER / str(medium)).write_bytes(members_copy)
    cloud = RcloneCloudStore(control, {SHARED: str(shared)})

    assert cloud.fetch(medium) == members_copy
    with pytest.raises(PermissionError):
        cloud.hash_of(medium, COORDINATORS)


def test_a_store_without_the_shared_folder_is_refused(control: RcloneControl) -> None:
    with pytest.raises(ValueError, match="shared folder"):
        RcloneCloudStore(control, {COORDINATORS: "/nowhere"})


def test_a_shared_folder_that_does_not_list_leaves_the_cloud_store_unreachable(
    tmp_path: Path, control: RcloneControl
) -> None:
    cloud = RcloneCloudStore(control, {SHARED: str(tmp_path / "missing" / "shared")})

    assert not cloud.reachable()
