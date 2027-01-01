"""Unit tests of a field that an expert's answer takes out of Final (D-943, UC-19 E7.1).

Such a field goes to the other experts at once, although its annotators are too few to send a
field whose answers disagree. A field that annotators alone, a new version of the rule or a
calibration leave open waits for more annotators.
"""

import dataclasses
import datetime as dt
import uuid
from typing import Final

import pytest

from pacha.annotation.consensus.experts import ExpertsOnHand
from pacha.annotation.consensus.judgement import RuleVersion, RuleVersions, judge
from pacha.annotation.consensus.rule import FieldShape, Rule
from pacha.annotation.defaults import DEFAULT_RULE
from pacha.shared_kernel.enumerations import FieldKind, FieldState, Role
from pacha.shared_kernel.identifiers import FieldValueId, PersonId, RecordId
from pacha.shared_kernel.values import ArrivalKey
from tests.support.votes import vote

RULE: Final = Rule.of(DEFAULT_RULE)
# Under this version a field waits for the experts only after ten annotators' answers, so a test
# with six or seven sees the reopening alone (D-986).
PATIENT_RULE: Final = Rule.of(dataclasses.replace(DEFAULT_RULE, answers_before_experts=10))
DEER: Final = FieldValueId(uuid.UUID(int=731))
GOAT: Final = FieldValueId(uuid.UUID(int=732))
SPECIES: Final = FieldShape(FieldKind.SPECIES, several_values=False)
EXPERT: Final = 1
ONE_EXPERT: Final = ExpertsOnHand(
    experts=frozenset({PersonId(uuid.UUID(int=EXPERT))}), specialists=frozenset()
)


def test_a_late_expert_answer_that_reopens_a_final_field_sends_it_to_the_experts() -> None:
    final = [vote(DEER), vote(DEER), vote(DEER)]
    late = vote(GOAT, role=Role.SPECIALIST)
    after = vote(GOAT)

    judged = judge([*final, late, after], SPECIES, RULE)

    waits = judged.history.disagreement
    assert judged.state is FieldState.OPEN
    assert waits is not None
    assert (waits.holds, waits.since) == (True, late.arrival)


def test_a_field_that_an_expert_reopens_takes_one_more_expert_and_no_annotator() -> None:
    final = [vote(DEER), vote(DEER), vote(DEER)]

    judged = judge([*final, vote(GOAT, role=Role.EXPERT)], SPECIES, RULE)

    # One more expert who names the deer makes the field Final, so no annotator's answer is asked
    # for (D-943, D-541).
    assert judged.state is FieldState.OPEN
    assert (judged.more_annotators, judged.more_experts) == (0, 1)


def test_an_expert_answer_on_a_field_that_was_never_final_reopens_nothing() -> None:
    answers = [vote(DEER), vote(GOAT, role=Role.SPECIALIST)]

    judged = judge(answers, SPECIES, RULE)

    waits = judged.history.disagreement
    assert judged.state is FieldState.OPEN
    assert waits is None or not waits.holds
    assert judged.more_annotators > 0


def test_a_field_that_is_final_again_is_no_longer_reopened() -> None:
    final = [vote(DEER), vote(DEER), vote(DEER)]
    reopening = vote(GOAT, role=Role.SPECIALIST)
    final_again = [vote(DEER), vote(DEER)]
    last = vote(GOAT)

    judged = judge([*final, reopening, *final_again, last], SPECIES, PATIENT_RULE)

    waits = judged.history.disagreement
    assert judged.state is FieldState.OPEN
    assert waits is None or not waits.holds
    assert judged.more_annotators > 0


def test_annotators_who_take_a_field_out_of_final_send_it_to_no_expert() -> None:
    # An expert agreed before them, so only who reopened the field decides, not who answered it.
    final = [vote(DEER), vote(DEER), vote(DEER), vote(DEER, role=Role.EXPERT)]
    dissenting = [vote(GOAT) for _ in range(4)]

    judged = judge([*final, *dissenting], SPECIES, PATIENT_RULE)

    waits = judged.history.disagreement
    assert judge(final, SPECIES, PATIENT_RULE).state is FieldState.FINAL
    assert judged.state is FieldState.OPEN
    assert waits is None or not waits.holds


def test_new_parameters_that_take_a_field_out_of_final_send_it_to_no_expert() -> None:
    """A signed version and a calibration both reach the judge as later parameters (D-1095)."""
    final = [vote(DEER), vote(DEER), vote(DEER), vote(DEER, role=Role.EXPERT)]
    after = ArrivalKey(
        final[-1].arrival.stamp + dt.timedelta(minutes=1), RecordId(uuid.UUID(int=733))
    )
    # An expert counts as two people, so the four agreeing answers count as five.
    stricter = RuleVersion(Rule.of(dataclasses.replace(DEFAULT_RULE, minimum_agreeing_people=6)))

    judged = judge(final, SPECIES, RuleVersions(RuleVersion(RULE), ((after, stricter),)))

    waits = judged.history.disagreement
    assert judge(final, SPECIES, RULE).state is FieldState.FINAL
    assert judged.state is FieldState.OPEN
    assert waits is None or not waits.holds


def test_a_flagged_reopened_field_waits_for_the_flag_alone() -> None:
    final = [vote(DEER), vote(DEER), vote(DEER)]
    reopening = vote(GOAT, role=Role.SPECIALIST)
    flagged = vote(GOAT, flagged=True)

    judged = judge([*final, reopening, flagged], SPECIES, RULE)

    flag, waits = judged.history.flag, judged.history.disagreement
    assert flag is not None
    assert flag.holds
    assert waits is None or not waits.holds


def test_a_reopened_sensitive_species_waits_for_that_reason_alone() -> None:
    shape = FieldShape(FieldKind.SPECIES, several_values=False, sensitive_values=frozenset({DEER}))
    final = [vote(GOAT), vote(GOAT), vote(GOAT)]
    reopening = vote(DEER, role=Role.EXPERT)

    judged = judge([*final, reopening], shape, RULE)

    sensitive, waits = judged.history.sensitive, judged.history.disagreement
    assert judged.state is FieldState.OPEN
    assert sensitive is not None
    assert sensitive.holds
    assert waits is None or not waits.holds


@pytest.mark.parametrize(
    ("roles", "listed"),
    [((Role.ANNOTATOR, Role.ANNOTATOR), False), ((Role.SPECIALIST,), True)],
    ids=["annotators' disagreement", "reopened by a specialist"],
)
def test_only_a_reopened_field_needs_another_expert_before_the_annotators_are_enough(
    roles: tuple[Role, ...], *, listed: bool
) -> None:
    opening = [vote(DEER), vote(DEER), vote(DEER)] if listed else [vote(DEER)]
    later = [vote(GOAT, role=role, author=EXPERT if listed else None) for role in roles]
    answers = [*opening, *later[:-1]]
    last = vote(GOAT, role=roles[-1], author=EXPERT if listed else None, on_hand=ONE_EXPERT)

    judged = judge([*answers, last], SPECIES, RULE)

    assert (judged.state, judged.needs_another_expert) == (FieldState.OPEN, listed)
