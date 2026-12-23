"""The cases of the consensus rule: sensitive species, blanks, unknowns and the waiver (D-273).

Each test builds answers by hand and reads the judgement, so each boundary shows without a file.
Under the default rule an annotator adds 1.386294 points and an expert 3.476099. A blank answer
adds half of that, 0.693147 for an annotator, and the detector's «nothing found» adds 1.39
(D-692, D-1008). A field needs 2.944439 points with three people agreeing, and a sensitive
species' species field needs 4.184591 with two experts, or one expert beside two annotators
(D-691, D-727, D-741).
"""

import dataclasses
import datetime as dt
import uuid
from collections.abc import Callable
from typing import Final

import pytest
from hypothesis import assume, example, given
from hypothesis import strategies as st

from pacha.annotation.consensus.detector import Detector, DetectorFinding
from pacha.annotation.consensus.experts import ExpertsOnHand
from pacha.annotation.consensus.judgement import FieldJudgement, judge
from pacha.annotation.consensus.rule import (
    CountedAnswer,
    FieldShape,
    ListedValue,
    Points,
    Rule,
    arrival_order,
)
from pacha.annotation.defaults import DEFAULT_RULE
from pacha.shared_kernel.enumerations import AnswerKind, FieldKind, FieldState, FinalKind, Role
from pacha.shared_kernel.identifiers import FieldValueId, PersonId, RecordId
from pacha.shared_kernel.values import ArrivalKey
from tests.support.votes import START, vote

RULE: Final = Rule.of(DEFAULT_RULE)
TAPIR: Final = FieldValueId(uuid.UUID(int=301))
MARGAY: Final = FieldValueId(uuid.UUID(int=302))
TIGRILLO: Final = FieldValueId(uuid.UUID(int=305))
DEER: Final = FieldValueId(uuid.UUID(int=303))
GOAT: Final = FieldValueId(uuid.UUID(int=304))
BLANK: Final = FieldValueId(uuid.UUID(int=401))
ANIMAL: Final = FieldValueId(uuid.UUID(int=402))
PERSON: Final = FieldValueId(uuid.UUID(int=403))
WALK: Final = FieldValueId(uuid.UUID(int=501))
MALE: Final = FieldValueId(uuid.UUID(int=601))
SPECIES: Final = FieldShape(
    FieldKind.SPECIES,
    several_values=False,
    sensitive_values=frozenset({TAPIR, MARGAY, TIGRILLO}),
)
TYPE: Final = FieldShape(
    FieldKind.LIST_OF_VALUES, several_values=False, blank_value=BLANK, animal_value=ANIMAL
)
SEX: Final = FieldShape(FieldKind.LIST_OF_VALUES, several_values=False)
BEHAVIOUR: Final = FieldShape(
    FieldKind.LIST_OF_VALUES,
    several_values=True,
    values=(ListedValue(WALK, START - dt.timedelta(days=1)),),
)
COUNT: Final = FieldShape(FieldKind.NUMBER, several_values=False)
EXPERT_ID: Final = 900
SPECIALIST_ID: Final = 901
EXPERT_ON_HAND: Final = ExpertsOnHand(frozenset({PersonId(uuid.UUID(int=EXPERT_ID))}), frozenset())
TWO_EXPERTS_ON_HAND: Final = ExpertsOnHand(
    frozenset({PersonId(uuid.UUID(int=EXPERT_ID)), PersonId(uuid.UUID(int=902))}), frozenset()
)
"""The expert of EXPERT_ON_HAND and a second expert who joined after her."""
SPECIALIST_ONLY: Final = ExpertsOnHand(
    frozenset(), frozenset({PersonId(uuid.UUID(int=SPECIALIST_ID))})
)
NOBODY: Final = ExpertsOnHand(frozenset(), frozenset())
NOTHING_FOUND: Final = Detector(DetectorFinding.NOTHING_FOUND)
BOXED_FIRST: Final = Detector(boxes=frozenset({ArrivalKey(START, RecordId(uuid.UUID(int=1)))}))
"""A box of the detector that arrived before every answer."""


def _summary(judged: FieldJudgement) -> tuple[object, ...]:
    return judged.state, judged.final_kind, judged.lead, judged.answers_still_needed


def _many(  # pylint: disable=too-many-arguments  # The parts of each answer.
    count: int,
    *values: FieldValueId,
    role: Role = Role.ANNOTATOR,
    kind: AnswerKind = AnswerKind.VALUE,
    number: float | None = None,
    on_hand: ExpertsOnHand | None = None,
) -> list[CountedAnswer]:
    return [
        vote(*values, role=role, kind=kind, number=number, on_hand=on_hand) for _ in range(count)
    ]


# The rule refuses parameters that stop its vote.


_ZERO: Final = Points(0)


@pytest.mark.parametrize(
    "change",
    [
        lambda: dataclasses.replace(RULE, annotator=_ZERO),
        lambda: dataclasses.replace(RULE, expert=_ZERO),
        lambda: dataclasses.replace(RULE, blank=dataclasses.replace(RULE.blank, annotator=_ZERO)),
        lambda: dataclasses.replace(RULE, blank=dataclasses.replace(RULE.blank, expert=_ZERO)),
    ],
    ids=["annotator", "expert", "annotator's blank", "expert's blank"],
)
def test_an_answer_that_adds_no_point_is_refused(change: Callable[[], Rule]) -> None:
    refusal = "^a starting reliability at or under one half adds no point to the vote$"

    with pytest.raises(ValueError, match=refusal):
        change()


