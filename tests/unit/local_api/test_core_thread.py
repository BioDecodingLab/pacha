"""The core's thread runs every automatic exchange, after the call that owed it, until it closes.

A fake core records each call and the thread it ran on, so the tests see the order of the jobs on
the one thread of the core (D-1056, D-565).
"""

import asyncio
import contextlib
import dataclasses
import datetime as dt
import functools
import logging
import sqlite3
import threading
from collections.abc import Callable
from typing import TYPE_CHECKING, cast

import pytest

from pacha.local_api import core_thread
from pacha.local_api.core_thread import CoreThread, ThreadsApart
from pacha.local_api.enforcement import CloudNeeded
from pacha.shared_kernel.bus import NeverReached
from pacha.shared_kernel.daemon_work import start_apart
from pacha.shared_kernel.enumerations import StoreWrites
from pacha.shared_kernel.work import ThreadApart
from pacha.synchronisation.asked_ahead import AnswersAtHand
from pacha.synchronisation.ports import CloudStoreUnreachableError
from tests.support.silent_store import HeldStore, question_to

if TYPE_CHECKING:
    from pacha.local_api.core import Core
    from pacha.local_api.operations import Operation, OperationInput
    from pacha.synchronisation.asked_ahead import StoreQuestion
    from pacha.synchronisation.automatic import DueExchange


# pylint: disable-next=too-many-instance-attributes  # Each test arranges a switch or reads a note.
class _Exchanges:
    def __init__(self, jobs: list[str], sends: "_Sends") -> None:
        self.jobs = jobs
        self.send = sends.send
        self.threads: list[str] = []
        self.urgent_owed = False
        # What a clock tick gives: whether an exchange ran, or the failure it raises.
        self.outcome: bool | ConnectionError = True
        # Whether the last exchange completed, or the secure store's failure that the check meets.
        self.completed: bool | OSError = True
        # Whether the tick's own exchange completes; None leaves the earlier answer in place.
        self.tick_completes: bool | None = None
        self.ticked = threading.Event()
        self.answered: threading.Event | None = None
        # Whether an urgent act's exchange runs, which no act before a sign-up has.
        self.act_exchanges = True

    def tick(self) -> "DueExchange | None":
        if self.outcome is False:
            self._note("tick")
            self.ticked.set()
            return None
        return self._run_tick

    def _run_tick(self) -> None:
        self._note("tick")
        self.ticked.set()
        if isinstance(self.outcome, ConnectionError):
            raise self.outcome
        if self.tick_completes is not None:
            self.completed = self.tick_completes

    def last_completed(self) -> bool:
        self.threads.append(threading.current_thread().name)
        if isinstance(self.completed, OSError):
            raise self.completed
        return self.completed

    def after_act(self) -> "DueExchange | None":
        self.urgent_owed = False
        if not self.act_exchanges:
            self._note("after_act")
            return None
        return self._run_after_act

    def _run_after_act(self) -> None:
        self.wait_for_the_answer("after_act")
        self._note("after_act")

    def send_now(self) -> "DueExchange":
        return self.send

    def wait_for_the_answer(self, job: str) -> None:
        if self.answered is not None and not self.answered.wait(timeout=30):
            # A job that ran before the answer would block the call, so the wait ends at its
            # timeout with the answer unseen.
            self.jobs.append(f"{job} before the answer")

    def closing(self) -> "DueExchange | None":
        return lambda: self._note("closing")

    def _note(self, job: str) -> None:
        self.jobs.append(job)
        self.threads.append(threading.current_thread().name)


