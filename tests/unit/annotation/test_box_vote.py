"""The vote that puts an animal's boxes and behaviour spans in force, over plain values (UC-37).

Each box starts at a left side of its own and ends at the right edge of the photo, so a test reads
the side and the overlap of two boxes from its own numbers.
"""

import datetime as dt
import itertools
import uuid

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.annotation.consensus.box_vote import (
    BehaviourSpan,
    BoxVoter,
    HeldBox,
    LearnedWeight,
    PresenceDemand,
    boxes_in_force,
    median_side,
    spans_in_force,
)
from pacha.annotation.consensus.matching import Frame, Rectangle
from pacha.annotation.consensus.rule import Points, points_of
from pacha.shared_kernel.identifiers import MediaId, PersonId

PHOTO: Frame = (MediaId(uuid.UUID(int=1)), None)
NEXT_PHOTO: Frame = (MediaId(uuid.UUID(int=2)), None)
PEOPLE = tuple(PersonId(uuid.UUID(int=number)) for number in range(11, 17))
SHE, HE, THIRD, FOURTH = PEOPLE[:4]
ANNOTATOR = BoxVoter(points_of(0.80), 1)
"""An annotator at her starting reliability, 1.39 points."""
EXPERT = BoxVoter(points_of(0.97), 2)
"""An expert at her starting reliability, 3.48 points, who counts as two people."""
DEFAULT_RULE = PresenceDemand(points_of(0.95), 3, 0.5)
"""The default rule: 2.94 points, three people and half of the area."""
TWO_PEOPLE = PresenceDemand(points_of(0.90), 2, 0.5)
"""A rule that two annotators meet with their 2.77 points."""
NOON = dt.datetime(2030, 1, 1, 12, tzinfo=dt.UTC)


def from_left(left: float) -> Rectangle:
    """Give a box as high as the photo, from a left side to the photo's right edge."""
    return (left, 0.0, 1.0 - left, 1.0)


def on_photo(**lefts: float) -> dict[PersonId, dict[Frame, HeldBox]]:
    """Give people's boxes on one photo by the names of this file, as ``she=0.2``."""
    named = {"she": SHE, "he": HE, "third": THIRD, "fourth": FOURTH}
    return {named[name]: {PHOTO: HeldBox(from_left(left))} for name, left in lefts.items()}


def span(start: float, end: float) -> BehaviourSpan:
    """Give a span by its seconds after noon."""
    return BehaviourSpan(NOON + dt.timedelta(seconds=start), NOON + dt.timedelta(seconds=end))


def annotators(*people: PersonId) -> dict[PersonId, BoxVoter]:
    """Let each of some people bring an annotator's vote."""
    return dict.fromkeys(people, ANNOTATOR)


def test_each_side_of_the_box_is_the_median_of_the_people_who_drew_it() -> None:
    boxes = {
        SHE: {PHOTO: HeldBox((0.20, 0.30, 0.40, 0.40))},
        HE: {PHOTO: HeldBox((0.22, 0.28, 0.40, 0.44))},
        THIRD: {PHOTO: HeldBox((0.30, 0.25, 0.35, 0.44))},
    }

    found = boxes_in_force(boxes, annotators(SHE, HE, THIRD), DEFAULT_RULE)

    # Lefts 0.20, 0.22, 0.30; tops 0.30, 0.28, 0.25; rights 0.60, 0.62, 0.65; bottoms 0.70, 0.72,
    # 0.69. The bottom is hers and the other three sides are his.
    assert found == {PHOTO: pytest.approx((0.22, 0.28, 0.40, 0.42))}


def test_two_equal_boxes_give_their_midpoint() -> None:
    found = boxes_in_force(on_photo(she=0.2, he=0.4), annotators(SHE, HE), TWO_PEOPLE)

    assert found == {PHOTO: pytest.approx(from_left(0.3))}


