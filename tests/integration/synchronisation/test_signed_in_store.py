r"""The running core's store reaches a network drive through rclone's local backend (D-263, D-812).

The drive is a folder of the test. rclone serves it from the root of the file system that holds
it, «/» on Linux and macOS and the drive's own root, such as «C:\», on Windows. A path inside
the drive therefore lands in that folder, and a drive that the computer no longer lists, as an
unmounted one, takes no write into the empty folder where it was.
"""

import os
import shutil
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest

from pacha.synchronisation.adapters.network_drives import store_path
from pacha.synchronisation.adapters.rclone import RcloneControl, RcloneDaemon
from pacha.synchronisation.adapters.signed_in_store import SignedInStore
from pacha.synchronisation.ports import (
    CloudStoreError,
    CloudStoreRefusedError,
    CloudStoreUnreachableError,
    StoredFileMissingError,
)
from tests.support.backup_places import silent_rclone_control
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


@pytest.mark.skipif(sys.platform == "win32", reason="Windows keeps an access list, not a mode")
def test_each_folder_that_pacha_makes_is_closed_to_the_drives_other_users(
    control: RcloneControl, tmp_path: Path
) -> None:
    drive = tmp_path / "office drive"
    organisation = drive / "PACHA · Invented Group"
    drive.mkdir()
    drive.chmod(0o775)
    store = SignedInStore(control, FakeNetworkDrives([drive]))

    store.make_folders(store_path(organisation), ["shared", "coordinators"])
    # The office may open a folder that stands already, and only the access check closes it.
    organisation.chmod(0o775)
    store.make_folders(store_path(organisation), ["shared", "third"])

    assert _opens_to_others(organisation / "shared") is False
    assert _opens_to_others(organisation / "coordinators") is False
    assert _opens_to_others(organisation / "third") is False
    assert _opens_to_others(organisation) is _opens_to_others(drive) is True


@pytest.mark.skipif(sys.platform == "win32", reason="Windows keeps an access list, not a mode")
@pytest.mark.parametrize("failure", [None, OSError("the server went away")], ids=["kept", "failed"])
def test_a_drive_that_keeps_a_new_folder_open_still_gets_its_folders(
    control: RcloneControl,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    failure: OSError | None,
) -> None:
    def keep(_path: Path, _mode: int) -> None:
        if failure is not None:
            raise failure

    store = SignedInStore(control, FakeNetworkDrives([tmp_path]))
    monkeypatch.setattr(Path, "chmod", keep)

    store.make_folders(store_path(tmp_path / "PACHA · Invented Group"), ["shared"])

    assert (tmp_path / "PACHA · Invented Group" / "shared").is_dir()


def _opens_to_others(folder: Path) -> bool:
    return bool(folder.stat().st_mode & 0o007)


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


@pytest.mark.skipif(
    sys.platform == "win32",
    reason="Windows ignores a folder's mode bits, so chmod(0) leaves the folder readable",
)
@pytest.mark.parametrize(
    "denied",
    ["PACHA · Invented Group/shared", "PACHA · Invented Group", "."],
    ids=["shared folder", "organisation's folder", "whole drive"],
)
def test_a_folder_that_the_drive_denies_is_refused_and_one_that_is_gone_is_missing(
    control: RcloneControl, tmp_path: Path, denied: str
) -> None:
    # rclone alone lists a denied folder as empty, and reports one inside a denied folder missing.
    drive = tmp_path / "office drive"
    shared = drive / "PACHA · Invented Group" / "shared"
    shared.mkdir(parents=True)
    store = SignedInStore(control, FakeNetworkDrives([drive]))
    (drive / denied).chmod(0)
    try:
        with pytest.raises(CloudStoreRefusedError, match="denies this computer"):
            store.list_folders(store_path(shared))
    finally:
        (drive / denied).chmod(0o755)

    assert store.list_folders(store_path(shared)) == []
    shared.rmdir()
    with pytest.raises(StoredFileMissingError):
        store.list_folders(store_path(shared))


def test_a_drive_that_rclone_cannot_reach_is_not_asked_of_the_system(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # rclone's call ends after a set time, and the system may wait without end for a drive that
    # the laptop left at the office.
    store = SignedInStore(silent_rclone_control(), FakeNetworkDrives([tmp_path]))

    def wait_without_end(path: Path) -> None:
        pytest.fail(f"PACHA asked the system for {path} before rclone answered")

    monkeypatch.setattr(os, "scandir", wait_without_end)

    with pytest.raises(CloudStoreUnreachableError):
        store.list_folders(store_path(tmp_path))


def test_a_folder_on_a_drive_is_listed_alone_with_each_file_by_its_path_inside_it(
    control: RcloneControl, tmp_path: Path
) -> None:
    drive = tmp_path / "office drive"
    day = drive / "PACHA · Invented Group" / "shared" / "records" / "2030-01-07"
    (day / "late").mkdir(parents=True)
    (day / "a.jsonl").write_bytes(b"0123456789")
    (day / "late" / "b.jsonl").write_bytes(b"012")
    store = SignedInStore(control, FakeNetworkDrives([drive]))
    folder = f"{store_path(drive)}/PACHA · Invented Group/shared/records/2030-01-07"

    listed = store.list_folder(folder)

    assert sorted((item.item, item.size) for item in listed.items) == [
        ("a.jsonl", 10),
        ("late/b.jsonl", 3),
    ]
