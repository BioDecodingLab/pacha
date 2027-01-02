"""Tests of the rule that says which frames of a clip a run reads, and how many a plan counts."""

import datetime as dt
from fractions import Fraction

import pytest

from pacha.models.read_frames import planned_reads, read_step


@pytest.mark.parametrize(
    ("stride", "rate", "microseconds"),
    [
        (None, Fraction(15), 1_000_000),
        (5, Fraction(15), 333_333),
        (7, Fraction(30000, 1001), 233_567),
        # A clip whose rate PyAV does not know has no frames to count off.
        (5, None, 1_000_000),
    ],
)
def test_the_step_is_a_second_or_the_strides_frames_in_whole_microseconds(
    stride: int | None, rate: Fraction | None, microseconds: int
) -> None:
    assert read_step(stride, rate) == dt.timedelta(microseconds=microseconds)


@pytest.mark.parametrize(
    ("length", "stride", "reads"),
    [
        (None, None, 1),
        (None, 5, 1),
        (dt.timedelta(seconds=15), None, 16),
        (dt.timedelta(seconds=14.9), None, 15),
        # A plan takes 30 frames a second for a stride, so 15 frames are half a second.
        (dt.timedelta(seconds=15), 15, 31),
    ],
)
def test_a_plan_counts_a_clip_as_the_frames_that_a_run_reads_of_it(
    length: dt.timedelta | None, stride: int | None, reads: int
) -> None:
    assert planned_reads(length, stride) == reads
