"""Invented media samples, one for each format that Media reads, made by the tests themselves.

The repository holds no real media, so each test makes the small photos and clips it needs
(C23 of D-1066, D-1107). The clips use FFmpeg's own encoders, which an LGPL build of FFmpeg
also holds, so the samples need no GPL encoder.
"""

import hashlib
import io
from collections.abc import Mapping
from pathlib import Path
from typing import Final

import av
import av.container
import pillow_heif
from av.video.stream import VideoStream
from PIL import ExifTags, Image

PHOTO_TIME: Final = "2025:05:16 14:11:02"
"""The EXIF time of every invented photo, in the form that a camera writes."""

CLIP_TIME: Final = "2025-05-16T14:11:02.000000Z"
"""The start time of every invented clip, marked UTC as MP4 marks it."""

CLIP_FRAMES: Final = 10
"""The frames of an invented clip, at ten a second: a clip of one second."""

MAKE: Final = "ACME"
MODEL: Final = "TR-1"
SERIAL_NUMBER: Final = "SN0042"

ZERO_POSITION: Final = ((0.0, 0.0, 0.0), (0.0, 0.0, 0.0))
"""The GPS block of a camera without a GPS receiver: zero latitude and zero longitude."""

INVENTED_POSITION: Final = ((10.0, 30.0, 0.0), (75.0, 15.0, 0.0))
"""An invented position, 10°30' and 75°15', far from any real station."""

HEIC_ENCODER_SETTINGS: Final[dict[str, str]] = {}
"""x265's own settings for each HEIC photo, which the plugin tests.support.one_thread fills."""

type Position = tuple[tuple[float, float, float], tuple[float, float, float]]


def exif(
    time: str | None = PHOTO_TIME,
    position: Position | None = None,
    *,
    file_time: str | None = None,
    digitized: str | None = None,
    sub_seconds: str | None = None,
) -> Image.Exif:
    """Make the EXIF block of an invented photo, with the invented camera's tags.

    Args:
        time: The original time, DateTimeOriginal, or None for a photo without a time.
        position: The latitude and longitude to write, or None for no GPS block.
        file_time: DateTime, which a program rewrites when it edits the file; by default the
            original time.
        digitized: DateTimeDigitized, or None to leave it out.
        sub_seconds: SubsecTimeOriginal, the fraction of a second that a burst writes.

    Returns:
        The EXIF block.
    """
    tags = Image.Exif()
    tags[ExifTags.Base.Make] = MAKE
    tags[ExifTags.Base.Model] = MODEL
    details = tags.get_ifd(ExifTags.IFD.Exif)
    details[ExifTags.Base.BodySerialNumber] = SERIAL_NUMBER
    # TIFF keeps only the first block of tags, so the time also goes where it reads it.
    if (file_time or time) is not None:
        tags[ExifTags.Base.DateTime] = file_time or time
    if time is not None:
        details[ExifTags.Base.DateTimeOriginal] = time
    if digitized is not None:
        details[ExifTags.Base.DateTimeDigitized] = digitized
    if sub_seconds is not None:
        details[ExifTags.Base.SubsecTimeOriginal] = sub_seconds
    if position is not None:
        gps = tags.get_ifd(ExifTags.IFD.GPSInfo)
        gps[ExifTags.GPS.GPSLatitudeRef] = "N"
        gps[ExifTags.GPS.GPSLatitude] = position[0]
        gps[ExifTags.GPS.GPSLongitudeRef] = "W"
        gps[ExifTags.GPS.GPSLongitude] = position[1]
    return tags


def photo(
    format_name: str, *, tags: Image.Exif | None = None, size: tuple[int, int] = (64, 48)
) -> bytes:
    """Make an invented photo in one of Pillow's formats, with noise so that it compresses little.

    Args:
        format_name: Pillow's name of the format, such as ``JPEG`` or ``WEBP``.
        tags: The EXIF block, such as ``exif(time=None)``; by default ``exif()``.
        size: The width and height in pixels.

    Returns:
        The photo's bytes.
    """
    buffer = io.BytesIO()
    image = Image.effect_noise(size, 40).convert("RGB")
    image.save(buffer, format_name, exif=tags if tags is not None else exif())
    return buffer.getvalue()


def heic(
    *,
    time: str | None = PHOTO_TIME,
    size: tuple[int, int] = (64, 48),
    position: Position | None = None,
) -> bytes:
    """Make an invented HEIC photo, as a phone takes.

    Args:
        time: The original time, or None for a photo without a time.
        size: The width and height in pixels.
        position: The latitude and longitude to write, or None for no GPS block.

    Returns:
        The photo's bytes.
    """
    buffer = io.BytesIO()
    image = Image.effect_noise(size, 40).convert("RGB")
    tags = exif(time, position).tobytes()
    pillow_heif.from_pillow(image).save(
        buffer, format="HEIF", exif=tags, enc_params=HEIC_ENCODER_SETTINGS
    )
    return buffer.getvalue()


def heic_with_lost_pixels() -> bytes:
    """Make an invented HEIC photo whose coded pixels are zeros, as a damaged card returns them.

    Its boxes and its EXIF block stay whole, so pillow-heif opens it and fails only to decode it.

    Returns:
        The photo's bytes.
    """
    content = bytearray(heic(size=(256, 192)))
    pixels = content.index(b"mdat") + 4
    # The EXIF item follows the pixels in the media box: an offset of 4 bytes and «Exif\0\0»
    # come before its TIFF header.
    exif_item = content.index(b"MM\x00*", pixels) - 10
    content[pixels:exif_item] = bytes(exif_item - pixels)
    return bytes(content)


