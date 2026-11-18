"""OsDiskLock reads each system's answer on whether the data folder's disk is locked (D-959).

The runner of system commands is replaced by set answers, so each system's case runs on any
computer; the contract test in tests/integration/ runs the real commands of this computer.
"""

from collections.abc import Sequence
from pathlib import Path

import pytest

from pacha.shared_kernel.enumerations import DiskLockState
from pacha.shared_kernel.identifiers import ComputerKeyId
from pacha.synchronisation.adapters.disk_lock import OsDiskLock, run_command

KEY = ComputerKeyId("0" * 64)


class _Answers:
    """Answers each command by its name, and remembers every command run."""

    def __init__(self, answers: dict[str, str | None]) -> None:
        self.answers = answers
        self.run: list[list[str]] = []

    def __call__(self, arguments: Sequence[str]) -> str | None:
        self.run.append(list(arguments))
        return self.answers.get(arguments[0])


@pytest.mark.parametrize(
    ("types", "state"),
    [
        ("crypt\npart\ndisk\n", DiskLockState.LOCKED),
        ("lvm\ncrypt\npart\ndisk\n", DiskLockState.LOCKED),
        ("part\ndisk\n", DiskLockState.NOT_LOCKED),
        ("encrypted\n", DiskLockState.NOT_LOCKED),
        (None, DiskLockState.NOT_LOCKED),
    ],
)
def test_linux_reads_a_crypt_device_below_the_folder(
    types: str | None, state: DiskLockState
) -> None:
    answers = _Answers({"findmnt": "/dev/mapper/home\n", "lsblk": types})

    lock = OsDiskLock(Path("/data/pacha"), "Linux", answers)

    assert lock.state() is state
    assert answers.run == [
        ["findmnt", "--noheadings", "--nofsroot", "--output", "SOURCE", "--target", "/data/pacha"],
        ["lsblk", "--inverse", "--noheadings", "--output", "TYPE", "/dev/mapper/home"],
    ]


def _findmnt_on_a_subvolume(arguments: Sequence[str]) -> str | None:
    # findmnt writes the subvolume's root after the device unless --nofsroot asks it not to.
    if arguments[0] == "findmnt":
        return (
            "/dev/mapper/luks-1a2b\n"
            if "--nofsroot" in arguments
            else "/dev/mapper/luks-1a2b[/home]\n"
        )
    return "crypt\npart\ndisk\n" if arguments[-1] == "/dev/mapper/luks-1a2b" else None


def test_linux_reads_the_device_of_a_btrfs_subvolume_without_its_root() -> None:
    lock = OsDiskLock(Path("/home/ana/PACHA"), "Linux", _findmnt_on_a_subvolume)

    assert lock.state() is DiskLockState.LOCKED


@pytest.mark.parametrize("source", [None, "", "\n"])
def test_linux_without_a_device_is_not_locked(source: str | None) -> None:
    answers = _Answers({"findmnt": source, "lsblk": "crypt\n"})

    assert OsDiskLock(Path("/data"), "Linux", answers).state() is DiskLockState.NOT_LOCKED
    assert [command[0] for command in answers.run] == ["findmnt"]


@pytest.mark.parametrize(
    ("status", "state"),
    [
        ("FileVault is On.\n", DiskLockState.LOCKED),
        ("FileVault is Off.\n", DiskLockState.NOT_LOCKED),
        (
            "FileVault is Off, but will be enabled after the next restart.\n",
            DiskLockState.NOT_LOCKED,
        ),
        (None, DiskLockState.NOT_LOCKED),
    ],
)
def test_a_mac_reads_filevault(status: str | None, state: DiskLockState) -> None:
    answers = _Answers({"fdesetup": status})

    assert OsDiskLock(Path("/Users/ana/PACHA"), "Darwin", answers).state() is state
    assert answers.run == [["fdesetup", "status"]]


@pytest.mark.parametrize(
    ("protection", "state"),
    [
        ("1\r\n", DiskLockState.LOCKED),
        ("2\r\n", DiskLockState.NOT_LOCKED),
        ("3\r\n", DiskLockState.NOT_LOCKED),
        ("", DiskLockState.NOT_LOCKED),
        (None, DiskLockState.NOT_LOCKED),
    ],
)
def test_windows_reads_bitlocker_of_the_folder_drive(
    protection: str | None, state: DiskLockState
) -> None:
    answers = _Answers({"powershell": protection})

    lock = OsDiskLock(Path("D:/PACHA"), "Windows", answers)

    assert lock.state() is state
    assert len(answers.run) == 1
    assert answers.run[0][0] == "powershell"
    assert "NameSpace('D:')" in answers.run[0][-1]


def test_windows_without_a_drive_letter_runs_no_command() -> None:
    answers = _Answers({"powershell": "1\r\n"})

    lock = OsDiskLock(Path("//server/share/PACHA"), "Windows", answers)

    assert lock.state() is DiskLockState.NOT_LOCKED
    assert not answers.run


def test_another_system_is_not_locked() -> None:
    answers = _Answers({})

    assert OsDiskLock(Path("/data"), "Plan9", answers).state() is DiskLockState.NOT_LOCKED
    assert not answers.run


@pytest.mark.parametrize(
    ("protection", "state"), [("1\n", DiskLockState.LOCKED), ("2\n", DiskLockState.NOT_LOCKED)]
)
def test_is_locked_agrees_with_the_state(protection: str, state: DiskLockState) -> None:
    answers = _Answers({"powershell": protection})

    locked = OsDiskLock(Path("C:/PACHA"), "Windows", answers).is_locked(KEY)

    assert locked is (state is DiskLockState.LOCKED)


def test_a_command_gives_what_it_printed() -> None:
    assert run_command(["printf", "crypt"]) == "crypt"


def test_a_failing_command_gives_none() -> None:
    assert run_command(["false"]) is None


def test_a_missing_command_gives_none() -> None:
    assert run_command(["pacha-no-such-command"]) is None
