"""The question to the cloud store and to the sources of the time, asked before an exchange starts.

An exchange runs on the core's one thread, which also serves the window. A silent cloud store takes
rclone minutes to give up, and a silent source of the time holds its question too. The local API
therefore asks both on threads apart and hands the exchange what they said:

- ``StoreQuestion`` asks. It writes no file of PACHA, so any thread may run it.
- ``TimeCheckInHalves`` parts a check of the time into the wait for the sources and the writing of
  what they stated, ``TimeReading``.
- ``AskedAhead`` is what the two said, and ``AnswersAtHand`` holds it while the exchange runs.
- ``HandedTime`` is the check of the time that the exchange calls, which then keeps the reading at
  hand and asks nobody (D-371).

An exchange that nobody hands an answer asks for itself, such as the first exchange of a sign-up.
"""

import datetime as dt
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Protocol

from pacha.shared_kernel.services import MarkedTime, TimeMark
from pacha.synchronisation.ports import CloudStore, TimeCheck, TimeSourceError
from pacha.synchronisation.shared_folder_watch import FolderAnswer, WatchedFolder, ask_for_folder


@dataclass(frozen=True, slots=True)
class TimeReading:
    """The last time that the sources stated, as the time at the stopwatch's zero.

    Attributes:
        origin: The time at which the stopwatch started, in UTC.
        mark: How far PACHA trusts the sources that stated it.
    """

    origin: dt.datetime
    mark: TimeMark

    def at(self, seconds: float) -> MarkedTime:
        """Give the time at a reading of the stopwatch, with the mark of its source.

        Args:
            seconds: The stopwatch's reading.

        Returns:
            The reading's time and its mark.
        """
        return MarkedTime(self.origin + dt.timedelta(seconds=seconds), self.mark)


class TimeCheckInHalves(TimeCheck, Protocol):
    """A check of the time whose wait and whose writing may run on different threads.

    A source may stay silent while the window waits for the core's thread. ``read`` therefore waits
    for the sources on any thread, and ``keep`` writes the module's file on the core's thread
    (D-371, D-1057).
    """

    def read(self) -> TimeReading:
        """Ask the sources of the time and write nothing, so any thread may wait for them.

        Raises:
            TimeSourceError: When no source gave a time that PACHA trusts.
        """

    def keep(self, reading: TimeReading) -> MarkedTime:
        """Keep a reading as the trusted time, on the core's thread.

        Args:
            reading: What ``read`` gave.

        Returns:
            The time now, by that reading.
        """


@dataclass(frozen=True, slots=True)
class AskedAhead:
    """What the cloud store and the sources of the time said before an exchange.

    Attributes:
        folder: What the storage said about the shared folder; None when nobody asked it, so the
            exchange asks for itself.
        time: The reading of the sources; None when none gave a time in the wait, so the
            exchange runs without a fresh time.
    """

    folder: FolderAnswer | None
    time: TimeReading | None


@dataclass(frozen=True, slots=True)
class StoreQuestion:
    """Asks the storage for the shared folder and the sources for the time, on any thread.

    Attributes:
        folder: The shared folder, which the core's thread named.
        cloud: The cloud store's files.
        time: The sources of the time.
    """

    folder: WatchedFolder
    cloud: CloudStore
    time: TimeCheckInHalves

    def ask_store(self) -> FolderAnswer:
        """Ask the storage for the shared folder.

        Returns:
            What the storage said about the folder.
        """
        return ask_for_folder(self.cloud, self.folder)

    def read_time(self) -> TimeReading | None:
        """Ask the sources for the time.

        Returns:
            The reading, or None when no source gave a time that PACHA trusts.
        """
        try:
            return self.time.read()
        except TimeSourceError:
            return None


class AnswersAtHand:
    """Holds what was asked ahead, for the one exchange that runs inside ``handing``.

    The core's thread runs one exchange at a time and alone calls this class, so an exchange never
    reads the answers of another.
    """

    def __init__(self) -> None:
        """Start with nothing at hand, so an exchange asks for itself."""
        self._asked: AskedAhead | None = None

    @property
    def asked(self) -> AskedAhead | None:
        """What was asked ahead of the exchange that runs; None when nobody asked."""
        return self._asked

    @property
    def folder(self) -> FolderAnswer | None:
        """The storage's answer at hand; None lets the exchange ask for itself."""
        return None if self._asked is None else self._asked.folder

    @contextmanager
    def handing(self, asked: AskedAhead) -> Iterator[None]:
        """Hand the answers to the exchange that the block runs, and take them away after it.

        Args:
            asked: What the storage and the sources of the time said.
        """
        self._asked = asked
        try:
            yield
        finally:
            self._asked = None


class HandedTime(TimeCheckInHalves):
    """Checks the time by the reading at hand, and asks the sources when nobody asked ahead.

    The exchange and the witness of files check the time through this class. During an exchange
    that someone asked ahead for, neither ever waits for a source on the core's thread (D-371).
    """

    def __init__(self, time: TimeCheckInHalves, at_hand: AnswersAtHand) -> None:
        """Join the clock's own check with the answers at hand.

        Args:
            time: The trusted clock's check, which asks the sources and keeps a reading.
            at_hand: What was asked ahead of the exchange that runs.
        """
        self._time = time
        self._at_hand = at_hand

    def check(self) -> MarkedTime:
        """Keep the reading at hand, or ask the sources when nobody asked ahead.

        Returns:
            The time now.

        Raises:
            TimeSourceError: When no source gave a time, here or ahead of the exchange; the last
                time stays.
        """
        asked = self._at_hand.asked
        if asked is None:
            return self._time.check()
        if asked.time is None:
            message = "no source of the time answered before the exchange started"
            raise TimeSourceError(message)
        return self._time.keep(asked.time)

    def read(self) -> TimeReading:
        """Ask the sources of the time, on any thread.

        Returns:
            What the sources stated.
        """
        return self._time.read()

    def keep(self, reading: TimeReading) -> MarkedTime:
        """Keep a reading as the trusted time, on the core's thread.

        Args:
            reading: What ``read`` gave.

        Returns:
            The time now, by that reading.
        """
        return self._time.keep(reading)
