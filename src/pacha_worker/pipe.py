"""The worker's side of the pipe: it reads the core's messages and writes the jobs' results.

A thread reads the core's messages line by line while the jobs run, so a quick job or a stop that
arrives during a long run takes effect before the run's next photo, read frame or training batch
(S7 of D-1061). Only the loop of serve writes, one message of strict JSON per line, so two
messages never mix on the pipe (D-1050).
"""

import queue
import threading
from collections.abc import Iterable
from dataclasses import dataclass
from typing import BinaryIO

from pydantic import ValidationError

from pacha.models.worker_messages import (
    FROM_WORKER,
    TO_WORKER,
    FromWorker,
    RunJob,
    StopJob,
    ToWorker,
)
from pacha_worker.scheduler import Scheduler


class PipeError(Exception):
    """The core sent a line that is no message, so the two sides no longer understand each other."""


@dataclass(frozen=True, slots=True)
class _Closed:
    """The pipe from the core ended, cleanly or at a line that is no message."""

    problem: str | None = None


def serve(source: BinaryIO, sink: BinaryIO, scheduler: Scheduler) -> None:
    """Run the core's jobs until the core closes the pipe.

    The core closes the pipe when no job waits, or when it quits, so the worker then stops every
    job and returns (S9 of D-1061).

    Args:
        source: The pipe from the core, the worker's standard input.
        sink: The pipe to the core, the worker's standard output.
        scheduler: The jobs and their order.

    Raises:
        PipeError: The core sent a line that is no message.
    """
    inbox: queue.SimpleQueue[ToWorker | _Closed] = queue.SimpleQueue()
    reader = threading.Thread(
        target=_read, args=(source, inbox), name="pacha-worker-pipe", daemon=True
    )
    reader.start()
    try:
        while True:
            try:
                arrived = inbox.get(block=not scheduler.busy)
            except queue.Empty:
                _write(sink, scheduler.step())
                continue
            if isinstance(arrived, _Closed):
                if arrived.problem is not None:
                    raise PipeError(arrived.problem)
                return
            _write(sink, _handle(scheduler, arrived))
    finally:
        scheduler.close()


def _handle(scheduler: Scheduler, message: ToWorker) -> list[FromWorker]:
    match message:
        case RunJob(sheet=sheet):
            return scheduler.order(sheet)
        case StopJob(subject=subject):
            return scheduler.stop(subject)


def _read(source: BinaryIO, inbox: "queue.SimpleQueue[ToWorker | _Closed]") -> None:
    for line in source:
        try:
            inbox.put(TO_WORKER.validate_json(line, strict=True))
        except ValidationError as error:
            inbox.put(_Closed(f"the core sent a line that is no message: {error}"))
            return
    inbox.put(_Closed())


def _write(sink: BinaryIO, messages: Iterable[FromWorker]) -> None:
    for message in messages:
        sink.write(FROM_WORKER.dump_json(message) + b"\n")
        sink.flush()
