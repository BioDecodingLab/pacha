"""The handlers of the records that an escalation writes (UC-19 main.1, D-1056).

An escalation hands doubtful fields of a sequence to an expert or a specialist. It is an
assignment, so its record derives one row of ``assignment``, one of ``escalation`` and one of
``escalation_escalated_fields`` for each field it holds (D-174). Its holder opens it later by
answering or setting aside a field, which writes a record of its own type that supersedes the
issuing record and takes the same road as a change of a batch assignment
(``pacha.annotation.answer_records.AssignmentRecordHandler``).

A holder who escalates a field on takes it out of the fields escalated to her, and her escalation
completes once no field is left in it (UC-19 main.2, D-174). A field is left while she has
neither escalated it on, given it back nor answered it. The rows of an escalation stay as its
record gave them, and the handler derives from them which fields their holders handed on, so a
replay and any arrival order leave the same rows (C52 of D-1079).

Her computer handles her own escalation while its record waits, so that she holds at once what
she did not hand on. The state of an escalation derives from the escalations that arrived and
counted alone (``escalation.arrived``), so the waiting record moves no state and its refusal
leaves none to undo: her computer ends with the rows that every other computer derives.

A specialist who gives a field back (UC-19 E8) ends her hold on it. The give-back counts when it
arrives while her escalation holds the field, so the first record to arrive wins on every computer,
and the field returns to the review queue by itself, since nothing holds it. The escalation closes
once no field is left: as Handed back when she gave back every field, otherwise as Complete, which
includes the escalation whose last field she answers (UC-19 E8.2, D-174).

A closed escalation stays closed, at its stamp, when her answers end later: a coordinator's discard
or her own removal of an answer leaves the field dealt with, as the batch's assignment stays
Complete (D-167, D-521). Only an answer that arrived and counted closes it, so a removal that still
waits changes nothing on the computer of its author (C52 of D-1079).

The handler of the issuing record writes with ``INSERT OR IGNORE`` on the record's identifier, so
a second handing leaves the same rows. A body without its keys changes no row, since one wrong
body must not hold back every record behind it (D-370).
"""

import json
import sqlite3
from collections.abc import Iterable
from typing import Final

from pydantic import AwareDatetime, BaseModel, ConfigDict, JsonValue, ValidationError

from pacha.annotation.domain import ESCALATION_KEY, Escalation, GiveBack
from pacha.annotation.sequence_fields import (
    count_rows_elsewhere,
    field_counted_on,
    fields_counted_on,
    on_no_joined_track,
)
from pacha.shared_kernel.enumerations import AssignmentKind, AssignmentState
from pacha.shared_kernel.files import OwnFile, to_column
from pacha.shared_kernel.identifiers import AssignmentId, FieldOfASequenceId, PersonId
from pacha.shared_kernel.records import Record, Verdict
from pacha.shared_kernel.values import ArrivalKey

ESCALATION = Escalation.record_type
ESCALATION_CHANGE = Escalation.change_record_type
GIVE_BACK = GiveBack.record_type

_WORKING: Final = (AssignmentState.ISSUED.value, AssignmentState.BEING_WORKED.value)


class _EscalationBody(BaseModel):
    """The keys of an escalation's body, as Escalation.body writes them."""

    model_config = ConfigDict(strict=True, frozen=True, extra="ignore")

    holder: PersonId
    assigned_by: PersonId
    issued_at: AwareDatetime
    escalated_fields: tuple[FieldOfASequenceId, ...]
    time_limit: int | None = None


def _read(body: JsonValue) -> _EscalationBody | None:
    # Strict JSON reading takes an identifier or an instant from its text, as the body wrote it.
    # A body that lacks a key changes no row (D-370).
    try:
        return _EscalationBody.model_validate_json(json.dumps(body))
    except ValidationError:
        return None


class _GiveBackBody(BaseModel):
    """The keys of a give-back's body, as ``GiveBack.body`` writes them."""

    model_config = ConfigDict(strict=True, frozen=True, extra="ignore")

    escalation: AssignmentId
    field: FieldOfASequenceId
    given_back_at: AwareDatetime
    reason: str


def _read_give_back(record: Record) -> _GiveBackBody | None:
    # A body that lacks a key changes no row (D-370).
    try:
        return _GiveBackBody.model_validate_json(json.dumps(record.body))
    except ValidationError:
        return None


# The fields that an escalation holds, one for each animal. An escalation may name the fields of two
# tracks that a match made one animal, and the row left on the joined track's field holds nothing.
_ESCALATED: Final = (
    "SELECT field_of_a_sequence"  # noqa: S608  # nosec B608  # Fixed text, no value.
    " FROM escalation_escalated_fields WHERE escalation = ?"
    f" AND {on_no_joined_track('field_of_a_sequence')}"
)


