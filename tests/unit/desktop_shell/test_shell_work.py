"""The kernel's way to start a task, as the shell serves it over its own file (QA-9)."""

import datetime as dt
import tempfile
import uuid
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from pacha.desktop_shell import store
from pacha.desktop_shell.domain import KeptUnits
from pacha.desktop_shell.service import DesktopShell
from pacha.desktop_shell.tables import open_own_file
from pacha.desktop_shell.work import ShellWork
from pacha.shared_kernel.enumerations import RestartReason, TaskKind, TaskState
from pacha.shared_kernel.files import OwnFile
from pacha.shared_kernel.identifiers import PersonId, TaskId
from pacha.shared_kernel.services import MarkedTime, TimeMark
from pacha.shared_kernel.work import HardwareUse, Progress
from tests.support.clock import START
from tests.support.desktop_shell import FakeDiskLock, FakeReadings, FakeViews, shell_in
from tests.support.releases import FakeReleases

_MEMBER = PersonId(uuid.UUID("0f6b3c1a-8d2e-4a57-b9c4-71e2d5a8f603"))


class _StepBackClock:
    """A trusted time that goes back a second at each reading.

    PACHA's clock reads a storage's whole-second Date header again at each exchange, so its time
    can step back by up to a second between two readings (D-371).
    """

    def __init__(self) -> None:
        self._current = START

    def now(self) -> dt.datetime:
        self._current -= dt.timedelta(seconds=1)
        return self._current

    def marked_now(self) -> MarkedTime:
        return MarkedTime(self.now(), TimeMark.CHECKED)


def test_a_started_task_shows_running_with_its_progress_and_time_left(tmp_path: Path) -> None:
    with shell_in(tmp_path) as shell:
        progress = shell.start(units=120)
        shell.later(10)

        go_on = progress.advance(30)

        task = shell.task(progress.task)
        assert go_on
        assert (task.state, task.progress.units_done) == (TaskState.RUNNING, 30)
        assert task.progress.time_left is not None
        assert task.progress.time_left.total_seconds() == 30 * 60


def test_a_long_run_waits_while_another_holds_the_hardware_and_a_quick_request_does_not(
    tmp_path: Path,
) -> None:
    with shell_in(tmp_path) as shell:
        shell.start(TaskKind.TRAINING, hardware=HardwareUse.LONG_RUN)

        second = shell.start(TaskKind.INFERENCE, hardware=HardwareUse.LONG_RUN)
        quick = shell.start(TaskKind.INFERENCE, hardware=HardwareUse.QUICK_REQUEST)

        assert shell.task(second.task).state is TaskState.QUEUED
        assert shell.task(quick.task).state is TaskState.RUNNING


def test_a_cancelled_running_task_stops_at_its_next_safe_point_keeping_its_units(
    tmp_path: Path,
) -> None:
    with shell_in(tmp_path) as shell:
        progress = shell.start(units=10)
        progress.advance(3)
        shell.later()
        shell.service.cancel_task(shell.member, progress.task)
        assert shell.task(progress.task).state is TaskState.STOPPING
        shell.later()

        go_on = progress.advance(4)
        progress.stopped()

        task = shell.task(progress.task)
        assert not go_on
        assert (task.state, task.kept) == (TaskState.CANCELLED, KeptUnits(4))


def test_a_cancelled_task_that_stops_while_the_clock_stands_still_shows_cancelled(
    tmp_path: Path,
) -> None:
    with shell_in(tmp_path) as shell:
        progress = shell.start(units=10)
        progress.advance(3)
        shell.service.cancel_task(shell.member, progress.task)

        go_on = progress.advance(4)
        progress.stopped()

        task = shell.task(progress.task)
        assert not go_on
        assert (task.state, task.kept) == (TaskState.CANCELLED, KeptUnits(4))


def test_a_retried_task_that_fails_while_the_clock_stands_still_shows_failed(
    tmp_path: Path,
) -> None:
    with shell_in(tmp_path) as shell:
        progress = shell.start(units=10)
        progress.fail("the card was removed")
        shell.service.retry_task(shell.member, progress.task)

        resumed = shell.work.resume(progress.task)
        resumed.fail("the card was removed again")

        assert shell.task(progress.task).state is TaskState.FAILED


