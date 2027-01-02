"""The handlers of a coordinator's acts on batches: a cancellation, a deletion and a freeing.

The module also handles the discard of answers here. Every act is a record (D-265), and none of
them shows on a computer before its record arrives, because the act counts only when its record
is the earliest on every batch it names (UC-06 V2, V6, V8, V9; D-370). The first record of an act
that a handler receives judges the act once, from the rows that earlier arrivals left, and keeps
the verdict in ``batch_act``. The other records of the act, which sort at random in their file
(D-1091), read that verdict, so a replay in arrival order rebuilds the same rows (C52 of D-1079).

Each handler reads its body through a strict model, so a body without its keys changes no row,
and each writes with ``INSERT OR IGNORE`` or with an update that a second handing leaves as it is.
"""

import json
import sqlite3
import uuid
from typing import Final, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, ValidationError

from pacha.annotation.arrived_state import ARRIVED_STATE, mark_completed
from pacha.annotation.batch_acts import ActId, ActMark, BatchAct, BatchSight, act_counts
from pacha.annotation.batch_reads import BatchActReads
from pacha.annotation.domain import BatchAssignment
from pacha.shared_kernel.enumerations import (
    AnswerState,
    AssignmentState,
    BatchState,
    FieldState,
    MembershipEnd,
    NotCountedReason,
)
from pacha.shared_kernel.files import OwnFile, to_column
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    BatchId,
    FieldOfASequenceId,
    ObservationFieldId,
    ObservationId,
    PersonId,
    RecordId,
    SequenceId,
)
from pacha.shared_kernel.records import Record, Verdict
from pacha.shared_kernel.sequence_states import RowState, StatesByField, is_complete, rows_by_field
from pacha.shared_kernel.values import ArrivalKey
from pacha.shared_kernel.views import identifier_list

CANCELLATION: Final = "Cancellation"
DISCARD: Final = "Discard"

EXCLUDE_PERSON_ANSWERS: Final = "exclude_person_answers"
"""The word that the discard of a person's answers carries as its act (UC-36 V12.3).

The discard joins no act on a batch, so the word stands where a batch's discard carries the mark of
its act. Records of earlier releases carry the word, so it never changes (D-1093).
"""

ROLE_REMOVED_REASON: Final = "role removed"
"""The reason that the discard of a person's answers keeps (UC-36 V12, Q4 of the contract)."""
FREEING: Final = "Freeing"

# The states of an assignment that hold its batch, whose person may still answer in it or has
# answered all of it (D-518).
_HOLDING: Final = (
    AssignmentState.ISSUED.value,
    AssignmentState.BEING_WORKED.value,
    AssignmentState.COMPLETE.value,
)
# The states that keep an assignment working, which a cancellation may close (UC-06 V6.2). The
# handlers compare them with ARRIVED_STATE, since an end that waits closes nothing yet (D-370).
_OPEN: Final = (AssignmentState.ISSUED.value, AssignmentState.BEING_WORKED.value)

# The assignments of one batch that hold it, with what each covers.
_ASSIGNMENTS: Final = (
    "SELECT a.id, a.holder, b.covered_sequences FROM assignment a"
    " JOIN batch_assignment b ON b.id = a.id WHERE b.batch = ? AND a.state IN (?, ?, ?)"
)

# A field or a removal that waits is on its author's computer alone, and a refused record creates
# no field (D-370). A field therefore enters the sequence's state at its arrival, and the rows of
# an ended track leave it at the arrival of that track's removal. A freeing then completes the same
# assignments on every computer (C52 of D-1079). The statement reads every field of the sequence,
# since the observation type decides whether the sequence is a blank also in a batch that does not
# ask it (D-277).
STATES_OF_SEQUENCE: Final = (
    "SELECT s.id, s.field, s.state, s.final_blank, s.track IS NOT NULL FROM field_of_a_sequence s"
    " WHERE s.sequence = ?"
    " AND s.arrived_at IS NOT NULL"
    " AND NOT EXISTS (SELECT 1 FROM removal_record r"
    " WHERE r.removed = s.track AND r.arrived_at IS NOT NULL)"
)
"""Each row that decides whether a sequence is complete in a batch, with its field, its state,
whether it is Final as blank and whether it names a track.

The rule page's preview reads the same rows, to tell which sequences a version would complete.
"""


