"""Which boxes of a model a sequence leaves out of a person's screen (UC-26 V3, D-965).

The stored result keeps every box down to a low score, and a screen shows a detected box only at
or above its detector's threshold, 0.2 while no expert set one (D-130, D-965). A box that the
sequence held at its first answer keeps the threshold in force then, so a later change neither
hides a box that was answered nor adds one (UC-26 V3.4). Every other box follows the threshold in
force, among them the boxes of a run that came after that answer, whose detector may be new
(UC-33 main, D-247, D-836). A recompute with settings of its own shows to the annotator who asked
for it alone, at the recompute's threshold (UC-02 V16.2, D-835). The boxes that a person placed or
kept in an answer are hers, and no threshold hides them. The expert's review shows every box of an
animal that it asks about and that this rule would leave with none (UC-16 main.2).
"""

import datetime as dt
import functools
import sqlite3
import uuid
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from typing import Final, Protocol

from pacha.shared_kernel.enumerations import BoxKind
from pacha.shared_kernel.identifiers import (
    BoundingBoxId,
    InferenceRunId,
    ModelId,
    PersonId,
    SequenceId,
    TrackId,
)
from pacha.shared_kernel.model_results import DEFAULT_DETECTION_THRESHOLD, RunSettings
from pacha.shared_kernel.views import identifier_list

# The boxes that a model's proposal holds. A person's answer keeps its own rows, so this join
# leaves them out. A proposal counts from its arrival, and while it waits, from the moment its run
# made it (D-1091).
_OF_THE_MODELS: Final = (
    "SELECT b.id, b.kind, b.score, p.proposed_by, p.inference_run,"
    " COALESCE(o.arrived_at, o.classification_timestamp) FROM bounding_box b"
    " JOIN track t ON t.id = b.track JOIN proposal p ON p.id = b.observation"
    " JOIN observation o ON o.id = p.id WHERE t.sequence = ?"
)
# The moments of the answers that answer the sequence. A discarded answer counts as none (D-521),
# and neither does one that the arrival check refused. A waiting answer takes the moment its
# author gave it, since it has no arrival yet (D-1091).
_ANSWER_MOMENTS: Final = (
    "SELECT COALESCE(o.arrived_at, o.classification_timestamp) FROM answer a"
    " JOIN observation o ON o.id = a.id WHERE o.sequence = ?1"
    " AND (o.arrived_at IS NOT NULL OR NOT ?2)"
    " AND (a.counted = 1 OR a.not_counted_reason IS NULL)"
    " AND a.id NOT IN (SELECT answer FROM discard_discarded_answers)"
)
# The tracks whose every box is hidden. A box that a removal ended is no box of the track any more
# (UC-02 V7.4), and a track that never had a box is not among them.
_EMPTIED: Final = (
    "SELECT b.track FROM bounding_box b JOIN track t ON t.id = b.track WHERE t.sequence = ?"
    " AND b.id NOT IN (SELECT removed FROM removal_record)"
    " GROUP BY b.track HAVING MIN(b.id IN (SELECT value FROM json_each(?))) = 1"
)


class ThresholdReads(Protocol):
    """The two reads of Models and datasets that judge a box."""

    def run_settings(self, runs: Iterable[InferenceRunId]) -> Mapping[InferenceRunId, RunSettings]:
        """Give how each run was made; an unknown run is left out."""

    def detection_threshold_at(self, detector: ModelId, at: dt.datetime | None) -> float | None:
        """Give the detector's threshold in force at a moment, or now for None."""


class RememberedThresholds:
    """Asks Models and datasets for each run and each threshold once, for one query.

    Every read opens the file of Models and datasets, about 9 ms on a loaded computer, and the
    sequences of a card share their run and their detector (QA-6). An object lives as long as one
    query, because an expert may set another threshold before the next (UC-26 V3).
    """

    def __init__(self, models: ThresholdReads) -> None:
        """Keep the view that the first question about each run and threshold reaches."""
        self._models = models
        self._runs: dict[InferenceRunId, RunSettings | None] = {}
        self._threshold_at = functools.cache(models.detection_threshold_at)

    def run_settings(self, runs: Iterable[InferenceRunId]) -> dict[InferenceRunId, RunSettings]:
        """Give how each run was made; an unknown run is left out."""
        asked = set(runs)
        unread = asked - self._runs.keys()
        if unread:
            found = self._models.run_settings(unread)
            self._runs |= {run: found.get(run) for run in unread}
        known = ((run, self._runs[run]) for run in asked)
        return {run: settings for run, settings in known if settings is not None}

    def detection_threshold_at(self, detector: ModelId, at: dt.datetime | None) -> float | None:
        """Give the detector's threshold in force at a moment, or now for None."""
        return self._threshold_at(detector, at)


@dataclass(frozen=True, slots=True)
class HiddenBoxes:
    """What a sequence leaves out of one person's screen.

    Attributes:
        boxes: The identifiers of the boxes that stay hidden.
        emptied: The tracks that lose every box that way, so the animal leaves the screen
            (UC-26 V3).
    """

    boxes: frozenset[BoundingBoxId]
    emptied: frozenset[TrackId]


