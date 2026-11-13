"""The ports of Annotation: a protocol for each outside service it uses.

A test plugs a fake in behind each protocol, and an adapter serves it in PACHA (C12 of D-1066).
"""

from typing import Protocol

from pacha.annotation.domain import LocalWork
from pacha.shared_kernel.dtos import SequenceAnswer, UnsavedWork
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    FieldOfASequenceId,
    MessageId,
    PartitionLockId,
    PersonId,
    SequenceId,
)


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
