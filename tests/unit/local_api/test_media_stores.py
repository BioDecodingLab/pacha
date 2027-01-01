"""Media's cloud store and backup places follow the sign-in of each call (D-263, D-591).

A fake store of the sign-in names each folder as an invented web storage would, «drive:path»,
and a fake remote control answers the few commands that the calls below send. Before a founding
or without rclone, every call raises an error that the local API answers with 503, and neither
rclone nor the data folder hears of it. After a founding, each adapter reaches the folders by
rclone's names, and the destination keeps its file of locations in the data folder (UC-15 V2.1).
"""

import uuid
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING, Final, cast

import pytest

from pacha.local_api.media_stores import (
    BACKUP_PLACES_FILE,
    RcloneNames,
    SignedInBackupPlaces,
    SignedInMediaCloud,
    StoreOutOfReachError,
)
from pacha.media.backup_destination import RemoteControl
from pacha.media.domain import BackupPlace, ProtectedPassword
from pacha.shared_kernel.dtos import SharedFolder
from pacha.shared_kernel.enumerations import BackupPlaceKind, BackupPlaceProblemReason, FolderKind
from pacha.shared_kernel.identifiers import BackupPlaceId, MediaId, OrganisationId, PersonId
from pacha.synchronisation.adapters.rclone import RcloneControl
from pacha.synchronisation.domain import ORGANISATION_FOLDER
from pacha.synchronisation.ports import CloudStoreError
from tests.support.backup_places import no_recorded_path
from tests.support.mounted_store import over_drives
from tests.support.network_drive import FakeNetworkDrives
from tests.support.rclones import listening_at

if TYPE_CHECKING:
    from pacha.media.card_files import CardFile
    from pacha.shared_kernel.values import Fingerprint

ROOT: Final = "Proyectos/PACHA · Invented Forest Group"
SHARED: Final = SharedFolder(folder="shared", shared_by="")
COORDINATORS: Final = SharedFolder(folder="coordinators", shared_by="")
MEDIUM: Final = MediaId(uuid.UUID(int=4))
PLACE: Final = BackupPlaceId(uuid.UUID(int=7))
PASSWORD: Final = ProtectedPassword("an invented obscured form")
# The calls never reach a card file or a fingerprint before they refuse, so stand-ins serve.
A_FILE: Final = cast("CardFile", object())
A_FINGERPRINT: Final = cast("Fingerprint", object())


@dataclass
class FakeControl:
    """rclone's remote control, which keeps every call and answers the commands below.

    Attributes:
        calls: Each command with its parameters, in order.
        free: The free bytes that operations/about reports.
        address: Where the invented rclone listens.
    """

    calls: list[tuple[str, dict[str, object]]] = field(default_factory=list)
    free: int = 5_000_000
    address: str = "http://127.0.0.1:9/"

    def call(self, command: str, params: Mapping[str, object]) -> dict[str, object]:
        """Keep the command, then answer it as rclone would for an empty folder."""
        self.calls.append((command, dict(params)))
        answers: dict[str, dict[str, object]] = {
            "operations/about": {"free": self.free},
            "operations/stat": {"item": None},
            "core/obscure": {"obscured": f"obscured {params.get('clear')}"},
        }
        return answers.get(command, {})

    def upload(self, fs: str, folder: str, name: str, content: bytes) -> None:
        """Keep the upload as a call."""
        self.calls.append(
            ("upload", {"fs": fs, "remote": f"{folder}/{name}", "size": len(content)})
        )

    def download(self, fs: str, path: str) -> bytes:
        """Refuse every read, since the fake holds no file."""
        message = f"the invented store holds no file {path} under {fs}"
        raise FileNotFoundError(message)


@dataclass
class FakeNames:
    """The store of the names, whose organisation's folder lies in an invented web storage.

    Attributes:
        control: The remote control that every name comes with.
        asked: Each folder that a call asked about, by its name, in order.
        signed_in: Whether a storage is signed in; without one, each path is refused.
    """

    control: FakeControl = field(default_factory=FakeControl)
    asked: list[str] = field(default_factory=list)
    signed_in: bool = True

    def rclone_name(self, path: str) -> tuple[RemoteControl, str]:
        """Give the control and «drive:path», or refuse as the running core without a sign-in."""
        self.asked.append(path)
        if not self.signed_in:
            message = f"no storage is signed in on this computer, so PACHA cannot reach {path!r}"
            raise CloudStoreError(message)
        inside = f"/{path}" if path else ""
        return self.control, f"invented-drive:{ROOT}{inside}"


