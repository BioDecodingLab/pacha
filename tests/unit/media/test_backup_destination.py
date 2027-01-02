"""How RcloneBackupDestination checks a cloud copy and finds a locked original (UC-15).

A fake remote control stands in for rclone's daemon (C12 of D-1066). It reports the hashes that a
test names, as Google Drive reports SHA-256, SHA-1 and MD5 and OneDrive QuickXorHash alone
(D-584). The fake computes SHA-256, SHA-1 and MD5 with hashlib, apart from the Rust digests that
the destination uses, and takes QuickXorHash from those digests, which the Rust loop's own tests
check against rclone. A locked file lies under a root whose connection string names its
password, so the fake finds it only under that password, as rclone's crypt layer does.
"""

import dataclasses
import hashlib
import uuid
from collections.abc import Mapping
from pathlib import Path
from typing import Final

import pytest

from pacha.media import backup_destination
from pacha.media.backup_destination import MEDIA_FOLDER, RcloneBackupDestination
from pacha.media.card_files import MediaDigests
from pacha.media.domain import BackupPlace, ProtectedPassword
from pacha.shared_kernel.enumerations import BackupPlaceKind, BackupPlaceProblemReason
from pacha.shared_kernel.identifiers import BackupPlaceId, MediaId, OrganisationId, PersonId

CONTENT = b"an invented photo of a forest trail"
MEDIUM = MediaId(uuid.UUID(int=11))
ROOT = "backup-account:pacha"
ACCOUNT_REMOTE = "pacha-drive-0123456789abcdef"
OLDER = ProtectedPassword("an older invented obscured form")
NEWER = ProtectedPassword("a newer invented obscured form")


def _reference(hash_type: str, content: bytes) -> str:
    """Give a provider's hash of the content, as the provider computes it."""
    if hash_type == "quickxor":
        return MediaDigests.of(content).quick_xor.hex()
    return hashlib.new(hash_type, content).hexdigest()


@dataclasses.dataclass
# pylint: disable-next=too-many-instance-attributes  # One per behaviour of rclone a test sets.
class FakeControl:
    """rclone's remote control over files in memory.

    Attributes:
        hashes: The hashes that the account computes, as operations/fsinfo lists them.
        files: Each file's bytes, by its root and path.
        spoil: Whether an upload writes other bytes than it was given.
        asked: The hash types that operations/hashsum was asked for, in order.
        downloads: How many files were read back.
        unreadable: Whether a read fails, as rclone's crypt layer refuses a spoiled locked file.
        answers: Whether the daemon still answers once a read failed.
        unlisted: Whether listing a place fails, as for a disk that is not plugged in.
        ended: Whether rclone ended during the question that fails. The system reports its end
            late, so PACHA starts another one only at its next question.
        address: Where the rclone that runs now listens.
    """

    hashes: list[str]
    files: dict[tuple[str, str], bytes] = dataclasses.field(default_factory=dict)
    spoil: bool = False
    asked: list[str] = dataclasses.field(default_factory=list)
    downloads: int = 0
    unreadable: bool = False
    answers: bool = True
    unlisted: bool = False
    ended: bool = False
    address: str = "http://127.0.0.1:9/"

    def call(self, command: str, params: Mapping[str, object]) -> dict[str, object]:
        """Answer the few commands of a backup."""
        if command == "core/version" and self.ended:
            self.address = "http://127.0.0.1:10/"
        if command == "core/version" and not self.answers:
            message = "rclone's remote control did not answer"
            raise ConnectionError(message)
        if command == "operations/list" and self.unlisted:
            message = "directory not found"
            raise FileNotFoundError(message)
        if command == "operations/fsinfo":
            return {"Hashes": self.hashes}
        if command == "operations/stat":
            held = (str(params["fs"]), str(params["remote"])) in self.files
            return {"item": {"Name": params["remote"]} if held else None}
        if command == "operations/deletefile":
            del self.files[str(params["fs"]), str(params["remote"])]
            return {}
        if command == "operations/hashsum":
            hash_type = str(params["hashType"])
            self.asked.append(hash_type)
            fs, _, path = str(params["fs"]).partition(f"/{MEDIA_FOLDER}/")
            content = self.files.get((fs, f"{MEDIA_FOLDER}/{path}"))
            if content is None:
                return {"hashsum": []}
            return {"hashsum": [f"{_reference(hash_type, content)}  {path}"]}
        return {}

    def upload(self, fs: str, folder: str, name: str, content: bytes) -> None:
        """Keep the file, spoiled when the test asks for it."""
        self.files[fs, f"{folder}/{name}"] = content + b"spoiled" if self.spoil else content

    def download(self, fs: str, path: str) -> bytes:
        """Read a file back, or fail as rclone does for a file the remote lacks."""
        self.downloads += 1
        if (fs, path) not in self.files or self.unreadable:
            raise FileNotFoundError(path)
        return self.files[fs, path]


