"""MonotonicStopwatch reads the counter that keeps running while each system sleeps (D-371).

A reader with set readings stands in for the system's counters, so each system's case runs on
any computer. The other tests replace one function of the time module, or read this computer's
own counter.
"""

import platform
import sys
import time

import pytest

from pacha.synchronisation.adapters.clock import (
    MonotonicStopwatch,
    SleepCountingClock,
    read_clock,
)

_READINGS = {
    SleepCountingClock.CLOCK_BOOTTIME: 7.0,
    SleepCountingClock.CLOCK_MONOTONIC: 1.0,
    SleepCountingClock.TIME_MONOTONIC: 64.0,
}


class _Readings:
    """Gives each counter a set reading, and remembers every counter read."""

    def __init__(self) -> None:
        self.read: list[SleepCountingClock] = []

    def __call__(self, clock: SleepCountingClock) -> float:
        self.read.append(clock)
        return _READINGS[clock]


@pytest.mark.parametrize(
    ("system", "clock"),
    [
        ("Linux", SleepCountingClock.CLOCK_BOOTTIME),
        ("Darwin", SleepCountingClock.CLOCK_MONOTONIC),
        ("Windows", SleepCountingClock.TIME_MONOTONIC),
        ("FreeBSD", SleepCountingClock.TIME_MONOTONIC),
    ],
)
def test_each_system_reads_its_counter_that_runs_through_sleep(
    system: str, clock: SleepCountingClock
) -> None:
    readings = _Readings()
    stopwatch = MonotonicStopwatch(system, readings)

    reading = stopwatch.seconds()

    assert reading == _READINGS[clock]
    assert readings.read == [clock]


def test_without_a_system_the_stopwatch_reads_this_computer_s_counter(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(platform, "system", lambda: "Darwin")
    readings = _Readings()

    MonotonicStopwatch(read=readings).seconds()

    assert readings.read == [SleepCountingClock.CLOCK_MONOTONIC]


# Each case writes the counter's name as a literal of its own, apart from the enumeration's value.
# A wrong value, such as Linux's CLOCK_MONOTONIC_RAW that stops during sleep, then fails here
# (D-371). Linux defines both names, so neither case skips in the pull-request checks.
@pytest.mark.parametrize(
    ("clock", "name"),
    [
        (SleepCountingClock.CLOCK_BOOTTIME, "CLOCK_BOOTTIME"),
        (SleepCountingClock.CLOCK_MONOTONIC, "CLOCK_MONOTONIC"),
    ],
)
def test_clock_gettime_is_asked_for_the_counter_that_counts_sleep(
    clock: SleepCountingClock, name: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    clock_id = getattr(time, name, None)
    if clock_id is None:
        pytest.skip(f"this system's time module has no {name}")
    asked: list[int] = []

    def clock_gettime(identifier: int) -> float:
        asked.append(identifier)
        return 12.5

    monkeypatch.setattr(time, "clock_gettime", clock_gettime)

    reading = read_clock(clock)

    assert reading == 12.5
    assert asked == [clock_id]


def test_python_s_own_counter_is_read_through_time_monotonic(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(time, "monotonic", lambda: 3.25)

    reading = read_clock(SleepCountingClock.TIME_MONOTONIC)

    assert reading == 3.25


def test_this_computer_s_stopwatch_never_goes_back() -> None:
    stopwatch = MonotonicStopwatch()

    first = stopwatch.seconds()

    assert stopwatch.seconds() >= first


@pytest.mark.skipif(sys.platform != "win32", reason="only Windows reads GetTickCount64")
def test_windows_python_reads_the_tick_count_that_counts_sleep() -> None:
    # Python 3.13 moves time.monotonic to QueryPerformanceCounter. This test then fails, so
    # that a person checks whether the new counter still counts sleep before PACHA upgrades.
    implementation = time.get_clock_info("monotonic").implementation

    assert implementation == "GetTickCount64()"


def test_windows_refuses_a_counter_of_clock_gettime_instead_of_reading_another(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Windows's time module lacks clock_gettime, and SLEEP_COUNTING_CLOCKS gives Windows
    # time.monotonic. A reader asked for Linux's counter there fails at once, so a wrong row of
    # that table shows as an error and never as a reading of another counter (D-371).
    monkeypatch.setattr(sys, "platform", "win32")

    with pytest.raises(AttributeError, match="CLOCK_BOOTTIME"):
        read_clock(SleepCountingClock.CLOCK_BOOTTIME)
