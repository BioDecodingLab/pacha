"""The pure rules of M9: a brought photo loses its metadata, and which computer serves a take.

A brought photo, a phone's HEIC included, keeps its pixels and colours and loses EXIF, XMP, ICC,
GPS, comment and text blocks (UC-49 main-create.2, D-354). A take serves the computer that signed
it, and a coordinator's assignment every computer of its holder (UC-01 E5, UC-07 main.4). A
deleted person's computer serves nothing (UC-36 main-delete.2). Every person and key is invented.
"""

import io
import uuid

import pi_heif
import pytest
from hypothesis import given
from hypothesis import strategies as st
from PIL import Image, ImageCms, PngImagePlugin

from pacha.media.assignment_media import Take, removed_here, served_here
from pacha.media.local_copy import without_metadata
from pacha.shared_kernel.identifiers import BatchId, ComputerKeyId, PersonId
from tests.support.media import FakeComputers
from tests.support.media_samples import INVENTED_POSITION, heic, heic_with_lost_pixels, photo

IVO = PersonId(uuid.UUID(int=8101))
COORDINATOR = PersonId(uuid.UUID(int=8102))
HERE, ELSEWHERE = ComputerKeyId("a" * 64), ComputerKeyId("b" * 64)
GPS_IFD = 0x8825
ORIENTATION = 274


def _jpeg(width: int, height: int, *, gps: bool, turned: bool = False) -> bytes:
    exif = Image.Exif()
    exif[0x010F] = "Invented camera"
    if gps:
        exif[GPS_IFD] = {1: "S", 2: (0.0, 12.0, 30.0)}
    if turned:
        exif[ORIENTATION] = 6
    output = io.BytesIO()
    Image.new("RGB", (width, height), (40, 90, 60)).save(output, format="JPEG", exif=exif)
    return output.getvalue()


def _opened(content: bytes) -> Image.Image:
    image = Image.open(io.BytesIO(content))
    image.load()
    return image


@given(
    width=st.integers(min_value=1, max_value=48),
    height=st.integers(min_value=1, max_value=48),
    gps=st.booleans(),
)
def test_a_jpeg_keeps_its_size_and_format_and_loses_every_exif_tag(
    width: int, height: int, *, gps: bool
) -> None:
    photo = without_metadata(_jpeg(width, height, gps=gps))

    assert photo is not None
    with _opened(photo) as kept:
        assert (kept.format, kept.size) == ("JPEG", (width, height))
        assert not dict(kept.getexif())


def test_a_turned_jpeg_is_turned_upright_before_its_exif_goes() -> None:
    photo = without_metadata(_jpeg(30, 20, gps=True, turned=True))

    assert photo is not None
    with _opened(photo) as kept:
        assert kept.size == (20, 30)
        assert not dict(kept.getexif())


def test_a_png_keeps_its_pixels_and_loses_its_text_blocks() -> None:
    text = PngImagePlugin.PngInfo()
    text.add_text("Location", "an invented place")
    output = io.BytesIO()
    Image.new("RGB", (6, 4), (200, 10, 10)).save(output, format="PNG", pnginfo=text)

    photo = without_metadata(output.getvalue())

    assert photo is not None
    with _opened(photo) as kept:
        assert kept.format == "PNG"
        assert "Location" not in kept.info
        assert kept.getpixel((0, 0)) == (200, 10, 10)


@pytest.mark.parametrize("turned", [False, True])
def test_a_jpeg_loses_its_comment_its_xmp_packet_and_its_icc_profile(*, turned: bool) -> None:
    exif = Image.Exif()
    if turned:
        exif[ORIENTATION] = 6
    profile = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
    output = io.BytesIO()
    Image.new("RGB", (8, 6), (40, 90, 60)).save(
        output,
        format="JPEG",
        exif=exif,
        comment=b"GPS -10.5 -75.25",
        xmp=b"<x:xmpmeta>GPSLatitude 10,30S</x:xmpmeta>",
        icc_profile=profile,
    )
    original = output.getvalue()

    photo_kept = without_metadata(original)

    assert photo_kept is not None
    # Every ICC profile carries the signature «acsp» at its byte 36.
    for block in (b"GPS -10.5", b"GPSLatitude", b"acsp"):
        assert block in original
        assert block not in photo_kept
    with _opened(photo_kept) as kept:
        assert kept.size == ((6, 8) if turned else (8, 6))
        assert not {"comment", "xmp", "icc_profile", "exif"} & set(kept.info)


