"""How the shell's file shows a task that a record lists, against a person's kept change.

A record comes from any computer, so the trusted time orders it against the change, and the
change shows at the same instant (the planner's ruling of 18 November 2026 under D-1114).
"""

import datetime as dt
import uuid
from pathlib import Path

import pytest

from pacha.desktop_shell import store
from pacha.desktop_shell.domain import TaskSource
from pacha.desktop_shell.tables import open_own_file
from pacha.shared_kernel.enumerations import TaskKind, TaskState
from pacha.shared_kernel.files import to_column
from pacha.shared_kernel.identifiers import PersonId, TaskId
from pacha.shared_kernel.work import HardwareUse, Progress
from tests.support.clock import START

_RUN = TaskId(uuid.UUID("5d2a7c90-3e41-4b8f-a6d2-19c0e7b4f318"))
_PERSON = PersonId(uuid.UUID("0f6b3c1a-8d2e-4a57-b9c4-71e2d5a8f603"))


@pytest.mark.parametrize(
    ("record_minutes_later", "shown"),
    [(-1, TaskState.CANCELLED), (0, TaskState.CANCELLED), (1, TaskState.FAILED)],
)
def test_a_task_that_a_record_lists_shows_its_record_only_when_the_record_is_later(
    tmp_path: Path, record_minutes_later: int, shown: TaskState
) -> None:
    with open_own_file(tmp_path) as own:
        with own.transaction() as connection:
            store.list_task(
                connection,
                _RUN,
                TaskKind.TRAINING,
                _PERSON,
                state=TaskState.FAILED,
                hardware=HardwareUse.LONG_RUN,
                source=TaskSource.RECORD,
                at=START,
                units_total=None,
            )
            dismissed = store.find_task(connection, _RUN)
            assert dismissed is not None
            dismissed.set_state(TaskState.CANCELLED)
            store.keep_change(connection, dismissed, START)
            recorded_at = START + dt.timedelta(minutes=record_minutes_later)
            connection.execute(
                "UPDATE background_task SET changed_at = ? WHERE id = ?",
                (to_column(recorded_at), str(_RUN)),
            )

        found = store.find_task(own.connection, _RUN)

        assert found is not None
        assert found.state is shown


def test_a_task_that_a_record_lists_without_a_progress_row_last_reported_with_its_record(
    tmp_path: Path,
) -> None:
    with open_own_file(tmp_path) as own:
        with own.transaction() as connection:
            store.list_task(
                connection,
                _RUN,
                TaskKind.TRAINING,
                _PERSON,
                state=TaskState.FAILED,
                hardware=HardwareUse.LONG_RUN,
                source=TaskSource.RECORD,
                at=START,
                units_total=None,
            )
            connection.execute("DELETE FROM progress_record WHERE id = ?", (str(_RUN),))

        found = store.find_task(own.connection, _RUN)

        assert found is not None
        assert found.reported_at == START
        assert found.progress == Progress(0, None, dt.timedelta(0))
