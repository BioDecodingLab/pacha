"""A store that refuses writes or keeps only its reserve, through rclone and the local API (D-594).

The store is a folder of the test behind rclone's remote control, so no test reaches the network
(D-1119). A fake reads the room, since no test can fill a disk. The local API runs over a real
core whose Synchronisation file holds the store's state.
"""

import shutil
import sqlite3
import uuid
from collections.abc import Iterator
from pathlib import Path

import pytest

from pacha.local_api.operations import catalog_operations
from pacha.shared_kernel.enumerations import NoticeKind, Role, StoreWrites, SynchronisationTrigger
from pacha.shared_kernel.files import Module, OwnFile, own_file_path, to_column
from pacha.shared_kernel.identifiers import PersonId
from pacha.shared_kernel.views import OwnerFile, StoreRoomView
from pacha.synchronisation.adapters.rclone import RcloneControl, RcloneDaemon, RcloneStore
from pacha.synchronisation.exchange_store import ExchangeOutcome
from pacha.synchronisation.room_ports import Room
from pacha.synchronisation.store_room import RoomPolicy
from tests.support.catalog_calls import CALLERS, HEADERS, body_of, opened_api
from tests.support.clock import FakeClock
from tests.support.exchange_world import PERSON, SHARED, RoomWatchParts, world_in
from tests.support.role_grants import grant_row

REQUEST = SynchronisationTrigger.REQUEST
ROOMY = Room(free=10**12, total=10**13)


class FakeRoom:
    """Gives a set room and item count, as a storage would report them."""

    def __init__(self, room: Room, items: int = 0, limit: int | None = None) -> None:
        """Start with the room, the items and the limit that the test sets."""
        self.reading = room
        self.counted = items
        self.limit = limit
        self.counts = 0

    def item_limit(self) -> int | None:
        """Give the set limit."""
        return self.limit

    def room(self, folder: str) -> Room:
        """Give the set room."""
        del folder
        return self.reading

    def items(self, folder: str) -> int:
        """Give the set count, and note that a count ran."""
        del folder
        self.counts += 1
        return self.counted


class KeptNotices:
    """Keeps each notice that the exchange hands to the shell."""

    def __init__(self) -> None:
        """Start with no notice."""
        self.told: set[tuple[PersonId, NoticeKind, str | None, str]] = set()

    def tell(self, person: PersonId, kind: NoticeKind, text: str | None, episode: str) -> None:
        """Keep the notice."""
        self.told.add((person, kind, text, episode))


@pytest.fixture(scope="module")
def rclone_control(tmp_path_factory: pytest.TempPathFactory) -> Iterator[RcloneControl]:
    binary = shutil.which("rclone")
    assert binary is not None, "the exchange's tests need rclone on the PATH (D-263)"
    with RcloneDaemon(Path(binary), tmp_path_factory.mktemp("rclone") / "rclone.conf") as control:
        yield control


def _writes(folder: Path) -> StoreWrites:
    return StoreRoomView(OwnerFile.of(folder, Module.SYNCHRONISATION)).writes()


def _make_coordinator(own: OwnFile) -> None:
    row = {"id": str(uuid.uuid4()), **grant_row(PERSON, Role.COORDINATOR)}
    columns = ", ".join(f'"{name}"' for name in row)
    marks = ", ".join("?" * len(row))
    query = f"INSERT INTO role_grant ({columns}) VALUES ({marks})"  # noqa: S608  # Test's columns.
    with own.transaction() as connection:
        connection.execute(query, tuple(to_column(value) for value in row.values()))


def test_a_store_that_refuses_the_writes_keeps_the_answers_and_sets_the_state(
    rclone_control: RcloneControl, tmp_path: Path
) -> None:
    store = tmp_path / "store"
    store.mkdir()
    with world_in(tmp_path / "world", RcloneStore(rclone_control, str(store))) as world:
        iker = world.computer("iker", room=RoomWatchParts(FakeRoom(ROOMY)))
        iker.append(2)
        store.chmod(0o555)
        try:
            iker.synchronise(REQUEST)
        finally:
            store.chmod(0o755)

        assert iker.store.last_outcome(iker.key) is ExchangeOutcome.REFUSED
        assert len(iker.outbox.records_for(SHARED)) == 2
        assert _writes(iker.folder) is StoreWrites.REFUSED

        iker.synchronise(REQUEST)

        assert iker.outbox.records_for(SHARED) == []
        assert _writes(iker.folder) is StoreWrites.ACCEPTED


