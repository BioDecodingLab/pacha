"""Tests of how the worker reads the frames of a clip and runs the models on them (UC-33)."""

import datetime as dt
from collections.abc import Iterator
from dataclasses import dataclass
from fractions import Fraction
from itertools import pairwise
from pathlib import Path
from typing import Self
from uuid import UUID

import av
import pytest
from av.container import InputContainer
from av.video.stream import VideoStream
from PIL import Image

from pacha.models.worker_messages import (
    BoxClassifier,
    Detected,
    Ended,
    JobKind,
    JobOutcome,
    JobSheet,
    LearnedField,
    MediumUnread,
    RunSettings,
)
from pacha.shared_kernel.identifiers import ObservationFieldId
from pacha_worker.clip_frames import ReadFrame, read_frames
from pacha_worker.runners import Detection, Detectors, runners
from pacha_worker.scheduler import Scheduler
from tests.support.classifiers import tiny_classifier
from tests.support.detectors import TINY_INPUT, tiny_detector
from tests.support.grey_clips import frame_number, grey_clip, sound_clip
from tests.support.media_samples import indexed_first_mp4

_SECOND = dt.timedelta(seconds=1)


def _seconds(*values: int) -> list[dt.timedelta]:
    return [value * _SECOND for value in values]


def _instants(frames: list[ReadFrame]) -> list[dt.timedelta]:
    return [read.instant for read in frames]


def _numbers(frames: list[ReadFrame], step: int = 6) -> list[int]:
    return [frame_number(read.picture, step) for read in frames]


@dataclass
class _Work:
    """The frames that the worker decoded of a clip and the pictures that it made of them."""

    decoded: int = 0
    pictures: int = 0


class _CountedFrame:
    """A decoded frame that counts each picture made of it."""

    def __init__(self, frame: av.VideoFrame, work: _Work) -> None:
        self.pts, self.time_base = frame.pts, frame.time_base
        self._frame = frame
        self._work = work

    def to_image(self) -> Image.Image:
        self._work.pictures += 1
        picture: Image.Image = self._frame.to_image()  # type: ignore[no-untyped-call]  # PyAV 19 leaves to_image untyped.
        return picture


class _CountedClip:
    """An open clip that counts the frames decoded of it."""

    def __init__(self, container: InputContainer, work: _Work) -> None:
        self.streams = container.streams
        self._container = container
        self._work = work

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_: object) -> None:
        self._container.close()

    def decode(self, stream: VideoStream) -> Iterator[_CountedFrame]:
        for frame in self._container.decode(stream):
            self._work.decoded += 1
            yield _CountedFrame(frame, self._work)


def _count_the_work(monkeypatch: pytest.MonkeyPatch) -> _Work:
    """Count the work on each clip opened from now on."""
    work = _Work()
    opened = av.open
    monkeypatch.setattr(av, "open", lambda path: _CountedClip(opened(path), work))
    return work


def _sheet(folder: Path, media: list[Path], settings: RunSettings | None = None) -> JobSheet:
    return JobSheet.create(
        JobKind.INFERENCE,
        "run-1",
        [tiny_detector(folder / "detector.onnx")],
        media,
        settings or RunSettings(input_size=TINY_INPUT),
    )


@pytest.mark.parametrize("suffix", [".MP4", ".AVI"])
def test_a_clip_gives_one_frame_of_each_second_up_to_its_end(tmp_path: Path, suffix: str) -> None:
    clip = grey_clip(tmp_path / f"clip{suffix}", 34)

    frames = list(read_frames(clip, None))

    assert _instants(frames) == _seconds(0, 1, 2, 3)
    assert _numbers(frames) == [0, 10, 20, 30]


def test_the_instant_at_the_end_of_a_clip_takes_its_last_frame(tmp_path: Path) -> None:
    clip = grey_clip(tmp_path / "clip.mp4", 30)

    frames = list(read_frames(clip, None))

    assert _instants(frames) == _seconds(0, 1, 2, 3)
    assert _numbers(frames) == [0, 10, 20, 29]


def test_an_instant_between_two_frames_takes_the_nearer_one(tmp_path: Path) -> None:
    # Frames lie 0.3 s apart, so 1 s is nearer the frame before it and 2 s the frame after it.
    clip = grey_clip(tmp_path / "clip.mp4", 8, rate=Fraction(10, 3))

    frames = list(read_frames(clip, None))

    assert _numbers(frames) == [0, 3, 7]


