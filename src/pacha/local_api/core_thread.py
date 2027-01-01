"""The one thread that runs every call of the core, and the clock that starts its timed work.

Python's SQLite connections and the bus serve only the thread that opened them (D-1056, D-1057).
Four kinds of work therefore run on this one thread, one at a time: the calls of the local API, the
exchanges and looks for a new version that the clock starts, the deliveries of a download's progress
and the exchanges at PACHA's opening and after an urgent act. Before each exchange, the cloud store
is asked on a thread apart (``store_asking``), so a silent store never holds the calls of the window
(UC-10 E1).

The clock beats on two threads of its own, one for its ticks and one for the downloads, and each
only hands its beats to the core's thread. Long work, such as the upload of a card's files, runs
apart on threads of its own and hands its writes back the same way (D-1059). Closing the core stops
the clock, runs the closing exchange and then closes the files (D-565). Closing the window leaves
all of this running, since PACHA stays in the system tray until «Salir de PACHA» (D-1060).
"""

import asyncio
import contextlib
import datetime as dt
import functools
import logging
import queue
import threading
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import AbstractContextManager
from dataclasses import dataclass
from types import TracebackType
from typing import TYPE_CHECKING, Final, Protocol, Self

from pacha.local_api.enforcement import CloudNeeded
from pacha.local_api.operations import Operation, OperationInput
from pacha.local_api.store_asking import StoreAsking, WaitLimits
from pacha.shared_kernel.bus import NeverReached
from pacha.shared_kernel.work import ThreadApart, WorkApart
from pacha.synchronisation.asked_ahead import AskedAhead, StoreQuestion
from pacha.synchronisation.automatic import DueExchange
from pacha.synchronisation.ports import CloudStoreUnreachableError
from pacha.synchronisation.unsent_acts import BuildsOnUndecidedActError, HeldAct

if TYPE_CHECKING:
    from pacha.local_api.core import Core

_SYNCHRONISE: Final = "synchronise"
"""The catalog's name of the exchange that a person asks for (S1 of D-1061)."""

EXCHANGE_TICK: Final = dt.timedelta(minutes=1)
"""How often the clock asks the core whether five minutes have passed since its last exchange.

The timer reads the trusted clock at each tick, so a tick every minute starts each exchange at
most a minute late (D-583). The same tick asks whether a day has passed since the last look for a
new version (D-592)."""

_LOG: Final = logging.getLogger(__name__)


DOWNLOAD_BEAT: Final = dt.timedelta(seconds=1)
"""How often the progress of a running download reaches the list of background work (QA-9)."""


def log_failure(what: str, step: Callable[[], object]) -> None:
    """Run a step that nobody waits for, so its failure becomes one log line (C15 of D-1066).

    Args:
        what: What the step does, as the log names it.
        step: The step.
    """
    try:
        step()
    # pylint: disable-next=broad-exception-caught  # The log names every failure.
    except Exception as failure:  # noqa: BLE001  # The log names every failure.
        _LOG.warning("%s stopped: %s", what, type(failure).__name__)


def _refusal_of(operation: str, why: NeverReached) -> Exception:
    """Say about an act taken back what the enforcement point says before an act runs (D-594)."""
    if why.writes is None:
        message = f"the cloud store did not answer, so PACHA took {operation} back"
        return CloudStoreUnreachableError(message)
    return CloudNeeded(operation, why.writes)


@dataclass(frozen=True, slots=True)
class _Call:
    """A call of the window on its way through the core's thread.

    Attributes:
        operation: The operation.
        checked: Its input, checked at the boundary.
        reply: What the window waits for.
    """

    operation: Operation
    checked: OperationInput
    reply: Future[object]


class _AfterExchange(Protocol):
    """What follows an exchange, such as the starts after its records arrived."""

    def __call__(self, *, exchanged: bool) -> None:
        """Go on after an exchange.

        Args:
            exchanged: Whether an exchange ran to its end, whatever its outcome.
        """


