"""Which frames of a clip the models read, a rule that the worker and the plan of a run share.

One read frame lies every step from the start of a clip. A step is a second, or n frames of the
clip while the organisation's stride is n (D-252). The read frames are those nearest to 0, 1, 2
and more steps, up to the end of the clip, so a clip of 15 seconds gives 16 of them (D-1114).
"""

import datetime as dt
from fractions import Fraction
from typing import Final

ONE_SECOND: Final = dt.timedelta(seconds=1)
"""The step between two read frames while the organisation has no stride (D-252)."""

PLANNED_FRAME_RATE: Final = Fraction(30)
"""The frames of a second that a plan takes for a stride, since Media keeps no clip's rate.

Common camera traps record 30 frames a second or fewer, so a plan errs toward more time (D-1114).
"""

_MICROSECONDS: Final = 1_000_000


def read_step(stride: int | None, frame_rate: Fraction | None) -> dt.timedelta:
    """Give the time from one read frame of a clip to the next.

    Args:
        stride: The organisation's stride in frames, or None while a coordinator set none.
        frame_rate: The clip's frames in a second, or None when its file does not tell.

    Returns:
        The stride's frames at the clip's rate in whole microseconds, so that every step is
        equal. Without a stride, or without a rate to turn frames into time, a second.
    """
    if stride is None or not frame_rate:
        return ONE_SECOND
    return dt.timedelta(microseconds=round(stride * _MICROSECONDS / frame_rate))


def planned_reads(length: dt.timedelta | None, stride: int | None) -> int:
    """Count the pictures that a plan expects a run to read from one medium.

    Args:
        length: A clip's length; None for a photo and for a clip whose length is unknown.
        stride: The organisation's stride in frames, or None while a coordinator set none.

    Returns:
        The read frames of a clip of that length, and 1 for any medium without a length.
    """
    if length is None:
        return 1
    return length // read_step(stride, PLANNED_FRAME_RATE) + 1
