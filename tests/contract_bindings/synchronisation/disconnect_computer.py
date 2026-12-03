"""The contract binding of disconnect_computer: the founder disconnects her earlier computer.

The founder's computer made a new key after a restore (UC-10 E12), so her records name two of her
computers: the earlier one, whose key this computer no longer holds, and this one. The binding
never calls the operation: the contract test does (D-1047).
"""

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from uuid import UUID

from pacha.shared_kernel.identifiers import ComputerId, ComputerKeyId, PersonId
from tests.contracts.operations.contract import Call, Clause, ContractWorld
from tests.support.computers import has_key_of_computer, key_rows, revocation_of
from tests.support.founding import FoundingWorld
from tests.support.people import founded_world, person_row


@contextmanager
def open_world(folder: Path) -> Iterator[ContractWorld]:
    """Open the founder's computer after it made her a new key beside her first one.

    Args:
        folder: The folder of the state.

    Yields:
        The world, which the contract test arranges, reads and snapshots.
    """
    with founded_world(folder) as (world, founder):
        (first,) = key_rows(world, founder)
        world.service.make_computer_key(founder)
        yield _Disconnecting(world, founder, first.computer)


class _Disconnecting:
    """The world of a person who disconnects one of her computers, as the contract test reads it."""

    def __init__(self, world: FoundingWorld, founder: PersonId, earlier: ComputerId) -> None:
        self._world = world
        self._founder = founder
        self._earlier = earlier

    def arrange(self, clause: Clause) -> Call:
        """Give the call; the contract has no exception, so every clause takes this state."""
        del clause  # No clause needs a state of its own.
        # The secure store forgot the first key's private part when it made the new key (D-601).
        (this_computer,) = [
            row.computer_key
            for row in key_rows(self._world, self._founder)
            if row.computer_key in self._world.secrets.private_keys
        ]
        arguments = {
            "person": self._founder,
            "computer": self._earlier,
            "this_computer": this_computer,
        }
        return Call(self._world.service, arguments)

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Read a precondition in the arranged state, before the call."""
        person, computer, this_computer = _arguments(call)
        rows = key_rows(self._world, person)
        match precondition.identifier:
            case "P1":
                return person_row(self._world, person) is not None
            case "P2":
                return has_key_of_computer(self._world, person, computer)
            case "P3":
                registered = {row.computer_key for row in rows if not row.revoked}
                held = self._world.secrets.private_keys
                return this_computer in registered and this_computer in held
            case "P4":
                (row,) = [row for row in rows if row.computer == computer]
                return row.computer_key != this_computer
        message = f"disconnect_computer has no precondition {precondition.identifier}"
        raise ValueError(message)

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Read the postcondition from the key's row and the revocation that waits to be sent."""
        del result  # The operation returns nothing, and the world holds what it did.
        if clause.identifier != "Q1":
            message = f"disconnect_computer has no postcondition {clause.identifier}"
            raise ValueError(message)
        person, computer, this_computer = _arguments(call)
        record = revocation_of(self._world, person, computer)
        return record is not None and record.author == person and record.key == this_computer

    def snapshot(self) -> bytes:
        """Digest the module's file, the waiting records, the cloud store and the secure store."""
        return self._world.snapshot()


def _arguments(call: Call) -> tuple[PersonId, ComputerId, ComputerKeyId]:
    person = call.arguments["person"]
    computer = call.arguments["computer"]
    this_computer = call.arguments["this_computer"]
    assert isinstance(person, UUID)
    assert isinstance(computer, UUID)
    assert isinstance(this_computer, str)
    return PersonId(person), ComputerId(computer), ComputerKeyId(this_computer)