def states_of(connection: sqlite3.Connection, sequence: SequenceId) -> StatesByField:
    """Read the rows that decide whether a sequence is complete in the batches that hold it.

    Args:
        connection: The connection to Annotation's own file.
        sequence: The sequence.

    Returns:
        The arrived rows of each of its fields, without those of an ended track.
    """
    return rows_by_field(
        (
            ObservationFieldId(uuid.UUID(str(field))),
            RowState(FieldState(str(state)), final_blank=bool(blank), names_track=bool(on_track)),
        )
        for _, field, state, blank, on_track in connection.execute(
            STATES_OF_SEQUENCE, (str(sequence),)
        )
    )


def asked_by(connection: sqlite3.Connection, batch: BatchId) -> frozenset[ObservationFieldId]:
    """Read the observation fields that an annotation batch asks now.

    Args:
        connection: The connection to Annotation's own file.
        batch: The batch.

    Returns:
        The fields; none for a review batch, which holds doubtful fields.
    """
    rows = connection.execute(
        "SELECT observation_field FROM annotation_batch_asked_fields WHERE annotation_batch = ?",
        (str(batch),),
    )
    return frozenset(ObservationFieldId(uuid.UUID(str(field))) for (field,) in rows)


def answered_by(connection: sqlite3.Connection, holder: str, sequence: SequenceId) -> bool:
    """Tell whether a person gave a counted answer on a sequence.

    Args:
        connection: The connection to Annotation's own file.
        holder: The person's identifier, as the answer keeps it.
        sequence: The sequence.

    Returns:
        True when one of her answers arrived, is Current and no coordinator discarded it.
    """
    # An answer counts as the holder's while it is Current and no coordinator discarded it
    # (D-521). An answer that waits is on her computer alone, so it completes nothing until it
    # arrives (D-370, C52 of D-1079).
    found = connection.execute(
        "SELECT 1 FROM answer a JOIN observation o ON o.id = a.id"
        " JOIN field_of_a_sequence s ON s.id = o.field_of_a_sequence"
        " WHERE a.classified_by = ? AND s.sequence = ? AND a.state = ?"
        " AND o.arrived_at IS NOT NULL AND COALESCE(a.not_counted_reason, '') != ? LIMIT 1",
        (
            holder,
            str(sequence),
            AnswerState.CURRENT.value,
            NotCountedReason.DISCARDED_BY_A_COORDINATOR.value,
        ),
    ).fetchone()
    return found is not None


_ANSWERED: Final = (
    "SELECT 1 FROM answer a JOIN observation o ON o.id = a.id"
    " JOIN batch_assignment t ON t.id = a.assignment"
    " WHERE t.batch = ? AND o.arrived_at IS NOT NULL"
    " AND (o.arrived_at < ? OR (o.arrived_at = ? AND o.id < ?)) LIMIT 1"
)
_ANSWERED_AMONG: Final = (
    "SELECT 1 FROM answer a JOIN observation o ON o.id = a.id"
    " JOIN batch_assignment t ON t.id = a.assignment"
    " WHERE t.batch = ? AND o.arrived_at IS NOT NULL"
    " AND (o.arrived_at < ? OR (o.arrived_at = ? AND o.id < ?))"
    " AND o.sequence IN (SELECT value FROM json_each(?)) LIMIT 1"
)
_ANSWERED_UNSHOWN: Final = (
    "SELECT 1 FROM answer a JOIN observation o ON o.id = a.id"
    " JOIN batch_assignment t ON t.id = a.assignment"
    " WHERE t.batch = ? AND o.arrived_at IS NOT NULL"
    " AND (o.arrived_at < ? OR (o.arrived_at = ? AND o.id < ?))"
    " AND a.id NOT IN (SELECT value FROM json_each(?)) LIMIT 1"
)


class _Body(BaseModel):
    """The keys of a record's body that a handler reads; the other keys stay unread."""

    model_config = ConfigDict(strict=True, frozen=True, extra="ignore")


class _ActBody(_Body):
    """The mark of an act, as ``ActMark.body`` writes it."""

    id: ActId
    kind: BatchAct
    batches: tuple[BatchId, ...]
    sequences: tuple[SequenceId, ...]
    assignments: tuple[AssignmentId, ...]
    answers: tuple[ObservationId, ...]
    seen: tuple[ActId, ...]

    def mark(self) -> ActMark:
        """Give the mark that the body holds."""
        return ActMark(
            self.id,
            self.kind,
            self.batches,
            self.sequences,
            self.assignments,
            self.answers,
            self.seen,
        )


