"""The contract binding of get_last_synchronisation_time, read in the scene of the exchanges.

The scene logs every exchange under the key that the founded computer registered, and the last
one that completed ended at 9:01. The binding never calls the operation under test (D-1047).
"""

from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path

from tests.contracts.operations.contract import ContractWorld
from tests.support.exchange_queries import at, key_of, open_exchange_world
from tests.support.founding import FoundingWorld


@contextmanager
def open_world(folder: Path) -> Iterator[ContractWorld]:
    """Open the founder's computer with the scene of the exchange queries.

    Args:
        folder: The folder of the state.

    Yields:
        The world.
    """
    with open_exchange_world(
        folder, "this_computer", {"P1": _key_registered}, _result, argument=key_of
    ) as world:
        yield world


def _key_registered(world: FoundingWorld, arguments: Mapping[str, object]) -> bool:
    row = world.own.connection.execute(
        "SELECT 1 FROM computer_key WHERE computer_key = ?", (str(arguments["this_computer"]),)
    ).fetchone()
    return row is not None


def _result(world: FoundingWorld, arguments: Mapping[str, object], result: object) -> bool:
    del world, arguments  # The scene gives the expected time.
    return result == at(9, 1)
