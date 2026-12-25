"""Invented clips with sound and with the carriers of a position that cameras and phones use.

A clip can hold where it was filmed in a tag of its container or of a stream, in a track of its
own, in an attached picture, in the notes inside its picture stream and in the tags of each frame
of Motion JPEG. ``recorded_clip`` writes any of them, so a test can tell whether a copy of the
clip still holds one. Every position is invented.
"""

import io
from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import Enum, auto
from fractions import Fraction
from typing import Final

import av
import av.container
import av.stream
from av.audio.stream import AudioStream
from av.stream import Disposition
from av.video.stream import VideoStream
from PIL import Image

from tests.support.media_samples import INVENTED_POSITION, exif

PLACE: Final = "+10.5000-075.2500/"
"""The invented position as a clip's location tag writes it, in ISO 6709."""
PLACE_TAGS: Final[Mapping[str, str]] = {
    "location": PLACE,
    "location-eng": PLACE,
    "title": PLACE,
    "creation_time": "2025-03-05T09:00:00Z",
}
"""The tags of a phone's clip: its place, its start and a title that repeats the place."""

PICTURES: Final = 8
_SIZE: Final = (64, 48)
_RATE: Final = 10
_SOUND_RATE: Final = 48_000
_SEI_USER_DATA: Final = b"\x05"
_AVCHD_NOTES: Final = bytes.fromhex("17ee8c60f84d11d98cd60800200c9a66") + b"MDPM"
type _Picture = av.Packet[av.stream.Stream]
_OPTIONS: Final[Mapping[str, Mapping[str, str]]] = {
    "libx264": {"bf": "2"},
    "libx265": {"x265-params": "log-level=none"},
}


class NotePlace(Enum):
    """Where a note's unit sits beside the units of the picture that it follows or precedes."""

    BEFORE_THE_PICTURE = auto()
    AFTER_THE_PICTURE = auto()


# The NAL header of an SEI unit after its start code: one byte in H.264, and two in H.265, which
# gives the unit after a picture a type of its own.
_SEI_HEADERS: Final = {
    ("libx264", NotePlace.BEFORE_THE_PICTURE): b"\x06",
    ("libx265", NotePlace.BEFORE_THE_PICTURE): b"\x4e\x01",
    ("libx265", NotePlace.AFTER_THE_PICTURE): b"\x50\x01",
}


@dataclass(frozen=True)
# pylint: disable-next=too-many-instance-attributes  # One field for each thing a clip may hold.
class Recording:
    """What one invented clip holds.

    Attributes:
        container: FFmpeg's name of the container, such as ``mp4`` or ``avi``.
        pictures: FFmpeg's name of the picture encoder.
        sound: FFmpeg's name of the sound encoder, or None for a clip without sound.
        tags: The tags of the container and of the picture stream.
        note: Where the first picture carries the position in a camcorder's notes, or None.
        every_picture: Whether every picture carries that note.
        time_scale: The ticks in a second of an MP4's times, or None for FFmpeg's own choice.
        frame_places: Whether each Motion JPEG frame carries the position in its EXIF block.
        track: Whether a data track of its own carries the position.
        cover: Whether an attached picture carries the position in its EXIF block.
        blu_ray: Whether an MPEG transport stream takes Blu-ray's form, as AVCHD writes it.
        twin_tracks: Whether the clip holds a second picture track and a second sound track.
    """

    container: str
    pictures: str = "mpeg4"
    sound: str | None = "aac"
    tags: Mapping[str, str] = field(default_factory=dict)
    note: NotePlace | None = None
    every_picture: bool = False
    time_scale: int | None = None
    frame_places: bool = False
    track: bool = False
    cover: bool = False
    blu_ray: bool = False
    twin_tracks: bool = False


