"""Invented boxes of a HEIC file, in each shape that the reader of the container must follow.

A HEIC photo is a tree of boxes, and encoders write it in several shapes: the boxes that list the
items and say where each lies come in versions that read their numbers at two or four bytes, and
a box states its size at four bytes, at eight bytes after its type, or as zero for «to the end of
the file». The builder here writes one container in any of those shapes. The container holds a
decoy item of 16 bytes of 0xBB, in two extents, before the EXIF item of 0xAA bytes, so a reader
that takes the wrong item or reads a number at the wrong width lands on bytes that the test
sees (QA-0, D-355).
"""

from dataclasses import dataclass
from enum import Enum
from typing import Final

EXIF_LENGTH: Final = 40
"""The length of the EXIF item's bytes, which is room enough for the empty block of tags."""
_DECOY_LENGTH: Final = 16
_DECOY_ITEM: Final = 1
_NOT_AN_ITEM: Final = 5  # The identifier that a box of ``iinf`` that is no entry names.
_NORMAL_HEAD: Final = 8
_LARGE_HEAD: Final = 16
_ILOC_WITH_METHOD: Final = 1  # From this version, each item of ``iloc`` has a construction method.
_ILOC_WIDE: Final = 2  # From this version, ``iloc`` reads its counts and identifiers at four bytes.
_IINF_WIDE: Final = 1  # From this version, ``iinf`` reads its count at four bytes.
_INFE_TYPED: Final = 2  # From this version, an entry of ``iinf`` names the type of its item.
_INFE_WIDE: Final = 3  # From this version, an entry reads its identifier at four bytes.


class Head(Enum):
    """How a box states its size."""

    NORMAL = "four bytes before the type"
    LARGE = "size 1, and eight bytes after the type"
    TO_END = "size 0, to the end of what holds the box"


@dataclass(frozen=True, slots=True)
class Shape:  # pylint: disable=too-many-instance-attributes  # One per version, width and box size that a reader follows.
    """The version and the widths of each box that the reader follows.

    Attributes:
        iloc: The version of the box that says where each item lies: 0, 1 or 2.
        iinf: The version of the box that lists the items: 0 or 1.
        infe: The version of the entry of each item: 0 and 1 give no type, 2 and 3 give one.
        offset_size: The width of an extent's offset in ``iloc``, in bytes.
        length_size: The width of an extent's length in ``iloc``, in bytes.
        base_size: The width of an item's base offset in ``iloc``, in bytes; zero has no base.
        index_size: The width of an extent's index in ``iloc``, which versions 1 and 2 read;
            version 0 holds it as a reserved number that it must ignore.
        method: The construction method field of ``iloc``, which versions 1 and 2 read at its
            low four bits; the other bits are reserved.
        item: The identifier of the EXIF item in ``iinf``.
        placed: The identifier that ``iloc`` gives the item's bytes, when it differs from ``item``.
        exif_type: The type that ``iinf`` gives the item.
        heads: How the boxes state their size. With ``Head.TO_END``, only the last box of each
            level does, and the box ``meta`` only when the data does not follow it.
        data_last: Whether the box ``meta`` comes before the box that holds the items' bytes,
            which then end the file, as most encoders write a photo.
    """

    iloc: int = 0
    iinf: int = 0
    infe: int = 2
    offset_size: int = 4
    length_size: int = 4
    base_size: int = 0
    index_size: int = 0
    method: int = 0
    item: int = 2
    placed: int | None = None
    exif_type: bytes = b"Exif"
    heads: Head = Head.NORMAL
    data_last: bool = False


@dataclass(frozen=True, slots=True)
class Heic:
    """A container that holds one EXIF item.

    Attributes:
        content: The file's bytes.
        start: Where the EXIF item's bytes begin in the file.
        length: How many bytes the item holds.
    """

    content: bytes
    start: int
    length: int


def heic(
    shape: Shape = Shape(), *, length: int = EXIF_LENGTH, pieces: int = 1, claim: int | None = None
) -> Heic:
    """Build a container of the given shape.

    Args:
        shape: The versions, widths and box sizes to write.
        length: How many bytes of 0xAA the EXIF item holds.
        pieces: In how many extents the box ``iloc`` lists the item.
        claim: The length that the box ``iloc`` gives the item's last extent, when it differs from
            the bytes that the item holds.

    Returns:
        The file and where its EXIF item lies.
    """
    outer = Head.LARGE if shape.heads is Head.LARGE else Head.NORMAL
    ftyp = _box(b"ftyp", b"heic" + bytes(4) + b"mif1", outer)
    mdat_head = _LARGE_HEAD if outer is Head.LARGE else _NORMAL_HEAD
    mdat = _box(b"mdat", b"\xbb" * _DECOY_LENGTH + b"\xaa" * length, outer)
    if shape.data_last:
        # The offsets have fixed widths, so the box that holds them has one size at any offset.
        data = len(ftyp) + len(_meta(shape, 0, length, pieces, claim)) + mdat_head
        content = ftyp + _meta(shape, data, length, pieces, claim) + mdat
    else:
        data = len(ftyp) + mdat_head
        content = ftyp + mdat + _meta(shape, data, length, pieces, claim)
    return Heic(content, data + _DECOY_LENGTH, length)


