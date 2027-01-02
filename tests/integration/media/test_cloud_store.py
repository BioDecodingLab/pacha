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
from pathlib import Path, PurePosixPath
from typing import Protocol

import pytest

from pacha.local_api.media_stores import SignedInMediaCloud
from pacha.media.backup_destination import MEDIA_FOLDER
from pacha.media.cloud_store import RcloneCloudStore
from pacha.media.domain import CardMedium
from pacha.media.ports import CloudStore
from pacha.media.store_paths import store_path
from pacha.shared_kernel.enumerations import FolderKind
from pacha.shared_kernel.identifiers import MediaId
from pacha.synchronisation.adapters.rclone import RcloneControl, RcloneDaemon
from pacha.synchronisation.exchange_sources import ORGANISATION_FOLDERS, FolderList
from pacha.synchronisation.ports import CloudStoreUnreachableError
from tests.support.backup_places import (
    FakeMediaCloud,
    no_recorded_path,
    silent_rclone_control,
)
from tests.support.media import card_file_of
from tests.support.media_samples import photo
from tests.support.mounted_store import over_drives
from tests.support.network_drive import FakeNetworkDrives
from tests.support.rclones import rclone_that_ends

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
    recorded: dict[MediaId, PurePosixPath] = field(default_factory=dict)

    def __post_init__(self) -> None:
        for name in ("shared", "coordinators"):
            (self.folder / name).mkdir(parents=True)
        self.cloud: CloudStore = self._over(self.control)

    def card(self, name: str, content: bytes) -> str:
        return _card_in(self.folder, name, content, self.recorded)

    def silence(self) -> None:
        self.cloud = self._over(silent_rclone_control())

    def _over(self, control: RcloneControl) -> CloudStore:
        roots = {SHARED: self.folder / "shared", COORDINATORS: self.folder / "coordinators"}
        folders = {kind: str(root) for kind, root in roots.items()}
        return RcloneCloudStore(control, folders, self.recorded.get)


@dataclass
class _SignedInWorld:
    """The running core's cloud store over an organisation's folder in a drive of the test.

    A coordinator's computer reads both folders, which the founding made (D-354, D-779).
    """

    folder: Path
    control: RcloneControl
    recorded: dict[MediaId, PurePosixPath] = field(default_factory=dict)

    def __post_init__(self) -> None:
        root = self.folder / "PACHA · Invented Group"
        for name in ("shared", "coordinators"):
            (root / name).mkdir(parents=True)
        self._root = root.as_posix().strip("/")
        self._folders = FolderList(tuple(ORGANISATION_FOLDERS.values()))
        self.cloud: CloudStore = self._signed_in(self.control)

    def card(self, name: str, content: bytes) -> str:
        return _card_in(self.folder, name, content, self.recorded)

    def silence(self) -> None:
        self.cloud = self._signed_in(silent_rclone_control())

    def _signed_in(self, control: RcloneControl) -> CloudStore:
        store = over_drives(control, self._root, FakeNetworkDrives([self.folder]))
        return SignedInMediaCloud(store, self._folders, self.recorded.get)


def _card_in(
    folder: Path, name: str, content: bytes, recorded: dict[MediaId, PurePosixPath]
) -> str:
    """Arrange a card folder with one photo at DCIM/IMG_0001.JPG, and give its path.

    The import of the card records the photo's path too, which the store's lookup then gives.
    """
    medium = CardMedium.id_of(card_file_of(content).fingerprint)
    recorded[medium] = PurePosixPath(name) / "DCIM" / "IMG_0001.JPG"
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


def test_a_download_from_one_folder_reads_that_folder_alone(world: CloudWorld) -> None:
    medium, original, members_copy = _medium(), photo("JPEG"), photo("PNG")
    world.cloud.restore_file(medium, members_copy, SHARED)

    with pytest.raises(FileNotFoundError):
        world.cloud.fetch_from(medium, COORDINATORS)

    world.cloud.restore_file(medium, original, COORDINATORS)
    assert world.cloud.fetch_from(medium, SHARED) == members_copy
    assert world.cloud.fetch_from(medium, COORDINATORS) == original


def test_a_cloud_store_that_does_not_answer_gives_no_hash(world: CloudWorld) -> None:
    medium = _medium()
    world.cloud.restore_file(medium, photo("JPEG"), SHARED)
    world.silence()

    with pytest.raises(ConnectionError):
        world.cloud.hash_of(medium, SHARED)
    with pytest.raises(ConnectionError):
        world.cloud.fetch_from(medium, SHARED)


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


