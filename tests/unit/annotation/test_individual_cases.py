"""What the consensus rule asks of the individual of an animal (D-286, UC-02 V15, UC-48).

Under the default rule an annotator adds 1.386294 points and an expert 3.476099. A field needs
2.944439 points with three people agreeing, and an expert counts as two people. The individual also
needs one expert, and 4.184591 points instead while the rule waives her because nobody can
answer as an expert (D-273, D-691).
"""

import uuid
from dataclasses import replace
from typing import Final

import pytest

from pacha.annotation.consensus.experts import ExpertsOnHand
from pacha.annotation.consensus.judgement import judge
from pacha.annotation.consensus.rule import CountedAnswer, FieldShape, Points, Rule
from pacha.annotation.defaults import DEFAULT_RULE
from pacha.shared_kernel.enumerations import AnswerKind, FieldKind, FieldState, FinalKind, Role
from pacha.shared_kernel.identifiers import FieldValueId, PersonId
from tests.support.votes import vote

RULE: Final = Rule.of(DEFAULT_RULE)
T_07: Final = FieldValueId(uuid.UUID(int=701))
T_09: Final = FieldValueId(uuid.UUID(int=702))
TAPIR: Final = FieldValueId(uuid.UUID(int=301))
INDIVIDUAL: Final = FieldShape(FieldKind.INDIVIDUAL, several_values=False)
SPECIES: Final = FieldShape(
    FieldKind.SPECIES, several_values=False, sensitive_values=frozenset({TAPIR})
)
AN_EXPERT: Final = ExpertsOnHand(frozenset({PersonId(uuid.UUID(int=900))}), frozenset())
NOBODY: Final = ExpertsOnHand(frozenset(), frozenset())


def _annotators(
    count: int, value: FieldValueId = T_07, *, on_hand: ExpertsOnHand = AN_EXPERT
) -> list[CountedAnswer]:
    return [vote(value, on_hand=on_hand) for _ in range(count)]


def _unsure(*, role: Role = Role.ANNOTATOR) -> CountedAnswer:
    """Give the answer «not identifiable», which votes on an individual field."""
    return replace(vote(kind=AnswerKind.UNKNOWN, role=role, on_hand=AN_EXPERT), unknown_votes=True)


def _expert(value: FieldValueId = T_07) -> CountedAnswer:
    return vote(value, role=Role.EXPERT, on_hand=AN_EXPERT)


def test_three_agreeing_annotators_wait_for_one_expert_who_confirms_the_individual() -> None:
    proposed = judge(_annotators(3), INDIVIDUAL, RULE)
    confirmed = judge([*_annotators(3), _expert()], INDIVIDUAL, RULE)

    assert (proposed.state, proposed.more_annotators, proposed.more_experts) == (
        FieldState.OPEN,
        0,
        1,
    )
    assert (confirmed.state, confirmed.final_values) == (FieldState.FINAL, frozenset({T_07}))


def test_an_expert_confirms_what_one_annotator_proposed() -> None:
    judged = judge([*_annotators(1), _expert()], INDIVIDUAL, RULE)

    assert judged.state is FieldState.FINAL


@pytest.mark.parametrize(("above", "state"), [(0, FieldState.FINAL), (1, FieldState.OPEN)])
def test_an_individual_is_final_once_its_lead_equals_the_need(
    above: int, state: FieldState
) -> None:
    # The need is the lead of one annotator and one expert, or a millionth of a point above it.
    need = Points(RULE.annotator + RULE.expert + above)

    judged = judge([*_annotators(1), _expert()], INDIVIDUAL, replace(RULE, target=need))

    assert judged.state is state


def test_an_expert_who_agrees_with_nobody_leaves_the_individual_open() -> None:
    judged = judge([*_annotators(1, T_09), _expert()], INDIVIDUAL, RULE)

    assert judged.state is FieldState.OPEN


def test_a_rule_of_four_people_sends_the_individual_to_the_expert_after_two_annotators() -> None:
    four_people = replace(RULE, minimum_people=4)

    first = judge(_annotators(1), INDIVIDUAL, four_people)
    second = judge(_annotators(2), INDIVIDUAL, four_people)

    assert (first.more_annotators, second.more_annotators) == (1, 0)


def test_a_wider_lead_sends_the_individual_to_the_expert_after_the_annotators_it_needs() -> None:
    # One expert and one annotator lead by 4.862393 points, so 6 points take two annotators beside
    # her, although the three people that the rule asks are met with one.
    wider = replace(RULE, target=Points(6_000_000))

    first = judge(_annotators(1), INDIVIDUAL, wider)
    second = judge(_annotators(2), INDIVIDUAL, wider)

    assert (first.more_annotators, second.more_annotators) == (1, 0)


def test_a_rule_of_two_people_still_asks_one_annotator_before_the_expert() -> None:
    nobody_yet = judge([], INDIVIDUAL, replace(RULE, minimum_people=2))

    assert nobody_yet.more_annotators == 1


@pytest.mark.parametrize(("annotators", "state"), [(3, FieldState.OPEN), (4, FieldState.FINAL)])
def test_without_an_expert_on_hand_the_individual_asks_the_stricter_lead(
    annotators: int, state: FieldState
) -> None:
    # Three annotators reach 4.158882 points, just under the 4.184591 of the stricter lead.
    judged = judge(_annotators(annotators, on_hand=NOBODY), INDIVIDUAL, RULE)

    assert (judged.state, judged.final_under_waiver) == (state, state is FieldState.FINAL)


def test_an_individual_final_without_an_expert_waits_to_be_confirmed_until_she_answers() -> None:
    answers = _annotators(4, on_hand=NOBODY)

    alone = judge(answers, INDIVIDUAL, RULE).history.to_confirm
    confirmed = judge([*answers, _expert()], INDIVIDUAL, RULE).history.to_confirm

    assert alone is not None
    assert confirmed is not None
    assert (alone.holds, confirmed.holds) == (True, False)


@pytest.mark.parametrize("on_hand", [AN_EXPERT, NOBODY], ids=["an expert", "nobody"])
def test_an_individual_waits_to_be_confirmed_and_a_sensitive_species_for_its_experts(
    on_hand: ExpertsOnHand,
) -> None:
    individual = judge(_annotators(4, on_hand=on_hand), INDIVIDUAL, RULE).history
    species = judge(_annotators(4, TAPIR, on_hand=on_hand), SPECIES, RULE).history

    assert (individual.to_confirm is None, individual.sensitive is None) == (False, True)
    assert (species.to_confirm is None, species.sensitive is None) == (True, False)


def test_annotators_who_cannot_identify_the_animal_vote_and_raise_no_flag() -> None:
    judged = judge([_unsure(), _unsure(), _unsure(role=Role.EXPERT)], INDIVIDUAL, RULE)

    assert (judged.state, judged.final_kind) == (FieldState.FINAL, FinalKind.UNKNOWN)
    assert judged.history.flag is None


def test_a_rule_that_asks_no_expert_takes_two_more_annotators_after_one_who_was_unsure() -> None:
    no_expert = replace(RULE, individual_needs_expert=False)

    first = judge([_unsure()], INDIVIDUAL, no_expert)
    agreed = judge([_unsure() for _ in range(3)], INDIVIDUAL, no_expert)

    assert (first.more_annotators, agreed.state) == (2, FieldState.FINAL)
