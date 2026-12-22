"""The pure rules of the weekly bundles: the week of a file, packing, and what opens (D-596)."""

import datetime as dt
import io
import struct
import tracemalloc
import zipfile
import zlib
from collections.abc import Callable

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.synchronisation.bundles import directory_fits, open_bundle, pack, take, week_of_path
from pacha.synchronisation.domain import BundleHash, Week
from tests.support.bundles import with_empty_entries

_NAME = "records/2030-01-08/a.jsonl"
_SECOND = "records/2030-01-09/b.jsonl"
_ZEROS = 4 * 1024 * 1024
_LINES = b"line of a record file " * 40
_RUN_ON = 64 * 1024 * 1024
# zipfile reads each member's form from its entry in the ZIP's central directory, which starts
# with these four bytes; the offsets below count from them (APPNOTE.TXT, section 4.3.12).
_CENTRAL = b"PK\x01\x02"
_FLAGS = 8
_METHOD = 10
_CRC = 16
_COMPRESSED = 20
_SIZE = 24
_EXTRA = 30
_HEADER = 42
_NAME_START = 46
_ENCRYPTED = 0x01
_BZIP2 = 12
# The first member's local header starts the bundle; its offsets count from the bundle's first
# byte (section 4.3.7).
_LOCAL_FLAGS = 6
_LOCAL_EXTRA = 28
_LOCAL_NAME = 30
_UTF8 = 0x0800
# The end record of the central directory starts with these four bytes (section 4.3.16).
_END = b"PK\x05\x06"
_DIRECTORY_LENGTH = 12
_DIRECTORY_OFFSET = 16
# A ZIP64 field gives a header's offset in eight bytes when its entry holds 0xFFFFFFFF (4.5.3).
_ZIP64 = 0x0001
_ZIP64_MARK = 0xFFFFFFFF
# The end record fills a bundle's last 22 bytes and gives the number of entries at its byte 10. In
# the ZIP64 form, the ZIP64 end record of 56 bytes and a locator of 20 bytes come before it. That
# record gives the directory's length at its byte 40, and the locator gives where the record starts
# at its byte 8 (sections 4.3.14 and 4.3.15).
_END_RECORD = 22
_ENTRIES = 10
_COMMENT_LENGTH = 2
_LOCATOR = 20
_LOCATOR_RECORD = 8
_ZIP64_RECORD = 56
_ZIP64_DIRECTORY_LENGTH = 40
_NAMES = st.from_regex(r"records/20[0-9]{2}-0[1-9]-1[0-9]/[a-z0-9]{1,12}\.jsonl", fullmatch=True)


@given(st.dates())
def test_a_week_holds_its_day_and_starts_on_the_monday_before(day: dt.date) -> None:
    week = Week.of(day)
    assert week.monday.weekday() == 0
    assert dt.timedelta(0) <= day - week.monday < dt.timedelta(days=7)


@pytest.mark.parametrize(
    ("day", "monday"),
    [("2030-01-13", "2030-01-07"), ("2030-01-14", "2030-01-14"), ("2030-01-20", "2030-01-14")],
)
def test_sunday_closes_a_week_and_monday_opens_the_next(day: str, monday: str) -> None:
    assert Week.of(dt.date.fromisoformat(day)).monday.isoformat() == monday


def test_a_week_refuses_a_first_day_that_is_no_monday() -> None:
    with pytest.raises(ValueError, match="no Monday"):
        Week(dt.date(2030, 1, 8))


def test_a_bundle_hash_refuses_text_that_no_sha256_gives() -> None:
    with pytest.raises(ValueError, match="hexadecimal"):
        BundleHash("ABC")


@pytest.mark.parametrize(
    ("path", "placed"),
    [
        ("shared/records/2030-01-08/a.jsonl", ("shared", "2030-01-07")),
        ("org/coordinators/records/2030-01-14/a.jsonl", ("org/coordinators", "2030-01-14")),
        ("shared/bundles/2030-01-07-key.zip", None),
        ("shared/media/2030-01-08/a.jpg", None),
        ("shared/records/not-a-day/a.jsonl", None),
        ("records/2030-01-08/a.jsonl", None),
    ],
)
def test_a_file_belongs_to_the_week_of_its_upload_day(
    path: str, placed: tuple[str, str] | None
) -> None:
    found = week_of_path(path)
    assert (None if found is None else (found[0], found[1].monday.isoformat())) == placed


