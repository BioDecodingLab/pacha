"""The reading of a network drive's own permissions, which the access check runs (UC-10 E10, D-812).

Each test makes a folder of its own as the drive and changes its mode, as an office's server
would. The abuser test of row RF-4 runs the whole check; these tests hold the adapter's edges.
A drive that denies the reading is tested over the real rclone, in test_signed_in_store.py.
"""

import errno
import os
import stat
from collections.abc import Callable, Mapping
from pathlib import Path, PurePath
from typing import Final

import pytest

from pacha.synchronisation.adapters.folder_access import (
    EVERYONE_ELSE,
    DrivePermissions,
    check_reading,
    is_missing,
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
from tests.support.folder_access import GRETA, LINK
from tests.support.network_drive import FakeNetworkDrives
from tests.support.synchronisation import FakeCloudStore

_OPEN = FolderAccess(access=EVERYONE_ELSE, audience=Audience.ANYONE, account=None)
_ON_THE_WEB: Final = "pacha-drive-0123456789abcdef/1AbC/shared"
"""A folder of Google Drive, by its path in the store."""

_CALLS: Final[Mapping[str, Callable[[RcloneStorageProvider, str], object]]] = {
    "accesses_of": lambda provider, folder: provider.accesses_of(folder),
    "remove_access": lambda provider, folder: provider.remove_access(folder, _OPEN),
    "remove_from_drive": lambda provider, folder: provider.remove_from_drive(folder, _OPEN),
    "lock_sharing": lambda provider, folder: provider.lock_sharing(folder),
    "share_folder": lambda provider, folder: provider.share_folder(folder, GRETA),
    "add_drive_member": lambda provider, folder: provider.add_drive_member(folder, GRETA),
}
"""One call of each method that reads or changes who can open a folder, by its method."""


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


def test_a_drive_that_keeps_the_old_mode_counts_as_not_removed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # A drive mounted from a server may accept the change and go on giving the mode it had.
    _, path = _folder(tmp_path, 0o775)
    monkeypatch.setattr(Path, "chmod", lambda _path, _mode: None)

    assert not _provider(tmp_path).remove_access(path, _OPEN)


def test_a_folder_that_the_drive_hides_from_this_computer_does_not_count_as_missing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def deny(path: Path) -> bool:
        raise PermissionError(errno.EACCES, "Permission denied", str(path))

    monkeypatch.setattr(Path, "exists", deny)

    assert is_missing(_folder(tmp_path, 0o700)[1]) is False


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


def test_a_network_drive_shares_a_folder_with_no_account(tmp_path: Path) -> None:
    folder, path = _folder(tmp_path, 0o770)
    provider = _provider(tmp_path)

    assert provider.share_folder(path, GRETA) is False
    assert provider.add_drive_member(path, GRETA) is False
    assert stat.S_IMODE(folder.stat().st_mode) == 0o770


@pytest.mark.parametrize("call", _CALLS.values(), ids=_CALLS.keys())
def test_a_computer_without_rclone_reaches_the_accesses_of_no_web_storage(
    tmp_path: Path, call: Callable[[RcloneStorageProvider, str], object]
) -> None:
    with pytest.raises(CloudStoreError, match="runs no rclone"):
        call(_provider(tmp_path), _ON_THE_WEB)


@pytest.mark.parametrize("call", _CALLS.values(), ids=_CALLS.keys())
def test_a_drive_at_the_root_of_the_file_system_hides_no_folder_of_a_web_storage(
    call: Callable[[RcloneStorageProvider, str], object],
) -> None:
    drives = FakeNetworkDrives([PurePath("/")])

    # The provider looks for the web storage, which a computer without rclone cannot reach.
    with pytest.raises(CloudStoreError, match="runs no rclone"):
        call(RcloneStorageProvider(FakeCloudStore(), (), drives=drives), _ON_THE_WEB)


@pytest.mark.parametrize(
    ("path", "expected"),
    [("mnt/office/X", "/mnt/office/X"), ("Z:/Proyectos/X", "Z:/Proyectos/X")],
)
def test_a_store_path_becomes_this_systems_path(path: str, expected: str) -> None:
    assert system_path(path).as_posix() == expected
