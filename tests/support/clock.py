"""A fake of the trusted clock, so that each test sets the time it needs.

No computer's clock decides anything in PACHA (D-371), so the core reads the time through the
``TrustedClock`` protocol. A test plugs in this fake, which moves only when the test moves it,
and never waits on the real time (D-1119; Full Stack Testing, Ch. 3).
"""

import datetime as dt
from typing import Final

from pacha.shared_kernel.services import TrustedClock

# An invented instant, far from today, so that no rule can pass by matching the real date.
START: Final = dt.datetime(2030, 1, 7, 9, 30, tzinfo=dt.UTC)


class FakeClock(TrustedClock):
    """A trusted clock that stays still until the test advances it.

    Only the constructor and ``advance`` move the instant, so a test cannot set a naive or an
    earlier instant that those two refuse.
    """

    def __init__(self, start: dt.datetime = START) -> None:
        """Start the clock at an instant.

        Args:
            start: The first instant that ``now`` returns; it must carry a time zone.

        Raises:
            ValueError: When the instant has no time zone.
        """
        self._current = _in_utc(start)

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
