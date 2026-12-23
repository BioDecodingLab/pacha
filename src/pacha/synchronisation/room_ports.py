"""The ports by which an exchange reads the cloud store's room and tells a coordinator of it.

They stay apart from ``ports``, whose protocols the core composes through the table of adapters,
because the exchange's own services carry them: ``ExchangeServices.room`` and
``ExchangeParts.notices`` (C12 of D-1066).
"""

from dataclasses import dataclass
from typing import Protocol

from pacha.shared_kernel.enumerations import NoticeKind
from pacha.shared_kernel.identifiers import PersonId


@dataclass(frozen=True, slots=True)
class Room:
    """The room of the cloud store, as the storage reports it.

    Attributes:
        free: The bytes still free; None when the storage gives no figure.
        total: The bytes the store holds in all; None when the storage gives no figure.
    """

    free: int | None
    total: int | None


class StoreRoom(Protocol):
    """Reads the room and the items of the cloud store (UC-10 E3 and E27, D-890, D-891)."""

    def item_limit(self) -> int | None:
        """Give the most items the store holds, such as 500,000 for a Google shared drive.

        Returns:
            The limit, trash included; None for a store without one.
        """

    def room(self, folder: str) -> Room:
        """Read the room of the store that holds a folder.

        Args:
            folder: The organisation's folder, from the store's root.

        Returns:
            The room.

        Raises:
            CloudStoreError: When the storage does not answer.
        """

    def items(self, folder: str) -> int:
        """Count the items under a folder, which lists the whole folder once.

        Args:
            folder: The organisation's folder, from the store's root.

        Returns:
            The count.

        Raises:
            CloudStoreError: When the storage does not answer.
        """


class StoreNotices(Protocol):
    """Lists a notice for this computer's person in the Desktop shell, for what no record carries.

    The notices concern the store's room, the record files that fail the arrival check and the
    computer's clock when it is off (UC-10 E19.2). The shell keeps them in its own file (D-1059),
    so Synchronisation and membership hands each notice over and never writes that file.
    """

    def tell(self, person: PersonId, kind: NoticeKind, text: str | None, occasion: str) -> None:
        """List a notice once for each occasion of its kind.

        Args:
            person: The coordinator whose computer found the state or the file, or the person
                whose computer's clock is off, whatever her role.
            kind: StoreFull, RoomRunningOut or ItemsRemaining for the room; RecordFileRejected,
                RecordFileMissing, FileNameMismatch or MisplacedFile for a file; ClockOff for
                the clock.
            text: What the notice names, such as the items that remain or the clock's error in
                whole seconds; None for nothing.
            occasion: Names what the notice is about, such as the episode of the store's state
                or of the clock, or the file, so a second exchange lists nothing new.
        """
