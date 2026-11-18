"""The shell's queries over its real SQLite file, with rows that the test arranges.

The test writes the rows with plain SQL, closes the file, opens it again and asks. A query reads
what a command or a record kept, joins the person's kept change over the row that a record gave,
and changes no byte of the file (UC-50, UC-51; D-1059).
"""

import datetime as dt
import uuid
from pathlib import Path

from pacha.desktop_shell.tables import open_own_file
from pacha.shared_kernel.enumerations import NoticeFilter, NoticeKind, TaskKind, TaskState
from pacha.shared_kernel.files import OwnFile, database_digest, to_column
from pacha.shared_kernel.identifiers import PersonId, TaskId
from tests.support.clock import START
from tests.support.desktop_shell import ShellSetup

_MEMBER = PersonId(uuid.UUID("0f6b3c1a-8d2e-4a57-b9c4-71e2d5a8f603"))
_OTHER = PersonId(uuid.UUID("3c8e0a52-61f4-4d9b-8a27-c4b1e9f0d736"))
_RUN = TaskId(uuid.UUID("11111111-1111-4111-8111-111111111111"))
_IMPORT = TaskId(uuid.UUID("22222222-2222-4222-8222-222222222222"))
_THEIRS = TaskId(uuid.UUID("33333333-3333-4333-8333-333333333333"))
_HOUR = dt.timedelta(hours=1)


def _task(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # One per column that the test arranges.
    own: OwnFile,
    task: TaskId,
    *,
    person: PersonId,
    kind: TaskKind,
    state: TaskState,
    started_hours: int,
    units: tuple[int, int | None, dt.timedelta],
) -> None:
    started = START + started_hours * _HOUR
    done, total, elapsed = units
    own.connection.execute(
        "INSERT INTO background_task (id, kind, state, kept, restart_reason, person, hardware,"
        " listed_by, started_at, changed_at, result, failure)"
        " VALUES (?, ?, ?, '{\"units\":0}', NULL, ?, 'None', 'Record', ?, ?, NULL, NULL)",
        (str(task), kind.value, state.value, str(person), to_column(started), to_column(started)),
    )
    own.connection.execute(
        "INSERT INTO progress_record (id, units_done, units_total, elapsed, reported_at)"
        " VALUES (?, ?, ?, ?, ?)",
        (str(task), done, total, to_column(elapsed), to_column(started)),
    )


def _arrange(folder: Path) -> None:
    with open_own_file(folder) as own:
        with own.transaction():
            _arrange_tasks(own)
        shell = ShellSetup(own)
        first = shell.add_notice(_MEMBER, NoticeKind.RECORD_NOT_COUNTED, "first", 60)
        shell.add_notice(_MEMBER, NoticeKind.RECORD_NOT_COUNTED, "second", 120)
        shell.add_notice(_OTHER, NoticeKind.RECORD_NOT_COUNTED, "third", 180)
        with own.transaction() as connection:
            connection.execute(
                "INSERT INTO notice_read (notice, person) VALUES (?, ?)", (str(first), str(_MEMBER))
            )


def _arrange_tasks(own: OwnFile) -> None:
    _task(
        own,
        _RUN,
        person=_MEMBER,
        kind=TaskKind.TRAINING,
        state=TaskState.RUNNING,
        started_hours=1,
        units=(3, 10, 3 * _HOUR),
    )
    _task(
        own,
        _IMPORT,
        person=_MEMBER,
        kind=TaskKind.IMPORT,
        state=TaskState.FAILED,
        started_hours=2,
        units=(4, 10, _HOUR),
    )
    _task(
        own,
        _THEIRS,
        person=_OTHER,
        kind=TaskKind.IMPORT,
        state=TaskState.RUNNING,
        started_hours=3,
        units=(1, 2, _HOUR),
    )
    # She dismissed the failed import after its record: the change shows over the row.
    own.connection.execute(
        "INSERT INTO task_change (task, state, kept, restart_reason, changed_at)"
        " VALUES (?, 'Cancelled', '{\"units\":4}', NULL, ?)",
        (str(_IMPORT), to_column(START + 5 * _HOUR)),
    )


def test_the_queries_show_the_rows_of_the_file_with_the_kept_changes_and_change_nothing(
    tmp_path: Path,
) -> None:
    _arrange(tmp_path)

    with open_own_file(tmp_path) as own:
        shell = ShellSetup(own)
        before = database_digest(own.connection)

        tasks = shell.service.list_background_tasks(_MEMBER)
        one = shell.service.get_background_task(_MEMBER, _IMPORT)
        warning = shell.service.get_cancel_warning(_MEMBER, _RUN)
        notices = shell.service.list_notices(_MEMBER, NoticeFilter.ALL)
        unread = shell.service.list_notices(_MEMBER, NoticeFilter.UNREAD)

        assert [(task.task, task.state) for task in tasks] == [
            (_RUN, TaskState.RUNNING),
            (_IMPORT, TaskState.CANCELLED),
        ]
        assert (tasks[0].units_done, tasks[0].units_total) == (3, 10)
        assert tasks[0].time_left == 7 * _HOUR
        assert one.kept == "4"
        assert one.offered == frozenset()
        assert one.listed_until == START + 5 * _HOUR + dt.timedelta(days=7)
        assert warning is None
        assert [(notice.text, notice.read) for notice in notices] == [
            ("second", False),
            ("first", True),
        ]
        assert [notice.text for notice in unread] == ["second"]
        assert database_digest(own.connection) == before
