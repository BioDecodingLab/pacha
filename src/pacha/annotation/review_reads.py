"""What the review screen reads of Annotation's own file: held fields, answers and tracks.

Each read is one fixed statement over Annotation's own file and changes nothing, so the service
keeps no SQL of this kind itself (D-1057). The rows that a statement returns become the data
classes of ``reviewing`` or the data of the local API (UC-16).
"""

import datetime as dt
import json
import sqlite3
import uuid
from collections.abc import Collection, Iterable
from types import MappingProxyType
from typing import Final

from pacha.annotation.answering import returned_during
from pacha.annotation.arrived_state import ARRIVED_STATE, HELD_BY_ARRIVED_RECORDS
from pacha.annotation.consensus.named_species import NAMES_ANOTHER_SPECIES
from pacha.annotation.doubt_reads import ENTRY_WAITS_FOR_AN_EXPERT
from pacha.annotation.escalation_records import escalated_fields, held_fields
from pacha.annotation.reviewing import AnswerRow, FieldFacts, HeldRow, MessageRow, ProposalRow
from pacha.annotation.sequence_fields import joined_no_other
from pacha.annotation.shown_boxes import HiddenBoxes
from pacha.shared_kernel import dtos
from pacha.shared_kernel.enumerations import (
    AnswerKind,
    AnswerState,
    AssignmentKind,
    AssignmentState,
    BoxKind,
    BoxOrigin,
    FieldState,
    ReviewReason,
    Role,
    TaxonRank,
    TrackKind,
)
from pacha.shared_kernel.errors import UnknownIdentifierError
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    BatchId,
    BoundingBoxId,
    FieldOfASequenceId,
    InferenceRunId,
    MediaId,
    MessageId,
    ModelId,
    ObservationFieldId,
    ObservationId,
    PersonId,
    SequenceId,
    TrackId,
)
from pacha.shared_kernel.views import identifier_list

_WORKING: Final = (AssignmentState.ISSUED.value, AssignmentState.BEING_WORKED.value)
"""The states of an assignment that still holds fields for its holder."""

_BOX_ORIGINS: Final = MappingProxyType(
    {
        BoxKind.DETECTED.value: BoxOrigin.PROPOSED_BY_DETECTOR,
        BoxKind.PLACED.value: BoxOrigin.PLACED_BY_PERSON,
        BoxKind.FILLED.value: BoxOrigin.FILLED_BY_PACHA,
    }
)
"""The origin of a box, from the kind that the file keeps (UC-02 V1.5)."""

# Her screens drop a field as soon as she escalates it, while a read of what arrived keeps it in the
# batch until the record of her escalation arrives, as every other computer does (D-370).
_HELD: Final = f"CASE WHEN :arrived_only = 1 THEN {HELD_BY_ARRIVED_RECORDS} ELSE h.held = 1 END"

# The columns that describe one row of a field for one person, with the statements that tell what
# she did with it. A discarded answer counts as no answer (D-521). The doubt of a queue entry that
# she raised, or an answer of hers that flags the field, makes it flagged (UC-16 E2). Her doubt of
# a model's label waits for no review batch, so it takes no work from her (UC-21 V16.2, D-943). Her
# own computer keeps a field that she showed while its record waits, so a read of what arrived
# leaves that field out, as every other computer does (D-370).
_ROW_COLUMNS: Final = (
    "s.id, s.sequence, s.lead,"  # noqa: S608  # nosec B608  # Fixed text, no value.
    " EXISTS (SELECT 1 FROM shown_field w WHERE w.field_of_a_sequence = s.id"
    "  AND w.person = :member AND (:arrived_only = 0 OR w.arrived_at IS NOT NULL)),"
    " EXISTS (SELECT 1 FROM review_queue_entry q"
    f"  WHERE q.field_of_a_sequence = s.id AND {ENTRY_WAITS_FOR_AN_EXPERT})"
    # The batch of an experts' check asks each of its fields without a queue entry (UC-47 V6).
    " OR EXISTS (SELECT 1 FROM held_field h JOIN review_batch k ON k.id = h.review_batch"
    f"  WHERE h.field_of_a_sequence = s.id AND {_HELD} AND k.checked_by = :member),"
    " EXISTS (SELECT 1 FROM answer x JOIN observation xo ON xo.id = x.id"
    "  WHERE xo.field_of_a_sequence = s.id AND x.classified_by = :member"
    "  AND (:arrived_only = 0 OR x.counted = 1)"
    "  AND x.id NOT IN (SELECT answer FROM discard_discarded_answers)),"
    " EXISTS (SELECT 1 FROM answer x JOIN observation xo ON xo.id = x.id"
    "  WHERE xo.field_of_a_sequence = s.id AND x.classified_by = :member AND x.flagged = 1"
    "  AND (:arrived_only = 0 OR x.counted = 1)"
    "  AND x.id NOT IN (SELECT answer FROM discard_discarded_answers))"
    " OR EXISTS (SELECT 1 FROM review_queue_entry q"
    "  WHERE q.field_of_a_sequence = s.id AND q.raised_by = :member AND q.model_label IS NULL),"
    " EXISTS (SELECT 1 FROM sequence_repair r WHERE r.sequence = s.sequence AND r.in_repair = 1),"
    " (SELECT r.returned_at FROM sequence_repair r WHERE r.sequence = s.sequence)"
)

