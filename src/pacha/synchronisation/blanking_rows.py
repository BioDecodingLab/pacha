"""The rows that say which records an act names, and which files hold a record blanked or again.

``ExchangeStore`` keeps these rows inside the transaction that stores each record, so the
blanking of a season's records reads three short tables and never the whole table of records.
``blankings`` decides which of the named records lose their body (D-953, D-957).

The record table names one file for each record. When another accepted file holds the record too,
``resent_record`` names that file, whatever text lies there under the identifier (UC-10 E17). An
act on the record therefore finds the text in every file. No row there keeps the text itself, only
the values that decide whether the act takes it (D-1114, the ruling of 25 December 2026).
"""

import json
import sqlite3
import uuid
from collections.abc import Collection
from dataclasses import dataclass
from typing import Final

from pacha.shared_kernel.identifiers import RecordId
from pacha.shared_kernel.records import Record
from pacha.shared_kernel.values import Fingerprint
from pacha.synchronisation.records import MESSAGE_ERASURE, RECORD_BLANKING
from pacha.synchronisation.restricted_fields import ANSWER

_KEEP_TARGET: Final = "INSERT OR IGNORE INTO blanking (act, target) VALUES (?, ?)"
_KEEP_BLANKED: Final = "INSERT OR IGNORE INTO blanked_record (line, file) VALUES (?, ?)"
_KEEP_RESENT: Final = (
    "INSERT OR IGNORE INTO resent_record (line, file, identifier, type, superseded_record, field)"
    " VALUES (?, ?, ?, ?, ?, ?)"
)
_FORGET_RESENT: Final = "DELETE FROM resent_record WHERE line = ? AND file = ?"
# A file has one row for each path where the store holds its bytes, so DISTINCT takes it once.
_RESENT: Final = (
    "SELECT DISTINCT again.identifier, again.type, again.superseded_record, again.field,"
    " again.file, received_file.folder FROM resent_record AS again"
    " JOIN received_file ON received_file.fingerprint = again.file"
    " WHERE again.identifier IN (SELECT value FROM json_each(?1))"
    " OR again.superseded_record IN (SELECT value FROM json_each(?1))"
    " ORDER BY again.file, again.identifier"
)


@dataclass(frozen=True, slots=True)
class ResentRecord:
    """A record with a text in an accepted file beside the one that brought it first.

    Attributes:
        identifier: The record's identifier.
        type: The record's type.
        superseded_record: The record that it replaces, or None for a first version.
        field: The field that an answer names, or None for a record that names none.
        file: The fingerprint of the file that holds the record again.
        folder: The folder of that file.
    """

    identifier: RecordId
    type: str
    superseded_record: RecordId | None
    field: str | None
    file: Fingerprint
    folder: str


def targets_of(act: Record) -> list[str]:
    """List the records that an act names.

    Args:
        act: Any record.

    Returns:
        The identifiers as the act's body writes them, none for a record that blanks nothing.
    """
    if act.type == ANSWER and act.body.get("blanked") is True:
        named = [act.body.get("answer")]
    elif act.type == MESSAGE_ERASURE:
        named = [act.body.get("message")]
    elif act.type == RECORD_BLANKING:
        listed = act.body.get("records")
        named = list(listed) if isinstance(listed, list) else []
    else:
        named = []
    return [target for target in named if isinstance(target, str)]


def keep_blanking_rows(connection: sqlite3.Connection, act: Record) -> None:
    """Keep which records an act names, whether the act counts yet or not.

    Args:
        connection: The module's own file, inside an open transaction.
        act: Any record; one that blanks nothing leaves no row.
    """
    connection.executemany(
        _KEEP_TARGET, [(str(act.identifier), target) for target in targets_of(act)]
    )


def keep_blanked_row(connection: sqlite3.Connection, line: Fingerprint, file: Fingerprint) -> None:
    """Keep that a file's copy of a record holds no body, which takes it out of the history.

    Args:
        connection: The module's own file, inside an open transaction.
        line: The fingerprint that the author signed for the record's line.
        file: The fingerprint of the file.
    """
    connection.execute(_KEEP_BLANKED, (line, file))


def keep_resent_row(
    connection: sqlite3.Connection, record: Record, line: Fingerprint, file: Fingerprint
) -> None:
    """Keep that an accepted file holds a record that another file holds too (UC-10 E17).

    Args:
        connection: The module's own file, inside an open transaction.
        record: The record as the file holds it. A record that arrived without its body leaves no
            row, since no act has a text to take there. An act that blanks an answer leaves none
            either, since the act holds no text and must keep its body.
        line: The fingerprint that the author signed for the record's line.
        file: The fingerprint of the file.
    """
    if not record.body or record.body.get("blanked") is not None:
        return
    superseded, field = record.superseded_record, record.body.get("field")
    connection.execute(
        _KEEP_RESENT,
        (
            line,
            file,
            str(record.identifier),
            record.type,
            None if superseded is None else str(superseded),
            field if isinstance(field, str) else None,
        ),
    )


def forget_resent_row(connection: sqlite3.Connection, line: Fingerprint, file: Fingerprint) -> None:
    """Forget that a file holds a record again, once the text left the file.

    Args:
        connection: The module's own file, inside an open transaction.
        line: The fingerprint that the author signed for the record's line.
        file: The fingerprint of the file.
    """
    connection.execute(_FORGET_RESENT, (line, file))


def resent_records_of(
    connection: sqlite3.Connection, identifiers: Collection[RecordId]
) -> list[ResentRecord]:
    """List each file that holds a text of some records, or of their later versions, again.

    Args:
        connection: The module's own file.
        identifiers: The records that some acts name.

    Returns:
        One entry for each record and file, ordered by file.
    """
    named = json.dumps(sorted(str(identifier) for identifier in identifiers))
    return [
        ResentRecord(
            identifier=RecordId(uuid.UUID(str(identifier))),
            type=str(kind),
            superseded_record=None if superseded is None else RecordId(uuid.UUID(str(superseded))),
            field=None if field is None else str(field),
            file=Fingerprint(str(file)),
            folder=str(folder),
        )
        for identifier, kind, superseded, field, file, folder in connection.execute(
            _RESENT, (named,)
        )
    ]
