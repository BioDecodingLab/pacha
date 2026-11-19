"""The shared copy of a photo that carries GPS coordinates: the same photo without its tags.

The original of such a photo goes only to the coordinators' folder, and the shared folder gets a
copy written without the tags, so no shared file holds the camera's exact place (QA-0, D-355).
The import keeps the fingerprint of that copy with the medium (D-881), and the upload writes the
same bytes, because both call ``shared_copy_of``.

A JPEG loses no pixel: the copy drops the segments that hold tags and keeps every other byte.
Another format has no shared copy yet, so its medium keeps no fingerprint of one and the upload
of its original waits for a rule of its own.
"""

import hashlib
from typing import Final

from pacha.shared_kernel.values import Fingerprint

_SOI: Final = b"\xff\xd8"
_START_OF_SCAN: Final = 0xDA
_END_OF_IMAGE: Final = 0xD9
# The segments that carry text or tags: APP1 holds EXIF and XMP, where the GPS block lives; APP3
# to APP13 and APP15 hold other makers' tags and IPTC; COM holds free comments. APP0 (JFIF),
# APP2 (the colour profile) and APP14 (Adobe's colour transform) change how pixels read, so they
# stay.
_TAG_MARKERS: Final = frozenset({0xE1, *range(0xE3, 0xEE), 0xEF, 0xFE})
# A marker without a length: the restart markers D0 to D7, SOI and the temporary marker 01.
_STANDALONE: Final = frozenset({0x01, *range(0xD0, 0xD9)})
_SEGMENT_HEAD: Final = 4
_MARKER_START: Final = 0xFF


def shared_copy_of(content: bytes) -> bytes | None:
    """Write a photo without its tags.

    Args:
        content: The photo's bytes as the camera wrote them.

    Returns:
        The photo's bytes without the segments that hold tags, or None when the format has no
        shared copy yet or the file is not a well-formed JPEG.
    """
    if not content.startswith(_SOI):
        return None
    kept = bytearray(_SOI)
    position = len(_SOI)
    while position + 2 <= len(content):
        if content[position] != _MARKER_START:
            return None
        marker = content[position + 1]
        if marker == _MARKER_START:  # A fill byte before a marker.
            position += 1
        elif marker in {_START_OF_SCAN, _END_OF_IMAGE}:
            # The scan holds the pixels to the end, so every byte from here on stays.
            return bytes(kept + content[position:])
        elif marker in _STANDALONE:
            kept += content[position : position + 2]
            position += 2
        else:
            if position + _SEGMENT_HEAD > len(content):
                return None
            end = position + 2 + int.from_bytes(content[position + 2 : position + 4], "big")
            if end > len(content):
                return None
            if marker not in _TAG_MARKERS:
                kept += content[position:end]
            position = end
    return None


def shared_copy_fingerprint(content: bytes) -> Fingerprint | None:
    """Compute the fingerprint of a photo's shared copy: the SHA-256 of its bytes (D-584).

    Args:
        content: The photo's bytes as the camera wrote them.

    Returns:
        The fingerprint, or None when the photo has no shared copy.
    """
    copy = shared_copy_of(content)
    return None if copy is None else Fingerprint(hashlib.sha256(copy).hexdigest())
