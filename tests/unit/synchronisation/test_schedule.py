"""The schedule decides when an exchange runs and when it sends, apart from the exchange (D-583).

Each rule has its classes and its boundary: the clock sends from 15 minutes on, a request from one
minute on, and an urgent act, a closing and a returning connection always.
"""

import datetime as dt

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.shared_kernel.enumerations import SynchronisationTrigger
from pacha.synchronisation.schedule import ExchangePolicy, ExchangeTimer
from tests.support.clock import FakeClock

POLICY = ExchangePolicy()
MINUTE = dt.timedelta(minutes=1)
AT_ONCE = [
    SynchronisationTrigger.URGENT_ACT,
    SynchronisationTrigger.CLOSING,
    SynchronisationTrigger.CONNECTION_RETURNED,
]


@pytest.mark.parametrize(("minutes", "sends"), [(0, False), (14, False), (15, True), (16, True)])
def test_the_clock_sends_from_fifteen_minutes_after_the_last_send(
    minutes: int, *, sends: bool
) -> None:
    assert POLICY.sends(SynchronisationTrigger.CLOCK, minutes * MINUTE) is sends


@pytest.mark.parametrize(("seconds", "sends"), [(0, False), (59, False), (60, True), (61, True)])
def test_a_request_sends_from_one_minute_after_the_last_send(seconds: int, *, sends: bool) -> None:
    since = dt.timedelta(seconds=seconds)

    assert POLICY.sends(SynchronisationTrigger.REQUEST, since) is sends


@pytest.mark.parametrize("trigger", AT_ONCE)
def test_an_urgent_act_a_closing_and_a_returning_connection_send_at_once(
    trigger: SynchronisationTrigger,
) -> None:
    assert POLICY.sends(trigger, dt.timedelta(0)) is True


@pytest.mark.parametrize("trigger", list(SynchronisationTrigger))
def test_a_computer_that_never_sent_sends(trigger: SynchronisationTrigger) -> None:
    assert POLICY.sends(trigger, None) is True


@given(
    trigger=st.sampled_from(list(SynchronisationTrigger)),
    seconds=st.integers(min_value=0, max_value=10_000),
)
def test_waiting_longer_never_turns_a_send_into_a_wait(
    trigger: SynchronisationTrigger, seconds: int
) -> None:
    sooner = dt.timedelta(seconds=seconds)

    assert POLICY.sends(trigger, sooner) <= POLICY.sends(trigger, sooner + MINUTE)


def test_the_timer_starts_a_clock_exchange_every_five_minutes() -> None:
    clock = FakeClock()
    started: list[SynchronisationTrigger] = []
    timer = ExchangeTimer(clock, started.append)

    ticks = []
    for _ in range(11):
        ticks.append(timer.tick())
        clock.advance(MINUTE)

    assert ticks == [True, False, False, False, False, True, False, False, False, False, True]
    assert started == [SynchronisationTrigger.CLOCK] * 3
