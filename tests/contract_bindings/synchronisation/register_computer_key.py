"""The contract binding of register_computer_key: Lena adds a second laptop.

Lena signed up on her first laptop, and her records reached the founder's computer and her second
laptop over one fake cloud store. The success clauses register the second laptop's key; the clause
for a login in use registers on the founder's computer, whose secure store holds the founder's
key. The binding never calls the operation: the contract test does (D-1047).
"""

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from pacha.shared_kernel.identifiers import PersonId
from pacha.synchronisation.records import COMPUTER_KEY_REGISTRATION
from tests.contracts.operations.contract import Call, Clause, ContractWorld
from tests.support.computers import key_rows, sign_up_lena
from tests.support.founding import FoundingWorld
from tests.support.people import (
    LENA_ACCOUNT,
    deliver,
    founded_world,
    joining_world,
    organisation_of,
    person_row,
    waiting_of,
)


@contextmanager
def open_world(folder: Path) -> Iterator[ContractWorld]:
    """Open the founder's computer and Lena's two laptops.

    Args:
        folder: The folder of the state; each computer's folder lies inside it.

    Yields:
        The world, which the contract test arranges, reads and snapshots.
    """
    for name in ("founder", "first", "second"):
        (folder / name).mkdir(parents=True, exist_ok=True)
    with (
        founded_world(folder / "founder") as (world, _founder),
        joining_world(folder / "first", world) as first,
    ):
        lena = sign_up_lena(world, first)
        with joining_world(folder / "second", world) as second:
            deliver(first, second)
            yield _Registering(world, second, lena)


class _Registering:
    """The world of a person who registers a new computer's key, as the contract test reads it."""

    def __init__(self, world: FoundingWorld, second: FoundingWorld, lena: PersonId) -> None:
        self._world = world
        self._second = second
        self._lena = lena

    def arrange(self, clause: Clause) -> Call:
        """Give the call that realises the clause, on the computer that the clause needs."""
        # The founder's computer holds the founder's key, so Lena cannot use its login (UC-44 E7).
        computer = self._world if clause.identifier == "X1" else self._second
        arguments = {
            "storage_account": LENA_ACCOUNT,
            "organisation": organisation_of(computer),
            "credentials": None,
        }
        return Call(computer.service, arguments)

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Read a precondition in the arranged state, before the call."""
        computer = self._computer_of(call)
        match precondition.identifier:
            case "P1":
                # The storage confirmed her account before step 2 (UC-44 main.2).
                return call.arguments["storage_account"] == LENA_ACCOUNT
            case "P2":
                return call.arguments["organisation"] == organisation_of(self._world)
            case "P3":
                rows = key_rows(computer, self._lena)
                held = {row.computer_key for row in rows} & set(computer.secrets.private_keys)
                return person_row(computer, self._lena) is not None and bool(rows) and not held
            case "P4":
                # Her first laptop wrote her person file with this account as its contact.
                return call.arguments["storage_account"] == LENA_ACCOUNT
        message = f"register_computer_key has no precondition {precondition.identifier}"
        raise ValueError(message)

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Read the postcondition from the second laptop's rows, secure store and outbox."""
        del result, call  # The operation returns nothing, and the world holds what it did.
        if clause.identifier != "Q1":
            message = f"register_computer_key has no postcondition {clause.identifier}"
            raise ValueError(message)
        held = [
            row
            for row in key_rows(self._second, self._lena)
            if row.computer_key in self._second.secrets.private_keys
        ]
        records = waiting_of(self._second, COMPUTER_KEY_REGISTRATION)
        mine = [record for record in records if record.author == self._lena]
        if len(held) != 1 or len(mine) != 1:
            return False
        (new,), (record,) = held, mine
        return (
            not new.revoked
            and record.key == new.computer_key
            and record.body["computer_key"] == new.computer_key
            and record.body["computer"] == str(new.computer)
            and record.body["act"] == "register_computer_key"
        )

    def snapshot(self) -> bytes:
        """Digest both computers that a call may change."""
        return self._world.snapshot() + self._second.snapshot()

    def _computer_of(self, call: Call) -> FoundingWorld:
        return self._world if call.service is self._world.service else self._second
