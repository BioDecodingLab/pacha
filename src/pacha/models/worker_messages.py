"""The messages between the core and the models worker, one line of strict JSON each.

The core sends the worker a job sheet that lists everything one job needs, and the worker runs
models and never opens a database (D-1058). Both processes read every line as Pydantic's strict
JSON, so a value that one side writes and the other cannot read fails at the pipe (D-1050). The
job kit of an HPC carries the same job sheet (S3 of D-1061). The worker's package imports this
module, so it imports nothing beyond the kernel's identifiers, its values and Pydantic: a view
would load the database libraries into the worker.
"""

import datetime as dt
import math
from dataclasses import dataclass, replace
from enum import StrEnum
from pathlib import Path
from typing import Annotated, Final, Literal, Self

from pydantic import Field, TypeAdapter, model_validator

from pacha.shared_kernel.dtos import Box, CategoryMetricFigure
from pacha.shared_kernel.enumerations import StopReason
from pacha.shared_kernel.frozen import FrozenModel
from pacha.shared_kernel.identifiers import BoundingBoxId, ObservationFieldId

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
    retries (retry_training_run, retry_evaluation and retry_inference_run). FillTrack follows an
    animal from the boxes that a person placed and fills the track between them (UC-02 V1, V14).
    CheckPhoto runs the detector on one reference photo of an individual (UC-49 main-create.2).
    """

    PREPARE_MODEL = "PrepareModel"
    TIMING = "Timing"
    RECOMPUTE = "Recompute"
    TRAINING = "Training"
    RESUME = "Resume"
    EVALUATION = "Evaluation"
    INFERENCE = "Inference"
    FILL_TRACK = "FillTrack"
    CHECK_PHOTO = "CheckPhoto"

    @property
    def quick(self) -> bool:
        """Tell whether a job of this kind runs ahead of the long runs (S7 of D-1061).

        A quick job answers a person who waits at the screen: an annotator who opens a sequence or
        draws a box, an expert who gives a photo, or an expert who times models. Every other kind
        is a long run, which keeps its place while a quick job passes it.
        """
        return self in _QUICK_KINDS


_QUICK_KINDS: Final = frozenset(
    {JobKind.RECOMPUTE, JobKind.TIMING, JobKind.FILL_TRACK, JobKind.CHECK_PHOTO}
)


DEFAULT_PATIENCE: Final = 10
"""The epochs without a new lowest validation loss after which a run stops, by default (D-821)."""


@dataclass(frozen=True, slots=True)
class LearnedField:
    """One field that a classifier names, with its categories in the order of the model's outputs.

    A run replaces its base model's last layer with one output per category of each field it
    learns (D-847), so the outputs of a classifier are its fields' categories one field after the
    other.

    Attributes:
        field: The observation field, such as the species.
        categories: The categories as the model names them, such as «Tapirus pinchaque».
    """

    field: ObservationFieldId
    categories: tuple[str, ...]

    def __post_init__(self) -> None:
        """Refuse a field without categories, since the model would give it no output.

        Raises:
            ValueError: The field has no category.
        """
        if not self.categories:
            problem = f"a field that a model names has categories, and {self.field} has none"
            raise ValueError(problem)


@dataclass(frozen=True, slots=True)
class BoxClassifier:
    """One classifier that names the animals in the detector's boxes, as a species model does.

    A sheet lists its classifiers in the order of their weights, which follow the detector's
    (UC-33 V1). The worker runs each classifier on the boxes of the categories that the classifier
    reads, and it returns the most probable categories with their probabilities, since no
    confidence threshold applies (D-130, D-1114). A model reads its own input size, so two sizes
    are two models (D-818).

    Attributes:
        input_size: The side, in pixels, of the square image that the classifier reads.
        fields: The fields that the classifier names, in the order of its outputs.
        detector_categories: The positions, in the detector's own list, of the categories whose
            boxes the classifier reads, such as 0 for «animal» in MegaDetector. An empty tuple is
            a real case, a classifier that reads no box of this detector.
    """

    input_size: int
    fields: tuple[LearnedField, ...]
    detector_categories: tuple[int, ...]

    def __post_init__(self) -> None:
        """Refuse an input without pixels and a classifier without fields.

        Raises:
            ValueError: The input size is not positive, or the classifier names no field.
        """
        if self.input_size <= 0:
            problem = f"a model reads at least one pixel, not an input size of {self.input_size}"
            raise ValueError(problem)
        if not self.fields:
            problem = "a classifier names at least one field"
            raise ValueError(problem)


@dataclass(frozen=True, slots=True)
# pylint: disable-next=too-many-instance-attributes  # Step 1 of UC-29 names each setting.
class TrainingSettings:
    """The settings of one training run that the worker needs, as step 1 of UC-29 names them.

    A run starts from the base model among the sheet's weights or from an architecture that PACHA
    ships, never both (D-848). Its learning rate climbs over 3 epochs to its top and falls along
    a half cosine (D-822), and early stopping waits ``patience`` epochs once the rate falls below
    half its top (D-821, D-923).

    Attributes:
        checkpoint: The run's single rolling checkpoint, which the worker overwrites after each
            epoch and reads to continue the run (D-119, D-821).
        model_folder: The folder that receives the trained model's weights and its ONNX export.
        max_epochs: «Épocas», the most epochs the run may train.
        learning_rate: The top of the learning rate's schedule.
        batch_size: The crops of one step of training.
        seed: The seed of the run's order of crops, so that a retry trains as the run would have.
        patience: «Parar tras … épocas sin mejora».
        architecture: The architecture of a run from scratch, such as EfficientNetV2; None for
            a run from a base model.
        model_size: The size of a run from scratch, such as S; None for a run from a base model.
        continued_from: The checkpoint of the run that this run continues as a new run, whose
            best weights and best loss it keeps (UC-29 V4, D-923); None otherwise.
    """

    checkpoint: Path
    model_folder: Path
    max_epochs: int
    learning_rate: float
    batch_size: int
    seed: int
    patience: int = DEFAULT_PATIENCE
    architecture: str | None = None
    model_size: str | None = None
    continued_from: Path | None = None

    def __post_init__(self) -> None:
        """Refuse settings that no run can train with, as UC-29 E1 refuses them.

        Raises:
            ValueError: A count is not positive, the learning rate is no positive number, the
                seed is negative, or the architecture comes without its size or the size
                without its architecture.
        """
        counts = {
            "epochs": self.max_epochs,
            "batch size": self.batch_size,
            "patience": self.patience,
        }
        for name, count in counts.items():
            if count < 1:
                problem = f"a run's {name} is at least 1, not {count}"
                raise ValueError(problem)
        if self.seed < 0:
            # NumPy draws the order of each epoch from the seed, and its generator takes
            # numbers from 0 upward only.
            problem = f"a run's seed is 0 or more, not {self.seed}"
            raise ValueError(problem)
        if not (math.isfinite(self.learning_rate) and self.learning_rate > 0):
            problem = f"a run learns at a positive rate, not at {self.learning_rate}"
            raise ValueError(problem)
        if (self.architecture is None) != (self.model_size is None):
            problem = (
                "a run from scratch names its architecture and its size, and no other run does"
            )
            raise ValueError(problem)


class CropRole(StrEnum):
    """What a job does with one crop of its sheet.

    A run trains on the stations of groups 3 to 5 and measures its validation loss on those of
    group 2, which it never trains on (D-819). An evaluation scores its crops.
    """

    TRAIN = "train"
    VALIDATE = "validate"
    SCORE = "score"


@dataclass(frozen=True, slots=True)
class Crop:
    """One box of a medium that a classifier's job reads, cut when the job reads it (S6 of D-1061).

    Attributes:
        crop: The box, which a prediction names (D-829).
        medium: The path of the medium that holds the box.
        box: The rectangle relative to the medium.
        role: Whether the job trains on the crop, validates on it or scores it.
        answers: For a crop to train or validate on, the people's answer for each learned field,
            as its position among that field's categories, or None where the crop has no answer
            for the field. A crop to score carries none, since the core keeps the answers.
    """

    crop: BoundingBoxId
    medium: Path
    box: Box
    role: CropRole
    answers: tuple[int | None, ...] = ()


@dataclass(frozen=True, slots=True)
class RunSettings:
    """The settings that the worker needs to run one job's model.

    A model's input size is a run setting, so two sizes of one model are two models (D-818).

    Attributes:
        input_size: The side, in pixels, of the square image that the model reads, such as 640.
        lowest_score: The lowest score of a box that the worker returns, between 0 and 1.
        fields: The fields that a classifier names, in the order of its outputs; none for a
            detector.
        training: The settings of a training run; None for a job that trains nothing.
        resume_after: The last medium that an evaluation scored, after which its retry continues
            (D-828); None for a job that starts at its first medium. An inference retry lists the
            media that its journal lacks instead (UR7 of docs/design/models-and-datasets.md).
        brighter_copy: Whether the detector and the classifiers read a brighter copy of each
            photo and read frame, which an annotator may ask for when recomputing the proposals
            of a night sequence (UC-02 V16).
        frame_stride: The organisation's stride, the frames from one read frame of a clip to the
            next; None while a coordinator set none, which gives one read frame a second (D-252).
    """

    input_size: int
    lowest_score: float = LOWEST_KEPT_SCORE
    fields: tuple[LearnedField, ...] = ()
    training: TrainingSettings | None = None
    resume_after: Path | None = None
    brighter_copy: bool = False
    frame_stride: int | None = None

    def __post_init__(self) -> None:
        """Refuse an input without pixels, a score outside 0 to 1 and a stride below one frame.

        Raises:
            ValueError: The input size is not positive, the lowest score lies outside 0 to 1, or
                the stride is below 1.
        """
        if self.input_size <= 0:
            problem = f"a model reads at least one pixel, not an input size of {self.input_size}"
            raise ValueError(problem)
        if not 0.0 <= self.lowest_score <= 1.0:
            problem = f"a score lies between 0 and 1, not at {self.lowest_score}"
            raise ValueError(problem)
        # A stride of no frames would never reach the end of a clip.
        if self.frame_stride is not None and self.frame_stride < 1:
            problem = f"a stride is at least one frame, not {self.frame_stride}"
            raise ValueError(problem)


CLIP_SUFFIXES: Final = frozenset(
    {".3gp", ".avi", ".m2ts", ".m4v", ".mkv", ".mov", ".mp4", ".mts", ".webm", ".wmv"}
)
"""The extensions that name a clip, the same set that Media reads with PyAV (MR8).