# A sensitive species' species field needs the sensitive target and its experts (D-741, D-948).


def test_three_annotators_who_name_a_sensitive_species_need_one_expert_more() -> None:
    judged = judge(_many(3, TAPIR, on_hand=EXPERT_ON_HAND), SPECIES, RULE)

    assert _summary(judged) == (FieldState.OPEN, None, 4_158_882, 1)
    assert (judged.names_sensitive_species, judged.needs_another_expert) == (True, False)


def test_two_agreeing_experts_make_a_sensitive_species_final() -> None:
    judged = judge(_many(2, TAPIR, role=Role.EXPERT), SPECIES, RULE)

    assert _summary(judged) == (FieldState.FINAL, FinalKind.VALUE, 6_952_198, 0)
    assert (judged.names_sensitive_species, judged.final_under_waiver) == (True, False)


def test_one_expert_beside_two_annotators_makes_a_sensitive_species_final() -> None:
    answers = [vote(TAPIR, role=Role.EXPERT), *_many(2, TAPIR)]

    judged = judge(answers, SPECIES, RULE)

    assert _summary(judged) == (FieldState.FINAL, FinalKind.VALUE, 6_248_687, 0)


def test_one_expert_beside_one_annotator_waits_for_a_second_annotator() -> None:
    # The lead of 4.862393 already clears the target, so only the people of D-741 are missing.
    judged = judge([vote(TAPIR, role=Role.EXPERT), vote(TAPIR)], SPECIES, RULE)

    assert _summary(judged) == (FieldState.OPEN, None, 4_862_393, 1)


def test_one_disagreeing_annotator_leaves_an_expert_and_two_annotators_final() -> None:
    # UC-37 step 1: one expert and two annotators against one annotator lead by 4.86 points.
    answers = [vote(TAPIR, role=Role.EXPERT), *_many(2, TAPIR), vote(DEER)]

    judged = judge(answers, SPECIES, RULE)

    assert _summary(judged) == (FieldState.FINAL, FinalKind.VALUE, 4_862_393, 0)


def test_an_expert_against_an_expert_and_two_annotators_leaves_the_field_open() -> None:
    answers = [vote(TAPIR, role=Role.EXPERT), *_many(2, TAPIR), vote(MARGAY, role=Role.EXPERT)]

    judged = judge(answers, SPECIES, RULE)

    assert _summary(judged)[:3] == (FieldState.OPEN, None, 2_772_588)


@pytest.mark.parametrize(
    ("other", "state", "sensitive"),
    [(TAPIR, FieldState.OPEN, True), (GOAT, FieldState.FINAL, False)],
    ids=["a sensitive species", "an ordinary species"],
)
def test_any_current_answer_that_names_a_sensitive_species_applies_the_strict_rule(
    other: FieldValueId,
    state: FieldState,
    sensitive: bool,  # noqa: FBT001  # pytest passes each parametrized value by keyword.
) -> None:
    # D-948: four deer against one answer lead by 4.158882, over the ordinary target and under
    # the sensitive one.
    judged = judge([*_many(4, DEER), vote(other)], SPECIES, RULE)

    assert (judged.state, judged.lead, judged.names_sensitive_species) == (
        state,
        4_158_882,
        sensitive,
    )


def test_a_superseded_answer_that_named_a_sensitive_species_applies_no_strict_rule() -> None:
    tapir = vote(TAPIR, author=7, written=START)
    deer = vote(DEER, author=7, written=START + dt.timedelta(minutes=5))

    judged = judge([*_many(3, DEER), tapir, deer], SPECIES, RULE)

    assert (judged.state, judged.names_sensitive_species) == (FieldState.FINAL, False)
    assert judged.superseded == frozenset({tapir.answer})


def test_the_strict_rule_applies_to_the_species_field_only() -> None:
    sensitive_list = dataclasses.replace(SPECIES, kind=FieldKind.LIST_OF_VALUES)

    judged = judge(_many(3, TAPIR), sensitive_list, RULE)

    assert (judged.state, judged.names_sensitive_species) == (FieldState.FINAL, True)


@pytest.mark.parametrize(
    ("experts", "beside", "annotators", "state"),
    [(2, 3, 2, FieldState.OPEN), (1, 2, 1, FieldState.FINAL), (2, 1, 1, FieldState.FINAL)],
    ids=["three annotators beside an expert", "one expert", "one annotator beside an expert"],
)
def test_both_numbers_of_experts_and_annotators_are_parameters(
    experts: int, beside: int, annotators: int, state: FieldState
) -> None:
    # Under the default numbers, two annotators beside the expert are Final and one is not.
    values = dataclasses.replace(
        DEFAULT_RULE, sensitive_species_experts=experts, annotators_beside_one_expert=beside
    )
    answers = [vote(TAPIR, role=Role.EXPERT), *_many(annotators, TAPIR)]

    judged = judge(answers, SPECIES, Rule.of(values))

    assert judged.state is state


def test_a_specialist_counts_as_an_expert_of_a_sensitive_species() -> None:
    answers = [vote(TAPIR, role=Role.SPECIALIST), vote(TAPIR, role=Role.EXPERT)]

    assert judge(answers, SPECIES, RULE).state is FieldState.FINAL


