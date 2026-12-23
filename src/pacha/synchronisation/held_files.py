"""The bytes of every record file that this computer accepted, kept apart from the module's file.

Every computer keeps every record file, so that a computer that holds a file uploads it again when
the cloud store loses or alters it (D-267, UC-10 E13 to E16). The module's own file cannot keep
these bytes: an update that changes its tables drops every table and rebuilds the rows from the
store (S2 of D-1061), and a file that the store lost would then have no holder left. The bytes
therefore live in ``HELD_FILE``, a SQLite file that no update rebuilds, beside the module's own
file; the outbox keeps its file the same way (``shared_kernel.services``).

The same file keeps how many arrivals each file withdrawn from its series took out of the history
(UC-10 E14.2): its records, its reused copies and the vacated places of their identifiers. The
history adds two for each of these arrivals to the count up to every checkpoint, so every module
replays its records after a withdrawal (``exchange_store.ArrivalHistory``, C52 of D-1079).

The file also keeps the fingerprint of each line that lost its body here while the act that took it
counted. An act may stop counting later (D-694), and the file's other records must stay all the
same, also after an update rebuilds the module's rows (UC-10 V7.4, ``blankings``).

The file opens on the module's own connection as the schema ``held``, so one connection writes
both files and a query joins their tables. A copy is written in its own transaction before the
transaction that accepts its file. A power cut between the two leaves at most a copy that no row
names, and every accepted file has its copy (D-577).
"""

import sqlite3
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from pacha.shared_kernel.files import OWN_FILE_PRAGMAS, OwnFile, OwnFileError
from pacha.shared_kernel.identifiers import ComputerKeyId
from pacha.shared_kernel.values import Fingerprint

HELD_FILE: Final = "synchronisation_held.sqlite3"
_TABLE: Final = """CREATE TABLE IF NOT EXISTS held.held_file (
    fingerprint TEXT NOT NULL PRIMARY KEY,
    file_key TEXT NOT NULL,
    folder TEXT NOT NULL,
    number INTEGER NOT NULL,
    content BLOB NOT NULL,
    missing INTEGER NOT NULL DEFAULT 0 CHECK (missing IN (0, 1))
) STRICT"""
_WITHDRAWN_TABLE: Final = """CREATE TABLE IF NOT EXISTS held.withdrawn_file (
    fingerprint TEXT NOT NULL PRIMARY KEY,
    arrivals INTEGER NOT NULL CHECK (arrivals >= 0)
) STRICT"""
_TAKEN_TABLE: Final = """CREATE TABLE IF NOT EXISTS held.taken_line (
    line TEXT NOT NULL PRIMARY KEY
) STRICT"""
_HOLD: Final = (
    "INSERT OR REPLACE INTO held.held_file (fingerprint, file_key, folder, number, content,"
    " missing) VALUES (?, ?, ?, ?, ?, 0)"
)


@dataclass(frozen=True, slots=True)
class HeldFile:
    """A record file that this computer keeps, with the paths where it found the file whole.

    Attributes:
        fingerprint: The file's own fingerprint.
        folder: The folder that its first line names.
        size: The length of its bytes, which the store's listing gives for each copy too.
        paths: Each path where this computer found the file whole: the accepted file's and those
            of the copies that it marked repeated. After the module's file is rebuilt, a file
            that the store lost has none.
        accepted: The paths among them whose row counts the file's records.
        missing: Whether the store's last listing held no whole copy of it (UC-10 E14).
    """

    fingerprint: Fingerprint
    folder: str
    size: int
    paths: tuple[str, ...]
    accepted: tuple[str, ...]
    missing: bool


