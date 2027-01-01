"""The access check on a network drive, which reads each folder's own permissions (D-812).

Every computer reaches a network drive through the office's network account (D-812), so a
folder's owner and group are that account and its group, never one person of PACHA. The one
access that the permissions add beyond the office is the permission for everyone else, which
opens the folder to anyone who reaches the drive, as a link open to anyone does in Drive. The
reading therefore reports that permission alone, and the removal clears it where the file system
lets this computer change the folder's mode (UC-10 E10, D-877).

Linux and macOS keep that permission in the folder's mode. Windows keeps an access list instead,
whose reading waits for a later task, so a Windows drive answers as a storage that does not
answer, and the check tries again at the next exchange.

``check_reading`` tells the opposite case on all three systems: the drive denies this computer
the folder (UC-36 main-update.2, V11). ``check_drive`` tells a missing folder from a drive that
does not open.
"""

import errno
import logging
import os
import re
import stat
from pathlib import Path, PurePath
from typing import Final

from pacha.synchronisation.ports import (
    CloudStoreError,
    CloudStoreRefusedError,
    CloudStoreUnreachableError,
    FolderAccess,
    FolderAccessId,
)
from pacha.synchronisation.records import Audience

_LOG: Final = logging.getLogger(__name__)

EVERYONE_ELSE: Final = FolderAccessId("everyone-else")
"""The name of the permission for everyone beyond the folder's owner and group."""

_OPEN_TO_EVERYONE_ELSE: Final = FolderAccess(
    access=EVERYONE_ELSE, audience=Audience.ANYONE, account=None
)
_EVERYONE_ELSE_BITS: Final = stat.S_IROTH | stat.S_IWOTH | stat.S_IXOTH
_DRIVE_LETTER: Final = re.compile(r"^[A-Za-z]:")
_WINDOWS: Final = "nt"
_WINDOWS_ACCESS_DENIED: Final = 5
"""Windows's code for a denied access, ERROR_ACCESS_DENIED."""


def system_path(path: str) -> Path:
    """Give the path of this computer's system for a folder's path in the store.

    The store writes a folder of Linux or macOS without its first slash, and a folder of Windows
    with its drive in front, so «mnt/office/X» is «/mnt/office/X» and «Z:/X» stays «Z:/X».

    Args:
        path: The folder's path in the store.

    Returns:
        The folder's path on this computer.
    """
    return Path(path) if _DRIVE_LETTER.match(path) else Path(f"/{path}")


def is_missing(path: str) -> bool:
    """Tell whether nothing stands at a path of a network drive yet.

    Args:
        path: The path in the store.

    Returns:
        True when nothing stands there; False also when the drive does not let this computer look,
        since whoever makes the folder then meets the drive's own refusal.
    """
    try:
        return not system_path(path).exists()
    except OSError:
        return False


def check_reading(path: str) -> None:
    """Ask the operating system to open a folder of a network drive, and refuse a denied one.

    rclone does not tell a denial: it lists a denied folder as an empty one, and it reports a
    folder inside a denied one as missing. The system's own error tells both cases apart.

    Args:
        path: The folder's path in the store.

    Raises:
        CloudStoreRefusedError: When the drive denies this computer the folder or one above it.
        CloudStoreUnreachableError: When macOS itself keeps PACHA from the drive, or Windows names
            another cause than a denied access, such as a drive that is not ready.
    """
    try:
        with os.scandir(system_path(path)):
            return
    except PermissionError as error:
        if _is_denied_by_drive(error):
            message = f"the network drive denies this computer the folder {path!r}"
            raise CloudStoreRefusedError(message) from error
        message = f"this computer's system does not open the folder {path!r}: {error.strerror}"
        raise CloudStoreUnreachableError(message) from error
    except OSError:
        # The folder is missing, which rclone's own answer tells, or the drive went away, which
        # ``check_drive`` tells.
        return


def check_drive(drive: PurePath) -> None:
    """Ask the operating system to open a network drive whose folder rclone found missing.

    rclone also reports every folder of a drive whose server is off as missing. A missing folder
    lets the exchange go on, so without this check PACHA would tell nobody that the computer is
    not connected (UC-10 E1).

    Args:
        drive: The drive's own folder, such as «/mnt/office».

    Raises:
        CloudStoreUnreachableError: When the system does not open the drive, whatever its reason.
    """
    try:
        with os.scandir(drive):
            return
    except OSError as error:
        message = f"the network drive {str(drive)!r} does not open: {error.strerror}"
        raise CloudStoreUnreachableError(message) from error


