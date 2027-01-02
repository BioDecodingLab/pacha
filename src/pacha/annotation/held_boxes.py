"""The boxes that each person holds on the tracks of a sequence, read from Annotation's file.

A person holds the boxes that she placed, the ones that PACHA filled between them, and each box of
the detector that her screen showed and she left as it was (UC-09 main.2, D-799). Two rules read
them: the match of the tracks of one animal (``pacha.annotation.matched_tracks``) and the vote on
the animal's boxes (``pacha.annotation.voted_boxes``).
"""

import datetime as dt
import json
import sqlite3
import uuid
from collections import defaultdict
from collections.abc import Iterator, Mapping
from typing import Final

from pacha.annotation.consensus.matching import Frame, Rectangle
from pacha.annotation.consensus.whole_answers import BLANKS_OF_SEQUENCE, IS_WITHDRAWN
from pacha.annotation.ports import ModelReads
from pacha.annotation.shown_boxes import hidden_boxes
from pacha.shared_kernel.enumerations import BoxKind
from pacha.shared_kernel.identifiers import BoundingBoxId, MediaId, PersonId, SequenceId, TrackId

_OVERLAP_IN_FORCE: Final = (
    "SELECT r.box_match_overlap FROM consensus_rule r WHERE r.organisation_ruled IS NOT NULL"
    " AND r.organisation IN (SELECT o.organisation FROM field_of_a_sequence f"
    "  JOIN observation_field o ON o.id = f.field WHERE f.sequence = ?)"
)
# Who answered each track, as her records name it, and when her last answer on it arrived. An
# answer that does not count, or that still waits, tells nothing about the animals (D-370).
#
# An answer that her newer blank took the place of says nothing of the animal either (D-241).
_ANSWERED: Final = (
    f"WITH {BLANKS_OF_SEQUENCE}"  # noqa: S608  # nosec B608  # Joins constants only.
    " SELECT f.track, a.classified_by, MAX(o.arrived_at) FROM observation o"
    " JOIN answer a ON a.id = o.id"
    " JOIN field_of_a_sequence f ON f.id = COALESCE(o.named_field, o.field_of_a_sequence)"
    " WHERE o.sequence = :sequence AND a.counted = 1 AND o.arrived_at IS NOT NULL"
    f" AND f.track IS NOT NULL AND NOT {IS_WITHDRAWN} GROUP BY f.track, a.classified_by"
)
# The boxes of the answers that count, oldest first, so a later box of hers takes the place of an
# earlier one on its frame (D-241). A box's identifier opens with the time when its author wrote it
# (D-580), and that time counts here, never the arrival.
#
# CROSS JOIN fixes the order, so the read starts from the answers of the sequence whatever SQLite's
# planner would choose. A plan that starts from the boxes reads every box of the file for each
# sequence, and a change of the rule then misses its hour (QA-8).
_BOXES_OF_PEOPLE: Final = (
    f"WITH {BLANKS_OF_SEQUENCE}"  # noqa: S608  # nosec B608  # Joins constants only.
    " SELECT COALESCE(b.drawn_track, b.track), a.classified_by, b.kind, b.medium, b.instant, b.box,"
    f" {IS_WITHDRAWN} FROM observation o CROSS JOIN answer a ON a.id = o.id"
    " CROSS JOIN bounding_box b ON b.observation = o.id"
    " WHERE o.sequence = :sequence AND a.counted = 1"
    " AND b.arrived_at IS NOT NULL ORDER BY b.id"
)
# The boxes that the models hold on a track.
_BOXES_OF_MODELS: Final = (
    "SELECT b.id, b.medium, b.instant, b.box FROM bounding_box b"
    " JOIN observation o ON o.id = b.observation JOIN proposal p ON p.id = o.id"
    " WHERE b.track = ? AND o.arrived_at IS NOT NULL"
    " ORDER BY b.id"
)