def test_each_report_and_command_shows_in_turn_while_the_clock_steps_back(tmp_path: Path) -> None:
    with open_own_file(tmp_path) as own:
        clock = _StepBackClock()
        work = ShellWork(own, clock, counter=lambda: 0.0)
        progress = work.start(TaskKind.IMPORT, _MEMBER, 10)
        views = FakeViews()
        service = DesktopShell(
            own,
            clock,
            FakeDiskLock(),
            FakeReadings({_MEMBER}),
            people=views.people,
            pending_work=views.pending_work,
            search=views.search,
            releases=FakeReleases().parts(),
            goes_on_here=work.goes_on_here,
        )
        shown: list[TaskState] = []

        progress.fail("the card was removed")
        shown.append(_state(own, progress.task))
        service.retry_task(_MEMBER, progress.task)
        shown.append(_state(own, progress.task))
        work.resume(progress.task).finish("10 files")
        shown.append(_state(own, progress.task))

        assert shown == [TaskState.FAILED, TaskState.RUNNING, TaskState.FINISHED]


def test_a_resumed_task_runs_and_its_time_left_counts_the_time_of_every_run(
    tmp_path: Path,
) -> None:
    with shell_in(tmp_path) as shell:
        progress = shell.start(units=10)
        began = shell.task(progress.task).started_at
        shell.later(6)
        progress.advance(6)
        progress.fail("the card was removed")
        shell.later(60)
        shell.service.retry_task(shell.member, progress.task)
        shell.later()

        resumed = shell.work.resume(progress.task)
        state = shell.task(progress.task).state
        shell.later(2)
        resumed.advance(8)

        assert state is TaskState.RUNNING
        # Only a task whose work waits takes a new place in the queue (D-1022).
        assert shell.task(progress.task).started_at == began
        assert resumed.progress == Progress(8, 10, dt.timedelta(minutes=8))
        assert shell.task(progress.task).progress.time_left == dt.timedelta(minutes=2)


def test_a_queued_retry_runs_when_its_module_resumes_it_and_holds_the_hardware(
    tmp_path: Path,
) -> None:
    with shell_in(tmp_path) as shell:
        failed = shell.start(TaskKind.INFERENCE, hardware=HardwareUse.LONG_RUN)
        failed.fail("the worker stopped")
        holder = shell.start(TaskKind.TRAINING, hardware=HardwareUse.LONG_RUN)
        shell.service.retry_task(shell.member, failed.task)
        queued = shell.task(failed.task).state
        holder.finish("model 4")
        shell.later()

        shell.work.resume(failed.task)
        later = shell.start(TaskKind.EVALUATION, hardware=HardwareUse.LONG_RUN)

        assert queued is TaskState.QUEUED
        assert shell.task(failed.task).state is TaskState.RUNNING
        assert shell.task(later.task).state is TaskState.QUEUED


def test_a_resumed_task_whose_work_waits_goes_behind_the_tasks_that_wait(tmp_path: Path) -> None:
    # The queue goes by the start of each task, so a task that had stopped starts its place anew
    # and one that waited already keeps its place (D-1022).
    with shell_in(tmp_path) as shell:
        stopped = shell.start(TaskKind.INFERENCE, hardware=HardwareUse.LONG_RUN)
        waited = shell.start(TaskKind.INFERENCE, hardware=HardwareUse.LONG_RUN)
        waited_since = shell.task(waited.task).started_at
        stopped.fail("the power failed")
        shell.later()

        for task in (stopped.task, waited.task):
            shell.work.resume(task, waits=True)

        assert shell.task(waited.task).started_at == waited_since
        assert shell.task(stopped.task).started_at == shell.clock.now()
        assert {shell.task(task).state for task in (stopped.task, waited.task)} == {
            TaskState.QUEUED
        }


def test_a_module_finds_each_retry_of_its_kind_until_it_resumes_the_task(tmp_path: Path) -> None:
    # Nothing tells a module of a retry in the list, so the module asks for them (UC-50 V2).
    with shell_in(tmp_path) as shell:
        kinds = (TaskKind.INFERENCE, TaskKind.TRAINING, TaskKind.INFERENCE, TaskKind.INFERENCE)
        first, training, second, untouched = (shell.start(kind) for kind in kinds)
        for progress in (first, training, second, untouched):
            progress.fail("the worker stopped")
        for progress in (second, training, first):
            shell.later()
            shell.service.retry_task(shell.member, progress.task)

        assert shell.work.retried(TaskKind.INFERENCE) == [second.task, first.task]
        shell.work.resume(second.task)
        assert shell.work.retried(TaskKind.INFERENCE) == [first.task]


