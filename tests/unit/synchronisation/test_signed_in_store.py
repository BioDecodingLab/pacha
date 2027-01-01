"""The running core's store sends each path to its storage, and refuses every other path (D-591).

A path starts with the remote of an account on Google Drive or OneDrive, or lies in a network
drive, which needs no sign-in (D-812). Any other path raises CloudStoreError before rclone hears of
it. The address of the control below answers nothing, so a call that reached rclone would fail
otherwise. The tests of a web storage play rclone and the storage's API, and the integration tests
of ``test_shared_folders_rclone.py`` run a real rclone.
"""

from collections.abc import Callable, Mapping
from pathlib import PurePath, PurePosixPath, PureWindowsPath
from typing import Final

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.synchronisation.adapters import signed_in_store
from pacha.synchronisation.adapters.rclone import RcloneControl
from pacha.synchronisation.adapters.signed_in_store import SignedInStore
from pacha.synchronisation.adapters.store_changes import GRAPH_API, ApiReply
from pacha.synchronisation.ports import (
    CloudStore,
    CloudStoreError,
    ListingMark,
    StoreChanges,
    StoredFileMissingError,
)
from tests.support.network_drive import FakeNetworkDrives
from tests.support.rclones import listening_at
from tests.support.shared_folder_replies import ScriptedApi

_DRIVE: Final = PurePosixPath("/mnt/office")
# Port 9 is the discard port, which nothing on the node serves, so a call there would fail.
_NOWHERE: Final = RcloneControl(listening_at("http://127.0.0.1:9/"))
_ACTS: Final[dict[str, Callable[[CloudStore, str], object]]] = {
    "write_file": lambda store, path: store.write_file(path, b"{}"),
    "read_file": lambda store, path: store.read_file(path),
    "list_files": lambda store, path: store.list_files(path),
    "list_folders": lambda store, path: store.list_folders(path),
    "remove_file": lambda store, path: store.remove_file(path),
    "make_folder": lambda store, path: store.make_folder(path),
    "make_folders": lambda store, path: store.make_folders(path, ["shared", "coordinators"]),
    "remove_folder": lambda store, path: store.remove_folder(path),
}
_LISTINGS: Final[dict[str, Callable[[StoreChanges, str], object]]] = {
    "list_whole": lambda store, path: store.list_whole(path),
    "list_folder": lambda store, path: store.list_folder(path),
    "identifier_of": lambda store, path: store.identifier_of(path),
    "changes_since": lambda store, path: store.changes_since(path, ListingMark("1")),
}


@pytest.mark.parametrize("act", _ACTS.values(), ids=_ACTS.keys())
@pytest.mark.parametrize(
    "path",
    [
        "My Drive/PACHA · Invented Group",
        "pacha-drive-0123/1AbC",
        "mnt/office drive 2/PACHA · Invented Group",
        "mnt",
    ],
    ids=["no remote", "no remote of PACHA's", "drive whose name only starts alike", "above it"],
)
def test_a_path_outside_every_drive_waits_for_a_sign_in(
    act: Callable[[CloudStore, str], object], path: str
) -> None:
    store = SignedInStore(_NOWHERE, FakeNetworkDrives([_DRIVE]))

    with pytest.raises(CloudStoreError, match="no storage is signed in"):
        act(store, path)


@pytest.mark.parametrize("act", _LISTINGS.values(), ids=_LISTINGS.keys())
def test_a_listing_of_a_path_outside_every_drive_waits_for_a_sign_in(
    act: Callable[[StoreChanges, str], object],
) -> None:
    store = SignedInStore(_NOWHERE, FakeNetworkDrives([_DRIVE]))

    with pytest.raises(CloudStoreError, match="no storage is signed in"):
        act(store, "My Drive/PACHA · Invented Group/shared/records")


def test_a_drive_s_folder_is_named_by_the_empty_path_without_asking_rclone() -> None:
    store = SignedInStore(_NOWHERE, FakeNetworkDrives([_DRIVE]))

    named = store.identifier_of("mnt/office/PACHA · Invented Group/shared/records")

    assert named == ""


@pytest.mark.parametrize("act", _ACTS.values(), ids=_ACTS.keys())
def test_without_rclone_even_a_drive_s_path_is_refused(
    act: Callable[[CloudStore, str], object],
) -> None:
    store = SignedInStore(None, FakeNetworkDrives([_DRIVE]))

    with pytest.raises(CloudStoreError, match="runs no rclone"):
        act(store, "mnt/office/PACHA · Invented Group")


@given(name=st.text(st.characters(exclude_characters="/"), min_size=1))
def test_a_computer_without_drives_refuses_any_path(name: str) -> None:
    store = SignedInStore(_NOWHERE, FakeNetworkDrives())

    with pytest.raises(CloudStoreError, match="no storage is signed in"):
        store.list_folders(f"mnt/{name}")