def _destination(
    tmp_path: Path, control: FakeControl, kind: BackupPlaceKind
) -> tuple[RcloneBackupDestination, BackupPlaceId]:
    destination = RcloneBackupDestination(
        control, tmp_path / "backup_places.json", local_store=tmp_path, cloud_store="cloud:pacha"
    )
    place = BackupPlace.create(
        "Cuenta A", kind, PersonId(uuid.UUID(int=1)), OrganisationId(uuid.UUID(int=2))
    )
    destination.keep_location(place, ROOT)
    return destination, place.id


@pytest.mark.parametrize("hash_type", ["quickxor", "sha1", "md5", "sha256"])
def test_a_cloud_copy_passes_by_the_one_hash_its_account_offers(
    tmp_path: Path, hash_type: str
) -> None:
    control = FakeControl(hashes=[hash_type])
    destination, place = _destination(tmp_path, control, BackupPlaceKind.CLOUD_ACCOUNT)

    passed = destination.copy_and_check(place, MEDIUM, CONTENT, None)

    assert passed
    assert control.asked == [hash_type]
    assert control.downloads == 0


@pytest.mark.parametrize("hash_type", ["quickxor", "sha1", "md5", "sha256"])
def test_a_spoiled_cloud_copy_fails_by_the_one_hash_its_account_offers(
    tmp_path: Path, hash_type: str
) -> None:
    control = FakeControl(hashes=[hash_type], spoil=True)
    destination, place = _destination(tmp_path, control, BackupPlaceKind.CLOUD_ACCOUNT)

    assert not destination.copy_and_check(place, MEDIUM, CONTENT, None)


@pytest.mark.parametrize(
    ("offered", "used"),
    [
        (["md5", "sha1", "quickxor", "sha256"], "sha256"),
        (["md5", "sha1", "quickxor"], "quickxor"),
        (["md5", "sha1"], "sha1"),
        (["crc32", "md5"], "md5"),
    ],
)
def test_a_cloud_copy_is_checked_by_the_best_hash_offered(
    tmp_path: Path, offered: list[str], used: str
) -> None:
    control = FakeControl(hashes=offered)
    destination, place = _destination(tmp_path, control, BackupPlaceKind.CLOUD_ACCOUNT)

    destination.copy_and_check(place, MEDIUM, CONTENT, None)

    assert control.asked == [used]


def test_an_account_without_a_known_hash_reads_the_copy_back(tmp_path: Path) -> None:
    control = FakeControl(hashes=["crc32"], spoil=True)
    destination, place = _destination(tmp_path, control, BackupPlaceKind.CLOUD_ACCOUNT)

    passed = destination.copy_and_check(place, MEDIUM, CONTENT, None)

    assert not passed
    assert control.downloads == 1


@pytest.mark.parametrize("kind", list(BackupPlaceKind))
def test_checking_again_a_copy_that_left_the_place_fails(
    tmp_path: Path, kind: BackupPlaceKind
) -> None:
    control = FakeControl(hashes=["sha256"])
    destination, place = _destination(tmp_path, control, kind)
    fingerprint = MediaDigests.of(CONTENT).fingerprint

    destination.copy_and_check(place, MEDIUM, CONTENT, None)
    before = control.downloads
    kept = destination.check_copy(place, MEDIUM, fingerprint, None)
    read_back = control.downloads - before
    control.files.clear()
    gone = destination.check_copy(place, MEDIUM, fingerprint, None)

    assert kept
    assert not gone
    # A disk reads the copy back; a cloud account answers with its own SHA-256 (D-584).
    assert read_back == (1 if kind is BackupPlaceKind.DISK else 0)


