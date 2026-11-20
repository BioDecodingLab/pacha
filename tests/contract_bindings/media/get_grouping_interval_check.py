"""The contract binding of get_grouping_interval_check, on the shared invented card.

The query gives whether the grouping interval is more than 0 seconds. The card and the reason for
each of its files are in tests/support/card_queries.py.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from tests.support.card_queries import CardQueryWorld, card_query_world


@contextmanager
def open_world(folder: Path) -> Iterator[CardQueryWorld]:
    """Open the shared world of the import screen's queries for this operation."""
    with card_query_world(folder, "get_grouping_interval_check") as world:
        yield world
