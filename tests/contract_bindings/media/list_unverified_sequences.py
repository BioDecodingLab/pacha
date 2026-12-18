"""The contract binding of list_unverified_sequences.

It shows the sequences of a partition that hold an unverified or unreadable medium (UC-06 E5). The
scene and the figures that the result must show are in tests/support/media_reads.py.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from tests.support.media_reads import MediaReadWorld, media_read_world


@contextmanager
def open_world(folder: Path) -> Iterator[MediaReadWorld]:
    """Open the shared world of Media's queries on media for this operation."""
    with media_read_world(folder, "list_unverified_sequences") as world:
        yield world