@dataclass(frozen=True, slots=True)
class _ModelBox:
    """One box that a model's proposal holds, as the rule reads it.

    ``score`` is None for a box that the detector's threshold never judges: one that a model
    filled or one with no score. ``proposed_at`` is when the sequence got the box.
    """

    box: BoundingBoxId
    score: float | None
    detector: ModelId
    run: InferenceRunId
    proposed_at: dt.datetime


def hidden_boxes(
    connection: sqlite3.Connection,
    models: ThresholdReads | None,
    sequence: SequenceId,
    viewer: PersonId,
    *,
    at: dt.datetime | None = None,
) -> HiddenBoxes:
    """Pick the models' boxes of a sequence that a person's screen leaves out.

    Args:
        connection: Annotation's file.
        models: The view of Models and datasets, which a sequence with no model's box never reads.
        sequence: The sequence.
        viewer: Who looks.
        at: The arrival of an answer of hers, for the screen on which she gave it. The answers
            that still wait tell no threshold then, so every computer picks the same boxes
            (D-1091). None gives her screen of now.

    Returns:
        The boxes that stay hidden and the tracks that lose every box.

    Raises:
        RuntimeError: When the sequence holds a model's box and no view of the models was given.
    """
    boxes = _model_boxes_on(connection, sequence)
    if not boxes:
        return HiddenBoxes(frozenset(), frozenset())
    if models is None:
        message = "the models view is missing"
        raise RuntimeError(message)
    runs = models.run_settings({each.run for each in boxes})
    first = _first_answered_at(connection, sequence, arrived_only=at is not None)
    # Each read opens the file of Models and datasets, and a long clip holds many boxes of one
    # detector, so each threshold is read once.
    threshold_at = functools.cache(models.detection_threshold_at)
    hidden = frozenset(
        each.box
        for each in boxes
        if not _shows(each, runs.get(each.run), viewer, _moment_of(each, first, at), threshold_at)
    )
    listed = identifier_list(hidden)
    return HiddenBoxes(
        hidden,
        frozenset(
            TrackId(uuid.UUID(str(track)))
            for (track,) in connection.execute(_EMPTIED, (str(sequence), listed))
        ),
    )


def _moment_of(
    box: _ModelBox, first_answered_at: dt.datetime | None, at: dt.datetime | None
) -> dt.datetime | None:
    """Give the moment whose threshold judges a box, or None for the threshold of now."""
    held_then = first_answered_at is not None and box.proposed_at <= first_answered_at
    return first_answered_at if held_then else at


def _model_boxes_on(connection: sqlite3.Connection, sequence: SequenceId) -> list[_ModelBox]:
    return [
        _ModelBox(
            box=BoundingBoxId(uuid.UUID(str(box))),
            score=None if score is None or kind != BoxKind.DETECTED.value else float(str(score)),
            detector=ModelId(uuid.UUID(str(model))),
            run=InferenceRunId(uuid.UUID(str(run))),
            proposed_at=dt.datetime.fromisoformat(str(moment)),
        )
        for box, kind, score, model, run, moment in connection.execute(
            _OF_THE_MODELS, (str(sequence),)
        )
    ]


def _first_answered_at(
    connection: sqlite3.Connection, sequence: SequenceId, *, arrived_only: bool
) -> dt.datetime | None:
    moments = [
        dt.datetime.fromisoformat(str(moment))
        for (moment,) in connection.execute(_ANSWER_MOMENTS, (str(sequence), arrived_only))
    ]
    return min(moments, default=None)


def _shows(
    box: _ModelBox,
    run: RunSettings | None,
    viewer: PersonId,
    moment: dt.datetime | None,
    threshold_at: Callable[[ModelId, dt.datetime | None], float | None],
) -> bool:
    """Tell whether the viewer's screen shows a model's box."""
    # Another person's recompute shows to that person alone, whatever the box scores (UC-02 V16.2,
    # D-835).
    if run is not None and not run.shows_to(viewer):
        return False
    if box.score is None:
        return True
    return reaches_threshold(box.score, run, functools.partial(threshold_at, box.detector, moment))


def reaches_threshold(
    score: float, run: RunSettings | None, detector_threshold: Callable[[], float | None]
) -> bool:
    """Tell whether a detector's score reaches the threshold that judges it (UC-26 V3, D-965).

    A recompute with settings of its own is judged by its own threshold, and every other run by
    the detector's (D-835). Both are 0.2 while no expert had set one.

    Args:
        score: How sure the detector was.
        run: The settings of the run that scored it, or None when Models holds none.
        detector_threshold: Reads the detector's threshold, which a recompute with its own
            settings never asks for.

    Returns:
        True when the score reaches the threshold.
    """
    if run is not None and not run.usual_settings:
        threshold = run.detection_threshold
    else:
        threshold = detector_threshold()
    return score >= (DEFAULT_DETECTION_THRESHOLD if threshold is None else threshold)
