"""A running core whose rclone ended exchanges again without a restart of PACHA (UC-10 E1, D-1114).

``serve`` runs the founder's core in the test's process over a network drive of the test, two
notaries that OpenSSL runs and a time server on the loopback address (D-1119). The founder
annotates a batch of a card that she imported. Her rclone ends, as in the finding of an exploratory
session, and the next exchange sends the answer that she saved meanwhile. The core also starts
without its program and exchanges once the program is back. Once PACHA quits, no rclone starts, and
one that was starting ends with the core.
"""

import functools
import json
import os
import signal
import sys
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field, replace
from pathlib import Path
from types import TracebackType
from typing import Final

import keyring
import pytest
import uvicorn

from pacha.local_api import __main__ as start
from pacha.local_api.outside import OutsideServices, outside_services
from pacha.shared_kernel.dtos import ExchangeStatus
from pacha.shared_kernel.enumerations import ExchangeOutcome, Role
from pacha.synchronisation.adapters.network_drives import NETWORK_DRIVES_VARIABLE
from pacha.synchronisation.adapters.rclone import RcloneDaemon
from tests.support.journey_core import shared_services
from tests.support.main_journey import (
    ANIMAL,
    CARD,
    answer_next_sequence,
    offer_the_card,
    take_the_batch,
)
from tests.support.organisation_members import NOTARY_LISTINGS, Member, found_at, grant_roles
from tests.support.outside import ServedCore, served_core
from tests.support.rclones import StartedRclones, note_rclones, rclone_on_path
from tests.support.running_cores import Computer
from tests.support.synchronisation import InMemoryKeyring

_LAUNCH: Final = "a-key-made-by-the-window-at-launch-0123456789"
# Only a fault takes this long, since each wait ends at an event of another thread or process.
_PATIENCE: Final = 60.0
_LONGER_THAN_THE_TEST: Final = 120.0


@dataclass(frozen=True)
class _Office:
    """The founder's computer, whose core a test may start more than once.

    Attributes:
        data: The core's data folder.
        drive: The network drive that holds the organisation's folder.
        program: The path of the rclone that PACHA bundles, a link to the real one at first.
        outside: The services outside PACHA.
        rclones: Every rclone that the cores started.
    """

    data: Path
    drive: Path
    program: Path
    outside: OutsideServices
    rclones: StartedRclones

    @contextmanager
    def core(self) -> Iterator[tuple[ServedCore, Computer]]:
        """Run the core until the block ends, and give it with the computer that calls it."""
        with served_core(_LAUNCH, self.data, self.outside) as served:
            yield served, Computer("office", self.data, served.origin, _LAUNCH)

    def records_sent(self, kind: str) -> int:
        """Count the records of a type in the record files that the drive holds."""
        lines = [
            json.loads(line)
            for path in self.drive.rglob("*.jsonl")
            for line in path.read_text(encoding="utf-8").splitlines()
        ]
        return sum(line.get("type") == kind for line in lines)


