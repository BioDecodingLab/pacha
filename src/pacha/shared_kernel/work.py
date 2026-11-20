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
from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol

from pacha.shared_kernel.enumerations import TaskKind
from pacha.shared_kernel.identifiers import PersonId, TaskId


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


class BackgroundWork(Protocol):
    """Starts the background tasks of every module and lists them on this computer (D-1059)."""

    def start(
        self,
        kind: TaskKind,
        person: PersonId,
        units_total: int | None,
        hardware: HardwareUse = HardwareUse.NONE,
    ) -> TaskProgress:
        """List a new task and give its progress report to the module that runs it.

        A long run waits, listed as Queued, while another long run holds the hardware.

        Args:
            kind: What the task does, such as an import.
            person: The person whose act started the task, who sees it in her list.
            units_total: The units to do, or None when the work cannot count them beforehand;
                ``TaskProgress.set_total`` gives them once the module has counted them.
            hardware: How the task uses the hardware that runs the models.

        Returns:
            The task's progress report.
        """

    def resume(self, task: TaskId) -> TaskProgress:
        """Run a listed task again, such as one that its person retried, and report on it.

        Args:
            task: The task, which the list holds.

        Returns:
            The task's progress report. Its ``progress`` keeps the units already done, or
            starts at 0 when the retry named a reason to start again (UC-50 V2.2). Its first
            ``advance`` answers False when the person cancelled the task after the retry.

        Raises:
            LookupError: When the list holds no such task.
        """
