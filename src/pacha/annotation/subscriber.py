"""The subscriber of Annotation, which reacts to records (D-1056).

The records come from the other modules and from the other computers alike. The bus of the
shared kernel hands each record of a type in ``HANDLERS`` to its handler, first when the record
joins the outbox and again when it arrives (pacha.shared_kernel.bus).

The handlers of this file derive the rows of a partition from its records: the lock, the
batches, their memberships and held fields, and the removal that ends a lock (UC-06). Each
handler writes with ``INSERT OR IGNORE`` or ``INSERT OR REPLACE`` on the record's own identifier.
Each handler therefore leaves the same rows after a second handing (C52 of D-1079).

No handler relies on the order of two records of one act. Records made in one millisecond have
different identifiers, but the order of those identifiers within the millisecond is random
(D-1091).
"""

import json
import sqlite3
import uuid
from collections.abc import Mapping
from types import MappingProxyType
from typing import Final

from pacha.annotation.domain import PartitionLock, scope_from_json
from pacha.shared_kernel.bus import EVERY_ROW, DerivedRows, HandlerFactory, Subscriber
from pacha.shared_kernel.enumerations import BatchState, FieldReaders
from pacha.shared_kernel.files import Module, OwnFile, to_column
from pacha.shared_kernel.identifiers import (
    FieldOfASequenceId,
    ObservationFieldId,
    PartitionLockId,
    RecordId,
    SequenceId,
)
from pacha.shared_kernel.records import Record, Verdict
from pacha.shared_kernel.values import ArrivalKey

# The statements that delete one batch, each over the batch's identifier as its only parameter.
_FORGET_BATCH: Final = (
    'DELETE FROM annotation_batch_asked_fields WHERE "annotation_batch" = ?',
    'DELETE FROM batch_membership WHERE "batch" = ?',
    'DELETE FROM held_field WHERE "review_batch" = ?',
    "DELETE FROM annotation_batch WHERE id = ?",
    "DELETE FROM review_batch WHERE id = ?",
    "DELETE FROM batch WHERE id = ?",
)


def find_field_of_a_sequence(
    connection: sqlite3.Connection, sequence: SequenceId, field: ObservationFieldId
) -> FieldOfASequenceId | None:
    """Find the row of one field of one sequence, which a doubtful field names.

    A field answered for each animal has a row for each track. A doubt names the sequence and
    the field only, so the row without a track comes first.

    Args:
        connection: The connection to Annotation's own file.
        sequence: The sequence.
        field: The observation field.

    Returns:
        The identifier of the row, or None when the file holds none.
    """
    row = connection.execute(
        'SELECT id FROM field_of_a_sequence WHERE "sequence" = ? AND "field" = ?'
        " ORDER BY track IS NOT NULL, id LIMIT 1",
        (str(sequence), str(field)),
    ).fetchone()
    return None if row is None else FieldOfASequenceId(uuid.UUID(str(row[0])))


def _uuid(body: Mapping[str, object], name: str) -> uuid.UUID:
    return uuid.UUID(str(body[name]))


def _text(body: Mapping[str, object], name: str) -> str:
    return str(body[name])


def _json(value: object) -> str:
    # The column keeps a value in the form that to_column writes: sorted keys, no spaces.
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