@dataclass
class FakeFolders:
    """The folders that this computer exchanges, which a founding fills while the core runs.

    Attributes:
        listed: The folders that this computer may read.
    """

    listed: list[SharedFolder] = field(default_factory=list)

    def written(self) -> Sequence[SharedFolder]:
        """List the folders that this computer writes, the readable ones here."""
        return tuple(self.listed)

    def readable(self) -> Sequence[SharedFolder]:
        """List the folders that this computer may read."""
        return tuple(self.listed)


def _place(name: str = "Invented disk A") -> BackupPlace:
    keeper, organisation = PersonId(uuid.UUID(int=1)), OrganisationId(uuid.UUID(int=2))
    return BackupPlace.create(name, BackupPlaceKind.DISK, keeper, organisation)


CLOUD_ACTS: Final[dict[str, Callable[[SignedInMediaCloud], object]]] = {
    "copy_file": lambda cloud: cloud.copy_file(
        A_FILE, "/cards/CARD01", PurePosixPath("CARD01/IMG_0001.JPG"), FolderKind.SHARED_FOLDER
    ),
    "free_space": lambda cloud: cloud.free_space(),
    "restore_file": lambda cloud: cloud.restore_file(MEDIUM, b"x", FolderKind.SHARED_FOLDER),
    "hash_of": lambda cloud: cloud.hash_of(MEDIUM, FolderKind.SHARED_FOLDER),
    "reachable": lambda cloud: cloud.reachable(),
    "fetch": lambda cloud: cloud.fetch(MEDIUM),
    "fetch_from": lambda cloud: cloud.fetch_from(MEDIUM, FolderKind.SHARED_FOLDER),
    "cloud_for": lambda cloud: cloud.cloud_for([MEDIUM]),
}
PLACE_ACTS: Final[dict[str, Callable[[SignedInBackupPlaces], object]]] = {
    "keep_location": lambda places: places.keep_location(_place(), "/media/invented-disk"),
    "keep_password": lambda places: places.keep_password("invented words"),
    "free_space": lambda places: places.free_space(PLACE),
    "copy_and_check": lambda places: places.copy_and_check(PLACE, MEDIUM, b"x", None),
    "check_copy": lambda places: places.check_copy(PLACE, MEDIUM, A_FINGERPRINT, None),
    "lock_coordinators_part": lambda places: places.lock_coordinators_part(PLACE, PASSWORD),
    "remove_listed_files": lambda places: places.remove_listed_files(PLACE, {MEDIUM}, [PASSWORD]),
    "restore_record_files": lambda places: places.restore_record_files(None, None),
    "connected": lambda places: places.connected(PLACE),
    "problem": lambda places: places.problem("/media/invented-disk"),
    "opens_coordinators_part": lambda places: places.opens_coordinators_part(PLACE, "words"),
    "read_file": lambda places: places.read_file(PLACE, MEDIUM, None),
}


EVERY_ACT: Final = [f"cloud {name}" for name in CLOUD_ACTS] + [
    f"place {name}" for name in PLACE_ACTS
]


def _run(act: str, names: RcloneNames | None, folders: FakeFolders, data: Path) -> object:
    """Make the store that an act of EVERY_ACT names, then run the act on it."""
    store, _, name = act.partition(" ")
    if store == "cloud":
        return CLOUD_ACTS[name](SignedInMediaCloud(names, folders, no_recorded_path))
    return PLACE_ACTS[name](SignedInBackupPlaces(names, folders, data))


@pytest.mark.parametrize("act", EVERY_ACT)
def test_before_a_founding_each_call_refuses_without_reaching_rclone_or_the_data_folder(
    act: str, tmp_path: Path
) -> None:
    names = FakeNames()

    with pytest.raises(StoreOutOfReachError, match="founded or joined no organisation"):
        _run(act, names, FakeFolders(), tmp_path)

    assert (names.asked, names.control.calls) == ([], [])
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("act", EVERY_ACT)
def test_a_core_without_rclone_refuses_each_call(act: str, tmp_path: Path) -> None:
    with pytest.raises(StoreOutOfReachError, match="runs no rclone"):
        _run(act, None, FakeFolders([SHARED]), tmp_path)

    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("act", EVERY_ACT)
