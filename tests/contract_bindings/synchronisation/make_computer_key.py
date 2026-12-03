"""The contract binding of make_computer_key: the founder's restored computer makes a new key.

The store holds file 0001 of her key, which the restored computer does not remember sending
(UC-10 E12.1), and she confirmed the new key. The binding never calls the operation: the contract
test does (D-1047).
"""

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from uuid import UUID

from pacha.shared_kernel.identifiers import ComputerKeyId, PersonId
from pacha.shared_kernel.record_files import Ed25519Signer, write_record_file
from pacha.shared_kernel.records import encode_record, make_record
from pacha.synchronisation.exchange_store import ExchangeStore
from pacha.synchronisation.records import COMPUTER_KEY_REGISTRATION
from pacha.synchronisation.store import MembershipRows
from tests.contracts.operations.contract import Call, Clause, ContractWorld
from tests.support.founding import FoundingWorld
from tests.support.people import founded_world, key_of, person_row, waiting_of
from tests.support.record_check import first_line_for


@contextmanager
def open_world(folder: Path) -> Iterator[ContractWorld]:
    """Open the founder's restored computer, with a file of her key that it does not remember.

    Args:
        folder: The folder of the state.

    Yields:
        The world, which the contract test arranges, reads and snapshots.
    """
    with founded_world(folder) as (world, founder):
        old = key_of(world, founder)
        signer = Ed25519Signer(old.private)
        answer = make_record(
            world.clock,
            record_type="Answer",
            version=1,
            author=founder,
            key=old.computer_key,
            body={"species": "puma"},
        )
        lines = [encode_record(answer)]
        sent = write_record_file(first_line_for(signer, 1, None), lines, signer)
        path = f"shared-folder/records/{old.computer_key[:16]}-0001.jsonl"
        world.cloud.files[path] = sent.content
        yield _MakingKey(world, founder, old.computer_key, path)


class _MakingKey:
    """The world of a restored computer that makes a new key, as the contract test reads it."""

    def __init__(
        self, world: FoundingWorld, founder: PersonId, old: ComputerKeyId, path: str
    ) -> None:
        self._world = world
        self._founder = founder
        self._old = old
        self._path = path

    def arrange(self, clause: Clause) -> Call:
        """Give the call; the contract has no exception, so every clause takes this state."""
        del clause  # No clause needs a state of its own.
        return Call(self._world.service, {"member": self._founder})

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Read a precondition in the arranged state, before the call."""
        member = call.arguments["member"]
        assert isinstance(member, UUID)
        if precondition.identifier == "P1":
            return person_row(self._world, PersonId(member)) is not None
        if precondition.identifier == "P2":
            # The store holds a file of this computer's key that its exchange rows never saw.
            unknown = ExchangeStore(self._world.own).file_at(self._path) is None
            stored = self._path in self._world.cloud.files
            return unknown and stored and self._old[:16] in self._path
        message = f"make_computer_key has no precondition {precondition.identifier}"
        raise ValueError(message)

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Read the postcondition from her keys, the secure store and the waiting record."""
        del result, call  # The operation returns nothing, and the world holds what it did.
        if clause.identifier != "Q1":
            message = f"make_computer_key has no postcondition {clause.identifier}"
            raise ValueError(message)
        with self._world.own.transaction() as connection:
            keys = MembershipRows(connection).keys_of(self._founder)
        held = set(self._world.secrets.private_keys)
        (new,) = [key for key in keys if key != self._old]
        (record,) = waiting_of(self._world, COMPUTER_KEY_REGISTRATION)[-1:]
        return (
            held == {new}
            and record.key == new
            and record.author == self._founder
            and record.body["computer_key"] == new
            and record.body["act"] == "make_computer_key"
        )

    def snapshot(self) -> bytes:
        """Digest the module's file, the waiting records, the cloud store and the secure store."""
        return self._world.snapshot()
