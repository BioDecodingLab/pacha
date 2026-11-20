"""The contract binding of list_files_without_verified_copy, on the shared backup scene.

The scene and the figures that the result must show are in tests/support/backup_queries.py.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from tests.support.backup_queries import BackupQueryWorld, backup_query_world


@contextmanager
def open_world(folder: Path) -> Iterator[BackupQueryWorld]:
    """Open the shared world of the backup queries for this operation."""
    with backup_query_world(folder, "list_files_without_verified_copy") as world:
        yield world
