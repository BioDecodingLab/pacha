"""The handlers of the records that an escalation writes (UC-19 main.1, D-1056).

An escalation hands doubtful fields of a sequence to an expert or a specialist. It is an
assignment, so its record derives one row of ``assignment``, one of ``escalation`` and one of
``escalation_escalated_fields`` for each field it holds (D-174). Its holder opens it later by
answering or setting aside a field, which writes a record of its own type that supersedes the
issuing record and takes the same road as a change of a batch assignment
(``pacha.annotation.answer_records.AssignmentRecordHandler``).

A holder who escalates a field on takes it out of the fields escalated to her, and her escalation
completes once it holds none (UC-19 main.2, D-174). The rows of an escalation stay as its record
gave them, and the handler derives from them which fields their holders handed on, so a replay
and any arrival order leave the same rows (C52 of D-1079).

The handler of the issuing record writes with ``INSERT OR IGNORE`` on the record's identifier, so
a second handing leaves the same rows. A body without its keys changes no row, since one wrong
body must not hold back every record behind it (D-370).
"""

import json
import sqlite3
from collections.abc import Iterable
from typing import Final

from pydantic import AwareDatetime, BaseModel, ConfigDict, ValidationError

from pacha.annotation.domain import Escalation
from pacha.shared_kernel.enumerations import AssignmentKind, AssignmentState
from pacha.shared_kernel.files import OwnFile, to_column
from pacha.shared_kernel.identifiers import FieldOfASequenceId, PersonId
from pacha.shared_kernel.records import Record, Verdict
from pacha.shared_kernel.values import ArrivalKey

ESCALATION = Escalation.record_type
ESCALATION_CHANGE = Escalation.change_record_type

_WORKING: Final = (AssignmentState.ISSUED.value, AssignmentState.BEING_WORKED.value)


class _EscalationBody(BaseModel):
    """The keys of an escalation's body, as Escalation.body writes them."""

    model_config = ConfigDict(strict=True, frozen=True, extra="ignore")

    holder: PersonId
    assigned_by: PersonId
    issued_at: AwareDatetime
    escalated_fields: tuple[FieldOfASequenceId, ...]
    time_limit: int | None = None


def _read(record: Record) -> _EscalationBody | None:
    # Strict JSON reading takes an identifier or an instant from its text, as the body wrote it.
    # A body that lacks a key changes no row (D-370).
    try:
        return _EscalationBody.model_validate_json(json.dumps(record.body))
    except ValidationError:
        return None


def held_fields(
    connection: sqlite3.Connection, *, escalation: str | None = None, field: str | None = None
) -> list[tuple[str, str, str, str]]:
    """Give the escalated fields that their holders still hold, which none of them escalated on.

    A holder escalates a field on when she is the author of a later escalation that names it
    (UC-19 main.2). The rows of the escalation she received stay, so the answer depends only on
    which records arrived and never on their order (C52 of D-1079). A later escalation whose
    record does not count has no rows, so the field returns to the earlier one (D-370).

    Args:
        connection: The connection to Annotation's own file.
        escalation: Only the rows of this escalation, or None for every escalation.
        field: Only the rows of this field of a sequence, or None for every field.

    Returns:
        One tuple for each held field: the escalation, the field, its holder and the state of the
        escalation.
    """
    rows = connection.execute(
        "SELECT ef.escalation, ef.field_of_a_sequence, a.holder, a.state"
        " FROM escalation_escalated_fields ef JOIN assignment a ON a.id = ef.escalation"
        " WHERE (? IS NULL OR ef.escalation = ?) AND (? IS NULL OR ef.field_of_a_sequence = ?)"
        " AND NOT EXISTS (SELECT 1 FROM escalation_escalated_fields nf"
        " JOIN assignment n ON n.id = nf.escalation"
        " WHERE nf.field_of_a_sequence = ef.field_of_a_sequence AND n.assigned_by = a.holder"
        " AND n.issued_at > a.issued_at)",
        (escalation, escalation, field, field),
    ).fetchall()
    return [(str(each[0]), str(each[1]), str(each[2]), str(each[3])) for each in rows]


def fields_handed_on(connection: sqlite3.Connection, escalation: str) -> frozenset[str]:
    """Give the fields of an escalation that its holder escalated on.

    Args:
        connection: The connection to Annotation's own file.
        escalation: The escalation's identifier.

    Returns:
        The fields that its rows name and that no longer count as held.
    """
    named = connection.execute(
        "SELECT field_of_a_sequence FROM escalation_escalated_fields WHERE escalation = ?",
        (escalation,),
    ).fetchall()
    held = {each[1] for each in held_fields(connection, escalation=escalation)}
    return frozenset(str(each[0]) for each in named) - held


