"""How the comparison of a job's models and the preview of a threshold are made (UC-26).

The comparison sets side by side the figures of each model's latest finished evaluation and the
minutes that this computer measured. A screen with a result must say how PACHA made it, so each
measure travels with the keys of its meaning and of its method. The core writes no screen text:
the window words each key in Spanish and in English (D-466, D-1063). The functions here are pure,
and ``comparison_reads`` reads the module's file for them.
"""

import datetime as dt
from collections.abc import Callable, Collection, Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Final, Protocol

from pacha.models.domain import BoxResult
from pacha.models.rules import default_detection_threshold
from pacha.models.store import ModelFacts
from pacha.models.timings import TIMING_SAMPLE_SIZE
from pacha.shared_kernel.dtos import (
    ErrorsPer1000,
    MeasureFigure,
    MeasureReading,
    ModelRow,
    TradeOff,
)
from pacha.shared_kernel.enumerations import ModelState, RecommendedVerdict, VerdictValue
from pacha.shared_kernel.identifiers import ModelId, ObservationFieldId, SequenceId
from pacha.shared_kernel.values import Estimate

# QA-3 asks PACHA to process at least 30,000 images a day on a CPU, so one image takes at most
# 2.88 seconds. Before a computer timed a model, that bound is the only figure that says how long
# the timing takes (UC-26 E4; D-1114, reopenable).
_SECONDS_PER_MEDIUM_AT_MOST: Final = 24 * 60 * 60 / 30_000
TIME_TO_TIME: Final = dt.timedelta(seconds=TIMING_SAMPLE_SIZE * _SECONDS_PER_MEDIUM_AT_MOST)

# The states in which a model may still do a job (UC-26 preconditions).
_IN_USE_OR_FIT: Final = frozenset({ModelState.CURRENT, ModelState.ACCEPTED, ModelState.SUPERSEDED})


@dataclass(frozen=True, slots=True)
# pylint: disable-next=too-many-instance-attributes  # One field for each measure (UC-24).
class EvaluationFigures:
    """What one finished evaluation of a model keeps for the comparison (UC-24).

    Attributes:
        unseen_accuracy: A species or field model's accuracy at the unseen stations.
        seen_accuracy: Its accuracy at the stations that it learned from.
        core_score: Its score on the test stations of the older version that it extends.
        ghost_rate: For a model of individuals, ghosts per 100 individuals.
        calibration_error: The expected calibration error.
        largest_f1_drop: The largest drop of a category's F1 against the model in use.
        animal_recall: A detector's share of animal sequences that it finds.
        verdict: The expert's verdict, or None before one.
        recommended: PACHA's recommended verdict, or None when it gave none.
    """

    unseen_accuracy: float | None = None
    seen_accuracy: float | None = None
    core_score: float | None = None
    ghost_rate: Estimate | None = None
    calibration_error: Estimate | None = None
    largest_f1_drop: Estimate | None = None
    animal_recall: Estimate | None = None
    verdict: VerdictValue | None = None
    recommended: RecommendedVerdict | None = None


class ShownMeasure(StrEnum):
    """A measure of an evaluation, as the key that names it on a screen (D-466, D-1063).

    The window words three keys for each measure: this one for its name, and this one followed by
    ``Meaning`` and by ``Method`` for what it measures and how PACHA makes it.
    """

    ANIMAL_SEQUENCES_FOUND = "AnimalSequencesFound"
    UNSEEN_STATION_ACCURACY = "UnseenStationAccuracy"
    SEEN_STATION_ACCURACY = "SeenStationAccuracy"
    CORE_SCORE = "CoreScore"
    LARGEST_F1_DROP = "LargestF1Drop"
    CALIBRATION_ERROR = "ExpectedCalibrationError"
    GHOSTS_PER_100 = "GhostsPer100Individuals"


# Each measure and the figure of an evaluation that it shows, in the order of UC-24.
_MEASURES: Final[
    tuple[tuple[ShownMeasure, Callable[[EvaluationFigures], float | Estimate | None]], ...]
] = (
    (ShownMeasure.ANIMAL_SEQUENCES_FOUND, lambda figures: figures.animal_recall),
    (ShownMeasure.UNSEEN_STATION_ACCURACY, lambda figures: figures.unseen_accuracy),
    (ShownMeasure.SEEN_STATION_ACCURACY, lambda figures: figures.seen_accuracy),
    (ShownMeasure.CORE_SCORE, lambda figures: figures.core_score),
    (ShownMeasure.LARGEST_F1_DROP, lambda figures: figures.largest_f1_drop),
    (ShownMeasure.CALIBRATION_ERROR, lambda figures: figures.calibration_error),
    (ShownMeasure.GHOSTS_PER_100, lambda figures: figures.ghost_rate),
)


