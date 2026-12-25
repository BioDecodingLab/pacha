"""The pure rules of the runs that a person starts, cancels and retries (UC-33, UC-02 V16).

Each rule reads only its arguments, so a property-based test checks it over generated inputs
(D-1047). The service reads the store and the ports, applies these rules, and hands each run it
plans to the line of runs as a ``RunOrder`` (pacha.models.classification).
"""

from collections.abc import Collection, Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from pacha.shared_kernel.enumerations import InferenceRunState, ModelUseRole
from pacha.shared_kernel.identifiers import (
    BatchId,
    CardId,
    DeploymentId,
    ModelId,
    ObservationFieldId,
    PersonId,
    SequenceId,
    SurveyId,
)

RUNNING_ROLES: Final = frozenset({ModelUseRole.CURRENT, ModelUseRole.NAMED})
"""The roles whose detector the worker runs: a comparison detector waits beside the current one.

The worker runs one detector for each run (UR4 of docs/design/models-and-datasets.md), and the
usual result of a detector is the one that this rule picks in each Finished run. The query of
``ModelStore.usual_results`` states the same rule in SQL, so a change here changes it there.
"""


ENDED_RUN_STATES: Final = frozenset({InferenceRunState.FINISHED, InferenceRunState.FAILED})
"""The states that no act changes, so a run in one of them is neither cancelled nor continued."""


@dataclass(frozen=True, slots=True)
class JobChoice:
    """What an expert chose for one job: its current model and its comparison model (A210, A211).

    Attributes:
        job: The job, an observation field that a model proposes values for.
        current: The model in use for the job, or None while the job has none.
        comparison: The model that runs beside the current one, or None when none is set (D-306).
    """

    job: ObservationFieldId
    current: ModelId | None
    comparison: ModelId | None


@dataclass(frozen=True, slots=True)
class NamedModel:
    """The Accepted or Superseded model that a person names in place of a job's current model.

    Attributes:
        model: The model.
        jobs: The jobs it serves; it takes the place of the current model of each (UC-33 V1).
    """

    model: ModelId
    jobs: frozenset[ObservationFieldId]


@dataclass(frozen=True, slots=True)
class PlannedUse:
    """One model of a run with the role it plays.

    Attributes:
        model: The model.
        role: Current, comparison, or named in place of the current model.
    """

    model: ModelId
    role: ModelUseRole


@dataclass(frozen=True, slots=True)
class OrderedModel:
    """A model of a run, with what the run's ModelUse keeps of it (A18).

    Attributes:
        model: The model.
        role: The role it plays in the run.
        untested: Whether the model was still marked «sin probar» when the run started (D-851).
        detection_threshold: A detector's detection threshold at the start, the one the person
            chose for a recompute; None for a model that is no detector (D-965).
        detector: Whether the model is a detector; a classifier names the animals in its boxes.
        sequences: The sequences that the run gives this model, which are the ones that lack its
            usual result, in the order of the scope (UC-33 E4.1, D-835).
    """

    model: ModelId
    role: ModelUseRole
    untested: bool
    detection_threshold: float | None
    detector: bool
    sequences: tuple[SequenceId, ...] = ()


@dataclass(frozen=True, slots=True)
# pylint: disable-next=too-many-instance-attributes  # One field for each part of a run's record.
class RunOrder:
    """Everything that the line of runs needs to start one inference run.

    Attributes:
        author: The person whose act starts the run, who signs its records.
        started_by: The person that the run names as its starter (A141).
        models: The models of the run, each with the sequences that the run gives it.
        batch: The batch that the run covers, or None.
        cards: The cards the person chose, when the run has no batch.
        deployments: The deployments the person chose, when the run has no batch.
        survey: The survey the person chose, when the run has no batch.
        recompute: True for the proposals of one sequence that an annotator asks again for. Its
            run is hers alone, runs ahead of the long runs and counts for no figure (D-835, S7 of
            D-1061).
        brighter_copy: Whether the detector reads a brighter copy of the media (UC-02 V16).
    """

    author: PersonId
    started_by: PersonId
    models: tuple[OrderedModel, ...]
    batch: BatchId | None = None
    cards: frozenset[CardId] = frozenset()
    deployments: frozenset[DeploymentId] = frozenset()
    survey: SurveyId | None = None
    recompute: bool = False
    brighter_copy: bool = False

    def __post_init__(self) -> None:
        """Refuse an order that no worker can run, and one that names a batch and a scope.

        Raises:
            ValueError: When no model of the order has a sequence, or the order has no current or
                named detector, or a run with a batch also names cards, deployments or a survey
                (A10 against A137 to A139).
        """
        if not any(use.sequences for use in self.models):
            problem = "a run gives a result to at least one sequence"
            raise ValueError(problem)
        if not any(use.detector and use.role in RUNNING_ROLES for use in self.models):
            problem = "a run needs a current or named detector, whose boxes the classifiers read"
            raise ValueError(problem)
        if self.batch is not None and (self.cards or self.deployments or self.survey is not None):
            problem = "a run for a batch names no cards, deployments or survey"
            raise ValueError(problem)

    @property
    def detector(self) -> OrderedModel:
        """The detector that the run's job sheet runs: the one that ``run_detector`` picks."""
        chosen = run_detector((use.model, use.role) for use in self.models if use.detector)
        return next(use for use in self.models if use.model == chosen)


