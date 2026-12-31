"""How the tracks of one animal count together in Annotation's file (UC-37, UC-09 main.2, D-366).

``pacha.annotation.consensus.matching`` finds the tracks that show one animal. This module reads
what that rule needs, and writes the match where the reads of the module find it. The arbiter
decided under D-1114, reopenable, how the tracks count:

- Each track that joins gets a row of ``removal_record`` whose ``counts_on`` names the track that
  stays. The reads that leave out a track that a person's join ended (UC-02 V7.4) leave this one
  out too. The reads that keep the fields of an ended track share the condition of
  ``joined_no_other`` in ``pacha.annotation.sequence_fields``.
- Its boxes and the rows that name its fields, such as an answer, a message or an escalation, move
  to the track that stays. ``drawn_track`` and ``named_field`` keep what each record names, so the
  rows go back when the tracks part (``count_rows_elsewhere`` of that module).

No record carries the match and no person's answer changes (D-241). The rows derive from the
records that arrived, so every computer writes the same ones (D-694, C52 of D-1079).
"""

import datetime as dt
import json
import sqlite3
import uuid
from collections import defaultdict
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from types import MappingProxyType
from typing import Final

from pydantic import JsonValue

from pacha.annotation.consensus.matching import Frame, Rectangle, TrackWork, match_tracks
from pacha.annotation.domain import (
    Answer,
    BatchAssignment,
    BoundingBox,
    ConsensusRule,
    Discard,
    FieldOfASequence,
    Message,
    RemovalRecord,
    Track,
)
from pacha.annotation.late_answers import LATE_ACTS_DECISION
from pacha.annotation.ports import ModelReads
from pacha.annotation.sequence_fields import (
    count_rows_elsewhere,
    count_rows_where_named,
    field_identifier,
    insert_field_row,
    let_answer_bring_refused_field,
)
from pacha.annotation.shown_boxes import hidden_boxes
from pacha.annotation.shown_records import set_locks_of_the_sequence, set_marks_of_showing
from pacha.shared_kernel.enumerations import BoxKind, TrackOrigin
from pacha.shared_kernel.files import to_column
from pacha.shared_kernel.identifiers import (
    BoundingBoxId,
    FieldOfASequenceId,
    MediaId,
    ObservationFieldId,
    PersonId,
    RecordId,
    SequenceId,
    TrackId,
)
from pacha.shared_kernel.records import Record
from pacha.shared_kernel.values import ArrivalKey

_OF_A_TRACK: Final = frozenset(
    {
        Track.record_type,
        FieldOfASequence.record_type,
        BoundingBox.record_type,
        Answer.record_type,
    }
)
"""The records whose body names the sequence of the track that they work on."""

_ANSWERS_UNDER: Final[Mapping[str, str]] = MappingProxyType(
    {Discard.record_type: "answers", LATE_ACTS_DECISION: "records"}
)
"""The records that change which answers count, with the key of the body that names the answers.

The match reads only the answers that count. A discard may therefore part two tracks, and a
coordinator who counts the discarded answers again joins the tracks once more (CE-7).
"""