def test_the_recovery_leaves_alone_the_work_of_this_launch(tmp_path: Path) -> None:
    # The first run that waited starts before the window asks for the recovery (D-1022, UC-50
    # V3.1), and a task that PACHA began since it opened never stopped.
    with shell_in(tmp_path) as shell:
        left, resumed = (shell.start(TaskKind.INFERENCE) for _ in range(2))
        shell.launch_again()
        shell.work.resume(resumed.task)
        begun = shell.start(TaskKind.EXPORT)

        shell.service.recover_background_work(shell.member)

        states = [shell.task(progress.task).state for progress in (left, resumed, begun)]
        assert states == [TaskState.INTERRUPTED, TaskState.RUNNING, TaskState.RUNNING]


# A retried task that runs at once shows Stopping once cancelled, and a queued one Cancelled at
# once; both must stop when their module resumes them (UC-50 V1.2, E2.1).
@pytest.mark.parametrize(
    ("hardware", "cancelled"),
    [(HardwareUse.NONE, TaskState.STOPPING), (HardwareUse.LONG_RUN, TaskState.CANCELLED)],
)
def test_a_cancel_after_the_retry_stays_when_the_module_resumes_and_stops_the_task(
    tmp_path: Path, hardware: HardwareUse, cancelled: TaskState
) -> None:
    with shell_in(tmp_path) as shell:
        progress = shell.start(TaskKind.INFERENCE, units=10, hardware=hardware)
        progress.advance(4)
        progress.fail("the worker stopped")
        shell.start(TaskKind.TRAINING, hardware=HardwareUse.LONG_RUN)
        shell.service.retry_task(shell.member, progress.task)
        shell.service.cancel_task(shell.member, progress.task)

        resumed = shell.work.resume(progress.task)
        shown = shell.task(progress.task).state
        go_on = resumed.advance(4)
        resumed.stopped()

        task = shell.task(progress.task)
        assert shown is cancelled
        assert not go_on
        assert (task.state, task.kept) == (TaskState.CANCELLED, KeptUnits(4))


def test_a_retry_after_an_event_since_the_stop_reports_again_from_the_first_unit(
    tmp_path: Path,
) -> None:
    with shell_in(tmp_path) as shell:
        progress = shell.start(units=10)
        shell.later(6)
        progress.advance(6)
        progress.fail("the card was removed")
        shell.readings.events[progress.task] = RestartReason.ACCESS_CHANGED
        shell.later()
        shell.service.retry_task(shell.member, progress.task)

        resumed = shell.work.resume(progress.task)
        start = resumed.progress
        shell.later()
        resumed.advance(1)

        task = shell.task(progress.task)
        assert start == Progress(0, 10, dt.timedelta(0))
        assert task.restart_reason is RestartReason.ACCESS_CHANGED
        assert task.progress.time_left == dt.timedelta(minutes=9)


def test_a_retried_task_resumes_and_its_end_shows_over_the_retry(tmp_path: Path) -> None:
    with shell_in(tmp_path) as shell:
        progress = shell.start(units=10)
        progress.advance(6)
        progress.fail("the card was removed")
        shell.later()
        shell.service.retry_task(shell.member, progress.task)
        shell.later()

        resumed = shell.work.resume(progress.task)
        resumed.advance(10)
        shell.later()
        resumed.finish("10 files")

        assert shell.task(progress.task).state is TaskState.FINISHED


@pytest.mark.parametrize("count", [-1, 11])
def test_a_report_refuses_a_count_that_falls_or_passes_the_total(
    tmp_path: Path, count: int
) -> None:
    with shell_in(tmp_path) as shell:
        progress = shell.start(units=10)
        progress.advance(0)

        with pytest.raises(ValueError, match="units"):
            progress.advance(count)


def test_the_work_refuses_a_negative_total_and_an_unknown_task(tmp_path: Path) -> None:
    with shell_in(tmp_path) as shell:
        with pytest.raises(ValueError, match="negative"):
            shell.work.start(TaskKind.IMPORT, shell.member, -1)
        with pytest.raises(LookupError, match="no task"):
            shell.work.resume(TaskId(shell.member))
        with pytest.raises(LookupError, match="no task"):
            shell.service.cancel_task(shell.member, TaskId(shell.member))


def test_a_task_counted_after_its_start_shows_its_total_and_a_time_left_without_the_count(
    tmp_path: Path,
) -> None:
    with shell_in(tmp_path) as shell:
        progress = shell.work.start(TaskKind.IMPORT, shell.member, None)
        uncounted = shell.task(progress.task).progress
        shell.later(5)

        progress.set_total(9)
        counted = shell.task(progress.task)
        shell.later(1)
        progress.advance(1)

        assert uncounted.units_total is None
        assert (counted.progress.units_done, counted.progress.units_total) == (0, 9)
        assert counted.progress.time_left is None
        # The count is a report, so a retry asks for the acts since the count (UC-50 V2.2).
        assert counted.reported_at == shell.clock.now() - dt.timedelta(minutes=1)
        # The first of 9 units took 1 minute, so 8 minutes are left; the 5 minutes of the count
        # did no unit (QA-9).
        assert shell.task(progress.task).progress == Progress(1, 9, dt.timedelta(minutes=1))
        assert shell.task(progress.task).progress.time_left == dt.timedelta(minutes=8)