class PartitionLockHandler:
    """Derives the lock rows from the records of type PartitionLock (UC-06 main.2, D-535).

    Two locks collide when they are of one kind, belong to two coordinators and share a sequence.
    The one whose record arrived first holds, and the later one never gets a row, so every
    computer that replays the records in arrival order keeps the same lock (D-370, D-694).

    A lock that lapsed blocks no lock whose record was made 10 minutes or more after its own
    (D-904, UC-06 E6). The marks that keep a lock alive live in the cloud store, and no replay
    can read them. The handler therefore counts the lapse from the times of the two records,
    which every computer holds alike.

    A lock row stays provisional, with no arrival, until its record arrives. A provisional row
    never decides a collision, because the record that arrived first holds whatever any
    computer showed in the meantime.

    A lock that loses on arrival takes with it the rows of the removals that name it. A removal
    that waited wrote its row while the lock still showed, and no replay of the arrived records
    writes that row for a lock that never held.
    """

    def __init__(self, own: OwnFile) -> None:
        """Keep the module's own file, which the subscriber's transaction has open.

        Args:
            own: The module's own file.
        """
        self._connection = own.connection

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Keep or drop the lock row of one record.

        Args:
            record: The lock's record; its verdict is None while it waits.
            arrival: The record's arrival key, or None while the record waits.
        """
        lock = PartitionLock(
            PartitionLockId(record.identifier),
            record.author,
            scope_from_json(record.body["scope"]),
            frozenset(SequenceId(uuid.UUID(str(text))) for text in _list(record.body["sequences"])),
            record.time,
            arrival=arrival,
        )
        if record.verdict is Verdict.NOT_COUNTED:
            self._drop(lock.id)
            return
        arrived_rivals = [
            rival.arrival for rival in self._rivals(lock) if rival.arrival is not None
        ]
        if arrival is None:
            # A waiting record changes nothing that arrival decided already, and a lock that
            # an arrived rival holds never shows a row.
            if not arrived_rivals:
                self._connection.execute(
                    "INSERT OR IGNORE INTO partition_lock (id, holder, scope) VALUES (?, ?, ?)",
                    (str(lock.id), str(lock.holder), lock.column()),
                )
        elif any(earlier < arrival for earlier in arrived_rivals):
            self._drop(lock.id)
        else:
            self._connection.execute(
                "INSERT OR REPLACE INTO partition_lock (id, holder, scope) VALUES (?, ?, ?)",
                (str(lock.id), str(lock.holder), lock.column()),
            )

    def _rivals(self, lock: PartitionLock) -> list[PartitionLock]:
        rows = self._connection.execute(
            "SELECT id, holder, scope FROM partition_lock WHERE holder != ? AND id != ?",
            (str(lock.holder), str(lock.id)),
        ).fetchall()
        rivals = [PartitionLock.from_row(*map(str, row)) for row in rows]
        # A rival lapsed for this lock when the lock's record was made 10 minutes or more after
        # the rival's own. The rival's record is the only answer of its computer that the
        # records show (D-904).
        return [
            rival
            for rival in rivals
            if lock.blocks(rival.holder, rival.scope.kind, rival.sequences)
            and rival.holds_at(lock.made_at, None)
        ]

    def _drop(self, lock: PartitionLockId) -> None:
        self._connection.execute("DELETE FROM partition_lock WHERE id = ?", (str(lock),))
        # The lock handler deletes the removal rows, not the removal handler, because a removal
        # that arrives a second time after it ended its lock must keep its row (C52 of D-1079).
        self._connection.execute("DELETE FROM removal_record WHERE removed = ?", (str(lock),))


def _list(value: object) -> list[object]:
    if not isinstance(value, list):
        message = f"a record body holds a list here, not {value!r}"
        raise TypeError(message)
    return value


class RemovalHandler:
    """Ends the lock that a removal record names, and keeps the removal (D-228, D-265).

    Only the lock's holder ends it: a removal written by another person removes nothing. The
    handler expects a lock's record before the removal that ends it, as arrival order gives them.

    A removal that only waits ends the lock for its author at once: its row hides the lock from
    every read of the module. The lock's own row stays until the removal arrives, because a
    waiting record never changes what an arrival judges (D-370, D-488). Otherwise the author's
    file would keep a later lock that every other computer drops, since on those computers the
    lock still holds until the removal arrives.
    """

    def __init__(self, own: OwnFile) -> None:
        """Keep the module's own file, which the subscriber's transaction has open.

        Args:
            own: The module's own file.
        """
        self._connection = own.connection

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Keep the removal's row, and delete the removed lock's row once the removal arrives.

        Args:
            record: The removal's record.
            arrival: The record's arrival key, or None while the record waits.
        """
        if record.verdict is Verdict.NOT_COUNTED:
            # A removal that does not count ends nothing, so the standing that it showed while
            # it waited goes, and the lock holds again.
            self._connection.execute(
                "DELETE FROM removal_record WHERE id = ?", (str(record.identifier),)
            )
            return
        removed = _text(record.body, "removed")
        holder = str(record.author)
        if arrival is None:
            found = self._connection.execute(
                "SELECT 1 FROM partition_lock WHERE id = ? AND holder = ?", (removed, holder)
            ).fetchone()
            ended = found is not None
        else:
            deleted = self._connection.execute(
                "DELETE FROM partition_lock WHERE id = ? AND holder = ?", (removed, holder)
            )
            ended = deleted.rowcount > 0
        # The row records only a removal that ended a lock of its author's, so a forged removal
        # and a second handing of a real one leave no trace.
        if ended:
            self._connection.execute(
                "INSERT OR IGNORE INTO removal_record (id, removed) VALUES (?, ?)",
                (str(record.identifier), removed),
            )


