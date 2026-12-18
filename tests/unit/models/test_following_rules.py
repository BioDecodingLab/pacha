"""The rules that choose where the filling model starts and what it replaces (UC-02 V1.5, V14.2).

A property-based test generates the boxes of a track on the photos and the frames of one clip, and
checks what every plan must keep true, as Robust Python's Chapter 23 shows. Two cases fix the
rule that a generator would only brush against: a fill never joins a photo to a clip.
"""

import dataclasses
import datetime as dt
import uuid
from typing import Final

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.models.following_rules import (
    Course,
    MirroredBox,
    known_boxes,
    placement_plan,
    stretch_plan,
)
from pacha.shared_kernel.dtos import Box
from pacha.shared_kernel.enumerations import BoxKind
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    MediaId,
    ObservationId,
    PersonId,
    RecordId,
)

_PHOTOS: Final = [MediaId(uuid.UUID(int=number)) for number in range(1, 4)]
_CLIP: Final = MediaId(uuid.UUID(int=99))
_COURSE: Final = Course((*_PHOTOS, _CLIP), frozenset({_CLIP}))
_BOX: Final = Box(bbox_x=0.1, bbox_y=0.1, bbox_width=0.2, bbox_height=0.2)
# A frame of the course: a photo, or one of five instants of the clip.
_FRAMES: Final = [(photo, None) for photo in _PHOTOS] + [
    (_CLIP, step * 100_000) for step in range(5)
]


_HER: Final = PersonId(uuid.UUID(int=500))
_ANOTHER: Final = PersonId(uuid.UUID(int=501))
_ANSWERS: Final = {
    _HER: ObservationId(uuid.UUID(int=600)),
    _ANOTHER: ObservationId(uuid.UUID(int=601)),
}


def _record(number: int) -> RecordId:
    return RecordId(uuid.UUID(int=number))


def _box(number: int, frame: int, kind: BoxKind, *, author: PersonId = _HER) -> MirroredBox:
    medium, instant = _FRAMES[frame]
    return MirroredBox(
        record=_record(number),
        medium=medium,
        instant=instant,
        box=_BOX,
        kind=kind,
        score=None,
        observation=_ANSWERS[author],
        assignment=AssignmentId(uuid.UUID(int=700)),
        author=author,
        recorded_at=dt.datetime(2030, 1, 1, 0, 0, number, tzinfo=dt.UTC),
    )


_TRACKS = st.lists(
    st.tuples(st.integers(0, len(_FRAMES) - 1), st.sampled_from(BoxKind)),
    min_size=1,
    max_size=12,
).map(lambda each: [_box(number, frame, kind) for number, (frame, kind) in enumerate(each)])


def _key(box: MirroredBox) -> tuple[int, int]:
    key = _COURSE.key(box.medium, box.instant)
    assert key is not None
    return key


@given(_TRACKS)
def test_the_known_boxes_come_in_time_order_one_for_each_frame_and_none_is_filled(
    track: list[MirroredBox],
) -> None:
    known = known_boxes(_COURSE, track)

    keys = [key for key, _ in known]
    assert keys == sorted(set(keys))
    assert all(box.kind is not BoxKind.FILLED for _, box in known)


@given(_TRACKS, st.data())
def test_a_placement_plan_starts_from_the_nearest_known_boxes_and_replaces_only_filled_ones(
    track: list[MirroredBox], data: st.DataObject
) -> None:
    candidates = [box for _, box in known_boxes(_COURSE, track)]
    if not candidates:
        return
    placed = data.draw(st.sampled_from(candidates))

    plan = placement_plan(_COURSE, track, placed.record)

    assert plan is not None
    assert plan.anchor == placed
    assert placed in plan.known
    keys = [_key(box) for box in plan.known]
    assert keys == sorted(keys)
    series = _COURSE.series(placed.medium)
    assert {_COURSE.series(box.medium) for box in plan.known} == {series}
    same = [key for key, box in known_boxes(_COURSE, track) if _COURSE.series(box.medium) == series]
    # Nothing known lies between two boxes of the plan, so each is the nearest of its side.
    assert [each for each in same if keys[0] <= each <= keys[-1]] == keys
    assert plan.follow_before == (keys[0] == same[0] and plan.span[0] is None)
    assert plan.follow_after == (keys[-1] == same[-1] and plan.span[1] is None)
    low, high = plan.span
    for box in plan.replaced:
        assert box.kind is BoxKind.FILLED
        assert _COURSE.series(box.medium) == series
        assert low is None or _key(box) > low
        assert high is None or _key(box) < high