# rclone reads a Windows drive's folder from the drive's own root, and Media's backup destination
# reads «Z:/…» as a folder of this computer (MB24).
@pytest.mark.parametrize(
    ("drive", "path", "named"),
    [
        (
            _DRIVE,
            "mnt/office/PACHA · Invented Group/shared",
            "/mnt/office/PACHA · Invented Group/shared",
        ),
        (
            PureWindowsPath("Z:\\"),
            "Z:/PACHA · Invented Group/shared",
            "Z:/PACHA · Invented Group/shared",
        ),
    ],
    ids=["a mounted drive", "a Windows drive"],
)
def test_rclone_names_a_drive_s_path_as_a_folder_of_its_local_backend(
    drive: PurePath, path: str, named: str
) -> None:
    store = SignedInStore(_NOWHERE, FakeNetworkDrives([drive]))

    control, name = store.rclone_name(path)

    assert control is _NOWHERE
    assert name == named


@pytest.mark.parametrize(
    ("control", "refusal"),
    [(_NOWHERE, "no storage is signed in"), (None, "runs no rclone")],
    ids=["path outside every drive", "no rclone"],
)
def test_rclone_names_no_path_that_the_store_does_not_reach(
    control: RcloneControl | None, refusal: str
) -> None:
    store = SignedInStore(control, FakeNetworkDrives([_DRIVE]))
    path = "My Drive/PACHA · Invented Group" if control else "mnt/office/PACHA · Invented Group"

    with pytest.raises(CloudStoreError, match=refusal):
        store.rclone_name(path)


@given(name=st.text(st.characters(exclude_characters="/\x00"), min_size=1))
def test_every_path_inside_a_drive_keeps_its_text_after_the_file_system_s_root(name: str) -> None:
    store = SignedInStore(_NOWHERE, FakeNetworkDrives([_DRIVE]))

    _, named = store.rclone_name(f"mnt/office/{name}")

    assert named == f"/mnt/office/{name}"


def test_a_network_drive_sets_no_limit_on_the_items_it_holds() -> None:
    store = SignedInStore(_NOWHERE, FakeNetworkDrives([_DRIVE]))

    # Only a Google shared drive limits its items (D-890), and the store counts none yet, so the
    # exchange never counts a drive's items.
    assert store.item_limit() is None


# a folder of a web storage ------------------------------------------------------------------------


class _Rclone(RcloneControl):
    """rclone with one folder at the root of each remote, which notes each remote it is asked."""

    def __init__(self) -> None:
        super().__init__(listening_at("http://127.0.0.1:9/"))
        self.asked: list[tuple[str, str, object]] = []

    def call(self, command: str, params: Mapping[str, object]) -> dict[str, object]:
        self.asked.append((command, str(params["fs"]), params.get("remote")))
        folder = {"Path": "", "Size": -1, "ModTime": "t", "IsDir": True, "ID": "b!x#day"}
        day = {**folder, "Path": "records", "Name": "records"}
        answers: dict[str, dict[str, object]] = {
            "operations/about": {"free": 5, "total": 9},
            "operations/fsinfo": {"Hashes": ["md5", "quickxor"]},
            "operations/list": {"list": [day]},
            "operations/stat": {"item": folder},
        }
        return answers.get(command, {})


class _NoFolder(_Rclone):
    """rclone that finds nothing at any path."""

    def call(self, command: str, params: Mapping[str, object]) -> dict[str, object]:
        super().call(command, params)
        return {"item": None}


_GOOGLE_REMOTE: Final = "pacha-drive-0123456789abcdef"
_ONE_REMOTE: Final = "pacha-onedrive-0123456789abcdef"
_WEB_PATHS: Final = pytest.mark.parametrize(
    ("path", "named", "account"),
    [
        (f"{_GOOGLE_REMOTE}/1AbC", f"{_GOOGLE_REMOTE},root_folder_id=1AbC:", _GOOGLE_REMOTE),
        (
            f"{_ONE_REMOTE}/b!x,01J7",
            f"{_ONE_REMOTE},drive_id=b!x,root_folder_id=01J7:",
            _ONE_REMOTE,
        ),
    ],
    ids=["google drive", "onedrive"],
)
_WEB_ACTS: Final[dict[str, Callable[[SignedInStore, str], object]]] = {
    "list_folders": lambda store, path: store.list_folders(path),
    "room": lambda store, path: store.room(path),
    "offered": lambda store, path: store.offered(path),
    "list_folder": lambda store, path: store.list_folder(path),
}


