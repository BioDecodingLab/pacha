"""What each exchange packs and tells while the store's state lasts (D-591, D-594, D-890, D-891).

A computer exchanges over a fake store that can refuse each write, and a fake reading gives the
store's room and items. The tests check which answers wait in the outbox, and which local files go
up, while a refusal and a full store overlap or the reading fails. They also check that each
notice lists once for each episode of its state, and only for a coordinator (UC-10 E3.1, E3.2,
E27.1).
"""

from pathlib import Path

from pacha.shared_kernel.enumerations import NoticeKind, Role, StoreWrites, SynchronisationTrigger
from pacha.synchronisation.domain import ORGANISATION_FOLDER
from pacha.synchronisation.exchange_store import ExchangeOutcome
from pacha.synchronisation.ports import (
    CloudStoreError,
    CloudStoreFullError,
    CloudStoreRefusedError,
    CloudStoreUnreachableError,
)
from pacha.synchronisation.room_ports import Room
from pacha.synchronisation.store_room import RoomPolicy
from tests.support.exchange_world import PERSON, SHARED, HalfWritingStore, RoomWatchParts, world_in
from tests.support.store_room import (
    LITTLE_ROOM,
    RESERVE_LEFT,
    ROOMY,
    FakeRoom,
    KeptNotices,
    grant_role,
    make_coordinator,
    writes_of,
)

REQUEST = SynchronisationTrigger.REQUEST
ROOM_RUNNING_OUT = NoticeKind.ROOM_RUNNING_OUT
ITEMS_REMAINING = NoticeKind.ITEMS_REMAINING


class _SilencedRoom(FakeRoom):
    """A reading that fails once the test silences it, as ``RcloneRoom`` does when rclone fails.

    Attributes:
        silenced: True to fail every reading of the room.
    """

    silenced = False

    def room(self, folder: str) -> Room:
        """Give the set room, or fail while the reading is silenced."""
        if self.silenced:
            message = "rclone did not answer «operations/about»"
            raise CloudStoreError(message)
        return super().room(folder)


def _refused() -> Exception:
    return CloudStoreRefusedError("permission denied")


def _unreachable() -> Exception:
    return CloudStoreUnreachableError("no network")


def _sent(cloud: HalfWritingStore) -> list[bytes]:
    return [content for path, content in cloud.files.items() if path.endswith(".jsonl")]


def test_a_refusal_that_lasts_while_only_the_reserve_is_left_holds_the_answers_back(
    tmp_path: Path,
) -> None:
    cloud = HalfWritingStore()
    room = FakeRoom(ROOMY)
    with world_in(tmp_path / "world", cloud) as world:
        greta = world.computer("greta", room=RoomWatchParts(room, KeptNotices()))
        make_coordinator(greta.own, PERSON)
        cloud.refuse = _refused
        held = greta.append(1)
        greta.synchronise(REQUEST)
        refused = writes_of(greta.folder)
        # The store fills to its reserve while this computer's writes stay refused.
        room.reading = RESERVE_LEFT
        for _ in range(3):
            world.advance(minutes=20)
            held += greta.append(5)
            greta.synchronise(REQUEST)
        world.advance(minutes=20)
        cloud.refuse = None

        greta.synchronise(REQUEST)

        waiting = {record.identifier for record in greta.outbox.records_for(SHARED)}
        assert refused is StoreWrites.REFUSED
        assert waiting == {answer.identifier for answer in held}
        assert writes_of(greta.folder) is StoreWrites.RESERVE_ONLY
        assert greta.store.last_outcome(greta.key) is ExchangeOutcome.FULL


def test_files_packed_while_the_store_refuses_with_room_stay_local_once_only_the_reserve_is_left(
    tmp_path: Path,
) -> None:
    cloud = HalfWritingStore()
    room = FakeRoom(ROOMY)
    with world_in(tmp_path / "world", cloud) as world:
        greta = world.computer("greta", room=RoomWatchParts(room, KeptNotices()))
        cloud.refuse = _refused
        held = []
        for _ in range(3):
            held += greta.append(1)
            greta.synchronise(REQUEST)
            world.advance(minutes=5)
        packed = sorted((greta.folder / "outgoing").glob("*.jsonl"))
        cloud.refuse = None
        room.reading = RESERVE_LEFT
        held += greta.append(1)
        revocation = greta.record("ComputerKeyRevocation")
        greta.outbox.append(revocation)

        greta.synchronise(REQUEST)

        sent = _sent(cloud)
        waiting = {record.identifier for record in greta.outbox.records_for(SHARED)}
        assert len(packed) == 3
        assert sorted((greta.folder / "outgoing").glob("*.jsonl")) == packed
        assert waiting == {answer.identifier for answer in held}
        # The revocation's later file reaches the store first, so the held numbers of the
        # series read as missing until room returns (UC-10 E14).
        assert len(sent) == 1
        assert str(revocation.identifier).encode() in sent[0]
        assert writes_of(greta.folder) is StoreWrites.RESERVE_ONLY