def test_only_the_reserve_left_holds_the_answers_and_sends_the_revocation(
    rclone_control: RcloneControl, tmp_path: Path
) -> None:
    store = tmp_path / "store"
    store.mkdir()
    room = FakeRoom(Room(free=RoomPolicy().reserve_bytes, total=10**12))
    with world_in(tmp_path / "world", RcloneStore(rclone_control, str(store))) as world:
        iker = world.computer("iker", room=RoomWatchParts(room))
        answers = iker.append(2)
        iker.outbox.append(iker.record("ComputerKeyRevocation"))

        iker.synchronise(REQUEST)

        waiting = {record.identifier for record in iker.outbox.records_for(SHARED)}
        assert waiting == {answer.identifier for answer in answers}
        assert len(list(store.rglob("*.jsonl"))) == 1
        assert _writes(iker.folder) is StoreWrites.RESERVE_ONLY


def test_a_coordinator_hears_once_of_the_items_that_remain_and_of_the_full_store(
    tmp_path: Path,
) -> None:
    room = FakeRoom(ROOMY, items=400_000, limit=500_000)
    notices = KeptNotices()
    with world_in(tmp_path / "world") as world:
        greta = world.computer("greta", room=RoomWatchParts(room, notices))
        _make_coordinator(greta.own)

        greta.synchronise(REQUEST)
        greta.synchronise(REQUEST)

        assert room.counts == 1
        assert {(kind, text) for _, kind, text, _ in notices.told} == {
            (NoticeKind.ITEMS_REMAINING, "100000")
        }
        room.counted = 500_000 - RoomPolicy().reserve_items
        world.advance(minutes=61)

        greta.synchronise(REQUEST)

        assert (NoticeKind.STORE_FULL, None) in {(kind, text) for _, kind, text, _ in notices.told}
        assert _writes(greta.folder) is StoreWrites.RESERVE_ONLY


def _full_store(folder: Path) -> None:
    with sqlite3.connect(own_file_path(folder, Module.SYNCHRONISATION)) as connection:
        connection.execute(
            "INSERT OR REPLACE INTO store_room (id, writes, writes_since)"
            " VALUES (1, 'Full', '2030-01-07T10:00:00+00:00')"
        )


def _caller(role: Role) -> object:
    return next(caller for caller in CALLERS if caller.role is role)


@pytest.mark.parametrize(
    ("operation", "role"),
    [("cancel_batch", Role.COORDINATOR), ("create_person", Role.COORDINATOR)],
)
def test_a_command_outside_the_reserve_answers_507_and_saves_nothing(
    tmp_path: Path, operation: str, role: Role
) -> None:
    found = next(op for op in catalog_operations() if op.name == operation)
    with opened_api(tmp_path, FakeClock()) as api:
        _full_store(api.folder)
        before = own_file_path(api.folder, Module.SYNCHRONISATION).stat().st_mtime_ns

        response = api.client.post(
            f"/{found.module.value}/{operation}",
            json=body_of(found, _caller(role)),  # type: ignore[arg-type]  # The callers are Caller.
            headers=HEADERS,
        )

        assert response.status_code == 507
        assert response.json() == {"exception": "CloudNeeded", "store": "Full"}
        assert own_file_path(api.folder, Module.SYNCHRONISATION).stat().st_mtime_ns == before


@pytest.mark.parametrize(
    ("operation", "role"),
    [("list_notices", Role.ANNOTATOR), ("revoke_computer_key", Role.COORDINATOR)],
)
def test_a_query_and_an_act_of_the_reserve_pass_the_full_store(
    tmp_path: Path, operation: str, role: Role
) -> None:
    found = next(op for op in catalog_operations() if op.name == operation)
    with opened_api(tmp_path, FakeClock()) as api:
        _full_store(api.folder)

        response = api.client.post(
            f"/{found.module.value}/{operation}",
            json=body_of(found, _caller(role)),  # type: ignore[arg-type]  # The callers are Caller.
            headers=HEADERS,
        )

        assert response.status_code != 507
