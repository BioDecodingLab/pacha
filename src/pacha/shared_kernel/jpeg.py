"""Cut the segments that hold tags out of a JPEG, which keeps every pixel (QA-0, D-355).

A photo from a camera holds its place in a GPS block of its EXIF tags, and EXIF and XMP live in
segments of the JPEG file. Two modules need the same cut: Media writes the shared copy of a photo
that carries GPS coordinates (D-881), and Publication copies each still, and each frame of a
Motion JPEG clip, into a package without its tags (UC-11 main.4). The rule lives here, once,
because a module imports no other module's code (C14 of D-1066), and Media's shared copy and
Publication's files must lose the same segments.
"""

from typing import Final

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


def without_tag_segments(content: bytes) -> bytes | None:
    """Write a JPEG without the segments that hold tags.

    Args:
        content: The photo's bytes as the camera wrote them.

    Returns:
        The photo's bytes without the segments that hold tags, or None when the bytes are not a
        well-formed JPEG.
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
