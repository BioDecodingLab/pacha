"""The reads of Annotation's own file behind the conversation of a sequence (UC-45, D-1057).

A message lies on one row of a field of a sequence, and it names that row's observation field on
screen (D-276), so the conversation reads a field as a whole. An erased message keeps its row
without its text, which the screen shows as «mensaje eliminado» (D-957). The rows here hold every
message, counted or not, and each query chooses what it shows.
"""

import datetime as dt
import json
import sqlite3
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final

from pacha.annotation.domain import wording_from_json
from pacha.shared_kernel.dtos import MediaReference
from pacha.shared_kernel.enumerations import AnswerState, FieldReaders, FieldState, Role
from pacha.shared_kernel.identifiers import (
    MediaId,
    MessageId,
    ObservationFieldId,
    PersonId,
    SequenceId,
)

_MESSAGES: Final = (
    "SELECT m.id, m.sequence, f.field, o.name, m.author, m.author_role,"
    " m.written_at, m.text, m.erased, m.points_to, m.instant, m.addressed_to, m.counted,"
    " m.arrived, m.flagged_answer, m.escalation FROM message m"
    " JOIN field_of_a_sequence f ON f.id = m.field_of_a_sequence"
    " LEFT JOIN observation_field o ON o.id = f.field"
)
# The statements differ in their filters alone, and every value travels as a parameter.
_OF_SEQUENCE: Final = _MESSAGES + " WHERE m.sequence = ? ORDER BY m.written_at, m.id"
_OF_MESSAGE: Final = _MESSAGES + " WHERE m.id = ?"
_FIELDS_OF_SEQUENCE: Final = "SELECT DISTINCT field FROM field_of_a_sequence WHERE sequence = ?"
# Her flags count over every row of a field, since a field answered per animal has one row for
# each animal and the reply opens once every row she flagged is Final (D-717). A flag shows in a
# list only while its answer is Current and no removal or discard took it away (D-521).
_FLAGGED_FINAL: Final = (
    "SELECT o.sequence, f.field, of.name, of.readers, EXISTS (SELECT 1 FROM message m"
    " JOIN field_of_a_sequence about ON about.id = m.field_of_a_sequence"
    " WHERE about.sequence = o.sequence AND about.field = f.field AND m.counted = 1"
    " AND m.flagged_answer IS NULL AND m.escalation IS NULL)"
    " FROM answer a JOIN observation o ON o.id = a.id"
    " JOIN field_of_a_sequence f ON f.id = o.field_of_a_sequence"
    " LEFT JOIN observation_field of ON of.id = f.field"
    " WHERE a.classified_by = :annotator AND a.flagged = 1"
    " AND a.id NOT IN (SELECT answer FROM discard_discarded_answers)"
    " GROUP BY o.sequence, f.field"
    " HAVING MIN(f.state = :final) = 1 AND MAX(a.state = :current"
    " AND a.id NOT IN (SELECT removed FROM removal_record)) = 1"
)


def _identifier(text: object) -> uuid.UUID:
    return uuid.UUID(str(text))


def _person(text: object) -> PersonId:
    return PersonId(_identifier(text))


def _field_name(name: object) -> str | None:
    # A field whose record has not arrived has no name yet (D-1091).
    return None if name is None else wording_from_json(json.loads(str(name))).original


