"""The ports of the inference runs: what a plan, a start and a report read from outside.

An adapter of the running core serves each protocol over the read-only views of the other modules,
and a test plugs a fake in behind it (C12 of D-1066, D-1038).
"""

import datetime as dt
from collections.abc import Collection, Sequence
from dataclasses import dataclass
from typing import Protocol

from pacha.models.run_estimates import LineStanding
from pacha.models.runs import RunOrder
from pacha.shared_kernel.dtos import InferenceScope, JobKit, TrackProposalView
from pacha.shared_kernel.enumerations import Hardware, LeftOutReason
from pacha.shared_kernel.identifiers import (
    BatchId,
    CardId,
    ComputerKeyId,
    DeploymentId,
    EvaluationId,
    InferenceRunId,
    MediaId,
    ModelId,
    PersonId,
    SequenceId,
    SurveyId,
    TrainingRunId,
)


@dataclass(frozen=True, slots=True)
class ScopedSequences:
    """The sequences of one part of what a person chose to run the models on.

    Attributes:
        batch: The batch that the sequences belong to, or None for the cards, deployments and
            survey that she chose without a batch.
        sequences: The sequences, in the order that the owner's view lists them.
    """

    batch: BatchId | None
    sequences: tuple[SequenceId, ...]


class RunScopes(Protocol):
    """The sequences of the cards, deployments, survey and batches that a person chose.

    Annotation's BatchView, Media's MediaView and the Field register's views hold them, and
    Models and datasets reads them there (D-1038).
    """

    def sequences_in(self, scope: InferenceScope) -> list[ScopedSequences]:
        """List the sequences of what the person chose, one part for each batch.

        Args:
            scope: The cards, deployments, survey and batches she chose.

        Returns:
            One part for each batch, in the order of the batches' identifiers, then one part
            with no batch for the cards, deployments and survey, when she chose any.
        """


class InferenceLine(Protocol):
    """The inference runs of this computer, which wait for the worker, use it and end.

    One object holds the line, because one long run holds the hardware at a time and a run's
    results come back on one thread (D-255, S10 of D-1061). CardClassifications serves it.
    """

    def readable(self, sequences: Sequence[SequenceId]) -> list[SequenceId]:
        """Keep the sequences that have a medium whose copy this computer holds.

        Args:
            sequences: The sequences.

        Returns:
            Those that PACHA can read, in the order given.
        """

    def start(self, order: RunOrder) -> InferenceRunId:
        """Record a new run, and send its job sheet unless another run holds the hardware.

        A run that waits stays Queued, and its sheet goes out when the run ahead of it ends. A
        recompute is a quick request, which the worker takes ahead of the long runs (S7 of D-1061).
        A run whose detector has no sequence has nothing for the worker, so it ends at once.

        Args:
            order: The run.

        Returns:
            The new run.

        Raises:
            ValueError: When no medium of the detector's sequences is on this computer.
            UnknownIdentifierError: When this computer lacks a whole copy of the detector's files.
        """

    def cancel(self, run: InferenceRunId, member: PersonId) -> None:
        """End a run Failed with the reason cancelled, which writes no proposals (D-570).

        Args:
            run: A run that is queued, running, interrupted or out on an HPC.
            member: The person who cancels it, who signs the record of its end.

        Raises:
            InferenceRunNotCancellable: When the run ended, although its row does not show it yet.
        """

    def retry(self, run: InferenceRunId, member: PersonId) -> None:
        """Continue an Interrupted run with the media that its journal lacks (D-577).

        Args:
            run: An Interrupted run of this computer; one that already goes on stays as it is.
            member: The person who retries it, who signs the record of its new start.

        Raises:
            UnknownIdentifierError: When this computer lacks the run's detector or its whole files.
        """


type HeavyRun = TrainingRunId | EvaluationId | InferenceRunId
"""A run that takes this computer's hardware and waits in one queue for it (D-255)."""


@dataclass(frozen=True, slots=True)
class ShellRun:
    """What this computer knows of one inference run beyond its records (D-1059, D-1114).

    Attributes:
        computer: The computer that runs or ran the run.
        computer_name: That computer's name, or None while no record tells whose it is.
        sequences_done: The sequences that the run has finished, or None for a run of another
            computer, since no record carries progress (D-1114).
        estimated_end: When the run should end, or None while no speed tells it, for an
            interrupted run and for a run of another computer.
        queued_behind: The run ahead of it in the queue of heavy tasks, or None.
    """

    computer: ComputerKeyId
    computer_name: str | None
    sequences_done: int | None
    estimated_end: dt.datetime | None
    queued_behind: HeavyRun | None


