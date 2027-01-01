"""The trusted clock: the storage's time, cross-checked and carried by a stopwatch (D-371).

Every reply from a web storage carries the server's time in UTC, which PACHA reads with a small
request of its own, and three time servers cross-check it (D-371, S12 of D-1061). A stopwatch
that nobody can set counts the time since that check, so every act gets the last real time plus
the stopwatch, without a request per act. PACHA checks the time again when it opens and at every
synchronisation, and it keeps the error of the computer's clock, so that a restart without a
connection still writes acts with an estimated time.
"""

import bisect
import contextlib
import datetime as dt
import enum
import functools
import platform
import secrets
import socket
import sqlite3
import sys
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from email.utils import parsedate_to_datetime
from types import MappingProxyType
from typing import Final

import requests

from pacha.shared_kernel.daemon_work import start_apart
from pacha.shared_kernel.enumerations import StorageKind
from pacha.shared_kernel.files import OwnFile, to_column
from pacha.shared_kernel.services import MarkedTime, TimeMark, TrustedClock
from pacha.synchronisation.asked_ahead import TimeCheckInHalves, TimeReading
from pacha.synchronisation.clock_rule import EpisodeStart
from pacha.synchronisation.ports import (
    ClockErrorStore,
    ComputerClock,
    ServerTime,
    Stopwatch,
    TimeSourceError,
)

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


TIME_SERVERS: Final = ("time.windows.com", "time.google.com", "time.cloudflare.com")
"""The three time servers that cross-check the storage's time, those that D-371 names."""

NTP_PORT: Final = 123
"""The port on which a time server answers the queries of RFC 4330."""

# RFC 4330 counts seconds from 1 January 1900, so this offset carries a server's count to Python's
# dates. A count whose first bit is 0 lies in the era that starts on 7 February 2036 (§3).
_NTP_EPOCH: Final = dt.datetime(1900, 1, 1, tzinfo=dt.UTC)
_NTP_ERA: Final = 2**32
_NTP_FRACTION: Final = 2**32
_NTP_LENGTH: Final = 48
_NTP_CLIENT: Final = 0x23
"""The first byte of a query: no leap warning, version 4 and mode 3, a client (RFC 4330, §4)."""
_NTP_SERVER_MODE: Final = 4
_NTP_UNSYNCHRONISED: Final = 3
_NTP_LAST_STRATUM: Final = 15


class SntpServer(ServerTime):
    """Asks one time server for its time with one query of RFC 4330, in PACHA's own code.

    S12 of D-1061 keeps the time check a small query of PACHA's own. The query carries a random
    number where RFC 4330 puts the client's clock, so the computer's clock never enters the
    exchange, and a reply that does not return that number answers some other query.
    """

    def __init__(
        self,
        host: str,
        port: int = NTP_PORT,
        timeout: float = 3.0,
        counter: Callable[[], float] = time.monotonic,
    ) -> None:
        """Point the query at a time server.

        Args:
            host: The server's name or address, such as one of ``TIME_SERVERS``.
            port: The server's port.
            timeout: The seconds to wait for the reply.
            counter: The counter that times the round trip; only differences count.
        """
        self._host = host
        self._port = port
        self._timeout = timeout
        self._counter = counter

    def server_time(self) -> dt.datetime:
        """Ask the server for its time.

        The reply's transmit time plus half the network's share of the round trip gives the
        server's time when the reply came (RFC 4330, §5).

        Returns:
            The server's time when its reply came, in UTC.

        Raises:
            TimeSourceError: When the server does not answer, or answers what PACHA cannot trust.
        """
        nonce = secrets.token_bytes(8)
        # The query's last 8 bytes, its transmit stamp, carry the random number.
        query = bytes([_NTP_CLIENT]).ljust(_NTP_LENGTH - len(nonce), b"\0") + nonce
        try:
            family, kind, protocol, _, address = socket.getaddrinfo(
                self._host, self._port, type=socket.SOCK_DGRAM
            )[0]
            with socket.socket(family, kind, protocol) as udp:
                udp.settimeout(self._timeout)
                udp.connect(address)
                sent = self._counter()
                udp.send(query)
                reply = udp.recv(1024)
                came = self._counter()
        except OSError as error:
            message = f"the time server {self._host} did not answer: {error}"
            raise TimeSourceError(message) from error
        return _time_of_reply(self._host, reply, nonce, came - sent)


