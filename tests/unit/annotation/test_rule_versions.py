"""Each arrival of a field reads the version of the consensus rule in force at it (D-694, D-1095).

A version rules from its arrival until the next version's arrival, and its own arrival reads
every answer of the field again under its values. A field that the new values no longer make
Final reopens, unless it stands Final under the waiver of an absent expert, which no version
takes away before an expert answers (D-947). The figures are points of the vote: an annotator
adds ln(0.80 / 0.20) = 1.386294, the ordinary target is ln(0.95 / 0.05) = 2.944439 and the
sensitive target ln(0.985 / 0.015) = 4.184591.
"""

import dataclasses
import datetime as dt
import uuid
from typing import Final

from pacha.annotation.consensus.experts import ExpertsOnHand
from pacha.annotation.consensus.judgement import RuleVersion, RuleVersions, judge
from pacha.annotation.consensus.rule import FieldShape, Rule
from pacha.annotation.defaults import DEFAULT_RULE, RuleValues
from pacha.shared_kernel.enumerations import FieldKind, FieldState, Role
from pacha.shared_kernel.identifiers import FieldValueId, PersonId, RecordId
from pacha.shared_kernel.values import ArrivalKey
from tests.support.votes import START, vote

TAPIR: Final = FieldValueId(uuid.UUID(int=301))
DEER: Final = FieldValueId(uuid.UUID(int=303))
SPECIES: Final = FieldShape(
    FieldKind.SPECIES, several_values=False, sensitive_values=frozenset({TAPIR})
)
UNMARKED: Final = FieldShape(FieldKind.SPECIES, several_values=False)
FIRST: Final = RuleVersion(Rule.of(DEFAULT_RULE), frozenset({TAPIR}))
NOBODY: Final = ExpertsOnHand(frozenset(), frozenset())


def _key(minute: int) -> ArrivalKey:
    """Give a version's arrival, minutes after the first answers' start."""
    return ArrivalKey(
        START + dt.timedelta(minutes=minute), RecordId(uuid.UUID(int=90_000 + minute))
    )


def _version(values: RuleValues) -> RuleVersion:
    """Give a version with the values given, marking the tapir sensitive."""
    return RuleVersion(Rule.of(values), frozenset({TAPIR}))


def test_a_stricter_version_reopens_a_field_that_three_annotators_made_final() -> None:
    answers = [vote(DEER, minute=minute) for minute in (1, 2, 3)]
    stricter = RuleVersions(
        FIRST, ((_key(10), _version(dataclasses.replace(DEFAULT_RULE, minimum_agreeing_people=4))),)
    )

    before = judge(answers, SPECIES, FIRST.rule)
    after = judge(answers, SPECIES, stricter)

    assert before.state is FieldState.FINAL
    assert (after.state, after.answers_still_needed, after.history.final_since) == (
        FieldState.OPEN,
        1,
        None,
    )


def test_a_field_final_under_the_waiver_stays_final_under_a_stricter_version() -> None:
    # Four annotators reach 5.545177 points on a sensitive species, above its target, and the
    # absent experts are waived; a version that asks five people would not make it Final.
    answers = [vote(TAPIR, minute=minute, on_hand=NOBODY) for minute in (1, 2, 3, 4)]
    stricter = _version(dataclasses.replace(DEFAULT_RULE, minimum_agreeing_people=5))

    kept = judge(answers, SPECIES, RuleVersions(FIRST, ((_key(10), stricter),)))
    fresh = judge(answers, SPECIES, stricter.rule)

    assert (kept.state, kept.final_under_waiver) == (FieldState.FINAL, True)
    assert fresh.state is FieldState.OPEN


def test_a_version_right_after_a_specialists_doubt_keeps_the_ground_of_the_waiver() -> None:
    # Her doubt gives no vote and holds the field for an expert, whom the organisation lacks, so
    # the four annotators' 5.545177 points make it Final at the sensitive target. The version's
    # arrival is no expert's answer, so it leaves that ground standing.
    on_hand = ExpertsOnHand(frozenset(), frozenset({PersonId(uuid.UUID(int=77))}))
    answers = [
        *(vote(DEER, minute=minute) for minute in (1, 2, 3, 4)),
        vote(DEER, role=Role.SPECIALIST, flagged=True, minute=5, on_hand=on_hand),
    ]
    stricter = RuleVersions(
        FIRST, ((_key(10), _version(dataclasses.replace(DEFAULT_RULE, minimum_agreeing_people=6))),)
    )

    judgement = judge(answers, SPECIES, stricter)

    assert (judgement.state, judgement.final_under_waiver) == (FieldState.FINAL, True)


def test_answers_before_a_version_keep_the_earlier_weight_until_it_arrives() -> None:
    # Two annotators reach 2.772589 points under version 1, below its target and its three
    # people. Version 2 counts each at ln(0.9 / 0.1) = 2.197225 and asks two people.
    answers = [vote(DEER, minute=minute) for minute in (1, 2, 11)]
    lighter = _version(
        dataclasses.replace(
            DEFAULT_RULE, annotator_starting_reliability=0.9, minimum_agreeing_people=2
        )
    )

    judgement = judge(answers, SPECIES, RuleVersions(FIRST, ((_key(10), lighter),)))
    only_later = judge(answers, SPECIES, lighter.rule)

    assert (judgement.state, judgement.history.final_since) == (FieldState.FINAL, _key(10))
    assert only_later.history.final_since == answers[1].arrival


def test_a_version_that_arrived_before_the_answers_weighs_each_of_them() -> None:
    answers = [vote(DEER, minute=minute) for minute in (1, 2)]
    lighter = _version(
        dataclasses.replace(
            DEFAULT_RULE, annotator_starting_reliability=0.9, minimum_agreeing_people=2
        )
    )

    judgement = judge(answers, SPECIES, RuleVersions(FIRST, ((_key(0), lighter),)))

    assert (judgement.state, judgement.history.final_since) == (
        FieldState.FINAL,
        answers[1].arrival,
    )


def test_a_version_that_stops_marking_a_species_makes_its_answers_final_at_its_arrival() -> None:
    # Version 1 marks the tapir sensitive, so three annotators wait for the experts; version 2
    # marks no species, and their 4.158883 points meet the ordinary target.
    answers = [vote(TAPIR, minute=minute) for minute in (1, 2, 3)]
    unmarked = RuleVersion(FIRST.rule)

    judgement = judge(answers, UNMARKED, RuleVersions(FIRST, ((_key(10), unmarked),)))

    assert (judgement.state, judgement.names_sensitive_species) == (FieldState.FINAL, False)
    assert judgement.history.final_since == _key(10)


def test_a_version_that_marks_a_species_sensitive_reopens_its_final_field() -> None:
    answers = [vote(TAPIR, minute=minute) for minute in (1, 2, 3)]
    unmarked = RuleVersion(FIRST.rule)

    judgement = judge(answers, UNMARKED, RuleVersions(unmarked, ((_key(10), FIRST),)))

    assert (judgement.state, judgement.names_sensitive_species) == (FieldState.OPEN, True)


def test_the_newest_version_is_the_one_that_arrived_last_whatever_the_order_given() -> None:
    second = _version(dataclasses.replace(DEFAULT_RULE, minimum_agreeing_people=4))
    third = _version(dataclasses.replace(DEFAULT_RULE, minimum_agreeing_people=5))

    versions = RuleVersions(FIRST, ((_key(20), third), (_key(10), second)))

    assert (versions.newest(), RuleVersions(FIRST).newest()) == (third, FIRST)
