"""What a field that a coordinator restricts changes for those who were answering it.

A coordinator may restrict a field while people answer it (UC-43 V5). An answer that was still in
an outbox then arrives after the restriction, stays in the history and does not count (UC-02 E15,
D-955). That rule reads the readers that the field had when the answer arrived, so every computer
judges alike, whatever it received first (D-370, D-1091). The annotator who still holds the batch
also learns that it no longer asks her the field, and PACHA shows her no value of it (UC-02
E15.1).
"""

import datetime as dt
import sqlite3
import uuid
from typing import Final

from pacha.annotation.answering import COUNT_COLUMN
from pacha.annotation.ports import RolesOnArrival
from pacha.shared_kernel.dtos import RaisedCount, TrackView
from pacha.shared_kernel.enumerations import FieldReaders, NotCountedReason, Role
from pacha.shared_kernel.field_reading import may_answer
from pacha.shared_kernel.files import to_column
from pacha.shared_kernel.given_answers import COUNTS_ONCE_FINAL
from pacha.shared_kernel.identifiers import (
    BatchId,
    FieldOfASequenceId,
    ObservationFieldId,
    OrganisationId,
    PersonId,
    RecordId,
)
from pacha.shared_kernel.values import ArrivalKey

# The roles that may still answer a restricted field (D-955).
_ADMITTABLE: Final = (Role.COORDINATOR, Role.EXPERT, Role.SPECIALIST)

# An answer that a coordinator counted again stays as the coordinator decided (CE-7, D-900).
_COUNTED_ANSWERS: Final = (
    "SELECT a.id, a.classified_by,"  # noqa: S608  # nosec B608  # Fixed text, no value.
    " o.arrived_at, f.field, d.organisation FROM observation o"
    " JOIN answer a ON a.id = o.id"
    " JOIN field_of_a_sequence f ON f.id = o.field_of_a_sequence"
    " JOIN observation_field d ON d.id = f.field"
    f" WHERE o.field_of_a_sequence = ? AND {COUNTS_ONCE_FINAL.format(answer='a')}"
    " AND a.counted_later_at IS NULL"
)

# The last version of the field that counts and arrived before the answer, in the order that
# every computer shares (D-694).
_READERS_AT: Final = (
    "SELECT json_extract(body, '$.readers') FROM field_version WHERE entity = ? AND counts = 1"
    " AND record_type = 'ObservationField' AND arrived_stamp IS NOT NULL"
    " AND (arrived_stamp, id) < (?, ?) ORDER BY arrived_stamp DESC, id DESC LIMIT 1"
)

# Each field that the batch's record names, with each version of it that counts and arrived, in
# the order that every computer shares (D-694). The rows of the fields that the batch still asks
# would leave out the restricted one, since a restriction ends the field for open batches. The
# version that deletes a field names no readers.
_NAMED_VERSIONS: Final = (
    "SELECT named.value, v.arrived_stamp, json_extract(v.body, '$.readers')"
    " FROM annotation_batch b, json_each(b.recorded_fields) named"
    " JOIN field_version v ON v.entity = named.value AND v.counts = 1"
    " AND v.record_type = 'ObservationField' AND v.arrived_stamp IS NOT NULL"
    " WHERE b.id = ? AND json_extract(v.body, '$.readers') IS NOT NULL"
    " ORDER BY v.arrived_stamp, v.id"
)

# Each field with its readers now and with each of its values, or one row without a value.
_READERS_AND_VALUES: Final = (
    "SELECT f.id, f.readers, v.id FROM observation_field f"
    " LEFT JOIN field_value v ON v.field = f.id"
)

# The number field that holds the count of a species (D-083).
_COUNT_FIELDS: Final = "SELECT id FROM observation_field WHERE camtrap_column = ?"


def lost_a_field_at(
    connection: sqlite3.Connection,
    batch: BatchId,
    roles: frozenset[Role],
    since: dt.datetime,
) -> dt.datetime | None:
    """Give when a field of the batch last became restricted from a person (UC-02 E15).

    A field that was restricted from her before her assignment is none that she lost, and neither
    is one whose restriction was lifted again.

    Args:
        connection: The connection to Annotation's own file.
        batch: The annotation batch; a review batch names no field, so it gives None.
        roles: The roles that she holds now.
        since: When her assignment was issued.

    Returns:
        The arrival of the version that last took from her a field that she could answer then, or
        None when she lost none.
    """
    could_then: dict[str, bool] = {}
    lost: dict[str, dt.datetime] = {}
    for field, stamp, readers in connection.execute(_NAMED_VERSIONS, (str(batch),)):
        arrived = dt.datetime.fromisoformat(str(stamp))
        admitted = may_answer(FieldReaders(str(readers)), roles)
        if arrived <= since:
            could_then[str(field)] = admitted
        elif admitted:
            lost.pop(str(field), None)
        else:
            lost.setdefault(str(field), arrived)
    # A field without a version before her assignment was open to every member then.
    return max((at for field, at in lost.items() if could_then.get(field, True)), default=None)


