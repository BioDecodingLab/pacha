"""Tests of the worker's side of the pipe and of its entry point."""

import io
import os
import sys
import threading
from collections.abc import Iterator
from pathlib import Path
from typing import BinaryIO

import pytest

from pacha.models.worker_messages import (
    FROM_WORKER,
    TO_WORKER,
    Detected,
    Ended,
    FromWorker,
    JobKind,
    JobOutcome,
    JobSheet,
    RunJob,
    RunSettings,
    StopJob,
    ToWorker,
)
from pacha_worker import __main__ as entry
from pacha_worker.pipe import PipeError, serve
from pacha_worker.scheduler import Scheduler, Steps


def _one_medium_at_a_time(sheet: JobSheet) -> Steps:
    for medium in sheet.media_paths:
        yield Detected(subject=sheet.subject, medium=medium, boxes=())


def _sheet(subject: str, media: int) -> JobSheet:
    paths = [Path(f"{index}.jpg") for index in range(media)]
    return JobSheet.create(JobKind.INFERENCE, subject, [], paths, RunSettings(input_size=32))


class _Pipes:
    """Both pipes of a worker that serves on its own thread, as the core sees them."""

    def __init__(self) -> None:
        into_read, into_write = os.pipe()
        out_read, out_write = os.pipe()
        self.to_worker: BinaryIO = os.fdopen(into_write, "wb")
        self.from_worker: BinaryIO = os.fdopen(out_read, "rb")
        self._source: BinaryIO = os.fdopen(into_read, "rb")
        self._sink: BinaryIO = os.fdopen(out_write, "wb")
        self.problem: BaseException | None = None
        scheduler = Scheduler({JobKind.INFERENCE: _one_medium_at_a_time})
        self._thread = threading.Thread(target=self._serve, args=(scheduler,), daemon=True)
        self._thread.start()

    def _serve(self, scheduler: Scheduler) -> None:
        try:
            serve(self._source, self._sink, scheduler)
        except PipeError as error:
            self.problem = error
        finally:
            self._sink.close()

    def send(self, message: ToWorker) -> None:
        self.to_worker.write(TO_WORKER.dump_json(message) + b"\n")
        self.to_worker.flush()

    def results(self) -> Iterator[FromWorker]:
        for line in self.from_worker:
            yield FROM_WORKER.validate_json(line, strict=True)

    def until_ended(self, count: int) -> list[FromWorker]:
        received: list[FromWorker] = []
        for message in self.results():
            received.append(message)
            if sum(isinstance(item, Ended) for item in received) == count:
                break
        return received

    def close(self) -> None:
        self.to_worker.close()
        self._thread.join(timeout=10)
        self.from_worker.close()
        self._source.close()


@pytest.fixture
def pipes() -> Iterator[_Pipes]:
    opened = _Pipes()
    yield opened
    opened.close()


def test_a_job_sent_over_the_pipe_comes_back_medium_by_medium_then_ends(pipes: _Pipes) -> None:
    pipes.send(RunJob(sheet=_sheet("run-1", media=2)))

    received = pipes.until_ended(1)

    assert received == [
        Detected(subject="run-1", medium=Path("0.jpg"), boxes=()),
        Detected(subject="run-1", medium=Path("1.jpg"), boxes=()),
        Ended(subject="run-1", outcome=JobOutcome.FINISHED),
    ]


def test_a_refused_job_ends_at_once_and_the_worker_goes_on(pipes: _Pipes) -> None:
    timing = JobSheet.create(JobKind.TIMING, "timing", [], [], RunSettings(input_size=32))
    pipes.send(RunJob(sheet=timing))
    pipes.send(RunJob(sheet=_sheet("run-1", media=0)))

    received = pipes.until_ended(2)

    assert received == [
        Ended(
            subject="timing",
            outcome=JobOutcome.REFUSED,
            reason="this worker runs no job of kind Timing",
        ),
        Ended(subject="run-1", outcome=JobOutcome.FINISHED),
    ]


def test_a_stop_for_a_job_that_ended_gives_nothing_and_the_next_job_runs(pipes: _Pipes) -> None:
    pipes.send(StopJob(subject="never-sent"))
    pipes.send(RunJob(sheet=_sheet("run-1", media=0)))

    assert pipes.until_ended(1) == [Ended(subject="run-1", outcome=JobOutcome.FINISHED)]


def test_closing_the_pipe_ends_the_worker_without_a_message(pipes: _Pipes) -> None:
    pipes.to_worker.close()

    assert not list(pipes.results())
    assert pipes.problem is None


def test_a_line_that_is_no_message_stops_the_worker_with_its_reason(pipes: _Pipes) -> None:
    pipes.to_worker.write(b'{"message": "train_now"}\n')
    pipes.to_worker.flush()

    assert not list(pipes.results())
    assert isinstance(pipes.problem, PipeError)
    assert "the core sent a line that is no message" in str(pipes.problem)


class _Streams:
    """Stands in for one of the process's standard streams, with its bytes under buffer."""

    def __init__(self, content: bytes = b"") -> None:
        self.buffer = io.BytesIO(content)


def test_the_entry_point_ends_cleanly_when_the_core_closes_the_pipe(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    output = _Streams()
    monkeypatch.setattr(sys, "stdin", _Streams())
    monkeypatch.setattr(sys, "stdout", output)

    assert entry.main() == 0
    assert output.buffer.getvalue() == b""


def test_the_entry_point_exits_with_2_and_says_why_after_a_line_that_is_no_message(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(sys, "stdin", _Streams(b"not json\n"))
    monkeypatch.setattr(sys, "stdout", _Streams())

    code = entry.main()

    assert code == 2
    assert "the core sent a line that is no message" in capsys.readouterr().err
