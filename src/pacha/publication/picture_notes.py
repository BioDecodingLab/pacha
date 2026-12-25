"""Cut the free text out of the SEI units of H.264 and H.265, and keep what decoders need (D-355).

An SEI unit is a part of the picture stream that holds numbered messages and no picture. Two
kinds of message hold user data, payload types 4 and 5, where an AVCHD camcorder writes its
position. Other messages steer the decoder. A recovery point, type 6, tells it where it may start
in a stream that has no picture marked as a clean start (an IDR picture). A copy that lost that
message would decode no picture, so only the user data leaves.

A stream writes its units in one of two forms. In Annex B each unit follows a start code. In MP4,
MOV and Matroska each unit follows its length, and the stream's header, a configuration record of
ISO/IEC 14496-15, says how many bytes that length takes. A header may also be neither, such as
the extra bytes of an AVI, so each codec tells a record from other bytes as FFmpeg's decoder does.
A copy keeps nothing of a header that is no record and opens with no start code.
"""

import re
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Final

_USER_DATA: Final = frozenset({4, 5})
# A start code is two or more zeros and a one. The group keeps it in the result of a split.
_START_CODE: Final = re.compile(rb"(\x00\x00+\x01)")
# A unit never spells a start code: the writer puts a byte 03 after each pair of zeros that a
# byte of 0 to 3 follows, and the reader takes it out again.
_ESCAPED: Final = re.compile(rb"\x00\x00\x03")
_TO_ESCAPE: Final = re.compile(rb"\x00\x00(?=[\x00-\x03])")
# The byte that closes a unit after its last message.
_UNIT_END: Final = b"\x80"
# A header in Annex B opens with a start code, whose first three bytes are never above these.
_HIGHEST_START: Final = b"\x00\x00\x01"
# Among units after their lengths, FFmpeg reads no rest of a packet that is shorter than this.
_SHORTEST_READ: Final = 4
# The configuration record of H.265 keeps the number of its arrays of units in this byte.
_HEVC_ARRAY_COUNT: Final = 22


@dataclass(frozen=True)
class SeiCodec:
    """How one codec writes its SEI units and the configuration record of a stream.

    Attributes:
        sei_units: The unit types that are SEI units.
        unit_head: How many bytes at the head of each unit give its type.
        type_shift: Where the type starts in a unit's first byte, counted in bits from the right.
        type_mask: The bits of the type, once shifted.
        size_byte: The byte of a configuration record whose two low bits give the size of each
            length, less one.
        is_record: Tells a configuration record from a header in Annex B or of another form.
        record_without_user_data: Writes a configuration record without the user data of the
            SEI units that it holds.
    """

    sei_units: frozenset[int]
    unit_head: int
    type_shift: int
    type_mask: int
    size_byte: int
    is_record: Callable[[bytes], bool]
    record_without_user_data: Callable[[bytes], bytes]


def packet_without_user_data(codec: str, header: bytes | None, content: bytes) -> bytes | None:
    """Write one packet's units without the user data of their SEI units.

    Args:
        codec: FFmpeg's name of the codec, a key of ``SEI_CODECS``.
        header: The stream's header, whose form also gives the form of the packet.
        content: The packet's bytes.

    Returns:
        The packet's bytes, or None when nobody can tell its units apart: the configuration
        record is too short to give the size of a length, or a length runs past the packet.
    """
    sei = SEI_CODECS[codec]
    if header is None or not sei.is_record(header):
        return _without_user_data_after_start_codes(sei, content)
    if len(header) <= sei.size_byte:
        return None
    size = (header[sei.size_byte] & 0b11) + 1
    kept = bytearray()
    position = 0
    # The copy drops the rest that FFmpeg does not read, such as zeros after the last unit.
    while len(content) - position >= _SHORTEST_READ:
        end = position + size + int.from_bytes(content[position : position + size])
        if end > len(content):
            return None
        unit = _unit_that_leaves(sei, content[position + size : end])
        if unit is not None:
            kept += len(unit).to_bytes(size) + unit
        position = end
    return bytes(kept)


def header_without_user_data(codec: str, header: bytes) -> bytes | None:
    """Write a stream's header without the user data of the SEI units that it holds.

    Args:
        codec: FFmpeg's name of the codec, a key of ``SEI_CODECS``.
        header: The stream's header, in any form.

    Returns:
        The header without that user data, or None when nothing of the header may leave: it is no
        configuration record, and it opens with no start code.
    """
    sei = SEI_CODECS[codec]
    if sei.is_record(header):
        return sei.record_without_user_data(header)
    # A header in Annex B opens with a start code. Other bytes are in no known form and may hold
    # a position, as a block of a camera's own in an AVI may (D-355).
    if _START_CODE.match(header) is None:
        return None
    return _without_user_data_after_start_codes(sei, header)


