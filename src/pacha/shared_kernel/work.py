"""The one way every module starts a background task and reports its progress (QA-9).

The list of background work lives in the Desktop shell's own file, which only the shell writes
(D-1057, D-1059). A module that runs long work, such as Media's import of a card, therefore
never writes the list itself: it calls ``BackgroundWork.start`` when the work begins and reports
each whole unit it finishes through the ``TaskProgress`` it receives. The shell serves both
protocols, and PACHA's start hands the shell's service to each module (C12 of D-1066). The task
shows in the list as soon as ``start`` returns, well within the second that QA-9 allows. Work
that must count its units first starts with no total and gives it through ``set_total``.

A person may cancel a running task in the list. The work cannot stop in the middle of a unit
without leaving a file half written (UC-50 E2), so ``advance`` answers whether to go on, and a
module that hears «stop» stops at that safe point and calls ``stopped``.
"""

import datetime as dt
import uuid
from collections.abc import Callable
from concurrent import futures
from dataclasses import dataclass
from enum import StrEnum
from typing import Final, Protocol

from pacha.shared_kernel.enumerations import TaskKind
from pacha.shared_kernel.identifiers import PersonId, TaskId

_LOOK_FOR_CLOSING: Final = 0.05
"""The seconds between two looks of waiting work at whether the core closes.

A closing core waits for each thread of long work, so this is the most that a wait adds to it."""


class HardwareUse(StrEnum):
    """How a task uses the hardware that runs the models, which the queue of heavy tasks shares.

    A long run, such as a training run, holds the hardware, so a second long run waits for it.
    A quick request, such as the detection of the sequence an annotator opens, runs ahead of the
    long runs, and the long run keeps its place (S7 of D-1061).
    """

    NONE = "None"
    LONG_RUN = "LongRun"
    QUICK_REQUEST = "QuickRequest"


