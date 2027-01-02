"""Tests of how the classifiers of a sheet name the animals in the detector's boxes (UC-33 V1)."""

import math
from dataclasses import dataclass, field, replace
from pathlib import Path
from uuid import UUID

import numpy as np
import pytest
from PIL import Image

from pacha.models.worker_messages import (
    BoxClassifier,
    BoxRanking,
    Detected,
    DetectedBox,
    FromWorker,
    JobKind,
    JobSheet,
    LearnedField,
    MediumUnread,
    RunSettings,
)
from pacha.shared_kernel.dtos import Box
from pacha.shared_kernel.identifiers import ObservationFieldId
from pacha_worker.detection import Pixels
from pacha_worker.runners import Classifiers, runners
from pacha_worker.scoring import Classifier
from tests.support.classifiers import tiny_classifier
from tests.support.detectors import TINY_INPUT, tiny_detector

_SPECIES = ObservationFieldId(UUID("01900000-0000-7000-8000-00000000000a"))
_BEHAVIOUR = ObservationFieldId(UUID("01900000-0000-7000-8000-00000000000b"))
# Seven species, more than the five that an evaluation keeps, then two behaviours.
_SPECIES_NAMES = ("puma", "tapir", "deer", "fox", "coati", "bear", "paca")
_BEHAVIOUR_NAMES = ("resting", "walking")
_SPECIES_FIELD = LearnedField(_SPECIES, _SPECIES_NAMES)
_BEHAVIOUR_FIELD = LearnedField(_BEHAVIOUR, _BEHAVIOUR_NAMES)
_FIELDS = (_SPECIES_FIELD, _BEHAVIOUR_FIELD)
_RED_WEIGHTS = (0.0, 6.0, 1.0, 2.0, 3.0, 4.0, 5.0, 0.0, 2.0)
_BLUE_WEIGHTS = (6.0, 5.0, 4.0, 3.0, 2.0, 1.0, 0.0, 2.0, 0.0)
_WEIGHTS = (_RED_WEIGHTS, (0.0,) * len(_RED_WEIGHTS), _BLUE_WEIGHTS)


def _photo(path: Path, red: int = 255) -> Path:
    """Write a white photo with a red top left quarter and a blue bottom right one.

    The tiny detector finds one box of category 0 and one of category 1 in the red quarter, and
    one box of category 1 in the blue quarter.
    """
    pixels = np.full((TINY_INPUT, TINY_INPUT, 3), 255, dtype=np.uint8)
    half = TINY_INPUT // 2
    pixels[:half, :half] = (red, 0, 0)
    pixels[half:, half:] = (0, 0, 255)
    Image.fromarray(pixels).save(path, format="PNG")
    return path


def _detector_sheet(folder: Path, media: list[Path], kind: JobKind = JobKind.INFERENCE) -> JobSheet:
    """Give a sheet with the tiny detector alone."""
    return JobSheet.create(
        kind,
        "run-1",
        [tiny_detector(folder / "detector.onnx")],
        media,
        RunSettings(input_size=TINY_INPUT),
    )


def _sheet(
    folder: Path,
    media: list[Path],
    read: tuple[int, ...] = (0,),
    kind: JobKind = JobKind.INFERENCE,
) -> JobSheet:
    """Give a sheet with the tiny detector and a tiny classifier of both fields."""
    model = tiny_classifier(folder / "classifier.onnx", _WEIGHTS, 8)
    classifier = BoxClassifier(8, _FIELDS, read)
    return _detector_sheet(folder, media, kind).with_classifiers([(model, classifier)])


def _run(sheet: JobSheet) -> list[FromWorker | None]:
    return list(runners()[sheet.kind](sheet))


def _detected(message: FromWorker | None) -> Detected:
    assert isinstance(message, Detected)
    return message


def _named(box: DetectedBox) -> list[tuple[int, ObservationFieldId, set[str]]]:
    """Give the classifier, the field and the categories of each ranking of a box."""
    return [
        (each.classifier, each.field, {ranked.category for ranked in each.categories})
        for each in box.rankings
    ]


def _softmax(logits: list[float]) -> list[float]:
    exponentials = [math.exp(logit) for logit in logits]
    return [each / sum(exponentials) for each in exponentials]


def _expected(weights: tuple[float, ...], value: float = 1.0) -> list[list[tuple[str, float]]]:
    """Give each field's ranking of a crop of one pure colour, at the colour's value from 0 to 1."""
    found = []
    start = 0
    for learned in _FIELDS:
        logits = [value * each for each in weights[start : start + len(learned.categories)]]
        start += len(learned.categories)
        pairs = zip(learned.categories, _softmax(logits), strict=True)
        found.append(sorted(pairs, key=lambda pair: -pair[1]))
    return found


def _assert_ranks(
    rankings: tuple[BoxRanking, ...], expected: list[list[tuple[str, float]]]
) -> None:
    assert [each.field for each in rankings] == [_SPECIES, _BEHAVIOUR]
    for ranking, pairs in zip(rankings, expected, strict=True):
        assert [each.category for each in ranking.categories] == [name for name, _ in pairs]
        assert [each.probability for each in ranking.categories] == pytest.approx(
            [probability for _, probability in pairs], rel=1e-5
        )


