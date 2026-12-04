"""The contract binding of list_backups_kept: the backups that a person keeps (UC-36 V9).

The scene and the figures that the result must show are in tests/support/restore_queries.py.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from tests.support.restore_queries import RestoreQueryWorld, restore_query_world


@contextmanager
def open_world(folder: Path) -> Iterator[RestoreQueryWorld]:
    """Open the shared world of the restore screens' queries for this operation."""
    with restore_query_world(folder, "list_backups_kept") as world:
        yield world