def _web_store(rclone: _Rclone, apis: dict[str, ScriptedApi] | None = None) -> SignedInStore:
    scripted = {} if apis is None else apis
    return SignedInStore(rclone, FakeNetworkDrives([_DRIVE]), api_of=lambda _, of: scripted[of])


@_WEB_PATHS
@pytest.mark.parametrize("act", _WEB_ACTS.values(), ids=_WEB_ACTS.keys())
def test_contents_room_hashes_and_listings_reach_one_folder_of_the_account(
    act: Callable[[SignedInStore, str], object], path: str, named: str, account: str
) -> None:
    rclone = _Rclone()

    act(_web_store(rclone, {account: ScriptedApi([])}), path)

    assert {fs for _, fs, _ in rclone.asked} == {named}


@_WEB_PATHS
def test_a_path_of_a_web_storage_reaches_rclone_without_its_identifiers(
    path: str, named: str, account: str
) -> None:
    rclone = _Rclone()
    store = _web_store(rclone, {account: ScriptedApi([])})

    store.make_folder(f"{path}/media/2030")

    assert rclone.asked == [("operations/mkdir", named, "media/2030")]
    assert store.rclone_name(f"{path}/media") == (rclone, f"{named}media")
    # The path names the folder itself, so no question goes out for its identifier.
    assert store.identifier_of(path) == path.rpartition("/")[2].rpartition(",")[2]
    assert len(rclone.asked) == 1


@pytest.mark.parametrize(
    ("path", "account", "asked"),
    [
        (
            f"{_GOOGLE_REMOTE}/1AbC/shared",
            _GOOGLE_REMOTE,
            "https://www.googleapis.com/drive/v3/files/day/permissions",
        ),
        (
            f"{_ONE_REMOTE}/b!x,01J7/shared",
            _ONE_REMOTE,
            "https://graph.microsoft.com/v1.0/drives/b%21x/items/day/permissions",
        ),
        # A path that ends at the shared folder itself names it, so rclone hears no question.
        (
            f"{_ONE_REMOTE}/b!x,9C!105",
            _ONE_REMOTE,
            "https://graph.microsoft.com/v1.0/drives/b%21x/items/9C%21105/permissions",
        ),
    ],
    ids=["google drive", "onedrive", "a lone folder"],
)
def test_the_accesses_of_a_folder_come_from_the_address_of_its_identifier(
    path: str, account: str, asked: str
) -> None:
    api = ScriptedApi([ApiReply(200, {})])

    found = _web_store(_Rclone(), {account: api}).accesses_at(path).read()

    assert not found
    assert [url for url, _ in api.asked] == [asked]


def test_a_folder_that_the_web_storage_does_not_hold_has_no_accesses() -> None:
    store = _web_store(_NoFolder(), {_GOOGLE_REMOTE: ScriptedApi([])})

    with pytest.raises(StoredFileMissingError):
        store.accesses_at(f"{_GOOGLE_REMOTE}/1AbC/third")


def test_a_network_drive_gives_no_accesses_of_a_web_storage() -> None:
    with pytest.raises(CloudStoreError, match="network drive"):
        _web_store(_Rclone()).accesses_at("mnt/office/PACHA · Invented Group/shared")


def test_a_folder_of_a_web_storage_is_never_looked_for_on_this_computer(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    looked_for: list[str] = []
    monkeypatch.setattr(signed_in_store, "check_reading", looked_for.append)

    names = _web_store(_Rclone()).list_folders(f"{_GOOGLE_REMOTE}/1AbC")

    assert names == ["records"]
    assert not looked_for


def test_the_changes_of_a_folder_come_from_the_api_of_its_account() -> None:
    google = ScriptedApi([ApiReply(200, {"startPageToken": "41"})])
    link = f"{GRAPH_API}me/drive/root/delta?token=L0"
    graph = ScriptedApi([ApiReply(200, {"@odata.deltaLink": link}), ApiReply(404, {})])
    store = _web_store(_Rclone(), {_GOOGLE_REMOTE: google, _ONE_REMOTE: graph})

    of_google = store.list_whole(f"{_GOOGLE_REMOTE}/1AbC")
    of_one_drive = store.list_whole(f"{_ONE_REMOTE}/b!x,01J7")

    assert (of_google.mark, of_google.listed.root) == ("41", "1AbC")
    # The folder lies in another person's drive, whose changes the account's list never names.
    assert (of_one_drive.mark, of_one_drive.listed.root) == (None, "01J7")


def test_an_unsafe_identifier_reaches_neither_rclone_nor_a_network_drive() -> None:
    rclone = _Rclone()

    with pytest.raises(CloudStoreError, match="names no drive or folder"):
        _web_store(rclone).read_file(f"{_GOOGLE_REMOTE}/1AbC:token=x/shared")

    assert not rclone.asked
