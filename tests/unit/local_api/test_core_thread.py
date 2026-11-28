"""The core's thread runs every automatic exchange, after the call that owed it, until it closes.

A fake core records each call and the thread it ran on, so the tests see the order of the jobs on
the one thread of the core (D-1056, D-565).
"""

import asyncio
import datetime as dt
import logging
import threading
from typing import TYPE_CHECKING, cast

import pytest

from pacha.local_api.core_thread import CoreThread

if TYPE_CHECKING:
    from pacha.local_api.core import Core
    from pacha.local_api.operations import Operation, OperationInput


class _Exchanges:
    def __init__(self, jobs: list[str]) -> None:
        self.jobs = jobs
        self.threads: list[str] = []
        self.urgent_owed = False
        self.failing = False
        self.ticked = threading.Event()
        self.answered: threading.Event | None = None

    def tick(self) -> bool:
        self._note("tick")
        self.ticked.set()
        if self.failing:
            message = "the store answered nothing"
            raise ConnectionError(message)
        return True

    def after_act(self) -> bool:
        self.urgent_owed = False
        if self.answered is not None and not self.answered.wait(timeout=30):
            # An exchange that ran before the answer would block the call, so the wait ends at
            # its timeout with the answer unseen.
            self.jobs.append("after_act before the answer")
        return self._note("after_act")

    def closing(self) -> bool:
        return self._note("closing")

    def _note(self, job: str) -> bool:
        self.jobs.append(job)
        self.threads.append(threading.current_thread().name)
        return True


class _Core:
    def __init__(self) -> None:
        self.jobs: list[str] = []
        self.exchanges = _Exchanges(self.jobs)
        self.subscriber_fails = False

    def call(self, operation: object, checked: object) -> object:
        del operation, checked
        self.jobs.append("call")
        self.exchanges.urgent_owed = True
        if self.subscriber_fails:
            # The bus raises after the outbox took the act's records and its listeners heard
            # of them, so the act stays saved and owes its exchange.
            message = "a subscriber failed"
            raise ExceptionGroup(message, [ValueError("the subscriber's file refused a row")])
        return "saved"

    def close(self) -> None:
        self.jobs.append("close")


def _opened(core: _Core, ticks: dt.timedelta | None = None) -> CoreThread:
    return CoreThread(lambda: cast("Core", core), ticks)


def _call(thread: CoreThread) -> object:
    return asyncio.run(thread.run(cast("Operation", None), cast("OperationInput", None)))


def test_an_urgent_calls_exchange_runs_next_on_the_core_thread() -> None:
    core = _Core()
    with _opened(core) as thread:
        answer = _call(thread)
        thread.tick()

    assert answer == "saved"
    assert core.jobs == ["call", "after_act", "tick", "closing", "close"]
    assert {name.rsplit("_", 1)[0] for name in core.exchanges.threads} == {"pacha-core"}


def test_an_urgent_call_answers_before_its_exchange_goes_on() -> None:
    # The person sees the act at once, and the exchange follows the answer (D-577, D-583).
    core = _Core()
    answered = threading.Event()
    core.exchanges.answered = answered
    with _opened(core) as thread:
        answer = _call(thread)
        answered.set()
        thread.tick()

    assert answer == "saved"
    assert core.jobs == ["call", "after_act", "tick", "closing", "close"]


def test_a_call_whose_subscriber_failed_still_runs_the_exchange_of_its_act() -> None:
    core = _Core()
    core.subscriber_fails = True
    with _opened(core) as thread:
        with pytest.raises(ExceptionGroup):
            _call(thread)
        thread.tick()

    assert core.jobs == ["call", "after_act", "tick", "closing", "close"]


def test_a_failing_automatic_exchange_leaves_a_log_line_and_the_thread_runs_the_next_job(
    caplog: pytest.LogCaptureFixture,
) -> None:
    core = _Core()
    core.exchanges.failing = True
    with caplog.at_level(logging.WARNING), _opened(core) as thread:
        first = thread.tick()
        core.exchanges.failing = False
        second = thread.tick()

    assert (first, second) == (False, True)
    assert [record.getMessage() for record in caplog.records] == [
        "an automatic exchange stopped: ConnectionError"
    ]


def test_the_clock_ticks_on_its_own_thread_until_the_core_closes() -> None:
    core = _Core()
    with _opened(core, ticks=dt.timedelta(milliseconds=5)):
        ticked = core.exchanges.ticked.wait(timeout=60)

    assert ticked is True
    assert core.jobs[-2:] == ["closing", "close"]
    assert "tick" not in core.jobs[core.jobs.index("closing") :]
    assert {name.rsplit("_", 1)[0] for name in core.exchanges.threads} == {"pacha-core"}


def _clocks() -> set[threading.Thread]:
    return {thread for thread in threading.enumerate() if thread.name == "pacha-clock"}


def test_closing_the_core_ends_its_clock_thread() -> None:
    # A clock left running after the core's thread stopped would fail at its next beat. Its tick
    # of an hour never beats in this test, so only the closing can end the thread (D-565).
    earlier = _clocks()
    with _opened(_Core(), ticks=dt.timedelta(hours=1)):
        started = _clocks() - earlier

    assert len(started) == 1
    assert not any(clock.is_alive() for clock in started)


def test_closing_closes_the_core_even_when_the_closing_exchange_fails() -> None:
    core = _Core()

    def refuse() -> bool:
        message = "the store refused the computer"
        raise PermissionError(message)

    core.exchanges.closing = refuse  # type: ignore[method-assign]  # The test replaces one job.
    with _opened(core):
        pass

    assert core.jobs[-1] == "close"