class _ActOnly(_Body):
    """The mark that a record of a batch's creation may carry, when a change made it."""

    act: _ActBody | None = None


class _BatchBody(_Body):
    """The keys of the record that cancels or deletes a batch."""

    batch: BatchId
    cancel_reason: str | None = None
    deleted_at: AwareDatetime | None = None
    act: _ActBody


class _CancellationBody(_Body):
    """The keys of the record that closes one assignment as cancelled."""

    assignment: AssignmentId
    closed_at: AwareDatetime
    reason: str
    act: _ActBody


class _FreeingBody(_Body):
    """The keys of the record that frees sequences of a batch."""

    batch: BatchId
    memberships: tuple[RecordId, ...]
    sequences: tuple[SequenceId, ...]
    freed_at: AwareDatetime
    reason: str
    act: _ActBody


class _DiscardBody(_Body):
    """The keys of the record that discards answers; a cancellation's discard carries its act."""

    answers: tuple[ObservationId, ...]
    discarded_at: AwareDatetime
    reason: str
    act: _ActBody | Literal["exclude_person_answers"] | None = None


def _read[B: _Body](reading: type[B], record: Record) -> B | None:
    # A computer judges a record by its signature and its author's right to write it, not by its
    # body, so a body that lacks its keys is read as none and changes no row (D-370).
    try:
        return reading.model_validate_json(json.dumps(record.body))
    except ValidationError:
        return None


class ActJudge:
    """Judges an act of a coordinator once, at the arrival of the first of its records.

    The judgement reads only what arrived before the act, so each computer reaches the verdict
    alike (D-370, D-694). The first judgement keeps its verdict in ``batch_act`` and every later
    record of the act reads it.
    """

    def __init__(self, connection: sqlite3.Connection) -> None:
        """Keep the connection to the module's own file.

        Args:
            connection: The connection that the subscriber's transaction has open.
        """
        self._connection = connection

    def counts(self, mark: ActMark, arrival: ArrivalKey, author: PersonId | None = None) -> bool:
        """Tell whether the act is the earliest on each batch it names.

        Args:
            mark: The mark that every record of the act carries.
            arrival: The arrival of the record in hand; the act sits at its stamp, and its records
                share one file and so one stamp.
            author: The coordinator who wrote the record, kept with the verdict so that her screen
                reads the act's result (UC-06 V2.2).

        Returns:
            True when the act counts.
        """
        known = self._connection.execute(
            "SELECT counts FROM batch_act WHERE id = ?", (str(mark.act),)
        ).fetchone()
        if known is not None:
            return bool(known[0])
        # The records of the act share a stamp, and the act's identifier breaks a tie with a
        # record of another file that landed at the same stamp (D-1091).
        reference = ArrivalKey(arrival.stamp, RecordId(mark.act))
        verdict = act_counts(
            mark.kind, (self._sight(batch, mark, reference) for batch in mark.batches)
        )
        self._connection.execute(
            "INSERT OR IGNORE INTO batch_act (id, counts, batches, author, mark)"
            " VALUES (?, ?, ?, ?, ?)",
            (
                str(mark.act),
                int(verdict),
                identifier_list(mark.batches),
                None if author is None else str(author),
                json.dumps(mark.body()),
            ),
        )
        return verdict

    def _sight(self, batch: BatchId, mark: ActMark, reference: ArrivalKey) -> BatchSight:
        state = self._connection.execute(
            "SELECT state FROM batch WHERE id = ?", (str(batch),)
        ).fetchone()
        if state is None or state[0] != BatchState.OPEN.value:
            return BatchSight(open=False)
        arrived = self._arrived_assignments(batch, reference)
        return BatchSight(
            open=True,
            held=any(state in _HOLDING for _, state in arrived),
            answered=self._answered(_ANSWERED, batch, reference),
            freed_answered=bool(mark.sequences)
            and self._answered(_ANSWERED_AMONG, batch, reference, identifier_list(mark.sequences)),
            unseen_act=self._unseen_act(batch, mark),
            unseen_holder=any(
                state in _OPEN and identifier not in mark.assignments
                for identifier, state in arrived
            ),
            # Only a cancellation that discards reads the answers, since one that keeps them
            # keeps whatever arrived first (UC-06 V6.2).
            unseen_answer=mark.kind is BatchAct.CANCEL_AND_DISCARD
            and self._answered(_ANSWERED_UNSHOWN, batch, reference, identifier_list(mark.answers)),
        )

    def _arrived_assignments(
        self, batch: BatchId, reference: ArrivalKey
    ) -> list[tuple[AssignmentId, str]]:
        # An assignment that waits for its arrival is no earlier than the act, so it is left out.
        rows = self._connection.execute(
            f"SELECT a.id, {ARRIVED_STATE},"  # noqa: S608  # nosec B608  # Fixed text, no value.
            " b.covered_sequences FROM assignment a"
            " JOIN batch_assignment b ON b.id = a.id WHERE b.batch = ?",
            (str(batch),),
        ).fetchall()
        found = []
        for identifier, state, column in rows:
            _, earlier = BatchAssignment.read_column(str(column))
            if earlier is not None and earlier < reference:
                found.append((AssignmentId(uuid.UUID(str(identifier))), str(state)))
        return found

    def _unseen_act(self, batch: BatchId, mark: ActMark) -> bool:
        # An act that counted on the batch earlier, and that the coordinator's file did not show
        # at the time of writing, changed what the batch holds, so the act rests on a batch that
        # no longer is as the coordinator read it (UC-06 V9.4).
        counted = BatchActReads(self._connection).counted_acts((batch,))
        return any(act not in mark.seen for act in counted)

    def _answered(self, statement: str, batch: BatchId, reference: ArrivalKey, *more: str) -> bool:
        stamp = to_column(reference.stamp)
        parameters = (str(batch), stamp, stamp, str(reference.record), *more)
        return self._connection.execute(statement, parameters).fetchone() is not None


