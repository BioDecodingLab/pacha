"""The field that goes to the experts once it holds the annotators' answers that the rule grants.

The default rule grants five annotators before the experts (UC-06 V5, D-692, D-986). The scenario
of UC-06 V11 sends such a count to the review queue; these tests hold the boundaries that no
scenario reaches.
"""

import dataclasses

from pacha.annotation.consensus.experts import ExpertsOnHand
from pacha.annotation.consensus.judgement import FieldJudgement, judge
from pacha.annotation.consensus.rule import CountedAnswer, FieldShape, Rule
from pacha.annotation.defaults import DEFAULT_RULE
from pacha.shared_kernel.enumerations import FieldKind, FieldState, ReviewReason
from tests.support.cats import (
    CONCOLOR,
    EXPERT,
    NOBODY,
    ONLY_SELMA,
    RULE,
    SELMA,
    TIGRINUS,
    WIEDII,
    reasons_of,
)
from tests.support.votes import vote

_LIST = FieldShape(FieldKind.LIST_OF_VALUES, several_values=False)


def _split(
    agreeing: int,
    on_hand: ExpertsOnHand = ONLY_SELMA,
    *,
    extra: tuple[CountedAnswer, ...] = (),
    rule: Rule = RULE,
) -> FieldJudgement:
    # The annotators split between two values, so no number of them here makes the field Final.
    first = [vote(CONCOLOR, on_hand=on_hand) for _ in range(agreeing)]
    others = [vote(TIGRINUS, on_hand=on_hand), vote(WIEDII, on_hand=on_hand)]
    return judge([*first, *others, *extra], _LIST, rule)


def test_a_field_waits_for_the_experts_from_the_fifth_annotator_who_leaves_it_open() -> None:
    four, five = _split(2), _split(3)

    assert (four.state, reasons_of(four)) == (FieldState.OPEN, set())
    assert (five.state, reasons_of(five)) == (FieldState.OPEN, {ReviewReason.ANSWERS_DISAGREE})
    assert five.answers_still_needed == 1


def test_an_expert_answer_is_not_one_of_the_annotators_answers() -> None:
    expert = vote(TIGRINUS, role=EXPERT, author=SELMA, on_hand=ONLY_SELMA)

    judged = _split(2, extra=(expert,))

    assert reasons_of(judged) == set()


def test_a_field_stays_with_the_annotators_while_no_expert_is_on_hand() -> None:
    judged = _split(3, NOBODY)

    assert (judged.state, reasons_of(judged)) == (FieldState.OPEN, set())


def test_a_field_with_the_experts_takes_no_further_annotator() -> None:
    assert (_split(3).more_annotators, _split(2).more_annotators > 0) == (0, True)


def test_the_rule_in_force_sets_how_many_annotators_answer_before_the_experts() -> None:
    asks_six = Rule.of(dataclasses.replace(DEFAULT_RULE, answers_before_experts=6))

    sixth = vote(TIGRINUS, on_hand=ONLY_SELMA)

    five, six = _split(3, rule=asks_six), _split(3, extra=(sixth,), rule=asks_six)

    assert reasons_of(five) == set()
    assert reasons_of(six) == {ReviewReason.ANSWERS_DISAGREE}


def test_a_field_that_stays_open_after_the_only_expert_needs_another_one() -> None:
    expert = vote(TIGRINUS, role=EXPERT, author=SELMA, on_hand=ONLY_SELMA)

    judged = _split(3, extra=(expert,))

    assert (judged.state, judged.needs_another_expert) == (FieldState.OPEN, True)
