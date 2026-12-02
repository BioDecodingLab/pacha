"""The consensus rule of one field, as a pure function of its counted answers (D-691, D-1044).

Each test builds answers by hand and reads the judgement, so the rule's boundaries show without
a file. Under the default rule an annotator adds 1.386294 points, an expert 3.476099, and a
field needs a lead of 2.944439 with three people agreeing (UC-37 step 1).
"""

import dataclasses
import datetime as dt
import itertools
import uuid

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.annotation.consensus.rule import (
    CountedAnswer,
    FieldShape,
    ListedValue,
    NotCountedAnswer,
    Points,
    Rule,
    current,
    judge,
    points_of,
    weighted_median,
)
from pacha.annotation.defaults import DEFAULT_RULE, RuleValues
from pacha.shared_kernel.enumerations import AnswerKind, FieldKind, FieldState, FinalKind, Role
from pacha.shared_kernel.identifiers import FieldValueId, ObservationId, PersonId, RecordId
from pacha.shared_kernel.values import ArrivalKey

RULE = Rule.of(DEFAULT_RULE)
LIST = FieldShape(FieldKind.LIST_OF_VALUES, several_values=False)
COUNT = FieldShape(FieldKind.NUMBER, several_values=False)
DEER = FieldValueId(uuid.UUID(int=101))
GOAT = FieldValueId(uuid.UUID(int=102))
SHEEP = FieldValueId(uuid.UUID(int=103))
WALK = FieldValueId(uuid.UUID(int=201))
SNIFF = FieldValueId(uuid.UUID(int=202))
START = dt.datetime(2030, 1, 7, 9, 30, tzinfo=dt.UTC)
# The scene of UC-02 E12: a Monday night's answer written offline, a Tuesday morning's answer.
MONDAY_NIGHT = dt.datetime(2030, 1, 7, 23, 0, tzinfo=dt.UTC)
TUESDAY_MORNING = dt.datetime(2030, 1, 8, 9, 0, tzinfo=dt.UTC)
TUESDAY_NOON = dt.datetime(2030, 1, 8, 12, 0, tzinfo=dt.UTC)
_serial = itertools.count(1)


def vote(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # One answer has these parts.
    *values: FieldValueId,
    role: Role | None = Role.ANNOTATOR,
    author: int | None = None,
    kind: AnswerKind = AnswerKind.VALUE,
    number: float | None = None,
    flagged: bool = False,
    minute: int | None = None,
    written: dt.datetime = START,
    arrived: dt.datetime | None = None,
    raised_by_hand: bool = False,
) -> CountedAnswer:
    """Make one counted answer; each call arrives after the one before unless a time is given.

    The answer arrives at `arrived`, else `minute` minutes after START, else one minute after the
    call before. It was written at `written`, which defaults to START.
    """
    serial = next(_serial)
    return CountedAnswer(
        answer=ObservationId(uuid.UUID(int=serial)),
        author=PersonId(uuid.UUID(int=10_000 + serial if author is None else author)),
        arrival=ArrivalKey(
            arrived or START + dt.timedelta(minutes=serial if minute is None else minute),
            RecordId(uuid.UUID(int=serial)),
        ),
        role=role,
        kind=kind,
        values=frozenset(values),
        number=number,
        flagged=flagged,
        made_at=written,
        raised_by_hand=raised_by_hand,
    )


def counts(*numbers: float, by_hand: bool = False) -> list[CountedAnswer]:
    """Make one annotator's count per number."""
    return [vote(number=number, raised_by_hand=by_hand) for number in numbers]


def refusal(
    *, author: int = 1, arrived: dt.datetime = START, written: dt.datetime = START
) -> NotCountedAnswer:
    """Make one answer that arrived and does not count."""
    serial = next(_serial)
    return NotCountedAnswer(
        ObservationId(uuid.UUID(int=serial)),
        PersonId(uuid.UUID(int=author)),
        ArrivalKey(arrived, RecordId(uuid.UUID(int=serial))),
        written,
    )


# A reliability becomes points of the vote, in whole millionths (D-1044).