def test_a_folder_that_no_signed_in_storage_holds_refuses_each_call(
    act: str, tmp_path: Path
) -> None:
    names = FakeNames(signed_in=False)

    with pytest.raises(StoreOutOfReachError, match="no storage is signed in") as refused:
        _run(act, names, FakeFolders([SHARED]), tmp_path)

    # The local API answers a CloudStoreError with 503, and Media's code reads a ConnectionError
    # as a store that does not answer, since it may not import Synchronisation's errors.
    assert isinstance(refused.value, CloudStoreError)
    assert isinstance(refused.value, ConnectionError)
    assert isinstance(refused.value.__cause__, CloudStoreError)
    assert not names.control.calls
    assert not list(tmp_path.iterdir())


def test_a_drive_that_is_not_mounted_refuses_through_the_running_core_s_store(
    tmp_path: Path,
) -> None:
    # The store of the running core holds a path only inside a drive (D-812); the control's
    # address answers nothing, so a call that reached rclone would fail otherwise.
    control = RcloneControl(listening_at("http://127.0.0.1:9/"))
    store = over_drives(control, ROOT, FakeNetworkDrives())
    places = SignedInBackupPlaces(store, FakeFolders([SHARED]), tmp_path)

    with pytest.raises(StoreOutOfReachError, match="no storage is signed in"):
        places.free_space(PLACE)


def test_the_cloud_store_reaches_the_shared_folder_by_rclone_s_name() -> None:
    names = FakeNames()
    cloud = SignedInMediaCloud(names, FakeFolders([SHARED]), no_recorded_path)

    free = cloud.free_space()

    assert free == names.control.free
    assert names.control.calls == [("operations/about", {"fs": f"invented-drive:{ROOT}/shared"})]


def test_a_computer_that_may_not_read_the_coordinators_folder_fetches_from_the_shared_one() -> None:
    names = FakeNames()
    cloud = SignedInMediaCloud(names, FakeFolders([SHARED]), no_recorded_path)

    # The fetch finds no copy, and it looked only in the shared folder (D-354).
    with pytest.raises(FileNotFoundError):
        cloud.fetch(MEDIUM)

    looked = [params["fs"] for command, params in names.control.calls if command.endswith("stat")]
    assert looked == [f"invented-drive:{ROOT}/shared"]
    calls = len(names.control.calls)
    with pytest.raises(StoreOutOfReachError, match="may not read the organisation's Coordinators"):
        cloud.restore_file(MEDIUM, b"x", FolderKind.COORDINATORS_FOLDER)
    with pytest.raises(StoreOutOfReachError, match="may not read"):
        cloud.hash_of(MEDIUM, FolderKind.COORDINATORS_FOLDER)
    assert len(names.control.calls) == calls


class _SilentAtDownloads(FakeControl):
    """rclone over a store that lists the file, then fails while it downloads it."""

    def call(self, command: str, params: Mapping[str, object]) -> dict[str, object]:
        """Find every file, and answer any other command as the fake does."""
        if command == "operations/stat":
            return {"item": dict(params)}
        return super().call(command, params)

    def download(self, fs: str, path: str) -> bytes:
        """Fail as a store that does not answer."""
        message = f"the invented store does not give {path} under {fs}"
        raise CloudStoreError(message)


def test_a_download_from_one_folder_raises_the_503_error_when_the_store_fails() -> None:
    names = FakeNames(control=_SilentAtDownloads())
    folders = FakeFolders([SHARED])
    cloud = SignedInMediaCloud(names, folders, lambda _: PurePosixPath("CARD01/IMG_0001.JPG"))

    with pytest.raises(CloudStoreError):
        cloud.fetch_from(MEDIUM, FolderKind.SHARED_FOLDER)


def test_a_coordinator_s_computer_fetches_from_the_coordinators_folder_first() -> None:
    names = FakeNames()
    cloud = SignedInMediaCloud(names, FakeFolders([SHARED, COORDINATORS]), no_recorded_path)

    with pytest.raises(FileNotFoundError):
        cloud.fetch(MEDIUM)

    looked = [params["fs"] for command, params in names.control.calls if command.endswith("stat")]
    assert looked == [f"invented-drive:{ROOT}/coordinators", f"invented-drive:{ROOT}/shared"]
    names.control.calls.clear()
    # A download from one folder looks there alone, so a file elsewhere never stands in for it.
    with pytest.raises(FileNotFoundError):
        cloud.fetch_from(MEDIUM, FolderKind.SHARED_FOLDER)
    looked = [params["fs"] for command, params in names.control.calls if command.endswith("stat")]
    assert looked == [f"invented-drive:{ROOT}/shared"]


