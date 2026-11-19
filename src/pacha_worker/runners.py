"""The runners of the job kinds that this worker runs, each one medium per step.

The worker runs detectors so far: a sheet of Recompute or Inference finds the boxes of each of its
media, and a sheet of Timing measures how long its model takes on them. The function runners
gives each kind its runner, so the task that adds a kind adds a runner and one line (C13 of
D-1066).
"""

import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final, Protocol

from PIL import Image, UnidentifiedImageError

from pacha.models.worker_messages import (
    Detected,
    DetectedBox,
    JobKind,
    JobSheet,
    MediumUnread,
    Timed,
)
from pacha_worker.detection import OnnxDetector, open_photo
from pacha_worker.scheduler import Runner, Steps

_MEDIA_PER_TIMING: Final = 1000
_SECONDS_PER_MINUTE: Final = 60
_DETECTORS_KEPT: Final = 2
"""The detectors kept loaded: a long run's and a quick job's, which may use another model."""

# Pillow raises UnidentifiedImageError for a file that is no photo and OSError for a file it
# cannot read, so either leaves that medium out and lets the job go on.
_UNREADABLE: Final = (UnidentifiedImageError, OSError)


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
            sheet: A sheet whose weights hold exactly one ONNX file.

        Returns:
            The loaded detector.

        Raises:
            ValueError: The weights hold no ONNX file, or more than one.
        """
        onnx_files = [path for path in sheet.weights if path.suffix.lower() == ".onnx"]
        if len(onnx_files) != 1:
            problem = f"a detector's job names one ONNX file among its weights, not {onnx_files}"
            raise ValueError(problem)
        key = (onnx_files[0], sheet.settings.input_size)
        if key not in self._kept:
            if len(self._kept) >= _DETECTORS_KEPT:
                del self._kept[next(iter(self._kept))]
            self._kept[key] = self.load(*key)
        return self._kept[key]


@dataclass(frozen=True, slots=True)
class Detection:
    """Finds the boxes of each medium of a job sheet and reports them medium by medium.

    Attributes:
        detectors: The detectors kept loaded.
    """

    detectors: Detectors

    def __call__(self, sheet: JobSheet) -> Steps:
        """Run the sheet's detector on each of its media.

        Args:
            sheet: The job sheet.

        Yields:
            The boxes of each medium, or why the medium could not be read.
        """
        detector = self.detectors.of(sheet)
        for medium in sheet.media_paths:
            try:
                photo = open_photo(medium)
            except _UNREADABLE as error:
                yield MediumUnread(subject=sheet.subject, medium=medium, reason=str(error))
                continue
            boxes = detector.detect(photo, sheet.settings.lowest_score)
            yield Detected(subject=sheet.subject, medium=medium, boxes=boxes)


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
            except _UNREADABLE as error:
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


def runners(detectors: Detectors | None = None) -> dict[JobKind, Runner]:
    """Give the runner of each kind of job that this worker runs.

    Args:
        detectors: The detectors to share among the runners; a fresh set when none is given.

    Returns:
        The runner of each kind. A sheet of a kind without a runner is refused with the kind.
    """
    shared = Detectors() if detectors is None else detectors
    detection = Detection(shared)
    return {
        JobKind.RECOMPUTE: detection,
        JobKind.INFERENCE: detection,
        JobKind.TIMING: Timing(shared),
    }
