"""Tests of the scoring of an evaluation, and of its retry after the last medium scored."""

from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Final
from uuid import UUID

import numpy as np
import pytest

from pacha.models.worker_messages import (
    Crop,
    CropRole,
    Detected,
    Ended,
    JobKind,
    JobOutcome,
    JobSheet,
    LearnedField,
    MediumUnread,
    RunSettings,
    Scored,
)
from pacha.shared_kernel.identifiers import BoundingBoxId, ObservationFieldId
from pacha_worker.detection import Pixels
from pacha_worker.runners import Resume
from pacha_worker.scheduler import Scheduler, Steps
from pacha_worker.scoring import Classifier, Scoring
from tests.support.training import CROP_INPUT, SPECIES, Photos, trainer

SIX: Final = LearnedField(
    field=ObservationFieldId(UUID(int=3)),
    categories=("Tapir", "Puma", "Oso", "Venado", "Zorro", "Conejo"),
)
"""An invented field of six categories, one more than a prediction keeps."""

LOGITS: Final = (1.0, 6.0, 2.0, 5.0, 3.0, 4.0)
"""The outputs that the fake classifier gives every crop: Puma first, Tapir last."""


@dataclass
class _Classifier:
    """Gives every crop the same outputs and counts the crops of each call."""

    width: int = len(LOGITS)
    calls: list[int] = field(default_factory=list)

    def outputs(self, crops: Pixels) -> Pixels:
        self.calls.append(len(crops))
        row = np.asarray(LOGITS[: self.width], dtype=np.float32)
        return np.tile(row, (len(crops), 1))


@dataclass
class _Loader:
    """Loads the fake classifier and remembers each weights file."""

    classifier: _Classifier = field(default_factory=_Classifier)
    loaded: list[Path] = field(default_factory=list)

    def __call__(self, weights: Path) -> Classifier:
        self.loaded.append(weights)
        return self.classifier


@dataclass
class _Detection:
    """Stands in for detection and lists the media it was asked to read."""

    media: list[Path] = field(default_factory=list)

    def __call__(self, sheet: JobSheet) -> Steps:
        return self._steps(sheet)

    def _steps(self, sheet: JobSheet) -> Steps:
        for medium in sheet.media_paths:
            self.media.append(medium)
            yield Detected(subject=sheet.subject, medium=medium, boxes=())


def _sheet(
    photos: Photos,
    kind: JobKind = JobKind.EVALUATION,
    after: int | None = None,
    crops_per_medium: tuple[int, ...] = (1, 2, 1),
) -> JobSheet:
    crops: list[Crop] = []
    for count in crops_per_medium:
        first = photos.crop(None, CropRole.SCORE)
        # The other crops of a medium are further boxes of the same photo.
        crops.append(first)
        crops.extend(
            replace(first, crop=BoundingBoxId(UUID(int=1000 + len(crops) + extra)))
            for extra in range(1, count)
        )
    media = list(dict.fromkeys(crop.medium for crop in crops))
    settings = RunSettings(
        input_size=CROP_INPUT,
        fields=(SIX,),
        resume_after=None if after is None else media[after],
    )
    sheet = JobSheet.create(kind, "evaluation-1", [Path("model.onnx")], media, settings)
    return sheet.with_crops(crops)


def _run(scoring: Scoring | Resume, sheet: JobSheet) -> list[object]:
    scheduler = Scheduler({sheet.kind: scoring})
    messages: list[object] = [*scheduler.order(sheet)]
    while scheduler.busy:
        messages.extend(scheduler.step())
    return messages


def test_each_medium_gives_each_crop_its_five_most_probable_categories(tmp_path: Path) -> None:
    loader = _Loader()
    sheet = _sheet(Photos(tmp_path))

    messages = _run(Scoring(_Detection(), loader), sheet)

    scored = [message for message in messages if isinstance(message, Scored)]
    assert [message.medium for message in scored] == list(sheet.media_paths)
    assert [len(message.predictions) for message in scored] == [1, 2, 1]
    prediction = scored[1].predictions[1]
    assert prediction.crop == sheet.crops[2].crop
    assert prediction.field == SIX.field
    assert [ranked.category for ranked in prediction.categories] == [
        "Puma",
        "Venado",
        "Conejo",
        "Zorro",
        "Oso",
    ]
    shares = np.exp(np.asarray(LOGITS)) / np.exp(np.asarray(LOGITS)).sum()
    assert prediction.categories[0].probability == pytest.approx(shares[1])
    assert loader.loaded == [Path("model.onnx")]
    assert loader.classifier.calls == [1, 2, 1]
    assert messages[-1] == Ended(subject="evaluation-1", outcome=JobOutcome.FINISHED)


def test_a_retry_continues_after_the_last_medium_scored(tmp_path: Path) -> None:
    scoring = Scoring(_Detection(), _Loader())
    sheet = _sheet(Photos(tmp_path), JobKind.RESUME, after=1)
    resume = Resume(trainer()[JobKind.TRAINING], scoring)

    messages = _run(resume, sheet)

    scored = [message for message in messages if isinstance(message, Scored)]
    assert [message.medium for message in scored] == [sheet.media_paths[2]]


def test_a_retry_after_a_medium_that_the_sheet_does_not_list_fails(tmp_path: Path) -> None:
    sheet = _sheet(Photos(tmp_path))
    stray = replace(sheet.settings, resume_after=tmp_path / "elsewhere.png")

    messages = _run(Scoring(_Detection(), _Loader()), replace(sheet, settings=stray))

    (end,) = messages
    assert isinstance(end, Ended)
    assert end.outcome is JobOutcome.FAILED
    assert end.reason is not None
    assert "elsewhere.png, which its sheet does not list" in end.reason


def test_an_unreadable_medium_is_reported_and_the_evaluation_goes_on(tmp_path: Path) -> None:
    sheet = _sheet(Photos(tmp_path))
    sheet.media_paths[0].write_bytes(b"no photo")

    messages = _run(Scoring(_Detection(), _Loader()), sheet)

    assert isinstance(messages[0], MediumUnread)
    assert messages[0].medium == sheet.media_paths[0]
    assert [type(message) for message in messages[1:]] == [Scored, Scored, Ended]


def test_a_detector_s_evaluation_detects_the_photos_after_the_last_one_scored(
    tmp_path: Path,
) -> None:
    detection = _Detection()
    sheet = _sheet(Photos(tmp_path), JobKind.RESUME, after=0)

    messages = _run(Scoring(detection, _Loader()), replace(sheet, crops=()))

    assert detection.media == list(sheet.media_paths[1:])
    assert [type(message) for message in messages] == [Detected, Detected, Ended]


def test_outputs_that_do_not_match_the_fields_fail_the_evaluation(tmp_path: Path) -> None:
    loader = _Loader(_Classifier(width=len(SPECIES.categories)))

    messages = _run(Scoring(_Detection(), loader), _sheet(Photos(tmp_path)))

    (end,) = messages
    assert isinstance(end, Ended)
    assert end.reason is not None
    assert "while its fields hold 6" in end.reason


def test_a_classifier_s_evaluation_without_fields_fails(tmp_path: Path) -> None:
    sheet = _sheet(Photos(tmp_path))
    bare = replace(sheet, settings=replace(sheet.settings, fields=()))

    (end,) = _run(Scoring(_Detection(), _Loader()), bare)

    assert isinstance(end, Ended)
    assert end.reason == "ValueError: a classifier's evaluation names the fields of its outputs"
