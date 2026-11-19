"""The contract binding of change_display_name: the founder writes another display name.

The founder signed «Ana Q.» at the founding. Nuno, whom she recorded, wrote «Nuno P.», and the
clause of a name in use has her ask for his. The binding never calls the operation: the contract
test does (D-1047).
"""

# pylint: disable=duplicate-code  # The bindings of her two own changes read the same row and record.

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Final
from uuid import UUID

from pacha.shared_kernel.identifiers import PersonId
from pacha.synchronisation.records import PERSON
from tests.contracts.operations.contract import Call, Clause, ContractWorld
from tests.support.founding import FoundingWorld
from tests.support.people import (
    NUNO,
    add_person,
    founded_world,
    name_person,
    person_row,
    waiting_of,
)

_NEW_NAME: Final = "Ana Quispe R."
_TAKEN: Final = "Nuno P."


@contextmanager
def open_world(folder: Path) -> Iterator[ContractWorld]:
    """Open the founder's computer with a second member who holds a display name.

    Args:
        folder: The folder of the state; it holds the module's file and the outbox's file.

    Yields:
        The world, which the contract test arranges, reads and snapshots.
    """
    with founded_world(folder) as (world, founder):
        yield _Renaming(world, founder)


class _Renaming:
    """The world of a person who gives another display name, as the contract test reads it."""

    def __init__(self, world: FoundingWorld, person: PersonId) -> None:
        self._world = world
        self._person = person
        nuno = add_person(world, person, NUNO)
        name_person(world, person, nuno, _TAKEN)

    def arrange(self, clause: Clause) -> Call:
        """Give the call that realises the clause; the clause of a name in use asks for his."""
        name = _TAKEN if clause.identifier == "X1" else _NEW_NAME
        arguments = {"person": self._person, "display_name": name}
        return Call(self._world.service, arguments)

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Read a precondition in the arranged state, before the call."""
        person = call.arguments["person"]
        name = call.arguments["display_name"]
        assert isinstance(person, UUID)
        assert isinstance(name, str)
        match precondition.identifier:
            case "P1":
                return person_row(self._world, PersonId(person)) is not None
            case "P2":
                return name != ""
        message = f"change_display_name has no precondition {precondition.identifier}"
        raise ValueError(message)

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Read the postcondition from her row and from the record that waits to be sent."""
        del result, call  # The operation returns nothing, and the world holds what it did.
        if clause.identifier != "Q1":
            message = f"change_display_name has no postcondition {clause.identifier}"
            raise ValueError(message)
        row = person_row(self._world, self._person)
        last = waiting_of(self._world, PERSON)[-1]
        return (
            row is not None
            and row["display_name"] == _NEW_NAME
            and last.author == self._person
            and last.body["display_name"] == _NEW_NAME
            and last.body["language"] is None
            and last.body["status"] is None
        )

    def snapshot(self) -> bytes:
        """Digest the module's file, the waiting records, the cloud store and the secure store."""
        return self._world.snapshot()
