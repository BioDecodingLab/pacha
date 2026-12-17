"""Tests of the cut that takes the tags, and the GPS block with them, off a still (QA-0, D-355)."""

import io
from collections.abc import Callable

import pi_heif
import pillow_heif
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from PIL import Image

from pacha.publication.gps import UnreadableStillError, holds_gps, without_tags
from tests.support import media_samples as samples
from tests.support.heic_boxes import Head, Heic, Shape, heic

_XMP_HEAD = b"http://ns.adobe.com/xap/1.0/\x00"


@pytest.fixture(autouse=True)
def pillow_without_the_heif_opener(monkeypatch: pytest.MonkeyPatch) -> None:
    """Leave Pillow unable to open a HEIC photo, as it is in the core, which never registers it.

    The models worker registers the opener when its module loads, and the test session loads that
    module, so Pillow would read every HEIC and ``holds_gps`` would never take the path through
    pi-heif that it takes in the core (D-1048). Pillow loads its plugins on first use and appends
    them to the list that this fixture replaces, so every plugin loads before the replacement.
    """
    Image.init()
    monkeypatch.setattr(Image, "ID", [name for name in Image.ID if name != "HEIF"])


def _pixels(content: bytes) -> bytes:
    """Decode a JPEG or a HEIC photo to its pixels, which a cut must leave as they were."""
    try:
        return Image.open(io.BytesIO(content)).tobytes()
    except OSError:
        return pi_heif.open_heif(io.BytesIO(content)).to_pillow().tobytes()


def _with_xmp(jpeg: bytes, packet: bytes) -> bytes:
    """Put an XMP packet in a segment of its own right after the start of a JPEG."""
    body = _XMP_HEAD + packet
    return jpeg[:2] + b"\xff\xe1" + (len(body) + 2).to_bytes(2, "big") + body + jpeg[2:]


def test_a_jpeg_with_a_position_holds_gps_and_loses_it_with_its_tags() -> None:
    photo = samples.photo("JPEG", tags=samples.exif(position=samples.INVENTED_POSITION))

    cut = without_tags(photo)

    assert holds_gps(photo)
    assert cut is not None
    assert not holds_gps(cut)


def test_a_jpeg_keeps_every_pixel_when_its_tags_go() -> None:
    photo = samples.photo("JPEG", tags=samples.exif(position=samples.INVENTED_POSITION))

    cut = without_tags(photo)

    assert cut is not None
    assert len(cut) < len(photo)
    assert _pixels(cut) == _pixels(photo)


def test_a_heic_with_a_position_holds_gps_and_loses_it_with_its_tags() -> None:
    photo = samples.heic(position=samples.INVENTED_POSITION)

    cut = without_tags(photo)

    assert holds_gps(photo)
    assert cut is not None
    assert not holds_gps(cut)


def test_a_heic_keeps_its_length_and_every_pixel_when_its_tags_go() -> None:
    photo = samples.heic(position=samples.INVENTED_POSITION)

    cut = without_tags(photo)

    assert cut is not None
    assert len(cut) == len(photo)
    assert _pixels(cut) == _pixels(photo)
    assert pi_heif.open_heif(io.BytesIO(cut)).info.get("exif") is not None


@pytest.mark.parametrize(
    "make", [lambda: samples.photo("JPEG"), samples.heic], ids=["JPEG", "HEIC"]
)
def test_a_still_with_no_position_holds_no_gps(make: Callable[[], bytes]) -> None:
    assert not holds_gps(make())


@pytest.mark.parametrize("word", [b"GPSLatitude", b"GPSLongitude"])
def test_a_position_in_an_xmp_packet_counts_as_gps_and_goes_with_the_jpeg_segment(
    word: bytes,
) -> None:
    photo = _with_xmp(samples.photo("JPEG"), b"<x:xmpmeta exif:" + word + b"='10,30N'/>")

    cut = without_tags(photo)

    assert holds_gps(photo)
    assert cut is not None
    assert not holds_gps(cut)


def test_a_format_without_a_cut_gives_none_and_still_tells_its_gps() -> None:
    photo = samples.photo("PNG", tags=samples.exif(position=samples.INVENTED_POSITION))

    assert without_tags(photo) is None
    assert holds_gps(photo)
    assert not holds_gps(samples.photo("PNG"))


