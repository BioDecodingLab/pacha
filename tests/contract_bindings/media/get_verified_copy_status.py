"""The contract binding of get_verified_copy_status: whether a medium has a copy (UC-14 E13).

The scene and the figures that the result must show are in tests/support/restore_queries.py.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from tests.support.restore_queries import RestoreQueryWorld, restore_query_world


@contextmanager
def open_world(folder: Path) -> Iterator[RestoreQueryWorld]:
    """Open the shared world of the restore screens' queries for this operation."""
    with restore_query_world(folder, "get_verified_copy_status") as world:
        yield world