@dataclass(frozen=True, slots=True)
class MessageEntry:  # pylint: disable=too-many-instance-attributes  # One row of a message.
    """One message of a sequence as Annotation's file holds it.

    Attributes:
        message: The message.
        sequence: Its sequence.
        field: The observation field of the row on which it lies.
        field_name: The field's name; None while the field has not arrived.
        written_at: When she wrote it.
        author: Who wrote it.
        role: The role she wrote in.
        erased: A coordinator erased the text (D-957).
        text: Her words; None once a coordinator erased them.
        reference: The medium, and the moment of a clip, that it points to.
        addressed_to: The person it is for, or None.
        counted: The arrival check did not refuse it (D-370).
        waiting: Its record has not arrived yet, so it still waits to be sent (UC-45 E2).
        is_reply: It is no flag's doubt and no escalation's, so it answers a doubt.
    """

    message: MessageId
    sequence: SequenceId
    field: ObservationFieldId
    field_name: str | None
    written_at: dt.datetime
    author: PersonId
    role: Role
    erased: bool
    text: str | None
    reference: MediaReference | None
    addressed_to: PersonId | None
    counted: bool
    waiting: bool
    is_reply: bool

    @classmethod
    # pylint: disable-next=too-many-locals  # One name for each column of the statement.
    def read(cls, values: Sequence[object]) -> "MessageEntry":
        """Read one row of the statement that selects messages."""
        message, sequence, field, name, author, role, written, text, erased = values[:9]
        points_to, instant, addressed_to, counted, arrived, flagged, escalation = values[9:]
        is_erased = bool(erased)
        moment = None if instant is None else dt.timedelta(microseconds=int(str(instant)))
        return cls(
            message=MessageId(_identifier(message)),
            sequence=SequenceId(_identifier(sequence)),
            field=ObservationFieldId(_identifier(field)),
            field_name=_field_name(name),
            author=_person(author),
            role=Role(str(role)),
            written_at=dt.datetime.fromisoformat(str(written)),
            text=None if is_erased or text is None else str(text),
            erased=is_erased,
            reference=None
            if points_to is None
            else MediaReference(medium=MediaId(_identifier(points_to)), instant=moment),
            addressed_to=None if addressed_to is None else _person(addressed_to),
            counted=bool(counted),
            # An erased message has arrived, since only a connected computer erases (D-370).
            waiting=arrived is None and not is_erased,
            is_reply=flagged is None and escalation is None,
        )


@dataclass(frozen=True, slots=True)
class FlaggedField:
    """One field that an annotator flagged and that is Final on every row she flagged.

    Attributes:
        sequence: The sequence.
        field: The observation field.
        field_name: The field's name; None while the field has not arrived.
        readers: Who may read the field's values and messages (D-955).
        replied: The field holds a reply, which is a counted message that is no flag's doubt
            and no escalation's.
    """

    sequence: SequenceId
    field: ObservationFieldId
    field_name: str | None
    readers: FieldReaders
    replied: bool


class ConversationRows:
    """Reads the messages and fields of conversations from Annotation's own file (D-1057)."""

    def __init__(self, connection: sqlite3.Connection) -> None:
        """Keep the connection to Annotation's own file.

        Args:
            connection: The connection that the module's service reads through.
        """
        self._connection = connection

    def messages_of(self, sequence: SequenceId) -> list[MessageEntry]:
        """Read every message of a sequence, oldest first.

        Args:
            sequence: The sequence.

        Returns:
            The messages, counted or not, erased ones without their text.
        """
        rows = self._connection.execute(_OF_SEQUENCE, (str(sequence),))
        return [MessageEntry.read(row) for row in rows]

    def message(self, message: MessageId) -> MessageEntry | None:
        """Read one message.

        Args:
            message: The message.

        Returns:
            The message, or None when the file lacks it or lacks its row of the field.
        """
        row = self._connection.execute(_OF_MESSAGE, (str(message),)).fetchone()
        return None if row is None else MessageEntry.read(row)

    def fields_of(self, sequence: SequenceId) -> list[ObservationFieldId]:
        """Read the observation fields of a sequence, each once.

        Args:
            sequence: The sequence.

        Returns:
            The fields; a field answered per animal appears once.
        """
        rows = self._connection.execute(_FIELDS_OF_SEQUENCE, (str(sequence),))
        return [ObservationFieldId(_identifier(field)) for (field,) in rows]

    def flagged_final_fields(self, annotator: PersonId) -> list[FlaggedField]:
        """Read the fields that an annotator flagged and that are Final (UC-45 V3, E5).

        Args:
            annotator: The annotator.

        Returns:
            One entry for each sequence and field, with whether somebody replied.
        """
        parameters = {
            "annotator": str(annotator),
            "final": FieldState.FINAL.value,
            "current": AnswerState.CURRENT.value,
        }
        return [
            FlaggedField(
                sequence=SequenceId(_identifier(sequence)),
                field=ObservationFieldId(_identifier(field)),
                field_name=_field_name(name),
                readers=FieldReaders.EVERY_MEMBER
                if readers is None
                else FieldReaders(str(readers)),
                replied=bool(replied),
            )
            for sequence, field, name, readers, replied in self._connection.execute(
                _FLAGGED_FINAL, parameters
            )
        ]
