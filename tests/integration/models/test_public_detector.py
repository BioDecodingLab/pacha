"""Tests that the worker runs a public detector, and keeps the inference rate of QA-3 on the CPU.

The detector downloads from the network, so these tests run only in the nightly run (D-1119).
The benchmark runs there on four pinned cores, the cores of the reference laptop (TC-4), and the
worker inherits that pin.
"""

from pathlib import Path
from typing import Final

import numpy as np
import pytest
from PIL import Image
from pytest_benchmark.fixture import BenchmarkFixture

from pacha.models.adapters import WorkerProcess
from pacha.models.worker_messages import (
    LOWEST_KEPT_SCORE,
    Detected,
    Ended,
    FromWorker,
    JobKind,
    JobOutcome,
    JobSheet,
    MediumUnread,
    RunSettings,
)
from pacha.shared_kernel.dtos import Box
from tests.support.public_detector import (
    PUBLIC_DETECTOR_CATEGORIES,
    PUBLIC_DETECTOR_INPUT,
    public_detector,
    public_models_folder,
)

pytestmark = pytest.mark.network

QA_3_MINUTES_PER_1000_MEDIA: Final = 48.0
"""30,000 images a day leave 2.88 s for each image, that is 48 minutes for 1,000 (QA-3)."""

_ROUNDS: Final = 5
"""The timed rounds, which read 100 photos together: the test strategy's sample (D-1119)."""

_PHOTOS_PER_ROUND: Final = 20

_PHOTO_SIZE: Final = (2048, 1536)
"""Three megapixels, the size of a common camera trap's photo."""

_BLOCK: Final = Box(
    bbox_x=700 / 2048, bbox_y=500 / 1536, bbox_width=600 / 2048, bbox_height=400 / 1536
)
"""The bright block of each invented photo, from x 700 to 1300 and y 500 to 900, as a share."""

_BEST_BOXES: Final = 10
"""How many of a photo's best boxes may hold the box on the block.

A probe found that box third, second and sixth on the three photos, so ten leave room for a change
of rounding in ONNX Runtime. The test reads only the best ten: among some 1,150 boxes a photo, one
box covers the block by chance even when the worker maps its boxes wrong.
"""

_LEAST_OVERLAP: Final = 0.5
"""The overlap with the block that the box must pass.

The overlap divides the area that two boxes share by the area that either covers. The probe found
0.80, 0.80 and 0.68. A worker that kept the letterbox's grey bands in its boxes would move each box
down by a sixth of the photo's height, and the same box would then overlap the block near 0.2.
"""


@pytest.fixture(scope="module")
def detector() -> Path:
    return public_detector(public_models_folder())


def _invented_photos(folder: Path, count: int) -> list[Path]:
    """Write photos of seeded noise with one bright block, so no real photo enters a test."""
    generator = np.random.default_rng(20251605)
    paths = []
    for index in range(count):
        pixels = generator.integers(0, 256, size=(*_PHOTO_SIZE[::-1], 3), dtype=np.uint8)
        pixels[500:900, 700:1300] = 230
        path = folder / f"photo-{index:03}.jpg"
        Image.fromarray(pixels).save(path, format="JPEG", quality=90)
        paths.append(path)
    return paths


def _sheet(
    kind: JobKind, weights: Path, media: list[Path], lowest_score: float = LOWEST_KEPT_SCORE
) -> JobSheet:
    settings = RunSettings(input_size=PUBLIC_DETECTOR_INPUT, lowest_score=lowest_score)
    return JobSheet.create(kind, "public-detector", [weights], media, settings)


def _overlap(one: Box, other: Box) -> float:
    """Give the area two boxes share, as a share of the area they cover together."""
    width = min(one.bbox_x + one.bbox_width, other.bbox_x + other.bbox_width) - max(
        one.bbox_x, other.bbox_x
    )
    height = min(one.bbox_y + one.bbox_height, other.bbox_y + other.bbox_height) - max(
        one.bbox_y, other.bbox_y
    )
    shared = max(width, 0.0) * max(height, 0.0)
    covered = one.bbox_width * one.bbox_height + other.bbox_width * other.bbox_height - shared
    return shared / covered


def test_the_public_detector_finds_the_bright_block_of_each_invented_photo(
    tmp_path: Path, detector: Path
) -> None:
    photos = _invented_photos(tmp_path, 3)
    results: list[FromWorker] = []
    # Noise holds no animal, so every box of the detector scores under the 0.05 that a stored
    # result keeps. A lowest score of 0 brings back about 1,150 boxes a photo, among them the one
    # on the block, which shows whether the worker read the export's layout right.
    sheet = _sheet(JobKind.INFERENCE, detector, photos, lowest_score=0.0)

    with WorkerProcess(results.append) as worker:
        worker.submit(sheet)
        assert worker.wait_until_stopped(600.0)

    *detected, end = results
    assert end == Ended(subject="public-detector", outcome=JobOutcome.FINISHED)
    assert [message.medium for message in detected if isinstance(message, Detected)] == photos
    for message in detected:
        assert isinstance(message, Detected)
        scores = [box.score for box in message.boxes]
        assert scores == sorted(scores, reverse=True)
        for found in message.boxes:
            assert 0.0 <= found.score <= 1.0
            assert found.category in range(len(PUBLIC_DETECTOR_CATEGORIES))
            box = found.box
            assert 0.0 <= box.bbox_x < box.bbox_x + box.bbox_width <= 1.0
            assert 0.0 <= box.bbox_y < box.bbox_y + box.bbox_height <= 1.0
        best = message.boxes[:_BEST_BOXES]
        assert max(_overlap(found.box, _BLOCK) for found in best) > _LEAST_OVERLAP


def test_inference_on_the_cpu_keeps_the_30000_images_a_day_of_qa_3(
    tmp_path: Path, detector: Path, benchmark: BenchmarkFixture
) -> None:
    sheet = _sheet(JobKind.TIMING, detector, _invented_photos(tmp_path, _PHOTOS_PER_ROUND))
    messages: list[FromWorker] = []

    with WorkerProcess(messages.append) as worker:
        benchmark.pedantic(  # type: ignore[no-untyped-call]  # pytest-benchmark gives no types.
            worker.measure, args=(sheet,), rounds=_ROUNDS, iterations=1, warmup_rounds=0
        )

    # The worker skips a photo that it cannot read, in almost no time, so a round with such a
    # photo would make the detector look faster.
    assert [message for message in messages if isinstance(message, MediumUnread)] == []
    # The fixture keeps no statistics when pytest-benchmark is disabled, so a run without them
    # fails here and never passes unmeasured.
    assert benchmark.stats is not None
    # The mean covers the 100 photos. The worker's own figure, which measure returns, covers one
    # round, and other work on the node can slow so short a sample: on 25 December 2026 one round
    # gave 53 minutes and the mean of five 42. The time of a round also holds the worker's start,
    # which the worker's own figure leaves out, so the mean is never the more lenient of the two.
    minutes = benchmark.stats["mean"] / _PHOTOS_PER_ROUND * 1000 / 60
    assert minutes <= QA_3_MINUTES_PER_1000_MEDIA, f"{minutes:.1f} minutes for 1,000 photos"
