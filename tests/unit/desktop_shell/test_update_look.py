"""When PACHA looks for a new version: at its opening, then once a day by the trusted clock."""

import datetime as dt
import functools
from collections.abc import Callable

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.desktop_shell.update_look import DAY, UpdateLook
from tests.support.clock import FakeClock


def _timer(clock: FakeClock) -> tuple[Callable[[], bool], list[dt.datetime]]:
    looked: list[dt.datetime] = []
    timer = UpdateLook(clock)
    return functools.partial(timer.tick, lambda: looked.append(clock.now())), looked


def test_the_first_tick_looks_because_pacha_has_just_opened() -> None:
    clock = FakeClock()
    tick, looked = _timer(clock)

    assert tick()

    assert looked == [clock.now()]


@pytest.mark.parametrize(
    ("elapsed", "looks"),
    [
        (dt.timedelta(0), False),
        (dt.timedelta(minutes=5), False),
        (DAY - dt.timedelta(seconds=1), False),
        (DAY, True),
        (DAY + dt.timedelta(seconds=1), True),
        (3 * DAY, True),
    ],
    ids=[
        "same instant",
        "five minutes",
        "a second short of a day",
        "a day",
        "a day and a second",
        "three days",
    ],
)
def test_a_later_tick_looks_only_once_a_whole_day_has_passed(
    elapsed: dt.timedelta, *, looks: bool
) -> None:
    clock = FakeClock()
    tick, _ = _timer(clock)
    tick()
    clock.advance(elapsed)

    assert tick() is looks


def test_the_day_counts_from_the_last_look_and_not_from_the_last_tick() -> None:
    clock = FakeClock()
    tick, looked = _timer(clock)
    tick()
    for _ in range(3):
        clock.advance(dt.timedelta(hours=8))
        tick()

    assert len(looked) == 2
    assert looked[1] - looked[0] == dt.timedelta(hours=24)


def test_a_look_that_fails_still_counts_so_the_next_tick_does_not_look_again() -> None:
    clock = FakeClock()
    attempts: list[int] = []

    def silent() -> None:
        attempts.append(1)
        message = "the cloud store answers nothing"
        raise ConnectionError(message)

    timer = UpdateLook(clock)
    with pytest.raises(ConnectionError):
        timer.tick(silent)
    clock.advance(dt.timedelta(hours=1))

    assert not timer.tick(silent)
    assert attempts == [1]


@given(gaps=st.lists(st.integers(min_value=0, max_value=200_000), max_size=40))
def test_a_look_follows_exactly_the_ticks_that_come_a_day_after_the_last_look(
    gaps: list[int],
) -> None:
    clock = FakeClock()
    tick, looked = _timer(clock)

    results = []
    for gap in gaps:
        clock.advance(dt.timedelta(seconds=gap))
        results.append(tick())

    expected: list[bool] = []
    last: dt.datetime | None = None
    now = FakeClock().now()
    for gap in gaps:
        now += dt.timedelta(seconds=gap)
        due = last is None or now - last >= DAY
        expected.append(due)
        last = now if due else last
    assert results == expected
    assert len(looked) == sum(expected)
