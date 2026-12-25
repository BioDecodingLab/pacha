"""The cut of user data out of the SEI units of H.264 and H.265, over invented units (D-355).

Each test writes units from a list of messages. It then asks the cut to give the very bytes that
the same units give when written without their messages of user data.
"""

from collections.abc import Sequence
from dataclasses import dataclass, replace
from typing import Final

import pytest
from hypothesis import example, given
from hypothesis import strategies as st

from pacha.publication.picture_notes import header_without_user_data, packet_without_user_data

_USER_DATA: Final = frozenset({4, 5})
# The one or two bytes at the head of a unit give its type. In H.264 the type takes the five low
# bits, so a unit that a camera heads with 0x26 is an SEI unit too.
_SEI_HEADS: Final = {"h264": (b"\x06", b"\x26"), "hevc": (b"\x4e\x01", b"\x50\x01")}
# Pictures and parameter sets, whose bytes must stay even where they read like user data.
_OTHER_HEADS: Final = {"h264": (b"\x65", b"\x67"), "hevc": (b"\x26\x01", b"\x40\x01")}
_STARTS: Final = (b"\x00\x00\x01", b"\x00\x00\x00\x01")
# What a stream in Annex B has as its header: none, other bytes of an AVI, or parameter sets.
_NO_RECORDS: Final = (None, b"AV", bytes(8), b"\x00\x00\x01\x40\x01")
_START: Final = _STARTS[1]


@dataclass(frozen=True)
class _Unit:
    """One invented unit: its head, its messages and the zero bytes that follow them."""

    head: bytes
    messages: tuple[tuple[int, bytes], ...] = ()
    zeros: bytes = b""


# The payload types 259 and 260 take two bytes. A reader that drops the first reads 4 and 5.
_MESSAGES: Final = st.lists(
    st.tuples(
        st.sampled_from([0, 4, 5, 6, 128, 259, 260]),
        st.one_of(
            # Zeros and small bytes, which a unit must escape.
            st.lists(st.sampled_from([0, 1, 2, 3, 4, 0xFF]), max_size=8).map(bytes),
            st.sampled_from([254, 255, 256, 510]).map(lambda size: b"n" * size),
        ),
    ),
    max_size=3,
).map(tuple)


def _units(codec: str, other_heads: tuple[bytes, ...]) -> st.SearchStrategy[_Unit]:
    zeros = st.sampled_from([b"", b"\x00\x00"])
    return st.builds(_Unit, st.sampled_from(_SEI_HEADS[codec] + other_heads), _MESSAGES, zeros)


_STREAMS: Final = st.one_of(
    [
        st.tuples(
            st.just(codec),
            st.lists(_units(codec, _OTHER_HEADS[codec]), min_size=1, max_size=3),
        )
        for codec in _SEI_HEADS
    ]
)