def recorded_clip(recording: Recording) -> bytes:
    """Write the invented clip that a recording describes, a little under a second long.

    Args:
        recording: What the clip holds.

    Returns:
        The clip's bytes.
    """
    buffer = io.BytesIO()
    options = {"mpegts_m2ts_mode": "1"} if recording.blu_ray else {}
    if recording.time_scale is not None:
        options["video_track_timescale"] = str(recording.time_scale)
    with av.open(buffer, "w", format=recording.container, options=options) as output:
        output.metadata.update(recording.tags)
        tracks = 2 if recording.twin_tracks else 1
        pictures = [_picture_stream(output, recording) for _ in range(tracks)]
        codec = recording.sound
        sounds = [] if codec is None else [_sound_stream(output, codec) for _ in range(tracks)]
        track = output.add_data_stream("klv") if recording.track else None
        cover = _cover_stream(output) if recording.cover else None
        output.start_encoding()
        if cover is not None:
            _mux_cover(output, cover)
        for stream in pictures:
            _write_pictures(output, stream, recording)
        for sound in sounds:
            _write_sound(output, sound)
        if track is not None:
            packet = av.Packet(PLACE.encode())
            packet.stream, packet.pts, packet.dts = track, 0, 0
            packet.time_base = Fraction(1, 90_000)
            output.mux(packet)
    return buffer.getvalue()


def _picture_stream(output: av.container.OutputContainer, recording: Recording) -> VideoStream:
    codec = "mjpeg" if recording.frame_places else recording.pictures
    stream = output.add_stream(codec, rate=_RATE, options=dict(_OPTIONS.get(codec, {})))
    assert isinstance(stream, VideoStream), codec
    stream.width, stream.height = _SIZE
    stream.pix_fmt = "yuvj420p" if codec == "mjpeg" else "yuv420p"
    stream.metadata.update(recording.tags)
    return stream


def _sound_stream(output: av.container.OutputContainer, codec: str) -> AudioStream:
    stream = output.add_stream(codec, rate=_SOUND_RATE)
    assert isinstance(stream, AudioStream), codec
    stream.layout = "mono"
    # WMA's encoder refuses to start without a rate of its own; PCM ignores it.
    stream.bit_rate = 64_000
    return stream


def _write_pictures(
    output: av.container.OutputContainer, stream: VideoStream, recording: Recording
) -> None:
    if recording.frame_places:
        for index in range(PICTURES):
            packet = av.Packet(_placed_frame(index))
            packet.stream, packet.pts, packet.dts = stream, index, index
            packet.time_base, packet.is_keyframe = Fraction(1, _RATE), True
            output.mux(packet)
        return
    packets = []
    for index in range(PICTURES):
        frame = av.VideoFrame(*_SIZE, "yuv420p")
        for plane in frame.planes:
            plane.update(bytes([index * 25]) * plane.buffer_size)
        packets.extend(stream.encode(frame))
    packets.extend(stream.encode())
    for number, packet in enumerate(packets):
        noted = recording.note is not None and (recording.every_picture or not number)
        output.mux(_noted(packet, recording) if noted else packet)


def _placed_frame(index: int) -> bytes:
    """Make one JPEG frame whose EXIF block holds the invented position."""
    buffer = io.BytesIO()
    shade = Image.new("RGB", _SIZE, (index * 25, 100, 50))
    shade.save(buffer, "JPEG", exif=exif(position=INVENTED_POSITION))
    return buffer.getvalue()


def _noted(packet: _Picture, recording: Recording) -> _Picture:
    """Put an AVCHD camcorder's note beside the picture's units, as Annex B writes it."""
    assert recording.note is not None
    payload = _AVCHD_NOTES + PLACE.encode()
    header = _SEI_HEADERS[recording.pictures, recording.note]
    message = _SEI_USER_DATA + bytes([len(payload)]) + payload
    note = b"\x00\x00\x00\x01" + header + message + b"\x80"
    units = bytes(packet)
    before = recording.note is NotePlace.BEFORE_THE_PICTURE
    noted = av.Packet(note + units if before else units + note)
    noted.stream = packet.stream
    noted.pts, noted.dts, noted.duration = packet.pts, packet.dts, packet.duration
    noted.time_base, noted.is_keyframe = packet.time_base, packet.is_keyframe
    return noted


def _write_sound(output: av.container.OutputContainer, stream: AudioStream) -> None:
    context = stream.codec_context
    samples = context.frame_size or 1024
    layout = stream.layout.name
    frame = av.AudioFrame(format=context.format.name, layout=layout, samples=samples)
    for plane in frame.planes:
        plane.update(bytes(plane.buffer_size))
    frame.sample_rate, frame.pts = context.sample_rate, 0
    frame.time_base = Fraction(1, context.sample_rate)
    for packet in [*stream.encode(frame), *stream.encode()]:
        output.mux(packet)


