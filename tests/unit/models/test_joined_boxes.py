"""The joining of a sequence's boxes into tracks, on boxes that a detector could give.

The boxes of the examples are 0.1 wide and 0.1 high, so a box's left edge tells its place.
"""

import random
import uuid
from collections import Counter, defaultdict
from typing import Final

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.models.joined_boxes import FoundBox, join_boxes
from pacha.shared_kernel.boxes import Frame
from pacha.shared_kernel.identifiers import MediaId

_THRESHOLD: Final = 0.2
_ORDER: Final[tuple[Frame, ...]] = tuple((MediaId(uuid.UUID(int=at)), None) for at in range(1, 5))

_boxes = st.lists(
    st.builds(
        FoundBox,
        frame=st.sampled_from(_ORDER),
        rectangle=st.tuples(
            st.floats(0, 0.7), st.floats(0, 0.7), st.floats(0.01, 0.3), st.floats(0.01, 0.3)
        ),
        # The ends around the threshold decide which pass reads a box.
        score=st.sampled_from((0.05, 0.19, _THRESHOLD, 0.6, 0.9)),
    ),
    max_size=12,
)


def _box(photo: int, left: float, score: float = 0.9, *, top: float = 0.1) -> FoundBox:
    """Give a box on the numbered photo of the sequence, the first being 1."""
    return FoundBox(_ORDER[photo - 1], (left, top, 0.1, 0.1), score)


def _places(tracks: list[tuple[FoundBox, ...]]) -> set[tuple[tuple[int, float], ...]]:
    """Give each track as the photo number and the left edge of its boxes."""
    return {
        tuple((_ORDER.index(box.frame) + 1, box.rectangle[0]) for box in track) for track in tracks
    }


@given(_boxes)
def test_every_box_lands_on_one_track_that_holds_at_most_one_box_of_a_photo(
    boxes: list[FoundBox],
) -> None:
    tracks = join_boxes(boxes, _ORDER, _THRESHOLD)

    assert Counter(id(box) for track in tracks for box in track) == Counter(map(id, boxes))
    for track in tracks:
        frames = [box.frame for box in track]
        assert frames == sorted(set(frames), key=_ORDER.index)


@given(_boxes, st.randoms(use_true_random=False))
def test_the_order_in_which_the_boxes_come_changes_no_track(
    boxes: list[FoundBox], mixer: random.Random
) -> None:
    mixed = list(boxes)
    mixer.shuffle(mixed)

    again = join_boxes(mixed, _ORDER, _THRESHOLD)

    assert Counter(again) == Counter(join_boxes(boxes, _ORDER, _THRESHOLD))


@given(_boxes)
def test_the_animals_shown_are_as_many_as_the_photo_that_shows_the_most(
    boxes: list[FoundBox],
) -> None:
    tracks = join_boxes(boxes, _ORDER, _THRESHOLD)

    shown = [track for track in tracks if any(box.score >= _THRESHOLD for box in track)]
    on_photo: defaultdict[Frame, int] = defaultdict(int)
    for box in boxes:
        on_photo[box.frame] += box.score >= _THRESHOLD
    assert len(shown) == max(on_photo.values(), default=0)


def test_an_animal_that_moved_past_its_last_box_keeps_its_track() -> None:
    tracks = join_boxes([_box(1, 0.1), _box(2, 0.6)], _ORDER, _THRESHOLD)

    assert _places(tracks) == {((1, 0.1), (2, 0.6))}


def test_two_animals_side_by_side_keep_two_tracks_in_their_places() -> None:
    boxes = [_box(1, 0.1), _box(1, 0.5), _box(2, 0.52), _box(2, 0.12)]

    tracks = join_boxes(boxes, _ORDER, _THRESHOLD)

    assert _places(tracks) == {((1, 0.1), (2, 0.12)), ((1, 0.5), (2, 0.52))}


def test_a_box_that_overlaps_goes_before_a_closer_box_of_another_animal() -> None:
    """Three boxes at the same height; the second animal leaves and a new one comes near."""
    boxes = [_box(1, 0.1), _box(1, 0.4), _box(2, 0.45), _box(2, 0.25)]

    tracks = join_boxes(boxes, _ORDER, _THRESHOLD)

    # The box at 0.25 lies nearer the animal at 0.4 than the animal at 0.1, and the box at 0.45
    # holds that animal by its overlap.
    assert _places(tracks) == {((1, 0.4), (2, 0.45)), ((1, 0.1), (2, 0.25))}


@pytest.mark.parametrize(
    ("left", "joined"),
    [
        # Two boxes 0.1 wide whose left edges lie 0.066 apart share 0.034 of 0.166, so 0.205.
        pytest.param(0.166, True, id="overlap 0.205"),
        # Edges 0.068 apart share 0.032 of 0.168, so 0.19.
        pytest.param(0.168, False, id="overlap 0.19"),
    ],
)
def test_a_box_under_the_threshold_joins_a_track_by_its_overlap_alone(
    left: float, *, joined: bool
) -> None:
    """A weak box may show a leaf, so its nearness alone never makes it part of an animal."""
    tracks = join_boxes([_box(1, 0.1), _box(2, left, 0.1)], _ORDER, _THRESHOLD)

    assert len(tracks) == (1 if joined else 2)


def test_a_weak_box_never_takes_the_photo_of_a_sure_one() -> None:
    boxes = [_box(1, 0.1), _box(2, 0.15, 0.3), _box(2, 0.1, 0.1)]

    tracks = join_boxes(boxes, _ORDER, _THRESHOLD)

    assert _places(tracks) == {((1, 0.1), (2, 0.15)), ((2, 0.1),)}


def test_a_weak_box_of_an_earlier_photo_starts_the_track_it_overlaps() -> None:
    tracks = join_boxes([_box(1, 0.1, 0.1), _box(2, 0.1)], _ORDER, _THRESHOLD)

    assert _places(tracks) == {((1, 0.1), (2, 0.1))}


def test_an_animal_absent_from_a_photo_is_found_again_on_the_next() -> None:
    boxes = [_box(1, 0.1), _box(1, 0.5), _box(2, 0.5), _box(3, 0.5), _box(3, 0.1)]

    tracks = join_boxes(boxes, _ORDER, _THRESHOLD)

    assert _places(tracks) == {((1, 0.1), (3, 0.1)), ((1, 0.5), (2, 0.5), (3, 0.5))}
