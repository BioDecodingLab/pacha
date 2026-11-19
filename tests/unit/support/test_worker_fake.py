"""Tests of the fake of the models worker that the modules' tests plug in behind WorkerPort."""

from pathlib import Path
from typing import TYPE_CHECKING
from uuid import UUID

from pacha.models.worker_messages import JobKind, JobSheet, RunSettings
from pacha.shared_kernel.identifiers import InferenceRunId
from tests.support.worker import FakeWorker

# mypy checks the fake against the port where the test binds it to the port's type.
if TYPE_CHECKING:
    from pacha.models.ports import WorkerPort


def _sheet(kind: JobKind) -> JobSheet:
    return JobSheet.create(kind, "run-1", [Path("d.onnx")], [], RunSettings(input_size=640))


def test_the_fake_keeps_each_sheet_each_timing_and_each_stop_in_order() -> None:
    fake = FakeWorker(minutes_per_1000_media=12.5)
    port: WorkerPort = fake
    run = InferenceRunId(UUID(int=7))

    port.submit(_sheet(JobKind.INFERENCE))
    minutes = port.measure(_sheet(JobKind.TIMING))
    port.stop(run)

    assert fake.submitted == [_sheet(JobKind.INFERENCE)]
    assert fake.measured == [_sheet(JobKind.TIMING)]
    assert fake.stopped == [run]
    assert minutes == 12.5
