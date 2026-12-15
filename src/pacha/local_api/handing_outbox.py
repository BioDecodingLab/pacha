"""The outbox that writes an act's records, then hands them to the bus.

Annotation, the Field register, Models and datasets, Media, and Publication and analysis take it
from the core's composition, which joins the core's one outbox to its one bus (D-577, D-1056).
"""

from pacha.shared_kernel.bus import RecordBus
from pacha.shared_kernel.records import Record
from pacha.shared_kernel.services import RecordOutbox, Withdrawal


class HandingOutbox:
    """Writes the records of an act to the outbox, then hands them to the bus.

    The outbox ports of Annotation, the Field register, Models and datasets, Media, and
    Publication and analysis ask for both steps, so every subscriber of a record takes it on the
    author's computer as soon as the outbox keeps it (D-577, D-1056). The bus leaves the handing
    to the outbox's owner, Synchronisation and membership, whose service hands its own records
    after each append. The other five services never hand a record, so the start gives each of
    them this outbox.
    """

    def __init__(self, outbox: RecordOutbox, bus: RecordBus) -> None:
        """Join the core's one outbox and its one bus.

        Args:
            outbox: The outbox in PACHA's data folder.
            bus: The bus that holds every module's subscriber.
        """
        self._outbox = outbox
        self._bus = bus

    def append(self, *records: Record) -> None:
        """Write the records of one act, then hand them to the subscribers of their types.

        Args:
            *records: The records of the act, in the order the act made them.
        """
        self._outbox.append(*records)
        # The records reach the subscribers only after the outbox holds them, so every row that a
        # subscriber writes has its record on disk (D-577).
        self._bus.hand_on_waiting(records)

    def retract(self, records: list[Record]) -> Withdrawal:
        """Take back the records of a cancelled act that still wait, as Media's outbox port asks.

        Media deletes the rows of a cancelled import itself, so only the outbox changes here
        (UC-14 V15).

        Args:
            records: The records of the act, in the order the act made them.

        Returns:
            The records taken back and the records already sent, each in the order given.
        """
        return self._outbox.withdraw(records)
