"""The audit of the rule: two models check every Final field of one observation field (UC-47).

MACE and the hierarchical Dawid-Skene model each estimate the true value of every field from all
the votes on its observation field (pacha.annotation.consensus.audit_models). A Final field goes
to the experts when either model is surer of another value than the audit line, a parameter of
the consensus rule, 70% by default, from 51% to 99% (D-725, D-739). Example: the rule made a
species field Final as brocket deer, and MACE finds white-tailed deer 81% likely, above the line
of 70%, so the audit lists the field.

The audit counts only the answers that the vote counts: counted answers (CE-7), each author's
newest (D-241), and only those that vote, so a flagged answer and an annotator's unknown stay
out (D-292, D-249). It covers the fields that take one value of a list per answer, because a
disagreement names the value that its model prefers (A131).

The core writes no screen text (C1 of D-1063). Each listed field therefore carries its sentence
as a key with its parts: what the rule decided, the value each model finds more likely, and
which model found it (D-716). The window words the sentence in each person's language (D-775).
"""

from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from types import MappingProxyType
from typing import Final, Protocol

from pacha.annotation.consensus.audit_models import (
    Ballot,
    Estimate,
    Label,
    PeerGroup,
    Voter,
    hierarchical_dawid_skene,
    mace,
)
from pacha.annotation.consensus.judgement import FieldJudgement
from pacha.annotation.consensus.ranks import agrees_with
from pacha.annotation.consensus.rule import (
    EXPERT_ROLES,
    CountedAnswer,
    FieldShape,
    casts_vote,
    current,
)
from pacha.shared_kernel.enumerations import (
    AnswerKind,
    AuditModel,
    FieldKind,
    FieldState,
    FinalKind,
)
from pacha.shared_kernel.identifiers import FieldOfASequenceId, FieldValueId

AUDITED_KINDS: Final = frozenset({FieldKind.LIST_OF_VALUES, FieldKind.SPECIES})
"""The kinds of field that the audit checks when each answer takes one value of the list."""


class ModelFit(Protocol):
    """What a model of the audit learned: the most likely label of each field it read."""

    @property
    def estimates(self) -> Mapping[FieldOfASequenceId, Estimate]:
        """Give the most likely label of each field that received a vote."""


type AuditMethod = Callable[[Sequence[Ballot]], ModelFit]
"""A model of the audit: it learns from every vote of one observation field."""

AUDIT_MODELS: Final[Mapping[AuditModel, AuditMethod]] = MappingProxyType(
    {
        AuditModel.MACE: mace,
        AuditModel.HIERARCHICAL_DAWID_SKENE: hierarchical_dawid_skene,
    }
)
"""The models of the audit, in the order in which a sentence names them (D-739).

MACE replaced the one-coin Dawid-Skene model, and a further model is one more line here.
"""


class AuditSentence(StrEnum):
    """The sentence of a listed field, as a key that the window words in each language.

    Each sentence says what the rule decided, what the models find more likely and which model
    found it (D-716, D-739); the window fills it with the parts of its disagreement.
    """

    ONE_MODEL = "OneModelFindsAnotherValue"
    MODELS_FIND_ONE_VALUE = "ModelsFindOneOtherValue"
    MODELS_FIND_SEVERAL_VALUES = "ModelsFindSeveralOtherValues"


@dataclass(frozen=True)
class AuditedField:
    """One field of a sequence that the audit reads, with what the rule made of it.

    Attributes:
        field_of_a_sequence: The field.
        answers: Its counted answers; an answer that does not count never enters (CE-7).
        judgement: The state that the rule in force derives for the field.
    """

    field_of_a_sequence: FieldOfASequenceId
    answers: tuple[CountedAnswer, ...]
    judgement: FieldJudgement


@dataclass(frozen=True)
class ModelFinding:
    """One model's finding on a Final field: another value, surer than the audit line.

    The names follow the saved AuditDisagreement, which records one finding (C64, A131).

    Attributes:
        found_by: The model that found it.
        preferred_value: The value that the model finds more likely than the rule's.
        confidence: How sure the model is of that value, above the line.
    """

    found_by: AuditModel
    preferred_value: FieldValueId
    confidence: float


