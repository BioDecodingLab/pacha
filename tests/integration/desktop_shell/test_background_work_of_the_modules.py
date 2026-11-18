"""The long work of the commands that list a task, as the shell lists it in its real file.

The import, the backup, the restore, the removal of local copies and the photo transfer have no
reaction in the shell: each module starts its task through ``BackgroundWork``, and the shell lists
it within the second that QA-9 allows, with its progress and time left (D-1059). An interrupted
removal shows when PACHA opens again, and a stopped photo transfer runs again and finishes (CE-2,
UC-50 V2, V5).
"""

import datetime as dt
from pathlib import Path

import pytest

from pacha.shared_kernel.enumerations import TaskKind, TaskState
from tests.support.desktop_shell import shell_in

# One kind for each act whose design row says the shell lists its work (UC-14, UC-15, UC-41, UC-50).
_ACTS = [
    pytest.param(TaskKind.IMPORT, id="confirm_import"),
    pytest.param(TaskKind.BACKUP, id="back_up_media"),
    pytest.param(TaskKind.BACKUP, id="restore_from_backup"),
    pytest.param(TaskKind.COPY_REMOVAL, id="free_space"),
    pytest.param(TaskKind.UPLOAD, id="restart_photo_transfer"),
]


@pytest.mark.parametrize("kind", _ACTS)
def test_the_list_shows_the_task_at_its_start_and_its_time_left_after_the_first_unit(
    tmp_path: Path, kind: TaskKind
) -> None:
    with shell_in(tmp_path) as shell:
        started = shell.start(kind, units=120)
        at_start = shell.task(started.task)
        shell.later(10)
        started.advance(30)
        after_a_unit = shell.task(started.task)

        assert at_start.state is TaskState.RUNNING
        assert at_start.started_at == shell.clock.now() - dt.timedelta(minutes=10)
        assert at_start.progress.units_done == 0
        assert at_start.progress.units_total == 120
        assert at_start.progress.time_left is None
        # 30 of 120 units in 10 minutes leave 90 units, which take 30 minutes (QA-9).
        assert after_a_unit.progress.time_left == dt.timedelta(minutes=30)
        assert after_a_unit.person == shell.member


def test_a_removal_that_the_power_cut_interrupts_shows_where_it_stopped_when_pacha_opens(
    tmp_path: Path,
) -> None:
    with shell_in(tmp_path) as shell:
        removal = shell.start(TaskKind.COPY_REMOVAL, units=10)
        shell.later()
        removal.advance(3)
        task = removal.task

    with shell_in(tmp_path) as reopened:
        reopened.service.recover_background_work(reopened.member)
        shown = reopened.task(task)
        reopened.service.retry_task(reopened.member, task)
        resumed = reopened.work.resume(task)

        assert shown.state is TaskState.INTERRUPTED
        assert (shown.progress.units_done, shown.progress.units_total) == (3, 10)
        assert resumed.progress.units_done == 3
        assert reopened.task(task).state is TaskState.RUNNING


def test_a_stopped_photo_transfer_runs_again_and_finishes_once_its_photos_are_uploaded(
    tmp_path: Path,
) -> None:
    with shell_in(tmp_path) as shell:
        transfer = shell.start(TaskKind.UPLOAD, units=5)
        shell.later()
        transfer.advance(2)
        shell.service.cancel_task(shell.member, transfer.task)
        transfer.stopped()
        stopped = shell.task(transfer.task)
        shell.service.retry_task(shell.member, transfer.task)
        again = shell.work.resume(transfer.task)
        resumed_from = again.progress.units_done
        shell.later()
        still_going = again.advance(5)
        again.finish()

        assert stopped.state is TaskState.CANCELLED
        assert stopped.progress.units_done == 2
        assert resumed_from == 2
        assert still_going
        assert shell.task(transfer.task).state is TaskState.FINISHED