def ends_a_batch(record: Record) -> bool:
    """Tell whether a record of a batch's own type cancels or deletes the batch.

    A record that ends a batch comes under the type of the batch's kind and supersedes its last
    record, so that Synchronisation's urgent acts read its cancel reason and send it at once
    (UC-10 V1, D-372). The record that creates a batch holds neither key.

    Args:
        record: A record of type AnnotationBatch or ReviewBatch.

    Returns:
        True when the body carries the cancel reason or the date of the deletion.
    """
    return "cancel_reason" in record.body or "deleted_at" in record.body


def withheld_by_act(
    connection: sqlite3.Connection, record: Record, arrival: ArrivalKey | None
) -> bool:
    """Tell whether a record of a batch's creation changes no row yet, or never.

    A change creates new batches and ends the old ones in one act, so the new batch's records
    carry the act's mark and stand or fall with the old batches' deletion (UC-06 V9.4). The
    batches show only once the act's record arrived as the earliest, since until then the old
    batch is still open and two open batches would hold each sequence (I-27, D-493). A record
    with no mark is never withheld here.

    Args:
        connection: The connection to Annotation's own file.
        record: The record of a new batch, its membership or its held field.
        arrival: The record's arrival key, or None while the record waits.

    Returns:
        True when the record belongs to an act that waits for its arrival or lost on it.
    """
    read = _read(_ActOnly, record)
    if read is None or read.act is None:
        return False
    return arrival is None or not ActJudge(connection).counts(read.act.mark(), arrival)


def refresh_sequences(connection: sqlite3.Connection, batch: RecordId) -> None:
    """Rewrite what an annotation batch derives from its memberships: sequences and priority.

    The priority is the best rank among the sequences the batch holds, 1 being the highest, so
    a split, a move or a freed sequence changes it with no record of its own (UC-06 V3.2,
    D-533). A sequence freed as complete takes its rank with it too. A batch cut from no
    released set holds no rank and has no priority.

    Args:
        connection: The connection to Annotation's own file.
        batch: The batch's identifier.
    """
    rows = connection.execute(
        "SELECT sequence, rank FROM batch_membership WHERE batch = ? AND held = 1", (str(batch),)
    ).fetchall()
    held = frozenset(SequenceId(uuid.UUID(str(row[0]))) for row in rows)
    priority = min((int(row[1]) for row in rows if row[1] is not None), default=None)
    connection.execute(
        "UPDATE annotation_batch SET sequences = ?, priority = ? WHERE id = ?",
        (to_column(held), priority, str(batch)),
    )


