"""Unit tests of the answers that one exchange reads, asked before it on threads apart (D-371)."""

from typing import Final

import pytest

from pacha.synchronisation.asked_ahead import (
    AnswersAtHand,
    AskedAhead,
    StoreQuestion,
    TimeReading,
)
from pacha.synchronisation.ports import TimeSourceError
from pacha.synchronisation.shared_folder_watch import FolderAnswer, FolderListed, WatchedFolder
from tests.support.clock import FakeClock
from tests.support.synchronisation import FakeCloudStore

_FOLDER: Final = WatchedFolder("shared", None)


class _SilentSources(FakeClock):
    """A clock whose sources of the time state nothing."""

    def read(self) -> TimeReading:
        """Find no source that answers."""
        message = "no source of the time answered"
        raise TimeSourceError(message)


def test_sources_of_the_time_that_state_nothing_give_no_reading_and_no_failure() -> None:
    # A computer without a connection meets this at every exchange, so no log line may call it a
    # failure of the question.
    assert StoreQuestion(_FOLDER, FakeCloudStore(), _SilentSources()).read_time() is None


def _fail(at_hand: AnswersAtHand, asked: AskedAhead) -> None:
    with at_hand.handing(asked):
        assert at_hand.asked is asked
        message = "the exchange failed"
        raise ConnectionError(message)


def test_an_exchange_that_fails_leaves_its_answers_to_no_later_exchange() -> None:
    at_hand = AnswersAtHand()
    asked = AskedAhead(FolderAnswer(_FOLDER, FolderListed()), None)

    with pytest.raises(ConnectionError):
        _fail(at_hand, asked)

    # A later exchange that nobody asked ahead for then asks the store itself.
    assert at_hand.asked is None