# Both statements join only the fixed text above, never a value, so no input reaches their text.
# A row starts with the time the holder's assignment was issued, which tells whether a return from
# repair came during it (UC-16 E1.2). A take whose record has not arrived gives no row: PACHA issues
# its assignment only once the take counts, and may still take it back (UC-01 main.4, E9.1).
_REVIEW_ROWS: Final = (
    f"SELECT a.id, b.batch, a.issued_at, {_ROW_COLUMNS}"  # noqa: S608  # nosec B608  # Fixed columns, no value.
    " FROM assignment a JOIN batch_assignment b ON b.id = a.id"
    f" JOIN held_field h ON h.review_batch = b.batch AND {_HELD}"
    " JOIN field_of_a_sequence held ON held.id = h.field_of_a_sequence"
    " JOIN field_of_a_sequence s ON s.sequence = held.sequence AND s.field = held.field"
    f" AND {joined_no_other('s')}"
    " WHERE a.holder = :member AND a.kind = :kind"
    f" AND CASE WHEN :arrived_only = 1 THEN {ARRIVED_STATE} ELSE a.state END IN (:issued, :worked)"
    " AND json_extract(b.covered_sequences, '$.arrival') IS NOT NULL"
    " AND (:only IS NULL OR a.id = :only) GROUP BY a.id, s.id"
)

# The terms of Camtrap DP that a value of a person or a vehicle carries (D-966).
_TERM_OF_KIND: Final = MappingProxyType({TrackKind.PERSON: "human", TrackKind.VEHICLE: "vehicle"})
# The tracks of one kind, and the tracks on which a current answer names that kind while the field
# is not Final as something else. A removed track stays out.
_TRACKS_OF_KIND: Final = (
    "SELECT COUNT(*) FROM track t WHERE t.sequence = ?1 AND (t.kind = ?2 OR EXISTS ("
    "SELECT 1 FROM field_of_a_sequence f JOIN observation o ON o.field_of_a_sequence = f.id"
    " JOIN answer a ON a.id = o.id JOIN observation_values v ON v.observation = o.id"
    " JOIN field_value w ON w.id = v.field_value"
    " WHERE f.track = t.id AND a.counted = 1 AND a.state = 'Current' AND w.camtrap_term = ?3"
    " AND (f.state <> 'Final' OR v.field_value IN (SELECT x.field_value FROM"
    " field_of_a_sequence_final_values x WHERE x.field_of_a_sequence = f.id))))"
    " AND t.id NOT IN (SELECT removed FROM removal_record)"
)
# An escalated field reached her when its escalation was issued, not when her review batch was, so
# the escalation's issue tells whether a return from repair came during it (UC-16 E1.2).
# The statement joins the fixed columns above only, so no input reaches its text.
_ESCALATION_ISSUED: Final = "(SELECT i.issued_at FROM assignment i WHERE i.id = :escalation)"
_ESCALATED_ROW: Final = (
    f"SELECT {_ESCALATION_ISSUED}, {_ROW_COLUMNS}"  # noqa: S608  # nosec B608  # Fixed columns, no value.
    " FROM field_of_a_sequence s WHERE s.id = :row"
)


