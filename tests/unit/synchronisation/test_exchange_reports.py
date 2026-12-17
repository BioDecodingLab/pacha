"""Unit tests of the rules that shape the results of the exchange queries of UC-10."""

import datetime as dt

import pytest

from pacha.shared_kernel.enumerations import ExchangeOutcome as ShownOutcome
from pacha.synchronisation.exchange_reports import offline_for, reminder_due, shown_outcome
from pacha.synchronisation.exchange_store import ExchangeOutcome

_TEN: dt.datetime = dt.datetime(2030, 1, 7, 10, 0, tzinfo=dt.UTC)


@pytest.mark.parametrize(
    ("logged", "shown"),
    [
        (ExchangeOutcome.COMPLETED, ShownOutcome.SUCCEEDED),
        (ExchangeOutcome.UNREACHABLE, ShownOutcome.NOT_CONNECTED),
        (ExchangeOutcome.STOPPED, ShownOutcome.STOPPED_HALFWAY),
        (ExchangeOutcome.REFUSED, ShownOutcome.STORE_REFUSED),
        (ExchangeOutcome.FULL, ShownOutcome.STORE_FULL),
    ],
)
def test_each_logged_outcome_shows_in_the_words_of_the_status(
    logged: ExchangeOutcome, shown: ShownOutcome
) -> None:
    assert shown_outcome(logged) is shown


def test_a_computer_that_never_reached_the_store_counts_no_time_offline() -> None:
    assert offline_for(_TEN, None) == dt.timedelta(0)


def test_the_time_offline_counts_from_the_end_of_the_last_exchange_that_reached_the_store() -> None:
    assert offline_for(_TEN, _TEN - dt.timedelta(minutes=70)) == dt.timedelta(minutes=70)


def test_the_reminder_is_due_from_one_hour_offline() -> None:
    offline = [dt.timedelta(minutes=59, seconds=59), dt.timedelta(hours=1), dt.timedelta(hours=2)]

    assert [reminder_due(time) for time in offline] == [False, True, True]
