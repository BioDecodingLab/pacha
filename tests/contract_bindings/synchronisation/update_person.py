"""The contract binding of update_person: it arranges the people of one organisation and reads.

The binding opens the computer of a founder, who is the coordinator, and a second person, Nuno,
whom she recorded as an annotator and an expert of birds. Each clause gets the state it needs and
the changes that realise it. The binding never calls the operation: the contract test does
(D-1047).
"""

import datetime as dt
import json
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from uuid import UUID

from pacha.shared_kernel.dtos import PersonChanges
from pacha.shared_kernel.enumerations import PersonStatus, Role
from pacha.shared_kernel.identifiers import PersonId
from pacha.synchronisation.records import ROLE_GRANT, RoleGrantBody
from pacha.synchronisation.store import MembershipRows
from tests.contracts.operations.contract import Call, Clause, ContractWorld
from tests.support.founding import FakeOpenAssignments, FoundingWorld
from tests.support.people import (
    NUNO,
    RODENTS,
    SELMA,
    SPECIES_LIST,
    add_person,
    an_open_assignment,
    founded_world,
    grant_of,
    hand_in,
    no_changes,
    set_inactive,
)

_SPECIALIST_ENDS = dt.date(2030, 6, 30)


@contextmanager
def open_world(folder: Path) -> Iterator[ContractWorld]:
    """Open the computer of a coordinator and the people she recorded, for one arranged state.

    Args:
        folder: The folder of the state; it holds the module's file and the outbox's file.

    Yields:
        The world, which the contract test arranges, reads and snapshots.
    """
    assignments = FakeOpenAssignments()
    with founded_world(folder, assignments=assignments) as (world, founder):
        yield _Updating(world, founder, assignments)


class _Updating:
    """The world of one coordinator who changes a person, as the contract test reads it."""

    def __init__(
        self, world: FoundingWorld, coordinator: PersonId, assignments: FakeOpenAssignments
    ) -> None:
        self._world = world
        self._coordinator = coordinator
        self._assignments = assignments
        self._person = add_person(world, coordinator, NUNO)

    def arrange(self, clause: Clause) -> Call:
        """Give the call that realises the clause, after the state that the clause needs."""
        coordinator, person = self._coordinator, self._person
        changes = self._changes_for(clause.identifier)
        match clause.identifier:
            case "X1":
                self._assignments.holders[person] = an_open_assignment(person)
            case "X2":
                add_person(self._world, coordinator, SELMA)
                person = coordinator
            case "X3":
                person = coordinator
            case "X4":
                self._read_then_change_elsewhere()
            case "X5":
                self._world.own.connection.execute(
                    'UPDATE "person" SET "anonymised" = 1 WHERE "id" = ?', (str(person),)
                )
                self._world.own.connection.commit()
            case "Q10":
                set_inactive(self._world, coordinator, person)
        arguments = {"coordinator": coordinator, "person": person, "changes": changes}
        return Call(self._world.service, arguments)

    def _changes_for(self, clause: str) -> PersonChanges:
        """Give the changes that realise one clause; the other clauses take the plain grant."""
        fields = no_changes()
        match clause:
            case "Q5" | "Q6":
                fields["roles_to_grant"] = (
                    grant_of(
                        Role.SPECIALIST,
                        ends_on=_SPECIALIST_ENDS,
                        specialty=frozenset({RODENTS}),
                        escalation_days=3,
                        review_batch_days=14,
                    ),
                )
            case "Q7":
                fields["roles_to_remove"] = frozenset({Role.EXPERT})
            case "Q8":
                fields["specialty"] = frozenset({RODENTS})
            case "Q9" | "X1" | "X2" | "X3":
                fields["status"] = PersonStatus.INACTIVE
            case "X5":
                fields["roles_to_grant"] = (grant_of(Role.ANNOTATOR),)
            case _:
                fields["roles_to_grant"] = (grant_of(Role.ML_PRACTITIONER),)
        return PersonChanges.model_validate(fields)

    def _read_then_change_elsewhere(self) -> None:
        """Let the coordinator read the person, then let another act change her grants."""
        service = self._world.service
        service._note_read(self._coordinator, self._person)  # noqa: SLF001  # pylint: disable=protected-access  # Stands in for get_person.
        # A grant of another act arrives after she read, so her record changed meanwhile.
        grant = RoleGrantBody(
            person=self._person,
            role=Role.COORDINATOR,
            valid_from=self._world.clock.now(),
            valid_to=None,
        )
        hand_in(self._world, self._coordinator, ROLE_GRANT, grant)

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Read a precondition in the arranged state, before the call."""
        world = self._world
        changes = call.arguments["changes"]
        assert isinstance(changes, PersonChanges)
        person = call.arguments["person"]
        assert isinstance(person, UUID)
        with world.own.transaction() as connection:
            rows = MembershipRows(connection)
            held = rows.roles_in_force(PersonId(person), world.clock.now())
            coordinator_roles = rows.roles_in_force(self._coordinator, world.clock.now())
            known = rows.person(PersonId(person)) is not None
        match precondition.identifier:
            case "P1":
                return _exists(world, self._coordinator)
            case "P2":
                return known
            case "P3":
                return Role.COORDINATOR in coordinator_roles
            case "P4":
                named = set(changes.specialty or ()).union(
                    *(grant.specialty for grant in changes.roles_to_grant)
                )
                return named <= SPECIES_LIST
            case "P5":
                complete = all(
                    grant.ends_on is not None
                    and grant.escalation_days is not None
                    and grant.review_batch_days is not None
                    for grant in changes.roles_to_grant
                    if grant.role is Role.SPECIALIST
                )
                return changes.roles_to_remove <= held and complete
        message = f"update_person has no precondition {precondition.identifier}"
        raise ValueError(message)

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Read a postcondition in the state after the call, from the module's own rows."""
        del result  # The operation returns nothing, and the world holds what it did.
        changes = call.arguments["changes"]
        assert isinstance(changes, PersonChanges)
        return _READINGS[clause.identifier](self._world, self._person, changes)

    def snapshot(self) -> bytes:
        """Digest the module's file, the waiting records, the cloud store and the secure store."""
        return self._world.snapshot()


