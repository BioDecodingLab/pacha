"""Tests of the brighter copy that the detector reads when an annotator recomputes (UC-02 V16)."""

from dataclasses import dataclass, field
from pathlib import Path

from PIL import Image

from pacha.models.worker_messages import DetectedBox, JobKind, JobSheet, RunSettings
from pacha_worker.detection import BRIGHTER_FACTOR, brighten
from pacha_worker.runners import Detection, Detector, Detectors
from tests.support.detectors import TINY_INPUT, uniform_photo


@dataclass
class _Seeing:
    """Keeps the brightest value of each photo it receives."""

    seen: list[int] = field(default_factory=list)

    def detect(self, photo: Image.Image, lowest_score: float) -> tuple[DetectedBox, ...]:
        del lowest_score  # The test reads the photo, not the boxes.
        self.seen.append(max(photo.convert("L").tobytes()))
        return ()


def _run(photo: Path, *, brighter_copy: bool) -> list[int]:
    seeing = _Seeing()

    def load(weights: Path, input_size: int) -> Detector:
        del weights, input_size  # One fake serves every sheet.
        return seeing

    sheet = JobSheet.create(
        JobKind.RECOMPUTE,
        "run-1",
        [Path("detector.onnx")],
        [photo],
        RunSettings(input_size=TINY_INPUT, brighter_copy=brighter_copy),
    )
    list(Detection(Detectors(load))(sheet))
    return seeing.seen


def test_a_brighter_copy_scales_each_value_and_leaves_the_photo_as_taken() -> None:
    photo = Image.new("RGB", (4, 4), (40, 20, 10))

    copy = brighten(photo)

    assert copy.getpixel((0, 0)) == (80, 40, 20)
    assert photo.getpixel((0, 0)) == (40, 20, 10)
    assert BRIGHTER_FACTOR == 2.0


def test_a_brighter_copy_stops_at_white() -> None:
    assert brighten(Image.new("RGB", (2, 2), (200, 255, 128))).getpixel((1, 1)) == (255, 255, 255)


def test_the_detector_reads_the_copy_only_when_the_sheet_asks_for_it(tmp_path: Path) -> None:
    photo = uniform_photo(tmp_path / "night.png", 60)

    as_taken = _run(photo, brighter_copy=False)
    brighter = _run(photo, brighter_copy=True)

    assert as_taken == [60]
    assert brighter == [120]
