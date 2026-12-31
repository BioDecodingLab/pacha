"""What the record of a field of a sequence says, and the identifier that every computer gives it.

Two annotators may answer one animal on two computers before an exchange, and each of them then
creates the animal's species field. The field's identifier therefore derives from what the field
covers, and both records name one field: two fields of a sequence never share sequence, field and
track (I-24). Each record keeps an identifier of its own, because a record whose identifier
another record used with other content counts once and reaches the coordinators as a reused
identifier (UC-10 E17.2, D-583).
"""

import json
import sqlite3
import uuid
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Final

from pydantic import BaseModel, ConfigDict, ValidationError

from pacha.shared_kernel.enumerations import FieldState, ReviewReason
from pacha.shared_kernel.identifiers import (
    FieldOfASequenceId,
    ObservationFieldId,
    SequenceId,
    TrackId,
)
from pacha.shared_kernel.records import Record
from pacha.shared_kernel.views import field_of_the_animal

_ARRIVE_BY_ANSWER: Final = (
    "UPDATE field_of_a_sequence SET arrived_at = ("
    " SELECT MIN(o.arrived_at) FROM observation o JOIN answer a ON a.id = o.id"
    " WHERE o.sequence = field_of_a_sequence.sequence"
    "  AND COALESCE(o.named_field, o.field_of_a_sequence) = :field AND a.counted = 1)"
    " WHERE id = :field AND refused = 1 AND arrived_at IS NULL"
)


@dataclass(frozen=True, slots=True)
class _NamesAField:
    """A table whose rows name a field of a sequence.

    Attributes:
        table: The table.
        column: The column that tells the field on which a row counts.
        only: The condition of the rows that follow a match, for a table that also holds others.
    """

    table: str
    column: str = "field_of_a_sequence"
    only: str = "1 = 1"


# When a field's track joins another track of the same animal, the rows that name the field count
# on the field of the track that stays. The match moves the rows already there, and the handler of
# a later record asks ``field_counted_on`` before it writes its row. The column ``named_field`` of
# each table keeps the field that the record names while the row counts on another, so the row goes
# back when the tracks part (UC-37 main.1, D-1114).
_NAMING_A_FIELD: Final = (
    _NamesAField("audit_disagreement"),
    _NamesAField("escalation_escalated_fields"),
    _NamesAField("give_back", "field"),
    _NamesAField("held_field"),
    _NamesAField("message"),
    _NamesAField("observation"),
    # A record of its own raised these two. The judge derives every other entry again from the
    # answers that it finds on each field (D-265), and a draw of the random check that moved would
    # stand beside the field's own (``ReviewQueue``).
    _NamesAField(
        "review_queue_entry",
        only=f"reason IN ('{ReviewReason.DOUBTED_IN_AN_ANALYSIS.value}',"
        f" '{ReviewReason.DISAGREEMENT_OF_THE_AUDIT.value}')",
    ),
    _NamesAField("shown_field"),
)
# An escalation may name the fields of two animals that a match makes one, and it holds the animal's
# field once. The row that names the animal's own field lies there, or else the row that names the
# lowest identifier, so every computer keeps the same rows whichever track joined first. OR IGNORE
# leaves the other rows on the fields that they name, and ``on_no_joined_track`` keeps them out of
# the reads.
_GIVE_THE_PLACE_TO_THE_LOWEST: Final = (
    "UPDATE escalation_escalated_fields AS later"
    " SET field_of_a_sequence = named_field, named_field = NULL"
    " WHERE field_of_a_sequence = :counted_on AND named_field > :named"
    " AND EXISTS (SELECT 1 FROM escalation_escalated_fields lowest"
    "  WHERE lowest.escalation = later.escalation AND lowest.field_of_a_sequence = :named)"
)
_COUNT_ELSEWHERE: Final = tuple(
    f"UPDATE OR IGNORE {each.table}"  # noqa: S608  # nosec B608  # The names come from the tuple.
    f" SET named_field = {each.column}, {each.column} = :counted_on"
    f" WHERE {each.column} = :named AND {each.only}"
    for each in _NAMING_A_FIELD
)
_COUNT_ON_THE_NAMED: Final = tuple(
    f"UPDATE {each.table}"  # noqa: S608  # nosec B608  # The names come from the tuple.
    f" SET {each.column} = named_field, named_field = NULL WHERE named_field = :named"
    for each in _NAMING_A_FIELD
)


