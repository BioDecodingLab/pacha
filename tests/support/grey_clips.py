"""Invented clips whose frames tell their number by their grey.

A test of the read frames reads the grey of a picture and knows which frame of the clip it came
from, so it can tell which frame the worker took for an instant.
"""

from collections.abc import Mapping, Sequence
from fractions import Fraction
from pathlib import Path
from typing import Final

import av
import numpy as np
from av.video.stream import VideoStream
from PIL import Image

from tests.support.detectors import TINY_INPUT

_DARKEST_LUMA: Final = 16
_LUMA_RANGE: Final = 219
"""The lumas from black to white of a picture in the limited range that cameras record."""

_MILLISECOND: Final = Fraction(1, 1000)
"""The unit of the timestamps of a clip whose frames a test times one by one."""


def grey_clip(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # Each names one part of a clip.
    path: Path,
    frames: int,
    *,
    rate: Fraction | int = 10,
    codec: str = "mpeg4",
    options: Mapping[str, str] | None = None,
    step: int = 6,
    first: int = _DARKEST_LUMA,
    size: tuple[int, int] = (TINY_INPUT, TINY_INPUT),
    times: Sequence[Fraction] | None = None,
) -> Path:
    """Write a clip of flat grey frames, each brighter than the one before it.

    The container follows from the path's suffix, such as MPEG's transport stream for «.mts».

    Args:
        path: The file to write, inside the test's folder.
        frames: The number of frames.
        rate: The frames a second.
        codec: FFmpeg's name of the encoder.
        options: The encoder's options.
        step: The luma that each frame adds to the one before it; the last frame's luma stays
            below 256.
        first: The luma of the first frame; the default is black, and frame_number reads no
            other.
        size: The frames' width and height.
        times: The second at which each frame lies, for a camera that changes its pace; None
            spaces the frames evenly at the rate.

    Returns:
        The path of the written file.
    """
    with av.open(str(path), "w") as output:
        stream = output.add_stream(codec, rate=rate, options=dict(options or {}))
        assert isinstance(stream, VideoStream), codec
        stream.width, stream.height, stream.pix_fmt = *size, "yuv420p"
        if times is not None:
            stream.codec_context.time_base = _MILLISECOND
        for number in range(frames):
            frame = _grey_frame(size, first + number * step)
            if times is not None:
                frame.pts, frame.time_base = round(times[number] / _MILLISECOND), _MILLISECOND
            output.mux(stream.encode(frame))
        output.mux(stream.encode())
    return path


def _grey_frame(size: tuple[int, int], luma: int) -> av.VideoFrame:
    """Make one flat grey frame, whose two colour planes stay neutral."""
    frame = av.VideoFrame(*size, "yuv420p")
    brightness, *colours = frame.planes
    brightness.update(bytes([luma]) * brightness.buffer_size)
    for colour in colours:
        colour.update(bytes([128]) * colour.buffer_size)
    return frame


def frame_number(picture: Image.Image, step: int = 6) -> int:
    """Tell which frame of a grey clip a picture shows, from the grey of its middle pixel.

    Args:
        picture: A picture of a frame that grey_clip wrote.
        step: The step of the luma that grey_clip was given.

    Returns:
        The frame's number, counted from 0.
    """
    grey = int(np.asarray(picture.convert("L"))[picture.height // 2, picture.width // 2])
    return round(grey * _LUMA_RANGE / 255 / step)


def sound_clip(path: Path) -> Path:
    """Write a clip that holds one second of silence and no picture.

    Args:
        path: The file to write, inside the test's folder.

    Returns:
        The path of the written file.
    """
    with av.open(str(path), "w") as output:
        stream = output.add_stream("aac", rate=8000)
        silence = av.AudioFrame(format="fltp", layout="mono", samples=1024)
        silence.sample_rate = 8000
        for plane in silence.planes:
            plane.update(bytes(plane.buffer_size))
        for number in range(8):
            silence.pts = number * silence.samples
            output.mux(stream.encode(silence))
        output.mux(stream.encode())
    return path
