"""The question to the cloud store that comes before each exchange, asked apart from the window.

One thread runs the calls of the window and the exchanges, and a silent cloud store used to hold
that thread for minutes, because rclone tries again up to ten times. ``StoreAsking`` therefore asks
the store on a thread of its own, with the sources of the time beside it, while the core's thread
goes on answering the window (D-1057, D-371). The exchange then starts with the answer in hand.

Every start of an exchange waits here: the clock's, an urgent act's, her own request's and the last
one before PACHA quits. The following rules hold:

- One question runs at a time, and a start that finds one under way shares its answer.
- The waiting starts run one by one in the order in which they came. A call of the window that
  comes during one exchange runs before the next one.
- A start waits for a limited time, ``WaitLimits``, and then runs as an exchange whose store did
  not answer. An answer that comes later reaches no exchange, so it writes nothing.

Only the core's thread changes what waits. The threads that ask, the timers and ``quit`` only wake
the core's thread.
"""

import datetime as dt
import logging
import threading
import time
from collections import deque
from collections.abc import Callable
from concurrent.futures import Future
from dataclasses import dataclass
from typing import Final

from pacha.shared_kernel.daemon_work import start_apart
from pacha.synchronisation.asked_ahead import AskedAhead, StoreQuestion, TimeReading
from pacha.synchronisation.shared_folder_watch import FolderAnswer, NoAnswer, WatchedFolder

_LOG: Final = logging.getLogger(__name__)

_NOT_IN_TIME: Final = "the cloud store gave no answer in the time that PACHA waits"


@dataclass(frozen=True, slots=True)
class WaitLimits:
    """How long an exchange waits for the cloud store and the time before it runs without them.

    Attributes:
        exchange: The wait while PACHA works. A store that answers does so within seconds, and
            the clock asks again five minutes after its last question (D-583).
        quitting: The wait once she quits. The window ends the core ten seconds after it asks it
            to stop, and the closing exchange must log its end before that (D-565).
    """

    exchange: dt.timedelta = dt.timedelta(seconds=60)
    quitting: dt.timedelta = dt.timedelta(seconds=5)


class _Wait[T]:
    """One start's wait for one answer, which ends with the answer or with its limit."""

    def __init__(self, answer: Future[T], wake: Callable[[], None]) -> None:
        self._answer = answer
        self._wake = wake
        self._given_up = False
        self._timers: list[threading.Timer] = []

    @property
    def is_over(self) -> bool:
        """Whether the answer came or the limit passed."""
        return self._given_up or self._answer.done()

    def end_after(self, seconds: float) -> None:
        """Give up after some seconds; the shortest of several limits counts."""
        timer = threading.Timer(max(0.0, seconds), self._give_up)
        timer.daemon = True
        self._timers.append(timer)
        timer.start()

    def take(self) -> T | None:
        """Stop waiting, and give the answer if it came.

        A question that failed in a way nobody foresaw gives None too, so the exchange asks for
        itself and meets the same failure where the log names it.
        """
        for timer in self._timers:
            timer.cancel()
        if not self._answer.done():
            return None
        failure = self._answer.exception()
        if failure is not None:
            _LOG.warning("a question before an exchange stopped: %s", type(failure).__name__)
            return None
        return self._answer.result()

    @property
    def came(self) -> bool:
        """Whether the question has ended, in time or late."""
        return self._answer.done()

    def _give_up(self) -> None:
        self._given_up = True
        self._wake()


class _Question[T]:
    """Asks one thing at a time on a thread apart, and shares a question that is under way."""

    def __init__(self, name: str) -> None:
        self._name = name
        self._asked: Future[T] | None = None

    @property
    def is_under_way(self) -> bool:
        """Whether a question still waits for its answer, even one that no start waits for."""
        return self._asked is not None and not self._asked.done()

    def ask(self, question: Callable[[], T], wake: Callable[[], None]) -> _Wait[T]:
        """Ask, or join the question that is under way."""
        if self._asked is None or self._asked.done():
            self._asked = start_apart(question, self._name)
        wait = _Wait(self._asked, wake)
        self._asked.add_done_callback(lambda _: wake())
        return wait


