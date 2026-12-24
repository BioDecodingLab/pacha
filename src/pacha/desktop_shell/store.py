"""The rows of the shell's own file, read and written as the domain's tasks and notices.

The shell's file keeps a task's state twice (D-1059): ``background_task`` holds the state that
the task's source gave, and ``task_change`` the change that a person's command made. A replay
after a late record rebuilds only the rows that records give, so ``task_change`` and
``notice_read`` stay out of the subscriber's ``REBUILT`` (the planner's ruling of 18 November
2026 under D-1114). Every read joins the two and shows one of them, through ``shown_change``.
"""

import datetime as dt
import json
import sqlite3
import uuid
from collections.abc import Iterable
from typing import Final

from pacha.desktop_shell.domain import (
    BackgroundTask,
    KeptUnits,
    Notice,
    StateChange,
    TaskSource,
    shown_change,
)
from pacha.shared_kernel.enumerations import NoticeKind, RestartReason, TaskKind, TaskState
from pacha.shared_kernel.files import to_column
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    FieldOfASequenceId,
    NoticeId,
    PersonId,
    TaskId,
)
from pacha.shared_kernel.work import HardwareUse, Progress

# Each read is one literal, so that no outside text can reach a statement.
_TASKS: Final = (
    "SELECT t.id, t.kind, t.person, t.hardware, t.started_at,"
    " t.state, t.kept, t.restart_reason, t.changed_at,"
    " c.state, c.kept, c.restart_reason, c.changed_at,"
    " p.units_done, p.units_total, p.elapsed, t.listed_by, p.reported_at, t.result, t.failure"
    " FROM background_task AS t"
    " LEFT JOIN task_change AS c ON c.task = t.id"
    " LEFT JOIN progress_record AS p ON p.id = t.id"
    " WHERE ? IS NULL OR t.id = ?"
    " ORDER BY t.started_at, t.id"
)
_NOTICES: Final = (
    "SELECT n.notice, n.person, n.kind, n.read OR r.notice IS NOT NULL, n.text, n.raised_at,"
    " n.field, n.assignment"
    " FROM notice AS n LEFT JOIN notice_read AS r ON r.notice = n.notice"
    " WHERE n.notice = ? AND n.person = ?"
)
_NOTICES_OF: Final = (
    "SELECT n.notice, n.person, n.kind, n.read OR r.notice IS NOT NULL, n.text, n.raised_at,"
    " n.field, n.assignment"
    " FROM notice AS n LEFT JOIN notice_read AS r ON r.notice = n.notice"
    " WHERE n.person = ?"
)


def kept_column(kept: KeptUnits) -> str:
    """Write the kept units as their column keeps them.

    Args:
        kept: The units kept.

    Returns:
        A JSON object, such as ``{"units":3}``.
    """
    return json.dumps({"units": kept.units}, separators=(",", ":"))


def _kept(text: object) -> KeptUnits:
    return KeptUnits(int(json.loads(str(text))["units"]))


def _instant(text: object) -> dt.datetime:
    return dt.datetime.fromisoformat(str(text))


def _reason(text: object) -> RestartReason | None:
    return None if text is None else RestartReason(str(text))


def _task(row: tuple[object, ...]) -> BackgroundTask:
    listed = StateChange(TaskState(str(row[5])), _kept(row[6]), _reason(row[7]), _instant(row[8]))
    change = None
    if row[9] is not None:
        change = StateChange(
            TaskState(str(row[9])), _kept(row[10]), _reason(row[11]), _instant(row[12])
        )
    units_done = 0 if row[13] is None else int(str(row[13]))
    units_total = None if row[14] is None else int(str(row[14]))
    elapsed = dt.timedelta(microseconds=0 if row[15] is None else int(str(row[15])))
    # A task that a record lists may have no progress row; its record's time is its last report.
    reported_at = listed.changed_at if row[17] is None else _instant(row[17])
    return BackgroundTask(
        TaskId(uuid.UUID(str(row[0]))),
        TaskKind(str(row[1])),
        PersonId(uuid.UUID(str(row[2]))),
        shown=shown_change(listed, change, TaskSource(str(row[16]))),
        hardware=HardwareUse(str(row[3])),
        started_at=_instant(row[4]),
        reported_at=reported_at,
        progress=Progress(units_done, units_total, elapsed),
        result=None if row[18] is None else str(row[18]),
        failure=None if row[19] is None else str(row[19]),
    )