class EscalationHandler:
    """Derives the rows of an escalation from its issuing record, and what it takes from others.

    The escalation counts when its record does: the author's right to write it was judged with the
    record (D-190). Its holder may answer from then on, and an answer that comes through it counts
    while the escalation stays open (UC-16 V13, UC-19 E5, E7). The author may hold some of the
    fields through an escalation of her own, which this one then takes from her.
    """

    def __init__(self, own: OwnFile) -> None:
        """Keep the module's own file, which the subscriber's transaction has open.

        Args:
            own: The module's own file.
        """
        self._connection = own.connection

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Keep the escalation's rows, or take them back when its record does not count.

        Args:
            record: The escalation's record; its verdict is None while it waits.
            arrival: The record's arrival key, which the escalation does not read.
        """
        del arrival  # The record's verdict carries the judgement.
        identifier = str(record.identifier)
        if record.verdict is Verdict.NOT_COUNTED:
            self._forget(identifier)
            return
        body = _read(record)
        # An escalation of no field gives its holder nothing to answer, as the constructor of
        # Escalation holds (C9 of D-1066), so a body without a field changes no row.
        if body is None or not body.escalated_fields:
            return
        self._connection.execute(
            "INSERT OR IGNORE INTO assignment (id, issued_at, opened_at, time_limit, kind,"
            " last_answer_at, completed_at, state, holder, assigned_by)"
            " VALUES (?, ?, NULL, ?, ?, NULL, NULL, ?, ?, ?)",
            (
                identifier,
                to_column(body.issued_at),
                body.time_limit,
                AssignmentKind.ESCALATION.value,
                AssignmentState.ISSUED.value,
                to_column(body.holder),
                to_column(body.assigned_by),
            ),
        )
        self._connection.execute("INSERT OR IGNORE INTO escalation (id) VALUES (?)", (identifier,))
        self._connection.executemany(
            "INSERT OR IGNORE INTO escalation_escalated_fields (escalation, field_of_a_sequence)"
            " VALUES (?, ?)",
            [(identifier, to_column(field)) for field in body.escalated_fields],
        )
        # An escalation of hers that arrived after this one finds the fields already taken, so
        # this escalation settles itself too (C52 of D-1079).
        self._settle(identifier)
        self._settle_those_of(
            str(to_column(body.assigned_by)),
            (str(to_column(each)) for each in body.escalated_fields),
        )

    def _forget(self, identifier: str) -> None:
        row = self._connection.execute(
            "SELECT assigned_by FROM assignment WHERE id = ?", (identifier,)
        ).fetchone()
        fields = [
            str(each[0])
            for each in self._connection.execute(
                "SELECT field_of_a_sequence FROM escalation_escalated_fields WHERE escalation = ?",
                (identifier,),
            )
        ]
        self._connection.execute(
            "DELETE FROM escalation_escalated_fields WHERE escalation = ?", (identifier,)
        )
        self._connection.execute("DELETE FROM escalation WHERE id = ?", (identifier,))
        self._connection.execute("DELETE FROM assignment WHERE id = ?", (identifier,))
        # The fields that this escalation took from its author's own escalations return to them.
        if row is not None:
            self._settle_those_of(str(row[0]), fields)

    def _settle_those_of(self, holder: str, fields: Iterable[str]) -> None:
        # The escalations of the holder that name one of these fields may have lost it, or got it
        # back, so each derives its state again.
        affected = {
            str(each[0])
            for field in fields
            for each in self._connection.execute(
                "SELECT a.id FROM assignment a JOIN escalation_escalated_fields ef"
                " ON ef.escalation = a.id WHERE a.holder = ? AND ef.field_of_a_sequence = ?",
                (holder, field),
            )
        }
        for escalation in sorted(affected):
            self._settle(escalation)

    def _settle(self, escalation: str) -> None:
        # An escalation closes as Complete once no field is left in it (UC-19 main.2, D-174), and
        # its state follows the fields that its holder still holds, since a state is derived and
        # never set (D-235). Only this rule completes an escalation so far, so the escalation
        # that holds a field again, because a later escalation did not count, reopens.
        if held_fields(self._connection, escalation=escalation):
            self._connection.execute(
                "UPDATE assignment SET completed_at = NULL, state = CASE"
                " WHEN opened_at IS NOT NULL THEN ? ELSE ? END WHERE id = ? AND state = ?",
                (
                    AssignmentState.BEING_WORKED.value,
                    AssignmentState.ISSUED.value,
                    escalation,
                    AssignmentState.COMPLETE.value,
                ),
            )
            return
        # A field leaves the escalation at the first later escalation of its holder that names it,
        # and the escalation completed when the last of its fields left. A field that came back
        # to its holder and went on again had left already, so a later escalation of it moves
        # nothing (UC-19 E3, Assignment.completedAt of the conceptual model).
        moments_each_field_left = self._connection.execute(
            "SELECT MIN(n.issued_at) FROM assignment e"
            " JOIN escalation_escalated_fields own ON own.escalation = e.id"
            " JOIN escalation_escalated_fields nf"
            " ON nf.field_of_a_sequence = own.field_of_a_sequence"
            " JOIN assignment n ON n.id = nf.escalation"
            " WHERE e.id = ? AND n.assigned_by = e.holder AND n.issued_at > e.issued_at"
            " GROUP BY own.field_of_a_sequence",
            (escalation,),
        ).fetchall()
        self._connection.execute(
            "UPDATE assignment SET state = ?, completed_at = ? WHERE id = ? AND state IN (?, ?, ?)",
            (
                AssignmentState.COMPLETE.value,
                max((str(each[0]) for each in moments_each_field_left), default=None),
                escalation,
                *_WORKING,
                AssignmentState.COMPLETE.value,
            ),
        )


class NoFirstVersion:
    """Changes no row for a record that supersedes nothing.

    The opening of an escalation always supersedes its issuing record, so a record of that type
    with no earlier record is not a version of any escalation. A new escalation is made only by
    the issuing record, which the arrival check admits from experts alone (D-190, D-370).
    """

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Leave every row as it is.

        Args:
            record: The record that supersedes nothing.
            arrival: The record's arrival key, which no row reads.
        """
        del record, arrival
