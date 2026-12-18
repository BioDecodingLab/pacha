"""The filling model of the worker: it follows an animal from a box and fills a track between two.

An annotator draws a box on one frame, and PACHA follows the animal back and forward until it
leaves the frame, or it fills the stretch between two boxes of a track (UC-02 V1, V14). The
filling model is EdgeTAM (D-469). The worker reads it in the form of a tracker in ONNX, which is
the form that W16 of docs/design/models-and-datasets.md fixes: three inputs, the reference frame
[1, 3, S, S], its box [1, 4] and the frame to search [1, 3, S, S], each frame an RGB image scaled
to 0 to 1; and two outputs, ``found``, the box in the searched frame [1, 4], and ``score`` [1]. A
box is the animal's x, y, width and height, each relative to its frame. The release wraps
EdgeTAM's own export into that form, so the worker never holds a second copy of EdgeTAM's memory
logic.

The job lists a sequence's media in the camera's order and the known boxes in time order. A clip
yields one frame every 0.1 s, the spacing of the use case's examples, plus each instant of a known
box. Between two known boxes, one pass follows the animal forward from the first and another
backward from the second, and each frame takes the average of the two weighted by its distance
from the box that the pass started at, so the filled boxes meet the known boxes without a jump.
Before the first known box and after the last one, a single pass follows the animal until the
model loses it, since the track ends where the animal leaves the frame (UC-02 V1.3). A frame where
the model finds nothing stays empty, and PACHA fills no gap by itself (UC-02 V14.4).
"""

import datetime as dt
import itertools
from collections.abc import Generator, Sequence
from dataclasses import dataclass, field
from fractions import Fraction
from pathlib import Path
from typing import TYPE_CHECKING, Final, Protocol

import av
import numpy as np
import numpy.typing as npt
import onnxruntime  # type: ignore[import-untyped]  # ONNX Runtime has no types; Tracker has.
from PIL import Image

from pacha.models.worker_messages import (
    Filled,
    FromWorker,
    JobSheet,
    KnownBox,
    MediumUnread,
    is_clip,
)
from pacha.shared_kernel.dtos import Box
from pacha_worker.detection import UNREADABLE, onnx_file, open_photo, usable_cores
from pacha_worker.scheduler import Steps

if TYPE_CHECKING:
    from collections.abc import Callable

FILL_STEP: Final = dt.timedelta(milliseconds=100)
"""The time between two frames that the worker fills on a clip.

The design gives no frame rate, and the use cases' examples keep a box every tenth of a second
(UC-02 V14), so the code takes ten frames a second whatever the camera's rate.
"""

_MICROSECONDS: Final = 1_000_000
_EXACT: Final = dt.timedelta(milliseconds=1)
"""Two instants closer than this are the same frame."""

type Pixels = npt.NDArray[np.uint8]
"""A frame resized to the model's square input, height by width by three channels."""


@dataclass(frozen=True, slots=True)
class Tracked:
    """Where the model found the animal in one frame.

    Attributes:
        box: The animal's rectangle relative to the frame.
        score: The model's confidence, between 0 and 1.
    """

    box: Box
    score: float


class Tracker(Protocol):
    """A loaded filling model that finds an animal again in a later or earlier frame."""

    def track(self, reference: Pixels, box: Box, frame: Pixels) -> Tracked:
        """Find the animal of ``box`` in ``reference`` again in ``frame``.

        Args:
            reference: The frame that holds the animal at ``box``.
            box: The animal's rectangle in ``reference``.
            frame: The frame to search.

        Returns:
            Where the model found the animal, with its score.
        """


type TrackerLoader = Callable[[Path, int], Tracker]
"""Loads a tracker from its weights for an input of the given side."""


