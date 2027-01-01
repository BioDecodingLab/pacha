"""The rule that closes an assignment, and the handlers of its three closings.

A closing counts only while its assignment is Issued or Being worked and its batch, if it has one,
is not cancelled. The first closing to arrive therefore wins on every computer, and a later one
stays in the history, not counted (UC-05 E2.1; D-370). An end that the holder gave her batch
closes nothing before its record arrives, although her own computer shows her assignment Complete
at once (``pacha.annotation.arrived_state``). The rule serves every closing of one
assignment: the hand-back, the coordinator's cancellation of one assignment and her reassignment of
it (UC-07 V1). It serves an escalation too, which has no batch (UC-19 E5.1, E10.1). The cancellation
of a whole batch keeps its own handler, which must close the assignments of a batch that its own act
cancelled (``pacha.annotation.batch_records``), so a Cancellation record goes to the handler of its
kind.

A reassignment of a batch assignment writes three records: the closing, the new assignment and,
when she names fields, a discard. The new assignment and the discard carry a mark that names the
closing. The new assignment counts only once the closing it names counted, so a person's own
take, which any member may write, gains nothing by carrying a mark (UC-07 V1.2; D-370, D-545). A
new assignment that arrives before its closing waits in its row of covered sequences, and the
closing issues it when it counts. A closing that does not count drops the new assignment that
waits for it. A new assignment that arrives once another closing ended the marked assignment is
dropped at once, so a reassignment that lost leaves no assignment on any computer, its author's
included. The discard holds no power that an unmarked discard lacks, so it counts while the old
assignment still works at its arrival or its closing counted. The records of one file reach a
computer in the order of their identifiers, which for one act is random (D-1091).

The reassignment of an escalation writes one record alone. The closing carries the new escalation
in its own body, so the two arrive together, and the handler issues the new one once the closing
counts (UC-19 E10.1, D-544).

A record that waits for its stamp changes no row, because a closing counts only against the
state at its arrival. A closing that does not count writes no row either, so the file's closing
rows name only the closing that ended each assignment, and the record file keeps the others
(D-265). A second handing of a record finds its assignment closed and changes nothing, so a
replay in arrival order rebuilds the same rows (C52 of D-1079, D-1091).
"""

import datetime as dt
import json
import sqlite3
from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from typing import Final, Protocol, Self
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, JsonValue, ValidationError

from pacha.annotation.arrived_state import ARRIVED_STATE
from pacha.annotation.batch_records import CancellationHandler, DiscardHandler
from pacha.annotation.batch_versions import BatchVersionRows
from pacha.annotation.domain import WORKING_STATES, HandBack, Reassignment
from pacha.annotation.emptied import EmptiedAssignments
from pacha.annotation.escalation_records import EscalationHandler
from pacha.shared_kernel.enumerations import (
    AssignmentKind,
    AssignmentState,
    BatchState,
    HandBackReason,
)
from pacha.shared_kernel.files import OwnFile, to_column
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    BatchId,
    FieldOfASequenceId,
    ObservationId,
    PersonId,
    RecordId,
)
from pacha.shared_kernel.records import Record, Verdict
from pacha.shared_kernel.values import ArrivalKey

HAND_BACK: Final = HandBack.record_type
REASSIGNMENT: Final = Reassignment.record_type

REASSIGNED_KEY: Final = "reassigned"
"""The key of the body of a new assignment or a discard that a reassignment issued."""

# A batch assignment reads its batch, and one whose batch the file lacks is left out. An escalation
# has no batch (D-174).
_ASSIGNMENT: Final = (
    f"SELECT {ARRIVED_STATE}, b.state,"  # noqa: S608  # nosec B608  # Fixed text, no value.
    " a.holder, a.issued_at, a.time_limit FROM assignment a"
    " LEFT JOIN batch_assignment t ON t.id = a.id LEFT JOIN batch b ON b.id = t.batch"
    " WHERE a.id = ? AND (b.id IS NOT NULL OR a.kind = ?)"
)


