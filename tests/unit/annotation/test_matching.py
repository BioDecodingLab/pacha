"""The rule that finds the tracks of one animal, over plain values (UC-37 main.1, UC-09 main.2).

Each box here is a strip of the photo from its top edge, so the overlap of the whole photo with a
strip is the strip's height, and a test reads the overlap from its own numbers.
"""

import itertools
import uuid
from collections.abc import Mapping

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.annotation.consensus.matching import TrackWork, match_tracks
from pacha.shared_kernel.boxes import Frame, Rectangle
from pacha.shared_kernel.identifiers import MediaId, PersonId, RecordId, TrackId
from pacha.shared_kernel.values import ArrivalKey
from tests.support.bus import stamp_at

HALF = 0.5
"""The line of the default rule."""
PHOTO: Frame = (MediaId(uuid.UUID(int=1)), None)
NEXT_PHOTO: Frame = (MediaId(uuid.UUID(int=2)), None)
SHE, HE, THIRD = (PersonId(uuid.UUID(int=number)) for number in (11, 12, 13))
FIRST, SECOND, LAST = (TrackId(uuid.UUID(int=number)) for number in (21, 22, 23))
WHOLE = 1.0


def arrival_key(minute: int, track: TrackId) -> ArrivalKey:
    """Give the place of a track's record in the arrival order."""
    return ArrivalKey(stamp_at(minute), RecordId(track))


def strip(height: float, top: float = 0.0) -> Rectangle:
    """Give a box as wide as the photo, from a distance under its top edge."""
    return (0.0, top, 1.0, height)


def drawn(
    track: TrackId, person: PersonId, *heights: float, minute: int | None = None
) -> TrackWork:
    """Describe a track that one person drew, with her box on the first photos."""
    boxes = dict(zip((PHOTO, NEXT_PHOTO), map(strip, heights), strict=False))
    # The tracks arrive in the order of their identifiers unless a test says otherwise.
    arrived = arrival_key(track.int if minute is None else minute, track)
    return TrackWork.drawn(track, arrived, frozenset({person}), {person: boxes})


@pytest.mark.parametrize(
    ("height", "joined"), [(0.49, {}), (0.50, {SECOND: FIRST}), (0.51, {SECOND: FIRST})]
)
def test_two_tracks_are_one_animal_from_the_overlap_of_the_rule_on(
    height: float, joined: Mapping[TrackId, TrackId]
) -> None:
    works = [drawn(FIRST, SHE, WHOLE), drawn(SECOND, HE, height)]

    assert match_tracks(works, HALF) == joined


def test_a_person_who_boxed_two_animals_keeps_them_apart_and_the_closer_one_joins() -> None:
    works = [drawn(FIRST, SHE, 0.6), drawn(SECOND, SHE, 0.9), drawn(LAST, HE, WHOLE)]

    assert match_tracks(works, HALF) == {LAST: SECOND}


def test_a_person_who_answered_a_track_without_a_box_also_tells_it_apart_from_hers() -> None:
    his = TrackWork.drawn(
        SECOND, arrival_key(22, SECOND), frozenset({HE, SHE}), {HE: {PHOTO: strip(WHOLE)}}
    )

    assert not match_tracks([drawn(FIRST, SHE, WHOLE), his], HALF)


def test_two_tracks_of_the_detector_never_join_even_through_a_third_track() -> None:
    # Each of two people kept one of the detector's boxes, and the third person's box overlaps
    # both, so only the closer of the two takes the third track.
    detected = [
        TrackWork.by_detector(track, frozenset({person}), {person: {PHOTO: strip(height)}})
        for track, person, height in ((FIRST, SHE, 0.7), (SECOND, HE, 0.8))
    ]

    assert match_tracks([*detected, drawn(LAST, THIRD, WHOLE)], HALF) == {LAST: SECOND}


def test_three_people_whose_boxes_overlap_in_a_chain_boxed_one_animal() -> None:
    # Hers and the third person's share 0.36 alone, and his shares 0.6 with each of them.
    works = [drawn(FIRST, SHE, WHOLE), drawn(SECOND, HE, 0.6), drawn(LAST, THIRD, 0.36)]

    assert match_tracks(works, HALF) == {SECOND: FIRST, LAST: FIRST}


