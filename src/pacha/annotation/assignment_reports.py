"""What a person and a coordinator read of assignments: how one closed and who works what.

Three screens read the assignments of Annotation's own file and change nothing (D-1057): the
refusal of a hand-back that says how the assignment closed (UC-05 E1, E2), the preview and the
result of a hand-back (UC-05 main) and the coordinator's report on everyone's work (UC-42). The
rules that shape a result are plain functions, so a test checks each without a file; the class
``AssignmentReads`` holds the SQL.

A closing row exists only for a closing that counted, so the file never names a hand-back that
arrived late (D-370, ``pacha.annotation.closing_records``). An assignment that a coordinator
completed has no closing row, and its moment is the assignment's own ``completed_at``.
"""

import datetime as dt
import sqlite3
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Final
from uuid import UUID

from pacha.annotation.domain import WORKING_STATES, BatchAssignment
from pacha.shared_kernel.enumerations import AssignmentKind, AssignmentState, HandBackReason
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    BatchId,
    FieldOfASequenceId,
    PersonId,
    SequenceId,
)

DEFAULT_IDLE_DAYS: Final = 14
"""The days without an answer after which the report marks an assignment (UC-42 main.2, D-519)."""

_NOT_OFFERED_TO_AN_ANNOTATOR: Final = frozenset({HandBackReason.HER_TIME_RAN_OUT})
"""The reason that only PACHA gives, at a specialist's time limit (UC-05 V4, D-511)."""


@dataclass(frozen=True, slots=True)
class Closing:
    """How one assignment closed, as its counted closing row says.

    Attributes:
        closed_at: The trusted time at which the closing was written (D-371).
        reason: The reason of a hand-back, a reassignment or a cancellation.
    """

    closed_at: dt.datetime
    reason: str | None


@dataclass(frozen=True, slots=True)
class AnswerRow:
    """One answer of an assignment's holder, as the report counts it.

    Attributes:
        sequence: The sequence the answer is on.
        field: The field of that sequence the answer is on.
        counted: Whether the answer counts toward the consensus rule (C112).
        arrived: Whether its record reached the cloud store, so it has an arrival stamp.
    """

    sequence: SequenceId
    field: FieldOfASequenceId
    counted: bool
    arrived: bool


@dataclass(frozen=True, slots=True)
class HandBack:
    """One hand-back that counted, as a batch's history lists it.

    Attributes:
        holder: The person who handed the assignment back.
        handed_back_at: The trusted time at which the hand-back was written (D-371).
        reason: Why she handed it back.
        note: Her note, or None.
    """

    holder: PersonId
    handed_back_at: dt.datetime
    reason: HandBackReason
    note: str | None


@dataclass(frozen=True, slots=True)
class AssignmentLine:  # pylint: disable=too-many-instance-attributes  # One row of the report.
    """One assignment as the report lists it, before the people's names are read.

    Attributes:
        assignment: The assignment's identifier.
        kind: Whether it is of an annotation or a review batch, or an escalation.
        state: Its state.
        holder: The person who holds it.
        issued_by: The person who issued it.
        issued_at: When it was issued.
        reached_at: When it reached its present state.
        last_answer_at: When its holder last answered through it, or None.
        time_limit: A specialist's time limit, or None.
        batch: The batch it works, or for an escalation the review batch its fields left.
    """

    assignment: AssignmentId
    kind: AssignmentKind
    state: AssignmentState
    holder: PersonId
    issued_by: PersonId
    issued_at: dt.datetime
    reached_at: dt.datetime
    last_answer_at: dt.datetime | None
    time_limit: dt.timedelta | None
    batch: BatchId | None


def offered_reasons(time_limit: dt.timedelta | None) -> tuple[HandBackReason, ...]:
    """Give the reasons that a hand-back of the assignment may carry (UC-05 V2, V4).

    The reason «her time ran out» belongs to PACHA's own hand-back at a specialist's time limit, so
    only an assignment with a time limit lists it; an annotator never sees it.

    Args:
        time_limit: The assignment's time limit, or None.

    Returns:
        Every reason in the order of the enumeration, less the one that the assignment cannot
        carry.
    """
    return tuple(
        reason
        for reason in HandBackReason
        if time_limit is not None or reason not in _NOT_OFFERED_TO_AN_ANNOTATOR
    )


def sequences_answered(rows: Iterable[AnswerRow], *, review: bool) -> int:
    """Count what she answered through the assignment: sequences, or fields for a review batch.

    A review assignment is of fields, and an answered field takes the place of a sequence
    (UC-05 V2). Only an answer that counts is counted.

    Args:
        rows: Her answers through the assignment.
        review: Whether the assignment is of a review batch.

    Returns:
        The number of distinct sequences, or fields, with a counted answer.
    """
    return len({row.field if review else row.sequence for row in rows if row.counted})