def test_a_stride_gives_instants_that_lie_one_equal_step_apart(tmp_path: Path) -> None:
    clip = grey_clip(tmp_path / "clip.mp4", 30, rate=Fraction(30000, 1001))

    frames = list(read_frames(clip, 7))

    # Seven frames of 30000/1001 a second, in whole microseconds.
    step = dt.timedelta(microseconds=233_567)
    assert _instants(frames) == [step * number for number in range(5)]
    assert {later - earlier for earlier, later in pairwise(_instants(frames))} == {step}
    assert _numbers(frames) == [0, 7, 14, 21, 28]


def test_a_frame_lies_at_its_own_timestamp_where_the_camera_slows_down(tmp_path: Path) -> None:
    # Ten frames in the first second, and then four a second.
    times = [Fraction(n, 10) for n in range(10)] + [1 + Fraction(n, 4) for n in range(9)]
    clip = grey_clip(tmp_path / "clip.mp4", len(times), times=times)

    frames = list(read_frames(clip, None))

    assert _instants(frames) == _seconds(0, 1, 2, 3)
    assert _numbers(frames) == [0, 10, 14, 18]


def test_a_clip_without_timestamps_lays_its_frames_one_frame_apart(tmp_path: Path) -> None:
    # A raw H.264 stream carries no timestamp, whatever the name of its file.
    raw = grey_clip(tmp_path / "clip.h264", 84, rate=25, codec="libx264", step=2)
    clip = raw.rename(tmp_path / "clip.mp4")

    frames = list(read_frames(clip, None))

    assert _instants(frames) == _seconds(0, 1, 2, 3)
    assert _numbers(frames, step=2) == [0, 25, 50, 75]


def test_a_clip_whose_file_tells_no_rate_gives_its_frame(tmp_path: Path) -> None:
    # PyAV gives a WMV file of one frame the rate 0/0.
    clip = grey_clip(tmp_path / "clip.wmv", 1, codec="wmv2")

    frames = list(read_frames(clip, None))

    assert _instants(frames) == _seconds(0)
    assert _numbers(frames) == [0]


def test_the_instants_count_from_the_first_frame_whatever_its_timestamp(tmp_path: Path) -> None:
    # A transport stream starts its timestamps above zero.
    clip = grey_clip(tmp_path / "clip.mts", 50, rate=25, codec="mpeg2video", step=4)

    frames = list(read_frames(clip, None))

    assert _instants(frames) == _seconds(0, 1, 2)
    assert _numbers(frames, step=4) == [0, 25, 49]


def test_reordered_pictures_in_an_avi_file_keep_their_instants(tmp_path: Path) -> None:
    # At this size, H.264 with two B-frames gives the decoded frames of an AVI file timestamps
    # such as 1, 3, 4, 2, and the last frame does not carry the highest one.
    clip = grey_clip(tmp_path / "clip.avi", 30, codec="libx264", options={"bf": "2"}, size=(64, 48))

    frames = list(read_frames(clip, None))

    assert _instants(frames) == _seconds(0, 1, 2, 3)
    assert _numbers(frames) == pytest.approx([0, 10, 20, 29], abs=1)


