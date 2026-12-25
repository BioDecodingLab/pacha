"""The rules that shape what the screens read of the inference runs (UC-33, UC-40, UC-02 V16).

Each rule reads only its arguments, so a test checks it without a file (C15 of D-1066). The
reads of Models' file fill ``StoredRun`` and ``StoredUse``, and ``run_reports`` and ``run_plans``
put the answers together.
"""

# pylint: disable=duplicate-code  # A stored run names the fields that its record's body names.

import datetime as dt
import math
from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass
from typing import Final, NamedTuple

from pacha.models.runs import run_detector
from pacha.shared_kernel.dtos import Period, RunCoverage
from pacha.shared_kernel.enumerations import InferenceRunState, ModelUseRole, StopReason
from pacha.shared_kernel.identifiers import (
    BatchId,
    CardId,
    DeploymentId,
    InferenceRunId,
    ModelId,
    ObservationFieldId,
    PersonId,
    SequenceId,
    SurveyId,
)

GOING_STATES: Final = frozenset(
    {
        InferenceRunState.QUEUED,
        InferenceRunState.RUNNING,
        InferenceRunState.WAITING_FOR_ROOM,
        InferenceRunState.OUT_ON_AN_HPC,
        InferenceRunState.INTERRUPTED,
    }
)
"""The states of a run that has not ended, which UC-33 main.4 lists as active."""

CANCELLED_REASON: Final = "cancelada"
"""The reason that a cancelled run shows, in the words of the screen (UC-40 V1.2, D-216)."""


@dataclass(frozen=True, slots=True)
# pylint: disable-next=too-many-instance-attributes  # One field for each column that a rule reads.
class StoredUse:
    """One model of a run, as the run's ModelUse and the model's row keep it (A18).

    Attributes:
        model: The model.
        name: The model's name.
        version: The model's version.
        job: The job that the report names, the first of the model's jobs by identifier.
        detector: Whether the model is a detector; a classifier names the animals in its boxes.
        role: Current, named in place of the current model, or comparison.
        untested_when_run: Whether the model was marked «sin probar» then (D-851).
        detection_threshold: A detector's threshold at the run's start (D-965).
        names_boxes: Whether the worker ran this classifier on the detector's boxes.
    """

    model: ModelId
    name: str
    version: str
    job: ObservationFieldId
    detector: bool
    role: ModelUseRole
    untested_when_run: bool
    detection_threshold: float | None
    names_boxes: bool = False


@dataclass(frozen=True, slots=True)
# pylint: disable-next=too-many-instance-attributes  # One field for each column of a run's row.
class StoredRun:
    """One inference run as Models' file keeps it.

    Attributes:
        id: The run.
        state: Where the run stands.
        started_at: When the worker received it, or None while it has not started.
        ended_at: When it ended, or None while it has not.
        stop_reason: Why it stopped, or None.
        usual: False for a recompute, which only its annotator sees (D-835).
        brighter_copy: Whether the detector read a brighter copy of the media.
        media_not_read: The media that the worker could not read.
        batch: The batch that the run covers, or None.
        deployments: The deployments that the person chose.
        survey: The survey that the person chose, or None.
        cards: The cards that the run covers.
        sent: The sequences that the run's sheet lists.
        covered: The sequences that a finished run read (A140).
        started_by: The person who started it, or None for the run after an import (D-856).
        recorded_at: The time of the run's latest record (D-371).
        record: That record's identifier, which breaks a tie of times.
        arrived_at: The arrival stamp of that record, or None while it waits (D-1091).
        uses: The run's models.
    """

    id: InferenceRunId
    state: InferenceRunState
    started_at: dt.datetime | None
    ended_at: dt.datetime | None
    stop_reason: StopReason | None
    usual: bool
    brighter_copy: bool
    media_not_read: int
    batch: BatchId | None
    deployments: frozenset[DeploymentId]
    survey: SurveyId | None
    cards: frozenset[CardId]
    sent: frozenset[SequenceId]
    covered: frozenset[SequenceId]
    started_by: PersonId | None
    recorded_at: dt.datetime
    record: str
    arrived_at: dt.datetime | None
    uses: tuple[StoredUse, ...]

    @property
    def detector(self) -> ModelId | None:
        """The detector whose result the run holds: the one that ``run_detector`` picks."""
        return run_detector((use.model, use.role) for use in self.uses if use.detector)

    @property
    def result_models(self) -> frozenset[ModelId]:
        """The models whose results the run holds: its detector and each classifier that ran."""
        named = {use.model for use in self.uses if use.names_boxes}
        return frozenset(named if self.detector is None else named | {self.detector})

    @property
    def order(self) -> tuple[dt.datetime, str]:
        """The place of the run in a list: by the time of its latest record, then its identifier."""
        return self.recorded_at, self.record

    @property
    def result_order(self) -> tuple[bool, dt.datetime, str]:
        """The place of the run's result among those of its detector: the earliest counts (D-926).

        The arrival of the run's record decides, so a result that arrives late never replaces one
        that arrived before it. A run that waits comes after every run that arrived, and two
        records of one stamp follow their identifiers (D-1091).
        """
        if self.arrived_at is None:
            return True, self.recorded_at, self.record
        return False, self.arrived_at, self.record

    @property
    def listed(self) -> bool:
        """Whether the run is one of the runs that the lists of UC-33 and UC-40 show.

        The model's work on one sequence that an annotator opens names no card, deployment,
        survey or batch, and only one annotator sees a recompute, so neither is listed
        (D-255, D-835).
        """
        chose = bool(self.cards or self.deployments or self.batch or self.survey)
        return self.usual and chose

    @property
    def reached(self) -> frozenset[SequenceId]:
        """The sequences that a Finished run read, or those that any other run was sent."""
        return self.covered if self.state is InferenceRunState.FINISHED else self.sent

    @property
    def made_on(self) -> dt.date:
        """The day the run started, or the day of its record while it has not (UC-40 main.2)."""
        return (self.started_at or self.recorded_at).date()


