"""What a coordinator's act on a batch reads of the module's file: its answers and memberships.

The acts are cancelling, deleting, freeing and changing batches, and discarding their answers
(UC-06 V2, V6, V8, V9, V10). Each read is one fixed statement over Annotation's own file, so the
service keeps no SQL of this kind itself (D-1057).
"""

import datetime as dt
import json
import sqlite3
import uuid
from collections.abc import Iterable
from collections.abc import Set as AbstractSet

from pacha.annotation.batch_acts import ActId
from pacha.annotation.domain import BatchMembership
from pacha.shared_kernel.enumerations import AssignmentState, MembershipEnd
from pacha.shared_kernel.files import to_column
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    BatchId,
    ObservationFieldId,
    ObservationId,
    RecordId,
    SequenceId,
)
from pacha.shared_kernel.values import Interval
from pacha.shared_kernel.views import identifier_list


class BatchActReads:
    """Reads the answers, assignments and memberships of one batch from the module's own file."""

    def __init__(self, connection: sqlite3.Connection) -> None:
        """Keep the connection to the module's own file.

        Args:
            connection: The connection that the service reads through.
        """
        self._connection = connection

    def open_assignments(self, batch: BatchId) -> list[AssignmentId]:
        """List the assignments of the batch that are Issued or Being worked and were judged.

        A take that still waits for its arrival is not judged yet, so no cancellation closes it.

        Args:
            batch: The batch.

        Returns:
            The assignments' identifiers, in the order of their identifiers.
        """
        rows = self._connection.execute(
            "SELECT a.id, b.covered_sequences FROM assignment a JOIN batch_assignment b"
            " ON b.id = a.id WHERE b.batch = ? AND a.state IN (?, ?) ORDER BY a.id",
            (str(batch), AssignmentState.ISSUED.value, AssignmentState.BEING_WORKED.value),
        ).fetchall()
        # The arrival sits beside the covered sequences in the column (BatchAssignment.column).
        return [
            AssignmentId(uuid.UUID(str(identifier)))
            for identifier, column in rows
            if json.loads(str(column))["arrival"] is not None
        ]

    def counted_acts(self, batches: Iterable[BatchId]) -> tuple[ActId, ...]:
        """List the acts that counted on the batches, which the coordinator's screen shows as done.

        An act counts once its records arrived as the earliest on every batch it names, and a
        later act that the coordinator's screen had not shown loses to it (UC-06 V9.4).

        Args:
            batches: The batches that a new act names.

        Returns:
            The acts' identifiers, in the order of their identifiers.
        """
        rows = self._connection.execute(
            "SELECT DISTINCT a.id FROM batch_act a, json_each(a.batches) j"
            " WHERE a.counts = 1 AND j.value IN (SELECT value FROM json_each(?)) ORDER BY a.id",
            (identifier_list(batches),),
        ).fetchall()
        return tuple(ActId(uuid.UUID(str(row[0]))) for row in rows)

    def answers_given(self, batch: BatchId) -> list[ObservationId]:
        """List the answers given in the batch that count now.

        Args:
            batch: The batch.

        Returns:
            The answers' identifiers, in the order of their identifiers.
        """
        rows = self._connection.execute(
            "SELECT a.id FROM answer a JOIN batch_assignment t ON t.id = a.assignment"
            " WHERE t.batch = ? AND a.counted = 1 ORDER BY a.id",
            (str(batch),),
        ).fetchall()
        return [ObservationId(uuid.UUID(str(row[0]))) for row in rows]

    def asked_fields(self, batch: BatchId) -> frozenset[ObservationFieldId]:
        """List the observation fields that a batch asks.

        An annotation batch asks the fields that its cut named. A review batch asks the field of
        each doubtful field that it holds or held, since the design gives ``askedFields`` (A92)
        to annotation batches only and a doubtful field may leave its batch after its person
        answered it, which keeps the answer with the assignment (UC-06 V6.2, UC-07 V2.1, V5.1;
        D-1114). A batch is of one kind, so one of the two selects finds nothing.

        Args:
            batch: The batch.

        Returns:
            The fields' identifiers.
        """
        rows = self._connection.execute(
            "SELECT observation_field FROM annotation_batch_asked_fields"
            " WHERE annotation_batch = ?"
            " UNION SELECT s.field FROM held_field h"
            " JOIN field_of_a_sequence s ON s.id = h.field_of_a_sequence"
            " WHERE h.review_batch = ?",
            (str(batch), str(batch)),
        ).fetchall()
        return frozenset(ObservationFieldId(uuid.UUID(str(row[0]))) for row in rows)

    def answers_on_fields(
        self, assignment: AssignmentId, fields: Iterable[ObservationFieldId]
    ) -> list[ObservationId]:
        """List the answers of one assignment on some fields that count now.

        A coordinator who discards an assignment's answers on named fields discards these, for
        every sequence of the assignment (UC-07 V2.1, V5.1; D-967). An answer that does not count
        already, because its assignment closed or another discard took it, is left out.

        Args:
            assignment: The assignment.
            fields: The observation fields whose answers she discards.

        Returns:
            The answers' identifiers, in the order of their identifiers.
        """
        rows = self._connection.execute(
            "SELECT a.id FROM answer a JOIN observation o ON o.id = a.id"
            " JOIN field_of_a_sequence f ON f.id = o.field_of_a_sequence"
            " WHERE a.assignment = ? AND a.counted = 1"
            " AND f.field IN (SELECT value FROM json_each(?)) ORDER BY a.id",
            (str(assignment), identifier_list(fields)),
        ).fetchall()
        return [ObservationId(uuid.UUID(str(row[0]))) for row in rows]

    def answers_shown(self, batch: BatchId) -> list[ObservationId]:
        """List the answers given in the batch that the coordinator's file holds, counted or not.

        A cancellation that discards judges an answer that arrived first by this list, since an
        answer that is not in it was not on the coordinator's screen (UC-06 V6.2).

        Args:
            batch: The batch.

        Returns:
            The answers' identifiers, in the order of their identifiers.
        """
        rows = self._connection.execute(
            "SELECT a.id FROM answer a JOIN batch_assignment t ON t.id = a.assignment"
            " WHERE t.batch = ? ORDER BY a.id",
            (str(batch),),
        ).fetchall()
        return [ObservationId(uuid.UUID(str(row[0]))) for row in rows]

    def has_answers(self, batch: BatchId) -> bool:
        """Tell whether any answer was given in the batch, counted or not, arrived or waiting.

        Args:
            batch: The batch.

        Returns:
            True when one exists.
        """
        found = self._connection.execute(
            "SELECT 1 FROM answer a JOIN batch_assignment t ON t.id = a.assignment"
            " WHERE t.batch = ? LIMIT 1",
            (str(batch),),
        ).fetchone()
        return found is not None

    def answered_sequences(self, batch: BatchId) -> frozenset[SequenceId]:
        """List the sequences with an answer given in the batch that reached the cloud store.

        Args:
            batch: The batch.

        Returns:
            The sequences.
        """
        rows = self._connection.execute(
            "SELECT DISTINCT o.sequence FROM answer a JOIN observation o ON o.id = a.id"
            " JOIN batch_assignment t ON t.id = a.assignment"
            " WHERE t.batch = ? AND o.arrived_at IS NOT NULL",
            (str(batch),),
        ).fetchall()
        return frozenset(SequenceId(uuid.UUID(str(row[0]))) for row in rows)

    def answered_since(self, batch: BatchId, since: dt.datetime) -> bool:
        """Tell whether anyone answered in the batch after an instant.

        Args:
            batch: The batch.
            since: The instant; an answer at it exactly does not count.

        Returns:
            True when the last answer of one of the batch's assignments is later.
        """
        found = self._connection.execute(
            "SELECT 1 FROM assignment a JOIN batch_assignment b ON b.id = a.id"
            " WHERE b.batch = ? AND a.last_answer_at > ? LIMIT 1",
            (str(batch), to_column(since)),
        ).fetchone()
        return found is not None

    def memberships(self, batch: BatchId) -> tuple[BatchMembership, ...]:
        """Read the memberships of an annotation batch, those that ended included.

        Args:
            batch: The batch.

        Returns:
            Each membership with its period and its rank, in the order of its identifier.
        """
        rows = self._connection.execute(
            "SELECT id, sequence, period, rank FROM batch_membership WHERE batch = ? ORDER BY id",
            (str(batch),),
        ).fetchall()
        found = []
        for identifier, sequence, period, rank in rows:
            kept = json.loads(str(period))
            end = kept["end"]
            membership = BatchMembership(
                RecordId(uuid.UUID(str(identifier))),
                batch,
                SequenceId(uuid.UUID(str(sequence))),
                Interval(
                    dt.datetime.fromisoformat(kept["start"]),
                    None if end is None else dt.datetime.fromisoformat(end),
                ),
                None if rank is None else int(rank),
            )
            found.append(membership)
        return tuple(found)

    def held_sequences(self, batch: BatchId) -> frozenset[SequenceId]:
        """List the sequences that an annotation batch holds now.

        A membership that a coordinator freed, or that left the batch with its sequence, no longer
        holds the sequence (UC-02 E10, UC-06 V8).

        Args:
            batch: The batch.

        Returns:
            The sequences' identifiers.
        """
        rows = self._connection.execute(
            "SELECT sequence FROM batch_membership"
            " WHERE batch = ? AND held = 1 AND freed_because IS NULL",
            (str(batch),),
        ).fetchall()
        return frozenset(SequenceId(uuid.UUID(str(sequence))) for (sequence,) in rows)

    def reachable_sequences(
        self, batch: BatchId, covered: AbstractSet[SequenceId]
    ) -> frozenset[SequenceId]:
        """List the sequences of an annotation batch that one of its assignments still reaches.

        An assignment keeps what it covers once the batch frees a sequence as complete, so its
        person still answers and corrects that sequence (UC-02 V10, UC-19 E7). A coordinator's
        freeing and a withdrawal take the sequence from her too (UC-02 E10).

        Args:
            batch: The batch.
            covered: The sequences that the assignment covers. A person who took the batch after
                it freed a sequence never covered that one.

        Returns:
            The sequences that the batch holds now, and the covered ones that it freed as
            complete.
        """
        rows = self._connection.execute(
            "SELECT sequence FROM batch_membership WHERE batch = ? AND freed_because = ?",
            (str(batch), MembershipEnd.COMPLETE.value),
        ).fetchall()
        completed = {SequenceId(uuid.UUID(str(sequence))) for (sequence,) in rows}
        return self.held_sequences(batch) | (completed & covered)

    def held_doubts(self, batch: BatchId) -> tuple[tuple[SequenceId, ObservationFieldId], ...]:
        """List the doubtful fields that a review batch holds now, by sequence and field.

        Args:
            batch: The review batch.

        Returns:
            The sequence and the field of each holding, in the order of their identifiers.
        """
        rows = self._connection.execute(
            "SELECT s.sequence, s.field FROM held_field h"
            " JOIN field_of_a_sequence s ON s.id = h.field_of_a_sequence"
            " WHERE h.review_batch = ? AND h.held = 1 ORDER BY h.id",
            (str(batch),),
        ).fetchall()
        return tuple(
            (SequenceId(uuid.UUID(str(sequence))), ObservationFieldId(uuid.UUID(str(field))))
            for sequence, field in rows
        )
