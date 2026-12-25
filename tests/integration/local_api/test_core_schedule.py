"""The composed core starts its own exchanges: by the clock, after an urgent act and at closing.

The founder founds an organisation through the local API over a cloud store in memory, and the
world's fake clock moves the time (D-371). Each exchange leaves one row in the exchange log, so
the tests read the log's trigger, start and files sent (UC-10 V1, D-565, D-583).
"""

import dataclasses
import datetime as dt
import json
import sqlite3
import threading
import uuid
from collections.abc import Callable, Iterator
from contextlib import closing, contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Final

import keyring
import pytest
from fastapi.testclient import TestClient
from httpx2 import Response

from pacha.field_register.adapters import ADAPTERS
from pacha.field_register.client_apps import CLIENT_APP_FILE
from pacha.local_api import field_register_parts
from pacha.local_api.app import create_app
from pacha.local_api.changes import ChangeFeed
from pacha.local_api.core import Core, KernelPorts
from pacha.local_api.core_thread import CoreThread
from pacha.local_api.launch_key import LaunchKey
from pacha.shared_kernel.bus import RecordBus
from pacha.shared_kernel.dtos import PersonChanges, SharedFolder
from pacha.shared_kernel.enumerations import Role
from pacha.shared_kernel.files import Module, own_file_path
from pacha.shared_kernel.identifiers import ComputerKeyId, PersonId
from pacha.shared_kernel.own_lock import open_file
from pacha.shared_kernel.records import make_record
from pacha.shared_kernel.services import OUTBOX_FILE, OneFolder, RecordOutbox
from pacha.synchronisation.domain import SHARED_FOLDER, folder_name_of
from pacha.synchronisation.ports import CloudStoreFullError, StoredFile
from pacha.synchronisation.records import PERSON, PersonBody
from tests.support.annotation import KEY
from tests.support.core_founding import found_on_network_drive, world_services
from tests.support.epicollect_server import (
    CLIENT_ID,
    CLIENT_SECRET,
    PROJECT,
    epicollect_server,
)
from tests.support.exchange_world import HalfWritingStore, World, world_in
from tests.support.field_update_contract import change, text
from tests.support.people import grant_of, no_changes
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

    def rename(self, name: str) -> tuple[int, object]:
        # A new display name is no urgent act of the table, yet it needs the cloud store (CE-4).
        body = {"person": self.founder, "display_name": name}
        response = self.client.post(
            "/synchronisation/change_display_name", json=body, headers=_HEADERS
        )
        return response.status_code, response.json() if response.content else None

    def ask(self, operation: str, **arguments: object) -> Response:
        # An operation of the Field register, in the founder's name, who is a coordinator.
        body = {"coordinator": self.founder, **arguments}
        return self.client.post(f"/field_register/{operation}", json=body, headers=_HEADERS)

    def name(self) -> str:
        rows = _rows(
            own_file_path(self.data, Module.SYNCHRONISATION), "SELECT display_name FROM person"
        )
        return rows[0][0]

    def leave_waiting(self) -> None:
        # Only an answer, a flag or a message waits for the next send, and this world has no batch
        # to answer. One record of the founder stands for them, since the outbox marks no record
        # of an act that waits (CE-4, D-583).
        person, organisation = _rows(
            own_file_path(self.data, Module.SYNCHRONISATION), "SELECT id, organisation FROM person"
        )[0]
        body = PersonBody.model_validate_json(
            json.dumps({"person": person, "organisation": organisation, "display_name": _NAME})
        )
        ((key,),) = _rows(
            own_file_path(self.data, Module.SYNCHRONISATION),
            "SELECT computer_key FROM computer_key",
        )
        record = make_record(
            self.world.clock,
            record_type=PERSON,
            version=1,
            author=PersonId(uuid.UUID(person)),
            key=ComputerKeyId(key),
            body=body.model_dump(mode="json", exclude_none=True),
        )
        with RecordOutbox(self.data / OUTBOX_FILE, OneFolder(_SHARED)) as outbox:
            outbox.append(record)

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

    def annotator(self) -> str:
        # The person of record_person, the only one beside the founder.
        people = _rows(own_file_path(self.data, Module.SYNCHRONISATION), "SELECT id FROM person")
        (person,) = {identifier for (identifier,) in people} - {self.founder}
        return person

    def tick_at(self, minutes: int) -> bool:
        self.world.clock.advance(self.start + minutes * _MINUTE - self.world.clock.current)
        return self.core.tick()

    @property
    def start(self) -> dt.datetime:
        return self.log()[0].started


