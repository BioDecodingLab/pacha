"""When the computer's clock counts as off, and the one notice of each episode (D-602).

The trusted clock measures the error of the computer's clock at each check of the time
(``adapters.clock.StoreClock``, D-371). This rule decides what that error means, apart from the
adapter that measures it (C15 of D-1066). A coordinator's computer whose clock is off witnesses no
file (``witnesses``, D-602), and PACHA tells its person how far off the clock is (UC-10 E19). An
episode of a clock that is off opens at the first check that finds it more than two minutes off
and ends at the next check that finds it within two minutes. Each episode gives one ClockOff
notice, whichever part tells it, since its start names it.
"""

import datetime as dt
from dataclasses import dataclass
from typing import Final

from pacha.shared_kernel.enumerations import NoticeKind
from pacha.shared_kernel.identifiers import PersonId
from pacha.synchronisation.ports import ClockErrorStore
from pacha.synchronisation.room_ports import StoreNotices

CLOCK_TOLERANCE: Final = dt.timedelta(minutes=2)
"""The largest error, ahead or behind, that leaves the computer's clock right (D-602)."""


def clock_is_off(error: dt.timedelta) -> bool:
    """Tell whether the computer's clock lies more than two minutes from the trusted time.

    For example, an error of 2 minutes leaves the clock right, and 2 minutes and 1 second does not.

    Args:
        error: How far the trusted time lies ahead of the computer's clock; negative when the
            computer's clock runs ahead.

    Returns:
        True when the clock is off.
    """
    return abs(error) > CLOCK_TOLERANCE


@dataclass(frozen=True, slots=True)
class MeasuredError:
    """What one check of the time found about the computer's clock.

    Attributes:
        error: How far the trusted time lies ahead of the computer's clock.
        off_since: The check that opened the episode in which the clock is off; None while the
            clock is right.
    """

    error: dt.timedelta
    off_since: dt.datetime | None


class ClockEpisodes(ClockErrorStore):
    """Keeps the clock's error and the start of the episode in which the clock is off.

    Every check of the time keeps its error here, so the episode follows every check: when PACHA
    opens, every hour and at every synchronisation (D-371). The start lives in memory, so a
    restart while the clock stays off opens a new episode at its first check.
    """

    def __init__(self, kept: ClockErrorStore) -> None:
        """Keep the error in another store and follow the episodes beside it.

        Args:
            kept: The store that keeps the error across restarts.
        """
        self._kept = kept
        self._off_since: dt.datetime | None = None

    @property
    def off_since(self) -> dt.datetime | None:
        """The check that opened the current episode; None while the clock is right."""
        return self._off_since

    def keep(self, error: dt.timedelta, measured_at: dt.datetime) -> None:
        """Keep the error that a check measured, and open or end the episode.

        Args:
            error: How far the trusted time lies ahead of the computer's clock.
            measured_at: The trusted time of the check, in UTC.
        """
        if not clock_is_off(error):
            self._off_since = None
        elif self._off_since is None:
            self._off_since = measured_at
        self._kept.keep(error, measured_at)

    def last(self) -> dt.timedelta | None:
        """Give the error that the last check kept, or None when no check ever gave a time."""
        return self._kept.last()


class ClockOffNotice:
    """Tells a person once per episode that the computer's clock is off (UC-10 E19.2, D-602)."""

    def __init__(self, notices: StoreNotices) -> None:
        """Hand the notice to the Desktop shell's notices (D-1059).

        Args:
            notices: The notices to this computer's person.
        """
        self._notices = notices

    def tell(self, person: PersonId, measured: MeasuredError) -> None:
        """Tell the person of the episode in which the clock is off; a right clock tells nothing.

        The text gives the error in whole seconds, with its sign: positive when the computer's
        clock runs behind. For example, a clock 2 minutes and 1 second behind gives «121».

        Args:
            person: This computer's person.
            measured: What the last check found.
        """
        if measured.off_since is None:
            return
        seconds = str(round(measured.error.total_seconds()))
        occasion = f"clock off from {measured.off_since.isoformat()}"
        self._notices.tell(person, NoticeKind.CLOCK_OFF, seconds, occasion)