class Metronome:
    """Calls a beat at a fixed interval on a thread of its own, until it stops."""

    def __init__(self, beat: Callable[[], object], every: dt.timedelta) -> None:
        """Start the thread, whose first beat comes one interval after the start.

        Args:
            beat: What runs at each beat.
            every: The interval between two beats.
        """
        self._stopped = threading.Event()
        self._thread = threading.Thread(
            target=self._run, args=(beat, every.total_seconds()), name="pacha-clock", daemon=True
        )
        self._thread.start()

    def stop(self) -> None:
        """Stop the beats and wait for the beat in progress to end."""
        self._stopped.set()
        self._thread.join()

    def _run(self, beat: Callable[[], object], seconds: float) -> None:
        while not self._stopped.wait(seconds):
            beat()


class _Apart(ThreadApart):
    """The way back to the core's thread that one piece of work apart receives."""

    def __init__(self, threads: "ThreadsApart") -> None:
        self._threads = threads

    def hand_back(self, step: Callable[[], None]) -> None:
        """Queue a step for the core's thread."""
        self._threads.hand_back(step)

    def hand_back_conclusion(self, step: Callable[[], None]) -> None:
        """Queue a step that the core's thread runs even when the core closes first."""
        self._threads.hand_back_conclusion(step)

    @property
    def stopping(self) -> bool:
        """Whether the core is closing."""
        return self._threads.stopping


@dataclass(frozen=True, slots=True)
class _Queued:
    """A step that work apart handed back, and whether a closing core still runs it."""

    step: Callable[[], None]
    survives_closing: bool


class ThreadsApart(WorkApart):
    """Runs long work on threads of its own and queues their writes for the core's thread.

    ``run_apart`` and ``run_waiting`` run on the core's thread, and ``hand_back`` on any thread.
    The core's thread runs the queued steps whenever a step arrives, once ``CoreThread`` has
    named how to reach it; a core that no ``CoreThread`` serves runs them when a test asks.
    """

    def __init__(self) -> None:
        """Start with no work running and no way to reach the core's thread."""
        self._steps: queue.SimpleQueue[_Queued] = queue.SimpleQueue()
        self._running: set[str] = set()
        self._threads: list[threading.Thread] = []
        self._stopping = threading.Event()
        self._wake: Callable[[], None] = lambda: None

    @property
    def stopping(self) -> bool:
        """Whether the core is closing, so each piece of work stops after its unit in hand."""
        return self._stopping.is_set()

    def wake_with(self, wake: Callable[[], None]) -> None:
        """Name how a handed-back step asks the core's thread to run ``run_waiting``.

        Args:
            wake: Asks the core's thread for a run of ``run_waiting``; safe on any thread.
        """
        self._wake = wake

    def runs(self, name: str) -> bool:
        """Tell whether work of a name still runs, its last handed-back step included.

        Args:
            name: What the work does.

        Returns:
            True until the core's thread ran the work's last step.
        """
        return name in self._running

    def run_apart(self, name: str, work: Callable[[ThreadApart], None]) -> bool:
        """Start work on a thread of its own, unless work of that name still runs.

        Args:
            name: What the work does; one such work runs at a time.
            work: The work.

        Returns:
            True when the work started.
        """
        if name in self._running or self.stopping:
            return False
        self._running.add(name)
        thread = threading.Thread(
            target=self._run, args=(name, work), name=f"pacha-{name}", daemon=True
        )
        self._threads = [*filter(threading.Thread.is_alive, self._threads), thread]
        thread.start()
        return True

    def hand_back(self, step: Callable[[], None]) -> None:
        """Queue a step for the core's thread and ask that thread to run it.

        Args:
            step: The write.
        """
        self._steps.put(_Queued(step, survives_closing=False))
        self._wake()

    def hand_back_conclusion(self, step: Callable[[], None]) -> None:
        """Queue a step for the core's thread that a closing core runs instead of dropping.

        Args:
            step: The write that an effect outside PACHA's files owes, such as its records.
        """
        self._steps.put(_Queued(step, survives_closing=True))
        self._wake()

    def run_waiting(self) -> None:
        """Run every step that waits, in the order handed back, on the core's thread."""
        while True:
            try:
                queued = self._steps.get_nowait()
            except queue.Empty:
                return
            self._run_step(queued.step)

    def close(self) -> None:
        """Stop the work after its unit in hand, wait for its threads, then settle its steps.

        The core closes its files right after, so a step of ``hand_back`` may not run any more:
        the work's next run takes up what the dropped step would have written. A conclusion is
        different. Its work already changed something outside PACHA's files, which no next run
        undoes, so ``close`` runs it on the closing thread, which is the core's, while the files
        are still open (D-1059).
        """
        self._stopping.set()
        for thread in self._threads:
            thread.join()
        while True:
            try:
                queued = self._steps.get_nowait()
            except queue.Empty:
                return
            if queued.survives_closing:
                self._run_step(queued.step)

    @staticmethod
    def _run_step(step: Callable[[], None]) -> None:
        # One failed step must not keep the steps behind it from their writes, so its failure
        # becomes one log line, as an automatic exchange's does (C15 of D-1066).
        try:
            step()
        # pylint: disable-next=broad-exception-caught  # The log names every failure.
        except Exception as failure:  # noqa: BLE001  # The log names every failure.
            _LOG.warning("a step of work apart failed: %s", type(failure).__name__)

    def _run(self, name: str, work: Callable[[ThreadApart], None]) -> None:
        try:
            work(_Apart(self))
        # pylint: disable-next=broad-exception-caught  # The log names every failure.
        except Exception as failure:  # noqa: BLE001  # The log names every failure.
            _LOG.warning("work apart stopped: %s", type(failure).__name__)
        finally:
            # The name frees on the core's thread, after the work's own steps, so a new run of
            # it never reads the module's file before those steps wrote it.
            self.hand_back(lambda: self._running.discard(name))


