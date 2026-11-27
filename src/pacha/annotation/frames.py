"""The order of the frames of a sequence, and the stretches of a track that this order defines.

A frame is one photo, or one instant of a clip (FrameRef). The annotator marks a stretch of a
track between two frames, and the commands of UC-02 V7 and V14 act on the boxes inside it. The
frames follow the camera's order of the sequence's media, and inside a clip the instant into the
clip (UC-02 main.2), so a stretch from photo 2 to 0:03,0 of the clip holds photo 3 and the clip's
first three seconds.
"""

import datetime as dt
import itertools
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Final

from pacha.shared_kernel.dtos import FrameRef, TrackStretch
from pacha.shared_kernel.errors import InvalidInputError
from pacha.shared_kernel.identifiers import MediaId

_FRAME_INPUT: Final = "frame"
_PHOTO: Final = dt.timedelta(0)


@dataclass(frozen=True, slots=True)
class FrameOrder:
    """The camera's order of the media of one sequence, which orders every frame on them.

    Attributes:
        media: The sequence's media in the camera's order.
    """

    media: tuple[MediaId, ...]

    def key(self, frame: FrameRef) -> tuple[int, dt.timedelta]:
        """Give the place of a frame: its medium's place in the sequence, then its instant.

        Args:
            frame: A frame of the sequence.

        Returns:
            The key that sorts the frames in the camera's order.

        Raises:
            InvalidInputError: When the frame lies on no medium of the sequence, which breaks the
                contracts' precondition that a frame lies on a medium of the sequence (I-12).
        """
        try:
            position = self.media.index(frame.medium)
        except ValueError as outside:
            message = f"medium {frame.medium} is no medium of the sequence"
            raise InvalidInputError(_FRAME_INPUT, message) from outside
        return position, _PHOTO if frame.instant is None else frame.instant

    def within(self, frame: FrameRef, stretch: TrackStretch) -> bool:
        """Tell whether a frame lies in a stretch, its two ends included (UC-02 V7.3, V14.3).

        Args:
            frame: The frame of a box.
            stretch: The stretch she marked, in either direction.

        Returns:
            True when the frame lies from one end to the other.
        """
        low, high = sorted((self.key(stretch.first), self.key(stretch.last)))
        return low <= self.key(frame) <= high

    def shared(
        self, given: Iterable[FrameRef], received: Iterable[FrameRef]
    ) -> tuple[FrameRef, ...]:
        """Give the frames that two groups of boxes both hold, in the camera's order.

        An animal has one box on a frame, so these frames refuse a give or a join (UC-02 V7.4).

        Args:
            given: The frames of the boxes that the act gives.
            received: The frames of the receiving animal's boxes.

        Returns:
            Each frame of both groups once.
        """
        return tuple(sorted(set(given) & set(received), key=self.key))

    def between_ends(self, frame: FrameRef, stretch: TrackStretch) -> bool:
        """Tell whether a frame lies strictly between the two ends of a stretch (UC-02 V14.4).

        Args:
            frame: The frame of a box.
            stretch: The stretch she asks PACHA to fill.

        Returns:
            True when the frame lies after one end and before the other.
        """
        low, high = sorted((self.key(stretch.first), self.key(stretch.last)))
        return low < self.key(frame) < high

    def run_from(self, start: FrameRef, frames: Iterable[FrameRef]) -> frozenset[FrameRef]:
        """Give the frames of a track from one frame on, up to the track's next gap or its end.

        UC-02 V14.4: when the animal is no longer seen, its boxes go from that frame to the next
        gap or the end of the track, and a box after the gap stays. The design gives Annotation
        no frame rate, so a clip's step is the smallest time between two boxes of the track on
        that clip, since the tracker and the filling model leave one box per frame (D-469). A
        longer time on the clip is a gap, and so is a skipped medium between two boxes.

        Args:
            start: The first frame from which the animal is no longer seen.
            frames: The frames on which the track has a box.

        Returns:
            The frames of the run, which start at the first box on or after the start.
        """
        ordered = sorted(set(frames), key=self.key)
        steps = _steps_of(ordered)
        first = self.key(start)
        run: list[FrameRef] = []
        for frame in ordered:
            if self.key(frame) < first:
                continue
            if run and not self._follows(run[-1], frame, steps):
                break
            run.append(frame)
        return frozenset(run)

    def _follows(
        self, earlier: FrameRef, later: FrameRef, steps: dict[MediaId, dt.timedelta]
    ) -> bool:
        # Two boxes on one clip follow each other within the clip's step; a box on the next
        # medium follows the last box of the previous one, since no medium lies between them.
        if earlier.medium == later.medium:
            gap = (later.instant or _PHOTO) - (earlier.instant or _PHOTO)
            return gap <= steps.get(earlier.medium, gap)
        return self.key(later)[0] == self.key(earlier)[0] + 1


def _steps_of(ordered: list[FrameRef]) -> dict[MediaId, dt.timedelta]:
    """Give each clip's step: the smallest time between two consecutive boxes on it."""
    steps: dict[MediaId, dt.timedelta] = {}
    for earlier, later in itertools.pairwise(ordered):
        if earlier.medium != later.medium:
            continue
        gap = (later.instant or _PHOTO) - (earlier.instant or _PHOTO)
        steps[earlier.medium] = min(steps.get(earlier.medium, gap), gap)
    return steps
