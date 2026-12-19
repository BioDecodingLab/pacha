"""The contract binding of get_preparation_progress.

It shows how far this computer got in preparing a sequence (UC-02 E7). The scene and the figures
that the result must show are in tests/support/media_reads.py.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from tests.support.media_reads import MediaReadWorld, media_read_world


@contextmanager
def open_world(folder: Path) -> Iterator[MediaReadWorld]:
    """Open the shared world of Media's queries on media for this operation."""
    with media_read_world(folder, "get_preparation_progress") as world:
        yield world
