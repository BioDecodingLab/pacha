"""The contract binding of get_exchange_status, read in the scene of the exchange queries.

The last exchange could not reach the store, and the last one that completed ended at 9:01. The
binding never calls the operation under test (D-1047).
"""

from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path

from pacha.shared_kernel.dtos import ExchangeStatus
from pacha.shared_kernel.enumerations import ExchangeOutcome
from tests.contracts.operations.contract import ContractWorld
from tests.support.exchange_queries import at, member_exists, open_exchange_world, waiting
from tests.support.founding import FoundingWorld


@contextmanager
def open_world(folder: Path) -> Iterator[ContractWorld]:
    """Open the founder's computer with the scene of the exchange queries.

    Args:
        folder: The folder of the state.

    Yields:
        The world.
    """
    with open_exchange_world(folder, "member", {"P1": member_exists}, _result) as world:
        yield world


def _result(world: FoundingWorld, arguments: Mapping[str, object], result: object) -> bool:
    del arguments  # The scene gives the expected status.
    return result == ExchangeStatus(
        outcome=ExchangeOutcome.NOT_CONNECTED,
        last_exchange_succeeded_at=at(9, 1),
        records_waiting=waiting(world),
    )