def _is_h264_record(header: bytes) -> bool:
    """Tell a record by its version, which is 1."""
    return header[:1] == b"\x01"


def _h264_record_as_it_is(record: bytes) -> bytes:
    """Keep the record of H.264 whole, because it holds parameter sets alone and no SEI unit."""
    return record


def _is_hevc_record(header: bytes) -> bool:
    """Tell a record by first bytes that open no start code, since early records had version 0."""
    return len(header) > len(_HIGHEST_START) and header[:3] > _HIGHEST_START


def _hevc_record_without_user_data(record: bytes) -> bytes:
    """Rebuild a configuration record of H.265: arrays of units, each unit after its length."""
    sei = SEI_CODECS["hevc"]
    arrays: list[bytes] = []
    position = _HEVC_ARRAY_COUNT + 1
    for _ in range(int.from_bytes(record[_HEVC_ARRAY_COUNT:position])):
        kind = record[position : position + 1]
        count = int.from_bytes(record[position + 1 : position + 3])
        position += 3
        units: list[bytes] = []
        for _ in range(count):
            end = position + 2 + int.from_bytes(record[position : position + 2])
            unit = _unit_that_leaves(sei, record[position + 2 : end])
            if unit is not None:
                units.append(len(unit).to_bytes(2) + unit)
            position = end
        if units:
            arrays.append(kind + len(units).to_bytes(2) + b"".join(units))
    return record[:_HEVC_ARRAY_COUNT] + bytes([len(arrays)]) + b"".join(arrays)


SEI_CODECS: Final[Mapping[str, SeiCodec]] = MappingProxyType(
    {
        "h264": SeiCodec(
            sei_units=frozenset({6}),
            unit_head=1,
            type_shift=0,
            type_mask=0x1F,
            size_byte=4,
            is_record=_is_h264_record,
            record_without_user_data=_h264_record_as_it_is,
        ),
        # H.265 has one type of SEI unit before a picture and one after it.
        "hevc": SeiCodec(
            sei_units=frozenset({39, 40}),
            unit_head=2,
            type_shift=1,
            type_mask=0x3F,
            size_byte=21,
            is_record=_is_hevc_record,
            record_without_user_data=_hevc_record_without_user_data,
        ),
    }
)
"""The codecs whose pictures hold SEI units, by FFmpeg's names."""


def _without_user_data_after_start_codes(sei: SeiCodec, content: bytes) -> bytes:
    """Cut the units of a stream in Annex B, and keep the start code of each unit that stays."""
    head, *parts = _START_CODE.split(content)
    kept = [head]
    for start, unit in zip(parts[::2], parts[1::2], strict=True):
        leaving = _unit_that_leaves(sei, unit)
        if leaving is not None:
            kept += [start, leaving]
    return b"".join(kept)


def _unit_that_leaves(sei: SeiCodec, unit: bytes) -> bytes | None:
    """Give a unit as it may leave: None when it is an SEI unit of user data alone."""
    if not unit or unit[0] >> sei.type_shift & sei.type_mask not in sei.sei_units:
        return unit
    head = sei.unit_head
    # Zero bytes may follow the byte that closes a unit, and they are no message.
    messages = list(_messages(_ESCAPED.sub(b"\x00\x00", unit[head:]).rstrip(b"\x00")))
    kept = [message for payload_type, message in messages if payload_type not in _USER_DATA]
    if len(kept) == len(messages):
        return unit
    if not kept:
        return None
    return unit[:head] + _TO_ESCAPE.sub(b"\x00\x00\x03", b"".join(kept) + _UNIT_END)


def _messages(content: bytes) -> Iterator[tuple[int, bytes]]:
    """Give each message of an SEI unit with its payload type, its type and size included."""
    position = 0
    while position < len(content) and content[position:] != _UNIT_END:
        payload_type, size_at = _number(content, position)
        size, payload_at = _number(content, size_at)
        yield payload_type, content[position : payload_at + size]
        position = payload_at + size


def _number(content: bytes, position: int) -> tuple[int, int]:
    """Read a payload type or size, and give the place after it.

    Each byte 0xFF adds 255, and the first other byte adds its own value and ends the number.
    """
    value = 0
    while content[position : position + 1] == b"\xff":
        value += 255
        position += 1
    return value + int.from_bytes(content[position : position + 1]), position + 1
