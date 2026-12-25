"""The people a notice goes to, which a record does not name: a port over other modules' views.

A record names its author and sometimes one person, but a notice often goes to others: the
expert who escalated a field, every coordinator, the authors of the answers on a reopened field.
Each module's views hold those facts, and the shell reads another module's data only through its
views (D-1038). The port keeps the reactions of the shell apart from the views, so a test plugs in
a fake and PACHA's start composes the port from the views (C12 of D-1066).

Who holds a role changes over time, and a replay hands every record to the shell a second time
(C52 of D-1079). Each question that depends on the moment therefore takes the arrival key of the
record, and a view answers as of that key, never as of today. The same record then lists the same
notices on every computer and in every replay (D-1091).
"""

from dataclasses import dataclass
from typing import Protocol

from pacha.shared_kernel.identifiers import (
    AssignmentId,
    BackupPlaceId,
    FieldOfASequenceId,
    MediaId,
    PersonId,
    RecordId,
)
from pacha.shared_kernel.values import ArrivalKey


@dataclass(frozen=True, slots=True)
class ReopenedField:
    """A field of a sequence that stopped being Final, with the people whose answers it holds.

    Attributes:
        field: The field.
        authors: The authors of the answers on the field, who check them again (D-943).
    """

    field: FieldOfASequenceId
    authors: frozenset[PersonId]


@dataclass(frozen=True)
class ClosedAssignment:
    """An assignment that a record closed, with the people to tell (UC-16 E8, UC-19 E7, E10).

    Attributes:
        assignment: The closed assignment.
        holder: The person who held it.
        escalating_expert: The expert who escalated its fields, or None for a review batch.
        fields: The escalated fields that it still held, none for a review batch.
        successor: The assignment that replaced it, or None.
        successor_holder: The person whom that assignment names, or None.
        successor_fields: The escalated fields that the successor holds, none for a review batch.
    """

    assignment: AssignmentId
    holder: PersonId
    escalating_expert: PersonId | None = None
    fields: tuple[FieldOfASequenceId, ...] = ()
    successor: AssignmentId | None = None
    successor_holder: PersonId | None = None
    successor_fields: tuple[FieldOfASequenceId, ...] = ()


class NoticeAudience(Protocol):
    """What the other modules tell the shell about who a notice goes to.

    Annotation, Synchronisation and membership, Media and the Field register hold these facts in
    their own files and offer them through read-only views (D-1038, D-1057). A reaction asks the
    port while it handles a record, inside the subscriber's transaction. A question that depends on
    the moment takes the record's arrival key, and the view answers as of that key, so a replay
    that hands the record again gets the same answer (C52 of D-1079, D-1091). The caller keeps the
    order of its subscribers: Annotation derives its fields before the shell asks for them.
    """

    def coordinators(self, as_of: ArrivalKey) -> frozenset[PersonId]:
        """Name every person who held the coordinator role when a record arrived.

        Args:
            as_of: The arrival key of the record that causes the notice.

        Returns:
            The coordinators of the organisation at that arrival.
        """

    def escalating_expert(self, escalation: AssignmentId) -> PersonId | None:
        """Name the expert who escalated the fields of an escalation.

        A coordinator who replaces a person issues the new escalation, so the view follows each
        replacement back to the escalation that the expert issued (A202, UC-19 E10.1). The answer
        never changes, so the question takes no arrival key.

        Args:
            escalation: The assignment that holds the escalated fields.

        Returns:
            The expert, or None when the file holds no such escalation.
        """

    def closed_by(self, record: RecordId) -> ClosedAssignment | None:
        """Give the assignment that a cancellation, a reassignment or a hand-back closed.

        A closing that lost to an earlier one closed nothing, so the answer never changes and the
        question takes no arrival key.

        Args:
            record: The closing's record.

        Returns:
            The assignment and its people, or None when the record closed none.
        """

    def settled_escalations(self, as_of: ArrivalKey) -> tuple[ClosedAssignment, ...]:
        """List the escalations that a record completed before their holder answered.

        Args:
            as_of: The arrival key of a record that changes a field's state, or of an escalation
                that arrived after its fields were settled.

        Returns:
            Each escalation that became Complete at that arrival (UC-19 E7.1).
        """

    def reopened_fields(self, as_of: ArrivalKey) -> tuple[ReopenedField, ...]:
        """List the fields that stopped being Final because of one record.

        Args:
            as_of: The arrival key of a record that adds or excludes answers, changes the
                consensus rule's values or undoes a merge; its record identifier names the
                record.

        Returns:
            Each field that left Final through it, with the authors of the answers it held at that
            arrival; empty while Annotation has not derived the fields yet.
        """

    def medium_name(self, media: MediaId, as_of: ArrivalKey) -> str | None:
        """Give the readable name of the sequence that a medium belonged to at an arrival.

        Args:
            media: The medium.
            as_of: The arrival key of the record that causes the notice.

        Returns:
            The name, such as «ST07_R2-0133», or None when no module knows the medium.
        """

    def deployments_without_verified_copy(self, place: BackupPlaceId, as_of: ArrivalKey) -> int:
        """Count the deployments whose verified copy lived only on a backup place.

        Args:
            place: The backup place, recorded lost.
            as_of: The arrival key of the record that recorded the loss.

        Returns:
            The number of deployments that need a new backup at that arrival (UC-15 V6.2).
        """


class NobodyKnown:
    """Stands in until PACHA's start composes the port from the views: it names no one.

    The subscriber of the shell is built from the shell's file alone, as the wiring of the local
    API builds every module's subscriber. Until that wiring hands over the real audience, each
    reaction finds nobody to tell and lists nothing. The notice that tells an author her act was
    refused needs no audience, so it still reaches her.
    """

    def coordinators(self, as_of: ArrivalKey) -> frozenset[PersonId]:
        """Name no one."""
        del as_of  # No view answers yet.
        return frozenset()

    # pylint: disable-next=useless-return  # The protocol answers None, and mypy wants the return.
    def escalating_expert(self, escalation: AssignmentId) -> PersonId | None:
        """Know no escalation."""
        del escalation  # No view answers yet.
        return None

    # pylint: disable-next=useless-return  # The protocol answers None, and mypy wants the return.
    def closed_by(self, record: RecordId) -> ClosedAssignment | None:
        """Know no closing."""
        del record  # No view answers yet.
        return None

    def settled_escalations(self, as_of: ArrivalKey) -> tuple[ClosedAssignment, ...]:
        """Know no settled escalation."""
        del as_of  # No view answers yet.
        return ()

    def reopened_fields(self, as_of: ArrivalKey) -> tuple[ReopenedField, ...]:
        """Know no reopened field."""
        del as_of  # No view answers yet.
        return ()

    # pylint: disable-next=useless-return  # The protocol answers None, and mypy wants the return.
    def medium_name(self, media: MediaId, as_of: ArrivalKey) -> str | None:
        """Know no medium."""
        del media, as_of  # No view answers yet.
        return None

    def deployments_without_verified_copy(self, place: BackupPlaceId, as_of: ArrivalKey) -> int:
        """Know no deployment."""
        del place, as_of  # No view answers yet.
        return 0
