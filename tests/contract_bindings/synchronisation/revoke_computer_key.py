"""The contract binding of revoke_computer_key: the founder revokes the key of Lena's laptop.

Lena signed up on her laptop, and the founder's computer holds her records. The binding never
calls the operation: the contract test does (D-1047).
"""

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from uuid import UUID

from pacha.shared_kernel.identifiers import ComputerId, PersonId
from tests.contracts.operations.contract import Call, Clause, ContractWorld
from tests.support.computers import (
    computer_of,
    has_key_of_computer,
    revocation_of,
    sign_up_lena,
)
from tests.support.founding import FoundingWorld
from tests.support.people import (
    founded_world,
    holds_coordinator_role,
    joining_world,
    key_of,
    person_row,
)


@contextmanager
def open_world(folder: Path) -> Iterator[ContractWorld]:
    """Open the founder's computer and Lena's laptop, with Lena's records on both.

    Args:
        folder: The folder of the state; each computer's folder lies inside it.

    Yields:
        The world, which the contract test arranges, reads and snapshots.
    """
    for name in ("founder", "laptop"):
        (folder / name).mkdir(parents=True, exist_ok=True)
    with (
        founded_world(folder / "founder") as (world, founder),
        joining_world(folder / "laptop", world) as laptop,
    ):
        lena = sign_up_lena(world, laptop)
        yield _Revoking(world, founder, lena, computer_of(laptop, lena))


class _Revoking:
    """The world of a coordinator who revokes a member's key, as the contract test reads it."""

    def __init__(
        self, world: FoundingWorld, founder: PersonId, lena: PersonId, laptop: ComputerId
    ) -> None:
        self._world = world
        self._founder = founder
        self._lena = lena
        self._laptop = laptop

    def arrange(self, clause: Clause) -> Call:
        """Give the call; the contract has no exception, so every clause takes this state."""
        del clause  # No clause needs a state of its own.
        arguments = {"coordinator": self._founder, "person": self._lena, "computer": self._laptop}
        return Call(self._world.service, arguments)

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Read a precondition in the arranged state, before the call."""
        coordinator, person, computer = _arguments(call)
        match precondition.identifier:
            case "P1":
                return person_row(self._world, coordinator) is not None
            case "P2":
                return person_row(self._world, person) is not None
            case "P3":
                return has_key_of_computer(self._world, person, computer)
            case "P4":
                return holds_coordinator_role(self._world, coordinator)
        message = f"revoke_computer_key has no precondition {precondition.identifier}"
        raise ValueError(message)

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Read the postcondition from the key's row and the revocation that waits to be sent."""
        del result  # The operation returns nothing, and the world holds what it did.
        if clause.identifier != "Q1":
            message = f"revoke_computer_key has no postcondition {clause.identifier}"
            raise ValueError(message)
        coordinator, person, computer = _arguments(call)
        record = revocation_of(self._world, person, computer)
        return (
            record is not None
            and record.author == coordinator
            and record.key == key_of(self._world, coordinator).computer_key
            and record.time == self._world.clock.now()
        )

    def snapshot(self) -> bytes:
        """Digest the founder's file, the waiting records, the cloud store and the secure store."""
        return self._world.snapshot()


def _arguments(call: Call) -> tuple[PersonId, PersonId, ComputerId]:
    coordinator = call.arguments["coordinator"]
    person = call.arguments["person"]
    computer = call.arguments["computer"]
    assert isinstance(coordinator, UUID)
    assert isinstance(person, UUID)
    assert isinstance(computer, UUID)
    return PersonId(coordinator), PersonId(person), ComputerId(computer)
