"""StoreClock gives the time of the sources that agree plus a stopwatch, and marks it (D-371).

No computer's clock decides anything in PACHA: the time comes from the web storage's reply,
three time servers cross-check it, and a stopwatch counts the time since that check. A network
without an outside source gives the drive's own time, marked unchecked. After a restart without
a connection, the computer's clock plus its last known error gives the time, marked estimated.
"""

import datetime as dt
import threading
from collections.abc import Sequence
from dataclasses import dataclass

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.shared_kernel.daemon_work import start_apart
from pacha.shared_kernel.enumerations import StorageKind
from pacha.shared_kernel.services import MarkedTime, TimeMark
from pacha.synchronisation.adapters.clock import (
    AGREEMENT,
    SntpServer,
    StoreClock,
    TimeSources,
    WebStorageTime,
    agreed_time,
    sources_for,
)
from pacha.synchronisation.ports import ServerTime, TimeSourceError
from tests.support.clock import START
from tests.support.synchronisation import (
    FakeClockErrors,
    FakeComputerClock,
    FakeServerTime,
    FakeStopwatch,
)

# Hypothesis takes naive bounds and adds the zone that «timezones» draws.
_EARLIEST = dt.datetime(2026, 1, 1, tzinfo=dt.UTC).replace(tzinfo=None)
_LATEST = dt.datetime(2100, 1, 1, tzinfo=dt.UTC).replace(tzinfo=None)
_INSTANTS = st.datetimes(min_value=_EARLIEST, max_value=_LATEST, timezones=st.just(dt.UTC))
# An invented computer clock that runs 3 minutes and 20 seconds behind the trusted time.
_LAGGING = START - dt.timedelta(minutes=3, seconds=20)


def _seconds(*offsets: float) -> list[FakeServerTime]:
    return [FakeServerTime(START + dt.timedelta(seconds=offset)) for offset in offsets]


@dataclass
class _Parts:
    clock: StoreClock
    stopwatch: FakeStopwatch
    computer: FakeComputerClock
    errors: FakeClockErrors


def _clock(
    outside: Sequence[ServerTime],
    drive: ServerTime | None = None,
    errors: FakeClockErrors | None = None,
) -> _Parts:
    stopwatch = FakeStopwatch(reading=500.0)
    computer = FakeComputerClock(_LAGGING)
    errors = FakeClockErrors() if errors is None else errors
    clock = StoreClock(TimeSources(tuple(outside), drive), stopwatch, computer, errors)
    return _Parts(clock, stopwatch, computer, errors)


class _CountingSource(ServerTime):
    """A source that never answers and counts how often PACHA asked it."""

    def __init__(self) -> None:
        self.asked = 0

    def server_time(self) -> dt.datetime:
        self.asked += 1
        message = "the counting source states no time"
        raise TimeSourceError(message)


def test_the_first_reading_asks_the_sources() -> None:
    parts = _clock(_seconds(0))

    assert parts.clock.now() == START


@given(stated=_INSTANTS, elapsed=st.floats(min_value=0.0, max_value=10**8, allow_nan=False))
def test_now_is_the_checked_time_plus_the_stopwatch(stated: dt.datetime, elapsed: float) -> None:
    stopwatch = FakeStopwatch(reading=42.0)
    clock = StoreClock(
        TimeSources((FakeServerTime(stated),)),
        stopwatch,
        FakeComputerClock(START),
        FakeClockErrors(),
    )
    clock.check()

    stopwatch.advance(elapsed)

    assert clock.now() == stated + dt.timedelta(seconds=(42.0 + elapsed) - 42.0)


def test_a_storage_and_three_servers_that_agree_give_a_checked_time() -> None:
    parts = _clock(_seconds(0, 0.2, 0.4, 0.9))

    checked = parts.clock.check()

    assert checked == MarkedTime(START + dt.timedelta(seconds=0.2), TimeMark.CHECKED)
    assert parts.clock.marked_now() == checked


def test_one_source_that_disagrees_is_left_out() -> None:
    parts = _clock(_seconds(45, 0, 0.3, 0.6))

    assert parts.clock.check() == MarkedTime(START + dt.timedelta(seconds=0.3), TimeMark.CHECKED)


def test_a_source_that_does_not_answer_is_left_out() -> None:
    sources = _seconds(0, 0.5)
    sources.append(FakeServerTime(None))
    parts = _clock(sources)

    assert parts.clock.check() == MarkedTime(START, TimeMark.CHECKED)


