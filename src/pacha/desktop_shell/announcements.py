"""Names each list of the Desktop shell once the transaction that wrote it commits (D-1059).

The window reads a list again only when the core names it, so every write of a list must be
named. Records arrive through the bus, tasks report their progress and commands act, each
through its own transaction of the shell's file. Temporary triggers on that file note the list
of each written row, whoever writes it, so no writer can forget to name its list. A transaction
that rolls back takes its notes with it, so an undone write names nothing.
"""

import sqlite3
from collections.abc import Mapping
from types import MappingProxyType
from typing import Final

from pacha.desktop_shell.changes import ListChanges, ShellList
from pacha.shared_kernel.files import OwnFile

# The tasks of UC-50 and the queue of heavy work are read from the same rows.
_TASKS: Final = (ShellList.BACKGROUND_TASKS, ShellList.HARDWARE_QUEUE)

# The lists that read each table of the shell's file; a table that no list reads names nothing.
_LISTS_OF_TABLES: Final[Mapping[str, tuple[ShellList, ...]]] = MappingProxyType(
    {
        "background_task": _TASKS,
        "task_change": _TASKS,
        "progress_record": (ShellList.BACKGROUND_TASKS,),
        "notice": (ShellList.NOTICES,),
        "notice_read": (ShellList.NOTICES,),
        "measurement_event": (ShellList.MEASUREMENT_EVENTS,),
    }
)


def announce_written_lists(own: OwnFile, changes: ListChanges) -> None:
    """Name each list that a transaction of the shell's file wrote, after it commits.

    Args:
        own: The shell's own file, whose writers need no change.
        changes: Where the lists are named, which reaches every open window.
    """
    connection = own.connection
    connection.execute("CREATE TEMP TABLE written_list (name TEXT NOT NULL PRIMARY KEY) STRICT")
    for table, lists in _LISTS_OF_TABLES.items():
        for event in ("INSERT", "UPDATE", "DELETE"):
            _note_lists(connection, table, event, lists)
    own.after_each_commit(lambda: _announce(connection, changes))


def _note_lists(
    connection: sqlite3.Connection, table: str, event: str, lists: tuple[ShellList, ...]
) -> None:
    # A trigger takes the conflict clause of the statement that fires it, so each note asks
    # whether the list is noted already rather than lean on INSERT OR IGNORE.
    notes = " ".join(
        "INSERT INTO written_list"  # noqa: S608  # nosec B608  # Constants of this module.
        f" SELECT '{written.value}' WHERE NOT EXISTS"
        f" (SELECT 1 FROM written_list WHERE name = '{written.value}');"
        for written in lists
    )
    connection.execute(
        f'CREATE TEMP TRIGGER "note_{event.lower()}_{table}" AFTER {event} ON main."{table}"'
        f" BEGIN {notes} END"
    )


def _announce(connection: sqlite3.Connection, changes: ListChanges) -> None:
    written = {
        ShellList(name)
        for (name,) in connection.execute("DELETE FROM written_list RETURNING name").fetchall()
    }
    # The deletion opened a transaction of its own, which ends here so that the next write of the
    # file can begin.
    connection.commit()
    for changed in ShellList:
        if changed in written:
            changes.announce(changed)
