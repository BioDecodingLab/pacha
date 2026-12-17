"""What each level of evidence lets a field give an observation (UC-11 main.1, main.2).

An export asks for one of four levels of evidence. Annotation keeps, beside each field of a
sequence, the values that the field took when it became Final and the values that its vote puts
ahead while it is not Final, so Publication counts no answer and the consensus rule exists once
(D-1046). This module only picks among those kept values:

- «Final fields» takes the Final fields alone. Its read needs no rule of this module.
- «Final fields and expert answers» takes the Final fields, and each other field that an expert or
  a specialist answered, which takes its values ahead (D-530).
- «every human answer» takes the Final fields, and each other field that a person answered, which
  takes its values ahead (D-530).
- «models only» takes the labels that accepted models give in their automated categories alone,
  and only at or above the category's threshold. The labels of any other category count only once
  a person checks them (D-316, D-839, D-842). A sequence that no label classifies goes out as
  unclassified (UC-11 main.1).

A field with no value ahead stays out of the second and third levels. That covers a tie, and also
a field whose lead is «not visible» or «unknown», since Annotation keeps no value for that lead.

The rules take frozen facts and open no file, so a property test can generate them (D-1047). The
reads that make the facts live in ``pacha.publication.sources``.
"""

import datetime as dt
from collections import defaultdict
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from types import MappingProxyType
from typing import Final

from pacha.publication.rows import (
    FieldFacts,
    FieldValues,
    ObservationType,
    ValueFacts,
)
from pacha.shared_kernel.enumerations import ClassificationMethod, EvidenceLevel, FinalKind
from pacha.shared_kernel.identifiers import (
    FieldValueId,
    ModelId,
    ObservationFieldId,
    ObservationId,
    SequenceId,
    TrackId,
)

type AutomatedCategories = Mapping[ModelId, Mapping[FieldValueId, float]]
"""The categories that each accepted model labels by itself, each with its threshold.

The acceptance fixes a species model's threshold (D-837), and the expert sets a detector's
(D-965). A label counts only when its proposal's probability is at or above the threshold.
"""

NO_AUTOMATION: Final[AutomatedCategories] = MappingProxyType({})
"""The categories of no model, which the level «models only» reads as nothing to take."""


@dataclass(frozen=True, slots=True)
class Outcome:
    """What a field came to: how it answered and with which values.

    Attributes:
        kind: Whether the field gave its values, a number, or an answer without value: not
            visible or unknown.
        number: The number that a number field gave, or None.
        values: The values that a list field gave, in no fixed order.
    """

    kind: FinalKind
    number: float | None
    values: tuple[ValueFacts, ...]


@dataclass(frozen=True, slots=True)
class FieldReading:
    """What Annotation kept on one field of a sequence, as the levels of people's answers read it.

    Attributes:
        sequence: The sequence that the field belongs to.
        track: The track that the field belongs to, or None for a field of the whole sequence.
        field: The field's facts.
        final: What the field took when it became Final, or None while it is not Final.
        ahead: What the vote puts ahead while the field is not Final, or None when it puts no
            value or number ahead.
        answered: Whether a person gave the field an answer that counts and stands. The detector's
            vote on a blank is no answer.
        expert_answered: Whether an expert or a specialist gave such an answer, and no doubt flags
            it.

    Raises:
        ValueError: When the field is Final and has a value ahead, which Annotation never keeps
            (D-530), or when an expert answered a field that nobody answered.
    """

    sequence: SequenceId
    track: TrackId | None
    field: FieldFacts
    final: Outcome | None
    ahead: Outcome | None
    answered: bool
    expert_answered: bool

    def __post_init__(self) -> None:
        """Refuse facts that Annotation's file never holds."""
        if self.final is not None and self.ahead is not None:
            message = "A field that is Final has no value ahead"
            raise ValueError(message)
        if self.expert_answered and not self.answered:
            message = "A field that an expert answered is a field that somebody answered"
            raise ValueError(message)


def _expert_answered(reading: FieldReading) -> bool:
    return reading.expert_answered


