"""The copy of a clip that leaves in a package, over invented clips and real files.

Each test writes an invented clip in one of the formats that PACHA imports, copies it and reads
the copy with PyAV: its pictures, its sound, its tags and its tracks (UC-11 main.4 and V1; QA-0).
"""

import errno
import io
import struct
from collections import Counter
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import Self

import av
import av.stream
import pytest

from pacha.publication.checks import scan_for_exact_coordinates
from pacha.publication.clips import UnreadableClipError, clip_holds_gps, write_clip_copy
from pacha.publication.gps import holds_gps
from pacha.publication.package import OrganisationChoices, Withheld, plan_files, stage_files
from pacha.shared_kernel.enumerations import ExportPurpose, MediaKind
from tests.support import media_samples as samples
from tests.support.clip_samples import (
    PICTURES,
    PLACE,
    PLACE_TAGS,
    NotePlace,
    Recording,
    opened_on_a_recovery_point,
    recorded_clip,
    with_format_extra,
    with_stream_data,
)
from tests.support.package_sources import medium, request, sources

# The containers and codecs that cameras and phones write, by the extensions that PACHA imports,
# with «.mpg» for the other formats that FFmpeg reads (D-1048).
_FORMATS = {
    ".mp4": Recording("mp4", tags=PLACE_TAGS),
    ".m4v": Recording("mp4", "libx264", tags=PLACE_TAGS, note=NotePlace.BEFORE_THE_PICTURE),
    ".mov": Recording(
        "mov", "libx265", "pcm_s16le", tags=PLACE_TAGS, note=NotePlace.BEFORE_THE_PICTURE
    ),
    ".3gp": Recording("3gp", tags=PLACE_TAGS),
    ".avi": Recording("avi", sound="pcm_s16le", frame_places=True),
    # Matroska gives no decoding time to the first of the reordered pictures of H.264.
    ".mkv": Recording("matroska", "libx264", tags=PLACE_TAGS, note=NotePlace.BEFORE_THE_PICTURE),
    ".webm": Recording("webm", "libvpx", "libopus", tags=PLACE_TAGS),
    ".wmv": Recording("asf", "wmv2", "wmav2", tags=PLACE_TAGS),
    ".mts": Recording("mpegts", "libx264", note=NotePlace.BEFORE_THE_PICTURE),
    ".m2ts": Recording("mpegts", "mpeg2video", "mp2", track=True),
    ".mpg": Recording("vob", "mpeg2video", "mp2"),
}
_FOUND = "holds a tag, a track, a stream header or a text that may give a GPS position"
_EXIF_CHUNK = b"AVIF" + bytes(4) + samples.exif(position=samples.INVENTED_POSITION).tobytes()
# The same block after a mark of four letters that no reader knows.
_UNKNOWN_CHUNK = b"CASI" + _EXIF_CHUNK.removeprefix(b"AVIF")


def _saved(folder: Path, name: str, content: bytes) -> Path:
    path = folder / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    return path


def _pictures(path: Path) -> list[tuple[bytes, float]]:
    """Decode the clip's pictures, each with its moment, leaving an attached picture aside."""
    with av.open(path) as clip:
        return [
            (bytes(frame.planes[0]), float(frame.time or 0))
            for frame in clip.decode(clip.streams.video[0])
        ]


def _key_marks(path: Path) -> list[bool]:
    """Tell which packets of pictures a player may seek to."""
    with av.open(path) as clip:
        return [packet.is_keyframe for packet in clip.demux(video=0) if packet.size]


def _sound(path: Path) -> list[bytes]:
    """Read the sound as recorded, packet by packet; empty when the clip has no sound."""
    with av.open(path) as clip:
        if not clip.streams.audio:
            return []
        return [bytes(packet) for packet in clip.demux(clip.streams.audio[0]) if packet.size]


def _carries_place(path: Path) -> bool:
    """Tell whether the bytes or a tag spell the invented place, or a Motion JPEG frame holds it."""
    # ASF keeps its tags in UTF-16, so the search of the bytes alone would miss them.
    if PLACE.encode() in path.read_bytes() or PLACE in _tags(path).values():
        return True
    with av.open(path) as clip:
        stream = clip.streams.video[0]
        if stream.codec_context.name != "mjpeg":
            return False
        return any(holds_gps(bytes(packet)) for packet in clip.demux(stream) if packet.size)


