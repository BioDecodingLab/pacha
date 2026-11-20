"""The adapters of Annotation on this computer.

A take compares the size of a batch's media with the room that this computer's disk has above
the 2 GB that PACHA keeps free (UC-01 E5, D-593). LocalStoreDisk reads the disk's free bytes for the
port ``LocalStore`` of ports.py, and a test plugs a fake in behind the same method (C12 of D-1066).
"""

import shutil
from pathlib import Path


class LocalStoreDisk:
    """Reads the free room of the disk that holds this computer's local store of media.

    It serves ``LocalStore.free_bytes``. The port's other method drops a message's text, which
    belongs to the task of ``erase_message_text``, so this class does not serve it yet.
    """

    def __init__(self, folder: Path) -> None:
        """Name the folder whose disk the adapter measures.

        Args:
            folder: The local store's folder, or another folder on its disk; it must exist.
        """
        self._folder = folder

    def free_bytes(self) -> int:
        """Give the free bytes of the disk that holds the folder.

        Steps that call it: get_room_check 4, through take_batch 6.

        Returns:
            The bytes that this computer's user may still write on that disk, as the system
            reports them.

        Raises:
            OSError: When the folder no longer exists or cannot be read.
        """
        return shutil.disk_usage(self._folder).free
