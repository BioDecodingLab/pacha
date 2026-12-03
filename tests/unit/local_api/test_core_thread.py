"""The core's thread runs every automatic exchange, after the call that owed it, until it closes.

A fake core records each call and the thread it ran on, so the tests see the order of the jobs on
the one thread of the core (D-1056, D-565).
"""

import asyncio
import datetime as dt
import functools
import logging
import threading
from typing import TYPE_CHECKING, cast

import pytest

from pacha.local_api.core_thread import CoreThread, ThreadsApart
from pacha.shared_kernel.work import ThreadApart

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
        self.apart = ThreadsApart()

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
        self.apart.close()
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


def test_work_apart_hands_its_steps_back_to_the_core_thread_in_order() -> None:
    core = _Core()
    ran: list[tuple[int, str]] = []
    ended = threading.Event()

    def note(number: int) -> None:
        ran.append((number, _thread_name()))

    def work(apart: ThreadApart) -> None:
        for number in range(3):
            apart.hand_back(functools.partial(note, number))
        apart.hand_back(ended.set)

    with _opened(core) as thread:
        started = core.apart.run_apart("invented work", work)
        assert ended.wait(timeout=30)
        _call(thread)

    assert started
    assert ran == [(0, "pacha-core"), (1, "pacha-core"), (2, "pacha-core")]


def test_one_work_of_a_name_runs_until_its_last_step_ran_on_the_core_thread() -> None:
    apart = ThreadsApart()
    release = threading.Event()

    def wait(_apart: ThreadApart) -> None:
        release.wait(timeout=30)

    try:
        first = apart.run_apart("invented work", wait)
        second = apart.run_apart("invented work", lambda _apart: None)
        other = apart.run_apart("other work", lambda _apart: None)
        release.set()
        for thread in threading.enumerate():
            if thread.name == "pacha-invented work":
                thread.join(timeout=30)
        before_steps = apart.run_apart("invented work", lambda _apart: None)
        running = apart.runs("invented work")
        apart.run_waiting()
        ended = not apart.runs("invented work")
        after_steps = apart.run_apart("invented work", lambda _apart: None)
    finally:
        release.set()
        apart.close()

    assert [first, second, other, before_steps, after_steps] == [True, False, True, False, True]
    assert running
    assert ended


def test_closing_stops_the_work_after_its_unit_and_drops_its_steps() -> None:
    apart = ThreadsApart()
    units: list[int] = []
    ran: list[int] = []

    def work(through: ThreadApart) -> None:
        while not through.stopping:
            units.append(len(units))
            through.hand_back(lambda: ran.append(1))

    apart.run_apart("invented work", work)
    apart.close()
    apart.run_waiting()

    assert units
    assert not ran
    # A closed core starts no work at all, also of a name that never ran.
    assert not apart.run_apart("other work", lambda _apart: None)


def _thread_name() -> str:
    return threading.current_thread().name.rsplit("_", 1)[0]
