"""Another program's lock on a module's own file, as a virus scanner or a backup may hold it.

The lock is a real one, held by a second connection, so a test sees every write that the file
refuses, also those that the test did not think of (D-577).
"""

import contextlib
from collections.abc import Iterator
from pathlib import Path

from pacha.shared_kernel.files import OwnFile
from pacha.shared_kernel.own_lock import open_file


@contextlib.contextmanager
def locked(own: OwnFile) -> Iterator[None]:
    """Refuse each write of a module's file inside the with block, while its reads go on.

    Args:
        own: The module's own file, whose writes fail at once and wait for no release.

    Yields:
        Nothing.
    """
    writer = own.connection
    ((_, _, path),) = writer.execute("PRAGMA database_list").fetchall()
    ((wait,),) = writer.execute("PRAGMA busy_timeout").fetchall()
    writer.execute("PRAGMA busy_timeout = 0")
    with contextlib.closing(open_file(Path(path), isolation_level=None)) as other:
        other.execute("BEGIN IMMEDIATE")
        try:
            yield
        finally:
            other.rollback()
            writer.execute(f"PRAGMA busy_timeout = {int(wait)}")