class OnnxTracker:
    """The filling model loaded once from its ONNX file, as W16 of the design page describes it.

    Attributes:
        input_size: The side of the model's square input, in pixels.
    """

    def __init__(self, weights: Path, input_size: int) -> None:
        """Load the model into an ONNX Runtime session on the processor.

        Args:
            weights: The model's ONNX file.
            input_size: The side of the model's square input, in pixels.
        """
        options = onnxruntime.SessionOptions()
        options.intra_op_num_threads = usable_cores()
        options.inter_op_num_threads = 1
        self._session = onnxruntime.InferenceSession(
            str(weights), sess_options=options, providers=["CPUExecutionProvider"]
        )
        self.input_size = input_size

    def track(self, reference: Pixels, box: Box, frame: Pixels) -> Tracked:
        """Find the animal of ``box`` in ``reference`` again in ``frame``.

        Args:
            reference: The frame that holds the animal at ``box``.
            box: The animal's rectangle in ``reference``.
            frame: The frame to search.

        Returns:
            Where the model found the animal, with its score.
        """
        asked = {
            "reference": _scaled(reference),
            "box": np.array(
                [[box.bbox_x, box.bbox_y, box.bbox_width, box.bbox_height]], dtype=np.float32
            ),
            "frame": _scaled(frame),
        }
        found, score = self._session.run(["found", "score"], asked)
        x, y, width, height = (float(value) for value in np.asarray(found).reshape(4))
        return Tracked(within_frame(x, y, width, height), float(np.asarray(score).reshape(-1)[0]))


def _scaled(pixels: Pixels) -> npt.NDArray[np.float32]:
    """Turn a frame into the model's input: channels first, values from 0 to 1."""
    return (pixels.transpose(2, 0, 1)[np.newaxis] / 255.0).astype(np.float32)


def within_frame(x: float, y: float, width: float, height: float) -> Box:
    """Cut a rectangle to the part of it that lies in its frame.

    Every box of PACHA lies between 0 and 1 on both axes, and the model may see an animal leave the
    frame by one edge, so the box keeps the part that still shows.

    Args:
        x: The rectangle's left edge relative to the frame, which may lie outside it.
        y: The rectangle's top edge relative to the frame.
        width: The rectangle's width relative to the frame.
        height: The rectangle's height relative to the frame.

    Returns:
        The part of the rectangle inside the frame; a rectangle wholly outside has no area.
    """
    left, top = min(max(x, 0.0), 1.0), min(max(y, 0.0), 1.0)
    right, bottom = min(max(x + width, 0.0), 1.0), min(max(y + height, 0.0), 1.0)
    return Box(
        bbox_x=left,
        bbox_y=top,
        bbox_width=max(right - left, 0.0),
        bbox_height=max(bottom - top, 0.0),
    )


@dataclass(slots=True)
class Trackers:
    """The trackers that the worker keeps loaded, so a second job finds its model ready.

    Attributes:
        load: Loads a tracker that is not kept yet.
    """

    load: TrackerLoader = OnnxTracker
    _kept: dict[tuple[Path, int], Tracker] = field(default_factory=dict)

    def of(self, sheet: JobSheet) -> Tracker:
        """Give the tracker of a job sheet, loading it unless it is kept.

        Args:
            sheet: A sheet whose weights hold exactly one ONNX file.

        Returns:
            The loaded tracker.
        """
        key = (onnx_file(sheet), sheet.settings.input_size)
        if key not in self._kept:
            self._kept[key] = self.load(*key)
        return self._kept[key]


@dataclass(frozen=True, slots=True)
class Slot:
    """One frame of the course, which a pass reads or fills.

    Attributes:
        medium: The medium that holds the frame.
        instant: How far into a clip the frame lies; None for a photo.
    """

    medium: Path
    instant: dt.timedelta | None