@pytest.fixture
def office(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[_Office]:
    # Both starts of the core share one secure store, since the node's keyring refuses every key.
    secure_store = InMemoryKeyring()
    monkeypatch.setattr(keyring, "get_keyring", lambda: secure_store)
    program = tmp_path / "bundled" / "rclone"
    program.parent.mkdir()
    program.symlink_to(rclone_on_path())
    with shared_services(tmp_path, listings=NOTARY_LISTINGS) as environment:
        drive = environment[NETWORK_DRIVES_VARIABLE]
        monkeypatch.setenv(NETWORK_DRIVES_VARIABLE, drive)
        outside = outside_services({**os.environ, **environment}, packed=False)
        yield _Office(
            tmp_path / "office",
            Path(drive),
            program,
            replace(outside, rclone=program),
            note_rclones(monkeypatch),
        )


def _outcome(member: Member) -> ExchangeOutcome:
    status = member.call("get_exchange_status", member=member.person)
    assert isinstance(status, ExchangeStatus)
    return status.outcome


def _wait_until(reached: Callable[[], bool], failure: str) -> None:
    deadline = time.monotonic() + _PATIENCE
    while not reached():
        assert time.monotonic() < deadline, failure
        time.sleep(0.01)


def test_the_next_exchange_sends_the_answer_that_she_saved_after_rclone_ended(
    office: _Office, tmp_path: Path
) -> None:
    with office.core() as (_, computer):
        founder = found_at(computer)
        grant_roles(founder, founder.person, [Role.ANNOTATOR])
        _, observation = offer_the_card(founder, tmp_path / "cards" / CARD)
        assignment = take_the_batch(founder)
        computer.finished_work(founder.person)
        before = office.records_sent("Answer")
        office.rclones.end_last()

        answer_next_sequence(founder, assignment, observation.chosen(ANIMAL))
        founder.synchronise()
        outcome = _outcome(founder)
        after = office.records_sent("Answer")

    assert outcome is ExchangeOutcome.SUCCEEDED
    assert after > before == 0
    assert len(office.rclones.processes) == 2


def test_a_core_that_started_without_its_rclone_exchanges_once_the_program_is_back(
    office: _Office,
) -> None:
    with office.core() as (_, computer):
        person = found_at(computer).person
    office.program.unlink()

    with office.core() as (_, computer):
        founder = Member(computer, person)
        founder.synchronise()
        without = _outcome(founder)
        office.program.symlink_to(rclone_on_path())
        founder.synchronise()
        outcome = _outcome(founder)

    assert without is ExchangeOutcome.NOT_CONNECTED
    assert outcome is ExchangeOutcome.SUCCEEDED
    assert len(office.rclones.processes) == 2
    assert office.rclones.running() == []


@dataclass
class _Noted:
    """The parts of a core whose end a test drives or watches, as ``serve`` made them.

    Attributes:
        servers: The server of each core that started.
        daemon_closed: Set once the daemon has closed, which follows the last exchange (D-565).
    """

    servers: list[uvicorn.Server] = field(default_factory=list)
    daemon_closed: threading.Event = field(default_factory=threading.Event)


@pytest.fixture
def noted(monkeypatch: pytest.MonkeyPatch) -> _Noted:
    """Note the server and the daemon of every core that the test starts."""
    parts = _Noted()

    class NotedServer(uvicorn.Server):
        """The server, noted as the core makes it."""

        def __init__(self, config: uvicorn.Config) -> None:
            super().__init__(config)
            parts.servers.append(self)

    class NotedDaemon(RcloneDaemon):
        """The daemon, which tells the test once it has closed."""

        def __exit__(
            self,
            kind: type[BaseException] | None,
            error: BaseException | None,
            trace: TracebackType | None,
        ) -> None:
            super().__exit__(kind, error, trace)
            parts.daemon_closed.set()

    monkeypatch.setattr(uvicorn, "Server", NotedServer)
    monkeypatch.setattr(start, "RcloneDaemon", NotedDaemon)
    return parts


def _close_the_window(core: ServedCore, _: uvicorn.Server) -> None:
    core.stop()


def _interrupt(_: ServedCore, server: uvicorn.Server) -> None:
    # uvicorn hands a SIGINT of the core's process to this method. A SIGTERM has no case here,
    # because uvicorn then ends the process before the last exchange.
    server.handle_exit(signal.SIGINT, None)


@pytest.mark.parametrize("quit_pacha", [_close_the_window, _interrupt])
def test_no_rclone_starts_again_once_pacha_quits(
    office: _Office, noted: _Noted, quit_pacha: Callable[[ServedCore, uvicorn.Server], None]
) -> None:
    with office.core() as (core, computer):
        found_at(computer)
        office.rclones.end_last()

        quit_pacha(core, noted.servers[-1])

        assert noted.daemon_closed.wait(_PATIENCE), "the core never ended its last exchange"
        assert office.rclones.tries == 1


def test_a_core_that_quits_while_rclone_starts_again_leaves_no_process(
    office: _Office, monkeypatch: pytest.MonkeyPatch
) -> None:
    patient = functools.partial(RcloneDaemon, start_timeout=_LONGER_THAN_THE_TEST)
    monkeypatch.setattr(start, "RcloneDaemon", patient)
    with office.core() as (core, computer):
        founder = found_at(computer)
        office.rclones.end_last()
        office.program.unlink()
        office.program.write_text(
            f"#!{sys.executable}\nimport time\ntime.sleep(120)\n", encoding="utf-8"
        )
        office.program.chmod(0o755)
        exchange = threading.Thread(target=founder.synchronise)
        exchange.start()
        _wait_until(lambda: bool(office.rclones.running()), "the exchange started no rclone")

        core.stop()
        exchange.join(_PATIENCE)

    assert not exchange.is_alive()
    assert len(office.rclones.processes) == 2
    assert office.rclones.running() == []
