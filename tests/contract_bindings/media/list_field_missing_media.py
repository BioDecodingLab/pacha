"""The contract binding of list_field_missing_media.

It shows the media of a field's sequence that this computer lacks (UC-18 E4). The scene and the
figures that the result must show are in tests/support/media_reads.py.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from tests.support.media_reads import MediaReadWorld, media_read_world


@contextmanager
def open_world(folder: Path) -> Iterator[MediaReadWorld]:
    """Open the shared world of Media's queries on media for this operation."""
    with media_read_world(folder, "list_field_missing_media") as world:
        yield world
