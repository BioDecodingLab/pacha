"""The real worker runs the filling model on an invented clip of a few frames (UC-02 V1, V14).

The test starts ``python -m pacha_worker`` through WorkerProcess and gives it a tiny model in the
form that the worker reads, which tests/support/following.py writes into the test's folder. The
clip holds ten light frames and five black ones at ten frames a second, so the animal leaves at
one second (C23 of D-1066).
"""

import datetime as dt
from collections.abc import Iterator
from pathlib import Path
from typing import Final

import pytest

from pacha.models.adapters import WorkerProcess
from pacha.models.worker_messages import (
    Filled,
    JobKind,
    JobOutcome,
    JobSheet,
    KnownBox,
    RunSettings,
    SheetFrame,
)
from pacha.shared_kernel.dtos import Box
from tests.support.detectors import uniform_photo
from tests.support.following import dimmed_clip, tiny_tracker
from tests.support.worker import WorkerResults

# A worker on a busy node may take some seconds to start, so each wait allows a minute.
_WAIT: Final = 60.0
_INPUT: Final = 16
_ANIMAL: Final = Box(bbox_x=0.3, bbox_y=0.3, bbox_width=0.2, bbox_height=0.2)


@pytest.fixture
def results() -> WorkerResults:
    return WorkerResults(_WAIT)


@pytest.fixture
def worker(results: WorkerResults) -> Iterator[WorkerProcess]:
    with WorkerProcess(results) as adapter:
        yield adapter


def _at(seconds: float) -> dt.timedelta:
    return dt.timedelta(seconds=seconds)


def test_the_filling_model_follows_an_animal_through_a_clip_until_it_leaves_the_frame(
    tmp_path: Path, results: WorkerResults, worker: WorkerProcess
) -> None:
    clip = dimmed_clip(tmp_path / "walk.mp4", bright=10, dark=5)
    photo = uniform_photo(tmp_path / "still.png", 200, size=(_INPUT, _INPUT))
    sheet = JobSheet.create(
        JobKind.FILL_TRACK,
        "follow",
        [tiny_tracker(tmp_path / "filling.onnx", _INPUT)],
        [photo, clip],
        RunSettings(input_size=_INPUT, lowest_score=0.3),
    ).with_known([KnownBox(SheetFrame(clip, _at(0.3)), _ANIMAL, follow=True)])

    worker.submit(sheet)
    (end,) = results.wait_for_ends(1)

    assert end.outcome is JobOutcome.FINISHED
    filled = [each for each in results.messages if isinstance(each, Filled)]
    # Back from 0.3 s to the clip's start, and forward to 0.9 s, the last light frame. The photo
    # that comes first in the course is another series, so the model never reaches it.
    assert sorted(each.instant for each in filled if each.instant is not None) == [
        _at(step / 10) for step in (0, 1, 2, 4, 5, 6, 7, 8, 9)
    ]
    assert {each.medium for each in filled} == {clip}
    assert all(each.score > 0.3 for each in filled)
    # The two frames differ by compression only, so the box stays where the person placed it.
    assert all(abs(each.box.bbox_x - _ANIMAL.bbox_x) < 0.05 for each in filled)


def test_the_filling_model_fills_between_two_boxes_and_stops_at_the_second(
    tmp_path: Path, results: WorkerResults, worker: WorkerProcess
) -> None:
    clip = dimmed_clip(tmp_path / "walk.mp4", bright=10, dark=5)
    sheet = JobSheet.create(
        JobKind.FILL_TRACK,
        "fill",
        [tiny_tracker(tmp_path / "filling.onnx", _INPUT)],
        [clip],
        RunSettings(input_size=_INPUT, lowest_score=0.3),
    ).with_known(
        [
            KnownBox(SheetFrame(clip, _at(0.2)), _ANIMAL),
            KnownBox(SheetFrame(clip, _at(0.6)), _ANIMAL.model_copy(update={"bbox_x": 0.5})),
        ]
    )

    worker.submit(sheet)
    results.wait_for_ends(1)

    filled = sorted(
        (each for each in results.messages if isinstance(each, Filled)),
        key=lambda each: each.instant or dt.timedelta(0),
    )
    assert [each.instant for each in filled] == [_at(0.3), _at(0.4), _at(0.5)]
    xs = [each.box.bbox_x for each in filled]
    # Each box lies between the two known boxes and nearer to the one it follows from.
    assert xs == sorted(xs)
    assert 0.3 < xs[0] < xs[1] < xs[2] < 0.5
