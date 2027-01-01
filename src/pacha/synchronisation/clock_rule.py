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
from typing import Final, Protocol

from pacha.shared_kernel.enumerations import NoticeKind
from pacha.shared_kernel.identifiers import PersonId
from pacha.synchronisation.ports import ClockErrorStore, TimeCheck, TimeSourceError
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


class EpisodeStart(Protocol):
    """Keeps when the current episode of a clock that is off began, across restarts (D-1057)."""

    def keep(self, off_since: dt.datetime | None) -> None:
        """Keep the start of an episode, or that no episode is open.

        Args:
            off_since: The trusted time of the check that opened the episode; None ends it.
        """

    def last(self) -> dt.datetime | None:
        """Give the start of the open episode, or None while the clock is right."""


class ClockEpisodes(ClockErrorStore):
    """Keeps the clock's error and the start of the episode in which the clock is off.

    Every check of the time keeps its error here, so the episode follows every check: when PACHA
    opens and at every synchronisation (D-371). The start outlives a restart, since only a check
    that finds the clock right ends an episode.
    """

    def __init__(self, kept: ClockErrorStore, start: EpisodeStart) -> None:
        """Keep the error in another store and follow the episodes beside it.

        Args:
            kept: The store that keeps the error across restarts.
            start: The store that keeps the start of the open episode across restarts.
        """
        self._kept = kept
        self._start = start

    @property
    def off_since(self) -> dt.datetime | None:
        """The check that opened the current episode; None while the clock is right."""
        return self._start.last()

    def keep(self, error: dt.timedelta, measured_at: dt.datetime) -> None:
        """Keep the error that a check measured, and open or end the episode.

        Args:
            error: How far the trusted time lies ahead of the computer's clock.
            measured_at: The trusted time of the check, in UTC.
        """
        self._kept.keep(error, measured_at)
        began = self._start.last()
        if clock_is_off(error):
            if began is None:
                self._start.keep(measured_at)
        elif began is not None:
            self._start.keep(None)

    def last(self) -> dt.timedelta | None:
        """Give the error that the last check kept, or None when no check ever gave a time."""
        return self._kept.last()


class ClockErrorCheck(Protocol):
    """Checks the time against the cloud's and gives the error of the computer's clock."""

    def measure(self) -> MeasuredError | None:
        """Ask the sources of the time and measure the computer's clock against them (D-371).

        Returns:
            What the check found, or None when no source gave a time, so that nothing was
            measured.
        """


class CheckedClockError(ClockErrorCheck):
    """Measures the error through the trusted clock's own check (``adapters.clock.StoreClock``)."""

    def __init__(self, time: TimeCheck, episodes: ClockEpisodes) -> None:
        """Join the check of the time with the store of the error that the check keeps.

        Args:
            time: The check, which keeps the error that it measures in ``episodes``.
            episodes: Where the check keeps the error, beside the episode it opens or ends.
        """
        self._time = time
        self._episodes = episodes

    def measure(self) -> MeasuredError | None:
        """Check the time now and give the error that the check kept.

        Returns:
            The error with its episode, or None when no source gave a time. A source that
            fails leaves the error of an earlier check kept, which this check did not measure.
        """
        try:
            self._time.check()
        except TimeSourceError:
            return None
        error = self._episodes.last()
        if error is None:
            return None
        return MeasuredError(error, self._episodes.off_since)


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


class ClockReminder:
    """Checks the time and reminds this computer's person when her clock is off (UC-10 E19.2).

    The check comes before the records of an exchange or a start are applied, and the reminder
    after them. A record that arrives late makes the shell clear its notices and list them again
    from the records alone, which would take away a reminder told before it (C52 of D-1079).
    """

    def __init__(self, clock: ClockErrorCheck, notices: StoreNotices) -> None:
        """Join the check of the computer's clock with the notices to its person.

        Args:
            clock: The check of the computer's clock against the trusted time.
            notices: The notices to this computer's person (D-1059).
        """
        self._clock = clock
        self._notice = ClockOffNotice(notices)
        self._measured: MeasuredError | None = None

    def check(self) -> None:
        """Check the time now, as PACHA does when it opens and at every synchronisation (D-371).

        A computer that no source answers goes on: its stopwatch carries the last check, and the
        notaries' stamps fix when each file arrives.
        """
        self._measured = self._clock.measure()

    def tell(self, person: PersonId) -> None:
        """Remind the person of the clock that the last check found off.

        A check that no source answered measured nothing, so nothing is told.

        Args:
            person: This computer's person.
        """
        if self._measured is not None:
            self._notice.tell(person, self._measured)


def clock_reminder(
    clock_error: ClockErrorCheck | None, notices: StoreNotices | None
) -> ClockReminder | None:
    """Give the check of the time that reminds this computer's person of a clock that is off.

    Args:
        clock_error: The check of the computer's clock; None for a core that measures no clock.
        notices: The Desktop shell's notices to this computer's person; None lists none.

    Returns:
        The reminder, or None for a core that measures no clock or lists no notice.
    """
    if clock_error is None or notices is None:
        return None
    return ClockReminder(clock_error, notices)
