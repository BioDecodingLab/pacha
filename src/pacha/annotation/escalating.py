"""The rules behind the screens of an escalation and of a correction, which read no file.

An expert who doubts a field hands it to another expert or to a specialist (UC-19), and an expert
who disagrees with a Final field answers it again (UC-18). The screens ask where an answer
belongs, why a person lost a field and how the fields of a sequence reach an evidence level. The
service reads the rows and passes them in, so each rule is a plain function that a test calls
with plain values (C9 of D-1066).
"""

import datetime as dt
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass

from pacha.shared_kernel.enumerations import (
    AnswerPlace,
    AssignmentState,
    EvidenceLevel,
    HoldingLostReason,
    Role,
)
from pacha.shared_kernel.identifiers import (
    FieldOfASequenceId,
    FieldValueId,
    InferenceRunId,
    ModelId,
    ObservationId,
    SequenceId,
)
from pacha.shared_kernel.model_results import AutomatedCategories, agreed_labels

EXPERT_ROLES: frozenset[Role] = frozenset({Role.EXPERT, Role.SPECIALIST})
"""The roles that may take an escalated field (UC-19 E1)."""


def answer_place(*, waiting: bool, needs_another_expert: bool) -> AnswerPlace:
    """Say where an expert's answer on a field that is not Final belongs.

    A field that waits in the review queue belongs in a review batch. A field that no other
    active expert can answer belongs with another expert or a specialist, until one exists.
    Every other field belongs in Annotate sequence (UC-18 E1.1; D-343, D-941).

    Args:
        waiting: Whether a queue entry of the field waits.
        needs_another_expert: Whether the rule asks for an expert who has not answered yet.

    Returns:
        The place.
    """
    if waiting:
        return AnswerPlace.REVIEW_BATCH
    if needs_another_expert:
        return AnswerPlace.ANOTHER_EXPERT_OR_SPECIALIST
    return AnswerPlace.ANNOTATE_SEQUENCE


@dataclass(frozen=True, slots=True)
class HoldingEnd:
    """What the file keeps of the end of a person's hold on a field.

    Attributes:
        assignment: The state of her latest assignment that held the field, a review batch's or an
            escalation's; None when no assignment of hers ever held it.
        batch_cancelled: Whether the review batch of that assignment was cancelled.
        field_final: Whether the field is Final now.
        escalated_by_her: Whether an escalation that she issued names the field.
    """

    assignment: AssignmentState | None
    batch_cancelled: bool
    field_final: bool
    escalated_by_her: bool


def holding_lost_reason(end: HoldingEnd) -> HoldingLostReason:
    """Say why a person no longer holds a field (UC-19 E4.1).

    The assignment that held the field decides first, since a cancelled or replaced assignment
    ends the hold whatever happens to the field. A Final field then explains an assignment that
    stayed open. An escalation that she issued explains the rest, as the one she raised on another
    computer. The last reason is a doubt that a coordinator discarded, which leaves the field with
    no reason to wait (UC-36 V12, D-521).

    Args:
        end: What the file keeps of the end of her hold.

    Returns:
        The reason.
    """
    if end.batch_cancelled:
        return HoldingLostReason.BATCH_CANCELLED
    by_assignment = {
        AssignmentState.CANCELLED: HoldingLostReason.ASSIGNMENT_CANCELLED,
        AssignmentState.REASSIGNED: HoldingLostReason.REPLACED,
        AssignmentState.HANDED_BACK: HoldingLostReason.HANDED_BACK,
    }
    if end.assignment in by_assignment:
        return by_assignment[end.assignment]
    if end.field_final:
        return HoldingLostReason.FIELD_BECAME_FINAL
    if end.escalated_by_her:
        return HoldingLostReason.ESCALATED_FROM_ANOTHER_COMPUTER
    return HoldingLostReason.DOUBT_DISCARDED


@dataclass(frozen=True, slots=True)
class SequenceEvidence:
    """What a sequence holds that an evidence level reads.

    Attributes:
        has_final_field: Whether one of its fields is Final.
        has_expert_answer: Whether an expert or a specialist gave a counted answer on it.
        has_human_answer: Whether anybody gave an answer on it that no coordinator discarded.
    """

    has_final_field: bool
    has_expert_answer: bool
    has_human_answer: bool


@dataclass(frozen=True, slots=True)
class ArrivedProposal:  # pylint: disable=too-many-instance-attributes  # One proposal's facts, which the rule reads whole.
    """A proposal that arrived, as the level of models alone reads it (UC-21 V12).

    Attributes:
        sequence: The sequence that it is about.
        field_of_a_sequence: The row of the field, which keeps each animal's proposals apart.
        proposal: The proposal.
        model: The model that made it.
        run: The inference run that made it.
        made_at: When the model made it.
        probability: How sure the model was, or None when the proposal records nothing.
        named_values: The proposed values without a blank, which never labels (D-939).
    """

    sequence: SequenceId
    field_of_a_sequence: FieldOfASequenceId
    proposal: ObservationId
    model: ModelId
    run: InferenceRunId
    made_at: dt.datetime
    probability: float | None
    named_values: frozenset[FieldValueId]


def automatically_labelled(
    proposals: Iterable[ArrivedProposal],
    current: AutomatedCategories,
    comparison: AutomatedCategories,
) -> frozenset[SequenceId]:
    """Pick the sequences that a current model labelled with no person checking (D-839).

    A comparison model covers the categories that it automated, so it can leave a field to a
    person, but its label alone counts for nothing (UC-21 E1.1, V12.1).

    Args:
        proposals: The proposals of the runs that count for everyone.
        current: The categories that each current model automated, each with its threshold.
        comparison: The categories that each comparison model automated.

    Returns:
        The sequences with a field where the models that cover its value agree, and a current
        model is among them.
    """
    on_field: dict[FieldOfASequenceId, list[ArrivedProposal]] = defaultdict(list)
    for proposal in proposals:
        on_field[proposal.field_of_a_sequence].append(proposal)
    covering = {**comparison, **current}
    return frozenset(
        label.sequence
        for on_one_field in on_field.values()
        for label, _ in agreed_labels(on_one_field, covering)
        if label.model in current
    )


def reaches(level: EvidenceLevel, evidence: SequenceEvidence) -> bool:
    """Tell whether an analysis at the level would take the sequence (UC-21 E1.1).

    Each level takes every sequence of the level above it and more: the first takes the Final
    fields, the second adds what an expert reviewed, the third every human answer. The level of
    models alone reads no human work: ``automatically_labelled`` decides which models' labels
    count at it, so no sequence reaches it here (D-917).

    Args:
        level: The evidence level.
        evidence: What the sequence holds.

    Returns:
        True when the level takes the sequence.
    """
    match level:
        case EvidenceLevel.FINAL_FIELDS:
            return evidence.has_final_field
        case EvidenceLevel.FINAL_FIELDS_AND_EXPERT_ANSWERS:
            return evidence.has_final_field or evidence.has_expert_answer
        case EvidenceLevel.EVERY_HUMAN_ANSWER:
            return evidence.has_human_answer or evidence.has_final_field
        case EvidenceLevel.MODELS_ONLY:
            return False