def test_a_waiting_file_with_a_revocation_and_an_answer_goes_up_whole_with_only_the_reserve_left(
    tmp_path: Path,
) -> None:
    cloud = HalfWritingStore()
    room = FakeRoom(ROOMY)
    with world_in(tmp_path / "world", cloud) as world:
        greta = world.computer("greta", room=RoomWatchParts(room, KeptNotices()))
        (answer,) = greta.append(1)
        revocation = greta.record("ComputerKeyRevocation")
        greta.outbox.append(revocation)
        cloud.refuse = _unreachable
        greta.synchronise(REQUEST)
        world.advance(minutes=20)
        room.reading = RESERVE_LEFT
        cloud.refuse = None

        greta.synchronise(REQUEST)

        sent = _sent(cloud)
        assert len(sent) == 1
        assert str(answer.identifier).encode() in sent[0]
        assert str(revocation.identifier).encode() in sent[0]
        assert greta.outbox.records_for(SHARED) == []
        assert writes_of(greta.folder) is StoreWrites.RESERVE_ONLY
        assert greta.store.last_outcome(greta.key) is ExchangeOutcome.FULL


def test_a_failed_reading_lets_the_writes_end_a_full_state_found_after_a_reserve_only_reading(
    tmp_path: Path,
) -> None:
    # The world keeps one watch for every exchange, so the reserve-only reading must not outlive
    # its exchange. A failed reading tells nothing of the room, so the Full state that a write
    # found sends every waiting file, and the writes decide (D-591).
    cloud = HalfWritingStore()
    room = _SilencedRoom(ROOMY)
    with world_in(tmp_path / "world", cloud) as world:
        greta = world.computer("greta", room=RoomWatchParts(room, KeptNotices()))
        answers = greta.append(2)
        cloud.refuse = _unreachable
        greta.synchronise(REQUEST)
        world.advance(minutes=20)
        room.reading = RESERVE_LEFT
        revocation = greta.record("ComputerKeyRevocation")
        greta.outbox.append(revocation)
        cloud.refuse = lambda: CloudStoreFullError("disk quota exceeded")
        greta.synchronise(REQUEST)
        found = writes_of(greta.folder)
        world.advance(minutes=20)
        cloud.refuse = None
        room.silenced = True

        greta.synchronise(REQUEST)

        sent = b"".join(_sent(cloud))
        assert found is StoreWrites.FULL
        assert greta.outbox.records_for(SHARED) == []
        assert all(str(record.identifier).encode() in sent for record in [*answers, revocation])
        assert writes_of(greta.folder) is StoreWrites.ACCEPTED
        assert greta.store.last_outcome(greta.key) is ExchangeOutcome.COMPLETED


def test_the_kept_full_state_holds_the_answers_back_when_the_room_reading_fails(
    tmp_path: Path,
) -> None:
    cloud = HalfWritingStore()
    room = _SilencedRoom(ROOMY)
    with world_in(tmp_path / "world", cloud) as world:
        greta = world.computer("greta", room=RoomWatchParts(room, KeptNotices()))
        held = greta.append(2)
        cloud.refuse = _unreachable
        greta.synchronise(REQUEST)
        world.advance(minutes=20)
        cloud.refuse = None
        room.reading = RESERVE_LEFT
        held += greta.append(3)
        greta.synchronise(REQUEST)
        world.advance(minutes=20)
        # The reading now fails, so only the state that the last exchange kept counts the store
        # as full (D-891).
        room.silenced = True
        held += greta.append(1)
        revocation = greta.record("ComputerKeyRevocation")
        greta.outbox.append(revocation)

        greta.synchronise(REQUEST)

        sent = _sent(cloud)
        waiting = {record.identifier for record in greta.outbox.records_for(SHARED)}
        assert waiting == {answer.identifier for answer in held}
        assert len(sent) == 1
        assert str(revocation.identifier).encode() in sent[0]
        assert writes_of(greta.folder) is StoreWrites.RESERVE_ONLY
        assert greta.store.last_outcome(greta.key) is ExchangeOutcome.FULL


def test_an_annotator_sees_the_full_store_in_the_outcome_and_lists_no_notice(
    tmp_path: Path,
) -> None:
    notices = KeptNotices()
    with world_in(tmp_path / "world") as world:
        greta = world.computer("greta", room=RoomWatchParts(FakeRoom(RESERVE_LEFT), notices))
        grant_role(greta.own, PERSON, Role.ANNOTATOR)

        greta.synchronise(REQUEST)

        assert greta.store.last_outcome(greta.key) is ExchangeOutcome.FULL
        assert not notices.told


def test_a_new_coordinator_hears_of_the_full_store_at_an_exchange_without_a_connection(
    tmp_path: Path,
) -> None:
    notices = KeptNotices()
    with world_in(tmp_path / "world") as world:
        greta = world.computer("greta", room=RoomWatchParts(FakeRoom(RESERVE_LEFT), notices))
        greta.synchronise(REQUEST)
        make_coordinator(greta.own, PERSON)
        world.advance()
        world.store.unreachable = True

        greta.synchronise(REQUEST)

        assert greta.store.last_outcome(greta.key) is ExchangeOutcome.UNREACHABLE
        assert notices.listed() == {(NoticeKind.STORE_FULL, None)}


