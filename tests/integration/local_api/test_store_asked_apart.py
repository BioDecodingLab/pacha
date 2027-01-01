"""The window goes on while an exchange waits for a silent cloud store (UC-10 E1, D-371).

A founded core runs over a store that keeps each question on an event, so a test sees the calls of
the window, the order of the exchanges and PACHA's end while the store says nothing. The store
then speaks, or an exchange reaches its limit first. Each row of the exchange log tells what an
exchange did.
"""

import asyncio
import datetime as dt
import functools
import logging
import threading
from collections.abc import Callable, Iterator
from concurrent.futures import Future
from contextlib import closing
from pathlib import Path
from typing import TYPE_CHECKING, Final

import pytest

from pacha.local_api.core import Core
from pacha.local_api.core_thread import CoreThread
from pacha.local_api.operations import Operation, OperationInput
from pacha.local_api.store_asking import WaitLimits
from pacha.shared_kernel.daemon_work import start_apart
from pacha.shared_kernel.files import Module, own_file_path
from pacha.shared_kernel.own_lock import open_file
from pacha.shared_kernel.services import MarkedTime
from pacha.synchronisation.asked_ahead import TimeReading
from pacha.synchronisation.ports import CloudStoreRefusedError
from tests.support.founded_core import MINUTE, FoundedCore, founded_core, reopened_core
from tests.support.silent_store import PATIENCE_SECONDS, SilentStore

if TYPE_CHECKING:
    from pacha.shared_kernel.identifiers import PersonId

_SHORT: Final = dt.timedelta(milliseconds=50)
"""A wait that ends at once, for a store that says nothing during the test."""
_LONG: Final = dt.timedelta(hours=1)
"""A wait that never ends by itself during a test."""


@pytest.fixture(name="store")
def _store() -> SilentStore:
    return SilentStore()


@pytest.fixture(name="founded")
def _founded(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, store: SilentStore
) -> Iterator[FoundedCore]:
    with founded_core(tmp_path, monkeypatch, store=store) as founded:
        founded.core.tick()
        yield founded
        store.speak()


@pytest.fixture(name="closed")
def _closed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, store: SilentStore) -> FoundedCore:
    """A founded core that closed, which a test opens again with limits of its own."""
    with founded_core(tmp_path, monkeypatch, store=store) as founded:
        founded.core.tick()
    return founded


def _ended(founded: FoundedCore) -> list[tuple[str, str, int]]:
    """Read the trigger, the outcome and the sent files of each exchange, also of a closed core."""
    query = "SELECT trigger, outcome, sent_files FROM exchange_log ORDER BY rowid"
    file = own_file_path(founded.data, Module.SYNCHRONISATION)
    with closing(open_file(file, read_only=True)) as connection:
        return connection.execute(query).fetchall()


def _call_of_the_window(founded: FoundedCore) -> int:
    """Call a query, which the core's thread answers only when no exchange holds it."""
    answer = founded.call("/desktop_shell/list_background_tasks", member=founded.founder)
    return answer.status_code


def _ask_for_an_exchange(founded: FoundedCore) -> int:
    answer = founded.call(
        "/synchronisation/synchronise",
        member=founded.founder,
        trigger="Request",
        scope="RecordsOnly",
    )
    return answer.status_code


def _tick_of_the_clock(founded: FoundedCore) -> int:
    return int(founded.tick_at(5))


def _urgent_act(founded: FoundedCore) -> int:
    founded.record_person()
    return 1


@pytest.mark.parametrize(
    ("start", "trigger"),
    [(_tick_of_the_clock, "Clock"), (_urgent_act, "UrgentAct"), (_ask_for_an_exchange, "Request")],
    ids=["clock", "urgent act", "her request"],
)
def test_the_window_has_its_answer_while_an_exchange_waits_for_the_store(
    founded: FoundedCore, store: SilentStore, start: Callable[[FoundedCore], int], trigger: str
) -> None:
    before = len(founded.log())
    store.fall_silent()
    started = start_apart(lambda: start(founded), "a start of the test")
    store.wait_for_question()

    answer = _call_of_the_window(founded)
    answered_meanwhile, log_meanwhile = store.answered, founded.log()
    store.speak()
    started.result(PATIENCE_SECONDS)
    founded.wait_for_exchanges(before + 1)

    assert answer == 200
    # The store still said nothing when the window had its answer, and no exchange had begun.
    assert (answered_meanwhile, len(log_meanwhile)) == (0, before)
    assert [(row[0], row[1]) for row in _ended(founded)[before:]] == [(trigger, "completed")]


