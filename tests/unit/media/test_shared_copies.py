"""The shared copy of a photo: the same photo without its tags (QA-0, D-355, D-881)."""

import hashlib
import io

import pytest
from hypothesis import given
from hypothesis import strategies as st
from PIL import Image

from pacha.media.shared_copies import shared_copy_fingerprint, shared_copy_of
from tests.support.media_samples import INVENTED_POSITION, exif, photo


def gps_photo() -> bytes:
    """Make an invented JPEG that carries a GPS position."""
    return photo("JPEG", tags=exif(position=INVENTED_POSITION))


def test_the_copy_of_a_photo_holds_no_tag() -> None:
    copy = shared_copy_of(gps_photo())

    assert copy is not None
    assert b"Exif" not in copy
    assert not Image.open(io.BytesIO(copy)).getexif()


def test_the_copy_keeps_every_pixel_of_the_original() -> None:
    original = gps_photo()
    copy = shared_copy_of(original)

    assert copy is not None
    assert Image.open(io.BytesIO(copy)).tobytes() == Image.open(io.BytesIO(original)).tobytes()


def test_the_copy_of_a_photo_without_tags_is_the_photo() -> None:
    plain = photo("JPEG", tags=Image.Exif())
    copy = shared_copy_of(plain)

    assert copy is not None
    assert Image.open(io.BytesIO(copy)).tobytes() == Image.open(io.BytesIO(plain)).tobytes()


def test_the_fingerprint_is_the_sha256_of_the_copy() -> None:
    original = gps_photo()
    copy = shared_copy_of(original)

    assert copy is not None
    assert shared_copy_fingerprint(original) == hashlib.sha256(copy).hexdigest()


@pytest.mark.parametrize("format_name", ["PNG", "WEBP", "TIFF"])
def test_a_format_other_than_jpeg_has_no_shared_copy_yet(format_name: str) -> None:
    assert shared_copy_of(photo(format_name)) is None


@pytest.mark.parametrize(
    "content",
    [b"", b"\xff\xd8", b"\xff\xd8\xff\xe1\x00", b"\xff\xd8\xff\xe1\xff\xff", b"\xff\xd8\x00"],
)
def test_a_cut_or_broken_jpeg_has_no_shared_copy(content: bytes) -> None:
    assert shared_copy_of(content) is None


@given(st.binary(max_size=200))
def test_no_input_makes_the_rule_fail(content: bytes) -> None:
    copy = shared_copy_of(b"\xff\xd8" + content)

    assert copy is None or copy.startswith(b"\xff\xd8")


def test_the_rule_is_idempotent() -> None:
    once = shared_copy_of(gps_photo())

    assert once is not None
    assert shared_copy_of(once) == once
