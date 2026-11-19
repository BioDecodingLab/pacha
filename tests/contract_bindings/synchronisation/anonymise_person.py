"""The contract binding of anonymise_person: it arranges an inactive person and reads.

The binding opens the computer of a founder, who is the coordinator, and a second person, Nuno,
whom she recorded, who wrote the display name «Nuno P.» and whom she later set inactive. Each
clause gets the state it needs. The binding never calls the operation: the contract test does
(D-1047).
"""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Final
from uuid import UUID

from pacha.shared_kernel.enumerations import PersonStatus
from pacha.shared_kernel.identifiers import PersonId
from pacha.synchronisation.records import (
    PERSON,
    PersonBody,
)
from tests.contracts.operations.contract import Call, Clause, ContractWorld
from tests.support.founding import FoundingWorld
from tests.support.people import (
    NUNO,
    RODENTS,
    add_person,
    blanked_by,
    files_erased_by,
    founded_world,
    hand_in,
    holds_coordinator_role,
    name_person,
    organisation_of,
    person_row,
    set_inactive,
    waiting_of,
)

type Reading = Callable[[FoundingWorld, PersonId, PersonId], bool]

_DISPLAY_NAME: Final = "Nuno P."


@contextmanager
def open_world(folder: Path) -> Iterator[ContractWorld]:
    """Open the computer of a coordinator and the inactive person she recorded.

    Args:
        folder: The folder of the state; it holds the module's file and the outbox's file.

    Yields:
        The world, which the contract test arranges, reads and snapshots.
    """
    with founded_world(folder) as (world, founder):
        yield _Anonymising(world, founder)


class _Anonymising:
    """The world of one coordinator who anonymises a person, as the contract test reads it."""

    def __init__(self, world: FoundingWorld, coordinator: PersonId) -> None:
        self._world = world
        self._coordinator = coordinator
        self._person = add_person(world, coordinator, NUNO)
        name_person(world, coordinator, self._person, _DISPLAY_NAME)
        set_inactive(world, coordinator, self._person)

    def arrange(self, clause: Clause) -> Call:
        """Give the call that realises the clause, after the state that the clause needs."""
        if clause.identifier == "X1":
            self._read_then_change_elsewhere()
        arguments = {"coordinator": self._coordinator, "person": self._person}
        return Call(self._world.service, arguments)

    def _read_then_change_elsewhere(self) -> None:
        """Let the coordinator read the person, then let another act change his specialty."""
        service = self._world.service
        service._note_read(self._coordinator, self._person)  # noqa: SLF001  # pylint: disable=protected-access  # Stands in for get_person.
        # A change of his specialty, which stands in for another coordinator's, arrives after she
        # read (UC-36 E8).
        body = PersonBody(
            person=self._person,
            organisation=organisation_of(self._world),
            specialties=frozenset({RODENTS}),
        )
        hand_in(self._world, self._coordinator, PERSON, body)

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Read a precondition in the arranged state, before the call."""
        world = self._world
        person = call.arguments["person"]
        assert isinstance(person, UUID)
        row = person_row(world, PersonId(person))
        match precondition.identifier:
            case "P1":
                return person_row(world, self._coordinator) is not None
            case "P2":
                return row is not None
            case "P3":
                return holds_coordinator_role(world, self._coordinator)
            case "P4":
                return row is not None and row["status"] == PersonStatus.INACTIVE.value
            case "P5":
                # The call itself is the confirmation of the warning (UC-36 main-update.1a).
                return True
        message = f"anonymise_person has no precondition {precondition.identifier}"
        raise ValueError(message)

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Read a postcondition in the state after the call, from the rows and the outbox."""
        del result, call  # The operation returns nothing, and the world holds what it did.
        return _READINGS[clause.identifier](self._world, self._coordinator, self._person)

    def snapshot(self) -> bytes:
        """Digest the module's file, the waiting records, the cloud store and the secure store."""
        return self._world.snapshot()


def _column_is_empty(column: str) -> Reading:
    def reading(world: FoundingWorld, coordinator: PersonId, person: PersonId) -> bool:
        del coordinator  # Only her row tells.
        row = person_row(world, person)
        return row is not None and row[column] is None

    return reading


def _marked(world: FoundingWorld, coordinator: PersonId, person: PersonId) -> bool:
    row = person_row(world, person)
    marking = [
        record
        for record in waiting_of(world, PERSON)
        if record.body.get("anonymised") is True and record.body["person"] == str(person)
    ]
    return (
        row is not None
        and row["anonymised"] == 1
        and len(marking) == 1
        and marking[0].author == coordinator
    )


_READINGS: dict[str, Reading] = {
    "Q1": _marked,
    "Q2": _column_is_empty("full_name"),
    "Q3": _column_is_empty("contact"),
    "Q4": _column_is_empty("display_name"),
    "Q5": blanked_by,
    "Q6": files_erased_by,
}
