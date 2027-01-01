"""The reading of a network drive's own permissions, which the access check runs (UC-10 E10, D-812).

Each test makes a folder of its own as the drive and changes its mode, as an office's server
would. The abuser test of row RF-4 runs the whole check; these tests hold the adapter's edges.
A drive that denies the reading is tested over the real rclone, in test_signed_in_store.py.
"""

import errno
import os
import stat
from pathlib import Path, PurePath

import pytest

from pacha.synchronisation.adapters.folder_access import (
    EVERYONE_ELSE,
    DrivePermissions,
    check_reading,
    system_path,
)
from pacha.synchronisation.adapters.rclone import RcloneStorageProvider
from pacha.synchronisation.ports import (
    CloudStoreError,
    CloudStoreRefusedError,
    CloudStoreUnreachableError,
    FolderAccess,
)
from pacha.synchronisation.records import Audience
from tests.support.folder_access import LINK
from tests.support.network_drive import FakeNetworkDrives
from tests.support.synchronisation import FakeCloudStore

_OPEN = FolderAccess(access=EVERYONE_ELSE, audience=Audience.ANYONE, account=None)


def _folder(tmp_path: Path, mode: int) -> tuple[Path, str]:
    folder = tmp_path / "drive" / "coordinators"
    folder.mkdir(parents=True)
    folder.chmod(mode)
    return folder, str(folder).strip("/")


def _provider(tmp_path: Path) -> RcloneStorageProvider:
    return RcloneStorageProvider(
        FakeCloudStore(), (), drives=FakeNetworkDrives([PurePath(tmp_path / "drive")])
    )


@pytest.mark.parametrize("bit", [stat.S_IROTH, stat.S_IWOTH, stat.S_IXOTH])
def test_any_permission_for_everyone_else_opens_the_folder_to_anyone(
    tmp_path: Path, bit: int
) -> None:
    _, path = _folder(tmp_path, 0o770 | bit)

    found = _provider(tmp_path).accesses_of(path)

    assert found == [_OPEN]


def test_the_owner_and_the_group_alone_open_nothing_extra(tmp_path: Path) -> None:
    _, path = _folder(tmp_path, 0o770)

    assert not _provider(tmp_path).accesses_of(path)


def test_the_removal_clears_only_the_permission_for_everyone_else(tmp_path: Path) -> None:
    folder, path = _folder(tmp_path, 0o2775)
    provider = _provider(tmp_path)

    kept = provider.remove_access(path, LINK)
    removed = provider.remove_access(path, _OPEN)

    assert (kept, removed) == (False, True)
    assert stat.S_IMODE(folder.stat().st_mode) == 0o2770


def test_a_folder_whose_mode_this_computer_cannot_change_keeps_its_access(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder, path = _folder(tmp_path, 0o775)

    def refuse(_path: Path, _mode: int) -> None:
        raise PermissionError(path)

    monkeypatch.setattr(Path, "chmod", refuse)

    assert not _provider(tmp_path).remove_access(path, _OPEN)
    assert stat.S_IMODE(folder.stat().st_mode) == 0o775


def test_a_missing_folder_answers_as_a_drive_that_does_not_answer(tmp_path: Path) -> None:
    (tmp_path / "drive").mkdir()
    path = str(tmp_path / "drive" / "gone").strip("/")

    with pytest.raises(CloudStoreError):
        _provider(tmp_path).accesses_of(path)
    with pytest.raises(CloudStoreError):
        DrivePermissions().remove(path, _OPEN)


def test_a_system_that_keeps_pacha_from_the_drive_is_no_denial_by_the_drive(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # macOS answers EPERM until the person lets PACHA read network volumes, and a denial by the
    # drive erases her copy of the organisation (D-769).
    def keep_out(path: Path) -> None:
        raise PermissionError(errno.EPERM, "Operation not permitted", str(path))

    monkeypatch.setattr(os, "scandir", keep_out)

    with pytest.raises(CloudStoreUnreachableError, match="this computer's system"):
        check_reading(str(tmp_path / "drive").strip("/"))


class _WindowsError(PermissionError):
    """An error as Python raises it on Windows, with the system's own code in ``winerror``."""

    def __init__(self, code: int, path: Path) -> None:
        super().__init__(errno.EACCES, f"error {code} of Windows", str(path))
        self.winerror = code


@pytest.mark.parametrize(
    ("code", "expected"),
    [
        pytest.param(5, CloudStoreRefusedError, id="access denied"),
        pytest.param(21, CloudStoreUnreachableError, id="drive not ready"),
        pytest.param(32, CloudStoreUnreachableError, id="held by another program"),
    ],
)
def test_on_windows_only_a_denied_access_is_a_denial_by_the_drive(
    monkeypatch: pytest.MonkeyPatch, code: int, expected: type[CloudStoreError]
) -> None:
    # Python gives the three codes one errno. A disk that fails must not make every computer erase
    # the copy that the folder is restored from (UC-15 V5.4, D-769).
    def fail(path: Path) -> None:
        raise _WindowsError(code, path)

    monkeypatch.setattr(os, "scandir", fail)

    with pytest.raises(expected):
        check_reading("Z:/PACHA · Invented Group/shared")


def test_a_windows_drive_waits_for_its_access_lists(tmp_path: Path) -> None:
    _, path = _folder(tmp_path, 0o775)

    with pytest.raises(CloudStoreError, match="access lists"):
        DrivePermissions(system="nt").accesses_of(path)


def test_a_network_drive_has_no_setting_to_turn_off(tmp_path: Path) -> None:
    _, path = _folder(tmp_path, 0o770)

    assert _provider(tmp_path).lock_sharing(path) is False


def test_a_network_drive_has_no_members_to_remove(tmp_path: Path) -> None:
    _, path = _folder(tmp_path, 0o770)

    assert _provider(tmp_path).remove_from_drive(path, LINK)


def test_a_web_storage_folder_waits_for_a_task_that_reads_its_accesses(tmp_path: Path) -> None:
    provider = _provider(tmp_path)
    web = "Mi unidad/PACHA · X/shared"

    with pytest.raises(CloudStoreError, match="web storage"):
        provider.accesses_of(web)
    with pytest.raises(CloudStoreError, match="web storage"):
        provider.remove_access(web, _OPEN)
    with pytest.raises(CloudStoreError, match="web storage"):
        provider.remove_from_drive(web, _OPEN)
    with pytest.raises(CloudStoreError, match="web storage"):
        provider.lock_sharing(web)


@pytest.mark.parametrize(
    ("path", "expected"),
    [("mnt/office/X", "/mnt/office/X"), ("Z:/Proyectos/X", "Z:/Proyectos/X")],
)
def test_a_store_path_becomes_this_systems_path(path: str, expected: str) -> None:
    assert system_path(path).as_posix() == expected
