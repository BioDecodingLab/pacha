"""Fakes of the check of a computer's clock and of the episodes in which it is off (D-371).

A test sets the error that each check measures, and the module's own ``ClockEpisodes`` opens and
ends the episodes, so the tests of the witnesses and of the reminder follow the one rule of
``clock_rule`` (D-602, UC-10 E19.2).
"""

import datetime as dt
from dataclasses import dataclass, field

from pacha.shared_kernel.services import TrustedClock
from pacha.synchronisation.clock_rule import (
    ClockEpisodes,
    ClockErrorCheck,
    EpisodeStart,
    MeasuredError,
)
from tests.support.clock import START
from tests.support.synchronisation import FakeClockErrors


@dataclass
class FakeEpisodeStart(EpisodeStart):
    """Keeps the start of the episode of a clock that is off in memory.

    Attributes:
        kept: The start of the open episode, or None while the clock is right.
    """

    kept: dt.datetime | None = None

    def keep(self, off_since: dt.datetime | None) -> None:
        """Replace the kept start.

        Args:
            off_since: The time of the check that opened the episode; None ends it.
        """
        self.kept = off_since

    def last(self) -> dt.datetime | None:
        """Give the kept start.

        Returns:
            The start, or None while no episode is open.
        """
        return self.kept


@dataclass
class SetClockError(ClockErrorCheck):
    """Gives the error of the computer's clock that a test sets, or no time at all.

    Each check keeps the error through the module's own episodes (``ClockEpisodes``), so a test
    sees one episode open and end as on a real computer.

    Attributes:
        error: The error that each check measures; None when no source answers.
        clock: The clock that dates each check, which names its episode.
    """

    error: dt.timedelta | None = dt.timedelta(0)
    clock: TrustedClock | None = None
    episodes: ClockEpisodes = field(
        default_factory=lambda: ClockEpisodes(FakeClockErrors(), FakeEpisodeStart())
    )

    def measure(self) -> MeasuredError | None:
        """Keep the error that the test set, as a check would.

        Returns:
            The error with its episode, or None.
        """
        if self.error is None:
            return None
        self.episodes.keep(self.error, START if self.clock is None else self.clock.now())
        return MeasuredError(self.error, self.episodes.off_since)
