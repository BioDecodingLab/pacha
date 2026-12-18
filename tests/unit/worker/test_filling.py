"""The filling model's runner: where it follows an animal and where it stops (UC-02 V1.3, V14.4).

A fake tracker stands in for the ONNX model. Each photo is a flat grey that names its place in the
course, so the fake reads the place from the pixels and moves the reference box by the difference
of two places: the two passes between two known boxes then give different boxes, and the test
reads the weights of their mix. The real model runs in the integration test.
"""

import datetime as dt
from pathlib import Path

import numpy as np
import pytest

from pacha.models.worker_messages import (
    Filled,
    FromWorker,
    JobKind,
    JobSheet,
    KnownBox,
    MediumUnread,
    RunSettings,
    SheetFrame,
)
from pacha.shared_kernel.dtos import Box
from pacha_worker.filling import (
    FILL_STEP,
    Fill,
    OnnxTracker,
    Pixels,
    Tracked,
    Trackers,
    course_of,
    within_frame,
)
from tests.support.detectors import uniform_photo
from tests.support.following import dimmed_clip, tiny_tracker

_LOST: int = 0
_SIZE = 8
_BASE = 100
"""The grey of the first photo; each photo after it is ten greys brighter."""


class _FakeTracker:
    """Finds the animal again unless the frame is black, and moves its box with the grey."""

    def track(self, reference: Pixels, box: Box, frame: Pixels) -> Tracked:
        grey, before = int(frame.mean()), int(reference.mean())
        if grey == _LOST:
            return Tracked(box, 0.0)
        shifted = box.model_copy(update={"bbox_x": box.bbox_x + (grey - before) / 1000})
        return Tracked(shifted, 0.9)


def _fill(sheet: JobSheet) -> list[FromWorker | None]:
    fill = Fill(Trackers(load=lambda *_: _FakeTracker()), lengths=lambda _: dt.timedelta(seconds=1))
    return list(fill(sheet))


def _photos(folder: Path, greys: list[int]) -> list[Path]:
    return [
        uniform_photo(folder / f"p{index}.png", grey, size=(_SIZE, _SIZE))
        for index, grey in enumerate(greys)
    ]


def _sheet(photos: list[Path], known: list[tuple[int, float, bool]]) -> JobSheet:
    """Make a sheet whose known boxes lie on photos, each with its x and whether it follows."""
    return JobSheet.create(
        JobKind.FILL_TRACK,
        "job",
        [Path("tracker.onnx")],
        photos,
        RunSettings(input_size=_SIZE, lowest_score=0.3),
    ).with_known(
        [
            KnownBox(
                SheetFrame(photos[index]),
                Box(bbox_x=x, bbox_y=0.2, bbox_width=0.2, bbox_height=0.2),
                follow=follow,
            )
            for index, x, follow in known
        ]
    )


def _found(messages: list[FromWorker | None], photos: list[Path]) -> dict[int, float]:
    return {
        photos.index(each.medium): each.box.bbox_x for each in messages if isinstance(each, Filled)
    }


def _greys(count: int) -> list[int]:
    return [_BASE + 10 * index for index in range(count)]


def test_one_known_box_follows_the_animal_forward_and_back(tmp_path: Path) -> None:
    photos = _photos(tmp_path, _greys(5))

    found = _found(_fill(_sheet(photos, [(2, 0.5, True)])), photos)

    assert found == pytest.approx({0: 0.48, 1: 0.49, 3: 0.51, 4: 0.52})
    # The boxes come in time order, whichever pass found each.
    assert list(found) == [0, 1, 3, 4]


def test_a_pass_ends_at_the_frame_where_the_model_loses_the_animal(tmp_path: Path) -> None:
    photos = _photos(tmp_path, [_BASE, _BASE + 10, _BASE + 20, _LOST, _BASE + 40])

    found = _found(_fill(_sheet(photos, [(1, 0.5, True)])), photos)

    # The animal left before the fourth photo, so the fifth stays empty, though it is bright.
    assert set(found) == {0, 2}