def _answered(reading: FieldReading) -> bool:
    return reading.answered


_TAKES_AHEAD: Final[Mapping[EvidenceLevel, Callable[[FieldReading], bool]]] = {
    EvidenceLevel.FINAL_FIELDS_AND_EXPERT_ANSWERS: _expert_answered,
    EvidenceLevel.EVERY_HUMAN_ANSWER: _answered,
}
"""What takes values ahead at each level: a new level adds a function and a line (C13 of D-1066)."""


def people_fields(level: EvidenceLevel, readings: Iterable[FieldReading]) -> list[FieldValues]:
    """Pick what each field gives at a level of evidence that counts people's answers.

    A Final field gives the values that it took, at every level. A field that is not Final gives
    the values that its vote puts ahead when the level accepts its answers, and nothing when a tie
    or a lead without value leaves it with none (D-530).

    Example: a species field that only an annotator answered, with «deer» ahead, gives «deer» at
    «every human answer» and nothing at «Final fields and expert answers».

    Args:
        level: «Final fields and expert answers» or «every human answer».
        readings: What Annotation kept on each field of the sequences.

    Returns:
        The fields that give values, in the order of the readings.

    Raises:
        ValueError: When the level is «Final fields», which needs no pick, or «models only», which
            reads proposals (``model_labels``).
    """
    if level not in _TAKES_AHEAD:
        message = f"The level «{level.value}» does not pick among people's answers"
        raise ValueError(message)
    takes_ahead = _TAKES_AHEAD[level]
    given: list[FieldValues] = []
    for reading in readings:
        taken = reading.final
        if taken is None and takes_ahead(reading):
            taken = reading.ahead
        if taken is not None:
            given.append(
                FieldValues(
                    sequence=reading.sequence,
                    track=reading.track,
                    field=reading.field,
                    kind=taken.kind,
                    number=taken.number,
                    values=taken.values,
                )
            )
    return given


@dataclass(frozen=True, slots=True)
class ProposedLabel:  # pylint: disable=too-many-instance-attributes  # One proposal's facts, which the rule reads whole.
    """The values that one model proposed on one field of a sequence.

    Attributes:
        proposal: The proposal, which orders two proposals of the same moment.
        sequence: The sequence that the proposal is about.
        track: The track that it is about, or None for a field of the whole sequence.
        field: The field's facts.
        model: The model that made it.
        made_at: When the model made it.
        values: The values that the model proposed, which are its categories.
        probability: How sure the model was, from 0 to 1, or None when the proposal records none.
            A proposal with no probability reaches no threshold.
    """

    proposal: ObservationId
    sequence: SequenceId
    track: TrackId | None
    field: FieldFacts
    model: ModelId
    made_at: dt.datetime
    values: tuple[ValueFacts, ...]
    probability: float | None


@dataclass(frozen=True, slots=True)
class ModelLabels:
    """What the level «models only» takes from the proposals.

    Attributes:
        fields: The fields that give labels, in the order of their sequence, track and field.
        unclassified: The sequences that a proposal covers and that no label classifies. Each goes
            out as one observation of type «unclassified» (UC-11 main.1).
    """

    fields: tuple[FieldValues, ...]
    unclassified: frozenset[SequenceId]


type _FieldKey = tuple[SequenceId, TrackId | None, ObservationFieldId]


