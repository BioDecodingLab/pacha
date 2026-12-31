"""The handler of the record that shows the answers of a field on purpose (UC-52, UC-09 V3, D-1056).

A coordinator shows the answers that PACHA hides from her, one field at a time, or all the fields of
a sequence. Each field she shows is one ``ShownField`` record, whose author is the coordinator. The
rows that derive from it follow three rules:

- The field leaves her random checks and, while another expert is active, her review work (D-744,
  D-782). The set ``shown_by`` of its row in ``field_of_a_sequence`` holds her.
- Her answers on the field after the moment she showed it are marked not blind, so the calibration
  learns nothing from them (D-744, D-782).
- When she showed the whole sequence, her answers on it close, since she then saw what others
  answered (D-1018). She showed the whole sequence when one of her shown fields closes her
  answers, or when she showed every field of the sequence that a removal did not end.

Both marks of an answer are a function of the rows of ``shown_field``, ``field_of_a_sequence``,
``removal_record``, ``assignment`` and the answers' own ``reply_opened_at``, since the reply that
an annotator opened also closes her answers on its sequence (D-717). Each handler that changes one
of those rows therefore sets the marks again for the answers it can touch, and the handler of an
answer sets them as it writes. Any arrival order of the records leaves the same rows, and so does
the refusal of a record that already marked answers on the computer that wrote it (C52 of D-1079,
D-1091).

The handler writes with ``INSERT OR IGNORE`` on the record's identifier, so a second handing
leaves the same rows. A body without its keys changes no row, since one wrong body must not hold
back every record behind it (D-370).
"""

import datetime as dt
import json
import sqlite3
import uuid
from typing import Final

from pydantic import AwareDatetime, BaseModel, ConfigDict, ValidationError

from pacha.annotation.domain import ShownField
from pacha.annotation.sequence_fields import field_counted_on
from pacha.shared_kernel.enumerations import AssignmentKind
from pacha.shared_kernel.files import OwnFile, to_column
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    FieldOfASequenceId,
    ObservationId,
    PersonId,
    SequenceId,
)
from pacha.shared_kernel.records import Record, Verdict
from pacha.shared_kernel.values import ArrivalKey

SHOWN_FIELD: Final = ShownField.record_type

SHOWN_TABLES: Final = ("shown_field",)
"""The tables that only this handler writes, which a replay clears and rebuilds."""

LOCKING_WORK: Final = (AssignmentKind.REVIEW, AssignmentKind.ESCALATION)
"""The kinds of work whose answers lock when they are saved (D-737).

Only experts and specialists hold review and escalation assignments, so the kind of the
assignment tells the answer's lock without a role.
"""

_LOCKING_KINDS: Final = tuple(kind.value for kind in LOCKING_WORK)
# One placeholder for each kind of LOCKING_WORK, so SQLite refuses a statement that lost one.
_LOCK_WORK_ANSWER: Final = (
    "UPDATE answer SET locked = 1 WHERE id = ?"
    " AND (assignment IS NULL OR assignment IN (SELECT id FROM assignment WHERE kind IN (?, ?)))"
)
_SET_LOCKS: Final = (
    "UPDATE answer SET locked = CASE WHEN ? = 1"
    " OR assignment IS NULL"
    " OR assignment IN (SELECT id FROM assignment WHERE kind IN (?, ?)) THEN 1 ELSE 0 END"
    " WHERE classified_by = ? AND id IN (SELECT id FROM observation WHERE sequence = ?)"
)


class _ShownFieldBody(BaseModel):
    """The keys of a shown field's body, as ShownField.body writes them."""

    model_config = ConfigDict(strict=True, frozen=True, extra="ignore")

    field_of_a_sequence: FieldOfASequenceId
    sequence: SequenceId
    shown_at: AwareDatetime
    closes_answers: bool


def _read(record: Record) -> _ShownFieldBody | None:
    # Strict JSON reading takes an identifier or an instant from its text, as the body wrote it.
    # A body that lacks a key changes no row (D-370).
    try:
        return _ShownFieldBody.model_validate_json(json.dumps(record.body))
    except ValidationError:
        return None