def test_an_exchange_ends_unreachable_at_its_limit_and_asks_the_silent_store_once(
    closed: FoundedCore, store: SilentStore
) -> None:
    store.fall_silent()
    with reopened_core(closed, WaitLimits(exchange=_SHORT, quitting=_SHORT)) as founded:
        succeeded = founded.log()[-1].started
        before = len(founded.log())
        founded.leave_waiting()

        ticks = [founded.tick_at(minutes) for minutes in (5, 10)]

        status = founded.call("/synchronisation/get_exchange_status", member=founded.founder)
        ended = _ended(founded)[before:]
        asked = (store.questions, store.calls)
        store.listing_refused = CloudStoreRefusedError("the drive denies the folder")
        store.speak()
        # The late answer would reach the core's thread before this call does.
        _call_of_the_window(founded)
        later = _ended(founded)[before:]
        refusals = founded.rows(Module.SYNCHRONISATION, "SELECT * FROM folder_refusal")

    # The founder is a coordinator, whose exchange would also read who can open each folder.
    assert ticks == [True, True]
    assert ended == [("Clock", "unreachable", 0), ("ConnectionReturned", "unreachable", 0)]
    # The first question still waited at the second tick, so PACHA asked no other.
    assert asked == (1, 0)
    assert status.json()["outcome"] == "NotConnected"
    assert dt.datetime.fromisoformat(status.json()["last_exchange_succeeded_at"]) == succeeded
    assert (later, refusals) == (ended, [])


def test_the_first_exchange_after_a_silent_store_sends_what_waits(
    closed: FoundedCore, store: SilentStore
) -> None:
    store.fall_silent()
    with reopened_core(closed, WaitLimits(exchange=_SHORT, quitting=_SHORT)) as founded:
        founded.tick_at(5)
    store.speak()
    with reopened_core(closed, WaitLimits()) as founded:
        founded.leave_waiting()

        founded.tick_at(10)
        ended = _ended(founded)

    # The return of the store sends what waits at once, before the fifteen minutes of a send.
    assert ended[-1] == ("ConnectionReturned", "completed", 1)


def test_the_exchanges_that_wait_share_one_question_and_run_in_the_order_of_their_starts(
    founded: FoundedCore, store: SilentStore
) -> None:
    before = len(founded.log())
    store.fall_silent()
    tick = start_apart(lambda: founded.tick_at(5), "a tick of the test")
    store.wait_for_question()
    act = start_apart(founded.record_person, "an act of the test")
    _wait_until(lambda: founded.waiting() > 0, "the act was never saved")
    # Two calls more, so the exchange that the act owes has joined the question by now.
    meanwhile = [_call_of_the_window(founded), _call_of_the_window(founded)]

    store.speak()
    for started in (tick, act):
        started.result(PATIENCE_SECONDS)
    founded.wait_for_exchanges(before + 2)

    assert meanwhile == [200, 200]
    assert store.questions == 1
    # The clock's exchange is no send, so the act's own one carries the act's record.
    assert _ended(founded)[before:] == [("Clock", "completed", 0), ("UrgentAct", "completed", 1)]


def test_an_act_behind_a_clock_exchange_goes_up_in_it_and_before_its_answer(
    founded: FoundedCore, store: SilentStore
) -> None:
    before = len(founded.log())
    store.fall_silent()
    tick = start_apart(lambda: founded.tick_at(5), "a tick of the test")
    store.wait_for_question()
    act = start_apart(lambda: founded.rename("Ridge founder"), "an act of the test")
    _wait_until(lambda: founded.undecided() > 0, "the act was never saved")
    _call_of_the_window(founded)

    store.speak()
    answers = (tick.result(PATIENCE_SECONDS), act.result(PATIENCE_SECONDS))
    founded.wait_for_exchanges(before + 2)

    # A clock exchange sends every fifteen minutes only, and it would otherwise tell the act that
    # PACHA keeps it while its records still wait here (UC-01 E6).
    assert answers == (True, (204, None))
    assert _ended(founded)[before:] == [("Clock", "completed", 1), ("UrgentAct", "completed", 0)]


@pytest.fixture(name="saved")
def _saved(founded: FoundedCore, monkeypatch: pytest.MonkeyPatch) -> list[object]:
    """The display names that the founder gave, in the order in which PACHA saved them."""
    names: list[object] = []
    call_of_core = Core.call

    def call_and_note(core: Core, operation: Operation, checked: OperationInput) -> object:
        answer = call_of_core(core, operation, checked)
        if operation.name == "change_display_name":
            names.append(operation.arguments_of(checked)["display_name"])
            # Two acts of one instant have no order but that of their random identifiers.
            founded.world.clock.advance(MINUTE)
        return answer

    monkeypatch.setattr(Core, "call", call_and_note)
    return names