class _BatchRows:
    """Writes the rows that every batch has, whatever its kind."""

    def __init__(self, connection: sqlite3.Connection) -> None:
        self._connection = connection

    def insert(self, record: Record, *, coordinators_only: bool) -> None:
        """Insert the batch's row from its record, open and on offer, if it has none yet."""
        body = record.body
        survey = body["survey"]
        self._connection.execute(
            "INSERT OR IGNORE INTO batch (id, code, cancel_reason, deleted_at, difficulty_override,"
            " computed_difficulty, completed_at, state, on_offer, coordinators_only, survey)"
            " VALUES (?, ?, NULL, NULL, NULL, ?, NULL, ?, 1, ?, ?)",
            (
                str(record.identifier),
                _text(body, "code"),
                _text(body, "computed_difficulty"),
                BatchState.OPEN.value,
                int(coordinators_only),
                None if survey is None else str(survey),
            ),
        )

    def forget(self, batch: RecordId) -> None:
        """Delete every row of a batch whose record does not count."""
        for statement in _FORGET_BATCH:
            self._connection.execute(statement, (str(batch),))


class AnnotationBatchHandler:
    """Derives an annotation batch, with the fields it asks, from its record (UC-06 main.4)."""

    def __init__(self, own: OwnFile) -> None:
        """Keep the module's own file, which the subscriber's transaction has open.

        Args:
            own: The module's own file.
        """
        self._connection = own.connection
        self._rows = _BatchRows(own.connection)

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Insert the batch's rows, or forget the batch when its record does not count.

        Args:
            record: The batch's record.
            arrival: The record's arrival key, or None while the record waits.
        """
        del arrival  # The batch's rows do not depend on where its record arrived.
        if record.verdict is Verdict.NOT_COUNTED:
            self._rows.forget(record.identifier)
            return
        fields = [uuid.UUID(str(text)) for text in _list(record.body["asked_fields"])]
        self._rows.insert(record, coordinators_only=self._asks_coordinators_only(fields))
        batch = str(record.identifier)
        self._connection.execute(
            "INSERT OR IGNORE INTO annotation_batch"
            " (id, blind, held_off_offer, priority, sequences) VALUES (?, ?, 0, NULL, '[]')",
            (batch, int(bool(record.body["blind"]))),
        )
        for field in fields:
            self._connection.execute(
                "INSERT OR IGNORE INTO annotation_batch_asked_fields"
                " (annotation_batch, observation_field) VALUES (?, ?)",
                (batch, str(field)),
            )
        refresh_sequences(self._connection, record.identifier)

    def _asks_coordinators_only(self, fields: list[uuid.UUID]) -> bool:
        # A field kept to the coordinators puts the batch on the coordinators' offer only
        # (D-1021). A field with no row here counts as open to every member.
        return any(
            self._connection.execute(
                "SELECT 1 FROM observation_field WHERE readers = ? AND id = ?",
                (FieldReaders.COORDINATORS_ONLY.value, str(field)),
            ).fetchone()
            is not None
            for field in fields
        )


def refresh_sequences(connection: sqlite3.Connection, batch: RecordId) -> None:
    """Rewrite the set of sequences that an annotation batch holds from its memberships.

    Args:
        connection: The connection to Annotation's own file.
        batch: The batch's identifier.
    """
    rows = connection.execute(
        "SELECT sequence FROM batch_membership WHERE batch = ?", (str(batch),)
    ).fetchall()
    held = frozenset(SequenceId(uuid.UUID(str(row[0]))) for row in rows)
    connection.execute(
        "UPDATE annotation_batch SET sequences = ? WHERE id = ?", (to_column(held), str(batch))
    )


def refresh_coordinators_only(connection: sqlite3.Connection, batch: RecordId) -> None:
    """Offer a review batch to coordinators only when a field it holds is kept to them.

    The rule of D-1021 reads the batch's held fields, so each handler that adds or removes a
    held field, or the batch itself, calls this after its write. The result then does not
    depend on which of the batch's records the bus hands over first. A batch with no row in
    ``review_batch`` keeps its flag, since an annotation batch reads its asked fields instead.

    Args:
        connection: The connection to Annotation's own file.
        batch: The review batch's identifier.
    """
    connection.execute(
        "UPDATE batch SET coordinators_only = EXISTS ("
        " SELECT 1 FROM held_field h"
        " JOIN field_of_a_sequence f ON f.id = h.field_of_a_sequence"
        " JOIN observation_field o ON o.id = f.field"
        " WHERE h.review_batch = batch.id AND o.readers = ?)"
        " WHERE id = ? AND id IN (SELECT id FROM review_batch)",
        (FieldReaders.COORDINATORS_ONLY.value, str(batch)),
    )


class BatchMembershipHandler:
    """Derives the membership of one sequence in one annotation batch (UC-06 main.4)."""

    def __init__(self, own: OwnFile) -> None:
        """Keep the module's own file, which the subscriber's transaction has open.

        Args:
            own: The module's own file.
        """
        self._connection = own.connection

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Insert the membership, or delete it when its record does not count.

        Args:
            record: The membership's record.
            arrival: The record's arrival key, or None while the record waits.
        """
        del arrival  # The membership's row does not depend on where its record arrived.
        body = record.body
        batch = RecordId(_uuid(body, "batch"))
        if record.verdict is Verdict.NOT_COUNTED:
            self._connection.execute(
                "DELETE FROM batch_membership WHERE id = ?", (str(record.identifier),)
            )
        else:
            rank = body["rank"]
            self._connection.execute(
                "INSERT OR IGNORE INTO batch_membership"
                " (id, rank, period, held, freed_because, sequence, batch, freeing)"
                " VALUES (?, ?, ?, 1, NULL, ?, ?, NULL)",
                (
                    str(record.identifier),
                    None if rank is None else int(str(rank)),
                    _json(body["period"]),
                    _text(body, "sequence"),
                    str(batch),
                ),
            )
        refresh_sequences(self._connection, batch)