# She showed the sequence when one of her shown fields closes her answers, or when the sequence
# has a field and every one of its fields shows in a row of hers. A field of a track that a removal
# ended stays out, as every read of a track leaves it out (UC-52 main.4a).
_SHOWN_THE_SEQUENCE: Final = (
    "SELECT EXISTS (SELECT 1 FROM shown_field WHERE person = :person AND sequence = :sequence"
    " AND closes_answers = 1)"
    " OR (EXISTS (SELECT 1 FROM field_of_a_sequence f WHERE f.sequence = :sequence"
    " AND (f.track IS NULL OR f.track NOT IN (SELECT removed FROM removal_record)))"
    " AND NOT EXISTS (SELECT 1 FROM field_of_a_sequence f WHERE f.sequence = :sequence"
    " AND (f.track IS NULL OR f.track NOT IN (SELECT removed FROM removal_record))"
    " AND NOT EXISTS (SELECT 1 FROM shown_field s WHERE s.field_of_a_sequence = f.id"
    " AND s.person = :person)))"
)


# She opened a reply when an answer of hers on the sequence holds the moment of an opening that
# counts. The answer's own column is read, since only her own opening of her own answer sets it
# (UC-45 V3.2, D-717).
_OPENED_A_REPLY: Final = (
    "SELECT EXISTS (SELECT 1 FROM answer a JOIN observation o ON o.id = a.id"
    " WHERE a.classified_by = :person AND o.sequence = :sequence"
    " AND a.reply_opened_at IS NOT NULL)"
)


def shown_by_text(connection: sqlite3.Connection, field: FieldOfASequenceId) -> str:
    """Give the people who showed the field, in the form that its column keeps.

    The people are the authors of the shown fields that the file holds, so the answer depends
    only on which records arrived and never on their order (C52 of D-1079).

    Args:
        connection: The connection to Annotation's own file.
        field: The field of a sequence.

    Returns:
        The set of people as a sorted JSON list, such as ``["0c1e..."]``; ``[]`` for none.
    """
    people = connection.execute(
        "SELECT DISTINCT person FROM shown_field WHERE field_of_a_sequence = ? ORDER BY person",
        (str(field),),
    ).fetchall()
    # The column keeps a set as a sorted JSON list without spaces, as ``to_column`` writes it.
    return json.dumps([str(each[0]) for each in people], separators=(",", ":"))


def answers_are_closed(
    connection: sqlite3.Connection, person: PersonId, sequence: SequenceId
) -> bool:
    """Tell whether the model closes the person's answers on the sequence.

    Two things close them. One is that she showed the whole sequence: one of her shown fields
    closes her answers, or she showed every field of the sequence that a removal did not end, one
    by one, which the contract of ``open_sequence_answers`` also closes (D-1018). The other is that
    she opened the experts' reply to a doubt of hers on the sequence (D-717). Both show at once on
    the computer where her record still waits, and both end when the arrival check refuses it.

    Args:
        connection: The connection to Annotation's own file.
        person: The person.
        sequence: The sequence.

    Returns:
        True when one of the two closes her answers.
    """
    parameters = {"person": str(person), "sequence": str(sequence)}
    showed = connection.execute(_SHOWN_THE_SEQUENCE, parameters).fetchone()
    opened = connection.execute(_OPENED_A_REPLY, parameters).fetchone()
    return bool(showed[0]) or bool(opened[0])


def answer_is_not_blind(
    connection: sqlite3.Connection,
    person: PersonId,
    field: FieldOfASequenceId,
    made_at: dt.datetime,
) -> bool:
    """Tell whether the person answered the field after she showed its answers.

    Args:
        connection: The connection to Annotation's own file.
        person: The author of the answer.
        field: The field of a sequence that the answer belongs to.
        made_at: When she gave the answer.

    Returns:
        True when she showed the field strictly before that moment (D-744, D-782).
    """
    return (
        connection.execute(
            "SELECT 1 FROM shown_field WHERE person = ? AND field_of_a_sequence = ?"
            " AND shown_at < ? LIMIT 1",
            (str(person), str(field), to_column(made_at)),
        ).fetchone()
        is not None
    )