def test_acts_on_one_that_waits_for_the_store_wait_too_and_are_saved_in_their_order(
    founded: FoundedCore, store: SilentStore, saved: list[object]
) -> None:
    store.fall_silent()
    changes = [start_apart(lambda: founded.rename("Ridge founder"), "a change of the test")]
    store.wait_for_question()
    for aside, name in enumerate(("Valley founder", "Summit founder"), start=1):
        changes.append(start_apart(functools.partial(founded.rename, name), "a later change"))
        _wait_for_calls_aside(founded, aside)
    done_meanwhile = [change.done() for change in changes]

    store.speak()
    answers = [change.result(PATIENCE_SECONDS) for change in changes]

    assert done_meanwhile == [False, False, False]
    assert answers == [(204, None)] * 3
    # The last name that she gave is the one that counts.
    assert saved == ["Ridge founder", "Valley founder", "Summit founder"]
    assert (founded.name(), founded.waiting()) == ("Summit founder", 0)


def test_a_change_that_comes_during_an_exchange_is_saved_after_those_that_waited_for_it(
    founded: FoundedCore, store: SilentStore, saved: list[object], monkeypatch: pytest.MonkeyPatch
) -> None:
    store.fall_silent()
    changes = [start_apart(lambda: founded.rename("Ridge founder"), "a change of the test")]
    store.wait_for_question()
    changes.append(start_apart(lambda: founded.rename("Valley founder"), "a later change"))
    _wait_for_calls_aside(founded, 1)

    with store.held_exchange():
        in_line = _next_call_in_line(monkeypatch)
        changes.append(start_apart(lambda: founded.rename("Summit founder"), "the last change"))
        assert in_line.wait(PATIENCE_SECONDS)
    answers = [change.result(PATIENCE_SECONDS) for change in changes]

    assert answers == [(204, None)] * 3
    assert saved == ["Ridge founder", "Valley founder", "Summit founder"]
    assert founded.name() == "Summit founder"


def _next_call_in_line(monkeypatch: pytest.MonkeyPatch) -> threading.Event:
    """Give the event that is set once the next call of the window waits for the core's thread."""
    in_line = threading.Event()
    run = CoreThread.run

    async def run_and_tell(
        thread: CoreThread, operation: Operation, checked: OperationInput
    ) -> object:
        reply = asyncio.create_task(run(thread, operation, checked))
        # The task needs one turn to put its call in the thread's queue.
        await asyncio.sleep(0)
        in_line.set()
        return await reply

    monkeypatch.setattr(CoreThread, "run", run_and_tell)
    return in_line


def test_a_call_that_pacha_refuses_answers_while_an_act_before_it_waits_for_the_store(
    founded: FoundedCore, store: SilentStore
) -> None:
    at_first = len(founded.log())
    founded.record_person()
    annotator = founded.annotator()
    # The exchange of her role, an urgent act, asks the store before the store falls silent.
    founded.wait_for_exchanges(at_first + 1)
    before = len(founded.log())
    store.fall_silent()
    act = start_apart(lambda: founded.rename("Ridge founder"), "an act of the test")
    store.wait_for_question()

    refused = founded.call(
        "/synchronisation/create_person",
        coordinator=annotator,
        person={"full_name": "P", "contact": "p@example.org", "roles": [], "specialty": []},
    )
    act_waited = not act.done()
    store.speak()
    answer = act.result(PATIENCE_SECONDS)
    founded.core.tick()

    assert (refused.status_code, act_waited) == (403, True)
    assert answer == (204, None)
    # The refused call saved nothing, so the act's own exchange is the only one.
    assert [row[0] for row in _ended(founded)[before:]] == ["UrgentAct"]


def _wait_for_calls_aside(founded: FoundedCore, count: int) -> None:
    # No list of the window names these calls, so the test reads the thread's own list.
    def waits() -> bool:
        return len(founded.core._aside) == count  # noqa: SLF001  # pylint: disable=protected-access  # No list of the window names them.

    _wait_until(waits, "a later change did not wait")


def _wait_until(reached: Callable[[], bool], failure: str) -> None:
    waits = threading.Event()
    for _ in range(int(PATIENCE_SECONDS / 0.005)):
        if reached():
            return
        waits.wait(0.005)
    pytest.fail(failure)


def _nothing_under_way(_: FoundedCore, __: SilentStore) -> Future[int] | None:
    return None


def _her_request_waits(founded: FoundedCore, store: SilentStore) -> Future[int]:
    request = start_apart(lambda: _ask_for_an_exchange(founded), "a request of the test")
    store.wait_for_question()
    return request


def _the_clock_waits(founded: FoundedCore, store: SilentStore) -> Future[int]:
    tick = start_apart(lambda: _tick_of_the_clock(founded), "a tick of the test")
    store.wait_for_question()
    return tick


