"""The contract binding of get_exchange_report, read in the scene of the exchange queries.

The last exchange that completed ran from 9:00 to 9:01, and the two after it left no report, so
the report gives its row: 2 records sent, 5 received, the one answer whose file the computer first
saw at 9:00:30 and the photo checked at 9:01:30. The binding never calls the operation under test
(D-1047).
"""

from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path

from pacha.shared_kernel.dtos import ExchangeReport
from tests.contracts.operations.contract import ContractWorld
from tests.support.exchange_queries import a_log_row_exists, at, member_exists, open_exchange_world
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
        folder, "member", {"P1": member_exists, "P2": a_log_row_exists}, _result
    ) as world:
        yield world


def _result(world: FoundingWorld, arguments: Mapping[str, object], result: object) -> bool:
    del world, arguments  # The scene gives the expected report.
    return isinstance(result, ExchangeReport) and (
        result.synchronised_at,
        result.records_sent,
        result.records_received,
        result.records_not_counted,
        result.media_sent,
        result.files_missing,
    ) == (at(9, 1), 2, 5, 1, 1, ())
