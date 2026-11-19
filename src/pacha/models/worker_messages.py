"""The messages between the core and the models worker, one line of strict JSON each.

The core sends the worker a job sheet that lists everything one job needs, and the worker runs
models and never opens a database (D-1058). Both processes read every line as Pydantic's strict
JSON, so a value that one side writes and the other cannot read fails at the pipe (D-1050). The
job kit of an HPC carries the same job sheet (S3 of D-1061). The worker's package imports this
module, so it imports nothing beyond the kernel's identifiers, its values and Pydantic: a view
would load the database libraries into the worker.
"""

from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Annotated, Final, Literal, Self

from pydantic import Field, TypeAdapter, model_validator

from pacha.shared_kernel.dtos import Box
from pacha.shared_kernel.frozen import FrozenModel

LOWEST_KEPT_SCORE: Final = 0.05
"""The lowest score of a box that a stored detector result keeps.

UC-26 proposes 0.05 and leaves the figure to the code, and no detection threshold may lie below it
(D-965, D-255). The worker drops every box under it, so the core stores what an expert may later
show at any threshold.
"""


class JobKind(StrEnum):
    """The kinds of job that a job sheet asks the worker to run, as the sequence diagrams name them.

    PrepareModel prepares a new current model (set_current_model), Timing measures models on a
    fixed sample (time_models), and Recompute finds the proposals of one sequence (UC-02).
    Training, Evaluation and Inference each start a run of that kind. Resume retries a training
    run, an evaluation or an inference run from its checkpoint, under the subject of the run it
    retries (retry_training_run, retry_evaluation and retry_inference_run).
    """

    PREPARE_MODEL = "PrepareModel"
    TIMING = "Timing"
    RECOMPUTE = "Recompute"
    TRAINING = "Training"
    RESUME = "Resume"
    EVALUATION = "Evaluation"
    INFERENCE = "Inference"

    @property
    def quick(self) -> bool:
        """Tell whether a job of this kind runs ahead of the long runs (S7 of D-1061).

        A quick job answers a person who waits at the screen: an annotator who opens a sequence,
        or an expert who times models. Every other kind is a long run, which keeps its place
        while a quick job passes it.
        """
        return self in _QUICK_KINDS


_QUICK_KINDS: Final = frozenset({JobKind.RECOMPUTE, JobKind.TIMING})


@dataclass(frozen=True, slots=True)
class RunSettings:
    """The settings that the worker needs to run one job's model.

    A model's input size is a run setting, so two sizes of one model are two models (D-818). The
    first task that trains a model adds the settings of training.

    Attributes:
        input_size: The side, in pixels, of the square image that the model reads, such as 640.
        lowest_score: The lowest score of a box that the worker returns, between 0 and 1.
    """

    input_size: int
    lowest_score: float = LOWEST_KEPT_SCORE

    def __post_init__(self) -> None:
        """Refuse an input without pixels and a score outside the range of scores.

        Raises:
            ValueError: The input size is not positive, or the lowest score lies outside 0 to 1.
        """
        if self.input_size <= 0:
            problem = f"a model reads at least one pixel, not an input size of {self.input_size}"
            raise ValueError(problem)
        if not 0.0 <= self.lowest_score <= 1.0:
            problem = f"a score lies between 0 and 1, not at {self.lowest_score}"
            raise ValueError(problem)


@dataclass(frozen=True, slots=True)
class JobSheet:
    """The list of everything that one job of the models worker needs.

    The sheet names the job's kind, the run or model that the job serves, the weights, the paths of
    the media and the settings. The worker reads the media files and never opens a database (D-1058,
    S6 of D-1061).
    """

    kind: JobKind
    subject: str
    weights: tuple[Path, ...]
    media_paths: tuple[Path, ...]
    settings: RunSettings

    def __post_init__(self) -> None:
        """Refuse a sheet without its subject, since the worker reports and stops jobs by it.

        Raises:
            ValueError: The subject is empty.
        """
        if not self.subject:
            problem = "a job sheet names the run or model that it serves"
            raise ValueError(problem)

    @classmethod
    def create(
        cls,
        kind: JobKind,
        subject: str,
        weights: list[Path],
        media_paths: list[Path],
        settings: RunSettings,
    ) -> Self:
        """Creates an object of this class with its mandatory attributes and links.

        Steps that call it: set_current_model 11, time_models 2, start_training_run 11,
        retry_training_run 7, start_experiment_series 10, start_evaluation 13,
        restart_evaluation_training 6, retry_evaluation 6 and 3 more.

        Raises:
            ValueError: The subject is empty.
        """
        return cls(
            kind=kind,
            subject=subject,
            weights=tuple(weights),
            media_paths=tuple(media_paths),
            settings=settings,
        )