def _tags(path: Path) -> dict[str, str]:
    """Read every tag of the container and of its streams."""
    with av.open(path) as clip:
        tags = dict(clip.metadata)
        for stream in clip.streams:
            tags.update(stream.metadata)
        return tags


def _listed(folder: Path, name: str) -> Path:
    """Put a file into a package's folder of media and list it in ``media.csv`` as a clip."""
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "media.csv").write_text(
        f"filePath,fileMediatype\nmedia/{name},video/mp4\n", encoding="utf-8"
    )
    return folder


@pytest.mark.parametrize("keeps_sound", [True, False], ids=["with its sound", "without sound"])
@pytest.mark.parametrize("suffix", _FORMATS)
def test_a_copy_keeps_the_pictures_and_what_the_package_allows_of_the_sound(
    tmp_path: Path, suffix: str, *, keeps_sound: bool
) -> None:
    source = _saved(tmp_path, f"CLIP_0001{suffix}", recorded_clip(_FORMATS[suffix]))
    target = _listed(tmp_path / "package", f"copy{suffix}") / "media" / f"copy{suffix}"
    target.parent.mkdir(exist_ok=True)

    write_clip_copy(source, target, keeps_sound=keeps_sound)

    assert len(_pictures(source)) == PICTURES
    assert _pictures(target) == _pictures(source)
    assert _key_marks(target) == _key_marks(source)
    assert _sound(source)
    assert _sound(target) == (_sound(source) if keeps_sound else [])
    assert not _carries_place(target)
    assert not {key.lower() for key in _tags(target)} & {"location", "location-eng", "title"}
    # ASF's writer stamps the year 1970 where the clip gives no start, which says nothing.
    assert not [value for value in _tags(target).values() if value.startswith("2025")]
    assert not scan_for_exact_coordinates(tmp_path / "package", ())


# The MPEG programme stream of «.mpg» holds no place that FFmpeg can write.
@pytest.mark.parametrize("suffix", [suffix for suffix in _FORMATS if suffix != ".mpg"])
def test_every_invented_source_holds_the_place_that_its_copy_must_lose(
    tmp_path: Path, suffix: str
) -> None:
    source = _saved(tmp_path, f"CLIP_0001{suffix}", recorded_clip(_FORMATS[suffix]))

    assert _carries_place(source)


@pytest.mark.parametrize(
    ("suffix", "mark"),
    [
        (".mp4", b"ftypisom"),
        (".mov", b"ftypqt  "),
        (".3gp", b"ftyp3gp"),
        (".mkv", b"matroska"),
        (".webm", b"webm"),
        # A pack header of MPEG-2; one of MPEG-1 would read 0x21 after the start code.
        (".mpg", b"\x00\x00\x01\xbaD"),
    ],
)
def test_a_copy_keeps_the_container_of_its_clip(tmp_path: Path, suffix: str, mark: bytes) -> None:
    source = _saved(tmp_path, f"CLIP_0001{suffix}", recorded_clip(_FORMATS[suffix]))

    write_clip_copy(source, tmp_path / f"copy{suffix}", keeps_sound=True)

    # The head of each file names its container, which a player reads before anything else.
    assert mark in (tmp_path / f"copy{suffix}").read_bytes()[:64]


def test_a_clip_whose_track_holds_no_picture_packet_still_gives_a_copy(tmp_path: Path) -> None:
    buffer = io.BytesIO()
    with av.open(buffer, "w", format="avi") as output:
        stream = output.add_stream("mpeg4", rate=10)
        stream.width, stream.height, stream.pix_fmt = 64, 48, "yuv420p"
        output.start_encoding()
    source = _saved(tmp_path, "CLIP_0001.AVI", buffer.getvalue())

    write_clip_copy(source, tmp_path / "copy.avi", keeps_sound=False)

    assert (tmp_path / "copy.avi").is_file()


def _turned(content: bytes) -> bytes:
    """Give the first track of an MP4 the quarter turn that a phone held upright writes."""
    turned = bytearray(content)
    # The matrix of the box «tkhd» follows its name and 40 bytes of times, numbers and sizes.
    start = turned.index(b"tkhd") + 44
    quarter = (0, 0x10000, 0, -0x10000, 0, 0, 48 << 16, 0, 0x40000000)
    turned[start : start + 36] = struct.pack(">9i", *quarter)
    return bytes(turned)


def _turn(path: Path) -> int:
    with av.open(path) as clip:
        return next(clip.decode(video=0)).rotation