class RunViews(Protocol):
    """What the reports on inference runs read from the modules that own it (D-1038).

    The line of runs and TaskView of the Desktop shell give each run's progress, CardView,
    DeploymentView, SurveyView and BatchView hold the names, PeopleView the people and
    Annotation's ProposalView the proposals.
    """

    def shell_run(self, run: InferenceRunId) -> ShellRun | None:
        """Give what is known of a run's computer, progress and place in the line.

        Args:
            run: The run.

        Returns:
            The facts, or None for a run whose first record never arrived.
        """

    def card_names(self, cards: Collection[CardId]) -> list[str]:
        """Give the names of cards.

        Args:
            cards: Cards that Media holds.

        Returns:
            One name for each card.
        """

    def deployment_names(self, deployments: Collection[DeploymentId]) -> list[str]:
        """Give the names of deployments.

        Args:
            deployments: Deployments that the Field register holds.

        Returns:
            One name for each deployment.
        """

    def survey_name(self, survey: SurveyId) -> str:
        """Give the name of a survey.

        Args:
            survey: A survey that the Field register holds.

        Returns:
            Its name.
        """

    def batch_codes(self, batches: Collection[BatchId]) -> list[str]:
        """Give the codes of batches.

        Args:
            batches: Batches that Annotation holds.

        Returns:
            One code for each batch.
        """

    def display_name(self, person: PersonId) -> str:
        """Give the name that PACHA shows beside a person's work.

        Args:
            person: A person whom the organisation holds.

        Returns:
            The person's display name.
        """

    def proposed_sequence_count(self, run: InferenceRunId) -> int:
        """Count the sequences that hold a proposal that a run wrote (A17).

        Args:
            run: A finished run.

        Returns:
            The number of sequences.
        """

    def track_proposals(self, run: InferenceRunId, sequence: SequenceId) -> list[TrackProposalView]:
        """List what a run proposed on each track of a sequence (A17, A15).

        Args:
            run: A finished run.
            sequence: A sequence of the run.

        Returns:
            The proposals, in the order of the tracks.
        """


@dataclass(frozen=True, slots=True)
class PlanSettings:
    """The settings and hardware that a plan of inference runs shows.

    Attributes:
        hardware: What this computer gives a run (BC7).
        time_limit: The organisation's time limit for a run (BC2).
        frame_stride: The coordinator's frame stride for clips, or None when none is set (BC2).
    """

    hardware: Hardware
    time_limit: dt.timedelta
    frame_stride: int | None


@dataclass(frozen=True, slots=True)
class ScopeMedium:
    """One medium of a sequence that a person chose to run the models on (BC5).

    Attributes:
        medium: The medium.
        sequence: Its sequence.
        size: Its size in megabytes, the unit of ``StoreRoom.free_room``.
        left_out: Why no run reads it, such as a failed check or the bin, or None (D-956).
        length: A clip's length; None for a photo and for a clip whose length is unknown.
    """

    medium: MediaId
    sequence: SequenceId
    size: float
    left_out: LeftOutReason | None = None
    length: dt.timedelta | None = None


class PlanViews(Protocol):
    """What a plan of inference runs reads from Media, the shell and Synchronisation (D-1038)."""

    def settings(self) -> PlanSettings:
        """Give the hardware of this computer and the organisation's settings of runs.

        Returns:
            The settings.
        """

    def media_of(self, sequences: Sequence[SequenceId]) -> list[ScopeMedium]:
        """List the media of sequences, the left-out ones included.

        Args:
            sequences: The sequences.

        Returns:
            Their media.
        """

    def estimated_time(self, person: PersonId, detector: ModelId, media: int) -> dt.timedelta:
        """Estimate a detector's time here from the speed measured on this computer (D-836).

        Args:
            person: The person who asks, in whose name a missing timing starts.
            detector: The detector.
            media: The number of media.

        Returns:
            The estimate.

        Raises:
            ModelSpeedUnknownError: When this computer never timed the detector; a timing of it
                then waits or runs (UC-33 main.2).
        """

    def queue_tail(self) -> HeavyRun | None:
        """Give the run that a new run would wait behind.

        Returns:
            The last run in the queue or the one that holds the hardware, or None when a new run
            would start at once (D-255).
        """

    def opens_restricted_folder(self, member: PersonId) -> bool:
        """Tell whether a person's storage account opens a restricted folder (D-955).

        Args:
            member: The person.

        Returns:
            True when the account opens the coordinators' folder or the third folder, so PACHA
            refuses the person a job kit (UC-33 E11).
        """


class LineProgress(Protocol):
    """How far the runs of this computer came and where they stand, which the reports read.

    CardClassifications serves it, since the line holds each run that works or waits.
    """

    def standings(self) -> list[LineStanding]:
        """Give the runs that work or wait, those at work first.

        Returns:
            Where each run stands.
        """

    def sequences_done(self, run: InferenceRunId) -> int:
        """Count the sequences that a run of this computer finished.

        Args:
            run: A run of this computer.

        Returns:
            The finished sequences.
        """


class JobKitReader(Protocol):
    """Gives the job kit of a run sent to an HPC, so a test plugs in a fake (D-477)."""

    def kit_of(self, run: InferenceRunId) -> JobKit:
        """Give the job kit of a run.

        Args:
            run: A run that is out on an HPC.

        Returns:
            The script and whether the first sign-in is needed.
        """


class TimingLine(Protocol):
    """Times models on this computer as background work, apart from the core's thread (D-1059).

    PACHA serves it with ``pacha.models.timings.ModelTimings``, which never blocks the service.
    """

    def time(self, expert: PersonId, models: Sequence[ModelId]) -> None:
        """Time the models on a sample of the media that this computer holds (UC-26 E4).

        Args:
            expert: The expert who asks, whose list of background work shows it.
            models: The models, each one registered.

        Raises:
            UnknownIdentifierError: A model does not exist (P2).
        """