def escalated_fields(connection: sqlite3.Connection, escalation: str) -> frozenset[str]:
    """Give the fields of an escalation, whether or not its holder dealt with them.

    Args:
        connection: The connection to Annotation's own file.
        escalation: The escalation's identifier.

    Returns:
        One field for each animal, on which the animal's answers lie.
    """
    return frozenset(str(field) for (field,) in connection.execute(_ESCALATED, (escalation,)))


def held_fields(
    connection: sqlite3.Connection,
    *,
    escalation: str | None = None,
    field: str | None = None,
    arrived_only: bool = False,
) -> list[tuple[str, str, str, str]]:
    """Give the escalated fields that their holders still hold, which none of them left.

    A holder escalates a field on when she is the author of a later escalation that names it
    (UC-19 main.2), and she gives it back by a give-back that counted (UC-19 E8). A coordinator who
    replaces a person on an escalation issues one too, and may hold one of its fields as an expert.
    That escalation escalates nothing on, so it takes no field from the coordinator (UC-19 E10.1,
    D-544). The rows of the escalation she received stay, so the answer depends only on which
    records arrived and never on their order (C52 of D-1079). A later escalation whose record does
    not count has no rows, so the field returns to the earlier one (D-370). The author's computer
    holds her later escalation while its record waits, so her view of what she holds already leaves
    the field out, and a state derives from the escalations that arrived alone.

    Args:
        connection: The connection to Annotation's own file.
        escalation: Only the rows of this escalation, or None for every escalation.
        field: Only the rows of this field of a sequence, or None for every field.
        arrived_only: Whether a later escalation takes a field only once its record arrived and
            counted, as every state derives it, and not while it waits on its author's computer.

    Returns:
        One tuple for each held field: the escalation, the field, its holder and the state of the
        escalation.
    """
    rows = connection.execute(
        "SELECT ef.escalation,"  # noqa: S608  # nosec B608  # Fixed text, no value.
        " ef.field_of_a_sequence, a.holder, a.state"
        " FROM escalation_escalated_fields ef JOIN assignment a ON a.id = ef.escalation"
        " WHERE (? IS NULL OR ef.escalation = ?) AND (? IS NULL OR ef.field_of_a_sequence = ?)"
        " AND NOT EXISTS (SELECT 1 FROM escalation_escalated_fields nf"
        " JOIN assignment n ON n.id = nf.escalation JOIN escalation ne ON ne.id = n.id"
        " WHERE nf.field_of_a_sequence = ef.field_of_a_sequence AND n.assigned_by = a.holder"
        " AND n.issued_at > a.issued_at AND (? = 0 OR ne.arrived = 1)"
        " AND NOT EXISTS (SELECT 1 FROM reassignment r WHERE r.id = n.id))"
        " AND NOT EXISTS (SELECT 1 FROM give_back g"
        " WHERE g.escalation = ef.escalation AND g.field = ef.field_of_a_sequence)"
        f" AND {on_no_joined_track('ef.field_of_a_sequence')}",
        (escalation, escalation, field, field, int(arrived_only)),
    ).fetchall()
    return [(str(each[0]), str(each[1]), str(each[2]), str(each[3])) for each in rows]


# Her counted answers to the fields of an escalation, each with the stamp at which it arrived. An
# answer that another person wrote under her escalation answers nothing for her. A removal that
# still waits hides nothing here, because it waits on one computer only and reading it would give
# her computer another state than the others read (C52 of D-1079). A removal that counts deletes the
# answer's rows when it arrives.
_HER_ANSWERS: Final = (
    "SELECT o.field_of_a_sequence AS field, o.arrived_at AS left_at"
    " FROM answer r JOIN observation o ON o.id = r.id JOIN assignment a ON a.id = r.assignment"
    " JOIN escalation_escalated_fields ef ON ef.escalation = r.assignment"
    " AND ef.field_of_a_sequence = o.field_of_a_sequence"
    " WHERE r.assignment = ? AND r.counted = 1 AND r.classified_by = a.holder"
)