def joined_no_other(row: str) -> str:
    """Write the SQL condition that leaves out the fields of a track that joined another.

    No answer lies on such a field, so its row stays Unannotated for good. A read that counted
    the row would never show the field as Done (UC-37 main.1, D-1114). The condition keeps the
    row of a whole sequence, which has no track, and the rows of an animal that a person removed.

    Args:
        row: The name that the statement gives to its row of ``field_of_a_sequence``.

    Returns:
        The condition, which takes no parameter.
    """
    return (
        "NOT EXISTS"  # noqa: S608  # nosec B608  # The name of a row in a fixed statement.
        " (SELECT 1 FROM removal_record r"
        f" WHERE r.counts_on IS NOT NULL AND r.removed = {row}.track)"
    )


def on_no_joined_track(field: str) -> str:
    """Write the SQL condition that leaves out a row that lies on the field of a joined track.

    Such a row asks nobody for anything: its escalation holds the animal's field by another row.

    Args:
        field: The column of the statement that names the field on which the row lies.

    Returns:
        The condition, which takes no parameter. A field that has no row yet passes it.
    """
    return (
        "NOT EXISTS (SELECT 1"  # noqa: S608  # nosec B608  # The name of a column.
        " FROM field_of_a_sequence left_on"
        f" WHERE left_on.id = {field} AND NOT {joined_no_other('left_on')})"
    )


_COUNTED_ON: Final = (
    "SELECT value,"  # noqa: S608  # nosec B608  # Fixed text, no value.
    f" {field_of_the_animal('value')} FROM json_each(?)"
)


def fields_counted_on(
    connection: sqlite3.Connection, fields: Iterable[FieldOfASequenceId]
) -> dict[FieldOfASequenceId, FieldOfASequenceId]:
    """Give, for each field of a joined track, the animal's field on which its rows count.

    Args:
        connection: The connection to Annotation's own file.
        fields: The fields to look up.

    Returns:
        One entry for each field whose track joined another. The other fields have none, and
        neither does a field without a row, whose rows count on it until its record arrives.
    """
    named = json.dumps([str(field) for field in fields])
    return {
        FieldOfASequenceId(uuid.UUID(str(joined))): FieldOfASequenceId(uuid.UUID(str(stays)))
        for joined, stays in connection.execute(_COUNTED_ON, (named,))
        if joined != stays
    }


def field_counted_on(
    connection: sqlite3.Connection, named: FieldOfASequenceId
) -> tuple[FieldOfASequenceId, FieldOfASequenceId | None]:
    """Give the field on which a record counts, in the form that a table's two columns keep.

    Args:
        connection: The connection to Annotation's own file.
        named: The field that the record names.

    Returns:
        The field on which the record counts, then the field that it names when the two differ,
        or None when the record counts on the field that it names.
    """
    counted_on = fields_counted_on(connection, [named]).get(named)
    return (named, None) if counted_on is None else (counted_on, named)


def count_rows_elsewhere(
    connection: sqlite3.Connection, named: FieldOfASequenceId, counted_on: FieldOfASequenceId
) -> bool:
    """Let the rows that name a field count on the field of the track that its track joined.

    Args:
        connection: The connection to Annotation's own file, inside the subscriber's transaction.
        named: The field that the rows name.
        counted_on: The field on which they count from now on.

    Returns:
        Whether any row moved.
    """
    fields = {"named": str(named), "counted_on": str(counted_on)}
    connection.execute(_GIVE_THE_PLACE_TO_THE_LOWEST, fields)
    return sum(connection.execute(each, fields).rowcount for each in _COUNT_ELSEWHERE) > 0