def _rows(path: Path, query: str) -> list[tuple[str, ...]]:
    with closing(open_file(path, read_only=True)) as connection:
        return [tuple(str(value) for value in row) for row in connection.execute(query)]


type _Change = Callable[[], Response]
"""A change that the founder makes, with the answer of the local API."""


def _camera_change(founded: _Founded) -> _Change:
    camera = {
        "identifier": "CAM 212",
        "camera_make": None,
        "camera_model": None,
        "owner": None,
        "serial_number": None,
        "comment": None,
    }
    created = founded.ask("create_camera", details=camera)
    assert created.status_code == 204, created.text
    held = founded.ask("get_camera_holding_identifier", identifier="CAM 212").json()["camera"]
    details = {**camera, "comment": "64 GB card"}
    return lambda: founded.ask("update_camera", camera=held, details=details)


def _role_change(founded: _Founded) -> _Change:
    founded.record_person()
    grant = grant_of(Role.ML_PRACTITIONER)
    changes = PersonChanges.model_validate({**no_changes(), "roles_to_grant": (grant,)})
    body = {
        "coordinator": founded.founder,
        "person": founded.annotator(),
        "changes": changes.model_dump(mode="json"),
    }
    return lambda: founded.client.post(
        "/synchronisation/update_person", json=body, headers=_HEADERS
    )


def _field_change(founded: _Founded) -> _Change:
    listed = founded.client.post(
        "/annotation/list_observation_fields", json={"member": founded.founder}, headers=_HEADERS
    ).json()
    (sex,) = [each["field"] for each in listed if each["name"] == "Sexo"]
    described = change(texts=(text("description", "El sexo del animal"),))
    body = {
        "member": founded.founder,
        "field": sex,
        "changes": described.model_dump(mode="json"),
    }
    return lambda: founded.client.post(
        "/annotation/update_observation_field", json=body, headers=_HEADERS
    )


