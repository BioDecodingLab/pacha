"""The composed core starts its own exchanges: by the clock, after an urgent act and at closing.

The founder founds an organisation through the local API over a cloud store in memory, and the
world's fake clock moves the time (D-371). Each exchange leaves one row in the exchange log, so
the tests read the log's trigger, start and files sent (UC-10 V1, D-565, D-583).
"""

import dataclasses
import datetime as dt
import sqlite3
import time
from collections.abc import Callable
from pathlib import Path

import pytest

from pacha.field_register.adapters import ADAPTERS
from pacha.field_register.client_apps import CLIENT_APP_FILE, ClientApp, KeyringClientApp
from pacha.local_api import field_register_parts
from pacha.shared_kernel.bus import RecordBus
from pacha.synchronisation.ports import CloudStoreFullError
from tests.support.epicollect_server import (
    CLIENT_ID,
    CLIENT_SECRET,
    PROJECT,
    epicollect_server,
)
from tests.support.founded_core import (
    MINUTE,
    Change,
    FoundedCore,
    camera_change,
    core_over,
    field_change,
    found_in,
    founded_core,
    founding_world,
    role_change,
)


def test_ticks_before_five_minutes_start_nothing_and_a_send_waits_fifteen_minutes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with founded_core(tmp_path, monkeypatch) as founded:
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
        ("Clock", 5 * MINUTE, 0),
        ("Clock", 10 * MINUTE, 0),
        ("Clock", 15 * MINUTE, 1),
    ]


