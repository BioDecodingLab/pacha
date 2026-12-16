"""A store that refuses writes or keeps only its reserve, through rclone and the local API (D-594).

The store is a folder of the test behind rclone's remote control, so no test reaches the network
(D-1119). rclone reads the room of the test's disk and counts a folder's files. A fake gives
little room, since no test can fill a disk, and a fake store refuses writes where a test needs a
store whose room reading and writes disagree. The local API runs over a real core whose
Synchronisation file holds the store's state.
"""

import dataclasses
import json
import shutil
import sqlite3
import sys
from pathlib import Path
from typing import TYPE_CHECKING, cast

import pytest

from pacha.local_api.app import Calls
from pacha.local_api.operations import Operation, OperationInput, catalog_operations
from pacha.shared_kernel.enumerations import (
    NoticeKind,
    PersonStatus,
    Role,
    StoreWrites,
    SynchronisationTrigger,
)
from pacha.shared_kernel.files import Module, own_file_path
from pacha.synchronisation.adapters.rclone import RcloneControl, RcloneStore
from pacha.synchronisation.adapters.store_room import RcloneRoom
from pacha.synchronisation.exchange_store import ExchangeOutcome
from pacha.synchronisation.ports import CloudStoreFullError, CloudStoreRefusedError
from tests.support.catalog_calls import CALLERS, HEADERS, Api, Caller, body_of, opened_api
from tests.support.clock import FakeClock
from tests.support.exchange_world import (
    PERSON,
    SHARED,
    HalfWritingStore,
    RoomWatchParts,
    world_in,
)
from tests.support.store_room import (
    RESERVE_LEFT,
    ROOMY,
    FakeRoom,
    KeptNotices,
    make_coordinator,
    writes_of,
)

if TYPE_CHECKING:
    from fastapi import FastAPI

REQUEST = SynchronisationTrigger.REQUEST


def test_rclone_reads_the_room_of_the_disk_and_counts_the_folder_files_at_any_depth(
    rclone_control: RcloneControl, tmp_path: Path
) -> None:
    store = tmp_path / "store"
    for name in ("Org/a.jsonl", "Org/shared/b.jsonl", "Org/shared/2030/c.jsonl", "Other/d.jsonl"):
        path = store / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"{}\n")
    reading = RcloneRoom(rclone_control, str(store))

    room = reading.room("Org")
    items = reading.items("Org")

    # Other tests write to the same disk at once, so only the disk's size is a fixed figure.
    assert room.total == shutil.disk_usage(store).total
    assert room.free is not None
    assert 0 < room.free < room.total
    assert items == 3


@pytest.mark.skipif(
    sys.platform == "win32",
    reason="Windows ignores a folder's mode bits, so chmod(0o555) leaves the store writable",
)
def test_a_store_that_refuses_the_writes_keeps_the_answers_and_tells_no_coordinator_it_is_full(
    rclone_control: RcloneControl, tmp_path: Path
) -> None:
    store = tmp_path / "store"
    store.mkdir()
    notices = KeptNotices()
    with world_in(tmp_path / "world", RcloneStore(rclone_control, str(store))) as world:
        greta = world.computer("greta", room=RoomWatchParts(FakeRoom(ROOMY), notices))
        make_coordinator(greta.own, PERSON)
        greta.append(2)
        store.chmod(0o555)
        try:
            greta.synchronise(REQUEST)
        finally:
            store.chmod(0o755)

        assert greta.store.last_outcome(greta.key) is ExchangeOutcome.REFUSED
        assert len(greta.outbox.records_for(SHARED)) == 2
        assert writes_of(greta.folder) is StoreWrites.REFUSED
        assert notices.episodes(NoticeKind.STORE_FULL) == set()

        greta.synchronise(REQUEST)

        assert greta.outbox.records_for(SHARED) == []
        assert writes_of(greta.folder) is StoreWrites.ACCEPTED


@pytest.mark.parametrize(
    ("refusal", "state", "episodes"),
    [
        (CloudStoreFullError("disk quota exceeded"), StoreWrites.FULL, 1),
        (CloudStoreRefusedError("permission denied"), StoreWrites.REFUSED, 0),
    ],
)
def test_a_store_that_keeps_refusing_stays_one_episode_and_refuses_acts_during_the_next_exchange(
    tmp_path: Path,
    refusal: CloudStoreRefusedError,
    state: StoreWrites,
    episodes: int,
) -> None:
    # A network drive with a quota for each user, or without this computer's rights, reports free
    # room and still refuses each write.
    cloud = HalfWritingStore()
    notices = KeptNotices()
    seen: list[StoreWrites] = []
    with world_in(tmp_path / "world", cloud) as world:
        greta = world.computer("greta", room=RoomWatchParts(FakeRoom(ROOMY), notices))
        make_coordinator(greta.own, PERSON)

        def refuse() -> Exception:
            seen.append(writes_of(greta.folder))
            return refusal

        cloud.refuse = refuse
        greta.append(2)
        for _ in range(3):
            greta.synchronise(REQUEST)
            world.advance(minutes=20)

        assert seen == [StoreWrites.ACCEPTED, state, state]
        assert len(notices.episodes(NoticeKind.STORE_FULL)) == episodes
        cloud.refuse = None

        greta.synchronise(REQUEST)

        assert greta.outbox.records_for(SHARED) == []
        assert writes_of(greta.folder) is StoreWrites.ACCEPTED
        assert greta.store.last_outcome(greta.key) is ExchangeOutcome.COMPLETED
        assert len(notices.episodes(NoticeKind.STORE_FULL)) == episodes


