"""Copies of the core's locked files in the clear, for the tests that read them whole (D-880).

A test compares two files, or looks for a text in one, through a copy that Python's own
``sqlite3`` holds. SQLCipher copies a locked file into another locked file only, so this module
copies the statements and the rows.
"""

import sqlite3
from contextlib import closing
from pathlib import Path

from pacha.shared_kernel.files import FILE_SUFFIX, quoted
from pacha.shared_kernel.own_lock import WrongKeyError, open_file, read_locked


def plain_copy(source: sqlite3.Connection) -> sqlite3.Connection:
    """Copy the tables and the indexes of an open file into a database in memory.

    Args:
        source: The open file, which the copy only reads.

    Returns:
        The copy, which the caller closes.
    """
    copy = sqlite3.connect(":memory:")
    schema = source.execute(
        "SELECT type, name, sql FROM sqlite_schema WHERE sql IS NOT NULL ORDER BY type DESC"
    ).fetchall()
    for kind, name, sql in schema:
        copy.execute(sql)
        if kind == "table":
            rows = source.execute(_every_row(name)).fetchall()
            if rows:
                marks = ", ".join("?" * len(rows[0]))
                insert = f"INSERT INTO {quoted(name)} VALUES ({marks})"  # noqa: S608  # The name is quoted.
                copy.executemany(insert, rows)
    # The version of the tables lies in the file's header, outside every table.
    ((version,),) = source.execute("PRAGMA user_version").fetchall()
    copy.execute(f"PRAGMA user_version = {version}")
    copy.commit()
    return copy


def contents_in_the_clear(folder: Path) -> dict[Path, bytes]:
    """Read every file under a folder as whoever holds the folder's key could.

    A search for a secret in the raw bytes of a locked file finds nothing whatever the file holds,
    so a test that a text never reaches the disk reads the files here.

    Args:
        folder: An unlocked folder, such as a core's data folder.

    Returns:
        Each file's bytes; for a SQLite file, the bytes of every cell, one cell a line.
    """
    contents = {}
    for path in folder.rglob("*"):
        if path.suffix == FILE_SUFFIX:
            with closing(open_file(path, read_only=True)) as connection:
                contents[path] = _cells_of(connection)
        elif path.is_file():
            try:
                contents[path] = read_locked(path)
            except WrongKeyError:
                # Only a record file that waits to go up is locked; the others lie in the clear.
                contents[path] = path.read_bytes()
    return contents


def _every_row(table: str) -> str:
    """Write the query of a table whose name comes from the file's own schema."""
    return f"SELECT * FROM {quoted(table)}"  # noqa: S608  # The name is quoted.


def _cells_of(connection: sqlite3.Connection) -> bytes:
    tables = connection.execute("SELECT name FROM sqlite_schema WHERE type = 'table'").fetchall()
    return b"\n".join(
        cell if isinstance(cell, bytes) else str(cell).encode()
        for (table,) in tables
        for row in connection.execute(_every_row(table))
        for cell in row
    )
