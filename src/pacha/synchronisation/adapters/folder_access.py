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
"""

import os
import re
import stat
from pathlib import Path
from typing import Final

from pacha.synchronisation.ports import (
    CloudStoreError,
    CloudStoreUnreachableError,
    FolderAccess,
    FolderAccessId,
)
from pacha.synchronisation.records import Audience

EVERYONE_ELSE: Final = FolderAccessId("everyone-else")
"""The name of the permission for everyone beyond the folder's owner and group."""

_EVERYONE_ELSE_BITS: Final = stat.S_IROTH | stat.S_IWOTH | stat.S_IXOTH
_DRIVE_LETTER: Final = re.compile(r"^[A-Za-z]:")
_WINDOWS: Final = "nt"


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
        return [FolderAccess(access=EVERYONE_ELSE, audience=Audience.ANYONE, account=None)]

    def remove(self, path: str, access: FolderAccess) -> bool:
        """Clear the permission for everyone else, which is the one access PACHA removes here.

        Args:
            path: The folder's path in the store.
            access: The access, as ``accesses_of`` reported it.

        Returns:
            True when the permission is cleared; False for any other access, or when the file
            system does not let this computer change the folder's mode.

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
        return True

    def _mode(self, path: str) -> int:
        if self._system == _WINDOWS:
            message = "a Windows drive's access lists wait for a later task"
            raise CloudStoreError(message)
        try:
            return system_path(path).stat().st_mode
        except OSError as error:
            raise CloudStoreUnreachableError(str(error)) from error
