"""The shell's side of the kernel's one way to start a task and report its progress (QA-9).

``ShellWork`` serves ``BackgroundWork`` of pacha.shared_kernel.work over the shell's own file,
so that every module lists its long work here without writing the shell's file itself (D-1057,
D-1059). A started task is a row of ``background_task`` that the shell lists itself, so a replay
of the records keeps it (pacha.shared_kernel.bus).
"""

import datetime as dt
import sqlite3
import time
import uuid
from collections.abc import Callable
from typing import Final

from pacha.desktop_shell import store
from pacha.desktop_shell.domain import BackgroundTask, HardwareQueue, KeptUnits, TaskSource
from pacha.shared_kernel.enumerations import TaskKind, TaskState
from pacha.shared_kernel.files import OwnFile, to_column
from pacha.shared_kernel.identifiers import PersonId, TaskId
from pacha.shared_kernel.services import TrustedClock
from pacha.shared_kernel.work import HardwareUse, Progress

# A cancelled task shows Stopping until its module reaches a safe point, then Cancelled
# (UC-50 V1.2, E2.1); in both states its module must stop.
_STOP: Final = frozenset({TaskState.STOPPING, TaskState.CANCELLED})


class ShellTaskProgress:
    """The progress report of one task that the shell lists, as ``TaskProgress`` asks.

    The working time grows only while the module reports, by a counter that the computer's clock
    setting cannot move, so the time left never jumps when someone sets the clock (TC-16).
    """

    def __init__(
        self, own: OwnFile, clock: TrustedClock, counter: Callable[[], float], task: TaskId
    ) -> None:
        """Take over the report of a listed task from where its units stand.

        Args:
            own: The shell's own file.
            clock: PACHA's trusted time, which dates each change of state (D-371).
            counter: Seconds from a counter that only moves forward.
            task: The task.

        Raises:
            LookupError: When the list holds no such task.
        """
        self._own = own
        self._clock = clock
        self._counter = counter
        self._task = task
        self._progress = _listed(own, task).progress
        self._since = counter()

    @property
    def task(self) -> TaskId:
        """The identifier of the task in the list of background work."""
        return self._task

    @property
    def progress(self) -> Progress:
        """How far the task got, as its module last reported it or as a retry set it again."""
        return self._progress

    def set_total(self, units_total: int) -> None:
        """Keep the units to do with the task, once its module has counted them (D-1059).

        The time since the last report went into the count, so it never enters the working time;
        the speed and the time left then measure the units alone (QA-9).

        Args:
            units_total: The units to do, never fewer than the units already done.

        Raises:
            ValueError: When the units to do are fewer than the units done.
        """
        # Progress refuses a total below the units done, so the list never shows more done than
        # there is to do; the check comes before the write, so a refused count changes nothing.
        progress = Progress(self._progress.units_done, units_total, self._progress.elapsed)
        with self._own.transaction() as connection:
            connection.execute(
                "UPDATE progress_record SET units_total = ?, reported_at = ? WHERE id = ?",
                (units_total, to_column(self._clock.now()), str(self._task)),
            )
        self._progress = progress
        self._since = self._counter()

    def advance(self, units_done: int) -> bool:
        """Report the whole units finished so far, and learn whether to go on.

        Args:
            units_done: Every whole unit finished since the task began.

        Returns:
            False when the person cancelled the task, so its module stops at this safe point.

        Raises:
            ValueError: When the count falls, or passes the task's total.
        """
        if units_done < self._progress.units_done:
            message = f"{self._task} reported {units_done} units after {self._progress.units_done}"
            raise ValueError(message)
        worked = dt.timedelta(seconds=self._counter() - self._since)
        progress = Progress(units_done, self._progress.units_total, self._progress.elapsed + worked)
        with self._own.transaction() as connection:
            connection.execute(
                "UPDATE progress_record SET units_done = ?, elapsed = ?, reported_at = ?"
                " WHERE id = ?",
                (
                    progress.units_done,
                    to_column(progress.elapsed),
                    to_column(self._clock.now()),
                    str(self._task),
                ),
            )
        self._progress = progress
        self._since += worked.total_seconds()
        return _listed(self._own, self._task).state not in _STOP

    def finish(self, result: str | None = None) -> None:
        """Report that the task ended well.

        Args:
            result: What the task produced, as the list shows it, or None.
        """
        self._end(TaskState.FINISHED, result=result)

    def fail(self, failure: str) -> None:
        """Report that the task failed, so the person may retry it or dismiss it (UC-50 V2, V4).

        Args:
            failure: Why the task failed.
        """
        self._end(TaskState.FAILED, failure=failure)

    def stopped(self) -> None:
        """Report that a cancelled task stopped at its safe point, keeping its whole units."""
        self._end(TaskState.CANCELLED, kept=KeptUnits(self._progress.units_done))

    def work_on(self, subject: uuid.UUID) -> None:
        """Keep one more thing that the task works on, such as a card of an archive (UC-14 V9.4).

        Args:
            subject: What the task now works on, such as a card's identifier.
        """
        with self._own.transaction() as connection:
            store.note_works_on(connection, self._task, subject)

    def _end(
        self,
        state: TaskState,
        *,
        result: str | None = None,
        failure: str | None = None,
        kept: KeptUnits | None = None,
    ) -> None:
        at = self._clock.now()
        with self._own.transaction() as connection:
            # A module ends its task on this computer after the person's cancel or retry, so the
            # end replaces the kept change even when the trusted time has not moved (D-371).
            store.drop_change(connection, self._task)
            store.note_report(connection, self._task, at)
            if kept is not None:
                connection.execute(
                    "UPDATE background_task SET kept = ? WHERE id = ?",
                    (store.kept_column(kept), str(self._task)),
                )
            connection.execute(
                "UPDATE background_task SET state = ?, changed_at = ?, result = ?, failure = ?"
                " WHERE id = ?",
                (state.value, to_column(at), result, failure, str(self._task)),
            )


