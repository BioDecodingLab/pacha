"""The scenario binding of UC-18, Correct a final record, until its operations get one.

Every operation of some scenarios of the use case now has a body, so those scenarios run.
Their steps need records that no merged task arranges, so each scenario reports pending until
the binding replaces this file.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from tests.support.pending_world import PendingWorld


@contextmanager
def open_world(folder: Path) -> Iterator[PendingWorld]:
    """Open a world that reports every scenario of UC-18 pending."""
    del folder  # The world keeps no files.
    yield PendingWorld(
        "UC-18 waits for its scenario binding, which the coder of its operations writes"
    )
