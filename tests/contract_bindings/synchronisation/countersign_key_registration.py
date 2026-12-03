"""The contract binding of countersign_key_registration: the founder vouches for a new key.

The registration of her second computer's key waits on her computer, the organisation's one
coordinator's computer (UC-10 V6.1). The binding never calls the operation: the contract test does
(D-1047).
"""

# pylint: disable=duplicate-code  # The bindings of the two answers to a registration read alike.

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from pacha.synchronisation.records import COUNTERSIGNATURE
from tests.contracts.operations.contract import Call, Clause, ContractWorld
from tests.support.countersigning import RegistrationWaits, registration_waits
from tests.support.people import waiting_of


@contextmanager
def open_world(folder: Path) -> Iterator[ContractWorld]:
    """Open the founder's computer with a registration waiting.

    Args:
        folder: The folder of the state.

    Yields:
        The world, which the contract test arranges, reads and snapshots.
    """
    with registration_waits(folder) as state:
        yield _Countersigning(state)


class _Countersigning:
    """The world of a coordinator's computer that countersigns, as the contract test reads it."""

    def __init__(self, state: RegistrationWaits) -> None:
        self._state = state

    def arrange(self, clause: Clause) -> Call:
        """Give the call; the contract has no exception, so every clause takes this state."""
        del clause  # No clause needs a state of its own.
        state = self._state
        arguments = {
            "coordinator_computer": state.signer,
            "computer_key": state.registered.computer_key,
        }
        return Call(state.world.service, arguments)

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Read a precondition in the arranged state, before the call."""
        state = self._state
        if precondition.identifier == "P1":
            signer = call.arguments["coordinator_computer"]
            return state.signer_is_a_trusted_coordinators_key(signer)
        if precondition.identifier == "P2":
            return state.registration_waits(call.arguments["computer_key"])
        if precondition.identifier == "P3":
            # The founder's own new computer wrote the registration, so its author is the person
            # whom it names (D-954); the store's account check belongs to the caller.
            return state.registered.person == state.founder
        message = f"countersign_key_registration has no precondition {precondition.identifier}"
        raise ValueError(message)

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Read the postcondition from the record that waits to be sent."""
        del result, call  # The operation returns nothing, and the world holds what it did.
        if clause.identifier != "Q1":
            message = f"countersign_key_registration has no postcondition {clause.identifier}"
            raise ValueError(message)
        state = self._state
        (record,) = waiting_of(state.world, COUNTERSIGNATURE)
        return (
            record.author == state.founder
            and record.key == state.signer
            and record.body["computer_key"] == state.registered.computer_key
            and record.body["public_key"] == state.registered.public_key.hex()
            and record.body["signed_by"] == state.signer
            and record.body["spare_signature"] is None
        )

    def snapshot(self) -> bytes:
        """Digest the module's file, the waiting records, the cloud store and the secure store."""
        return self._state.world.snapshot()
