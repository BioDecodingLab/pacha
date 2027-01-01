"""An exchange checks the time before its records and reminds of a clock that is off after them.

Olga's computer has a clock that is off, and its shell keeps the notices in a file of its own. The
check comes first, so the exchange logs its start by the checked time (D-371). The reminder comes
last, since a record that lands before the shell's checkpoint clears the notices (UC-10 E19.2,
C52 of D-1079). The people are invented.
"""

import datetime as dt
from pathlib import Path
from typing import Final, NoReturn

import pytest

from pacha.desktop_shell.store_notices import ShellStoreNotices
from pacha.desktop_shell.subscriber import DesktopShellSubscriber
from pacha.shared_kernel.enumerations import NoticeKind, SynchronisationTrigger
from pacha.synchronisation.adapters.clock import StoreClock, TimeSources
from pacha.synchronisation.clock_rule import CheckedClockError, ClockEpisodes
from pacha.synchronisation.exchange_store import ExchangeOutcome
from pacha.synchronisation.ports import CloudStoreRefusedError
from tests.support.clock import START
from tests.support.clock_episodes import FakeEpisodeStart, SetClockError
from tests.support.desktop_shell import ShellSetup, shell_in
from tests.support.exchange_world import World, world_in
from tests.support.synchronisation import (
    FakeClockErrors,
    FakeComputerClock,
    FakeServerTime,
    FakeStopwatch,
)

REQUEST: Final = SynchronisationTrigger.REQUEST


def _kinds(shell: ShellSetup) -> list[str]:
    return [str(kind) for (kind,) in shell.own.connection.execute("SELECT kind FROM notice")]


def _deny(_folder: str) -> NoReturn:
    message = "the drive denies the folder"
    raise CloudStoreRefusedError(message)


def _taken_from_the_store(world: World) -> tuple[str, bytes]:
    ((path, content),) = world.store.files.items()
    del world.store.files[path]
    return path, content


def test_the_reminder_stays_when_a_late_record_makes_the_shell_clear_its_notices(
    tmp_path: Path,
) -> None:
    with world_in(tmp_path / "world") as world, shell_in(tmp_path) as shell:
        olga = world.computer(
            "olga",
            notices=ShellStoreNotices(shell.own, world.clock),
            clock_error=SetClockError(dt.timedelta(minutes=3), world.clock),
        )
        olga.bus.subscribe(DesktopShellSubscriber(shell.own).subscriber)
        iker, nadia = world.computer("iker"), world.computer("nadia")
        # The store gives Olga Iker's file only after Nadia's, though his stamps are earlier.
        iker.append(1)
        iker.synchronise(REQUEST)
        path, held = _taken_from_the_store(world)
        world.advance()
        nadia.append(1)
        nadia.synchronise(REQUEST)
        olga.synchronise(REQUEST)
        world.store.write_file(path, held)
        world.advance()

        olga.synchronise(REQUEST)

        assert _kinds(shell) == [NoticeKind.CLOCK_OFF.value]


def test_an_exchange_without_a_connection_still_reminds_of_a_clock_that_is_off(
    tmp_path: Path,
) -> None:
    with world_in(tmp_path / "world") as world, shell_in(tmp_path) as shell:
        olga = world.computer(
            "olga",
            notices=ShellStoreNotices(shell.own, world.clock),
            clock_error=SetClockError(dt.timedelta(minutes=3), world.clock),
        )
        world.store.unreachable = True

        olga.synchronise(REQUEST)

        assert olga.store.last_outcome(olga.key) is ExchangeOutcome.UNREACHABLE
        assert _kinds(shell) == [NoticeKind.CLOCK_OFF.value]


def test_an_exchange_dates_its_start_and_a_refusal_by_the_time_that_it_checked(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = FakeServerTime(START)
    episodes = ClockEpisodes(FakeClockErrors(), FakeEpisodeStart())
    clock = StoreClock(TimeSources((source,)), FakeStopwatch(), FakeComputerClock(START), episodes)
    clock.check()
    with world_in(tmp_path / "world") as world, shell_in(tmp_path) as shell:
        olga = world.computer(
            "olga",
            clock=clock,
            notices=ShellStoreNotices(shell.own, clock),
            clock_error=CheckedClockError(clock, episodes),
        )
        source.stated = START + dt.timedelta(minutes=25)
        monkeypatch.setattr(world.store, "list_folders", _deny)

        olga.synchronise(REQUEST)

        ((started,),) = olga.own.connection.execute("SELECT started_at FROM exchange_log")
        ((refused,),) = olga.own.connection.execute("SELECT refused_at FROM folder_refusal")
        kept = [dt.datetime.fromisoformat(str(instant)) for instant in (started, refused)]
        assert kept == [START + dt.timedelta(minutes=25)] * 2
