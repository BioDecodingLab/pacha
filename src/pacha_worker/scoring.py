"""The scoring of an evaluation: the model's answer for each crop or photo, medium by medium.

An evaluation that trains nothing runs on any computer, while only a computer with the training
pack trains (D-1096). The worker therefore scores with the model's ONNX export and ONNX Runtime,
which every installer carries (D-1045, C49 of D-1075), and the models that design B and the stress
tests need arrive as training sheets of their own. A classifier gives each crop its five most
probable categories (D-829); a detector gives each photo its boxes, as an inference run does. Each
medium's message names the medium, so the core keeps the last photo scored, and a retry
continues after it (D-828).
"""

from collections import defaultdict
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Protocol

import onnxruntime  # type: ignore[import-untyped]  # ONNX Runtime has no types; _Session has.

from pacha.models.worker_messages import (
    Crop,
    CropPrediction,
    CropRole,
    JobSheet,
    MediumUnread,
    Scored,
)
from pacha_worker.crops import cut_all
from pacha_worker.detection import UNREADABLE, Pixels, onnx_file, usable_cores
from pacha_worker.figures import field_slices, probabilities, ranked
from pacha_worker.scheduler import Runner, Steps


class Classifier(Protocol):
    """A loaded classifier that gives the outputs of a batch of crops, as OnnxClassifier does."""

    def outputs(self, crops: Pixels) -> Pixels:
        """Give one row of outputs per crop, the fields' categories one field after the other."""


type ClassifierLoader = Callable[[Path], Classifier]
"""Loads a classifier from its ONNX weights."""


class _Session(Protocol):
    """The part of ONNX Runtime's session that the classifier uses (C12 of D-1066)."""

    def run(self, output_names: None, input_feed: dict[str, Pixels]) -> list[Pixels]:
        """Run the model on one input and give every output."""


class OnnxClassifier:
    """A classifier loaded once from its ONNX export, as the worker writes it after training."""

    def __init__(self, weights: Path) -> None:
        """Load the classifier into an ONNX Runtime session on the processor.

        Args:
            weights: The classifier's ONNX file, whose one input takes crops of shape
                [batch, 3, size, size] with values from 0 to 1.
        """
        options = onnxruntime.SessionOptions()
        options.intra_op_num_threads = usable_cores()
        options.inter_op_num_threads = 1
        session = onnxruntime.InferenceSession(
            str(weights), sess_options=options, providers=["CPUExecutionProvider"]
        )
        self._input: str = session.get_inputs()[0].name
        self._session: _Session = session

    def outputs(self, crops: Pixels) -> Pixels:
        """Give one row of outputs per crop.

        Args:
            crops: The crops, of shape [batch, 3, size, size].

        Returns:
            The outputs, of shape [batch, categories of every field].
        """
        return self._session.run(None, {self._input: crops})[0]


@dataclass(frozen=True, slots=True)
class Scoring:
    """Scores an evaluation's media from its start, or from the medium after the last one scored.

    Attributes:
        detection: Finds the boxes of each photo, for the evaluation of a detector.
        load: Loads a classifier.
    """

    detection: Runner
    load: ClassifierLoader = OnnxClassifier

    def __call__(self, sheet: JobSheet) -> Steps:
        """Score each medium of the sheet that is still to score.

        Args:
            sheet: A sheet whose crops a classifier scores; a sheet without crops scores its
                photos with a detector.

        Yields:
            The predictions of each medium, or why the medium could not be read.

        Raises:
            ValueError: The medium to continue after is not on the sheet, the sheet names no
                field, or the model's outputs do not match the fields' categories.
        """
        remaining = sheet.media_paths[_first_to_score(sheet) :]
        if not sheet.crops:
            yield from self.detection(replace(sheet, media_paths=remaining))
            return
        if not sheet.settings.fields:
            problem = "a classifier's evaluation names the fields of its outputs"
            raise ValueError(problem)
        classifier = self.load(onnx_file(sheet))
        by_medium: defaultdict[Path, list[Crop]] = defaultdict(list)
        for crop in sheet.crops:
            if crop.role is CropRole.SCORE:
                by_medium[crop.medium].append(crop)
        for medium in remaining:
            crops = by_medium.get(medium, [])
            try:
                pixels = cut_all(crops, sheet.settings.input_size)
            except UNREADABLE as error:
                yield MediumUnread(subject=sheet.subject, medium=medium, reason=str(error))
                continue
            predictions = _predictions(sheet, crops, classifier.outputs(pixels)) if crops else ()
            yield Scored(subject=sheet.subject, medium=medium, predictions=predictions)


def _first_to_score(sheet: JobSheet) -> int:
    """Give the position of the first medium to score, the one after the last medium scored."""
    after = sheet.settings.resume_after
    if after is None:
        return 0
    if after not in sheet.media_paths:
        problem = f"the evaluation continues after {after}, which its sheet does not list"
        raise ValueError(problem)
    return sheet.media_paths.index(after) + 1


def _predictions(
    sheet: JobSheet, crops: Sequence[Crop], outputs: Pixels
) -> tuple[CropPrediction, ...]:
    """Give each crop's most probable categories for each field."""
    fields = sheet.settings.fields
    width = sum(len(learned.categories) for learned in fields)
    if outputs.shape != (len(crops), width):
        problem = f"the model gives outputs of {outputs.shape}, while its fields hold {width}"
        raise ValueError(problem)
    predictions: list[CropPrediction] = []
    for learned, part in field_slices(fields):
        shares = probabilities(outputs[:, part])
        predictions.extend(
            CropPrediction(
                crop=crop.crop,
                field=learned.field,
                categories=ranked(shares[row], learned.categories),
            )
            for row, crop in enumerate(crops)
        )
    return tuple(predictions)
