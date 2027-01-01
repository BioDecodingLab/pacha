"""A fake of the trusted clock, so that each test sets the time it needs.

No computer's clock decides anything in PACHA (D-371), so the core reads the time through the
``TrustedClock`` protocol. A test plugs in this fake, which moves only when the test moves it,
and never waits on the real time (D-1119; Full Stack Testing, Ch. 3).
"""

import datetime as dt
from typing import Final

from pacha.shared_kernel.services import MarkedTime, TimeMark, TrustedClock
from pacha.synchronisation.asked_ahead import TimeReading

# An invented instant, far from today, so that no rule can pass by matching the real date.
START: Final = dt.datetime(2030, 1, 7, 9, 30, tzinfo=dt.UTC)


class FakeClock(TrustedClock):
    """A trusted clock that stays still until the test advances it.

    Only the constructor and ``advance`` move the instant, so a test cannot set a naive or an
    earlier instant that those two refuse. The mark stays checked unless the test sets another,
    as a test of an answer written offline does (D-371, UC-02 E12).

    Attributes:
        mark: The mark that ``marked_now`` gives with the instant.
        checks: How many times PACHA asked the sources of the time again.
    """

    def __init__(self, start: dt.datetime = START, mark: TimeMark = TimeMark.CHECKED) -> None:
        """Start the clock at an instant.

        Args:
            start: The first instant that ``now`` returns; it must carry a time zone.
            mark: The mark of every time that the clock gives.

        Raises:
            ValueError: When the instant has no time zone.
        """
        self._current = _in_utc(start)
        self.mark = mark
        self.checks = 0

    @property
    def current(self) -> dt.datetime:
        """The instant that ``now`` returns, always in UTC."""
        return self._current

    def now(self) -> dt.datetime:
        """Give the instant that the test set.

        Returns:
            The current instant, in UTC.
        """
        return self._current

    def marked_now(self) -> MarkedTime:
        """Give the instant that the test set, with the mark that the test set.

        Returns:
            The current instant, in UTC, and its mark.
        """
        return MarkedTime(self._current, self.mark)

    def check(self) -> MarkedTime:
        """Check the time, as PACHA does when it opens and at every synchronisation.

        Returns:
            The current instant and its mark, which a check of the fake leaves as they are.
        """
        return self.keep(self.read())

    def read(self) -> TimeReading:
        """Count a question to the sources of the time.

        Returns:
            The current instant and its mark, as a stopwatch at zero carries them.
        """
        self.checks += 1
        return TimeReading(self._current, self.mark)

    def keep(self, reading: TimeReading) -> MarkedTime:
        """Take a reading, which a fake that only the test moves has already.

        Args:
            reading: What ``read`` gave.

        Returns:
            The current instant and its mark, which a check of the fake leaves as they are.
        """
        del reading
        return self.marked_now()

    def advance(self, step: dt.timedelta) -> dt.datetime:
        """Move the clock forward.

        Args:
            step: How far to move; zero leaves the clock where it is.

        Returns:
            The new instant.

        Raises:
            ValueError: When the step is negative, since the notaries' time never goes back.
        """
        if step < dt.timedelta(0):
            message = f"the trusted clock never goes back, so a step of {step} is refused"
            raise ValueError(message)
        self._current += step
        return self._current


def _in_utc(instant: dt.datetime) -> dt.datetime:
    # A naive instant would compare with an aware one only by raising, so the fake refuses it
    # where the test creates it, rather than inside the code under test.
    if instant.tzinfo is None or instant.utcoffset() is None:
        message = f"the trusted clock needs an instant with a time zone, not {instant!r}"
        raise ValueError(message)
    return instant.astimezone(dt.UTC)
