"""Who could answer a field as an expert when an answer arrived, which decides the waiver.

While an organisation has no active expert, the expert that a flagged field or a sensitive
species' species field needs is waived (D-273). PACHA judges the waiver once for each answer, at
its arrival. The test is whether the organisation then had an active expert or, for a sensitive
species, an active specialist (D-786, D-947, UC-37 post). A grant and its removal count only
once their own records had arrived before the answer's record, in the arrival order that every
computer shares (D-694, D-1091). A grant made at 10:00 whose record arrives at 12:00 therefore
leaves the waiver of an answer that arrived at 11:00 as it was.
"""

from collections.abc import Collection, Iterable
from dataclasses import dataclass
from typing import Protocol

from pacha.shared_kernel.enumerations import FieldReaders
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

    def who_may_answer(
        self, answered: Iterable[PersonId], passed: Iterable[PersonId] = ()
    ) -> frozenset[PersonId]:
        """Name the experts who may still answer a field.

        An expert who answered a field, as an expert or as an annotator, is not offered it again
        (D-914), nor is one who passed it to nobody (UC-19 V4.2, D-941). A specialist reaches a
        field only by an escalation or by a review batch that names her (D-270, D-504).

        Args:
            answered: Everyone who gave a counted answer to the field.
            passed: Everyone who passed the field to nobody.

        Returns:
            The experts on hand who neither answered the field nor passed it on.
        """
        return self.experts - frozenset(answered) - frozenset(passed)


@dataclass(frozen=True)
class Availability:
    """Who could still take a doubtful field when PACHA judged it (D-941).

    Attributes:
        active: The experts and specialists who were active at the arrival of the record that made
            PACHA judge the field.
        passed: The experts who passed the field to nobody.
    """

    active: ExpertsOnHand
    passed: frozenset[PersonId] = frozenset()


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

    def was_expert_at_or_before(self, person: PersonId, arrival: ArrivalKey) -> bool:
        """Tell whether a person held the expert role when a record arrived, or at any time before.

        The end of the role, an inactive status and a deletion change no answer from yes to no, so
        a caller can tell an expert whose role or access ended from a person who never was one
        (CE-7, UC-18 E6).

        Args:
            person: The person, such as the author of a correction.
            arrival: The record's arrival key (D-1091). A grant counts once its record arrived
                before this key and once its first instant came.

        Returns:
            True when a grant of the expert role had counted by then.
        """

    def coordinators_at(
        self, organisation: OrganisationId, arrival: ArrivalKey
    ) -> frozenset[PersonId]:
        """Give the organisation's coordinators when a record arrived, who read every field.

        Args:
            organisation: The organisation.
            arrival: The record's arrival key (D-1091).
        """


def people_admitted(
    experts: ExpertsInForce,
    organisation: OrganisationId,
    readers: FieldReaders,
    arrival: ArrivalKey,
) -> frozenset[PersonId] | None:
    """Name the people who may see and answer a restricted field at an arrival (D-955).

    Example: a field is kept to the coordinators, and Lena is a coordinator and an expert. Lena is
    admitted, and an expert who is no coordinator is not.

    Args:
        experts: Reads who held a role at an arrival.
        organisation: The field's organisation.
        readers: Who may read the field.
        arrival: The arrival at which the roles are read.

    Returns:
        The people, or None for a field that every member reads.
    """
    if readers is FieldReaders.EVERY_MEMBER:
        return None
    coordinators = experts.coordinators_at(organisation, arrival)
    if readers is FieldReaders.COORDINATORS_ONLY:
        return coordinators
    on_hand = experts.experts_at(organisation, arrival)
    return coordinators | on_hand.experts | on_hand.specialists


def those_who_may_see(
    experts: ExpertsInForce | None,
    organisation: OrganisationId,
    readers: FieldReaders,
    people: Collection[PersonId],
    arrival: ArrivalKey,
) -> frozenset[PersonId]:
    """Keep the people who may still see a field, whom alone PACHA tells of it (UC-18 V5.2, D-955).

    Args:
        experts: Reads who held a role at an arrival, or None where no reader is wired. PACHA then
            tells nobody of a restricted field, since nothing says who holds a role.
        organisation: The field's organisation.
        readers: Who may read the field.
        people: The people whom a record concerns, such as the authors of its answers.
        arrival: The arrival at which the roles are read.

    Returns:
        Those of them who may see the field; all of them for a field that every member reads.
    """
    if readers is FieldReaders.EVERY_MEMBER:
        return frozenset(people)
    if experts is None:
        return frozenset()
    admitted = people_admitted(experts, organisation, readers, arrival) or frozenset()
    return admitted & frozenset(people)


def experts_who_may_see(
    experts: ExpertsInForce,
    organisation: OrganisationId,
    readers: FieldReaders,
    arrival: ArrivalKey,
) -> ExpertsOnHand:
    """Give the active experts and specialists of an arrival whom a field admits.

    An expert who may not see a restricted field cannot answer it, so the field never waits for
    her (UC-18 V5.2, D-941, D-955).

    Args:
        experts: Reads who held a role at an arrival.
        organisation: The field's organisation.
        readers: Who may read the field.
        arrival: The arrival at which the roles are read.

    Returns:
        The active experts and specialists, without those whom the field does not admit.
    """
    active = experts.active_experts_at(organisation, arrival)
    admitted = people_admitted(experts, organisation, readers, arrival)
    if admitted is None:
        return active
    return ExpertsOnHand(
        experts=active.experts & admitted, specialists=active.specialists & admitted
    )