def test_a_clip_cut_in_the_middle_keeps_the_frames_before_the_cut(tmp_path: Path) -> None:
    clip = grey_clip(tmp_path / "clip.avi", 24, codec="mjpeg", options={"strict": "-1"})
    whole = clip.read_bytes()
    clip.write_bytes(whole[: len(whole) * 4 // 5])

    frames = list(read_frames(clip, None))

    assert _instants(frames) == _seconds(0, 1)
    assert _numbers(frames) == [0, 10]


def test_a_clip_that_gives_no_frame_is_reported_unread_and_the_run_goes_on(
    tmp_path: Path,
) -> None:
    random_bytes = tmp_path / "noise.mp4"
    random_bytes.write_bytes(bytes(range(256)) * 20)
    # The index survives the cut, so the file opens and then gives no frame and no error.
    cut = tmp_path / "cut.mp4"
    whole = indexed_first_mp4(tmp_path / "whole.mp4", frames=5)
    cut.write_bytes(whole[: len(whole) // 20])
    silent = sound_clip(tmp_path / "sound.mp4")
    # This cut leaves no whole picture, and the decoder reports it.
    broken = grey_clip(tmp_path / "broken.avi", 24, codec="mjpeg", options={"strict": "-1"})
    whole_broken = broken.read_bytes()
    broken.write_bytes(whole_broken[: len(whole_broken) * 3 // 10])
    after = grey_clip(tmp_path / "after.mp4", 5)
    run = Detection(Detectors())

    messages = list(run(_sheet(tmp_path, [random_bytes, cut, silent, broken, after])))

    *unread, _, last = messages
    assert all(isinstance(message, MediumUnread) for message in unread)
    reasons = [message.reason for message in unread if isinstance(message, MediumUnread)]
    assert "no frame to read" in reasons[1]
    assert "holds no picture" in reasons[2]
    assert "Invalid data" in reasons[3]
    assert isinstance(last, Detected)
    assert last.medium == after


def test_a_clip_gives_one_message_with_the_boxes_of_all_its_read_frames_best_first(
    tmp_path: Path,
) -> None:
    # The tiny detector scores a brighter frame higher, so the last read frame ranks first.
    clip = grey_clip(tmp_path / "clip.mp4", 25, step=5, first=80)

    *steps, result = Detection(Detectors())(_sheet(tmp_path, [clip]))

    assert steps == [None, None, None]
    assert isinstance(result, Detected)
    scores = [box.score for box in result.boxes]
    assert scores == sorted(scores, reverse=True)
    assert result.boxes[0].instant == 2 * _SECOND
    assert sorted(box.instant for box in result.boxes if box.instant is not None) == sorted(
        _seconds(0, 1, 2) * 3
    )


def test_a_clip_is_decoded_and_made_into_pictures_only_as_far_as_the_models_took_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The read frames of 34 frames at 10 a second are the frames 0, 10, 20 and 30.
    clip = grey_clip(tmp_path / "clip.mp4", 34)
    work = _count_the_work(monkeypatch)
    steps = Detection(Detectors())(_sheet(tmp_path, [clip]))

    done = [(work.decoded, work.pictures) for _ in steps]

    assert done == [(1, 1), (11, 2), (21, 3), (31, 4), (34, 4)]


def test_a_read_frame_goes_the_way_of_a_photo_with_its_classifiers_and_brighter_copy(
    tmp_path: Path,
) -> None:
    clip = grey_clip(tmp_path / "clip.mp4", 5, first=100)
    (read,) = read_frames(clip, None)
    photo = tmp_path / "photo.png"
    read.picture.save(photo)
    species = ObservationFieldId(UUID("01900000-0000-7000-8000-00000000000a"))
    model = tiny_classifier(tmp_path / "classifier.onnx", ((1.0, 2.0),) * 3, 8)
    sheet = _sheet(
        tmp_path, [clip, photo], RunSettings(input_size=TINY_INPUT, brighter_copy=True)
    ).with_classifiers(
        [(model, BoxClassifier(8, (LearnedField(species, ("puma", "tapir")),), (0, 1)))]
    )

    messages = [message for message in Detection(Detectors())(sheet) if message is not None]

    of_clip, of_photo = (message for message in messages if isinstance(message, Detected))
    assert [box.rankings for box in of_clip.boxes] == [box.rankings for box in of_photo.boxes]
    assert len(of_clip.boxes) == 3
    assert all(box.rankings for box in of_clip.boxes)
    assert [box.score for box in of_clip.boxes] == [box.score for box in of_photo.boxes]
    assert [box.instant for box in of_photo.boxes] == [None, None, None]


def test_a_stop_after_the_second_read_frame_ends_the_job_without_a_result_of_the_clip(
    tmp_path: Path,
) -> None:
    clip = grey_clip(tmp_path / "clip.mp4", 34)
    scheduler = Scheduler(runners())
    scheduler.order(_sheet(tmp_path, [clip]))

    first_steps = [scheduler.step(), scheduler.step()]
    stopped = scheduler.stop("run-1")

    assert first_steps == [[], []]
    assert stopped == [Ended(subject="run-1", outcome=JobOutcome.STOPPED)]
    assert not scheduler.step()