def test_equal_overlaps_join_in_the_order_in_which_the_tracks_arrived() -> None:
    works = [
        drawn(FIRST, SHE, 0.8, minute=9),
        drawn(SECOND, SHE, 0.8, minute=5),
        drawn(LAST, HE, WHOLE, minute=7),
    ]

    # Her second track arrived before her first, so it takes his, and it stays.
    assert match_tracks(works, HALF) == {LAST: SECOND}


def test_one_shared_photo_at_the_line_is_enough_whatever_the_other_photos_show() -> None:
    works = [drawn(FIRST, SHE, WHOLE, WHOLE), drawn(SECOND, HE, 0.60, 0.05)]

    assert match_tracks(works, HALF) == {SECOND: FIRST}


def test_a_track_of_two_people_is_as_close_to_another_as_the_closer_of_the_two() -> None:
    # The two people of the first track boxed 1.0 and 0.62 of the photo. The third person's boxes
    # overlap them by 0.90 and 0.69, and by 0.78 and 0.79, so each order picks another track.
    shared = TrackWork.drawn(
        FIRST,
        arrival_key(1, FIRST),
        frozenset({SHE, HE}),
        {SHE: {PHOTO: strip(WHOLE)}, HE: {PHOTO: strip(0.62)}},
    )

    assert match_tracks([shared, drawn(SECOND, THIRD, 0.78), drawn(LAST, THIRD, 0.90)], HALF) == {
        LAST: FIRST
    }


def test_the_overlap_of_two_tracks_is_the_mean_over_the_photos_that_both_boxed() -> None:
    # Her first track overlaps his whole boxes by 1.0 and 0.1, and her second by 0.6 and 0.6.
    works = [drawn(FIRST, SHE, 1.0, 0.1), drawn(SECOND, SHE, 0.6, 0.6), drawn(LAST, HE, 1.0, 1.0)]

    assert match_tracks(works, HALF) == {LAST: SECOND}


@pytest.mark.parametrize(
    ("his_frame", "joined"),
    [((PHOTO[0], 2_000_000), {SECOND: FIRST}), ((PHOTO[0], 3_000_000), {}), (NEXT_PHOTO, {})],
)
def test_two_boxes_compare_only_on_one_photo_or_at_one_instant_of_a_clip(
    his_frame: Frame, joined: Mapping[TrackId, TrackId]
) -> None:
    works = [
        TrackWork.drawn(
            track,
            arrival_key(track.int, track),
            frozenset({person}),
            {person: {frame: strip(WHOLE)}},
        )
        for track, person, frame in (
            (FIRST, SHE, (PHOTO[0], 2_000_000)),
            (SECOND, HE, his_frame),
        )
    ]

    assert match_tracks(works, HALF) == joined


@st.composite
def _works(draw: st.DrawFn) -> list[TrackWork]:
    """Draw the tracks of a sequence: each from the detector or a person, with boxes on photos."""
    people = st.sampled_from([SHE, HE, THIRD])
    rectangles = st.builds(strip, st.floats(0.05, 0.5), st.floats(0.0, 0.5))
    boxes = st.dictionaries(st.sampled_from([PHOTO, NEXT_PHOTO]), rectangles, max_size=2)
    works = []
    for number in range(1, draw(st.integers(2, 6)) + 1):
        track = TrackId(uuid.UUID(int=number))
        placed = draw(st.dictionaries(people, boxes, min_size=1, max_size=2))
        workers = frozenset(placed)
        if draw(st.booleans()):
            works.append(TrackWork.by_detector(track, workers, placed))
        else:
            arrived = arrival_key(draw(st.integers(0, 3)), track)
            works.append(TrackWork.drawn(track, arrived, workers, placed))
    return works


@given(works=_works(), data=st.data())
def test_every_match_keeps_people_and_detected_tracks_apart_in_any_order_of_the_tracks(
    works: list[TrackWork], data: st.DataObject
) -> None:
    joined = match_tracks(works, HALF)

    assert match_tracks(data.draw(st.permutations(works)), HALF) == joined
    assert not joined.keys() & joined.values()  # The track that stays joins no other.
    of = {each.track: each for each in works}
    for stays in set(joined.values()):
        animal = [of[stays], *(of[track] for track, on in joined.items() if on == stays)]
        for one, other in itertools.combinations(animal, 2):
            assert one.people.isdisjoint(other.people)
            assert not (one.detected and other.detected)
        assert of[stays].arrival == min(each.arrival for each in animal)
