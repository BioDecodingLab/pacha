"""The answers that a coordinator counts after they arrived too late, or after a discard (CE-7).

A coordinator decides on a group of late acts in one signed ``LateActsDecision`` (D-370). Two
kinds of answer count by it:

- An answer that the arrival check refused. Synchronisation and membership hands it to Annotation
  once more, at the arrival of the decision and marked ``Record.counted_by_decision``
  (``pacha.synchronisation.late_counts``).
- An answer that Annotation itself does not count, because its assignment had closed, her answers
  on the sequence had closed or a coordinator discarded it. ``LateActsDecisionHandler`` counts it.

Both votes count from the arrival of the decision, so ``answer.counted_later_at`` keeps that
instant and the consensus rule orders the vote by it. ``late_answer_decision`` keeps each decision
beside the answers that it names, because a decision may arrive before one of them. After a change
of a field's readers, a computer may hold the copy of a counted answer without the decision. The
history then hands the answer at the arrival of the decision with the same mark (UC-10 V7).

Two answers stay out whatever a decision names. The arrival check refused one for its key or its
signature (UC-10 E18), and the other names an individual of another species (UC-48 E2).
"""

import datetime as dt
import json
import sqlite3
import uuid
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from typing import Final

from pydantic import BaseModel, ConfigDict, ValidationError

from pacha.annotation.escalation_records import settle_escalation_of_answer
from pacha.annotation.sequence_fields import let_answer_bring_refused_field
from pacha.shared_kernel.enumerations import LateActsChoice, NotCountedReason
from pacha.shared_kernel.files import OwnFile, to_column
from pacha.shared_kernel.identifiers import FieldOfASequenceId, RecordId
from pacha.shared_kernel.records import Record, Verdict
from pacha.shared_kernel.values import ArrivalKey

LATE_ACTS_DECISION: Final = "LateActsDecision"
"""The type of the record that Synchronisation and membership writes, by the text it carries."""

_NEVER_COUNTS: Final = NotCountedReason.NAMED_AN_INDIVIDUAL_OF_A_CORRECTED_SPECIES.value
_KEEP_DECISION: Final = "INSERT OR IGNORE INTO late_answer_decision (record, answer) VALUES (?, ?)"
_IS_DECIDED: Final = "SELECT 1 FROM late_answer_decision WHERE answer = ? LIMIT 1"
# An uncounted answer without a reason was refused by the arrival check, so it counts only once the
# history hands it as counted. An answer that counts at its arrival keeps that instant when a
# decision counted it, so no restriction of its field takes the count away (``restricted_answers``).
_COUNT: Final = (
    "UPDATE answer SET counted = 1, not_counted_reason = NULL, counted_later_at = ?1"
    " WHERE id = ?2 AND CASE counted"
    " WHEN 0 THEN not_counted_reason IS NOT NULL AND not_counted_reason != ?3"
    " ELSE ?1 = (SELECT arrived_at FROM observation o WHERE o.id = answer.id) END"
)
_COUNT_FOR_NOW: Final = (
    "UPDATE answer SET counted = 1, not_counted_reason = NULL, counted_later_at = ?"
    " WHERE id = ? AND counted = 0"
)
# Every reader leaves out the answers that a discard still holds, so a counted one leaves it.
_TAKE_BACK_FROM_DISCARDS: Final = "DELETE FROM discard_discarded_answers WHERE answer = ?"
_PLACE: Final = (
    "SELECT o.field_of_a_sequence, a.assignment FROM observation o JOIN answer a ON a.id = o.id"
    " WHERE o.id = ?"
)
_STANDING: Final = (
    "SELECT a.id, a.counted, a.not_counted_reason FROM answer a"
    " JOIN observation o ON o.id = a.id WHERE o.arrived_at IS NOT NULL"
    " AND a.id IN (SELECT value FROM json_each(?))"
)


class _DecisionBody(BaseModel):
    """What Annotation reads of a decision; the folder that carries it concerns no answer."""

    model_config = ConfigDict(strict=True, frozen=True)

    records: tuple[RecordId, ...]
    choice: LateActsChoice