def _number(value: int) -> bytes:
    return b"\xff" * (value // 255) + bytes([value % 255])


def _written(unit: _Unit) -> bytes:
    """Write a unit as an encoder does, with a byte 03 wherever it could spell a start code."""
    messages = (_number(kind) + _number(len(load)) + load for kind, load in unit.messages)
    escaped = bytearray()
    for byte in b"".join(messages) + b"\x80":
        if byte <= 3 and escaped.endswith(b"\x00\x00"):
            escaped.append(3)
        escaped.append(byte)
    return unit.head + bytes(escaped) + unit.zeros


def _cut(unit: _Unit) -> _Unit | None:
    """Give the unit as the cut must leave it, or None when the whole unit must leave."""
    if not any(unit.head in heads for heads in _SEI_HEADS.values()):
        return unit
    kept = tuple(message for message in unit.messages if message[0] not in _USER_DATA)
    if kept == unit.messages:
        return unit
    return replace(unit, messages=kept, zeros=b"") if kept else None


def _left(units: Sequence[_Unit]) -> list[_Unit]:
    return [left for unit in units if (left := _cut(unit)) is not None]


def _after_lengths(size: int, units: Sequence[_Unit]) -> bytes:
    return b"".join(len(one).to_bytes(size) + one for one in map(_written, units))


def _hevc_record(
    arrays: Sequence[tuple[int, Sequence[_Unit]]], *, version: int = 1, size: int = 4
) -> bytes:
    """Write a configuration record of H.265, whose byte 21 gives the size of each length."""
    head = bytes([version, 1]) + bytes(19) + bytes([0x0C | (size - 1), len(arrays)])
    return head + b"".join(
        bytes([kind]) + len(units).to_bytes(2) + _after_lengths(2, units) for kind, units in arrays
    )


def _record(codec: str, size: int) -> bytes:
    h264 = b"\x01\x64\x00\x1f" + bytes([0xFC | (size - 1)]) + b"\xe0\x00"
    return h264 if codec == "h264" else _hevc_record((), size=size)


_PICTURE: Final = _Unit(b"\x65")
_NOTE: Final = (5, b"ab")
# A recovery point, payload type 6, whose payload holds each run of three bytes that a writer
# must escape, beside two user data. A byte between the runs keeps each one whole.
_ESCAPABLE: Final = b"n".join(b"\x00\x00" + bytes([last]) for last in range(4))
_MIXED: Final = _Unit(b"\x06", ((4, b"ab"), (6, _ESCAPABLE), (5, b"n" * 300)))


@given(
    _STREAMS,
    st.lists(st.sampled_from(_STARTS), min_size=3, max_size=3),
    st.sampled_from(_NO_RECORDS),
)
@example(("h264", [_MIXED, _PICTURE]), [_STARTS[0]] * 3, None)
def test_a_packet_of_start_codes_loses_its_user_data_and_nothing_else(
    stream: tuple[str, list[_Unit]], starts: list[bytes], header: bytes | None
) -> None:
    codec, drawn = stream
    # Zeros after a unit that another follows belong to the start code of the other.
    units = [*(replace(unit, zeros=b"") for unit in drawn[:-1]), drawn[-1]]
    pairs = list(zip(starts, units, strict=False))
    content = b"".join(start + _written(unit) for start, unit in pairs)

    cut = packet_without_user_data(codec, header, content)

    assert cut == b"".join(
        start + _written(left) for start, unit in pairs if (left := _cut(unit)) is not None
    )


# A writer may leave up to three zeros after the last unit, which FFmpeg does not read.
@given(_STREAMS, st.sampled_from([2, 4]), st.sampled_from([b"", b"\x00", b"\x00\x00\x00"]))
@example(("h264", [_MIXED, _PICTURE]), 4, b"")
@example(("h264", [_MIXED, _PICTURE]), 2, b"")
# The last unit takes four bytes with its length, the shortest rest that FFmpeg reads.
@example(("h264", [_PICTURE]), 2, b"")
def test_a_packet_of_lengths_loses_its_user_data_and_nothing_else(
    stream: tuple[str, list[_Unit]], size: int, padding: bytes
) -> None:
    codec, units = stream
    content = _after_lengths(size, units) + padding

    cut = packet_without_user_data(codec, _record(codec, size), content)

    assert cut == _after_lengths(size, _left(units))


_PARAMETERS: Final = _Unit(b"\x40\x01", (_NOTE,))
_ARRAYS: Final = st.lists(
    st.tuples(
        st.integers(0, 255),
        st.lists(_units("hevc", (b"\x40\x01", b"\x42\x01")), min_size=1, max_size=3),
    ),
    max_size=3,
)


# Records written before the standard was final have the version 0.
@given(_ARRAYS, st.sampled_from([0, 1]))
@example(
    [
        (0xA0, [_PARAMETERS]),
        (0xA7, [_Unit(b"\x4e\x01", (_NOTE,)), _Unit(b"\x4e\x01", (_NOTE, (6, b"\x00")))]),
    ],
    1,
)
@example([(0xA0, [_PARAMETERS]), (0xA7, [_Unit(b"\x4e\x01", (_NOTE,))])], 1)
def test_a_record_of_h_265_loses_its_user_data_and_nothing_else(
    arrays: list[tuple[int, list[_Unit]]], version: int
) -> None:
    cut = header_without_user_data("hevc", _hevc_record(arrays, version=version))

    kept = [(kind, _left(units)) for kind, units in arrays]
    assert cut == _hevc_record([(kind, units) for kind, units in kept if units], version=version)


@pytest.mark.parametrize(
    ("codec", "record"),
    [("h264", _record("h264", 4)[:4]), ("hevc", _record("hevc", 4)[:21])],
    ids=["H.264", "H.265"],
)
def test_a_record_too_short_to_give_the_size_of_a_length_leaves_the_packet_unread(
    codec: str, record: bytes
) -> None:
    assert packet_without_user_data(codec, record, _after_lengths(4, [_PICTURE])) is None


def test_a_header_in_annex_b_loses_the_unit_of_user_data_and_keeps_an_empty_unit() -> None:
    # A start code with no unit after it, as a stream that ends in one has. The first start code
    # takes three bytes, the shortest that a header opens with.
    parameters = _STARTS[0] + b"\x67\x42" + _START

    cut = header_without_user_data("h264", parameters + _START + b"\x06\x05\x02ab\x80")

    assert cut == parameters


# A camera's own block may open with its size, whose first bytes are zeros as in a start code, and
# may spell a start code further in.
@pytest.mark.parametrize("block", [b"\x00CASI\x00\x00\x01-0.4512", b"\x00\x00\x00\x48-0.4512"])
def test_a_block_that_opens_with_zeros_is_no_header_of_h_264(block: bytes) -> None:
    assert header_without_user_data("h264", block) is None