class ShellWork:
    """Starts the background tasks of every module and lists them in the shell's file.

    ``ShellWork`` serves ``BackgroundWork`` of the shared kernel, which PACHA's start hands to
    each module (C12 of D-1066). Every call runs on the thread that opened the shell's file. The
    core makes one for its whole life, so ``goes_on_here`` can tell the work of this launch from
    what the last launch left (UC-50 V3.1).
    """

    def __init__(
        self, own: OwnFile, clock: TrustedClock, counter: Callable[[], float] = time.monotonic
    ) -> None:
        """Serve the work over the shell's own file.

        Args:
            own: The shell's own file, open for writing.
            clock: PACHA's trusted time, which dates each start and change (D-371).
            counter: Seconds from a counter that only moves forward, for the working time.
        """
        self._own = own
        self._clock = clock
        self._counter = counter
        self._of_this_launch: set[TaskId] = set()

    def start(
        self,
        kind: TaskKind,
        person: PersonId,
        units_total: int | None,
        hardware: HardwareUse = HardwareUse.NONE,
        *,
        works_on: uuid.UUID | None = None,
    ) -> ShellTaskProgress:
        """List a new task at once, so it shows within the second that QA-9 allows.

        Args:
            kind: What the task does.
            person: The person whose act started it.
            units_total: The units to do, or None.
            hardware: How the task uses the hardware that runs the models.
            works_on: What the task works on, such as the card that an import copies, or None.

        Returns:
            The task's progress report.

        Raises:
            ValueError: When the units to do are negative.
        """
        if units_total is not None and units_total < 0:
            message = f"a task has no negative count of units to do, not {units_total}"
            raise ValueError(message)
        task = TaskId(uuid.uuid4())
        with self._own.transaction() as connection:
            store.list_task(
                connection,
                task,
                kind,
                person,
                state=self._first_state(connection, hardware),
                hardware=hardware,
                source=TaskSource.START,
                at=self._clock.now(),
                units_total=units_total,
                works_on=works_on,
            )
        self._of_this_launch.add(task)
        return ShellTaskProgress(self._own, self._clock, self._counter, task)

    def resume(self, task: TaskId, *, waits: bool = False) -> ShellTaskProgress:
        """Run a listed task again, such as one that its person retried.

        A module learns of a retry only when it reads the list, so the person may cancel the
        task before its module resumes it. The resume then keeps the cancel: the first
        ``advance`` answers False, and ``stopped`` ends the task Cancelled (UC-50 V1.2, E2.1).

        A task whose work waits shows Queued. One that waited already keeps its place in the
        queue, and one that had stopped goes behind the tasks that wait, so its place starts now
        (D-1022).

        Args:
            task: The task.
            waits: Whether the task's work waits for its turn, so the list shows it Queued.

        Returns:
            The task's progress report, which goes on from the units already done, or from 0
            when the retry named a reason to start again (UC-50 V2.2).

        Raises:
            LookupError: When the list holds no such task.
        """
        retried = _listed(self._own, task)
        at = self._clock.now()
        with self._own.transaction() as connection:
            store.note_report(connection, task, at)
            if retried.state not in _STOP:
                store.drop_change(connection, task)
            # The retry's reason to start again moves into the task's own row, so the list
            # still says why the task began again from its first unit (UC-50 V2.2).
            state = TaskState.QUEUED if waits else TaskState.RUNNING
            connection.execute(
                "UPDATE background_task SET started_at = CASE WHEN ?1 = ?2 AND state <> ?2"
                " THEN ?3 ELSE started_at END, state = ?1, changed_at = ?3, restart_reason = ?4"
                " WHERE id = ?5",
                (
                    state.value,
                    TaskState.QUEUED.value,
                    to_column(at),
                    to_column(retried.restart_reason),
                    str(task),
                ),
            )
        self._of_this_launch.add(task)
        return ShellTaskProgress(self._own, self._clock, self._counter, task)

    def retried(self, kind: TaskKind) -> list[TaskId]:
        """List the tasks of a kind that a person retried and no module has resumed since.

        Args:
            kind: What the tasks do.

        Returns:
            The tasks, in the order of the retries.
        """
        return store.retried_tasks(self._own.connection, kind)

    def goes_on_here(self, task: TaskId) -> bool:
        """Tell whether a module started or resumed a task since PACHA opened.

        The recovery at the opening asks it, since only the tasks that the last launch left stopped
        with PACHA (UC-50 V3.1, D-1114).

        Args:
            task: The task.

        Returns:
            True for a task of this launch.
        """
        return task in self._of_this_launch

    def holds(self, task: TaskId) -> bool:
        """Tell whether the list still holds a task.

        Args:
            task: The task.

        Returns:
            True while the list holds the task, whatever its state.
        """
        return store.find_task(self._own.connection, task) is not None

    def is_stopping(self, task: TaskId) -> bool:
        """Tell whether a cancelled task still waits for its module to end it.

        Args:
            task: The task.

        Returns:
            True while the list shows the task stopping; False otherwise, also for a task that
            the list no longer holds.
        """
        found = store.find_task(self._own.connection, task)
        return found is not None and found.state is TaskState.STOPPING

    def is_cancelled(self, task: TaskId) -> bool:
        """Tell whether the person cancelled a listed task, or dismissed it after a failure.

        Args:
            task: The task.

        Returns:
            True when the list shows the task cancelled or stopping; False otherwise, also for
            a task that the list no longer holds.
        """
        found = store.find_task(self._own.connection, task)
        return found is not None and found.state in _STOP

    def is_failed(self, task: TaskId) -> bool:
        """Tell whether the list shows a task failed, so that its person may still retry it.

        Args:
            task: The task.

        Returns:
            True when the list shows the task failed; False otherwise, also for a task that the
            list no longer holds.
        """
        found = store.find_task(self._own.connection, task)
        return found is not None and found.state is TaskState.FAILED

    @staticmethod
    def _first_state(connection: sqlite3.Connection, hardware: HardwareUse) -> TaskState:
        # A long run waits while another holds the hardware; a quick request runs ahead of the
        # long runs, which keep their places (S7 of D-1061).
        if (
            hardware is HardwareUse.LONG_RUN
            and HardwareQueue(store.all_tasks(connection)).is_held()
        ):
            return TaskState.QUEUED
        return TaskState.RUNNING


def _listed(own: OwnFile, task: TaskId) -> BackgroundTask:
    found = store.find_task(own.connection, task)
    if found is None:
        message = f"the list of background work holds no task {task}"
        raise LookupError(message)
    return found
