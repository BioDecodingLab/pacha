"""The rules that choose which boxes the filling model starts from and which it replaces.

These functions read no file and call no service, so a test arranges plain values (C15 of D-1066).
A track's boxes come from three makers: a person places a box, the detector proposes one, and the
filling model fills one (D-469). A placed box starts the model only from the boxes that a person
placed or the detector proposed, and the model replaces only the boxes that it filled before
(UC-02 V14.2). A stretch starts from the box on each end, whoever made it (UC-02 V14.3).

Several annotators may answer on one track, and each keeps her own boxes (UC-02 V14.2). A plan
therefore reads only the boxes of the annotator who placed the box or asked for the stretch, and
the detector's boxes, which belong to no annotator.

The use case says where it fills: «inside the photos or inside the clip, never from one to the
other» (UC-02 V1.5). The photos of a sequence therefore form one series in the camera's order, and
each clip is a series of its own.
"""

import datetime as dt
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final

from pacha.shared_kernel.dtos import Box
from pacha.shared_kernel.enumerations import BoxKind
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    MediaId,
    ObservationId,
    PersonId,
    RecordId,
)

type FrameKey = tuple[int, int]
"""Where a frame lies in a sequence: the place of its medium, then the microseconds into a clip."""

_PHOTOS: Final = None
"""The series of every photo of a sequence; a clip's series is its medium."""


@dataclass(frozen=True, slots=True)
class MirroredBox:  # pylint: disable=too-many-instance-attributes  # One attribute for each column of track_box that a rule reads.
    """One box record of a track, as the module's file mirrors it.

    Attributes:
        record: The box's record, which is the box's identifier.
        medium: The medium of the box's frame.
        instant: Microseconds into a clip, or None for a photo.
        box: The rectangle relative to the medium.
        kind: Who made the box.
        score: The model's score, or None for a box that a person placed.
        observation: The answer that holds the box.
        assignment: The assignment that judges the box.
        author: The annotator who made the answer.
        recorded_at: When the record was made (D-371).
    """

    record: RecordId
    medium: MediaId
    instant: int | None
    box: Box
    kind: BoxKind
    score: float | None
    observation: ObservationId
    assignment: AssignmentId
    author: PersonId
    recorded_at: dt.datetime


@dataclass(frozen=True, slots=True)
class Course:
    """The media of one sequence in the camera's order, which orders the frames of a track.

    Attributes:
        media: The sequence's media in the camera's order.
        clips: The media among them that are clips.
    """

    media: Sequence[MediaId]
    clips: frozenset[MediaId]

    def key(self, medium: MediaId, instant: int | None) -> FrameKey | None:
        """Give where a frame lies, or None for a medium that this computer does not hold.

        Args:
            medium: The medium of the frame.
            instant: Microseconds into a clip, or None for a photo.

        Returns:
            The place of the medium and the instant, so keys sort in time order.
        """
        if medium not in self.media:
            return None
        return (list(self.media).index(medium), 0 if instant is None else instant)

    def series(self, medium: MediaId) -> MediaId | None:
        """Name the series of a medium: the clip itself, or None for the photos."""
        return medium if medium in self.clips else _PHOTOS


@dataclass(frozen=True, slots=True)
class FillPlan:
    """What one job of the filling model starts from and what it replaces.

    Attributes:
        known: The boxes to start from and end at, in time order, at least one.
        follow_before: Whether the model follows the animal back from the first known box.
        follow_after: Whether the model follows the animal forward from the last known box.
        replaced: The boxes that the model filled before inside the span, which the new fill
            removes.
        span: The series and the frames, exclusive, that the new fill covers, from the earlier
            known box before the first to the next one after the last; None means no bound.
        anchor: The known box whose answer and assignment the new boxes take.
    """

    known: tuple[MirroredBox, ...]
    follow_before: bool
    follow_after: bool
    replaced: tuple[MirroredBox, ...]
    span: tuple[FrameKey | None, FrameKey | None]
    anchor: MirroredBox


def _ordered(course: Course, boxes: Sequence[MirroredBox]) -> list[tuple[FrameKey, MirroredBox]]:
    """Order boxes by their frames, dropping those of media that this computer does not hold."""
    found = [(course.key(each.medium, each.instant), each) for each in boxes]
    return sorted(
        ((key, each) for key, each in found if key is not None),
        key=lambda pair: (pair[0], pair[1].recorded_at, pair[1].record),
    )


def _hers(boxes: Sequence[MirroredBox], annotator: PersonId) -> list[MirroredBox]:
    """Keep the boxes of one annotator and the detector's, which belong to no annotator."""
    return [each for each in boxes if each.author == annotator or each.kind is BoxKind.DETECTED]


def _on_frames(
    course: Course, boxes: Sequence[MirroredBox], *, with_filled: bool
) -> dict[FrameKey, MirroredBox]:
    """Give the box that counts on each frame, of the boxes in the order of their records."""
    held: dict[FrameKey, MirroredBox] = {}
    for key, each in _ordered(course, boxes):
        if each.kind is BoxKind.FILLED and not with_filled:
            continue
        earlier = held.get(key)
        # A later box of one frame takes it from an earlier one, so a moved box replaces the one
        # it moves (UC-02 V14.1). A filled box never takes the frame of a box that a person placed
        # or the detector proposed, since the model starts from those (UC-02 V14.2).
        if earlier is None or each.kind is not BoxKind.FILLED or earlier.kind is BoxKind.FILLED:
            held[key] = each
    return held