def test_a_later_box_on_a_frame_takes_the_frame_from_the_earlier_one() -> None:
    first, second = _box(1, 0, BoxKind.PLACED), _box(2, 0, BoxKind.PLACED)

    assert placement_plan(_COURSE, [first, second], first.record) is None
    assert placement_plan(_COURSE, [first, second], second.record) is not None


def test_of_two_boxes_on_a_frame_the_later_record_wins_whatever_its_identifier() -> None:
    earlier = dataclasses.replace(_box(1, 0, BoxKind.PLACED), record=_record(900))
    later = dataclasses.replace(_box(2, 0, BoxKind.PLACED), record=_record(100))

    assert placement_plan(_COURSE, [earlier, later], later.record) is not None
    assert placement_plan(_COURSE, [earlier, later], earlier.record) is None


def test_of_two_records_made_at_one_time_the_greater_identifier_wins_in_any_order_of_arrival() -> (
    None
):
    at = dt.datetime(2030, 1, 1, tzinfo=dt.UTC)
    low = dataclasses.replace(_box(1, 0, BoxKind.PLACED), record=_record(100), recorded_at=at)
    high = dataclasses.replace(_box(2, 0, BoxKind.PLACED), record=_record(200), recorded_at=at)

    assert placement_plan(_COURSE, [high, low], high.record) is not None
    assert placement_plan(_COURSE, [low, high], high.record) is not None
    assert placement_plan(_COURSE, [high, low], low.record) is None


def test_a_filled_box_is_no_box_to_start_from() -> None:
    filled = _box(1, 0, BoxKind.FILLED)

    assert placement_plan(_COURSE, [filled], filled.record) is None


def test_a_plan_never_joins_a_photo_to_a_clip() -> None:
    photo, clip = _box(1, 0, BoxKind.PLACED), _box(2, 3, BoxKind.PLACED)

    plan = placement_plan(_COURSE, [photo, clip], clip.record)

    assert plan is not None
    assert plan.known == (clip,)
    assert (
        stretch_plan(_COURSE, [photo, clip], ((photo.medium, None), (clip.medium, 0)), _HER) is None
    )


def test_a_stretch_plan_needs_a_known_box_on_each_end_and_replaces_what_lies_between() -> None:
    first, last = _box(1, 3, BoxKind.PLACED), _box(2, 7, BoxKind.PLACED)
    inside, outside = _box(3, 5, BoxKind.FILLED), _box(4, 3, BoxKind.FILLED)
    ends = ((_CLIP, 0), (_CLIP, 400_000))

    plan = stretch_plan(_COURSE, [first, last, inside, outside], ends, _HER)

    assert plan is not None
    assert plan.known == (first, last)
    assert (plan.follow_before, plan.follow_after) == (False, False)
    assert plan.replaced == (inside,)
    assert stretch_plan(_COURSE, [first], ends, _HER) is None


@pytest.mark.parametrize(
    ("kinds", "anchor"),
    [
        ((BoxKind.DETECTED, BoxKind.PLACED), 1),
        ((BoxKind.PLACED, BoxKind.DETECTED), 0),
        ((BoxKind.PLACED, BoxKind.PLACED), 0),
        ((BoxKind.DETECTED, BoxKind.DETECTED), 0),
    ],
    ids=["placed last", "placed first", "both placed", "both proposed"],
)
def test_a_stretch_plan_joins_the_answer_of_the_end_that_a_person_placed_and_else_the_first(
    kinds: tuple[BoxKind, BoxKind], anchor: int
) -> None:
    ends = ((_CLIP, 0), (_CLIP, 400_000))
    boxes = [_box(1, 3, kinds[0]), _box(2, 7, kinds[1])]

    plan = stretch_plan(_COURSE, boxes, ends, _HER)

    assert plan is not None
    assert plan.anchor == boxes[anchor]