def test_a_copy_keeps_the_turn_of_a_clip_filmed_with_a_phone_held_upright(tmp_path: Path) -> None:
    source = _saved(tmp_path, "CLIP_0001.MP4", _turned(recorded_clip(Recording("mp4"))))

    write_clip_copy(source, tmp_path / "copy.mp4", keeps_sound=False)

    assert _turn(source) != 0
    assert _turn(tmp_path / "copy.mp4") == _turn(source)


def test_an_attached_picture_with_a_position_stays_out_of_the_copy(tmp_path: Path) -> None:
    source = _saved(tmp_path, "CLIP_0001.mp4", recorded_clip(Recording("mp4", cover=True)))

    write_clip_copy(source, tmp_path / "copy.mp4", keeps_sound=False)

    assert clip_holds_gps(source)
    assert not clip_holds_gps(tmp_path / "copy.mp4")


def test_an_mp4_with_a_sound_that_mp4_refuses_keeps_it_in_quicktime_s_container(
    tmp_path: Path,
) -> None:
    content = recorded_clip(Recording("mov", sound="pcm_mulaw"))
    source = _saved(tmp_path, "CLIP_0001.MP4", content)

    write_clip_copy(source, tmp_path / "copy.mp4", keeps_sound=True)

    assert _sound(tmp_path / "copy.mp4") == _sound(source)


def test_a_copy_keeps_the_lpcm_sound_of_an_avchd_clip(tmp_path: Path) -> None:
    content = recorded_clip(Recording("mpegts", "libx264", "pcm_bluray", blu_ray=True))
    source = _saved(tmp_path, "CLIP_0001.MTS", content)

    write_clip_copy(source, tmp_path / "copy.mts", keeps_sound=True)

    assert _sound(source)
    assert _sound(tmp_path / "copy.mts") == _sound(source)


def test_a_copy_of_motion_jpeg_in_a_mov_keeps_each_frame_for_its_time(tmp_path: Path) -> None:
    content = recorded_clip(Recording("mov", sound=None, frame_places=True))
    source = _saved(tmp_path, "CLIP_0001.MOV", content)

    write_clip_copy(source, tmp_path / "copy.mov", keeps_sound=False)

    assert _pictures(tmp_path / "copy.mov") == _pictures(source)


def _tracks(path: Path) -> list[tuple[str, int]]:
    """Name each stream's type and count its packets."""
    with av.open(path) as clip:
        packets = Counter(packet.stream.index for packet in clip.demux() if packet.size)
        return [(stream.type, packets[stream.index]) for stream in clip.streams]


@pytest.mark.parametrize("keeps_sound", [True, False], ids=["with its sound", "without sound"])
def test_a_copy_keeps_every_track_of_pictures_and_every_track_of_sound_that_may_leave(
    tmp_path: Path, *, keeps_sound: bool
) -> None:
    content = recorded_clip(Recording("mp4", twin_tracks=True))
    source = _saved(tmp_path, "CLIP_0001.MP4", content)

    write_clip_copy(source, tmp_path / "copy.mp4", keeps_sound=keeps_sound)

    leaving = ("video", "audio") if keeps_sound else ("video",)
    assert [kind for kind, _ in _tracks(source)] == ["video", "video", "audio", "audio"]
    assert _tracks(tmp_path / "copy.mp4") == [t for t in _tracks(source) if t[0] in leaving]


@pytest.mark.parametrize(
    ("container", "suffix"),
    [("mp4", ".mp4"), ("mpegts", ".mts")],
    ids=["units after their lengths", "units after start codes"],
)
def test_a_copy_of_a_clip_that_opens_on_a_recovery_point_keeps_its_pictures(
    tmp_path: Path, container: str, suffix: str
) -> None:
    source = _saved(tmp_path, f"CLIP_0001{suffix}", opened_on_a_recovery_point(container))

    write_clip_copy(source, tmp_path / f"copy{suffix}", keeps_sound=False)

    assert _pictures(source)
    assert _pictures(tmp_path / f"copy{suffix}") == _pictures(source)
    assert _key_marks(tmp_path / f"copy{suffix}") == _key_marks(source)