def test_answers_still_needed_count_experts_and_annotators_together() -> None:
    # UC-16 main.2: an annotator flagged the species and another answered tigrillo, a sensitive
    # species here; an expert's and an annotator's answers, or two experts', would make it Final.
    flag = vote(kind=AnswerKind.UNKNOWN, flagged=True, on_hand=EXPERT_ON_HAND)
    tigrillo = vote(TIGRILLO, on_hand=EXPERT_ON_HAND)
    margay = vote(MARGAY, role=Role.EXPERT, author=EXPERT_ID, on_hand=EXPERT_ON_HAND)

    before = judge([flag, tigrillo], SPECIES, RULE)
    after = judge([flag, tigrillo, margay], SPECIES, RULE)

    assert _summary(before) == (FieldState.OPEN, None, 1_386_294, 2)
    assert _summary(after) == (FieldState.OPEN, None, 2_089_805, 1)
    # The one expert on hand answered, and two annotators who answer margay would make the field
    # Final beside her, so it waits for no other expert (D-741, UC-16 main).
    assert (before.needs_another_expert, after.needs_another_expert) == (False, False)


def test_an_expert_still_needed_counts_as_two_people_toward_the_minimum() -> None:
    # Five people must agree. Two experts beside one annotator's tapir make five people, while
    # one expert makes three and leaves two annotators to find (D-691, D-741, D-786).
    rule = dataclasses.replace(RULE, minimum_people=5)

    judged = judge([vote(TAPIR, on_hand=EXPERT_ON_HAND)], SPECIES, rule)

    assert (judged.state, judged.answers_still_needed) == (FieldState.OPEN, 2)


def test_the_only_experts_answer_beside_two_annotators_makes_her_margay_final() -> None:
    flag = vote(kind=AnswerKind.UNKNOWN, flagged=True, on_hand=EXPERT_ON_HAND)
    tigrillo = vote(TIGRILLO, on_hand=EXPERT_ON_HAND)
    margay = vote(MARGAY, role=Role.EXPERT, author=EXPERT_ID, on_hand=EXPERT_ON_HAND)

    judged = judge(
        [flag, tigrillo, margay, *_many(2, MARGAY, on_hand=EXPERT_ON_HAND)], SPECIES, RULE
    )

    assert _summary(judged) == (FieldState.FINAL, FinalKind.VALUE, 4_862_393, 0)


@pytest.mark.parametrize(
    ("annotators", "state", "still"),
    [(0, FieldState.OPEN, 1), (1, FieldState.OPEN, 1), (2, FieldState.FINAL, 0)],
    ids=["the expert alone", "beside one annotator", "beside two annotators"],
)
def test_a_sensitive_species_the_only_expert_agrees_on_waits_for_no_other_expert(
    annotators: int, state: FieldState, still: int
) -> None:
    # The expert on hand answered, so no expert on hand may answer it; annotators still may.
    tapir = vote(TAPIR, role=Role.EXPERT, author=EXPERT_ID, on_hand=EXPERT_ON_HAND)

    judged = judge([tapir, *_many(annotators, TAPIR, on_hand=EXPERT_ON_HAND)], SPECIES, RULE)

    assert (judged.state, judged.answers_still_needed) == (state, still)
    assert judged.needs_another_expert is False


def test_annotators_whom_the_only_expert_disagrees_with_wait_for_another_expert() -> None:
    deer = vote(DEER, role=Role.EXPERT, author=EXPERT_ID, on_hand=EXPERT_ON_HAND)

    judged = judge([deer, *_many(3, TAPIR, on_hand=EXPERT_ON_HAND)], SPECIES, RULE)

    assert _summary(judged)[:3] == (FieldState.OPEN, None, 682_783)
    assert judged.needs_another_expert is True


@pytest.mark.parametrize(
    ("newest", "missing"),
    [(EXPERT_ON_HAND, True), (TWO_EXPERTS_ON_HAND, False)],
    ids=["she alone on hand", "a second expert joined"],
)
def test_the_newest_answers_experts_on_hand_decide_who_may_still_answer(
    newest: ExpertsOnHand,
    missing: bool,  # noqa: FBT001  # pytest passes each parametrized value by keyword.
) -> None:
    # The only expert flagged her own answer while she alone was on hand. A second expert who
    # joined before the annotator's answer arrived may answer the field (D-941).
    flagged = vote(MALE, role=Role.EXPERT, author=EXPERT_ID, flagged=True, on_hand=EXPERT_ON_HAND)

    judged = judge([flagged, vote(MALE, on_hand=newest)], SEX, RULE)

    assert (judged.state, judged.needs_another_expert) == (FieldState.OPEN, missing)


# A blank has its own weights, its own minimum and the detector's vote (D-277, D-1008).


def test_four_blanks_with_the_detectors_nothing_found_become_final() -> None:
    # UC-37 step 1: four blanks of 0.693147 and the detector's 1.39 give 4.162588.
    judged = judge(_many(4, BLANK), TYPE, RULE, detector=NOTHING_FOUND)

    assert _summary(judged) == (FieldState.FINAL, FinalKind.VALUE, 4_162_588, 0)
    assert judged.disputed_blank is False


@pytest.mark.parametrize(
    ("blanks", "summary"),
    [
        (4, (FieldState.OPEN, None, 2_772_588, 1)),
        (5, (FieldState.FINAL, FinalKind.VALUE, 3_465_735, 0)),
    ],
)
def test_without_the_detectors_vote_four_blanks_fall_short_of_the_target(
    blanks: int, summary: tuple[object, ...]
) -> None:
    judged = judge(_many(blanks, BLANK), TYPE, RULE)

    assert _summary(judged) == summary


def test_three_blanks_lead_enough_and_still_need_a_fourth_person() -> None:
    judged = judge(_many(3, BLANK), TYPE, RULE, detector=NOTHING_FOUND)

    assert _summary(judged) == (FieldState.OPEN, None, 3_469_441, 1)


