"""The adapter that asks the operating system whether the disk of PACHA's data is locked.

«Locked» means encrypted at rest: BitLocker or «Cifrado de dispositivo» on Windows, FileVault on
a Mac, and an encrypted LUKS volume on Linux. PACHA checks it at sign-up and at every start
(D-959, D-880).
"""

import platform
import re
import shutil
import subprocess  # nosec B404  # PACHA runs fixed system commands, with no shell (D-959).
from collections.abc import Callable, Sequence
from pathlib import PurePath, PureWindowsPath
from typing import Final

from pacha.shared_kernel.enumerations import DiskLockAdvice, DiskLockState
from pacha.shared_kernel.identifiers import ComputerKeyId
from pacha.synchronisation.ports import DiskLockPort

type CommandRunner = Callable[[Sequence[str]], str | None]
"""Runs a system command and gives its output, or None when the command fails or is missing."""

_TIMEOUT: Final = 30.0
_DRIVE: Final = re.compile(r"^[A-Za-z]:$")
# Windows' shell gives this property 1 while BitLocker protects the volume; 2 means off, and
# the other values mean that it is being encrypted, decrypted or suspended.
_BITLOCKER_ON: Final = "1"
# The editions of Windows Home, whose EditionID starts with Core, offer «Cifrado de dispositivo»
# in place of BitLocker; every other edition offers BitLocker (D-959).
_HOME_EDITION: Final = "Core"
_EDITION_COMMAND: Final = (
    "(Get-ItemProperty 'HKLM:\\SOFTWARE\\Microsoft\\Windows NT\\CurrentVersion').EditionID"
)


def run_command(arguments: Sequence[str]) -> str | None:
    """Run a system command by its name, without a shell, and give what it printed.

    Args:
        arguments: The command's name and its arguments.

    Returns:
        The command's standard output, or None when the command is missing, fails or takes
        more than 30 seconds.
    """
    program = shutil.which(arguments[0])
    if program is None:
        return None
    try:
        done = subprocess.run(  # noqa: S603  # nosec B603  # A fixed system command, no shell.
            [program, *arguments[1:]],
            capture_output=True,
            text=True,
            timeout=_TIMEOUT,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    return done.stdout if done.returncode == 0 else None


class OsDiskLock(DiskLockPort):
    """Asks the operating system whether the disk that holds PACHA's data folder is locked.

    A check that cannot run answers «not locked», because PACHA then advises the person to lock
    the disk, which is the safe side (D-959).
    """

    def __init__(
        self,
        data_folder: PurePath,
        system: str | None = None,
        run: CommandRunner = run_command,
    ) -> None:
        """Point the check at the disk of a folder.

        Args:
            data_folder: PACHA's data folder, whose disk the check reads. The check reads only
                the folder's text, so a test gives the pure path class of the system it names.
            system: The operating system, as ``platform.system()`` names it; this computer's by
                default.
            run: The runner of system commands; a test passes one with set answers.
        """
        self._data_folder = data_folder
        self._system = system or platform.system()
        self._run = run

    def is_locked(self, this_computer: ComputerKeyId) -> bool:
        """Tell whether this computer's disk is locked.

        Steps that call it: get_disk_lock_advice 2.

        Args:
            this_computer: This computer's key; the disk is this computer's own.

        Returns:
            True when the disk is locked.
        """
        # The key names the computer that asks, and the only disk the check reads is its own.
        del this_computer
        return self.state() is DiskLockState.LOCKED

    def state(self) -> DiskLockState:
        """Read whether the disk of the data folder is locked.

        Steps that call it: get_founding_summary 4.

        Returns:
            Locked, or not locked when the disk is not encrypted or the check cannot run.
        """
        checks = {"Linux": self._linux, "Darwin": self._mac, "Windows": self._windows}
        check = checks.get(self._system)
        if check is not None and check():
            return DiskLockState.LOCKED
        return DiskLockState.NOT_LOCKED

    def offered_lock(self) -> DiskLockAdvice:
        """Name the lock that this computer's operating system offers.

        Steps that call it: get_disk_lock_advice 3.

        Returns:
            FileVault on a Mac, LUKS on Linux, «Cifrado de dispositivo» on Windows Home, and
            BitLocker on every other Windows edition and wherever the edition cannot be read.
        """
        if self._system == "Darwin":
            return DiskLockAdvice.FILE_VAULT
        if self._system == "Linux":
            return DiskLockAdvice.LUKS
        edition = self._run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", _EDITION_COMMAND]
        )
        if edition is not None and edition.strip().startswith(_HOME_EDITION):
            return DiskLockAdvice.DEVICE_ENCRYPTION
        return DiskLockAdvice.BIT_LOCKER

    def _linux(self) -> bool:
        # For a btrfs subvolume or a bind mount, findmnt writes the mount's root after the
        # device, as in «/dev/mapper/luks-1a2b[/home]», and lsblk refuses that name; Fedora lays
        # an encrypted disk out in btrfs subvolumes. --nofsroot leaves the device alone (D-959).
        source = self._run(
            [
                "findmnt",
                "--noheadings",
                "--nofsroot",
                "--output",
                "SOURCE",
                "--target",
                str(self._data_folder),
            ]
        )
        if source is None or not source.strip():
            return False
        # The devices below the folder's file system include a «crypt» one when LUKS encrypts it.
        device = source.strip()
        types = self._run(["lsblk", "--inverse", "--noheadings", "--output", "TYPE", device])
        return types is not None and "crypt" in types.split()

    def _mac(self) -> bool:
        status = self._run(["fdesetup", "status"])
        return status is not None and status.strip().startswith("FileVault is On")

    def _windows(self) -> bool:
        # Windows names the drive in the path, which a test of this check reads on any system.
        drive = PureWindowsPath(self._data_folder).drive
        if not _DRIVE.match(drive):
            return False
        # Windows' shell reads BitLocker's state without the administrator rights that
        # manage-bde needs, and PACHA runs without them (C46 of D-1075).
        command = (
            f"(New-Object -ComObject Shell.Application).NameSpace('{drive}')"
            ".Self.ExtendedProperty('System.Volume.BitLockerProtection')"
        )
        protection = self._run(["powershell", "-NoProfile", "-NonInteractive", "-Command", command])
        return protection is not None and protection.strip() == _BITLOCKER_ON