class CoreThread:
    """Runs every call of the local API and every automatic exchange on the thread of the core.

    Calls therefore run one at a time. A long act returns once it has listed its background work,
    which runs apart, so the act never holds the other calls for long (D-1059). A sign-in to Google
    Drive or OneDrive is the exception: it holds them until the person finishes the storage's
    page, for at most four minutes. An act that needs the cloud store gets its answer in the middle
    of its exchange, once its send ended, since PACHA takes back an act that never reached the store
    (UC-01 E6). Any other call returns first, and the exchange that it owes runs next (D-565,
    D-583).

    An exchange starts only once the cloud store answered on a thread apart, or once its wait
    passed its limit (``StoreAsking``). The calls that come meanwhile run as usual, with one
    exception. A call that builds on an act whose send still waits stays aside until the next
    exchange ends, because PACHA may take that act back (UC-01 E9). It then runs before every call
    that came during that exchange, so two changes of one object keep their order.
    """

    def __init__(
        self,
        open_core: Callable[[], "Core"],
        ticks: dt.timedelta | None = None,
        limits: WaitLimits | None = None,
    ) -> None:
        """Start the thread and open the core on it.

        Args:
            open_core: Opens the core; the thread runs it first.
            ticks: How often the clock ticks, such as ``EXCHANGE_TICK``; None starts no clock and
                no beat of the downloads, so a test ticks and delivers by hand.
            limits: How long an exchange waits for the cloud store; those of ``WaitLimits`` when
                None.
        """
        self._thread = ThreadPoolExecutor(max_workers=1, thread_name_prefix="pacha-core")
        try:
            self._core = self._thread.submit(open_core).result()
        except BaseException:
            self._thread.shutdown()
            raise
        self._asking = StoreAsking(self._run_soon, WaitLimits() if limits is None else limits)
        # The calls that build on an act whose exchange waits, in the order in which they came.
        self._aside: list[_Call] = []
        self._is_open = False
        # Work apart, such as the upload of a card's files, hands its writes back to this thread
        # (D-1059).
        self._core.apart.wake_with(self._run_apart_steps)
        # What must come before the first call is queued first, since a call waits its turn on the
        # same thread. The opening's exchange may then wait for the store while calls run.
        self._thread.submit(self._open)
        # The downloads have a beat of their own, since a tick comes minutes apart and their
        # progress is due within a second (QA-9).
        self._beats = (
            ()
            if ticks is None
            else (Metronome(self.tick, ticks), Metronome(self.deliver_downloads, DOWNLOAD_BEAT))
        )

    async def run(self, operation: Operation, checked: OperationInput) -> object:
        """Run one call on the core's thread, without blocking the event loop.

        Args:
            operation: The operation.
            checked: Its input, checked at the boundary.

        Returns:
            What the operation returns.

        Raises:
            CloudStoreUnreachableError: When the connection dropped before the act reached the
                cloud store, so PACHA took the act back (UC-01 E6).
            CloudNeeded: When the store answered and took no write of the act, so PACHA took the
                act back (UC-10 E3).
        """
        call = _Call(operation, checked, Future())
        self._thread.submit(self._take_call, call)
        return await asyncio.wrap_future(call.reply)

    def tick(self) -> bool:
        """Let the timers start on the core's thread what is due: an exchange and a look.

        After each exchange, the core starts what the arrived records ask for, such as the
        download of a take's media (UC-01 main.4). After one that completed, the core also hands
        back the assignments whose time limit has passed (UC-05 V4.1) and starts the check of the
        cloud store (UC-10 E20.1). Each tick also lets the core look for a new version of PACHA
        once a day (UC-10 V5.1). The tick returns once its exchange has ended, and the calls of the
        window run while that exchange waits for the cloud store.

        Returns:
            True when an exchange ran.
        """
        ended: Future[bool] = Future()
        self._thread.submit(self._tick, ended)
        return ended.result()

    def deliver_downloads(self) -> None:
        """Deliver on the core's thread what the running downloads of a version reached."""
        self._thread.submit(
            log_failure, "the delivery of a download", self._core.deliver_downloads
        ).result()

    def note_quitting(self) -> None:
        """Shorten every wait for the cloud store, from any thread, once she quits PACHA.

        The window ends the core ten seconds after it asks it to stop, so the process calls this
        before it ends the server, whose open calls may wait for an exchange (D-565).
        """
        self._asking.quit()

    def close(self) -> None:
        """Stop both beats, run the closing exchange, close the core, then stop the thread."""
        try:
            self.note_quitting()
            for beat in self._beats:
                beat.stop()
            closed: Future[bool] = Future()
            after = functools.partial(self._after_closing, closed)
            self._thread.submit(self._start, self._core.exchanges.closing, after)
            closed.result()
            self._thread.submit(self._core.close).result()
        finally:
            self._thread.shutdown()

    def _open(self) -> None:
        log_failure("the starts before the first call", self._core.start_before_calls)
        # The starts send media, which must wait until PACHA knows whether a take counted, so the
        # exchange that decides the acts left open comes first (UC-01 E9.1).
        self._start(self._core.decide_acts_left_open, self._after_opening)

    def _after_opening(self, *, exchanged: bool) -> None:
        self._is_open = True
        log_failure("the starts at PACHA's opening", self._core.start_at_opening)
        if exchanged:
            self._start_after_arrival()

    def _tick(self, ended: Future[bool]) -> None:
        self._start(self._core.exchanges.tick, functools.partial(self._after_tick, ended))

    def _after_tick(self, ended: Future[bool], *, exchanged: bool) -> None:
        if exchanged:
            self._start_after_arrival()
            self._after_exchange()
        # The look follows its own day, whether or not an exchange ran (D-592).
        log_failure("the look for a new version", self._core.look_for_new_version)
        ended.set_result(exchanged)

    @staticmethod
    def _after_closing(closed: Future[bool], *, exchanged: bool) -> None:
        closed.set_result(exchanged)

    def _after_act(self) -> None:
        # A take's record is an urgent act, so its own exchange is the first after which the take
        # may count, and its media start to arrive right behind it (UC-01 main.4, D-565).
        self._start(self._core.exchanges.after_act, self._arrive_after)

    def _arrive_after(self, *, exchanged: bool) -> None:
        if exchanged:
            self._start_after_arrival()

    def _start(self, decide: Callable[[], DueExchange | None], then: _AfterExchange) -> None:
        """Decide whether an exchange is due, let it wait for the cloud store, and run it.

        Args:
            decide: Gives the exchange that is due, or None.
            then: What follows the exchange, called once with whether one ran. Without a due
                exchange it runs at once.
        """
        due: DueExchange | None = None
        try:
            due = decide()
        # pylint: disable-next=broad-exception-caught  # The log names every failure.
        except Exception as failure:  # noqa: BLE001  # The log names every failure.
            _LOG.warning("an automatic exchange stopped: %s", type(failure).__name__)
        if due is None:
            then(exchanged=False)
            return
        run = due
        self._ask_ahead(lambda asked: then(exchanged=self._automatic(run, asked)))

    def _ask_ahead(self, run: Callable[[AskedAhead | None], None]) -> None:
        """Ask the cloud store apart, then run an exchange with its answer on this thread.

        Args:
            run: Runs the exchange with what was asked ahead. None, on a computer of no
                organisation or when nothing could be asked, lets the exchange ask for itself.
        """

        def run_then_go_on(asked: AskedAhead | None) -> None:
            try:
                run(asked)
            finally:
                self._run_calls_aside()

        question: StoreQuestion | None = None
        try:
            question = self._core.store_question()
            if question is not None:
                self._asking.start(question, run_then_go_on)
                return
        # pylint: disable-next=broad-exception-caught  # The log names every failure.
        except Exception as failure:  # noqa: BLE001  # The log names every failure.
            _LOG.warning("the question to the cloud store stopped: %s", type(failure).__name__)
        run_then_go_on(None)

    def _handing(self, asked: AskedAhead | None) -> AbstractContextManager[None]:
        return contextlib.nullcontext() if asked is None else self._core.at_hand.handing(asked)

    def _run_soon(self, step: Callable[[], None]) -> None:
        # A question or a limit may end after the thread stopped, when no exchange waits any more.
        with contextlib.suppress(RuntimeError):
            self._thread.submit(step)

    def _start_after_arrival(self) -> None:
        log_failure("the starts after records arrived", self._core.start_after_arrival)

    def _after_exchange(self) -> None:
        # A hand-back needs the cloud store (UC-05 V1, CE-4), and so does the check of the media
        # there (UC-10 E20.1), so PACHA runs both only after a clock exchange that completed.
        # Only the clock's exchange starts the check: a burst of urgent acts would otherwise list
        # a store of 390,000 files after each of them. A hand-back that waits leaves its
        # assignment open here, so each completed exchange before its arrival writes one more
        # record, and only the first counts (UC-05 V4.1, D-370). Nobody waits on either, so a
        # failure, the secure store's included, becomes one log line, as an exchange's does (C15
        # of D-1066), and the check starts even when the hand-back failed.
        try:
            completed = self._core.exchanges.last_completed()
        # pylint: disable-next=broad-exception-caught  # The log names every failure.
        except Exception as failure:  # noqa: BLE001  # The log names every failure.
            _LOG.warning("the hand-back of overdue assignments stopped: %s", type(failure).__name__)
            return
        if completed:
            log_failure(
                "the hand-back of overdue assignments", self._core.hand_back_overdue_assignments
            )
            log_failure("the start after an exchange", self._core.start_after_exchange)

    def _run_apart_steps(self) -> None:
        # A step handed back after the thread stopped has no core left to write to, and the work's
        # next run takes it up.
        self._run_soon(self._core.apart.run_waiting)

    def _take_call(self, call: _Call) -> None:
        if call.operation.name == _SYNCHRONISE:
            # Her own request waits for the store apart as well, and its reply comes after the
            # exchange (UC-10 main.1).
            self._ask_ahead(functools.partial(self._answer, call))
        else:
            self._answer(call, None)

    def _answer(self, call: _Call, asked: AskedAhead | None) -> None:
        # A caller that went away before the call began leaves no act behind.
        if call.reply.set_running_or_notify_cancel():
            self._run_call(call, asked)

    def _run_calls_aside(self) -> None:
        # These calls came before every call that now waits in line, so they run right here, behind
        # the exchange. Queued again, an older change would be saved after her newer one and
        # replace it, although her newest answer counts (D-241). A call stays aside again while
        # another exchange still has to decide the act that it builds on.
        aside, self._aside = self._aside, []
        for call in aside:
            self._run_call(call, None)

    def _run_call(self, call: _Call, asked: AskedAhead | None) -> None:
        answer: object = None
        failure: BaseException | None = None
        try:
            with self._handing(asked):
                answer = self._core.call(call.operation, call.checked)
        except BuildsOnUndecidedActError as undecided:
            # The exchange that waits says soon whether the earlier act stands. Without one, only
            # a later exchange can tell, and the person hears now that the store is silent.
            if self._asking.waits:
                self._aside.append(call)
                return
            failure = undecided
        # pylint: disable-next=broad-exception-caught  # The reply hands every failure on.
        except BaseException as raised:  # noqa: BLE001  # The reply hands every failure on.
            failure = raised

        def give(why_taken_back: NeverReached | None) -> None:
            if failure is not None:
                call.reply.set_exception(failure)
            elif why_taken_back is not None:
                call.reply.set_exception(_refusal_of(call.operation.name, why_taken_back))
            else:
                call.reply.set_result(answer)

        held = self._held(give)
        if held is not None:
            self._start(self._core.exchanges.send_now, functools.partial(self._end_send, held))
            return
        # The look for owed work comes before the exchange, so an imported card gets its run as
        # soon as the call returned, however long the cloud store then takes (D-833).
        self._thread.submit(self._start_after_call)
        log_failure("what follows a call", lambda: self._follow(call.operation))
        # A failure of what follows a call never leaves the caller without an answer.
        give(None)

    def _held(self, give: Callable[[NeverReached | None], None]) -> HeldAct | None:
        """Hold the call's answer when its act needs the store; None for any other call."""
        try:
            return self._core.sends.hold(give) if self._core.sends.owed else None
        # pylint: disable-next=broad-exception-caught  # The log names every failure.
        except Exception as failure:  # noqa: BLE001  # The log names every failure.
            _LOG.warning("the look for an act to send stopped: %s", type(failure).__name__)
            return None

    def _end_send(self, held: HeldAct, *, exchanged: bool) -> None:
        log_failure("the end of a send", lambda: self._core.sends.settle(held))
        if exchanged:
            self._start_after_arrival()
        self._thread.submit(self._start_after_call)

    def _start_after_call(self) -> None:
        # PACHA may still take back an act whose exchange waits, so no run starts for it. The end
        # of that send, or the opening's own starts, then start what this call owes as well.
        if self._is_open and not self._core.sends.holds:
            log_failure("the starts after a call", self._core.start_after_call)

    def _follow(self, operation: Operation) -> None:
        # The records of an act that waits for no send are already in the outbox, so its exchange
        # may follow the reply, and the person sees the act at once (D-577). A call that fails in a
        # subscriber still saved its records, so it owes the exchange too.
        if self._core.exchanges.urgent_owed:
            self._thread.submit(self._after_act)
        if operation.name == _SYNCHRONISE:
            # The person sees the exchange's result first, then the arrived records' work starts.
            self._thread.submit(self._start_after_arrival)

    def _automatic(self, run: DueExchange, asked: AskedAhead | None) -> bool:
        # Nobody waits on an automatic exchange, so its failure becomes one log line, and the
        # exchange log keeps each outcome of the cloud store (D-590, C15 of D-1066). The timer
        # counts a failed clock exchange, so the next one starts five minutes later. An urgent act
        # whose exchange failed is owed no more, so its records leave with the clock's next send
        # (D-583). A clock exchange that meets UC-10 E12 thus tells the person only through
        # get_exchange_status, whose outcome NewKeyNeeded the screen of #493 reads.
        try:
            with self._handing(asked):
                run()
        # pylint: disable-next=broad-exception-caught  # The log names every failure.
        except Exception as failure:  # noqa: BLE001  # The log names every failure.
            _LOG.warning("an automatic exchange stopped: %s", type(failure).__name__)
            return False
        return True

    def __enter__(self) -> Self:
        """Use the thread in a with block, which closes the core at its end.

        Returns:
            The thread itself.
        """
        return self

    def __exit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        trace: TracebackType | None,
    ) -> None:
        """Close the core when the with block ends, whatever ended it."""
        self.close()
