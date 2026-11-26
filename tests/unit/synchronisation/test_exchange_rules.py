"""The rules of the exchange on time, keys, stamps and copies, each run over a fake cloud store.

Each test builds a world of its own, as test_exchange does, and checks one rule that no other
test holds: a wrong comparison in that rule would leave every other test green. The rules come
from the schedule (D-583), the stamps (D-597), the copies (D-601), the trust in keys (D-954) and
the replay of arrived records (D-1091).
"""

# pylint: disable=no-member  # World.store narrows the store's type by an isinstance check that Pylint does not follow.

import datetime as dt
from pathlib import Path
from typing import TYPE_CHECKING, Final

from pacha.shared_kernel.enumerations import SynchronisationTrigger
from pacha.shared_kernel.records import Verdict, encode_record
from pacha.shared_kernel.values import Fingerprint
from pacha.synchronisation.adapters.notaries import NotaryList
from pacha.synchronisation.exchange_sources import OwnKey
from pacha.synchronisation.exchange_store import FileState, ReceivedFile
from pacha.synchronisation.file_parts import last_line_of, with_stamps
from pacha.synchronisation.outgoing import FILE_STAMPS
from pacha.synchronisation.stamps import encode_stamp
from tests.support.clock import START, FakeClock
from tests.support.exchange_world import (
    SHARED,
    Computer,
    HalfWritingStore,
    Registry,
    World,
    world_in,
)
from tests.support.records import signer_for_test

if TYPE_CHECKING:
    from pydantic import JsonValue

REQUEST: Final = SynchronisationTrigger.REQUEST
CLOCK: Final = SynchronisationTrigger.CLOCK
_UPLOAD: Final = dt.timedelta(seconds=20)
_KEY_PREFIX: Final = 16


class _SlowStore(HalfWritingStore):
    """A store whose every upload takes 20 seconds of the trusted clock."""

    def __init__(self) -> None:
        super().__init__()
        self.clock: FakeClock | None = None

    def write_file(self, path: str, content: bytes) -> None:
        super().write_file(path, content)
        if self.clock is not None:
            self.clock.advance(_UPLOAD)


def _advance_to(world: World, instant: dt.datetime) -> None:
    world.advance((instant - world.clock.current) / dt.timedelta(minutes=1))


def _stored(world: World) -> list[str]:
    return sorted(world.store.files)


def _two_records_sent(world: World) -> Computer:
    """Send two records of a first computer, and give a second one that has received nothing."""
    sender, receiver = world.computer("nadia"), world.computer("iker")
    sender.append(2)
    sender.synchronise(REQUEST)
    return receiver


def _received_files(computer: Computer) -> list[int]:
    rows = computer.own.connection.execute(
        "SELECT received_files FROM exchange_log ORDER BY started_at"
    ).fetchall()
    return [int(count) for (count,) in rows]


def test_fifteen_minutes_count_from_the_start_of_the_last_send(tmp_path: Path) -> None:
    store = _SlowStore()
    with world_in(tmp_path, store) as world:
        store.clock = world.clock
        iker = world.computer("iker")
        iker.append()
        iker.synchronise(REQUEST)  # Starts at 9:30:00; its upload ends at 9:30:20.
        iker.append()

        _advance_to(world, START + dt.timedelta(minutes=15))
        iker.synchronise(CLOCK)
        _advance_to(world, START + dt.timedelta(minutes=20))

        assert len(_stored(world)) == 2
        assert iker.exchange.minutes_since_last_send() == 5


def test_a_file_of_another_key_under_this_computers_name_is_not_its_own(tmp_path: Path) -> None:
    with world_in(tmp_path) as world:
        iker = world.computer("iker")
        nadia = world.computer("nadia")
        sent = nadia.append(2)
        nadia.synchronise(REQUEST)
        (path,) = _stored(world)
        # Someone renames Nadia's file with the start of Iker's key (UC-10 E21): its first line
        # still names Nadia's key, so Iker's computer never counts it among its own files.
        renamed = path.replace(str(nadia.key)[:_KEY_PREFIX], str(iker.key)[:_KEY_PREFIX])
        world.store.files[renamed] = world.store.files.pop(path)

        for _ in range(2):  # The second exchange finds the file already judged.
            iker.append()
            world.advance()
            iker.synchronise(REQUEST)

        assert len(_stored(world)) == 3
        assert iker.outbox.records_for(SHARED) == []
        arrived = {arrival.record.identifier for arrival in iker.arrived()}
        assert {record.identifier for record in sent} <= arrived


def test_a_stamps_record_of_another_key_releases_no_waiting_file(tmp_path: Path) -> None:
    with world_in(tmp_path) as world:
        iker = world.computer("iker")
        nadia = world.computer("nadia")
        greta = world.computer("greta")
        iker.append(2)
        world.silence_notaries()
        iker.synchronise(REQUEST)
        world.silence_notaries(silent=False)
        world.advance()
        nadia.synchronise(REQUEST)
        (waiting,) = nadia.store.files_in(FileState.WAITING_FOR_STAMPS)
        assert waiting.fingerprint is not None
        # Greta's computer obtains valid stamps of Iker's file, which only Iker's computer may
        # carry (D-597), and sends them in a record of its own key.
        answers = NotaryList(world.notaries, world.stopwatch).stamp_fingerprint(waiting.fingerprint)
        stamps: list[JsonValue] = [encode_stamp(answer) for answer in answers]
        greta.outbox.append(greta.record(FILE_STAMPS, file=waiting.fingerprint, stamps=stamps))
        world.advance()
        greta.synchronise(REQUEST)

        world.advance()
        nadia.synchronise(REQUEST)

        assert [file.path for file in nadia.store.files_in(FileState.WAITING_FOR_STAMPS)] == [
            waiting.path
        ]
        assert [arrival.record.type for arrival in nadia.arrived()] == [FILE_STAMPS]