@pytest.mark.parametrize(
    ("arrange", "triggers"),
    [
        (_nothing_under_way, ["Closing"]),
        (_the_clock_waits, ["Clock", "Closing"]),
        (_her_request_waits, ["Request", "Closing"]),
    ],
    ids=["no question", "the clock's question", "her request"],
)
def test_quitting_ends_every_wait_for_a_silent_store(
    closed: FoundedCore,
    store: SilentStore,
    arrange: Callable[[FoundedCore, SilentStore], Future[int] | None],
    triggers: list[str],
) -> None:
    before = len(closed.log())
    store.fall_silent()
    with reopened_core(closed, WaitLimits(exchange=_LONG, quitting=_SHORT)) as founded:
        waiting = arrange(founded, store)
        answer: int | None = None
        if waiting is not None:
            # uvicorn waits for an open call before PACHA closes the core, so the process says
            # first that she quits. With no call open, the closing of the core says so itself.
            founded.core.note_quitting()
            answer = waiting.result(PATIENCE_SECONDS)
    still_silent = store.answered == 0
    store.speak()

    assert still_silent
    assert answer in {None, 1, 204}
    assert [(row[0], row[1]) for row in _ended(closed)[before:]] == [
        (trigger, "unreachable") for trigger in triggers
    ]


def test_an_exchange_runs_without_a_fresh_time_when_the_sources_stay_silent(
    closed: FoundedCore, store: SilentStore, monkeypatch: pytest.MonkeyPatch
) -> None:
    clock = closed.world.clock
    asked, speaks, kept = threading.Event(), threading.Event(), list[TimeReading]()

    def read_late() -> TimeReading:
        asked.set()
        speaks.wait(PATIENCE_SECONDS)
        return TimeReading(clock.current, clock.mark)

    before = len(closed.log())
    store.fall_silent()
    with reopened_core(closed, WaitLimits(exchange=_LONG, quitting=_SHORT)) as founded:
        # The core's own check at its opening has passed, and the sources fall silent after it.
        monkeypatch.setattr(clock, "read", read_late)
        monkeypatch.setattr(clock, "keep", kept.append)
        tick = start_apart(lambda: founded.tick_at(5), "a tick of the test")
        store.wait_for_question()
        # The store answers, so from here on the exchange waits for the time alone.
        store.speak()
        assert asked.wait(PATIENCE_SECONDS)
        answer = _call_of_the_window(founded)
        waited = not tick.done()
        # Quitting brings the limit of the one wait that is left to its end.
        founded.core.note_quitting()
        tick.result(PATIENCE_SECONDS)
        ended, kept_by_then = _ended(founded)[before:], list(kept)
        speaks.set()

    assert (answer, waited) == (200, True)
    # The store answered, so the exchange did its work with the time that PACHA already had.
    assert [(row[0], row[1]) for row in ended] == [("Clock", "completed")]
    assert not kept_by_then


def test_an_exchange_keeps_the_time_that_was_read_beside_its_question(
    founded: FoundedCore, monkeypatch: pytest.MonkeyPatch
) -> None:
    clock = founded.world.clock
    read, keep = clock.read, clock.keep
    threads: dict[str, set[str]] = {"read": set(), "keep": set()}

    def note_read() -> TimeReading:
        threads["read"].add(threading.current_thread().name)
        return read()

    def note_keep(reading: TimeReading) -> MarkedTime:
        threads["keep"].add(threading.current_thread().name)
        return keep(reading)

    monkeypatch.setattr(clock, "read", note_read)
    monkeypatch.setattr(clock, "keep", note_keep)

    founded.tick_at(5)

    # The module's file serves the core's thread alone (D-1057).
    assert threads == {"read": {"pacha-time-question"}, "keep": {"pacha-core_0"}}


def test_a_question_that_breaks_lets_the_exchange_ask_for_itself(
    founded: FoundedCore, store: SilentStore, caplog: pytest.LogCaptureFixture
) -> None:
    store.listing_refused = RuntimeError("an invented fault of the question")

    with caplog.at_level(logging.WARNING):
        ticked = founded.tick_at(5)

    assert ticked
    assert _ended(founded)[-1] == ("Clock", "completed", 0)
    assert "a question before an exchange stopped: RuntimeError" in caplog.messages


def test_no_look_for_a_new_version_starts_until_an_exchange_reached_the_store(
    founded: FoundedCore, store: SilentStore, monkeypatch: pytest.MonkeyPatch
) -> None:
    looks: list[PersonId] = []
    monkeypatch.setattr(
        "pacha.desktop_shell.service.DesktopShell.download_new_version",
        lambda _, member: looks.append(member),
    )
    a_day = 24 * 60

    store.unreachable = True
    founded.tick_at(a_day + 5)
    founded.tick_at(a_day + 6)
    while_silent = len(looks)
    store.unreachable = False
    founded.tick_at(a_day + 10)

    assert while_silent == 0
    # The silent ticks counted no look, so the first one after the return does not wait a day.
    assert len(looks) == 1