def test_an_urgent_act_sends_what_waits_at_once_between_two_ticks(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with founded_core(tmp_path, monkeypatch) as founded:
        founded.core.tick()
        founded.leave_waiting()
        founded.world.clock.advance(3 * MINUTE)
        founded.record_person()
        founded.wait_for_exchanges(3)
        tick = founded.core.tick()
        waiting = founded.waiting()
        log = founded.log()

    assert tick is False
    assert waiting == 0
    urgent = [row for row in log if row.trigger == "UrgentAct"]
    assert [(row.started - log[0].started, row.files) for row in urgent] == [
        (dt.timedelta(0), 1),
        (3 * MINUTE, 1),
    ]


def test_closing_the_core_runs_one_closing_exchange_that_sends_what_waits(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with founded_core(tmp_path, monkeypatch) as founded:
        founded.core.tick()
        founded.leave_waiting()
        before = founded.waiting()

    assert before == 1
    assert founded.waiting() == 0
    assert [(row.trigger, row.files) for row in founded.log()[-1:]] == [("Closing", 1)]


def test_every_exchange_that_the_clock_or_an_urgent_act_starts_runs_on_the_core_thread(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with founded_core(tmp_path, monkeypatch, ticks=dt.timedelta(milliseconds=10)) as founded:
        founded.store.listed.clear()
        founded.store.threads.clear()
        founded.record_person()
        # The clock's own thread ticks within milliseconds; the test waits for its exchange.
        listed = founded.store.listed.wait(timeout=60)
        founded.wait_for_exchanges(3)
        triggers = {row.trigger for row in founded.log()}

    assert listed is True
    assert {"UrgentAct", "Clock"} <= triggers
    assert founded.store.threads
    assert {name.rsplit("_", 1)[0] for name in founded.store.threads} == {"pacha-core"}


def test_the_clock_exchange_after_an_outage_sends_what_waits_before_fifteen_minutes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with founded_core(tmp_path, monkeypatch) as founded:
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
        ("Clock", 5 * MINUTE, 0),
        ("ConnectionReturned", 10 * MINUTE, 1),
    ]


def test_an_act_whose_send_meets_a_full_store_answers_507_and_saves_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with founded_core(tmp_path, monkeypatch) as founded:
        founded.core.tick()
        before = founded.name()
        # No exchange has met the full store yet, so the enforcement point lets the act run.
        founded.store.refuse = lambda: CloudStoreFullError("no room is left")
        answer = founded.rename("Ridge founder")
        # The count comes first, since the read of the name waits for the end of the exchange.
        waiting = founded.waiting()
        kept = founded.name()
        second = founded.rename("Ridge founder")

    # Both answers are the one of UC-10 E3.1, before and after the exchange that found it out.
    assert answer == second == (507, {"exception": "CloudNeeded", "store": "Full"})
    assert (kept, waiting) == (before, 0)


@pytest.mark.parametrize(
    "of", [camera_change, role_change, field_change], ids=["camera", "person", "field"]
)
def test_her_change_that_went_back_is_saved_when_she_makes_it_again(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, of: Callable[[FoundedCore], Change]
) -> None:
    with founded_core(tmp_path, monkeypatch) as founded:
        make = of(founded)
        # The tick waits behind the exchanges that the arrangement started.
        founded.core.tick()
        founded.store.unreachable = True
        first = make(founded, "Sin rayas")
        waiting = founded.waiting()
        founded.store.unreachable = False
        founded.tick_at(5)

        second = make(founded, "Sin rayas")

    # Nobody else changed the object, so nothing stands against her second try (UC-12 E5, UC-36
    # E8, UC-43 E4).
    assert (first.status_code, first.json()) == (503, {"exception": "CloudStoreUnavailable"})
    assert waiting == 0
    assert second.status_code == 204, second.text


def test_the_removal_of_a_role_waits_for_a_full_store_as_an_act_of_the_reserve(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with founded_core(tmp_path, monkeypatch) as founded:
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
        response = founded.call(
            "/synchronisation/update_person",
            coordinator=founded.founder,
            person=person,
            changes=removal,
        )
        waiting = founded.waiting()
        founded.store.refuse = None
        founded.tick_at(15)
        waiting_later = founded.waiting()

    assert response.status_code == 204, response.text
    assert waiting > 0
    assert waiting_later == 0


def test_a_synchronisation_takes_the_client_app_that_another_coordinator_replaced(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    replaced = ClientApp("4013", "another-invented-secret")
    with epicollect_server() as server:
        # The core reaches the local server in place of Epicollect5's own address.
        local = dataclasses.replace(ADAPTERS, address=server.address)
        monkeypatch.setattr(field_register_parts, "REGISTER_ADAPTERS", local)
        with founded_core(tmp_path, monkeypatch) as founded:
            founded.ask(
                "connect_epicollect_project",
                project_name=PROJECT,
                client_id=CLIENT_ID,
                client_secret=CLIENT_SECRET,
            )
            (path,) = [name for name in founded.store.files if name.endswith(CLIENT_APP_FILE)]
            # Another coordinator's computer replaces the app in the coordinators' folder.
            founded.store.write_file(path, replaced.to_bytes())
            founded.call(
                "/synchronisation/synchronise",
                member=founded.founder,
                trigger="Request",
                scope="RecordsOnly",
            )
            # The read runs on a thread apart, so the test waits for the store to change.
            deadline = time.monotonic() + 10
            while KeyringClientApp().client_app() != replaced and time.monotonic() < deadline:
                time.sleep(0.01)
            assert KeyringClientApp().client_app() == replaced


def test_a_disconnection_stands_while_the_store_is_silent_and_reaches_it_later(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with epicollect_server() as server:
        # The core reaches the local server in place of Epicollect5's own address.
        local = dataclasses.replace(ADAPTERS, address=server.address)
        monkeypatch.setattr(field_register_parts, "REGISTER_ADAPTERS", local)
        with founded_core(tmp_path, monkeypatch) as founded:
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
    with founded_core(tmp_path, monkeypatch) as founded:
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
    with founding_world(tmp_path, monkeypatch) as (world, store):
        # The module fails until the core closes, so its last exchange cannot drop the rows either.
        with monkeypatch.context() as patch, core_over(world, store, data) as (core, client):
            founded = FoundedCore(core, client, data, world, store, found_in(client, data))
            # The tick waits behind the founding's own exchange on the core's thread.
            core.tick()
            before = founded.name()
            patch.setattr(RecordBus, "take_back", refuse)
            store.unreachable = True
            answer = founded.rename("Ridge founder")
            kept = founded.name()
        with core_over(world, store, data) as (core, client):
            after = dataclasses.replace(founded, core=core, client=client).name()

    assert answer == (503, {"exception": "CloudStoreUnavailable"})
    assert founded.waiting() == 0
    assert (kept, after) == ("Ridge founder", before)