def test_the_box_that_everyone_keeps_is_the_box_in_force() -> None:
    everyone = {who: {PHOTO: HeldBox((0.1, 0.1, 0.2, 0.2))} for who in (SHE, HE, THIRD)}

    found = boxes_in_force(everyone, annotators(SHE, HE, THIRD), DEFAULT_RULE)

    # In floats the right side less the left one would give a width of 0.20000000000000004.
    assert found == {PHOTO: (0.1, 0.1, 0.2, 0.2)}


def test_a_side_rounds_half_to_even_at_the_sixth_decimal() -> None:
    fine = HeldBox((0.1234565, 0.1234575, 0.5, 0.5))
    everyone = {who: {PHOTO: fine} for who in (SHE, HE, THIRD)}

    found = boxes_in_force(everyone, annotators(SHE, HE, THIRD), DEFAULT_RULE)

    # The right side, 0.6234565, goes down to the even 0.623456, and the bottom up to 0.623458.
    assert found == {PHOTO: (0.123456, 0.123458, 0.5, 0.5)}


def test_another_weight_moves_no_side_that_everyone_shares() -> None:
    # On a photo 1,920 pixels wide, the boxes start at 602, 621 and 610 and all end at 929.
    boxes = {
        who: {PHOTO: HeldBox((left / 1920, 0.25, (929 - left) / 1920, 0.5))}
        for who, left in ((SHE, 602), (HE, 621), (THIRD, 610))
    }
    two = annotators(SHE, HE)

    before = boxes_in_force(boxes, two | {THIRD: BoxVoter(points_of(0.97), 2)}, DEFAULT_RULE)
    after = boxes_in_force(boxes, two | {THIRD: BoxVoter(points_of(0.90), 2)}, DEFAULT_RULE)

    assert before == after != {}


def test_a_side_without_weight_ends_no_gap() -> None:
    nothing, one = Points(0), Points(1)

    assert median_side([(0.1, one), (0.2, nothing), (0.5, one)]) == pytest.approx(0.3)


def test_an_expert_outweighs_two_annotators_until_a_calibration_weighs_their_drawing() -> None:
    boxes = on_photo(she=0.20, he=0.22, third=0.40)
    learned = {
        SHE: BoxVoter(ANNOTATOR.points, 1, LearnedWeight(40)),
        HE: BoxVoter(ANNOTATOR.points, 1, LearnedWeight(70)),
        THIRD: BoxVoter(EXPERT.points, 2, LearnedWeight(60)),
    }

    before = boxes_in_force(boxes, annotators(SHE, HE) | {THIRD: EXPERT}, DEFAULT_RULE)
    after = boxes_in_force(boxes, learned, DEFAULT_RULE)
    one_unknown = boxes_in_force(boxes, learned | {SHE: ANNOTATOR}, DEFAULT_RULE)

    # Her 3.48 points pass the 2.77 of the two annotators. Of 170 learned parts, the first two
    # boxes hold 110. One person without a learned weight returns all three to their points.
    assert before == {PHOTO: pytest.approx(from_left(0.40))}
    assert after == {PHOTO: pytest.approx(from_left(0.22))}
    assert one_unknown == before


@pytest.mark.parametrize(
    ("lefts", "left"),
    [
        # The box of the second person covers this share of the first one's whole photo.
        ({"she": 0.0, "he": 0.51, "third": 0.0}, None),
        ({"she": 0.0, "he": 0.50, "third": 0.0}, 0.0),
        ({"she": 0.0, "he": 0.49, "third": 0.0}, 0.0),
    ],
)
def test_boxes_are_one_from_the_overlap_of_the_rule_on(
    lefts: dict[str, float], left: float | None
) -> None:
    found = boxes_in_force(on_photo(**lefts), annotators(SHE, HE, THIRD), DEFAULT_RULE)

    assert found == ({} if left is None else {PHOTO: pytest.approx(from_left(left))})


def test_two_boxes_apart_give_no_box_between_them() -> None:
    found = boxes_in_force(on_photo(she=0.0, he=0.6), annotators(SHE, HE), TWO_PEOPLE)

    assert not found