def test_a_drop_finds_an_original_under_each_password_given(tmp_path: Path) -> None:
    control = FakeControl(hashes=[])
    destination, place = _destination(tmp_path, control, BackupPlaceKind.DISK)
    destination.copy_and_check(place, MEDIUM, CONTENT, OLDER)

    destination.remove_listed_files(place, {MEDIUM}, [NEWER])
    kept = dict(control.files)
    destination.remove_listed_files(place, {MEDIUM}, [NEWER, OLDER])

    assert len(kept) == 1
    assert not control.files


@pytest.mark.parametrize("locked", [None, OLDER], ids=["plain part", "locked part"])
def test_a_copy_that_rclone_cannot_read_back_fails_its_check(
    tmp_path: Path, locked: ProtectedPassword | None
) -> None:
    control = FakeControl(hashes=[])
    destination, place = _destination(tmp_path, control, BackupPlaceKind.DISK)
    fingerprint = MediaDigests.of(CONTENT).fingerprint
    destination.copy_and_check(place, MEDIUM, CONTENT, locked)
    control.unreadable = True

    checked_again = destination.check_copy(place, MEDIUM, fingerprint, locked)
    copied = destination.copy_and_check(place, MEDIUM, CONTENT, locked)

    assert not checked_again
    assert not copied


def test_a_read_back_that_finds_the_daemon_silent_raises(tmp_path: Path) -> None:
    control = FakeControl(hashes=[])
    destination, place = _destination(tmp_path, control, BackupPlaceKind.DISK)
    fingerprint = MediaDigests.of(CONTENT).fingerprint
    destination.copy_and_check(place, MEDIUM, CONTENT, OLDER)
    control.unreadable = True
    control.answers = False

    # The copy's state stays unknown, so the run fails without judging it.
    with pytest.raises(ConnectionError):
        destination.check_copy(place, MEDIUM, fingerprint, OLDER)


def test_an_rclone_that_ended_during_a_read_back_judges_no_copy(tmp_path: Path) -> None:
    control = FakeControl(hashes=[])
    destination, place = _destination(tmp_path, control, BackupPlaceKind.DISK)
    fingerprint = MediaDigests.of(CONTENT).fingerprint
    destination.copy_and_check(place, MEDIUM, CONTENT, None)
    control.unreadable = True
    control.ended = True

    # The error of the read-back itself goes on, since the next rclone answers every question.
    with pytest.raises(FileNotFoundError, match=str(MEDIUM)):
        destination.check_copy(place, MEDIUM, fingerprint, None)


def test_a_place_that_lists_is_connected_and_one_that_fails_or_is_unknown_is_not(
    tmp_path: Path,
) -> None:
    control = FakeControl(hashes=[])
    destination, place = _destination(tmp_path, control, BackupPlaceKind.DISK)
    listed = destination.connected(place)
    control.unlisted = True

    unplugged = destination.connected(place)

    assert (listed, unplugged) == (True, False)
    assert not destination.connected(BackupPlaceId(uuid.UUID(int=99)))


def test_a_silent_daemon_is_no_unplugged_place(tmp_path: Path) -> None:
    control = FakeControl(hashes=[], unlisted=True, answers=False)
    destination, place = _destination(tmp_path, control, BackupPlaceKind.DISK)

    with pytest.raises(ConnectionError):
        destination.connected(place)


