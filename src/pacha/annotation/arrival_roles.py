"""Which role a person's answer or take needs, judged when its record arrives (UC-10 E9, QA-5).

The arrival check of Synchronisation and membership knows keys, access and roles, and nothing of
an assignment or of a batch. An annotator may sign an answer, so the check counts an answer that
she signs for a review assignment, where it would weigh as an expert's. Only the rows of this
module show which work a record belongs to, so its handlers also ask whether the author held, at
the arrival, a role that this work needs (CE-7, D-1114).

A role counts by the grants and removals that had arrived before the record, so a later grant or
removal changes no verdict, and a replay gives the same rows (D-694, D-1091). A coordinator may
count an act that came after its author's role had ended. The role that she had held is then
enough, and a role that she never held stays wanting (CE-7, UC-10 E23).
"""

from collections.abc import Callable, Mapping
from functools import partial
from types import MappingProxyType
from typing import Final

from pacha.annotation.domain import HOLDING_ROLES, NEEDED_ROLE
from pacha.annotation.ports import RolesOnArrival
from pacha.shared_kernel.author_roles import author_held_one_of
from pacha.shared_kernel.enumerations import AssignmentKind, BatchKind, Role
from pacha.shared_kernel.identifiers import OrganisationId, PersonId
from pacha.shared_kernel.records import Record
from pacha.shared_kernel.values import ArrivalKey

ANSWERING_ROLES: Final[Mapping[AssignmentKind, frozenset[Role]]] = MappingProxyType(
    {
        AssignmentKind.ANNOTATION: HOLDING_ROLES[BatchKind.ANNOTATION],
        # A coordinator may name a specialist on a review batch, where he answers as an expert
        # does (D-504, D-511).
        AssignmentKind.REVIEW: HOLDING_ROLES[BatchKind.REVIEW],
        AssignmentKind.ESCALATION: frozenset({Role.EXPERT, Role.SPECIALIST}),
    }
)
"""The roles of which an answer's author needs one, by the kind of the assignment (UC-19)."""


class RolesHeld:
    """Tells whether a person held a role that her work needs when its record arrived."""

    def __init__(self, people: RolesOnArrival | None) -> None:
        """Keep the reader of the roles.

        Args:
            people: Reads who held a role when a record arrived. None says that no reader is
                wired, and then every person passes, since nothing shows that she lacks the role.
        """
        self._people = people

    def may_answer(self, person: PersonId, kind: AssignmentKind, arrival: ArrivalKey) -> bool:
        """Tell whether the person's answer in an assignment of this kind counts by her role.

        Args:
            person: The author of the answer, who holds the assignment.
            kind: The kind of the assignment.
            arrival: The arrival key of the answer's record.

        Returns:
            True when she held one of the roles that the kind needs.
        """
        people = self._people
        return people is None or _held_one_of(
            person, ANSWERING_ROLES[kind], arrival, people, people.with_role_on_arrival
        )

    def ever_qualified(self, person: PersonId, kind: AssignmentKind, arrival: ArrivalKey) -> bool:
        """Tell whether the person held a role for this kind of work at an arrival or earlier.

        A coordinator may count an answer that came too late, but never one of a person who was
        never allowed to do its work (CE-7, UC-10 E23).

        Args:
            person: The author of an answer, or the holder that a take names.
            kind: The kind of the work: of the answer's assignment, or of the take.
            arrival: The arrival key of that answer or take, or of the decision that would count
                the answer.

        Returns:
            True when she had held one of the roles that the kind needs.
        """
        people = self._people
        return people is None or _held_one_of(
            person, ANSWERING_ROLES[kind], arrival, people, people.with_role_on_arrival_or_before
        )

    def ever_expert(self, person: PersonId, arrival: ArrivalKey) -> bool:
        """Tell whether the person was an expert at an arrival or earlier.

        A correction names no assignment, so only the expert role gives its author the right to
        make it (I-19, UC-18 E6).

        Args:
            person: The author of the correction.
            arrival: The arrival key of the decision that would count it.

        Returns:
            True when she had held the expert role.
        """
        people = self._people
        return people is None or _held_one_of(
            person, frozenset({Role.EXPERT}), arrival, people, people.with_role_on_arrival_or_before
        )

    def may_take(self, act: Record, kind: BatchKind, arrival: ArrivalKey) -> bool:
        """Tell whether the author of an act may hold a batch of this kind by it.

        A take needs the role of the batch's kind (UC-01 V1, E4). A coordinator may also name
        herself, as she names anyone else, when she holds a role that a holder may have (UC-07).

        Args:
            act: The take, or the reassignment that issues the new assignment, whose author is
                also the holder. An act that a decision counts needs a role that she had held.
            kind: The kind of the batch.
            arrival: The position at which the act counts.

        Returns:
            True when she held the role that the act needs.
        """
        if self._people is None:
            return True
        organisation = self._people.organisation_on_record(act.author)
        if organisation is None:
            return False
        held_one_of = partial(
            author_held_one_of,
            act,
            arrival=arrival,
            organisation=organisation,
            people=self._people,
        )
        return held_one_of({NEEDED_ROLE[kind]}) or (
            held_one_of({Role.COORDINATOR}) and held_one_of(HOLDING_ROLES[kind])
        )


def _held_one_of(
    person: PersonId,
    roles: frozenset[Role],
    arrival: ArrivalKey,
    people: RolesOnArrival,
    holders: Callable[[OrganisationId, Role, ArrivalKey], frozenset[PersonId]],
) -> bool:
    # Her deletion takes her row away and leaves her records, so a replay after the deletion
    # still finds the organisation in which she held the role (D-228, C52 of D-1079).
    organisation = people.organisation_on_record(person)
    return organisation is not None and any(
        person in holders(organisation, role, arrival) for role in sorted(roles)
    )
