"""A fake of the models view that the ranking reads: the current models and their stored results.

The test says which model is current, which one it compares with, and the result that the current
model stored for each sequence; the fake ranks them as the Models module does (D-868, D-1038).
"""

import datetime as dt
from collections.abc import Iterable
from dataclasses import dataclass, field

from pacha.shared_kernel.dtos import (
    DeclaredTraining,
    ModelSummary,
    RankedSequence,
    RankingCriterion,
    RankingModelSummary,
)
from pacha.shared_kernel.enumerations import ModelState, TrainingAnswer
from pacha.shared_kernel.identifiers import FieldValueId, InferenceRunId, ModelId, SequenceId
from pacha.shared_kernel.model_results import RunSettings

USUAL_RUN = RunSettings(
    finished=True, usual_settings=True, started_by=None, detection_threshold=None
)
"""A finished run with the usual settings, made while no expert had set a threshold."""


def a_model(
    identifier: ModelId, name: str, *, threshold: float | None = None, untested: bool = False
) -> tuple[ModelSummary, RankingModelSummary]:
    """Describe an invented species model, with what the ranking shows of it.

    Args:
        identifier: The model's identifier.
        name: Its name.
        threshold: Its usual detection threshold, or None when its expert set none.
        untested: Whether it was never tested.

    Returns:
        Its full summary and its short one.
    """
    full = ModelSummary(
        model=identifier,
        model_name=name,
        model_version="1",
        model_size="40 MB",
        state=ModelState.CURRENT,
        registered_on=dt.date(2030, 1, 1),
        provenance="an invented public model",
        licence="MIT",
        local_use_only=False,
        mapping=(),
        declared_training=DeclaredTraining(
            training_answer=next(iter(TrainingAnswer)), dataset_version=None, stations=frozenset()
        ),
        training_can_start=False,
        detection_threshold=threshold,
    )
    return full, RankingModelSummary(model=identifier, name=name, untested=untested)


@dataclass
class FakeModels:  # pylint: disable=too-many-instance-attributes  # One fake serves every read.
    """Fakes the models view for the ranking.

    Attributes:
        current: The current species model, or None while none is set.
        comparison: The comparison model, or None.
        summaries: What the ranking shows of each model.
        results: The stored result of the current model for each sequence it scored.
        detector_threshold: The threshold that the expert set for the current detector, or None.
        untested: The models marked «sin probar».
        automated: The threshold of each category that each current model automated.
        compared: The same for each comparison model.
        runs: The runs that differ from ``USUAL_RUN``; None for one that Models does not hold.
        threshold_changes: The earlier thresholds of the detector, each from its moment; with
            none, ``detector_threshold`` rules at every moment.
        detector_thresholds: The thresholds of the detectors that a test sets one by one; every
            other detector follows ``detector_threshold`` and ``threshold_changes``.
    """

    current: ModelSummary | None = None
    comparison: ModelSummary | None = None
    summaries: dict[ModelId, RankingModelSummary] = field(default_factory=dict)
    results: dict[SequenceId, RankedSequence] = field(default_factory=dict)
    detector_threshold: float | None = None
    untested: set[ModelId] = field(default_factory=set)
    automated: dict[ModelId, dict[FieldValueId, float]] = field(default_factory=dict)
    compared: dict[ModelId, dict[FieldValueId, float]] = field(default_factory=dict)
    runs: dict[InferenceRunId, RunSettings | None] = field(default_factory=dict)
    threshold_changes: list[tuple[dt.datetime, float]] = field(default_factory=list)
    detector_thresholds: dict[ModelId, float] = field(default_factory=dict)

    def is_untested(self, model: ModelId) -> bool:
        """Tell whether the test marked the model «sin probar»."""
        return model in self.untested

    def automated_categories(self) -> dict[ModelId, dict[FieldValueId, float]]:
        """Give the automated categories that the test set."""
        return self.automated

    def comparison_automated_categories(self) -> dict[ModelId, dict[FieldValueId, float]]:
        """Give the automated categories of the comparison models that the test set."""
        return self.compared

    def run_settings(self, runs: Iterable[InferenceRunId]) -> dict[InferenceRunId, RunSettings]:
        """Give the settings of each run, a usual run unless the test set another."""
        found = ((run, self.runs.get(run, USUAL_RUN)) for run in runs)
        return {run: settings for run, settings in found if settings is not None}

    def detection_threshold_at(self, detector: ModelId, at: dt.datetime | None) -> float | None:
        """Give the threshold of the detector in force at a moment."""
        if detector in self.detector_thresholds:
            return self.detector_thresholds[detector]
        if not self.threshold_changes:
            return self.detector_threshold
        ruling = [value for since, value in self.threshold_changes if at is None or since <= at]
        return ruling[-1] if ruling else None

    def usual_detection_threshold(self) -> float | None:
        """Give the threshold that the test set for the current detector."""
        return self.detector_threshold

    def current_species_model(self) -> ModelSummary | None:
        """Give the current species model that the test set."""
        return self.current

    def comparison_model(self) -> ModelSummary | None:
        """Give the comparison model that the test set."""
        return self.comparison

    def summary(self, ranked_by: ModelId) -> RankingModelSummary:
        """Give what the ranking shows of a model that the test described."""
        return self.summaries[ranked_by]

    def ranking_scores(
        self,
        sequences: list[SequenceId],
        criterion: RankingCriterion | None,
        *,
        with_proposals_only: bool,
    ) -> list[RankedSequence]:
        """Give the stored results of the sequences, best rank first, as the view does.

        Args:
            sequences: The rankable sequences.
            criterion: The criterion, which the fake does not read.
            with_proposals_only: Whether to keep the sequences that hold a proposal.

        Returns:
            The sequences that carry a result.
        """
        del criterion
        found = [self.results[each] for each in sequences if each in self.results]
        if with_proposals_only:
            found = [each for each in found if each.proposals]
        return sorted(found, key=lambda each: each.rank)