def closing_counts(assignment: AssignmentState, batch: BatchState | None) -> bool:
    """Tell whether a closing that arrives now ends the assignment.

    For example, a hand-back that arrives at 10:02, after a coordinator's cancellation that
    arrived at 10:01, finds the assignment Cancelled and does not count (UC-05 E2).

    Args:
        assignment: The assignment's state when the closing arrives, by the records that arrived
            before it.
        batch: The state of the assignment's batch when the closing arrives; None for an
            escalation, which has no batch.

    Returns:
        True when the assignment is Issued or Being worked and its batch is not cancelled.
    """
    return assignment in WORKING_STATES and batch is not BatchState.CANCELLED


class _HandBackBody(BaseModel):
    """The keys of a hand-back's body, as ``HandBack.body`` writes them."""

    model_config = ConfigDict(strict=True, frozen=True, extra="ignore")

    assignment: AssignmentId
    closed_at: AwareDatetime
    reason: HandBackReason
    note: str | None = None


def _read[B: BaseModel](reading: type[B], record: Record) -> B | None:
    # A computer judges a record by its signature and its author's right to write it, not by its
    # body, so a body that lacks its keys is read as none and changes no row (D-370).
    try:
        return reading.model_validate_json(json.dumps(record.body))
    except ValidationError:
        return None


@dataclass(frozen=True, slots=True)
class _Closable:
    """An assignment as the handler reads it from the module's file when a closing arrives.

    Attributes:
        state: The assignment's state by the records that arrived.
        batch_state: The state of the assignment's batch, or None for an escalation.
        holder: The person who holds the assignment.
        issued_at: The trusted time of its issue.
        time_limit: How long she has, or None for an assignment without a limit.
    """

    state: AssignmentState
    batch_state: BatchState | None
    holder: PersonId
    issued_at: dt.datetime
    time_limit: dt.timedelta | None

    @classmethod
    def read(cls, connection: sqlite3.Connection, assignment: AssignmentId) -> Self | None:
        """Read an assignment and, when it has one, its batch from the module's file.

        Args:
            connection: The module's own file, inside the subscriber's transaction.
            assignment: The assignment that the closing names.

        Returns:
            The assignment; None when the file holds neither a batch assignment nor an
            escalation of that identifier, such as a take that lost on arrival.
        """
        row = connection.execute(
            _ASSIGNMENT, (to_column(assignment), AssignmentKind.ESCALATION.value)
        ).fetchone()
        if row is None:
            return None
        state, batch_state, holder, issued_at, time_limit = row
        return cls(
            AssignmentState(str(state)),
            None if batch_state is None else BatchState(str(batch_state)),
            PersonId(UUID(str(holder))),
            dt.datetime.fromisoformat(str(issued_at)),
            None if time_limit is None else dt.timedelta(microseconds=int(time_limit)),
        )

    def may_close(self, record: Record, reason: HandBackReason, stamp: dt.datetime) -> bool:
        """Tell whether a hand-back's author may close this assignment.

        The role matrix gives PACHA's hand-back no role, so any member may write a HandBack
        record, and the handler checks who may close the assignment (QA-5, D-190). For example, a
        limit of 14 days from 1 March at 10:00 lets PACHA's hand-back count only from a record
        stamped after 15 March at 10:00.

        Args:
            record: The hand-back's record.
            reason: The reason that its body gives.
            stamp: The record's arrival stamp, which the notaries set (D-371).

        Returns:
            True for the holder's own hand-back, or for PACHA's once her limit lies before the
            stamp.
        """
        if reason is not HandBackReason.HER_TIME_RAN_OUT:
            return record.author == self.holder
        return self.time_limit is not None and self.issued_at + self.time_limit < stamp


def _still_works(connection: sqlite3.Connection, assignment: AssignmentId) -> bool:
    # The closing rule over the file's rows: the assignment exists, is Issued or Being worked by
    # the records that arrived, and its batch, if it has one, is not cancelled (UC-05 E2.1).
    closable = _Closable.read(connection, assignment)
    return closable is not None and closing_counts(closable.state, closable.batch_state)


class _CancellationBody(BaseModel):
    """The keys of a cancellation of one assignment, as ``Cancellation.body`` writes them."""

    model_config = ConfigDict(strict=True, frozen=True, extra="ignore")

    assignment: AssignmentId
    closed_at: AwareDatetime
    reason: str