def test_a_stretch_whose_ends_are_filled_boxes_is_planned_between_them() -> None:
    """UC-02 V14.3: she marks a stretch between two frames where the box is right."""
    first, last = _box(1, 3, BoxKind.FILLED), _box(2, 7, BoxKind.FILLED)
    inside = _box(3, 5, BoxKind.FILLED)
    ends = ((_CLIP, 0), (_CLIP, 400_000))

    plan = stretch_plan(_COURSE, [first, last, inside], ends, _HER)

    assert plan is not None
    assert plan.known == (first, last)
    assert plan.replaced == (inside,)
    assert plan.anchor == first
    assert (plan.follow_before, plan.follow_after) == (False, False)


@pytest.mark.parametrize(
    ("kinds", "anchor"),
    [
        ((BoxKind.DETECTED, BoxKind.FILLED), 1),
        ((BoxKind.FILLED, BoxKind.DETECTED), 0),
        ((BoxKind.FILLED, BoxKind.FILLED), 0),
        ((BoxKind.FILLED, BoxKind.PLACED), 0),
    ],
    ids=["filled last", "filled first", "both filled", "filled then placed"],
)
def test_a_stretch_plan_takes_the_answer_of_a_filled_end_since_it_carries_hers(
    kinds: tuple[BoxKind, BoxKind], anchor: int
) -> None:
    boxes = [_box(1, 3, kinds[0]), _box(2, 7, kinds[1])]

    plan = stretch_plan(_COURSE, boxes, ((_CLIP, 0), (_CLIP, 400_000)), _HER)

    assert plan is not None
    assert plan.anchor == boxes[anchor]


def test_a_box_that_a_person_placed_keeps_its_frame_against_a_later_filled_box() -> None:
    placed = _box(1, 3, BoxKind.PLACED)
    filled_later = _box(2, 3, BoxKind.FILLED)
    last = _box(3, 7, BoxKind.PLACED)

    plan = stretch_plan(_COURSE, [placed, filled_later, last], ((_CLIP, 0), (_CLIP, 400_000)), _HER)

    assert plan is not None
    assert plan.known == (placed, last)


def test_of_two_filled_boxes_on_an_end_the_later_one_bounds_the_stretch() -> None:
    earlier, later = _box(1, 3, BoxKind.FILLED), _box(2, 3, BoxKind.FILLED)
    last = _box(3, 7, BoxKind.PLACED)

    plan = stretch_plan(_COURSE, [later, earlier, last], ((_CLIP, 0), (_CLIP, 400_000)), _HER)

    assert plan is not None
    assert plan.known == (later, last)


def test_a_stretch_plan_needs_a_box_on_each_end_whatever_its_kind() -> None:
    first = _box(1, 3, BoxKind.FILLED)
    ends = ((_CLIP, 0), (_CLIP, 400_000))

    assert stretch_plan(_COURSE, [first], ends, _HER) is None
    assert stretch_plan(_COURSE, [_box(2, 7, BoxKind.FILLED)], ends, _HER) is None


def test_a_placement_plan_leaves_the_boxes_of_another_annotator_alone() -> None:
    """She places a box inside a stretch that another annotator filled."""
    others = [
        _box(1, 3, BoxKind.PLACED, author=_ANOTHER),
        _box(2, 7, BoxKind.PLACED, author=_ANOTHER),
        *(
            _box(number, frame, BoxKind.FILLED, author=_ANOTHER)
            for number, frame in ((3, 4), (4, 6))
        ),
    ]
    hers = _box(9, 5, BoxKind.PLACED)

    plan = placement_plan(_COURSE, [*others, hers], hers.record)

    assert plan is not None
    assert plan.known == (hers,)
    assert not plan.replaced
    assert (plan.follow_before, plan.follow_after, plan.span) == (True, True, (None, None))