def test_a_heic_without_an_exif_item_has_no_cut() -> None:
    buffer = io.BytesIO()
    pillow_heif.from_pillow(Image.effect_noise((64, 48), 40).convert("RGB")).save(
        buffer, format="HEIF", enc_params=samples.HEIC_ENCODER_SETTINGS
    )

    assert without_tags(buffer.getvalue()) is None


@pytest.mark.parametrize(
    "broken",
    [
        b"",
        b"junk",
        b"\xff\xd8\xff\xe1\x7f\xff",
        b"\xff\xd8\x00",
        b"\x00\x00\x00\x10ftypheic\x00\x00\x00\x00",
        b"\x00\x00\x00\x18ftypheic\x00\x00\x00\x00mif1heic\x00\x00\x00\x08meta",
    ],
    ids=["empty", "text", "segment past the end", "no marker", "no meta box", "empty meta box"],
)
def test_bytes_that_are_no_well_formed_file_have_no_cut(broken: bytes) -> None:
    assert without_tags(broken) is None


def test_a_heic_cut_off_inside_its_boxes_has_no_cut() -> None:
    photo = samples.heic(position=samples.INVENTED_POSITION)

    assert without_tags(photo[:80]) is None


@pytest.mark.parametrize("broken", [b"", b"junk", b"\xff\xd8\xff"])
def test_bytes_that_no_reader_opens_raise_when_asked_for_their_gps(broken: bytes) -> None:
    with pytest.raises(UnreadableStillError):
        holds_gps(broken)


def _assert_emptied(built: Heic, cut: bytes | None) -> None:
    """Check that the cut emptied the EXIF item's bytes and no other byte of the file."""
    assert cut is not None
    start, end = built.start, built.start + built.length
    assert len(cut) == len(built.content)
    assert cut[:start] == built.content[:start]
    assert cut[end:] == built.content[end:]
    assert cut[start : start + 4] == bytes(4)
    assert cut[start + 4 : start + 6] == b"MM"
    assert b"\xaa" not in cut[start:end]


_SHAPES = {
    "version 0 of every box": Shape(),
    "iloc 1": Shape(iloc=1),
    "iloc 1 with an index of four bytes": Shape(iloc=1, index_size=4),
    "iloc 1 with the reserved bits of its method set": Shape(iloc=1, method=0xFFF0),
    "iloc 2 with counts of four bytes": Shape(iloc=2),
    "iloc 2 with an index of eight bytes": Shape(iloc=2, index_size=8),
    "iloc 0 with a reserved number where 1 and 2 state the index": Shape(index_size=5),
    "iinf 1 with a count of four bytes": Shape(iinf=1),
    "infe 3 with an identifier of four bytes": Shape(infe=3),
    "iloc 2 and infe 3 with an identifier above 65535": Shape(iloc=2, infe=3, item=70_000),
    "a base offset of four bytes": Shape(base_size=4),
    "a base offset of eight bytes": Shape(base_size=8),
    "an offset of eight bytes and a length of two": Shape(offset_size=8, length_size=2),
    "boxes with a size of eight bytes": Shape(heads=Head.LARGE),
    "boxes that run to the end of the file": Shape(heads=Head.TO_END),
    "an item that ends the file": Shape(data_last=True),
    "an item that ends the file, in boxes with a size of eight bytes": Shape(
        data_last=True, heads=Head.LARGE
    ),
}


@pytest.mark.parametrize("shape", _SHAPES.values(), ids=_SHAPES.keys())
def test_the_exif_item_is_emptied_in_place_whatever_the_shape_of_the_boxes_that_place_it(
    shape: Shape,
) -> None:
    built = heic(shape)

    _assert_emptied(built, without_tags(built.content))


def test_an_exif_item_too_short_for_an_empty_block_has_no_cut() -> None:
    assert without_tags(heic(length=17).content) is None
    _assert_emptied(heic(length=18), without_tags(heic(length=18).content))


