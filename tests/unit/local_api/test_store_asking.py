"""How long an exchange waits for the cloud store and the time, while PACHA works and as it quits.

A recorded timer takes the place of Python's own and a fake stopwatch the place of its clock, so a
test reads each limit without waiting for it (D-1119). The order of the exchanges and what a silent
store does to them are tested over a founded core in
tests/integration/local_api/test_store_asked_apart.py.
"""

import queue
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field

import pytest

from pacha.local_api.store_asking import StoreAsking, WaitLimits
from pacha.synchronisation.asked_ahead import AskedAhead
from pacha.synchronisation.shared_folder_watch import FolderListed, NoAnswer
from tests.support.silent_store import (
    PATIENCE_SECONDS,
    HeldStore,
    question_to,
    wait_for_questions_to_end,
)
from tests.support.synchronisation import FakeCloudStore


@dataclass
class _Timers:
    """The timers that the waits start, and the stopwatch that a quitting PACHA reads.

    Attributes:
        seconds: How long each timer runs, in the order of their starts.
        daemons: Whether each of them lets Python end while it runs.
        ends: What each of them calls at its end, which ``ring`` calls in its place.
        cancelled: The place in ``ends`` of each timer that was cancelled.
        now: The reading of the stopwatch.
    """

    seconds: list[float] = field(default_factory=list)
    daemons: list[bool] = field(default_factory=list)
    ends: list[Callable[[], None]] = field(default_factory=list)
    cancelled: set[int] = field(default_factory=set)
    now: float = 100.0

    def ring(self, number: int) -> None:
        """Let a timer end, unless it was cancelled, as Python's own does."""
        if number not in self.cancelled:
            self.ends[number]()


@pytest.fixture(name="timers")
def _timers(monkeypatch: pytest.MonkeyPatch) -> _Timers:
    timers = _Timers()

    class _Recorded:
        def __init__(self, seconds: float, end: Callable[[], None]) -> None:
            self.daemon = False
            self._seconds = seconds
            self._number = len(timers.ends)
            timers.ends.append(end)

        def start(self) -> None:
            timers.seconds.append(self._seconds)
            timers.daemons.append(self.daemon)

        def cancel(self) -> None:
            timers.cancelled.add(self._number)

    monkeypatch.setattr("pacha.local_api.store_asking.threading.Timer", _Recorded)
    monkeypatch.setattr("pacha.local_api.store_asking.time.monotonic", lambda: timers.now)
    return timers


@pytest.fixture(name="store")
def _store() -> Iterator[HeldStore]:
    store = HeldStore()
    yield store
    store.speaks.set()


@dataclass
class _CoreThread:
    """Keeps the steps for the core's thread until the test, in its place, runs them."""

    steps: queue.SimpleQueue[Callable[[], None]] = field(default_factory=queue.SimpleQueue)

    def asking(self) -> StoreAsking:
        """Give the waits that wake this thread, with PACHA's own limits."""
        return StoreAsking(self.steps.put, WaitLimits())

    def run_steps(self) -> None:
        """Run every step that waits, also one that an earlier step adds."""
        while not self.steps.empty():
            self.steps.get()()

    def run_until(self, reached: Callable[[], bool]) -> None:
        """Run the steps as they come, until the test has what it waits for."""
        while not reached():
            self.steps.get(timeout=PATIENCE_SECONDS)()


def _start(
    asking: StoreAsking, store: FakeCloudStore, run: Callable[[AskedAhead], None] = lambda _: None
) -> None:
    asking.start(question_to(store), run)


def test_an_exchange_waits_a_minute_for_the_store_and_for_the_time(
    timers: _Timers, store: HeldStore
) -> None:
    _start(_CoreThread().asking(), store)

    # No timer may hold Python's end, which the window waits for only ten seconds (D-565).
    assert (timers.seconds, timers.daemons) == ([60.0, 60.0], [True, True])


