"""The contract binding of get_clock_check, on the shared invented card.

The query gives where the card's times jump. The card and the reason for each of its files are in
tests/support/card_queries.py.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from tests.support.card_queries import CardQueryWorld, card_query_world


@contextmanager
def open_world(folder: Path) -> Iterator[CardQueryWorld]:
    """Open the shared world of the import screen's queries for this operation."""
    with card_query_world(folder, "get_clock_check") as world:
        yield world