def test_a_copy_without_stamps_takes_the_arrival_of_its_accepted_file(tmp_path: Path) -> None:
    with world_in(tmp_path) as world:
        iker = _two_records_sent(world)
        (path,) = _stored(world)
        world.advance()
        iker.synchronise(REQUEST)
        (accepted,) = iker.store.files_in(FileState.ACCEPTED)
        # The copy's records arrived with the first copy, so a copy whose stamps someone removed
        # keeps the stamps of 9:30 as its arrival (D-601, D-694). The copy's own mark, rejected
        # under UC-10 E16, waits for task S3, so this test reads only the arrival.
        copy = "shared/records/2030-01-07/100000-copy.jsonl"
        world.store.write_file(copy, with_stamps(world.store.files[path], ()))

        world.advance()
        iker.synchronise(REQUEST)

        row = iker.store.file_at(copy)
        assert row is not None
        assert row.arrived_at == accepted.arrived_at == START


def test_an_exchange_judges_only_the_files_it_has_not_judged(tmp_path: Path) -> None:
    with world_in(tmp_path) as world:
        iker = _two_records_sent(world)

        for _ in range(2):
            world.advance()
            iker.synchronise(REQUEST)

        assert _received_files(iker) == [1, 0]


def test_a_file_with_one_stamp_keeps_it_and_waits_for_the_second(tmp_path: Path) -> None:
    with world_in(tmp_path) as world:
        iker = world.computer("iker")
        nadia = world.computer("nadia")
        iker.append(2)
        world.notaries[1].silent = True

        iker.synchronise(REQUEST)
        world.advance()
        nadia.synchronise(REQUEST)

        (path,) = _stored(world)
        # UC-10 E11 counts the file provisionally from its one stamp, so the stamp goes up.
        assert len(last_line_of(world.store.files[path]).stamps) == 1
        assert len(nadia.store.files_in(FileState.WAITING_FOR_STAMPS)) == 1
        assert not nadia.arrived()


def test_no_stamps_record_is_queued_until_two_notaries_answer(tmp_path: Path) -> None:
    with world_in(tmp_path) as world:
        iker = world.computer("iker")
        iker.append(2)
        world.silence_notaries()
        iker.synchronise(REQUEST)
        world.notaries[0].silent = False

        world.advance()
        iker.synchronise(REQUEST)
        alone = [r for r in iker.outbox.records_for(SHARED) if r.type == FILE_STAMPS]
        world.notaries[1].silent = False
        world.advance()
        iker.synchronise(REQUEST)

        assert not alone
        (queued,) = [r for r in iker.outbox.records_for(SHARED) if r.type == FILE_STAMPS]
        assert isinstance(queued.body["stamps"], list)
        assert len(queued.body["stamps"]) == 2


def test_an_earlier_copy_of_a_record_replaces_a_later_one_that_came_first(
    tmp_path: Path,
) -> None:
    with world_in(tmp_path) as world:
        iker = world.computer("iker")
        record = iker.record()
        late, early = _settled("late", "b" * 64), _settled("early", "a" * 64)
        refused = record.model_copy(update={"verdict": Verdict.NOT_COUNTED, "reason": "blanked"})

        first = iker.store.settle(late, [refused], START + dt.timedelta(minutes=10))
        second = iker.store.settle(early, [record], START + dt.timedelta(minutes=5))

        # The copy with the earliest stamp counts, wherever it arrived in the order (D-601).
        (arrival,) = iker.arrived()
        assert (first, second) == (1, 0)
        assert arrival.key.stamp == START + dt.timedelta(minutes=5)
        assert arrival.record.verdict is Verdict.COUNTS
        row = iker.own.connection.execute("SELECT file FROM record").fetchone()
        assert row == (early.fingerprint,)
        assert iker.own.connection.execute("SELECT COUNT(*) FROM refused_act").fetchone() == (0,)


def test_an_arrived_record_reads_back_with_the_json_values_of_its_line(tmp_path: Path) -> None:
    with world_in(tmp_path) as world:
        iker = world.computer("iker")
        record = iker.record("Invented", join_code=False, count=0)

        iker.store.settle(_settled("one", "c" * 64), [record], START)

        # A false that came back as 0 would fail a strict body model, and so a replay (D-1091).
        (arrival,) = iker.arrived()
        assert encode_record(arrival.record) == encode_record(record)


def test_this_computers_own_key_is_trusted_before_any_record_names_it() -> None:
    mine, other = signer_for_test(), signer_for_test()
    registry = Registry()
    registry.add(other)
    keys = OwnKey(mine, registry)

    assert keys.public_key_of(mine.key) == mine.public_key()
    assert keys.public_key_of(other.key) == other.public_key()
    assert OwnKey(mine, Registry()).public_key_of(other.key) is None


def _settled(name: str, fingerprint: str) -> ReceivedFile:
    return ReceivedFile(
        path=f"shared/records/2030-01-07/{name}.jsonl",
        key=None,
        folder=None,
        number=None,
        fingerprint=Fingerprint(fingerprint),
        state=FileState.WAITING_FOR_STAMPS,
        reason=None,
        arrived_at=None,
        seen_at=START,
        content=None,
    )
