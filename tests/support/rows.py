"""A helper that makes a second row from the first row of a table, for the tests of the reads."""

import sqlite3


def copied_row(connection: sqlite3.Connection, table: str, **changes: str) -> None:
    """Copy the first row of a table with some columns changed, as a second batch or assignment.

    Args:
        connection: A connection to the file, inside the test's transaction.
        table: The table, which the test names, never an input of a person.
        **changes: The columns to change and their new texts.
    """
    columns = [row[1] for row in connection.execute(f"PRAGMA table_info({table})")]
    placed = ", ".join(f":{name}" if name in changes else name for name in columns)
    head = f"INSERT INTO {table} ({', '.join(columns)})"  # The test names the table.
    statement = f"{head} SELECT {placed} FROM {table} LIMIT 1"  # noqa: S608  # The test names the table.
    connection.execute(statement, changes)


def seeded_row(connection: sqlite3.Connection, table: str, **values: object) -> None:
    """Insert a row that gives the columns named, and a neutral value to every other required one.

    A world uses it to arrange the rows that a subscriber would have derived from the records of
    the cloud store, when the scenario's reads need only some of their columns.

    Args:
        connection: A connection to the file, inside the test's transaction.
        table: The table, which the test names, never an input of a person.
        **values: The columns to give and their values.
    """
    columns = connection.execute(f"PRAGMA table_info({table})").fetchall()
    row = dict(values)
    for _, name, kind, required, default, _ in columns:
        if name not in row and required and default is None:
            row[name] = {"INTEGER": 0, "REAL": 0.0}.get(kind, "")
    names = ", ".join(row)
    places = ", ".join(f":{name}" for name in row)
    statement = f"INSERT INTO {table} ({names}) VALUES ({places})"  # noqa: S608  # The test names the table.
    connection.execute(statement, row)