def test_a_known_box_that_does_not_follow_fills_nothing_beyond_itself(tmp_path: Path) -> None:
    photos = _photos(tmp_path, _greys(5))

    found = _found(_fill(_sheet(photos, [(1, 0.5, False), (3, 0.5, False)])), photos)

    assert set(found) == {2}


def test_between_two_known_boxes_each_frame_mixes_the_two_passes_by_its_distance(
    tmp_path: Path,
) -> None:
    photos = _photos(tmp_path, _greys(5))

    found = _found(_fill(_sheet(photos, [(0, 0.2, False), (4, 0.6, False)])), photos)

    # Forward from x = 0.2 gives 0.2 + 0.01 i, and backward from x = 0.6 gives 0.6 - 0.01 (4 - i).
    expected = {
        place: (1 - place / 4) * (0.2 + 0.01 * place) + place / 4 * (0.6 - 0.01 * (4 - place))
        for place in (1, 2, 3)
    }
    assert found == pytest.approx(expected)


class _ScoringTracker(_FakeTracker):
    """Scores a box 0.9 when the animal is followed forward, 0.5 when back, as the grey says."""

    def track(self, reference: Pixels, box: Box, frame: Pixels) -> Tracked:
        tracked = super().track(reference, box, frame)
        return Tracked(tracked.box, 0.9 if frame.mean() > reference.mean() else 0.5)


class _AtTheFloorTracker(_FakeTracker):
    """Finds the animal again with exactly the lowest score that a box keeps."""

    def track(self, reference: Pixels, box: Box, frame: Pixels) -> Tracked:
        return Tracked(super().track(reference, box, frame).box, 0.3)


def test_a_box_between_two_known_boxes_keeps_the_lower_score_of_the_two_passes(
    tmp_path: Path,
) -> None:
    photos = _photos(tmp_path, _greys(3))
    fill = Fill(Trackers(load=lambda *_: _ScoringTracker()))

    messages = list(fill(_sheet(photos, [(0, 0.2, False), (2, 0.6, False)])))

    (filled,) = (each for each in messages if isinstance(each, Filled))
    assert filled.score == 0.5


def test_a_box_that_scores_exactly_the_lowest_score_still_counts_as_the_animal(
    tmp_path: Path,
) -> None:
    photos = _photos(tmp_path, _greys(3))
    fill = Fill(Trackers(load=lambda *_: _AtTheFloorTracker()))

    messages = list(fill(_sheet(photos, [(1, 0.5, True)])))

    assert set(_found(messages, photos)) == {0, 2}


def test_a_frame_that_only_one_pass_reaches_keeps_that_passs_box(tmp_path: Path) -> None:
    photos = _photos(tmp_path, [_BASE, _BASE + 10, _LOST, _BASE + 30, _BASE + 40])

    found = _found(_fill(_sheet(photos, [(0, 0.2, False), (4, 0.6, False)])), photos)

    # The forward pass is lost at the black photo, and the backward pass is lost there too, so
    # the frames before it keep the forward box, and the frames after it keep the backward one.
    assert found == pytest.approx({1: 0.21, 3: 0.59})


def test_a_frame_that_no_pass_reaches_stays_empty(tmp_path: Path) -> None:
    photos = _photos(tmp_path, [_BASE, _LOST, _BASE + 20])

    assert _found(_fill(_sheet(photos, [(0, 0.2, False), (2, 0.6, False)])), photos) == {}


def test_a_medium_that_cannot_be_read_ends_the_pass_and_is_reported_once(tmp_path: Path) -> None:
    photos = _photos(tmp_path, _greys(4))
    photos[2].write_bytes(b"not a photo")

    messages = _fill(_sheet(photos, [(0, 0.5, True)]))

    assert set(_found(messages, photos)) == {1}
    unread = [each for each in messages if isinstance(each, MediumUnread)]
    assert [each.medium for each in unread] == [photos[2]]