# The fields of an escalation that left it by a later escalation of its holder that arrived and
# counted, or by her give-back, each with the moment of that act. A coordinator's replacement is no
# escalation of hers, as in held_fields. A field may appear twice, and the first moment counts.
_LEFT_BY_HER_ACT: Final = (
    "SELECT own.field_of_a_sequence, n.issued_at"
    " FROM assignment e JOIN escalation_escalated_fields own ON own.escalation = e.id"
    " JOIN escalation_escalated_fields nf ON nf.field_of_a_sequence = own.field_of_a_sequence"
    " JOIN assignment n ON n.id = nf.escalation JOIN escalation ne ON ne.id = n.id"
    " WHERE e.id = ? AND n.assigned_by = e.holder AND n.issued_at > e.issued_at AND ne.arrived = 1"
    " AND NOT EXISTS (SELECT 1 FROM reassignment r WHERE r.id = n.id)"
    " UNION ALL SELECT field, given_back_at FROM give_back WHERE escalation = ?"
)


def fields_left(connection: sqlite3.Connection, escalation: str) -> list[str]:
    """Give the fields of an escalation that its holder has not yet dealt with.

    A field is left while its holder still holds it and no counted answer of hers covers it
    (UC-19 E8.2). A later escalation of hers that still waits takes no field here, since the state
    derives from the records that arrived (C52 of D-1079). The escalation closes once none is left.

    Args:
        connection: The connection to Annotation's own file.
        escalation: The escalation's identifier.

    Returns:
        The fields of a sequence that stay left, which is none for an escalation without rows.
    """
    answered = {str(each[0]) for each in connection.execute(_HER_ANSWERS, (escalation,))}
    held = held_fields(connection, escalation=escalation, arrived_only=True)
    return [field for _, field, _, _ in held if field not in answered]


def settle_escalation_of_answer(connection: sqlite3.Connection, assignment: str) -> None:
    """Derive the state of the escalation that an answer came through, if the assignment is one.

    The escalation derives its state from the answers that count, so an answer that does not count
    moves nothing, and her counted answer to the last field that it holds closes it as Complete
    (UC-19 E8.2). An answer through a closed escalation still counts (UC-02) and moves nothing: the
    closing stays at its stamp, as the batch's assignment does (D-167). A batch's assignment holds
    no escalated field, so it stays out: it would close at once as an escalation that holds none.

    Args:
        connection: The connection to Annotation's own file, inside the subscriber's transaction.
        assignment: The assignment that the answer names.
    """
    working = connection.execute(
        "SELECT 1 FROM escalation e JOIN assignment a ON a.id = e.id WHERE e.id = ?"
        " AND a.state IN (?, ?)",
        (assignment, *_WORKING),
    ).fetchone()
    if working is not None:
        settle_escalation(connection, assignment)


def settle_escalations_of_field(connection: sqlite3.Connection, field: str) -> None:
    """Derive the state of each escalation through which someone answered the field.

    The handler of the field's row calls the function, since an answer that arrives before the row
    settles nothing until the row tells which field it answers (UC-19 E8.2, D-1091).

    Args:
        connection: The connection to Annotation's own file, inside the subscriber's transaction.
        field: The field of a sequence.
    """
    for (assignment,) in connection.execute(
        "SELECT DISTINCT a.assignment FROM answer a JOIN observation o ON o.id = a.id"
        " WHERE o.field_of_a_sequence = ?",
        (field,),
    ).fetchall():
        settle_escalation_of_answer(connection, str(assignment))


def fields_handed_on(connection: sqlite3.Connection, escalation: str) -> frozenset[str]:
    """Give the fields of an escalation that its holder escalated on or gave back.

    Args:
        connection: The connection to Annotation's own file.
        escalation: The escalation's identifier.

    Returns:
        The fields of the escalation that no longer count as held.
    """
    held = {each[1] for each in held_fields(connection, escalation=escalation)}
    return escalated_fields(connection, escalation) - held


