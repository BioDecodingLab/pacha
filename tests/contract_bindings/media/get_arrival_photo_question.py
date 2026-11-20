"""The contract binding of get_arrival_photo_question, on the shared invented card.

The query gives the arrival photo that lies beyond the tolerance. The card and the reason for each
of its files are in tests/support/card_queries.py.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from tests.support.card_queries import CardQueryWorld, card_query_world


@contextmanager
def open_world(folder: Path) -> Iterator[CardQueryWorld]:
    """Open the shared world of the import screen's queries for this operation."""
    with card_query_world(folder, "get_arrival_photo_question") as world:
        yield world