def test_the_people_who_must_answer_blank_are_a_parameter() -> None:
    rule = Rule.of(dataclasses.replace(DEFAULT_RULE, blank_minimum_annotators=3))

    judged = judge(_many(3, BLANK), TYPE, rule, detector=NOTHING_FOUND)

    assert judged.state is FieldState.FINAL


def test_the_weight_of_a_blank_answer_is_a_parameter() -> None:
    rule = Rule.of(dataclasses.replace(DEFAULT_RULE, blank_answer_weight=1.0))

    judged = judge(_many(4, BLANK), TYPE, rule)

    assert (judged.state, judged.lead) == (FieldState.FINAL, 5_545_176)


@pytest.mark.parametrize(
    ("on_hand", "missing"), [(EXPERT_ON_HAND, False), (NOBODY, True)], ids=["expert", "none"]
)
def test_a_detection_disputes_a_blank_which_waits_for_an_expert(
    on_hand: ExpertsOnHand,
    missing: bool,  # noqa: FBT001  # pytest passes each parametrized value by keyword.
) -> None:
    # No waiver frees a disputed blank, so an organisation with no expert lists it (D-941).
    answers = _many(4, BLANK, on_hand=on_hand)

    judged = judge(answers, TYPE, RULE, detector=BOXED_FIRST)

    assert _summary(judged) == (FieldState.OPEN, None, 2_772_588, 1)
    assert judged.needs_another_expert is missing


@pytest.mark.parametrize(
    ("other", "state"),
    [(PERSON, FieldState.FINAL), (ANIMAL, FieldState.OPEN)],
    ids=["a person", "an animal"],
)
def test_only_an_answer_that_reports_an_animal_disputes_a_blank(
    other: FieldValueId, state: FieldState
) -> None:
    # The other answer arrives first, so the blank is never Final before it.
    answers = [vote(other), *_many(5, BLANK)]

    judged = judge(answers, TYPE, RULE, detector=NOTHING_FOUND)

    # Five blanks of 0.693147 and the detector's 1.39 lead the other answer by 3.469441.
    assert (judged.state, judged.lead) == (state, 3_469_441)


def test_a_blank_that_became_final_stays_final_and_disputed_after_an_animal_answer() -> None:
    blanks = _many(4, BLANK, on_hand=EXPERT_ON_HAND)

    judged = judge([*blanks, vote(ANIMAL)], TYPE, RULE, detector=NOTHING_FOUND)

    assert _summary(judged) == (FieldState.FINAL, FinalKind.VALUE, 2_776_294, 0)
    assert (judged.disputed_blank, judged.final_under_waiver) == (True, False)


def test_a_blank_that_left_final_before_its_dispute_arrived_stays_open() -> None:
    # Five blanks are Final at 3.465735; «Persona» lowers the lead to 2.079441 and reopens the
    # field, so the animal answer that follows disputes an Open field (D-247). The held field
    # needs two more blanks to reach the target.
    answers = [*_many(5, BLANK), vote(PERSON), vote(ANIMAL)]

    judged = judge(answers, TYPE, RULE)

    assert _summary(judged) == (FieldState.OPEN, None, 2_079_441, 2)
    assert judged.disputed_blank is False


def test_a_blank_that_an_animal_overtook_stays_open_once_the_animal_falls() -> None:
    # Five blanks are Final at 3.465735, and six animal answers then make the animal Final at
    # 4.852029, which ends the blank's ground. Three more blanks lower the animal's lead to
    # 2.772588, so the field reopens and never returns to the blank (D-247).
    answers = [*_many(5, BLANK), *_many(6, ANIMAL), *_many(3, BLANK)]

    judged = judge(answers, TYPE, RULE)

    assert _summary(judged) == (FieldState.OPEN, None, 2_772_588, 1)
    assert judged.disputed_blank is False


def test_a_box_that_arrives_after_a_final_blank_leaves_it_final_and_disputed() -> None:
    blanks = _many(5, BLANK, on_hand=EXPERT_ON_HAND)
    late = vote(ANIMAL, on_hand=EXPERT_ON_HAND)
    box = ArrivalKey(late.arrival.stamp - dt.timedelta(seconds=1), RecordId(uuid.UUID(int=1)))

    judged = judge([*blanks, late], TYPE, RULE, detector=Detector(boxes=frozenset({box})))

    assert _summary(judged) == (FieldState.FINAL, FinalKind.VALUE, 2_079_441, 0)
    assert (judged.disputed_blank, judged.needs_another_expert) == (True, False)


def test_a_box_that_arrives_last_leaves_a_final_blank_final_and_disputed() -> None:
    blanks = _many(5, BLANK)
    box = ArrivalKey(blanks[-1].arrival.stamp + dt.timedelta(seconds=1), RecordId(uuid.UUID(int=1)))

    judged = judge(blanks, TYPE, RULE, detector=Detector(boxes=frozenset({box})))

    assert (judged.state, judged.disputed_blank) == (FieldState.FINAL, True)


def test_a_disputed_final_blank_with_no_expert_on_hand_needs_another_expert() -> None:
    # The waiver frees no blank, so the blank stands Final on its own rule (D-277).
    blanks = _many(4, BLANK, on_hand=NOBODY)
    late = vote(ANIMAL, on_hand=NOBODY)

    judged = judge([*blanks, late], TYPE, RULE, detector=NOTHING_FOUND)

    assert (judged.state, judged.disputed_blank, judged.needs_another_expert) == (
        FieldState.FINAL,
        True,
        True,
    )
    assert judged.final_under_waiver is False