@given(st.dictionaries(_NAMES, st.binary(max_size=300), min_size=1, max_size=6))
def test_a_bundle_holds_each_file_unchanged_and_packs_to_the_same_bytes(
    files: dict[str, bytes],
) -> None:
    packed = pack(files)
    with open_bundle(packed) as bundle:
        taken = {name: take(bundle, name, len(content)) for name, content in files.items()}
    assert taken == files
    assert pack(dict(reversed(files.items()))) == packed


@given(st.binary(max_size=200))
def test_bytes_that_are_no_bundle_never_open(content: bytes) -> None:
    with pytest.raises(ValueError, match=r".+"):
        open_bundle(content)


def test_a_file_that_the_bundle_lacks_comes_from_the_store() -> None:
    with open_bundle(pack({_NAME: b"line"})) as bundle:
        taken = take(bundle, "records/2030-01-08/b.jsonl", 4)
    assert taken is None


@pytest.mark.parametrize(
    ("listed", "delivered"),
    [
        pytest.param(_ZEROS - 1, False, id="the store lists one byte less"),
        pytest.param(_ZEROS, True, id="the store lists the same length"),
        pytest.param(_ZEROS + 1, False, id="the store lists one byte more"),
    ],
)
def test_a_bundle_delivers_a_file_only_at_the_length_of_its_original(
    listed: int, *, delivered: bool
) -> None:
    # Zeros pack to a few kilobytes, as the files of a crafted bundle would.
    with open_bundle(pack({_NAME: bytes(_ZEROS)})) as bundle:
        taken = take(bundle, _NAME, listed)
    assert (taken == bytes(_ZEROS)) is delivered
    assert (taken is None) is not delivered


def _central(packed: bytes, offset: int, value: int, *, member: int = 0) -> bytes:
    """Write one field of a member's central entry: two bytes, or four for a size, CRC or offset.

    Args:
        packed: The bundle.
        offset: Where the field starts in the entry.
        value: The field's new value.
        member: The entry's place in the central directory, from 0.

    Returns:
        The changed bundle.
    """
    changed = bytearray(packed)
    start = changed.index(_CENTRAL)
    for _ in range(member):
        start = changed.index(_CENTRAL, start + 1)
    form = "<H" if offset in {_FLAGS, _METHOD, _EXTRA} else "<I"
    struct.pack_into(form, changed, start + offset, value)
    return bytes(changed)


def _local(packed: bytes, offset: int, form: str, value: int) -> bytes:
    """Write one field of the first member's local header."""
    changed = bytearray(packed)
    struct.pack_into(form, changed, offset, value)
    return bytes(changed)


def _stream(packed: bytes) -> tuple[int, bytes]:
    """Give where the first member's compressed bytes start, and those bytes."""
    # The compressed bytes follow the 30 bytes of the local header and the file's name.
    start = 30 + len(_NAME)
    (length,) = struct.unpack_from("<I", packed, packed.index(_CENTRAL) + _COMPRESSED)
    return start, packed[start : start + length]


def _wrong_checksum(packed: bytes) -> bytes:
    return _central(packed, _CRC, zlib.crc32(_LINES) ^ 1)


def _no_deflate_stream(packed: bytes) -> bytes:
    start, stream = _stream(packed)
    return packed[:start] + b"\xff" * len(stream) + packed[start + len(stream) :]


def _cut_stream_whose_checksum_matches(packed: bytes) -> bytes:
    # The member's compressed length shrinks to half its stream, and its checksum becomes that of
    # the bytes left, so zipfile ends the read early without an error.
    _, stream = _stream(packed)
    half = len(stream) // 2
    left = zlib.decompressobj(-zlib.MAX_WBITS).decompress(stream[:half])
    return _central(_central(packed, _COMPRESSED, half), _CRC, zlib.crc32(left))


def _bzip2(packed: bytes) -> bytes:
    # zipfile reads bzip2, and the deflated bytes make its decompressor raise OSError.
    return _central(packed, _METHOD, _BZIP2)


def _encrypted_flag(packed: bytes) -> bytes:
    return _central(packed, _FLAGS, _ENCRYPTED)


def _name_flagged_as_utf8_that_is_none(packed: bytes) -> bytes:
    # zipfile decodes a name flagged as UTF-8 before it compares the name with the entry's, and
    # a lone 0x93 starts no UTF-8 character, so the decoding raises UnicodeDecodeError.
    flagged = _local(packed, _LOCAL_FLAGS, "<H", _UTF8)
    return _local(flagged, _LOCAL_NAME, "<B", 0x93)


def _directory_one_byte_later(packed: bytes) -> bytes:
    # zipfile shifts every header by the gap between where the end record puts the central
    # directory and where it lies, so the first header moves to the offset -1, and the seek
    # there raises ValueError.
    changed = bytearray(packed)
    end = changed.rindex(_END) + _DIRECTORY_OFFSET
    (offset,) = struct.unpack_from("<I", changed, end)
    struct.pack_into("<I", changed, end, offset + 1)
    return bytes(changed)