# The sequence of what a removal names: an answer, a box or a track.
_SEQUENCE_OF_REMOVED: Final = (
    "SELECT sequence FROM observation WHERE id = ?1 UNION SELECT sequence FROM track"
    " WHERE id = ?1 UNION SELECT t.sequence FROM bounding_box b JOIN track t ON t.id = b.track"
    " WHERE b.id = ?1"
)
_SEQUENCES_OF_ANSWERS: Final = (
    "SELECT DISTINCT sequence FROM observation WHERE id IN (SELECT value FROM json_each(?))"
)
# A take that arrives after its answers may leave them out of the vote, and then out of the match
# (``pacha.annotation.late_answers.leave_out_of_take``).
_SEQUENCES_OF_TAKE: Final = (
    "SELECT DISTINCT o.sequence FROM observation o JOIN answer a ON a.id = o.id"
    " WHERE a.assignment = ?"
)
# Only a drawn track can join another, since two tracks of the detector never join.
_SEQUENCES_WITH_DRAWN_TRACKS: Final = "SELECT DISTINCT sequence FROM track WHERE origin = ?"
_LAST_OVERLAPS: Final = (
    "SELECT box_match_overlap FROM consensus_rule WHERE organisation = ?"
    " ORDER BY arrived_at DESC, arrived_record DESC LIMIT 2"
)
_OVERLAP_IN_FORCE: Final = (
    "SELECT r.box_match_overlap FROM consensus_rule r WHERE r.organisation_ruled IS NOT NULL"
    " AND r.organisation IN (SELECT o.organisation FROM field_of_a_sequence f"
    "  JOIN observation_field o ON o.id = f.field WHERE f.sequence = ?)"
)
# A track that a person's removal ended is no animal any more. The rows with ``counts_on`` are the
# match's own, so the rule reads the tracks they name again.
_TRACKS: Final = (
    "SELECT id, origin, arrived_at FROM track WHERE sequence = ?"
    " AND id NOT IN (SELECT removed FROM removal_record"
    "  WHERE counts_on IS NULL AND arrived_at IS NOT NULL)"
)
# Who answered each track, as her records name it, and when her last answer on it arrived. An
# answer that does not count, or that still waits, tells nothing about the animals (D-370).
_ANSWERED: Final = (
    "SELECT f.track, a.classified_by, MAX(o.arrived_at) FROM observation o"
    " JOIN answer a ON a.id = o.id"
    " JOIN field_of_a_sequence f ON f.id = COALESCE(o.named_field, o.field_of_a_sequence)"
    " WHERE o.sequence = ? AND a.counted = 1"
    " AND f.track IS NOT NULL GROUP BY f.track, a.classified_by"
)
# The boxes of the answers that count, oldest first, so a later box of hers takes the place of an
# earlier one on its frame (D-241). A box's identifier opens with the time when its author wrote it
# (D-580), and that time counts here, never the arrival.
_BOXES_OF_PEOPLE: Final = (
    "SELECT COALESCE(b.drawn_track, b.track), a.classified_by, b.kind, b.medium, b.instant, b.box"
    " FROM bounding_box b JOIN answer a ON a.id = b.observation JOIN observation o ON o.id = a.id"
    " WHERE o.sequence = ? AND a.counted = 1"
    " AND b.arrived_at IS NOT NULL ORDER BY b.id"
)
# The boxes that the models hold on a track.
_BOXES_OF_MODELS: Final = (
    "SELECT b.id, b.medium, b.instant, b.box FROM bounding_box b"
    " JOIN observation o ON o.id = b.observation JOIN proposal p ON p.id = o.id"
    " WHERE b.track = ? AND o.arrived_at IS NOT NULL"
    " ORDER BY b.id"
)
_STANDING: Final = (
    "SELECT r.removed, r.counts_on FROM removal_record r JOIN track t ON t.id = r.removed"
    " WHERE t.sequence = ? AND r.counts_on IS NOT NULL"
)
_COUNTS_ON: Final = (
    "SELECT counts_on FROM removal_record WHERE removed = ? AND counts_on IS NOT NULL"
)
# Of the tracks of one animal, the one that a person's own records name. Her answer opens with her
# first box, so her answers name every track that she drew, and the match joins no two tracks that
# she answered. An answer that she took back, or that a discard took out, names none any more.
_NAMED_BY: Final = (
    "SELECT t.id, t.origin FROM track t WHERE (t.id = :track OR t.id IN"
    "  (SELECT removed FROM removal_record WHERE counts_on = :track))"
    " AND EXISTS (SELECT 1 FROM field_of_a_sequence f JOIN observation o"
    "  ON f.id = COALESCE(o.named_field, o.field_of_a_sequence) JOIN answer a ON a.id = o.id"
    "  WHERE f.track = t.id AND o.sequence = t.sequence AND a.classified_by = :person"
    "  AND (a.counted = 1 OR o.arrived_at IS NULL)"
    "  AND a.id NOT IN (SELECT removed FROM removal_record))"
)

# A row that a match made here for a record that waits is on no other computer (``_join``), so it
# goes when the tracks part (D-694). A record that names the field itself and still waits brings the
# row again, because the bus hands each waiting record once more after every catch-up.
_FORGET_FIELDS_MADE_HERE: Final = (
    "DELETE FROM field_of_a_sequence WHERE track = ? AND made_here = 1"
)
# The joined track's field waits on this computer alone while neither its record nor an answer has
# arrived. A refused record of that field reached every computer, and so did the match's row.
_MARK_FIELD_MADE_HERE: Final = (
    "UPDATE field_of_a_sequence SET made_here = (SELECT 1 FROM field_of_a_sequence joined"
    "  WHERE joined.id = :joined AND joined.arrived_at IS NULL AND joined.refused = 0)"
    " WHERE id = :stays AND (made_here = 1 OR :made)"
)

