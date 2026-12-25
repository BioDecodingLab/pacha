"""The composed core starts its own exchanges: by the clock, after an urgent act and at closing.

The founder founds an organisation through the local API over a cloud store in memory, and the
world's fake clock moves the time (D-371). Each exchange leaves one row in the exchange log, so
the tests read the log's trigger, start and files sent (UC-10 V1, D-565, D-583).
"""

import datetime as dt
import threading
from collections.abc import Iterator
from contextlib import closing, contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Final

import keyring
import pytest
from fastapi.testclient import TestClient

from pacha.local_api.app import create_app
from pacha.local_api.changes import ChangeFeed
from pacha.local_api.core import Core, KernelPorts
from pacha.local_api.core_thread import CoreThread
from pacha.local_api.launch_key import LaunchKey
from pacha.shared_kernel.dtos import SharedFolder
from pacha.shared_kernel.files import Module, own_file_path
from pacha.shared_kernel.own_lock import open_file
from pacha.shared_kernel.services import OUTBOX_FILE, OneFolder
from pacha.synchronisation.domain import SHARED_FOLDER, folder_name_of
from pacha.synchronisation.ports import StoredFile
from tests.support.annotation import KEY
from tests.support.core_founding import found_on_network_drive, world_services
from tests.support.exchange_world import HalfWritingStore, World, world_in
from tests.support.synchronisation import InMemoryKeyring

_LAUNCH: Final = "a-key-made-by-the-window-at-launch-for-the-schedule"
_HEADERS: Final = {"Authorization": f"Bearer {_LAUNCH}"}
_NAME: Final = "Invented Ridge Group"
_PLACE: Final = "Shared drive"
_SHARED: Final = SharedFolder(
    folder=f"{_PLACE}/{folder_name_of(_NAME)}/{SHARED_FOLDER}", shared_by="the founder"
)
_MINUTE: Final = dt.timedelta(minutes=1)


class _ThreadNotingStore(HalfWritingStore):
    """A cloud store in memory that notes the thread of each listing, which every exchange makes."""

    def __init__(self) -> None:
        super().__init__()
        self.threads: list[str] = []
        self.listed = threading.Event()

    def list_files(self, folder: str) -> list[StoredFile]:
        self.threads.append(threading.current_thread().name)
        self.listed.set()
        return super().list_files(folder)


@dataclass(frozen=True)
class _Row:
    trigger: str
    started: dt.datetime
    files: int


@dataclass(frozen=True)
class _Founded:
    """A composed core whose founder has founded, with its world and its store."""

    core: CoreThread
    client: TestClient
    data: Path
    world: World
    store: _ThreadNotingStore
    founder: str

    def log(self) -> list[_Row]:
        query = "SELECT trigger, started_at, sent_files FROM exchange_log ORDER BY rowid"
        rows = _rows(own_file_path(self.data, Module.SYNCHRONISATION), query)
        return [_Row(row[0], dt.datetime.fromisoformat(row[1]), int(row[2])) for row in rows]

    def waiting(self) -> int:
        return int(_rows(self.data / OUTBOX_FILE, "SELECT COUNT(*) FROM outbox_records")[0][0])

    def rename(self, name: str) -> None:
        # A new display name is no urgent act, so its record waits for the next send.
        body = {"person": self.founder, "display_name": name}
        response = self.client.post(
            "/synchronisation/change_display_name", json=body, headers=_HEADERS
        )
        assert response.status_code == 204, response.text

    def record_person(self) -> None:
        # Recording a person grants her roles, an urgent act (UC-10 V1).
        person = {
            "full_name": "Invented Annotator",
            "contact": "annotator@example.org",
            "roles": ["annotator"],
            "specialty": [],
        }
        body = {"coordinator": self.founder, "person": person}
        response = self.client.post("/synchronisation/create_person", json=body, headers=_HEADERS)
        assert response.status_code == 204, response.text

    def tick_at(self, minutes: int) -> bool:
        self.world.clock.advance(self.start + minutes * _MINUTE - self.world.clock.current)
        return self.core.tick()

    @property
    def start(self) -> dt.datetime:
        return self.log()[0].started


def _rows(path: Path, query: str) -> list[tuple[str, ...]]:
    with closing(open_file(path, read_only=True)) as connection:
        return [tuple(str(value) for value in row) for row in connection.execute(query)]