Media's own table cannot be imported here, since the worker loads this module and no database
code (D-1058).
"""


def is_clip(medium: Path) -> bool:
    """Tell whether a medium's file is a clip.

    The detector reads a clip at its read frames, and the filling model frame by frame.

    Args:
        medium: The medium's path.

    Returns:
        True for a clip, False for a photo.
    """
    return medium.suffix.lower() in CLIP_SUFFIXES


@dataclass(frozen=True, slots=True)
class SheetFrame:
    """One frame of a job's media: a photo, or the moment of a clip.

    Attributes:
        medium: The path of the medium that holds the frame.
        instant: How far into a clip the frame lies; None for a photo.
    """

    medium: Path
    instant: dt.timedelta | None = None


@dataclass(frozen=True, slots=True)
class KnownBox:
    """A box that a person placed or the detector proposed, from which the filling model works.

    Attributes:
        frame: The frame that holds the box.
        box: The rectangle relative to the medium.
        follow: Whether the model follows the animal outward from this box until it loses it: back
            from the first known box, or forward from the last one. A box that another known box
            bounds on that side sets it False, so the model fills nothing beyond that box
            (UC-02 V14.2).
    """

    frame: SheetFrame
    box: Box
    follow: bool = False


@dataclass(frozen=True, slots=True)
# pylint: disable-next=too-many-instance-attributes  # One sheet lists all that a job reads (D-1058).
class JobSheet:
    """The list of everything that one job of the models worker needs.

    The sheet names the job's kind, the run or model that the job serves, the weights, the paths of
    the media, the settings and, for a classifier, the crops with their labels. The worker reads the
    media files and never opens a database (D-1058, S6 of D-1061).

    A sheet of a detector may list classifiers that name the animals in its boxes. The weights
    then hold the detector's ONNX file first and one ONNX file for each classifier, in the order
    of ``classifiers``.

    A sheet of FillTrack lists the media of one sequence in the camera's order and, in ``known``,
    the boxes in time order that the filling model starts from and ends at.
    """

    kind: JobKind
    subject: str
    weights: tuple[Path, ...]
    media_paths: tuple[Path, ...]
    settings: RunSettings
    crops: tuple[Crop, ...] = ()
    known: tuple[KnownBox, ...] = ()
    classifiers: tuple[BoxClassifier, ...] = ()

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

    def with_crops(self, crops: list[Crop]) -> Self:
        """Give this sheet with the crops of a classifier's job, the labels that D-1058 lists.

        Args:
            crops: The crops to train on, validate on or score.

        Returns:
            A sheet equal to this one but for its crops.
        """
        return replace(self, crops=tuple(crops))

    def with_classifiers(self, classifiers: list[tuple[Path, BoxClassifier]]) -> Self:
        """Give this sheet with the classifiers that name the animals in its detector's boxes.

        Each classifier comes with its weights, which this method puts after the sheet's own, so
        the two lists cannot fall out of step (UC-33 V1).

        Args:
            classifiers: Each classifier's ONNX file with what the worker needs to run it, in the
                order that the rankings of the result number them.

        Returns:
            A sheet equal to this one, with the classifiers after those it already lists and
            their weights after its own weights.
        """
        return replace(
            self,
            weights=(*self.weights, *(weights for weights, _ in classifiers)),
            classifiers=(*self.classifiers, *(classifier for _, classifier in classifiers)),
        )

    def with_frame_stride(self, stride: int | None) -> Self:
        """Give this sheet with the organisation's stride, by which the worker reads its clips.

        Args:
            stride: The frames from one read frame to the next, or None for one frame a second.

        Returns:
            A sheet equal to this one but for its stride.

        Raises:
            ValueError: The stride is below one frame.
        """
        return replace(self, settings=replace(self.settings, frame_stride=stride))

    def with_known(self, known: list[KnownBox]) -> Self:
        """Give this sheet with the boxes that the filling model starts from and ends at.

        Args:
            known: The boxes of one animal's track in time order, at least one.

        Returns:
            A sheet equal to this one but for its known boxes.

        Raises:
            ValueError: No box is given, since the model has nothing to follow.
        """
        if not known:
            problem = "a sheet of FillTrack starts from at least one box"
            raise ValueError(problem)
        return replace(self, known=tuple(known))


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


class RankedCategory(FrozenModel):
    """One category that a classifier gave a crop, with the model's probability.

    Attributes:
        category: The category as the model names it.
        probability: The model's probability for the category, between 0 and 1.
    """

    category: str
    probability: float


class BoxRanking(FrozenModel):
    """The categories that one classifier of a sheet gave one box, for one of its fields.

    Attributes:
        classifier: The classifier's position among the sheet's classifiers, so that the guesses
            of the comparison model stay apart from those of the current model (UC-33 main.2).
        field: The observation field.
        categories: The most probable categories of the field with their probabilities, the most
            probable first (D-130, D-1114).
    """

    classifier: int
    field: ObservationFieldId
    categories: tuple[RankedCategory, ...]


class DetectedBox(FrozenModel):
    """One box that a detector found in a photo or in one read frame of a clip.

    Attributes:
        box: The rectangle relative to the medium, each value between 0 and 1.
        category: The position of the box's category in the model's own list of categories, such
            as 0 for «animal» in MegaDetector.
        score: The model's confidence in the box, between the sheet's lowest score and 1.
        rankings: What the sheet's classifiers that read the box's category gave it, one ranking
            for each classifier and field; none for a box that no classifier reads.
        instant: How far into a clip the box's read frame lies; None for a box of a photo.
    """

    box: Box
    category: int
    score: float
    rankings: tuple[BoxRanking, ...] = ()
    instant: dt.timedelta | None = None


class Detected(FrozenModel):
    """Gives the boxes that the job's detector found in one medium, best score first.

    A clip gives one message with the boxes of all its read frames. A box carries the rankings of
    its classifiers, so one line holds a medium's whole result. A journal of results therefore
    never keeps a box without its rankings, and a retry sends again each medium that the journal
    lacks (UC-33 E10).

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