def test_a_blank_that_meets_its_rule_is_never_final_under_the_waiver() -> None:
    judged = judge(_many(4, BLANK, on_hand=NOBODY), TYPE, RULE, detector=NOTHING_FOUND)

    assert (judged.state, judged.final_under_waiver) == (FieldState.FINAL, False)


def test_the_detector_votes_only_once_someone_answers_blank() -> None:
    judged = judge(_many(3, ANIMAL), TYPE, RULE, detector=NOTHING_FOUND)

    assert _summary(judged) == (FieldState.FINAL, FinalKind.VALUE, 4_158_882, 0)


def test_an_experts_animal_answer_takes_a_disputed_blank_out_of_final() -> None:
    answers = [*_many(4, BLANK), vote(ANIMAL), vote(ANIMAL, role=Role.EXPERT)]

    judged = judge(answers, TYPE, RULE, detector=NOTHING_FOUND)

    # The animal's 4.862393 points lead the blank's 4.162588 by too little to be Final.
    assert _summary(judged) == (FieldState.OPEN, None, 699_805, 2)
    assert judged.disputed_blank is False


def test_an_experts_blank_ends_the_hold_of_a_disputed_blank() -> None:
    answers = [*_many(4, BLANK), vote(BLANK, role=Role.EXPERT)]

    judged = judge(answers, TYPE, RULE, detector=BOXED_FIRST)

    # Four blanks of 0.693147 and her 1.738049 give 4.510637 points with six people.
    assert _summary(judged) == (FieldState.FINAL, FinalKind.VALUE, 4_510_637, 0)


def test_a_box_right_after_an_experts_answer_ends_no_ground_of_the_waiver() -> None:
    # Her role was removed before her doubt arrived, so nobody is on hand, and the waived flag
    # leaves seven blanks Final at 4.852029 points. The box that follows is no expert's answer,
    # so it ends no ground of the waiver, and the blank stays Final and disputed (D-247, D-947).
    answers = [
        *_many(7, BLANK, on_hand=NOBODY),
        vote(BLANK, role=Role.EXPERT, author=EXPERT_ID, flagged=True, on_hand=NOBODY),
    ]
    box = ArrivalKey(
        answers[-1].arrival.stamp + dt.timedelta(seconds=1), RecordId(uuid.UUID(int=1))
    )

    judged = judge(answers, TYPE, RULE, detector=Detector(boxes=frozenset({box})))

    assert (judged.state, judged.final_under_waiver, judged.disputed_blank) == (
        FieldState.FINAL,
        True,
        True,
    )


def test_a_leading_animal_becomes_final_beside_a_disputed_blank() -> None:
    answers = [*_many(3, ANIMAL), vote(BLANK)]

    judged = judge(answers, TYPE, RULE, detector=BOXED_FIRST)

    assert _summary(judged) == (FieldState.FINAL, FinalKind.VALUE, 3_465_735, 0)


# Not visible counts as a value, and only an expert's unknown is a vote (D-564, D-748).


@pytest.mark.parametrize("shape", [SEX, BEHAVIOUR, COUNT], ids=["one value", "several", "count"])
def test_three_annotators_not_visible_make_the_field_final_as_not_visible(
    shape: FieldShape,
) -> None:
    judged = judge(_many(3, kind=AnswerKind.NOT_VISIBLE), shape, RULE)

    assert _summary(judged) == (FieldState.FINAL, FinalKind.NOT_VISIBLE, 4_158_882, 0)
    assert judged.final_number is None


def test_not_visible_is_an_option_against_the_values() -> None:
    judged = judge([*_many(2, DEER), vote(kind=AnswerKind.NOT_VISIBLE)], SEX, RULE)

    assert _summary(judged) == (FieldState.OPEN, None, 1_386_294, 2)


def test_values_lead_not_visible_before_their_own_vote_counts() -> None:
    walking = _many(3, WALK)

    judged = judge([*walking, *_many(2, kind=AnswerKind.NOT_VISIBLE)], BEHAVIOUR, RULE)

    # «Value» leads not visible by one annotator, though the three agree on «Camina».
    assert (judged.state, judged.lead) == (FieldState.OPEN, 1_386_294)


def test_counts_lead_not_visible_and_keep_their_number_when_final() -> None:
    answers = [*_many(5, number=2.0), vote(kind=AnswerKind.NOT_VISIBLE)]

    judged = judge(answers, COUNT, RULE)

    assert (judged.state, judged.final_number, judged.lead) == (FieldState.FINAL, 2.0, 5_545_176)


def test_an_annotators_unknown_holds_the_field_as_a_flag_does() -> None:
    unknown = vote(kind=AnswerKind.UNKNOWN, on_hand=EXPERT_ON_HAND)

    held = judge([*_many(3, DEER), unknown], SEX, RULE)
    answered = judge([*_many(3, DEER), unknown, vote(DEER, role=Role.EXPERT)], SEX, RULE)

    assert _summary(held) == (FieldState.OPEN, None, 4_158_882, 1)
    assert answered.state is FieldState.FINAL


def test_two_experts_unknown_make_the_field_final_as_unknown() -> None:
    # UC-16 V2: an annotator flagged the field, and two experts cannot name the animal either.
    flag = vote(kind=AnswerKind.UNKNOWN, flagged=True)
    experts = _many(2, kind=AnswerKind.UNKNOWN, role=Role.EXPERT)

    judged = judge([flag, *experts], SEX, RULE)

    assert _summary(judged) == (FieldState.FINAL, FinalKind.UNKNOWN, 6_952_198, 0)


