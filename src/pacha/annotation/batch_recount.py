"""Judges the open annotation batches again when their fields or sequences change (UC-43, UC-06).

Two things change what an open batch holds. A change of a field changes the fields that the batch
asks, and a change of the states of a sequence's fields may complete the sequence. The first class
rewrites the rows of the asked fields from the batch's record and the versions of the fields that
arrived. The second ends the stay of each complete sequence in its batch, so the batch frees it
and is Complete with its last one (D-904, D-269). Both read what every computer holds alike, so a
replay in arrival order rebuilds the same rows, and a second handing of a record changes nothing
(D-370, C52 of D-1079).
"""

import json
import sqlite3
import uuid
from collections.abc import Iterable
from typing import Final

from pacha.annotation.batch_fields import FieldHistory, HistoryOf, asked_fields
from pacha.annotation.batch_records import (
    asked_by,
    complete_batch_without_sequences,
    refresh_sequences,
    states_of,
)
from pacha.annotation.consensus.review_queue import sequences_of
from pacha.shared_kernel.enumerations import BatchState, MembershipEnd
from pacha.shared_kernel.files import to_column
from pacha.shared_kernel.identifiers import (
    BatchId,
    FieldOfASequenceId,
    ObservationFieldId,
    RecordId,
    SequenceId,
)
from pacha.shared_kernel.sequence_states import is_complete
from pacha.shared_kernel.values import ArrivalKey

# A batch that is complete, cancelled or deleted keeps the fields that its answers were given to
# (UC-43 Update step 4).
_OPEN_BATCHES: Final = (
    "SELECT a.id FROM annotation_batch a JOIN batch b ON b.id = a.id WHERE b.state = ?"
    " ORDER BY a.id"
)
_STATE_OF_BATCH: Final = "SELECT state FROM batch WHERE id = ?"
_OPEN_BATCHES_HOLDING: Final = (
    "SELECT DISTINCT m.batch FROM batch_membership m JOIN batch b ON b.id = m.batch"
    " WHERE m.sequence = ? AND m.held = 1 AND b.state = ? ORDER BY m.batch"
)
# The stays that the batch holds, of one sequence or of all of them. A stay that ended stays ended,
# whatever ended it (D-494). A stay counts only once its own record and its batch's record arrived:
# a record that waits is on its author's computer alone, and every other computer frees the
# sequence at the arrival of the later of the two (D-370, C52 of D-1079).
_HELD_STAYS: Final = (
    "SELECT m.id, m.sequence, m.period FROM batch_membership m"
    " JOIN annotation_batch a ON a.id = m.batch"
    " WHERE m.batch = ?1 AND m.held = 1 AND m.arrived = 1 AND a.arrived = 1"
    " AND (?2 IS NULL OR m.sequence = ?2) ORDER BY m.sequence"
)


def _recorded(connection: sqlite3.Connection, batch: BatchId) -> frozenset[ObservationFieldId]:
    # The column keeps a set of identifiers as the sorted JSON list that to_column writes, and the
    # handler of the batch's record fills it with the row itself.
    (named,) = connection.execute(
        "SELECT recorded_fields FROM annotation_batch WHERE id = ?", (str(batch),)
    ).fetchone()
    return frozenset(ObservationFieldId(uuid.UUID(str(text))) for text in json.loads(str(named)))


def _is_open(connection: sqlite3.Connection, batch: BatchId) -> bool:
    row = connection.execute(_STATE_OF_BATCH, (str(batch),)).fetchone()
    return row is not None and str(row[0]) == BatchState.OPEN.value


def _read_once(read: HistoryOf) -> HistoryOf:
    # The rule asks each field's history several times, and the batches share their fields, so
    # each field is read once.
    cache: dict[ObservationFieldId, FieldHistory] = {}

    def history_of(field: ObservationFieldId) -> FieldHistory:
        if field not in cache:
            cache[field] = read(field)
        return cache[field]

    return history_of


class AskedFieldRows:
    """Rewrites the fields that open annotation batches ask from their records and the fields.

    A batch's record names the fields that its coordinator's computer asked, and the versions of
    those fields that arrived since say which ones left and which ones came. The rows follow from
    both, never from the order of arrival, so a retirement that arrives before a change of the
    field's dependencies leaves the batch with the same fields as the reverse (D-805, D-904).

    The column ``recorded_fields`` keeps the fields of the batch's first record. A task that lets a
    later version of a batch change the fields it asks (UC-06) must write that column too, or the
    next field record reverts the batch to its first fields.
    """

    def __init__(self, connection: sqlite3.Connection, history_of: HistoryOf) -> None:
        """Keep the connection to the module's own file and the reader of the fields' histories.

        Args:
            connection: The connection that the subscriber's transaction has open.
            history_of: Reads what the arrived versions of a field say, as
                ``FieldRows.history`` does.
        """
        self._connection = connection
        self._history_of = history_of

    def follow_open_batches(self) -> list[BatchId]:
        """Rewrite the asked fields of every open batch, after a version of a field arrived.

        A version of any field can change the rows of a batch that neither recorded nor asks it,
        since a recorded field may lead to that field through the dependencies in force. Every
        open batch is therefore read again, and the same rows follow whatever the order in which
        the versions arrived (D-370, D-694, C52 of D-1079). The batches share one reading of each
        field.

        Returns:
            The batches whose rows changed.
        """
        history_of = _read_once(self._history_of)
        found = self._connection.execute(_OPEN_BATCHES, (BatchState.OPEN.value,)).fetchall()
        batches = [BatchId(uuid.UUID(str(row[0]))) for row in found]
        return [batch for batch in batches if self._follow(batch, history_of)]

    def follow_batch(self, batch: BatchId) -> None:
        """Rewrite the asked fields of one batch from its record and the fields' versions.

        A batch that is not open keeps the fields that its answers were given to, so a second
        handing of its record, after a cancellation, changes no row (UC-43 Update step 4,
        C52 of D-1079).

        Args:
            batch: The annotation batch.
        """
        if _is_open(self._connection, batch):
            self._follow(batch, _read_once(self._history_of))

    def _follow(self, batch: BatchId, history_of: HistoryOf) -> bool:
        asked = asked_fields(_recorded(self._connection, batch), history_of)
        current = asked_by(self._connection, batch)
        for field in sorted(current - asked, key=str):
            self._connection.execute(
                "DELETE FROM annotation_batch_asked_fields"
                " WHERE annotation_batch = ? AND observation_field = ?",
                (str(batch), str(field)),
            )
        for field in sorted(asked - current, key=str):
            self._connection.execute(
                "INSERT OR IGNORE INTO annotation_batch_asked_fields"
                " (annotation_batch, observation_field) VALUES (?, ?)",
                (str(batch), str(field)),
            )
        return asked != current


