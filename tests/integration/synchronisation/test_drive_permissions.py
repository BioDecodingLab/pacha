"""The reading of a network drive's own permissions, which the access check runs (UC-10 E10, D-812).

Each test makes a folder of its own as the drive and changes its mode, as an office's server
would. The abuser test of row RF-4 runs the whole check; these tests hold the adapter's edges.
"""

import stat
from pathlib import Path, PurePath

import pytest

from pacha.synchronisation.adapters.folder_access import (
    EVERYONE_ELSE,
    DrivePermissions,
    system_path,
)
from pacha.synchronisation.adapters.rclone import RcloneStorageProvider
from pacha.synchronisation.ports import CloudStoreError, FolderAccess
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


def test_a_windows_drive_waits_for_its_access_lists(tmp_path: Path) -> None:
    _, path = _folder(tmp_path, 0o775)

    with pytest.raises(CloudStoreError, match="access lists"):
        DrivePermissions(system="nt").accesses_of(path)


def test_a_network_drive_has_no_setting_to_turn_off(tmp_path: Path) -> None:
    _, path = _folder(tmp_path, 0o770)

    assert _provider(tmp_path).lock_sharing(path) is False


def test_a_web_storage_folder_waits_for_a_task_that_reads_its_accesses(tmp_path: Path) -> None:
    provider = _provider(tmp_path)
    web = "Mi unidad/PACHA · X/shared"

    with pytest.raises(CloudStoreError, match="web storage"):
        provider.accesses_of(web)
    with pytest.raises(CloudStoreError, match="web storage"):
        provider.remove_access(web, _OPEN)
    with pytest.raises(CloudStoreError, match="web storage"):
        provider.lock_sharing(web)


@pytest.mark.parametrize(
    ("path", "expected"),
    [("mnt/office/X", "/mnt/office/X"), ("Z:/Proyectos/X", "Z:/Proyectos/X")],
)
def test_a_store_path_becomes_this_systems_path(path: str, expected: str) -> None:
    assert system_path(path).as_posix() == expected
