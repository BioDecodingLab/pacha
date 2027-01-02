"""The frames of a clip that the detector reads, one for each step from the clip's start.

The step and the instants follow pacha.models.read_frames. The clip is decoded once, and only a
read frame becomes a picture, since a conversion of every frame took more than five times as long
on a full HD clip. The next frame is decoded only after the caller took the picture, so a long clip
never fills the memory (UC-33 E3). The instant of a read frame is an exact multiple of the step
and not the time of the frame beside it, because Annotation takes a longer time between two boxes
than the smallest one as a gap, which would cut a track (D-1114).
"""

import datetime as dt
from collections.abc import Generator, Iterable
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path
from typing import Final

import av
from PIL import Image

from pacha.models.read_frames import read_step

_MICROSECOND: Final = dt.timedelta(microseconds=1)
_MICROSECONDS: Final = 1_000_000


@dataclass(frozen=True, slots=True)
class ReadFrame:
    """One frame of a clip that the detector reads.

    Attributes:
        instant: The multiple of the step that the frame stands for, from the start of the clip.
        picture: The picture of the clip's frame nearest to the instant, in RGB.
    """

    instant: dt.timedelta
    picture: Image.Image


@dataclass(frozen=True, slots=True)
class _Decoded:
    """A decoded frame with its time from the clip's first frame."""

    at: dt.timedelta
    frame: av.VideoFrame


def read_frames(clip: Path, stride: int | None) -> Generator[ReadFrame, None, None]:
    """Give the read frames of a clip in the order of their instants.

    Args:
        clip: The clip's file.
        stride: The organisation's stride in frames, or None for one read frame a second.

    Yields:
        Each read frame up to the end of the clip. A clip that breaks off ends where its last
        frame that could be decoded lies.

    Raises:
        av.FFmpegError: No frame of the clip could be read.
    """
    with av.open(str(clip)) as container:
        if not container.streams.video:
            problem = f"the clip {clip.name} holds no picture"
            raise av.FFmpegError(0, problem)
        stream = container.streams.video[0]
        # Frame threads decode a full HD clip on several cores.
        stream.thread_type = "AUTO"
        # PyAV gives an unknown rate as zero, and then no time from one frame to the next can be
        # calculated.
        average = stream.average_rate
        rate = Fraction(average.numerator, average.denominator) if average else None
        interval = _MICROSECOND * round(_MICROSECONDS / rate) if rate else dt.timedelta(0)
        decoded = _timed(container.decode(stream), interval)
        yield from _nearest(decoded, read_step(stride, rate), interval)


def _timed(
    frames: Iterable[av.VideoFrame], interval: dt.timedelta
) -> Generator[_Decoded, None, None]:
    """Give each decoded frame its time from the first one, until the clip breaks off.

    A frame takes its own timestamp while the timestamps rise, and otherwise lies one frame after
    the frame before it, since an AVI file with reordered pictures gives timestamps out of order.
    A clip that breaks off keeps the frames before the break, so only a clip without any frame
    raises.
    """
    origin = dt.timedelta(0)
    latest: dt.timedelta | None = None
    try:
        for frame in frames:
            stamp = (
                None
                if frame.pts is None
                else _MICROSECOND * round(frame.pts * frame.time_base * _MICROSECONDS)
            )
            if latest is None:
                # The instants count from the first frame, since MPEG transport streams, as
                # AVCHD cameras write them, start their timestamps later than zero.
                origin, latest = stamp or dt.timedelta(0), dt.timedelta(0)
            elif stamp is not None and stamp - origin > latest:
                latest = stamp - origin
            else:
                latest += interval
            yield _Decoded(latest, frame)
    except av.FFmpegError:
        if latest is None:
            raise


def _nearest(
    frames: Iterable[_Decoded], step: dt.timedelta, interval: dt.timedelta
) -> Generator[ReadFrame, None, None]:
    """Give, for each multiple of the step, the picture of the decoded frame nearest to it."""
    number = 0
    before: _Decoded | None = None
    for current in frames:
        while (instant := step * number) <= current.at:
            nearest = current
            if before is not None and instant - before.at < current.at - instant:
                nearest = before
            yield ReadFrame(instant, _picture(nearest))
            number += 1
        before = current
    if before is None:
        problem = "the clip holds no frame to read"
        raise av.FFmpegError(0, problem)
    # The clip ends one frame after its last one, and an instant up to there takes that frame.
    while (instant := step * number) <= before.at + interval:
        yield ReadFrame(instant, _picture(before))
        number += 1


def _picture(decoded: _Decoded) -> Image.Image:
    picture: Image.Image = decoded.frame.to_image()  # type: ignore[no-untyped-call]  # PyAV 19 leaves to_image untyped.
    return picture