@dataclass(frozen=True, slots=True)
class _Start:
    """One exchange that waits for its answers.

    Attributes:
        folder: The shared folder that the exchange would ask for.
        store: The wait for the store's answer.
        time: The wait for the reading of the time.
        run: Runs the exchange with what was asked ahead.
    """

    folder: WatchedFolder
    store: _Wait[FolderAnswer]
    time: _Wait[TimeReading | None]
    run: Callable[[AskedAhead], None]

    @property
    def is_ready(self) -> bool:
        """Whether both waits are over."""
        return self.store.is_over and self.time.is_over

    def asked(self) -> AskedAhead:
        """Give what the store and the sources of the time said, each within its limit."""
        late = not self.store.came
        answer = self.store.take()
        if late:
            answer = FolderAnswer(self.folder, NoAnswer(_NOT_IN_TIME))
        return AskedAhead(answer, self.time.take())


class StoreAsking:
    """Asks the cloud store and the sources of the time apart, then runs the waiting exchanges."""

    def __init__(self, wake: Callable[[Callable[[], None]], None], limits: WaitLimits) -> None:
        """Start with no question under way and no exchange waiting.

        Args:
            wake: Queues a step for the core's thread, from any thread. A core that has closed
                drops the step.
            limits: How long an exchange waits for its answers.
        """
        self._wake = wake
        self._limits = limits
        self._starts: deque[_Start] = deque()
        self._store: _Question[FolderAnswer] = _Question("store-question")
        self._time: _Question[TimeReading | None] = _Question("time-question")
        # Until when a quitting PACHA waits, by the stopwatch of Python; None while PACHA works.
        self._quits_at: float | None = None
        # Whether an exchange has run and the calls that came meanwhile have not had their turn.
        self._calls_go_first = False

    @property
    def waits(self) -> bool:
        """Whether an exchange waits for its answers, on the core's thread."""
        return bool(self._starts)

    def start(self, question: StoreQuestion, run: Callable[[AskedAhead], None]) -> None:
        """Let an exchange wait for the store's answer, on the core's thread.

        Args:
            question: Asks the store and the sources of the time.
            run: Runs the exchange with the answers. The core's thread calls it once, after every
                exchange that started to wait earlier.
        """
        store = self._ask(self._store, question.ask_store)
        time_ = self._ask(self._time, question.read_time)
        self._starts.append(_Start(question.folder, store, time_, run))

    def quit(self) -> None:
        """Shorten every wait, from any thread, once she quits PACHA.

        Only the first call counts, so the waits end a fixed time after she quit, however long
        the calls that still run then take.
        """
        if self._quits_at is None:
            self._quits_at = time.monotonic() + self._limits.quitting.total_seconds()
            self._wake(self._shorten)

    def _ask[T](self, question: _Question[T], ask: Callable[[], T]) -> _Wait[T]:
        joins = question.is_under_way
        wait = question.ask(ask, self._wake_next)
        wait.end_after(self._seconds_for(joins=joins))
        return wait

    def _seconds_for(self, *, joins: bool) -> float:
        if self._quits_at is None:
            return self._limits.exchange.total_seconds()
        # A question that was under way when she quit gets no second wait, so a silent store holds
        # the core for one limit in all. A new question, such as the closing exchange's after a
        # store that answered, gets the whole limit.
        if joins:
            return self._quits_at - time.monotonic()
        return self._limits.quitting.total_seconds()

    def _shorten(self) -> None:
        for start in self._starts:
            start.store.end_after(self._seconds_for(joins=True))
            start.time.end_after(self._seconds_for(joins=True))

    def _wake_next(self) -> None:
        self._wake(self._run_next)

    def _run_next(self) -> None:
        # An answer that several exchanges share puts a step in line for each of them, before any
        # call that comes while the first one runs. Those steps therefore do nothing, and the next
        # exchange gets in line again behind the calls.
        if self._calls_go_first or not self._starts or not self._starts[0].is_ready:
            return
        start = self._starts.popleft()
        self._calls_go_first = True
        try:
            start.run(start.asked())
        finally:
            self._wake(self._run_next_after_calls)

    def _run_next_after_calls(self) -> None:
        self._calls_go_first = False
        self._run_next()