def test_a_placement_plan_replaces_only_the_boxes_that_the_model_filled_for_her() -> None:
    hers = _box(1, 3, BoxKind.PLACED)
    filled_for_her = _box(2, 5, BoxKind.FILLED)
    filled_for_another = _box(3, 6, BoxKind.FILLED, author=_ANOTHER)

    plan = placement_plan(_COURSE, [hers, filled_for_her, filled_for_another], hers.record)

    assert plan is not None
    assert plan.replaced == (filled_for_her,)


def test_a_stretch_plan_replaces_only_the_boxes_that_the_model_filled_for_her() -> None:
    first, last = _box(1, 3, BoxKind.PLACED), _box(2, 7, BoxKind.PLACED)
    filled_for_her = _box(3, 5, BoxKind.FILLED)
    filled_for_another = _box(4, 6, BoxKind.FILLED, author=_ANOTHER)

    plan = stretch_plan(
        _COURSE,
        [first, last, filled_for_her, filled_for_another],
        ((_CLIP, 0), (_CLIP, 400_000)),
        _HER,
    )

    assert plan is not None
    assert plan.replaced == (filled_for_her,)


def test_a_stretch_plan_takes_her_box_on_an_end_that_another_annotator_also_holds() -> None:
    """A later box of another annotator shares the frame where her stretch ends."""
    hers, last = _box(1, 3, BoxKind.PLACED), _box(2, 7, BoxKind.PLACED)
    theirs = _box(3, 3, BoxKind.PLACED, author=_ANOTHER)

    plan = stretch_plan(_COURSE, [hers, last, theirs], ((_CLIP, 0), (_CLIP, 400_000)), _HER)

    assert plan is not None
    assert plan.known == (hers, last)
    assert plan.anchor == hers
    assert stretch_plan(_COURSE, [last, theirs], ((_CLIP, 0), (_CLIP, 400_000)), _HER) is None


def test_a_box_that_the_detector_proposed_bounds_the_plan_of_any_annotator() -> None:
    """FF10: the detector's boxes belong to no annotator, so each annotator's plan reads them."""
    detected = _box(1, 3, BoxKind.DETECTED, author=_ANOTHER)
    hers = _box(2, 5, BoxKind.PLACED)

    plan = placement_plan(_COURSE, [detected, hers], hers.record)

    assert plan is not None
    assert plan.known == (detected, hers)


def test_a_placement_plan_of_a_box_that_the_track_does_not_hold_is_none() -> None:
    assert placement_plan(_COURSE, [_box(1, 3, BoxKind.PLACED)], _record(99)) is None


_MIXED = st.lists(
    st.tuples(
        st.integers(0, len(_FRAMES) - 1),
        st.sampled_from(BoxKind),
        st.sampled_from([_HER, _ANOTHER]),
    ),
    min_size=1,
    max_size=12,
).map(
    lambda each: [
        _box(number, frame, kind, author=author)
        for number, (frame, kind, author) in enumerate(each)
    ]
)


@given(_MIXED, st.data())
def test_no_plan_reads_or_replaces_a_box_of_another_annotator(
    track: list[MirroredBox], data: st.DataObject
) -> None:
    mine = [box for box in track if box.author == _HER]
    placed = [box for box in mine if box.kind is BoxKind.PLACED]
    if not placed:
        return
    chosen = data.draw(st.sampled_from(placed))
    first, last = data.draw(st.sampled_from(_FRAMES)), data.draw(st.sampled_from(_FRAMES))

    plans = (
        placement_plan(_COURSE, track, chosen.record),
        stretch_plan(_COURSE, track, (first, last), _HER),
    )

    for plan in plans:
        for box in () if plan is None else (*plan.known, *plan.replaced):
            assert box.author == _HER or box.kind is BoxKind.DETECTED
