"""Notes the fields that a record took out of Final, with the authors to tell (D-943).

A late answer, a discard, a doubt, a version of the rule or the undoing of a merge may take a
field out of Final. The authors of the answers on it then check them again, so the Desktop shell
tells them. The shell asks when it handles the record, and on a computer that catches up Annotation
has by then handled every later record too, whose answers may have made the field Final again. The
judge of the fields therefore notes what the record itself did, and the note never changes: every
computer reads the same authors for the record (C52 of D-1079, D-1091).
"""

import json
import sqlite3
from collections.abc import Iterable
from typing import Final

from pacha.shared_kernel.enumerations import FieldState
from pacha.shared_kernel.identifiers import FieldOfASequenceId
from pacha.shared_kernel.records import Record

_FINAL_NOW: Final = (
    "SELECT id FROM field_of_a_sequence WHERE state = ? AND id IN (SELECT value FROM json_each(?))"
)
# An answer that a discard took out no longer counts, so its author has nothing to check again. An
# answer counts from its arrival, so one that waits on its author's computer adds nobody there.
_NOTE: Final = (
    "INSERT OR IGNORE INTO reopened_field (record, field_of_a_sequence, authors)"
    " SELECT ?, f.id, (SELECT json_group_array(DISTINCT r.classified_by)"
    "  FROM observation o JOIN answer r ON r.id = o.id"
    "  WHERE o.field_of_a_sequence = f.id AND r.counted = 1)"
    " FROM field_of_a_sequence f"
    " WHERE f.state <> ? AND f.id IN (SELECT value FROM json_each(?))"
)


class Reopenings:
    """Compares the state of the fields that a record touches before and after their judgement."""

    def __init__(self, connection: sqlite3.Connection) -> None:
        """Keep the connection to the module's own file, inside the subscriber's transaction.

        Args:
            connection: The connection to Annotation's own file.
        """
        self._connection = connection

    def final_among(self, fields: Iterable[FieldOfASequenceId]) -> frozenset[str]:
        """Name the fields that are Final now, which the judge reads before it judges them.

        Args:
            fields: The fields about to be judged.

        Returns:
            The identifier of each one that is Final.
        """
        named = json.dumps([str(field) for field in fields])
        found = self._connection.execute(_FINAL_NOW, (FieldState.FINAL.value, named))
        return frozenset(str(field) for (field,) in found)

    def note(self, were_final: frozenset[str], record: Record) -> None:
        """Note each field that was Final before a record and is not after it.

        A second handing of the record finds the notes already there (C52 of D-1079).

        Args:
            were_final: The fields that ``final_among`` named before the judgement.
            record: The record judged, which has arrived.
        """
        if were_final:
            self._connection.execute(
                _NOTE,
                (
                    str(record.identifier),
                    FieldState.FINAL.value,
                    json.dumps(sorted(were_final)),
                ),
            )
