"""The rules of the shell's commands that need more states than a contract binding arranges.

retry_task makes a task wait only when the hardware is held and the task is heavy (alt F1 of its
sequence diagram). The retry asks the other modules for the acts since the task's stop, and only
an act that this retry finds makes the task say why it starts again (UC-50 V2.2).
"""

import datetime as dt
from collections.abc import Callable
from pathlib import Path
from typing import Final

import pytest

from pacha.shared_kernel.enumerations import RestartReason, TaskKind, TaskState
from pacha.shared_kernel.work import HardwareUse
from tests.support.desktop_shell import ShellSetup, shell_in


def _nothing(shell: ShellSetup) -> None:
    del shell  # The hardware stays free.


def _a_running_long_run(shell: ShellSetup) -> None:
    shell.start(TaskKind.TRAINING, hardware=HardwareUse.LONG_RUN)


def _a_stopping_long_run(shell: ShellSetup) -> None:
    progress = shell.start(TaskKind.TRAINING, hardware=HardwareUse.LONG_RUN)
    shell.service.cancel_task(shell.member, progress.task)


def _a_queued_long_run_alone(shell: ShellSetup) -> None:
    first = shell.start(TaskKind.TRAINING, hardware=HardwareUse.LONG_RUN)
    shell.start(TaskKind.EVALUATION, hardware=HardwareUse.LONG_RUN)
    first.finish("model 4")


def _a_running_quick_request(shell: ShellSetup) -> None:
    shell.start(TaskKind.INFERENCE, hardware=HardwareUse.QUICK_REQUEST)


# Each lane of Q1 with the boundary values of «held»: a stopping long run still holds the
# hardware, and a waiting long run or a quick request does not (S7 of D-1061).
_LANES: Final[list[tuple[HardwareUse, Callable[[ShellSetup], None], TaskState]]] = [
    (HardwareUse.LONG_RUN, _a_running_long_run, TaskState.QUEUED),
    (HardwareUse.LONG_RUN, _a_stopping_long_run, TaskState.QUEUED),
    (HardwareUse.LONG_RUN, _nothing, TaskState.RUNNING),
    (HardwareUse.LONG_RUN, _a_queued_long_run_alone, TaskState.RUNNING),
    (HardwareUse.LONG_RUN, _a_running_quick_request, TaskState.RUNNING),
    (HardwareUse.QUICK_REQUEST, _a_running_long_run, TaskState.RUNNING),
    (HardwareUse.NONE, _a_running_long_run, TaskState.RUNNING),
    (HardwareUse.NONE, _nothing, TaskState.RUNNING),
]


@pytest.mark.parametrize(("hardware", "arrange", "expected"), _LANES)
def test_a_retried_task_waits_only_when_it_is_heavy_and_the_hardware_is_held(
    tmp_path: Path,
    hardware: HardwareUse,
    arrange: Callable[[ShellSetup], None],
    expected: TaskState,
) -> None:
    with shell_in(tmp_path) as shell:
        failed = shell.start(TaskKind.INFERENCE, hardware=hardware)
        failed.fail("the worker stopped")
        arrange(shell)
        shell.later()

        shell.service.retry_task(shell.member, failed.task)

        assert shell.task(failed.task).state is expected


def test_a_retry_asks_for_the_acts_since_the_task_failed(tmp_path: Path) -> None:
    with shell_in(tmp_path) as shell:
        progress = shell.start(units=10)
        shell.later(5)
        progress.advance(4)
        shell.later(5)
        progress.fail("the card was removed")
        failed_at = shell.clock.current
        shell.later(60)

        shell.service.retry_task(shell.member, progress.task)

        assert shell.readings.asked == [(progress.task, failed_at)]


def test_a_retry_after_a_power_cut_asks_for_the_acts_since_the_last_report(
    tmp_path: Path,
) -> None:
    with shell_in(tmp_path) as shell:
        progress = shell.start(TaskKind.EXPORT, units=10)
        shell.later(2)
        progress.advance(3)
        last_report = shell.clock.current
        shell.clock.advance(dt.timedelta(days=2))
        shell.service.recover_background_work(shell.member)
        shell.later()

        shell.service.retry_task(shell.member, progress.task)

        assert shell.task(progress.task).state is TaskState.RUNNING
        assert shell.readings.asked == [(progress.task, last_report)]


def test_a_retry_of_a_task_interrupted_before_its_first_report_asks_from_its_start(
    tmp_path: Path,
) -> None:
    with shell_in(tmp_path) as shell:
        progress = shell.start(TaskKind.EXPORT, units=10)
        started_at = shell.clock.current
        shell.clock.advance(dt.timedelta(days=2))
        shell.service.recover_background_work(shell.member)
        shell.later()

        shell.service.retry_task(shell.member, progress.task)

        assert shell.readings.asked == [(progress.task, started_at)]


def test_a_retry_after_a_power_cut_between_a_resume_and_its_first_report_asks_from_the_resume(
    tmp_path: Path,
) -> None:
    with shell_in(tmp_path) as shell:
        progress = shell.start(TaskKind.EXPORT, units=10)
        progress.fail("the disk was full")
        shell.later()
        shell.service.retry_task(shell.member, progress.task)
        shell.later()
        shell.work.resume(progress.task)
        resumed_at = shell.clock.current
        shell.clock.advance(dt.timedelta(days=2))
        shell.service.recover_background_work(shell.member)
        shell.later()

        shell.service.retry_task(shell.member, progress.task)

        assert shell.readings.asked[-1] == (progress.task, resumed_at)


def test_a_second_retry_that_finds_no_event_goes_on_without_the_first_reason(
    tmp_path: Path,
) -> None:
    with shell_in(tmp_path) as shell:
        progress = shell.start(TaskKind.EXPORT, units=10)
        progress.advance(6)
        progress.fail("the disk was full")
        shell.readings.events[progress.task] = RestartReason.ANONYMISATION
        shell.later()
        shell.service.retry_task(shell.member, progress.task)
        first_run = shell.work.resume(progress.task)
        first_run.advance(2)
        first_run.fail("the disk was full")
        del shell.readings.events[progress.task]
        shell.later()

        shell.service.retry_task(shell.member, progress.task)
        retried = shell.task(progress.task)
        shell.work.resume(progress.task)
        resumed = shell.task(progress.task)

        assert (retried.state, retried.restart_reason) == (TaskState.RUNNING, None)
        assert (resumed.restart_reason, resumed.progress.units_done) == (None, 2)
