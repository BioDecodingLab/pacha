"""The order in which the worker runs its jobs: quick jobs first, long runs in their turn.

A quick request, such as the detection of the sequence an annotator opens, runs ahead of a long
run, which keeps its place (S7 of D-1061). The worker therefore advances its jobs one step at a
time, a step being one medium, one read frame of a clip or one batch of training. Each step goes
to the oldest quick job while any waits, and otherwise to the oldest long run. A long run that a
quick job passes resumes at its next step, and long runs never pass each other.
"""

from collections import deque
from collections.abc import Callable, Generator, Mapping
from dataclasses import dataclass, field

from pacha.models.worker_messages import Ended, FromWorker, JobKind, JobOutcome, JobSheet
from pacha.shared_kernel.enumerations import StopReason

type Steps = Generator[FromWorker | None, None, None]
"""The steps of one job, a medium, a clip's frame or a training batch each, so it can pause.

A step gives the message of its medium or epoch, or None when the step has no message for the
core, as a timing's media, a clip's read frames and a training run's batches do.
"""

type Runner = Callable[[JobSheet], Steps]
"""Runs one job sheet as its steps."""


class JobError(Exception):
    """A runner's failure or refusal that names the stop reason the core records for the run.

    Attributes:
        stop_reason: The stop reason, such as OutOfGraphicsMemory (UC-29 E20).
        outcome: Failed, or refused for a job that never started, such as a training sheet on a
            computer without the training pack.
    """

    def __init__(self, reason: str, stop_reason: StopReason, *, refused: bool = False) -> None:
        """Keep the reason, the stop reason and how the job ends.

        Args:
            reason: Why the job ends, in words the core shows.
            stop_reason: The stop reason that the core records.
            refused: True when the job never started.
        """
        super().__init__(reason)
        self.stop_reason = stop_reason
        self.outcome = JobOutcome.REFUSED if refused else JobOutcome.FAILED


@dataclass(slots=True)
class _Job:
    """One job sheet that waits or runs, with its runner's steps once it starts."""

    sheet: JobSheet
    runner: Runner
    steps: Steps | None = None


@dataclass(slots=True)
class Scheduler:
    """Keeps the worker's jobs in two lanes and gives each step to the job whose turn it is.

    The scheduler holds no thread and reads no clock, so a test drives it step by step.

    Attributes:
        runners: The runner of each kind of job that this worker runs; a sheet of any other kind
            is refused, so a later task adds a kind with one line here (C13 of D-1066).
    """

    runners: Mapping[JobKind, Runner]
    _quick: deque[_Job] = field(default_factory=deque)
    _long: deque[_Job] = field(default_factory=deque)

    @property
    def busy(self) -> bool:
        """Tell whether any job waits or runs."""
        return bool(self._quick or self._long)

    def order(self, sheet: JobSheet) -> list[FromWorker]:
        """Take a job sheet into its lane, behind the jobs of that lane.

        Args:
            sheet: The job sheet that the core sent.

        Returns:
            Nothing for a job that waits its turn, or the message that refuses it: a job of a
            subject that already waits or runs, or of a kind that this worker does not run.
        """
        if any(job.sheet.subject == sheet.subject for job in (*self._quick, *self._long)):
            reason = f"a job for {sheet.subject} already waits or runs"
            return [_refused(sheet, reason)]
        runner = self.runners.get(sheet.kind)
        if runner is None:
            return [_refused(sheet, f"this worker runs no job of kind {sheet.kind}")]
        (self._quick if sheet.kind.quick else self._long).append(_Job(sheet, runner))
        return []

    def stop(self, subject: str) -> list[FromWorker]:
        """Stop the job of one subject, whether it waits or runs.

        Args:
            subject: The subject of the job sheet to stop.

        Returns:
            The message that ends the job, or nothing when no job of that subject waits or runs,
            since the job may have ended before the request arrived.
        """
        for lane in (self._quick, self._long):
            for job in lane:
                if job.sheet.subject == subject:
                    lane.remove(job)
                    _close(job)
                    return [Ended(subject=subject, outcome=JobOutcome.STOPPED)]
        return []

    def step(self) -> list[FromWorker]:
        """Advance the job whose turn it is by one step.

        Returns:
            The messages of that step: the result of one medium, or the end of the job. Nothing
            when no job waits or the step has no message for the core.
        """
        lane = self._quick or self._long
        if not lane:
            return []
        job = lane[0]
        if job.steps is None:
            job.steps = job.runner(job.sheet)
        try:
            message = next(job.steps)
        except StopIteration:
            lane.popleft()
            return [Ended(subject=job.sheet.subject, outcome=JobOutcome.FINISHED)]
        except JobError as error:
            lane.popleft()
            ended = Ended(
                subject=job.sheet.subject,
                outcome=error.outcome,
                reason=str(error),
                stop_reason=error.stop_reason,
            )
            return [ended]
        # A runner fails with whatever its model or files raise, so the job ends with that
        # reason and the worker goes on with the next job.
        # pylint: disable-next=broad-exception-caught  # Any failure of one job ends that job only.
        except Exception as error:  # noqa: BLE001  # Any failure of one job ends that job only.
            lane.popleft()
            reason = f"{type(error).__name__}: {error}"
            return [Ended(subject=job.sheet.subject, outcome=JobOutcome.FAILED, reason=reason)]
        return [] if message is None else [message]

    def close(self) -> None:
        """Stop every job without a message, as the worker does when the core closes the pipe."""
        for lane in (self._quick, self._long):
            while lane:
                _close(lane.popleft())


def _refused(sheet: JobSheet, reason: str) -> Ended:
    return Ended(subject=sheet.subject, outcome=JobOutcome.REFUSED, reason=reason)


def _close(job: _Job) -> None:
    # Closing a runner's steps runs the runner's own clean-up, such as freeing its model.
    if job.steps is not None:
        job.steps.close()