@pytest.mark.parametrize("order", list(itertools.permutations((SHE, HE, THIRD))))
def test_a_box_that_matches_two_others_makes_one_candidate_of_the_three(
    order: tuple[PersonId, ...],
) -> None:
    # His box covers 0.6 of hers and the third one 0.6 of his, but the third only 0.36 of hers.
    boxes = on_photo(she=0.0, he=0.4, third=0.64)

    found = boxes_in_force(
        {person: boxes[person] for person in order}, annotators(SHE, HE, THIRD), DEFAULT_RULE
    )

    assert found == {PHOTO: from_left(0.4)}


def test_a_box_far_from_the_detectors_is_one_with_it_on_its_track() -> None:
    kept = HeldBox((0.0, 0.0, 0.4, 0.4), on_detected_track=True)
    moved = HeldBox((0.5, 0.5, 0.4, 0.4), on_detected_track=True)
    drawn_apart = HeldBox(moved.box)
    others = {SHE: {PHOTO: kept}, HE: {PHOTO: kept}}
    people = annotators(SHE, HE, THIRD)

    assert boxes_in_force(others | {THIRD: {PHOTO: moved}}, people, DEFAULT_RULE) == {
        PHOTO: pytest.approx(kept.box)
    }
    assert not boxes_in_force(others | {THIRD: {PHOTO: drawn_apart}}, people, DEFAULT_RULE)


def test_a_person_without_a_box_on_a_photo_votes_absent_there() -> None:
    boxes = on_photo(she=0.2, he=0.2, third=0.2, fourth=0.2)
    boxes[FOURTH] = {NEXT_PHOTO: HeldBox(from_left(0.2))}
    people = annotators(SHE, HE, THIRD, FOURTH)

    # Three against one leave 2.77 points of the 2.94 that the target asks.
    assert not boxes_in_force(boxes, people, DEFAULT_RULE)
    del boxes[FOURTH]
    assert list(boxes_in_force(boxes, people, DEFAULT_RULE)) == [PHOTO]


def test_a_person_who_holds_no_box_of_the_animal_changes_none() -> None:
    boxes = on_photo(she=0.2, he=0.2, third=0.2)
    three = annotators(SHE, HE, THIRD)

    with_an_expert = boxes_in_force({**boxes, FOURTH: {}}, three | {FOURTH: EXPERT}, DEFAULT_RULE)

    assert with_an_expert == boxes_in_force(boxes, three, DEFAULT_RULE) != {}


def test_the_box_of_a_person_without_a_vote_neither_counts_nor_moves_the_others() -> None:
    boxes = on_photo(she=0.2, he=0.2, third=0.2)

    with_hers = boxes_in_force(
        {**boxes, **on_photo(fourth=0.4)}, annotators(SHE, HE, THIRD), DEFAULT_RULE
    )

    assert with_hers == {PHOTO: pytest.approx(from_left(0.2))}


@pytest.mark.parametrize(
    ("points", "minimum", "there"),
    [(1_500_000, 2, True), (1_499_999, 2, False), (1_500_000, 3, False)],
)
def test_a_box_needs_the_target_and_the_people_of_the_rule(
    points: int, minimum: int, *, there: bool
) -> None:
    voter = BoxVoter(Points(points), 1)
    demand = PresenceDemand(Points(3_000_000), minimum, 0.5)

    found = boxes_in_force(on_photo(she=0.2, he=0.2), {SHE: voter, HE: voter}, demand)

    assert bool(found) is there


def test_an_expert_counts_as_two_of_the_people_who_agree() -> None:
    found = boxes_in_force(on_photo(she=0.2, he=0.2), {SHE: EXPERT, HE: ANNOTATOR}, DEFAULT_RULE)

    assert list(found) == [PHOTO]


@pytest.mark.parametrize(("end", "one"), [(0.49, False), (0.50, True), (0.51, True)])
def test_two_spans_are_one_from_the_overlap_of_the_rule_on(end: float, *, one: bool) -> None:
    marked = {SHE: [span(0, 100)], HE: [span(0, 100 * end)]}

    found = spans_in_force(marked, annotators(SHE, HE), TWO_PEOPLE)

    assert found == ([span(0, 50 + 50 * end)] if one else [])