type FieldRecordMaker = Callable[[SequenceId, ObservationFieldId, TrackId], Record]
"""Makes the record of a field that no record made, signed as the other records of her act."""


@dataclass(frozen=True, slots=True)
class AnimalsOfASequence:
    """The match of one sequence before and after a record.

    Attributes:
        sequence: The sequence.
        standing: Each track that joined an animal before, with the track on which it counts.
        found: The same, as the records that arrived give it now.
    """

    sequence: SequenceId
    standing: Mapping[TrackId, TrackId]
    found: Mapping[TrackId, TrackId]


def track_counted_on(connection: sqlite3.Connection, track: TrackId) -> TrackId:
    """Give the track on which a track counts, so that a screen loaded earlier still names it.

    Args:
        connection: The connection to Annotation's own file.
        track: The track that a caller names.

    Returns:
        The track of the animal that stays, or the same track when it joined no other.
    """
    row = connection.execute(_COUNTS_ON, (str(track),)).fetchone()
    return track if row is None else TrackId(uuid.UUID(str(row[0])))


def track_named_by(
    connection: sqlite3.Connection, person: PersonId, track: TrackId
) -> tuple[TrackId, TrackOrigin] | None:
    """Give the track by which a person's own records name an animal.

    Args:
        connection: The connection to Annotation's own file.
        person: The person.
        track: The track that her screen shows for the animal.

    Returns:
        Her track of the animal and who started it, or None when she did nothing on the animal.
    """
    row = connection.execute(_NAMED_BY, {"track": str(track), "person": str(person)}).fetchone()
    return None if row is None else (TrackId(uuid.UUID(str(row[0]))), TrackOrigin(str(row[1])))


def name_her_tracks(
    connection: sqlite3.Connection,
    author: PersonId,
    records: Sequence[Record],
    make_field_record: FieldRecordMaker | None,
) -> list[Record]:
    """Write the records of an act with the track that their author's earlier records name.

    Her screen shows the track that stays, which may be another person's. A record that named it
    would say that she told two animals apart, since her earlier records name her own track, and
    the match would end. A record therefore goes on naming her own track, and it counts on the
    animal all the same.

    Her act also writes the record of each field that she answers and that no record made: a field
    that her own track lacks, or one that the match alone made on the track that stays. Without
    that record her answer would lose its field once the tracks part (D-1091).

    Args:
        connection: The connection to Annotation's own file.
        author: Who acts.
        records: The records of the act, which name the tracks that her screen shows.
        make_field_record: Makes the record of a field that no record made. None for an act of the
            review, which may write no such record, and its answer then brings the field
            (pacha.annotation.answer_records).

    Returns:
        The records to write, with the record of each such field before them.
    """
    hers: dict[str, TrackId] = {}
    for shown in {text for each in records if (text := _track_named_in(each)) is not None}:
        named = track_named_by(connection, author, TrackId(uuid.UUID(shown)))
        if named is not None and str(named[0]) != shown:
            hers[shown] = named[0]
    renamed = [_named_with(each, hers) for each in records]
    # The doubt of a flagged answer names the answer's field, so it goes back with her answer when
    # the tracks part.
    fields = {
        old.body["field_of_a_sequence"]: new.body["field_of_a_sequence"]
        for old, new in zip(records, renamed, strict=True)
        if old.type == Answer.record_type
    }
    renamed = [_on_the_answered_field(each, fields) for each in renamed]
    if make_field_record is None:
        return renamed
    made = {_field_made_by(each) for each in renamed if each.type == FieldOfASequence.record_type}
    created: list[Record] = []
    for each in renamed:
        if each.type != Answer.record_type or each.body.get("track") is None:
            continue
        field = FieldOfASequenceId(uuid.UUID(str(each.body["field_of_a_sequence"])))
        if field not in made and not _has_record(connection, field):
            made.add(field)
            created.append(
                make_field_record(
                    SequenceId(uuid.UUID(str(each.body["sequence"]))),
                    ObservationFieldId(uuid.UUID(str(each.body["field"]))),
                    TrackId(uuid.UUID(str(each.body["track"]))),
                )
            )
    return [*created, *renamed]


