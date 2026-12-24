"""The history of a computer that has read no record file, which a core reads before its exchange.

``BEFORE_SYNCHRONISATION`` of ``core.py`` composes it for a core that reaches no storage, as the
tests compose it, and ``running.py`` raises its error for a record that needs a folder before an
organisation exists. The class keeps a file of its own so that ``core.py`` stays under Pylint's
limit of 1,000 lines.
"""

from collections.abc import Iterable

from pacha.shared_kernel.bus import Arrival, WaitingRecord
from pacha.shared_kernel.dtos import SharedFolder
from pacha.shared_kernel.records import Record
from pacha.shared_kernel.values import ArrivalKey


class OrganisationFolderUnknownError(RuntimeError):
    """A record needs a shared folder before this computer founded or joined an organisation."""


class NoRecordFileRead:
    """The history of a computer that has read no record file yet.

    Synchronisation and membership reads the record files and the outbox into the bus's history
    once its exchange runs; until then no record has arrived, none waits, and no record has a
    folder, because no organisation is founded or joined on this computer.
    """

    def after(self, checkpoint: ArrivalKey | None) -> Iterable[Arrival]:
        """Give no record, since none arrived.

        Args:
            checkpoint: The subscriber's checkpoint.

        Returns:
            No arrival.
        """
        del checkpoint  # Every checkpoint lies after the empty history.
        return ()

    def count_through(self, checkpoint: ArrivalKey) -> int:
        """Count no record, since none arrived.

        Args:
            checkpoint: The subscriber's checkpoint.

        Returns:
            0.
        """
        del checkpoint  # The empty history counts nothing before any checkpoint.
        return 0

    def waiting(self) -> Iterable[WaitingRecord]:
        """Give no record, since none waits.

        Returns:
            No record.
        """
        return ()

    def completes_history(self) -> bool:
        """Tell that no record is missing, since this computer sent none and received none."""
        return True

    def folder_of(self, record: Record) -> SharedFolder:
        """Refuse to file a record, since no organisation gives this computer a folder.

        Args:
            record: The record to file.

        Raises:
            OrganisationFolderUnknownError: Always.
        """
        message = f"record {record.identifier} has no shared folder before an organisation exists"
        raise OrganisationFolderUnknownError(message)
