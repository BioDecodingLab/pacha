"""Rows that a scene writes by hand and that a replay writes again (C52 of D-1079, D-370).

A scene often writes a row that the record of an act outside the test would give. The subscriber
clears the derived rows before a replay, and no record of the test gives such a row again. Such
rows stand for records that arrived before every record of the test, so the test's history writes
them again when a subscriber starts over.
"""

from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from typing import Self

from pacha.shared_kernel.files import ColumnValue, OwnFile


class RowsByHand:
    """Writes the rows of a scene into a module's file, and writes them again at a replay."""

    def __init__(self, own: OwnFile) -> None:
        """Keep the module's file; no row is written yet.

        Args:
            own: The module's own file, open for writing.
        """
        self._own = own
        self._statements: list[tuple[str, tuple[ColumnValue, ...]]] = []

    @contextmanager
    def writing(self) -> Iterator[Self]:
        """Open one transaction for the rows of a scene.

        Yields:
            These rows, whose ``execute`` writes each one.
        """
        with self._own.transaction():
            yield self

    def execute(self, statement: str, parameters: Sequence[ColumnValue] = ()) -> None:
        """Write a row now, and remember the statement for a replay.

        Args:
            statement: An INSERT or UPDATE statement over the module's tables.
            parameters: Its parameters.
        """
        self._own.connection.execute(statement, parameters)
        self._statements.append((statement, tuple(parameters)))

    def write_again(self) -> None:
        """Write every row again, in order, once the subscriber cleared the module's file.

        Another module that reads the same history from its first record clears nothing here. The
        clearing takes the checkpoint of this file with it, so a checkpoint that stands tells
        that this module's rows do too. A table that the subscriber does not clear still holds
        its rows, so an INSERT leaves a row that exists as it is.
        """
        with self._own.transaction() as connection:
            if connection.execute("SELECT 1 FROM subscriber_checkpoint").fetchone():
                return
            for statement, parameters in self._statements:
                again = statement.replace("INSERT INTO", "INSERT OR IGNORE INTO", 1)
                connection.execute(again, parameters)
