"""Unit tests of the class that shares one models worker among the core's three lines (D-1114).

Fake lines note what the class asks of them, so these tests check who hears a result, on whose
request the core's thread delivers it, and that one failed line stops no other.
"""

import datetime as dt
import logging
import sqlite3
from collections import deque
from collections.abc import Callable
from typing import cast

import pytest

from pacha.local_api.core_thread import ThreadsApart
from pacha.local_api.key_in_force import NO_COMPUTER_KEY, KeyRead, KeyUnread
from pacha.local_api.model_lines import Lines, ModelLines, RunLine, SigningInForce
from pacha.models.adapters import Receiver
from pacha.models.worker_messages import Ended, FromWorker, JobOutcome
from pacha.shared_kernel.services import TrustedClock
from pacha.synchronisation.ports import SecretStoreError, TimeSourceError
from tests.support.annotation import KEY
from tests.support.clock import START, FakeClock
from tests.support.worker import FakeWorker

_RESULT = Ended(subject="01900000-0000-7000-8000-000000000001", outcome=JobOutcome.FINISHED)


class _Line:
    """A line that notes what it heard and did, or that fails at each step."""

    def __init__(self) -> None:
        self.heard: list[FromWorker] = []
        self.steps: list[str] = []
        self.fails = False

    def receive(self, message: FromWorker) -> None:
        self.heard.append(message)

    def start_owed(self) -> None:
        self._note("start_owed")

    def deliver(self) -> None:
        self._note("deliver")

    def _note(self, step: str) -> None:
        self.steps.append(step)
        if self.fails:
            message = "the module's file refused a row"
            raise sqlite3.OperationalError(message)


class _Worker(FakeWorker):
    """A worker that keeps its receiver and notes that it closed."""

    def __init__(self, receive: Receiver) -> None:
        super().__init__()
        self.receive = receive
        self.closed = False

    def close(self) -> None:
        self.closed = True


class _NoTime(FakeClock):
    """A trusted clock before any source stated the time (D-371)."""

    def now(self) -> dt.datetime:
        message = "no source has stated the time"
        raise TimeSourceError(message)


class _Shared:
    """The class under test over three fake lines, with a computer that can sign."""

    def __init__(self, clock: TrustedClock | None = None) -> None:
        self.runs, self.filling, self.photos = _Line(), _Line(), _Line()
        self.workers: deque[_Worker] = deque()
        self.apart = ThreadsApart()
        runs: RunLine = cast("RunLine", self.runs)
        self.lines = ModelLines(
            lambda _worker, _signing: Lines(runs, self.filling, self.photos),
            self.apart,
            FakeClock() if clock is None else clock,
            self._worker,
        )
        self.lines.signing.follow(KEY)

    @property
    def all(self) -> tuple[_Line, ...]:
        return (self.runs, self.filling, self.photos)

    def _worker(self, receive: Receiver) -> _Worker:
        self.workers.append(_Worker(receive))
        return self.workers[-1]


def test_each_line_hears_each_result_and_delivers_on_the_cores_thread() -> None:
    shared = _Shared()
    (worker,) = shared.workers

    worker.receive(_RESULT)

    assert [line.heard for line in shared.all] == [[_RESULT]] * 3
    # The worker's thread only queues, and the core's thread then writes the records (S10).
    assert [line.steps for line in shared.all] == [[]] * 3
    shared.apart.run_waiting()
    assert [line.steps for line in shared.all] == [["deliver"]] * 3


@pytest.mark.parametrize(
    ("step", "told"),
    [
        (ModelLines.deliver, "the results of _Line stopped: OperationalError"),
        (ModelLines.start_owed, "the owed work of _Line stopped: OperationalError"),
    ],
    ids=["deliver", "start_owed"],
)
def test_a_line_that_fails_keeps_no_other_line_from_its_work(
    caplog: pytest.LogCaptureFixture, step: Callable[[ModelLines], None], told: str
) -> None:
    shared = _Shared()
    shared.runs.fails = True

    with caplog.at_level(logging.WARNING):
        step(shared.lines)

    assert [len(line.steps) for line in shared.all] == [1, 1, 1]
    assert [record.getMessage() for record in caplog.records] == [told]


@pytest.mark.parametrize(
    ("key", "clock"),
    [(None, FakeClock()), (KeyUnread.SECURE_STORE_SILENT, FakeClock()), (KEY, _NoTime())],
    ids=["no-key", "silent-store", "no-time"],
)
def test_a_computer_that_can_sign_nothing_starts_nothing_and_logs_nothing(
    caplog: pytest.LogCaptureFixture, key: KeyRead, clock: TrustedClock
) -> None:
    # A look follows each call, so a line of the log each time would push others out (QA-5).
    shared = _Shared(clock)
    shared.lines.signing.follow(key)

    with caplog.at_level(logging.WARNING):
        shared.lines.start_owed()

    assert [line.steps for line in shared.all] == [[]] * 3
    assert not caplog.records


def test_the_lines_sign_with_the_key_of_the_newest_composition() -> None:
    # A rejoin gives this computer a new key while the lines keep their runs (D-580).
    signing = SigningInForce(FakeClock())
    before = signing.key()
    signing.follow(KEY)

    assert (before, signing.key()) == (NO_COMPUTER_KEY, KEY)
    assert (signing.now(), signing.marked_now().instant) == (START, START)


def test_the_time_is_refused_while_the_secure_store_is_silent() -> None:
    signing = SigningInForce(FakeClock())
    signing.follow(KeyUnread.SECURE_STORE_SILENT)

    with pytest.raises(SecretStoreError):
        signing.marked_now()


def test_closing_the_lines_closes_their_one_worker() -> None:
    shared = _Shared()

    shared.lines.close()

    assert [worker.closed for worker in shared.workers] == [True]
    assert shared.lines.worker is shared.workers[0]