def _cover_stream(output: av.container.OutputContainer) -> VideoStream:
    stream = output.add_stream("mjpeg", rate=1)
    assert isinstance(stream, VideoStream)
    stream.width, stream.height = _SIZE
    stream.pix_fmt = "yuvj420p"
    stream.disposition = Disposition.attached_pic
    return stream


def _mux_cover(output: av.container.OutputContainer, stream: VideoStream) -> None:
    packet = av.Packet(_placed_frame(0))
    packet.stream, packet.pts, packet.dts = stream, 0, 0
    packet.time_base, packet.is_keyframe = Fraction(1, 1), True
    output.mux(packet)


def with_stream_data(avi: bytes, data: bytes) -> bytes:
    """Give the first stream of an AVI clip a chunk «strd», where some cameras write an EXIF block.

    Args:
        avi: The clip's bytes.
        data: What the chunk holds.

    Returns:
        The clip's bytes with the chunk after the stream's format, and the sizes around it grown.
    """
    chunk = b"strd" + len(data).to_bytes(4, "little") + data + bytes(len(data) % 2)
    return bytes(_after_the_format(avi, chunk))


def with_format_extra(avi: bytes, extra: bytes) -> bytes:
    """Add bytes after the picture format of an AVI's first stream, where FFmpeg reads a header.

    Args:
        avi: The clip's bytes.
        extra: An even number of bytes, which follow the 40 of the picture format.

    Returns:
        The clip's bytes with the longer chunk «strf», and the sizes around it grown.
    """
    grown = _after_the_format(avi, extra)
    at = grown.index(b"strf") + 4
    _grow_size(grown, at, len(extra))
    return bytes(grown)


def _after_the_format(avi: bytes, added: bytes) -> bytearray:
    """Put bytes after the format of the first stream, and grow the lists that hold them."""
    form = avi.index(b"strf")
    end = form + 8 + int.from_bytes(avi[form + 4 : form + 8], "little")
    grown = bytearray(avi[:end] + added + avi[end:])
    # The sizes of the file, of the list of headers and of the stream's list.
    for at in (4, grown.index(b"hdrl") - 4, grown.index(b"strl") - 4):
        _grow_size(grown, at, len(added))
    return grown


def _grow_size(avi: bytearray, at: int, by: int) -> None:
    size = int.from_bytes(avi[at : at + 4], "little") + by
    avi[at : at + 4] = size.to_bytes(4, "little")


def opened_on_a_recovery_point(container: str) -> bytes:
    """Make an H.264 clip whose first picture is no clean start, as a split recording can begin.

    A clean start is a picture that the stream marks as one (an IDR picture), from which a decoder
    needs no earlier picture. x264 marks the first picture of this clip with a recovery point, a
    message of an SEI unit without which a decoder shows no picture of the clip.

    Args:
        container: FFmpeg's name of the container.

    Returns:
        The clip's bytes, from the second key picture of a clip with open groups of pictures.
    """
    options = {"x264-params": "open-gop=1:keyint=5:min-keyint=5:scenecut=0:log-level=none"}
    whole = io.BytesIO()
    with av.open(whole, "w", format=container) as output:
        stream = output.add_stream("libx264", rate=_RATE, options=options)
        assert isinstance(stream, VideoStream)
        stream.width, stream.height, stream.pix_fmt = *_SIZE, "yuv420p"
        for index in range(2 * PICTURES):
            frame = av.VideoFrame(*_SIZE, "yuv420p")
            for plane in frame.planes:
                plane.update(bytes([index * 15]) * plane.buffer_size)
            output.mux(stream.encode(frame))
        output.mux(stream.encode())
    whole.seek(0)
    rest = io.BytesIO()
    with av.open(whole, "r") as clip, av.open(rest, "w", format=container) as output:
        copy = output.add_stream_from_template(clip.streams.video[0])
        keys = 0
        for packet in clip.demux(video=0):
            keys += bool(packet.size and packet.is_keyframe)
            if packet.size and keys > 1:
                packet.stream = copy
                output.mux(packet)
    return rest.getvalue()
