"""The rule that selects the answers of a dataset version by their evidence level (D-529, D-530).

The port ``DatasetSources`` gives the facts of each answer that a person gave in the scope, and
the rule reads only those facts. A property-based test checks it over generated facts (D-1047), and
the adapter only reads the views of the other modules (ports and adapters, D-1050).
"""

from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Final

from pacha.shared_kernel.enumerations import EvidenceLevel, FieldState
from pacha.shared_kernel.identifiers import (
    DeploymentId,
    FieldValueId,
    ObservationFieldId,
    ObservationId,
    SequenceId,
    TrackId,
)


@dataclass(frozen=True, slots=True)
# pylint: disable-next=too-many-instance-attributes  # One field for each fact that a rule reads.
class AnswerFact:
    """What the rule needs to know about one answer that a person gave.

    Attributes:
        answer: The answer.
        sequence: The sequence that the answer is about.
        field: The observation field that the answer is about.
        state: The state of that field in that sequence, which the consensus rule decides.
        by_expert: Whether an expert gave the answer (the second evidence level, D-530).
        leads: Whether the answer carries the value that the consensus rule puts ahead in the
            field of the sequence. No answer leads in a tie, so the field stays out (D-530).
        depends_on_species: Whether the field depends on the species (D-510).
        value: The value of a list field that the answer carries, or None for a field that takes
            none, such as a count. The preview counts a category from it (UC-08 main.2).
        track: The track that the answer is about, or None for an answer about the sequence.
        deployment: The deployment that the answer's sequence belongs to.
        frames: The frames of the answer's track at the organisation's settings; each frame of a
            photo is the photo itself.
        night_frames: How many of those frames were taken at night.
        frames_without_hour: How many of those frames carry no recoverable hour, which the share
            of the night leaves out (UC-08 main.2).
    """

    answer: ObservationId
    sequence: SequenceId
    field: ObservationFieldId
    state: FieldState
    by_expert: bool
    leads: bool
    depends_on_species: bool
    value: FieldValueId | None = None
    track: TrackId | None = None
    deployment: DeploymentId | None = None
    frames: int = 0
    night_frames: int = 0
    frames_without_hour: int = 0


_FieldOfSequence = Sequence[AnswerFact]
"""The answers that one sequence holds for one field."""


def _final(answers: _FieldOfSequence) -> bool:
    """Tell whether the consensus rule made the field Final in the sequence."""
    return any(fact.state is FieldState.FINAL for fact in answers)


def _final_or_expert(answers: _FieldOfSequence) -> bool:
    """Tell whether the field is Final or an expert answered it (D-530)."""
    return _final(answers) or any(fact.by_expert for fact in answers)


def _any_human(_answers: _FieldOfSequence) -> bool:
    """Accept every field that a person answered (D-530)."""
    return True


def _never(_answers: _FieldOfSequence) -> bool:
    """Accept no field: a dataset trains only on people's answers, never on a model's (I-60)."""
    return False


_MEETS: Final[Mapping[EvidenceLevel, Callable[[_FieldOfSequence], bool]]] = {
    EvidenceLevel.FINAL_FIELDS: _final,
    EvidenceLevel.FINAL_FIELDS_AND_EXPERT_ANSWERS: _final_or_expert,
    EvidenceLevel.EVERY_HUMAN_ANSWER: _any_human,
    EvidenceLevel.MODELS_ONLY: _never,
}
"""The test of each evidence level: a new level adds a function and one line (C13 of D-1066)."""


def select_answers(
    facts: Iterable[AnswerFact], level: EvidenceLevel, species: ObservationFieldId
) -> frozenset[ObservationId]:
    """Select the answers that enter a dataset version at an evidence level.

    Each field enters on its own, sequence by sequence: a field enters where it meets the level
    and has an answer that the consensus rule puts ahead. At the first level, the field must be
    Final. At the second, it must be Final or an expert must have answered it. At the third, any
    field that a person answered enters. A field that depends on the species enters in a sequence
    only when the species enters in that sequence too (D-529, D-530).

    Example: at the first level, a count that is Final in a sequence whose species is Open stays
    out, and the same count enters at the third level when the species has a leading answer.

    Args:
        facts: The facts of every answer of a person in the scope.
        level: The evidence level that the request names.
        species: The observation field of the species.

    Returns:
        The answers that enter: for each field that enters, the answers that lead.
    """
    fields: dict[tuple[SequenceId, ObservationFieldId], list[AnswerFact]] = {}
    for fact in facts:
        fields.setdefault((fact.sequence, fact.field), []).append(fact)
    meets = _MEETS[level]
    entering = {
        key: answers
        for key, answers in fields.items()
        if any(fact.leads for fact in answers) and meets(answers)
    }
    with_species = {sequence for sequence, field in entering if field == species}
    return frozenset(
        fact.answer
        for (sequence, _), answers in entering.items()
        if sequence in with_species or not any(fact.depends_on_species for fact in answers)
        for fact in answers
        if fact.leads
    )
