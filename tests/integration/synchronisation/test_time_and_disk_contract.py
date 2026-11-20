"""Contract tests for the web storage's time and the disk lock, on each fake and its adapter.

WebStorageTime meets a web server on the loopback address that states its time in a «Date»
header, as every web storage's reply does (D-371). OsDiskLock runs this computer's own commands,
whose answer the test cannot set, so the test checks what every answer must keep (D-959).
"""

import datetime as dt
from collections.abc import Iterator
from pathlib import Path

import pytest

from pacha.shared_kernel.enumerations import DiskLockState
from pacha.shared_kernel.identifiers import ComputerKeyId
from pacha.synchronisation.adapters.clock import StoreClock, TimeServers, WebStorageTime
from pacha.synchronisation.adapters.disk_lock import OsDiskLock
from pacha.synchronisation.ports import DiskLockPort, ServerTime, TimeSourceError
from tests.support.clock import START
from tests.support.synchronisation import (
    FakeDiskLock,
    FakeServerTime,
    FakeStopwatch,
    http_date,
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
    clock = StoreClock(storage_time, stopwatch)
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


def _servers(*stated: dt.datetime | None) -> TimeServers:
    return TimeServers([FakeServerTime(time) for time in stated])


def test_the_middle_of_three_time_servers_is_the_time() -> None:
    early, middle, late = (START + dt.timedelta(seconds=n) for n in (-30, 2, 90))

    assert _servers(late, early, middle).server_time() == middle


def test_a_server_that_does_not_answer_is_left_out() -> None:
    early, late = START, START + dt.timedelta(seconds=4)

    assert _servers(late, None, early).server_time() == early


def test_with_no_answer_there_is_no_time() -> None:
    with pytest.raises(TimeSourceError):
        _servers(None, None, None).server_time()


def test_a_clock_from_no_server_is_refused() -> None:
    with pytest.raises(ValueError, match="at least one server"):
        TimeServers([])