def test_a_span_that_most_people_lack_is_not_in_force() -> None:
    marked = {SHE: [span(0, 10), span(20, 30)], HE: [span(0, 10)], THIRD: [span(0, 10)]}

    found = spans_in_force(marked, annotators(SHE, HE, THIRD), DEFAULT_RULE)

    assert found == [span(0, 10)]


def test_two_equal_spans_of_no_length_are_one() -> None:
    marked = {SHE: [span(4, 4)], HE: [span(4, 4)]}

    assert spans_in_force(marked, annotators(SHE, HE), TWO_PEOPLE) == [span(4, 4)]


def test_two_stretches_of_one_behaviour_stand_in_time_order() -> None:
    marked = {who: [span(20, 30), span(0, 10)] for who in (SHE, HE, THIRD)}

    found = spans_in_force(marked, annotators(SHE, HE, THIRD), DEFAULT_RULE)

    assert found == [span(0, 10), span(20, 30)]


def test_a_person_counts_once_however_many_of_her_spans_join_one() -> None:
    # Each of her two spans covers half of his, so the three spans are one.
    marked = {SHE: [span(0, 50), span(50, 100)], HE: [span(0, 100)]}
    three_people = PresenceDemand(TWO_PEOPLE.target, 3, TWO_PEOPLE.least_overlap)

    assert not spans_in_force(marked, annotators(SHE, HE), three_people)


sides = st.floats(0.0, 0.4).map(lambda share: round(share, 3))
drawings = st.lists(
    st.tuples(sides, sides, st.sampled_from((ANNOTATOR, EXPERT))),
    min_size=3,
    max_size=len(PEOPLE),
)
"""People whose boxes reach the far corner of the photo from a left and a top of their own."""


@given(drawn=drawings, data=st.data())
def test_a_box_lies_within_peoples_sides_and_ignores_their_order(
    drawn: list[tuple[float, float, BoxVoter]], data: st.DataObject
) -> None:
    people = dict(zip(PEOPLE, drawn, strict=False))
    boxes = {
        person: {PHOTO: HeldBox((left, top, 1.0 - left, 1.0 - top))}
        for person, (left, top, _) in people.items()
    }
    voters = {person: voter for person, (_, _, voter) in people.items()}
    order = data.draw(st.permutations(list(people)))
    # Any two such boxes share at least 0.36 of the photo, so everyone votes for one box.
    demand = PresenceDemand(points_of(0.95), 3, 0.3)

    found = boxes_in_force(boxes, voters, demand)

    left, top, width, height = found[PHOTO]
    lefts = [each for each, _, _ in drawn]
    tops = [each for _, each, _ in drawn]
    assert min(lefts) <= left <= max(lefts)
    assert min(tops) <= top <= max(tops)
    assert (left + width, top + height) == pytest.approx((1.0, 1.0))
    assert found == boxes_in_force({person: boxes[person] for person in order}, voters, demand)


@given(
    starts=st.lists(st.integers(0, 40), min_size=3, max_size=len(PEOPLE)),
    data=st.data(),
)
def test_a_span_lies_within_peoples_ends_and_ignores_their_order(
    starts: list[int], data: st.DataObject
) -> None:
    marked = {
        person: [span(start, 200 - start)] for person, start in zip(PEOPLE, starts, strict=False)
    }
    order = data.draw(st.permutations(list(marked)))

    (found,) = spans_in_force(marked, annotators(*marked), DEFAULT_RULE)

    assert span(min(starts), 0).start <= found.start <= span(max(starts), 0).start
    assert span(0, 200 - max(starts)).end <= found.end <= span(0, 200 - min(starts)).end
    assert [found] == spans_in_force(
        {person: marked[person] for person in order}, annotators(*order), DEFAULT_RULE
    )
