"""The reads and the decoding check of the media that the annotation screen shows (UC-02).

The file records.py stands at Pylint's limit of 1,000 lines, so these reads live here.
``sequence_media`` and ``imported_fingerprints`` read inside ``own.bound()``, and no function
changes anything.
"""

import io
from collections.abc import Collection
from typing import Final, cast
from uuid import UUID

from PIL import Image

from pacha.media.readers import iso_media_ends_early
from pacha.media.restore_rows import find_medium
from pacha.media.tables import CardMediumRow, MediaRow
from pacha.shared_kernel.enumerations import MediaKind
from pacha.shared_kernel.identifiers import MediaId, SequenceId
from pacha.shared_kernel.values import Fingerprint

STORE_FLOOR_BYTES: Final = 2 * 1024**3
"""The 2 GB that the local store keeps free, which no batch's media may use (CE-3, D-593)."""

# Pillow raises these for a file it cannot identify, a broken header or a file cut short.
_PHOTO_ERRORS: Final = (OSError, SyntaxError, ValueError, EOFError, Image.DecompressionBombError)


def sequence_media(sequences: Collection[SequenceId]) -> list[tuple[SequenceId, MediaId, int]]:
    """Give each medium of some sequences with its sequence and its size in bytes.

    Args:
        sequences: The sequences.

    Returns:
        One entry per medium, ordered by sequence and medium.
    """
    rows = (
        CardMediumRow.select(CardMediumRow.sequence, CardMediumRow.id, MediaRow.size_bytes)
        .join(MediaRow, on=MediaRow.id == CardMediumRow.id)
        .where(CardMediumRow.sequence.in_(sorted(str(s) for s in sequences)))
        .order_by(CardMediumRow.sequence, CardMediumRow.id)
        .tuples()
    )
    # peewee's tuples() yields plain tuples, which its stubs type as rows of the model.
    found = cast("list[tuple[object, object, object]]", list(rows))
    return [
        (SequenceId(UUID(str(row[0]))), MediaId(UUID(str(row[1]))), int(str(row[2])))
        for row in found
    ]


def imported_fingerprints(medium: MediaId) -> frozenset[Fingerprint]:
    """Give the SHA-256 of each file that the cloud store may hold for a card's medium.

    A photo with GPS has two such files: a coordinator receives its original, and any other
    member its copy without GPS (D-354, D-881).

    Args:
        medium: The medium.

    Returns:
        The fingerprint that the import recorded for the original and, for a photo with GPS, the
        one of its members' copy (D-584); none for a medium that no card brought.
    """
    found = find_medium(medium)
    if found is None:
        return frozenset()
    card_medium, row = found
    texts = (row.fingerprint, card_medium.shared_copy_fingerprint)
    return frozenset(Fingerprint(text) for text in texts if text is not None)


def decodes(content: bytes, kind: MediaKind) -> bool:
    """Tell whether a reader decodes a medium's file, so the screen can show it (UC-02 E1.1).

    A still opens when Pillow reads its whole header and data. A clip opens when its container
    holds every frame that its index names, the check the import already applies (D-1048).

    Args:
        content: The file's bytes.
        kind: Whether the medium is a still or a clip.

    Returns:
        True when the file opens.
    """
    if not content:
        return False
    if kind is MediaKind.CLIP:
        return not iso_media_ends_early(content)
    try:
        with Image.open(io.BytesIO(content)) as image:
            image.verify()
    except _PHOTO_ERRORS:
        return False
    return True