def _close(
    connection: sqlite3.Connection,
    record: Record,
    assignment: AssignmentId,
    closed_at: AwareDatetime,
    state: AssignmentState,
) -> None:
    # The caller checked the closing rule, so the assignment still works. It moves to its closed
    # state, and the closing keeps the record's identifier. A second handing of the record then
    # finds the assignment closed and never reaches here (C52 of D-1079). The caller writes the
    # row of the closing's own kind, such as its reason.
    column = to_column(assignment)
    # The closing keeps the fields that still wait for the holder of an escalation, since each may
    # go to another expert before the Desktop shell tells who escalated it (UC-19 E5.1, D-1091).
    left = _escalated_fields_waiting(connection, assignment)
    connection.execute("UPDATE assignment SET state = ? WHERE id = ?", (state.value, column))
    connection.execute(
        "INSERT OR IGNORE INTO assignment_closing (id, closed_at, assignment, fields_left)"
        " VALUES (?, ?, ?, ?)",
        (
            str(record.identifier),
            to_column(closed_at),
            column,
            json.dumps(sorted(str(field) for field in left)),
        ),
    )


def _escalated_fields_waiting(
    connection: sqlite3.Connection, assignment: AssignmentId
) -> frozenset[FieldOfASequenceId]:
    # A field that became Final, or whose doubt ended, before its holder answered goes back to no
    # queue, so the rule of a replacement leaves it out here too (UC-19 E7). An assignment of a
    # batch holds no escalated field.
    escalation = connection.execute(
        "SELECT holder FROM assignment WHERE id = ? AND kind = ?",
        (to_column(assignment), AssignmentKind.ESCALATION.value),
    ).fetchone()
    if escalation is None:
        return frozenset()
    holder = PersonId(UUID(str(escalation[0])))
    return EmptiedAssignments(connection).waiting_fields(assignment, holder)


class HandBackHandler:
    """Closes an assignment as Handed back when its hand-back arrives first (UC-05 main.4, V4).

    Only the holder hands back her own assignment (QA-5). PACHA's hand-back at a specialist's
    time limit comes from whichever computer reads the limit first, under that computer's person.
    It therefore counts from any author once the limit lies before the record's arrival stamp,
    which the notaries set and no computer's clock decides (D-511, D-371).
    """

    def __init__(self, own: OwnFile) -> None:
        """Keep the module's own file, which the subscriber's transaction has open.

        Args:
            own: The module's own file.
        """
        self._connection = own.connection

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Keep the hand-back's rows and move the assignment to Handed back, if it counts.

        Args:
            record: The hand-back's record.
            arrival: The record's arrival key, or None while the record waits.
        """
        body = _read(_HandBackBody, record)
        if body is None or arrival is None or record.verdict is Verdict.NOT_COUNTED:
            return
        closable = _Closable.read(self._connection, body.assignment)
        if closable is None:
            return
        if not closing_counts(closable.state, closable.batch_state):
            return
        if not closable.may_close(record, body.reason, arrival.stamp):
            return
        _close(
            self._connection, record, body.assignment, body.closed_at, AssignmentState.HANDED_BACK
        )
        self._connection.execute(
            "INSERT OR IGNORE INTO hand_back (id, reason, note, arrived_at) VALUES (?, ?, ?, ?)",
            (str(record.identifier), body.reason.value, body.note, to_column(arrival.stamp)),
        )
        # A problem with the media holds an annotation batch off the offer (UC-05 V5.1). The
        # batch's row follows from the hand-backs and releases, so their order does not matter.
        batch = _batch_of(self._connection, body.assignment)
        if batch is not None and body.reason is HandBackReason.A_PROBLEM_WITH_THE_MEDIA:
            BatchVersionRows(self._connection).show(batch)


class AssignmentCancellationHandler:
    """Closes an assignment as Cancelled when a coordinator's cancellation of it arrives first.

    The cancellation counts while the assignment is Issued or Being worked and its batch is not
    cancelled (UC-07 V2; D-370). The answers of the person stay as they are, because a discard of
    some of them is a record of its own (UC-07 V2.1). Only a coordinator writes a Cancellation
    record, which the arrival check enforces from the role matrix (QA-5, D-190), so the handler
    checks no author.
    """

    def __init__(self, own: OwnFile) -> None:
        """Keep the module's own file, which the subscriber's transaction has open.

        Args:
            own: The module's own file.
        """
        self._connection = own.connection

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Keep the cancellation's rows and move the assignment to Cancelled, if it counts.

        Args:
            record: The cancellation's record.
            arrival: The record's arrival key, or None while the record waits.
        """
        body = _read(_CancellationBody, record)
        if body is None or arrival is None or record.verdict is Verdict.NOT_COUNTED:
            return
        if not _still_works(self._connection, body.assignment):
            return
        _close(self._connection, record, body.assignment, body.closed_at, AssignmentState.CANCELLED)
        self._connection.execute(
            "INSERT OR IGNORE INTO cancellation (id, reason) VALUES (?, ?)",
            (str(record.identifier), body.reason),
        )