class EscalationHandler:
    """Derives the rows of an escalation from its issuing record, and what it takes from others.

    The escalation counts when its record does: the author's right to write it was judged with the
    record (D-190). Its holder may answer from then on, and an answer that comes through it counts
    while the escalation stays open (UC-16 V13, UC-19 E5, E7). The author may hold some of the
    fields through an escalation of her own, which this one then takes from her once its record
    arrived and counted. While it waits, her computer writes its rows and settles nothing (C52 of
    D-1079).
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
            arrival: The record's arrival key, or None while the record waits for its stamp.
        """
        identifier = str(record.identifier)
        if record.verdict is Verdict.NOT_COUNTED:
            self._forget(identifier)
            return
        body = _read(record.body)
        # An escalation of no field gives its holder nothing to answer, as the constructor of
        # Escalation holds (C9 of D-1066), so a body without a field changes no row.
        if body is None or not body.escalated_fields:
            return
        fields = self._write(identifier, body)
        if arrival is None:
            # The author holds nothing she handed on, and the states of the escalations stay as
            # the arrived records give them, which no other computer can tell apart (C52 of D-1079).
            return
        self._arrive(identifier)
        self._settle_those_of(str(to_column(body.assigned_by)), fields)

    def issue_replacement(self, record: Record) -> None:
        """Keep the rows of the escalation that a counted reassignment issues (UC-19 E10.1).

        The new escalation takes the identifier of the reassignment's record, and the handler
        keeps that record's reassignment row in the same transaction (D-544). Every later read of
        the holdings therefore knows the new escalation for a replacement.

        Args:
            record: The reassignment's record, which arrived and counted.
        """
        body = _read(record.body.get(ESCALATION_KEY))
        if body is None or not body.escalated_fields:
            return
        identifier = str(record.identifier)
        self._write(identifier, body)
        self._arrive(identifier)

    def _write(self, identifier: str, body: _EscalationBody) -> list[str]:
        """Write the escalation's rows, and give the fields on which it counts."""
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
        self._connection.execute(
            "INSERT OR IGNORE INTO escalation (id, arrived) VALUES (?, 0)", (identifier,)
        )
        # A row that already counts on an animal's field names its own field there, and a second
        # handing leaves it (C52 of D-1079).
        self._connection.executemany(
            "INSERT OR IGNORE INTO escalation_escalated_fields (escalation, field_of_a_sequence)"
            " SELECT ?1, ?2 WHERE NOT EXISTS (SELECT 1 FROM escalation_escalated_fields"
            "  WHERE escalation = ?1 AND named_field = ?2)",
            [(identifier, to_column(field)) for field in body.escalated_fields],
        )
        # The escalation holds the animal's field, whichever of its tracks the expert's screen
        # named, so the specialist finds the doubt where its answers lie (UC-19 main.2, UC-37). The
        # rows move as a later match would move them, so the author's computer, which wrote them
        # before the match, keeps the same ones (D-694).
        counted_on = fields_counted_on(self._connection, body.escalated_fields)
        for named, animals in counted_on.items():
            count_rows_elsewhere(self._connection, named, animals)
        return [str(counted_on.get(field, field)) for field in body.escalated_fields]

    def _arrive(self, identifier: str) -> None:
        # An escalation of hers that arrived after this one finds the fields already taken, so
        # this escalation derives its state too (C52 of D-1079).
        self._connection.execute("UPDATE escalation SET arrived = 1 WHERE id = ?", (identifier,))
        self._settle(identifier)

    def _forget(self, identifier: str) -> None:
        # A record that does not count took no field in any state, since a state reads the
        # escalations that arrived and counted alone, so deleting its rows leaves every other row
        # as it is and her computer ends where the others end (C52 of D-1079).
        self._connection.execute(
            "DELETE FROM escalation_escalated_fields WHERE escalation = ?", (identifier,)
        )
        self._connection.execute("DELETE FROM escalation WHERE id = ?", (identifier,))
        self._connection.execute("DELETE FROM assignment WHERE id = ?", (identifier,))

    def _naming(self, holder: str, fields: Iterable[str]) -> list[str]:
        # The escalations of the holder that name one of these fields may have lost it, or got it
        # back.
        affected = {
            str(each[0])
            for field in fields
            for each in self._connection.execute(
                "SELECT a.id FROM assignment a JOIN escalation_escalated_fields ef"
                " ON ef.escalation = a.id WHERE a.holder = ? AND ef.field_of_a_sequence = ?",
                (holder, field),
            )
        }
        return sorted(affected)

    def _settle_those_of(self, holder: str, fields: Iterable[str]) -> None:
        for escalation in self._naming(holder, fields):
            self._settle(escalation)

    def _settle(self, escalation: str) -> None:
        settle_escalation(self._connection, escalation)


def gave_back_every_field(connection: sqlite3.Connection, escalation: str) -> bool:
    """Tell whether the holder of an escalation gave back each field that it holds (UC-19 E8.2).

    Args:
        connection: The connection to Annotation's own file, inside the subscriber's transaction.
        escalation: The escalation's identifier.

    Returns:
        True when no field is left that she did not give back. An assignment that holds no
        escalated field, such as a review batch, gives False.
    """
    # She may have given back the fields of two tracks before a match made them one animal, so the
    # comparison takes each field once.
    given_back = frozenset(
        str(field)
        for (field,) in connection.execute(
            "SELECT field FROM give_back WHERE escalation = ?", (escalation,)
        )
    )
    return bool(given_back) and given_back == escalated_fields(connection, escalation)


