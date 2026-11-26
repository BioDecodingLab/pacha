"""The trusted clock: the web storage's time plus a stopwatch, never the computer's clock (D-371).

Every reply from a web storage carries the server's time in UTC, which PACHA reads with a small
request of its own (D-371, S12 of D-1061). A stopwatch that nobody can set counts the time since
that reading, so every act gets the last real time plus the stopwatch, without a request per act.
PACHA reads the time again when it opens and at every synchronisation.
"""

import datetime as dt
import enum
import platform
import time
from collections.abc import Callable, Mapping, Sequence
from email.utils import parsedate_to_datetime
from types import MappingProxyType
from typing import Final

import requests

from pacha.shared_kernel.enumerations import StorageKind
from pacha.shared_kernel.services import TrustedClock
from pacha.synchronisation.ports import ServerTime, Stopwatch, TimeSourceError

STORAGE_TIME_ADDRESSES: Final[Mapping[StorageKind, str]] = MappingProxyType(
    {
        StorageKind.GOOGLE_DRIVE: "https://www.googleapis.com/",
        StorageKind.ONE_DRIVE: "https://graph.microsoft.com/",
    }
)
"""The address that answers with each web storage's time; a network drive has none (D-371)."""


class WebStorageTime(ServerTime):
    """Reads the time from the «Date» header of a web storage's reply to a HEAD request."""

    def __init__(
        self, address: str, session: requests.Session | None = None, timeout: float = 10.0
    ) -> None:
        """Point the reading at a web storage.

        Args:
            address: The storage's address, such as one of ``STORAGE_TIME_ADDRESSES``.
            session: The HTTP session to reuse; a new one by default.
            timeout: The seconds to wait for the reply.
        """
        self._address = address
        self._session = session or requests.Session()
        self._timeout = timeout

    def server_time(self) -> dt.datetime:
        """Ask the web storage for its time.

        Any reply carries the time, a refusal to an unsigned request included.

        Returns:
            The storage's time, in UTC.

        Raises:
            TimeSourceError: When the storage does not answer or its reply holds no time.
        """
        try:
            reply = self._session.head(self._address, timeout=self._timeout, allow_redirects=False)
        except requests.RequestException as error:
            message = f"the web storage at {self._address} did not answer: {error}"
            raise TimeSourceError(message) from error
        stated = reply.headers.get("Date")
        if stated is None:
            message = f"the web storage at {self._address} stated no time"
            raise TimeSourceError(message)
        try:
            instant = parsedate_to_datetime(stated)
        except (TypeError, ValueError) as error:
            message = f"the web storage at {self._address} stated the time {stated!r}"
            raise TimeSourceError(message) from error
        if instant.tzinfo is None:
            # HTTP states its dates in GMT, so a date without a zone is not a reply PACHA trusts.
            message = f"the web storage at {self._address} stated a time without a zone"
            raise TimeSourceError(message)
        return instant.astimezone(dt.UTC)


