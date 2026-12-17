"""The contract binding of get_outbox_summary, read in the scene of the exchange queries.

At 10:30 the last exchange that reached the store found it full and ended at 9:11, so the
computer has gone 79 minutes without reaching it and the reminder is due. The binding never calls
the operation under test (D-1047).
"""

import datetime as dt
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path

from pacha.shared_kernel.dtos import OutboxSummary
from tests.contracts.operations.contract import ContractWorld
from tests.support.exchange_queries import member_exists, open_exchange_world, waiting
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
    del arguments  # The scene gives the expected summary.
    return result == OutboxSummary(
        answers_waiting=waiting(world), offline_for=dt.timedelta(minutes=79), reminder_due=True
    )