class HeldFiles:
    """Reads and writes the kept bytes of the accepted files, through the module's connection.

    Every call runs on the thread that opened the module's file, as ``ExchangeStore`` does.
    """

    def __init__(self, own: OwnFile) -> None:
        """Keep the module's own file, whose connection opens the file of kept bytes.

        Args:
            own: The module's own file, open for writing.
        """
        self._own = own

    def connection(self) -> sqlite3.Connection:
        """Give the module's connection with the file of kept bytes open as the schema ``held``.

        Returns:
            The connection.

        Raises:
            OwnFileError: When the module's file has no place on the disk, or SQLite cannot keep
                the file of kept bytes in WAL mode (QA-4).
        """
        connection = self._own.connection
        opened = {str(row[1]): str(row[2]) for row in connection.execute("PRAGMA database_list")}
        if "held" in opened:
            return connection
        if not opened.get("main"):
            message = "the module's file has no place on the disk, so no file can lie beside it"
            raise OwnFileError(message)
        path = Path(opened["main"]).with_name(HELD_FILE)
        connection.execute("ATTACH DATABASE ? AS held", (str(path),))
        # The kept bytes take the module's own settings, so a committed copy survives a power
        # cut as every row of the module's file does (D-577, QA-4).
        for name, value in OWN_FILE_PRAGMAS.items():
            connection.execute(f"PRAGMA held.{name} = {value}")
        mode = connection.execute("PRAGMA held.journal_mode").fetchone()[0]
        if mode != OWN_FILE_PRAGMAS["journal_mode"]:
            message = f"the file of kept record files runs in journal mode {mode}, not WAL (QA-4)"
            raise OwnFileError(message)
        connection.execute(_TABLE)
        connection.execute(_WITHDRAWN_TABLE)
        connection.execute(_TAKEN_TABLE)
        return connection

    def hold(
        self, fingerprint: Fingerprint, first: tuple[ComputerKeyId, str, int], content: bytes
    ) -> None:
        """Keep the bytes of a file that this computer is about to accept.

        Args:
            fingerprint: The file's own fingerprint.
            first: The key, the folder and the number that the file's first line names.
            content: The bytes as this computer read them, the stamps they carry included, so
                that a repair uploads the very file that every computer counts (D-267).
        """
        connection = self.connection()
        key, folder, number = first
        with self._own.transaction():
            connection.execute(_HOLD, (fingerprint, key, folder, number, content))

    def content_of(self, fingerprint: Fingerprint) -> bytes | None:
        """Give the bytes of a file that this computer accepted.

        Args:
            fingerprint: The file's own fingerprint.

        Returns:
            The bytes as this computer accepted them, or None when it keeps no such file.
        """
        row = (
            self.connection()
            .execute("SELECT content FROM held.held_file WHERE fingerprint = ?", (fingerprint,))
            .fetchone()
        )
        return None if row is None else bytes(row[0])

    def mark_missing(self, fingerprint: Fingerprint, *, missing: bool) -> None:
        """Note whether the store's last listing held a whole copy of a kept file.

        Args:
            fingerprint: The file's own fingerprint.
            missing: True when the listing held no whole copy (UC-10 E14).
        """
        connection = self.connection()
        with self._own.transaction():
            connection.execute(
                "UPDATE held.held_file SET missing = ? WHERE fingerprint = ?",
                (int(missing), fingerprint),
            )

    def missing(self) -> list[tuple[ComputerKeyId, str, int]]:
        """Name each kept file of which the store's last listing held no whole copy.

        Returns:
            The key, the folder and the number of each such file.
        """
        rows = (
            self.connection()
            .execute("SELECT file_key, folder, number FROM held.held_file WHERE missing = 1")
            .fetchall()
        )
        return [(ComputerKeyId(str(key)), str(folder), int(number)) for key, folder, number in rows]

    def note_withdrawn(self, fingerprint: Fingerprint, arrivals: int) -> None:
        """Add the arrivals that a withdrawal is about to take out to the count of its file.

        Each run adds its own arrivals. A power cut after this note leaves the withdrawal
        undone while the modules catch up with the raised count, so the run that follows must
        raise the count again (D-577, C52 of D-1079).

        Args:
            fingerprint: The withdrawn file's own fingerprint.
            arrivals: The records, reused copies and vacated places that the withdrawal takes
                out of the history.
        """
        connection = self.connection()
        with self._own.transaction():
            connection.execute(
                "INSERT INTO held.withdrawn_file (fingerprint, arrivals) VALUES (?, ?)"
                " ON CONFLICT (fingerprint) DO UPDATE SET arrivals = arrivals + excluded.arrivals",
                (fingerprint, arrivals),
            )

    def withdrawn_arrivals(self) -> int:
        """Count the arrivals that every withdrawal took out of the history.

        Returns:
            The sum of what ``note_withdrawn`` added.
        """
        row = (
            self.connection()
            .execute("SELECT COALESCE(SUM(arrivals), 0) FROM held.withdrawn_file")
            .fetchone()
        )
        return int(row[0])

    def remember_taken(self, lines: Iterable[Fingerprint]) -> None:
        """Remember lines that hold no body because an act that counts took it.

        Args:
            lines: The fingerprint that the author signed for each line.
        """
        connection = self.connection()
        with self._own.transaction():
            connection.executemany(
                "INSERT OR IGNORE INTO held.taken_line (line) VALUES (?)",
                [(line,) for line in lines],
            )

    def forget(self, fingerprint: Fingerprint) -> None:
        """Stop keeping a file that no longer counts on this computer.

        Args:
            fingerprint: The file's own fingerprint.
        """
        connection = self.connection()
        with self._own.transaction():
            connection.execute("DELETE FROM held.held_file WHERE fingerprint = ?", (fingerprint,))