def test_a_copy_loses_the_note_that_follows_a_picture_of_h_265(tmp_path: Path) -> None:
    recording = Recording("mov", "libx265", sound=None, note=NotePlace.AFTER_THE_PICTURE)
    source = _saved(tmp_path, "CLIP_0001.MOV", recorded_clip(recording))

    write_clip_copy(source, tmp_path / "copy.mov", keeps_sound=False)

    assert _carries_place(source)
    assert not _carries_place(tmp_path / "copy.mov")
    assert _pictures(tmp_path / "copy.mov") == _pictures(source)


def test_a_copy_keeps_the_times_of_an_mp4_whose_time_scale_is_coarse(tmp_path: Path) -> None:
    recording = Recording(
        "mp4",
        "libx264",
        sound=None,
        note=NotePlace.BEFORE_THE_PICTURE,
        every_picture=True,
        time_scale=600,
    )
    source = _saved(tmp_path, "CLIP_0001.MP4", recorded_clip(recording))

    write_clip_copy(source, tmp_path / "copy.mp4", keeps_sound=False)

    assert _pictures(tmp_path / "copy.mp4") == _pictures(source)


def test_a_copy_of_an_h_264_avi_with_extra_bytes_after_its_format_loses_its_note(
    tmp_path: Path,
) -> None:
    recording = Recording("avi", "libx264", sound=None, note=NotePlace.BEFORE_THE_PICTURE)
    content = with_format_extra(recorded_clip(recording), bytes(2))
    source = _saved(tmp_path, "CLIP_0001.AVI", content)

    write_clip_copy(source, tmp_path / "copy.avi", keeps_sound=False)

    assert _carries_place(source)
    assert not _carries_place(tmp_path / "copy.avi")
    assert _pictures(tmp_path / "copy.avi") == _pictures(source)


def _h_264_avi_with_a_block(block: bytes) -> bytes:
    """Write a block where FFmpeg reads it: in an AVI that names H.264 in lower case."""
    content = recorded_clip(Recording("avi", "libx264", sound=None))
    return with_stream_data(content.replace(b"H264", b"h264"), block)


def _placed_in_the_header_of_h_265() -> bytes:
    """Write the place over the text of the SEI unit that x265 keeps in the stream's header."""
    content = recorded_clip(Recording("mov", "libx265", sound=None))
    start = content.index(b"x265 (build")
    return content[:start] + PLACE.encode() + content[start + len(PLACE) :]


@pytest.mark.parametrize(
    ("name", "content", "secret"),
    [
        ("CLIP_0001.MOV", _placed_in_the_header_of_h_265, PLACE.encode()),
        (
            "CLIP_0001.AVI",
            lambda: with_stream_data(recorded_clip(Recording("avi", sound=None)), _EXIF_CHUNK),
            _EXIF_CHUNK,
        ),
        (
            "CLIP_0001.AVI",
            lambda: with_stream_data(
                recorded_clip(Recording("avi", "mjpeg", sound=None)), PLACE.encode()
            ),
            PLACE.encode(),
        ),
        ("CLIP_0001.AVI", lambda: _h_264_avi_with_a_block(_EXIF_CHUNK), _EXIF_CHUNK),
        ("CLIP_0001.AVI", lambda: _h_264_avi_with_a_block(_UNKNOWN_CHUNK), _UNKNOWN_CHUNK),
    ],
    ids=[
        "a note of H.265",
        "an EXIF block of an AVI",
        "a header of Motion JPEG",
        "an EXIF block of an H.264 AVI",
        "a block of an unknown mark in an H.264 AVI",
    ],
)
def test_a_copy_loses_a_position_that_the_header_of_a_stream_holds(
    tmp_path: Path, name: str, content: Callable[[], bytes], secret: bytes
) -> None:
    source = _saved(tmp_path, name, content())
    target = tmp_path / f"copy{Path(name).suffix.lower()}"

    write_clip_copy(source, target, keeps_sound=False)

    assert secret in source.read_bytes()
    assert secret not in target.read_bytes()
    assert clip_holds_gps(source)
    assert not clip_holds_gps(target)
    assert len(_pictures(target)) == PICTURES


class _FailingDisk:
    """An open clip whose disk fails when FFmpeg reads its packets."""

    def __init__(self, clip: object) -> None:
        self._clip = clip

    def __getattr__(self, name: str) -> object:
        return getattr(self._clip, name)

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_: object) -> None:
        return None

    def demux(self, *_: object) -> None:
        raise av.error.OSError(errno.EIO, "Input/output error")