def test_a_total_equal_to_the_units_done_leaves_no_time(tmp_path: Path) -> None:
    with shell_in(tmp_path) as shell:
        progress = shell.work.start(TaskKind.IMPORT, shell.member, None)
        shell.later(3)
        progress.advance(3)

        progress.set_total(3)

        assert shell.task(progress.task).progress.units_total == 3
        assert shell.task(progress.task).progress.time_left == dt.timedelta(0)


def test_a_total_below_the_units_done_is_refused_and_changes_nothing(tmp_path: Path) -> None:
    with shell_in(tmp_path) as shell:
        progress = shell.work.start(TaskKind.IMPORT, shell.member, None)
        shell.later(3)
        progress.advance(3)
        before = shell.snapshot()

        with pytest.raises(ValueError, match="units"):
            progress.set_total(2)

        assert shell.snapshot() == before
        assert progress.progress.units_total is None


def test_a_later_count_replaces_a_known_total(tmp_path: Path) -> None:
    with shell_in(tmp_path) as shell:
        progress = shell.start(units=10)
        shell.later(4)
        progress.advance(4)

        progress.set_total(12)
        shell.later(4)
        progress.advance(8)

        # 8 of 12 units in 8 minutes leave 4 units, which take 4 minutes.
        assert shell.task(progress.task).progress == Progress(8, 12, dt.timedelta(minutes=8))
        assert shell.task(progress.task).progress.time_left == dt.timedelta(minutes=4)


def test_a_resumed_task_keeps_the_total_its_module_counted(tmp_path: Path) -> None:
    with shell_in(tmp_path) as shell:
        progress = shell.work.start(TaskKind.IMPORT, shell.member, None)
        progress.set_total(9)
        shell.later()
        progress.advance(2)
        progress.fail("the card was removed")
        shell.service.retry_task(shell.member, progress.task)

        resumed = shell.work.resume(progress.task)

        assert resumed.progress.units_total == 9
        with pytest.raises(ValueError, match="units"):
            resumed.advance(10)


@settings(max_examples=40, deadline=None)
@given(
    units_done=st.integers(min_value=0, max_value=50),
    units_total=st.integers(min_value=-1, max_value=60),
    minutes=st.integers(min_value=0, max_value=600),
)
def test_a_count_shows_whenever_it_reaches_the_units_done_and_is_refused_otherwise(
    units_done: int, units_total: int, minutes: int
) -> None:
    with tempfile.TemporaryDirectory() as folder, shell_in(Path(folder)) as shell:
        progress = shell.work.start(TaskKind.IMPORT, shell.member, None)
        shell.later(minutes)
        progress.advance(units_done)
        worked = dt.timedelta(minutes=minutes)

        if units_total < units_done:
            with pytest.raises(ValueError, match="units"):
                progress.set_total(units_total)
            expected = Progress(units_done, None, worked)
        else:
            progress.set_total(units_total)
            expected = Progress(units_done, units_total, worked)

        assert shell.task(progress.task).progress == expected
        assert progress.progress == expected


def test_a_card_that_a_task_names_twice_keeps_one_row_beside_its_other_cards(
    tmp_path: Path,
) -> None:
    # An archive may hold two folders of one name, such as one station's card of two seasons.
    # Both give one card identifier, so the archive's import names that card twice (UC-14 V9.4).
    card = uuid.UUID("2b7e4f10-6c3a-4d85-9e21-8a5c0f7b3d14")
    other = uuid.UUID("9c1d5e82-3f4b-4a67-b0d8-6e2f1a9c4b57")
    with shell_in(tmp_path) as shell:
        progress = shell.work.start(TaskKind.IMPORT, shell.member, None, works_on=card)

        progress.work_on(card)
        progress.work_on(other)

        rows = shell.own.connection.execute(
            "SELECT task, works_on FROM task_works_on ORDER BY works_on"
        ).fetchall()
        assert rows == [(str(progress.task), str(card)), (str(progress.task), str(other))]


def _state(own: OwnFile, task: TaskId) -> TaskState:
    found = store.find_task(own.connection, task)
    assert found is not None, f"the list holds no task {task}"
    return found.state
