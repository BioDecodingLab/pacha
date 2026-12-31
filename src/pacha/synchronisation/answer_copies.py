"""The answer copy, which carries an earlier answer into the folder that its field's readers admit.

A restriction, a change of readers and a lift move the field's earlier answers to another folder
(UC-43 V7.4, UC-10 V7). A record file never changes once it is uploaded, so the coordinator's
computer writes a signed copy of each answer there instead (``answer_moves``). The copy carries
the answer's line exactly as its record file holds it and names the line by its fingerprint
(D-1092).

A person who reads only the new folder holds only the copy. Her computer must still reach the
state that every other computer reaches, and the arrival of an answer decides whether it counts:
an answer that arrived before its assignment was handed back counts, and a later one does not
(UC-02 E4.1). The copy therefore also states when the answer arrived, and the history lists the
answer at that place (D-694, D-1091). A late answer that a coordinator counted counts from the
arrival of her decision, which may stay in the earlier folder (CE-7). Its copy states that instant
too, and the history then lists the answer there, marked as counted by a decision. The following
rules make each answer count once, whichever of its files reached the computer, in any order (C52
of D-1079):

- While the computer holds the original, the original counts and every copy of it only holds a
  place that no module hears.
- Without the original, the copies that count give the answer with the earliest arrival, then the
  one with the lower line.
- A decision may reach the answer after its first copy left, and ``answer_moves`` then writes
  another copy that states the instant. Of the copies of one line, those that state an instant go
  before the others, and the last of them to arrive gives the instant.
- A record that holds the answer's identifier with another line is no original. Of the two, the
  one that arrived first counts, as on a computer that holds the original (UC-10 E17.2).
- A copy counts only from a coordinator, and only when its line matches the fingerprint that it
  names, so a copy that fails either check gives no answer (D-370).
"""

import json
import sqlite3
from typing import Final, Self

from pydantic import AwareDatetime, model_validator

from pacha.shared_kernel.files import to_column
from pacha.shared_kernel.frozen import FrozenModel
from pacha.shared_kernel.identifiers import RecordId
from pacha.shared_kernel.records import Record, decode_record, fingerprint_of
from pacha.shared_kernel.values import Fingerprint
from pacha.synchronisation.records import LATE_ACTS_DECISION, read_body
from pacha.synchronisation.restricted_fields import ANSWER

ANSWER_COPY: Final = "AnswerCopy"
"""The type of the record that carries one earlier answer to a restricted field."""


class AnswerCopyBody(FrozenModel):
    """The body of an answer copy: the answer that it names, and the line that proves it.

    Attributes:
        answer: The record identifier of the answer. A later version of an answer is a record of
            its own (D-580), so it takes a copy of its own.
        fingerprint: The SHA-256 of ``line`` (D-1092).
        line: The answer's line as its author's record file holds it, without the line end.
        arrived_at: When the answer's own file arrived, as the coordinator's computer holds it.
        counted_from: The instant from which a coordinator's decision counts the answer, or None
            for an answer that no decision counted (CE-7).
    """

    answer: RecordId
    fingerprint: Fingerprint
    line: str
    arrived_at: AwareDatetime
    counted_from: AwareDatetime | None = None

    @model_validator(mode="after")
    def _names_the_line_it_carries(self) -> Self:
        """Refuse a line that is not the answer that the copy names.

        The bus hands the carried record on without the arrival check of its type, so a line of
        any other type, such as a role grant, must never pass as an answer (D-370).

        Returns:
            The body, unchanged.

        Raises:
            ValueError: When the line gives another fingerprint, does not read as a record, or
                holds another record than the answer that the copy names.
        """
        if fingerprint_of(self.line.encode()) != self.fingerprint:
            message = "the carried line does not match the fingerprint that the copy names"
            raise ValueError(message)
        carried = self.carried()
        if (carried.type, carried.identifier) != (ANSWER, self.answer):
            message = "the carried line is not the answer that the copy names"
            raise ValueError(message)
        return self

    def carried(self) -> Record:
        """Read the carried answer from its line.

        Returns:
            The answer's record, without a verdict.
        """
        return decode_record(self.line.encode())