class CancellationRecordHandler:
    """Hands a Cancellation record to the rule of its kind: one assignment's or a batch's.

    Both kinds share the record type. The record of a batch's cancellation carries the mark of its
    act, which judges the act against the batch's other acts (UC-06 V6.2). A coordinator's
    cancellation of one assignment carries none and counts by the closing rule (UC-07 V2).
    """

    def __init__(self, own: OwnFile) -> None:
        """Keep the handler of each kind over the module's own file.

        Args:
            own: The module's own file.
        """
        self._of_a_batch = CancellationHandler(own)
        self._of_one_assignment = AssignmentCancellationHandler(own)

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Hand the record to the handler of its kind.

        Args:
            record: The cancellation's record.
            arrival: The record's arrival key, or None while the record waits.
        """
        if "act" in record.body:
            self._of_a_batch.handle(record, arrival)
        else:
            self._of_one_assignment.handle(record, arrival)


class _ReassignmentBody(BaseModel):
    """The keys of a reassignment, as ``Reassignment.body`` writes them."""

    model_config = ConfigDict(strict=True, frozen=True, extra="ignore")

    assignment: AssignmentId
    closed_at: AwareDatetime
    reason: str
    replacement: AssignmentId


class Replacements(Protocol):
    """What issues the new assignment of a reassignment once the reassignment counted.

    The handler of the takes implements it, because the new assignment counts by the rules of a
    take: its batch is open and a place in the batch's limit is free (C12 of D-1066).
    """

    def issue(
        self, replacement: AssignmentId, *, reassignment: Record, batch: BatchId, at: ArrivalKey
    ) -> None:
        """Issue the new assignment that waits, if the reassignment's author issued it.

        Args:
            replacement: The new assignment, as the counted reassignment names it.
            reassignment: The reassignment's record, whose author must have issued the assignment.
            batch: The batch of the assignment that the reassignment closed.
            at: The reassignment's arrival, where the new assignment counts.
        """

    def drop(self, replacement: AssignmentId, *, reassignment: RecordId) -> None:
        """Forget the new assignment that waits for a reassignment that did not count.

        Args:
            replacement: The new assignment, as the reassignment that did not count names it.
            reassignment: The identifier of that reassignment's record, which the waiting
                assignment's mark must name.
        """


class ReassignmentHandler:
    """Closes an assignment as Reassigned when a coordinator's reassignment of it arrives first.

    The reassignment counts while the assignment is Issued or Being worked and its batch is not
    cancelled (UC-07 V1; D-370, D-544). Once it counts, it issues the new assignment that waits for
    it, or the escalation that the record holds (UC-19 E10.1). One that does not count, because
    another closing arrived first or the arrival check refused it, drops that assignment instead.
    The person's answers stay as they are, because a discard of some of them is a record of its own.
    Only a coordinator writes a Reassignment record, which the arrival check enforces from the role
    matrix (QA-5, D-190), so the handler checks no role.
    """

    def __init__(self, own: OwnFile, replacements: Replacements) -> None:
        """Keep the module's own file, which the subscriber's transaction has open.

        Args:
            own: The module's own file.
            replacements: What issues the new assignment once the reassignment counted.
        """
        self._connection = own.connection
        self._replacements = replacements
        self._escalations = EscalationHandler(own)

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Keep the reassignment's rows, move the assignment to Reassigned and issue its successor.

        A reassignment that does not count drops the new assignment that waits for it.

        Args:
            record: The reassignment's record.
            arrival: The record's arrival key, or None while the record waits.
        """
        body = _read(_ReassignmentBody, record)
        if body is None or arrival is None:
            return
        counts = record.verdict is not Verdict.NOT_COUNTED and _still_works(
            self._connection, body.assignment
        )
        if not counts:
            # The new assignment would wait for this reassignment for ever, and on its author's
            # computer would stay as a take that nothing judges (UC-07 V1.2, D-370). A second
            # handing of a reassignment that counted reaches this line too, since its own closing
            # ended the assignment. That second handing drops nothing, because the new assignment
            # that the first handing issued no longer waits (C52 of D-1079).
            self._replacements.drop(body.replacement, reassignment=record.identifier)
            return
        batch = _batch_of(self._connection, body.assignment)
        _close(
            self._connection, record, body.assignment, body.closed_at, AssignmentState.REASSIGNED
        )
        # The row and the new escalation of a replacement are written in one transaction, so that
        # every later read of the holdings finds the reassignment (UC-19 E10.1).
        self._connection.execute(
            "INSERT OR IGNORE INTO reassignment (id, reason, replacement) VALUES (?, ?, ?)",
            (str(record.identifier), body.reason, to_column(body.replacement)),
        )
        if batch is None:
            self._escalations.issue_replacement(record)
            return
        self._replacements.issue(body.replacement, reassignment=record, batch=batch, at=arrival)


