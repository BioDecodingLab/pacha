"""Tells whether a record's author held the role that the record's count needs (UC-10 E9).

The arrival check knows the roles that an operation needs. A module asks for a role again where
only its own rows show what the record needs, or as a second guard (D-190). Every module asks
through ``author_held_one_of``, so an act that a coordinator counts is judged by one rule.
"""

from collections.abc import Collection
from typing import Protocol

from pacha.shared_kernel.enumerations import Role
from pacha.shared_kernel.identifiers import OrganisationId, PersonId
from pacha.shared_kernel.records import Record
from pacha.shared_kernel.values import ArrivalKey


class RoleReads(Protocol):
    """Reads who held a role in an organisation by the arrival of a record.

    The read-only people view serves it, and each method keeps the signature of the same method of
    ``PeopleView`` (D-1038, D-1057).
    """

    def with_role_on_arrival(
        self, organisation: OrganisationId, role: Role, arrival: ArrivalKey
    ) -> frozenset[PersonId]:
        """Give the people of an organisation whose grant of a role counted at an arrival.

        Args:
            organisation: The organisation.
            role: The role, such as coordinator.
            arrival: The record's arrival key (D-1091).

        Returns:
            The people who held the role then.
        """

    def with_role_on_arrival_or_before(
        self, organisation: OrganisationId, role: Role, arrival: ArrivalKey
    ) -> frozenset[PersonId]:
        """Give the people who held a role at an arrival or earlier, even if deleted since.

        Args:
            organisation: The organisation.
            role: The role, such as coordinator.
            arrival: The record's arrival key (D-1091).

        Returns:
            The people who held the role then or at some instant before.
        """


def author_held_one_of(
    record: Record,
    roles: Collection[Role],
    arrival: ArrivalKey,
    *,
    organisation: OrganisationId,
    people: RoleReads,
) -> bool:
    """Tell whether a record's author held one of some roles, as the count of the record needs.

    A record needs the role at its arrival. A record that a coordinator's decision counts came
    after its author's role or access had ended, so a role that she held at the decision's arrival
    or earlier is enough (CE-7, D-1114). The time that the record carries decides nothing (UC-10
    E19), and a person who never held the role gains nothing by the decision (UC-10 E23).

    Args:
        record: The record.
        roles: The roles of which the author needs one.
        arrival: The arrival from which the record counts: its own, or that of the decision.
        organisation: The organisation in which she needs the role.
        people: Reads who held each role.

    Returns:
        True when the author held one of the roles.
    """
    held_by = (
        people.with_role_on_arrival_or_before
        if record.counted_by_decision
        else people.with_role_on_arrival
    )
    return any(record.author in held_by(organisation, role, arrival) for role in sorted(roles))