# A stay that waits is on its author's computer alone, so it neither keeps the batch open nor
# ends it. Every other computer judges the stay when its record arrives (D-370).
_COMPLETE_BATCH: Final = (
    "UPDATE batch SET state = :complete, completed_at = :stamp WHERE id = :batch AND state = :open"
    " AND NOT EXISTS (SELECT 1 FROM batch_membership m"
    "  WHERE m.batch = :batch AND m.held = 1 AND m.arrived = 1)"
    " AND EXISTS (SELECT 1 FROM batch_membership m"
    "  WHERE m.batch = :batch AND m.freed_because = :as_complete)"
)
_REOPEN_BATCH: Final = (
    "UPDATE batch SET state = :open, completed_at = NULL WHERE id = :batch AND state = :complete"
    " AND EXISTS (SELECT 1 FROM batch_membership m"
    "  WHERE m.id = :membership AND m.batch = :batch AND m.held = 1 AND m.arrived = 1)"
)


def complete_batch_without_sequences(
    connection: sqlite3.Connection, batch: BatchId, arrival: ArrivalKey
) -> None:
    """Mark an open annotation batch Complete once it has let its last sequence go (UC-06 V10.1).

    Every handler that ends a stay calls this after it, because the last stay may end as
    complete, by a coordinator's freeing or by a withdrawal. A batch whose sequences were all
    withdrawn or moved out completed nothing, so it keeps its state. So does a batch that is
    cancelled, deleted or Complete already, which makes a second handing change nothing (C52 of
    D-1079).

    Args:
        connection: The connection to Annotation's own file.
        batch: The batch.
        arrival: The arrival of the record that ended the stay; its stamp becomes the moment at
            which the batch was completed.
    """
    connection.execute(
        _COMPLETE_BATCH,
        {
            "batch": str(batch),
            "stamp": to_column(arrival.stamp),
            "open": BatchState.OPEN.value,
            "complete": BatchState.COMPLETE.value,
            "as_complete": MembershipEnd.COMPLETE.value,
        },
    )


def reopen_batch_for(connection: sqlite3.Connection, batch: BatchId, membership: RecordId) -> None:
    """Open a Complete batch again for a stay of its own partition that arrives after it ended.

    The record of a batch does not say which sequences it holds, and the stays of one partition
    arrive one by one. A first stay whose sequence is complete already therefore ends the batch
    before the others come. Each later stay that the batch holds opens it again, so every order
    of the stays leaves the same batch (D-370, C52 of D-1079).

    Args:
        connection: The connection to Annotation's own file.
        batch: The batch that the stay names.
        membership: The stay whose record arrived. One that waits, or that has ended, leaves the
            batch as it is.
    """
    connection.execute(
        _REOPEN_BATCH,
        {
            "batch": str(batch),
            "membership": str(membership),
            "open": BatchState.OPEN.value,
            "complete": BatchState.COMPLETE.value,
        },
    )


class _ActHandler:
    """The reading that the handlers of one act's records share: the file and its judge."""

    def __init__(self, own: OwnFile) -> None:
        """Keep the module's own file, which the subscriber's transaction has open.

        Args:
            own: The module's own file.
        """
        self._connection = own.connection
        self._judge = ActJudge(own.connection)

    def _counts(self, record: Record, arrival: ArrivalKey | None, act: _ActBody | None) -> bool:
        # A waiting record changes nothing, because the coordinator's screen shows an act done
        # only once its record arrived as the earliest (UC-06 V2.2, V6.2, V8.2, V9.4).
        if arrival is None or record.verdict is Verdict.NOT_COUNTED:
            return False
        return act is None or self._judge.counts(act.mark(), arrival, record.author)


