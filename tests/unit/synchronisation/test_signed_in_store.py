"""The running core's store refuses every path that no signed-in storage holds (D-591).

A network drive needs no sign-in (D-812), and a web storage's sign-in waits for task S19, so a
path outside every drive raises CloudStoreError before rclone hears of it. The address of the
control below answers nothing, so a call that reached rclone would fail otherwise.
"""

from collections.abc import Callable
from pathlib import PurePosixPath
from typing import Final

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.synchronisation.adapters.rclone import RcloneControl
from pacha.synchronisation.adapters.signed_in_store import SignedInStore
from pacha.synchronisation.ports import CloudStore, CloudStoreError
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
