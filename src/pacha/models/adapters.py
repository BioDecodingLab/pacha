"""The adapters of Models and datasets on this computer, and the table of the port that each serves.

WorkerProcess serves WorkerPort with the models worker, a process of its own that runs models from
job sheets and never opens a database (D-1058). ModelSource serves ModelSourcePort and
LocalModelFiles serves ModelFilesPort over this computer's folder of models, which holds one folder
per model (S6 of D-1061). The core starts the worker when a job arrives and
stops it when none waits (S9 of D-1061). The worker's results reach the module through a receiver,
because only the core turns them into signed records (S10 of D-1061). A test plugs a fake in behind
the same protocol (C12 of D-1066).
"""

import contextlib
import subprocess  # nosec B404  # PACHA starts its own worker, with no shell (D-1058).
import sys
import threading
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from types import TracebackType
from typing import Final, Self

from pydantic import ValidationError

from pacha.models.local_models import LocalModelFiles
from pacha.models.model_source import ModelSource
from pacha.models.ports import ModelFilesPort, ModelSourcePort, WorkerJobError, WorkerPort
from pacha.models.worker_messages import (
    FROM_WORKER,
    TO_WORKER,
    Ended,
    FromWorker,
    JobKind,
    JobOutcome,
    JobSheet,
    RunJob,
    StopJob,
    Timed,
    ToWorker,
)
from pacha.shared_kernel.enumerations import StopReason
from pacha.shared_kernel.identifiers import EvaluationId, InferenceRunId, TrainingRunId

type Receiver = Callable[[FromWorker], None]
"""Takes each result of the worker, in the order the worker sent them, on the worker's thread."""

PACKED_WORKER: Final = "pacha-worker"
"""The program of the worker that the installer lays beside the core's own (C46 of D-1075)."""


def worker_command(executable: str, *, packed: bool) -> tuple[str, ...]:
    """Give the command that starts the worker for the program that runs the core.

    Args:
        executable: The program that runs the core, as ``sys.executable`` names it.
        packed: Whether that program is the packed ``pacha-core``, which holds no Python that
            could run a module.

    Returns:
        The packed worker beside the packed core, or this computer's Python with the worker's
        module, as the tests and a source checkout run it.
    """
    if packed:
        core = Path(executable)
        return (str(core.with_name(PACKED_WORKER + core.suffix)),)
    return (executable, "-m", "pacha_worker")


def own_worker_command() -> tuple[str, ...]:
    """Give the command that starts the worker of the core that runs now.

    Returns:
        The command for this process's own program.
    """
    # PyInstaller sets ``sys.frozen`` in a packed program, and nothing else does (C46 of D-1075).
    return worker_command(sys.executable, packed=bool(getattr(sys, "frozen", False)))


@dataclass(slots=True)
class _Run:
    """One start of the worker's process, with the sheets it still owes an end, by subject.

    The worker gives each sheet one end, and a refused second sheet of a subject gets its own end
    while the first job runs on. The run therefore counts the sheets of each subject, so that the
    refusal leaves the first job pending (W3 and W8 of docs/design/models-and-datasets.md).
    """

    process: subprocess.Popen[bytes]
    pending: Counter[str] = field(default_factory=Counter)
    problem: str | None = None


@dataclass(slots=True)
class _Awaited:
    """A timing that a caller of measure waits for."""

    done: threading.Event = field(default_factory=threading.Event)
    minutes: float | None = None
    ended: Ended | None = None


