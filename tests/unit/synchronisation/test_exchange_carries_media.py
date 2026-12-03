"""Unit tests of when an exchange goes on to upload the card files that wait (UC-10 V3, D-583)."""

import pytest

from pacha.shared_kernel.enumerations import SynchronisationScope
from pacha.synchronisation.exchange_sources import carries_media
from pacha.synchronisation.exchange_store import ExchangeOutcome


def test_an_exchange_of_records_and_media_that_completed_uploads_the_media() -> None:
    assert carries_media(SynchronisationScope.RECORDS_AND_MEDIA, ExchangeOutcome.COMPLETED)


@pytest.mark.parametrize("outcome", [*ExchangeOutcome, None])
def test_an_exchange_of_records_only_leaves_the_media_for_later(
    outcome: ExchangeOutcome | None,
) -> None:
    assert not carries_media(SynchronisationScope.RECORDS_ONLY, outcome)


@pytest.mark.parametrize(
    "outcome",
    [None, *(outcome for outcome in ExchangeOutcome if outcome is not ExchangeOutcome.COMPLETED)],
)
def test_an_exchange_that_did_not_complete_uploads_nothing(outcome: ExchangeOutcome | None) -> None:
    assert not carries_media(SynchronisationScope.RECORDS_AND_MEDIA, outcome)