class HeldBoxes:
    """Reads the boxes that people hold in a sequence, by the track that their records name."""

    def __init__(self, connection: sqlite3.Connection, models: ModelReads | None) -> None:
        """Keep the connection to the module's own file and the reader of the models.

        Args:
            connection: The connection to Annotation's own file, inside the transaction.
            models: Reads the thresholds that decided which of the detector's boxes a person saw.
                None where no reader is wired, and then nobody holds a box of the detector.
        """
        self._connection = connection
        self._models = models

    def least_overlap(self, sequence: SequenceId) -> float | None:
        """Give the overlap from which the rule in force takes two boxes for one.

        Args:
            sequence: A sequence of the organisation that the rule governs.

        Returns:
            The overlap, from 0 to 1, or None while no rule governs the sequence.
        """
        row = self._connection.execute(_OVERLAP_IN_FORCE, (str(sequence),)).fetchone()
        return None if row is None else float(row[0])

    def answered(self, sequence: SequenceId) -> defaultdict[TrackId, dict[PersonId, dt.datetime]]:
        """Give who answered each track, and when her last answer on it arrived.

        Args:
            sequence: The sequence.

        Returns:
            The arrival of each person's last counted answer, by the track that her records name. A
            person who answered a blank since has none.
        """
        answered: defaultdict[TrackId, dict[PersonId, dt.datetime]] = defaultdict(dict)
        for track, person, last in self._connection.execute(_ANSWERED, {"sequence": str(sequence)}):
            answered[TrackId(uuid.UUID(str(track)))][PersonId(uuid.UUID(str(person)))] = (
                dt.datetime.fromisoformat(str(last))
            )
        return answered

    def placed(
        self, sequence: SequenceId
    ) -> defaultdict[TrackId, dict[PersonId, dict[Frame, Rectangle]]]:
        """Give the boxes that each person placed, or that PACHA filled between hers.

        Her newer blank ends the boxes that she placed before it. They hold again once she answers
        the same animal, whose track still shows them (D-241).

        Args:
            sequence: The sequence.

        Returns:
            The box of each frame, by the track that her records name and by person.
        """
        placed: defaultdict[TrackId, dict[PersonId, dict[Frame, Rectangle]]] = defaultdict(dict)
        filled: defaultdict[TrackId, dict[PersonId, dict[Frame, Rectangle]]] = defaultdict(dict)
        for track, person, kind, frame, box in self._standing_boxes(sequence):
            kept = filled if kind == BoxKind.FILLED.value else placed
            kept[track].setdefault(person, {})[frame] = box
        # A box that she placed says more than one that PACHA filled from hers.
        for track, people in filled.items():
            for person, frames in people.items():
                placed[track][person] = {**frames, **placed[track].get(person, {})}
        return placed

    def _standing_boxes(
        self, sequence: SequenceId
    ) -> Iterator[tuple[TrackId, PersonId, str, Frame, Rectangle]]:
        rows = self._connection.execute(_BOXES_OF_PEOPLE, {"sequence": str(sequence)}).fetchall()
        # Few sequences hold a blank, so the others need no second read.
        answered = self.answered(sequence) if any(row[-1] for row in rows) else {}
        for track, person, kind, medium, instant, box, withdrawn in rows:
            drawn, author = TrackId(uuid.UUID(str(track))), PersonId(uuid.UUID(str(person)))
            if not withdrawn or author in answered.get(drawn, {}):
                yield drawn, author, str(kind), frame_of(medium, instant), rectangle_of(box)

    def on_detected(
        self,
        sequence: SequenceId,
        track: TrackId,
        seen_by: Mapping[PersonId, dt.datetime],
        placed: Mapping[PersonId, Mapping[Frame, Rectangle]],
    ) -> dict[PersonId, dict[Frame, Rectangle]]:
        """Give each person's boxes on a detector's track, hers before the ones she kept.

        Args:
            sequence: The track's sequence.
            track: The detector's track.
            seen_by: Who answered the track, as ``answered`` gives it.
            placed: The boxes that people placed on it, as ``placed`` gives them.

        Returns:
            The box of each frame, by person.
        """
        held = self._kept(sequence, track, seen_by)
        for person, hers in placed.items():
            held[person] = {**held.get(person, {}), **hers}
        return held

    def _kept(
        self, sequence: SequenceId, track: TrackId, seen_by: Mapping[PersonId, dt.datetime]
    ) -> dict[PersonId, dict[Frame, Rectangle]]:
        """Give the detector's boxes that each person left as they were on a track she answered.

        A box that she left alone is a box she kept, and no record says so (UC-09 main.2, D-799).
        Her last answer on the track tells which boxes her screen showed then (UC-26 V3).
        """
        if self._models is None or not seen_by:
            return {}
        rows = self._connection.execute(_BOXES_OF_MODELS, (str(track),)).fetchall()
        kept: dict[PersonId, dict[Frame, Rectangle]] = {}
        for person, moment in seen_by.items():
            unseen = hidden_boxes(
                self._connection,
                self._models,
                sequence,
                person,
                at=moment,
            )
            kept[person] = {
                frame_of(medium, instant): rectangle_of(box)
                for identifier, medium, instant, box in rows
                if BoundingBoxId(uuid.UUID(str(identifier))) not in unseen.boxes
            }
        return kept


def frame_of(medium: object, instant: object) -> Frame:
    """Read the frame of a box from its stored medium and instant."""
    return MediaId(uuid.UUID(str(medium))), None if instant is None else int(str(instant))


def rectangle_of(stored: object) -> Rectangle:
    """Read a box from its stored text."""
    left, top, width, height = json.loads(str(stored))
    return float(left), float(top), float(width), float(height)
