"""Unit tests of each reader with its boundary cases, and property tests of the rules they parse.

Each reader takes a file's bytes in memory, so these tests need no card folder. The boundary
cases come from UC-14: a file without a readable time (E5), a file that cannot be read (E6) and
a clip without a length, whose firing has no known end (D-260).
"""

import datetime as dt
from collections.abc import Iterator
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path

import av
import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.media.card_files import CameraTags
from pacha.media.readers import (
    HEIF_READER,
    PILLOW_READER,
    PYAV_READER,
    FileReader,
    clip_length,
    clip_time,
    ends_before_last_frame,
    exif_time,
    has_position,
    iso_6709_has_position,
    iso_media_ends_early,
    reader_for,
    tag_text,
)
from pacha.shared_kernel.enumerations import MediaKind, UnreadableReason
from tests.support import media_samples as samples

TIME = dt.datetime.fromisoformat("2025-05-16T14:11:02")
EDITED = "2025:06:01 09:00:00"
"""A DateTime that a photo program wrote when it edited the file, after the camera's time."""
EDITED_TIME = dt.datetime.fromisoformat("2025-06-01T09:00:00")
# Camera clocks keep no time zone, so Hypothesis draws times without one.
CAMERA_TIMES = st.datetimes(
    min_value=dt.datetime.fromisoformat("1980-01-01"),
    max_value=dt.datetime.fromisoformat("2099-12-31"),
)


@pytest.mark.parametrize("format_name", ["JPEG", "PNG", "TIFF", "WEBP"])
def test_pillow_reads_the_time_and_the_camera_of_a_photo(format_name: str) -> None:
    reading = PILLOW_READER.read(samples.photo(format_name))

    assert (reading.kind, reading.time, reading.unreadable) == (MediaKind.STILL, TIME, None)
    assert (reading.camera.make, reading.camera.model) == (samples.MAKE, samples.MODEL)


def test_pillow_reads_no_time_from_a_photo_without_one() -> None:
    reading = PILLOW_READER.read(samples.photo("JPEG", tags=samples.exif(time=None)))

    assert reading.time is None
    assert reading.unreadable is None


def test_pillow_reads_no_time_from_a_clock_that_was_never_set() -> None:
    reading = PILLOW_READER.read(
        samples.photo("JPEG", tags=samples.exif(time="0000:00:00 00:00:00"))
    )

    assert reading.time is None