def model_labels(proposals: Iterable[ProposedLabel], automated: AutomatedCategories) -> ModelLabels:
    """Pick the labels that accepted models give in their automated categories alone.

    The rules follow, each for one field of one sequence:

    1. Each model counts by its latest proposal, so a later run replaces the model's earlier one.
    2. A proposal labels the values in categories that its model automated, and only when its
       probability is at or above the category's threshold. A value that says the sequence is
       blank never labels, since automatic blanks wait for PACHA to measure the detector's misses
       (D-939). The label of any other category counts only once a person checks it (D-316,
       D-837, D-839).
    3. The models agree, as UC-21 V12 asks of the models that cover a category. A model covers a
       value when it automated that value. The field counts only when every model that covers a
       labelled value labels exactly the labelled values. A model that covers one but proposes
       another value, or stays below its threshold, therefore leaves the field to a person, and
       a model that covers none takes no part.

    Every label comes out classified by a machine (D-204). A sequence that a proposal covers and
    that no label classifies comes out as unclassified (UC-11 main.1), in any of the following
    cases:

    - The proposed category is not automated.
    - The proposal's model is not in the mapping (D-851).
    - The detector found the sequence blank.
    - A probability falls under its category's threshold.
    - The models that cover a category disagree.
    - The proposal holds no value.

    Args:
        proposals: The proposals of the runs that an export may read.
        automated: The categories that each accepted model automated, each with its threshold. A
            model that is not in the mapping automates nothing, as a model that is untested
            (D-851).

    Returns:
        The fields that give labels, and the sequences that go out as unclassified.
    """
    latest: dict[tuple[_FieldKey, ModelId], ProposedLabel] = {}
    for item in sorted(proposals, key=lambda found: (found.made_at, str(found.proposal))):
        latest[(_key(item), item.model)] = item
    on_field: dict[_FieldKey, list[ProposedLabel]] = defaultdict(list)
    for (key, _), item in latest.items():
        on_field[key].append(item)
    labels = [
        label
        for key, items in sorted(on_field.items(), key=lambda found: _order(found[0]))
        if (label := _agreed(items, automated)) is not None
    ]
    classified = {label.sequence for label in labels}
    return ModelLabels(
        fields=tuple(labels),
        unclassified=frozenset(item.sequence for item in latest.values()) - classified,
    )


def _agreed(items: Sequence[ProposedLabel], automated: AutomatedCategories) -> FieldValues | None:
    """Give the label of one field when the models that cover its values agree, or None.

    The items are the latest proposals of the models that proposed on the field.
    """
    thresholds = {item.model: automated.get(item.model, {}) for item in items}
    labelled = [(item, _labelled(item, thresholds[item.model])) for item in items]
    named = {value.id for _, values in labelled for value in values}
    for item, values in labelled:
        # A model that automated a labelled value must label exactly the labelled values: if it
        # proposed another value or stayed under its threshold, UC-21 V12 lists the field apart.
        covers_one = bool(thresholds[item.model].keys() & named)
        if covers_one and {value.id for value in values} != named:
            return None
    return next((_label(item, values) for item, values in labelled if values), None)


def _key(item: ProposedLabel) -> _FieldKey:
    return (item.sequence, item.track, item.field.id)


def _order(key: _FieldKey) -> tuple[str, str, str]:
    """Order the fields by sequence, then by track with the whole sequence first, then by field."""
    sequence, track, field = key
    return (str(sequence), "" if track is None else str(track), str(field))


def _labelled(
    item: ProposedLabel, thresholds: Mapping[FieldValueId, float]
) -> tuple[ValueFacts, ...]:
    """Give the values of a proposal that count by themselves.

    A value counts in a category that the model automated, when the proposal's probability is at or
    above the category's threshold, and never as a blank.
    """
    probability = item.probability
    if probability is None:
        return ()
    return tuple(
        value
        for value in item.values
        if value.id in thresholds
        and probability >= thresholds[value.id]
        and value.term != ObservationType.BLANK.value
    )


def _label(item: ProposedLabel, values: tuple[ValueFacts, ...]) -> FieldValues:
    return FieldValues(
        sequence=item.sequence,
        track=item.track,
        field=item.field,
        kind=FinalKind.VALUE,
        number=None,
        values=values,
        method=ClassificationMethod.MACHINE,
    )


def level_name(level: EvidenceLevel) -> str:
    """Give the name that a package writes for a level of evidence.

    Every level goes by its own value, except the models' level, which a package labels
    «model-only» wherever it names it (D-204, D-316).

    Args:
        level: The level of the export.

    Returns:
        The level's name in the package.
    """
    return "model-only" if level is EvidenceLevel.MODELS_ONLY else level.value
