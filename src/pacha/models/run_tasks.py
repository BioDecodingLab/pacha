"""The tasks that show this computer's inference runs in the list of background work (D-1059, QA-9).

The line of runs decides and the list follows (IR14 of docs/design/models-and-datasets.md). The
line first saves a run's record and only then lets the list show the run's new state. The record
goes to the outbox and the task to the shell's own file, so a full disk or a lock can refuse one of
the two writes alone. ``RunTasks`` therefore keeps each step that the list refused, and the line
repeats it at its next look, so the list never contradicts a run's record for long (UC-50).
"""

import contextlib
import logging
import uuid
from collections.abc import Callable
from typing import Final

from pacha.models.line_runs import LineRun
from pacha.models.stored_runs import task_of_run
from pacha.models.worker_messages import JobKind
from pacha.shared_kernel.enumerations import InferenceRunState, TaskKind
from pacha.shared_kernel.files import OwnFile
from pacha.shared_kernel.identifiers import InferenceRunId, TaskId
from pacha.shared_kernel.work import BackgroundWork, HardwareUse, TaskProgress

_LOG: Final = logging.getLogger(__name__)

RUN_ENDED: Final = "La ejecución terminó y no puede continuar; hay que iniciar una nueva"
"""What the list says when a person retries there a run that no retry continues (UC-33 E3)."""

RUN_NOT_FOUND: Final = (
    "PACHA ya no sabe a qué ejecución corresponde esta tarea; reintenta la ejecución en"
    " «Informe de ejecuciones del modelo»"
)
"""What the list says on a retry once an update lost the link from a task to its run (S2 of D-1061).

The run may still wait for a retry, so the text sends the person to the report, which lists it."""

RUN_NOT_RECORDED: Final = (
    "PACHA no encuentra el registro de esta ejecución y no puede continuarla; hay que iniciar una"
    " nueva"
)
"""What the list says on a retry of a run that the module's file does not hold.

The task then names a run whose record never reached the file, so nothing tells what it ran."""

FILES_UNUSABLE: Final = "Los archivos del modelo faltan o están dañados en esta computadora"
"""What the list says when a run cannot go on without its detector's files (S6 of D-1061)."""

WORKER_NOT_STARTED: Final = (
    "PACHA no pudo iniciar pacha-worker, el programa que ejecuta los modelos"
)
"""What the list says when the worker's program is missing, as after a virus scanner took it."""

type TaskEnd = Callable[[TaskProgress], None]
"""How a task ends in the list: ``finished``, ``stopped``, or what ``failed`` gives."""


def finished(progress: TaskProgress) -> None:
    """End a task whose run finished.

    Args:
        progress: The report on the task.
    """
    progress.finish()


def stopped(progress: TaskProgress) -> None:
    """End a task whose run a person cancelled or a new run took over (UC-50 V1.2).

    Args:
        progress: The report on the task.
    """
    progress.stopped()


def failed(reason: str) -> TaskEnd:
    """Give the end of a task whose run failed.

    Args:
        reason: Why, as the list shows it to the person.

    Returns:
        The end, which ``RunTasks`` applies to the task.
    """
    return lambda progress: progress.fail(reason)


