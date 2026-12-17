"""Tests of the walk through the segments of a JPEG that cuts its tags (QA-0, D-355).

The tests build each file from segments written by hand, so each one holds only the feature of the
format that it checks, such as a fill byte, which Pillow never writes.
"""

import pytest

from pacha.shared_kernel.jpeg import without_tag_segments

_START = b"\xff\xd8"
_END = b"\xff\xd9"


def _segment(marker: int, body: bytes) -> bytes:
    """Write a segment: its marker, the length that counts the length's own two bytes, its body."""
    return b"\xff" + bytes([marker]) + (len(body) + 2).to_bytes(2, "big") + body


_TAGS = _segment(0xE1, b"Exif\x00\x00invented tags")
_SCAN = _segment(0xDA, b"\x01") + b"invented pixels"


@pytest.mark.parametrize(
    ("content", "cut"),
    [
        (_START + b"\xff" + _TAGS + _SCAN, _START + _SCAN),
        (_START + b"\xff\x01" + _TAGS + _SCAN, _START + b"\xff\x01" + _SCAN),
        (_START + _TAGS + _END, _START + _END),
    ],
    ids=[
        "a fill byte before a marker goes",
        "a marker without a length stays",
        "the end of the image may close the file",
    ],
)
def test_a_jpeg_with_a_rare_feature_of_the_format_loses_only_its_tags(
    content: bytes, cut: bytes
) -> None:
    assert without_tag_segments(content) == cut


@pytest.mark.parametrize(
    "content",
    [b"\x00\x00" + _TAGS + _SCAN, _START + b"\x00" + _SCAN],
    ids=["no start of image", "a byte where a marker belongs"],
)
def test_bytes_that_break_the_order_of_a_jpeg_have_no_cut(content: bytes) -> None:
    assert without_tag_segments(content) is None