def lock_work_answer(connection: sqlite3.Connection, answer: ObservationId) -> None:
    """Lock an answer that her review or escalation assignment gave, once it is saved (D-737).

    An expert's correction, which comes through no assignment, locks as well, since she saw the
    answers before it (I-19).

    She sees the earlier answers as soon as she saves it, so a changed answer would count their
    evidence twice. The lock needs no arrival, since the author's computer handles the record
    before its file is stamped, and a second answer there would break the rule (UC-16 main.4).
    An answer of any other kind of work stays as it is.

    Args:
        connection: The connection to Annotation's own file.
        answer: The answer's identifier.
    """
    connection.execute(_LOCK_WORK_ANSWER, (str(answer), *_LOCKING_KINDS))


def set_locks(connection: sqlite3.Connection, person: PersonId, sequence: SequenceId) -> None:
    """Set the lock of her answers on the sequence from the rows that exist now.

    The lock is a function of rows alone, so a handler that changes one of them calls this and
    every computer ends with the same locks, whichever records it handled first (C52 of D-1079).
    Two causes close her answers, as ``answers_are_closed`` says. An answer of review or
    escalation work stays locked as well, so a coordinator who is also an expert never sees her
    expert answer open again when the rows say so (D-737).

    Args:
        connection: The connection to Annotation's own file.
        person: The person whose answers the call sets.
        sequence: The sequence of those answers.
    """
    closed = int(answers_are_closed(connection, person, sequence))
    connection.execute(_SET_LOCKS, (closed, *_LOCKING_KINDS, str(person), str(sequence)))


def set_locks_of_the_sequence(connection: sqlite3.Connection, sequence: SequenceId) -> None:
    """Set the locks again for everyone who showed a field of the sequence.

    A field of the sequence that arrives, or a track that a removal ends, changes which fields the
    sequence still has, and so whether a person showed all of them.

    Args:
        connection: The connection to Annotation's own file.
        sequence: The sequence whose fields changed.
    """
    people = connection.execute(
        "SELECT DISTINCT person FROM shown_field WHERE sequence = ?", (str(sequence),)
    ).fetchall()
    for (person,) in people:
        set_locks(connection, PersonId(uuid.UUID(str(person))), sequence)


def set_locks_of_the_assignment(connection: sqlite3.Connection, assignment: AssignmentId) -> None:
    """Set the locks again on each sequence that the answers of an assignment belong to.

    A review's answer locks on its author's computer as she saves it (D-737). Her take may then
    lose its rows at its arrival, and every other computer reads her answers without one, so they
    lock nowhere else (D-370, D-1091).

    Args:
        connection: The connection to Annotation's own file.
        assignment: The assignment, whose own row the caller changed or deleted.
    """
    answered = connection.execute(
        "SELECT DISTINCT a.classified_by, o.sequence FROM answer a"
        " JOIN observation o ON o.id = a.id WHERE a.assignment = ?",
        (str(assignment),),
    ).fetchall()
    for person, sequence in answered:
        set_locks(
            connection, PersonId(uuid.UUID(str(person))), SequenceId(uuid.UUID(str(sequence)))
        )


def set_blindness(connection: sqlite3.Connection, field: FieldOfASequenceId) -> None:
    """Set the not-blind mark of the answers on the field from the shown fields that exist now.

    The model derives the mark from the shown fields alone, so an answer is not blind exactly when
    its author showed the field strictly before she gave it (D-744, D-782). Each answer reads its
    own author's shown fields, so no one else's answer turns not blind.

    Args:
        connection: The connection to Annotation's own file.
        field: The field of a sequence whose answers the call sets.
    """
    connection.execute(
        "UPDATE answer SET not_blind = EXISTS (SELECT 1 FROM shown_field s"
        " JOIN observation o ON o.id = answer.id WHERE s.person = answer.classified_by"
        " AND s.field_of_a_sequence = o.field_of_a_sequence"
        " AND s.shown_at < o.classification_timestamp)"
        " WHERE id IN (SELECT id FROM observation WHERE field_of_a_sequence = ?)",
        (str(field),),
    )