def _extra_field_past_the_end(packed: bytes) -> bytes:
    # The first header's extra field runs 65,535 bytes, past the bundle's end, and the second
    # entry's header lies beyond that, so zipfile's check of overlapping entries passes. The read
    # of the first file then finds no bytes left and raises EOFError.
    past = _local(packed, _LOCAL_EXTRA, "<H", 0xFFFF)
    return _central(past, _HEADER, 0xFFFFFF00, member=1)


def _zip64_offset_beyond_memory(packed: bytes) -> bytes:
    # A ZIP64 field gives the first header's offset as 2**64 - 1, which no seek in memory can
    # reach, so the seek raises OverflowError. The central directory grows by the field's 12
    # bytes, and the end record gives its new length.
    field = struct.pack("<HHQ", _ZIP64, 8, 2**64 - 1)
    after_name = packed.index(_CENTRAL) + _NAME_START + len(_NAME)
    grown = packed[:after_name] + field + packed[after_name:]
    marked = _central(_central(grown, _EXTRA, len(field)), _HEADER, _ZIP64_MARK)
    changed = bytearray(marked)
    end = changed.rindex(_END) + _DIRECTORY_LENGTH
    (length,) = struct.unpack_from("<I", changed, end)
    struct.pack_into("<I", changed, end, length + len(field))
    return bytes(changed)


@pytest.mark.parametrize(
    "damage",
    [
        pytest.param(_wrong_checksum, id="a checksum of other bytes"),
        pytest.param(_no_deflate_stream, id="compressed bytes that are no deflate stream"),
        pytest.param(_cut_stream_whose_checksum_matches, id="a cut stream whose checksum matches"),
        pytest.param(_bzip2, id="a method that pack never writes"),
        pytest.param(_encrypted_flag, id="the flag of an encrypted file"),
        pytest.param(_name_flagged_as_utf8_that_is_none, id="a name flagged as UTF-8 that is none"),
        pytest.param(_directory_one_byte_later, id="a header before the bundle's start"),
        pytest.param(_extra_field_past_the_end, id="an extra field past the bundle's end"),
        pytest.param(_zip64_offset_beyond_memory, id="a ZIP64 offset beyond memory"),
    ],
)
def test_a_damaged_file_in_a_bundle_comes_from_the_store(damage: Callable[[bytes], bytes]) -> None:
    # A second member lets a crafted entry point its neighbour's header past the bundle's end.
    with open_bundle(damage(pack({_NAME: _LINES, _SECOND: _LINES}))) as bundle:
        taken = take(bundle, _NAME, len(_LINES))
    assert taken is None


# Names of any characters, so that a name of more bytes than characters shows. zipfile cuts a name
# at a null byte, and on Windows it turns a backslash into a slash, so names hold neither. UTF-8
# cannot write half of a surrogate pair, such as «\ud800», and zipfile fails on a name that holds
# one. No such name reaches ``pack``: the packing reads each name from a TEXT column of the module's
# file, and sqlite3 neither writes nor reads such a text there. The codec leaves these halves out.
_ANY_NAMES = st.text(
    st.characters(codec="utf-8", exclude_characters="\x00\\"), min_size=1, max_size=40
)


@given(st.dictionaries(_ANY_NAMES, st.binary(max_size=50), max_size=6))
def test_every_bundle_that_pack_writes_has_the_directory_of_its_own_names(
    files: dict[str, bytes],
) -> None:
    assert directory_fits(pack(files), list(files))


def _as_written(packed: bytes) -> bytes:
    return packed


def _add_at_end(packed: bytes, back: int, form: str, step: int) -> bytes:
    """Add ``step`` to the number that a bundle holds ``back`` bytes before its end."""
    changed = bytearray(packed)
    (value,) = struct.unpack_from(form, changed, len(changed) - back)
    struct.pack_into(form, changed, len(changed) - back, value + step)
    return bytes(changed)


def _directory_one_byte_longer(packed: bytes) -> bytes:
    return _add_at_end(packed, _END_RECORD - _DIRECTORY_LENGTH, "<I", 1)


def _one_entry_more(packed: bytes) -> bytes:
    return with_empty_entries(packed, 1)


def _an_archive_comment(packed: bytes) -> bytes:
    # The end record's last two bytes give the comment's length, and the comment follows them.
    return _add_at_end(packed, _COMMENT_LENGTH, "<H", 1) + b"x"