@pytest.mark.parametrize("kind", [JobKind.INFERENCE, JobKind.RECOMPUTE, JobKind.RESUME])
def test_each_box_of_a_named_category_gets_the_ranking_of_each_field_from_its_own_crop(
    tmp_path: Path, kind: JobKind
) -> None:
    sheet = _sheet(tmp_path, [_photo(tmp_path / "a.png")], read=(1,), kind=kind)

    (message,) = _run(sheet)

    first, blue, red = _detected(message).boxes
    # The rectangles of the tiny detector's candidates, as shares of its input of 32. Its scores
    # are their weights of 0.9, 0.5 and 0.3 times the photo's mean brightness of two thirds.
    upper = Box(bbox_x=0.125, bbox_y=0.125, bbox_width=0.25, bbox_height=0.25)
    lower = Box(bbox_x=0.59375, bbox_y=0.53125, bbox_width=0.3125, bbox_height=0.1875)
    assert [first.box, blue.box, red.box] == [upper, lower, upper]
    assert [first.score, blue.score, red.score] == pytest.approx([0.6, 1 / 3, 0.2])
    assert (first.category, first.rankings) == (0, ())
    assert (blue.category, red.category) == (1, 1)
    _assert_ranks(blue.rankings, _expected(_BLUE_WEIGHTS))
    _assert_ranks(red.rankings, _expected(_RED_WEIGHTS))


def test_a_box_gets_the_20_most_probable_categories_of_a_field_that_has_more(
    tmp_path: Path,
) -> None:
    names = tuple(f"species-{number}" for number in range(25))
    # Each category of the red crop is more probable than the one before it.
    red = tuple(number / 10 for number in range(25))
    model = tiny_classifier(tmp_path / "many.onnx", (red, (0.0,) * 25, (0.0,) * 25), 8)
    sheet = _detector_sheet(tmp_path, [_photo(tmp_path / "a.png")]).with_classifiers(
        [(model, BoxClassifier(8, (LearnedField(_SPECIES, names),), (0,)))]
    )

    (message,) = _run(sheet)

    (ranking,) = _detected(message).boxes[0].rankings
    assert [each.category for each in ranking.categories] == list(reversed(names[5:]))


def test_each_classifier_ranks_its_own_fields_on_its_own_boxes_at_its_own_input_size(
    tmp_path: Path,
) -> None:
    columns = len(_SPECIES_NAMES)
    species = tiny_classifier(tmp_path / "species.onnx", [row[:columns] for row in _WEIGHTS], 8)
    behaviour = tiny_classifier(
        tmp_path / "behaviour.onnx", [row[columns:] for row in _WEIGHTS], 16
    )
    sheet = _detector_sheet(tmp_path, [_photo(tmp_path / "a.png")]).with_classifiers(
        [
            (species, BoxClassifier(8, (_SPECIES_FIELD,), (0,))),
            (behaviour, BoxClassifier(16, (_BEHAVIOUR_FIELD,), (0, 1))),
        ]
    )

    (message,) = _run(sheet)

    first, blue, red = _detected(message).boxes
    by_species = (0, _SPECIES, set(_SPECIES_NAMES))
    by_behaviour = (1, _BEHAVIOUR, set(_BEHAVIOUR_NAMES))
    assert [_named(each) for each in (first, blue, red)] == [
        [by_species, by_behaviour],
        [by_behaviour],
        [by_behaviour],
    ]


def test_a_classifier_reads_the_brighter_copy_that_the_detector_reads(tmp_path: Path) -> None:
    photo = _photo(tmp_path / "a.png", red=100)
    sheet = _sheet(tmp_path, [photo], kind=JobKind.RECOMPUTE)
    brighter = replace(sheet, settings=replace(sheet.settings, brighter_copy=True))

    (message,) = _run(brighter)

    first = _detected(message).boxes[0]
    _assert_ranks(first.rankings, _expected(_RED_WEIGHTS, value=200 / 255))


def test_an_unreadable_medium_is_reported_and_the_next_one_is_named(tmp_path: Path) -> None:
    missing = tmp_path / "missing.jpg"
    sheet = _sheet(tmp_path, [missing, _photo(tmp_path / "a.png")])

    unread, detected = _run(sheet)

    assert isinstance(unread, MediumUnread)
    assert unread.medium == missing
    assert _detected(detected).boxes[0].rankings


@pytest.mark.parametrize("spare", [-1, 1])
def test_a_sheet_needs_one_onnx_file_for_each_classifier_after_the_detector(
    tmp_path: Path, spare: int
) -> None:
    sheet = _sheet(tmp_path, [_photo(tmp_path / "a.png")])
    weights = sheet.weights[:-1] if spare < 0 else (*sheet.weights, tmp_path / "extra.onnx")

    with pytest.raises(ValueError, match="one ONNX file for its model and one for each"):
        _run(replace(sheet, weights=weights))


@dataclass
class _Loader:
    """Counts each load of a classifier by its weights file."""

    loads: list[str] = field(default_factory=list)

    def __call__(self, weights: Path) -> Classifier:
        self.loads.append(weights.name)
        return _Silent()


class _Silent:
    """A classifier that no test runs."""

    def outputs(self, crops: Pixels) -> Pixels:
        return crops


def test_four_classifiers_stay_loaded_and_the_oldest_of_five_leaves() -> None:
    loader = _Loader()
    classifiers = Classifiers(load=loader)

    for name in ("a", "b", "c", "d", "a", "e", "a"):
        sheet = JobSheet.create(
            JobKind.INFERENCE, "run-1", [Path("d.onnx")], [], RunSettings(input_size=8)
        )
        classifiers.of(
            sheet.with_classifiers([(Path(f"{name}.onnx"), BoxClassifier(8, _FIELDS, (0,)))])
        )

    assert loader.loads == ["a.onnx", "b.onnx", "c.onnx", "d.onnx", "e.onnx", "a.onnx"]