class _Sends:
    """Fakes the acts whose answer waits for their send, and the exchange that sends them."""

    def __init__(self, jobs: list[str]) -> None:
        self.jobs = jobs
        # Whether the last call saved an act that owes its send, or the failure of that look.
        self.owes: bool | sqlite3.Error = False
        # Why the exchange took the act back; None keeps the act.
        self.taken_back: NeverReached | None = None
        self.receiving: threading.Event | None = None
        # Whether the exchange stops before it says what became of the act.
        self.stops = False
        self.decided: Callable[[NeverReached | None], None] | None = None

    @property
    def owed(self) -> bool:
        if isinstance(self.owes, sqlite3.Error):
            raise self.owes
        return self.owes

    @property
    def holds(self) -> bool:
        return self.decided is not None

    def hold(self, decided: "Callable[[NeverReached | None], None]") -> object:
        self.owes, self.decided = False, decided
        return decided

    def settle(self, held: object) -> None:
        del held
        self._tell(None)

    def send(self) -> None:
        self.jobs.append("send")
        if self.stops:
            message = "the module's file refused the exchange"
            raise sqlite3.OperationalError(message)
        self._tell(self.taken_back)
        if self.receiving is not None and not self.receiving.wait(timeout=30):
            self.jobs.append("received before the answer")
        self.jobs.append("receive")

    def _tell(self, why: NeverReached | None) -> None:
        decided, self.decided = self.decided, None
        if decided is not None:
            decided(why)


# pylint: disable-next=too-many-instance-attributes  # Each test arranges a switch or reads a note.
class _Core:
    def __init__(self) -> None:
        self.jobs: list[str] = []
        self.sends = _Sends(self.jobs)
        self.exchanges = _Exchanges(self.jobs, self.sends)
        self.subscriber_fails = False
        self.hand_back_fails = False
        self.start_fails = False
        self.look_fails = False
        self.delivery_fails = False
        # The thread of each delivery of the downloads, which its own beat or a test asks for.
        self.deliveries: list[str] = []
        # The looks stand apart from the jobs, since every tick ends with one.
        self.looks: list[str] = []
        # The jobs that came before each start at the opening and after records arrived.
        self.openings: list[list[str]] = []
        self.arrivals: list[list[str]] = []
        self.opening_fails = False
        # Whether a power cut left an act open, or the failure of the exchange that decides it.
        self.left_open: bool | ConnectionError = False
        self.arrival_fails = False
        # The jobs that came before each look for owed work after a call.
        self.call_starts: list[list[str]] = []
        self.call_start_fails = False
        self.owes_exchange = True
        # What an exchange asks the cloud store first; None lets each exchange run at once.
        self.question: StoreQuestion | None = None
        self.at_hand = AnswersAtHand()
        self.apart = ThreadsApart()

    def call(self, operation: object, checked: object) -> object:
        del operation, checked
        self.jobs.append("call")
        self.exchanges.urgent_owed = self.owes_exchange
        if self.subscriber_fails:
            # The bus raises after the outbox took the act's records and its listeners heard
            # of them, so the act stays saved and owes its exchange.
            message = "a subscriber failed"
            raise ExceptionGroup(message, [ValueError("the subscriber's file refused a row")])
        return "saved"

    def hand_back_overdue_assignments(self) -> None:
        self.jobs.append("hand_back")
        self.exchanges.threads.append(threading.current_thread().name)
        if self.hand_back_fails:
            message = "the module's file refused the hand-back"
            raise sqlite3.OperationalError(message)

    def store_question(self) -> "StoreQuestion | None":
        return self.question

    def decide_acts_left_open(self) -> "DueExchange | None":
        return self._decide if self.left_open else None

    def _decide(self) -> None:
        if isinstance(self.left_open, ConnectionError):
            raise self.left_open
        self.jobs.append("decide")

    def start_before_calls(self) -> None:
        self.exchanges.threads.append(threading.current_thread().name)

    def start_at_opening(self) -> None:
        self.openings.append(list(self.jobs))
        self.exchanges.threads.append(threading.current_thread().name)
        if self.opening_fails:
            message = "the module's file refused the composition"
            raise sqlite3.OperationalError(message)

    def start_after_arrival(self) -> None:
        self.exchanges.wait_for_the_answer("start")
        self.arrivals.append(list(self.jobs))
        self.exchanges.threads.append(threading.current_thread().name)
        if self.arrival_fails:
            message = "the module's file refused the start"
            raise sqlite3.OperationalError(message)

    def start_after_call(self) -> None:
        self.exchanges.wait_for_the_answer("start_after_call")
        self.call_starts.append(list(self.jobs))
        self.exchanges.threads.append(threading.current_thread().name)
        if self.call_start_fails:
            message = "the module's file refused the start"
            raise sqlite3.OperationalError(message)

    def start_after_exchange(self) -> None:
        self.jobs.append("start")
        self.exchanges.threads.append(threading.current_thread().name)
        if self.start_fails:
            message = "the module's file refused the start"
            raise sqlite3.OperationalError(message)

    def look_for_new_version(self) -> None:
        self.looks.append(threading.current_thread().name)
        if self.look_fails:
            message = "the folder's answer was not one PACHA reads"
            raise ValueError(message)

    def deliver_downloads(self) -> None:
        self.deliveries.append(threading.current_thread().name)
        if self.delivery_fails:
            message = "the disk is full"
            raise OSError(message)

    def close(self) -> None:
        self.apart.close()
        self.jobs.append("close")


