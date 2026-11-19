"""The contract binding of delete_person: it arranges the people of one organisation and reads.

The binding opens the computer of a founder, who is the coordinator, and a second person, Nuno,
whom she recorded and who signed nothing yet. Each clause gets the state it needs. The binding
never calls the operation: the contract test does (D-1047).
"""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from uuid import UUID

from pacha.shared_kernel.identifiers import PersonId
from pacha.synchronisation.records import PERSON_REMOVAL
from pacha.synchronisation.store import MembershipRows
from tests.contracts.operations.contract import Call, Clause, ContractWorld
from tests.support.founding import FoundingWorld
from tests.support.people import (
    NUNO,
    SELMA,
    add_person,
    arrive_record,
    blanked_by,
    files_erased_by,
    founded_world,
    holds_coordinator_role,
    person_row,
    record_by,
    waiting_of,
)

type Reading = Callable[[FoundingWorld, PersonId, PersonId], bool]


@contextmanager
def open_world(folder: Path) -> Iterator[ContractWorld]:
    """Open the computer of a coordinator and the person she recorded, for one arranged state.

    Args:
        folder: The folder of the state; it holds the module's file and the outbox's file.

    Yields:
        The world, which the contract test arranges, reads and snapshots.
    """
    with founded_world(folder) as (world, founder):
        yield _Deleting(world, founder)


class _Deleting:
    """The world of one coordinator who deletes a person, as the contract test reads it."""

    def __init__(self, world: FoundingWorld, coordinator: PersonId) -> None:
        self._world = world
        self._coordinator = coordinator
        self._person = add_person(world, coordinator, NUNO)

    def arrange(self, clause: Clause) -> Call:
        """Give the call that realises the clause, after the state that the clause needs."""
        coordinator, person = self._coordinator, self._person
        if clause.identifier == "X1":
            # An answer of his arrived from his laptop, so it points at him (UC-36 E2).
            answer = record_by(self._world, person, "Answer", {"value": "Puma concolor"})
            arrive_record(self._world, answer)
        if clause.identifier == "X2":
            # Selma is a second active coordinator, who must delete the first (UC-36 E6).
            add_person(self._world, coordinator, SELMA)
        if clause.identifier in {"X2", "X3"}:
            person = coordinator
        arguments = {"coordinator": coordinator, "person": person}
        return Call(self._world.service, arguments)

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Read a precondition in the arranged state, before the call."""
        world = self._world
        person = call.arguments["person"]
        assert isinstance(person, UUID)
        match precondition.identifier:
            case "P1":
                return person_row(world, self._coordinator) is not None
            case "P2":
                return person_row(world, PersonId(person)) is not None
            case "P3":
                return holds_coordinator_role(world, self._coordinator)
        message = f"delete_person has no precondition {precondition.identifier}"
        raise ValueError(message)

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Read a postcondition in the state after the call, from the rows and the outbox."""
        del result, call  # The operation returns nothing, and the world holds what it did.
        return _READINGS[clause.identifier](self._world, self._coordinator, self._person)

    def snapshot(self) -> bytes:
        """Digest the module's file, the waiting records, the cloud store and the secure store."""
        return self._world.snapshot()


def _is_removed(world: FoundingWorld, coordinator: PersonId, person: PersonId) -> bool:
    (removal,) = waiting_of(world, PERSON_REMOVAL)
    with world.own.transaction() as connection:
        removed = MembershipRows(connection).is_removed(person)
    return (
        person_row(world, person) is None
        and removed
        and removal.author == coordinator
        and removal.body["person"] == str(person)
    )


_READINGS: dict[str, Reading] = {"Q1": _is_removed, "Q2": files_erased_by, "Q3": blanked_by}