@pytest.mark.parametrize(
    ("location", "problem"),
    [
        ("C:\\Respaldos PACHA", BackupPlaceProblemReason.SAME_DISK_AS_LOCAL_STORE),
        ("/store-disk/new/backups", BackupPlaceProblemReason.SAME_DISK_AS_LOCAL_STORE),
        ("cloud:Respaldos", BackupPlaceProblemReason.IN_CLOUD_STORE_ACCOUNT),
        ("own-onedrive:respaldos", BackupPlaceProblemReason.NOT_RECORDED_AS_ORGANISATION_PLACE),
        ("/other-disk/backups", BackupPlaceProblemReason.NOT_RECORDED_AS_ORGANISATION_PLACE),
        (ROOT, None),
    ],
)
def test_a_location_is_refused_for_its_disk_its_account_or_no_record(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    location: str,
    problem: BackupPlaceProblemReason | None,
) -> None:
    # The store lies on the disk of tmp_path; every folder outside it, and every Windows drive,
    # reads as the disk named first in its path, so the test needs no second disk.
    def disk_of(folder: Path, *, walk_up: bool) -> str:
        del walk_up  # Every folder here reads as a disk of its own, found or not.
        if folder == tmp_path or ":" in str(folder):
            return "store-disk"
        return folder.absolute().parts[1]

    monkeypatch.setattr(backup_destination, "_disk_of", disk_of)
    destination, _ = _destination(tmp_path, FakeControl(hashes=[]), BackupPlaceKind.CLOUD_ACCOUNT)

    found = destination.problem(location)

    assert found is problem


@pytest.mark.parametrize(
    ("location", "problem"),
    [
        (f"{ACCOUNT_REMOTE}:Respaldos", BackupPlaceProblemReason.IN_CLOUD_STORE_ACCOUNT),
        (
            f"{ACCOUNT_REMOTE},root_folder_id=2Xyz:",
            BackupPlaceProblemReason.IN_CLOUD_STORE_ACCOUNT,
        ),
        (
            "pacha-drive-fedcba9876543210:Respaldos",
            BackupPlaceProblemReason.NOT_RECORDED_AS_ORGANISATION_PLACE,
        ),
    ],
    ids=["the account's drive", "another folder of the account", "another account"],
)
def test_a_cloud_store_in_a_folder_of_an_account_holds_the_whole_account(
    tmp_path: Path, location: str, problem: BackupPlaceProblemReason
) -> None:
    destination = RcloneBackupDestination(
        FakeControl(hashes=[]),
        tmp_path / "backup_places.json",
        local_store=tmp_path,
        cloud_store=f"{ACCOUNT_REMOTE},root_folder_id=1AbC:shared",
    )

    assert destination.problem(location) is problem


def test_a_new_folder_reads_as_the_disk_of_the_folder_above_it(tmp_path: Path) -> None:
    destination, _ = _destination(tmp_path, FakeControl(hashes=[]), BackupPlaceKind.CLOUD_ACCOUNT)

    found = destination.problem(str(tmp_path / "new" / "backups"))

    assert found is BackupPlaceProblemReason.SAME_DISK_AS_LOCAL_STORE


def test_a_recorded_disk_that_is_not_plugged_in_is_no_disk_of_the_local_store(
    tmp_path: Path,
) -> None:
    # On Linux the disk's folder under «/media/<user>» disappears with the disk, and the folder
    # above it lies on the system disk beside the local store (UC-15 E1.1).
    store = tmp_path / "home" / "pacha"
    store.mkdir(parents=True)
    (tmp_path / "media").mkdir()
    unplugged = tmp_path / "media" / "DISK-A"
    destination = RcloneBackupDestination(
        FakeControl(hashes=[]),
        tmp_path / "backup_places.json",
        local_store=store,
        cloud_store="cloud:pacha",
    )
    place = BackupPlace.create(
        "Disco A",
        BackupPlaceKind.DISK,
        PersonId(uuid.UUID(int=1)),
        OrganisationId(uuid.UUID(int=2)),
    )
    destination.keep_location(place, str(unplugged))

    found = destination.problem(str(unplugged))

    assert not unplugged.exists()
    assert found is None


@pytest.mark.parametrize(
    "location",
    [
        pytest.param("D:\\", id="a Windows drive"),
        pytest.param("\\\\files-server\\backup", id="a Windows share"),
        pytest.param("/Volumes/BACKUP_1", id="a macOS volume"),
    ],
)
def test_a_drive_a_share_or_a_volume_is_a_folder_whose_disk_decides(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, location: str
) -> None:
    # Each location is a folder of this computer and never an rclone remote, so its disk
    # decides. Here every folder reads as the local store's disk, which only a folder can share
    # (UC-15 E4.1).
    def disk_of(folder: Path, *, walk_up: bool) -> str:
        del folder, walk_up  # Every folder reads as the store's disk.
        return "store-disk"

    monkeypatch.setattr(backup_destination, "_disk_of", disk_of)
    destination, _ = _destination(tmp_path, FakeControl(hashes=[]), BackupPlaceKind.CLOUD_ACCOUNT)

    found = destination.problem(location)

    assert found is BackupPlaceProblemReason.SAME_DISK_AS_LOCAL_STORE


