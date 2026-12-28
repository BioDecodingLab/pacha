"""The copies that run apart from the core's thread, and how their reports reach the shell's file.

A package of a new version weighs a few hundred megabytes, and the core runs every call on one
thread (D-1056). A copy on that thread would hold the window's reads, the person's cancel and
every exchange for minutes, so the copy runs on a thread of its own and the call that started it
returns at once (UC-10 V5.2, UC-10 E6.1; D-592, D-1059). Python's sqlite3 lets a connection serve
only the thread that opened it (D-1057), so the copy never writes the shell's file. It keeps its
count of bytes and its end in memory, and the core's thread delivers them to the task's progress
report, as the kernel's work asks (pacha.shared_kernel.work). A beat of the core's clock delivers
the bytes about once a second. A read of the list delivers only the copies that ended, because a
write during a read would name the list and ask the window to read it again without end (QA-9,
D-1059).
"""

import logging
import threading
from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import Final

from pacha.shared_kernel.enumerations import TaskState
from pacha.shared_kernel.identifiers import TaskId
from pacha.shared_kernel.work import TaskProgress

_LOG: Final = logging.getLogger(__name__)

CLOSING_WAIT: Final = 5.0
"""Seconds that closing the core waits for each copy to stop at its next chunk."""

type Report = Callable[[int], bool]
"""What a copy calls with the bytes copied so far; False tells it to stop at its safe point."""


@dataclass(frozen=True, slots=True)
class Ended:
    """How a copy ended, which its task shows once the core's thread delivers it.

    Attributes:
        state: Finished, Failed or Cancelled.
        text: What a finished copy produced or why a failed one failed; None for a cancelled one.
    """

    state: TaskState
    text: str | None = None


type Copying = Callable[[Report], Ended]
"""What runs on the copy's thread: it copies, calls the report and says how it ended."""


@dataclass(frozen=True, slots=True)
class _Reached:
    """What a copy reached, which its thread replaces whole and the core's thread reads whole.

    Attributes:
        done: The bytes copied so far, never fewer than an earlier report.
        ended: How the copy ended, or None while it runs.
    """

    done: int
    ended: Ended | None = None


class Copy:
    """One copy on a thread of its own, whose bytes and end the core's thread delivers.

    The thread starts with the object. ``deliver`` and ``stop`` run on the core's thread, which
    alone writes the shell's file.
    """

    def __init__(self, progress: TaskProgress, copying: Copying, lost: str) -> None:
        """Start the copy.

        Args:
            progress: The task's progress report, which only the core's thread calls.
            copying: What the thread runs; it calls its report after each chunk.
            lost: The failure of a copy that stops with an error that ``copying`` did not name,
                so that its task never stays Running with nobody to end it.
        """
        self._progress = progress
        self._lost = lost
        self._lock = threading.Lock()
        self._reached = _Reached(progress.progress.units_done)
        self._stop = threading.Event()
        self._over = threading.Event()
        threading.Thread(
            target=self._run, args=(copying,), name="pacha-version-download", daemon=True
        ).start()

    @property
    def task(self) -> TaskId:
        """The identifier of the task that this copy serves."""
        return self._progress.task

    @property
    def ended(self) -> bool:
        """Whether the thread has said how the copy ended, which a delivery then writes."""
        with self._lock:
            return self._reached.ended is not None

    def deliver(self) -> bool:
        """Report the bytes copied so far to the task, and its end once the copy ended.

        The report also tells the copy to stop when the person cancelled the task, since the
        progress report answers False then (UC-50 V1.2).

        Returns:
            True once the copy ended and its end is in the shell's file.
        """
        with self._lock:
            reached = self._reached
        if not self._progress.advance(reached.done):
            self._stop.set()
        if reached.ended is None:
            return False
        match reached.ended.state:
            case TaskState.FINISHED:
                self._progress.finish(reached.ended.text)
            case TaskState.CANCELLED:
                self._progress.stopped()
            case _:
                self._progress.fail(reached.ended.text or self._lost)
        return True

    def stop(self) -> None:
        """Tell the copy to stop at its next chunk."""
        self._stop.set()

    def wait(self, seconds: float) -> bool:
        """Wait for the copy's thread to end its work.

        Args:
            seconds: The longest wait.

        Returns:
            True when the copy ended within the time.
        """
        return self._over.wait(seconds)

    def _run(self, copying: Copying) -> None:
        try:
            ended = copying(self._report)
        # pylint: disable-next=broad-exception-caught  # The task must end, whatever stopped it.
        except Exception as failure:  # noqa: BLE001  # The task must end, whatever stopped it.
            # A full disk or a refused folder is no fault of the code, and a task that the
            # thread never ends would show Running for good (QA-9). The log names the fault.
            _LOG.warning("a download of a version stopped: %s", type(failure).__name__)
            ended = Ended(TaskState.FAILED, self._lost)
        with self._lock:
            self._reached = replace(self._reached, ended=ended)
        self._over.set()

    def _report(self, done: int) -> bool:
        with self._lock:
            self._reached = replace(self._reached, done=max(self._reached.done, done))
        return not self._stop.is_set()


class Downloads:
    """The copies that run now, which the core's thread delivers to the shell's file.

    Every method runs on the core's thread, the one that opened the shell's file.
    """

    def __init__(self) -> None:
        """Start with no copy."""
        self._copies: list[Copy] = []

    def start(self, progress: TaskProgress, copying: Copying, lost: str) -> None:
        """Start a copy of a listed task on a thread of its own.

        Args:
            progress: The task's progress report.
            copying: What the thread runs.
            lost: The failure of a copy that stops with an error that ``copying`` did not name.
        """
        self._copies.append(Copy(progress, copying, lost))

    def serves(self, task: TaskId) -> bool:
        """Tell whether a copy serves the task, or ended and waits for its delivery.

        Two copies of one task would report into one task, and two copies of one version would
        write one partial file, so the shell starts no second copy while the first one lives.

        Args:
            task: The listed task.

        Returns:
            True while the end of a copy for the task is not yet in the shell's file.
        """
        return any(copy.task == task for copy in self._copies)

    def deliver(self) -> None:
        """Deliver what each copy reached, and drop the copies whose end is delivered."""
        self._copies = [copy for copy in self._copies if not copy.deliver()]

    def deliver_ends(self) -> None:
        """Deliver each copy that ended and drop it, and leave the running ones to the next beat.

        A read of the list calls it, so the person sees an end at once while the read writes
        nothing for a copy that still runs (D-1059).
        """
        self._copies = [copy for copy in self._copies if not (copy.ended and copy.deliver())]

    def wait(self, seconds: float) -> bool:
        """Wait for every copy's thread to end its work, without delivering.

        Args:
            seconds: The longest wait for each copy.

        Returns:
            True when every copy ended within the time.
        """
        # A list waits for every copy; a generator inside all() would stop at the first late one.
        waited = [copy.wait(seconds) for copy in self._copies]
        return all(waited)

    def close(self) -> None:
        """Stop every copy at its next chunk, wait a moment and deliver their ends.

        A copy that stops cancelled leaves no partial package and ends its task Cancelled, so the
        closing core leaves no task Running behind it (D-577). A copy that does not stop in time
        stays Running in the list, as a task that a power cut cuts short does (UC-50 V3.1).
        """
        for copy in self._copies:
            copy.stop()
        self.wait(CLOSING_WAIT)
        self.deliver()