class CompleteSequences:
    """Frees each sequence of an open annotation batch as soon as that sequence is complete.

    A sequence is complete when every field its batch asks is Final: answered, answered not
    visible, or closed by the experts as not decidable (D-269, D-904). A Final blank completes its
    sequence too (D-277). The batch frees the sequence by ending its stay with the reason
    «complete», at the arrival of the record that made the batch judge again, and the batch is
    Complete with its last one (UC-06 V10.1). A stay whose record or whose batch's record still
    waits is left as it is, so the sequence leaves at the arrival of the later of the two, as it
    does on every other computer.

    A freed sequence stays free (D-494). A correction, a discard, a late answer, a new version of
    the rule or a changed field may open it again, and then a coordinator puts it into a new
    partition (UC-02 V10.4, UC-07 V5.2). The people whose open assignments cover the sequence
    still answer it (``BatchActReads.reachable_sequences``).
    """

    def __init__(self, connection: sqlite3.Connection) -> None:
        """Keep the connection to the module's own file.

        Args:
            connection: The connection that the subscriber's transaction has open.
        """
        self._connection = connection

    def judge_batch(self, batch: BatchId, arrival: ArrivalKey | None) -> None:
        """Judge each sequence that the batch holds again.

        A batch that is not open frees nothing, so a second handing of its record, after a
        cancellation, changes no stay (C52 of D-1079).

        Args:
            batch: The annotation batch.
            arrival: The arrival of the record that made the batch judge again; its stamp ends
                the stay of each sequence that leaves. None for a record that waits, which
                changes no stay (D-370).
        """
        if _is_open(self._connection, batch):
            self._judge(batch, None, arrival)

    def judge_sequences(self, sequences: Iterable[SequenceId], arrival: ArrivalKey | None) -> None:
        """Judge the given sequences again in each open batch that holds them.

        Args:
            sequences: The sequences whose fields were judged again.
            arrival: The arrival of the record that changed them; None for a record that waits.
        """
        for sequence in sorted(sequences, key=str):
            for (batch,) in self._connection.execute(
                _OPEN_BATCHES_HOLDING, (str(sequence), BatchState.OPEN.value)
            ).fetchall():
                self._judge(BatchId(uuid.UUID(str(batch))), sequence, arrival)

    def judge_fields(
        self, fields: Iterable[FieldOfASequenceId], arrival: ArrivalKey | None
    ) -> None:
        """Judge the sequences of the given fields of a sequence again, after the judge wrote them.

        Args:
            fields: The fields of a sequence that the judge wrote.
            arrival: The arrival of the record that changed them; None for a record that waits.
        """
        self.judge_sequences(sequences_of(self._connection, fields), arrival)

    def _judge(self, batch: BatchId, only: SequenceId | None, arrival: ArrivalKey | None) -> None:
        # A record that waits is on its author's computer alone, and every other computer would
        # judge the batch without it, so it frees nothing until it arrives (D-370, D-904). The
        # same holds for the records of the batch and of its stays, which _HELD_STAYS reads.
        if arrival is None:
            return
        asked = asked_by(self._connection, batch)
        leaving = [
            (str(membership), json.loads(str(period)))
            for membership, sequence, period in self._connection.execute(
                _HELD_STAYS, (str(batch), None if only is None else str(only))
            ).fetchall()
            if is_complete(asked, states_of(self._connection, SequenceId(uuid.UUID(str(sequence)))))
        ]
        if not leaving:
            return
        for membership, period in leaving:
            self._end_stay(membership, period, arrival)
        refresh_sequences(self._connection, RecordId(batch))
        complete_batch_without_sequences(self._connection, batch, arrival)

    def _end_stay(self, membership: str, period: dict[str, object], arrival: ArrivalKey) -> None:
        # The period keeps its start and takes the arrival's stamp as its end (C54.period).
        period["end"] = to_column(arrival.stamp)
        self._connection.execute(
            "UPDATE batch_membership SET held = 0, freed_because = ?, period = ? WHERE id = ?",
            (
                MembershipEnd.COMPLETE.value,
                json.dumps(period, sort_keys=True, separators=(",", ":"), ensure_ascii=False),
                membership,
            ),
        )