def test_a_card_file_lands_in_the_folder_given_where_its_medium_is_read(
    world: CloudWorld,
) -> None:
    content = photo("JPEG")
    card_folder = world.card("CAM07_R2", content)
    file = card_file_of(content)

    path = store_path(card_folder, file)

    assert world.cloud.copy_file(file, card_folder, path, COORDINATORS)

    medium = CardMedium.id_of(file.fingerprint)
    assert world.cloud.hash_of(medium, COORDINATORS) == hashlib.sha256(content).hexdigest()
    with pytest.raises(FileNotFoundError):
        world.cloud.hash_of(medium, SHARED)


def test_a_card_file_copied_before_its_import_records_it_lies_at_the_path_that_the_import_chose(
    tmp_path: Path, control: RcloneControl
) -> None:
    content = photo("JPEG")
    card_folder = _card_in(tmp_path, "CAM07_R2", content, {})
    roots = {SHARED: tmp_path / "shared", COORDINATORS: tmp_path / "coordinators"}
    cloud = RcloneCloudStore(
        control, {kind: str(root) for kind, root in roots.items()}, no_recorded_path
    )

    chosen = PurePosixPath("CAM07_R2/DCIM/IMG_0001-9f3a61c0.JPG")

    assert cloud.copy_file(card_file_of(content), card_folder, chosen, COORDINATORS)

    copies = [path for path in tmp_path.glob("*/media/**/*") if path.is_file()]
    assert copies == [roots[COORDINATORS] / "media" / chosen]


def test_the_cloud_store_answers_and_counts_its_free_bytes(world: CloudWorld) -> None:
    assert world.cloud.reachable()
    assert world.cloud.free_space() > 0


def test_a_member_who_reaches_only_the_shared_folder_gets_the_copy(
    tmp_path: Path, control: RcloneControl
) -> None:
    shared = tmp_path / "shared"
    (shared / MEDIA_FOLDER / "ST22_R1").mkdir(parents=True)
    medium, members_copy = _medium(), photo("PNG")
    (shared / MEDIA_FOLDER / "ST22_R1" / "IMG_0001.JPG").write_bytes(members_copy)
    recorded = {medium: PurePosixPath("ST22_R1/IMG_0001.JPG")}
    cloud = RcloneCloudStore(control, {SHARED: str(shared)}, recorded.get)

    assert cloud.fetch(medium) == members_copy
    with pytest.raises(PermissionError):
        cloud.hash_of(medium, COORDINATORS)


@pytest.mark.parametrize("path", ["../records/2026.jsonl", "/etc/hosts"])
def test_a_medium_whose_recorded_path_leaves_the_media_folder_has_no_file_and_takes_none(
    tmp_path: Path, control: RcloneControl, path: str
) -> None:
    kept = tmp_path / "shared" / "records" / "2026.jsonl"
    kept.parent.mkdir(parents=True)
    kept.write_bytes(b"the organisation's records")
    medium = _medium()
    recorded = {medium: PurePosixPath(path)}
    cloud = RcloneCloudStore(control, {SHARED: str(tmp_path / "shared")}, recorded.get)

    # The path arrives in a record of another computer, so no act may follow it out of the media
    # folder: a restore would write over the record files (D-227). Each act answers as for a file
    # that the store lacks, so a restore lists this photo as failed and brings back the others.
    assert not cloud.restore_file(medium, b"a photo of a puma", SHARED)
    with pytest.raises(FileNotFoundError, match="leaves the media folder"):
        cloud.fetch(medium)
    with pytest.raises(FileNotFoundError, match="leaves the media folder"):
        cloud.hash_of(medium, SHARED)

    assert kept.read_bytes() == b"the organisation's records"


def test_a_store_without_the_shared_folder_is_refused(control: RcloneControl) -> None:
    with pytest.raises(ValueError, match="shared folder"):
        RcloneCloudStore(control, {COORDINATORS: "/nowhere"}, no_recorded_path)


def test_a_shared_folder_that_does_not_list_leaves_the_cloud_store_unreachable(
    tmp_path: Path, control: RcloneControl
) -> None:
    missing = {SHARED: str(tmp_path / "missing" / "shared")}
    cloud = RcloneCloudStore(control, missing, no_recorded_path)

    assert not cloud.reachable()


def test_an_rclone_that_ends_during_the_question_leaves_the_store_s_reach_unknown(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with rclone_that_ends(tmp_path, monkeypatch) as (control, session):
        cloud = _RcloneWorld(tmp_path, control).cloud
        session.end_at("operations/list")

        with pytest.raises(CloudStoreUnreachableError):
            cloud.reachable()

        assert cloud.reachable()