@pytest.mark.parametrize(
    ("transparent", "colour"), [(False, (200, 10, 10)), (True, (200, 10, 10, 0))]
)
def test_a_palette_png_keeps_the_colours_of_its_palette(
    *, transparent: bool, colour: tuple[int, ...]
) -> None:
    palette = Image.new("P", (6, 4), 0)
    palette.putpalette([200, 10, 10, 0, 0, 0])
    output = io.BytesIO()
    if transparent:
        palette.save(output, format="PNG", transparency=0)
    else:
        palette.save(output, format="PNG")

    photo_kept = without_metadata(output.getvalue())

    assert photo_kept is not None
    with _opened(photo_kept) as kept:
        assert kept.getpixel((0, 0)) == colour


def test_a_heic_photo_keeps_its_decoded_pixels_as_a_png_without_its_gps() -> None:
    original = heic(size=(16, 16), position=INVENTED_POSITION)
    decoded = pi_heif.open_heif(io.BytesIO(original)).to_pillow()
    assert GPS_IFD in decoded.getexif()

    photo_kept = without_metadata(original)

    assert photo_kept is not None
    with _opened(photo_kept) as kept:
        assert (kept.format, kept.size) == ("PNG", (16, 16))
        assert not dict(kept.getexif())
        assert kept.tobytes() == decoded.tobytes()


def test_a_turned_webp_is_turned_upright_as_a_png() -> None:
    tags = Image.Exif()
    tags[ORIENTATION] = 6

    photo_kept = without_metadata(photo("WEBP", tags=tags, size=(30, 20)))

    assert photo_kept is not None
    with _opened(photo_kept) as kept:
        assert (kept.format, kept.size) == ("PNG", (20, 30))
        assert not dict(kept.getexif())


@pytest.mark.parametrize(
    "content", [b"", b"not a photo", b"\xff\xd8\xff\xe0 cut", heic_with_lost_pixels()]
)
def test_bytes_that_no_library_decodes_give_nothing_to_keep(content: bytes) -> None:
    assert without_metadata(content) is None


def _take(signed_by: ComputerKeyId) -> Take:
    return Take(BatchId(uuid.UUID(int=8103)), IVO, signed_by)


@pytest.mark.parametrize(
    ("signed_by", "person", "signer", "served"),
    [
        # His take serves the computer that signed it, and no other of his computers.
        (HERE, IVO, IVO, True),
        (ELSEWHERE, IVO, IVO, False),
        # A coordinator's assignment serves his computers and never hers.
        (ELSEWHERE, IVO, COORDINATOR, True),
        (HERE, COORDINATOR, COORDINATOR, False),
        # Until the signing key's registration arrives, the record counts as a take.
        (HERE, None, None, True),
        (ELSEWHERE, IVO, None, False),
        # A computer whose own key is unknown serves only what it signed.
        (ELSEWHERE, None, COORDINATOR, False),
    ],
)
def test_which_computer_prepares_a_take_or_an_assignment(
    signed_by: ComputerKeyId, person: PersonId | None, signer: PersonId | None, *, served: bool
) -> None:
    assert served_here(_take(signed_by), HERE, person, signer) is served


@pytest.mark.parametrize(
    ("people", "removed", "expected"),
    [
        # Her removal has arrived, so her computer serves nothing more.
        ({HERE: IVO}, {IVO}, True),
        # Another person's removal leaves this computer as it was.
        ({HERE: IVO}, {COORDINATOR}, False),
        # Until this computer's registration arrives, its key names nobody to remove.
        ({ELSEWHERE: IVO}, {IVO}, False),
    ],
)
def test_a_computer_counts_as_removed_once_its_own_person_s_removal_arrives(
    people: dict[ComputerKeyId, PersonId], removed: set[PersonId], *, expected: bool
) -> None:
    computers = FakeComputers(people=people, removed=removed)

    assert removed_here(computers, HERE) is expected
