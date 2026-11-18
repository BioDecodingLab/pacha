"""StoreClock gives the web storage's last stated time plus the stopwatch, never the computer's.

No computer's clock decides anything in PACHA (D-371): the time comes from the web storage's
reply, and a stopwatch counts the time since that reply.
"""

import datetime as dt

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.synchronisation.adapters.clock import StoreClock
from pacha.synchronisation.ports import TimeSourceError
from tests.support.clock import START
from tests.support.synchronisation import FakeServerTime, FakeStopwatch

# Hypothesis takes naive bounds and adds the zone that «timezones» draws.
_EARLIEST = dt.datetime(2026, 1, 1, tzinfo=dt.UTC).replace(tzinfo=None)
_LATEST = dt.datetime(2100, 1, 1, tzinfo=dt.UTC).replace(tzinfo=None)


def test_the_first_reading_asks_the_storage() -> None:
    clock = StoreClock(FakeServerTime(START), FakeStopwatch(reading=500.0))

    assert clock.now() == START


@given(
    stated=st.datetimes(
        min_value=_EARLIEST,
        max_value=_LATEST,
        timezones=st.just(dt.UTC),
    ),
    elapsed=st.floats(min_value=0.0, max_value=10**8, allow_nan=False),
)
def test_now_is_the_stated_time_plus_the_stopwatch(stated: dt.datetime, elapsed: float) -> None:
    stopwatch = FakeStopwatch(reading=42.0)
    clock = StoreClock(FakeServerTime(stated), stopwatch)
    clock.check()

    stopwatch.advance(elapsed)

    assert clock.now() == stated + dt.timedelta(seconds=(42.0 + elapsed) - 42.0)


def test_a_new_check_reads_the_storage_again() -> None:
    source = FakeServerTime(START)
    stopwatch = FakeStopwatch()
    clock = StoreClock(source, stopwatch)
    clock.check()
    stopwatch.advance(600.0)
    source.stated = START + dt.timedelta(seconds=590)

    assert clock.check() == START + dt.timedelta(seconds=590)
    assert clock.now() == START + dt.timedelta(seconds=590)


def test_a_failed_check_keeps_the_last_reading() -> None:
    source = FakeServerTime(START)
    stopwatch = FakeStopwatch()
    clock = StoreClock(source, stopwatch)
    clock.check()
    source.stated = None
    stopwatch.advance(30.0)

    with pytest.raises(TimeSourceError):
        clock.check()
    assert clock.now() == START + dt.timedelta(seconds=30)


def test_no_reading_and_no_storage_raises() -> None:
    clock = StoreClock(FakeServerTime(None), FakeStopwatch())

    with pytest.raises(TimeSourceError):
        clock.now()


def test_the_time_comes_in_utc() -> None:
    quito = dt.timezone(dt.timedelta(hours=-5))
    clock = StoreClock(FakeServerTime(START.astimezone(quito)), FakeStopwatch())

    assert clock.now().utcoffset() == dt.timedelta(0)


def test_the_fake_stopwatch_refuses_to_go_back() -> None:
    with pytest.raises(ValueError, match="never goes back"):
        FakeStopwatch().advance(-1.0)