# The organisation's folder on a network drive, mounted at «/office-drive» or as the drive «Z:» of
# a Windows computer. The core names the folder on «Z:» from the drive's own root, as rclone's
# local backend serves it, and the same folder named from the root, «/Z:/…», reads alike (MB24).
ON_A_MOUNT: Final = "/office-drive/Proyectos/PACHA · Invented Group"
ON_A_LETTER: Final = "/Z:/Proyectos/PACHA · Invented Group"
FROM_THE_LETTER: Final = "Z:/Proyectos/PACHA · Invented Group"


@pytest.mark.parametrize(
    "case",
    [
        (ON_A_MOUNT, "/office-drive/Copias PACHA", BackupPlaceProblemReason.IN_CLOUD_STORE_ACCOUNT),
        (
            ON_A_MOUNT,
            "/other-disk/backups",
            BackupPlaceProblemReason.NOT_RECORDED_AS_ORGANISATION_PLACE,
        ),
        (
            ON_A_MOUNT,
            "/unplugged/backups",
            BackupPlaceProblemReason.NOT_RECORDED_AS_ORGANISATION_PLACE,
        ),
        (ON_A_MOUNT, "/store-disk/backups", BackupPlaceProblemReason.SAME_DISK_AS_LOCAL_STORE),
        (ON_A_LETTER, "Z:/Copias PACHA", BackupPlaceProblemReason.IN_CLOUD_STORE_ACCOUNT),
        (ON_A_LETTER, "/Z:/Copias PACHA", BackupPlaceProblemReason.IN_CLOUD_STORE_ACCOUNT),
        (
            ON_A_LETTER,
            "C:/Copias PACHA",
            BackupPlaceProblemReason.NOT_RECORDED_AS_ORGANISATION_PLACE,
        ),
        (FROM_THE_LETTER, "/Z:/Copias PACHA", BackupPlaceProblemReason.IN_CLOUD_STORE_ACCOUNT),
    ],
    ids=[
        "the store's drive",
        "another disk",
        "a disk not plugged in",
        "the local store's disk",
        "the store's drive letter",
        "the store's drive letter from the root",
        "the system disk beside a drive letter",
        "a store named from its drive letter",
    ],
)
@pytest.mark.parametrize("store_mounted", [True, False], ids=["drive mounted", "drive gone"])
def test_a_folder_on_the_network_drive_of_the_cloud_store_is_in_its_account(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    case: tuple[str, str, BackupPlaceProblemReason],
    store_mounted: bool,  # noqa: FBT001  # pytest hands a parameter by its name.
) -> None:
    cloud_store, location, problem = case

    # Each folder reads as the disk named first in its path, and «/unplugged» as no disk at all.
    # Windows reads a path from the root on its system disk «C:», so «/Z:/…» lies there unless
    # the destination drops the root first (MB24). The cloud store's drive reads as no disk
    # while it is gone, which shares nothing (D-812).
    def disk_of(folder: Path, *, walk_up: bool) -> str | None:
        del walk_up  # Every folder here reads as a disk of its own, found or not.
        parts = folder.as_posix().split("/")
        disk = parts[0] or ("C:" if parts[1].endswith(":") else parts[1])
        if folder == tmp_path:
            disk = "store-disk"
        gone = disk == "unplugged" or (disk in {"office-drive", "Z:"} and not store_mounted)
        return None if gone else disk

    monkeypatch.setattr(backup_destination, "_disk_of", disk_of)
    destination = RcloneBackupDestination(
        FakeControl(hashes=[]),
        tmp_path / "backup_places.json",
        local_store=tmp_path,
        cloud_store=cloud_store,
    )

    found = destination.problem(location)

    on_the_drive = problem is BackupPlaceProblemReason.IN_CLOUD_STORE_ACCOUNT
    expected = BackupPlaceProblemReason.NOT_RECORDED_AS_ORGANISATION_PLACE
    assert found is (problem if store_mounted or not on_the_drive else expected)