class WorkerProcess:
    """Serves WorkerPort with the models worker, which starts when a job arrives (S9 of D-1061).

    The worker's process stops once it has ended every job it received, and the next job starts
    it again. Each result goes to the receiver; a worker that stops before a job ends gives that
    job a failed end, so the module never waits forever. A refused end belongs to a sheet that
    never ran: a second sheet of a subject that waits or runs is refused, and the first job keeps
    its place and gets its own end (W8; S7 of D-1061). Use it in a with block, which stops the
    worker on leaving (C10 of D-1066).
    """

    def __init__(self, receive: Receiver, command: Sequence[str] | None = None) -> None:
        """Keep the receiver of the results and the command that starts the worker.

        Args:
            receive: Takes each result of the worker.
            command: Starts the worker; None for the packed worker beside a packed core, or the
                worker's module under the core's own Python.
        """
        self._receive = receive
        self._command = own_worker_command() if command is None else tuple(command)
        self._lock = threading.Lock()
        self._run: _Run | None = None
        self._listeners: list[threading.Thread] = []
        self._awaited: dict[str, _Awaited] = {}
        self._closed = False

    @property
    def running(self) -> bool:
        """Tell whether a worker's process runs for this core."""
        with self._lock:
            return self._run is not None

    def submit(self, sheet: JobSheet) -> None:
        """Send a job sheet to the worker, starting the worker when none runs.

        Args:
            sheet: The job sheet to run.

        Raises:
            WorkerJobError: The adapter is closed, so no worker starts any more.
            OSError: The system could not start the worker's program, such as a missing one.
        """
        with self._lock:
            self._send_sheet(sheet)

    def measure(self, sheet: JobSheet) -> float:
        """Run a timing and wait for its result.

        Args:
            sheet: A job sheet of kind Timing, with the fixed sample as its media.

        Returns:
            The minutes that 1,000 media would take on this computer.

        Raises:
            ValueError: The sheet is of another kind, so no timing would come back.
            WorkerJobError: The timing ended without a result, with the worker's reason, the
                adapter is closed, or a job of the same subject already waits or runs, so the
                worker would refuse the sheet.
        """
        if sheet.kind is not JobKind.TIMING:
            problem = f"only a sheet of kind Timing gives a timing, not one of kind {sheet.kind}"
            raise ValueError(problem)
        awaited = _Awaited()
        with self._lock:
            # The worker refuses a second sheet of a subject, and its refusal names only the
            # subject, so a refused timing could not be told from the one that waits. A timing
            # therefore goes out only when no sheet of its subject is owed an end, and a second
            # timing of one model fails here while the first runs on (W8). A waiting timing counts
            # too, because a worker that stopped clears its count before its failed ends arrive.
            run_pending = 0 if self._run is None else self._run.pending[sheet.subject]
            if run_pending or sheet.subject in self._awaited:
                problem = f"{JobOutcome.REFUSED}: a job for {sheet.subject} already waits or runs"
                raise WorkerJobError(problem)
            self._send_sheet(sheet)
            self._awaited[sheet.subject] = awaited
        awaited.done.wait()
        if awaited.minutes is None:
            ended = awaited.ended
            reason = "no reason" if ended is None else f"{ended.outcome}: {ended.reason}"
            raise WorkerJobError(reason)
        return awaited.minutes

    def stop(self, job: TrainingRunId | EvaluationId | InferenceRunId) -> None:
        """Ask the worker to stop a job, which then ends as stopped.

        Args:
            job: The run whose job sheet names it as its subject.
        """
        subject = str(job)
        with self._lock:
            if self._run is not None and self._run.pending[subject]:
                _send(self._run, StopJob(subject=subject))

    def wait_until_stopped(self, timeout: float) -> bool:
        """Wait until the worker has stopped by itself and its last result reached the receiver.

        The worker stops once it owes no job an end (S9 of D-1061), so the wait ends soon after
        the last job ends, and never while a job waits.

        Args:
            timeout: The most seconds to wait for each start of the worker.

        Returns:
            True when no worker's process runs any more.
        """
        with self._lock:
            listeners = list(self._listeners)
        for listener in listeners:
            listener.join(timeout)
        return not self.running and not any(listener.is_alive() for listener in listeners)

    def close(self) -> None:
        """Stop the worker for good, and wait until each result it sent reached the receiver.

        A timing of several models asks for the next one as soon as this close ended the one at
        work, so no later sheet starts a worker again, and PACHA closes at once (D-1060).
        """
        with self._lock:
            self._closed = True
            run, self._run = self._run, None
            listeners, self._listeners = self._listeners, []
        if run is not None:
            _end_input(run)
        for listener in listeners:
            listener.join()

    def __enter__(self) -> Self:
        """Give this adapter to the with block.

        Returns:
            The adapter itself.
        """
        return self

    def __exit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        trace: TracebackType | None,
    ) -> None:
        """Stop the worker when the with block ends."""
        self.close()

    def _send_sheet(self, sheet: JobSheet) -> None:
        """Count the sheet as owed an end, then send it; the caller holds the lock."""
        if self._closed:
            problem = f"the models worker is closed, so no job for {sheet.subject} starts"
            raise WorkerJobError(problem)
        run = self._started()
        run.pending[sheet.subject] += 1
        _send(run, RunJob(sheet=sheet))

    def _started(self) -> _Run:
        """Give the running worker, starting one when none runs; the caller holds the lock."""
        if self._run is None:
            # pylint: disable-next=consider-using-with  # close() ends the process it outlives.
            process = subprocess.Popen(  # noqa: S603  # nosec B603  # PACHA's own worker, no shell.
                self._command, stdin=subprocess.PIPE, stdout=subprocess.PIPE
            )
            self._run = _Run(process)
            listener = threading.Thread(
                target=self._listen, args=(self._run,), name="pacha-worker-results", daemon=True
            )
            # A listener ends with its worker, so only the live ones stay listed.
            self._listeners = [*filter(threading.Thread.is_alive, self._listeners), listener]
            listener.start()
        return self._run

    def _listen(self, run: _Run) -> None:
        """Hand each result of one run of the worker to the receiver until the worker stops."""
        stdout = run.process.stdout
        for line in stdout if stdout is not None else ():
            try:
                message = FROM_WORKER.validate_json(line, strict=True)
            except ValidationError as error:
                run.problem = f"the models worker sent a line that is no message: {error}"
                run.process.kill()
                break
            self._hand(run, message)
        code = run.process.wait()
        # The process has ended, so both of its pipes close here, whether it ended by itself or
        # after the core closed its input.
        _end_input(run)
        if stdout is not None:
            stdout.close()
        with self._lock:
            left = sorted(run.pending.elements())
            run.pending.clear()
            if self._run is run:
                self._run = None
        reason = run.problem or f"the models worker stopped with exit code {code}"
        for subject in left:
            # A worker that stops before a job ends has crashed or the computer is shutting
            # down, so the run waits Interrupted for a retry, and the core counts the crashes in
            # a row (UC-29 E3, E19).
            ended = Ended(
                subject=subject,
                outcome=JobOutcome.FAILED,
                reason=reason,
                stop_reason=StopReason.CRASH_OR_SHUTDOWN,
            )
            self._hand(run, ended)

    def _hand(self, run: _Run, message: FromWorker) -> None:
        """Give one result to the receiver, then stop the worker once it owes no job an end."""
        ended = message if isinstance(message, Ended) else None
        with self._lock:
            # measure sends a timing only when no other sheet of its subject is owed an end, so
            # the worker never refuses the timing itself. A refused end of that subject belongs
            # to a later sheet, and the timing still waits for its own.
            refused = ended is not None and ended.outcome is JobOutcome.REFUSED
            awaited = None if refused else self._awaited.get(message.subject)
            if ended is not None:
                # The end settles its sheet before the receiver runs, so the receiver finds the
                # adapter holding what the worker holds: a stop for the subject that just ended
                # reaches no worker.
                _settle(run, ended.subject)
                if awaited is not None:
                    del self._awaited[ended.subject]
        if awaited is not None and isinstance(message, Timed):
            awaited.minutes = message.minutes_per_1000_media
        # The receiver may send the next job sheet at once, as a run's end does for the queue
        # (D-1079), so it runs before the check that stops the worker and without the lock.
        self._receive(message)
        if ended is None:
            return
        if awaited is not None:
            awaited.ended = ended
            awaited.done.set()
        with self._lock:
            if run.pending or self._run is not run:
                return
            self._run = None
        _end_input(run)