def _notice(row: tuple[object, ...]) -> Notice:
    return Notice(
        NoticeId(uuid.UUID(str(row[0]))),
        PersonId(uuid.UUID(str(row[1]))),
        NoticeKind(str(row[2])),
        read=bool(row[3]),
        text=None if row[4] is None else str(row[4]),
        raised_at=None if row[5] is None else _instant(row[5]),
        field=None if row[6] is None else FieldOfASequenceId(uuid.UUID(str(row[6]))),
        assignment=None if row[7] is None else AssignmentId(uuid.UUID(str(row[7]))),
    )


def find_task(connection: sqlite3.Connection, task: TaskId) -> BackgroundTask | None:
    """Read one listed task with its kept change, as the list shows it.

    Args:
        connection: The shell's own file.
        task: The task.

    Returns:
        The task, or None when the list holds no such task.
    """
    row = connection.execute(_TASKS, (str(task), str(task))).fetchone()
    return None if row is None else _task(tuple(row))


def all_tasks(connection: sqlite3.Connection) -> list[BackgroundTask]:
    """Read every listed task with its kept change, in the order the tasks started.

    Args:
        connection: The shell's own file.

    Returns:
        The tasks.
    """
    rows = connection.execute(_TASKS, (None, None))
    return [_task(tuple(row)) for row in rows]


def retried_tasks(connection: sqlite3.Connection, kind: TaskKind) -> list[TaskId]:
    """Read the tasks of a kind whose kept change is a retry that no module took up yet.

    A module that resumes or ends a task drops the change, so a change that says Running or
    Queued is a retry still to answer. A module asks after every call of the window, so the read
    starts from the index on the changes' state (D-1114).

    Args:
        connection: The shell's own file.
        kind: What the tasks do.

    Returns:
        The tasks, in the order of the retries.
    """
    rows = connection.execute(
        "SELECT c.task FROM task_change AS c JOIN background_task AS t ON t.id = c.task"
        " WHERE c.state IN (?, ?) AND t.kind = ? ORDER BY c.changed_at, c.task",
        (TaskState.RUNNING.value, TaskState.QUEUED.value, kind.value),
    )
    return [TaskId(uuid.UUID(str(task))) for (task,) in rows]


def keep_change(connection: sqlite3.Connection, task: BackgroundTask, at: dt.datetime) -> None:
    """Keep the change that a person's command made to a task, where no replay clears it.

    Args:
        connection: The shell's own file, inside the command's transaction.
        task: The task, with the state, the kept units and the restart reason the command set.
        at: When the command ran, by PACHA's trusted time (D-371).
    """
    connection.execute(
        "INSERT OR REPLACE INTO task_change (task, state, kept, restart_reason, changed_at)"
        " VALUES (?, ?, ?, ?, ?)",
        (
            str(task.task),
            task.state.value,
            kept_column(task.kept),
            to_column(task.restart_reason),
            to_column(at),
        ),
    )


def keep_progress(connection: sqlite3.Connection, task: BackgroundTask) -> None:
    """Keep the count of units and the working time that a person's retry set back to 0.

    Args:
        connection: The shell's own file, inside the command's transaction.
        task: The task, with the progress that the command set.
    """
    connection.execute(
        "UPDATE progress_record SET units_done = ?, elapsed = ? WHERE id = ?",
        (task.progress.units_done, to_column(task.progress.elapsed), str(task.task)),
    )


def note_report(connection: sqlite3.Connection, task: TaskId, at: dt.datetime) -> None:
    """Note when a module last reported on its task, the instant a later retry asks from.

    Args:
        connection: The shell's own file, inside the report's transaction.
        task: The task.
        at: When the module reported, by PACHA's trusted time (D-371).
    """
    connection.execute(
        "UPDATE progress_record SET reported_at = ? WHERE id = ?", (to_column(at), str(task))
    )


def drop_change(connection: sqlite3.Connection, task: TaskId) -> None:
    """Delete the person's kept change of a task, which a module's end or resume replaces.

    The module ends or resumes its task on this computer after the command whose change it
    read, so its report is the newer of the two, whatever the trusted time says
    (``shown_change``).

    Args:
        connection: The shell's own file, inside the report's transaction.
        task: The task.
    """
    connection.execute("DELETE FROM task_change WHERE task = ?", (str(task),))


