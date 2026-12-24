"""A fake of the models worker behind WorkerPort, for the tests of the modules that send it jobs.

A module's test plugs this fake in where the core plugs in WorkerProcess, so the test runs no
model and starts no process (C12 of D-1066). The fake keeps every call, so the test asserts which
job sheets the module sent and which jobs it stopped. WorkerResults keeps the results of a real
worker for the integration tests of the worker itself.
"""

import threading
from collections.abc import Callable
from dataclasses import dataclass, field

from pacha.models.ports import WorkerJobError
from pacha.models.worker_messages import Ended, FromWorker, JobSheet
from pacha.shared_kernel.identifiers import EvaluationId, InferenceRunId, TrainingRunId


@dataclass
class FakeWorker:
    """Stands in for the models worker and keeps every job sheet and stop it receives.

    Attributes:
        minutes_per_1000_media: The timing that measure gives for every sheet.
        submitted: The job sheets that submit received, in order.
        measured: The job sheets that measure received, in order.
        stopped: The jobs that stop received, in order.
        unmeasurable: The subjects whose timing ends without a result.
        during_measure: What happens while a timing runs, such as a cancel by the expert.
        refusal: What the system raises while the worker's program cannot start, or None.
    """

    minutes_per_1000_media: float = 1.0
    submitted: list[JobSheet] = field(default_factory=list)
    measured: list[JobSheet] = field(default_factory=list)
    stopped: list[TrainingRunId | EvaluationId | InferenceRunId] = field(default_factory=list)
    unmeasurable: set[str] = field(default_factory=set)
    during_measure: Callable[[], None] | None = None
    refusal: OSError | None = None

    def submit(self, sheet: JobSheet) -> None:
        """Keep a job sheet as sent, or refuse it as the system refuses a program that is gone.

        Raises:
            OSError: The refusal that the test set.
        """
        if self.refusal is not None:
            raise self.refusal
        self.submitted.append(sheet)

    def measure(self, sheet: JobSheet) -> float:
        """Keep a timing's job sheet and give the fake's timing."""
        self.measured.append(sheet)
        if self.during_measure is not None:
            self.during_measure()
        if sheet.subject in self.unmeasurable:
            message = f"the worker ran no timing for {sheet.subject}"
            raise WorkerJobError(message)
        return self.minutes_per_1000_media

    def stop(self, job: TrainingRunId | EvaluationId | InferenceRunId) -> None:
        """Keep a job as stopped."""
        self.stopped.append(job)


class WorkerResults:
    """Keeps every result of a real worker and wakes the test when a job ends.

    A test hands it to WorkerProcess as the receiver of the results.
    """

    def __init__(self, wait: float) -> None:
        """Keep the most seconds that a test waits for the ends it expects.

        Args:
            wait: The most seconds to wait, enough for a worker to start on a busy node.
        """
        self.messages: list[FromWorker] = []
        self._wait = wait
        self._ended = threading.Condition()

    def __call__(self, message: FromWorker) -> None:
        """Keep one result and wake the waiting test."""
        with self._ended:
            self.messages.append(message)
            self._ended.notify_all()

    def ends(self) -> list[Ended]:
        """Give the ends received so far, in order."""
        return [message for message in self.messages if isinstance(message, Ended)]

    def wait_for_ends(self, count: int) -> list[Ended]:
        """Wait until the worker has ended at least the given number of jobs.

        Args:
            count: The ends to wait for.

        Returns:
            Every end received.
        """
        with self._ended:
            assert self._ended.wait_for(lambda: len(self.ends()) >= count, timeout=self._wait)
            return self.ends()