def _settle(run: _Run, subject: str) -> None:
    """Count one sheet of the subject as ended.

    The failed ends of a worker that stopped find the count emptied already, and change nothing.
    """
    left = run.pending[subject] - 1
    if left > 0:
        run.pending[subject] = left
    else:
        # A Counter keeps a subject at zero, while the check that stops the worker asks whether
        # the count is empty, so the subject's last end removes it (S9 of D-1061).
        run.pending.pop(subject, None)


def _send(run: _Run, message: ToWorker) -> None:
    """Write one message to the worker; a worker that already stopped fails its jobs itself."""
    stdin = run.process.stdin
    if stdin is None or stdin.closed:
        return
    # A worker that stopped refuses the write. Its listener then reaches the end of the output
    # and fails every job that the worker still owed an end.
    with contextlib.suppress(BrokenPipeError):
        stdin.write(TO_WORKER.dump_json(message) + b"\n")
        stdin.flush()


def _end_input(run: _Run) -> None:
    """Close the worker's input, which ends the worker once it reads the end (S9 of D-1061)."""
    stdin = run.process.stdin
    if stdin is not None and not stdin.closed:
        # Closing flushes what is left, which a worker that stopped first refuses; such a worker
        # needs no more input.
        with contextlib.suppress(BrokenPipeError):
            stdin.close()


@dataclass(frozen=True, slots=True)
class PortsAndAdapters:
    """The adapter class that serves each port of Models and datasets on this computer.

    mypy checks each adapter against its port, so an adapter that misses a method of the class
    diagram fails the type check. A port that gains its adapter adds one field here (C12 of
    D-1066).

    Attributes:
        worker: The adapter of WorkerPort.
        source: The adapter of ModelSourcePort, made over this computer's folder of models.
        files: The adapter of ModelFilesPort, made over the same folder.
    """

    worker: Callable[[Receiver], WorkerPort]
    source: Callable[[Path], ModelSourcePort]
    files: Callable[[Path], ModelFilesPort]


ADAPTERS: Final = PortsAndAdapters(worker=WorkerProcess, source=ModelSource, files=LocalModelFiles)
"""The adapters that serve the ports of Models and datasets on this computer."""
