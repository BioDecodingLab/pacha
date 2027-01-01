"""Integration test: CardFolder reads a card that holds one invented sample of every format.

D-1048 names the formats that Media reads: JPEG, PNG, TIFF, BMP, WebP and HEIC photos, and MP4,
AVI, MOV, MKV, MTS, WMV and 3GP clips. The card goes through the real Pillow, pillow-heif, PyAV
and Rust digests, from the test's own folder.
"""

import datetime as dt
import hashlib
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Final

import pytest

from pacha.media.adapters import CardFolder
from pacha.media.card_files import CameraTags, CardFile
from pacha.shared_kernel.enumerations import FileProblem, MediaKind
from tests.support import media_samples as samples

TIME: Final = dt.datetime.fromisoformat("2025-05-16T14:11:02")
ONE_SECOND: Final = dt.timedelta(seconds=1)
FULL_TAGS: Final = CameraTags(
    make=samples.MAKE, model=samples.MODEL, serial_number=samples.SERIAL_NUMBER
)
# TIFF keeps only the first block of tags, and MOV has no tag for the serial number.
MAKE_AND_MODEL: Final = CameraTags(make=samples.MAKE, model=samples.MODEL)
NO_TAGS: Final = CameraTags()


@dataclass(frozen=True)
class Expected:
    """What the reading of one sample must hold."""

    kind: MediaKind
    time: dt.datetime | None
    duration: dt.timedelta | None
    camera: CameraTags


def _card() -> dict[str, tuple[bytes, Expected]]:
    still = Expected(MediaKind.STILL, TIME, None, FULL_TAGS)
    clip = Expected(MediaKind.CLIP, TIME, ONE_SECOND, NO_TAGS)
    return {
        "DCIM/100MEDIA/IMG_0001.JPG": (samples.photo("JPEG"), still),
        "DCIM/100MEDIA/IMG_0002.PNG": (samples.photo("PNG"), still),
        "DCIM/100MEDIA/IMG_0003.TIF": (
            samples.photo("TIFF"),
            Expected(MediaKind.STILL, TIME, None, MAKE_AND_MODEL),
        ),
        # BMP holds no EXIF block, so its photos carry no camera time.
        "DCIM/100MEDIA/IMG_0004.BMP": (
            samples.photo("BMP"),
            Expected(MediaKind.STILL, None, None, NO_TAGS),
        ),
        "DCIM/100MEDIA/IMG_0005.WEBP": (samples.photo("WEBP"), still),
        "DCIM/100MEDIA/IMG_0006.HEIC": (samples.heic(), still),
        "DCIM/100MEDIA/CLIP_0007.MP4": (samples.clip("mp4", "mpeg4"), clip),
        "DCIM/100MEDIA/CLIP_0008.MOV": (
            samples.clip(
                "mov",
                "mpeg4",
                tags={"creation_time": samples.CLIP_TIME, "make": "ACME", "model": "TR-1"},
            ),
            Expected(MediaKind.CLIP, TIME, ONE_SECOND, MAKE_AND_MODEL),
        ),
        "DCIM/100MEDIA/CLIP_0009.MKV": (samples.clip("matroska", "mpeg4"), clip),
        # FFmpeg writes an AVI's time as its creation date, which the reader takes in its place.
        "DCIM/100MEDIA/CLIP_0010.AVI": (
            samples.clip("avi", "mpeg4", tags={"date": "2025-05-16 14:11:02"}),
            clip,
        ),
        # An MPEG transport stream holds no start time that FFmpeg reads.
        "PRIVATE/AVCHD/STREAM/00011.MTS": (
            samples.clip("mpegts", "mpeg2video"),
            Expected(MediaKind.CLIP, None, ONE_SECOND, NO_TAGS),
        ),
        "DCIM/100MEDIA/CLIP_0012.WMV": (samples.clip("asf", "wmv2"), clip),
        "DCIM/100MEDIA/CLIP_0013.3GP": (samples.clip("3gp", "h263", size=(176, 144)), clip),
    }


@pytest.fixture
def read_card(tmp_path: Path) -> tuple[dict[str, tuple[bytes, Expected]], dict[str, CardFile]]:
    card = _card()
    folder = tmp_path / "CAM03_R4"
    for file, (content, _) in card.items():
        path = folder / file
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
    files = CardFolder().files(str(folder)).files
    return card, {file.file: file for file in files}


def test_every_format_of_the_card_is_read(
    read_card: tuple[dict[str, tuple[bytes, Expected]], dict[str, CardFile]],
) -> None:
    card, files = read_card

    assert sorted(files) == sorted(card)


@pytest.mark.parametrize("file", sorted(_card()))
def test_each_sample_shows_its_kind_time_length_and_camera(
    read_card: tuple[dict[str, tuple[bytes, Expected]], dict[str, CardFile]], file: str
) -> None:
    card, files = read_card
    content, expected = card[file]

    reading = files[file].reading

    assert (reading.kind, reading.time, reading.camera) == (
        expected.kind,
        expected.time,
        expected.camera,
    )
    assert reading.duration == expected.duration
    assert reading.unreadable is None
    assert not reading.carries_gps
    assert files[file].fingerprint == hashlib.sha256(content).hexdigest()


def test_a_sample_without_a_time_shows_the_problem_that_asks_the_coordinator(
    read_card: tuple[dict[str, tuple[bytes, Expected]], dict[str, CardFile]],
) -> None:
    _, files = read_card

    without_time = sorted(file for file, read in files.items() if read.problem is not None)

    assert without_time == ["DCIM/100MEDIA/IMG_0004.BMP", "PRIVATE/AVCHD/STREAM/00011.MTS"]
    assert {files[file].problem for file in without_time} == {FileProblem.NO_READABLE_TIME}


def test_a_file_keeps_the_time_of_its_file_system_in_local_time(tmp_path: Path) -> None:
    folder = tmp_path / "CAM03_R4"
    folder.mkdir()
    path = folder / "IMG_0004.BMP"
    path.write_bytes(samples.photo("BMP"))
    instant = dt.datetime(2025, 5, 20, 9, 30, tzinfo=dt.UTC)
    os.utime(path, (instant.timestamp(), instant.timestamp()))

    [file] = CardFolder().files(str(folder)).files

    assert file.file_system_time == instant.astimezone().replace(tzinfo=None)