def _meta(shape: Shape, data: int, length: int, pieces: int, claim: int | None) -> bytes:
    """Write the box ``meta``, whose ``iloc`` places the items' bytes from ``data`` on."""
    outer = Head.LARGE if shape.heads is Head.LARGE else Head.NORMAL
    meta_head = Head.NORMAL if shape.data_last else shape.heads
    children = (
        _box(b"free", b"", outer) + _iinf(shape, outer) + _iloc(shape, data, length, pieces, claim)
    )
    return _box(b"meta", bytes(4) + children, meta_head)


def _iinf(shape: Shape, head: Head) -> bytes:
    """Write the box that lists the items: a decoy, the EXIF item and two boxes that name none."""
    return _box(
        b"iinf",
        bytes([shape.iinf, 0, 0, 0])
        + (2).to_bytes(4 if shape.iinf >= _IINF_WIDE else 2, "big")
        + _box(b"free", b"")
        + _box(b"free", _infe_body(2, _NOT_AN_ITEM, b"Exif"))
        + _infe(shape, _DECOY_ITEM, b"hvc1")
        + _infe(shape, shape.item, shape.exif_type),
        head,
    )


def _iloc(shape: Shape, data: int, length: int, pieces: int, claim: int | None) -> bytes:
    """Write the box that places the decoy and the EXIF item, which start at ``data`` on."""
    base = data if shape.base_size else 0
    part = length // pieces
    lengths = [part] * (pieces - 1) + [length - part * (pieces - 1)]
    if claim is not None:
        lengths[-1] = claim
    start = data + _DECOY_LENGTH
    extents = [(start + part * number - base, size) for number, size in enumerate(lengths)]
    half = _DECOY_LENGTH // 2
    decoy = [(data - base, half), (data - base + half, half)]
    placed = shape.item if shape.placed is None else shape.placed
    return _box(
        b"iloc",
        bytes([shape.iloc, 0, 0, 0])
        + _sizes(shape).to_bytes(2, "big")
        + (2).to_bytes(4 if shape.iloc >= _ILOC_WIDE else 2, "big")
        + _entry(shape, _DECOY_ITEM, base, decoy)
        + _entry(shape, placed, base, extents),
        shape.heads,
    )


def _sizes(shape: Shape) -> int:
    """Pack the four widths of ``iloc`` into the two bytes that state them."""
    return (
        shape.offset_size << 12 | shape.length_size << 8 | shape.base_size << 4 | shape.index_size
    )


def _entry(shape: Shape, item: int, base: int, extents: list[tuple[int, int]]) -> bytes:
    """Write one item of ``iloc``: its identifier, where it lies and the extents that hold it."""
    entry = item.to_bytes(4 if shape.iloc >= _ILOC_WIDE else 2, "big")
    if shape.iloc >= _ILOC_WITH_METHOD:
        entry += shape.method.to_bytes(2, "big")
    entry += bytes(2) + base.to_bytes(shape.base_size, "big") + len(extents).to_bytes(2, "big")
    for offset, size in extents:
        if shape.iloc >= _ILOC_WITH_METHOD:
            entry += bytes(shape.index_size)
        entry += offset.to_bytes(shape.offset_size, "big") + size.to_bytes(shape.length_size, "big")
    return entry


def _infe(shape: Shape, item: int, kind: bytes) -> bytes:
    """Write one entry of ``iinf``, which names the type of an item in versions 2 and 3.

    Versions 0 and 1 name no type. Their entry here holds its identifier where a reader that took
    it for a newer version would look for the last two bytes of a four-byte identifier, and the
    type's letters where that reader would look for the type, so only a reader that refuses these
    versions passes over it.
    """
    head = bytes([shape.infe, 0, 0, 0])
    if shape.infe < _INFE_TYPED:
        return _box(b"infe", head + bytes(2) + item.to_bytes(2, "big") + b"xx" + kind + b"\x00")
    width = 4 if shape.infe >= _INFE_WIDE else 2
    return _box(b"infe", head + item.to_bytes(width, "big") + bytes(2) + kind + b"\x00")


def _infe_body(version: int, item: int, kind: bytes) -> bytes:
    """Write what an entry of version 2 holds, for a box that only looks like an entry."""
    return bytes([version, 0, 0, 0]) + item.to_bytes(2, "big") + bytes(2) + kind + b"\x00"


def _box(kind: bytes, body: bytes, head: Head = Head.NORMAL) -> bytes:
    """Write a box of the given type, sized as the head says."""
    if head is Head.LARGE:
        return (1).to_bytes(4, "big") + kind + (len(body) + 16).to_bytes(8, "big") + body
    if head is Head.TO_END:
        return bytes(4) + kind + body
    return (len(body) + 8).to_bytes(4, "big") + kind + body