class MatchedTracks:
    """Works out the animals of the sequences that a record touches, and writes their rows.

    The judge of the fields runs it between the record's own rows and the judgement, so that the
    vote reads each answer on the animal's one field (pacha.annotation.consensus.field_states). The
    preview of a decision on late answers runs it in the same place (pacha.annotation.rule_effect).
    """

    def __init__(self, connection: sqlite3.Connection, models: ModelReads | None) -> None:
        """Keep the connection to the module's own file and the reader of the models.

        Args:
            connection: The connection to Annotation's own file, inside the transaction.
            models: Reads the thresholds that decided which of the detector's boxes a person saw.
                None where no reader is wired, and then nobody holds a box of the detector.
        """
        self._connection = connection
        self._models = models

    def sequences_of(self, record: Record) -> frozenset[SequenceId]:
        """Name the sequences whose animals a record may change, before its handler runs.

        A counted removal deletes the row that tells its sequence, so the judge asks first.

        Args:
            record: The record about to be handled.

        Returns:
            The sequences, none for a record that names no sequence.
        """
        if record.type in _OF_A_TRACK:
            named = record.body.get("sequence")
            return frozenset() if named is None else frozenset({_sequence(named)})
        if record.type == RemovalRecord.record_type:
            found = self._connection.execute(
                _SEQUENCE_OF_REMOVED, (str(record.body.get("removed")),)
            )
        elif record.type in _ANSWERS_UNDER:
            answers = json.dumps(record.body.get(_ANSWERS_UNDER[record.type]))
            found = self._connection.execute(_SEQUENCES_OF_ANSWERS, (answers,))
        elif record.type == BatchAssignment.record_type:
            found = self._connection.execute(_SEQUENCES_OF_TAKE, (str(record.identifier),))
        else:
            return frozenset()
        return frozenset(_sequence(sequence) for (sequence,) in found)

    def work_out(
        self, record: Record, sequences: Iterable[SequenceId], arrival: ArrivalKey | None
    ) -> list[AnimalsOfASequence]:
        """Find the animals of the sequences once the record's own rows are written.

        A record that waits joins nothing and parts nothing, so its rows only follow the match
        that stands (D-370).

        Args:
            record: The record that was handled.
            sequences: What ``sequences_of`` named before.
            arrival: The record's arrival key, or None while it waits.

        Returns:
            The match of each sequence that has one, or had one before the record.
        """
        named = set(sequences)
        if record.type == ConsensusRule.record_type and self._changes_the_overlap(record):
            drawn = (TrackOrigin.DRAWN.value,)
            named |= {
                _sequence(sequence)
                for (sequence,) in self._connection.execute(_SEQUENCES_WITH_DRAWN_TRACKS, drawn)
            }
        return self.animals_of(named, arrival)

    def animals_of(
        self, sequences: Iterable[SequenceId], arrival: ArrivalKey | None
    ) -> list[AnimalsOfASequence]:
        """Find the animals of some sequences from the rows that the file holds now.

        Args:
            sequences: The sequences.
            arrival: The instant at which the match would hold, or None to keep the one that
                stands.

        Returns:
            The match of each sequence that has one, or had one before.
        """
        changes: list[AnimalsOfASequence] = []
        for sequence in sorted(sequences, key=str):
            standing = {
                TrackId(uuid.UUID(str(joined))): TrackId(uuid.UUID(str(stays)))
                for joined, stays in self._connection.execute(_STANDING, (str(sequence),))
            }
            found = standing if arrival is None else self._found_at(sequence, arrival)
            if standing or found:
                changes.append(AnimalsOfASequence(sequence, standing, found))
        return changes

    def fields_of(
        self, animals: Iterable[AnimalsOfASequence], arrival: ArrivalKey | None
    ) -> list[FieldOfASequenceId]:
        """Give the fields whose answers the match moves, on both sides of each pair.

        Args:
            animals: What ``work_out`` gave.
            arrival: The record's arrival key, or None while it waits.

        Returns:
            The fields to judge again, also those that the match is about to make. A record that
            waits changes no state, so it gives only the fields still to make (D-370).
        """
        fields: dict[FieldOfASequenceId, None] = {}
        for each in animals:
            for joined, stays in [*each.standing.items(), *each.found.items()]:
                for identifier, field in self._fields_on(joined).items():
                    fields[identifier] = None
                    fields[field_identifier(each.sequence, field, stays)] = None
        return [field for field in fields if arrival is not None or not self._has_row(field)]

    def keep(self, animals: Iterable[AnimalsOfASequence], arrival: ArrivalKey | None) -> None:
        """Write the match of each sequence, and move the rows of the tracks that it changes.

        Args:
            animals: What ``work_out`` gave.
            arrival: The arrival that made the match, or None while its record waits.
        """
        for each in animals:
            ended = [pair for pair in each.standing.items() if pair not in each.found.items()]
            moved: dict[FieldOfASequenceId, None] = {}
            for joined, stays in ended:
                moved |= dict.fromkeys((*self._put_back(joined), *self._fields_on(stays)))
                self._take_arrivals_from(stays)
                self._connection.execute(_FORGET_FIELDS_MADE_HERE, (str(stays),))
            for joined, stays in each.found.items():
                moved |= dict.fromkeys(self._join(each.sequence, joined, stays, arrival))
            for field in moved:
                let_answer_bring_refused_field(self._connection, field)
                # The answers and the acts of the coordinators now lie on this field together, or
                # no longer do, so its marks of blindness follow them (D-782).
                set_marks_of_showing(self._connection, field)
            if moved:
                # A field that leaves the reads, or comes back, changes how many fields a person
                # has to show before she showed the whole sequence (UC-52 main.4a).
                set_locks_of_the_sequence(self._connection, each.sequence)

    def _has_row(self, field: FieldOfASequenceId) -> bool:
        row = self._connection.execute(
            "SELECT 1 FROM field_of_a_sequence WHERE id = ?", (str(field),)
        ).fetchone()
        return row is not None

    def _changes_the_overlap(self, record: Record) -> bool:
        # The founding gives the first version before any track exists, so only a later version
        # can change the overlap.
        organisation = record.body.get("organisation")
        rows = self._connection.execute(_LAST_OVERLAPS, (str(organisation),)).fetchall()
        return len(set(rows)) > 1

    def _found_at(self, sequence: SequenceId, arrival: ArrivalKey) -> dict[TrackId, TrackId]:
        tracks = self._connection.execute(_TRACKS, (str(sequence),)).fetchall()
        overlap = self._connection.execute(_OVERLAP_IN_FORCE, (str(sequence),)).fetchone()
        if len(tracks) < 2 or overlap is None:  # noqa: PLR2004  # One track has no other to join.
            return {}
        answered = self._answered(sequence)
        boxes = self._boxes_of_people(sequence)
        works: list[TrackWork] = []
        for track, origin, arrived_at in _tracks_of(tracks):
            seen_by = answered[track]
            people = frozenset(seen_by) | frozenset(boxes[track])
            if origin == TrackOrigin.DETECTED.value:
                # The boxes that people kept there matter only beside another answered track.
                kept_by = seen_by if len(answered) > 1 else {}
                works.append(
                    TrackWork.by_detector(
                        track, people, self._boxes_held(sequence, track, kept_by, boxes[track])
                    )
                )
                continue
            if arrived_at is None:
                continue
            key = ArrivalKey(dt.datetime.fromisoformat(str(arrived_at)), RecordId(track))
            # A replay finds the row of every drawn track in the file from its start, and each
            # track joins only from its own arrival on, as it did the first time (D-1091).
            if key <= arrival:
                works.append(TrackWork.drawn(track, key, people, boxes[track]))
        return match_tracks(works, float(overlap[0]))

    def _answered(self, sequence: SequenceId) -> defaultdict[TrackId, dict[PersonId, dt.datetime]]:
        answered: defaultdict[TrackId, dict[PersonId, dt.datetime]] = defaultdict(dict)
        for track, person, last in self._connection.execute(_ANSWERED, (str(sequence),)):
            answered[TrackId(uuid.UUID(str(track)))][PersonId(uuid.UUID(str(person)))] = (
                dt.datetime.fromisoformat(str(last))
            )
        return answered

    def _boxes_of_people(
        self, sequence: SequenceId
    ) -> defaultdict[TrackId, dict[PersonId, dict[Frame, Rectangle]]]:
        placed: defaultdict[TrackId, dict[PersonId, dict[Frame, Rectangle]]] = defaultdict(dict)
        filled: defaultdict[TrackId, dict[PersonId, dict[Frame, Rectangle]]] = defaultdict(dict)
        for track, person, kind, medium, instant, box in self._connection.execute(
            _BOXES_OF_PEOPLE, (str(sequence),)
        ):
            kept = filled if kind == BoxKind.FILLED.value else placed
            hers = kept[TrackId(uuid.UUID(str(track)))].setdefault(
                PersonId(uuid.UUID(str(person))), {}
            )
            hers[_frame(medium, instant)] = _rectangle(box)
        # A box that she placed says more than one that PACHA filled from hers.
        for track, people in filled.items():
            for person, frames in people.items():
                placed[track][person] = {**frames, **placed[track].get(person, {})}
        return placed

    def _boxes_held(
        self,
        sequence: SequenceId,
        track: TrackId,
        seen_by: Mapping[PersonId, dt.datetime],
        placed: Mapping[PersonId, Mapping[Frame, Rectangle]],
    ) -> dict[PersonId, dict[Frame, Rectangle]]:
        """Give each person's boxes on a detector's track, hers before the ones she kept."""
        held = self._boxes_kept(sequence, track, seen_by)
        for person, hers in placed.items():
            held[person] = {**held.get(person, {}), **hers}
        return held

    def _boxes_kept(
        self, sequence: SequenceId, track: TrackId, seen_by: Mapping[PersonId, dt.datetime]
    ) -> dict[PersonId, dict[Frame, Rectangle]]:
        """Give the detector's boxes that each person left as they were on a track she answered.

        A box that she left alone is a box she kept, and no record says so (UC-09 main.2, D-799).
        Her last answer on the track tells which boxes her screen showed then (UC-26 V3).
        """
        if self._models is None:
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
                _frame(medium, instant): _rectangle(box)
                for identifier, medium, instant, box in rows
                if BoundingBoxId(uuid.UUID(str(identifier))) not in unseen.boxes
            }
        return kept

    def _fields_on(self, track: TrackId) -> dict[FieldOfASequenceId, ObservationFieldId]:
        return {
            FieldOfASequenceId(uuid.UUID(str(identifier))): ObservationFieldId(
                uuid.UUID(str(field))
            )
            for identifier, field in self._connection.execute(
                "SELECT id, field FROM field_of_a_sequence WHERE track = ? ORDER BY id",
                (str(track),),
            )
        }

    def _put_back(self, joined: TrackId) -> Iterable[FieldOfASequenceId]:
        """Give a track that parted from an animal its own boxes and the rows of its fields."""
        track = (str(joined),)
        self._connection.execute(
            "DELETE FROM removal_record WHERE removed = ? AND counts_on IS NOT NULL", track
        )
        self._connection.execute(
            "UPDATE bounding_box SET track = drawn_track, drawn_track = NULL WHERE drawn_track = ?",
            track,
        )
        fields = self._fields_on(joined)
        for field in fields:
            count_rows_where_named(self._connection, field)
        return fields

    def _take_arrivals_from(self, stays: TrackId) -> None:
        """Take back the arrivals that the match gave to the fields of a track.

        Another track that still counts there gives them again. Otherwise only an answer that
        names the field brings it, as it brings a field whose record was refused.
        """
        self._connection.execute(
            "UPDATE field_of_a_sequence SET arrived_at = NULL, arrived_by_match = NULL"
            " WHERE track = ? AND arrived_by_match = 1",
            (str(stays),),
        )

    def _join(
        self,
        sequence: SequenceId,
        joined: TrackId,
        stays: TrackId,
        arrival: ArrivalKey | None,
    ) -> list[FieldOfASequenceId]:
        """Count a track on another, and give the fields of the two between which rows moved."""
        # The row keeps the arrival that joined the track, which the draw reads as it reads the
        # arrival of a removal: the fields that stay enter the queue no earlier (D-1085).
        self._connection.execute(
            "INSERT OR IGNORE INTO removal_record (id, removed, arrived_at, counts_on)"
            " VALUES (?, ?, ?, ?)",
            (
                str(uuid.uuid5(joined, "annotation: the track counts on another")),
                str(joined),
                None if arrival is None else to_column(arrival.stamp),
                str(stays),
            ),
        )
        self._connection.execute(
            "UPDATE bounding_box SET drawn_track = track, track = ? WHERE track = ?",
            (str(stays), str(joined)),
        )
        # A track that joined another animal before went back first, so every row on its fields
        # names them. The rows stay until the field's own row exists, since an answer may arrive
        # before the record of its field (D-1091).
        moved: list[FieldOfASequenceId] = []
        for identifier, field in self._fields_on(joined).items():
            counted_on = field_identifier(sequence, field, stays)
            # A field that no record made on this track keeps the mark of a refused one, so the
            # next answer to it writes its record.
            made = insert_field_row(
                self._connection, counted_on, (sequence, field, stays), "[]", refused=True
            )
            if count_rows_elsewhere(self._connection, identifier, counted_on):
                moved += [identifier, counted_on]
            # The handler of an answer brings only the field on which the answer counts, so the
            # field that it names comes here, and lends its arrival below.
            let_answer_bring_refused_field(self._connection, identifier)
            self._connection.execute(
                "UPDATE field_of_a_sequence SET refused = 1, arrived_by_match = 1, arrived_at ="
                " (SELECT arrived_at FROM field_of_a_sequence WHERE id = ?1)"
                " WHERE id = ?2 AND arrived_at IS NULL AND EXISTS"
                " (SELECT 1 FROM field_of_a_sequence WHERE id = ?1 AND arrived_at IS NOT NULL)",
                (str(identifier), str(counted_on)),
            )
            self._connection.execute(
                _MARK_FIELD_MADE_HERE,
                {"joined": str(identifier), "stays": str(counted_on), "made": made},
            )
        return moved


