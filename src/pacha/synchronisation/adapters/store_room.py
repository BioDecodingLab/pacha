"""The reading of the cloud store's room and items through rclone's remote control.

``operations/about`` gives the room in one call, so every exchange reads it. ``operations/size``
lists the whole folder to count its items, so the exchange calls it only as ``RoomPolicy`` allows
(D-890). The item limit belongs to the storage: a Google shared drive holds at most 500,000 items,
trash included, and the other storages have none.

Pydantic reads each reply in strict mode at this boundary (D-1047). A figure in text or a boolean
therefore raises ``CloudStoreError``, so a malformed reply never counts the store as full.
"""

from typing import Final

from pydantic import BaseModel, ConfigDict, ValidationError

from pacha.synchronisation.adapters.rclone import RcloneControl
from pacha.synchronisation.ports import CloudStoreError
from pacha.synchronisation.room_ports import Room, StoreRoom

SHARED_DRIVE_ITEMS: Final = 500_000
"""The most items a Google shared drive holds, trash included (D-890)."""


class _About(BaseModel):
    """The part of rclone's ``operations/about`` answer that PACHA reads.

    A storage omits a figure that it does not know, such as the size of a network drive's quota.
    """

    model_config = ConfigDict(strict=True, frozen=True, extra="ignore")

    total: int | None = None
    free: int | None = None


class _Size(BaseModel):
    """The part of rclone's ``operations/size`` answer that PACHA reads."""

    model_config = ConfigDict(strict=True, frozen=True, extra="ignore")

    count: int


class RcloneRoom(StoreRoom):
    """Reads the room and the items of the store through a running rclone daemon."""

    def __init__(self, control: RcloneControl, remote: str, item_limit: int | None = None) -> None:
        """Point the reading at a remote.

        Args:
            control: The control of a running daemon.
            remote: rclone's name of the store's root, as ``RcloneStore`` takes it.
            item_limit: The most items the store holds; None for a store without a limit.
        """
        self._control = control
        self._remote = remote
        self._item_limit = item_limit

    def item_limit(self) -> int | None:
        """Give the most items the store holds.

        Returns:
            The limit, or None for a store without one.
        """
        return self._item_limit

    def room(self, folder: str) -> Room:
        """Read the room of the store that holds a folder.

        Args:
            folder: The organisation's folder, from the store's root.

        Returns:
            The free bytes and the size, each None when the storage omits it.

        Raises:
            CloudStoreError: When rclone fails or answers in a form PACHA does not read.
        """
        reply = self._control.call("operations/about", {"fs": self._fs_of(folder)})
        try:
            about = _About.model_validate(reply)
        except ValidationError as error:
            message = f"rclone gave the room of {folder} in a form PACHA does not read: {error}"
            raise CloudStoreError(message) from error
        return Room(free=about.free, total=about.total)

    def items(self, folder: str) -> int:
        """Count the files under a folder, at any depth.

        Args:
            folder: The organisation's folder, from the store's root.

        Returns:
            The count.

        Raises:
            CloudStoreError: When rclone fails or answers in a form PACHA does not read.
        """
        reply = self._control.call("operations/size", {"fs": self._fs_of(folder)})
        try:
            return _Size.model_validate(reply).count
        except ValidationError as error:
            message = f"rclone counted {folder} in a form PACHA does not read: {error}"
            raise CloudStoreError(message) from error

    def _fs_of(self, folder: str) -> str:
        # rclone reads the room of a remote's root, so the folder joins the remote's name, as
        # «/» and «mnt/office» give «/mnt/office».
        if self._remote.endswith(("/", ":")):
            return self._remote + folder
        return f"{self._remote}/{folder}"
