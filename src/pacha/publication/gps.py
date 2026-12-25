"""Take the tags off a still image, and tell whether a still carries a GPS position (QA-0, D-355).

A photo from a camera or a phone holds its place in a GPS block of its EXIF tags, and a sharper
copy of that place than any table of a package may carry (D-354, D-952). A still leaves a package
only without its tags, so this module cuts them out of the file's bytes and keeps every other byte,
which keeps each pixel. PACHA ships no HEIC encoder, because libx265 is under the GPL (TC-2), so
a cut that rewrote a HEIC photo could not run: the cut works on the bytes of the container.

The following two formats have a cut:

- A JPEG loses the segments that hold tags and text. The rule is the one that Media follows for
  the shared copy of a photo, and it lives in the shared kernel (``pacha.shared_kernel.jpeg``),
  so the two cuts are one.
- A HEIC photo keeps its EXIF item with the length that it had, and the item holds an empty
  block of tags and zeros. Rewriting the item's length would move the offsets of the container.

Any other format has no cut. ``holds_gps`` then tells whether the file may leave.
"""

import io
from dataclasses import dataclass
from typing import Final

import pi_heif
from PIL import ExifTags, Image, UnidentifiedImageError

from pacha.shared_kernel.jpeg import without_tag_segments

XMP_POSITION_WORDS: Final = (b"GPSLatitude", b"GPSLongitude")
"""The words by which an XMP packet names a position.

No binary EXIF block holds them as text, so a file that carries one holds a position even where
Pillow reads no GPS block. The check of a clip's copy looks for them too.
"""
# The tags of a block that holds none: the byte order, the TIFF magic number, the offset of the
# first directory, which follows at once, an empty directory and no next directory.
_EMPTY_TAGS: Final = b"MM\x00*\x00\x00\x00\x08\x00\x00\x00\x00\x00\x00"
_OFFSET_FIELD: Final = 4
_BOX_HEAD: Final = 8
_LARGE_BOX_HEAD: Final = 16
_FULL_BOX_HEAD: Final = 4
_INFE: Final = int.from_bytes(b"infe", "big")
_EXIF_TYPE: Final = int.from_bytes(b"Exif", "big")
_FIRST_TYPED_VERSION: Final = 2
_FIRST_32_BIT_VERSION: Final = 2
_UNREADABLE: Final = (OSError, SyntaxError, ValueError, EOFError, Image.DecompressionBombError)


class UnreadableStillError(ValueError):
    """The bytes are no still image that Pillow or pi-heif can open, so nobody can tell its tags."""


def without_tags(content: bytes) -> bytes | None:
    """Cut the tags out of a still's bytes, which takes its GPS block with them.

    Args:
        content: The still's bytes as the camera or the phone wrote them.

    Returns:
        The same still with no tags, or None when the format has no cut or the bytes are not a
        well-formed file of the two formats that have one.
    """
    if content.startswith(b"\xff\xd8"):
        return without_tag_segments(content)
    if content[4:8] == b"ftyp":
        return _heic_without_tags(content)
    return None


def holds_gps(content: bytes) -> bool:
    """Tell whether a still carries a GPS position, in its EXIF block or in an XMP packet.

    Args:
        content: The still's bytes.

    Returns:
        True when the file names a GPS position.

    Raises:
        UnreadableStillError: When neither Pillow nor pi-heif opens the bytes, so the file's tags
            cannot be read.
    """
    if any(word in content for word in XMP_POSITION_WORDS):
        return True
    return bool(_tags_of(content).get_ifd(ExifTags.IFD.GPSInfo))


def _tags_of(content: bytes) -> Image.Exif:
    """Read a still's EXIF tags with Pillow, or with pi-heif where Pillow knows no such format."""
    try:
        try:
            return Image.open(io.BytesIO(content)).getexif()
        except UnidentifiedImageError:
            # Pillow reads no HEIC, so a phone's photo opens through pi-heif, as Media's import
            # does (D-1048).
            tags = Image.Exif()
            raw = pi_heif.open_heif(io.BytesIO(content)).info.get("exif")
            if isinstance(raw, bytes):
                tags.load(raw)
            return tags
    except _UNREADABLE as error:
        message = "neither Pillow nor pi-heif opens the file"
        raise UnreadableStillError(message) from error


def _heic_without_tags(content: bytes) -> bytes | None:
    """Empty the EXIF item of a HEIC photo in place, so no offset of the container moves."""
    extent = _exif_extent(content)
    if extent is None:
        return None
    start, length = extent
    # An item shorter than the empty block has no room for it, and an item that reaches past the
    # file's end is a damaged file: writing there would make the file longer.
    if length < _OFFSET_FIELD + len(_EMPTY_TAGS) or start + length > len(content):
        return None
    emptied = bytearray(content)
    # The item starts with the distance from its own end of that field to the tags, which the
    # empty block puts at zero; the zeros after the block are padding that no reader walks into.
    emptied[start : start + length] = bytes(_OFFSET_FIELD) + _EMPTY_TAGS.ljust(
        length - _OFFSET_FIELD, b"\x00"
    )
    return bytes(emptied)