def course_of(sheet: JobSheet, lengths: "Callable[[Path], dt.timedelta]") -> list[Slot]:
    """List the frames of a sheet in order: each photo, and each clip's grid and known instants.

    Args:
        sheet: The job sheet; its known boxes add their instants to the clips' grids.
        lengths: Gives the length of a clip.

    Returns:
        The frames in the camera's order, a clip's frames in the order of their instants.
    """
    slots: list[Slot] = []
    for medium in sheet.media_paths:
        if not is_clip(medium):
            slots.append(Slot(medium, None))
            continue
        length = lengths(medium)
        instants = {FILL_STEP * step for step in range(int(length / FILL_STEP) + 1)}
        instants = {each for each in instants if each < length or each == dt.timedelta(0)}
        known = {
            each.frame.instant
            for each in sheet.known
            if each.frame.medium == medium and each.frame.instant is not None
        }
        kept = [each for each in instants if all(abs(each - other) >= _EXACT for other in known)]
        slots.extend(Slot(medium, instant) for instant in sorted({*kept, *known}))
    return slots


def clip_length(path: Path) -> dt.timedelta:
    """Read how long a clip runs.

    Args:
        path: The clip's file.

    Returns:
        The clip's length, from its container, or from its last frame when the container has none.
    """
    with av.open(str(path)) as container:
        if container.duration is not None:
            return dt.timedelta(microseconds=container.duration)
        stream = container.streams.video[0]
        last = dt.timedelta(0)
        for frame in container.decode(stream):
            last = max(last, _instant_of(frame))
        return last + FILL_STEP


def _instant_of(frame: av.VideoFrame) -> dt.timedelta:
    """Give how far into its clip a decoded frame lies."""
    pts = frame.pts if frame.pts is not None else 0
    seconds = Fraction(pts) * frame.time_base
    return dt.timedelta(microseconds=round(seconds * _MICROSECONDS))


@dataclass(slots=True)
class Frames:
    """Reads the frames of a course, each once, resized to the model's square input.

    Attributes:
        size: The side of the model's square input, in pixels.
        slots: The frames of the course.
    """

    size: int
    slots: Sequence[Slot]
    _kept: dict[Slot, Pixels | None] = field(default_factory=dict)
    unread: dict[Path, str] = field(default_factory=dict)

    def image(self, slot: Slot) -> Pixels | None:
        """Give a frame's pixels, or None when its medium cannot be read.

        Args:
            slot: A frame of the course.

        Returns:
            The frame resized to the input, or None for an unreadable medium, whose reason waits
            in ``unread`` for the job to report once.
        """
        if slot not in self._kept:
            self._read(slot.medium)
        return self._kept[slot]

    def _read(self, medium: Path) -> None:
        """Read a medium whole: a photo, or every frame of a clip that the course holds."""
        mine = [slot for slot in self.slots if slot.medium == medium]
        try:
            if is_clip(medium):
                found = self._clip(medium, [slot.instant or dt.timedelta(0) for slot in mine])
                for slot, pixels in zip(mine, found, strict=True):
                    self._kept[slot] = pixels
            else:
                self._kept[mine[0]] = self._resized(open_photo(medium))
        except (*UNREADABLE, av.FFmpegError) as error:
            self.unread[medium] = str(error)
            for slot in mine:
                self._kept[slot] = None

    def _clip(self, medium: Path, instants: list[dt.timedelta]) -> list[Pixels]:
        """Decode a clip once and keep, for each wanted instant, the decoded frame nearest to it."""
        best: dict[int, tuple[dt.timedelta, Image.Image]] = {}
        with av.open(str(medium)) as container:
            for frame in container.decode(container.streams.video[0]):
                moment = _instant_of(frame)
                for index, wanted in enumerate(instants):
                    gap = abs(moment - wanted)
                    if index not in best or gap < best[index][0]:
                        best[index] = (gap, frame.to_image())  # type: ignore[no-untyped-call]  # PyAV 19 leaves to_image untyped.
        if len(best) < len(instants):
            problem = f"the clip {medium.name} holds no frame to read"
            raise av.FFmpegError(0, problem)
        return [self._resized(best[index][1]) for index in range(len(instants))]

    def _resized(self, photo: Image.Image) -> Pixels:
        return np.asarray(photo.convert("RGB").resize((self.size, self.size)), dtype=np.uint8)