def _opened(core: _Core, ticks: dt.timedelta | None = None) -> CoreThread:
    return CoreThread(lambda: cast("Core", core), ticks)


@dataclasses.dataclass(frozen=True)
class _Named:
    """An operation as the core's thread reads it, by its name alone."""

    name: str


def _call(thread: CoreThread, operation: str = "take_batch") -> object:
    # A thread that never answers fails the test instead of hanging it.
    return asyncio.run(asyncio.wait_for(_run(thread, operation), timeout=30))


async def _run(thread: CoreThread, operation: str = "take_batch") -> object:
    named = cast("Operation", _Named(operation))
    return await thread.run(named, cast("OperationInput", None))


def _pool(threads: list[str]) -> set[str]:
    return {name.rsplit("_", 1)[0] for name in threads}


def test_an_urgent_calls_exchange_runs_next_on_the_core_thread() -> None:
    core = _Core()
    with _opened(core) as thread:
        answer = _call(thread)
        thread.tick()

    assert answer == "saved"
    assert core.jobs == ["call", "after_act", "tick", "hand_back", "start", "closing", "close"]
    assert _pool(core.exchanges.threads) == {"pacha-core"}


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
    assert core.jobs == ["call", "after_act", "tick", "hand_back", "start", "closing", "close"]


def test_a_call_whose_subscriber_failed_still_runs_the_exchange_of_its_act() -> None:
    core = _Core()
    core.subscriber_fails = True
    with _opened(core) as thread:
        with pytest.raises(ExceptionGroup):
            _call(thread)
        thread.tick()

    assert core.jobs == ["call", "after_act", "tick", "hand_back", "start", "closing", "close"]


def test_an_act_that_never_reached_the_store_raises_that_the_store_does_not_answer() -> None:
    # The local API answers 503 to this error, in the words of UC-01 E6.
    core = _Core()
    core.owes_exchange = False
    core.sends.owes, core.sends.taken_back = True, NeverReached(writes=None)
    with _opened(core) as thread, pytest.raises(CloudStoreUnreachableError, match="take_batch"):
        _call(thread)

    assert core.arrivals == [["call", "send", "receive"]]


def test_an_act_that_the_store_did_not_take_raises_what_the_enforcement_point_raises() -> None:
    # The local API answers 507 to this error and names the store's state (UC-10 E3.1).
    core = _Core()
    core.sends.owes, core.sends.taken_back = True, NeverReached(StoreWrites.RESERVE_ONLY)
    with _opened(core) as thread, pytest.raises(CloudNeeded, match="take_batch") as raised:
        _call(thread)

    assert raised.value.writes is StoreWrites.RESERVE_ONLY


def test_an_act_answers_once_its_send_ended_and_before_its_exchange_receives() -> None:
    # An act waits for its own confirmation, never for the files of the others (UC-10).
    core = _Core()
    core.sends.owes = True
    core.sends.receiving = threading.Event()
    with _opened(core) as thread:
        answer = _call(thread)
        sent = list(core.jobs)
        core.sends.receiving.set()

    assert answer == "saved"
    assert sent == ["call", "send"]
    # The send carried what an urgent act of the same call would have sent.
    assert core.jobs == ["call", "send", "receive", "closing", "close"]