def waits_in_the_outbox(rows: Iterable[AnswerRow]) -> bool:
    """Tell whether an answer of hers has no arrival stamp yet (UC-05 main.2, D-483).

    Args:
        rows: Her answers through the assignment.

    Returns:
        True when one is still on its way, so it would not count after the hand-back.
    """
    return any(not row.arrived for row in rows)


def in_report_order(
    coded: Iterable[tuple[AssignmentLine, str]], *, by_person: bool
) -> list[tuple[AssignmentLine, str]]:
    """Order the assignments of the report as its contract does (UC-42 main.1).

    Read by person, they follow the holder's identifier; read by batch, the batch's code. The
    issue order breaks a tie, and read by batch the holder comes before it.

    Args:
        coded: Each assignment with its batch's code, empty for an escalation without a batch.
        by_person: Whether the coordinator reads by person.

    Returns:
        The same pairs, in the order of the report.
    """
    if by_person:
        return sorted(coded, key=lambda each: (each[0].holder, each[0].issued_at))
    return sorted(coded, key=lambda each: (each[1], each[0].holder, each[0].issued_at))


def is_past_notice(
    line: AssignmentLine, now: dt.datetime, idle_days: int = DEFAULT_IDLE_DAYS
) -> bool:
    """Tell whether a working assignment went the notice's days without an answer (UC-42 main.2).

    An assignment that holds no answer yet counts its days from its issue, as the notice of
    UC-07 V6 does (D-519).

    Args:
        line: The assignment.
        now: The trusted time of the report.
        idle_days: The organisation's notice, in days.

    Returns:
        True when the assignment is Issued or Being worked and silent for at least the notice.
    """
    if line.state not in WORKING_STATES:
        return False
    return now - (line.last_answer_at or line.issued_at) >= dt.timedelta(days=idle_days)


def time_left(line: AssignmentLine, now: dt.datetime) -> dt.timedelta | None:
    """Give what a specialist's time limit leaves while she works (UC-42 main.2, D-270).

    Args:
        line: The assignment.
        now: The trusted time of the report.

    Returns:
        The time left, never below zero, or None when the assignment has no limit or is closed.
    """
    if line.time_limit is None or line.state not in WORKING_STATES:
        return None
    return max(line.issued_at + line.time_limit - now, dt.timedelta(0))


def reached_at_of(
    state: AssignmentState,
    issued_at: dt.datetime,
    opened_at: dt.datetime | None,
    completed_at: dt.datetime | None,
    closed_at: dt.datetime | None,
) -> dt.datetime:
    """Give the moment at which an assignment reached its state, which a period filter reads.

    Args:
        state: The assignment's state.
        issued_at: When it was issued.
        opened_at: When its holder first opened it, or None.
        completed_at: When it completed, or None.
        closed_at: When it closed another way, or None.

    Returns:
        The moment that its state names; the issue when the file holds no better one.
    """
    reached = {
        AssignmentState.BEING_WORKED: opened_at,
        AssignmentState.COMPLETE: completed_at,
    }.get(state, closed_at if state not in WORKING_STATES else None)
    return reached or issued_at


_AN_ASSIGNMENT: Final = (
    "SELECT a.id, a.kind, a.state, a.holder, a.assigned_by, a.issued_at, a.opened_at,"
    " a.completed_at, a.last_answer_at, a.time_limit, b.batch, c.closed_at FROM assignment a"
    " LEFT JOIN batch_assignment b ON b.id = a.id"
    " LEFT JOIN assignment_closing c ON c.assignment = a.id"
    " WHERE (? IS NULL OR a.holder = ?) AND (? IS NULL OR a.state = ?)"
    " ORDER BY a.issued_at, a.id"
)

# The batch may have held the escalated field through the row of another animal (UC-16 V4).
_AN_ESCALATED_BATCH: Final = (
    "SELECT h.review_batch FROM escalation_escalated_fields e"
    " JOIN field_of_a_sequence f ON f.id = e.field_of_a_sequence"
    " JOIN field_of_a_sequence named ON named.sequence = f.sequence AND named.field = f.field"
    " JOIN held_field h ON h.field_of_a_sequence = named.id"
    " JOIN batch b ON b.id = h.review_batch WHERE e.escalation = ? ORDER BY h.held, b.code LIMIT 1"
)