def _time_of_reply(host: str, reply: bytes, nonce: bytes, round_trip: float) -> dt.datetime:
    """Read a server's time from its reply, and refuse a reply that RFC 4330 says to discard."""
    if len(reply) < _NTP_LENGTH:
        message = f"the time server {host} sent {len(reply)} bytes, too few for a reply"
        raise TimeSourceError(message)
    leap, mode, stratum = reply[0] >> 6, reply[0] & 0b111, reply[1]
    # RFC 4330, §5: a client discards a reply that is not a server's, that warns of a clock out
    # of synchronisation, or that carries stratum 0, by which a server refuses the query.
    if mode != _NTP_SERVER_MODE or leap == _NTP_UNSYNCHRONISED:
        message = f"the time server {host} answered as no synchronised server does"
        raise TimeSourceError(message)
    if not 1 <= stratum <= _NTP_LAST_STRATUM:
        message = f"the time server {host} refused the query, with stratum {stratum}"
        raise TimeSourceError(message)
    if reply[24:32] != nonce:
        message = f"the time server {host} answered another query"
        raise TimeSourceError(message)
    # RFC 4330, §5, check 4, also discards a reply whose transmit stamp is zero, which states
    # no time. Read as a time, the zero stamp would date every act 7 February 2036 (D-371).
    if reply[40:48] == bytes(8):
        message = f"the time server {host} sent a transmit stamp of zero"
        raise TimeSourceError(message)
    received, transmitted = _ntp_seconds(reply[32:40]), _ntp_seconds(reply[40:48])
    held = max(transmitted - received, 0.0)
    delay = max(round_trip - held, 0.0)
    return _NTP_EPOCH + dt.timedelta(seconds=transmitted + delay / 2)


def _ntp_seconds(stamp: bytes) -> float:
    """Read a timestamp of RFC 4330 as seconds since 1 January 1900."""
    seconds = int.from_bytes(stamp[:4])
    if seconds < _NTP_ERA // 2:
        seconds += _NTP_ERA
    return seconds + int.from_bytes(stamp[4:]) / _NTP_FRACTION


AGREEMENT: Final = dt.timedelta(seconds=1)
"""How far apart two sources may state the time and still agree.

D-371 found 49 of 50 web storages within one second of each other, so the same second bounds
the sources that cross-check one another."""