def test_an_act_whose_subscriber_failed_keeps_that_failure_when_pacha_takes_it_back() -> None:
    core = _Core()
    core.subscriber_fails = True
    core.sends.owes, core.sends.taken_back = True, NeverReached(writes=None)
    with _opened(core) as thread, pytest.raises(ExceptionGroup):
        _call(thread)

    assert core.jobs[:2] == ["call", "send"]


@pytest.mark.parametrize("look_fails", [True, False], ids=["the look", "the exchange"])
def test_a_failure_behind_an_act_leaves_its_answer_as_it_was(*, look_fails: bool) -> None:
    # The act's records are saved, so its caller hears of the act and never of the exchange.
    core = _Core()
    core.owes_exchange = False
    core.sends.stops = True
    core.sends.owes = (
        sqlite3.OperationalError("the outbox refused the look") if look_fails else True
    )
    with _opened(core) as thread:
        answer = _call(thread)

    assert answer == "saved"
    assert not core.arrivals


def test_a_call_whose_caller_left_before_it_began_saves_nothing() -> None:
    async def call_and_leave() -> None:
        call = asyncio.create_task(_run(thread))
        # The task needs one turn to put its call in the thread's queue.
        await asyncio.sleep(0)
        call.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await call

    core = _Core()
    core.exchanges.answered = threading.Event()
    with _opened(core) as thread:
        _call(thread)
        # The first call's exchange holds the thread, so the second call still waits its turn.
        asyncio.run(call_and_leave())
        core.exchanges.answered.set()

    assert core.jobs == ["call", "after_act", "closing", "close"]


def test_a_failing_automatic_exchange_leaves_a_log_line_and_the_thread_runs_the_next_job(
    caplog: pytest.LogCaptureFixture,
) -> None:
    core = _Core()
    core.exchanges.outcome = ConnectionError("the store answered nothing")
    with caplog.at_level(logging.WARNING), _opened(core) as thread:
        first = thread.tick()
        core.exchanges.outcome = True
        second = thread.tick()

    assert (first, second) == (False, True)
    assert core.jobs[:4] == ["tick", "tick", "hand_back", "start"]
    assert [record.getMessage() for record in caplog.records] == [
        "an automatic exchange stopped: ConnectionError"
    ]


