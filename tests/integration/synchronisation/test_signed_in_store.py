r"""The running core's store reaches a network drive through rclone's local backend (D-263, D-812).

The drive is a folder of the test. rclone serves it from the root of the file system that holds
it, «/» on Linux and macOS and the drive's own root, such as «C:\», on Windows. A path inside
the drive therefore lands in that folder, and a drive that the computer no longer lists, as an
unmounted one, takes no write into the empty folder where it was.
"""

import shutil
from collections.abc import Iterator
from pathlib import Path

import pytest

from pacha.synchronisation.adapters.network_drives import store_path
from pacha.synchronisation.adapters.rclone import RcloneControl, RcloneDaemon
from pacha.synchronisation.adapters.signed_in_store import SignedInStore
from pacha.synchronisation.ports import CloudStoreError
from tests.support.network_drive import FakeNetworkDrives


@pytest.fixture(scope="module")
def control(tmp_path_factory: pytest.TempPathFactory) -> Iterator[RcloneControl]:
    binary = shutil.which("rclone")
    assert binary is not None, "the store's tests need rclone on the PATH (D-263)"
    folder = tmp_path_factory.mktemp("rclone-signed-in")
    with RcloneDaemon(Path(binary), folder / "rclone.conf") as started:
        yield started


def test_a_path_inside_a_drive_reaches_the_drive_s_folder(
    control: RcloneControl, tmp_path: Path
) -> None:
    drive = tmp_path / "office drive"
    drive.mkdir()
    store = SignedInStore(control, FakeNetworkDrives([drive]))
    root = f"{store_path(drive)}/PACHA · Invented Group"

    store.make_folders(root, ["shared", "coordinators"])
    store.write_file(f"{root}/shared/people/a.json", b'{"person": "a"}')
    read = store.read_file(f"{root}/shared/people/a.json")
    folders = store.list_folders(store_path(drive))
    store.remove_file(f"{root}/shared/people/a.json")

    assert read == b'{"person": "a"}'
    assert folders == ["PACHA · Invented Group"]
    assert sorted(path.name for path in (drive / "PACHA · Invented Group").iterdir()) == [
        "coordinators",
        "shared",
    ]
    assert not (drive / "PACHA · Invented Group" / "shared" / "people" / "a.json").exists()


def test_a_drive_that_the_computer_no_longer_lists_takes_no_write(
    control: RcloneControl, tmp_path: Path
) -> None:
    drive = tmp_path / "office drive"
    drive.mkdir()
    drives = FakeNetworkDrives([drive])
    store = SignedInStore(control, drives)
    drives.named.clear()

    with pytest.raises(CloudStoreError, match="no storage is signed in"):
        store.write_file(f"{store_path(drive)}/PACHA · Invented Group/x.json", b"{}")

    assert not list(drive.iterdir())