@dataclass(frozen=True, slots=True)
class Fill:
    """Follows an animal from the known boxes of a job sheet and fills the track between them.

    Attributes:
        trackers: The filling models kept loaded.
        lengths: Gives the length of a clip; the container's by default.
    """

    trackers: Trackers
    lengths: "Callable[[Path], dt.timedelta]" = clip_length

    def __call__(self, sheet: JobSheet) -> Steps:
        """Fill the sheet's track.

        Args:
            sheet: A sheet of kind FillTrack with at least one known box.

        Yields:
            Nothing for each frame a pass reads, then the reason of each medium that could not be
            read, then the box of each frame that the model filled, in time order.

        Raises:
            ValueError: A known box lies on a frame that the sheet's media do not hold.
        """
        tracker = self.trackers.of(sheet)
        slots = course_of(sheet, self.lengths)
        frames = Frames(sheet.settings.input_size, slots)
        floor = sheet.settings.lowest_score
        starts = [(_slot_of(slots, known), known.box) for known in sheet.known]
        found: dict[int, Tracked] = {}
        for lower, upper in itertools.pairwise(starts):
            found.update((yield from _fill_between(tracker, frames, (lower, upper), floor)))
        found.update((yield from _follow_outward(tracker, frames, sheet, starts, floor)))
        yield from _report(sheet, frames, found)


def _fill_between(
    tracker: Tracker,
    frames: Frames,
    ends: tuple[tuple[int, Box], tuple[int, Box]],
    floor: float,
) -> Generator[None, None, dict[int, Tracked]]:
    """Fill the frames between two known boxes with a pass from each and mix the two.

    Args:
        tracker: The filling model.
        frames: The frames of the course.
        ends: The index of each known box's frame and its rectangle, the earlier one first.
        floor: The lowest score of a box to keep.

    Returns:
        The box of each frame between the two that the passes found.
    """
    (lower, from_lower), (upper, from_upper) = ends
    forward = yield from _walk(tracker, frames, (lower, from_lower), range(lower + 1, upper), floor)
    backward = yield from _walk(
        tracker, frames, (upper, from_upper), range(upper - 1, lower, -1), floor
    )
    return _blended(forward, backward, lower, upper)


def _follow_outward(
    tracker: Tracker,
    frames: Frames,
    sheet: JobSheet,
    starts: Sequence[tuple[int, Box]],
    floor: float,
) -> Generator[None, None, dict[int, Tracked]]:
    """Follow the animal beyond the first known box and beyond the last, where the sheet asks.

    Args:
        tracker: The filling model.
        frames: The frames of the course.
        sheet: The job sheet, whose first and last known boxes say whether to follow.
        starts: The index of each known box's frame and its rectangle, in time order.
        floor: The lowest score of a box to keep.

    Returns:
        The box of each frame that a pass reached before the first known box or after the last.
    """
    found: dict[int, Tracked] = {}
    first, last = starts[0], starts[-1]
    if sheet.known[0].follow:
        found.update((yield from _walk(tracker, frames, first, range(first[0] - 1, -1, -1), floor)))
    if sheet.known[-1].follow:
        after = range(last[0] + 1, len(frames.slots))
        found.update((yield from _walk(tracker, frames, last, after, floor)))
    return found


def _report(
    sheet: JobSheet, frames: Frames, found: dict[int, Tracked]
) -> Generator[FromWorker, None, None]:
    """Report each medium that could not be read, then the box of each frame that was filled.

    Args:
        sheet: The job sheet, whose subject names every message.
        frames: The frames of the course, which know the media that failed to open.
        found: The box of each filled frame, by its index in the course.

    Yields:
        The reason of each unread medium, then each filled box in time order.
    """
    for medium, reason in frames.unread.items():
        yield MediumUnread(subject=sheet.subject, medium=medium, reason=reason)
    for index in sorted(found):
        slot = frames.slots[index]
        yield Filled(
            subject=sheet.subject,
            medium=slot.medium,
            instant=slot.instant,
            box=found[index].box,
            score=found[index].score,
        )