def known_boxes(course: Course, boxes: Sequence[MirroredBox]) -> list[tuple[FrameKey, MirroredBox]]:
    """Give the box of each frame that the filling model may start from, in time order.

    A frame holds one box that counts. A box that a person placed or the detector proposed wins
    over one that the model filled, and of two such boxes the later record wins, so a moved box
    replaces the one it moves (UC-02 V14.1).

    Args:
        course: The camera's order of the sequence's media.
        boxes: The boxes of one annotator on a track that no removal or move hides.

    Returns:
        One box for each frame that has a placed or proposed box, with the frame's key.
    """
    return sorted(_on_frames(course, boxes, with_filled=False).items(), key=lambda pair: pair[0])


def placement_plan(
    course: Course, boxes: Sequence[MirroredBox], placed: RecordId
) -> FillPlan | None:
    """Plan the job that follows from a box a person placed and fills around it (UC-02 V14.2).

    The model starts from the placed box and from the nearest known box of the same annotator on
    each side inside the same series. It fills between them and follows the animal outward on a
    side that has no known box, so it changes nothing beyond those boxes and nothing of another
    annotator's.

    Args:
        course: The camera's order of the sequence's media.
        boxes: The boxes of the placed box's track that no removal or move hides, whoever made
            them.
        placed: The record of the placed box.

    Returns:
        The plan, or None when the box no longer counts: another box took its frame, a removal
        hid it, or its medium is not on this computer.
    """
    box = next((each for each in boxes if each.record == placed), None)
    if box is None:
        return None
    hers = _hers(boxes, box.author)
    known = known_boxes(course, hers)
    anchor = next((each for _, each in known if each.record == placed), None)
    if anchor is None:
        return None
    series = course.series(anchor.medium)
    same = [(key, each) for key, each in known if course.series(each.medium) == series]
    index = next(position for position, (_, each) in enumerate(same) if each is anchor)
    before = same[index - 1] if index > 0 else None
    after = same[index + 1] if index + 1 < len(same) else None
    chosen = [pair[1] for pair in (before, (None, anchor), after) if pair is not None]
    bounds = (None if before is None else before[0], None if after is None else after[0])
    return _plan(course, hers, chosen, anchor, bounds)


def stretch_plan(
    course: Course,
    boxes: Sequence[MirroredBox],
    ends: tuple[tuple[MediaId, int | None], tuple[MediaId, int | None]],
    annotator: PersonId,
) -> FillPlan | None:
    """Plan the job that refills the stretch between two boxes of one annotator (UC-02 V14.4).

    The box on each end bounds the job whatever its kind, since she marks a stretch «between two
    frames where the box is right» and PACHA may have filled either end (UC-02 V14.3).

    Args:
        course: The camera's order of the sequence's media.
        boxes: The boxes of the stretch's track that no removal or move hides, whoever made them.
        ends: The medium and instant of the two frames that end the stretch.
        annotator: The annotator who asked for the stretch.

    Returns:
        The plan, or None when she holds no box on a frame, or the ends lie in two series, since
        the model never fills from a photo to a clip.
    """
    hers = _hers(boxes, annotator)
    frames = _on_frames(course, hers, with_filled=True)
    first, last = (frames.get(course.key(*end) or (-1, -1)) for end in ends)
    if first is None or last is None:
        return None
    series = course.series(first.medium)
    if course.series(last.medium) != series:
        return None
    # The new boxes join the answer of an end that is hers, since a box of the detector belongs to
    # no answer of hers, while a box that the model filled for her carries her answer (UC-02
    # V14.4). When both ends are the detector's, the first end anchors the plan; FF10 of the
    # design page asks the task that brings the detector's boxes to give the plan her answer.
    detected = first.kind is BoxKind.DETECTED and last.kind is not BoxKind.DETECTED
    anchor = last if detected else first
    return _plan(
        course,
        hers,
        [first, last],
        anchor,
        (course.key(first.medium, first.instant), course.key(last.medium, last.instant)),
    )


def _plan(
    course: Course,
    boxes: Sequence[MirroredBox],
    known: Sequence[MirroredBox],
    anchor: MirroredBox,
    span: tuple[FrameKey | None, FrameKey | None],
) -> FillPlan:
    """Join the known boxes, the sides to follow and the boxes that the new fill replaces.

    A side with no bound has no known box beyond the plan's boxes, so the model follows the
    animal outward there until it loses it.
    """
    low, high = span
    series = course.series(anchor.medium)
    replaced = tuple(
        each
        for key, each in _ordered(course, boxes)
        if each.kind is BoxKind.FILLED
        and course.series(each.medium) == series
        and (low is None or key > low)
        and (high is None or key < high)
    )
    return FillPlan(tuple(known), low is None, high is None, replaced, span, anchor)
