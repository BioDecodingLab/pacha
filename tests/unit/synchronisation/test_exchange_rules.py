"""The rules of the exchange on time, keys, stamps and copies, each run over a fake cloud store.

Each test builds a world of its own, as test_exchange does, and checks one rule that no other
test holds: a wrong comparison in that rule would leave every other test green. The rules come
from the schedule (D-583), the stamps (D-597), the copies (D-601), the trust in keys (D-954) and
the replay of arrived records (D-1091).
"""

# pylint: disable=no-member  # World.store narrows the store's type by an isinstance check that Pylint does not follow.

import datetime as dt
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING, Final

from pacha.shared_kernel.enumerations import SynchronisationTrigger
from pacha.shared_kernel.records import Verdict, encode_record, fingerprint_of
from pacha.synchronisation.adapters.notaries import NotaryList
from pacha.synchronisation.exchange_sources import OwnKey
from pacha.synchronisation.exchange_store import Dating, FileState, ReadRecord
from pacha.synchronisation.file_parts import last_line_of, with_stamps
from pacha.synchronisation.records import FILE_STAMPS
from pacha.synchronisation.stamps import decode_stamp, encode_stamp
from tests.support.clock import START, FakeClock
from tests.support.exchange_world import (
    SHARED,
    Computer,
    HalfWritingStore,
    Registry,
    World,
    waiting_file,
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


def _sent_while_no_notary_answers(world: World) -> tuple[Computer, str]:
    """Send two records of a first computer without stamps, and give it with the file's path."""
    author = world.computer("iker")
    author.append(2)
    world.silence_notaries()
    author.synchronise(REQUEST)
    (path,) = _stored(world)
    return author, path


def _stamp_by_next_file(world: World, author: Computer) -> None:
    """Let the notaries answer again, so that the author's next file carries the stamps (D-597)."""
    world.silence_notaries(silent=False)
    world.advance()
    author.synchronise(REQUEST)  # Obtains the stamps and queues them.
    world.advance()
    author.synchronise(REQUEST)  # Sends the next file, which carries them.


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
        # keeps the stamps of 9:30 as its arrival (D-601, D-694), marked rejected (UC-10 E16).
        copy = "shared/records/2030-01-07/100000-copy.jsonl"
        world.store.write_file(copy, with_stamps(world.store.files[path], ()))

        world.advance()
        iker.synchronise(REQUEST)

        row = iker.store.file_at(copy)
        assert row is not None
        assert row.arrived_at == accepted.arrived_at == START
        assert row.state is FileState.REJECTED


def test_a_byte_copy_of_a_file_stamped_by_its_next_file_is_repeated_whenever_it_is_seen(
    tmp_path: Path,
) -> None:
    with world_in(tmp_path) as world:
        iker, path = _sent_while_no_notary_answers(world)
        nadia, greta = world.computer("nadia"), world.computer("greta")
        copy = "shared/records/2030-01-08/copy.jsonl"
        world.store.write_file(copy, world.store.files[path])
        world.advance()
        nadia.synchronise(REQUEST)  # Sees the file and its copy while both wait.
        _stamp_by_next_file(world, iker)

        world.advance()
        nadia.synchronise(REQUEST)
        greta.synchronise(REQUEST)

        # Nadia's computer saw the copy before the stamps and Greta's only after them, and both
        # mark the same bytes repeated (UC-10 E17, D-601).
        for computer in (nadia, greta):
            original, repeated = computer.store.file_at(path), computer.store.file_at(copy)
            assert original is not None
            assert repeated is not None
            assert (original.state, repeated.state) == (FileState.ACCEPTED, FileState.REPEATED)
        assert len(greta.arrived()) == len(nadia.arrived()) == 3


def test_a_file_that_arrives_after_the_file_with_its_stamps_counts_from_those_stamps(
    tmp_path: Path,
) -> None:
    with world_in(tmp_path) as world:
        iker, path = _sent_while_no_notary_answers(world)
        nadia = world.computer("nadia")
        held = world.store.files.pop(path)
        _stamp_by_next_file(world, iker)
        # Iker's computer uploads the missing file again once it holds it (UC-10 E14.2), so the
        # test takes that copy away too, and the stamps reach Nadia's computer first.
        for repaired in [name for name, content in world.store.files.items() if content == held]:
            del world.store.files[repaired]
        world.advance()
        nadia.synchronise(REQUEST)  # Receives the stamps before the file that they stamp.
        world.store.write_file(path, held)

        world.advance()
        nadia.synchronise(REQUEST)

        # The two files reached Nadia's computer in the other order, and its records match
        # those of the author's computer, in the same arrival order (D-597, D-694).
        row = nadia.store.file_at(path)
        assert row is not None
        assert row.state is FileState.ACCEPTED
        assert [a.record.identifier for a in nadia.arrived()] == [
            a.record.identifier for a in iker.arrived()
        ]
        assert len(nadia.arrived()) == 3


def _copy_of_a_lost_original(world: World, *, kept: bool) -> FileState:
    """Copy a file that waited for its stamps, lose the original, and judge the copy on Nadia's."""
    iker, path = _sent_while_no_notary_answers(world)
    nadia = world.computer("nadia")
    _stamp_by_next_file(world, iker)
    world.advance()
    nadia.synchronise(REQUEST)
    if not kept:
        # A computer that accepted the file before PACHA kept the bytes of accepted files.
        connection = nadia.store.held.connection()
        with nadia.own.transaction():
            connection.execute("DELETE FROM held.held_file")
    copy = "shared/records/2030-01-08/copy.jsonl"
    world.store.write_file(copy, world.store.files[path])
    world.store.remove_file(path)

    world.advance()
    nadia.synchronise(REQUEST)

    row = nadia.store.file_at(copy)
    assert row is not None
    assert len(nadia.arrived()) == 3
    return row.state


def test_a_copy_without_stamps_of_a_lost_original_is_repeated_by_the_held_bytes(
    tmp_path: Path,
) -> None:
    with world_in(tmp_path) as world:
        state = _copy_of_a_lost_original(world, kept=True)

    # Nadia's computer keeps the original's bytes, which equal the copy's (D-267, UC-10 E17).
    assert state is FileState.REPEATED


def test_a_copy_without_stamps_of_a_lost_original_stays_rejected(tmp_path: Path) -> None:
    with world_in(tmp_path) as world:
        state = _copy_of_a_lost_original(world, kept=False)

    # Without the original's bytes, nothing shows that the copy kept its stamps (UC-10 E16).
    assert state is FileState.REJECTED


def test_an_exchange_judges_only_the_files_it_has_not_judged(tmp_path: Path) -> None:
    with world_in(tmp_path) as world:
        iker = _two_records_sent(world)

        for _ in range(2):
            world.advance()
            iker.synchronise(REQUEST)

        assert _received_files(iker) == [1, 0]


def test_a_file_with_one_stamp_keeps_it_and_counts_provisionally_from_it(tmp_path: Path) -> None:
    with world_in(tmp_path) as world:
        iker = world.computer("iker")
        nadia = world.computer("nadia")
        iker.append(2)
        world.notaries[1].silent = True

        iker.synchronise(REQUEST)
        world.advance()
        nadia.synchronise(REQUEST)

        (path,) = _stored(world)
        # UC-10 E11.2 counts the file provisionally from its one stamp, so the stamp goes up.
        (stamp,) = last_line_of(world.store.files[path]).stamps
        (counted,) = nadia.store.files_in(FileState.ACCEPTED)
        assert counted.provisional is Dating.ONE_STAMP
        assert counted.arrived_at == decode_stamp(stamp).stamped_at
        assert len(nadia.arrived()) == 2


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
        late = replace(waiting_file("late", "b" * 64), key=iker.key)
        early = replace(waiting_file("early", "a" * 64), key=iker.key)
        refused = record.model_copy(update={"verdict": Verdict.NOT_COUNTED, "reason": "blanked"})

        line = encode_record(record)
        first = iker.store.settle(
            late, [ReadRecord(refused, fingerprint_of(line))], START + dt.timedelta(minutes=10)
        )
        second = iker.store.settle(early, [ReadRecord.read(line)], START + dt.timedelta(minutes=5))
        iker.store.judge_acts(world.acts, {})

        # The copy with the earliest stamp counts, wherever it arrived in the order (D-601).
        (arrival,) = iker.arrived()
        assert (first, second) == (1, 0)
        assert arrival.key.stamp == START + dt.timedelta(minutes=5)
        assert arrival.record.verdict is Verdict.COUNTS
        row = iker.own.connection.execute("SELECT file FROM record").fetchone()
        assert row == (early.fingerprint,)
        assert iker.own.connection.execute("SELECT COUNT(*) FROM refused_act").fetchone() == (0,)


def test_a_kept_record_counts_for_nothing_and_waits_for_the_bus_until_the_turn_judges_it(
    tmp_path: Path,
) -> None:
    with world_in(tmp_path) as world:
        iker = world.computer("iker")
        record = iker.record()
        file = replace(waiting_file("cut", "d" * 64), key=iker.key)
        iker.store.settle(file, [ReadRecord.read(encode_record(record))], START)
        left = iker.own.connection.execute("SELECT verdict, reason FROM record").fetchall()
        handed_before = iker.arrived()

        iker.incoming.receive()

        # A power cut after the file was kept leaves its record not counted and held from the
        # modules, and the next receiving turn judges it (D-577, D-370).
        assert left == [("not counted", "the arrival check of acts has not judged it yet")]
        assert not handed_before
        (arrival,) = iker.arrived()
        assert arrival.record.verdict is Verdict.COUNTS


def test_a_judgement_writes_only_the_verdicts_that_change(tmp_path: Path) -> None:
    with world_in(tmp_path) as world:
        iker = world.computer("iker")
        first, earlier = iker.record(), iker.record()
        late = replace(waiting_file("late", "e" * 64), key=iker.key)
        early = replace(waiting_file("early", "f" * 64), key=iker.key)
        iker.store.settle(late, [ReadRecord.read(encode_record(first))], START)
        judged_first = iker.store.judge_acts(world.acts, {})

        iker.store.settle(
            early, [ReadRecord.read(encode_record(earlier))], START - dt.timedelta(minutes=1)
        )
        judged_again = iker.store.judge_acts(world.acts, {})

        # The earlier file makes the pass judge the first record again, whose verdict stays.
        assert (judged_first, judged_again) == (1, 1)
        assert iker.store.judge_acts(world.acts, {}) == 0


def test_an_arrived_record_reads_back_with_the_json_values_of_its_line(tmp_path: Path) -> None:
    with world_in(tmp_path) as world:
        iker = world.computer("iker")
        record = iker.record("Invented", join_code=False, count=0)

        iker.store.settle(
            replace(waiting_file("one", "c" * 64), key=iker.key),
            [ReadRecord.read(encode_record(record))],
            START,
        )
        iker.store.judge_acts(world.acts, {})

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