class BatchRecordHandler(_ActHandler):
    """Ends a batch, as cancelled or as deleted, when its record is the earliest act on it.

    The record comes under the type of the batch's kind, so the handlers of AnnotationBatch and
    ReviewBatch hand it here; no handler of the abstract type Batch exists.

    The batch's state follows from its reason or its date and is never set by a person (D-235).
    A batch that people hold is cancelled with a reason, and one that nobody holds and that has
    no answers is deleted (D-347, D-518).
    """

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Mark the batch cancelled or deleted once the act counts.

        Args:
            record: The record of the cancellation or the deletion.
            arrival: The record's arrival key, or None while the record waits.
        """
        body = _read(_BatchBody, record)
        if body is None or not self._counts(record, arrival, body.act):
            return
        if body.deleted_at is not None:
            self._connection.execute(
                "UPDATE batch SET state = ?, deleted_at = ? WHERE id = ? AND state = ?",
                (
                    BatchState.DELETED.value,
                    to_column(body.deleted_at),
                    str(body.batch),
                    BatchState.OPEN.value,
                ),
            )
        elif body.cancel_reason is not None:
            self._connection.execute(
                "UPDATE batch SET state = ?, cancel_reason = ? WHERE id = ? AND state = ?",
                (
                    BatchState.CANCELLED.value,
                    body.cancel_reason,
                    str(body.batch),
                    BatchState.OPEN.value,
                ),
            )


class CancellationHandler(_ActHandler):
    """Closes an assignment as cancelled when the cancellation of its batch counts (UC-06 V6.2)."""

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Keep the closing's rows and move the assignment to Cancelled.

        An assignment that closed already, handed back or reassigned, keeps its own closing and
        gets no second one (UC-05, UC-07).

        Args:
            record: The cancellation's record.
            arrival: The record's arrival key, or None while the record waits.
        """
        body = _read(_CancellationBody, record)
        if body is None or not self._counts(record, arrival, body.act):
            return
        closed = self._connection.execute(
            "UPDATE assignment AS a SET state = ?"  # noqa: S608  # nosec B608  # Fixed text, no value.
            f" WHERE a.id = ? AND {ARRIVED_STATE} IN (?, ?)",
            (AssignmentState.CANCELLED.value, str(body.assignment), *_OPEN),
        )
        if closed.rowcount == 0:
            return
        identifier = str(record.identifier)
        self._connection.execute(
            "INSERT OR IGNORE INTO assignment_closing (id, closed_at, assignment) VALUES (?, ?, ?)",
            (identifier, to_column(body.closed_at), str(body.assignment)),
        )
        self._connection.execute(
            "INSERT OR IGNORE INTO cancellation (id, reason) VALUES (?, ?)",
            (identifier, body.reason),
        )


