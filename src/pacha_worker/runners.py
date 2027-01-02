"""The runners of the job kinds that this worker runs, each one medium, frame or batch per step.

A sheet of Recompute, Inference or CheckPhoto finds the boxes of each of its media and names them
with the sheet's classifiers (pacha_worker.naming). A clip gives the boxes of its read frames, one
frame per step (pacha_worker.clip_frames). A sheet of Timing measures how long its model takes on
its photos. A sheet of Training trains a classifier with PyTorch from the training pack, and a
sheet of Evaluation scores its media with ONNX Runtime. A sheet of Resume continues a training run
from its checkpoint, an evaluation after its last medium scored, or an inference run over the media
that its sheet still lists. A sheet of FillTrack follows an animal from the boxes that a person
placed and fills the track between them with the filling model (pacha_worker.filling). The function
runners gives each kind its runner, so the task that adds a kind adds a runner and one line (C13 of
D-1066).
"""

import time
from collections.abc import Callable, Mapping
from contextlib import closing
from dataclasses import dataclass, field
from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING, Final, Protocol

import av
from PIL import Image

from pacha.models.worker_messages import (
    Detected,
    DetectedBox,
    JobKind,
    JobSheet,
    MediumUnread,
    Timed,
    is_clip,
)
from pacha.shared_kernel.enumerations import StopReason
from pacha_worker.clip_frames import read_frames
from pacha_worker.detection import (
    UNREADABLE,
    OnnxDetector,
    brighten,
    onnx_file,
    onnx_files,
    open_photo,
    usable_cores,
)
from pacha_worker.filling import Fill, Trackers
from pacha_worker.naming import LoadedClassifier, name_boxes
from pacha_worker.pack import InstalledPack, TrainingPack, TrainingPackError
from pacha_worker.scheduler import JobError, Runner, Steps
from pacha_worker.scoring import Classifier, ClassifierLoader, OnnxClassifier, Scoring

if TYPE_CHECKING:
    # The types only: the module imports PyTorch, which loads once the training pack has.
    from pacha_worker.training import Architecture

_MEDIA_PER_TIMING: Final = 1000
_SECONDS_PER_MINUTE: Final = 60
_DETECTORS_KEPT: Final = 2
"""The detectors kept loaded: a long run's and a quick job's, which may use another model."""

_CLASSIFIERS_KEPT: Final = 4
"""The classifiers kept loaded: the current species model, the comparison model, the model of
another field and one more, which a quick job may use."""


def _kept_or_loaded[Key, Model](
    kept: dict[Key, Model], key: Key, load: Callable[[], Model], most: int
) -> Model:
    """Give the kept model of a key, loading it first and dropping the oldest when full."""
    if key not in kept:
        if len(kept) >= most:
            del kept[next(iter(kept))]
        kept[key] = load()
    return kept[key]


class Detector(Protocol):
    """A loaded detector that finds the boxes of one photo, as OnnxDetector does."""

    def detect(self, photo: Image.Image, lowest_score: float) -> tuple[DetectedBox, ...]:
        """Find the boxes of one photo at or above the lowest score."""


type DetectorLoader = Callable[[Path, int], Detector]
"""Loads a detector from its weights for an input of the given side."""


@dataclass(slots=True)
class Detectors:
    """The detectors that the worker keeps loaded, so a quick job finds its model ready.

    Loading a detector reads its whole weights file, while the next sequence that an annotator
    opens should show within a second (QA-6). The oldest detector leaves first.

    Attributes:
        load: Loads a detector that is not kept yet.
    """

    load: DetectorLoader = OnnxDetector
    _kept: dict[tuple[Path, int], Detector] = field(default_factory=dict)

    def of(self, sheet: JobSheet) -> Detector:
        """Give the detector of a job sheet, loading it unless it is kept.

        Args:
            sheet: A sheet whose weights onnx_files accepts.

        Returns:
            The loaded detector.

        Raises:
            ValueError: The weights hold another number of ONNX files than the sheet's models.
        """
        key = (onnx_file(sheet), sheet.settings.input_size)
        return _kept_or_loaded(self._kept, key, partial(self.load, *key), _DETECTORS_KEPT)