# The row leaves a vacated place at the answer's own arrival, under the copy's identifier, which
# the record table holds. The count of arrivals up to every later checkpoint then never falls, so
# each module that heard the answer replays (C52 of D-1079).
_FORGET_CARRIED: Final = "DELETE FROM carried_answer WHERE copy = ? RETURNING arrived_at"
_VACATE: Final = "INSERT INTO vacated_place (arrived_at, identifier) VALUES (?, ?)"
# A copy that states another instant moves the answer in the history, and a module that stopped
# before that instant would keep the answer from its earlier place too. Each earlier copy therefore
# leaves a vacant place at the answer's own arrival, which never lies after the place that the
# answer had, so every module that heard the answer replays (C52 of D-1079).
_VACATE_THE_OTHERS: Final = (
    "INSERT INTO vacated_place (arrived_at, identifier)"
    " SELECT arrived_at, copy FROM carried_answer WHERE identifier = ? AND copy <> ?"
)
_KEEP_CARRIED: Final = (
    "INSERT INTO carried_answer (copy, identifier, type, version, author, key, time,"
    " superseded_record, body, arrived_at, counted_from, line)"
    " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"
)
# A field enters the table only once a version of it arrived or was saved here, so an answer to a
# field that nobody ever changed costs one read and no write.
_NOTE_FIELD: Final = (
    "INSERT OR IGNORE INTO field_to_move (field)"
    " SELECT field FROM field_readers WHERE field = ? LIMIT 1"
)
_NOTE_EVERY_FIELD: Final = (
    "INSERT OR IGNORE INTO field_to_move (field) SELECT DISTINCT field FROM field_readers"
    " WHERE EXISTS (SELECT 1 FROM record WHERE type = ? AND arrived_at >= ?)"
)


def keep_answer_rows(connection: sqlite3.Connection, record: Record) -> None:
    """Keep what a record that arrived, or moved in the history, says about earlier answers.

    An answer copy keeps the row of the answer that it carries, and an answer to a field whose
    readers may have changed notes the field, so that the next exchange looks for the copies that
    it lacks. Any other record keeps nothing. A record of any type may take the count from a copy
    whose identifier it reuses, so the row that the former record kept leaves first: the answer
    must not count through a copy that no longer counts (UC-10 E17.2). The caller's transaction
    also writes the record's own row, so a power cut leaves both rows or neither (D-577).

    Args:
        connection: The connection of the module's own file, inside a transaction.
        record: The record that the history now holds.
    """
    left = connection.execute(_FORGET_CARRIED, (str(record.identifier),)).fetchall()
    connection.executemany(_VACATE, [(stamp, str(record.identifier)) for (stamp,) in left])
    if record.type == ANSWER:
        _note_field(connection, record)
    if record.type != ANSWER_COPY:
        return
    try:
        body = read_body(AnswerCopyBody, record)
    except ValueError:
        # The arrival check of acts refuses the copy for the same fault, so the copy gives no
        # answer and only its own refusal shows (UC-10 E13).
        return
    answer = body.carried()
    connection.execute(
        _KEEP_CARRIED,
        (
            str(record.identifier),
            str(answer.identifier),
            answer.type,
            answer.version,
            str(answer.author),
            answer.key,
            to_column(answer.time),
            None if answer.superseded_record is None else str(answer.superseded_record),
            # The body keeps the JSON of the answer's line, as the record table does (D-1092).
            json.dumps(answer.body, separators=(",", ":"), ensure_ascii=False),
            to_column(body.arrived_at),
            to_column(body.counted_from),
            body.fingerprint,
        ),
    )
    connection.execute(_VACATE_THE_OTHERS, (str(answer.identifier), str(record.identifier)))
    _note_field(connection, answer)


def note_fields_of_decisions(connection: sqlite3.Connection, since: str) -> None:
    """Note every field for the next exchange once a decision on late acts was judged.

    A decision gives an answer the instant that its copies state, or takes the instant away (CE-7).
    It may count another decision, so its own body does not tell whose copies lack the instant now.
    A copy that already states an instant keeps it, since no copy takes an earlier one back.
    Coordinators decide seldom, and a field without such a copy costs the exchange one look.

    Args:
        connection: The connection of the module's own file, inside a transaction.
        since: The arrival from which the arrival check judged the records, as the file holds it.
    """
    connection.execute(_NOTE_EVERY_FIELD, (LATE_ACTS_DECISION, since))


def _note_field(connection: sqlite3.Connection, answer: Record) -> None:
    connection.execute(_NOTE_FIELD, (str(answer.body.get("field")),))