def test_an_error_while_reading_the_packets_is_the_clip_s_fault(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = _saved(tmp_path, "CLIP_0001.MP4", recorded_clip(_FORMATS[".mp4"]))
    real_open: Callable[..., object] = av.open

    def opened(path: Path, *mode: str, **options: object) -> object:
        container = real_open(path, *mode, **options)
        # The copy opens with the mode «w», and the source with its path alone.
        return container if mode else _FailingDisk(container)

    monkeypatch.setattr(av, "open", opened)

    with pytest.raises(UnreadableClipError):
        write_clip_copy(source, tmp_path / "copy.mp4", keeps_sound=True)

    assert not (tmp_path / "copy.mp4").exists()


def _damaged_unit() -> bytes:
    """Break the length of a unit in the second picture of an H.264 clip."""
    content = bytearray(recorded_clip(Recording("mp4", "libx264", sound=None)))
    with av.open(io.BytesIO(bytes(content)), "r") as clip:
        second = [bytes(packet) for packet in clip.demux(video=0) if packet.size][1]
    content[content.index(second)] = 0x7F
    return bytes(content)


def _cut_inside_its_head() -> bytes:
    """Cut a Matroska clip as a copy that stops early does; FFmpeg calls it a disk error."""
    return recorded_clip(_FORMATS[".mkv"])[:300]


def _cut_record() -> bytes:
    """Leave two bytes of the configuration record of an H.264 clip, and free the rest of it."""
    content = bytearray(recorded_clip(Recording("mp4", "libx264", sound=None)))
    start = content.index(b"avcC") - 4
    size = int.from_bytes(content[start : start + 4])
    # A box takes 8 bytes of head, and the box «free» that follows holds what the record lost.
    short = 8 + 2
    content[start : start + 4] = short.to_bytes(4)
    content[start + short : start + short + 8] = (size - short).to_bytes(4) + b"free"
    return bytes(content)


def _damaged_frame() -> bytes:
    """Break the head of the second Motion JPEG frame of an AVI clip, as a failing card does."""
    content = bytearray(recorded_clip(_FORMATS[".avi"]))
    second = content.index(b"\xff\xd8\xff", content.index(b"\xff\xd8\xff") + 1)
    content[second + 2] = 0
    return bytes(content)


@pytest.mark.parametrize(
    ("name", "content"),
    [
        ("CLIP_0001.MP4", lambda: b"an invented clip"),
        ("CLIP_0001.MP4", samples.sound),
        ("CLIP_0001.AVI", _damaged_frame),
        ("CLIP_0001.MP4", _damaged_unit),
        ("CLIP_0001.MP4", _cut_record),
        ("CLIP_0001.MKV", _cut_inside_its_head),
        # WebM holds no MPEG-4 picture, so its writer refuses the copy.
        ("CLIP_0001.WEBM", lambda: recorded_clip(Recording("matroska"))),
    ],
    ids=[
        "no clip at all",
        "sound alone",
        "a damaged frame",
        "a damaged unit",
        "a configuration record cut short",
        "a clip cut inside its head",
        "a container that refuses",
    ],
)
def test_a_clip_that_cannot_be_copied_leaves_no_file(
    tmp_path: Path, name: str, content: Callable[[], bytes]
) -> None:
    source = _saved(tmp_path, name, content())
    target = tmp_path / f"copy{Path(name).suffix.lower()}"

    with pytest.raises(UnreadableClipError):
        write_clip_copy(source, target, keeps_sound=True)

    assert not target.exists()


def test_a_disk_that_refuses_the_write_stops_the_copy_with_its_own_error(tmp_path: Path) -> None:
    source = _saved(tmp_path, "CLIP_0001.MP4", recorded_clip(_FORMATS[".mp4"]))

    with pytest.raises(FileNotFoundError):
        write_clip_copy(source, tmp_path / "no folder" / "copy.mp4", keeps_sound=True)


def _transport_stream_with_a_sound_without_a_decoder() -> bytes:
    """Give the sound of an MPEG transport stream a mark that FFmpeg has no decoder for."""
    content = recorded_clip(Recording("mpegts", "libx264", "libopus"))
    return content.replace(b"Opus", b"AC-4")


def test_a_sound_that_ffmpeg_cannot_decode_keeps_a_clip_only_out_of_a_copy_with_sound(
    tmp_path: Path,
) -> None:
    content = _transport_stream_with_a_sound_without_a_decoder()
    source = _saved(tmp_path, "CLIP_0001.MTS", content)

    write_clip_copy(source, tmp_path / "silent.mts", keeps_sound=False)
    with pytest.raises(UnreadableClipError):
        write_clip_copy(source, tmp_path / "copy.mts", keeps_sound=True)

    assert _pictures(tmp_path / "silent.mts") == _pictures(source)
    assert not (tmp_path / "copy.mts").exists()


def _position_in_the_pictures() -> bytes:
    """Make an uncompressed clip whose first picture spells the words of an XMP position."""
    buffer = io.BytesIO()
    with av.open(buffer, "w", format="avi") as output:
        stream = output.add_stream("rawvideo", rate=10)
        stream.width, stream.height, stream.pix_fmt = 64, 48, "yuv420p"
        frame = av.VideoFrame(64, 48, "yuv420p")
        words = b"GPSLatitude"
        frame.planes[0].update(words + bytes(frame.planes[0].buffer_size - len(words)))
        for packet in [*stream.encode(frame), *stream.encode()]:
            output.mux(packet)
    return buffer.getvalue()


@pytest.mark.parametrize(
    ("content", "reason"),
    [
        (lambda: b"an invented clip", Withheld.NO_FILE),
        (_position_in_the_pictures, Withheld.CARRIES_GPS),
    ],
    ids=["no clip at all", "a copy that still names a position"],
)
def test_a_clip_whose_copy_may_not_leave_stays_out_with_its_reason(
    tmp_path: Path, content: Callable[[], bytes], reason: Withheld
) -> None:
    _saved(tmp_path / "store", "CLIP_0001.AVI", content())
    row = replace(
        medium(),
        kind=MediaKind.CLIP,
        file_name="CLIP_0001.AVI",
        store_path="CLIP_0001.AVI",
        answered=True,
    )
    package = sources(None, (row,))
    (tmp_path / "package").mkdir()

    publication = request(purpose=ExportPurpose.PUBLICATION)
    plan = plan_files(package, publication, OrganisationChoices())
    staged = stage_files(package, plan, tmp_path / "store", tmp_path / "package")

    assert plan.silenced == {row.id}
    assert staged.plan.silenced == set()
    assert staged.plan.withheld == {row.id: reason}
    assert staged.sources.media[0].package_path is None
    assert not list((tmp_path / "package").rglob("*.avi"))


@pytest.mark.parametrize(
    "content",
    [
        lambda: recorded_clip(Recording("matroska", tags={"location": PLACE})),
        lambda: recorded_clip(Recording("matroska", tags={"GPS_POSITION": PLACE})),
        lambda: samples.matroska_clip({}, {"location": PLACE}),
        lambda: samples.matroska_clip({"location": PLACE}, {}),
        lambda: recorded_clip(_FORMATS[".m2ts"]),
        lambda: recorded_clip(Recording("mp4", cover=True)),
        _position_in_the_pictures,
    ],
    ids=[
        "a tag of a place",
        "a tag of the GPS",
        "a tag of a stream",
        "a tag of the container alone",
        "a track of data",
        "an attached picture",
        "the words of an XMP position",
    ],
)
def test_the_scan_names_a_clip_that_may_give_a_position(
    tmp_path: Path, content: Callable[[], bytes]
) -> None:
    _saved(tmp_path, "media/copy.mp4", content())

    (problem,) = scan_for_exact_coordinates(_listed(tmp_path, "copy.mp4"), ())

    assert (problem.file, problem.field, problem.message) == (
        "media/copy.mp4",
        "GPS metadata",
        _FOUND,
    )


def _sound_without_a_decoder() -> bytes:
    """Give a MOV's sound a codec tag that FFmpeg does not know."""
    return recorded_clip(Recording("mov", sound="pcm_s16le")).replace(b"sowt", b"zzzz")


@pytest.mark.parametrize(
    "content",
    [lambda: b"an invented clip", _cut_inside_its_head, _sound_without_a_decoder],
    ids=["no clip at all", "a clip cut inside its head", "a sound without a decoder"],
)
def test_the_scan_names_a_clip_that_nobody_can_read(
    tmp_path: Path, content: Callable[[], bytes]
) -> None:
    _saved(tmp_path, "media/copy.mp4", content())

    (problem,) = scan_for_exact_coordinates(_listed(tmp_path, "copy.mp4"), ())

    assert problem.message == "cannot be opened, so its GPS data cannot be checked"
