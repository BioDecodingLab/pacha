"""The contract binding of count_files_already_imported, on the shared world of later changes.

The card, the change that the result reads and the expected result are in
tests/support/change_queries.py.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from tests.support.change_queries import ChangeQueryWorld, change_query_world


@contextmanager
def open_world(folder: Path) -> Iterator[ChangeQueryWorld]:
    """Open the shared world of the later changes to media for this operation."""
    with change_query_world(folder, "count_files_already_imported") as world:
        yield world
