"""When the computer's clock counts as off, its episodes, and the one reminder of each episode.

A clock is off when it lies more than two minutes from the trusted time, ahead or behind (D-371,
D-602). An episode opens at the first check that finds the clock off, and only a check that finds
it right ends the episode, so its person hears of it once (UC-10 E19.2). The person is invented.
"""

import datetime as dt
import uuid
from dataclasses import dataclass, field

import pytest

from pacha.shared_kernel.enumerations import NoticeKind
from pacha.shared_kernel.identifiers import PersonId
from pacha.shared_kernel.services import MarkedTime, TimeMark
from pacha.synchronisation.clock_rule import (
    CheckedClockError,
    ClockEpisodes,
    ClockReminder,
    MeasuredError,
)
from pacha.synchronisation.ports import TimeSourceError
from tests.support.clock_episodes import FakeEpisodeStart
from tests.support.synchronisation import FakeClockErrors

_OLGA = PersonId(uuid.UUID(int=1))
_NINE_FORTY: dt.datetime = dt.datetime(2030, 1, 7, 9, 40, tzinfo=dt.UTC)
_RIGHT = dt.timedelta(seconds=30)
_OFF = dt.timedelta(minutes=3)


@dataclass
class _Sources:
    """Stands for the trusted clock's check: it keeps each error in the episodes, or fails.

    Each check comes an hour after the one before, the first at 10:40.
    """

    episodes: ClockEpisodes
    errors: list[dt.timedelta | None]
    at: dt.datetime = _NINE_FORTY

    def check(self) -> MarkedTime:
        self.at += dt.timedelta(hours=1)
        error = self.errors.pop(0)
        if error is None:
            message = "no source of the time answered"
            raise TimeSourceError(message)
        self.episodes.keep(error, self.at)
        return MarkedTime(self.at, TimeMark.CHECKED)


@dataclass
class _Told:
    """The notices that the shell would list, one for each person, kind and occasion."""

    texts: dict[tuple[PersonId, NoticeKind, str], str | None] = field(default_factory=dict)

    def tell(self, person: PersonId, kind: NoticeKind, text: str | None, occasion: str) -> None:
        self.texts.setdefault((person, kind, occasion), text)

    def lists(self, person: PersonId, kind: NoticeKind, occasion: str) -> bool:
        return (person, kind, occasion) in self.texts

    def end(self, person: PersonId, kind: NoticeKind, *, spared: str) -> None:
        del person, kind, spared  # The reminder of the clock ends no notice itself.


def _episodes() -> ClockEpisodes:
    return ClockEpisodes(FakeClockErrors(), FakeEpisodeStart())


def _measured(errors: list[dt.timedelta | None]) -> list[MeasuredError | None]:
    episodes = _episodes()
    check = CheckedClockError(_Sources(episodes, list(errors)), episodes)
    return [check.measure() for _ in errors]


def _reminded(errors: list[dt.timedelta | None]) -> dict[tuple[PersonId, NoticeKind, str], str]:
    """Check the time once for each error, remind after each check, and give what was told."""
    episodes, told = _episodes(), _Told()
    reminder = ClockReminder(CheckedClockError(_Sources(episodes, list(errors)), episodes), told)
    for _ in errors:
        reminder.check()
        reminder.tell(_OLGA)
    return {notice: str(text) for notice, text in told.texts.items()}


def _notice(hour: int) -> tuple[PersonId, NoticeKind, str]:
    since = _NINE_FORTY.replace(hour=hour)
    return (_OLGA, NoticeKind.CLOCK_OFF, f"clock off from {since.isoformat()}")


def test_the_clock_check_gives_the_kept_error_and_nothing_when_no_source_answers() -> None:
    found = _measured([_OFF, None, dt.timedelta(0)])

    assert found == [
        MeasuredError(_OFF, _NINE_FORTY.replace(hour=10)),
        None,
        MeasuredError(dt.timedelta(0), None),
    ]


def test_a_check_that_kept_no_error_measures_nothing() -> None:
    @dataclass
    class _Silent:
        def check(self) -> MarkedTime:
            return MarkedTime(_NINE_FORTY, TimeMark.UNCHECKED)

    assert CheckedClockError(_Silent(), _episodes()).measure() is None


@pytest.mark.parametrize(
    ("seconds", "told"),
    [
        (119, None),
        (120, None),
        (121, "121"),
        (-119, None),
        (-120, None),
        (-121, "-121"),
    ],
)
def test_a_clock_more_than_two_minutes_off_reminds_its_person_with_the_signed_seconds(
    seconds: int, told: str | None
) -> None:
    # A positive error means that the computer's clock runs behind the trusted time.
    texts = list(_reminded([dt.timedelta(seconds=seconds)]).values())

    assert texts == ([] if told is None else [told])


def test_one_reminder_covers_one_episode_and_only_a_right_check_ends_it() -> None:
    # The checks come at 10:40, 11:40 and so on; the one at 12:40 finds no source, and the one at
    # 14:40 finds the clock right, so the second episode opens at 15:40.
    errors = [_OFF, 2 * _OFF, None, _OFF, _RIGHT, -_OFF]

    assert _reminded(errors) == {_notice(10): "180", _notice(15): "-180"}


def test_a_check_without_a_source_reminds_nobody() -> None:
    assert _reminded([None]) == {}


def test_a_check_without_a_source_after_one_that_found_the_clock_off_tells_nothing() -> None:
    # The clock was off at 10:40 and its reminder never went out, such as when the secure store
    # gave no key; the check at 11:40 measures nothing, so nothing is told then either.
    episodes, told = _episodes(), _Told()
    reminder = ClockReminder(CheckedClockError(_Sources(episodes, [_OFF, None]), episodes), told)
    reminder.check()

    reminder.check()
    reminder.tell(_OLGA)

    assert not told.texts
