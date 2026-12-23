"""The mixes of further answers that would make a field Final, and what each option received.

The review screen says how many more agreeing answers a field needs, and from whom, without
naming the value they would agree on (UC-16 main.2, D-746). Under the default rule an annotator
adds 1.386294 points and an expert 3.476099, and a field needs 2.944439 points with three people
agreeing, an expert counting as two (D-691).
"""

import dataclasses
import uuid
from typing import Final

import pytest

from pacha.annotation.consensus.demand import Mix
from pacha.annotation.consensus.detector import Detector, DetectorFinding
from pacha.annotation.consensus.experts import ExpertsOnHand
from pacha.annotation.consensus.judgement import judge
from pacha.annotation.consensus.rule import (
    CountedAnswer,
    FieldShape,
    ListedValue,
    OptionVote,
    Points,
    Rule,
    answer_points,
    fixed_points,
    points_of,
    value_option,
)
from pacha.annotation.defaults import DEFAULT_RULE
from pacha.shared_kernel.enumerations import AnswerKind, FieldKind, FieldState, Role
from pacha.shared_kernel.identifiers import FieldValueId
from tests.support.votes import START, vote

RULE: Final = Rule.of(DEFAULT_RULE)
DEER: Final = FieldValueId(uuid.UUID(int=711))
JAGUAR: Final = FieldValueId(uuid.UUID(int=712))
GOAT: Final = FieldValueId(uuid.UUID(int=713))
BLANK: Final = FieldValueId(uuid.UUID(int=721))
SPECIES: Final = FieldShape(
    FieldKind.SPECIES, several_values=False, sensitive_values=frozenset({JAGUAR})
)
BLANKED: Final = FieldShape(FieldKind.LIST_OF_VALUES, several_values=False, blank_value=BLANK)
COUNT: Final = FieldShape(FieldKind.NUMBER, several_values=False)


def _mixes(answers: list[CountedAnswer]) -> tuple[Mix, ...]:
    return judge(answers, SPECIES, RULE).mixes


def test_a_field_with_no_answer_takes_three_annotators_or_two_experts() -> None:
    assert _mixes([]) == (Mix(experts=0, annotators=3), Mix(experts=2, annotators=0))


def test_each_agreeing_answer_lowers_both_mixes() -> None:
    assert _mixes([vote(DEER)]) == (Mix(0, 2), Mix(1, 0))


def test_an_expert_beside_the_annotators_leaves_one_more_annotator() -> None:
    assert _mixes([vote(DEER, role=Role.EXPERT)]) == (Mix(0, 1), Mix(1, 0))


def test_a_sensitive_species_takes_an_expert_and_an_annotator_or_two_experts() -> None:
    # UC-16 main.2: «an expert's or a specialist's and an annotator's, or two from experts or
    # specialists».
    assert _mixes([vote(JAGUAR)]) == (Mix(1, 1), Mix(2, 0))


def test_a_sensitive_species_with_one_expert_takes_a_second_expert_or_two_annotators() -> None:
    # UC-16 main: «a second expert or a specialist ..., or two annotators who agree with her».
    assert _mixes([vote(JAGUAR, role=Role.EXPERT)]) == (Mix(0, 2), Mix(1, 0))


def test_a_flagged_field_takes_experts_alone_since_no_annotator_ends_the_hold() -> None:
    assert _mixes([vote(DEER, flagged=True)]) == (Mix(experts=2, annotators=0),)


def test_a_final_field_takes_no_answer() -> None:
    assert not _mixes([vote(DEER) for _ in range(3)])


# The mixes of a field whose contests need different answers.