def _exists(world: FoundingWorld, person: PersonId) -> bool:
    row = world.own.connection.execute(
        'SELECT 1 FROM "person" WHERE "id" = ?', (str(person),)
    ).fetchone()
    return row is not None


def _grants(world: FoundingWorld, person: PersonId, role: Role) -> list[tuple[object, ...]]:
    rows = world.own.connection.execute(
        'SELECT "validity", "removed_at", "escalation_days", "review_batch_days", "person"'
        ' FROM "role_grant" WHERE "person" = ? AND "role" = ? ORDER BY "id"',
        (str(person), role.value),
    ).fetchall()
    return [tuple(row) for row in rows]


def _granted_roles(changes: PersonChanges) -> list[Role]:
    return [grant.role for grant in changes.roles_to_grant]


def _one_grant_each(world: FoundingWorld, person: PersonId, changes: PersonChanges) -> bool:
    return all(
        len(_grants(world, person, role)) == _granted_roles(changes).count(role)
        for role in set(_granted_roles(changes))
    )


def _valid_from_now(world: FoundingWorld, person: PersonId, changes: PersonChanges) -> bool:
    return all(
        json.loads(str(grant[0]))["start"] == _now(world)
        for role in set(_granted_roles(changes))
        for grant in _grants(world, person, role)
    )


def _now(world: FoundingWorld) -> str:
    return world.clock.current.isoformat(timespec="microseconds")


def _specialist_limits(world: FoundingWorld, person: PersonId, changes: PersonChanges) -> bool:
    return all(
        grant[2] == given.escalation_days and grant[3] == given.review_batch_days
        for given in changes.roles_to_grant
        for grant in _grants(world, person, given.role)
    )


def _grants_end_when_given(world: FoundingWorld, person: PersonId, changes: PersonChanges) -> bool:
    for given in changes.roles_to_grant:
        for grant in _grants(world, person, given.role):
            end = json.loads(str(grant[0]))["end"]
            if (end is None) != (given.ends_on is None):
                return False
    return True


def _removal_time(world: FoundingWorld, person: PersonId, changes: PersonChanges) -> bool:
    return all(
        grant[1] == _now(world)
        for role in changes.roles_to_remove
        for grant in _grants(world, person, role)
    )


def _column(world: FoundingWorld, person: PersonId, column: str) -> object:
    # The column names come from this file, never from outside.
    sql = f'SELECT "{column}" FROM "person" WHERE "id" = ?'  # noqa: S608  # nosec B608  # Fixed column names only.
    return world.own.connection.execute(sql, (str(person),)).fetchone()[0]


def _holds_exactly(world: FoundingWorld, person: PersonId, changes: PersonChanges) -> bool:
    groups = {str(group) for group in changes.specialty or ()}
    return set(json.loads(str(_column(world, person, "specialties")))) == groups


def _has_the_status_chosen(world: FoundingWorld, person: PersonId, changes: PersonChanges) -> bool:
    return changes.status is not None and _column(world, person, "status") == changes.status.value


def _is_active_again(world: FoundingWorld, person: PersonId, changes: PersonChanges) -> bool:
    del changes
    return _column(world, person, "status") == PersonStatus.ACTIVE.value


_READINGS = {
    "Q1": _one_grant_each,
    "Q2": _one_grant_each,
    "Q3": lambda world, person, changes: (
        _valid_from_now(world, person, changes) and _grants_end_when_given(world, person, changes)
    ),
    "Q4": lambda world, person, changes: all(
        grant[4] == str(person)
        for role in set(_granted_roles(changes))
        for grant in _grants(world, person, role)
    ),
    "Q5": _specialist_limits,
    "Q6": _specialist_limits,
    "Q7": _removal_time,
    "Q8": _holds_exactly,
    "Q9": _has_the_status_chosen,
    "Q10": _is_active_again,
}