def may_do_the_job(facts: ModelFacts, job: ObservationFieldId) -> bool:
    """Tell whether the comparison of a job lists a model (UC-26 main.2).

    A model trained here is listed once it was accepted. An imported public model is listed in any
    state, since an untested one may be used and a tested one shows its result (D-851).

    Args:
        facts: The model.
        job: The job.

    Returns:
        True when the model serves the job, keeps its weights and passes the rule above.
    """
    fit = facts.state in _IN_USE_OR_FIT or facts.imported_public
    return job in facts.jobs and not facts.weights_retired and fit


def may_be_compared(
    facts: ModelFacts, species: ObservationFieldId, current: ModelId | None
) -> bool:
    """Tell whether a model may serve as the comparison model (UC-26 V2, D-306).

    Only a species model serves the species job, so a detector never passes. A model that another
    job holds as current counts as Current, never as Accepted, although no acceptance was needed
    for an imported public one (D-851).

    Args:
        facts: The model.
        species: The species field.
        current: The species model in use, or None.

    Returns:
        True for an accepted model of the species job that keeps its weights and is not current.
    """
    return (
        facts.state is ModelState.ACCEPTED
        and not facts.weights_retired
        and facts.id != current
        and species in facts.jobs
    )


class ThresholdFacts(Protocol):
    """What the rule of a detector's threshold reads of a model.

    A run's facts and a listed summary both give it, so one function holds the rule of D-965.
    """

    @property
    def detector(self) -> bool:
        """Whether the model is a detector."""

    @property
    def detection_threshold(self) -> float | None:
        """The threshold that an expert set, if any."""

    @property
    def name(self) -> str:
        """The model's name."""

    @property
    def version(self) -> str:
        """The model's version."""

    @property
    def model_size(self) -> str:
        """The model's size."""


def threshold_in_force(facts: ThresholdFacts) -> float | None:
    """Give a detector's detection threshold: the one set, else its public default (D-965).

    A public detector without a default has none until an expert types one (UC-28 main.2).

    Args:
        facts: The model.

    Returns:
        The threshold; None for a classifier and for a detector that has neither.
    """
    if not facts.detector:
        return None
    if facts.detection_threshold is not None:
        return facts.detection_threshold
    return default_detection_threshold(facts.name, facts.version, facts.model_size)


def _per_1000(share: float) -> int:
    return round(share * 1000)


def errors_per_1000(figures: EvaluationFigures | None, *, detector: bool) -> ErrorsPer1000 | None:
    """Give the errors of a model's own job per 1,000 at the unseen stations (UC-26 main.2).

    A detector's errors are the animals it misses, and a species or field model's are the animals
    it names wrongly. No evaluation keeps a detector's false alarms yet, so that figure stays
    empty.

    Args:
        figures: The model's latest finished evaluation, or None.
        detector: Whether the model is a detector.

    Returns:
        The errors, or None when no figure gives them.
    """
    if figures is None:
        return None
    if detector:
        recall = figures.animal_recall
        if recall is None:
            return None
        return ErrorsPer1000(
            animals_missed=_per_1000(1 - recall.value),
            false_alarms=None,
            animals_named_wrongly=None,
        )
    if figures.unseen_accuracy is None:
        return None
    return ErrorsPer1000(
        animals_missed=None,
        false_alarms=None,
        animals_named_wrongly=_per_1000(1 - figures.unseen_accuracy),
    )


def _figure(value: float | Estimate) -> MeasureFigure:
    """Give a measure's figure, with its 95% range when the evaluation counted one (D-838)."""
    if isinstance(value, Estimate):
        return MeasureFigure(
            category=None, value=value.value, range_low=value.low, range_high=value.high
        )
    return MeasureFigure(category=None, value=value, range_low=None, range_high=None)


def measure_readings(figures: EvaluationFigures | None) -> tuple[MeasureReading, ...]:
    """Give each measure that the evaluation keeps, with the keys of its meaning and method.

    Args:
        figures: The model's latest finished evaluation, or None.

    Returns:
        The measures that have a figure, in the order of UC-24.
    """
    if figures is None:
        return ()
    return tuple(
        MeasureReading(
            measure=measure.value,
            figures=frozenset({_figure(value)}),
            what_it_measures=f"{measure.value}Meaning",
            how_to_read=f"{measure.value}Method",
        )
        for measure, figure_of in _MEASURES
        if (value := figure_of(figures)) is not None
    )


def result_beside_mark(
    figures: EvaluationFigures | None, *, imported_public: bool, accepted: bool
) -> str | None:
    """Give the result that a tested and unaccepted public model shows beside its mark (D-851).

    The result is a verdict's value, which the window words in each language (D-466).

    Args:
        figures: The model's latest finished evaluation, or None.
        imported_public: Whether the model was imported from a public source.
        accepted: Whether an expert accepted it.

    Returns:
        The value of the expert's verdict, else of the recommended one; None otherwise.
    """
    if figures is None or not imported_public or accepted:
        return None
    # VerdictValue and RecommendedVerdict spell their common values alike.
    verdict = (
        figures.recommended
        if figures.verdict is None
        else RecommendedVerdict(figures.verdict.value)
    )
    return None if verdict is None else verdict.value


