"""The contract binding of change_language: the founder changes the language of her own record.

The founder's computer reports the locale «en_US», so her record starts in English (D-775), and
she chooses Spanish. The binding never calls the operation: the contract test does (D-1047).
"""

# pylint: disable=duplicate-code  # The bindings of her two own changes read the same row and record.

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Final
from uuid import UUID

from pacha.shared_kernel.enumerations import InterfaceLanguage
from pacha.shared_kernel.identifiers import PersonId
from pacha.synchronisation.records import PERSON
from tests.contracts.operations.contract import Call, Clause, ContractWorld
from tests.support.founding import FoundingWorld
from tests.support.people import founded_world, person_row, waiting_of

_CHOSEN: Final = InterfaceLanguage.SPANISH


@contextmanager
def open_world(folder: Path) -> Iterator[ContractWorld]:
    """Open the founder's computer, for one arranged state.

    Args:
        folder: The folder of the state; it holds the module's file and the outbox's file.

    Yields:
        The world, which the contract test arranges, reads and snapshots.
    """
    with founded_world(folder) as (world, founder):
        yield _ChangingLanguage(world, founder)


class _ChangingLanguage:
    """The world of a person who chooses her language, as the contract test reads it."""

    def __init__(self, world: FoundingWorld, person: PersonId) -> None:
        self._world = world
        self._person = person

    def arrange(self, clause: Clause) -> Call:
        """Give the call; every clause takes the same state."""
        del clause  # The contract has no exception, so no clause needs a state of its own.
        arguments = {"person": self._person, "language": _CHOSEN}
        return Call(self._world.service, arguments)

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Read a precondition in the arranged state, before the call."""
        person = call.arguments["person"]
        assert isinstance(person, UUID)
        if precondition.identifier == "P1":
            return person_row(self._world, PersonId(person)) is not None
        message = f"change_language has no precondition {precondition.identifier}"
        raise ValueError(message)

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Read the postcondition from her row and from the record that waits to be sent."""
        del result, call  # The operation returns nothing, and the world holds what it did.
        if clause.identifier != "Q1":
            message = f"change_language has no postcondition {clause.identifier}"
            raise ValueError(message)
        row = person_row(self._world, self._person)
        last = waiting_of(self._world, PERSON)[-1]
        return (
            row is not None
            and row["language"] == _CHOSEN.value
            and last.author == self._person
            and last.body == _body(self._world, self._person)
        )

    def snapshot(self) -> bytes:
        """Digest the module's file, the waiting records, the cloud store and the secure store."""
        return self._world.snapshot()


def _body(world: FoundingWorld, person: PersonId) -> dict[str, object]:
    """Give the body that carries only her language, so no other field of hers changes."""
    organisation = world.own.connection.execute('SELECT "id" FROM "organisation"').fetchone()[0]
    return {
        "person": str(person),
        "organisation": organisation,
        "display_name": None,
        "language": _CHOSEN.value,
        "specialties": None,
        "status": None,
        "anonymised": None,
    }