def choices_that_run(
    choices: Sequence[JobChoice],
    model_fields: Collection[ObservationFieldId],
    detectors: Collection[ModelId],
) -> list[JobChoice]:
    """Keep the choices whose models run: the job of a detector, and each field that runs a model.

    For example, with a current detector, a species model and a model of the sex that no
    coordinator turned on, the run keeps the first two (D-980).

    Args:
        choices: The current and comparison model of each job.
        model_fields: The species field and the fields that a coordinator turned on.
        detectors: The current models that are detectors.

    Returns:
        The choices that run, in the order given.
    """
    return [
        choice for choice in choices if choice.job in model_fields or choice.current in detectors
    ]


def models_of_run(choices: Sequence[JobChoice], named: NamedModel | None) -> tuple[PlannedUse, ...]:
    """Give the models of a run: each job's current model, its comparison model, and the named one.

    The named model takes the place of the current model of each job it serves, and a job it
    serves that has no choice yet counts too (UC-33 V1). Jobs come in the order of their
    identifiers, and each model appears once, in the role it plays first, so the same request
    always plans the same run.

    For example, with SpeciesNet named for the species job, whose current model is PACHA-Andes and
    whose comparison model is another one, the run holds the detector of the other job as current,
    SpeciesNet as named and the comparison model as comparison.

    Args:
        choices: The current and comparison model of each job.
        named: The model the person named, or None.

    Returns:
        The models of the run, in the order of their jobs.
    """
    served = frozenset() if named is None else named.jobs
    by_job = {choice.job: choice for choice in choices}
    for job in served:
        by_job.setdefault(job, JobChoice(job, None, None))
    uses: list[PlannedUse] = []
    for job in sorted(by_job, key=str):
        choice = by_job[job]
        if named is not None and job in served:
            uses.append(PlannedUse(named.model, ModelUseRole.NAMED))
        elif choice.current is not None:
            uses.append(PlannedUse(choice.current, ModelUseRole.CURRENT))
        if choice.comparison is not None:
            uses.append(PlannedUse(choice.comparison, ModelUseRole.COMPARISON))
    seen: set[ModelId] = set()
    kept: list[PlannedUse] = []
    for use in uses:
        if use.model not in seen:
            seen.add(use.model)
            kept.append(use)
    return tuple(kept)


def run_detector(detectors: Iterable[tuple[ModelId, ModelUseRole]]) -> ModelId | None:
    """Give the detector that the worker runs in a run: a current or named one, the lowest id.

    A comparison detector never runs (UR14 of docs/design/models-and-datasets.md). The order of the
    identifiers makes the pick the same from the plan and from the stored uses of a run, which
    keep no order.

    For example, with a comparison detector and a current one, the current one runs.

    Args:
        detectors: The model and the role of each detector of the run.

    Returns:
        The detector that runs, or None when the run has no current or named detector.
    """
    running = [model for model, role in detectors if role in RUNNING_ROLES]
    return min(running, key=str, default=None)


def sequences_to_classify(
    candidates: Sequence[SequenceId], usual: Collection[SequenceId]
) -> tuple[SequenceId, ...]:
    """Keep the sequences that lack a model's usual result, which the run gives that model (D-835).

    A recompute is never the usual result, so the caller leaves it out of ``usual``. Each model
    of a run gets its own list (UC-33 E4.1), and a sequence that every model already covers needs
    no run (UC-33 E9).

    For example, with candidates 1 to 3 and a model that covered 1 and 2, the model keeps 3.

    Args:
        candidates: The sequences of what the person chose, in their order.
        usual: The sequences that the model holds the usual result of.

    Returns:
        The sequences to classify, in the order of the candidates and with no repeat.
    """
    kept: list[SequenceId] = []
    seen: set[SequenceId] = set()
    for sequence in candidates:
        if sequence in seen:
            continue
        seen.add(sequence)
        if sequence not in usual:
            kept.append(sequence)
    return tuple(kept)


def lowest_score_for(default: float, threshold: float | None) -> float:
    """Give the lowest score the worker keeps, lowered to a recompute's detection threshold.

    The worker returns every box at or above this score, and the threshold is a view setting
    (D-130), so a threshold below the model's default needs the worker to return the boxes down
    to it.

    Args:
        default: The model's lowest kept score.
        threshold: The detection threshold of the run, or None for the detector's own.

    Returns:
        The lower of the two.
    """
    return default if threshold is None else min(default, threshold)


def media_to_resume(media: Sequence[Path], finished: Collection[Path]) -> list[Path]:
    """Give the media that a retried run still has to score: the ones its journal lacks.

    The journal holds the media that the run finished, in whatever places they hold in today's
    list, since an import may add a medium between two finished ones (UC-14 V1). A retry that
    skipped a count of media would score one again and leave another unscored.

    For example, with media 1, 1a and 2 and a journal that holds 1 and 2, the retry scores 1a.

    Args:
        media: The run's media, in the order that its job sheet lists them.
        finished: The media that the run's journal holds.

    Returns:
        The media to score, in the order of ``media``.
    """
    return [medium for medium in media if medium not in finished]
