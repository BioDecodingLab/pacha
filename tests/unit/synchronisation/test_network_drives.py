"""The drives adapter names the network drives that the system mounted, or those a test names.

A network drive has no accounts, so PACHA reaches it as a folder of the computer (D-812). The
variable PACHA_NETWORK_DRIVES lets a test or a journey name a temporary folder as the drive, as
PACHA_DATA_DIR names the data folder (D-1119). Each system's reading runs here on invented
answers, since the node mounts no office drive.
"""

import os
from collections.abc import Sequence
from pathlib import Path, PurePosixPath, PureWindowsPath

import pytest

from pacha.synchronisation.adapters.network_drives import (
    NETWORK_DRIVES_VARIABLE,
    SystemNetworkDrives,
)

_LINUX_MOUNTS = """\
/dev/nvme0n1p2 / ext4 rw,relatime 0 0
office:/srv/fauna /mnt/office nfs4 rw,relatime,vers=4.2 0 0
//office/camaras /mnt/camaras\\040de\\040campo cifs rw,relatime,vers=3.1.1 0 0
tmpfs /run tmpfs rw,nosuid 0 0
a-line-without-fields
ana@lab:/datos /home/ana/lab fuse.sshfs rw,nosuid 0 0
office:/srv/fauna /mnt/office nfs4 rw,relatime,vers=4.2 0 0
"""

_MAC_MOUNTS = """\
/dev/disk3s1s1 on / (apfs, sealed, local, read-only, journaled)
//ana@office._smb._tcp.local/Fauna on /Volumes/Fauna (smbfs, nodev, nosuid, mounted by ana)
office:/srv/datos on /Volumes/datos on red (nfs, asynchronous)
/dev/disk4s1 on /Volumes/Tarjeta (msdos, local, nodev, nosuid, noowners)
"""


class _Runner:
    """Answers each system command by its name, and keeps what it was asked."""

    def __init__(self, answers: dict[str, str | None]) -> None:
        self.answers = answers
        self.asked: list[Sequence[str]] = []

    def __call__(self, arguments: Sequence[str]) -> str | None:
        self.asked.append(arguments)
        return self.answers.get(arguments[0])


def test_the_variable_names_the_drives_in_its_order(tmp_path: Path) -> None:
    first, second = tmp_path / "office", tmp_path / "lab"
    first.mkdir()
    second.mkdir()
    named = os.pathsep.join([str(first), str(second)])
    runner = _Runner({})
    drives = SystemNetworkDrives({NETWORK_DRIVES_VARIABLE: named}, "Linux", runner)

    found = drives.drives()

    assert found == [first, second]
    assert not runner.asked


def test_a_named_folder_that_does_not_exist_is_no_drive(tmp_path: Path) -> None:
    kept = tmp_path / "office"
    kept.mkdir()
    named = os.pathsep.join([str(tmp_path / "gone"), str(kept), " ", str(kept)])
    drives = SystemNetworkDrives({NETWORK_DRIVES_VARIABLE: named}, "Linux", _Runner({}))

    found = drives.drives()

    assert found == [kept]


def test_a_relative_named_folder_becomes_absolute(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "office").mkdir()
    monkeypatch.chdir(tmp_path)
    drives = SystemNetworkDrives({NETWORK_DRIVES_VARIABLE: "office"}, "Linux", _Runner({}))

    found = drives.drives()

    assert found == [tmp_path / "office"]


def test_without_the_variable_linux_gives_its_network_mounts_once(tmp_path: Path) -> None:
    mounts = tmp_path / "mounts"
    mounts.write_text(_LINUX_MOUNTS, encoding="utf-8")
    drives = SystemNetworkDrives({}, "Linux", _Runner({}), mounts)

    found = drives.drives()

    assert found == [
        PurePosixPath("/mnt/office"),
        PurePosixPath("/mnt/camaras de campo"),
        PurePosixPath("/home/ana/lab"),
    ]


def test_an_empty_variable_reads_the_system(tmp_path: Path) -> None:
    mounts = tmp_path / "mounts"
    mounts.write_text(_LINUX_MOUNTS, encoding="utf-8")
    drives = SystemNetworkDrives({NETWORK_DRIVES_VARIABLE: ""}, "Linux", _Runner({}), mounts)

    found = drives.drives()

    assert PurePosixPath("/mnt/office") in found


def test_linux_without_its_list_of_mounts_gives_no_drive(tmp_path: Path) -> None:
    drives = SystemNetworkDrives({}, "Linux", _Runner({}), tmp_path / "missing")

    found = drives.drives()

    assert not found


def test_macos_gives_its_server_mounts_with_spaces_and_the_word_on(tmp_path: Path) -> None:
    runner = _Runner({"mount": _MAC_MOUNTS})
    drives = SystemNetworkDrives({}, "Darwin", runner, tmp_path / "unused")

    found = drives.drives()

    assert found == [PurePosixPath("/Volumes/Fauna"), PurePosixPath("/Volumes/datos on red")]
    assert runner.asked == [["mount"]]


def test_macos_whose_mount_command_fails_gives_no_drive(tmp_path: Path) -> None:
    drives = SystemNetworkDrives({}, "Darwin", _Runner({"mount": None}), tmp_path / "unused")

    found = drives.drives()

    assert not found


def test_windows_gives_the_root_of_each_network_drive_letter(tmp_path: Path) -> None:
    runner = _Runner({"powershell": "Z:\r\n Y: \r\n\r\nnot a drive\r\n"})
    drives = SystemNetworkDrives({}, "Windows", runner, tmp_path / "unused")

    found = drives.drives()

    assert found == [PureWindowsPath("Z:\\"), PureWindowsPath("Y:\\")]
    assert len(runner.asked) == 1
    command = runner.asked[0]
    assert command[:4] == ["powershell", "-NoProfile", "-NonInteractive", "-Command"]
    assert "DriveType = 4" in command[4]


def test_windows_whose_shell_fails_gives_no_drive(tmp_path: Path) -> None:
    drives = SystemNetworkDrives({}, "Windows", _Runner({}), tmp_path / "unused")

    found = drives.drives()

    assert not found


def test_a_system_that_pacha_does_not_know_gives_no_drive(tmp_path: Path) -> None:
    runner = _Runner({"mount": _MAC_MOUNTS})
    drives = SystemNetworkDrives({}, "Plan9", runner, tmp_path / "unused")

    found = drives.drives()

    assert not found
    assert not runner.asked


def test_the_default_reads_this_process_variable_at_each_call(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    drives = SystemNetworkDrives()
    monkeypatch.setenv(NETWORK_DRIVES_VARIABLE, str(tmp_path))

    found = drives.drives()

    assert found == [tmp_path]