class RunJob(FrozenModel):
    """Asks the worker to run one job sheet.

    Attributes:
        message: The name that tells this message from the others on the pipe.
        sheet: The job sheet to run.
    """

    message: Literal["run_job"] = "run_job"
    sheet: JobSheet


class StopJob(FrozenModel):
    """Asks the worker to stop the job of one subject, whether it waits or runs.

    Attributes:
        message: The name that tells this message from the others on the pipe.
        subject: The subject of the job sheet to stop.
    """

    message: Literal["stop_job"] = "stop_job"
    subject: str


class DetectedBox(FrozenModel):
    """One box that a detector found in one medium.

    Attributes:
        box: The rectangle relative to the medium, each value between 0 and 1.
        category: The position of the box's category in the model's own list of categories, such
            as 0 for «animal» in MegaDetector.
        score: The model's confidence in the box, between the sheet's lowest score and 1.
    """

    box: Box
    category: int
    score: float


class Detected(FrozenModel):
    """Gives the boxes that the job's detector found in one medium, best score first.

    Attributes:
        message: The name that tells this message from the others on the pipe.
        subject: The subject of the job sheet.
        medium: The path of the medium, as the job sheet gave it.
        boxes: The boxes at or above the sheet's lowest score, none for an empty medium.
    """

    message: Literal["detected"] = "detected"
    subject: str
    medium: Path
    boxes: tuple[DetectedBox, ...]


class MediumUnread(FrozenModel):
    """Tells that the worker could not read one medium of the job, which goes on without it.

    Attributes:
        message: The name that tells this message from the others on the pipe.
        subject: The subject of the job sheet.
        medium: The path of the medium, as the job sheet gave it.
        reason: Why the medium could not be read, such as a missing file.
    """

    message: Literal["medium_unread"] = "medium_unread"
    subject: str
    medium: Path
    reason: str


class Timed(FrozenModel):
    """Gives the time that the job's model took on the job's media, as ModelTiming keeps it.

    Attributes:
        message: The name that tells this message from the others on the pipe.
        subject: The subject of the job sheet.
        minutes_per_1000_media: The minutes that 1,000 media would take on this computer.
    """

    message: Literal["timed"] = "timed"
    subject: str
    minutes_per_1000_media: float


class JobOutcome(StrEnum):
    """How a job of the worker ended."""

    FINISHED = "finished"
    STOPPED = "stopped"
    FAILED = "failed"
    REFUSED = "refused"


_OUTCOMES_WITH_REASON: Final = frozenset({JobOutcome.FAILED, JobOutcome.REFUSED})


class Ended(FrozenModel):
    """Tells that a job ended, the last message of every job sheet that the worker received.

    Attributes:
        message: The name that tells this message from the others on the pipe.
        subject: The subject of the job sheet.
        outcome: How the job ended.
        reason: Why a job failed or was refused; a job that finished or stopped has none.
    """

    message: Literal["ended"] = "ended"
    subject: str
    outcome: JobOutcome
    reason: str | None = None

    @model_validator(mode="after")
    def _reason_matches_outcome(self) -> Self:
        if (self.outcome in _OUTCOMES_WITH_REASON) != (self.reason is not None):
            problem = "a failed or refused job gives its reason, and no other job gives one"
            raise ValueError(problem)
        return self


type ToWorker = Annotated[RunJob | StopJob, Field(discriminator="message")]
"""A message that the core sends the worker."""

type FromWorker = Annotated[
    Detected | MediumUnread | Timed | Ended,
    Field(discriminator="message"),
]
"""A message that the worker sends the core."""

TO_WORKER: Final[TypeAdapter[ToWorker]] = TypeAdapter(ToWorker)
"""Reads and writes the messages that the core sends the worker."""

FROM_WORKER: Final[TypeAdapter[FromWorker]] = TypeAdapter(FromWorker)
"""Reads and writes the messages that the worker sends the core."""