def test_an_exchange_runs_although_its_question_to_the_store_could_not_be_made(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    def refuse() -> None:
        message = "the module's file refused the read"
        raise sqlite3.OperationalError(message)

    core = _Core()
    # The stub goes before the core closes, also after a failed wait, since the closing exchange
    # asks the store too.
    with (
        caplog.at_level(logging.WARNING),
        _opened(core) as thread,
        monkeypatch.context() as patched,
    ):
        patched.setattr(core, "store_question", refuse)
        # A tick left without an end would stop the clock for good, so the wait has its limit.
        ticked = start_apart(thread.tick, "a tick of the test").result(30)

    assert ticked
    assert core.jobs[0] == "tick"
    assert [record.getMessage() for record in caplog.records] == [
        "the question to the cloud store stopped: OperationalError"
    ]


def test_a_tick_that_runs_no_exchange_hands_back_nothing() -> None:
    # A hand-back that waits leaves its assignment open, so only an exchange may let PACHA hand
    # back again (UC-05 V4.1, D-370).
    core = _Core()
    core.exchanges.outcome = False
    with _opened(core) as thread:
        ran = thread.tick()

    assert not ran
    assert core.jobs == ["tick", "closing", "close"]


def test_a_tick_whose_exchange_did_not_complete_hands_back_nothing() -> None:
    # An exchange that ended Unreachable, Full or Refused still ran, yet a hand-back needs the
    # cloud store, so an offline computer writes none every five minutes (UC-05 V1, CE-4). The
    # exchange before this tick completed, so the tick must read the outcome of its own exchange:
    # the exchange at 10:02 completes, the network drops, and the one at 10:07 ends Unreachable.
    core = _Core()
    core.exchanges.tick_completes = False
    with _opened(core) as thread:
        ran = thread.tick()

    assert ran
    assert core.jobs == ["tick", "closing", "close"]


@pytest.mark.parametrize(
    ("check_failure", "jobs", "failure"),
    [
        (None, ["tick", "hand_back", "start"], "OperationalError"),
        (OSError("the secure store answered nothing"), ["tick"], "OSError"),
    ],
    ids=["hand-back", "check-of-the-exchange"],
)
def test_a_failing_hand_back_leaves_a_log_line_and_the_tick_still_reports_its_exchange(
    caplog: pytest.LogCaptureFixture, check_failure: OSError | None, jobs: list[str], failure: str
) -> None:
    core = _Core()
    core.exchanges.completed = True if check_failure is None else check_failure
    core.hand_back_fails = True
    with caplog.at_level(logging.WARNING), _opened(core) as thread:
        ran = thread.tick()

    assert ran
    assert core.jobs == [*jobs, "closing", "close"]
    assert [record.getMessage() for record in caplog.records] == [
        f"the hand-back of overdue assignments stopped: {failure}"
    ]


def test_a_failing_start_after_an_exchange_leaves_a_log_line_and_the_tick_still_reports_it(
    caplog: pytest.LogCaptureFixture,
) -> None:
    core = _Core()
    core.start_fails = True
    with caplog.at_level(logging.WARNING), _opened(core) as thread:
        ran = thread.tick()

    assert ran
    assert core.jobs == ["tick", "hand_back", "start", "closing", "close"]
    assert [record.getMessage() for record in caplog.records] == [
        "the start after an exchange stopped: OperationalError"
    ]


def test_the_starts_at_the_opening_run_before_the_first_call() -> None:
    # A person who lost her access opens PACHA, and the copy goes before she can open a photo
    # (UC-36 main-delete.2, D-769).
    core = _Core()
    with _opened(core) as thread:
        _call(thread)

    assert core.openings == [[]]
    assert _pool(core.exchanges.threads) == {"pacha-core"}


def test_what_a_power_cut_left_open_is_decided_before_the_starts_and_the_first_call() -> None:
    # The starts send media, which wait until PACHA knows whether a take counted (UC-01 E9.1). The
    # exchange may also bring records, whose work starts as after any other exchange.
    core = _Core()
    core.left_open = True
    core.owes_exchange = False
    with _opened(core) as thread:
        _call(thread)

    assert core.openings == [["decide"]]
    assert core.arrivals == [["decide"]]
    assert core.jobs[:2] == ["decide", "call"]


def test_no_work_of_a_call_starts_while_the_exchange_of_the_opening_waits() -> None:
    # The starts at the opening put the runs of the last session in order first, and media wait
    # until PACHA knows which acts stand (UC-01 E9.1).
    core, store = _Core(), HeldStore()
    core.left_open, core.owes_exchange = True, False
    core.question = question_to(store)
    with _opened(core) as thread:
        # The second call answers after the look for work that the first one owes.
        answers = [_call(thread), _call(thread)]
        meanwhile = (list(core.call_starts), list(core.openings))
        store.speaks.set()

    assert answers == ["saved", "saved"]
    assert meanwhile == ([], [])
    assert core.openings == [["call", "call", "decide"]]


def test_no_work_of_a_call_starts_while_an_act_waits_for_its_send() -> None:
    # PACHA may still take the act back, and a run that it started would then run for nothing.
    core, store = _Core(), HeldStore()
    core.owes_exchange, core.sends.owes = False, True
    core.question = question_to(store)
    with _opened(core) as thread:
        act = start_apart(lambda: _call(thread), "an act of the test")
        assert store.asked.wait(30)
        answers = [_call(thread, "a query"), _call(thread, "a query")]
        meanwhile = (list(core.call_starts), act.done())
        store.speaks.set()
        act.result(30)

    assert answers == ["saved", "saved"]
    assert meanwhile == ([], False)
    # The end of the send starts what the calls owed.
    assert core.call_starts == [["call", "call", "call", "send", "receive"]]


def test_an_opening_whose_exchange_fails_still_runs_the_starts(
    caplog: pytest.LogCaptureFixture,
) -> None:
    core = _Core()
    core.left_open = ConnectionError("the store answered nothing")
    with caplog.at_level(logging.WARNING), _opened(core) as thread:
        answer = _call(thread)

    assert answer == "saved"
    assert core.openings == [[]]
    assert [record.getMessage() for record in caplog.records] == [
        "an automatic exchange stopped: ConnectionError"
    ]


def test_a_failing_opening_leaves_a_log_line_and_the_first_call_still_answers(
    caplog: pytest.LogCaptureFixture,
) -> None:
    core = _Core()
    core.opening_fails = True
    with caplog.at_level(logging.WARNING), _opened(core) as thread:
        answer = _call(thread)

    assert answer == "saved"
    assert [record.getMessage() for record in caplog.records] == [
        "the starts at PACHA's opening stopped: OperationalError"
    ]


@pytest.mark.parametrize("completed", [True, False], ids=["completed", "cut-short"])
def test_the_starts_after_an_arrival_follow_each_exchange_of_the_clock(*, completed: bool) -> None:
    # An exchange that lost its connection half-way may have brought records before that.
    core = _Core()
    core.exchanges.tick_completes = completed
    with _opened(core) as thread:
        thread.tick()

    assert core.arrivals == [["tick"]]


def test_the_starts_after_an_arrival_follow_the_exchange_of_an_urgent_act() -> None:
    # A take is an urgent act, and its media arrive once its own exchange ran (UC-01 main.4).
    core = _Core()
    with _opened(core) as thread:
        _call(thread)

    assert core.arrivals == [["call", "after_act"]]


def test_an_urgent_act_whose_exchange_did_not_run_starts_nothing() -> None:
    core = _Core()
    core.exchanges.act_exchanges = False
    with _opened(core) as thread:
        _call(thread)

    assert not core.arrivals


def test_the_starts_after_an_arrival_follow_the_exchange_that_a_person_asks_for() -> None:
    core = _Core()
    core.owes_exchange = False
    with _opened(core) as thread:
        _call(thread, "synchronise")

    assert core.arrivals == [["call"]]


def test_an_exchange_that_a_person_asks_for_answers_before_its_starts_go_on() -> None:
    # She sees what the exchange brought at once, and the starts follow the answer (D-577).
    core = _Core()
    core.owes_exchange = False
    answered = threading.Event()
    core.exchanges.answered = answered
    with _opened(core) as thread:
        answer = _call(thread, "synchronise")
        answered.set()

    assert answer == "saved"
    assert core.arrivals == [["call"]]


def test_the_look_for_owed_work_follows_the_answer_and_comes_before_the_exchange() -> None:
    # An import answers at once, and its card gets its run however long the cloud store then
    # takes (UC-14 main.17, D-833).
    core = _Core()
    answered = threading.Event()
    core.exchanges.answered = answered
    with _opened(core) as thread:
        answer = _call(thread)
        answered.set()

    assert answer == "saved"
    assert core.call_starts == [["call"]]
    assert core.jobs[:2] == ["call", "after_act"]
    assert _pool(core.exchanges.threads) == {"pacha-core"}


def test_the_look_for_owed_work_follows_a_call_whose_subscriber_failed() -> None:
    # The act's records are saved all the same, so the card they imported still owes its run.
    core = _Core()
    core.subscriber_fails = True
    with _opened(core) as thread, pytest.raises(ExceptionGroup):
        _call(thread)

    assert core.call_starts == [["call"]]


def test_a_failing_look_after_a_call_leaves_a_log_line_and_the_exchange_still_runs(
    caplog: pytest.LogCaptureFixture,
) -> None:
    core = _Core()
    core.call_start_fails = True
    with caplog.at_level(logging.WARNING), _opened(core) as thread:
        answer = _call(thread)

    assert answer == "saved"
    assert core.jobs == ["call", "after_act", "closing", "close"]
    assert [record.getMessage() for record in caplog.records] == [
        "the starts after a call stopped: OperationalError"
    ]


def test_no_start_after_an_arrival_runs_without_an_exchange() -> None:
    # The closing exchange starts nothing either, since the core closes its files right after.
    core = _Core()
    core.owes_exchange = False
    core.exchanges.outcome = False
    with _opened(core) as thread:
        _call(thread, "list_batches")
        thread.tick()

    assert not core.arrivals
    assert core.jobs == ["call", "tick", "closing", "close"]


def test_a_failing_start_after_an_arrival_leaves_a_log_line_and_the_hand_back_still_runs(
    caplog: pytest.LogCaptureFixture,
) -> None:
    core = _Core()
    core.arrival_fails = True
    with caplog.at_level(logging.WARNING), _opened(core) as thread:
        thread.tick()

    assert core.jobs == ["tick", "hand_back", "start", "closing", "close"]
    assert [record.getMessage() for record in caplog.records] == [
        "the starts after records arrived stopped: OperationalError"
    ]


def test_the_clock_ticks_on_its_own_thread_until_the_core_closes() -> None:
    core = _Core()
    with _opened(core, ticks=dt.timedelta(milliseconds=5)):
        ticked = core.exchanges.ticked.wait(timeout=60)

    assert ticked is True
    assert core.jobs[-2:] == ["closing", "close"]
    assert "tick" not in core.jobs[core.jobs.index("closing") :]
    assert _pool(core.exchanges.threads) == {"pacha-core"}


def _clocks() -> set[threading.Thread]:
    return {thread for thread in threading.enumerate() if thread.name == "pacha-clock"}


def test_a_delivery_of_the_downloads_that_fails_is_logged_and_raises_nothing(
    caplog: pytest.LogCaptureFixture,
) -> None:
    core = _Core()
    core.delivery_fails = True

    with _opened(core) as thread:
        # A delivery that raised here would end the beat's thread for good (QA-9).
        thread.deliver_downloads()

    assert _pool(core.deliveries) == {"pacha-core"}
    assert "the delivery of a download stopped: OSError" in caplog.text


def test_closing_the_core_ends_its_clock_threads() -> None:
    # A clock left running after the core's thread stopped would fail at its next beat. A tick
    # of an hour never beats in this test, and the beat of the downloads ends with the clock,
    # so only the closing can end the two threads (D-565, QA-9).
    earlier = _clocks()
    with _opened(_Core(), ticks=dt.timedelta(hours=1)):
        started = _clocks() - earlier

    assert len(started) == 2
    assert not any(clock.is_alive() for clock in started)


def test_a_core_opened_with_no_ticks_starts_no_clock() -> None:
    earlier = _clocks()

    with _opened(_Core()):
        started = _clocks() - earlier

    assert started == set()


def test_the_downloads_beat_at_least_once_a_second(monkeypatch: pytest.MonkeyPatch) -> None:
    # The progress of a download is due in the list within a second (QA-9). A clock that only
    # notes its intervals replaces the real one, so the test waits for no beat.
    intervals: dict[Callable[[], object], dt.timedelta] = {}

    class _NotingClock:
        def __init__(self, beat: Callable[[], object], every: dt.timedelta) -> None:
            intervals[beat] = every

        def stop(self) -> None:
            pass

    monkeypatch.setattr(core_thread, "Metronome", _NotingClock)

    with _opened(_Core(), ticks=dt.timedelta(hours=1)) as thread:
        every = intervals[thread.deliver_downloads]

    assert every <= dt.timedelta(seconds=1)


def test_closing_closes_the_core_even_when_the_closing_exchange_fails() -> None:
    core = _Core()

    def refuse() -> None:
        message = "the store refused the computer"
        raise PermissionError(message)

    core.exchanges.closing = lambda: refuse  # type: ignore[method-assign]  # The test replaces one job.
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


def test_closing_runs_a_conclusion_on_the_closing_thread_and_drops_the_plain_steps() -> None:
    apart = ThreadsApart()
    ran: list[tuple[str, str]] = []

    def work(through: ThreadApart) -> None:
        # The conclusion sits between two plain steps, so the test sees that the close keeps the
        # order of what it runs and drops only the plain steps.
        through.hand_back(lambda: ran.append(("before", _thread_name())))
        through.hand_back_conclusion(lambda: ran.append(("conclusion", _thread_name())))
        through.hand_back(lambda: ran.append(("after", _thread_name())))
        through.hand_back_conclusion(lambda: ran.append(("last conclusion", _thread_name())))

    apart.run_apart("invented work", work)
    apart.close()

    # The test thread calls close, as the core's thread does when the core closes.
    assert ran == [
        ("conclusion", _thread_name()),
        ("last conclusion", _thread_name()),
    ]
    apart.run_waiting()
    assert len(ran) == 2


def test_a_conclusion_that_fails_at_closing_does_not_keep_the_next_one_from_running(
    caplog: pytest.LogCaptureFixture,
) -> None:
    apart = ThreadsApart()
    ran: list[str] = []

    def refuse() -> None:
        message = "the module's file refused the records"
        raise sqlite3.OperationalError(message)

    def work(through: ThreadApart) -> None:
        through.hand_back_conclusion(refuse)
        through.hand_back_conclusion(lambda: ran.append("second"))

    apart.run_apart("invented work", work)
    with caplog.at_level(logging.WARNING):
        apart.close()

    assert ran == ["second"]
    assert [record.getMessage() for record in caplog.records] == [
        "a step of work apart failed: OperationalError"
    ]


def test_a_conclusion_runs_in_order_with_the_plain_steps_while_the_core_runs() -> None:
    apart = ThreadsApart()
    ran: list[str] = []

    def work(through: ThreadApart) -> None:
        through.hand_back(lambda: ran.append("plain"))
        through.hand_back_conclusion(lambda: ran.append("conclusion"))

    apart.run_apart("invented work", work)
    for thread in threading.enumerate():
        if thread.name == "pacha-invented work":
            thread.join(timeout=30)
    apart.run_waiting()
    apart.close()

    assert ran == ["plain", "conclusion"]


def test_a_conclusion_asks_the_core_thread_to_run_it_as_a_plain_step_does() -> None:
    core = _Core()
    ran, ends = threading.Event(), threading.Event()

    def work(through: ThreadApart) -> None:
        through.hand_back_conclusion(ran.set)
        # The work's own end hands back a step that wakes the core's thread too, so the work
        # waits here and the conclusion has to ask for its run alone.
        ends.wait(timeout=30)

    with _opened(core):
        core.apart.run_apart("invented work", work)
        try:
            # The core's thread runs the step by itself, so the wait ends without any call.
            assert ran.wait(timeout=30)
        finally:
            ends.set()


def _thread_name() -> str:
    return threading.current_thread().name.rsplit("_", 1)[0]


@pytest.mark.parametrize("exchanged", [True, False], ids=["after an exchange", "without one"])
def test_every_tick_lets_the_core_look_for_a_new_version_on_its_thread(*, exchanged: bool) -> None:
    core = _Core()
    core.exchanges.outcome = exchanged
    with _opened(core) as thread:
        thread.tick()

    assert len(core.looks) == 1
    assert core.looks[0].startswith("pacha-core")


def test_a_failing_look_leaves_a_log_line_and_the_tick_still_reports_its_exchange(
    caplog: pytest.LogCaptureFixture,
) -> None:
    core = _Core()
    core.look_fails = True
    with caplog.at_level(logging.WARNING), _opened(core) as thread:
        ran = thread.tick()

    assert ran
    assert [record.getMessage() for record in caplog.records] == [
        "the look for a new version stopped: ValueError"
    ]
