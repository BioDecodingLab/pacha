"""The ports by which an exchange reads the cloud store's room and tells people what it found.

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
            folder: The folder's path from the store's root; empty for the root itself.

        Returns:
            The room.

        Raises:
            CloudStoreError: When the storage does not answer.
        """

    def items(self, folder: str) -> int:
        """Count the items under a folder, which lists the whole folder once.

        Args:
            folder: The folder's path from the store's root; empty for the root itself.

        Returns:
            The count.

        Raises:
            CloudStoreError: When the storage does not answer.
        """


class StoreNotices(Protocol):
    """Lists a notice for this computer's person in the shell, for what no counted record carries.

    The notices concern the store's room, the record files that fail the arrival check, the
    computer's clock when it is off (UC-10 E19.2) and three days without a file from any
    coordinator's computer (UC-10 E28). They also concern a new computer key whose registration
    waits for a coordinator's countersignature or was refused (UC-10 E12.3 and E15, D-954). The
    shell keeps them in its own file (D-1059), so Synchronisation and membership hands each notice
    over and never writes that file.
    """

    def tell(self, person: PersonId, kind: NoticeKind, text: str | None, occasion: str) -> None:
        """List a notice once for each occasion of its kind.

        Args:
            person: The person of this computer: a coordinator for the room, the files and a new
                computer key, and any member for the clock, the coordinators' silence and the
                refusal of her own computer's key.
            kind: StoreFull, RoomRunningOut or ItemsRemaining for the room; RecordFileRejected,
                RecordFileMissing, FileNameMismatch or MisplacedFile for a file; ComputerAdded
                for a new computer key whose registration waits; KeyRegistrationRefused for one
                that a coordinator's computer refused; ClockOff for the clock;
                NoCoordinatorSynchronised for the coordinators' silence.
            text: What the notice names, such as the items that remain, the clock's error in
                whole seconds, or the person of a new key with the command that made it; None for
                nothing.
            occasion: Names what the notice is about, such as the episode of the store's state
                or of the clock, the file, the time of the coordinators' last file, or the new
                key's fingerprint, so a second exchange lists nothing new.
        """

    def lists(self, person: PersonId, kind: NoticeKind, occasion: str) -> bool:
        """Tell whether an occasion of a kind already listed its notice, read or unread.

        A caller that asks the storage for a notice's words asks here first, so a notice that
        stands costs no request at the next exchange.

        Args:
            person: The person of this computer.
            kind: The notice's kind.
            occasion: What the notice is about, as ``tell`` takes it.
        """

    def end(self, person: PersonId, kind: NoticeKind, *, spared: str) -> None:
        """Take a person's notices of one kind off her list, once what they name is over.

        Args:
            person: The person of this computer.
            kind: The kind of the notices, such as NoCoordinatorSynchronised, which ends once a
                coordinator's file arrives (UC-10 E28.2).
            spared: The latest occasion, whose notice stays when it has one.
        """