class Filled(FrozenModel):
    """Gives one box that the filling model found on one frame of a track.

    Attributes:
        message: The name that tells this message from the others on the pipe.
        subject: The subject of the job sheet.
        medium: The path of the medium, as the job sheet gave it.
        instant: How far into a clip the frame lies; None for a photo.
        box: The rectangle relative to the medium.
        score: The model's confidence in the box, between the sheet's lowest score and 1.
    """

    message: Literal["filled"] = "filled"
    subject: str
    medium: Path
    instant: dt.timedelta | None
    box: Box
    score: float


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


class FieldMetricFigures(FrozenModel):
    """The validation figures of one learned field, as a FieldMetric (C116) keeps them.

    Each category's figures are the kernel's CategoryMetricFigure, which the core reads for a
    CategoryMetric (C15). Its precision is None when the model gave the category no crop; its
    recall and its F1 are None when no validation crop has the category, and the F1 is 0 when
    the model named no crop of the category right.

    Attributes:
        field: The observation field.
        validation_accuracy: The share of the validation crops with an answer that the model
            named right; None when no validation crop has an answer for the field.
        macro_f1: The mean F1 of the field's categories that the validation crops hold; None
            when they hold none.
        categories: The figures of each category, in the model's order.
    """

    field: ObservationFieldId
    validation_accuracy: float | None
    macro_f1: float | None
    categories: tuple[CategoryMetricFigure, ...]


