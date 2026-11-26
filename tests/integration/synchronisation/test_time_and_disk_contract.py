"""Contract tests for the sources of the time and the disk lock, on each fake and its adapter.

WebStorageTime meets a web server on the loopback address that states its time in a «Date»
header, as every web storage's reply does, and SntpServer meets a time server on the loopback
address that answers the query of RFC 4330 (D-371, S12 of D-1061). OsDiskLock and SystemClock
read this computer, whose answer the test cannot set, so the test checks what every answer must
keep (D-959, D-371).
"""

import datetime as dt
from collections.abc import Iterator
from pathlib import Path

import pytest

from pacha.shared_kernel.enumerations import DiskLockState
from pacha.shared_kernel.identifiers import ComputerKeyId
from pacha.shared_kernel.services import TimeMark
from pacha.synchronisation.adapters.clock import (
    SntpServer,
    StoreClock,
    SystemClock,
    TimeSources,
    WebStorageTime,
)
from pacha.synchronisation.adapters.disk_lock import OsDiskLock
from pacha.synchronisation.ports import ComputerClock, DiskLockPort, ServerTime, TimeSourceError
from tests.support.clock import START
from tests.support.synchronisation import (
    FakeClockErrors,
    FakeComputerClock,
    FakeDiskLock,
    FakeServerTime,
    FakeStopwatch,
    NtpReply,
    http_date,
    ntp_server,
    web_time_server,
)

KEY = ComputerKeyId("0" * 64)


@pytest.fixture(params=["fake", "web"])
def storage_time(request: pytest.FixtureRequest) -> Iterator[ServerTime]:
    if request.param == "fake":
        yield FakeServerTime(START)
        return
    with web_time_server(http_date(START)) as address:
        yield WebStorageTime(address)


def test_the_storage_states_its_time_in_utc(storage_time: ServerTime) -> None:
    stated = storage_time.server_time()

    assert stated == START
    assert stated.utcoffset() == dt.timedelta(0)


def test_the_clock_runs_on_the_storage_time(storage_time: ServerTime) -> None:
    stopwatch = FakeStopwatch()
    sources = TimeSources((storage_time,))
    clock = StoreClock(sources, stopwatch, FakeComputerClock(START), FakeClockErrors())
    clock.check()

    stopwatch.advance(90.5)

    assert clock.now() == START + dt.timedelta(seconds=90.5)


@pytest.mark.parametrize(
    "stated", [None, "yesterday", "Mon, 07 Jan 2030 09:30:00 -0000", "Mon, 07 Jan 2030 99:30 GMT"]
)
def test_a_reply_without_a_trusted_time_raises(stated: str | None) -> None:
    with web_time_server(stated) as address, pytest.raises(TimeSourceError):
        WebStorageTime(address).server_time()


def test_a_storage_that_does_not_answer_raises() -> None:
    with pytest.raises(TimeSourceError, match="did not answer"):
        WebStorageTime("http://127.0.0.1:9/", timeout=5.0).server_time()


def test_a_fake_storage_without_a_time_raises() -> None:
    with pytest.raises(TimeSourceError):
        FakeServerTime(None).server_time()


@pytest.fixture(params=["fake", "this computer"])
def computer_clock(request: pytest.FixtureRequest) -> ComputerClock:
    if request.param == "fake":
        return FakeComputerClock(START.astimezone(dt.timezone(dt.timedelta(hours=-5))))
    return SystemClock()


def test_the_computers_clock_reads_in_utc(computer_clock: ComputerClock) -> None:
    reading = computer_clock.reading()

    assert reading.utcoffset() == dt.timedelta(0)


@pytest.fixture(params=["fake locked", "fake not locked", "this computer"])
def disk_lock(request: pytest.FixtureRequest, tmp_path: Path) -> DiskLockPort:
    if request.param == "fake locked":
        return FakeDiskLock(DiskLockState.LOCKED)
    if request.param == "fake not locked":
        return FakeDiskLock(DiskLockState.NOT_LOCKED)
    return OsDiskLock(tmp_path)


def test_the_disk_lock_gives_a_state_that_is_locked_agrees_with(disk_lock: DiskLockPort) -> None:
    state = disk_lock.state()

    assert state in set(DiskLockState)
    assert disk_lock.is_locked(KEY) is (state is DiskLockState.LOCKED)


# A loopback reply comes within milliseconds, so half its round trip moves the time by less.
_LOOPBACK = dt.timedelta(milliseconds=200)
# 2**32 s after 1900, the seconds of an RFC 4330 timestamp fold to zero, so a server that sends
# this instant sends a transmit stamp of eight zero bytes.
_ZERO_STAMP = dt.datetime(1900, 1, 1, tzinfo=dt.UTC) + dt.timedelta(seconds=2**32)


