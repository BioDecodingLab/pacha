"""Tests of the runners of the job kinds that the worker runs."""

from dataclasses import dataclass, field
from pathlib import Path

import pytest
from PIL import Image

from pacha.models.worker_messages import (
    Detected,
    DetectedBox,
    JobKind,
    JobSheet,
    MediumUnread,
    RunSettings,
    Timed,
)
from pacha.shared_kernel.dtos import Box
from pacha_worker.runners import (
    Detection,
    Detector,
    Detectors,
    Resume,
    Timing,
    Training,
    runners,
)
from pacha_worker.scoring import Scoring
from tests.support.detectors import TINY_INPUT, tiny_detector, uniform_photo

_BOX = DetectedBox(
    box=Box(bbox_x=0.1, bbox_y=0.1, bbox_width=0.2, bbox_height=0.2), category=0, score=0.8
)


@dataclass
class _Detector:
    """Finds one box in every photo."""

    photos: list[tuple[int, int]] = field(default_factory=list)

    def detect(self, photo: Image.Image, lowest_score: float) -> tuple[DetectedBox, ...]:
        self.photos.append(photo.size)
        return (_BOX,) if lowest_score <= _BOX.score else ()


@dataclass
class _Loader:
    """Loads a fake detector and counts each load by weights and input size."""

    loads: list[tuple[Path, int]] = field(default_factory=list)

    def __call__(self, weights: Path, input_size: int) -> Detector:
        self.loads.append((weights, input_size))
        return _Detector()


@dataclass
class _Clock:
    """Moves 0.5 s further at each reading."""

    now: float = 100.0

    def __call__(self) -> float:
        self.now += 0.5
        return self.now


def _sheet(kind: JobKind, media: list[Path], weights: list[Path] | None = None) -> JobSheet:
    chosen = [Path("detector.onnx")] if weights is None else weights
    return JobSheet.create(kind, "run-1", chosen, media, RunSettings(input_size=TINY_INPUT))


def test_detection_reports_each_medium_and_goes_on_past_an_unreadable_one(
    tmp_path: Path,
) -> None:
    photo = uniform_photo(tmp_path / "a.png", 200)
    missing = tmp_path / "missing.jpg"
    not_a_photo = tmp_path / "notes.jpg"
    not_a_photo.write_text("no pixels here", encoding="utf-8")
    run = Detection(Detectors(load=_Loader()))

    messages = list(run(_sheet(JobKind.INFERENCE, [missing, not_a_photo, photo])))

    unread, unknown, detected = messages
    assert isinstance(unread, MediumUnread)
    assert unread.medium == missing
    assert "No such file" in unread.reason
    assert isinstance(unknown, MediumUnread)
    assert "cannot identify image file" in unknown.reason
    assert detected == Detected(subject="run-1", medium=photo, boxes=(_BOX,))


def test_detection_passes_the_sheets_lowest_score_to_the_detector(tmp_path: Path) -> None:
    photo = uniform_photo(tmp_path / "a.png", 200)
    sheet = JobSheet.create(
        JobKind.RECOMPUTE,
        "run-1",
        [Path("d.onnx")],
        [photo],
        RunSettings(input_size=TINY_INPUT, lowest_score=0.9),
    )

    (detected,) = Detection(Detectors(load=_Loader()))(sheet)

    assert detected == Detected(subject="run-1", medium=photo, boxes=())


@pytest.mark.parametrize(
    "weights",
    [[], [Path("labels.txt")], [Path("a.onnx"), Path("b.ONNX")]],
    ids=["none", "no onnx file", "two onnx files"],
)
def test_a_detector_needs_exactly_one_onnx_file_among_its_weights(weights: list[Path]) -> None:
    with pytest.raises(ValueError, match="one ONNX file among its weights"):
        Detectors(load=_Loader()).of(_sheet(JobKind.INFERENCE, [], weights))


def test_two_detectors_stay_loaded_and_the_oldest_of_three_leaves() -> None:
    loader = _Loader()
    detectors = Detectors(load=loader)
    first = [Path("a.onnx"), Path("labels.txt")]
    second = [Path("b.onnx")]

    kept = detectors.of(_sheet(JobKind.INFERENCE, [], first))
    again = detectors.of(_sheet(JobKind.RECOMPUTE, [], first))
    kept_second = detectors.of(_sheet(JobKind.INFERENCE, [], second))
    detectors.of(_sheet(JobKind.INFERENCE, [], [Path("c.onnx")]))
    second_again = detectors.of(_sheet(JobKind.RECOMPUTE, [], second))
    detectors.of(_sheet(JobKind.INFERENCE, [], first))

    assert kept is again
    # b stays loaded beside c, the newest, so a cache that kept fewer than two would load b again.
    assert kept_second is second_again
    assert loader.loads == [
        (Path("a.onnx"), TINY_INPUT),
        (Path("b.onnx"), TINY_INPUT),
        (Path("c.onnx"), TINY_INPUT),
        (Path("a.onnx"), TINY_INPUT),
    ]


def test_a_timing_gives_the_minutes_of_1000_media_from_the_media_it_read(tmp_path: Path) -> None:
    photos = [uniform_photo(tmp_path / f"{index}.png", 90) for index in range(2)]
    run = Timing(Detectors(load=_Loader()), clock=_Clock())

    messages = list(run(_sheet(JobKind.TIMING, [photos[0], tmp_path / "gone.jpg", photos[1]])))

    assert messages[0] is None
    assert isinstance(messages[1], MediumUnread)
    assert messages[2] is None
    # Each photo read takes 0.5 s on the fake clock, so 1,000 media take 500 s.
    timed = messages[3]
    assert isinstance(timed, Timed)
    assert timed.subject == "run-1"
    assert timed.minutes_per_1000_media == pytest.approx(500 / 60)


def test_a_timing_without_any_readable_medium_fails(tmp_path: Path) -> None:
    run = Timing(Detectors(load=_Loader()), clock=_Clock())

    with pytest.raises(ValueError, match="no medium of the timing's sample"):
        list(run(_sheet(JobKind.TIMING, [tmp_path / "gone.jpg"])))


def test_the_worker_runs_detection_for_proposals_and_inference_and_times_models() -> None:
    table = runners()

    assert set(table) == set(JobKind) - {JobKind.PREPARE_MODEL}
    assert isinstance(table[JobKind.RECOMPUTE], Detection)
    assert table[JobKind.RECOMPUTE] is table[JobKind.INFERENCE]
    assert isinstance(table[JobKind.TIMING], Timing)
    assert isinstance(table[JobKind.TRAINING], Training)
    assert isinstance(table[JobKind.EVALUATION], Scoring)
    assert table[JobKind.RESUME] == Resume(table[JobKind.TRAINING], table[JobKind.EVALUATION])


def test_the_runners_share_the_detectors_they_are_given() -> None:
    shared = Detectors(load=_Loader())

    table = runners(shared)

    detection, timing = table[JobKind.INFERENCE], table[JobKind.TIMING]
    assert isinstance(detection, Detection)
    assert isinstance(timing, Timing)
    assert detection.detectors is shared
    assert timing.detectors is shared


def test_detection_runs_the_tiny_detector_on_three_invented_photos(tmp_path: Path) -> None:
    weights = tiny_detector(tmp_path / "tiny.onnx")
    photos = [uniform_photo(tmp_path / f"{grey}.png", grey) for grey in (255, 128, 0)]

    messages = list(Detection(Detectors())(_sheet(JobKind.INFERENCE, photos, [weights])))

    counts = [len(message.boxes) for message in messages if isinstance(message, Detected)]
    assert counts == [3, 3, 0]