class Checkpointed(FrozenModel):
    """Tells that a training run finished an epoch and its rolling checkpoint holds that epoch.

    The core shows the run's progress from it, such as the validation macro F1 so far (UC-30 E1),
    and a crash after it is no longer a crash in a row with no epoch completed (UC-29 E19).

    Attributes:
        message: The name that tells this message from the others on the pipe.
        subject: The subject of the job sheet.
        epoch: The epoch finished, counted from 1.
        learning_rate: The rate the epoch trained at, which UC-30 draws per epoch (D-822).
        training_loss: The mean loss over the epoch's training crops.
        validation_loss: The mean loss on the validation crops; None for a run without them.
        best_epoch: The epoch with the lowest validation loss so far; None without validation.
        epochs_without_improvement: The epochs counted toward early stopping (D-923).
        figures: The epoch's validation figures of each learned field, which UC-30 shows per
            epoch; none for a run without validation.
    """

    message: Literal["checkpointed"] = "checkpointed"
    subject: str
    epoch: int
    learning_rate: float
    training_loss: float
    validation_loss: float | None
    best_epoch: int | None
    epochs_without_improvement: int
    figures: tuple[FieldMetricFigures, ...]


class TrainingStop(StrEnum):
    """Why a training run stopped training, which UC-30 shows (D-821)."""

    EARLY_STOPPING = "EarlyStopping"
    LAST_EPOCH = "LastEpoch"


