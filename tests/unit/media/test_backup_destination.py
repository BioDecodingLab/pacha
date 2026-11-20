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

import pytest

from pacha.media.backup_destination import MEDIA_FOLDER, RcloneBackupDestination
from pacha.media.card_files import MediaDigests
from pacha.media.domain import BackupPlace, ProtectedPassword
from pacha.shared_kernel.enumerations import BackupPlaceKind
from pacha.shared_kernel.identifiers import BackupPlaceId, MediaId, OrganisationId, PersonId

CONTENT = b"an invented photo of a forest trail"
MEDIUM = MediaId(uuid.UUID(int=11))
ROOT = "backup-account:pacha"
OLDER = ProtectedPassword("an older invented obscured form")
NEWER = ProtectedPassword("a newer invented obscured form")


def _reference(hash_type: str, content: bytes) -> str:
    """Give a provider's hash of the content, as the provider computes it."""
    if hash_type == "quickxor":
        return MediaDigests.of(content).quick_xor.hex()
    return hashlib.new(hash_type, content).hexdigest()


@dataclasses.dataclass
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
    """

    hashes: list[str]
    files: dict[tuple[str, str], bytes] = dataclasses.field(default_factory=dict)
    spoil: bool = False
    asked: list[str] = dataclasses.field(default_factory=list)
    downloads: int = 0
    unreadable: bool = False
    answers: bool = True

    def call(self, command: str, params: Mapping[str, object]) -> dict[str, object]:
        """Answer the few commands of a backup."""
        if command == "core/version" and not self.answers:
            message = "rclone's remote control did not answer"
            raise ConnectionError(message)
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
    destination = RcloneBackupDestination(control, tmp_path / "backup_places.json")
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