def test_a_full_store_with_only_the_reserve_left_keeps_the_refused_answers_in_one_episode(
    tmp_path: Path,
) -> None:
    cloud = HalfWritingStore()
    room = FakeRoom(ROOMY)
    notices = KeptNotices()
    with world_in(tmp_path / "world", cloud) as world:
        greta = world.computer("greta", room=RoomWatchParts(room, notices))
        make_coordinator(greta.own, PERSON)
        cloud.refuse = lambda: CloudStoreFullError("disk quota exceeded")
        answers = greta.append(2)
        greta.synchronise(REQUEST)
        world.advance(minutes=20)
        cloud.refuse = None
        room.reading = RESERVE_LEFT

        greta.synchronise(REQUEST)

        waiting = {record.identifier for record in greta.outbox.records_for(SHARED)}
        assert waiting == {answer.identifier for answer in answers}
        assert writes_of(greta.folder) is StoreWrites.RESERVE_ONLY
        assert greta.store.last_outcome(greta.key) is ExchangeOutcome.FULL
        assert len(notices.episodes(NoticeKind.STORE_FULL)) == 1


def test_only_the_reserve_left_holds_the_answers_and_sends_the_revocation(
    rclone_control: RcloneControl, tmp_path: Path
) -> None:
    store = tmp_path / "store"
    store.mkdir()
    room = FakeRoom(RESERVE_LEFT)
    with world_in(tmp_path / "world", RcloneStore(rclone_control, str(store))) as world:
        iker = world.computer("iker", room=RoomWatchParts(room))
        answers = iker.append(2)
        iker.outbox.append(iker.record("ComputerKeyRevocation"))

        iker.synchronise(REQUEST)

        waiting = {record.identifier for record in iker.outbox.records_for(SHARED)}
        assert waiting == {answer.identifier for answer in answers}
        assert len(list(store.rglob("*.jsonl"))) == 1
        assert writes_of(iker.folder) is StoreWrites.RESERVE_ONLY
        assert iker.store.last_outcome(iker.key) is ExchangeOutcome.FULL


def _full_store(folder: Path) -> None:
    with sqlite3.connect(own_file_path(folder, Module.SYNCHRONISATION)) as connection:
        connection.execute(
            "INSERT OR REPLACE INTO store_room (id, writes, writes_since)"
            " VALUES (1, 'Full', '2030-01-07T10:00:00+00:00')"
        )


def _caller(role: Role) -> Caller:
    return next(caller for caller in CALLERS if caller.role is role)


class SpyingCalls:
    """Runs each call on the core with the operation's method behind a spy (C12 of D-1066).

    The local API shares its routes between the applications of a process, so the spy wraps the
    method where the route hands each call to the core, and the core's enforcement point still
    decides whether the method runs.

    Attributes:
        ran: The name of each operation whose method ran.
    """

    def __init__(self, calls: Calls) -> None:
        """Pass each call on to the core's calls."""
        self._calls = calls
        self.ran: list[str] = []

    async def run(self, operation: Operation, checked: OperationInput) -> object:
        """Run the call with a method that notes its run first."""
        method = operation.method

        def spy(*arguments: object, **named: object) -> object:
            self.ran.append(operation.name)
            return method(*arguments, **named)

        return await self._calls.run(dataclasses.replace(operation, method=spy), checked)


def _spied(api: Api) -> SpyingCalls:
    state = cast("FastAPI", api.client.app).state
    spying = SpyingCalls(state.calls)
    state.calls = spying
    return spying


_SPECIALTY: dict[str, object] = {
    "roles_to_grant": [],
    "roles_to_remove": [],
    "specialty": [],
    "status": None,
}
_ROLE_REMOVAL = {**_SPECIALTY, "specialty": None, "roles_to_remove": [Role.ANNOTATOR.value]}
_ACCESS_END = {**_SPECIALTY, "specialty": None, "status": PersonStatus.INACTIVE.value}


def _post(api: Api, operation: Operation, role: Role, changes: object) -> tuple[int, str]:
    body = body_of(operation, _caller(role))
    if changes is not None:
        body["changes"] = changes
    path = f"/{operation.module.value}/{operation.name}"
    response = api.client.post(path, json=body, headers=HEADERS)
    return response.status_code, response.text


@pytest.mark.parametrize(
    ("operation", "changes"),
    [("cancel_batch", None), ("create_person", None), ("update_person", _SPECIALTY)],
)
def test_a_command_outside_the_reserve_answers_507_and_never_runs(
    tmp_path: Path, operation: str, changes: object
) -> None:
    found = next(op for op in catalog_operations() if op.name == operation)
    with opened_api(tmp_path, FakeClock()) as api:
        _full_store(api.folder)
        calls = _spied(api)

        status, text = _post(api, found, Role.COORDINATOR, changes)

        assert status == 507
        assert json.loads(text) == {"exception": "CloudNeeded", "store": "Full"}
        assert not calls.ran


@pytest.mark.parametrize(
    ("operation", "role", "changes"),
    [
        ("list_notices", Role.ANNOTATOR, None),
        ("update_person", Role.COORDINATOR, _ROLE_REMOVAL),
        ("update_person", Role.COORDINATOR, _ACCESS_END),
        ("revoke_computer_key", Role.COORDINATOR, None),
    ],
)
def test_a_query_and_an_act_of_the_reserve_reach_their_module_while_the_store_is_full(
    tmp_path: Path, operation: str, role: Role, changes: object
) -> None:
    found = next(op for op in catalog_operations() if op.name == operation)
    with opened_api(tmp_path, FakeClock()) as api:
        _full_store(api.folder)
        calls = _spied(api)

        status, _ = _post(api, found, role, changes)

        assert status != 507
        assert calls.ran == [operation]