def test_the_store_for_a_thread_apart_reads_the_folders_and_the_paths_before_it_leaves() -> None:
    # Only the core's thread may read the files that keep both, so a download that runs apart
    # finds each of its media with what the call read (D-1057, D-1059).
    names = FakeNames()
    folders = FakeFolders([SHARED])
    read: list[MediaId] = []

    def recorded(medium: MediaId) -> PurePosixPath:
        read.append(medium)
        return PurePosixPath("CAM03_R1/IMG_0001.JPG")

    cloud = SignedInMediaCloud(names, folders, recorded).cloud_for([MEDIUM])
    before_it_leaves, asked = list(read), list(names.asked)
    folders.listed.clear()
    read.clear()

    with pytest.raises(FileNotFoundError):
        cloud.fetch(MEDIUM)

    looked = [params["remote"] for command, params in names.control.calls if "stat" in command]
    assert looked == ["media/CAM03_R1/IMG_0001.JPG"]
    assert (before_it_leaves, read, names.asked) == ([MEDIUM], [], asked)


def test_each_call_reads_the_folders_again_so_a_founding_while_the_core_runs_counts() -> None:
    folders = FakeFolders()
    cloud = SignedInMediaCloud(FakeNames(), folders, no_recorded_path)
    with pytest.raises(StoreOutOfReachError):
        cloud.free_space()

    folders.listed.append(SHARED)

    assert cloud.free_space() > 0


def test_each_call_asks_the_store_again_so_a_sign_in_while_the_core_runs_counts(
    tmp_path: Path,
) -> None:
    names = FakeNames(signed_in=False)
    places = SignedInBackupPlaces(names, FakeFolders([SHARED]), tmp_path)
    with pytest.raises(StoreOutOfReachError):
        places.keep_password("invented words")

    names.signed_in = True

    assert places.keep_password("invented words") == ProtectedPassword("obscured invented words")


def test_the_places_keep_their_locations_in_a_file_of_the_data_folder(tmp_path: Path) -> None:
    names = FakeNames()
    place = _place()
    location = (tmp_path / "invented backup disk").as_posix()
    keeping = SignedInBackupPlaces(names, FakeFolders([SHARED]), tmp_path / "pacha")

    keeping.keep_location(place, location)
    # A later call makes its destination again, and it finds the place through the same file.
    connected = SignedInBackupPlaces(names, FakeFolders([SHARED]), tmp_path / "pacha").connected(
        place.id
    )

    assert (tmp_path / "pacha" / BACKUP_PLACES_FILE).is_file()
    assert connected
    assert names.control.calls[-1] == ("operations/list", {"fs": location, "remote": ""})


@pytest.mark.parametrize(
    ("location", "reason"),
    [
        ("invented-drive:Copies", BackupPlaceProblemReason.IN_CLOUD_STORE_ACCOUNT),
        ("other-account:Copies", BackupPlaceProblemReason.NOT_RECORDED_AS_ORGANISATION_PLACE),
        ("pacha/media/copies", BackupPlaceProblemReason.SAME_DISK_AS_LOCAL_STORE),
    ],
    ids=["account of the cloud store", "another account", "disk of the local store"],
)
def test_a_place_may_share_neither_the_cloud_store_s_account_nor_the_local_store_s_disk(
    location: str, reason: BackupPlaceProblemReason, tmp_path: Path
) -> None:
    # The local store lies in the folder «media» of the data folder, and the cloud store in the
    # account «invented-drive» (UC-15 E4).
    data = tmp_path / "pacha"
    (data / "media").mkdir(parents=True)
    places = SignedInBackupPlaces(FakeNames(), FakeFolders([SHARED]), data)
    asked = str(tmp_path / location) if location.startswith("pacha/") else location

    assert places.problem(asked) is reason


def test_the_destination_learns_the_organisation_s_folder_from_the_store() -> None:
    names = FakeNames()
    places = SignedInBackupPlaces(names, FakeFolders([SHARED]), Path("/data/pacha"))

    places.problem("other-account:Copies")

    assert names.asked == [ORGANISATION_FOLDER, SHARED.folder]


def test_media_asks_for_no_folder_that_is_not_the_organisation_s() -> None:
    names = FakeNames()
    elsewhere = SharedFolder(folder="Elsewhere/records", shared_by="")
    cloud = SignedInMediaCloud(names, FakeFolders([elsewhere, SHARED]), no_recorded_path)

    cloud.free_space()

    assert names.asked == [ORGANISATION_FOLDER, SHARED.folder]