def test_a_specialists_unknown_votes_as_an_experts_does() -> None:
    # A specialist's answer counts as an expert's, her unknown included (D-270), so her unknown
    # is a vote (D-748).
    flag = vote(kind=AnswerKind.UNKNOWN, flagged=True)
    experts = [vote(kind=AnswerKind.UNKNOWN, role=role) for role in (Role.EXPERT, Role.SPECIALIST)]

    judged = judge([flag, *experts], SEX, RULE)

    assert _summary(judged) == (FieldState.FINAL, FinalKind.UNKNOWN, 6_952_198, 0)


@pytest.mark.parametrize(
    ("experts", "missing"),
    [(frozenset({EXPERT_ID}), True), (frozenset({EXPERT_ID, 902}), False)],
    ids=["she alone", "another expert"],
)
def test_an_experts_unknown_waits_for_another_expert(
    experts: frozenset[int],
    missing: bool,  # noqa: FBT001  # pytest passes each parametrized value by keyword.
) -> None:
    # D-914: with one active expert, her unknown waits for a second expert or a specialist.
    on_hand = ExpertsOnHand(
        frozenset(PersonId(uuid.UUID(int=person)) for person in experts), frozenset()
    )
    flag = vote(kind=AnswerKind.UNKNOWN, flagged=True, on_hand=on_hand)
    hers = vote(kind=AnswerKind.UNKNOWN, role=Role.EXPERT, author=EXPERT_ID, on_hand=on_hand)

    judged = judge([flag, hers], SEX, RULE)

    assert _summary(judged) == (FieldState.OPEN, None, 3_476_099, 1)
    assert judged.needs_another_expert is missing


# While no expert is active, a flag's and a sensitive species' experts are waived (D-273).


def test_annotators_make_a_flagged_sensitive_species_final_under_the_waiver() -> None:
    # UC-02 V4: four annotators' 5.545176 points clear the 4.184591 that the waiver asks.
    flag = vote(kind=AnswerKind.UNKNOWN, flagged=True, on_hand=NOBODY)

    judged = judge([flag, *_many(4, TAPIR, on_hand=NOBODY)], SPECIES, RULE)

    assert _summary(judged) == (FieldState.FINAL, FinalKind.VALUE, 5_545_176, 0)
    assert (judged.final_under_waiver, judged.names_sensitive_species) == (True, True)


def test_three_annotators_fall_short_of_the_stricter_lead_of_the_waiver() -> None:
    # UC-37 step 1: three annotators reach 98.46% of the 98.5% the waived field asks.
    judged = judge(_many(3, TAPIR, on_hand=NOBODY), SPECIES, RULE)

    assert _summary(judged) == (FieldState.OPEN, None, 4_158_882, 1)
    assert (judged.final_under_waiver, judged.needs_another_expert) == (False, False)


@pytest.mark.parametrize(
    ("blanks", "summary", "waived"),
    [
        (6, (FieldState.OPEN, None, 4_158_882, 1), False),
        (7, (FieldState.FINAL, FinalKind.VALUE, 4_852_029, 0), True),
    ],
)
def test_a_waived_flag_asks_a_blank_the_stricter_lead_with_the_blanks_own_weights(
    blanks: int,
    summary: tuple[object, ...],
    waived: bool,  # noqa: FBT001  # pytest passes each parametrized value by keyword.
) -> None:
    # UC-02 V4: the waiver asks a flagged field for 4.184591 points, and each blank adds 0.693147.
    flag = vote(kind=AnswerKind.UNKNOWN, flagged=True, on_hand=NOBODY)

    judged = judge([flag, *_many(blanks, BLANK, on_hand=NOBODY)], TYPE, RULE)

    assert _summary(judged) == summary
    assert judged.final_under_waiver is waived


@pytest.mark.parametrize(
    ("deer", "state", "waived"),
    [(3, FieldState.OPEN, False), (4, FieldState.FINAL, True)],
)
def test_a_flag_is_waived_with_no_expert_even_beside_a_specialist(
    deer: int,
    state: FieldState,
    waived: bool,  # noqa: FBT001  # pytest passes each parametrized value by keyword.
) -> None:
    flag = vote(kind=AnswerKind.UNKNOWN, flagged=True, on_hand=SPECIALIST_ONLY)

    judged = judge([flag, *_many(deer, DEER, on_hand=SPECIALIST_ONLY)], SPECIES, RULE)

    assert (judged.state, judged.final_under_waiver) == (state, waived)


def test_a_specialist_on_hand_keeps_the_experts_of_a_sensitive_species() -> None:
    judged = judge(_many(4, TAPIR, on_hand=SPECIALIST_ONLY), SPECIES, RULE)

    # Nobody but a specialist could answer it, so the coordinators' list holds it (D-941).
    assert (judged.state, judged.needs_another_expert) == (FieldState.OPEN, True)


def test_a_field_final_under_the_waiver_stays_final_after_an_expert_joins() -> None:
    # UC-37 post: an expert who joins changes none of these fields, nor a later answer of an
    # annotator, until an expert answers.
    under_waiver = _many(4, TAPIR, on_hand=NOBODY)
    late = _many(2, GOAT, on_hand=EXPERT_ON_HAND)

    judged = judge([*under_waiver, *late], SPECIES, RULE)

    assert _summary(judged) == (FieldState.FINAL, FinalKind.VALUE, 2_772_588, 0)
    assert (judged.final_under_waiver, judged.names_sensitive_species) == (True, True)
    assert judged.needs_another_expert is False


