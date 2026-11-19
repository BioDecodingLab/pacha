"""The contract binding of create_person: it arranges a coordinator's computer and reads.

The binding opens a computer that founded an organisation, so its founder is the coordinator, and
reads the rows of the module's file, the waiting records and the fake cloud store after the call.
The binding never calls the operation: the contract test does (D-1047).
"""

import json
from collections.abc import Callable, Iterator
from contextlib import ExitStack, contextmanager
from pathlib import Path
from uuid import UUID

from pacha.shared_kernel.dtos import PersonData
from pacha.shared_kernel.enumerations import InterfaceLanguage, Role
from pacha.shared_kernel.identifiers import PersonId
from pacha.synchronisation.store import MembershipRows
from tests.contracts.operations.contract import Call, Clause, ContractWorld
from tests.support.founding import FoundingWorld
from tests.support.people import (
    IRIS,
    IRIS_ACCOUNT,
    SPECIES_LIST,
    deliver,
    founded_world,
    joining_world,
    organisation_of,
    sign_up_request,
)

type Reading = Callable[[FoundingWorld, PersonData, PersonId], bool]


@contextmanager
def open_world(folder: Path) -> Iterator[ContractWorld]:
    """Open the computer of a founder who may record people, in the folder of one arranged state.

    Args:
        folder: The folder of the state; it holds the module's file and the outbox's file.

    Yields:
        The world, which the contract test arranges, reads and snapshots.
    """
    with ExitStack() as computers:
        world, founder = computers.enter_context(founded_world(folder))
        yield _Recording(world, founder, folder, computers)


class _Recording:
    """The world of one coordinator who records a person, as the contract test reads it."""

    def __init__(
        self, world: FoundingWorld, founder: PersonId, folder: Path, computers: ExitStack
    ) -> None:
        self._world = world
        self._coordinator = founder
        self._folder = folder
        self._computers = computers

    def arrange(self, clause: Clause) -> Call:
        """Give the call of a coordinator who records a person nobody recorded under her contact.

        For the exception, a person with that contact exists first and signed up on a computer of
        her own, so her records reached this computer and her contact lives only in her shared
        file (D-770). The call meets the contact twice.
        """
        if clause.identifier == "X1":
            self._sign_up_elsewhere()
        arguments = {"coordinator": self._coordinator, "person": IRIS}
        return Call(self._world.service, arguments)

    def _sign_up_elsewhere(self) -> None:
        """Sign Iris up on a second computer and hand her records to the coordinator's computer."""
        folder = self._folder / "guest"
        folder.mkdir()
        guest = self._computers.enter_context(joining_world(folder, self._world))
        guest.service.sign_up(IRIS_ACCOUNT, sign_up_request(organisation_of(guest)))
        deliver(guest, self._world)

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Read a precondition in the arranged state, before the call."""
        person = call.arguments["person"]
        assert isinstance(person, PersonData)
        world = self._world
        match precondition.identifier:
            case "P1":
                return _row_of(world, self._coordinator) is not None
            case "P2":
                with world.own.transaction() as connection:
                    roles = MembershipRows(connection).roles_in_force(
                        self._coordinator, world.clock.now()
                    )
                return Role.COORDINATOR in roles
            case "P3":
                return person.specialty <= SPECIES_LIST
            case "P4":
                return bool(person.full_name) and bool(person.contact)
            case "P5":
                return Role.SPECIALIST not in person.roles
        message = f"create_person has no precondition {precondition.identifier}"
        raise ValueError(message)

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Read a postcondition in the state after the call, from the module's own rows."""
        del result  # The operation returns nothing, and the world holds what it did.
        person = call.arguments["person"]
        assert isinstance(person, PersonData)
        new = _new_person(self._world, person)
        return new is not None and _POSTCONDITIONS[clause.identifier](self._world, person, new)

    def snapshot(self) -> bytes:
        """Digest the module's file, the waiting records, the cloud store and the secure store."""
        return self._world.snapshot()


def _row_of(world: FoundingWorld, person: PersonId) -> tuple[object, ...] | None:
    row: tuple[object, ...] | None = world.own.connection.execute(
        'SELECT "id" FROM "person" WHERE "id" = ?', (str(person),)
    ).fetchone()
    return row


def _new_person(world: FoundingWorld, data: PersonData) -> PersonId | None:
    """Find the person with the contact that the call gave, who is not the founder."""
    row = world.own.connection.execute(
        'SELECT "id" FROM "person" WHERE "contact" = ?', (data.contact,)
    ).fetchone()
    return None if row is None else PersonId(UUID(row[0]))


def _column(world: FoundingWorld, new: PersonId, column: str) -> object:
    # The column names come from this file, never from outside.
    sql = f'SELECT "{column}" FROM "person" WHERE "id" = ?'  # noqa: S608  # nosec B608  # Fixed column names only.
    return world.own.connection.execute(sql, (str(new),)).fetchone()[0]


def _grants(world: FoundingWorld, new: PersonId) -> list[tuple[str, str, str]]:
    rows = world.own.connection.execute(
        'SELECT "role", "validity", "person" FROM "role_grant" WHERE "person" = ? ORDER BY "role"',
        (str(new),),
    ).fetchall()
    return [(row[0], row[1], row[2]) for row in rows]


def _one_grant_for_each_role(world: FoundingWorld, data: PersonData, new: PersonId) -> bool:
    roles = sorted(role.value for role in data.roles)
    return [grant[0] for grant in _grants(world, new)] == roles


def _valid_from_now_with_no_end(world: FoundingWorld, data: PersonData, new: PersonId) -> bool:
    start = world.clock.current.isoformat(timespec="microseconds")
    del data
    grants = _grants(world, new)
    return bool(grants) and all(
        json.loads(grant[1]) == {"end": None, "start": start} for grant in grants
    )


def _speaks_the_computers_language(world: FoundingWorld, data: PersonData, new: PersonId) -> bool:
    del data
    return _column(world, new, "language") == InterfaceLanguage.ENGLISH.value


def _belongs_to_the_organisation(world: FoundingWorld, data: PersonData, new: PersonId) -> bool:
    del data
    row = world.own.connection.execute('SELECT "id" FROM "organisation"').fetchone()
    return row is not None and _column(world, new, "organisation") == row[0]


def _holds_her_specialty(world: FoundingWorld, data: PersonData, new: PersonId) -> bool:
    return set(json.loads(str(_column(world, new, "specialties")))) == {
        str(group) for group in data.specialty
    }


_POSTCONDITIONS: dict[str, Reading] = {
    "Q1": lambda world, _data, new: _row_of(world, new) is not None,
    "Q2": lambda world, data, new: _column(world, new, "full_name") == data.full_name,
    "Q3": lambda world, data, new: _column(world, new, "contact") == data.contact,
    "Q4": _speaks_the_computers_language,
    "Q5": _belongs_to_the_organisation,
    "Q6": _holds_her_specialty,
    "Q7": _one_grant_for_each_role,
    "Q8": _one_grant_for_each_role,
    "Q9": _valid_from_now_with_no_end,
    "Q10": lambda world, _data, new: all(grant[2] == str(new) for grant in _grants(world, new)),
}