@contextmanager
def _world(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[tuple[World, _ThreadNotingStore]]:
    # The node's keyring refuses every key, so the founder's key goes to a store of the test's own.
    # Every part of the core reads that one store, as every part reads the computer's own.
    secure_store = InMemoryKeyring()
    monkeypatch.setattr(keyring, "get_keyring", lambda: secure_store)
    store = _ThreadNotingStore()
    with world_in(tmp_path / "world", store) as world:
        yield world, store


@contextmanager
def _core(
    world: World, store: _ThreadNotingStore, data: Path, ticks: dt.timedelta | None = None
) -> Iterator[tuple[CoreThread, TestClient]]:
    feed = ChangeFeed()
    services = world_services(world, store, _SHARED)
    ports = KernelPorts(None, None, OneFolder(_SHARED), world.clock, KEY)
    with (
        CoreThread(lambda: Core.open(data, ports, feed, services), ticks) as core,
        TestClient(create_app(LaunchKey(_LAUNCH), core, feed)) as client,
    ):
        yield core, client


@contextmanager
def _founded(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, ticks: dt.timedelta | None = None
) -> Iterator[_Founded]:
    data = tmp_path / "pacha"
    with (
        _world(tmp_path, monkeypatch) as (world, store),
        _core(world, store, data, ticks) as (core, client),
    ):
        yield _Founded(core, client, data, world, store, _found(client, data))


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
        founded.leave_waiting()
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
        founded.leave_waiting()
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
        founded.leave_waiting()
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
        founded.leave_waiting()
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


def test_an_act_whose_send_meets_a_full_store_answers_507_and_saves_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with _founded(tmp_path, monkeypatch) as founded:
        founded.core.tick()
        before = founded.name()
        # No exchange has met the full store yet, so the enforcement point lets the act run.
        founded.store.refuse = lambda: CloudStoreFullError("no room is left")
        answer = founded.rename("Ridge founder")
        kept = founded.name()
        waiting = founded.waiting()
        second = founded.rename("Ridge founder")

    # Both answers are the one of UC-10 E3.1, before and after the exchange that found it out.
    assert answer == second == (507, {"exception": "CloudNeeded", "store": "Full"})
    assert (kept, waiting) == (before, 0)


@pytest.mark.parametrize(
    "of", [_camera_change, _role_change, _field_change], ids=["camera", "person", "field"]
)
def test_her_change_that_went_back_is_saved_when_she_makes_it_again(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, of: Callable[[_Founded], _Change]
) -> None:
    with _founded(tmp_path, monkeypatch) as founded:
        make = of(founded)
        # The tick waits behind the exchanges that the arrangement started.
        founded.core.tick()
        founded.store.unreachable = True
        first = make()
        waiting = founded.waiting()
        founded.store.unreachable = False
        founded.tick_at(5)

        second = make()

    # Nobody else changed the object, so nothing stands against her second try (UC-12 E5, UC-36
    # E8, UC-43 E4).
    assert (first.status_code, first.json()) == (503, {"exception": "CloudStoreUnavailable"})
    assert waiting == 0
    assert second.status_code == 204, second.text


def test_the_removal_of_a_role_waits_for_a_full_store_as_an_act_of_the_reserve(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with _founded(tmp_path, monkeypatch) as founded:
        founded.record_person()
        founded.core.tick()
        person = founded.annotator()
        founded.store.refuse = lambda: CloudStoreFullError("no room is left")
        # The arguments alone tell that this change of a person is a security act (D-891).
        removal = {
            "roles_to_grant": [],
            "roles_to_remove": ["annotator"],
            "specialty": None,
            "status": None,
        }
        response = founded.client.post(
            "/synchronisation/update_person",
            json={"coordinator": founded.founder, "person": person, "changes": removal},
            headers=_HEADERS,
        )
        waiting = founded.waiting()
        founded.store.refuse = None
        founded.tick_at(15)
        waiting_later = founded.waiting()

    assert response.status_code == 204, response.text
    assert waiting > 0
    assert waiting_later == 0


def test_a_disconnection_stands_while_the_store_is_silent_and_reaches_it_later(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with epicollect_server() as server:
        # The core reaches the local server in place of Epicollect5's own address.
        local = dataclasses.replace(ADAPTERS, address=server.address)
        monkeypatch.setattr(field_register_parts, "REGISTER_ADAPTERS", local)
        with _founded(tmp_path, monkeypatch) as founded:
            connected = founded.ask(
                "connect_epicollect_project",
                project_name=PROJECT,
                client_id=CLIENT_ID,
                client_secret=CLIENT_SECRET,
            )
            remove = founded.store.remove_file

            def remove_then_go_silent(path: str) -> None:
                remove(path)
                founded.store.unreachable = True

            monkeypatch.setattr(founded.store, "remove_file", remove_then_go_silent)
            disconnected = founded.ask("disconnect_epicollect_project")
            kept = [path for path in founded.store.files if path.endswith(CLIENT_APP_FILE)]
            founded.tick_at(5)
            state = founded.ask("get_epicollect_connection")
            waiting = founded.waiting()
            founded.store.unreachable = False
            founded.tick_at(10)
            waiting_later = founded.waiting()

    # Both copies of the secret are gone, so the record must stay to say so (UC-13 V13.2). The
    # record of the connection waits beside it, for the same reason.
    assert (connected.status_code, disconnected.status_code) == (204, 204)
    assert kept == []
    assert state.json()["state"] == "Disconnected"
    assert (waiting, waiting_later) == (2, 0)


def test_an_act_that_needs_the_store_reaches_it_before_the_core_answers(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with _founded(tmp_path, monkeypatch) as founded:
        # The tick waits behind the founding's own exchange on the core's thread.
        founded.core.tick()
        before = set(founded.store.files)
        answer = founded.rename("Ridge founder")
        waiting = founded.waiting()
        sent = set(founded.store.files) - before

    assert answer == (204, None)
    assert waiting == 0
    assert len(sent) == 1


def test_the_next_start_drops_what_a_failing_module_kept_of_an_act_taken_back(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse(bus: RecordBus, records: object) -> None:
        del bus, records
        message = "a module could not drop its rows"
        raise ExceptionGroup(message, [sqlite3.OperationalError("the disk refused the write")])

    data = tmp_path / "pacha"
    with _world(tmp_path, monkeypatch) as (world, store):
        # The module fails until the core closes, so its last exchange cannot drop the rows either.
        with monkeypatch.context() as patch, _core(world, store, data) as (core, client):
            founded = _Founded(core, client, data, world, store, _found(client, data))
            # The tick waits behind the founding's own exchange on the core's thread.
            core.tick()
            before = founded.name()
            patch.setattr(RecordBus, "take_back", refuse)
            store.unreachable = True
            answer = founded.rename("Ridge founder")
            kept = founded.name()
        with _core(world, store, data):
            after = founded.name()

    assert answer == (503, {"exception": "CloudStoreUnavailable"})
    assert founded.waiting() == 0
    assert (kept, after) == ("Ridge founder", before)