def test_a_known_box_on_a_frame_that_the_sheet_does_not_hold_fails_the_job(tmp_path: Path) -> None:
    photos = _photos(tmp_path, _greys(2))
    sheet = _sheet(photos, [(0, 0.5, True)])
    other = tmp_path / "elsewhere.png"
    stray = KnownBox(
        SheetFrame(other), Box(bbox_x=0.1, bbox_y=0.1, bbox_width=0.1, bbox_height=0.1)
    )

    with pytest.raises(ValueError, match="lies on no frame"):
        _fill(sheet.with_known([stray]))


def test_a_clip_gives_a_frame_every_tenth_of_a_second_and_one_at_each_known_instant() -> None:
    clip = Path("walk.mp4")
    box = Box(bbox_x=0.1, bbox_y=0.1, bbox_width=0.1, bbox_height=0.1)
    sheet = JobSheet.create(
        JobKind.FILL_TRACK, "job", [Path("t.onnx")], [clip], RunSettings(input_size=_SIZE)
    ).with_known(
        [
            KnownBox(SheetFrame(clip, dt.timedelta(milliseconds=250)), box),
            KnownBox(SheetFrame(clip, dt.timedelta(milliseconds=100, microseconds=500)), box),
        ]
    )

    slots = course_of(sheet, lambda _: dt.timedelta(milliseconds=450))

    # The known box at 100.5 ms stands in for the grid's 100 ms, and the grid ends before 450 ms.
    assert [slot.instant for slot in slots] == [
        dt.timedelta(milliseconds=0),
        dt.timedelta(milliseconds=100, microseconds=500),
        dt.timedelta(milliseconds=200),
        dt.timedelta(milliseconds=250),
        dt.timedelta(milliseconds=300),
        dt.timedelta(milliseconds=400),
    ]
    assert dt.timedelta(milliseconds=100) == FILL_STEP


@pytest.mark.parametrize(
    ("length", "instants"),
    [(450, [0, 100, 200, 300, 400]), (300, [0, 100, 200]), (0, [0])],
    ids=["inside a step", "on a step, which holds no frame", "a clip of no length"],
)
def test_the_grid_of_a_clip_ends_before_its_length_and_always_holds_its_first_frame(
    length: int, instants: list[int]
) -> None:
    clip = Path("walk.mp4")
    box = Box(bbox_x=0.1, bbox_y=0.1, bbox_width=0.1, bbox_height=0.1)
    sheet = JobSheet.create(
        JobKind.FILL_TRACK, "job", [clip], [clip], RunSettings(input_size=_SIZE)
    ).with_known([KnownBox(SheetFrame(Path("still.png")), box)])

    slots = course_of(sheet, lambda _: dt.timedelta(milliseconds=length))

    assert [slot.instant for slot in slots] == [
        dt.timedelta(milliseconds=each) for each in instants
    ]


def _bare_sheet(weights: str, size: int) -> JobSheet:
    return JobSheet.create(
        JobKind.FILL_TRACK,
        "job",
        [Path(weights)],
        [Path("still.png")],
        RunSettings(input_size=size),
    )


def test_a_tracker_loads_once_for_each_weights_file_and_input_size() -> None:
    loaded: list[tuple[Path, int]] = []

    def load(weights: Path, size: int) -> _FakeTracker:
        loaded.append((weights, size))
        return _FakeTracker()

    trackers = Trackers(load=load)

    first, second = trackers.of(_bare_sheet("a.onnx", 8)), trackers.of(_bare_sheet("a.onnx", 8))
    trackers.of(_bare_sheet("a.onnx", 16))

    assert first is second
    assert loaded == [(Path("a.onnx"), 8), (Path("a.onnx"), 16)]


