"""A merge is an arrival of the field, read among its answers (UC-49 V1.1, D-1015).

A merge sends every vote for the absorbed code to the code kept from its own arrival, and its
undoing sends them back from its own arrival. Each arrival that follows keeps the merges that
stand, and a merge's arrival is no expert's arrival, so it ends no ground of the waiver (D-947).
The figures are points of the vote: an annotator adds ln(0.80 / 0.20) = 1.386294, and the
ordinary target is ln(0.95 / 0.05) = 2.944439.
"""

import datetime as dt
import uuid
from dataclasses import replace
from typing import Final

from pacha.annotation.consensus.detector import Detector
from pacha.annotation.consensus.experts import ExpertsOnHand
from pacha.annotation.consensus.judgement import (
    RuleVersion,
    RuleVersions,
    judge,
)
from pacha.annotation.consensus.rule import CountedAnswer, FieldShape, Rule
from pacha.annotation.defaults import DEFAULT_RULE
from pacha.annotation.merges import OptionMove
from pacha.shared_kernel.enumerations import FieldKind, FieldState, Role
from pacha.shared_kernel.identifiers import FieldValueId, RecordId
from pacha.shared_kernel.values import ArrivalKey
from tests.support.votes import START, vote

BEAR_1: Final = FieldValueId(uuid.UUID(int=701))
BEAR_2: Final = FieldValueId(uuid.UUID(int=702))
INDIVIDUAL: Final = FieldShape(FieldKind.INDIVIDUAL, several_values=False)
# These tests follow the votes that a merge moves, so annotators alone may make the
# individual Final.
FIRST: Final = RuleVersion(
    Rule.of(replace(DEFAULT_RULE, individual_needs_expert=False)), frozenset()
)
NOBODY: Final = ExpertsOnHand(frozenset(), frozenset())
EXPERT: Final = 900


def _key(minute: int) -> ArrivalKey:
    """Give an arrival, minutes after the first answers' start."""
    return ArrivalKey(
        START + dt.timedelta(minutes=minute), RecordId(uuid.UUID(int=90_000 + minute))
    )


def _merge(minute: int, *, standing: bool = True) -> OptionMove:
    """Give the merge of Bear 2 into Bear 1, or its undoing, at the minute given."""
    return OptionMove(_key(minute), absorbed=BEAR_2, kept=BEAR_1, standing=standing)


def _two_for_bear_1_and_one_for_bear_2() -> list[CountedAnswer]:
    return [
        vote(BEAR_1, minute=1),
        vote(BEAR_1, minute=2),
        vote(BEAR_2, minute=3),
    ]


def test_three_annotators_who_name_two_codes_that_a_merge_joined_make_the_field_final() -> None:
    judged = judge(_two_for_bear_1_and_one_for_bear_2(), INDIVIDUAL, FIRST.rule, moves=[_merge(0)])

    assert (judged.state, judged.final_values) == (FieldState.FINAL, frozenset({BEAR_1}))


def test_a_box_after_a_merge_keeps_the_votes_that_the_merge_sent() -> None:
    box = _key(10)

    judged = judge(
        _two_for_bear_1_and_one_for_bear_2(),
        INDIVIDUAL,
        FIRST.rule,
        detector=Detector(boxes=frozenset({box})),
        moves=[_merge(0)],
    )

    assert (judged.state, judged.final_values) == (FieldState.FINAL, frozenset({BEAR_1}))


def test_a_version_of_the_rule_after_a_merge_keeps_the_votes_that_the_merge_sent() -> None:
    versions = RuleVersions(FIRST, ((_key(10), FIRST),))

    judged = judge(_two_for_bear_1_and_one_for_bear_2(), INDIVIDUAL, versions, moves=[_merge(0)])

    assert (judged.state, judged.final_values) == (FieldState.FINAL, frozenset({BEAR_1}))


def test_an_undoing_right_after_an_experts_answer_ends_no_ground_of_the_waiver() -> None:
    # Nobody is on hand when the expert's doubt arrives, so the waived flag leaves the field
    # Final on Bear 1 at 9.704058 points, the seven annotators that the merge joined. The
    # undoing that follows is no expert's answer. It gives Bear 2 its four annotators back and
    # a lead of 1.386294 over Bear 1, which is too little for Final, so the field stays Final
    # under the waiver until an expert answers (D-947).
    answers = [
        *(vote(BEAR_1, minute=minute, on_hand=NOBODY) for minute in (1, 2, 3)),
        *(vote(BEAR_2, minute=minute, on_hand=NOBODY) for minute in (4, 5, 6, 7)),
        vote(
            BEAR_1,
            role=Role.EXPERT,
            author=EXPERT,
            flagged=True,
            minute=8,
            on_hand=NOBODY,
        ),
    ]

    judged = judge(answers, INDIVIDUAL, FIRST.rule, moves=[_merge(0), _merge(9, standing=False)])

    assert (judged.state, judged.final_under_waiver) == (FieldState.FINAL, True)