def _is_denied_by_drive(error: PermissionError) -> bool:
    """Tell whether the drive's own permissions deny the folder, so that she lost her access.

    A wrong yes makes PACHA erase her copy of the organisation at its next start (D-769), so only
    the one error that each system gives for a denied access counts.
    """
    # On Windows, Python raises PermissionError with the errno EACCES for many codes of the system,
    # such as 21 for a drive that is not ready and 32 for a folder that another program holds. The
    # code itself is in ``winerror``, which Python sets on Windows alone.
    windows_code: int | None = getattr(error, "winerror", None)
    if windows_code is not None:
        return windows_code == _WINDOWS_ACCESS_DENIED
    # On Linux and macOS a drive's own permissions give EACCES. macOS gives EPERM while its privacy
    # settings, which the person chooses herself, keep PACHA from the network volumes.
    return error.errno == errno.EACCES


class DrivePermissions:
    """Reads and clears the permission for everyone else on a network drive's folder."""

    def __init__(self, system: str = os.name) -> None:
        """Read the permissions of this computer's system.

        Args:
            system: The kind of system, as ``os.name`` names it; «nt» for Windows.
        """
        self._system = system

    def accesses_of(self, path: str) -> list[FolderAccess]:
        """Read whether the folder's permissions open it to everyone else.

        Args:
            path: The folder's path in the store.

        Returns:
            The access for everyone else when the folder's mode gives it any permission; no
            access otherwise.

        Raises:
            CloudStoreError: On Windows, whose access lists wait for a later task, or when the
                folder cannot be read.
        """
        mode = self._mode(path)
        if not mode & _EVERYONE_ELSE_BITS:
            return []
        return [_OPEN_TO_EVERYONE_ELSE]

    def remove(self, path: str, access: FolderAccess) -> bool:
        """Clear the permission for everyone else, which is the one access PACHA removes here.

        Args:
            path: The folder's path in the store.
            access: The access, as ``accesses_of`` reported it.

        Returns:
            True when the permission is gone; False for any other access, or when the file system
            does not let this computer change the folder's mode. A mounted drive may accept the
            change and keep the old mode, so the method reads the mode again before it answers.

        Raises:
            CloudStoreError: On Windows, or when the folder cannot be read.
        """
        if access.access != EVERYONE_ELSE:
            return False
        mode = self._mode(path)
        try:
            system_path(path).chmod(stat.S_IMODE(mode) & ~_EVERYONE_ELSE_BITS)
        except PermissionError:
            # Only the folder's owner changes its mode, so the access stays in the alert until
            # the coordinator asks the office to clear it (D-812, D-877).
            return False
        except OSError as error:
            raise CloudStoreUnreachableError(str(error)) from error
        return not self._mode(path) & _EVERYONE_ELSE_BITS

    def close_new_folder(self, path: str) -> None:
        """Close a folder that PACHA just made to the drive's other users, if the drive allows it.

        The system gives a new folder its default permissions, which let every user of the drive
        read it. The access check would then find its own organisation's folder open at the first
        exchange and alert the coordinator to an access that nobody gave (UC-10 E10, D-812).

        A drive that refuses stops no founding. The folder exists and holds no record yet, and the
        access check reads its permissions at every exchange and tells the coordinator.

        Args:
            path: The folder's path in the store.
        """
        try:
            closed = self.remove(path, _OPEN_TO_EVERYONE_ELSE)
        except CloudStoreError as error:
            _LOG.warning("PACHA could not close the new folder %r: %s", path, error)
            return
        if not closed:
            _LOG.warning("the drive keeps the new folder %r open to its other users", path)

    def _mode(self, path: str) -> int:
        if self._system == _WINDOWS:
            message = "a Windows drive's access lists wait for a later task"
            raise CloudStoreError(message)
        try:
            return system_path(path).stat().st_mode
        except OSError as error:
            raise CloudStoreUnreachableError(str(error)) from error
