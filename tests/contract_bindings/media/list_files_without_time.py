"""The contract binding of list_files_without_time, on the shared invented card.

The query gives the files without a readable time. The card and the reason for each of its files are
in tests/support/card_queries.py.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from tests.support.card_queries import CardQueryWorld, card_query_world


@contextmanager
def open_world(folder: Path) -> Iterator[CardQueryWorld]:
    """Open the shared world of the import screen's queries for this operation."""
    with card_query_world(folder, "list_files_without_time") as world:
        yield world
