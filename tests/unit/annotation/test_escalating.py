"""Unit tests of the rules behind the escalation and correction screens (UC-18 E1, UC-19 E4)."""

import pytest

from pacha.annotation.escalating import (
    HoldingEnd,
    SequenceEvidence,
    answer_place,
    holding_lost_reason,
    reaches,
)
from pacha.annotation.guide import GUIDE, guide_parts
from pacha.shared_kernel.enumerations import (
    AnswerPlace,
    AssignmentState,
    EvidenceLevel,
    GuidePartName,
    HoldingLostReason,
)


@pytest.mark.parametrize(
    ("waiting", "needs_another", "place"),
    [
        (True, False, AnswerPlace.REVIEW_BATCH),
        (True, True, AnswerPlace.REVIEW_BATCH),
        (False, True, AnswerPlace.ANOTHER_EXPERT_OR_SPECIALIST),
        (False, False, AnswerPlace.ANNOTATE_SEQUENCE),
    ],
)
def test_a_waiting_field_belongs_in_a_review_batch_before_any_other_place(
    *, waiting: bool, needs_another: bool, place: AnswerPlace
) -> None:
    assert answer_place(waiting=waiting, needs_another_expert=needs_another) is place


def _end(
    assignment: AssignmentState | None = AssignmentState.BEING_WORKED,
    *,
    batch_cancelled: bool = False,
    field_final: bool = False,
    escalated_by_her: bool = False,
) -> HoldingEnd:
    return HoldingEnd(
        assignment=assignment,
        batch_cancelled=batch_cancelled,
        field_final=field_final,
        escalated_by_her=escalated_by_her,
    )


@pytest.mark.parametrize(
    ("end", "reason"),
    [
        (_end(AssignmentState.REASSIGNED), HoldingLostReason.REPLACED),
        (_end(AssignmentState.CANCELLED), HoldingLostReason.ASSIGNMENT_CANCELLED),
        (_end(batch_cancelled=True), HoldingLostReason.BATCH_CANCELLED),
        (_end(AssignmentState.HANDED_BACK), HoldingLostReason.HANDED_BACK),
        (_end(field_final=True), HoldingLostReason.FIELD_BECAME_FINAL),
        (_end(escalated_by_her=True), HoldingLostReason.ESCALATED_FROM_ANOTHER_COMPUTER),
        (_end(), HoldingLostReason.DOUBT_DISCARDED),
        (_end(None), HoldingLostReason.DOUBT_DISCARDED),
    ],
)
def test_each_end_of_a_hold_gives_its_reason(end: HoldingEnd, reason: HoldingLostReason) -> None:
    assert holding_lost_reason(end) is reason


def test_the_assignment_that_ended_decides_before_the_state_of_the_field() -> None:
    end = _end(
        AssignmentState.REASSIGNED, batch_cancelled=False, field_final=True, escalated_by_her=True
    )

    assert holding_lost_reason(end) is HoldingLostReason.REPLACED


def test_a_final_field_decides_before_an_escalation_that_she_issued() -> None:
    end = _end(field_final=True, escalated_by_her=True)

    assert holding_lost_reason(end) is HoldingLostReason.FIELD_BECAME_FINAL


def test_a_cancelled_batch_decides_before_a_cancelled_assignment() -> None:
    end = _end(AssignmentState.CANCELLED, batch_cancelled=True)

    assert holding_lost_reason(end) is HoldingLostReason.BATCH_CANCELLED


@pytest.mark.parametrize(
    ("evidence", "reached"),
    [
        (
            SequenceEvidence(
                has_final_field=False, has_expert_answer=False, has_human_answer=False
            ),
            (),
        ),
        (
            SequenceEvidence(has_final_field=False, has_expert_answer=False, has_human_answer=True),
            (EvidenceLevel.EVERY_HUMAN_ANSWER,),
        ),
        (
            SequenceEvidence(has_final_field=False, has_expert_answer=True, has_human_answer=True),
            (EvidenceLevel.FINAL_FIELDS_AND_EXPERT_ANSWERS, EvidenceLevel.EVERY_HUMAN_ANSWER),
        ),
        (
            SequenceEvidence(has_final_field=True, has_expert_answer=False, has_human_answer=False),
            (
                EvidenceLevel.FINAL_FIELDS,
                EvidenceLevel.FINAL_FIELDS_AND_EXPERT_ANSWERS,
                EvidenceLevel.EVERY_HUMAN_ANSWER,
            ),
        ),
    ],
)
def test_each_level_takes_the_sequences_of_the_level_above_it(
    evidence: SequenceEvidence, reached: tuple[EvidenceLevel, ...]
) -> None:
    taken = tuple(level for level in EvidenceLevel if reaches(level, evidence))

    assert taken == reached


def test_the_level_of_models_alone_takes_no_sequence_of_annotation() -> None:
    everything = SequenceEvidence(
        has_final_field=True, has_expert_answer=True, has_human_answer=True
    )

    assert not reaches(EvidenceLevel.MODELS_ONLY, everything)


def test_the_guide_has_the_five_parts_in_the_order_of_the_screen() -> None:
    assert [each.part for each in guide_parts(blind=False)] == list(GuidePartName)
    assert [each.part for each in GUIDE] == list(GuidePartName)


def test_a_blind_batch_hides_the_models_proposals_from_the_guide() -> None:
    parts = [each.part for each in guide_parts(blind=True)]

    assert GuidePartName.MODEL_PROPOSALS not in parts
    assert len(parts) == len(GuidePartName) - 1


def test_every_part_of_the_guide_has_a_line_and_a_key() -> None:
    assert all(each.line and each.key for each in GUIDE)
