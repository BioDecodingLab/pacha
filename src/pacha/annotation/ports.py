"""The ports of Annotation: a protocol for each outside service it uses.

A test plugs a fake in behind each protocol, and an adapter serves it in PACHA (C12 of D-1066).
"""

import datetime as dt
from typing import Protocol

from pacha.annotation.domain import LocalWork
from pacha.shared_kernel.dtos import PartitionScope, SequenceAnswer, UnsavedWork
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    FieldOfASequenceId,
    MessageId,
    PartitionLockId,
    PersonId,
    SequenceId,
    SurveyId,
)
from pacha.shared_kernel.records import Record


class LocalStore(Protocol):
    """Hides the local store behind a protocol, so a test plugs in a fake.

    Design source: D-1057: the local store of this computer.
    """

    def drop_text(self, message: MessageId) -> None:
        """Asks the outside service behind this port to act.

        Steps that call it: erase_message_text 5.
        """

    def free_bytes(self) -> int:
        """Asks this service for data and changes nothing.

        Steps that call it: get_room_check 4.
        """


class LocalWorkStore(Protocol):
    """Hides the local work store behind a protocol, so a test plugs in a fake.

    Design source: D-1050: the unsaved work of this computer; UC-02 V6.1.
    """

    def drop_tracks(self, annotator: PersonId, sequence: SequenceId) -> None:
        """Asks the outside service behind this port to act.

        Steps that call it: clear_proposals 6.
        """

    def keep_answers(
        self, annotator: PersonId, sequence: SequenceId, partial_answer: SequenceAnswer
    ) -> None:
        """Asks the outside service behind this port to act.

        Steps that call it: set_aside_sequence 6.
        """

    def drop_proposal(self, coordinator: PersonId, lock: PartitionLockId) -> None:
        """Asks the outside service behind this port to act.

        Steps that call it: abandon_partition 5.
        """

    def keep_work(
        self, member: PersonId, field_of_a_sequence: FieldOfASequenceId, work: UnsavedWork
    ) -> None:
        """Asks the outside service behind this port to act.

        Steps that call it: set_aside_field 6.
        """

    def open_work(self, assignment: AssignmentId) -> LocalWork:
        """Asks this service for data and changes nothing.

        Steps that call it: get_hand_back_preview 4.
        """


class BackupPort(Protocol):
    """Hides the backup behind a protocol, so a test plugs in a fake.

    Design source: D-957 and D-958: backups drop erased text.
    """

    def note_erased_text(self, message: MessageId) -> None:
        """Asks the outside service behind this port to act.

        Steps that call it: erase_message_text 6.
        """


class Outbox(Protocol):
    """Takes the records of one act, which the command of Annotation hands over.

    Synchronisation and membership owns the outbox. Its ``append`` writes the records to disk,
    then hands them to the bus, so the author's computer shows the act at once (D-577, D-1056).

    Design source: the sequence diagrams of the commands, message ``append`` to the RecordOutbox.
    """

    def append(self, *records: Record) -> None:
        """Write the records of one act, which commit together or not at all.

        Args:
            *records: The records of the act, in the order the act made them.
        """


class PartitionReads(Protocol):
    """Reads what a partition needs from the data that the other modules own.

    An adapter over the read-only views serves it (D-1038, D-1057). The design names no view
    method for these two reads, so the module asks for them through this port (C12 of D-1066).
    """

    def sequences_of(self, scope: PartitionScope) -> frozenset[SequenceId]:
        """List the sequences that a level covers, whatever its period and filters.

        Two requests collide when their levels share sequences (UC-06 main.2).

        Args:
            scope: The survey, stations, deployments, prioritised set or batches of the request.

        Returns:
            Every sequence of the level.
        """

    def survey_code(self, survey: SurveyId) -> str:
        """Give the code that starts the readable code of the survey's batches (D-348).

        Args:
            survey: The survey of the batch.

        Returns:
            The survey's code, such as ``S26``.
        """


class LockHeartbeats(Protocol):
    """Keeps when a coordinator's computer last marked a partition lock alive (D-904).

    The cloud store holds the marks: the computer marks its lock each time it reads the locks,
    every 5 seconds while the request is open (D-535). A lock lapses 10 minutes after its last
    mark.
    """

    def last_marked(self, lock: PartitionLockId) -> dt.datetime | None:
        """Give the instant of the lock's last mark.

        Args:
            lock: The lock.

        Returns:
            The instant, or None when no mark exists.
        """

    def mark_alive(self, lock: PartitionLockId, at: dt.datetime) -> None:
        """Mark the lock alive at an instant.

        Args:
            lock: The lock.
            at: The trusted time of the mark (D-371).
        """