class LateActsDecisionHandler:
    """Counts the answers that a coordinator's decision names, from the decision's arrival.

    A decision to leave the acts changes nothing here, since the answers do not count already.
    """

    def __init__(self, own: OwnFile) -> None:
        """Keep the module's own file.

        Args:
            own: The module's own file, which the subscriber's transaction has open.
        """
        self._connection = own.connection

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Keep the decision, then count each named answer that arrived before it.

        Args:
            record: The decision's record.
            arrival: The record's arrival key, or None while it waits and counts nothing.
        """
        if arrival is None or record.verdict is Verdict.NOT_COUNTED:
            return
        for answer in _named(record):
            self._connection.execute(_KEEP_DECISION, (str(record.identifier), str(answer)))
            if not _count(self._connection, answer, arrival.stamp):
                continue
            field, assignment = self._connection.execute(_PLACE, (str(answer),)).fetchone()
            place = FieldOfASequenceId(uuid.UUID(str(field)))
            let_answer_bring_refused_field(self._connection, place)
            settle_escalation_of_answer(self._connection, str(assignment))


def count_if_decided(connection: sqlite3.Connection, answer: Record, arrival: ArrivalKey) -> None:
    """Count an answer that a decision counts when it arrives, from the arrival handed with it.

    Args:
        connection: The connection to Annotation's own file.
        answer: The answer's record, whose rows hold its arrival and its verdict already.
        arrival: The arrival key with which the history hands the answer.
    """
    named = (str(answer.identifier),)
    if answer.counted_by_decision or connection.execute(_IS_DECIDED, named).fetchone() is not None:
        _count(connection, answer.identifier, arrival.stamp)


def decided_answers(connection: sqlite3.Connection, decision: RecordId) -> list[RecordId]:
    """Give the answers that a counted decision names, whether or not each one arrived.

    Args:
        connection: The connection to Annotation's own file.
        decision: The decision's record.

    Returns:
        The answers; none for a decision to leave the acts, or for one that does not count.
    """
    rows = connection.execute(
        "SELECT answer FROM late_answer_decision WHERE record = ? ORDER BY answer",
        (str(decision),),
    )
    return [RecordId(uuid.UUID(str(answer))) for (answer,) in rows]


def decided_fields(
    connection: sqlite3.Connection, record: Record, arrival: ArrivalKey | None
) -> list[FieldOfASequenceId]:
    """Give the fields of the answers that a decision names, for the rule to judge again.

    Args:
        connection: The connection to Annotation's own file.
        record: The decision's record.
        arrival: The record's arrival key, or None while the record waits.

    Returns:
        The fields of a sequence of the named answers; none while the record waits.
    """
    if arrival is None:
        return []
    rows = connection.execute(
        "SELECT DISTINCT o.field_of_a_sequence FROM late_answer_decision d"
        " JOIN observation o ON o.id = d.answer WHERE d.record = ?",
        (str(record.identifier),),
    ).fetchall()
    return [FieldOfASequenceId(uuid.UUID(str(row[0]))) for row in rows]


def holds_uncountable(connection: sqlite3.Connection, named: str) -> bool:
    """Tell whether a set of acts holds an answer that no decision can count.

    Args:
        connection: The connection to Annotation's own file.
        named: The acts, as a JSON list of their identifiers.

    Returns:
        True when one of the acts is an answer that counts already, or one that names an
        individual of another species. An act that is no answer never makes it True.
    """
    return any(
        counted or reason == _NEVER_COUNTS
        for _, counted, reason in connection.execute(_STANDING, (named,))
    )


@contextmanager
def counted_for_now(
    connection: sqlite3.Connection, answers: Iterable[RecordId], now: dt.datetime
) -> Iterator[None]:
    """Hold the file as a decision that arrived now would leave it, and take that back at the end.

    The preview of a decision then reads the same rows, by the same statements, as the consensus
    rule reads once the decision arrives. The savepoint is always rolled back, so the file keeps
    nothing of the preview.

    Args:
        connection: The connection to Annotation's own file, inside a transaction.
        answers: The acts that would count; one that is no answer changes nothing.
        now: The instant from which they would count.

    Yields:
        Nothing; the connection holds the answers as counted until the block ends.
    """
    connection.execute("SAVEPOINT counted_for_now")
    try:
        for answer in answers:
            connection.execute(_COUNT_FOR_NOW, (to_column(now), str(answer)))
            connection.execute(_TAKE_BACK_FROM_DISCARDS, (str(answer),))
            place = connection.execute(_PLACE, (str(answer),)).fetchone()
            if place is not None:
                let_answer_bring_refused_field(
                    connection, FieldOfASequenceId(uuid.UUID(str(place[0])))
                )
        yield
    finally:
        connection.execute("ROLLBACK TO counted_for_now")
        connection.execute("RELEASE counted_for_now")


def _named(record: Record) -> tuple[RecordId, ...]:
    # The arrival check refuses a body that it cannot read, so one that fails here names nothing.
    try:
        body = _DecisionBody.model_validate_json(json.dumps(record.body))
    except ValidationError:
        return ()
    return body.records if body.choice is LateActsChoice.COUNT else ()


def _count(connection: sqlite3.Connection, answer: RecordId, since: dt.datetime) -> bool:
    """Count a named answer from an instant; False when it may not count or counts already."""
    counted = connection.execute(_COUNT, (to_column(since), str(answer), _NEVER_COUNTS))
    if not counted.rowcount:
        return False
    connection.execute(_TAKE_BACK_FROM_DISCARDS, (str(answer),))
    return True