@dataclass(slots=True)
class Classifiers:
    """The classifiers that the worker keeps loaded, so a quick job finds its models ready.

    Loading a classifier reads its whole weights file, while the boxes of the next sequence that
    an annotator opens should show within a second (QA-6). The oldest classifier leaves first.

    Attributes:
        load: Loads a classifier that is not kept yet.
    """

    load: ClassifierLoader = OnnxClassifier
    _kept: dict[Path, Classifier] = field(default_factory=dict)

    def of(self, sheet: JobSheet) -> tuple[LoadedClassifier, ...]:
        """Give the classifiers of a job sheet in its order, loading those not kept.

        Args:
            sheet: A sheet whose weights onnx_files accepts.

        Returns:
            Each classifier of the sheet with its loaded model.

        Raises:
            ValueError: The weights hold another number of ONNX files than the sheet's models.
        """
        return tuple(
            LoadedClassifier(
                settings,
                _kept_or_loaded(self._kept, path, partial(self.load, path), _CLASSIFIERS_KEPT),
            )
            for settings, path in zip(sheet.classifiers, onnx_files(sheet)[1:], strict=True)
        )


@dataclass(frozen=True, slots=True)
class Detection:
    """Finds the boxes of each medium of a job sheet, names them and reports them medium by medium.

    Attributes:
        detectors: The detectors kept loaded.
        classifiers: The classifiers kept loaded.
    """

    detectors: Detectors
    classifiers: Classifiers = field(default_factory=Classifiers)

    def __call__(self, sheet: JobSheet) -> Steps:
        """Run the sheet's detector on each of its media and its classifiers on the boxes.

        A clip takes one step for each of its read frames, and reports the boxes of all of them
        at its end.

        Args:
            sheet: The job sheet.

        Yields:
            The boxes of each medium with their rankings, or why the medium could not be read,
            and None after each read frame of a clip.
        """
        detector = self.detectors.of(sheet)
        classifiers = self.classifiers.of(sheet)
        find = partial(_boxes_in, sheet, detector, classifiers)
        for medium in sheet.media_paths:
            if is_clip(medium):
                yield from _clip_steps(sheet, medium, find)
                continue
            try:
                photo = open_photo(medium)
            except UNREADABLE as error:
                yield MediumUnread(subject=sheet.subject, medium=medium, reason=str(error))
                continue
            yield Detected(subject=sheet.subject, medium=medium, boxes=find(photo))


def _boxes_in(
    sheet: JobSheet,
    detector: Detector,
    classifiers: tuple[LoadedClassifier, ...],
    picture: Image.Image,
) -> tuple[DetectedBox, ...]:
    """Find and name the boxes of one picture, a photo or a read frame of a clip."""
    # The copy is made in memory for this job, so the stored medium never changes (UC-02 V16).
    # The classifiers read it too, because a recompute records one input for all of its proposals
    # (UC-02 V16.2).
    seen = brighten(picture) if sheet.settings.brighter_copy else picture
    boxes = detector.detect(seen, sheet.settings.lowest_score)
    return name_boxes(seen, boxes, classifiers)


def _clip_steps(
    sheet: JobSheet, clip: Path, find: Callable[[Image.Image], tuple[DetectedBox, ...]]
) -> Steps:
    """Find the boxes of each read frame of a clip, one step each, and report them together.

    A step for each frame lets a stop or a quick job wait for one frame at most (S7 of D-1061).
    The clip ends in one message, so the journal of a run keeps a clip whole or not at all.
    """
    boxes: list[DetectedBox] = []
    try:
        with closing(read_frames(clip, sheet.settings.frame_stride)) as frames:
            for read in frames:
                boxes.extend(
                    found.model_copy(update={"instant": read.instant})
                    for found in find(read.picture)
                )
                yield None
    except av.FFmpegError as error:
        yield MediumUnread(subject=sheet.subject, medium=clip, reason=str(error))
        return
    best_first = tuple(sorted(boxes, key=lambda found: -found.score))
    yield Detected(subject=sheet.subject, medium=clip, boxes=best_first)