def _batch_of(connection: sqlite3.Connection, assignment: AssignmentId) -> BatchId | None:
    # The caller found the assignment working, so a batch assignment's row of covered sequences
    # exists; an escalation has none.
    row = connection.execute(
        "SELECT batch FROM batch_assignment WHERE id = ?", (to_column(assignment),)
    ).fetchone()
    return None if row is None else BatchId(UUID(str(row[0])))


@dataclass(frozen=True, slots=True)
class ReassignmentMark:
    """What the new assignment and the discard of a reassignment carry to say whose they are.

    Attributes:
        reassignment: The identifier of the reassignment's record, the act's closing.
        assignment: The assignment that the reassignment replaces.
        discarded: The answers that the act discards, on the mark of the new assignment alone. The
            records of one act arrive in a random order, so the place of the new assignment is
            counted without these answers whether their discard arrived already or not (UC-07
            V1.2, D-1091).
    """

    reassignment: RecordId
    assignment: AssignmentId
    discarded: frozenset[ObservationId] = frozenset()

    def body(self) -> dict[str, JsonValue]:
        """Write the mark as the key ``reassigned`` of a record's body.

        Returns:
            The mark as JSON values; the key ``discarded`` is there only when the mark names an
            answer.
        """
        mark: dict[str, JsonValue] = {
            "reassignment": str(self.reassignment),
            "assignment": str(self.assignment),
        }
        if self.discarded:
            mark["discarded"] = [*sorted(str(answer) for answer in self.discarded)]
        return mark


class _MarkBody(BaseModel):
    """The mark, as ``ReassignmentMark.body`` writes it."""

    model_config = ConfigDict(strict=True, frozen=True, extra="ignore")

    reassignment: RecordId
    assignment: AssignmentId
    discarded: frozenset[ObservationId] = frozenset()


class ReplacementTie(StrEnum):
    """How a new assignment that carries a mark stands to the reassignment that it names.

    Attributes:
        NAMED: The reassignment counted and names this assignment as the replacement of the
            marked assignment, in the same batch.
        WAITS: No reassignment of that identifier counted yet, and the marked assignment still
            works, so the new assignment waits for it.
        REFUSED: The reassignment counted and names something else, so the mark is forged, or the
            marked assignment is closed and no reassignment of that identifier can count any more.
    """

    NAMED = "named"
    WAITS = "waits"
    REFUSED = "refused"


