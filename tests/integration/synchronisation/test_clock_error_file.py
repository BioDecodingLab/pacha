"""The error of the computer's clock outlives a restart in the module's own SQLite file (D-371).

Each check keeps the error in Synchronisation and membership's file (D-1057), and the contract
tests hold that file's store and its fake to the same promises. A clock made over the same file
after a restart without a connection adds that error to the computer's clock and marks the time
estimated, until a check gives a checked time again.
"""

import datetime as dt
from collections.abc import Iterator
from pathlib import Path

import pytest

from pacha.shared_kernel.files import OwnFile
from pacha.shared_kernel.services import MarkedTime, TimeMark
from pacha.synchronisation.adapters.clock import (
    KeptClockError,
    KeptEpisodeStart,
    StoreClock,
    TimeSources,
)
from pacha.synchronisation.clock_rule import ClockEpisodes, EpisodeStart
from pacha.synchronisation.ports import ClockErrorStore
from pacha.synchronisation.tables import open_own_file
from tests.support.clock import START
from tests.support.clock_episodes import FakeEpisodeStart
from tests.support.synchronisation import (
    FakeClockErrors,
    FakeComputerClock,
    FakeServerTime,
    FakeStopwatch,
)

# An invented computer clock that runs 7 minutes and 30.25 seconds ahead of the trusted time.
_ERROR = dt.timedelta(minutes=-7, seconds=-30.25)
_AHEAD = START - _ERROR


class _CommandError(Exception):
    """An invented failure of a command after it read the time."""


def _store_clock(source: FakeServerTime, computer: FakeComputerClock, own: OwnFile) -> StoreClock:
    # The running core keeps each error through the episodes, and both stores share one row.
    errors = ClockEpisodes(KeptClockError(own), KeptEpisodeStart(own))
    return StoreClock(TimeSources((source,)), FakeStopwatch(), computer, errors)


def _read_then_fail(clock: StoreClock, own: OwnFile) -> None:
    # A people command reads the time inside its transaction of the module's file and may then
    # fail, which rolls the whole transaction back.
    with own.transaction():
        clock.now()
        raise _CommandError


@pytest.fixture(params=["fake", "file"])
def clock_errors(request: pytest.FixtureRequest, tmp_path: Path) -> Iterator[ClockErrorStore]:
    if request.param == "fake":
        yield FakeClockErrors()
        return
    with open_own_file(tmp_path) as own:
        yield KeptClockError(own)


def test_nothing_is_kept_before_the_first_check(clock_errors: ClockErrorStore) -> None:
    assert clock_errors.last() is None


def test_the_store_gives_the_error_that_a_check_kept(clock_errors: ClockErrorStore) -> None:
    clock_errors.keep(_ERROR, START)

    assert clock_errors.last() == _ERROR


def test_the_next_check_replaces_the_kept_error(clock_errors: ClockErrorStore) -> None:
    clock_errors.keep(dt.timedelta(seconds=2), START)

    clock_errors.keep(_ERROR, START + dt.timedelta(minutes=5))

    assert clock_errors.last() == _ERROR


@pytest.fixture(params=["fake", "file"])
def episode_start(request: pytest.FixtureRequest, tmp_path: Path) -> Iterator[EpisodeStart]:
    if request.param == "fake":
        yield FakeEpisodeStart()
        return
    with open_own_file(tmp_path) as own:
        # A check keeps its error before the start of an episode, and both share one row.
        KeptClockError(own).keep(_ERROR, START)
        yield KeptEpisodeStart(own)


def test_no_episode_is_open_before_a_check_opens_one(episode_start: EpisodeStart) -> None:
    assert episode_start.last() is None


def test_the_store_gives_the_start_until_a_check_ends_the_episode(
    episode_start: EpisodeStart,
) -> None:
    episode_start.keep(START)
    opened = episode_start.last()

    episode_start.keep(None)

    assert (opened, episode_start.last()) == (START, None)


def test_the_start_of_an_episode_outlives_a_restart_and_the_next_check(tmp_path: Path) -> None:
    with open_own_file(tmp_path) as own:
        KeptClockError(own).keep(_ERROR, START)
        KeptEpisodeStart(own).keep(START)

    with open_own_file(tmp_path) as own:
        KeptClockError(own).keep(_ERROR, START + dt.timedelta(minutes=5))
        kept = KeptEpisodeStart(own).last()

    # The clock is still off at the next check, so the episode keeps its first check (E19.2).
    assert kept == START


def test_the_file_keeps_one_row_for_the_error(tmp_path: Path) -> None:
    with open_own_file(tmp_path) as own:
        errors = KeptClockError(own)
        errors.keep(dt.timedelta(seconds=2), START)

        errors.keep(_ERROR, START + dt.timedelta(minutes=5))

        rows = own.connection.execute("SELECT error, measured_at FROM clock_error").fetchall()
        assert len(rows) == 1


def test_a_restart_without_a_connection_gives_an_estimated_time(tmp_path: Path) -> None:
    computer = FakeComputerClock(_AHEAD)
    source = FakeServerTime(START)
    with open_own_file(tmp_path) as own:
        _store_clock(source, computer, own).check()
    source.stated = None
    computer.shown = _AHEAD + dt.timedelta(hours=9)

    with open_own_file(tmp_path) as own:
        estimated = _store_clock(source, computer, own).marked_now()

    assert estimated == MarkedTime(START + dt.timedelta(hours=9), TimeMark.ESTIMATED)


def test_a_later_check_gives_a_checked_time_again(tmp_path: Path) -> None:
    computer = FakeComputerClock(_AHEAD)
    source = FakeServerTime(START)
    with open_own_file(tmp_path) as own:
        _store_clock(source, computer, own).check()
    with open_own_file(tmp_path) as own:
        source.stated = None
        after = _store_clock(source, computer, own)
        assert after.marked_now().mark is TimeMark.ESTIMATED
        source.stated = START + dt.timedelta(hours=1)

        checked = after.check()

        assert checked == MarkedTime(START + dt.timedelta(hours=1), TimeMark.CHECKED)
        assert after.marked_now() == checked


def test_the_first_reading_inside_a_transaction_of_the_file_keeps_the_error(
    tmp_path: Path,
) -> None:
    with open_own_file(tmp_path) as own:
        clock = _store_clock(FakeServerTime(START), FakeComputerClock(_AHEAD), own)
        with own.transaction():
            first = clock.now()
    with open_own_file(tmp_path) as own:
        kept, off_since = KeptClockError(own).last(), KeptEpisodeStart(own).last()

    assert first == START
    # The clock is more than two minutes off, so the check also opens an episode (D-602).
    assert (kept, off_since) == (_ERROR, START)


def test_a_transaction_that_rolls_back_drops_the_error_but_keeps_the_checked_time(
    tmp_path: Path,
) -> None:
    with open_own_file(tmp_path) as own:
        clock = _store_clock(FakeServerTime(START), FakeComputerClock(_AHEAD), own)

        with pytest.raises(_CommandError):
            _read_then_fail(clock, own)

        kept = KeptClockError(own).last()
        later = clock.marked_now()
    assert kept is None
    assert later == MarkedTime(START, TimeMark.CHECKED)