class FreeingHandler(_ActHandler):
    """Ends the memberships that a freeing names, so their sequences enter a new partition.

    A freeing that leaves the batch some sequence also narrows what each assignment of the batch
    covers and completes the assignments that have nothing left to answer (UC-06 V8.2). A freeing
    that empties a batch in which nobody answered cancels it, and the cancellation closes the
    assignments instead. A freeing that takes the unanswered rest of a batch that completed a
    sequence leaves it Complete (UC-06 V10.1).
    """

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Keep the freeing and end each membership it names, with the date and the freeing.

        Args:
            record: The freeing's record.
            arrival: The record's arrival key, or None while the record waits.
        """
        body = _read(_FreeingBody, record)
        if body is None or arrival is None or not self._counts(record, arrival, body.act):
            return
        freeing = str(record.identifier)
        self._connection.execute(
            "INSERT OR IGNORE INTO freeing (id, freed_at, reason, arrived_stamp)"
            " VALUES (?, ?, ?, ?)",
            (freeing, to_column(body.freed_at), body.reason, to_column(arrival.stamp)),
        )
        for membership in body.memberships:
            self._end(str(membership), str(body.batch), freeing, to_column(body.freed_at))
        refresh_sequences(self._connection, RecordId(body.batch))
        if body.act.kind is not BatchAct.FREE_AND_CANCEL:
            Coverage(self._connection).at_freeing(body.batch, frozenset(body.sequences), arrival)
            # The record that cancels the batch sets its state when the act is a cancellation.
            complete_batch_without_sequences(self._connection, body.batch, arrival)

    def _end(self, membership: str, batch: str, freeing: str, freed_at: object) -> None:
        row = self._connection.execute(
            "SELECT period FROM batch_membership WHERE id = ? AND batch = ? AND held = 1",
            (membership, batch),
        ).fetchone()
        if row is None:
            return
        # The period keeps its start and takes the freeing's date as its end (C54.period).
        period = json.loads(str(row[0]))
        period["end"] = freed_at
        self._connection.execute(
            "UPDATE batch_membership SET held = 0, freed_because = ?, freeing = ?, period = ?"
            " WHERE id = ?",
            (
                MembershipEnd.MOVED_OUT_BY_A_COORDINATOR.value,
                freeing,
                json.dumps(period, sort_keys=True, separators=(",", ":"), ensure_ascii=False),
                membership,
            ),
        )


class Coverage:
    """Narrows what the assignments of a batch cover once a freeing took sequences from it.

    An assignment covers the other sequences from the arrival of the freeing that took the rest,
    and it becomes Complete when its person has nothing more to answer in them (UC-06 V8.2,
    UC-02 E10). The assignments that arrived before the freeing narrow when the freeing arrives. A
    take that arrives after the freeing narrows when it arrives, because the freeing found no
    assignment of it to narrow. Either way the stamp of the later arrival completes the assignment.
    A sequence is left for the assignment's person while that person has not answered it and it is
    not complete (``is_complete``). ``sequences_to_answer`` also keeps an answered sequence that the
    person left open with unsaved work, which no record tells and only that person's own computer
    knows.
    """

    def __init__(self, connection: sqlite3.Connection) -> None:
        """Keep the connection to the module's own file.

        Args:
            connection: The connection that the subscriber's transaction has open.
        """
        self._connection = connection

    def at_freeing(self, batch: BatchId, freed: frozenset[SequenceId], arrival: ArrivalKey) -> None:
        """Narrow the coverage of each assignment that covered a freed sequence, and complete it.

        Args:
            batch: The batch that the freeing took sequences from.
            freed: The sequences that the freeing ended.
            arrival: The freeing's arrival; its stamp is the moment an assignment completes.
        """
        rows = self._connection.execute(
            _ASSIGNMENTS + " ORDER BY a.id",
            (str(batch), *_HOLDING),
        ).fetchall()
        self._narrow(batch, freed, arrival, rows)

    def at_take(self, take: AssignmentId, batch: BatchId, arrival: ArrivalKey) -> None:
        """Narrow a take that arrived after freeings, and complete it when its person has none left.

        The freed sequences are those that the memberships of the batch name as freed, since only
        a freeing that counted ends a membership, and the records that arrived earlier are the only
        ones handled by now (D-370, D-694).

        Args:
            take: The assignment that the take's record derives.
            batch: The batch the take names.
            arrival: The take's arrival; its stamp is the moment the assignment completes.
        """
        freed = frozenset(
            SequenceId(uuid.UUID(str(row[0])))
            for row in self._connection.execute(
                "SELECT DISTINCT sequence FROM batch_membership WHERE batch = ?"
                " AND freeing IS NOT NULL",
                (str(batch),),
            )
        )
        if not freed:
            return
        rows = self._connection.execute(
            _ASSIGNMENTS + " AND a.id = ?",
            (str(batch), *_HOLDING, str(take)),
        ).fetchall()
        self._narrow(batch, freed, arrival, rows)

    def _narrow(
        self,
        batch: BatchId,
        freed: frozenset[SequenceId],
        arrival: ArrivalKey,
        rows: list[tuple[object, ...]],
    ) -> None:
        held = self._still_held(batch)
        asked = asked_by(self._connection, batch)
        complete: dict[SequenceId, bool] = {}
        for identifier, holder, column in rows:
            covered, arrived = BatchAssignment.read_column(str(column))
            # A take that still waits for its arrival is no assignment of the batch yet, and one
            # that arrives later narrows itself when it arrives (UC-06 V8.2, D-370).
            if arrived is None or covered.isdisjoint(freed):
                continue
            rest = covered - freed
            # An assignment of nothing is no assignment (C9 of D-1066), so one whose every covered
            # sequence was freed keeps its coverage and still completes below.
            if rest:
                self._cover(str(identifier), str(column), rest)
            if not self._left(asked, str(holder), rest & held, complete):
                self._complete(str(identifier), arrival)

    def _still_held(self, batch: BatchId) -> frozenset[SequenceId]:
        rows = self._connection.execute(
            "SELECT sequence FROM batch_membership WHERE batch = ? AND held = 1"
            " AND freed_because IS NULL",
            (str(batch),),
        ).fetchall()
        return frozenset(SequenceId(uuid.UUID(str(row[0]))) for row in rows)

    def _cover(self, assignment: str, column: str, rest: frozenset[SequenceId]) -> None:
        # The column keeps the arrival beside the sequences, and only the sequences narrow
        # (BatchAssignment.column).
        kept = json.loads(column)
        kept["sequences"] = sorted(str(sequence) for sequence in rest)
        self._connection.execute(
            "UPDATE batch_assignment SET covered_sequences = ? WHERE id = ?",
            (json.dumps(kept, sort_keys=True, separators=(",", ":")), assignment),
        )

    def _left(
        self,
        asked: frozenset[ObservationFieldId],
        holder: str,
        sequences: frozenset[SequenceId],
        complete: dict[SequenceId, bool],
    ) -> bool:
        for sequence in sequences:
            if sequence not in complete:
                complete[sequence] = is_complete(asked, states_of(self._connection, sequence))
            if not complete[sequence] and not self._answered_by(holder, sequence):
                return True
        return False

    def _answered_by(self, holder: str, sequence: SequenceId) -> bool:
        return answered_by(self._connection, holder, sequence)

    def _complete(self, assignment: str, arrival: ArrivalKey) -> None:
        # The assignment completes at the stamp at which nothing was first left for its person
        # (Assignment.completedAt), and a second handing finds it Complete already. The stamp
        # takes the place of her own end while that end waits, as on every other computer (D-370).
        self._connection.execute(
            "UPDATE assignment AS a"  # noqa: S608  # nosec B608  # Fixed text, no value.
            " SET state = ?, completed_at = ?"
            f" WHERE a.id = ? AND {ARRIVED_STATE} IN (?, ?)",
            (AssignmentState.COMPLETE.value, to_column(arrival.stamp), assignment, *_OPEN),
        )
        mark_completed(self._connection, assignment)


class DiscardHandler(_ActHandler):
    """Stops the answers that a discard names from counting, and keeps them in the history.

    A discarded answer stays, marked not counted with its reason, and any coordinator may count
    it again (CE-7, D-900, D-967). An answer that is not counted, because it never was or because
    another discard took it first, is left as it is.
    """

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Keep the discard, then mark each answer it names as discarded by a coordinator.

        Args:
            record: The discard's record.
            arrival: The record's arrival key, or None while the record waits.
        """
        body = _read(_DiscardBody, record)
        # The discard of a person's answers names its act by a word and joins no batch act, so
        # it counts by its own arrival like a discard with no act (UC-36 V12).
        mark = body.act if body is not None and isinstance(body.act, _ActBody) else None
        if body is None or arrival is None or not self._counts(record, arrival, mark):
            return
        discard = str(record.identifier)
        # The arrival tells until when each answer counted, which the reading of a past instant
        # needs (D-1091, FieldStates.judged_before).
        self._connection.execute(
            "INSERT OR IGNORE INTO discard (id, discarded_at, reason, arrived_stamp)"
            " VALUES (?, ?, ?, ?)",
            (discard, to_column(body.discarded_at), body.reason, to_column(arrival.stamp)),
        )
        for answer in body.answers:
            marked = self._connection.execute(
                "UPDATE answer SET counted = 0, not_counted_reason = ?"
                " WHERE id = ? AND counted = 1",
                (NotCountedReason.DISCARDED_BY_A_COORDINATOR.value, str(answer)),
            )
            if marked.rowcount:
                self._connection.execute(
                    "INSERT OR IGNORE INTO discard_discarded_answers (discard, answer)"
                    " VALUES (?, ?)",
                    (discard, str(answer)),
                )


def discarded_fields(
    connection: sqlite3.Connection, record: Record, arrival: ArrivalKey | None
) -> list[FieldOfASequenceId]:
    """Give the fields whose answers a discard stopped from counting, for the rule to judge again.

    Args:
        connection: The connection to Annotation's own file.
        record: The discard's record.
        arrival: The record's arrival key, or None while the record waits.

    Returns:
        The fields of a sequence that held a discarded answer; none while the record waits.
    """
    if arrival is None:
        return []
    rows = connection.execute(
        "SELECT DISTINCT o.field_of_a_sequence FROM discard_discarded_answers d"
        " JOIN observation o ON o.id = d.answer WHERE d.discard = ?",
        (str(record.identifier),),
    ).fetchall()
    return [FieldOfASequenceId(uuid.UUID(str(row[0]))) for row in rows]