@dataclass(frozen=True)
class Disagreement:
    """A Final field that the audit sends to the experts, with the parts of its sentence.

    A disagreement holds at least one finding, since a field goes to the experts only when a
    model finds another value (D-725).

    Attributes:
        field_of_a_sequence: The field.
        decided: What the rule decided: a value, not visible, or unknown.
        findings: Each model's finding, in the order of AUDIT_MODELS.
    """

    field_of_a_sequence: FieldOfASequenceId
    decided: Label
    findings: tuple[ModelFinding, ...]

    def __post_init__(self) -> None:
        """Refuse a disagreement that no model found.

        Raises:
            ValueError: When the disagreement holds no finding.
        """
        if not self.findings:
            message = f"the audit found no other value on {self.field_of_a_sequence}"
            raise ValueError(message)

    @property
    def surest(self) -> ModelFinding:
        """Give the finding of the surer model, the first one when both are equally sure.

        The saved disagreement names this model, its value and its confidence (C64, A131).
        """
        return max(self.findings, key=lambda finding: finding.confidence)

    @property
    def sentence(self) -> AuditSentence:
        """Give the key of the sentence that the window words for the field."""
        if len(self.findings) == 1:
            return AuditSentence.ONE_MODEL
        if len({finding.preferred_value for finding in self.findings}) == 1:
            return AuditSentence.MODELS_FIND_ONE_VALUE
        return AuditSentence.MODELS_FIND_SEVERAL_VALUES


def audit(
    shape: FieldShape,
    fields: Iterable[AuditedField],
    line: float,
    models: Mapping[AuditModel, AuditMethod] = AUDIT_MODELS,
) -> tuple[Disagreement, ...]:
    """Check every Final field of one observation field with the audit's models.

    Each model learns from the votes on every given field, Final or not, so a field that is
    still open teaches the models about its people too.

    Args:
        shape: The observation field behind the fields.
        fields: The fields of one observation field of one organisation.
        line: The audit line of the rule in force: how sure a model must be of another value.
        models: The models of the audit; a test may give others.

    Returns:
        One disagreement for each Final field where a model is surer of another value than
        the line, in the order of the fields' identifiers. A field of a number, or of several
        values per answer, gives none. Nor does a species field Final at a genus or a higher
        taxon that the list holds no value of, since a disagreement names the value decided.
    """
    if shape.kind not in AUDITED_KINDS or shape.several_values:
        return ()
    audited = list(fields)
    ballots = [ballot for field in audited for ballot in _ballots(field)]
    fits = {model: method(ballots) for model, method in models.items()}
    disagreements: list[Disagreement] = []
    for field in audited:
        if field.judgement.state is not FieldState.FINAL:
            continue
        decided = _decided(field.judgement)
        if decided is None:
            continue
        findings = tuple(
            ModelFinding(model, estimate.label, estimate.probability)
            for model, fit in fits.items()
            if (estimate := fit.estimates.get(field.field_of_a_sequence)) is not None
            and not isinstance(estimate.label, AnswerKind)
            and not _says(shape, estimate.label, decided, field.judgement)
            and estimate.probability > line
        )
        if findings:
            disagreements.append(Disagreement(field.field_of_a_sequence, decided, findings))
    return tuple(sorted(disagreements, key=lambda found: str(found.field_of_a_sequence)))


def _ballots(field: AuditedField) -> list[Ballot]:
    # The vote's own reading of the answers decides which ones count, so the audit and the rule
    # never read a field differently.
    kept, _ = current(field.answers)
    return [
        Ballot(field.field_of_a_sequence, _voter(given), _label(given))
        for given in kept
        if casts_vote(given)
    ]


def _voter(given: CountedAnswer) -> Voter:
    peers = PeerGroup.EXPERTS if given.role in EXPERT_ROLES else PeerGroup.ANNOTATORS
    return Voter(given.author, peers)


def _label(given: CountedAnswer) -> Label:
    if given.kind is AnswerKind.VALUE:
        # A field of one value per answer gives each answer exactly one value.
        (value,) = given.values
        return value
    return given.kind


def _decided(judgement: FieldJudgement) -> Label | None:
    if judgement.final_kind is FinalKind.VALUE:
        return next(iter(judgement.final_values), None)
    return AnswerKind(str(judgement.final_kind))


def _says(
    shape: FieldShape, found: FieldValueId, decided: Label, judgement: FieldJudgement
) -> bool:
    # A model that finds Leopardus tigrinus agrees with a field Final at the genus Leopardus, so
    # two species values are compared at the coarser of their ranks (D-293).
    if shape.species is None or not judgement.final_ranks:
        return found == decided
    return agrees_with(shape.species.lineage_of([found]), judgement.final_ranks)