def test_a_field_with_two_contests_takes_the_mixes_of_the_one_that_needs_most() -> None:
    # A species field that takes several values votes on each value. The sensitive value A has an
    # expert and two annotators for it and asks nothing more, while value B has the expert against
    # it and two annotators for it, so B needs three annotators, or an expert and an annotator
    # (UC-16 main.2, D-741).
    first, second = FieldValueId(uuid.UUID(int=731)), FieldValueId(uuid.UUID(int=732))
    several = FieldShape(
        FieldKind.SPECIES,
        several_values=True,
        values=(ListedValue(first, START), ListedValue(second, START)),
        sensitive_values=frozenset({first}),
    )
    answers = [vote(first, role=Role.EXPERT), vote(first, second), vote(first, second)]

    judged = judge(answers, several, RULE)

    assert judged.mixes == (Mix(experts=0, annotators=3), Mix(experts=1, annotators=1))


# What each option received.


def test_each_option_adds_the_points_and_the_people_of_its_answers() -> None:
    answers = [vote(DEER), vote(DEER), vote(JAGUAR, role=Role.EXPERT)]

    found = judge(answers, SPECIES, RULE).options

    assert found == (
        OptionVote(value_option(JAGUAR), points_of(0.97), 2),
        OptionVote(value_option(DEER), Points(RULE.annotator * 2), 2),
    )


def test_options_with_equal_points_and_people_order_by_their_text() -> None:
    answers = [vote(JAGUAR), vote(DEER)]

    found = judge(answers, SPECIES, RULE).options

    assert [each.option for each in found] == [value_option(DEER), value_option(JAGUAR)]


def test_options_with_equal_points_order_by_their_people_before_their_text() -> None:
    # An expert adds as many points as three annotators here, so the tie falls to the people:
    # three beat two, although the other option's text sorts first (D-691, D-688).
    tied = dataclasses.replace(RULE, annotator=Points(1_000_000), expert=Points(3_000_000))
    answers = [vote(JAGUAR), vote(JAGUAR), vote(JAGUAR), vote(DEER, role=Role.EXPERT)]

    found = judge(answers, SPECIES, tied).options

    assert found == (
        OptionVote(value_option(JAGUAR), Points(3_000_000), 3),
        OptionVote(value_option(DEER), Points(3_000_000), 2),
    )


def test_a_final_field_still_shows_what_each_option_received() -> None:
    answers = [vote(DEER), vote(DEER), vote(DEER), vote(DEER), vote(GOAT)]

    judged = judge(answers, SPECIES, RULE)

    assert judged.state is FieldState.FINAL
    assert judged.options == (
        OptionVote(value_option(DEER), Points(RULE.annotator * 4), 4),
        OptionVote(value_option(GOAT), RULE.annotator, 1),
    )


def test_a_field_that_stays_final_under_a_waiver_shows_the_options_of_its_answers_now() -> None:
    # No expert is on hand, so four annotators make the flagged field Final. Three more who
    # disagree cut the lead below the target, yet the field stays Final until an expert answers,
    # and the options show all seven answers (D-273, D-947).
    nobody = ExpertsOnHand(frozenset(), frozenset())
    agreeing = [vote(DEER, on_hand=nobody) for _ in range(4)]
    flagged = vote(DEER, flagged=True, on_hand=nobody)
    against = [vote(GOAT, on_hand=nobody) for _ in range(3)]

    judged = judge([flagged, *agreeing, *against], SPECIES, RULE)

    assert judged.state is FieldState.FINAL
    assert judged.final_under_waiver
    assert judged.options == (
        OptionVote(value_option(DEER), Points(RULE.annotator * 4), 4),
        OptionVote(value_option(GOAT), Points(RULE.annotator * 3), 3),
    )


def test_an_answer_under_a_doubt_gives_no_vote_and_no_option() -> None:
    assert not judge([vote(DEER, flagged=True)], SPECIES, RULE).options


def test_an_expert_unknown_votes_as_its_own_option_and_an_annotator_unknown_does_not() -> None:
    answers = [
        vote(kind=AnswerKind.UNKNOWN, role=Role.EXPERT),
        vote(kind=AnswerKind.UNKNOWN, role=Role.ANNOTATOR),
    ]

    found = judge(answers, SPECIES, RULE).options

    assert [(each.option, each.people) for each in found] == [(AnswerKind.UNKNOWN.value, 2)]