def without_restricted_answers(
    connection: sqlite3.Connection, tracks: tuple[TrackView, ...], roles: frozenset[Role]
) -> tuple[TrackView, ...]:
    """Leave out of the tracks each value of a field restricted from a person (UC-02 E15.1).

    Args:
        connection: The connection to Annotation's own file.
        tracks: The tracks as the screen would show them, with her answers on them.
        roles: The roles that she holds now.

    Returns:
        The tracks without her answers and behaviour spans on such a field.
    """
    fields, values = _restricted_from(connection, roles)
    return tuple(
        track.model_copy(
            update={
                "field_answers": tuple(a for a in track.field_answers if a.field not in fields),
                "behaviour_spans": tuple(
                    s for s in track.behaviour_spans if s.behaviour not in values
                ),
            }
        )
        for track in tracks
    )


def without_restricted_counts(
    connection: sqlite3.Connection, raised: tuple[RaisedCount, ...], roles: frozenset[Role]
) -> tuple[RaisedCount, ...]:
    """Leave out the raised counts that show a value of a restricted field (UC-02 E15.1).

    A raised count names a species and holds a value of the count field, so she reads it only
    while she may answer both fields.

    Args:
        connection: The connection to Annotation's own file.
        raised: The raised counts of her kept work.
        roles: The roles that she holds now.

    Returns:
        The raised counts that she may still read.
    """
    fields, values = _restricted_from(connection, roles)
    counts = {
        ObservationFieldId(uuid.UUID(str(field)))
        for (field,) in connection.execute(_COUNT_FIELDS, (COUNT_COLUMN,))
    }
    if counts & fields:
        return ()
    return tuple(one for one in raised if one.species not in values)


def _restricted_from(
    connection: sqlite3.Connection, roles: frozenset[Role]
) -> tuple[set[ObservationFieldId], set[str]]:
    """Give the fields that a person with these roles may not answer, and their values."""
    fields: set[ObservationFieldId] = set()
    values: set[str] = set()
    for field, readers, value in connection.execute(_READERS_AND_VALUES):
        if not may_answer(FieldReaders(str(readers)), roles):
            fields.add(ObservationFieldId(uuid.UUID(str(field))))
            if value is not None:
                values.add(str(value))
    return fields, values


def refuse_restricted_answers(
    connection: sqlite3.Connection, people: RolesOnArrival | None, field: FieldOfASequenceId
) -> None:
    """Stop counting each answer that arrived once its field was restricted from its author.

    The handlers of an answer and of the field's record both call the function before anything
    else acts on the answer, since the records of one file come in no fixed order (D-1091). It
    changes nothing for a field that every member reads.

    Args:
        connection: The connection to Annotation's own file, inside the subscriber's transaction.
        people: Reads who held a role when a record arrived; None judges no restriction, since
            nothing then shows that the author lacks the right.
        field: The field of a sequence.
    """
    if people is None:
        return
    for answer, author, arrived, observation_field, organisation in connection.execute(
        _COUNTED_ANSWERS, (str(field),)
    ).fetchall():
        found = connection.execute(_READERS_AT, (observation_field, arrived, answer)).fetchone()
        if found is None or found[0] is None:
            continue
        readers = FieldReaders(found[0])
        if readers is FieldReaders.EVERY_MEMBER:
            continue
        key = ArrivalKey(dt.datetime.fromisoformat(str(arrived)), RecordId(uuid.UUID(str(answer))))
        person = PersonId(uuid.UUID(str(author)))
        held = {
            role
            for role in _ADMITTABLE
            if person
            in people.with_role_on_arrival(OrganisationId(uuid.UUID(str(organisation))), role, key)
        }
        if not may_answer(readers, held):
            connection.execute(
                "UPDATE answer SET counted = 0, not_counted_reason = ?, stopped_by_species = NULL"
                " WHERE id = ?",
                (to_column(NotCountedReason.ROLE_OR_ACCESS_ENDED), str(answer)),
            )


def reaction_judging_restrictions(handler: object) -> str:
    """Name the reaction of a handler that judges restrictions (C52 of D-1079).

    The name joins the rule to the handler's class, so a file kept before the handler judged the
    rule replays once and judges every earlier answer.

    Args:
        handler: The handler that calls ``refuse_restricted_answers``.

    Returns:
        The reaction's name.
    """
    kind, rule = type(handler), refuse_restricted_answers
    return f"{kind.__module__}.{kind.__qualname__} judging {rule.__module__}.{rule.__qualname__}"
