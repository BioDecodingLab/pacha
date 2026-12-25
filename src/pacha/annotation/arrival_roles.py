"""Which role a person's answer or take needs, judged when its record arrives (UC-10 E9, QA-5).

The arrival check of Synchronisation and membership knows keys, access and roles, and nothing of
an assignment or of a batch. An annotator may sign an answer, so the check counts an answer that
she signs for a review assignment, where it would weigh as an expert's. Only the rows of this
module show which work a record belongs to, so its handlers also ask whether the author held, at
the arrival, a role that this work needs (CE-7, D-1114).

A role counts by the grants and removals that had arrived before the record, so a later grant or
removal changes no verdict, and a replay gives the same rows (D-694, D-1091).
"""

from collections.abc import Mapping
from types import MappingProxyType
from typing import Final

from pacha.annotation.domain import HOLDING_ROLES, NEEDED_ROLE
from pacha.annotation.ports import RolesOnArrival
from pacha.shared_kernel.enumerations import AssignmentKind, BatchKind, Role
from pacha.shared_kernel.identifiers import PersonId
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
        return self._held_one_of(person, ANSWERING_ROLES[kind], arrival)

    def may_take(self, person: PersonId, kind: BatchKind, arrival: ArrivalKey) -> bool:
        """Tell whether the person may hold a batch of this kind by her own record.

        A take needs the role of the batch's kind (UC-01 V1, E4). A coordinator may also name
        herself, as she names anyone else, when she holds a role that a holder may have (UC-07).

        Args:
            person: The author of the record, who is also the holder that it names.
            kind: The kind of the batch.
            arrival: The position at which the record counts.

        Returns:
            True when she held the role then.
        """
        if self._held_one_of(person, frozenset({NEEDED_ROLE[kind]}), arrival):
            return True
        return self._held_one_of(
            person, frozenset({Role.COORDINATOR}), arrival
        ) and self._held_one_of(person, HOLDING_ROLES[kind], arrival)

    def _held_one_of(self, person: PersonId, roles: frozenset[Role], arrival: ArrivalKey) -> bool:
        if self._people is None:
            return True
        # Her deletion takes her row away and leaves her records, so a replay after the deletion
        # still finds the organisation in which she held the role (D-228, C52 of D-1079).
        organisation = self._people.organisation_on_record(person)
        return organisation is not None and any(
            person in self._people.with_role_on_arrival(organisation, role, arrival)
            for role in sorted(roles)
        )