def set_marks_of_showing(connection: sqlite3.Connection, field: FieldOfASequenceId) -> None:
    """Set who showed the field, and which answers on it are not blind, from the rows of now.

    Args:
        connection: The connection to Annotation's own file, inside the subscriber's transaction.
        field: The field of a sequence whose shown fields or answers changed.
    """
    connection.execute(
        "UPDATE field_of_a_sequence SET shown_by = ? WHERE id = ?",
        (shown_by_text(connection, field), str(field)),
    )
    set_blindness(connection, field)


class ShownFieldHandler:
    """Derives a shown field from its record, and what the shown field changes (UC-52, D-1018).

    The coordinator is the record's author. The arrival check judged her right to write it with
    the record (D-190), so a record that does not count leaves no row.
    """

    def __init__(self, own: OwnFile) -> None:
        """Keep the module's own file, which the subscriber's transaction has open.

        Args:
            own: The module's own file.
        """
        self._connection = own.connection

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Keep the shown field's row and what it changes, or take them back when it is refused.

        Args:
            record: The shown field's record; its verdict is None while it waits.
            arrival: The record's arrival key, or None while it waits.
        """
        if record.verdict is Verdict.NOT_COUNTED:
            self._forget(record)
            return
        body = _read(record)
        if body is None:
            return
        # She opened the answers on the animal, which lie on the field of the track that stays,
        # whichever of its tracks her screen named (UC-37).
        counted_on, named_field = field_counted_on(self._connection, body.field_of_a_sequence)
        self._connection.execute(
            "INSERT OR IGNORE INTO shown_field (id, shown_at, field_of_a_sequence, person,"
            " sequence, closes_answers, named_field) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                str(record.identifier),
                to_column(body.shown_at),
                str(counted_on),
                str(record.author),
                str(body.sequence),
                int(body.closes_answers),
                to_column(named_field),
            ),
        )
        # Her own computer marks her answers at once, while the draw of the experts' check, which
        # every computer makes alike, reads only the shown fields that arrived (D-782, D-1085). A
        # second handing keeps the first arrival (C52 of D-1079).
        if arrival is not None:
            self._connection.execute(
                "UPDATE shown_field SET arrived_at = ? WHERE id = ? AND arrived_at IS NULL",
                (to_column(arrival.stamp), str(record.identifier)),
            )
        self._set_what_the_row_changes(counted_on, body.sequence, record.author)

    def _forget(self, record: Record) -> None:
        # The author's computer handled the record while it waited and marked her answers. A
        # computer that receives the record already refused never marks them, so the refusal sets
        # both marks again from the rows that remain, and every computer derives the same rows
        # from the same records (C52 of D-1079, D-1091).
        identifier = str(record.identifier)
        row = self._connection.execute(
            "SELECT field_of_a_sequence, sequence, person FROM shown_field WHERE id = ?",
            (identifier,),
        ).fetchone()
        if row is None:
            return
        self._connection.execute("DELETE FROM shown_field WHERE id = ?", (identifier,))
        self._set_what_the_row_changes(
            FieldOfASequenceId(uuid.UUID(str(row[0]))),
            SequenceId(uuid.UUID(str(row[1]))),
            PersonId(uuid.UUID(str(row[2]))),
        )

    def _set_what_the_row_changes(
        self, field: FieldOfASequenceId, sequence: SequenceId, person: PersonId
    ) -> None:
        # The field's people, the answers on it that their authors gave after showing it, and
        # her answers on the sequence that the shown fields lock. An answer that arrives later
        # takes both marks as it is written (pacha.annotation.answer_records).
        set_marks_of_showing(self._connection, field)
        set_locks(self._connection, person, sequence)