def _sequence(named: object) -> SequenceId:
    return SequenceId(uuid.UUID(str(named)))


def _tracks_of(rows: Iterable[tuple[object, ...]]) -> Iterable[tuple[TrackId, object, object]]:
    """Read each track of a sequence with its origin and the arrival of its record."""
    return ((TrackId(uuid.UUID(str(track))), origin, arrived) for track, origin, arrived in rows)


def _frame(medium: object, instant: object) -> Frame:
    return MediaId(uuid.UUID(str(medium))), None if instant is None else int(str(instant))


def _rectangle(stored: object) -> Rectangle:
    left, top, width, height = json.loads(str(stored))
    return float(left), float(top), float(width), float(height)


def _track_named_in(record: Record) -> str | None:
    """Give the track that a record works on, or None when it works on none."""
    if record.type == RemovalRecord.record_type:
        return str(record.body["removed"]) if _removes_a_track(record) else None
    if record.type in _OF_A_TRACK and record.body.get("track") is not None:
        return str(record.body["track"])
    return None


def _removes_a_track(record: Record) -> bool:
    return record.body.get("removes") == Track.record_type


def _named_with(record: Record, hers: Mapping[str, TrackId]) -> Record:
    """Write a record with its author's own track in place of the one that her screen shows."""
    shown = _track_named_in(record)
    if shown is None or shown not in hers:
        return record
    track = hers[shown]
    if record.type == RemovalRecord.record_type:
        return record.model_copy(update={"body": {**record.body, "removed": str(track)}})
    body = {**record.body, "track": str(track)}
    if record.type == Answer.record_type:
        body["field_of_a_sequence"] = str(_field_made_by(record, track))
    return record.model_copy(update={"body": body})


def _on_the_answered_field(record: Record, fields: Mapping[JsonValue, JsonValue]) -> Record:
    """Write a message of an act with the field that its author's answer names."""
    if record.type != Message.record_type:
        return record
    shown = record.body["field_of_a_sequence"]
    return record.model_copy(
        update={"body": {**record.body, "field_of_a_sequence": fields.get(shown, shown)}}
    )


def _field_made_by(record: Record, track: TrackId | None = None) -> FieldOfASequenceId:
    """Give the field that a record names by its sequence, its observation field and its track."""
    return field_identifier(
        SequenceId(uuid.UUID(str(record.body["sequence"]))),
        ObservationFieldId(uuid.UUID(str(record.body["field"]))),
        TrackId(uuid.UUID(str(record.body["track"]))) if track is None else track,
    )


def _has_record(connection: sqlite3.Connection, field: FieldOfASequenceId) -> bool:
    row = connection.execute(
        "SELECT 1 FROM field_of_a_sequence WHERE id = ?"
        " AND (refused = 0 OR (arrived_at IS NOT NULL AND arrived_by_match IS NULL))",
        (str(field),),
    ).fetchone()
    return row is not None
