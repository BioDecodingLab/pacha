"""A fake of the models worker behind WorkerPort, for the tests of the modules that send it jobs.

A module's test plugs this fake in where the core plugs in WorkerProcess, so the test runs no
model and starts no process (C12 of D-1066). The fake keeps every call, so the test asserts which
job sheets the module sent and which jobs it stopped.
"""

from dataclasses import dataclass, field

from pacha.models.worker_messages import JobSheet
from pacha.shared_kernel.identifiers import EvaluationId, InferenceRunId, TrainingRunId


@dataclass
class FakeWorker:
    """Stands in for the models worker and keeps every job sheet and stop it receives.

    Attributes:
        minutes_per_1000_media: The timing that measure gives for every sheet.
        submitted: The job sheets that submit received, in order.
        measured: The job sheets that measure received, in order.
        stopped: The jobs that stop received, in order.
    """

    minutes_per_1000_media: float = 1.0
    submitted: list[JobSheet] = field(default_factory=list)
    measured: list[JobSheet] = field(default_factory=list)
    stopped: list[TrainingRunId | EvaluationId | InferenceRunId] = field(default_factory=list)

    def submit(self, sheet: JobSheet) -> None:
        """Keep a job sheet as sent."""
        self.submitted.append(sheet)

    def measure(self, sheet: JobSheet) -> float:
        """Keep a timing's job sheet and give the fake's timing."""
        self.measured.append(sheet)
        return self.minutes_per_1000_media

    def stop(self, job: TrainingRunId | EvaluationId | InferenceRunId) -> None:
        """Keep a job as stopped."""
        self.stopped.append(job)
