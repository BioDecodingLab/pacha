"""The rule that closes an assignment, and the handlers of its hand-back and cancellation.

A closing counts only while its assignment is Issued or Being worked and its batch is not
cancelled. The first closing to arrive therefore wins on every computer, and a later one stays
in the history, not counted (UC-05 E2.1; D-370). The rule serves every closing of one assignment:
the hand-back and the coordinator's cancellation of one assignment here, and the reassignment of
UC-07 V1, which task A9-REASSIGN (#766) builds. The cancellation of a whole batch keeps its own
handler, which must close the assignments of a batch that its own act cancelled
(``pacha.annotation.batch_records``), so a Cancellation record goes to the handler of its kind.

A record that waits for its stamp changes no row, because a closing counts only against the
state at its arrival. A closing that does not count writes no row either, so the file's closing
rows name only the closing that ended each assignment, and the record file keeps the others
(D-265). A second handing of a record finds its assignment closed and changes nothing, so a
replay in arrival order rebuilds the same rows (C52 of D-1079, D-1091).
"""

import datetime as dt
import json
import sqlite3
from dataclasses import dataclass
from typing import Final, Self
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, ValidationError

from pacha.annotation.batch_records import CancellationHandler
from pacha.annotation.domain import HandBack
from pacha.shared_kernel.enumerations import AssignmentState, BatchState, HandBackReason
from pacha.shared_kernel.files import OwnFile, to_column
from pacha.shared_kernel.identifiers import AssignmentId, PersonId
from pacha.shared_kernel.records import Record, Verdict
from pacha.shared_kernel.values import ArrivalKey

HAND_BACK: Final = HandBack.record_type

# The states in which an assignment still has work to do, the only ones a closing ends.
_WORKING: Final = frozenset({AssignmentState.ISSUED, AssignmentState.BEING_WORKED})

_ASSIGNMENT: Final = (
    "SELECT a.state, b.state, a.holder, a.issued_at, a.time_limit FROM assignment a"
    " JOIN batch_assignment t ON t.id = a.id JOIN batch b ON b.id = t.batch WHERE a.id = ?"
)


def closing_counts(assignment: AssignmentState, batch: BatchState) -> bool:
    """Tell whether a closing that arrives now ends the assignment.

    For example, a hand-back that arrives at 10:02, after a coordinator's cancellation that
    arrived at 10:01, finds the assignment Cancelled and does not count (UC-05 E2).

    Args:
        assignment: The assignment's state when the closing arrives.
        batch: The state of the assignment's batch when the closing arrives.

    Returns:
        True when the assignment is Issued or Being worked and its batch is not cancelled.
    """
    return assignment in _WORKING and batch is not BatchState.CANCELLED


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
        state: The assignment's state.
        batch_state: The state of the assignment's batch.
        holder: The person who holds the assignment.
        issued_at: The trusted time of its issue.
        time_limit: How long she has, or None for an assignment without a limit.
    """

    state: AssignmentState
    batch_state: BatchState
    holder: PersonId
    issued_at: dt.datetime
    time_limit: dt.timedelta | None

    @classmethod
    def read(cls, connection: sqlite3.Connection, assignment: AssignmentId) -> Self | None:
        """Read a batch assignment and its batch from the module's file.

        Args:
            connection: The module's own file, inside the subscriber's transaction.
            assignment: The assignment that the closing names.

        Returns:
            The assignment; None when the file holds no batch assignment of that identifier,
            such as one whose take lost on arrival.
        """
        row = connection.execute(_ASSIGNMENT, (to_column(assignment),)).fetchone()
        if row is None:
            return None
        state, batch_state, holder, issued_at, time_limit = row
        return cls(
            AssignmentState(str(state)),
            BatchState(str(batch_state)),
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
    connection.execute("UPDATE assignment SET state = ? WHERE id = ?", (state.value, column))
    connection.execute(
        "INSERT OR IGNORE INTO assignment_closing (id, closed_at, assignment) VALUES (?, ?, ?)",
        (str(record.identifier), to_column(closed_at), column),
    )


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
            "INSERT OR IGNORE INTO hand_back (id, reason, note) VALUES (?, ?, ?)",
            (str(record.identifier), body.reason.value, body.note),
        )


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
        closable = _Closable.read(self._connection, body.assignment)
        if closable is None or not closing_counts(closable.state, closable.batch_state):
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
