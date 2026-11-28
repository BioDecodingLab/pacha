"""Tests of the order of a sequence's frames and of the stretches it defines (UC-02 V7, V14)."""

import datetime as dt
import uuid

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.annotation.frames import FrameOrder
from pacha.shared_kernel.dtos import FrameRef, TrackStretch
from pacha.shared_kernel.errors import InvalidInputError
from pacha.shared_kernel.identifiers import MediaId, TrackId

PHOTOS = tuple(MediaId(uuid.UUID(int=n)) for n in range(1, 4))
CLIP = MediaId(uuid.UUID(int=9))
ORDER = FrameOrder((*PHOTOS, CLIP))
TRACK = TrackId(uuid.UUID(int=77))


def _photo(position: int) -> FrameRef:
    return FrameRef(medium=PHOTOS[position], instant=None)


def _clip(tenths: int) -> FrameRef:
    return FrameRef(medium=CLIP, instant=dt.timedelta(milliseconds=100 * tenths))


def _stretch(first: FrameRef, last: FrameRef) -> TrackStretch:
    return TrackStretch(track=TRACK, first=first, last=last)


def test_a_stretch_holds_its_ends_and_fill_keeps_them_out() -> None:
    stretch = _stretch(_photo(0), _photo(2))

    held = [ORDER.within(_photo(n), stretch) for n in range(3)]
    between = [ORDER.between_ends(_photo(n), stretch) for n in range(3)]

    assert held == [True, True, True]
    assert between == [False, True, False]


def test_a_frame_off_the_sequence_is_refused() -> None:
    stranger = FrameRef(medium=MediaId(uuid.uuid4()), instant=None)

    with pytest.raises(InvalidInputError):
        ORDER.key(stranger)


def test_the_run_from_a_frame_stops_at_the_next_gap_in_the_clip() -> None:
    # Boxes at 0:10,0 to 0:10,5 and again from 0:12,0: the tapir left and came back (V14.4).
    frames = [_clip(n) for n in (*range(100, 106), *range(120, 124))]

    run = ORDER.run_from(_clip(100), frames)

    assert run == frozenset(_clip(n) for n in range(100, 106))


def test_the_run_crosses_to_the_next_photo_and_stops_at_a_skipped_one() -> None:
    frames = [_photo(0), _photo(2)]

    run = ORDER.run_from(_photo(0), frames)

    assert run == frozenset({_photo(0)})


@given(
    tenths=st.lists(st.integers(min_value=0, max_value=150), min_size=1, unique=True),
    start=st.integers(min_value=0, max_value=150),
)
def test_a_run_is_unbroken_and_starts_at_the_first_box_on_or_after_its_frame(
    tenths: list[int], start: int
) -> None:
    frames = [_clip(n) for n in tenths]

    run = sorted(n for n in tenths if _clip(n) in ORDER.run_from(_clip(start), frames))

    later = sorted(n for n in tenths if n >= start)
    assert run == later[: len(run)]
    if later:
        assert run[0] == later[0]


@given(
    first=st.integers(min_value=0, max_value=150),
    last=st.integers(min_value=0, max_value=150),
    frame=st.integers(min_value=0, max_value=150),
)
def test_a_stretch_reads_alike_in_both_directions(first: int, last: int, frame: int) -> None:
    forward = _stretch(_clip(first), _clip(last))
    backward = _stretch(_clip(last), _clip(first))

    assert ORDER.within(_clip(frame), forward) == ORDER.within(_clip(frame), backward)
    assert ORDER.between_ends(_clip(frame), forward) == (
        min(first, last) < frame < max(first, last)
    )


def test_the_shared_frames_follow_the_camera_s_order_once_each() -> None:
    given = [_clip(30), _photo(2), _photo(0), _photo(0)]
    received = [_photo(0), _clip(30), _photo(1)]

    shared = ORDER.shared(given, received)

    assert shared == (_photo(0), _clip(30))


@given(
    given_frames=st.sets(st.integers(min_value=0, max_value=2)),
    received_frames=st.sets(st.integers(min_value=0, max_value=2)),
)
def test_the_shared_frames_are_exactly_those_of_both_groups(
    given_frames: set[int], received_frames: set[int]
) -> None:
    shared = ORDER.shared(map(_photo, given_frames), map(_photo, received_frames))

    assert set(shared) == {_photo(n) for n in given_frames & received_frames}
