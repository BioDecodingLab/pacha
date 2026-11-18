"""The scenario binding of UC-16, Review sequence, until the coder of its operations writes it.

Every operation of two scenarios of the use case has a body, so those scenarios now run. Their
steps need an expert's computer, the outbox and a coordinator's act, which no merged task arranges,
so each scenario reports pending until the binding replaces this file.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from tests.support.pending_world import PendingWorld


@contextmanager
def open_world(folder: Path) -> Iterator[PendingWorld]:
    """Open a world that reports every scenario of UC-16 pending."""
    del folder  # The world keeps no files.
    yield PendingWorld(
        "UC-16 waits for its scenario binding, which the coder of its operations writes"
    )