class RunTasks:
    """Shows each run of the line as one task, and repeats what the list refused (IR21).

    No method raises when the list refuses a step, because the run's record already says what
    happened, and stopping there would leave a recorded run with no worker (D-577). Every method
    runs on the core's thread, the one that opened the module's file and the shell's.
    """

    def __init__(self, own: OwnFile, work: BackgroundWork) -> None:
        """Keep the module's file, which knows the task of each run, and the list.

        Args:
            own: The module's own file, open for writing.
            work: The list of background work.
        """
        self._own = own
        self._work = work
        # The last step of a run says all that the list must show of it, so a newer step takes
        # the place of the refused one.
        self._refused: dict[uuid.UUID, Callable[[], object]] = {}

    def task_to_resume(self, run: InferenceRunId) -> TaskId | None:
        """Give the task that goes on showing a stored run, so one task shows its whole life.

        Args:
            run: The run.

        Returns:
            The task, or None when the run needs a new one. An update that replaced the module's
            file lost the link to the task (S2 of D-1061). A person who dismissed the task of an
            interrupted run discarded it whole, and a later retry in the report starts the work
            again (UC-50 V4.2).
        """
        task = task_of_run(self._own.connection, run)
        return None if task is None or self._work.is_cancelled(task) else task

    def is_cancelled(self, run: LineRun) -> bool:
        """Tell whether the list shows the run's task cancelled or stopping (UC-50 V1.2).

        Args:
            run: The run.

        Returns:
            False also for a run that the list does not show yet.
        """
        return run.task is not None and self._work.is_cancelled(run.task)

    def retried(self) -> list[TaskId]:
        """List the tasks of inference runs that a person retried in the list (UC-50 V2).

        Returns:
            The tasks, in the order of the retries.
        """
        return self._work.retried(TaskKind.INFERENCE)

    def show(self, run: LineRun) -> None:
        """Show a run Queued while it waits and Running once its turn came.

        Args:
            run: The run, whose record already gives that state.
        """
        self._step(run.body.id, lambda: self._list(run))

    def end(self, run: LineRun, end: TaskEnd) -> None:
        """End the task of a run that the line holds.

        Args:
            run: The run, whose end is recorded.
            end: How the task ends.
        """

        def step() -> None:
            # A run may end before the list took its start, and its person still learns how.
            end(self._list(run) if run.progress is None else run.progress)

        self._step(run.body.id, step)

    def end_left(self, task: TaskId, run: InferenceRunId | None, end: TaskEnd) -> None:
        """End a task whose run the line does not hold.

        Args:
            task: The task.
            run: Its run, or None when the module's file knows of none.
            end: How the task ends.
        """

        def step() -> None:
            # An update that replaced the shell's file lost the task with it (S2 of D-1061).
            with contextlib.suppress(LookupError):
                end(self._work.resume(task))

        self._step(task if run is None else run, step)

    def repeat_refused(self) -> None:
        """Repeat each step that the list refused, which costs nothing when it refused none."""
        for subject, step in list(self._refused.items()):
            self._step(subject, step)

    def _step(self, subject: uuid.UUID, step: Callable[[], object]) -> None:
        """Let the list take a step, or keep the step for the next look."""
        try:
            step()
        # pylint: disable-next=broad-exception-caught  # The run goes on whatever the list refuses.
        except Exception as refusal:  # noqa: BLE001  # The run goes on whatever the list refuses.
            # A look follows each call of the window, so the log hears of a refusal once (QA-5).
            if subject not in self._refused:
                _LOG.warning("The list did not take the state of a run: %s", type(refusal).__name__)
            self._refused[subject] = step
        else:
            self._refused.pop(subject, None)

    def _list(self, run: LineRun) -> TaskProgress:
        """List the run in the state of its record, on the task that it already has if any.

        A repeated call goes on with the task that the first one listed, so a step refused halfway
        never lists a run twice.
        """
        waits = run.body.state is InferenceRunState.QUEUED
        progress = self._resumed(run, waits=waits)
        if progress is None:
            hardware = (
                HardwareUse.QUICK_REQUEST
                if run.sheet.kind is JobKind.RECOMPUTE
                else HardwareUse.LONG_RUN
            )
            started = self._work.start(TaskKind.INFERENCE, run.author, len(run.media), hardware)
            run.task = started.task
            # The shell picks a first state from the tasks that it lists, such as one that the
            # last launch left Running, while only the line knows whether the run waits (D-1114).
            progress = self._work.resume(started.task, waits=waits)
        # No record carries the shell's task of a run, so this file keeps it (UC-14 main.4).
        with self._own.transaction() as connection:
            connection.execute(
                "INSERT OR REPLACE INTO run_task VALUES (?, ?)", (str(run.body.id), str(run.task))
            )
        # An import since a cut may have added media, and a removed copy takes some away, while
        # the units already done stay counted (UC-14 V1, D-577).
        progress.set_total(max(len(run.media), progress.progress.units_done))
        run.progress = progress
        run.report()
        return progress

    def _resumed(self, run: LineRun, *, waits: bool) -> TaskProgress | None:
        """Resume the run's task, unless it has none or an update of the shell's file lost it."""
        if run.task is None:
            return None
        with contextlib.suppress(LookupError):
            return self._work.resume(run.task, waits=waits)
        return None