def _sntp(port: int, timeout: float = 2.0) -> SntpServer:
    return SntpServer("127.0.0.1", port, timeout=timeout)


@pytest.mark.parametrize("instant", [START, dt.datetime(2040, 3, 1, 12, tzinfo=dt.UTC)])
def test_a_time_server_states_its_time_in_utc(instant: dt.datetime) -> None:
    with ntp_server(NtpReply(instant)) as port:
        stated = _sntp(port).server_time()

    assert abs(stated - instant) < _LOOPBACK
    assert stated.utcoffset() == dt.timedelta(0)


@pytest.mark.parametrize(
    ("reply", "reason"),
    [
        (NtpReply(START, stratum=0), "refused the query"),
        (NtpReply(START, stratum=16), "refused the query"),
        (NtpReply(START, leap=3), "no synchronised server"),
        (NtpReply(START, mode=3), "no synchronised server"),
        (NtpReply(START, echo=False), "another query"),
        (NtpReply(START, length=47), "too few"),
        (NtpReply(_ZERO_STAMP), "stamp of zero"),
    ],
)
def test_a_reply_that_rfc_4330_discards_raises(reply: NtpReply, reason: str) -> None:
    with ntp_server(reply) as port, pytest.raises(TimeSourceError, match=reason):
        _sntp(port).server_time()


@pytest.mark.parametrize("stratum", [1, 15])
def test_a_server_of_any_stratum_from_1_to_15_answers(stratum: int) -> None:
    with ntp_server(NtpReply(START, stratum=stratum)) as port:
        stated = _sntp(port).server_time()

    assert abs(stated - START) < _LOOPBACK


@pytest.mark.parametrize("leap", [1, 2])
def test_a_server_that_announces_a_leap_second_answers(leap: int) -> None:
    with ntp_server(NtpReply(START, leap=leap)) as port:
        stated = _sntp(port).server_time()

    assert abs(stated - START) < _LOOPBACK


class _RoundTrip:
    """A counter that reads 10 s when the query leaves and 12 s when the reply comes."""

    def __init__(self) -> None:
        self._readings = iter((10.0, 12.0))

    def __call__(self) -> float:
        return next(self._readings)


@pytest.mark.parametrize(
    ("held", "ahead"),
    [
        pytest.param(dt.timedelta(0), dt.timedelta(seconds=1), id="no hold"),
        pytest.param(dt.timedelta(seconds=0.5), dt.timedelta(seconds=0.75), id="a short hold"),
        # A receive stamp after the transmit stamp claims a negative hold, which counts as none.
        pytest.param(dt.timedelta(seconds=-0.5), dt.timedelta(seconds=1), id="a negative hold"),
        # A hold beyond the 2 s round trip leaves the network no share, and never a negative one.
        pytest.param(dt.timedelta(seconds=3), dt.timedelta(0), id="a hold beyond the trip"),
    ],
)
def test_half_the_networks_share_of_the_round_trip_carries_the_time(
    held: dt.timedelta, ahead: dt.timedelta
) -> None:
    with ntp_server(NtpReply(START, held=held)) as port:
        stated = SntpServer("127.0.0.1", port, counter=_RoundTrip()).server_time()

    # A timestamp of RFC 4330 keeps fractions of 2**-32 s, so the time may miss by a microsecond.
    assert abs(stated - (START + ahead)) <= dt.timedelta(microseconds=1)


def test_a_time_server_that_does_not_answer_raises() -> None:
    with ntp_server(None) as port, pytest.raises(TimeSourceError, match="did not answer"):
        _sntp(port, timeout=0.2).server_time()


def test_a_web_storage_and_three_time_servers_give_a_checked_time() -> None:
    with (
        web_time_server(http_date(START)) as address,
        ntp_server(NtpReply(START + dt.timedelta(milliseconds=400))) as first,
        ntp_server(NtpReply(START + dt.timedelta(milliseconds=500))) as second,
        ntp_server(NtpReply(START + dt.timedelta(seconds=30))) as wrong,
    ):
        sources = TimeSources((WebStorageTime(address), _sntp(first), _sntp(second), _sntp(wrong)))
        clock = StoreClock(sources, FakeStopwatch(), FakeComputerClock(START), FakeClockErrors())

        checked = clock.check()

    assert checked.mark is TimeMark.CHECKED
    assert abs(checked.instant - (START + dt.timedelta(milliseconds=400))) < _LOOPBACK
