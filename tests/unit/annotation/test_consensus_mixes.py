"""The mixes of further answers that would make a field Final, and what each option received.

The review screen says how many more agreeing answers a field needs, and from whom, without
naming the value they would agree on (UC-16 main.2, D-746). Under the default rule an annotator
adds 1.386294 points and an expert 3.476099, and a field needs 2.944439 points with three people
agreeing, an expert counting as two (D-691).
"""

import uuid
from typing import Final

import pytest

from pacha.annotation.consensus.judgement import Mix, judge
from pacha.annotation.consensus.rule import (
    CountedAnswer,
    FieldShape,
    OptionVote,
    Points,
    Rule,
    answer_points,
    option_votes,
    points_of,
    value_option,
)
from pacha.annotation.defaults import DEFAULT_RULE
from pacha.shared_kernel.enumerations import AnswerKind, FieldKind, Role
from pacha.shared_kernel.identifiers import FieldValueId
from tests.support.votes import vote

RULE: Final = Rule.of(DEFAULT_RULE)
DEER: Final = FieldValueId(uuid.UUID(int=711))
JAGUAR: Final = FieldValueId(uuid.UUID(int=712))
SPECIES: Final = FieldShape(
    FieldKind.SPECIES, several_values=False, sensitive_values=frozenset({JAGUAR})
)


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


# What each option received.


def test_each_option_adds_the_points_and_the_people_of_its_answers() -> None:
    answers = [vote(DEER), vote(DEER), vote(JAGUAR, role=Role.EXPERT)]

    found = option_votes(answers, RULE, SPECIES)

    assert found == (
        OptionVote(value_option(JAGUAR), points_of(0.97), 2),
        OptionVote(value_option(DEER), Points(RULE.annotator * 2), 2),
    )


def test_options_with_equal_points_order_by_their_people_then_their_text() -> None:
    answers = [vote(DEER), vote(JAGUAR)]

    found = option_votes(answers, RULE, SPECIES)

    assert [each.option for each in found] == sorted(each.option for each in found)


def test_an_answer_under_a_doubt_gives_no_vote_and_no_option() -> None:
    assert not option_votes([vote(DEER, flagged=True)], RULE, SPECIES)


def test_an_expert_unknown_votes_as_its_own_option_and_an_annotator_unknown_does_not() -> None:
    answers = [
        vote(kind=AnswerKind.UNKNOWN, role=Role.EXPERT),
        vote(kind=AnswerKind.UNKNOWN, role=Role.ANNOTATOR),
    ]

    found = option_votes(answers, RULE, SPECIES)

    assert [(each.option, each.people) for each in found] == [(AnswerKind.UNKNOWN.value, 2)]


def test_each_voting_answer_has_its_role_points() -> None:
    expert, annotator = vote(DEER, role=Role.EXPERT), vote(DEER)

    points = answer_points([expert, annotator, vote(DEER, flagged=True)], RULE, SPECIES)

    assert points == {expert.answer: RULE.expert, annotator.answer: RULE.annotator}


@pytest.mark.parametrize("role", [Role.ANNOTATOR, Role.EXPERT])
def test_a_blank_option_adds_the_blank_weight_of_the_role(role: Role) -> None:
    blank = FieldValueId(uuid.UUID(int=721))
    shape = FieldShape(FieldKind.LIST_OF_VALUES, several_values=False, blank_value=blank)
    given = vote(blank, role=role)

    assert answer_points([given], RULE, shape) == {given.answer: RULE.blank.points_for(role)}


def test_a_blank_option_adds_the_blank_weight_of_each_role_to_its_points() -> None:
    blank = FieldValueId(uuid.UUID(int=721))
    shape = FieldShape(FieldKind.LIST_OF_VALUES, several_values=False, blank_value=blank)

    found = option_votes([vote(blank), vote(blank, role=Role.EXPERT)], RULE, shape)

    assert found == (
        OptionVote(
            value_option(blank),
            Points(RULE.blank.annotator + RULE.blank.expert),
            3,
        ),
    )
