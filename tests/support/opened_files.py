"""The modules' files that the sessions over copied tables open during a test."""

import sqlite3
from typing import Any

import pytest
from sqlcipher3 import dbapi2 as sqlcipher

from pacha.shared_kernel import copied_tables
from pacha.shared_kernel.own_lock import open_file


class OpenedFiles:
    """Every connection that a session opened, so that a test finds the one that nobody closed.

    Windows refuses to delete a file that a connection holds, and Linux deletes it, so a count of
    the connections shows a forgotten session on every system.

    Attributes:
        connections: The connections, in the order of their opening.
    """

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Keep each connection that a session opens from now on.

        Args:
            monkeypatch: Restores the real opening after the test.
        """
        self.connections: list[sqlite3.Connection] = []
        monkeypatch.setattr(copied_tables, "open_file", self._opening)

    def _opening(self, *args: Any, **kwargs: Any) -> sqlite3.Connection:  # noqa: ANN401  # It passes all on.
        connection = open_file(*args, **kwargs)
        self.connections.append(connection)
        return connection

    def still_open(self) -> int:
        """Count the connections that nobody closed yet.

        Returns:
            How many connections still answer a statement.
        """
        return sum(1 for connection in self.connections if _answers(connection))


def _answers(connection: sqlite3.Connection) -> bool:
    try:
        connection.execute("SELECT 1")
    except sqlcipher.ProgrammingError as refusal:
        # SQLite refuses a statement from a foreign thread with the same error, and that
        # connection is still open.
        return "closed" not in str(refusal)
    return True