def test_pillow_marks_a_photo_cut_short_unreadable_and_keeps_its_time() -> None:
    content = samples.photo("JPEG", size=(640, 480))

    reading = PILLOW_READER.read(content[: len(content) // 2])

    assert (reading.kind, reading.unreadable) == (MediaKind.STILL, UnreadableReason.FORMAT_NOT_READ)
    assert reading.time == TIME


def test_pillow_marks_bytes_that_are_no_photo_unreadable() -> None:
    reading = PILLOW_READER.read(b"not a photo")

    assert reading.unreadable is UnreadableReason.FORMAT_NOT_READ
    assert reading.time is None


def test_a_gps_block_with_a_position_marks_the_photo() -> None:
    reading = PILLOW_READER.read(
        samples.photo("JPEG", tags=samples.exif(position=samples.INVENTED_POSITION))
    )

    assert reading.carries_gps


def test_a_gps_block_of_zeros_holds_no_position() -> None:
    reading = PILLOW_READER.read(
        samples.photo("JPEG", tags=samples.exif(position=samples.ZERO_POSITION))
    )

    assert not reading.carries_gps


def test_pillow_reads_the_original_time_and_not_the_time_of_the_last_edit() -> None:
    reading = PILLOW_READER.read(samples.photo("JPEG", tags=samples.exif(file_time=EDITED)))

    assert reading.time == TIME


def test_pillow_reads_a_burst_photo_with_its_fraction_of_a_second() -> None:
    reading = PILLOW_READER.read(samples.photo("JPEG", tags=samples.exif(sub_seconds="37")))

    assert reading.time == TIME.replace(microsecond=370_000)


def test_pillow_reads_the_digitized_time_of_a_photo_without_an_original_one() -> None:
    tags = samples.exif(time=None, file_time=EDITED, digitized=samples.PHOTO_TIME)
    content = samples.photo("JPEG", tags=tags)

    reading = PILLOW_READER.read(content)

    assert reading.time == TIME


def test_pillow_reads_the_file_s_time_when_the_camera_wrote_no_other() -> None:
    reading = PILLOW_READER.read(
        samples.photo("JPEG", tags=samples.exif(time=None, file_time=EDITED))
    )

    assert reading.time == EDITED_TIME


def _damage_exif(content: bytes) -> bytes:
    # A TIFF header that names no byte order makes the whole EXIF block unreadable.
    assert b"MM\x00*" in content
    return content.replace(b"MM\x00*", b"MM\x00\x00", 1)


@pytest.mark.parametrize(
    ("reader", "content"),
    [(PILLOW_READER, samples.photo("WEBP")), (HEIF_READER, samples.heic())],
    ids=["webp", "heic"],
)
def test_a_photo_with_a_damaged_exif_block_shows_without_its_tags(
    reader: FileReader, content: bytes
) -> None:
    reading = reader.read(_damage_exif(content))

    assert (reading.kind, reading.time, reading.unreadable) == (MediaKind.STILL, None, None)
    assert reading.camera == CameraTags()


def test_heif_reads_the_time_and_the_camera_of_a_phone_photo() -> None:
    reading = HEIF_READER.read(samples.heic())

    assert (reading.kind, reading.time, reading.unreadable) == (MediaKind.STILL, TIME, None)
    assert reading.camera.serial_number == samples.SERIAL_NUMBER


def test_heif_reads_no_time_from_a_photo_without_one() -> None:
    reading = HEIF_READER.read(samples.heic(time=None))

    assert reading.time is None
    assert reading.unreadable is None


def test_heif_marks_a_photo_cut_short_unreadable() -> None:
    content = samples.heic(size=(256, 192))

    reading = HEIF_READER.read(content[: len(content) * 3 // 4])

    assert reading.unreadable is UnreadableReason.FORMAT_NOT_READ


def test_heif_marks_a_photo_that_opens_but_does_not_decode_and_keeps_its_time() -> None:
    reading = HEIF_READER.read(samples.heic_with_lost_pixels())

    assert reading.unreadable is UnreadableReason.FORMAT_NOT_READ
    assert reading.time == TIME


def test_heif_marks_bytes_that_are_no_photo_unreadable() -> None:
    reading = HEIF_READER.read(samples.photo("JPEG"))

    assert (reading.kind, reading.unreadable) == (MediaKind.STILL, UnreadableReason.FORMAT_NOT_READ)


def test_pyav_reads_a_clip_s_start_time_as_local_time_and_its_length() -> None:
    reading = PYAV_READER.read(samples.clip("mp4", "mpeg4"))

    assert (reading.kind, reading.time) == (MediaKind.CLIP, TIME)
    assert reading.duration == dt.timedelta(seconds=1)
    assert reading.unreadable is None


def test_pyav_reads_no_time_from_a_clip_without_one() -> None:
    reading = PYAV_READER.read(samples.clip("mp4", "mpeg4", tags={}))

    assert reading.time is None
    assert reading.unreadable is None


def test_pyav_reads_no_length_from_a_clip_without_one() -> None:
    reading = PYAV_READER.read(samples.clip("matroska", "mpeg4", options={"live": "1"}))

    assert (reading.kind, reading.time, reading.duration) == (MediaKind.CLIP, TIME, None)
    assert reading.unreadable is None


def test_pyav_marks_a_clip_cut_between_two_packets_by_its_frame_count(tmp_path: Path) -> None:
    content = samples.indexed_first_mp4(tmp_path / "CLIP_0001.MP4")
    # No packet is cut short, so only the index's count of frames shows the loss.
    position, _ = samples.video_packets(content)[15]

    reading = PYAV_READER.read(content[:position])

    assert reading.unreadable is UnreadableReason.ENDS_BEFORE_LAST_FRAME
    assert (reading.kind, reading.time) == (MediaKind.CLIP, TIME)


def test_pyav_marks_a_clip_cut_inside_its_last_packet(tmp_path: Path) -> None:
    content = samples.indexed_first_mp4(tmp_path / "CLIP_0001.MP4")
    # Every packet is still there, so only the short last one shows the loss.
    position, size = samples.video_packets(content)[-1]

    reading = PYAV_READER.read(content[: position + size // 2])

    assert reading.unreadable is UnreadableReason.ENDS_BEFORE_LAST_FRAME


# The invented MP4 writes its index last: a cut at 40% loses all of it, and one at half a part.
@pytest.mark.parametrize("share", [0.4, 0.5])
def test_pyav_marks_a_clip_cut_before_its_index_was_written(share: float) -> None:
    content = samples.clip("mp4", "mpeg4")

    reading = PYAV_READER.read(content[: int(len(content) * share)])

    assert (reading.kind, reading.unreadable) == (
        MediaKind.CLIP,
        UnreadableReason.ENDS_BEFORE_LAST_FRAME,
    )


def test_pyav_marks_a_clip_whose_frames_no_decoder_reads() -> None:
    content = bytearray(samples.clip("mp4", "mpeg4"))
    # Zero bytes in place of every frame keep the container whole and leave nothing to decode.
    start = content.index(b"mdat") + 4
    size = int.from_bytes(content[start - 8 : start - 4], "big") - 8
    content[start : start + size] = bytes(size)

    reading = PYAV_READER.read(bytes(content))

    assert (reading.kind, reading.unreadable) == (MediaKind.CLIP, UnreadableReason.FORMAT_NOT_READ)
    assert reading.time == TIME


# The import keeps each file that shows no picture as an unreadable video (UC-14 E6.1).
def test_pyav_marks_a_recording_of_sound_alone_as_an_unreadable_clip() -> None:
    reading = PYAV_READER.read(samples.sound())

    assert (reading.kind, reading.unreadable) == (MediaKind.CLIP, UnreadableReason.SOUND_ONLY)


def test_pyav_marks_bytes_that_no_reader_opens_as_an_unreadable_clip() -> None:
    reading = PYAV_READER.read(b"camera settings: 3 photos per trigger\n")

    assert (reading.kind, reading.unreadable) == (MediaKind.CLIP, UnreadableReason.FORMAT_NOT_READ)


POSITION = "+10.5000-075.2500/"
"""An invented position in ISO 6709, far from any real station."""
CLIP_DATE = "2025-05-16T14:11:02"
EARLIER_DATE = "2024-01-02T03:04:05"
# Apple's keys reach the file only when the MOV muxer writes its metadata as such keys.
APPLE_KEYS = {"movflags": "use_metadata_tags"}


# MOV keeps the key «location» alone, while MP4 adds a copy that names its language.
@pytest.mark.parametrize("container", ["mov", "mp4"])
def test_a_clip_with_a_position_is_marked_and_one_at_zero_is_not(container: str) -> None:
    placed = PYAV_READER.read(samples.clip(container, "mpeg4", tags={"location": POSITION}))
    zero = PYAV_READER.read(
        samples.clip(container, "mpeg4", tags={"location": "+00.0000+000.0000/"})
    )

    assert (placed.carries_gps, zero.carries_gps) == (True, False)


def test_a_phone_clip_with_apple_s_location_key_is_marked() -> None:
    content = samples.clip(
        "mov", "mpeg4", tags={"com.apple.quicktime.location.ISO6709": POSITION}, options=APPLE_KEYS
    )

    assert PYAV_READER.read(content).carries_gps


def test_a_clip_whose_location_key_names_its_language_is_marked() -> None:
    # Matroska writes the key as «LOCATION-eng», in capitals with the language after a hyphen.
    content = samples.clip("matroska", "mpeg4", tags={"location-eng": POSITION})

    assert PYAV_READER.read(content).carries_gps


def test_a_phone_clip_gives_its_make_and_model_from_apple_s_keys() -> None:
    content = samples.clip(
        "mov",
        "mpeg4",
        tags={"com.apple.quicktime.make": samples.MAKE, "com.apple.quicktime.model": samples.MODEL},
        options=APPLE_KEYS,
    )

    camera = PYAV_READER.read(content).camera

    assert (camera.make, camera.model) == (samples.MAKE, samples.MODEL)


def test_a_clip_with_keys_in_capitals_gives_its_date_and_make() -> None:
    content = samples.clip("matroska", "mpeg4", tags={"DATE": CLIP_DATE, "MAKE": samples.MAKE})

    reading = PYAV_READER.read(content)

    assert (reading.time, reading.camera.make) == (TIME, samples.MAKE)


def test_a_clip_whose_time_lies_on_its_video_stream_only_gives_that_time() -> None:
    content = samples.matroska_clip(tags={}, stream_tags={"DATE": CLIP_DATE})

    assert PYAV_READER.read(content).time == TIME


def test_the_container_s_time_wins_over_the_video_stream_s() -> None:
    content = samples.matroska_clip(tags={"DATE": CLIP_DATE}, stream_tags={"DATE": EARLIER_DATE})

    assert PYAV_READER.read(content).time == TIME


@pytest.mark.parametrize(
    ("file_name", "reader"),
    [
        ("IMG_0001.JPG", PILLOW_READER),
        ("img_0001.jpeg", PILLOW_READER),
        ("IMG_0001.Tif", PILLOW_READER),
        ("IMG_0001.HEIC", HEIF_READER),
        ("CLIP_0001.MP4", PYAV_READER),
        ("00011.MTS", PYAV_READER),
        ("SETTINGS", PYAV_READER),
    ],
)
def test_each_file_goes_to_the_reader_of_its_extension(file_name: str, reader: object) -> None:
    assert reader_for(file_name) is reader


@given(CAMERA_TIMES)
def test_an_exif_time_reads_back_as_the_camera_wrote_it(time: dt.datetime) -> None:
    whole_seconds = time.replace(microsecond=0)

    assert exif_time(whole_seconds.strftime("%Y:%m:%d %H:%M:%S")) == whole_seconds


@given(st.text(max_size=25))
def test_an_exif_time_never_fails_on_any_text(text: str) -> None:
    time = exif_time(text)

    assert time is None or time.tzinfo is None


@given(CAMERA_TIMES, st.integers(min_value=-14 * 60, max_value=14 * 60))
def test_a_clip_time_keeps_the_written_clock_time_whatever_its_zone(
    time: dt.datetime, minutes: int
) -> None:
    zone = dt.timezone(dt.timedelta(minutes=minutes))

    assert clip_time(time.replace(tzinfo=zone).isoformat()) == time


@pytest.mark.parametrize("text", [None, "", "2025-05-16", "May 2025", "2025-13-16T14:11:02"])
def test_a_clip_time_without_a_valid_date_and_clock_is_none(text: str | None) -> None:
    assert clip_time(text) is None


@given(
    st.integers(min_value=1, max_value=10**9),
    st.fractions(min_value=Fraction(1, 10**6), max_value=1),
    st.one_of(st.none(), st.integers()),
)
def test_a_clip_length_comes_from_its_video_stream_first(
    duration: int, time_base: Fraction, container: int | None
) -> None:
    assert clip_length(duration, time_base, container) == dt.timedelta(
        seconds=float(duration * time_base)
    )


@given(st.integers(min_value=1, max_value=10**12))
def test_a_clip_length_falls_back_on_its_container(container: int) -> None:
    assert clip_length(None, Fraction(1, 1000), container) == dt.timedelta(microseconds=container)


@pytest.mark.parametrize(
    ("stream", "time_base", "container"),
    [(None, None, None), (0, Fraction(1, 1000), 0), (None, Fraction(1, 1000), -1), (5, None, None)],
)
def test_a_clip_without_a_length_above_zero_has_none(
    stream: int | None, time_base: Fraction | None, container: int | None
) -> None:
    assert clip_length(stream, time_base, container) is None


@given(st.floats(min_value=-90, max_value=90), st.floats(min_value=-180, max_value=180))
def test_an_iso_6709_location_is_a_position_unless_both_are_zero(
    latitude: float, longitude: float
) -> None:
    text = f"{latitude:+09.4f}{longitude:+010.4f}/"

    assert iso_6709_has_position(text) == (
        float(f"{latitude:.4f}") != 0 or float(f"{longitude:.4f}") != 0
    )


@pytest.mark.parametrize("text", [None, "", "north of the river", "/"])
def test_a_location_that_names_no_coordinates_is_no_position(text: str | None) -> None:
    assert not iso_6709_has_position(text)


@pytest.mark.parametrize(
    ("latitude", "longitude", "expected"),
    [
        ((0.0, 0.0, 0.0), (0.0, 0.0, 0.0), False),
        ((0.0, 0.0, 0.5), (0.0, 0.0, 0.0), True),
        ((0.0, 0.0, 0.0), (75.0, 0.0, 0.0), True),
        (None, None, False),
        ("10.5", (0.0,), False),
        ((float("nan"),), ("degrees",), False),
    ],
)
def test_a_gps_block_holds_a_position_only_with_a_part_other_than_zero(
    latitude: object, longitude: object, *, expected: bool
) -> None:
    assert has_position(latitude, longitude) is expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [("ACME \x00\x00", "ACME"), (b"TR-1\x00", "TR-1"), ("   ", None), (b"", None), (42, None)],
)
def test_a_text_tag_loses_its_padding(value: object, expected: str | None) -> None:
    assert tag_text(value) == expected


def _box(kind: bytes, body: bytes) -> bytes:
    return (8 + len(body)).to_bytes(4, "big") + kind + body


_BODIES = st.binary(max_size=40)


@given(_BODIES, _BODIES, _BODIES)
def test_a_whole_iso_file_with_its_index_does_not_end_early(
    brand: bytes, media: bytes, index: bytes
) -> None:
    content = _box(b"ftyp", brand) + _box(b"mdat", media) + _box(b"moov", index)

    assert not iso_media_ends_early(content)


@given(_BODIES, _BODIES, _BODIES, st.data())
def test_an_iso_file_cut_inside_a_box_ends_early(
    brand: bytes, media: bytes, index: bytes, data: st.DataObject
) -> None:
    content = _box(b"ftyp", brand) + _box(b"mdat", media) + _box(b"moov", index)
    cut = data.draw(st.integers(min_value=8, max_value=len(content) - 1))

    # The index box comes last, so any cut loses all or part of it.
    assert iso_media_ends_early(content[:cut])


@given(_BODIES, _BODIES)
def test_an_iso_file_without_its_index_ends_early(brand: bytes, media: bytes) -> None:
    assert iso_media_ends_early(_box(b"ftyp", brand) + _box(b"mdat", media))


def test_an_iso_file_with_a_long_box_size_reads_it() -> None:
    long_media = (1).to_bytes(4, "big") + b"mdat" + (16 + 4).to_bytes(8, "big") + b"data"

    assert not iso_media_ends_early(_box(b"ftyp", b"isom") + long_media + _box(b"moov", b""))


def test_an_iso_file_cut_inside_a_box_with_a_long_size_ends_early() -> None:
    long_media = (1).to_bytes(4, "big") + b"mdat" + (16 + 400).to_bytes(8, "big") + b"data"

    assert iso_media_ends_early(_box(b"ftyp", b"isom") + long_media)


def test_an_iso_file_whose_last_box_runs_to_its_end_lacks_only_its_index() -> None:
    open_media = (0).to_bytes(4, "big") + b"mdat" + b"frames"

    assert iso_media_ends_early(_box(b"ftyp", b"isom") + open_media)


@pytest.mark.parametrize(
    "content",
    [b"", b"RIFF\x00\x00\x00\x00AVI ", (4).to_bytes(4, "big") + b"ftyp"],
)
def test_a_file_that_is_no_iso_file_never_counts_as_cut(content: bytes) -> None:
    assert not iso_media_ends_early(content)


@dataclass(frozen=True)
class _Packet:
    size: int
    is_corrupt: bool = False


_WHOLE = _Packet(size=100)
_FLUSH = _Packet(size=0)


def _demuxed(packets: list[_Packet], error: av.FFmpegError | None = None) -> Iterator[_Packet]:
    yield from packets
    if error is not None:
        raise error


@given(st.integers(min_value=0, max_value=40), st.integers(min_value=0, max_value=40))
def test_a_clip_ends_early_when_fewer_whole_packets_arrive_than_its_frames(
    packets: int, frames: int
) -> None:
    demuxed = _demuxed([_WHOLE] * packets + [_FLUSH])

    assert ends_before_last_frame(demuxed, frames) is (packets < frames)


@given(st.integers(min_value=0, max_value=40), st.data())
def test_a_corrupt_packet_anywhere_ends_a_clip_early(packets: int, data: st.DataObject) -> None:
    place = data.draw(st.integers(min_value=0, max_value=packets))
    demuxed = [_WHOLE] * packets
    demuxed.insert(place, _Packet(size=50, is_corrupt=True))

    assert ends_before_last_frame(_demuxed(demuxed), frames=0)


def test_an_error_while_demuxing_ends_a_clip_without_a_frame_count_early() -> None:
    error = av.InvalidDataError(-1094995529, "Invalid data found when processing input")

    assert ends_before_last_frame(_demuxed([_WHOLE] * 3, error), frames=0)