def count_rows_where_named(connection: sqlite3.Connection, named: FieldOfASequenceId) -> None:
    """Let the rows that name a field count on it again, once its track parted from the animal.

    Args:
        connection: The connection to Annotation's own file, inside the subscriber's transaction.
        named: The field that the rows name.
    """
    for each in _COUNT_ON_THE_NAMED:
        connection.execute(each, {"named": str(named)})


def field_identifier(
    sequence: SequenceId, field: ObservationFieldId, track: TrackId | None
) -> FieldOfASequenceId:
    """Derive the identifier of a field of a sequence, the same on every computer (D-1114).

    The text that the function hashes never changes: another text would part each field from the
    answers that already name it.

    Args:
        sequence: The sequence.
        field: The observation field.
        track: The track that the field covers, or None for a field of the whole sequence.

    Returns:
        The identifier, a UUID version 5 of the three parts.
    """
    covered = "the whole sequence" if track is None else f"track {track}"
    return FieldOfASequenceId(uuid.uuid5(sequence, f"annotation: field {field} of {covered}"))


class SequenceFieldBody(BaseModel):
    """The keys of the record's body, as FieldOfASequence.body writes them."""

    model_config = ConfigDict(strict=True, frozen=True, extra="ignore")

    sequence: SequenceId
    field: ObservationFieldId
    track: TrackId | None

    @property
    def identifier(self) -> FieldOfASequenceId:
        """The identifier of the field that the record creates, which is never the record's own."""
        return field_identifier(self.sequence, self.field, self.track)


def read_sequence_field(record: Record) -> SequenceFieldBody | None:
    """Read the body of the record of a field of a sequence.

    Args:
        record: The record.

    Returns:
        What the record says, or None when its body lacks a key, and then it changes no row.
    """
    # Strict JSON reading takes an identifier from its text, as the body wrote it.
    try:
        return SequenceFieldBody.model_validate_json(json.dumps(record.body))
    except ValidationError:
        return None


def insert_field_row(
    connection: sqlite3.Connection,
    identifier: FieldOfASequenceId,
    covers: tuple[SequenceId, ObservationFieldId, TrackId | None],
    shown_by: str,
    *,
    refused: bool = False,
) -> bool:
    """Keep the row of a field of a sequence once, Unannotated until an answer on it counts.

    Args:
        connection: The connection to Annotation's own file, inside the subscriber's transaction.
        identifier: The field's identifier.
        covers: The sequence, the observation field and the track that the field covers.
        shown_by: The people who showed the field, as its column keeps them.
        refused: Whether no record that counts made the field, so the next answer still has to:
            its record was refused, or a match alone made it.

    Returns:
        Whether the call made the row, which no earlier one had made.
    """
    sequence, field, track = covers
    made = connection.execute(
        "INSERT OR IGNORE INTO field_of_a_sequence (id, state, final_kind, final_number,"
        " lead, answers_still_needed, needs_another_expert, final_under_waiver,"
        " names_sensitive_species, disputed_blank, refused, sequence, shown_by, field, track)"
        " VALUES (?, ?, NULL, NULL, 0.0, 0, 0, 0, 0, 0, ?, ?, ?, ?, ?)",
        (
            str(identifier),
            FieldState.UNANNOTATED.value,
            int(refused),
            str(sequence),
            shown_by,
            str(field),
            None if track is None else str(track),
        ),
    )
    return made.rowcount > 0


def let_answer_bring_refused_field(
    connection: sqlite3.Connection, field: FieldOfASequenceId
) -> None:
    """Give a field with a refused record the arrival of the first counted answer that names it.

    A late file may refuse the act that created a field after other people answered it (D-370).
    Their answers count on every computer, so the field stays in the work of the sequence: an
    expert can still review it, and the sequence stays incomplete while the field is Open. An
    answer that a match moved here names another field, and it brings only that one (UC-37). The
    function changes nothing while no answer counts, or once a record of the field gave its
    arrival. The handlers of the field's record and of an answer both call the function, since
    the records of one file come in no fixed order (D-1091).

    Args:
        connection: The connection to Annotation's own file, inside the subscriber's transaction.
        field: The field of a sequence.
    """
    connection.execute(_ARRIVE_BY_ANSWER, {"field": str(field)})
