"""Tests of the reading of a detector's boxes, from the photo's letterbox to the kept boxes."""

import os
from pathlib import Path

import numpy as np
import pytest
from hypothesis import given
from hypothesis import strategies as st
from PIL import Image

from pacha.models.worker_messages import LOWEST_KEPT_SCORE, DetectedBox
from pacha.shared_kernel.dtos import Box
from pacha_worker.detection import (
    PADDING_GREY,
    Frame,
    OnnxDetector,
    boxes_from,
    letterbox,
    open_photo,
    usable_cores,
)
from tests.support.detectors import TINY_INPUT, tiny_detector, uniform_photo
from tests.support.media_samples import heic

_SQUARE = Frame(scale_x=1.0, scale_y=1.0, left=0, top=0, width=100, height=100)


def _output(*candidates: tuple[float, float, float, float, float, float]) -> np.ndarray:
    """Lay candidates of two categories out as a detector gives them: [1, 4 + 2, N]."""
    return np.array([candidates], dtype=np.float32).transpose(0, 2, 1)


def _box(x: float, y: float, width: float, height: float) -> Box:
    return Box(bbox_x=x, bbox_y=y, bbox_width=width, bbox_height=height)


def _edges(found: DetectedBox) -> list[float]:
    """Give a box's four values, which a detector's 32-bit floats carry only approximately."""
    box = found.box
    return [box.bbox_x, box.bbox_y, box.bbox_width, box.bbox_height]


def test_a_candidate_takes_its_best_category_and_its_box_relative_to_the_photo() -> None:
    output = _output((50, 40, 20, 10, 0.2, 0.7))

    boxes = boxes_from(output, _SQUARE, LOWEST_KEPT_SCORE)

    assert len(boxes) == 1
    found = boxes[0]
    assert found.category == 1
    assert found.score == pytest.approx(0.7)
    assert _edges(found) == pytest.approx([0.4, 0.35, 0.2, 0.1])


def test_a_candidate_under_the_lowest_score_drops_and_one_at_it_stays() -> None:
    output = _output((10, 10, 4, 4, 0.0499, 0.0), (80, 80, 4, 4, 0.05, 0.0))

    found = boxes_from(output, _SQUARE, 0.05)

    assert [box.box.bbox_x for box in found] == [pytest.approx(0.78)]


def test_a_box_that_overlaps_a_better_box_of_its_category_beyond_the_limit_drops() -> None:
    # Boxes of 10 by 10 shifted by 2 share 80 of 120 square pixels, an overlap of 0.67.
    output = _output((50, 50, 10, 10, 0.6, 0.0), (52, 50, 10, 10, 0.9, 0.0))

    found = boxes_from(output, _SQUARE, LOWEST_KEPT_SCORE)

    assert [box.category for box in found] == [0]
    assert [box.score for box in found] == pytest.approx([0.9])


def test_a_box_that_overlaps_at_the_limit_stays_beside_the_better_one() -> None:
    # Boxes of 10 by 20 and 10 by 9 sharing 9 by 10 overlap by 90 over 200, exactly 0.45.
    output = _output((50, 50, 10, 20, 0.9, 0.0), (50, 45.5, 10, 9, 0.8, 0.0))

    found = boxes_from(output, _SQUARE, LOWEST_KEPT_SCORE)

    assert [box.score for box in found] == pytest.approx([0.9, 0.8])


def test_overlapping_boxes_of_two_categories_both_stay_best_first() -> None:
    output = _output((50, 50, 10, 10, 0.4, 0.0), (50, 50, 10, 10, 0.0, 0.8))

    found = boxes_from(output, _SQUARE, LOWEST_KEPT_SCORE)

    assert [box.category for box in found] == [1, 0]
    assert [box.score for box in found] == pytest.approx([0.8, 0.4])


def test_a_box_beyond_the_photo_is_clipped_and_one_wholly_outside_drops() -> None:
    output = _output((95, 50, 20, 20, 0.9, 0.0), (150, 50, 20, 20, 0.8, 0.0))

    found = boxes_from(output, _SQUARE, LOWEST_KEPT_SCORE)

    assert [_edges(box) for box in found] == [pytest.approx([0.85, 0.4, 0.15, 0.2])]