class Trained(FrozenModel):
    """Gives the trained model of a run that finished, before the run's end.

    The model is the one of the best epoch, or of the last epoch for a run without validation
    (D-821, D-975). Its ONNX export lets every computer run it with ONNX Runtime (D-1045).

    Attributes:
        message: The name that tells this message from the others on the pipe.
        subject: The subject of the job sheet.
        weights: The PyTorch weights of the model, in the sheet's model folder.
        onnx: The ONNX export of the same model, in the same folder.
        kept_epoch: The epoch whose weights the model holds.
        last_epoch: The last epoch the run trained.
        stop: Why the run stopped training.
        figures: The validation figures of each learned field; none for a run without
            validation (D-975).
    """

    message: Literal["trained"] = "trained"
    subject: str
    weights: Path
    onnx: Path
    kept_epoch: int
    last_epoch: int
    stop: TrainingStop
    figures: tuple[FieldMetricFigures, ...]


class CropPrediction(FrozenModel):
    """The model's answer for one crop and one field, which the evaluation keeps (D-829).

    Attributes:
        crop: The box that the crop shows.
        field: The observation field.
        categories: The five most probable categories, or all of them when the field has fewer,
            the most probable first.
    """

    crop: BoundingBoxId
    field: ObservationFieldId
    categories: tuple[RankedCategory, ...]


class Scored(FrozenModel):
    """Gives the predictions of the crops of one medium, the medium's last crop scored.

    The core keeps the last medium scored, so that a retry continues after it (D-828).

    Attributes:
        message: The name that tells this message from the others on the pipe.
        subject: The subject of the job sheet.
        medium: The path of the medium, as the job sheet gave it.
        predictions: One prediction for each crop of the medium and each field.
    """

    message: Literal["scored"] = "scored"
    subject: str
    medium: Path
    predictions: tuple[CropPrediction, ...]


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
        stop_reason: The stop reason that the core records for the run, where the worker knows
            it, such as OutOfGraphicsMemory (UC-29 E20); only a failed or refused job gives one.
    """

    message: Literal["ended"] = "ended"
    subject: str
    outcome: JobOutcome
    reason: str | None = None
    stop_reason: StopReason | None = None

    @model_validator(mode="after")
    def _reason_matches_outcome(self) -> Self:
        if (self.outcome in _OUTCOMES_WITH_REASON) != (self.reason is not None):
            problem = "a failed or refused job gives its reason, and no other job gives one"
            raise ValueError(problem)
        if self.stop_reason is not None and self.reason is None:
            problem = "only a failed or refused job gives a stop reason"
            raise ValueError(problem)
        return self


type ToWorker = Annotated[RunJob | StopJob, Field(discriminator="message")]
"""A message that the core sends the worker."""

type FromWorker = Annotated[
    Detected | Filled | MediumUnread | Timed | Checkpointed | Trained | Scored | Ended,
    Field(discriminator="message"),
]
"""A message that the worker sends the core."""

TO_WORKER: Final[TypeAdapter[ToWorker]] = TypeAdapter(ToWorker)
"""Reads and writes the messages that the core sends the worker."""

FROM_WORKER: Final[TypeAdapter[FromWorker]] = TypeAdapter(FromWorker)
"""Reads and writes the messages that the worker sends the core."""
