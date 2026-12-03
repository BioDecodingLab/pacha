"""The contract binding of enter_recovery_code: the sole coordinator's spare key vouches for her.

Her only computer is gone, and her new computer's key waits for a countersignature that no
coordinator's computer can give (UC-10 E30). The binding never calls the operation: the contract
test does (D-1047).
"""

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from uuid import UUID

from pacha.shared_kernel.identifiers import ComputerKeyId, PersonId
from pacha.synchronisation.domain import SpareKey, spare_signature_holds
from pacha.synchronisation.key_trust import vouched_key
from pacha.synchronisation.records import COUNTERSIGNATURE
from pacha.synchronisation.store import MembershipRows
from tests.contracts.operations.contract import Call, Clause, ContractWorld
from tests.support.countersigning import NewKeyWaits, new_key_waits
from tests.support.people import person_row, waiting_of


@contextmanager
def open_world(folder: Path) -> Iterator[ContractWorld]:
    """Open the coordinator's new computer, whose new key waits.

    Args:
        folder: The folder of the state.

    Yields:
        The world, which the contract test arranges, reads and snapshots.
    """
    with new_key_waits(folder) as state:
        yield _EnteringCode(state)


class _EnteringCode:
    """The world of a coordinator who types her recovery code, as the contract test reads it."""

    def __init__(self, state: NewKeyWaits) -> None:
        self._state = state

    def arrange(self, clause: Clause) -> Call:
        """Give the call: her own code, or for X1 the code of a spare key that is not hers."""
        state = self._state
        code = state.spare.recovery_code
        if clause.identifier == "X1":
            code = SpareKey.create(state.coordinator).recovery_code
        arguments = {"coordinator": state.coordinator, "recovery_code": code}
        return Call(state.world.service, arguments)

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Read a precondition in the arranged state, before the call."""
        coordinator = call.arguments["coordinator"]
        assert isinstance(coordinator, UUID)
        state = self._state
        if precondition.identifier == "P1":
            return person_row(state.world, PersonId(coordinator)) is not None
        if precondition.identifier == "P2":
            with state.world.own.transaction() as connection:
                keys = MembershipRows(connection).keys_of(PersonId(coordinator))
            return any(
                key == state.new_key and vouched_key(state.world.own, key) is None for key in keys
            )
        message = f"enter_recovery_code has no precondition {precondition.identifier}"
        raise ValueError(message)

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Read the postcondition from the countersignature that waits to be sent."""
        del result, call  # The operation returns nothing, and the world holds what it did.
        if clause.identifier != "Q1":
            message = f"enter_recovery_code has no postcondition {clause.identifier}"
            raise ValueError(message)
        state = self._state
        (record,) = waiting_of(state.world, COUNTERSIGNATURE)
        signature = record.body["spare_signature"]
        return (
            record.author == state.coordinator
            and record.key == state.new_key
            and record.body["computer_key"] == state.new_key
            and record.body["signed_by"] == state.spare.fingerprint
            and isinstance(signature, str)
            and spare_signature_holds(
                state.spare.public_key, ComputerKeyId(state.new_key), bytes.fromhex(signature)
            )
        )

    def snapshot(self) -> bytes:
        """Digest the module's file, the waiting records, the cloud store and the secure store."""
        return self._state.world.snapshot()
