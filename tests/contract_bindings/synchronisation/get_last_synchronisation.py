"""The contract binding of get_last_synchronisation, read in the scene of the exchange queries.

The last exchange that completed ended at 9:01, and the one after it could not reach the store,
so the figures may be out of date. The binding never calls the operation under test (D-1047).
"""

from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path

from pacha.shared_kernel.dtos import SynchronisationState
from tests.contracts.operations.contract import ContractWorld
from tests.support.exchange_queries import at, member_exists, open_exchange_world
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
    del world, arguments  # The scene gives the expected state.
    return result == SynchronisationState(
        last_synchronised_at=at(9, 1), figures_may_be_out_of_date=True
    )
