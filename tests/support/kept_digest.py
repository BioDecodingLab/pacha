"""The digest of a module's file that a test world keeps until the file changes.

A Then step of UC-41 reads the digest twice, and one digest of a season of 16,412 files takes
about 1 s. SQLite counts the changes of a file itself, so the rows are digested again only when a
count moved. The object lives as long as the world that owns it, so no value outlives its test
(rule 15 of docs/testing.md).
"""

import dataclasses
import sqlite3
from typing import Self

from pacha.shared_kernel.files import OwnRows, database_digest
from pacha.shared_kernel.values import Fingerprint


@dataclasses.dataclass(frozen=True)
class _ChangeCounts:
    """The four numbers by which SQLite tells that a file changed.

    The counts come from the connection and never from the bytes of the file, so they hold for a
    file that is encrypted on the disk.

    Attributes:
        rows_written: The rows that this connection wrote, those of a rolled back write included.
        other_commits: Moves when another connection commits.
        tables: Moves when a table or an index changes.
        version: The version of the tables, which the module sets.
    """

    rows_written: int
    other_commits: int
    tables: int
    version: int

    @classmethod
    def read(cls, connection: sqlite3.Connection) -> Self:
        def pragma(name: str) -> int:
            return int(connection.execute(f"PRAGMA {name}").fetchone()[0])

        return cls(
            rows_written=connection.total_changes,
            other_commits=pragma("data_version"),
            tables=pragma("schema_version"),
            version=pragma("user_version"),
        )


class KeptDigest:
    """Keeps the last digest of a module's file beside the counts that it was taken at."""

    def __init__(self, own: OwnRows) -> None:
        """Start with no digest kept.

        Args:
            own: The module's own file.
        """
        self._own = own
        self._last: tuple[_ChangeCounts, Fingerprint] | None = None

    def current(self) -> Fingerprint:
        """Give the digest of the file as it is, and compute it only when the file changed.

        Inside a transaction that was already open, the digest is computed and not kept. A
        rollback brings the rows back and leaves the count of rows written, so a kept digest
        would be wrong afterwards.

        Returns:
            The digest, as database_digest gives it.
        """
        inside_a_transaction = self._own.database.in_transaction()
        with self._own.transaction() as connection:
            if inside_a_transaction:
                return database_digest(connection)
            counts = _ChangeCounts.read(connection)
            if self._last is None or self._last[0] != counts:
                self._last = (counts, database_digest(connection))
            return self._last[1]
