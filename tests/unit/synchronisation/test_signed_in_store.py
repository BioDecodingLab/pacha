"""The running core's store refuses every path that no signed-in storage holds (D-591).

A network drive needs no sign-in (D-812), and the store sends no path to a web storage before
issue #1024, so a path outside every drive raises CloudStoreError before rclone hears of it. The
address of the control below answers nothing, so a call that reached rclone would fail otherwise.
"""

from collections.abc import Callable
from pathlib import PurePath, PurePosixPath, PureWindowsPath
from typing import Final

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.synchronisation.adapters.rclone import RcloneControl
from pacha.synchronisation.adapters.signed_in_store import SignedInStore
from pacha.synchronisation.ports import CloudStore, CloudStoreError, ListingMark, StoreChanges
from tests.support.network_drive import FakeNetworkDrives

_DRIVE: Final = PurePosixPath("/mnt/office")
# Port 9 is the discard port, which nothing on the node serves, so a call there would fail.
_NOWHERE: Final = RcloneControl("http://127.0.0.1:9/", "an-invented-password")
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
    ["My Drive/PACHA · Invented Group", "mnt/office drive 2/PACHA · Invented Group", "mnt"],
    ids=["web storage", "drive whose name only starts alike", "folder above the drive"],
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

    # Only a Google shared drive limits its items (D-890), and no web storage reaches the store
    # yet, so the exchange never counts a drive's items.
    assert store.item_limit() is None