def test_a_field_final_under_the_waiver_misses_no_expert_while_none_is_active() -> None:
    under_waiver = _many(4, TAPIR, on_hand=NOBODY)
    late = vote(GOAT, on_hand=NOBODY)

    judged = judge([*under_waiver, late], SPECIES, RULE)

    assert (judged.state, judged.final_under_waiver, judged.needs_another_expert) == (
        FieldState.FINAL,
        True,
        False,
    )


def test_the_waiver_holds_from_the_answer_whose_arrival_found_no_expert() -> None:
    # The fourth answer arrived after the expert left and made the field Final; the fifth
    # arrived after an expert joined again (D-947).
    with_expert = _many(3, TAPIR, on_hand=EXPERT_ON_HAND)
    fourth = vote(TAPIR, on_hand=NOBODY)
    fifth = vote(GOAT, on_hand=EXPERT_ON_HAND)

    judged = judge([*with_expert, fourth, fifth], SPECIES, RULE)

    assert (judged.state, judged.final_under_waiver) == (FieldState.FINAL, True)


def test_a_field_final_under_the_waiver_keeps_that_ground_after_a_plain_final() -> None:
    # Her flag is waived at four deer; her own deer then withdraws the flag, and five deer are
    # Final without the waiver. Three goats later lower the lead to 2.772588, and the field
    # stays Final under the waiver, since no expert answered it (D-947).
    flag = vote(kind=AnswerKind.UNKNOWN, flagged=True, author=7, on_hand=NOBODY)
    deer = _many(4, DEER, on_hand=NOBODY)
    withdrawn = vote(DEER, author=7, on_hand=NOBODY)

    judged = judge([flag, *deer, withdrawn, *_many(3, GOAT, on_hand=NOBODY)], SEX, RULE)

    assert _summary(judged) == (FieldState.FINAL, FinalKind.VALUE, 2_772_588, 0)
    assert judged.final_under_waiver is True


@pytest.mark.parametrize(
    ("late", "disputed"), [(PERSON, False), (ANIMAL, True)], ids=["a person", "an animal"]
)
def test_a_blank_final_under_the_waiver_is_disputed_only_by_an_animal(
    late: FieldValueId,
    disputed: bool,  # noqa: FBT001  # pytest passes each parametrized value by keyword.
) -> None:
    flag = vote(kind=AnswerKind.UNKNOWN, flagged=True, on_hand=NOBODY)
    blanks = _many(7, BLANK, on_hand=NOBODY)

    judged = judge([flag, *blanks, vote(late, on_hand=NOBODY)], TYPE, RULE)

    assert (judged.state, judged.final_under_waiver) == (FieldState.FINAL, True)
    assert (judged.disputed_blank, judged.needs_another_expert) == (disputed, disputed)


def test_a_count_final_under_the_waiver_keeps_its_number() -> None:
    flag = vote(kind=AnswerKind.UNKNOWN, flagged=True, on_hand=NOBODY)
    agreed = _many(4, number=2.0, on_hand=NOBODY)
    late = vote(number=3.0, on_hand=EXPERT_ON_HAND)

    judged = judge([flag, *agreed, late], COUNT, RULE)

    assert (judged.state, judged.final_number, judged.final_under_waiver) == (
        FieldState.FINAL,
        2.0,
        True,
    )


def test_a_field_final_by_the_general_rule_reopens_on_a_later_annotators_answer() -> None:
    # Only the waiver and a disputed blank keep a Final that the answers no longer meet.
    judged = judge([*_many(3, DEER, on_hand=NOBODY), *_many(2, GOAT, on_hand=NOBODY)], SEX, RULE)

    assert _summary(judged) == (FieldState.OPEN, None, 1_386_294, 2)


def test_a_final_blank_reopens_on_a_later_answer_that_reports_no_animal() -> None:
    answers = [*_many(4, BLANK), vote(PERSON)]

    judged = judge(answers, TYPE, RULE, detector=NOTHING_FOUND)

    assert (judged.state, judged.lead, judged.disputed_blank) == (
        FieldState.OPEN,
        2_776_294,
        False,
    )


@pytest.mark.parametrize(
    ("value", "summary"),
    [
        (TAPIR, (FieldState.FINAL, FinalKind.VALUE, 9_021_275, 0)),
        (GOAT, (FieldState.OPEN, None, 2_069_077, 1)),
    ],
    ids=["agrees", "disagrees"],
)
def test_an_experts_answer_ends_the_ground_of_the_waiver(
    value: FieldValueId, summary: tuple[object, ...]
) -> None:
    under_waiver = _many(4, TAPIR, on_hand=NOBODY)
    expert = vote(value, role=Role.EXPERT, on_hand=EXPERT_ON_HAND)

    judged = judge([*under_waiver, expert], SPECIES, RULE)

    assert _summary(judged) == summary
    assert judged.final_under_waiver is False


def test_a_specialists_answer_ends_the_ground_of_the_waiver() -> None:
    # Four deer are Final under the waiver of the flag. A specialist's answer counts as an
    # expert's, so her goat reopens the field: the deer's 5.545176 points less her 3.476099
    # leave a lead of 2.069077 (D-270, D-947).
    flag = vote(kind=AnswerKind.UNKNOWN, flagged=True, on_hand=NOBODY)
    deer = _many(4, DEER, on_hand=NOBODY)
    goat = vote(GOAT, role=Role.SPECIALIST, author=SPECIALIST_ID, on_hand=SPECIALIST_ONLY)

    before = judge([flag, *deer], SPECIES, RULE)
    after = judge([flag, *deer, goat], SPECIES, RULE)

    assert (before.state, before.final_under_waiver) == (FieldState.FINAL, True)
    assert _summary(after) == (FieldState.OPEN, None, 2_069_077, 1)
    assert after.final_under_waiver is False