@pytest.mark.parametrize(
    ("probability", "weight", "millionths"),
    [
        (0.80, 1.0, 1_386_294),
        (0.97, 1.0, 3_476_099),
        (0.95, 1.0, 2_944_439),
        (0.985, 1.0, 4_184_591),
        (0.80, 0.5, 693_147),
    ],
)
def test_points_are_the_log_odds_in_whole_millionths(
    probability: float, weight: float, millionths: int
) -> None:
    assert points_of(probability, weight) == millionths


@pytest.mark.parametrize("probability", [0.0, 1.0, -0.1, 1.1])
def test_a_probability_without_finite_log_odds_is_refused(probability: float) -> None:
    with pytest.raises(ValueError, match="has no log-odds"):
        points_of(probability)


def test_the_default_rule_reads_as_points() -> None:
    expected = Rule(
        target=Points(2_944_439),
        annotator=Points(1_386_294),
        expert=Points(3_476_099),
        minimum_people=3,
        count_tolerance_share=0.1,
    )

    assert Rule.of(DEFAULT_RULE) == expected


@pytest.mark.parametrize(
    ("values", "message"),
    [
        (dataclasses.replace(DEFAULT_RULE, annotator_starting_reliability=0.5), "adds no point"),
        (dataclasses.replace(DEFAULT_RULE, expert_starting_reliability=0.4), "adds no point"),
        (dataclasses.replace(DEFAULT_RULE, minimum_agreeing_people=0), "out of range"),
    ],
    ids=["annotator at one half", "expert under one half", "minimum under one person"],
)
def test_a_rule_outside_the_ranges_of_a_signed_version_is_refused(
    values: RuleValues, message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        Rule.of(values)


def test_the_smallest_rule_that_answers_can_meet_is_accepted() -> None:
    smallest = Rule(Points(1), Points(1), Points(1), minimum_people=1, count_tolerance_share=0.0)

    assert judge([vote(DEER)], LIST, smallest).state is FieldState.FINAL


def test_the_weight_of_an_animal_answer_scales_its_points() -> None:
    halved = Rule.of(dataclasses.replace(DEFAULT_RULE, animal_answer_weight=0.5))

    assert (halved.annotator, halved.expert) == (693_147, 1_738_049)


# The lead and the agreeing people decide the state, to the millionth.


def test_a_field_without_answers_is_unannotated_and_needs_three() -> None:
    judged = judge([], LIST, RULE)

    assert (judged.state, judged.lead, judged.answers_still_needed) == (
        FieldState.UNANNOTATED,
        0,
        3,
    )


def test_the_first_answer_opens_the_field() -> None:
    judged = judge([vote(DEER)], LIST, RULE)

    assert (judged.state, judged.lead, judged.answers_still_needed) == (
        FieldState.OPEN,
        1_386_294,
        2,
    )


def test_two_agreeing_annotators_stay_open_one_answer_short() -> None:
    judged = judge([vote(DEER), vote(DEER)], LIST, RULE)

    assert (judged.state, judged.lead, judged.answers_still_needed) == (
        FieldState.OPEN,
        2_772_588,
        1,
    )


def test_three_agreeing_annotators_make_the_field_final() -> None:
    judged = judge([vote(DEER), vote(DEER), vote(DEER)], LIST, RULE)

    assert judged.state is FieldState.FINAL
    assert (judged.final_kind, judged.lead, judged.answers_still_needed) == (
        FinalKind.VALUE,
        4_158_882,
        0,
    )
    assert judged.final_number is None


def test_three_against_one_leads_by_two_answers_and_waits_for_one_more() -> None:
    # The example of D-691: three «Venado» against one «Cervicabra» lead by 2.77 points.
    judged = judge([vote(DEER), vote(DEER), vote(DEER), vote(GOAT)], LIST, RULE)

    assert (judged.state, judged.lead, judged.answers_still_needed) == (
        FieldState.OPEN,
        2_772_588,
        1,
    )


@pytest.mark.parametrize(
    ("target", "state", "still"),
    [
        (4_158_882, FieldState.FINAL, 0),
        (4_158_883, FieldState.OPEN, 1),
    ],
    ids=["lead at the target", "lead one millionth under the target"],
)
def test_the_lead_must_reach_the_target_to_the_millionth(
    target: int, state: FieldState, still: int
) -> None:
    rule = dataclasses.replace(RULE, target=Points(target))

    judged = judge([vote(DEER), vote(DEER), vote(DEER)], LIST, rule)

    assert (judged.state, judged.answers_still_needed) == (state, still)


@pytest.mark.parametrize(
    ("minimum", "state", "still"),
    [(3, FieldState.FINAL, 0), (4, FieldState.OPEN, 1)],
    ids=["people at the minimum", "one person under the minimum"],
)
def test_the_agreeing_people_must_reach_the_minimum(
    minimum: int, state: FieldState, still: int
) -> None:
    rule = dataclasses.replace(RULE, minimum_people=minimum)

    judged = judge([vote(DEER), vote(DEER), vote(DEER)], LIST, rule)

    assert (judged.state, judged.answers_still_needed) == (state, still)


def test_an_expert_counts_as_two_people_beside_one_annotator() -> None:
    judged = judge([vote(DEER, role=Role.EXPERT), vote(DEER)], LIST, RULE)

    assert (judged.state, judged.lead) == (FieldState.FINAL, 4_862_393)


def test_an_expert_alone_leads_enough_but_is_two_people() -> None:
    judged = judge([vote(DEER, role=Role.EXPERT)], LIST, RULE)

    assert (judged.state, judged.lead, judged.answers_still_needed) == (
        FieldState.OPEN,
        3_476_099,
        1,
    )


def test_a_specialist_weighs_as_an_expert() -> None:
    judged = judge([vote(DEER, role=Role.SPECIALIST), vote(DEER)], LIST, RULE)

    assert judged.state is FieldState.FINAL


@pytest.mark.parametrize("role", [None, Role.COORDINATOR, Role.ML_PRACTITIONER])
def test_an_answer_without_a_voting_role_opens_the_field_and_gives_no_vote(
    role: Role | None,
) -> None:
    judged = judge([vote(DEER, role=role), vote(DEER), vote(DEER)], LIST, RULE)

    assert (judged.state, judged.lead, judged.answers_still_needed) == (
        FieldState.OPEN,
        2_772_588,
        1,
    )


@pytest.mark.parametrize("kind", [AnswerKind.NOT_VISIBLE, AnswerKind.UNKNOWN])
def test_an_answer_without_a_value_opens_the_field_and_gives_no_vote(kind: AnswerKind) -> None:
    judged = judge([vote(kind=kind)], LIST, RULE)

    assert (judged.state, judged.lead, judged.answers_still_needed) == (FieldState.OPEN, 0, 3)


def test_the_lead_counts_from_the_runner_up_among_three_options() -> None:
    # Deer 5.545176, goat 2.772588 and sheep 1.386294: deer leads goat, the next value, by 2.77.
    answers = [*(vote(DEER) for _ in range(4)), vote(GOAT), vote(GOAT), vote(SHEEP)]

    judged = judge(answers, LIST, RULE)

    assert (judged.state, judged.lead, judged.answers_still_needed) == (
        FieldState.OPEN,
        2_772_588,
        1,
    )


def test_a_tie_leads_by_nothing() -> None:
    judged = judge([vote(DEER), vote(GOAT)], LIST, RULE)

    assert (judged.state, judged.lead) == (FieldState.OPEN, 0)


# Her own newer answer supersedes her earlier one (D-241).


def test_her_newer_answer_supersedes_her_earlier_one() -> None:
    earlier = vote(GOAT, author=1)
    newer = vote(DEER, author=1)

    judged = judge([earlier, newer, vote(DEER), vote(DEER)], LIST, RULE)

    assert judged.superseded == {earlier.answer}
    assert judged.state is FieldState.FINAL


def test_with_one_write_time_the_answer_that_arrived_later_is_newer() -> None:
    earlier = vote(GOAT, author=1, minute=1)
    newer = vote(DEER, author=1, minute=2)

    kept, superseded = current([newer, earlier])

    assert [given.answer for given in kept] == [newer.answer]
    assert superseded == {earlier.answer}


def test_two_answers_with_one_stamp_order_by_their_identifiers() -> None:
    first = vote(GOAT, author=1, minute=5)
    second = vote(DEER, author=1, minute=5)

    _, superseded = current([second, first])

    assert superseded == {first.answer}


def test_her_later_written_answer_stays_current_when_the_older_one_arrives_last() -> None:
    # UC-02 E12: she wrote «goat» offline on Monday night and «deer» on Tuesday morning, and the
    # first reached the cloud store at noon. Two more annotators answer «deer».
    older = vote(GOAT, author=1, written=MONDAY_NIGHT, arrived=TUESDAY_NOON)
    later = vote(DEER, author=1, written=TUESDAY_MORNING, arrived=TUESDAY_MORNING)
    others = [vote(DEER, arrived=TUESDAY_MORNING), vote(DEER, arrived=TUESDAY_MORNING)]

    judged = judge([older, later, *others], LIST, RULE)

    assert (judged.state, judged.lead, judged.superseded) == (
        FieldState.FINAL,
        4_158_882,
        frozenset({older.answer}),
    )


def test_her_later_written_answer_wins_whatever_the_order_the_answers_are_given() -> None:
    older = vote(GOAT, author=1, written=MONDAY_NIGHT, arrived=TUESDAY_NOON)
    later = vote(DEER, author=1, written=TUESDAY_MORNING, arrived=TUESDAY_MORNING)

    first_order, _ = current([older, later])
    second_order, _ = current([later, older])

    assert [given.answer for given in first_order] == [later.answer]
    assert [given.answer for given in second_order] == [later.answer]


def test_her_newer_counted_answer_supersedes_her_earlier_answer_that_did_not_count() -> None:
    refused = refusal()
    newer = vote(DEER, author=1, minute=2)

    _, superseded = current([newer], [refused])

    assert superseded == {refused.answer}


def test_her_later_written_counted_answer_supersedes_one_that_did_not_count_and_arrived_last() -> (
    None
):
    refused = refusal(written=MONDAY_NIGHT, arrived=TUESDAY_NOON)
    counted = vote(DEER, author=1, written=TUESDAY_MORNING, arrived=TUESDAY_MORNING)

    _, superseded = current([counted], [refused])

    assert superseded == {refused.answer}


def test_an_answer_that_did_not_count_stays_current_when_it_was_written_after_her_counted_one() -> (
    None
):
    # It arrived before her counted answer, yet she wrote it later, so it is the newer of the two.
    refused = refusal(written=TUESDAY_MORNING, arrived=TUESDAY_MORNING)
    counted = vote(DEER, author=1, written=MONDAY_NIGHT, arrived=TUESDAY_NOON)

    kept, superseded = current([counted], [refused])

    assert ([given.answer for given in kept], superseded) == ([counted.answer], frozenset())


@pytest.mark.parametrize(
    ("author", "minute"),
    [(1, 3), (2, 1)],
    ids=["her answer after her counted one", "another person's earlier answer"],
)
def test_an_answer_that_did_not_count_and_no_newer_counted_answer_of_hers_stays_current(
    author: int, minute: int
) -> None:
    refused = refusal(author=author, arrived=START + dt.timedelta(minutes=minute))
    counted = vote(DEER, author=1, minute=2)

    kept, superseded = current([counted], [refused])

    assert ([given.answer for given in kept], superseded) == ([counted.answer], frozenset())


def test_her_newer_answer_can_take_a_final_field_back_to_open() -> None:
    # D-419: the field stays Final while the rule is met, and reopens when it is not.
    answers = [vote(DEER, author=1), vote(DEER), vote(DEER), vote(GOAT, author=1)]

    judged = judge(answers, LIST, RULE)

    assert (judged.state, judged.lead) == (FieldState.OPEN, 1_386_294)


# A flag waits for an expert, and an expert's correction may reopen a field (D-246, D-184).


def test_a_flag_keeps_the_field_open_while_no_expert_answered() -> None:
    answers = [vote(DEER), vote(DEER), vote(DEER), vote(kind=AnswerKind.UNKNOWN, flagged=True)]

    judged = judge(answers, LIST, RULE)

    # The lead already meets the target, so the field waits only for the expert's answer.
    assert (judged.state, judged.lead, judged.answers_still_needed) == (
        FieldState.OPEN,
        4_158_882,
        1,
    )


def test_an_experts_own_flag_waits_for_another_expert() -> None:
    # D-914 lists her own flag among the fields that wait for another expert.
    agreed = [vote(DEER), vote(DEER), vote(DEER)]
    her_flag = vote(kind=AnswerKind.UNKNOWN, role=Role.EXPERT, flagged=True)

    held = judge([*agreed, her_flag], LIST, RULE)
    answered = judge([*agreed, her_flag, vote(DEER, role=Role.EXPERT)], LIST, RULE)

    assert (held.state, held.answers_still_needed) == (FieldState.OPEN, 1)
    assert answered.state is FieldState.FINAL


def test_her_newer_answer_ends_the_hold_of_her_superseded_flag() -> None:
    # Her newer deer supersedes her flagged unknown, which withdraws the flag (D-245).
    her_flag = vote(kind=AnswerKind.UNKNOWN, author=3, flagged=True)

    judged = judge([vote(DEER), vote(DEER), her_flag, vote(DEER, author=3)], LIST, RULE)

    assert (judged.state, judged.lead, judged.superseded) == (
        FieldState.FINAL,
        4_158_882,
        frozenset({her_flag.answer}),
    )


@pytest.mark.parametrize("kind", [AnswerKind.VALUE, AnswerKind.UNKNOWN])
def test_an_experts_answer_ends_the_hold_of_a_flag(kind: AnswerKind) -> None:
    flag = vote(kind=AnswerKind.UNKNOWN, flagged=True)
    expert = vote(*([DEER] if kind is AnswerKind.VALUE else []), role=Role.EXPERT, kind=kind)

    judged = judge([vote(DEER), vote(DEER), vote(DEER), flag, expert], LIST, RULE)

    assert judged.state is FieldState.FINAL


def test_an_experts_correction_that_leaves_the_rule_met_keeps_the_field_final() -> None:
    # D-996: five annotators' deer still lead her goat by 3.455371 points, over the target.
    agreed = [vote(DEER) for _ in range(5)]

    judged = judge([*agreed, vote(GOAT, role=Role.EXPERT)], LIST, RULE)

    assert (judged.state, judged.lead) == (FieldState.FINAL, 3_455_371)


def test_an_experts_correction_reopens_a_final_field_until_the_rule_is_met_again() -> None:
    agreed = [vote(DEER), vote(DEER), vote(DEER)]
    correction = vote(GOAT, role=Role.EXPERT)

    reopened = judge([*agreed, correction], LIST, RULE)
    final_again = judge([*agreed, correction, vote(DEER), vote(DEER)], LIST, RULE)

    assert (reopened.state, reopened.lead) == (FieldState.OPEN, 682_783)
    assert (final_again.state, final_again.lead) == (FieldState.FINAL, 3_455_371)


# Counts from the tracks match exactly; counts raised by hand agree within a tolerance (D-693).


def test_counts_taken_from_the_tracks_agree_only_when_equal() -> None:
    agreed = judge(counts(2, 2, 2), COUNT, RULE)
    split = judge(counts(2, 2, 3), COUNT, RULE)

    assert (agreed.state, agreed.final_number) == (FieldState.FINAL, 2.0)
    assert (split.state, split.final_number, split.lead) == (FieldState.OPEN, None, 1_386_294)


def test_a_final_count_keeps_the_leading_count_not_the_first_given() -> None:
    judged = judge(counts(3, 2, 2, 2, 2), COUNT, RULE)

    assert (judged.state, judged.final_number) == (FieldState.FINAL, 2.0)


def test_an_experts_count_weighs_more_in_the_median() -> None:
    # The median is the expert's 50, so the annotators' 40 and 41 fall outside its tenth.
    answers = [
        *counts(40, 41, by_hand=True),
        vote(number=50, role=Role.EXPERT, raised_by_hand=True),
    ]

    judged = judge(answers, COUNT, RULE)

    assert (judged.state, judged.lead) == (FieldState.OPEN, 2_089_805)


def test_counts_raised_by_hand_agree_within_a_tenth_of_the_median() -> None:
    judged = judge(counts(40, 42, 46, by_hand=True), COUNT, RULE)

    assert (judged.state, judged.final_number) == (FieldState.FINAL, 42.0)


@pytest.mark.parametrize(
    ("numbers", "final_number"),
    [((20, 21, 22, 22, 30, 31, 32), 21.0), ((10, 11, 30, 31, 33, 33, 34), 33.0)],
    ids=["under the median of every count", "over the median of every count"],
)
def test_counts_raised_by_hand_become_final_at_the_agreeing_counts_own_median(
    numbers: tuple[float, ...], final_number: float
) -> None:
    # Every count's median, 22 or 31, picks the agreeing counts within its tenth: 20 to 22, or
    # 30 to 34. Their own median, 21 or 33, is the number that becomes Final (D-693).
    judged = judge(counts(*numbers, by_hand=True), COUNT, RULE)

    assert (judged.state, judged.final_number) == (FieldState.FINAL, final_number)


def test_an_experts_count_raised_by_hand_weighs_more_in_the_agreeing_median() -> None:
    # Her 3.476099 points outweigh the annotators' 2.772588 together, so her 33 is the median.
    answers = [
        *counts(30, 31, by_hand=True),
        vote(number=33, role=Role.EXPERT, raised_by_hand=True),
    ]

    judged = judge(answers, COUNT, RULE)

    assert (judged.state, judged.final_number) == (FieldState.FINAL, 33.0)


def test_a_count_beyond_the_tenth_of_the_median_disagrees() -> None:
    judged = judge(counts(40, 42, 47, by_hand=True), COUNT, RULE)

    assert (judged.state, judged.lead) == (FieldState.OPEN, 1_386_294)


@pytest.mark.parametrize(
    ("numbers", "state"),
    [((5, 5, 6), FieldState.FINAL), ((5, 5, 7), FieldState.OPEN)],
    ids=["one animal apart", "two animals apart"],
)
def test_counts_raised_by_hand_agree_within_one_animal_at_least(
    numbers: tuple[float, ...], state: FieldState
) -> None:
    judged = judge(counts(*numbers, by_hand=True), COUNT, RULE)

    assert judged.state is state


@pytest.mark.parametrize(
    ("from_tracks", "state", "lead"),
    [((41, 41), FieldState.FINAL, 4_158_882), ((40, 41), FieldState.OPEN, 1_386_294)],
    ids=["track counts equal to the median", "a track count one under the median"],
)
def test_beside_a_count_raised_by_hand_a_count_from_the_tracks_agrees_only_at_the_median(
    from_tracks: tuple[float, ...], state: FieldState, lead: int
) -> None:
    # The median is 41; the raised 44 lies within its tenth, and a track count must equal it.
    answers = [*counts(*from_tracks), vote(number=44, raised_by_hand=True)]

    judged = judge(answers, COUNT, RULE)

    assert (judged.state, judged.lead) == (state, lead)
    assert judged.final_number == (41.0 if state is FieldState.FINAL else None)


@pytest.mark.parametrize(
    ("numbers", "median"),
    [
        ([(1.0, 1), (2.0, 1), (3.0, 1)], 2.0),
        ([(1.0, 3), (5.0, 1)], 1.0),
        ([(5.0, 1), (1.0, 1)], 1.0),
        ([(1.0, 1), (5.0, 3)], 5.0),
    ],
)
def test_the_weighted_median_is_the_lower_one(
    numbers: list[tuple[float, int]], median: float
) -> None:
    assert weighted_median([(number, Points(points)) for number, points in numbers]) == median


def test_a_weighted_median_of_nothing_is_refused() -> None:
    with pytest.raises(ValueError, match="at least one number"):
        weighted_median([])


# A field that takes several values votes on each value on its own (D-688).

BEHAVIOUR = FieldShape(
    FieldKind.LIST_OF_VALUES,
    several_values=True,
    values=(ListedValue(WALK, START), ListedValue(SNIFF, START)),
)


def test_each_value_of_a_field_with_several_values_is_voted_on_its_own() -> None:
    three = [vote(WALK), vote(WALK, SNIFF), vote(WALK)]

    waiting = judge(three, BEHAVIOUR, RULE)
    final = judge([*three, vote(WALK), vote(WALK)], BEHAVIOUR, RULE)

    # «Sniff» stands at one present against two absent, so the field waits for it.
    assert (waiting.state, waiting.lead) == (FieldState.OPEN, 1_386_294)
    assert (final.state, final.lead) == (FieldState.FINAL, 4_158_882)


ADDED = START + dt.timedelta(days=1)


@pytest.mark.parametrize(
    ("after", "state", "lead", "answers_still_needed"),
    [
        ([], FieldState.FINAL, 4_158_882, 0),
        ([(WALK,)], FieldState.FINAL, 5_545_176, 0),
        ([(WALK, GOAT)], FieldState.OPEN, 1_386_294, 2),
    ],
    ids=[
        "no answer after the addition",
        "an answer after it that leaves the new value out",
        "an answer after it that names the new value",
    ],
)
def test_a_value_added_after_the_answers_takes_part_only_where_a_later_answer_names_it(
    after: list[tuple[FieldValueId, ...]],
    state: FieldState,
    lead: int,
    answers_still_needed: int,
) -> None:
    # D-886: three annotators made the field Final on «walk» before «goat» joined the list, and
    # judging it again reopens it only when a later answer names «goat».
    shape = dataclasses.replace(BEHAVIOUR, values=(*BEHAVIOUR.values, ListedValue(GOAT, ADDED)))
    answers = [
        vote(WALK),
        vote(WALK),
        vote(WALK),
        *(vote(*named, written=ADDED) for named in after),
    ]

    judged = judge(answers, shape, RULE)

    assert (judged.state, judged.lead, judged.answers_still_needed) == (
        state,
        lead,
        answers_still_needed,
    )


def test_a_field_with_several_values_and_an_empty_list_never_becomes_final() -> None:
    empty = dataclasses.replace(BEHAVIOUR, values=())

    judged = judge([vote(WALK), vote(WALK), vote(WALK)], empty, RULE)

    assert judged.state is FieldState.OPEN


@pytest.mark.parametrize(
    "shape", [LIST, COUNT, BEHAVIOUR], ids=["one value", "a count", "several values"]
)
def test_answers_that_a_box_opened_with_no_value_open_the_field_and_give_no_vote(
    shape: FieldShape,
) -> None:
    # Her first box opens her answer before she gives its value (UC-02 V7.4).
    judged = judge([vote(), vote(), vote()], shape, RULE)

    assert (judged.state, judged.lead, judged.answers_still_needed) == (FieldState.OPEN, 0, 3)


# The order in which the answers come never changes a state (D-694).

_ANSWERS = st.lists(
    st.builds(
        vote,
        st.sampled_from([DEER, GOAT]),
        role=st.sampled_from([Role.ANNOTATOR, Role.EXPERT]),
        author=st.integers(min_value=1, max_value=4),
        flagged=st.booleans(),
        written=st.sampled_from([START + dt.timedelta(minutes=minute) for minute in range(3)]),
    ),
    max_size=8,
)


@given(answers=_ANSWERS, data=st.data())
def test_the_order_in_which_answers_come_never_changes_the_judgement(
    answers: list[CountedAnswer], data: st.DataObject
) -> None:
    shuffled = data.draw(st.permutations(answers))

    assert judge(shuffled, LIST, RULE) == judge(answers, LIST, RULE)


@given(numbers=st.lists(st.integers(min_value=1, max_value=60), max_size=6), data=st.data())
def test_the_order_of_counts_raised_by_hand_never_changes_the_judgement(
    numbers: list[int], data: st.DataObject
) -> None:
    answers = counts(*numbers, by_hand=True)
    shuffled = data.draw(st.permutations(answers))

    assert judge(shuffled, COUNT, RULE) == judge(answers, COUNT, RULE)
