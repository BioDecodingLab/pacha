"""The cloud store's media listing, over a remote control that a test scripts (UC-10 E20, E24).

The scripted control stands where rclone's daemon stands, so a test sets what a provider does that
rclone's local remote never does: it gives no SHA-256, it fails a long listing while the root of
the folder still lists, or it loses a file between the listing and its read-back (QA-9, QA-6).
Every file is invented.
"""

import hashlib
import uuid
from collections.abc import Mapping
from dataclasses import dataclass, field

import pytest

from pacha.media.backup_destination import MEDIA_FOLDER
from pacha.media.cloud_store import RcloneCloudStore
from pacha.shared_kernel.enumerations import FolderKind
from pacha.shared_kernel.identifiers import MediaId
from pacha.synchronisation.ports import CloudStoreUnreachableError
from tests.support.backup_places import no_recorded_path

SHARED = FolderKind.SHARED_FOLDER
ROOT = "drive:shared"


@dataclass
class ScriptedControl:
    """A remote control that answers as a provider with the given behaviour would.

    Attributes:
        files: The bytes of each file under the media folder, by its name.
        gives_hashes: Whether the listing carries each file's SHA-256, as most providers do.
        has_media_folder: Whether the folder holds a media folder at all.
        fails_media_listing: Whether the listing of the media folder fails while the root lists.
        fails_download: Whether reading a file back fails.
        hash_lines: What rclone answers when asked for the hash of one file, or None when no test
            asks. rclone writes the hash in 64 places and then the file's name, as sha256sum does.
        downloaded: The paths that the store read back, in order.
    """

    files: dict[str, bytes]
    gives_hashes: bool = True
    has_media_folder: bool = True
    fails_media_listing: bool = False
    fails_download: bool = False
    hash_lines: list[str] | None = None
    downloaded: list[str] = field(default_factory=list)

    # Where the invented rclone listens, which never ends, so it is no field that a test sets.
    address = "http://127.0.0.1:9/"

    def call(self, command: str, params: Mapping[str, object]) -> dict[str, object]:
        """Answer the listing of the root, of the media folder, the stat of a path and a hash."""
        if self.hash_lines is not None and command == "operations/hashsum":
            return {"hashType": "sha256", "hashsum": self.hash_lines}
        if self.hash_lines is not None and command == "operations/stat":
            return {"item": {"Path": params["remote"]}}
        is_media_folder = params.get("remote") == MEDIA_FOLDER
        if command == "operations/stat" and is_media_folder:
            return {"item": {"Path": MEDIA_FOLDER} if self.has_media_folder else None}
        if command != "operations/list":
            message = f"the test scripted no answer for {command}"
            raise AssertionError(message)
        if not is_media_folder:
            return {"list": []}
        if self.fails_media_listing or not self.has_media_folder:
            message = "the provider did not list the media folder"
            raise CloudStoreUnreachableError(message)
        return {"list": [self._entry(name, content) for name, content in self.files.items()]}

    def upload(self, fs: str, folder: str, name: str, content: bytes) -> None:
        """Refuse: the listing writes nothing."""
        raise AssertionError((fs, folder, name, content))

    def download(self, fs: str, path: str) -> bytes:
        """Give a file's bytes, or fail as a store that lost the connection does."""
        assert fs == ROOT  # nosec B101 # The test lists one folder.
        self.downloaded.append(path)
        if self.fails_download:
            message = "the provider lost the connection"
            raise CloudStoreUnreachableError(message)
        return self.files[path.removeprefix(f"{MEDIA_FOLDER}/")]

    def _entry(self, name: str, content: bytes) -> dict[str, object]:
        entry: dict[str, object] = {"Path": f"{MEDIA_FOLDER}/{name}"}
        if self.gives_hashes:
            entry["Hashes"] = {"sha256": hashlib.sha256(content).hexdigest()}
        return entry


def _store(control: ScriptedControl) -> RcloneCloudStore:
    return RcloneCloudStore(control, {SHARED: ROOT}, no_recorded_path)


def test_a_file_that_the_provider_gives_no_sha_256_is_read_back_and_hashed() -> None:
    medium = MediaId(uuid.uuid4())
    control = ScriptedControl(
        {str(medium): b"a photo of a puma", "puma.jpg": b"another puma"}, gives_hashes=False
    )

    listed = _store(control).listing(SHARED)

    assert [(found.name, found.sha256) for found in listed] == sorted(
        [
            (str(medium), hashlib.sha256(b"a photo of a puma").hexdigest()),
            ("puma.jpg", hashlib.sha256(b"another puma").hexdigest()),
        ]
    )
    assert sorted(control.downloaded) == sorted(
        [f"{MEDIA_FOLDER}/{medium}", f"{MEDIA_FOLDER}/puma.jpg"]
    )


def test_a_file_that_the_provider_hashes_is_not_read_back() -> None:
    medium = MediaId(uuid.uuid4())
    control = ScriptedControl({str(medium): b"a photo of a puma"})

    listed = _store(control).listing(SHARED)

    assert [found.sha256 for found in listed] == [hashlib.sha256(b"a photo of a puma").hexdigest()]
    assert not control.downloaded


@pytest.mark.parametrize(
    "hash_lines",
    [[f"{'':64}  puma.jpg"], []],
    ids=["no hash for this file", "no hash for any file"],
)
def test_a_file_whose_hash_the_provider_lacks_is_read_back(hash_lines: list[str]) -> None:
    # Google Drive holds no SHA-256 for some files that went up before 2018, and OneDrive for none.
    control = ScriptedControl({"puma.jpg": b"a photo of a puma"}, hash_lines=hash_lines)

    found = _store(control).sha256_of(SHARED, "puma.jpg")

    assert found == hashlib.sha256(b"a photo of a puma").hexdigest()
    assert control.downloaded == [f"{MEDIA_FOLDER}/puma.jpg"]


def test_a_hash_in_capitals_reads_as_the_listing_gives_it() -> None:
    sha256 = hashlib.sha256(b"a photo of a puma").hexdigest()
    control = ScriptedControl(
        {"puma.jpg": b"a photo of a puma"}, hash_lines=[f"{sha256.upper()}  puma.jpg"]
    )

    found = _store(control).sha256_of(SHARED, "puma.jpg")

    assert (found, control.downloaded) == (sha256, [])


def test_a_listing_that_fails_on_a_media_folder_that_exists_is_no_empty_folder() -> None:
    control = ScriptedControl({str(uuid.uuid4()): b"a photo of a puma"}, fails_media_listing=True)

    with pytest.raises(ConnectionError):
        _store(control).listing(SHARED)


def test_a_folder_that_holds_no_media_folder_lists_no_file() -> None:
    control = ScriptedControl({}, has_media_folder=False)

    assert _store(control).listing(SHARED) == []


def test_a_read_back_that_fails_leaves_no_partial_listing() -> None:
    control = ScriptedControl(
        {str(uuid.uuid4()): b"a photo of a puma"}, gives_hashes=False, fails_download=True
    )

    with pytest.raises(ConnectionError):
        _store(control).listing(SHARED)