def test_sources_without_a_majority_give_no_time_and_keep_the_last_reading() -> None:
    sources = _seconds(0, 0.5, 0.7)
    parts = _clock(sources)
    parts.clock.check()
    sources[1].stated = START + dt.timedelta(seconds=40)
    sources[2].stated = START + dt.timedelta(seconds=80)
    parts.stopwatch.advance(60.0)

    with pytest.raises(TimeSourceError, match="no majority"):
        parts.clock.check()
    assert parts.clock.marked_now() == MarkedTime(
        START + dt.timedelta(seconds=60.5), TimeMark.CHECKED
    )


@pytest.mark.parametrize(
    ("apart", "agree"),
    [
        (AGREEMENT - dt.timedelta(microseconds=1), True),
        (AGREEMENT, True),
        (AGREEMENT + dt.timedelta(microseconds=1), False),
    ],
)
def test_two_sources_agree_up_to_one_second_apart(apart: dt.timedelta, *, agree: bool) -> None:
    agreed = agreed_time([START, START + apart])

    assert (agreed == START) is agree
    assert (agreed is None) is not agree


def test_of_two_groups_of_the_same_size_the_earlier_counts() -> None:
    stated = [START + dt.timedelta(seconds=offset) for offset in (0, 0.9, 1.8)]

    assert agreed_time(stated) == START


@given(stated=st.lists(_INSTANTS, min_size=1, max_size=7))
def test_the_agreed_time_is_one_that_a_source_stated(stated: list[dt.datetime]) -> None:
    agreed = agreed_time(stated)

    assert agreed is None or agreed in stated


def test_no_outside_source_gives_the_drives_time_unchecked() -> None:
    parts = _clock([FakeServerTime(None)] * 3, drive=FakeServerTime(START))

    assert parts.clock.check() == MarkedTime(START, TimeMark.UNCHECKED)


def test_the_drive_is_not_asked_while_an_outside_source_answers() -> None:
    drive = _CountingSource()
    parts = _clock(_seconds(0), drive=drive)

    assert parts.clock.check().mark is TimeMark.CHECKED
    assert drive.asked == 0


def test_each_check_keeps_the_error_of_the_computers_clock() -> None:
    parts = _clock(_seconds(0))

    parts.clock.check()

    assert parts.errors.kept == dt.timedelta(minutes=3, seconds=20)
    assert parts.errors.measured_at == START


def test_no_source_after_a_restart_gives_the_computers_clock_plus_its_error() -> None:
    kept = FakeClockErrors(kept=dt.timedelta(minutes=3, seconds=20))
    parts = _clock([FakeServerTime(None)], errors=kept)

    marked = parts.clock.marked_now()

    assert marked == MarkedTime(START, TimeMark.ESTIMATED)
    assert parts.clock.now() == START


def test_sources_that_disagree_at_the_start_give_an_estimated_time() -> None:
    kept = FakeClockErrors(kept=dt.timedelta(minutes=3, seconds=20))
    parts = _clock(_seconds(0, 40), errors=kept)

    marked = parts.clock.marked_now()

    assert marked == MarkedTime(START, TimeMark.ESTIMATED)


@given(
    error=st.timedeltas(min_value=-dt.timedelta(days=400), max_value=dt.timedelta(days=400)),
    shown=_INSTANTS,
)
def test_an_estimated_time_is_the_computers_clock_plus_the_kept_error(
    error: dt.timedelta, shown: dt.datetime
) -> None:
    clock = StoreClock(
        TimeSources((FakeServerTime(None),)),
        FakeStopwatch(),
        FakeComputerClock(shown),
        FakeClockErrors(kept=error),
    )

    assert clock.marked_now() == MarkedTime(shown + error, TimeMark.ESTIMATED)


def test_an_estimated_time_follows_the_computers_clock() -> None:
    parts = _clock([FakeServerTime(None)], errors=FakeClockErrors(kept=dt.timedelta(0)))
    parts.clock.marked_now()

    parts.computer.shown = _LAGGING + dt.timedelta(minutes=5)

    assert parts.clock.now() == _LAGGING + dt.timedelta(minutes=5)


def test_an_offline_start_asks_the_sources_once_until_the_next_check() -> None:
    source = _CountingSource()
    parts = _clock([source], errors=FakeClockErrors(kept=dt.timedelta(0)))

    parts.clock.now()
    parts.clock.now()

    assert source.asked == 1


