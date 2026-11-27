"""Unit tests of the decoding check of the media that the annotation screen shows (UC-02 E1.1)."""

import io

from PIL import Image

from pacha.media.wait_rows import decodes
from pacha.shared_kernel.enumerations import MediaKind


def _box(kind: bytes, payload: bytes) -> bytes:
    return (8 + len(payload)).to_bytes(4, "big") + kind + payload


def _clip(*, with_index: bool) -> bytes:
    head = _box(b"ftyp", b"isom") + _box(b"mdat", b"frames")
    return head + _box(b"moov", b"index") if with_index else head


def _still() -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (4, 4)).save(buffer, format="JPEG")
    return buffer.getvalue()


def test_a_whole_clip_opens() -> None:
    assert decodes(_clip(with_index=True), MediaKind.CLIP)


def test_a_clip_whose_camera_never_wrote_its_index_does_not_open() -> None:
    assert not decodes(_clip(with_index=False), MediaKind.CLIP)


def test_a_whole_still_opens_and_a_cut_one_does_not() -> None:
    still = _still()

    assert decodes(still, MediaKind.STILL)
    assert not decodes(still[:20], MediaKind.STILL)


def test_an_empty_file_does_not_open() -> None:
    assert not decodes(b"", MediaKind.STILL)