def _a_comment_length_with_no_comment(packed: bytes) -> bytes:
    # The last 22 bytes still hold the end record, which now gives a comment of one byte.
    return _add_at_end(packed, _COMMENT_LENGTH, "<H", 1)


def _no_end_record_signature(packed: bytes) -> bytes:
    # zipfile then looks further back for an end record, whose directory nobody checked.
    end = len(packed) - _END_RECORD
    return packed[:end] + bytes(len(_END)) + packed[end + len(_END) :]


def _zip64_end(packed: bytes) -> bytes:
    # The ZIP64 end record and its locator go before the end record as pack writes them from
    # 65,536 files, and they give the bundle's own directory.
    end = len(packed) - _END_RECORD
    entries, length, offset = struct.unpack_from("<HII", packed, end + _ENTRIES)
    record = struct.pack(
        "<4sQ2H2L4Q", b"PK\x06\x06", 44, 45, 45, 0, 0, entries, entries, length, offset
    )
    locator = struct.pack("<4sLQL", b"PK\x06\x07", 0, end, 1)
    return packed[:end] + record + locator + packed[end:]


@pytest.mark.parametrize(
    ("spoil", "fits"),
    [
        pytest.param(_as_written, True, id="the directory that pack writes"),
        pytest.param(_directory_one_byte_longer, False, id="a directory one byte longer"),
        pytest.param(_one_entry_more, False, id="one entry more"),
        pytest.param(_an_archive_comment, False, id="an archive comment"),
        pytest.param(_a_comment_length_with_no_comment, False, id="a comment's length, no comment"),
        pytest.param(_no_end_record_signature, False, id="an end record with no signature"),
        pytest.param(_zip64_end, False, id="a ZIP64 end before a small bundle's end record"),
    ],
)
def test_a_bundle_fits_only_the_directory_that_pack_writes_for_its_files(
    spoil: Callable[[bytes], bytes], *, fits: bool
) -> None:
    files = {_NAME: _LINES, _SECOND: _LINES}
    assert directory_fits(spoil(pack(files)), list(files)) is fits


def _zip64_directory_one_byte_longer(packed: bytes) -> bytes:
    back = _END_RECORD + _LOCATOR + _ZIP64_RECORD - _ZIP64_DIRECTORY_LENGTH
    return _add_at_end(packed, back, "<Q", 1)


def _locator_one_byte_earlier(packed: bytes) -> bytes:
    # zipfile reads the ZIP64 end record where the locator points.
    return _add_at_end(packed, _END_RECORD + _LOCATOR - _LOCATOR_RECORD, "<Q", -1)


@pytest.mark.parametrize(
    ("count", "spoil", "fits"),
    [
        pytest.param(65_536, _as_written, True, id="65,536 files in the ZIP64 form"),
        pytest.param(
            65_536, _zip64_directory_one_byte_longer, False, id="a ZIP64 directory one byte longer"
        ),
        pytest.param(65_536, _locator_one_byte_earlier, False, id="a locator one byte earlier"),
        pytest.param(65_535, _zip64_end, False, id="65,535 files with a ZIP64 end"),
    ],
)
def test_pack_writes_the_zip64_end_from_65_536_files_and_the_bound_holds_there(
    count: int, spoil: Callable[[bytes], bytes], *, fits: bool
) -> None:
    files = {f"records/2030-01-08/{number:05d}.jsonl": b"" for number in range(count)}
    assert directory_fits(spoil(pack(files)), list(files)) is fits


def test_a_stream_that_runs_on_past_its_file_inflates_no_further_than_the_file() -> None:
    # The member's header gives the file's length and checksum, while its stream runs on with
    # 64 MiB of zeros after the file. A stored ZIP holds the stream as it is, and the method then
    # becomes deflate.
    deflate = zlib.compressobj(9, zlib.DEFLATED, -zlib.MAX_WBITS)
    stream = deflate.compress(_LINES) + deflate.compress(bytes(_RUN_ON)) + deflate.flush()
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as stored:
        stored.writestr(_NAME, stream)
    crafted = _central(buffer.getvalue(), _METHOD, zipfile.ZIP_DEFLATED)
    crafted = _central(_central(crafted, _CRC, zlib.crc32(_LINES)), _SIZE, len(_LINES))
    with open_bundle(crafted) as bundle:
        tracemalloc.start()
        try:
            taken = take(bundle, _NAME, len(_LINES))
            _, peak = tracemalloc.get_traced_memory()
        finally:
            tracemalloc.stop()
    assert taken == _LINES
    # A read to the stream's end would hold the 64 MiB at once.
    assert peak < _RUN_ON // 64