@dataclass(frozen=True, slots=True)
class RunFilter:
    """What a person asked the report to narrow to (UC-40 main.1).

    Attributes:
        coverage: The card, deployments, survey and batches, or None for no narrowing.
        sequences: The sequences of that coverage, which the owners' views list.
        model: The model that a run must use, or None.
        period: The days within which a run was made, or None.
    """

    coverage: RunCoverage | None = None
    sequences: frozenset[SequenceId] = frozenset()
    model: ModelId | None = None
    period: Period | None = None

    def matches(self, run: StoredRun) -> bool:
        """Tell whether a run passes every part of the filter.

        A run passes the coverage when it names a card, deployment, survey or batch of it, or
        reaches one of its sequences, whatever it was started with (D-325).

        Args:
            run: The run.

        Returns:
            True when the run passes the coverage, the model and the period.
        """
        wanted = self.coverage
        if wanted is not None and not (
            wanted.card in run.cards
            or wanted.deployments & run.deployments
            or (wanted.survey is not None and wanted.survey == run.survey)
            or run.batch in wanted.batches
            or self.sequences & run.reached
        ):
            return False
        if self.model is not None and all(use.model != self.model for use in run.uses):
            return False
        return self.period is None or self.period.start <= run.made_on <= self.period.end


class ResultKey(NamedTuple):
    """What one usual result is of.

    Attributes:
        model: The model that gave it.
        boxes_of: The detector that the run ran. A classifier named its boxes, so its guesses
            over another detector's boxes are another result (UR3 of
            docs/design/models-and-datasets.md). A detector's own result names itself here.
        sequence: The sequence.
    """

    model: ModelId
    boxes_of: ModelId | None
    sequence: SequenceId


def counting_results(runs: Iterable[StoredRun]) -> Mapping[ResultKey, StoredRun]:
    """Give the run whose result counts for each model and sequence: the earliest one (D-926).

    Only a finished run with the organisation's settings holds a usual result. Each sequence is
    run once per model version, and when two results of one version reach a sequence the one that
    arrived first counts, as the earliest copy of a record does (D-926, D-601). A classifier's
    results count for each detector apart.

    Args:
        runs: Every run of the module.

    Returns:
        The counting run of each result that a sequence holds.
    """
    counting: dict[ResultKey, StoredRun] = {}
    for run in sorted(runs, key=lambda found: found.result_order):
        if run.state is InferenceRunState.FINISHED and run.usual:
            for model in run.result_models:
                for sequence in run.covered:
                    counting.setdefault(ResultKey(model, run.detector, sequence), run)
    return counting


def sequences_not_used(run: StoredRun, counting: Mapping[ResultKey, StoredRun]) -> int:
    """Count the run's sequences whose results all give way to earlier ones (D-926).

    A run that a species model alone needed reads the boxes again with the detector, so its
    sequences count as used while any of its models' results counts.

    Args:
        run: The run.
        counting: The counting run of each result, from ``counting_results``.

    Returns:
        The number of covered sequences whose every result of this run another run's result
        replaces; 0 for a run that holds no usual result.
    """
    models = run.result_models
    if not models or not run.usual:
        return 0
    return sum(
        1
        for sequence in run.covered
        if all(
            counting.get(ResultKey(model, run.detector, sequence), run).id != run.id
            for model in models
        )
    )


def run_name(
    cards: Collection[str], deployments: Collection[str], survey: str | None, batches: list[str]
) -> str:
    """Name a run by what it covered, as the report on inference runs does (D-856).

    A run over cards takes the cards' names, and otherwise the names of the deployments, the
    survey and the batches that the person chose.

    For example, deployments «RIO03» and «RIO01» give «RIO01, RIO03».

    Args:
        cards: The names of the run's cards.
        deployments: The names of its deployments.
        survey: The name of its survey, or None.
        batches: The codes of its batches.

    Returns:
        The names, joined by commas.
    """
    if cards:
        return ", ".join(sorted(cards))
    names = sorted(deployments)
    if survey is not None:
        names.append(survey)
    return ", ".join([*names, *batches])


def failure_reason(state: InferenceRunState, reason: StopReason | None) -> str | None:
    """Give why a failed run stopped, in the words that its row shows (UC-40 V1.2, D-216).

    Args:
        state: The run's state.
        reason: The run's stop reason.

    Returns:
        «cancelada» for a cancelled run, the stop reason of any other failed run, and None for a
        run that did not fail.
    """
    if state is not InferenceRunState.FAILED or reason is None:
        return None
    return CANCELLED_REASON if reason is StopReason.CANCELLED else reason.value


def parts_needed(media_needed: float, room_free: float) -> int:
    """Give how many parts the run needs so that each fits the free room (UC-33 E2.2).

    With no free room no number of parts fits, so the answer is 0 and the run waits for room
    (D-926).

    For example, 48 GB of media with 20 GB free give 3 parts.

    Args:
        media_needed: The size of the media the run reads.
        room_free: The free room, in the same unit.

    Returns:
        The number of parts; 0 when the run needs no media or no room is free.
    """
    if room_free <= 0:
        return 0
    return math.ceil(media_needed / room_free)