def list_task(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # One per column.
    connection: sqlite3.Connection,
    task: TaskId,
    kind: TaskKind,
    person: PersonId,
    *,
    state: TaskState,
    hardware: HardwareUse,
    source: TaskSource,
    at: dt.datetime,
    units_total: int | None,
    works_on: uuid.UUID | None = None,
) -> None:
    """List a new task with no unit done yet.

    Args:
        connection: The shell's own file, inside a transaction.
        task: The new task's identifier.
        kind: What the task does.
        person: The person whose act started it.
        state: Running, or Queued while a long run holds the hardware.
        hardware: How the task uses the hardware.
        source: What lists the task.
        at: When it started, by PACHA's trusted time (D-371).
        units_total: The units to do, or None.
        works_on: What the task works on, such as the card that an import copies, or None.
    """
    connection.execute(
        "INSERT INTO background_task (id, kind, state, kept, restart_reason, person, hardware,"
        " listed_by, started_at, changed_at, result, failure)"
        " VALUES (?, ?, ?, ?, NULL, ?, ?, ?, ?, ?, NULL, NULL)",
        (
            str(task),
            kind.value,
            state.value,
            kept_column(KeptUnits(0)),
            str(person),
            hardware.value,
            source.value,
            to_column(at),
            to_column(at),
        ),
    )
    connection.execute(
        "INSERT INTO progress_record (id, units_done, units_total, elapsed, reported_at)"
        " VALUES (?, 0, ?, 0, ?)",
        (str(task), units_total, to_column(at)),
    )
    if works_on is not None:
        note_works_on(connection, task, works_on)


def note_works_on(connection: sqlite3.Connection, task: TaskId, works_on: uuid.UUID) -> None:
    """Keep that a task works on something, such as a card that an import copies.

    An archive's import works on each of its cards under one task, so a task may keep many rows
    (UC-14 V9.4). A card named twice keeps one row, since the row says only that the task works
    on it.

    Args:
        connection: The shell's own file, inside a transaction.
        task: The listed task.
        works_on: What the task works on.
    """
    connection.execute(
        "INSERT OR IGNORE INTO task_works_on (task, works_on) VALUES (?, ?)",
        (str(task), to_column(works_on)),
    )


def restart_task(
    connection: sqlite3.Connection, task: TaskId, person: PersonId, at: dt.datetime
) -> None:
    """Start a task that ended again from its first unit, for the person who needs it now.

    The task keeps its identifier and its row, so the list never holds two tasks for one need.
    The restart drops the person's kept change, the result, the failure and the count of units.

    Args:
        connection: The shell's own file, inside a transaction.
        task: The listed task, whatever state it ended in.
        person: The person who needs the work now, who owns the task from here on.
        at: When the task starts again, by PACHA's trusted time (D-371).
    """
    drop_change(connection, task)
    connection.execute(
        "UPDATE background_task SET state = ?, kept = ?, restart_reason = NULL, person = ?,"
        " started_at = ?, changed_at = ?, result = NULL, failure = NULL WHERE id = ?",
        (
            TaskState.RUNNING.value,
            kept_column(KeptUnits(0)),
            str(person),
            to_column(at),
            to_column(at),
            str(task),
        ),
    )
    connection.execute(
        "UPDATE progress_record SET units_done = 0, units_total = NULL, elapsed = 0,"
        " reported_at = ? WHERE id = ?",
        (to_column(at), str(task)),
    )


def notices_among(
    connection: sqlite3.Connection, member: PersonId, notices: Iterable[NoticeId]
) -> list[Notice]:
    """Read the notices of a person among the given identifiers.

    Args:
        connection: The shell's own file.
        member: The person.
        notices: The identifiers.

    Returns:
        Each notice that exists and is hers, with its read mark.
    """
    found: list[Notice] = []
    for notice in sorted(set(notices)):
        row = connection.execute(_NOTICES, (str(notice), str(member))).fetchone()
        if row is not None:
            found.append(_notice(tuple(row)))
    return found


def notices_of(connection: sqlite3.Connection, member: PersonId) -> list[Notice]:
    """Read every notice of a person with its read mark, the newest first.

    The order is the notice's instant by PACHA's trusted time (D-371), and the identifier orders
    two notices of the same instant, so every read gives the same order.

    Args:
        connection: The shell's own file.
        member: The person.

    Returns:
        Her notices, read and unread.
    """
    notices = [_notice(tuple(row)) for row in connection.execute(_NOTICES_OF, (str(member),))]
    # A notice without an instant is older than any that has one, which no writer produces yet.
    return sorted(
        notices,
        key=lambda notice: (
            notice.raised_at or dt.datetime.min.replace(tzinfo=dt.UTC),
            notice.notice,
        ),
        reverse=True,
    )


def keep_read(connection: sqlite3.Connection, notices: Iterable[Notice]) -> None:
    """Keep the read mark of each notice that is read, where no replay clears it.

    Args:
        connection: The shell's own file, inside the command's transaction.
        notices: The notices; those not read add nothing.
    """
    connection.executemany(
        "INSERT OR IGNORE INTO notice_read (notice, person) VALUES (?, ?)",
        [(str(notice.notice), str(notice.person)) for notice in notices if notice.read],
    )