class ReviewBatchHandler:
    """Derives a review batch from its record (UC-06 V5, D-503)."""

    def __init__(self, own: OwnFile) -> None:
        """Keep the module's own file, which the subscriber's transaction has open.

        Args:
            own: The module's own file.
        """
        self._connection = own.connection
        self._rows = _BatchRows(own.connection)

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Insert the batch's rows, or forget the batch when its record does not count.

        Args:
            record: The batch's record.
            arrival: The record's arrival key, or None while the record waits.
        """
        del arrival  # The batch's rows do not depend on where its record arrived.
        if record.verdict is Verdict.NOT_COUNTED:
            self._rows.forget(record.identifier)
            return
        # The batch starts open to the experts' offer. Its held fields decide whether a field
        # kept to coordinators puts it on their offer only (D-1021), and a held field may reach
        # the file before the batch's record does, so the flag is read after this write.
        self._rows.insert(record, coordinators_only=False)
        self._connection.execute(
            "INSERT OR IGNORE INTO review_batch (id, is_experts_check, cut_by) VALUES (?, ?, NULL)",
            (str(record.identifier), int(bool(record.body["is_experts_check"]))),
        )
        refresh_coordinators_only(self._connection, record.identifier)


class HeldFieldHandler:
    """Derives the holding of one doubtful field by one review batch (UC-06 V5)."""

    def __init__(self, own: OwnFile) -> None:
        """Keep the module's own file, which the subscriber's transaction has open.

        Args:
            own: The module's own file.
        """
        self._connection = own.connection

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Insert the held field, or delete it when its record does not count.

        A doubt on a field that this file holds no row for gets no row, because the row's link to
        the field of a sequence has nothing to name. The record keeps the holding, and a replay
        after the field's record arrives gives the row (S2 of D-1061).

        Args:
            record: The holding's record.
            arrival: The record's arrival key, or None while the record waits.
        """
        del arrival  # The held field's row does not depend on where its record arrived.
        body = record.body
        batch = RecordId(_uuid(body, "review_batch"))
        if record.verdict is Verdict.NOT_COUNTED:
            self._connection.execute(
                "DELETE FROM held_field WHERE id = ?", (str(record.identifier),)
            )
            refresh_coordinators_only(self._connection, batch)
            return
        held = find_field_of_a_sequence(
            self._connection,
            SequenceId(_uuid(body, "sequence")),
            ObservationFieldId(_uuid(body, "field")),
        )
        if held is None:
            return
        self._connection.execute(
            "INSERT OR IGNORE INTO held_field (id, period, held, review_batch, field_of_a_sequence)"
            " VALUES (?, ?, 1, ?, ?)",
            (str(record.identifier), _json(body["period"]), str(batch), str(held)),
        )
        refresh_coordinators_only(self._connection, batch)