@pytest.mark.parametrize(
    ("fifth", "state"),
    [(EXPERT_ON_HAND, FieldState.OPEN), (NOBODY, FieldState.FINAL)],
    ids=["an expert on hand", "nobody on hand"],
)
def test_the_waiver_is_judged_with_the_experts_on_hand_at_each_arrival(
    fifth: ExpertsOnHand, state: FieldState
) -> None:
    # Four answers arrived while an expert was active; only the fifth answer's arrival decides
    # whether the waiver holds once she left (D-947).
    answers = [*_many(4, TAPIR, on_hand=EXPERT_ON_HAND), vote(TAPIR, on_hand=fifth)]

    assert judge(answers, SPECIES, RULE).state is state


def test_nothing_is_waived_while_the_experts_on_hand_are_unknown() -> None:
    flag = vote(kind=AnswerKind.UNKNOWN, flagged=True)

    judged = judge([flag, *_many(4, TAPIR)], SPECIES, RULE)

    assert (judged.state, judged.needs_another_expert) == (FieldState.OPEN, False)


# Properties that hold for any answers.

_SHAPES = st.sampled_from([SPECIES, TYPE, BEHAVIOUR, COUNT])
_ON_HAND = st.sampled_from([None, NOBODY, EXPERT_ON_HAND, SPECIALIST_ONLY])
_ANSWERS = st.lists(
    st.builds(
        vote,
        st.sampled_from([TAPIR, DEER, BLANK, ANIMAL, WALK]),
        role=st.sampled_from([Role.ANNOTATOR, Role.EXPERT, Role.SPECIALIST]),
        author=st.integers(min_value=1, max_value=5),
        kind=st.sampled_from(list(AnswerKind)),
        number=st.sampled_from([None, 1.0, 2.0]),
        flagged=st.booleans(),
        written=st.sampled_from([START + dt.timedelta(minutes=minute) for minute in range(3)]),
        on_hand=_ON_HAND,
    ),
    max_size=8,
)
# A field of «Tipo de observación» that four to seven annotators answer blank, then up to four
# more answers, most of them annotators' and some of them by an author who answered before.
_BLANK_FIRST = st.builds(
    lambda blanks, rest: [*blanks, *rest],
    st.integers(min_value=4, max_value=7).map(lambda count: _many(count, BLANK)),
    st.lists(
        st.builds(
            vote,
            st.sampled_from([BLANK, ANIMAL, PERSON, DEER]),
            role=st.sampled_from([Role.ANNOTATOR, Role.ANNOTATOR, Role.ANNOTATOR, Role.EXPERT]),
            author=st.none() | st.integers(min_value=1, max_value=3),
            flagged=st.booleans(),
            on_hand=_ON_HAND,
        ),
        max_size=4,
    ),
)


@example(answers=[*_many(5, BLANK), vote(PERSON), vote(ANIMAL)], boxes_before=[])
@example(answers=[*_many(5, BLANK), vote(PERSON), vote(ANIMAL)], boxes_before=[6])
@given(answers=_BLANK_FIRST, boxes_before=st.lists(st.integers(min_value=0, max_value=11)))
def test_a_field_not_final_before_its_newest_answer_never_becomes_a_disputed_blank(
    answers: list[CountedAnswer], boxes_before: list[int]
) -> None:
    # D-247 keeps Final only a blank that is Final when its dispute arrives; an answer never
    # turns an Open field into a Final one that the rule does not meet. Each box arrives just
    # before the answer that its position names, so no box arrives after the newest answer.
    arrived = sorted(answers, key=lambda answer: arrival_order(answer.arrival))
    boxes = frozenset(
        ArrivalKey(
            arrived[i % len(arrived)].arrival.stamp - dt.timedelta(seconds=1),
            RecordId(uuid.UUID(int=1)),
        )
        for i in boxes_before
    )
    detector = Detector(boxes=boxes)

    before = judge(arrived[:-1], TYPE, RULE, detector=detector)
    after = judge(arrived, TYPE, RULE, detector=detector)

    assert before.state is FieldState.FINAL or not after.disputed_blank


@given(answers=_ANSWERS, shape=_SHAPES, data=st.data())
def test_a_detector_box_changes_nothing_where_nobody_answered_blank(
    answers: list[CountedAnswer], shape: FieldShape, data: st.DataObject
) -> None:
    # A box disputes only a blank, so a field that no current answer answers blank judges alike
    # with and without boxes (D-277).
    assume(all(BLANK not in answer.values for answer in answers))
    minutes = data.draw(st.lists(st.integers(min_value=0, max_value=600), max_size=3))
    boxes = frozenset(
        ArrivalKey(START + dt.timedelta(minutes=m), RecordId(uuid.UUID(int=1))) for m in minutes
    )

    assert judge(answers, shape, RULE, detector=Detector(boxes=boxes)) == judge(
        answers, shape, RULE
    )


@given(answers=_ANSWERS, shape=_SHAPES)
def test_with_the_experts_on_hand_unknown_no_field_is_final_under_a_waiver(
    answers: list[CountedAnswer], shape: FieldShape
) -> None:
    unknown = [dataclasses.replace(answer, on_hand=None) for answer in answers]

    judged = judge(unknown, shape, RULE)

    assert (judged.final_under_waiver, judged.needs_another_expert) == (False, False)