@dataclass(frozen=True, slots=True)
class Timing:
    """Measures how long a job sheet's detector takes on its media, reading the photos included.

    Attributes:
        detectors: The detectors kept loaded; loading one counts for nothing in the timing.
        clock: Gives seconds on a clock that only moves forward.
    """

    detectors: Detectors
    clock: Callable[[], float] = time.perf_counter

    def __call__(self, sheet: JobSheet) -> Steps:
        """Run the sheet's detector on each of its media and give the time of 1,000 media.

        Args:
            sheet: The job sheet, whose media are the fixed sample of the timing.

        Yields:
            None for each medium read, why a medium could not be read, and finally the timing.

        Raises:
            ValueError: No medium of the sample could be read, so nothing was measured.
        """
        detector = self.detectors.of(sheet)
        seconds, measured = 0.0, 0
        for medium in sheet.media_paths:
            started = self.clock()
            try:
                photo = open_photo(medium)
            except UNREADABLE as error:
                yield MediumUnread(subject=sheet.subject, medium=medium, reason=str(error))
                continue
            detector.detect(photo, sheet.settings.lowest_score)
            seconds += self.clock() - started
            measured += 1
            yield None
        if measured == 0:
            problem = "no medium of the timing's sample could be read"
            raise ValueError(problem)
        minutes = seconds / measured * _MEDIA_PER_TIMING / _SECONDS_PER_MINUTE
        yield Timed(subject=sheet.subject, minutes_per_1000_media=minutes)


@dataclass(frozen=True, slots=True)
class Training:
    """Trains a run from its sheet once the training pack has loaded PyTorch (S5 of D-1061).

    Attributes:
        pack: Makes PyTorch importable, or says that this computer lacks the pack.
        architectures: The architectures that PACHA ships; those of the training module when
            none are given.
        threads: The processor threads that PyTorch may use; every usable core when none.
    """

    pack: TrainingPack = field(default_factory=InstalledPack)
    architectures: Mapping[str, "Architecture"] | None = None
    threads: int | None = None

    def __call__(self, sheet: JobSheet) -> Steps:
        """Train the sheet's run, or refuse it on a computer without the training pack.

        Args:
            sheet: A sheet of kind Training, or of kind Resume for a run to continue.

        Yields:
            The steps of the training.

        Raises:
            JobError: Refused with the stop reason TrainingPackNotDownloaded, which the core
                records for the run (D-1096).
        """
        try:
            self.pack.load()
        except TrainingPackError as error:
            raise JobError(
                str(error), StopReason.TRAINING_PACK_NOT_DOWNLOADED, refused=True
            ) from error
        # The training module imports PyTorch, which only the pack provides, so it loads here,
        # after the pack, and never when the worker starts (S5 of D-1061).
        # pylint: disable-next=import-outside-toplevel  # PyTorch loads only after the pack.
        from pacha_worker import training  # noqa: PLC0415  # PyTorch loads only after the pack.

        chosen = training.ARCHITECTURES if self.architectures is None else self.architectures
        yield from training.train(sheet, chosen, self.threads or usable_cores())


@dataclass(frozen=True, slots=True)
class Resume:
    """Continues a job from where it stopped, under the subject of the run it retries.

    A sheet with training settings continues a training run from its checkpoint; any other
    continues an evaluation after its last medium scored (D-828) or scores the media that the
    sheet of an inference retry lists (UR7 of docs/design/models-and-datasets.md).

    Attributes:
        training: The runner of training.
        scoring: The runner that scores media.
    """

    training: Runner
    scoring: Runner

    def __call__(self, sheet: JobSheet) -> Steps:
        """Continue the sheet's job with the runner of its kind of work.

        Args:
            sheet: A sheet of kind Resume.

        Returns:
            The steps of the continued job.
        """
        chosen = self.scoring if sheet.settings.training is None else self.training
        return chosen(sheet)


def runners(
    detectors: Detectors | None = None,
    training: Training | None = None,
    trackers: Trackers | None = None,
) -> dict[JobKind, Runner]:
    """Give the runner of each kind of job that this worker runs.

    Args:
        detectors: The detectors to share among the runners; a fresh set when none is given.
        training: The runner of training; one that loads the installed training pack when none
            is given.
        trackers: The filling models to share; a fresh set when none is given.

    Returns:
        The runner of each kind. A sheet of a kind without a runner, PrepareModel so far, is
        refused with the kind.
    """
    shared = Detectors() if detectors is None else detectors
    detection = Detection(shared)
    trainer = Training() if training is None else training
    scoring = Scoring(detection)
    return {
        JobKind.RECOMPUTE: detection,
        JobKind.INFERENCE: detection,
        JobKind.CHECK_PHOTO: detection,
        JobKind.TIMING: Timing(shared),
        JobKind.TRAINING: trainer,
        JobKind.EVALUATION: scoring,
        JobKind.RESUME: Resume(trainer, scoring),
        JobKind.FILL_TRACK: Fill(Trackers() if trackers is None else trackers),
    }