def _walk(
    tracker: Tracker,
    frames: Frames,
    start: tuple[int, Box],
    indices: range,
    floor: float,
) -> Generator[None, None, dict[int, Tracked]]:
    """Follow the animal from a known box over some frames, until the model loses it.

    Each frame becomes the reference of the next, so the model never looks further than one step
    back. The pass ends at the first frame that cannot be read, that belongs to another series, or
    where the score falls under the floor: the animal has left the frame, or a person must place
    the next box. A fill stays inside the photos or inside one clip, never from one to the other
    (UC-02 V1.5), so a pass between two known boxes of different series finds nothing.

    Args:
        tracker: The filling model.
        frames: The frames of the course.
        start: The index of the known box's frame and its rectangle.
        indices: The indices of the frames to walk, in the order of the walk.
        floor: The lowest score of a box to keep.

    Returns:
        The box found on each frame the pass reached.
    """
    index, box = start
    series = _series(frames.slots[index])
    reference = frames.image(frames.slots[index])
    found: dict[int, Tracked] = {}
    for each in indices:
        if _series(frames.slots[each]) != series:
            break
        pixels = frames.image(frames.slots[each])
        yield None
        if reference is None or pixels is None:
            break
        tracked = tracker.track(reference, box, pixels)
        if tracked.score < floor:
            break
        found[each] = tracked
        reference, box = pixels, tracked.box
    return found


def _series(slot: Slot) -> Path | None:
    """Name the series of a frame: one clip is a series, and all the photos are another."""
    return slot.medium if slot.instant is not None else None


def _slot_of(slots: Sequence[Slot], known: KnownBox) -> int:
    """Find the frame of a known box in the course."""
    for index, slot in enumerate(slots):
        if slot.medium == known.frame.medium and slot.instant == known.frame.instant:
            return index
    problem = f"the known box on {known.frame.medium.name} lies on no frame of the sheet's media"
    raise ValueError(problem)


def _blended(
    forward: dict[int, Tracked], backward: dict[int, Tracked], lower: int, upper: int
) -> dict[int, Tracked]:
    """Join the two passes between two known boxes, each frame weighted by its distance.

    A frame near the lower box trusts the pass that started there, and a frame near the upper box
    trusts the other, so the filled boxes meet the known ones. A frame that only one pass reached
    keeps that pass's box, and a frame that neither reached stays empty.

    Args:
        forward: The boxes found by the pass from the lower box.
        backward: The boxes found by the pass from the upper box.
        lower: The index of the lower box's frame.
        upper: The index of the upper box's frame.

    Returns:
        The box of each frame between the two that the passes found.
    """
    joined: dict[int, Tracked] = {}
    for index in range(lower + 1, upper):
        early, late = forward.get(index), backward.get(index)
        if early is not None and late is not None:
            weight = (index - lower) / (upper - lower)
            joined[index] = Tracked(
                _mixed(early.box, late.box, weight), min(early.score, late.score)
            )
        elif early is not None:
            joined[index] = early
        elif late is not None:
            joined[index] = late
    return joined


def _mixed(early: Box, late: Box, weight: float) -> Box:
    """Mix two rectangles; a weight of 0 gives the first and 1 the second."""
    return Box(
        bbox_x=early.bbox_x * (1 - weight) + late.bbox_x * weight,
        bbox_y=early.bbox_y * (1 - weight) + late.bbox_y * weight,
        bbox_width=early.bbox_width * (1 - weight) + late.bbox_width * weight,
        bbox_height=early.bbox_height * (1 - weight) + late.bbox_height * weight,
    )