def model_row(  # pylint: disable=too-many-arguments  # One per part of a row.
    facts: ModelFacts,
    figures: EvaluationFigures | None,
    *,
    current: ModelId | None,
    minutes: dt.timedelta | None,
    accepted: bool,
) -> ModelRow:
    """Make the row of one model in the comparison of a job (UC-26 main.2).

    Args:
        facts: The model.
        figures: Its latest finished evaluation, or None.
        current: The job's model in use, or None.
        minutes: The time this computer measured for 1,000 media, or None before a timing.
        accepted: Whether an expert accepted it.

    Returns:
        The row. A model that this computer has not timed says how long its timing takes.
    """
    return ModelRow(
        model=facts.id,
        model_size=facts.model_size,
        state=facts.state,
        is_current=facts.id == current,
        minutes_per1000_media=minutes,
        minutes_to_time=TIME_TO_TIME if minutes is None else dt.timedelta(),
        errors=errors_per_1000(figures, detector=facts.detector),
        evaluation_measures=measure_readings(figures),
        untested=facts.untested,
        test_result=result_beside_mark(
            figures, imported_public=facts.imported_public, accepted=accepted
        ),
        detection_threshold=threshold_in_force(facts),
    )


def _count(errors: ErrorsPer1000) -> int:
    """Add the errors of a job, of which only some fields are filled."""
    parts = (errors.animals_missed, errors.false_alarms, errors.animals_named_wrongly)
    return sum(part for part in parts if part is not None)


def suggested_trade_off(rows: Sequence[ModelRow], usable: Collection[ModelId]) -> TradeOff | None:
    """Suggest the model that errs least, with what it costs in minutes (UC-26 main.2, D-818).

    The suggestion compares with the model in use, so it needs that model's errors and minutes.

    Args:
        rows: The rows of the comparison.
        usable: The models that an expert may put in use.

    Returns:
        The trade-off, or None when no usable and timed model errs less than the current one.
    """
    current = next((row for row in rows if row.is_current), None)
    if current is None or current.errors is None or current.minutes_per1000_media is None:
        return None
    candidates = [
        (_count(row.errors), row.minutes_per1000_media, row.model)
        for row in rows
        if row.model in usable and row.errors is not None and row.minutes_per1000_media is not None
    ]
    if not candidates:
        return None
    # Of two models that err equally, the faster one costs less for the same gain (D-818).
    errors, minutes, model = min(candidates, key=lambda candidate: candidate[:2])
    fewer = _count(current.errors) - errors
    if fewer <= 0:
        return None
    return TradeOff(
        better_model=model,
        errors_less_per1000=fewer,
        extra_minutes_per1000=minutes - current.minutes_per1000_media,
    )


@dataclass(frozen=True, slots=True)
class Moves:
    """How many unanswered sequences a new threshold moves (UC-26 V3, D-965).

    Attributes:
        to_detection: Sequences that show nothing found now and a detection afterwards.
        to_nothing_found: Sequences that show a detection now and nothing found afterwards.
        with_result: Unanswered sequences that hold a stored result of the detector.
    """

    to_detection: int
    to_nothing_found: int
    with_result: int


def _shows(score: float | None, threshold: float | None) -> bool:
    """Tell whether a sequence whose best box has this score shows a detection."""
    return score is not None and threshold is not None and score >= threshold


def count_moves(
    results: Collection[BoxResult],
    unanswered: Collection[SequenceId],
    *,
    old: float | None,
    new: float,
) -> Moves:
    """Count the unanswered sequences that would move between nothing found and a detection.

    A sequence shows a detection when a box of any of its stored results reaches the threshold.
    For example, a sequence whose best box scores 0.17 moves to a detection when 0.2 becomes 0.15.

    Args:
        results: The detector's stored results; a sequence may hold several.
        unanswered: The sequences that nobody has answered.
        old: The threshold in force, or None when the detector has none and shows nothing.
        new: The threshold that the expert typed.

    Returns:
        The counts.
    """
    best: dict[SequenceId, float | None] = {}
    for result in results:
        if result.sequence not in unanswered:
            continue
        found = (best.get(result.sequence), result.best_score)
        best[result.sequence] = max((each for each in found if each is not None), default=None)
    return Moves(
        to_detection=sum(_shows(score, new) and not _shows(score, old) for score in best.values()),
        to_nothing_found=sum(
            _shows(score, old) and not _shows(score, new) for score in best.values()
        ),
        with_result=len(best),
    )