@dataclass(frozen=True, slots=True)
class Progress:
    """How far a task got: the whole units it finished, of how many, in how much working time.

    Attributes:
        units_done: The whole units finished, such as the files of a card that are copied.
        units_total: The units to do, or None when the work cannot count them beforehand.
        elapsed: The time the task worked on its units, summed over every run of it.
    """

    units_done: int
    units_total: int | None
    elapsed: dt.timedelta

    def __post_init__(self) -> None:
        """Refuse a negative count or time, and more units done than there are.

        Raises:
            ValueError: When a count or the time is negative, or the units done pass the total.
        """
        if self.units_done < 0 or self.elapsed < dt.timedelta(0):
            message = f"progress counts no negative units or time, not {self}"
            raise ValueError(message)
        if self.units_total is not None and not 0 <= self.units_done <= self.units_total:
            message = f"{self.units_done} units done cannot pass the {self.units_total} to do"
            raise ValueError(message)

    @property
    def time_left(self) -> dt.timedelta | None:
        """The time the remaining units take at the speed so far (QA-9).

        For example, 30 of 120 files copied in 10 minutes leave 90 files, which take 30 minutes
        at that speed. The time left is None before the first unit and when the total is unknown,
        since no speed or no remaining count exists then.
        """
        if self.units_total is None or self.units_done == 0:
            return None
        remaining = self.units_total - self.units_done
        # Whole microseconds, so that the same progress gives the same answer on every system.
        microseconds = self.elapsed // dt.timedelta(microseconds=1)
        return dt.timedelta(microseconds=microseconds * remaining // self.units_done)

    @property
    def speed(self) -> float | None:
        """The units finished per second of work, or None before any time has passed."""
        seconds = self.elapsed.total_seconds()
        return None if seconds == 0 else self.units_done / seconds


class TaskProgress(Protocol):
    """The progress report of one running task, which the module that runs the task keeps.

    Every call runs on the thread that opened the Desktop shell's file, because Python's sqlite3
    lets a connection serve only that thread; PACHA's start chooses that thread.
    """

    @property
    def task(self) -> TaskId:
        """The identifier of the task in the list of background work."""

    @property
    def progress(self) -> Progress:
        """How far the task got, so a resumed task goes on after its last whole unit.

        A retry that must start the task again from the beginning, such as one after an
        anonymisation, sets the units done and the working time to 0 (UC-50 V2.2).
        """

    def set_total(self, units_total: int) -> None:
        """Give the running task the units to do, once the module has counted them.

        Media lists a card's import before it reads the card, so the import learns its number of
        files only after the read (QA-9). A later count replaces an earlier one. The time the
        module spent counting stays out of the working time, so the speed and the time left
        measure the units alone: a card read in 5 minutes whose first of 9 files takes 1 minute
        leaves 8 minutes, not 48.

        Args:
            units_total: The units to do, never fewer than the units already done.

        Raises:
            ValueError: When the units to do are fewer than the units done.
        """

    def advance(self, units_done: int) -> bool:
        """Report the whole units finished so far, and learn whether to go on.

        Args:
            units_done: Every whole unit finished since the task began, never fewer than before.

        Returns:
            True to go on; False when the person cancelled the task, so the module stops here,
            at a safe point, and calls ``stopped``.

        Raises:
            ValueError: When the count falls, or passes the task's total.
        """

    def finish(self, result: str | None = None) -> None:
        """Report that the task ended well.

        Args:
            result: What the task produced, as the list shows it, or None.
        """

    def fail(self, failure: str) -> None:
        """Report that the task failed; the person may retry it or dismiss it (UC-50 V2, V4).

        Args:
            failure: Why the task failed, as the list shows it.
        """

    def stopped(self) -> None:
        """Report that a cancelled task stopped at its safe point and kept its whole units."""

    def work_on(self, subject: uuid.UUID) -> None:
        """Name one more thing that the running task works on, such as a card of an archive.

        An archive's import learns its cards only once it has read the archive's tree, so it
        names each card as its copy starts. Another module then finds the archive's task by the
        card through the shell's views (UC-14 V9.4, UC-50).

        Args:
            subject: What the task now works on, such as a card's identifier.
        """


class BackgroundWork(Protocol):
    """Starts the background tasks of every module and lists them on this computer (D-1059)."""

    def start(
        self,
        kind: TaskKind,
        person: PersonId,
        units_total: int | None,
        hardware: HardwareUse = HardwareUse.NONE,
        *,
        works_on: uuid.UUID | None = None,
    ) -> TaskProgress:
        """List a new task and give its progress report to the module that runs it.

        A long run waits, listed as Queued, while another long run holds the hardware.

        Args:
            kind: What the task does, such as an import.
            person: The person whose act started the task, who sees it in her list.
            units_total: The units to do, or None when the work cannot count them beforehand;
                ``TaskProgress.set_total`` gives them once the module has counted them.
            hardware: How the task uses the hardware that runs the models.
            works_on: What the task works on, such as the card that an import copies, so that
                another module finds the task through the shell's views (UC-14 main.4); None
                when nothing asks. The shell lists the task and its subject in one write.

        Returns:
            The task's progress report.
        """

    def resume(self, task: TaskId, *, waits: bool = False) -> TaskProgress:
        """Run a listed task again, such as one that its person retried, and report on it.

        Args:
            task: The task, which the list holds.
            waits: Whether the task's work waits for its turn behind other work of the module, so
                the list shows the task Queued until its module resumes it again (D-1022).

        Returns:
            The task's progress report. Its ``progress`` keeps the units already done, or
            starts at 0 when the retry named a reason to start again (UC-50 V2.2). Its first
            ``advance`` answers False when the person cancelled the task after the retry.

        Raises:
            LookupError: When the list holds no such task.
        """

    def retried(self, kind: TaskKind) -> list[TaskId]:
        """List the tasks of a kind that a person retried and no module has resumed since.

        The list tells no module of a retry, so the module asks after each call of the window and
        resumes each task that it finds (UC-50 V2, D-1114).

        Args:
            kind: What the tasks do.

        Returns:
            The tasks, in the order of the retries.
        """

    def holds(self, task: TaskId) -> bool:
        """Tell whether the list still holds a task.

        An update of PACHA that changes the shell's tables empties the list (S2 of D-1061). A
        module that keeps something for a task drops it then, since nobody can retry or dismiss
        that task any more.

        Args:
            task: The task.

        Returns:
            True while the list holds the task, whatever its state.
        """

    def is_stopping(self, task: TaskId) -> bool:
        """Tell whether a cancelled task still waits for its module to end it (UC-50 E2.1).

        A module ends such a task through ``resume``, then ``stopped``. A dismissed task has
        ended already, and ending it again would clear the reason of its failure.

        Args:
            task: The task.

        Returns:
            True while the list shows the task stopping; False otherwise, also for a task that
            the list no longer holds.
        """

    def is_cancelled(self, task: TaskId) -> bool:
        """Tell whether the person cancelled a listed task, or dismissed it after a failure.

        A module reads it before it resumes a task of its own. A dismissed upload stays listed
        as cancelled, with its daily reminder, until the person starts it again, and its files
        wait until then (UC-50 V4.2, V5; D-936). A task cancelled while its module was not
        running it shows stopping, and the module ends it through ``resume``, then ``stopped``.

        Args:
            task: The task.

        Returns:
            True when the list shows the task cancelled or stopping; False otherwise, also for
            a task that the list no longer holds.
        """

    def is_failed(self, task: TaskId) -> bool:
        """Tell whether the list shows a task failed, so that its person may still retry it.

        A module that ended its task as failed learns two things here. The task runs again once
        its person retried it, since a retry writes no record and calls no module (UC-50 V2). The
        list holds the task no more once an update of PACHA changed the shell's tables, which
        empties the list (S2 of D-1061). Nobody can retry such a task, so its module starts the
        work again by itself.

        Args:
            task: The task.

        Returns:
            True when the list shows the task failed; False otherwise, also for a task that the
            list no longer holds.
        """


class ThreadApart(Protocol):
    """What work that runs on a thread of its own uses to reach the core's thread.

    Such work, such as the upload of a card's files, may read files and call outside services,
    but it never writes a module file or the list of background work, because Python's sqlite3
    lets a connection serve only the core's thread. It hands each such write back instead.
    """

    def hand_back(self, step: Callable[[], None]) -> None:
        """Queue a step that the core's thread runs soon, in the order handed back.

        Args:
            step: The write, such as noting a file and advancing its task.
        """

    def hand_back_conclusion(self, step: Callable[[], None]) -> None:
        """Queue the step that records an effect outside PACHA's files, which a closing core runs.

        A closing core drops the steps of ``hand_back`` that still wait, since the work's next run
        takes up what they would have written. Dropping fails when the work already changed
        something outside PACHA's files that no next run can undo, such as a package that
        reached its destination: its records must follow, or no record names it. Hand back such
        a step with this method, after the effect, and the core runs it on its thread before the
        files close, after the conclusions that the work handed back before it.

        Args:
            step: The write that the finished effect owes, such as the records of a package.
        """

    @property
    def stopping(self) -> bool:
        """Whether the core is closing, so the work stops after the unit in hand."""


class WorkApart(Protocol):
    """Runs long work on a thread of its own, so the core's thread stays free (D-1059).

    The core's thread runs every call of the local API and every exchange one at a time. A card
    of 2,412 files that goes up at one file per second would hold it 40 minutes, so the window
    would get no answer and no record would travel meanwhile (D-575, D-379).
    """

    def runs(self, name: str) -> bool:
        """Tell whether work of a name still runs, its last handed-back step included.

        Args:
            name: What the work does.
        """

    def run_apart(self, name: str, work: Callable[[ThreadApart], None]) -> bool:
        """Start work on a thread of its own, unless work of that name still runs.

        The name counts as running until the last step that its work handed back has run on the
        core's thread, so a later start never reads the module's file before those writes.

        Args:
            name: What the work does, such as «media upload»; one such work runs at a time.
            work: The work, which receives its way back to the core's thread.

        Returns:
            True when the work started; False when work of that name still runs.
        """


class CoreClosingError(Exception):
    """The core closes, so work apart stops here and its next run goes on (QA-9)."""


class SameThread(ThreadApart):
    """Runs each step at once, for long work that a caller runs on the core's thread itself.

    The same code then serves both ways to run the work: apart, as the running core starts it,
    and on the caller's thread, where no other thread waits for an answer.
    """

    def hand_back(self, step: Callable[[], None]) -> None:
        """Run the step.

        Args:
            step: The write.
        """
        step()

    def hand_back_conclusion(self, step: Callable[[], None]) -> None:
        """Run the step.

        Args:
            step: The write that the finished effect owes.
        """
        step()

    @property
    def stopping(self) -> bool:
        """Whether the core is closing, which it cannot do while this work holds its thread."""
        return False


def answer_of[T](apart: ThreadApart, step: Callable[[], T]) -> T:
    """Let the core's thread run a step of work apart, and wait for what the step gives.

    Work that brings files into memory waits for each step, so no second file arrives while the
    first still waits to be written. For example, a download of 120 photos holds one photo in
    memory while the core's thread runs a long exchange (D-1059).

    Args:
        apart: The work's way back to the core's thread.
        step: What only the core's thread may do, such as a read or a write of a module's file.

    Returns:
        What the step gave.

    Raises:
        CoreClosingError: When the core closes before the step ran. The step then never runs.
        Exception: The step's own error, which ends the work unless the work handles it.
    """
    answer: futures.Future[T] = futures.Future()

    def run() -> None:
        try:
            answer.set_result(step())
        # pylint: disable-next=broad-exception-caught  # The waiting work receives every failure.
        except Exception as failure:  # noqa: BLE001  # The waiting work receives every failure.
            answer.set_exception(failure)

    apart.hand_back(run)
    while not answer.done():
        # A closing core has run its last step, so an answer that is missing now never comes.
        if apart.stopping and not answer.done():
            message = "the core closes, so the step waits for the work's next run"
            raise CoreClosingError(message)
        futures.wait([answer], timeout=_LOOK_FOR_CLOSING)
    return answer.result()