@contextmanager
def _founded(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, ticks: dt.timedelta | None = None
) -> Iterator[_Founded]:
    # The node's keyring refuses every key, so the founder's key goes to a store of the test's own.
    # Every part of the core reads that one store, as every part reads the computer's own.
    secure_store = InMemoryKeyring()
    monkeypatch.setattr(keyring, "get_keyring", lambda: secure_store)
    store = _ThreadNotingStore()
    data = tmp_path / "pacha"
    feed = ChangeFeed()
    with world_in(tmp_path / "world", store) as world:
        services = world_services(world, store, _SHARED)
        ports = KernelPorts(None, None, OneFolder(_SHARED), world.clock, KEY)
        with (
            CoreThread(lambda: Core.open(data, ports, feed, services), ticks) as core,
            TestClient(create_app(LaunchKey(_LAUNCH), core, feed)) as client,
        ):
            founder = _found(client, data)
            yield _Founded(core, client, data, world, store, founder)


def _found(client: TestClient, data: Path) -> str:
    found_on_network_drive(client, _HEADERS, _NAME, _PLACE)
    return _rows(own_file_path(data, Module.SYNCHRONISATION), "SELECT id FROM person")[0][0]


def test_ticks_before_five_minutes_start_nothing_and_a_send_waits_fifteen_minutes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with _founded(tmp_path, monkeypatch) as founded:
        # The founding grants the founder's role, so it goes up at once, and the first tick
        # after it receives at once.
        assert founded.core.tick() is True
        founded.rename("Ridge founder")
        early = [founded.tick_at(minutes) for minutes in (1, 2, 3, 4)]
        receives = [founded.tick_at(minutes) for minutes in (5, 10)]
        waiting = founded.waiting()
        sends = founded.tick_at(15)
        log = founded.log()

    assert early == [False] * 4
    assert receives == [True, True]
    assert waiting == 1
    assert sends is True
    start = log[0].started
    assert [(row.trigger, row.started - start, row.files) for row in log] == [
        ("UrgentAct", dt.timedelta(0), 1),
        ("Clock", dt.timedelta(0), 0),
        ("Clock", 5 * _MINUTE, 0),
        ("Clock", 10 * _MINUTE, 0),
        ("Clock", 15 * _MINUTE, 1),
    ]


def test_an_urgent_act_sends_what_waits_at_once_between_two_ticks(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with _founded(tmp_path, monkeypatch) as founded:
        founded.core.tick()
        founded.rename("Ridge founder")
        founded.world.clock.advance(3 * _MINUTE)
        founded.record_person()
        # The tick waits behind the urgent exchange on the core's thread, and starts nothing.
        tick = founded.core.tick()
        waiting = founded.waiting()
        log = founded.log()

    assert tick is False
    assert waiting == 0
    urgent = [row for row in log if row.trigger == "UrgentAct"]
    assert [(row.started - log[0].started, row.files) for row in urgent] == [
        (dt.timedelta(0), 1),
        (3 * _MINUTE, 1),
    ]


def test_closing_the_core_runs_one_closing_exchange_that_sends_what_waits(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with _founded(tmp_path, monkeypatch) as founded:
        founded.core.tick()
        founded.rename("Ridge founder")
        before = founded.waiting()

    assert before == 1
    assert founded.waiting() == 0
    assert [(row.trigger, row.files) for row in founded.log()[-1:]] == [("Closing", 1)]


def test_every_exchange_that_the_clock_or_an_urgent_act_starts_runs_on_the_core_thread(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with _founded(tmp_path, monkeypatch, ticks=dt.timedelta(milliseconds=10)) as founded:
        founded.store.listed.clear()
        founded.store.threads.clear()
        founded.record_person()
        # The clock's own thread ticks within milliseconds; the test waits for its exchange.
        listed = founded.store.listed.wait(timeout=60)
        triggers = {row.trigger for row in founded.log()}

    assert listed is True
    assert {"UrgentAct", "Clock"} <= triggers
    assert founded.store.threads
    assert {name.rsplit("_", 1)[0] for name in founded.store.threads} == {"pacha-core"}


def test_the_clock_exchange_after_an_outage_sends_what_waits_before_fifteen_minutes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with _founded(tmp_path, monkeypatch) as founded:
        founded.core.tick()
        founded.rename("Ridge founder")
        founded.store.unreachable = True
        founded.tick_at(5)
        founded.store.unreachable = False
        founded.tick_at(10)
        waiting = founded.waiting()
        log = founded.log()

    assert waiting == 0
    start = log[0].started
    assert [(row.trigger, row.started - start, row.files) for row in log[2:]] == [
        ("Clock", 5 * _MINUTE, 0),
        ("ConnectionReturned", 10 * _MINUTE, 1),
    ]