def clip(
    container: str,
    codec: str,
    *,
    tags: Mapping[str, str] | None = None,
    size: tuple[int, int] = (64, 48),
    options: Mapping[str, str] | None = None,
) -> bytes:
    """Make an invented clip of one second at ten frames a second, each frame a flat shade.

    Args:
        container: FFmpeg's name of the container, such as ``mp4`` or ``avi``.
        codec: FFmpeg's name of a built-in encoder, such as ``mpeg4``.
        tags: The container's tags; by default only its start time.
        size: The width and height in pixels.
        options: The muxer's options, such as ``{"live": "1"}`` for Matroska without a length.

    Returns:
        The clip's bytes.
    """
    buffer = io.BytesIO()
    with av.open(buffer, "w", format=container, options=dict(options or {})) as output:
        for key, value in (tags if tags is not None else {"creation_time": CLIP_TIME}).items():
            output.metadata[key] = value
        _write_frames(output, _video_stream(output, codec, size))
    return buffer.getvalue()


def matroska_clip(tags: Mapping[str, str], stream_tags: Mapping[str, str]) -> bytes:
    """Make an invented Matroska clip whose container and video stream each keep their own tags.

    Args:
        tags: The container's tags.
        stream_tags: The video stream's tags.

    Returns:
        The clip's bytes.
    """
    buffer = io.BytesIO()
    with av.open(buffer, "w", format="matroska") as output:
        for key, value in tags.items():
            output.metadata[key] = value
        stream = _video_stream(output, "mpeg4", (64, 48))
        for key, value in stream_tags.items():
            stream.metadata[key] = value
        _write_frames(output, stream)
    return buffer.getvalue()


def _write_frames(output: av.container.OutputContainer, stream: VideoStream) -> None:
    """Write the clip's frames, each a flat shade, and flush the encoder."""
    for index in range(CLIP_FRAMES):
        frame = av.VideoFrame(stream.width, stream.height, "yuv420p")
        for plane in frame.planes:
            plane.update(bytes([index * 20 % 256]) * plane.buffer_size)
        for packet in stream.encode(frame):
            output.mux(packet)
    for packet in stream.encode():
        output.mux(packet)


def _video_stream(
    output: av.container.OutputContainer, codec: str, size: tuple[int, int]
) -> VideoStream:
    stream = output.add_stream(codec, rate=10)
    assert isinstance(stream, VideoStream), codec
    # The encoder keeps FFmpeg's own count of threads, even under the limits of the check
    # «tests» (D-1119): one thread writes other bytes, 1,396 against 1,530 for an MPEG-4 clip
    # of 64 by 48 pixels, and the tests' samples must stay the same.
    stream.width, stream.height = size
    stream.pix_fmt = "yuv420p"
    return stream


def _noise_frame(index: int, size: tuple[int, int]) -> av.VideoFrame:
    """Make a frame of invented noise, which compresses little, so the frames fill the clip."""
    frame = av.VideoFrame(size[0], size[1], "yuv420p")
    for number, plane in enumerate(frame.planes):
        seed = f"frame {index}, plane {number}".encode()
        plane.update(hashlib.shake_256(seed).digest(plane.buffer_size))
    return frame


def indexed_first_mp4(path: Path, frames: int = 30) -> bytes:
    """Make an MP4 clip whose index box comes first, so a cut keeps the clip openable.

    MP4's muxer moves the index to the front only in a file it can read again, so the clip
    goes through a file.

    Args:
        path: Where to write the clip; the test's own folder.
        frames: How many frames the clip holds.

    Returns:
        The clip's bytes.
    """
    with av.open(path, "w", format="mp4", options={"movflags": "faststart"}) as output:
        output.metadata["creation_time"] = CLIP_TIME
        stream = _video_stream(output, "mpeg4", (64, 48))
        for index in range(frames):
            for packet in stream.encode(_noise_frame(index, (64, 48))):
                output.mux(packet)
        for packet in stream.encode():
            output.mux(packet)
    return path.read_bytes()


def video_packets(content: bytes) -> list[tuple[int, int]]:
    """Give the position and size of each packet of a clip's video, so a test can cut it there.

    Args:
        content: The clip's bytes.

    Returns:
        The position in the file and the size of each packet, in the order FFmpeg reads them.
    """
    with av.open(io.BytesIO(content), mode="r") as container:
        stream = container.streams.video[0]
        return [
            (packet.pos, packet.size)
            for packet in container.demux(stream)
            if packet.size and packet.pos is not None
        ]


def sound() -> bytes:
    """Make an invented WAV recording of a tenth of a second of silence.

    Returns:
        The recording's bytes.
    """
    buffer = io.BytesIO()
    with av.open(buffer, "w", format="wav") as output:
        stream = output.add_stream("pcm_s16le", rate=8000)
        frame = av.AudioFrame(format="s16", layout="mono", samples=800)
        frame.planes[0].update(bytes(1600))
        frame.sample_rate = 8000
        for packet in stream.encode(frame):
            output.mux(packet)
        for packet in stream.encode():
            output.mux(packet)
    return buffer.getvalue()