def _exif_extent(content: bytes) -> tuple[int, int] | None:
    """Find where the EXIF item of a HEIC file lies: the offset and the length of its bytes.

    The container is a tree of boxes (ISO 14496-12). The box ``meta`` holds ``iinf``, which lists
    the items with their types, and ``iloc``, which says where each item's bytes lie. The EXIF
    item is the one of type «Exif». Any shape that this reader does not follow gives None.
    """
    meta = _child(content, 0, len(content), b"meta")
    if meta is None:
        return None
    children = (meta[0] + _FULL_BOX_HEAD, meta[1])
    iinf = _child(content, *children, b"iinf")
    iloc = _child(content, *children, b"iloc")
    if iinf is None or iloc is None:
        return None
    try:
        item = _exif_item(_Cursor(content, iinf[0]), iinf[1])
        return None if item is None else _item_extent(_Cursor(content, iloc[0]), item)
    except IndexError:
        return None


@dataclass
class _Cursor:
    """A place in a file's bytes, which reads whole numbers of any width and moves past them."""

    content: bytes
    position: int

    def number(self, width: int) -> int:
        """Read a big-endian number of the given width in bytes; a width of zero reads zero."""
        end = self.position + width
        if end > len(self.content):
            raise IndexError(end)
        value = int.from_bytes(self.content[self.position : end], "big")
        self.position = end
        return value


def _child(content: bytes, start: int, end: int, kind: bytes) -> tuple[int, int] | None:
    """Find the first box of a type among the boxes between two offsets; give its body's range."""
    position = start
    while position + _BOX_HEAD <= end:
        size = int.from_bytes(content[position : position + 4], "big")
        head = _BOX_HEAD
        if size == 1:
            size = int.from_bytes(content[position + 8 : position + 16], "big")
            head = _LARGE_BOX_HEAD
        elif size == 0:
            size = end - position
        if size < head or position + size > end:
            return None
        if content[position + 4 : position + 8] == kind:
            return position + head, position + size
        position += size
    return None


def _exif_item(cursor: _Cursor, end: int) -> int | None:
    """Give the identifier of the item of type «Exif» among the boxes ``infe`` of ``iinf``."""
    version = cursor.number(1)
    cursor.number(3)  # The box's flags.
    cursor.number(2 if version == 0 else 4)  # The number of items.
    while cursor.position + _BOX_HEAD <= end:
        start = cursor.position
        size = cursor.number(4)
        kind = cursor.number(4)
        if size < _BOX_HEAD or start + size > end:
            return None
        if kind == _INFE:
            item = _typed_item(cursor)
            if item is not None:
                return item
        cursor.position = start + size
    return None


def _typed_item(cursor: _Cursor) -> int | None:
    """Read an entry of ``iinf``: give the item's identifier when the item's type is «Exif»."""
    version = cursor.number(1)
    cursor.number(3)  # The entry's flags.
    if version < _FIRST_TYPED_VERSION:
        return None
    item = cursor.number(2 if version == _FIRST_TYPED_VERSION else 4)
    cursor.number(2)  # The index of the item's protection.
    return item if cursor.number(4) == _EXIF_TYPE else None


@dataclass(frozen=True)
class _Widths:
    """How many bytes each number of an ``iloc`` box takes, which the box states once."""

    offset: int
    length: int
    base: int
    index: int


def _item_extent(cursor: _Cursor, item: int) -> tuple[int, int] | None:
    """Read the extent of an item from the box ``iloc``; the item must lie in one piece."""
    version = cursor.number(1)
    cursor.number(3)  # The box's flags.
    nibbles = cursor.number(2)
    widths = _Widths(
        offset=nibbles >> 12,
        length=(nibbles >> 8) & 15,
        base=(nibbles >> 4) & 15,
        index=nibbles & 15 if version > 0 else 0,
    )
    width = 2 if version < _FIRST_32_BIT_VERSION else 4
    for _ in range(cursor.number(width)):
        found = cursor.number(width)
        method = cursor.number(2) & 15 if version > 0 else 0
        cursor.number(2)  # The index of the data's file, which is this file.
        base = cursor.number(widths.base)
        extents = []
        for _extent in range(cursor.number(2)):
            cursor.number(widths.index)
            extents.append((base + cursor.number(widths.offset), cursor.number(widths.length)))
        if found == item:
            # Data that lies outside the file, or in several pieces, has no cut here.
            return extents[0] if method == 0 and len(extents) == 1 else None
    return None