def settle_escalation(connection: sqlite3.Connection, escalation: str) -> None:
    """Derive the state of an escalation from the fields that its holder still has to deal with.

    An escalation closes once no field is left in it (UC-19 main.2, D-174), and its state follows
    the fields that its holder has neither escalated on, given back nor answered, since a state is
    derived and never set (D-235). It closes as Handed back when its holder gave back every field,
    and otherwise as Complete, the answer to the last field included (UC-19 E8.2). A closed
    escalation with a field left again stays closed, and its stamp only moves earlier, when a record
    that arrives late shows that its last field left sooner. A discard or a removal of her answers
    takes the answer's moment from the evidence, so a later escalation of that field would give a
    later moment, which the stamp ignores (D-167, D-521).

    Args:
        connection: The connection to Annotation's own file, inside the subscriber's transaction.
        escalation: The escalation's identifier.
    """
    if fields_left(connection, escalation):
        return
    # A field leaves the escalation at the first later escalation of its holder that names it, at
    # her give-back or at her counted answer, and the escalation closed when the last of its
    # fields left. A field that came back to its holder and went on again had left already, so a
    # later escalation of it moves nothing (UC-19 E3, Assignment.completedAt of the conceptual
    # model). The stamp of a give-back or of an escalation on is the trusted time of that act,
    # and the stamp of an answer is its arrival.
    first_moment_left: dict[str, str] = {}
    for field, moment in (
        *connection.execute(_LEFT_BY_HER_ACT, (escalation, escalation)),
        *connection.execute(_HER_ANSWERS, (escalation,)),
    ):
        first_moment_left[str(field)] = min(
            first_moment_left.get(str(field), str(moment)), str(moment)
        )
    handed_back = gave_back_every_field(connection, escalation)
    closed_at = None if handed_back else max(first_moment_left.values(), default=None)
    connection.execute(
        "UPDATE assignment SET state = ?, completed_at = CASE"
        " WHEN completed_at IS NULL OR completed_at > ? THEN ? ELSE completed_at END"
        " WHERE id = ? AND state IN (?, ?, ?)",
        (
            AssignmentState.HANDED_BACK.value if handed_back else AssignmentState.COMPLETE.value,
            closed_at,
            closed_at,
            escalation,
            *_WORKING,
            AssignmentState.COMPLETE.value,
        ),
    )


class GiveBackHandler:
    """Derives a give-back's row, and the state of the escalation it leaves, when it counts.

    A give-back counts when it arrives while its author's escalation, Issued or Being worked,
    still holds the field (UC-19 E8, E4). The first of two records that give one field back wins,
    and a give-back that arrives after the escalation closed, or after her escalation of the field
    on arrived, stays in the record file and changes no row (D-370). Her later escalation that
    still waits takes no field from the check, so her computer counts a give-back as every other
    one does (C52 of D-1079). The role matrix admits any specialist to write the type, so the
    handler checks the author against the escalation's holder.
    """

    def __init__(self, own: OwnFile) -> None:
        """Keep the module's own file, which the subscriber's transaction has open.

        Args:
            own: The module's own file.
        """
        self._connection = own.connection

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Keep the give-back once it arrives and counts, and derive the escalation's state.

        Args:
            record: The give-back's record; its verdict is None while it waits.
            arrival: The record's arrival key, or None while the record waits for its stamp.
        """
        if arrival is None or record.verdict is Verdict.NOT_COUNTED:
            return
        body = _read_give_back(record)
        if body is None:
            return
        counted_on, named_field = field_counted_on(self._connection, body.field)
        escalation, field = str(to_column(body.escalation)), str(counted_on)
        holds = any(
            holder == str(to_column(record.author)) and state in _WORKING
            for _, _, holder, state in held_fields(
                self._connection, escalation=escalation, field=field, arrived_only=True
            )
        )
        if not holds:
            return
        self._connection.execute(
            "INSERT OR IGNORE INTO give_back"
            " (id, given_back_at, reason, escalation, field, named_field)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (
                str(record.identifier),
                to_column(body.given_back_at),
                body.reason,
                escalation,
                field,
                to_column(named_field),
            ),
        )
        settle_escalation(self._connection, escalation)


class NoFirstVersion:
    """Changes no row for a record that supersedes nothing.

    The opening of an escalation always supersedes its issuing record, so a record of that type
    with no earlier record is not a version of any escalation. A new escalation is made only by
    an escalation's record, which the arrival check admits from experts alone, or a
    reassignment's record, which it admits from coordinators alone (D-190, D-370).
    """

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Leave every row as it is.

        Args:
            record: The record that supersedes nothing.
            arrival: The record's arrival key, which no row reads.
        """
        del record, arrival