@given(
    centre=st.tuples(st.floats(-50, 150, width=32), st.floats(-50, 150, width=32)),
    size=st.tuples(st.floats(1, 200, width=32), st.floats(1, 200, width=32)),
    photo=st.tuples(st.integers(1, 4000), st.integers(1, 4000)),
)
def test_every_kept_box_lies_inside_its_photo(
    centre: tuple[float, float], size: tuple[float, float], photo: tuple[int, int]
) -> None:
    width, height = photo
    frame = Frame(
        scale_x=100 / width, scale_y=100 / height, left=0, top=0, width=width, height=height
    )

    found = boxes_from(_output((*centre, *size, 0.9, 0.0)), frame, LOWEST_KEPT_SCORE)

    for kept in found:
        box = kept.box
        assert 0.0 <= box.bbox_x < box.bbox_x + box.bbox_width <= 1.0
        assert 0.0 <= box.bbox_y < box.bbox_y + box.bbox_height <= 1.0


def test_an_output_of_another_layout_fails_with_its_shape() -> None:
    with pytest.raises(ValueError, match=r"not an output of \(1, 4, 3\)"):
        boxes_from(np.zeros((1, 4, 3), dtype=np.float32), _SQUARE, LOWEST_KEPT_SCORE)


def test_an_empty_output_gives_no_box() -> None:
    assert not boxes_from(np.zeros((1, 6, 0), dtype=np.float32), _SQUARE, LOWEST_KEPT_SCORE)


def test_a_wide_photo_is_scaled_to_fit_and_centred_on_grey() -> None:
    photo = Image.new("RGB", (64, 32), (255, 255, 255))

    pixels, frame = letterbox(photo, 32)

    assert pixels.shape == (1, 3, 32, 32)
    assert pixels.dtype == np.float32
    assert frame == Frame(scale_x=0.5, scale_y=0.5, left=0, top=8, width=64, height=32)
    assert pixels[0, :, 0, 0].tolist() == [pytest.approx(PADDING_GREY / 255)] * 3
    assert pixels[0, :, 16, 16].tolist() == [1.0, 1.0, 1.0]


def test_a_box_of_a_letterboxed_photo_maps_back_onto_the_photo() -> None:
    frame = Frame(scale_x=0.5, scale_y=0.5, left=0, top=8, width=64, height=32)
    output = _output((8, 16, 8, 8, 0.9, 0.0))

    boxes = boxes_from(output, frame, LOWEST_KEPT_SCORE)

    assert [found.box for found in boxes] == [_box(0.125, 0.25, 0.25, 0.5)]


def test_the_tiny_detector_finds_its_three_boxes_on_a_white_photo(tmp_path: Path) -> None:
    detector = OnnxDetector(tiny_detector(tmp_path / "tiny.onnx"), TINY_INPUT)
    photo = open_photo(uniform_photo(tmp_path / "white.png", 255))

    found = detector.detect(photo, LOWEST_KEPT_SCORE)

    assert [(box.box, box.category, box.score) for box in found] == [
        (_box(0.125, 0.125, 0.25, 0.25), 0, pytest.approx(0.9)),
        (_box(0.59375, 0.53125, 0.3125, 0.1875), 1, 0.5),
        (_box(0.125, 0.125, 0.25, 0.25), 1, pytest.approx(0.3)),
    ]


def test_a_heic_photo_opens_in_rgb(tmp_path: Path) -> None:
    path = tmp_path / "photo.heic"
    path.write_bytes(heic(size=(64, 48)))

    photo = open_photo(path)

    assert (photo.mode, photo.size) == ("RGB", (64, 48))


def test_the_cores_of_the_affinity_count_when_the_system_tells_them() -> None:
    # The check «tests» gives the worker's modules one core (tests/support/one_thread.py) by
    # replacing their names of usable_cores; this module imported the function itself, so the
    # test still counts every core of the affinity.
    expected = len(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else None

    assert usable_cores() == (expected or os.cpu_count() or 1)


def test_every_core_counts_where_the_system_gives_no_affinity(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delattr(os, "sched_getaffinity", raising=False)
    monkeypatch.setattr(os, "cpu_count", lambda: 6)

    assert usable_cores() == 6


def test_a_system_that_counts_no_core_still_gives_one(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delattr(os, "sched_getaffinity", raising=False)
    monkeypatch.setattr(os, "cpu_count", lambda: None)

    assert usable_cores() == 1