@pytest.mark.parametrize(
    "built",
    [
        heic(pieces=2),
        heic(Shape(iloc=1, method=1)),
        heic(Shape(iloc=1, method=0xFFF1)),
        heic(Shape(iloc=2, method=2)),
        heic(Shape(placed=3)),
        heic(Shape(infe=0)),
        heic(Shape(infe=1)),
        heic(claim=10_000),
        heic(Shape(exif_type=b"hvc1", placed=0)),
    ],
    ids=[
        "two pieces",
        "data outside the file",
        "data outside the file, reserved bits set",
        "data in another item",
        "an item that iloc does not place",
        "entries of iinf version 0 name no type",
        "entries of iinf version 1 name no type",
        "an extent past the end of the file",
        "no item of type Exif",
    ],
)
def test_an_exif_item_that_the_reader_cannot_place_in_one_piece_inside_the_file_has_no_cut(
    built: Heic,
) -> None:
    assert without_tags(built.content) is None


@pytest.mark.parametrize("kind", [b"meta", b"iinf", b"iloc"])
def test_a_container_that_lacks_a_box_that_the_reader_needs_has_no_cut(kind: bytes) -> None:
    assert without_tags(heic().content.replace(kind, b"skip")) is None


def test_an_iloc_box_that_lists_more_items_than_the_file_holds_has_no_cut() -> None:
    built = heic(Shape(placed=3))
    # The count of items follows the type, the version and the flags, and the widths of the box.
    at = built.content.index(b"iloc") + 4 + 4 + 2
    broken = built.content[:at] + (3).to_bytes(2, "big") + built.content[at + 2 :]

    assert without_tags(broken) is None


def test_a_box_of_iinf_with_no_size_ends_the_search_instead_of_looping() -> None:
    built = heic()
    # The first box of iinf follows its type, its version and flags, and its count of items.
    at = built.content.index(b"iinf") + 4 + 4 + 2
    broken = built.content[:at] + bytes(4) + built.content[at + 4 :]

    assert without_tags(broken) is None


def test_an_entry_of_iinf_that_claims_more_bytes_than_iinf_holds_names_no_item() -> None:
    built = heic()
    # The last entry is the one of the EXIF item. Its size comes 16 bytes before its type.
    at = built.content.rindex(b"Exif") - 16
    broken = built.content[:at] + (0x10000).to_bytes(4, "big") + built.content[at + 4 :]

    assert without_tags(broken) is None


def test_a_box_that_claims_more_bytes_than_the_file_holds_has_no_cut() -> None:
    built = heic()
    at = built.content.index(b"meta") - 4
    claimed = int.from_bytes(built.content[at : at + 4], "big") + 1_000
    broken = built.content[:at] + claimed.to_bytes(4, "big") + built.content[at + 4 :]

    assert without_tags(broken) is None


def test_a_box_shorter_than_its_own_head_ends_the_search_for_the_boxes_that_follow_it() -> None:
    built = heic()
    meta = built.content.index(b"meta") - 4
    # Four bytes of size 4, then the true box: a reader that stepped four bytes would find it.
    broken = built.content[:meta] + b"\x00\x00\x00\x04" + built.content[meta:]

    assert without_tags(broken) is None


def test_a_box_that_is_no_more_than_its_head_is_a_box_and_the_search_goes_on() -> None:
    built = heic()
    meta = built.content.index(b"meta") - 4
    empty = (8).to_bytes(4, "big") + b"free"
    large_empty = (1).to_bytes(4, "big") + b"free" + (16).to_bytes(8, "big")

    for head in (empty, large_empty):
        content = built.content[:meta] + head + built.content[meta:]
        # The empty box lies after the item's bytes, so it moves them by nothing.
        _assert_emptied(Heic(content, built.start, built.length), without_tags(content))


_DEGREES = st.tuples(
    st.integers(0, 89).map(float), st.integers(0, 59).map(float), st.integers(0, 59).map(float)
)


@settings(max_examples=25)
@given(latitude=_DEGREES, longitude=_DEGREES, format_name=st.sampled_from(["JPEG", "HEIC"]))
def test_no_position_survives_the_cut_of_a_jpeg_or_a_heic(
    latitude: tuple[float, float, float], longitude: tuple[float, float, float], format_name: str
) -> None:
    position = (latitude, longitude)
    photo = (
        samples.heic(position=position)
        if format_name == "HEIC"
        else samples.photo("JPEG", tags=samples.exif(position=position))
    )

    cut = without_tags(photo)

    assert cut is not None
    assert not holds_gps(cut)