@pytest.mark.parametrize(
    ("rectangle", "kept"),
    [
        ((0.1, 0.2, 0.3, 0.4), (0.1, 0.2, 0.3, 0.4)),
        ((0.9, 0.2, 0.3, 0.1), (0.9, 0.2, 0.1, 0.1)),
        ((-0.1, 0.2, 0.3, 0.1), (0.0, 0.2, 0.2, 0.1)),
        ((0.2, 0.9, 0.1, 0.3), (0.2, 0.9, 0.1, 0.1)),
        ((0.2, -0.1, 0.1, 0.3), (0.2, 0.0, 0.1, 0.2)),
        ((1.2, 0.2, 0.3, 0.1), (1.0, 0.2, 0.0, 0.1)),
        ((-0.5, 0.2, 0.3, 0.1), (0.0, 0.2, 0.0, 0.1)),
        ((0.5, 0.5, -0.2, 0.1), (0.5, 0.5, 0.0, 0.1)),
    ],
    ids=[
        "inside",
        "out of the right edge",
        "out of the left edge",
        "out of the bottom edge",
        "out of the top edge",
        "wholly right",
        "wholly left",
        "a width below zero",
    ],
)
def test_a_box_keeps_the_part_of_the_rectangle_that_lies_in_the_frame(
    rectangle: tuple[float, float, float, float], kept: tuple[float, float, float, float]
) -> None:
    box = within_frame(*rectangle)

    assert (box.bbox_x, box.bbox_y, box.bbox_width, box.bbox_height) == pytest.approx(kept)


def test_the_onnx_tracker_cuts_the_models_box_to_the_frame(tmp_path: Path) -> None:
    """The animal leaves by the left edge, and the tiny model moves the box left by the dimming."""
    tracker = OnnxTracker(tiny_tracker(tmp_path / "tracker.onnx", 16), 16)
    reference = np.full((16, 16, 3), 128, dtype=np.uint8)
    dark = np.zeros((16, 16, 3), dtype=np.uint8)
    box = Box(bbox_x=0.3, bbox_y=0.2, bbox_width=0.4, bbox_height=0.2)

    found = tracker.track(reference, box, dark).box

    # The model's rectangle starts at 0.3 - 128/255, left of the frame; the part inside stays.
    assert (found.bbox_x, found.bbox_y, found.bbox_width, found.bbox_height) == pytest.approx(
        (0.0, 0.2, 0.7 - 128 / 255, 0.2), abs=1e-5
    )


def test_the_tracker_reads_frames_as_arrays_of_the_inputs_side(tmp_path: Path) -> None:
    seen: list[tuple[int, ...]] = []

    class _Looking(_FakeTracker):
        def track(self, reference: Pixels, box: Box, frame: Pixels) -> Tracked:
            seen.append((*np.shape(reference), *np.shape(frame)))
            return super().track(reference, box, frame)

    photos = _photos(tmp_path, _greys(2))
    fill = Fill(Trackers(load=lambda *_: _Looking()), lengths=lambda _: dt.timedelta(seconds=1))

    list(fill(_sheet(photos, [(0, 0.5, True)])))

    assert seen == [(_SIZE, _SIZE, 3, _SIZE, _SIZE, 3)]


def test_a_pass_that_starts_on_a_photo_never_enters_the_frames_of_a_clip(tmp_path: Path) -> None:
    photos = _photos(tmp_path, _greys(2))
    clip = dimmed_clip(tmp_path / "walk.mp4", bright=5, dark=0)
    sheet = JobSheet.create(
        JobKind.FILL_TRACK,
        "job",
        [Path("tracker.onnx")],
        [*photos, clip],
        RunSettings(input_size=_SIZE, lowest_score=0.3),
    ).with_known(
        [
            KnownBox(
                SheetFrame(photos[0]),
                Box(bbox_x=0.5, bbox_y=0.2, bbox_width=0.2, bbox_height=0.2),
                follow=True,
            )
        ]
    )

    messages = list(Fill(Trackers(load=lambda *_: _FakeTracker()))(sheet))

    filled = [each for each in messages if isinstance(each, Filled)]
    assert [(each.medium, each.instant) for each in filled] == [(photos[1], None)]