class TimeServers(ServerTime):
    """Takes the time from several time servers, for a storage whose replies carry none (D-371).

    A network drive states no time, so PACHA asks three time servers and takes the middle answer,
    which one wrong server cannot move. A server that does not answer is left out.
    """

    def __init__(self, servers: Sequence[ServerTime]) -> None:
        """Name the servers to ask.

        Args:
            servers: The time servers, each behind the same protocol as a web storage.

        Raises:
            ValueError: When no server is named.
        """
        if not servers:
            message = "a clock from time servers needs at least one server"
            raise ValueError(message)
        self._servers = tuple(servers)

    def server_time(self) -> dt.datetime:
        """Ask every server and give the middle of the times that came.

        With an even number of answers the earlier of the two middle ones counts. The answer
        then stays a time that one server stated, which an average of the two would not be, and
        the same answers always give the same time.

        Returns:
            The middle time, in UTC.

        Raises:
            TimeSourceError: When no server answered.
        """
        stated: list[dt.datetime] = []
        for server in self._servers:
            try:
                stated.append(server.server_time())
            except TimeSourceError:
                continue
        if not stated:
            message = "no time server answered"
            raise TimeSourceError(message)
        return sorted(stated)[(len(stated) - 1) // 2]


class SleepCountingClock(enum.Enum):
    """A counter of the operating system that keeps counting while the computer sleeps (D-371).

    Each value names the counter in Python's time module.
    """

    CLOCK_BOOTTIME = "CLOCK_BOOTTIME"
    """Linux's count since start, sleep included; Linux's CLOCK_MONOTONIC stops while asleep."""

    CLOCK_MONOTONIC = "CLOCK_MONOTONIC"
    """The monotonic counter of macOS, which Apple documents as running while the Mac sleeps."""

    TIME_MONOTONIC = "monotonic"
    """Python's time.monotonic, which reads GetTickCount64 on Windows under Python 3.12."""


SLEEP_COUNTING_CLOCKS: Final[Mapping[str, SleepCountingClock]] = MappingProxyType(
    {
        "Linux": SleepCountingClock.CLOCK_BOOTTIME,
        "Darwin": SleepCountingClock.CLOCK_MONOTONIC,
        # GetTickCount64 counts the time asleep too. Python 3.13 moves time.monotonic to
        # QueryPerformanceCounter, so a test on Windows checks the counter before an upgrade.
        "Windows": SleepCountingClock.TIME_MONOTONIC,
    }
)
"""The counter that each system, named as ``platform.system()`` names it, keeps through sleep."""

type ClockReader = Callable[[SleepCountingClock], float]
"""Reads one counter of the operating system, in seconds."""


def read_clock(clock: SleepCountingClock) -> float:
    """Read one counter of the operating system through Python's time module.

    Args:
        clock: The counter to read.

    Returns:
        Seconds from a start that the system chooses.
    """
    if clock is SleepCountingClock.TIME_MONOTONIC:
        return time.monotonic()
    # Each system's time module defines only its own counters, so the name is looked up when
    # read, and a Mac never asks for Linux's CLOCK_BOOTTIME.
    clock_id: int = getattr(time, clock.value)
    return time.clock_gettime(clock_id)


class MonotonicStopwatch(Stopwatch):
    """A counter of the computer that nobody can set back and that keeps counting through sleep.

    D-371 gives every act the last real time plus the whole time since then, offline included.
    A counter that stopped while a laptop sleeps would date the morning's acts at the evening
    before. Both signals of UC-10 E19 would then fire for a clock that nobody touched.
    """

    def __init__(self, system: str | None = None, read: ClockReader = read_clock) -> None:
        """Choose the counter of a system.

        Args:
            system: The operating system, as ``platform.system()`` names it; this computer's by
                default.
            read: The reader of the system's counters; a test passes one with set readings.
        """
        # PACHA ships for Linux, macOS and Windows only (D-1104). Elsewhere it falls back on
        # time.monotonic, which Python offers on every system and which never goes back.
        self._clock = SLEEP_COUNTING_CLOCKS.get(
            system or platform.system(), SleepCountingClock.TIME_MONOTONIC
        )
        self._read = read

    def seconds(self) -> float:
        """Give the counter's reading.

        Returns:
            Seconds from a start that the system chooses; only the difference between two
            readings means anything.
        """
        return self._read(self._clock)


class StoreClock(TrustedClock):
    """Gives the last time that the web storage stated, plus the stopwatch since then (D-371)."""

    def __init__(self, source: ServerTime, stopwatch: Stopwatch) -> None:
        """Join a source of the time with a stopwatch.

        Args:
            source: The web storage's time.
            stopwatch: The counter of the time since the last reading.
        """
        self._source = source
        self._stopwatch = stopwatch
        self._reading: tuple[dt.datetime, float] | None = None

    def check(self) -> dt.datetime:
        """Read the time from the web storage again, as PACHA does when it opens and synchronises.

        Returns:
            The time that the storage stated, in UTC.

        Raises:
            TimeSourceError: When the storage gives no time; the last reading then stays.
        """
        stated = self._source.server_time()
        self._reading = (stated, self._stopwatch.seconds())
        return stated

    def now(self) -> dt.datetime:
        """Give the time that PACHA trusts, reading it from the storage the first time.

        Returns:
            The last time the storage stated plus the stopwatch's count since then, in UTC.

        Raises:
            TimeSourceError: When no reading exists yet and the storage gives no time.
        """
        if self._reading is None:
            return self.check()
        stated, started = self._reading
        return stated + dt.timedelta(seconds=self._stopwatch.seconds() - started)
