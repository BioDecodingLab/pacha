"""Joins the boxes that a detector found in a sequence into tracks, one for each animal (D-288).

The detector looks at each photo alone, so its boxes do not say which ones show the same animal.
PACHA joins them once the run has read every medium of the sequence (D-478). The caller hands the
boxes of one category at a time, so a person never continues the track of an animal (D-468).

The rule follows ByteTrack, the tracker that D-470 fixes: the boxes at or above the detection
threshold go first, and the lower ones then fill the gaps of their tracks. One step is PACHA's own.
ByteTrack was chosen on clips, whose frames lie a fraction of a second apart, and two photos often
lie a second apart. In 3 of 23 measured pairs of photos with one animal, its two boxes overlapped
by less than ``LEAST_OVERLAP``. A box and a track that are both left over therefore join by the
nearest centres, or PACHA would count that animal twice. The arbiter decided this rule on 31
December 2026 (D-1114, reopenable).

For example, one deer on three photos, whose second and third boxes overlap by 0.1, gives one
track. Two deer side by side give two, because a track holds at most one box on a photo.
"""

import math
from collections import defaultdict
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Final

from pacha.models.worker_messages import BoxRanking
from pacha.shared_kernel.boxes import Frame, Rectangle, overlap

LEAST_OVERLAP: Final = 0.2
"""The overlap from which two boxes of neighbouring photos show one animal (D-1114)."""


@dataclass(frozen=True, slots=True)
class FoundBox:
    """One box that the detector found.

    Attributes:
        frame: The photo, or the clip with the instant of the frame in it.
        rectangle: Where the box lies on that frame.
        score: How sure the detector was.
        rankings: What each classifier of the run named the box, which the joining never reads.
    """

    frame: Frame
    rectangle: Rectangle
    score: float
    rankings: tuple[BoxRanking, ...] = ()


type _Track = dict[int, FoundBox]
"""The boxes of one track, each under the place of its frame in the order of capture."""

type _ByPlace = Mapping[int, Sequence[FoundBox]]
"""The boxes of each frame, under the frame's place in the order of capture."""

type _Closeness = Callable[[FoundBox, FoundBox], float | None]
"""How well a box continues a track, higher for better, or None when it cannot."""


def join_boxes(
    boxes: Iterable[FoundBox], order: Sequence[Frame], threshold: float
) -> list[tuple[FoundBox, ...]]:
    """Join the boxes of one category of a sequence into tracks.

    Args:
        boxes: The boxes, in any order. The order changes nothing in the result.
        order: Every frame of the sequence, in the order of capture.
        threshold: The detection threshold of the run (D-965).

    Returns:
        The boxes of each track, in the order of capture and at most one on each frame. The
        tracks with a box at or above the threshold come first, and the others hold none.
    """
    places = {frame: place for place, frame in enumerate(order)}
    sure: defaultdict[int, list[FoundBox]] = defaultdict(list)
    doubtful: defaultdict[int, list[FoundBox]] = defaultdict(list)
    for box in sorted(boxes, key=surest_first):
        kept = sure if box.score >= threshold else doubtful
        kept[places[box.frame]].append(box)
    shown = _followed(sure)
    left = _fill_gaps(shown, doubtful)
    return [tuple(track[place] for place in sorted(track)) for track in (*shown, *_followed(left))]


def surest_first(box: FoundBox) -> tuple[float, Rectangle]:
    """Order the boxes of one frame by score, and boxes of one score by where they lie.

    Args:
        box: The box.

    Returns:
        The key of the order, the same on every computer whatever order the worker gave.
    """
    return -box.score, box.rectangle


def _followed(by_place: _ByPlace) -> list[_Track]:
    """Follow each animal from frame to frame, by overlap and then by the nearest centre."""
    tracks: list[_Track] = []
    for place in sorted(by_place):
        waiting = list(tracks)
        alone = list(by_place[place])
        for closeness in (_overlap_of_one_animal, _nearness):
            waiting, alone = _join_closest(waiting, alone, place, closeness)
        tracks += [{place: box} for box in alone]
    return tracks


def _fill_gaps(tracks: Sequence[_Track], doubtful: _ByPlace) -> dict[int, list[FoundBox]]:
    """Give each track without a box on a frame the low box that overlaps it, and return the rest.

    Overlap alone decides here. A low box is often a leaf or a shadow, and the nearest centre
    would hand it to an animal that left the photo.
    """
    left: dict[int, list[FoundBox]] = {}
    for place in sorted(doubtful):
        without_box = [track for track in tracks if place not in track]
        _, alone = _join_closest(without_box, doubtful[place], place, _overlap_of_one_animal)
        if alone:
            left[place] = alone
    return left


def _join_closest(
    tracks: Sequence[_Track], boxes: Sequence[FoundBox], place: int, closeness: _Closeness
) -> tuple[list[_Track], list[FoundBox]]:
    """Join the closest track and box first, each at most once, and give what stays apart."""
    pairs = sorted(
        (-close, at, found)
        for at, track in enumerate(tracks)
        for found, box in enumerate(boxes)
        if (close := closeness(_nearest_box(track, place), box)) is not None
    )
    joined_tracks: set[int] = set()
    joined_boxes: set[int] = set()
    for _, at, found in pairs:
        if at not in joined_tracks and found not in joined_boxes:
            tracks[at][place] = boxes[found]
            joined_tracks.add(at)
            joined_boxes.add(found)
    return (
        [track for at, track in enumerate(tracks) if at not in joined_tracks],
        [box for found, box in enumerate(boxes) if found not in joined_boxes],
    )


def _nearest_box(track: _Track, place: int) -> FoundBox:
    """Give a track's last box before a frame, or its first one after when it starts later.

    A low box before the first sure one starts the track earlier. A new look with a lower
    threshold (UC-02 V16) then finds the same first box, and the track keeps its identifier.
    """
    before = [other for other in track if other < place]
    return track[max(before) if before else min(track)]


def _overlap_of_one_animal(last: FoundBox, box: FoundBox) -> float | None:
    shared = overlap(last.rectangle, box.rectangle)
    return shared if shared >= LEAST_OVERLAP else None


def _nearness(last: FoundBox, box: FoundBox) -> float:
    return -math.dist(_centre(last.rectangle), _centre(box.rectangle))


def _centre(rectangle: Rectangle) -> tuple[float, float]:
    left, top, width, height = rectangle
    return left + width / 2, top + height / 2