class AssignmentReads:
    """The reads of Annotation's own file that the assignment screens share.

    Attributes:
        connection: The module's own file, which a read never writes (D-1057).
    """

    def __init__(self, connection: sqlite3.Connection) -> None:
        """Keep the connection to the module's own file.

        Args:
            connection: The connection to Annotation's own file.
        """
        self.connection = connection

    def closing_of(self, assignment: AssignmentId) -> Closing | None:
        """Read how an assignment closed, when a closing counted.

        Args:
            assignment: The assignment's identifier.

        Returns:
            Its closing, or None while it works or after a coordinator completed it.
        """
        row = self.connection.execute(
            "SELECT c.closed_at, h.reason, r.reason, x.reason FROM assignment_closing c"
            " LEFT JOIN hand_back h ON h.id = c.id LEFT JOIN reassignment r ON r.id = c.id"
            " LEFT JOIN cancellation x ON x.id = c.id WHERE c.assignment = ?",
            (str(assignment),),
        ).fetchone()
        if row is None:
            return None
        reason = next((str(each) for each in row[1:] if each is not None), None)
        return Closing(dt.datetime.fromisoformat(str(row[0])), reason)

    def answers_of(self, assignment: AssignmentId) -> tuple[AnswerRow, ...]:
        """Read the answers that came through an assignment.

        Args:
            assignment: The assignment's identifier.

        Returns:
            One row for each answer, in the order of its sequence and field.
        """
        rows = self.connection.execute(
            "SELECT o.sequence, o.field_of_a_sequence, a.counted, o.arrived_at FROM answer a"
            " JOIN observation o ON o.id = a.id WHERE a.assignment = ?"
            " ORDER BY o.sequence, o.field_of_a_sequence",
            (str(assignment),),
        ).fetchall()
        return tuple(
            AnswerRow(
                SequenceId(UUID(str(s))),
                FieldOfASequenceId(UUID(str(f))),
                bool(counted),
                arrived is not None,
            )
            for s, f, counted, arrived in rows
        )

    def batch_on_offer(self, batch: BatchId) -> bool:
        """Tell whether a batch is on offer to the people who may take it.

        The offer lists read the same two facts: the batch's own flag, and the hold that a
        hand-back for a media problem puts on an annotation batch (UC-05 V5).

        Args:
            batch: The batch.

        Returns:
            True when the batch's flag is set and no hand-back holds it off the offer.
        """
        row = self.connection.execute(
            "SELECT b.on_offer, COALESCE(a.held_off_offer, 0) FROM batch b"
            " LEFT JOIN annotation_batch a ON a.id = b.id WHERE b.id = ?",
            (str(batch),),
        ).fetchone()
        return row is not None and bool(row[0]) and not row[1]

    def idle_days(self) -> int:
        """Read the days without an answer after which the report marks an assignment.

        Returns:
            The organisation's setting, or 14 days while no setting exists (D-519).
        """
        row = self.connection.execute(
            "SELECT assignment_idle_days FROM organisation_settings LIMIT 1"
        ).fetchone()
        return DEFAULT_IDLE_DAYS if row is None else int(row[0])

    def lines(self, holder: PersonId | None, state: AssignmentState | None) -> list[AssignmentLine]:
        """Read the assignments of a person and a state, or of everyone.

        An escalation has no batch of its own, so its line names the review batch that its escalated
        fields left (A94, A93).

        Args:
            holder: Only this person's assignments, or None for everyone's.
            state: Only the assignments in this state, or None for every state.

        Returns:
            One line for each assignment, oldest issue first.
        """
        wanted = None if state is None else state.value
        who = None if holder is None else str(holder)
        found = self.connection.execute(_AN_ASSIGNMENT, (who, who, wanted, wanted)).fetchall()
        lines = []
        for row in found:
            kind, state_text = AssignmentKind(str(row[1])), AssignmentState(str(row[2]))
            issued = dt.datetime.fromisoformat(str(row[5]))
            batch = (
                row[10] if kind is not AssignmentKind.ESCALATION else self._escalated(str(row[0]))
            )
            lines.append(
                AssignmentLine(
                    assignment=AssignmentId(UUID(str(row[0]))),
                    kind=kind,
                    state=state_text,
                    holder=PersonId(UUID(str(row[3]))),
                    issued_by=PersonId(UUID(str(row[4]))),
                    issued_at=issued,
                    reached_at=reached_at_of(
                        state_text, issued, *(_moment(row[i]) for i in (6, 7, 11))
                    ),
                    last_answer_at=_moment(row[8]),
                    time_limit=None if row[9] is None else dt.timedelta(microseconds=int(row[9])),
                    batch=None if batch is None else BatchId(UUID(str(batch))),
                )
            )
        return lines

    def shown_batches(
        self, batch: BatchId | None, holder: PersonId | None, state: AssignmentState | None
    ) -> list[tuple[BatchId, str]]:
        """Read the batches that have an assignment of the person and the state (UC-42 main.1).

        Args:
            batch: Only this batch, or None for every batch.
            holder: Only batches that this person holds or held, or None.
            state: Only batches with an assignment in this state, or None.

        Returns:
            Each batch with its code, in the order of the codes.
        """
        wanted = None if batch is None else str(batch)
        state_text = None if state is None else state.value
        holder_text = None if holder is None else str(holder)
        rows = self.connection.execute(
            "SELECT DISTINCT b.id, b.code FROM batch b JOIN batch_assignment t ON t.batch = b.id"
            " JOIN assignment a ON a.id = t.id WHERE (? IS NULL OR b.id = ?)"
            " AND (? IS NULL OR a.holder = ?) AND (? IS NULL OR a.state = ?) ORDER BY b.code, b.id",
            (wanted, wanted, holder_text, holder_text, state_text, state_text),
        )
        return [(BatchId(UUID(str(identifier))), str(code)) for identifier, code in rows]

    def hand_backs_of(self, batch: BatchId) -> list[HandBack]:
        """Read every hand-back that counted on a batch, whatever its assignment's state is now.

        Args:
            batch: The batch.

        Returns:
            Each hand-back that counted, oldest first.
        """
        rows = self.connection.execute(
            "SELECT a.holder, c.closed_at, h.reason, h.note FROM batch_assignment t"
            " JOIN assignment a ON a.id = t.id JOIN assignment_closing c ON c.assignment = a.id"
            " JOIN hand_back h ON h.id = c.id WHERE t.batch = ? ORDER BY c.closed_at, c.id",
            (str(batch),),
        )
        return [
            HandBack(
                holder=PersonId(UUID(str(holder))),
                handed_back_at=dt.datetime.fromisoformat(str(at)),
                reason=HandBackReason(str(reason)),
                note=note,
            )
            for holder, at, reason, note in rows
        ]

    def replaced_on(self, batch: BatchId) -> list[PersonId]:
        """Read the people whom a coordinator replaced on a batch, in the order she replaced them.

        Args:
            batch: The batch.

        Returns:
            The identifiers of the replaced holders.
        """
        rows = self.connection.execute(
            "SELECT a.holder FROM batch_assignment t JOIN assignment a ON a.id = t.id"
            " JOIN assignment_closing c ON c.assignment = a.id JOIN reassignment r ON r.id = c.id"
            " WHERE t.batch = ? ORDER BY c.closed_at, c.id",
            (str(batch),),
        )
        return [PersonId(UUID(str(row[0]))) for row in rows]

    def _escalated(self, escalation: str) -> str | None:
        row = self.connection.execute(_AN_ESCALATED_BATCH, (escalation,)).fetchone()
        return None if row is None else str(row[0])

    def code_of(self, batch: BatchId) -> str:
        """Read a batch's code.

        Args:
            batch: The batch.

        Returns:
            The code, which names the batch to people.
        """
        row = self.connection.execute(
            "SELECT code FROM batch WHERE id = ?", (str(batch),)
        ).fetchone()
        return str(row[0])

    def progress(self, line: AssignmentLine) -> tuple[int, int]:
        """Read how far an assignment's holder is: what she answered, and what there was to answer.

        An annotation batch counts sequences answered over sequences covered. A review batch counts
        doubtful fields answered over fields held, her answered fields included once they left the
        batch. An escalation counts the escalated fields she answered over those she received
        (UC-42 main.2).

        Args:
            line: The assignment.

        Returns:
            The answered and the total.
        """
        review = line.kind is not AssignmentKind.ANNOTATION
        if line.kind is AssignmentKind.ESCALATION:
            rows = self.connection.execute(
                "SELECT field_of_a_sequence FROM escalation_escalated_fields WHERE escalation = ?",
                (str(line.assignment),),
            ).fetchall()
            total = {FieldOfASequenceId(UUID(str(row[0]))) for row in rows}
            answered = {field for field in self._fields_she_answered(line.holder) if field in total}
            return len(answered), len(total)
        mine = self.answers_of(line.assignment)
        done = sequences_answered(mine, review=review)
        if line.kind is AssignmentKind.ANNOTATION:
            covered = self.connection.execute(
                "SELECT covered_sequences FROM batch_assignment WHERE id = ?",
                (str(line.assignment),),
            ).fetchone()
            return done, len(BatchAssignment.read_column(str(covered[0]))[0])
        held = {
            FieldOfASequenceId(UUID(str(row[0])))
            for row in self.connection.execute(
                "SELECT field_of_a_sequence FROM held_field WHERE review_batch = ? AND held = 1",
                (str(line.batch),),
            )
        }
        return done, len(held | {row.field for row in mine if row.counted})

    def _fields_she_answered(self, person: PersonId) -> set[FieldOfASequenceId]:
        rows = self.connection.execute(
            "SELECT o.field_of_a_sequence FROM answer a JOIN observation o ON o.id = a.id"
            " WHERE a.classified_by = ? AND a.counted = 1",
            (str(person),),
        )
        return {FieldOfASequenceId(UUID(str(row[0]))) for row in rows}


def _moment(column: object) -> dt.datetime | None:
    return None if column is None else dt.datetime.fromisoformat(str(column))
