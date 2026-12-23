"""The rows that say which records an act names, and which records this computer holds blanked.

``ExchangeStore`` keeps these rows inside the transaction that stores each record, so the
blanking of a season's records reads two short tables and never the whole table of records.
``blankings`` decides which of the named records lose their body (D-953, D-957).
"""

import sqlite3
from typing import Final

from pacha.shared_kernel.records import Record
from pacha.shared_kernel.values import Fingerprint
from pacha.synchronisation.records import MESSAGE_ERASURE, RECORD_BLANKING
from pacha.synchronisation.restricted_fields import ANSWER

_KEEP_TARGET: Final = "INSERT OR IGNORE INTO blanking (act, target) VALUES (?, ?)"
_KEEP_BLANKED: Final = "INSERT OR IGNORE INTO blanked_record (line, file) VALUES (?, ?)"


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