def test_a_source_that_stays_silent_holds_no_reading_of_the_clock() -> None:
    asked, speaks = threading.Event(), threading.Event()

    class _Silent(ServerTime):
        def server_time(self) -> dt.datetime:
            asked.set()
            speaks.wait(30)
            return START

    parts = _clock([_Silent()], errors=FakeClockErrors(kept=dt.timedelta(minutes=3)))
    reading = start_apart(parts.clock.read, "a reading of the test")
    assert asked.wait(30)

    meanwhile = parts.clock.marked_now()
    ended_meanwhile = reading.done()
    speaks.set()

    assert meanwhile == MarkedTime(_LAGGING + dt.timedelta(minutes=3), TimeMark.ESTIMATED)
    assert ended_meanwhile is False
    assert reading.result(30).mark is TimeMark.CHECKED


def test_a_reading_writes_nothing_and_counts_on_until_it_is_kept() -> None:
    parts = _clock(_seconds(0), errors=FakeClockErrors(kept=dt.timedelta(0)))
    reading = parts.clock.read()
    before = (parts.errors.measured_at, parts.clock.marked_now().mark)
    parts.stopwatch.advance(40)

    kept = parts.clock.keep(reading)

    later = START + dt.timedelta(seconds=40)
    assert before == (None, TimeMark.ESTIMATED)
    assert kept == parts.clock.marked_now() == MarkedTime(later, TimeMark.CHECKED)
    assert parts.errors.measured_at == later


def test_each_source_is_asked_on_a_thread_that_never_holds_pachas_end() -> None:
    daemons: list[bool] = []

    class _Noting(ServerTime):
        def server_time(self) -> dt.datetime:
            daemons.append(threading.current_thread().daemon)
            return START

    _clock([_Noting(), _Noting()]).clock.check()

    assert daemons == [True, True]


def test_a_computer_that_never_checked_the_time_refuses() -> None:
    parts = _clock([FakeServerTime(None)])

    with pytest.raises(TimeSourceError, match="none ever did"):
        parts.clock.now()


def test_a_later_check_marks_the_time_checked_again() -> None:
    sources = [FakeServerTime(None)]
    parts = _clock(sources, errors=FakeClockErrors(kept=dt.timedelta(minutes=3, seconds=20)))
    assert parts.clock.marked_now().mark is TimeMark.ESTIMATED
    sources[0].stated = START + dt.timedelta(minutes=10)

    parts.clock.check()

    assert parts.clock.marked_now() == MarkedTime(
        START + dt.timedelta(minutes=10), TimeMark.CHECKED
    )


def test_a_failed_check_keeps_the_last_reading() -> None:
    sources = _seconds(0)
    parts = _clock(sources)
    parts.clock.check()
    sources[0].stated = None
    parts.stopwatch.advance(30.0)

    with pytest.raises(TimeSourceError):
        parts.clock.check()
    assert parts.clock.now() == START + dt.timedelta(seconds=30)


def test_no_source_and_no_drive_raises() -> None:
    parts = _clock([])

    with pytest.raises(TimeSourceError, match="no source"):
        parts.clock.check()


@pytest.mark.parametrize("storage", [StorageKind.GOOGLE_DRIVE, StorageKind.ONE_DRIVE])
def test_a_web_storage_is_cross_checked_by_the_three_time_servers(storage: StorageKind) -> None:
    sources = sources_for(storage)

    assert [type(source) for source in sources.outside] == [WebStorageTime] + [SntpServer] * 3
    assert sources.drive is None


def test_a_network_drive_asks_the_three_time_servers_and_falls_back_on_its_own_clock() -> None:
    drive = FakeServerTime(START)

    sources = sources_for(StorageKind.NETWORK_DRIVE, drive)

    assert [type(source) for source in sources.outside] == [SntpServer] * 3
    assert sources.drive is drive


def test_the_time_comes_in_utc() -> None:
    quito = dt.timezone(dt.timedelta(hours=-5))
    parts = _clock([FakeServerTime(START.astimezone(quito))])

    assert parts.clock.now().utcoffset() == dt.timedelta(0)


def test_the_fake_stopwatch_refuses_to_go_back() -> None:
    with pytest.raises(ValueError, match="never goes back"):
        FakeStopwatch().advance(-1.0)