def box_summary(row: tuple[object, ...]) -> dtos.BoxSummary:
    """Give one row of the table «bounding_box» as the review screen shows the box.

    Args:
        row: The medium, the box as a JSON list of its x, y, width and height, and its kind.

    Returns:
        The box.
    """
    medium, box, kind = row
    x, y, width, height = (float(part) for part in json.loads(str(box)))
    return dtos.BoxSummary(
        media=MediaId(uuid.UUID(str(medium))),
        bbox_x=x,
        bbox_y=y,
        bbox_width=width,
        bbox_height=height,
        origin=_BOX_ORIGINS.get(str(kind), BoxOrigin.PLACED_BY_PERSON),
    )


class ReviewReads:
    """Reads the fields that a person's open assignments hold, and what she answered on them."""

    def __init__(self, connection: sqlite3.Connection) -> None:
        """Keep the connection to the module's own file.

        Args:
            connection: The connection that the service reads through.
        """
        self._connection = connection

    def state_of(self, assignment: AssignmentId) -> AssignmentState:
        """Give the state of an assignment.

        Args:
            assignment: The assignment.

        Returns:
            Its state.

        Raises:
            UnknownIdentifierError: When the file holds no such assignment.
        """
        row = self._connection.execute(
            "SELECT state FROM assignment WHERE id = ?", (str(assignment),)
        ).fetchone()
        if row is None:
            message = f"no assignment {assignment} exists"
            raise UnknownIdentifierError(message)
        return AssignmentState(str(row[0]))

    def held_rows(
        self, member: PersonId, only: AssignmentId | None = None, *, arrived_only: bool = False
    ) -> list[HeldRow]:
        """Read every row of a field that her open assignments hold, answered or not.

        A review batch holds a field from the arrival of its holder's take until she escalates the
        field on, and an escalation holds it until its holder does the same (UC-19 main.2). A row
        whose queue entry ended, as a flag's does once an expert answers, stays held and keeps its
        place in the batch. An escalated field whose row this computer does not hold yet is left
        out.

        Args:
            member: The expert or specialist.
            only: Her one assignment to read, or None for each of her open assignments.
            arrived_only: Whether to read only what every computer derives alike: her answers
                that PACHA counted, and the escalations, shown fields and ends of a batch of
                hers whose record arrived.

        Returns:
            The rows of her review batches, then those of her escalations.
        """
        one = None if only is None else str(only)
        named = {"member": str(member), "only": one, "arrived_only": int(arrived_only)}
        rows = [
            self._row(each[2:], assignment=each[0], batch=each[1], escalated=False)
            for each in self._connection.execute(
                _REVIEW_ROWS,
                {
                    **named,
                    "kind": AssignmentKind.REVIEW.value,
                    "issued": _WORKING[0],
                    "worked": _WORKING[1],
                },
            )
        ]
        # The completion step reads one escalation per call, for every record of its author.
        for escalation, field, holder, state in held_fields(
            self._connection, escalation=one, arrived_only=arrived_only
        ):
            if holder != str(member) or state not in _WORKING:
                continue
            found = self._connection.execute(
                _ESCALATED_ROW, {**named, "row": field, "escalation": escalation}
            ).fetchone()
            if found is None:
                # The escalation arrived before the record that creates its field's row. She has
                # nothing to answer there yet, and her other work must still show (D-1091).
                continue
            rows.append(self._row(found, assignment=escalation, batch=None, escalated=True))
        return rows

    @staticmethod
    def _row(
        found: tuple[object, ...],
        *,
        assignment: object,
        batch: object,
        escalated: bool,
    ) -> HeldRow:
        (
            issued_at,
            field,
            sequence,
            lead,
            shown,
            waiting,
            answered,
            flagged,
            in_repair,
            returned,
        ) = found
        return HeldRow(
            field=FieldOfASequenceId(uuid.UUID(str(field))),
            sequence=SequenceId(uuid.UUID(str(sequence))),
            assignment=AssignmentId(uuid.UUID(str(assignment))),
            batch=None if batch is None else BatchId(uuid.UUID(str(batch))),
            lead=float(str(lead)),
            escalated=escalated,
            waiting=bool(waiting),
            answered=bool(answered),
            flagged=bool(flagged),
            shown=bool(shown),
            in_repair=bool(in_repair),
            returned_at=returned_during(
                None if returned is None else dt.datetime.fromisoformat(str(returned)),
                dt.datetime.fromisoformat(str(issued_at)),
            ),
        )

    def reasons_of(self, field: FieldOfASequenceId, member: PersonId) -> frozenset[ReviewReason]:
        """Read why a field waits for an expert: each entry that waits, and the experts' check.

        Args:
            field: The row.
            member: The expert or specialist who opens the field.

        Returns:
            The reasons, such as a flag or «Especie sensible» (D-734, D-944). A field that her own
            batch of an experts' check holds has the reason «Comprobación al azar» (UC-47 V6),
            which an expert outside the check never reads.
        """
        rows = self._connection.execute(
            "SELECT q.reason"  # noqa: S608  # nosec B608  # Fixed text, no value.
            " FROM review_queue_entry q WHERE q.field_of_a_sequence = :field"
            f" AND {ENTRY_WAITS_FOR_AN_EXPERT} UNION SELECT :check FROM held_field h"
            " JOIN review_batch r ON r.id = h.review_batch AND r.checked_by = :member"
            " WHERE h.field_of_a_sequence = :field AND h.held = 1",
            {
                "field": str(field),
                "check": ReviewReason.RANDOM_CHECK.value,
                "member": str(member),
            },
        )
        return frozenset(ReviewReason(str(reason)) for (reason,) in rows)

    def flagger_of(self, field: FieldOfASequenceId) -> PersonId | None:
        """Read who set the flag that makes a field doubtful, the earliest flag if there are two.

        Args:
            field: The row.

        Returns:
            The person who raised the flag, or None when no flag waits on the field (D-749).
        """
        row = self._connection.execute(
            "SELECT raised_by FROM review_queue_entry WHERE field_of_a_sequence = ?"
            " AND waiting = 1 AND reason = ? AND raised_by IS NOT NULL"
            " ORDER BY entered_queue_at, id LIMIT 1",
            (str(field), ReviewReason.FLAG.value),
        ).fetchone()
        return None if row is None else PersonId(uuid.UUID(str(row[0])))

    def field_facts(self, field: FieldOfASequenceId) -> FieldFacts:
        """Read a row's sequence, observation field, track, state and whether an expert owes it.

        Args:
            field: The row.

        Returns:
            What the file keeps of it.

        Raises:
            UnknownIdentifierError: When the file holds no such row.
        """
        row = self._connection.execute(
            "SELECT s.sequence, s.field,"  # noqa: S608  # nosec B608  # Fixed text, no value.
            " s.track, s.state, s.needs_another_expert,"
            " EXISTS (SELECT 1 FROM review_queue_entry q"
            f"  WHERE q.field_of_a_sequence = s.id AND {ENTRY_WAITS_FOR_AN_EXPERT})"
            " FROM field_of_a_sequence s WHERE s.id = ?",
            (str(field),),
        ).fetchone()
        if row is None:
            message = f"no field of a sequence {field} exists"
            raise UnknownIdentifierError(message)
        return FieldFacts(
            sequence=SequenceId(uuid.UUID(str(row[0]))),
            observation_field=ObservationFieldId(uuid.UUID(str(row[1]))),
            track=None if row[2] is None else TrackId(uuid.UUID(str(row[2]))),
            state=FieldState(str(row[3])),
            waiting=bool(row[5]),
            needs_another_expert=bool(row[4]),
        )

    def count_tracks(self, sequence: SequenceId, kind: TrackKind) -> int:
        """Count the tracks of a sequence that show one kind of thing.

        A track that a give or a join ended is no animal any more, so it stays out (UC-02 V7.4).
        A track counts as a person's or a vehicle's too while a current answer on it names one,
        until its field is Final as something else (UC-18 V7, D-966).

        Args:
            sequence: The sequence.
            kind: Animal, person or vehicle.

        Returns:
            The number of tracks.
        """
        (count,) = self._connection.execute(
            _TRACKS_OF_KIND,
            (str(sequence), kind.value, _TERM_OF_KIND.get(kind)),
        ).fetchone()
        return int(count)

    def not_public_media(self, media: Iterable[MediaId]) -> tuple[MediaId, ...]:
        """Pick the media that carry a mark «not public» that nobody lifted (D-352, D-468).

        Args:
            media: The media of a sequence.

        Returns:
            The marked ones, in the order of their identifiers.
        """
        wanted = json.dumps(sorted(str(medium) for medium in media))
        rows = self._connection.execute(
            "SELECT DISTINCT medium FROM not_public_mark WHERE lifted = 0"
            " AND medium IN (SELECT value FROM json_each(?)) ORDER BY medium",
            (wanted,),
        )
        return tuple(MediaId(uuid.UUID(str(medium))) for (medium,) in rows)

    def latest_escalation(
        self, member: PersonId, fields: Iterable[FieldOfASequenceId]
    ) -> tuple[AssignmentId, PersonId] | None:
        """Find the latest escalation over any of the fields that comes from an escalation of hers.

        A coordinator who replaces the person named issues a new escalation, so the read follows
        each reassignment from her escalation to the one that replaced it (A202, UC-19 E10.1). A
        replacement that she issued as a coordinator is no escalation of hers.

        Args:
            member: The expert who escalated.
            fields: The rows she escalated.

        Returns:
            The escalation and the person it names; None when she named nobody (UC-19 V1, V4).
        """
        # UNION drops a row that the walk already gave, so a forged reassignment that names as its
        # replacement the escalation that it closes cannot keep the walk going (RF-5 of the threat
        # model).
        row = self._connection.execute(
            "WITH RECURSIVE hers(id) AS ("
            " SELECT a.id FROM assignment a JOIN escalation e ON e.id = a.id"
            "  WHERE a.assigned_by = ?"
            "  AND NOT EXISTS (SELECT 1 FROM reassignment r WHERE r.id = a.id)"
            " UNION SELECT r.replacement FROM hers"
            "  JOIN assignment_closing c ON c.assignment = hers.id"
            "  JOIN reassignment r ON r.id = c.id)"
            " SELECT a.id, a.holder FROM hers JOIN assignment a ON a.id = hers.id"
            " WHERE EXISTS (SELECT 1 FROM escalation_escalated_fields ef"
            "  WHERE ef.escalation = a.id AND ef.field_of_a_sequence IN"
            "  (SELECT value FROM json_each(?)))"
            " ORDER BY a.issued_at DESC, a.id DESC LIMIT 1",
            (str(member), json.dumps(sorted(str(field) for field in fields))),
        ).fetchone()
        if row is None:
            return None
        return AssignmentId(uuid.UUID(str(row[0]))), PersonId(uuid.UUID(str(row[1])))

    def review_summary(
        self, assignment: AssignmentId
    ) -> tuple[BatchId | None, FieldOfASequenceId | None]:
        """Give the batch of a review assignment, or the first field of an escalation.

        Args:
            assignment: The assignment.

        Returns:
            The batch for a review assignment, and the first escalated field, by identifier, for
            an escalation; the other is None.
        """
        batch = self._connection.execute(
            "SELECT batch FROM batch_assignment WHERE id = ?", (str(assignment),)
        ).fetchone()
        if batch is not None:
            return BatchId(uuid.UUID(str(batch[0]))), None
        first = min(escalated_fields(self._connection, str(assignment)), default=None)
        return None, None if first is None else FieldOfASequenceId(uuid.UUID(first))

    def review_assignments(
        self, holder: PersonId
    ) -> list[tuple[AssignmentId, PersonId, dt.datetime, dt.timedelta | None]]:
        """List the open review batches and escalations that a person holds, oldest first.

        Args:
            holder: The person.

        Returns:
            Each assignment with who issued it, when, and its time limit, or None for no limit.
        """
        rows = self._connection.execute(
            "SELECT a.id, a.assigned_by, a.issued_at, a.time_limit FROM assignment a"
            " WHERE a.holder = ? AND a.state IN (?, ?) AND a.kind IN (?, ?)"
            " ORDER BY a.issued_at, a.id",
            (str(holder), *_WORKING, AssignmentKind.REVIEW.value, AssignmentKind.ESCALATION.value),
        )
        return [
            (
                AssignmentId(uuid.UUID(str(identifier))),
                PersonId(uuid.UUID(str(issuer))),
                dt.datetime.fromisoformat(str(issued)),
                None if limit is None else dt.timedelta(microseconds=int(str(limit))),
            )
            for identifier, issuer, issued, limit in rows
        ]

    def tracks_of(
        self, sequence: SequenceId, hidden: HiddenBoxes, asked_about: Collection[TrackId]
    ) -> tuple[dtos.TrackSummary, ...]:
        """Give the tracks of a sequence with the detector's class and the boxes on each.

        A track that a give or a join ended stays out, as the answering screen leaves it out
        (UC-02 V7.4). The review shows the tracks from the start (UC-16 main.2). A track that
        loses every box to the hiding rule stays out too (UC-26 V3), unless a doubtful field asks
        about its animal. Such a track shows every box, or the expert could not tell which animal
        the field means.

        Args:
            sequence: The sequence.
            hidden: The boxes and the tracks that the screen leaves out.
            asked_about: The animals that the screen's doubtful fields name.

        Returns:
            The tracks in the order of their numbers.
        """
        tracks = self._connection.execute(
            "SELECT id, number, kind FROM track WHERE sequence = ?"
            " AND id NOT IN (SELECT removed FROM removal_record) ORDER BY number, id",
            (str(sequence),),
        ).fetchall()
        shown: list[dtos.TrackSummary] = []
        for identifier, number, kind in tracks:
            track = TrackId(uuid.UUID(str(identifier)))
            emptied = track in hidden.emptied
            if emptied and track not in asked_about:
                continue
            shown.append(
                dtos.TrackSummary(
                    track=track,
                    number=int(str(number)),
                    kind=TrackKind(str(kind)),
                    boxes=self._boxes_of(str(identifier), () if emptied else hidden.boxes),
                )
            )
        return tuple(shown)

    def _boxes_of(
        self, track: str, hidden: Collection[BoundingBoxId]
    ) -> tuple[dtos.BoxSummary, ...]:
        rows = self._connection.execute(
            "SELECT medium, box, kind FROM bounding_box WHERE track = ?"
            " AND id NOT IN (SELECT value FROM json_each(?)) ORDER BY instant, rowid",
            (track, identifier_list(hidden)),
        )
        return tuple(box_summary(row) for row in rows)

    def detected_boxes(
        self, sequence: SequenceId, hidden: Collection[BoundingBoxId]
    ) -> list[tuple[dtos.BoxSummary, float]]:
        """Give the boxes that the detector drew on a sequence, with its score for each.

        The blank sweep shows them to the expert, since a blank answer overrode them (UC-16 V7.1,
        D-735).

        Args:
            sequence: The sequence.
            hidden: The boxes that the screen leaves out, by their identifiers (D-965, D-835).

        Returns:
            The boxes with their scores, the surest first; a box with no score has none.
        """
        rows = self._connection.execute(
            "SELECT b.medium, b.box, b.kind, b.score FROM bounding_box b"
            " JOIN track t ON t.id = b.track WHERE t.sequence = ? AND b.kind = ?"
            " AND b.score IS NOT NULL AND b.id NOT IN (SELECT value FROM json_each(?))"
            " ORDER BY b.score DESC, b.rowid",
            (str(sequence), BoxKind.DETECTED.value, identifier_list(hidden)),
        )
        return [(box_summary(row[:3]), float(row[3])) for row in rows]

    def blank_rows(self, rows: Iterable[HeldRow]) -> frozenset[FieldOfASequenceId]:
        """Pick the rows whose waiting entry is a disputed blank or a blank drawn for the audit.

        Args:
            rows: The rows that her open assignments hold.

        Returns:
            The rows that the blank sweep asks her about (UC-16 V7.1).
        """
        asked = frozenset(row.field for row in rows)
        found = self._connection.execute(
            "SELECT DISTINCT field_of_a_sequence FROM review_queue_entry"
            " WHERE waiting = 1 AND reason IN (?, ?)",
            (ReviewReason.DISPUTED_BLANK.value, ReviewReason.BLANK_DRAWN_FOR_THE_AUDIT.value),
        )
        return frozenset(FieldOfASequenceId(uuid.UUID(str(each))) for (each,) in found) & asked

    def progress_of(self, assignment: AssignmentId, member: PersonId) -> tuple[int, int]:
        """Count the fields of a review batch that she answered and those she escalated.

        A review batch's holding of a field ends when she escalates it, so the count reads every
        holding of the batch, ended or not (UC-16 V6.1). The escalation of a replacement that she
        issued as a coordinator is no escalation of hers (UC-19 E10.1).

        Args:
            assignment: Her review assignment.
            member: Its holder.

        Returns:
            The fields she answered, then the fields she escalated out of the batch.
        """
        rows = self._connection.execute(
            "SELECT s.id,"  # noqa: S608  # nosec B608  # Fixed text, no value.
            " EXISTS (SELECT 1 FROM answer x JOIN observation xo ON xo.id = x.id"
            "  WHERE xo.field_of_a_sequence = s.id AND x.classified_by = :member"
            "  AND x.id NOT IN (SELECT answer FROM discard_discarded_answers)),"
            " EXISTS (SELECT 1 FROM escalation_escalated_fields ef"
            "  JOIN assignment ea ON ea.id = ef.escalation"
            "  WHERE ef.field_of_a_sequence = s.id AND ea.assigned_by = :member"
            "  AND NOT EXISTS (SELECT 1 FROM reassignment r WHERE r.id = ea.id))"
            " FROM batch_assignment b JOIN held_field h ON h.review_batch = b.batch"
            " JOIN field_of_a_sequence held ON held.id = h.field_of_a_sequence"
            " JOIN field_of_a_sequence s ON s.sequence = held.sequence AND s.field = held.field"
            f" AND {joined_no_other('s')}"
            " WHERE b.id = :assignment GROUP BY s.id",
            {"member": str(member), "assignment": str(assignment)},
        ).fetchall()
        return (sum(1 for each in rows if each[1]), sum(1 for each in rows if each[2]))

    def answers_on(self, field: FieldOfASequenceId) -> list[AnswerRow]:
        """Read the current answers on a row that no coordinator discarded, oldest first.

        Args:
            field: The row.

        Returns:
            The answers with the values they chose.
        """
        rows = self._connection.execute(
            "SELECT a.id,"  # noqa: S608  # nosec B608  # The joined part is a module constant.
            " a.classified_by, a.author_role, a.answer_kind, a.comment, a.flagged,"
            f" a.not_blind, a.counted AND NOT {NAMES_ANOTHER_SPECIES}, o.number_value,"
            " COALESCE((SELECT json_group_array(v.field_value) FROM observation_values v"
            "  WHERE v.observation = a.id), '[]')"
            " FROM answer a JOIN observation o ON o.id = a.id"
            " WHERE o.field_of_a_sequence = ? AND a.state = ?"
            " AND a.id NOT IN (SELECT answer FROM discard_discarded_answers)"
            " ORDER BY o.classification_timestamp, a.id",
            (str(field), AnswerState.CURRENT.value),
        ).fetchall()
        return [self._answer_row(each) for each in rows]

    @staticmethod
    def _answer_row(found: tuple[object, ...]) -> AnswerRow:
        answer, author, role, kind, comment, flagged, not_blind, counted, number, values = found
        return AnswerRow(
            answer=ObservationId(uuid.UUID(str(answer))),
            author=PersonId(uuid.UUID(str(author))),
            role=None if role is None else Role(str(role)),
            kind=AnswerKind(str(kind)),
            comment=None if comment is None else str(comment),
            flagged=bool(flagged),
            not_blind=bool(not_blind),
            counted=bool(counted),
            number=None if number is None else float(str(number)),
            values=tuple(sorted(str(value) for value in json.loads(str(values)))),
        )

    def rank_of(self, values: tuple[str, ...]) -> TaxonRank | None:
        """Read the taxon rank of the value that an answer chose.

        Only an answer with one value has a rank, and only a value that names a species of the
        organisation's list (UC-18 main.2).

        Args:
            values: The identifiers of the values she chose.

        Returns:
            The rank, or None for any other answer.
        """
        if len(values) != 1:
            return None
        row = self._connection.execute(
            "SELECT rank FROM species WHERE id = ?", (values[0],)
        ).fetchone()
        return None if row is None else TaxonRank(str(row[0]))

    def doubt_text_of(self, answer: object) -> str | None:
        """Read the words of the doubt that an answer carries: the message that flags it.

        Args:
            answer: The answer's identifier.

        Returns:
            The words, or None when the doubt has none.
        """
        row = self._connection.execute(
            "SELECT text FROM message WHERE flagged_answer = ? AND erased = 0 ORDER BY written_at"
            " LIMIT 1",
            (str(answer),),
        ).fetchone()
        return None if row is None or row[0] is None else str(row[0])

    def tracks_answered(self, answer: object) -> tuple[dtos.TrackSummary, ...]:
        """Give the tracks that an answer drew or fixed, with her boxes on each.

        Args:
            answer: The answer's identifier.

        Returns:
            The tracks in the order of their numbers; none when she placed no box.
        """
        rows = self._connection.execute(
            "SELECT DISTINCT t.id, t.number, t.kind FROM bounding_box b"
            " JOIN track t ON t.id = b.track WHERE b.observation = ? ORDER BY t.number, t.id",
            (str(answer),),
        ).fetchall()
        views: list[dtos.TrackSummary] = []
        for identifier, number, kind in rows:
            boxes = self._connection.execute(
                "SELECT medium, box, kind FROM bounding_box WHERE observation = ? AND track = ?"
                " ORDER BY instant, rowid",
                (str(answer), str(identifier)),
            )
            views.append(
                dtos.TrackSummary(
                    track=TrackId(uuid.UUID(str(identifier))),
                    number=int(str(number)),
                    kind=TrackKind(str(kind)),
                    boxes=tuple(box_summary(box) for box in boxes),
                )
            )
        return tuple(views)

    def proposals_on(self, field: FieldOfASequenceId) -> list[ProposalRow]:
        """Read the proposals that models made on a row, the surest first.

        Args:
            field: The row.

        Returns:
            One row for each proposal: its model, its value, its probability and its run.
        """
        rows = self._connection.execute(
            "SELECT p.proposed_by, v.field_value, p.classification_probability, p.inference_run"
            " FROM proposal p JOIN observation o ON o.id = p.id"
            " JOIN observation_values v ON v.observation = o.id"
            " WHERE o.field_of_a_sequence = ?"
            " ORDER BY p.classification_probability DESC, v.field_value, p.id",
            (str(field),),
        ).fetchall()
        return [
            ProposalRow(
                model=ModelId(uuid.UUID(str(model))),
                value=str(value),
                probability=float(str(probability)),
                run=InferenceRunId(uuid.UUID(str(run))),
            )
            for model, value, probability, run in rows
        ]

    def messages_on(self, field: FieldOfASequenceId, member: PersonId) -> list[MessageRow]:
        """Read the messages of a row's conversation that a person may read, oldest first.

        A message is open to everyone except one addressed to another person, which only its
        author and its addressee read. A message that arrived refused is no part of the
        conversation (UC-45 E2).

        Args:
            field: The row.
            member: The reader.

        Returns:
            One row for each message.
        """
        rows = self._connection.execute(
            "SELECT id, author, author_role, written_at, text, erased, addressed_to, points_to,"
            " instant FROM message WHERE field_of_a_sequence = :field AND counted = 1"
            " AND (addressed_to IS NULL OR addressed_to = :member OR author = :member)"
            " ORDER BY written_at, id",
            {"field": str(field), "member": str(member)},
        ).fetchall()
        return [self._message_row(each) for each in rows]

    @staticmethod
    def _message_row(found: tuple[object, ...]) -> MessageRow:
        identifier, author, role, written, text, erased, addressed, points_to, instant = found
        return MessageRow(
            message=MessageId(uuid.UUID(str(identifier))),
            author=PersonId(uuid.UUID(str(author))),
            role=Role(str(role)),
            written_at=dt.datetime.fromisoformat(str(written)),
            text=None if text is None else str(text),
            erased=bool(erased),
            addressed_to=None if addressed is None else PersonId(uuid.UUID(str(addressed))),
            points_to=None if points_to is None else MediaId(uuid.UUID(str(points_to))),
            instant=None if instant is None else dt.timedelta(microseconds=int(str(instant))),
        )