def agreed_time(
    stated: Sequence[dt.datetime], tolerance: dt.timedelta = AGREEMENT
) -> dt.datetime | None:
    """Give the time of the sources that agree, as D-371 has PACHA trust them.

    The largest group whose times lie within the tolerance of one another wins, the earliest of
    two groups of the same size. The group must hold more than half of the answers, so one wrong
    source among three cannot move the time. Its middle time counts, the earlier of the two
    middle ones in an even group, so the time stays one that a source stated.

    Args:
        stated: The time of each source that answered, carried to one moment.
        tolerance: How far apart two times may lie and still agree.

    Returns:
        The agreed time, or None when no group holds more than half of the answers.
    """
    ordered = sorted(stated)
    group: Sequence[dt.datetime] = ()
    for first, earliest in enumerate(ordered):
        candidate = ordered[first : bisect.bisect_right(ordered, earliest + tolerance)]
        if len(candidate) > len(group):
            group = candidate
    if 2 * len(group) <= len(ordered):
        return None
    return group[(len(group) - 1) // 2]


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

    Raises:
        AttributeError: When this computer's time module lacks the counter, as macOS lacks
            CLOCK_BOOTTIME and Windows lacks clock_gettime; SLEEP_COUNTING_CLOCKS never asks
            a system for a counter that it lacks.
    """
    if clock is SleepCountingClock.TIME_MONOTONIC:
        return time.monotonic()
    # mypy, which checks the code as Windows too, follows a test of sys.platform and never one
    # of platform.system(), which chooses the counter. This test therefore keeps the call to
    # clock_gettime away from Windows, whose time module lacks it (D-1119). On Linux and macOS
    # mypy reads the raise below as unreachable and accepts it only with no statement before
    # it, so the error carries the counter's name alone.
    if sys.platform != "win32":
        # Each system's time module defines only its own counters, so the name is looked up
        # when read, and a Mac never asks for Linux's CLOCK_BOOTTIME.
        clock_id: int = getattr(time, clock.value)
        return time.clock_gettime(clock_id)
    raise AttributeError(clock.value)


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


class SystemClock(ComputerClock):
    """The computer's own clock, which PACHA reads only to measure its error (D-371)."""

    def reading(self) -> dt.datetime:
        """Give the time that the computer's clock shows.

        Returns:
            The computer's time, in UTC.
        """
        return dt.datetime.now(dt.UTC)


_MICROSECOND: Final = dt.timedelta(microseconds=1)


def _writing(own: OwnFile) -> contextlib.AbstractContextManager[sqlite3.Connection]:
    if own.connection.in_transaction:
        # A command of this module may read the time first inside its own transaction of this
        # file, as the people commands do, and SQLite refuses a second transaction on one
        # connection. The row then commits or rolls back with the caller's writes; a lost row
        # only waits for the next check, which keeps the error again (D-371).
        return contextlib.nullcontext(own.connection)
    return own.transaction()


class KeptClockError(ClockErrorStore):
    """Keeps the last known error of the computer's clock in the module's own file (D-1057).

    The file keeps one row, which every check replaces. No record gives the row, so the
    subscriber's replay never clears it; an update that rebuilds the file does, and the first
    check after the update keeps the error again (S2 of D-1061).
    """

    def __init__(self, own: OwnFile) -> None:
        """Keep the error in Synchronisation and membership's own file.

        Args:
            own: The module's own file, open for writing.
        """
        self._own = own

    def keep(self, error: dt.timedelta, measured_at: dt.datetime) -> None:
        """Replace the kept error with the one that a check measured.

        Inside a transaction that a caller opened on the file, the row joins that transaction.

        Args:
            error: How far the trusted time lies ahead of the computer's clock.
            measured_at: The trusted time of the check, in UTC.
        """
        with _writing(self._own) as connection:
            # The update leaves the start of an open episode in the row (KeptEpisodeStart).
            connection.execute(
                "INSERT INTO clock_error (id, error, measured_at) VALUES (1, ?, ?)"
                " ON CONFLICT (id) DO UPDATE SET error = excluded.error,"
                " measured_at = excluded.measured_at",
                (error // _MICROSECOND, to_column(measured_at)),
            )

    def last(self) -> dt.timedelta | None:
        """Give the error that the last check kept.

        Returns:
            The error, or None when no check ever gave a time on this computer.
        """
        row = self._own.connection.execute("SELECT error FROM clock_error WHERE id = 1").fetchone()
        return None if row is None else dt.timedelta(microseconds=int(row[0]))


class KeptEpisodeStart(EpisodeStart):
    """Keeps the start of the episode in which the clock is off, in the row of the kept error.

    One notice covers one episode, so a restart while the clock stays off must not open a new one
    (UC-10 E19.2). An update that rebuilds the file loses the row, and the next check then opens
    a new episode (S2 of D-1061).
    """

    def __init__(self, own: OwnFile) -> None:
        """Keep the start in Synchronisation and membership's own file.

        Args:
            own: The module's own file, open for writing.
        """
        self._own = own

    def keep(self, off_since: dt.datetime | None) -> None:
        """Write the start into the row that the check's error made.

        Args:
            off_since: The trusted time of the check that opened the episode; None ends it.
        """
        with _writing(self._own) as connection:
            connection.execute(
                "UPDATE clock_error SET off_since = ? WHERE id = 1", (to_column(off_since),)
            )

    def last(self) -> dt.datetime | None:
        """Give the start of the open episode.

        Returns:
            The start, in UTC, or None while the clock is right or no check ever gave a time.
        """
        row = self._own.connection.execute(
            "SELECT off_since FROM clock_error WHERE id = 1"
        ).fetchone()
        return None if row is None or row[0] is None else dt.datetime.fromisoformat(str(row[0]))


@dataclass(frozen=True, slots=True)
class TimeSources:
    """Where a clock asks for the time, by the storage of the organisation (D-371).

    Attributes:
        outside: The sources outside the organisation's network that cross-check one another: a
            web storage with the three time servers, or the time servers alone for a network
            drive, whose replies carry no time.
        drive: The network drive's own clock, which gives an unchecked time when no outside
            source answers; None for a web storage.
    """

    outside: tuple[ServerTime, ...]
    drive: ServerTime | None = None


def sources_for(kind: StorageKind, drive: ServerTime | None = None) -> TimeSources:
    """Name the sources of the time for an organisation's storage, as D-371 names them.

    Args:
        kind: The organisation's storage.
        drive: The network drive's own clock; only a network drive passes one.

    Returns:
        The web storage's reply and the three time servers, or the servers and the drive.
    """
    servers = tuple(SntpServer(host) for host in TIME_SERVERS)
    address = STORAGE_TIME_ADDRESSES.get(kind)
    if address is None:
        return TimeSources(servers, drive)
    return TimeSources((WebStorageTime(address), *servers))


class StoreClock(TrustedClock, TimeCheckInHalves):
    """Gives the last time that the sources stated, plus the stopwatch since then (D-371).

    Each check asks the sources, keeps the time of those that agree and measures the error of
    the computer's clock against it. Between two checks the stopwatch counts, offline included.
    While no check has given a time since PACHA started, because no source answered or the
    sources disagreed, the clock gives the computer's clock plus the error that the last check
    kept, marked estimated.
    """

    def __init__(
        self,
        sources: TimeSources,
        stopwatch: Stopwatch,
        computer: ComputerClock,
        errors: ClockErrorStore,
    ) -> None:
        """Join the sources of the time with a stopwatch and the kept error.

        Args:
            sources: Where the clock asks for the time.
            stopwatch: The counter of the time since the last check.
            computer: The computer's own clock, read only to measure and add its error.
            errors: Where the error of the computer's clock outlives a restart.
        """
        self._sources = sources
        self._stopwatch = stopwatch
        self._computer = computer
        self._errors = errors
        # The error kept before this start is read once, so an estimated time reads no file and
        # serves a caller on any thread.
        self._kept_error = errors.last()
        self._reading: TimeReading | None = None
        self._asked = False

    def check(self) -> MarkedTime:
        """Ask the sources again, as PACHA does when it opens and at every synchronisation.

        Returns:
            The time that the sources stated, with its mark.

        Raises:
            TimeSourceError: When no source gave a time, or the sources disagree; the last
                reading then stays.
        """
        return self.keep(self.read())

    def read(self) -> TimeReading:
        """Ask the sources for the time and write nothing, so any thread may wait for them.

        Returns:
            The time that the sources stated, counted back to the stopwatch's zero.

        Raises:
            TimeSourceError: When no source gave a time, or the sources disagree.
        """
        # The first reading of the clock no longer asks by itself once a check began, so a source
        # that stays silent never holds the core's thread through ``marked_now``.
        self._asked = True
        return self._read_sources()

    def keep(self, reading: TimeReading) -> MarkedTime:
        """Keep a reading, and the error of the computer's clock against it, in the module's file.

        Args:
            reading: What ``read`` gave. The stopwatch counts on from it, so a reading that
                waited for the core's thread gives the time of now and not of then.

        Returns:
            The time now, with the reading's mark.
        """
        self._reading = reading
        marked = reading.at(self._stopwatch.seconds())
        error = marked.instant - self._computer.reading()
        self._errors.keep(error, marked.instant)
        return marked

    def marked_now(self) -> MarkedTime:
        """Give the time that PACHA trusts, with its mark, asking the sources the first time.

        Returns:
            The last checked time plus the stopwatch's count since then. While no check has
            given a time since PACHA started, the computer's clock plus its kept error, marked
            estimated.

        Raises:
            TimeSourceError: When no check has given a time since PACHA started and none ever
                did here, as on a computer of no organisation.
        """
        if self._reading is None and not self._asked:
            # The first reading asks the sources once (D-371). An offline start then writes
            # estimated times without asking again at every act, until the next check.
            with contextlib.suppress(TimeSourceError):
                return self.check()
        if self._reading is not None:
            return self._reading.at(self._stopwatch.seconds())
        if self._kept_error is None:
            message = "no check has given the time since PACHA started, and none ever did here"
            raise TimeSourceError(message)
        return MarkedTime(self._computer.reading() + self._kept_error, TimeMark.ESTIMATED)

    def now(self) -> dt.datetime:
        """Give the time that PACHA trusts, without its mark.

        Returns:
            The instant of ``marked_now``, in UTC.

        Raises:
            TimeSourceError: When ``marked_now`` has no time to give.
        """
        return self.marked_now().instant

    def _read_sources(self) -> TimeReading:
        outside = self._sources.outside
        stated: list[dt.datetime] = []
        if outside:
            # The sources answer at once, so a check waits for the slowest source only. Each
            # answer is carried back to the stopwatch's zero as it comes, so answers that came
            # at different moments compare as one. Python joins the threads of a pool when the
            # core ends, and the system may look for a server's name without a limit, so each
            # source gets a thread that no end waits for (D-565).
            answers = [
                start_apart(functools.partial(self._origin_of, source), "time-source")
                for source in outside
            ]
            stated = [origin for answer in answers if (origin := answer.result()) is not None]
        if stated:
            agreed = agreed_time(stated)
            if agreed is None:
                message = f"{len(stated)} sources of the time answered, and no majority agrees"
                raise TimeSourceError(message)
            return TimeReading(agreed, TimeMark.CHECKED)
        if self._sources.drive is None:
            message = "no source of the time answered"
            raise TimeSourceError(message)
        drive = self._sources.drive.server_time()
        origin = drive - dt.timedelta(seconds=self._stopwatch.seconds())
        return TimeReading(origin, TimeMark.UNCHECKED)

    def _origin_of(self, source: ServerTime) -> dt.datetime | None:
        try:
            stated = source.server_time()
        except TimeSourceError:
            return None
        return stated - dt.timedelta(seconds=self._stopwatch.seconds())
