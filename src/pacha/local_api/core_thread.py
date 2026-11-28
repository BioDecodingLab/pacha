"""The one thread that runs every call of the core, and the clock that starts its exchanges.

Python's SQLite connections and the bus serve only the thread that opened them, so every call
of the local API, every exchange that the clock starts and the exchange after an urgent act run
on this one thread, one at a time (D-1056, D-1057). The clock runs on a thread of its own and
only hands its ticks to the core's thread. Closing the core stops the clock, runs the closing
exchange and then closes the files (D-565). Closing the window leaves all of this running, since
PACHA stays in the system tray until «Salir de PACHA» (D-1060).
"""

import asyncio
import datetime as dt
import logging
import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from types import TracebackType
from typing import TYPE_CHECKING, Final, Self

from pacha.local_api.operations import Operation, OperationInput

if TYPE_CHECKING:
    from pacha.local_api.core import Core

EXCHANGE_TICK: Final = dt.timedelta(minutes=1)
"""How often the clock asks the core whether five minutes have passed since its last exchange.

The timer reads the trusted clock at each tick, so a tick every minute starts each exchange at
most a minute late (D-583)."""

_LOG: Final = logging.getLogger(__name__)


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


class CoreThread:
    """Runs every call of the local API and every automatic exchange on the thread of the core.

    Calls therefore run one at a time. A long act returns once it has listed its background work,
    which runs apart, so one call never holds the others for long (D-1059). A call that saved an
    urgent act returns first, and its exchange runs next on the same thread (D-565, D-583).
    """

    def __init__(self, open_core: Callable[[], "Core"], ticks: dt.timedelta | None = None) -> None:
        """Start the thread and open the core on it.

        Args:
            open_core: Opens the core; the thread runs it first.
            ticks: How often the clock ticks, such as ``EXCHANGE_TICK``; None starts no clock, so
                a test ticks by hand.
        """
        self._thread = ThreadPoolExecutor(max_workers=1, thread_name_prefix="pacha-core")
        try:
            self._core = self._thread.submit(open_core).result()
        except BaseException:
            self._thread.shutdown()
            raise
        self._clock = None if ticks is None else Metronome(self.tick, ticks)

    async def run(self, operation: Operation, checked: OperationInput) -> object:
        """Run one call on the core's thread, without blocking the event loop.

        Args:
            operation: The operation.
            checked: Its input, checked at the boundary.

        Returns:
            What the operation returns.
        """
        return await asyncio.wrap_future(self._thread.submit(self._call, operation, checked))

    def tick(self) -> bool:
        """Let the timer start a clock exchange on the core's thread, when one is due.

        Returns:
            True when an exchange ran.
        """
        return self._thread.submit(self._automatic, self._core.exchanges.tick).result()

    def close(self) -> None:
        """Stop the clock, run the closing exchange, close the core, then stop the thread."""
        try:
            if self._clock is not None:
                self._clock.stop()
            self._thread.submit(self._automatic, self._core.exchanges.closing).result()
            self._thread.submit(self._core.close).result()
        finally:
            self._thread.shutdown()

    def _call(self, operation: Operation, checked: OperationInput) -> object:
        try:
            return self._core.call(operation, checked)
        finally:
            # The act's records are already in the outbox, so its exchange may follow the reply;
            # the person sees the act at once (D-577) and the next call waits behind the exchange.
            # A call that fails in a subscriber still saved its records, so it owes the exchange
            # too.
            exchanges = self._core.exchanges
            if exchanges.urgent_owed:
                self._thread.submit(self._automatic, exchanges.after_act)

    @staticmethod
    def _automatic(start: Callable[[], bool]) -> bool:
        # Nobody waits on an automatic exchange, so its failure becomes one log line, and the
        # exchange log keeps each outcome of the cloud store (D-590, C15 of D-1066). The timer
        # counts a failed clock exchange, so the next one starts five minutes later. An urgent act
        # whose exchange failed is owed no more, so its records leave with the clock's next send
        # (D-583). A clock exchange that meets UC-10 E12 thus tells the person nothing until task
        # Q-S (#65) gives get_exchange_status the outcome NewKeyNeeded for the screen of #493.
        try:
            return start()
        # pylint: disable-next=broad-exception-caught  # The log names every failure.
        except Exception as failure:  # noqa: BLE001  # The log names every failure.
            _LOG.warning("an automatic exchange stopped: %s", type(failure).__name__)
            return False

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
