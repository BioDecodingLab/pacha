"""Who could answer a field as an expert when an answer arrived, which decides the waiver.

While an organisation has no active expert, the expert that a flagged field or a sensitive
species' species field needs is waived (D-273). PACHA judges the waiver once for each answer, at
its arrival. The test is whether the organisation then had an active expert or, for a sensitive
species, an active specialist (D-786, D-947, UC-37 post). A grant and its removal count only
once their own records had arrived before the answer's record, in the arrival order that every
computer shares (D-694, D-1091). A grant made at 10:00 whose record arrives at 12:00 therefore
leaves the waiver of an answer that arrived at 11:00 as it was.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Protocol

from pacha.shared_kernel.identifiers import OrganisationId, PersonId
from pacha.shared_kernel.values import ArrivalKey


@dataclass(frozen=True)
class ExpertsOnHand:
    """The people of an organisation whose expert or specialist grant was in force at an instant.

    Attributes:
        experts: The people with an expert grant in force.
        specialists: The people with a specialist grant in force.
    """

    experts: frozenset[PersonId]
    specialists: frozenset[PersonId]

    def waive_flag(self) -> bool:
        """Tell whether the expert that a flag waits for is waived, since no expert was active.

        Returns:
            True when no expert grant was in force (D-273, UC-02 post).
        """
        return not self.experts

    def waive_sensitive(self) -> bool:
        """Tell whether the experts of a sensitive species' species field are waived.

        A specialist counts as an expert for a sensitive species (D-786), so her grant alone
        keeps the experts that the field needs.

        Returns:
            True when neither an expert nor a specialist grant was in force (UC-37 post).
        """
        return not self.experts and not self.specialists

    def who_may_answer(self, answered: Iterable[PersonId]) -> frozenset[PersonId]:
        """Name the experts who may still answer a field, leaving out those who answered it.

        An expert who answered a field, as an expert or as an annotator, is not offered it again
        (D-914), and a specialist reaches a field only by an escalation (D-270).

        Args:
            answered: Everyone who gave a counted answer to the field.

        Returns:
            The experts on hand who gave no answer to the field.
        """
        return self.experts - frozenset(answered)


class ExpertsInForce(Protocol):
    """Reads which experts and specialists an organisation had at an arrival (C12 of D-1066)."""

    def organisation_of(self, person: PersonId) -> OrganisationId | None:
        """Give the organisation that a person's records name, even after her deletion.

        Args:
            person: The person.

        Returns:
            Her organisation, or None when no record of hers arrived.
        """

    def experts_at(self, organisation: OrganisationId, arrival: ArrivalKey) -> ExpertsOnHand:
        """Give the organisation's experts and specialists on hand when a record arrived.

        Args:
            organisation: The organisation.
            arrival: The record's arrival key, such as an answer's (D-1091). A grant counts once
                its record arrived before this key and while the key's stamp lies within the
                grant; a removal counts once its record arrived before this key.
        """

    def active_experts_at(self, organisation: OrganisationId, arrival: ArrivalKey) -> ExpertsOnHand:
        """Give the experts and specialists on hand who were active when a record arrived.

        A coordinator sets a person inactive when that person leaves, and the grants stay as they
        are (UC-36). Only active experts take part in the experts' check (UC-47 V6, D-742).

        Args:
            organisation: The organisation.
            arrival: The record's arrival key (D-1091). A person's status counts once the record
                that sets it had arrived by this key.
        """