def test_quitting_leaves_one_wait_of_five_seconds_for_the_question_under_way(
    timers: _Timers, store: HeldStore
) -> None:
    core = _CoreThread()
    asking = core.asking()
    _start(asking, store)
    timers.seconds.clear()

    asking.quit()
    core.run_steps()
    timers.now += 4
    asking.quit()
    _start(asking, store)

    # The closing exchange joins the silent question four seconds later and waits for what is left,
    # so the two waits never add up to the ten seconds after which the window ends the core.
    shortened, joined = timers.seconds[:2], timers.seconds[2]
    assert (shortened, joined) == ([5.0, 5.0], 1.0)


def test_a_question_asked_after_she_quit_gets_the_whole_five_seconds(
    timers: _Timers, store: HeldStore
) -> None:
    asking = _CoreThread().asking()
    asking.quit()
    timers.now += 4

    _start(asking, store)

    assert timers.seconds == [5.0, 5.0]


def test_a_later_exchange_whose_limit_passes_first_runs_right_after_the_earlier_one(
    timers: _Timers, store: HeldStore
) -> None:
    core, ran = _CoreThread(), list[str]()
    asking = core.asking()
    _start(asking, store, lambda _: ran.append("earlier"))
    _start(asking, store, lambda _: ran.append("later"))
    earlier, later = (0, 1), (2, 3)

    # Every wait ends at one instant once she quits, and the timers may ring in any order.
    for number in (*later, *earlier):
        timers.ring(number)
        core.run_steps()

    assert ran == ["earlier", "later"]
    assert not asking.waits


def test_a_call_that_comes_during_an_exchange_runs_before_the_next_exchange(
    timers: _Timers, store: HeldStore
) -> None:
    core, ran = _CoreThread(), list[str]()
    asking = core.asking()

    def run_first(_: AskedAhead) -> None:
        ran.append("first exchange")
        core.steps.put(lambda: ran.append("her call"))

    _start(asking, store, run_first)
    _start(asking, store, lambda _: ran.append("next exchange"))

    # Each of the four waits puts its step in line before the first exchange runs.
    for number in range(4):
        timers.ring(number)
    core.run_steps()

    assert ran == ["first exchange", "her call", "next exchange"]


def test_an_exchange_that_fails_lets_the_next_one_run(timers: _Timers, store: HeldStore) -> None:
    core, ran = _CoreThread(), list[str]()
    asking = core.asking()

    def fail(_: AskedAhead) -> None:
        message = "an invented fault of the exchange"
        raise RuntimeError(message)

    _start(asking, store, fail)
    _start(asking, store, lambda _: ran.append("next exchange"))
    for number in range(4):
        timers.ring(number)

    with pytest.raises(RuntimeError):
        core.run_steps()
    core.run_steps()

    assert ran == ["next exchange"]


def test_an_answer_that_comes_after_the_limit_never_reaches_the_next_exchange(
    timers: _Timers, store: HeldStore
) -> None:
    store.folders.add("shared")
    core, handed = _CoreThread(), list[AskedAhead]()
    asking = core.asking()
    _start(asking, store, handed.append)
    assert store.asked.wait(PATIENCE_SECONDS)
    timers.ring(0)
    timers.ring(1)
    core.run_until(lambda: len(handed) == 1)
    # The late answer says that the connection failed, and the store answers again right after it.
    store.unreachable = True
    store.speaks.set()
    wait_for_questions_to_end()
    store.unreachable = False

    _start(asking, store, handed.append)
    core.run_until(lambda: len(handed) == 2)

    replies = [None if asked.folder is None else type(asked.folder.reply) for asked in handed]
    assert replies == [NoAnswer, FolderListed]


def test_an_exchange_that_has_its_answers_stops_its_timers(timers: _Timers) -> None:
    core, handed = _CoreThread(), list[AskedAhead]()

    _start(core.asking(), FakeCloudStore(), handed.append)
    core.run_until(lambda: len(handed) == 1)

    # A timer left running would hold a thread for a minute after every exchange.
    assert timers.cancelled == {0, 1}
