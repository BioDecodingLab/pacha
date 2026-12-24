"""What a coordinator reads after she changed a batch: what became of it and of its sequences.

A change is an act of the coordinator that the arrival rule judges once: the earliest act on a
batch counts and a later one stays in the history (UC-06 V2.2, V6.2, V8.2, V9.4; D-370). The file
keeps the verdict of each act in ``batch_act`` and the effects of the acts that counted in the
rows of the batch, its memberships, its assignments and its discards, so this module reads those
rows and writes nothing (D-1057).
"""

import json
import sqlite3
from dataclasses import dataclass
from uuid import UUID

from pacha.annotation.batch_acts import BatchAct
from pacha.shared_kernel.enumerations import AssignmentState, BatchState, FieldState
from pacha.shared_kernel.identifiers import AssignmentId, BatchId, PersonId


@dataclass(frozen=True, slots=True)
class ActOnBatch:
    """An act that names a batch, with the verdict that its arrival got.

    Attributes:
        author: The coordinator who wrote it, or None for an act kept before the file named her.
        counts: Whether the act was the earliest on every batch it names.
        kind: What the coordinator did.
    """

    author: PersonId | None
    counts: bool
    kind: BatchAct


@dataclass(frozen=True, slots=True)
class Effects:
    """What the file shows of the acts that counted on one batch.

    Attributes:
        assignments_closed: The assignments of the batch that a cancellation closed.
        sequences_freed: How many memberships a coordinator ended, as freed or moved out.
        answers_discarded: How many answers of the batch a discard names.
        fields_reopened: How many fields of those answers are no longer Final.
    """

    assignments_closed: tuple[AssignmentId, ...]
    sequences_freed: int
    answers_discarded: int
    fields_reopened: int


class BatchChangeReads:
    """The reads of Annotation's own file that the result of a batch change shares.

    Attributes:
        connection: The module's own file, which a read never writes (D-1057).
    """

    def __init__(self, connection: sqlite3.Connection) -> None:
        """Keep the connection to the module's own file.

        Args:
            connection: The connection to Annotation's own file.
        """
        self.connection = connection

    def acts_on(self, batch: BatchId) -> list[ActOnBatch]:
        """Read the acts that name a batch and that the arrival rule judged, oldest first.

        An act that still waits for its stamp has no row, because it changes nothing before it
        arrives (D-370). The identifiers of acts start with the trusted time (D-580), so their
        order is the order of writing.

        Args:
            batch: The batch.

        Returns:
            The acts, in the order they were written.
        """
        rows = self.connection.execute(
            "SELECT a.author, a.counts, a.mark FROM batch_act a, json_each(a.batches) j"
            " WHERE j.value = ? ORDER BY a.id",
            (str(batch),),
        )
        return [
            ActOnBatch(
                None if author is None else PersonId(UUID(str(author))),
                bool(counts),
                BatchAct(json.loads(str(mark))["kind"]),
            )
            for author, counts, mark in rows
        ]

    def effects_on(self, batch: BatchId) -> Effects:
        """Read what the counted acts did to a batch.

        Args:
            batch: The batch.

        Returns:
            The assignments closed as Cancelled, the memberships ended by a coordinator, the
            answers a discard names and the fields among them that stopped being Final.
        """
        closed = self.connection.execute(
            "SELECT a.id FROM assignment a JOIN batch_assignment t ON t.id = a.id"
            " WHERE t.batch = ? AND a.state = ? ORDER BY a.issued_at, a.id",
            (str(batch), AssignmentState.CANCELLED.value),
        )
        freed = self.connection.execute(
            "SELECT count(*) FROM batch_membership WHERE batch = ? AND freeing IS NOT NULL",
            (str(batch),),
        ).fetchone()
        discarded = self.connection.execute(
            "SELECT DISTINCT d.answer, f.id, f.state FROM discard_discarded_answers d"
            " JOIN answer a ON a.id = d.answer JOIN batch_assignment t ON t.id = a.assignment"
            " JOIN observation o ON o.id = a.id JOIN field_of_a_sequence f"
            " ON f.id = o.field_of_a_sequence WHERE t.batch = ?",
            (str(batch),),
        ).fetchall()
        return Effects(
            assignments_closed=tuple(AssignmentId(UUID(str(row[0]))) for row in closed),
            sequences_freed=int(freed[0]),
            answers_discarded=len({row[0] for row in discarded}),
            fields_reopened=len({row[1] for row in discarded if row[2] != FieldState.FINAL.value}),
        )

    def shows_a_change(self, batch: BatchId) -> bool:
        """Tell whether the batch's rows show a change that needs no judged act.

        A discard of a complete batch's answers is no act that the arrival rule judges, since no
        other act can contest it, so its effect on the rows is the only sign that it arrived
        (UC-06 V10).

        Args:
            batch: The batch.

        Returns:
            True when the batch is no longer open, or an answer of it is discarded.
        """
        state = self.connection.execute(
            "SELECT state, deleted_at FROM batch WHERE id = ?", (str(batch),)
        ).fetchone()
        if state is not None and (state[0] != BatchState.OPEN.value or state[1] is not None):
            return True
        return self.effects_on(batch).answers_discarded > 0

    def created_from(self, batch: BatchId) -> list[BatchId]:
        """Find the batches that a split or a merge made in place of a deleted batch.

        The batches that a change ends and the batches it makes share no stored link. A split or
        a merge writes the deletion of the old batch and the start of each new holding at one
        instant of the trusted time (Q9, Q15 and Q16 of the contract of change_batch). A batch
        made by the change therefore holds, since that instant, a sequence or a doubtful field of
        the deleted batch. Any other batch that holds one started at another instant. The rule is
        reopenable (D-1114).

        Args:
            batch: The deleted batch.

        Returns:
            The batches made and not deleted since, in the order of their codes. A plain deletion
            makes none.
        """
        rows = self.connection.execute(
            "WITH shared (batch, held, period) AS ("
            " SELECT batch, held, period FROM batch_membership WHERE sequence IN"
            " (SELECT sequence FROM batch_membership WHERE batch = :ended)"
            " UNION ALL"
            " SELECT review_batch, held, period FROM held_field WHERE field_of_a_sequence IN"
            " (SELECT field_of_a_sequence FROM held_field WHERE review_batch = :ended))"
            " SELECT DISTINCT b.id, b.code FROM shared s JOIN batch b ON b.id = s.batch"
            " WHERE s.held = 1 AND b.deleted_at IS NULL AND json_extract(s.period, '$.start')"
            " = (SELECT deleted_at FROM batch WHERE id = :ended) ORDER BY b.code, b.id",
            {"ended": str(batch)},
        )
        return [BatchId(UUID(str(row[0]))) for row in rows]

    def deleted(self, batch: BatchId) -> bool:
        """Tell whether a coordinator deleted the batch, as a split, a merge or a delete does.

        Args:
            batch: The batch.

        Returns:
            True when the batch holds a deletion stamp.
        """
        row = self.connection.execute(
            "SELECT 1 FROM batch WHERE id = ? AND deleted_at IS NOT NULL", (str(batch),)
        ).fetchone()
        return row is not None