# The map from record type to the maker of its handler. A new reaction is one handler class,
# one line here and its rows in REBUILT (C13 of D-1066). The reaction receives only the records
# that arrive after the update that adds it, unless that update changes the module's tables:
# the update then replaces the file, and the subscriber replays every record (S2 of D-1061).
HANDLERS: Final[Mapping[str, HandlerFactory[OwnFile]]] = MappingProxyType(
    {
        PartitionLock.record_type: PartitionLockHandler,
        "RemovalRecord": RemovalHandler,
        "AnnotationBatch": AnnotationBatchHandler,
        "BatchMembership": BatchMembershipHandler,
        "ReviewBatch": ReviewBatchHandler,
        "HeldField": HeldFieldHandler,
    }
)

# The rows that the handlers derive from records, by table. A table that only the handlers
# write maps to EVERY_ROW; a table that also holds rows that no record gives maps to
# DerivedRows.where, with the column and the values that mark the derived rows. When a record
# lands before the checkpoint, the subscriber clears these rows and replays every arrived
# record, and every other row stays (pacha.shared_kernel.bus).
REBUILT: Final[Mapping[str, DerivedRows]] = MappingProxyType(
    dict.fromkeys(
        (
            "partition_lock",
            "removal_record",
            "batch",
            "annotation_batch",
            "annotation_batch_asked_fields",
            "batch_membership",
            "review_batch",
            "held_field",
        ),
        EVERY_ROW,
    )
)


class AnnotationSubscriber:
    """Reacts to the records that Annotation subscribes to (D-1056).

    The subscriber keeps its checkpoint, the arrival position of the last record it handled, in
    the module's own file. It catches up from the record files at every start and handles a
    record twice without effect (C52 of D-1079, D-1091). It keeps one adapter per old version of
    each record type that the module owns (D-1093).

    Attributes:
        subscriber: The shared kernel's subscriber, which the bus calls.
    """

    def __init__(self, own: OwnFile) -> None:
        """Read the checkpoint and make the handlers of ``HANDLERS`` over the module's file.

        Args:
            own: The module's own file, open for writing.
        """
        self.subscriber: Final = Subscriber.over(Module.ANNOTATION, own, HANDLERS, REBUILT)

    @property
    def checkpoint(self) -> ArrivalKey | None:
        """The arrival key of the last record handled, or None before the first record."""
        return self.subscriber.checkpoint
