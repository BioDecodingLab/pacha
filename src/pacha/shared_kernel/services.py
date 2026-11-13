"""The outbox and the trusted clock, which every module uses.

Every module hands its records to the outbox of Synchronisation and membership, which files the
records of all modules (D-1056). No module trusts its computer's clock: the time comes from the
cloud store and the notaries (D-371).

tools/skeletons writes this file from the class diagrams of every module.
"""

# pylint: disable=duplicate-code  # Every skeleton has the same body until its task fills it.

import datetime as dt
from typing import Protocol

from pacha.shared_kernel.dtos import SharedFolder
from pacha.shared_kernel.records import Record
from pacha.shared_kernel.values import SentFile


class RecordOutbox:
    """Holds the records that wait to be sent, in the order they were made."""

    def append(self, *records: Record) -> None:
        """Asks this service to act.

        Steps that call it: create_person 6, update_person 8, anonymise_person 7, anonymise_person
        8, delete_person 9, delete_person 10, revoke_computer_key 4, disconnect_computer 4 and 121
        more.
        """
        raise NotImplementedError

    def remembers_sending(self, files: list[SentFile]) -> bool:
        """Asks this service for data and changes nothing.

        Steps that call it: synchronise 3.
        """
        raise NotImplementedError

    def records_for(self, folder: SharedFolder) -> list[Record]:
        """Asks this service for data and changes nothing.

        Steps that call it: synchronise 5.
        """
        raise NotImplementedError

    def remove(self, records: list[Record]) -> None:
        """Asks this service to act.

        Steps that call it: synchronise 10.
        """
        raise NotImplementedError


class TrustedClock(Protocol):
    """Gives the time that PACHA trusts, which no computer's clock decides."""

    def now(self) -> dt.datetime:
        """Asks this service for data and changes nothing.

        Steps that call it: take_batch 7.1, record_sequence_answers 8.1, record_sequence_answers
        14.1, record_sequence_answers 16.1, accept_proposals 5.1, set_aside_sequence 4.1, end_batch
        3.1, hand_back_assignment 4.1 and 99 more.
        """
