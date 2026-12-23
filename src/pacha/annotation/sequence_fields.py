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
from typing import Final

from pydantic import BaseModel, ConfigDict, ValidationError

from pacha.shared_kernel.identifiers import (
    FieldOfASequenceId,
    ObservationFieldId,
    SequenceId,
    TrackId,
)
from pacha.shared_kernel.records import Record

_ARRIVE_BY_ANSWER: Final = (
    "UPDATE field_of_a_sequence SET arrived_at = ("
    " SELECT MIN(o.arrived_at) FROM observation o JOIN answer a ON a.id = o.id"
    " WHERE o.field_of_a_sequence = :field AND a.counted = 1)"
    " WHERE id = :field AND refused = 1 AND arrived_at IS NULL"
)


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


def let_answer_bring_refused_field(
    connection: sqlite3.Connection, field: FieldOfASequenceId
) -> None:
    """Give a field with a refused record the arrival of the first answer that counts on it.

    A late file may refuse the act that created a field after other people answered it (D-370).
    Their answers count on every computer, so the field stays in the work of the sequence: an
    expert can still review it, and the sequence stays incomplete while the field is Open. The
    function changes nothing while no answer counts, or once a record of the field gave its
    arrival. The handlers of the field's record and of an answer both call the function, since
    the records of one file come in no fixed order (D-1091).

    Args:
        connection: The connection to Annotation's own file, inside the subscriber's transaction.
        field: The field of a sequence.
    """
    connection.execute(_ARRIVE_BY_ANSWER, {"field": str(field)})