def test_an_answer_saved_while_the_store_refuses_goes_up_once_the_writes_return(
    tmp_path: Path,
) -> None:
    cloud = HalfWritingStore()
    with world_in(tmp_path / "world", cloud) as world:
        greta = world.computer("greta", room=RoomWatchParts(FakeRoom(ROOMY), KeptNotices()))
        greta.append(1)
        cloud.refuse = _refused
        greta.synchronise(REQUEST)
        world.advance(minutes=20)
        (answer,) = greta.append(1)
        refused = writes_of(greta.folder)
        cloud.refuse = None

        greta.synchronise(REQUEST)

        sent = b"".join(content for path, content in cloud.files.items() if path.endswith(".jsonl"))
        assert refused is StoreWrites.REFUSED
        assert greta.outbox.records_for(SHARED) == []
        assert str(answer.identifier).encode() in sent
        assert writes_of(greta.folder) is StoreWrites.ACCEPTED


def test_little_room_warns_once_until_room_returns_and_a_new_fall_warns_again(
    tmp_path: Path,
) -> None:
    room = FakeRoom(LITTLE_ROOM)
    notices = KeptNotices()
    with world_in(tmp_path / "world") as world:
        greta = world.computer("greta", room=RoomWatchParts(room, notices))
        make_coordinator(greta.own, PERSON)
        greta.synchronise(REQUEST)
        world.advance(minutes=20)
        greta.synchronise(REQUEST)
        warned = notices.episodes(ROOM_RUNNING_OUT)
        world.advance(minutes=20)
        room.reading = ROOMY
        greta.synchronise(REQUEST)
        world.advance(minutes=20)
        room.reading = LITTLE_ROOM

        greta.synchronise(REQUEST)

        assert len(warned) == 1
        assert len(notices.episodes(ROOM_RUNNING_OUT)) == 2
        assert notices.episodes(NoticeKind.STORE_FULL) == set()
        assert writes_of(greta.folder) is StoreWrites.ACCEPTED


def test_a_coordinator_hears_once_of_the_items_that_remain_and_of_the_full_store(
    tmp_path: Path,
) -> None:
    room = FakeRoom(ROOMY, items=400_000, limit=500_000)
    notices = KeptNotices()
    with world_in(tmp_path / "world") as world:
        greta = world.computer("greta", room=RoomWatchParts(room, notices))
        make_coordinator(greta.own, PERSON)

        greta.synchronise(REQUEST)
        greta.synchronise(REQUEST)

        assert room.counts == 1
        assert notices.listed() == {(NoticeKind.ITEMS_REMAINING, "100000")}
        room.counted = 500_000 - RoomPolicy().reserve_items
        world.advance(minutes=61)

        greta.synchronise(REQUEST)

        assert (NoticeKind.STORE_FULL, None) in notices.listed()
        assert writes_of(greta.folder) is StoreWrites.RESERVE_ONLY


def test_the_room_and_the_items_are_those_of_the_whole_organisation_s_folder(
    tmp_path: Path,
) -> None:
    # The items of every folder count towards the storage's limit, those of the coordinators'
    # folder included, so a count of the shared folder alone would warn too late (D-890).
    room = FakeRoom(ROOMY, items=1, limit=500_000)
    with world_in(tmp_path / "world") as world:
        greta = world.computer("greta", room=RoomWatchParts(room, KeptNotices()))

        greta.synchronise(REQUEST)

    assert room.asked == [ORGANISATION_FOLDER, ORGANISATION_FOLDER]


def test_counts_an_hour_apart_list_one_notice_of_the_items_that_remain(tmp_path: Path) -> None:
    room = FakeRoom(ROOMY, items=400_000, limit=500_000)
    notices = KeptNotices()
    with world_in(tmp_path / "world") as world:
        greta = world.computer("greta", room=RoomWatchParts(room, notices))
        make_coordinator(greta.own, PERSON)
        greta.synchronise(REQUEST)
        world.advance(minutes=61)
        room.counted = 400_100

        greta.synchronise(REQUEST)

        assert room.counts == 2
        assert notices.listed() == {(ITEMS_REMAINING, "100000")}


def test_a_count_under_the_share_ends_the_notice_and_a_new_rise_lists_a_second(
    tmp_path: Path,
) -> None:
    # Emptying the trash of a shared drive lowers its count of items (D-890).
    room = FakeRoom(ROOMY, items=400_000, limit=500_000)
    notices = KeptNotices()
    with world_in(tmp_path / "world") as world:
        greta = world.computer("greta", room=RoomWatchParts(room, notices))
        make_coordinator(greta.own, PERSON)
        greta.synchronise(REQUEST)
        world.advance(minutes=61)
        room.counted = 300_000
        greta.synchronise(REQUEST)
        # Under the share, the next count waits a day (D-890).
        world.advance(minutes=24 * 60 + 1)
        room.counted = 410_000

        greta.synchronise(REQUEST)

        assert room.counts == 3
        assert notices.listed() == {(ITEMS_REMAINING, "100000"), (ITEMS_REMAINING, "90000")}