class ReassignmentJudge:
    """Judges the records that a reassignment issues beside its closing, when each arrives.

    The new assignment counts only with a closing that counted and names it. The discard counts
    when the old assignment still works at its arrival, or when the reassignment that it names
    counted and closed it (UC-07 V1.2; D-370). A discard with a mark gains nothing over one without
    (a coordinator's discard counts whatever closes the assignment), so the mark can only hold it
    back after another closing arrived first. Both verdicts read the file's rows and no record's
    position.
    """

    def __init__(self, connection: sqlite3.Connection) -> None:
        """Keep the connection to the module's own file.

        Args:
            connection: The connection that the subscriber's transaction has open.
        """
        self._connection = connection

    def tie(self, take: AssignmentId, batch: BatchId, mark: ReassignmentMark) -> ReplacementTie:
        """Tell whether a counted reassignment names a new assignment as its replacement.

        Args:
            take: The new assignment, which is its record's identifier.
            batch: The batch that its record names.
            mark: The mark that its record carries.

        Returns:
            NAMED when the reassignment of the mark counted, closed the marked assignment and
            names the take as its replacement, and the marked assignment lies in the batch; WAITS
            when no reassignment of that identifier counted and the marked assignment still works;
            REFUSED when it counted and names something else, or when another closing ended the
            marked assignment first.
        """
        row = self._connection.execute(
            "SELECT r.replacement, c.assignment, t.batch FROM reassignment r"
            " JOIN assignment_closing c ON c.id = r.id"
            " JOIN batch_assignment t ON t.id = c.assignment WHERE r.id = ?",
            (to_column(mark.reassignment),),
        ).fetchone()
        if row is None:
            # A closing counts only while its assignment works, so once another closing ended the
            # marked assignment, the reassignment of the mark can never count (UC-07 V1.2; D-370).
            works = _still_works(self._connection, mark.assignment)
            return ReplacementTie.WAITS if works else ReplacementTie.REFUSED
        named = (str(row[0]), str(row[1]), str(row[2])) == (
            str(take),
            str(mark.assignment),
            str(batch),
        )
        return ReplacementTie.NAMED if named else ReplacementTie.REFUSED

    def discard_counts(self, record: Record) -> bool:
        """Tell whether a record of a discard counts at its arrival.

        Args:
            record: The record of a discard.

        Returns:
            True for a discard with no mark. For one with a mark, True when the replaced
            assignment still works or its reassignment counted; False when another closing
            arrived first or the mark is unreadable.
        """
        if REASSIGNED_KEY not in record.body:
            return True
        mark = self.mark_of(record)
        if mark is None:
            return False
        counted = self._connection.execute(
            "SELECT 1 FROM reassignment WHERE id = ?", (to_column(mark.reassignment),)
        ).fetchone()
        return counted is not None or _still_works(self._connection, mark.assignment)

    @staticmethod
    def mark_of(record: Record) -> ReassignmentMark | None:
        """Read the mark that a record carries.

        Args:
            record: The record of a new assignment or a discard.

        Returns:
            The mark; None when the record carries none or its mark lacks a key.
        """
        return ReassignmentJudge.mark_in(record.body)

    @staticmethod
    def mark_in(body: Mapping[str, object]) -> ReassignmentMark | None:
        """Read the mark that the body of a record carries.

        Args:
            body: The body of a new assignment or a discard.

        Returns:
            The mark; None when the body carries none or its mark lacks a key.
        """
        kept = body.get(REASSIGNED_KEY)
        if kept is None:
            return None
        try:
            read = _MarkBody.model_validate_json(json.dumps(kept))
        except ValidationError:
            return None
        return ReassignmentMark(read.reassignment, read.assignment, read.discarded)


class DiscardRecordHandler:
    """Hands a Discard record to the discard rule once the act that wrote it counts.

    A discard that a reassignment issued carries its mark and counts only while the replaced
    assignment still works or its reassignment counted (UC-07 V1.2). Every other discard counts
    whatever closes the assignment, as a discard of a Complete assignment does (UC-07 V5).
    """

    def __init__(self, own: OwnFile) -> None:
        """Keep the judge of a reassignment's records and the discard rule over the module's file.

        Args:
            own: The module's own file.
        """
        self._judge = ReassignmentJudge(own.connection)
        self._discards = DiscardHandler(own)

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Keep the discard and stop its answers from counting, if its act counts.

        Args:
            record: The discard's record.
            arrival: The record's arrival key, or None while the record waits.
        """
        if arrival is not None and not self._judge.discard_counts(record):
            return
        self._discards.handle(record, arrival)