def test_each_voting_answer_has_its_role_points() -> None:
    expert, annotator = vote(DEER, role=Role.EXPERT), vote(DEER)

    points = answer_points([expert, annotator, vote(DEER, flagged=True)], RULE, SPECIES)

    assert points == {expert.answer: RULE.expert, annotator.answer: RULE.annotator}


@pytest.mark.parametrize("role", [Role.ANNOTATOR, Role.EXPERT])
def test_a_blank_option_adds_the_blank_weight_of_the_role(role: Role) -> None:
    given = vote(BLANK, role=role)

    assert answer_points([given], RULE, BLANKED) == {given.answer: RULE.blank.points_for(role)}


def test_a_blank_option_adds_the_blank_weight_of_each_role_to_its_points() -> None:
    found = judge([vote(BLANK), vote(BLANK, role=Role.EXPERT)], BLANKED, RULE).options

    assert found == (
        OptionVote(
            value_option(BLANK),
            Points(RULE.blank.annotator + RULE.blank.expert),
            3,
        ),
    )


def test_the_detector_s_vote_for_a_blank_shows_in_the_options_and_the_lead() -> None:
    # Two blanks and one deer: the detector's fixed vote adds to the blank and brings no person,
    # so the shown leader and lead are the judgement's (D-272, D-277, D-1008).
    answers = [vote(BLANK), vote(BLANK), vote(DEER)]

    judged = judge(answers, BLANKED, RULE, detector=Detector(DetectorFinding.NOTHING_FOUND))

    blank, deer = judged.options
    assert (blank.option, blank.people) == (value_option(BLANK), 2)
    assert blank.points == RULE.blank.annotator * 2 + fixed_points(1.39)
    assert blank.points - deer.points == judged.lead


def test_a_field_of_several_values_shows_the_options_of_the_contest_that_leads_by_least() -> None:
    # Value A leads present against absent by three annotators, and value B leads absent by two
    # against one, so B holds the lead back and its options explain the judgement's lead (D-688).
    first, second = FieldValueId(uuid.UUID(int=731)), FieldValueId(uuid.UUID(int=732))
    several = FieldShape(
        FieldKind.LIST_OF_VALUES,
        several_values=True,
        values=(ListedValue(first, START), ListedValue(second, START)),
    )
    answers = [vote(first, second), vote(first), vote(first)]

    judged = judge(answers, several, RULE)

    assert judged.options == (
        OptionVote("absent", Points(RULE.annotator * 2), 2),
        OptionVote("present", RULE.annotator, 1),
    )
    assert judged.options[0].points - judged.options[1].points == judged.lead


def test_the_options_of_a_count_field_are_named_by_their_counts() -> None:
    # Counts from the tracks agree only when equal, and the file keeps them as decimals, so the
    # screen shows «3» and «4» where the vote keys them «3.0» and «4.0» (UC-16 main.4, D-693).
    answers = [vote(number=3.0), vote(number=3.0), vote(number=4.0)]

    found = judge(answers, COUNT, RULE).options

    assert found == (
        OptionVote("3", Points(RULE.annotator * 2), 2),
        OptionVote("4", RULE.annotator, 1),
    )


def test_the_counts_raised_by_hand_that_agree_are_named_by_the_count_they_agreed_on() -> None:
    # The median is 11 and its tenth reaches 10, so 10 and 11 agree on 10, their own weighted
    # median, while 20 stands alone. The screen can say which count leads (UC-16 main.4, D-693).
    answers = [vote(number=count, raised_by_hand=True) for count in (10.0, 11.0, 20.0)]

    found = judge(answers, COUNT, RULE).options

    assert found == (
        OptionVote("10", Points(RULE.annotator * 2), 2),
        OptionVote("20", RULE.annotator, 1),
    )
