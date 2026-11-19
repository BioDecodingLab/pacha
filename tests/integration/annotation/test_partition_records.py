"""The partition records against the real SQLite file, the bus and the record files.

The tests run the commands of UC-06 through the real outbox and subscriber, then check what
arrival does with the records: which of two colliding locks holds (D-535), that a replay of the
arrived records rebuilds the live rows (C52 of D-1079, D-694), and that the records of an act
leave in a signed record file that the Rust check accepts (D-581, D-1046).
"""

import datetime as dt
import tempfile
import uuid
from pathlib import Path

import pytest
from hypothesis import example, given
from hypothesis import strategies as st

from pacha.annotation.subscriber import AnnotationSubscriber
from pacha.annotation.tables import open_own_file
from pacha.shared_kernel.bus import RecordBus
from pacha.shared_kernel.files import database_digest
from pacha.shared_kernel.identifiers import (
    ObservationFieldId,
    PartitionLockId,
    PersonId,
    SequenceId,
    StationId,
)
from pacha.shared_kernel.records import Verdict, new_record_id
from tests.support.annotation import (
    REQUEST_SIZE,
    PartitionWorld,
    proposed_annotation,
    station_scope,
)
from tests.support.annotation_records import replayed_digest, write_and_check
from tests.support.bus import History, Waiting, arrival
from tests.support.record_check import FileVerdict
from tests.support.records import signer_for_test

_FIRST = PersonId(uuid.UUID(int=1))
_SECOND = PersonId(uuid.UUID(int=2))
_FIELD = ObservationFieldId(uuid.UUID(int=7))
_SEQUENCES = tuple(SequenceId(uuid.uuid4()) for _ in range(6))


def _holders(world: PartitionWorld) -> list[str]:
    return [str(row[0]) for row in world.rows("SELECT holder FROM partition_lock ORDER BY id")]


def test_the_lock_whose_record_arrived_first_holds_whatever_order_computers_handled_them() -> None:
    @given(order=st.permutations([0, 1]))
    def check(order: list[int]) -> None:
        with tempfile.TemporaryDirectory() as folder, PartitionWorld.open(Path(folder)) as world:
            scope = station_scope(StationId(uuid.uuid4()))
            records = [
                world.foreign_lock(_FIRST, scope, *_SEQUENCES[:3]),
                world.foreign_lock(_SECOND, scope, *_SEQUENCES[2:5]),
            ]
            # Both computers wrote their lock before either saw the other's; the cloud store
            # received the lock of the person at order[0] first (UC-06 main.2).
            for number in order:
                world.history.land(arrival(records[number], order.index(number) + 1))
            world.bus.catch_up()

            assert _holders(world) == [str(records[order[0]].author)]

    check()  # pylint: disable=no-value-for-parameter  # Hypothesis supplies the order.


def test_an_earlier_arrival_blocks_a_later_lock_made_within_ten_minutes_of_it() -> None:
    @given(gap=st.integers(min_value=0, max_value=1500), order=st.permutations([0, 1]))
    @example(gap=599, order=[0, 1])
    @example(gap=600, order=[0, 1])
    def check(gap: int, order: list[int]) -> None:
        with tempfile.TemporaryDirectory() as folder, PartitionWorld.open(Path(folder)) as world:
            scope = station_scope(StationId(uuid.uuid4()))
            first = world.foreign_lock(_FIRST, scope, *_SEQUENCES[:3])
            world.clock.advance(dt.timedelta(seconds=gap))
            second = world.foreign_lock(_SECOND, scope, *_SEQUENCES[2:5])
            records = [first, second]
            for number in order:
                world.history.land(arrival(records[number], order.index(number) + 1))
            world.bus.catch_up()

            # The later lock lapses the earlier one for good at 10 minutes (D-904); a lock
            # made earlier that arrives later never beats the one that arrived first.
            earlier_arrived_first = order == [0, 1]
            expected = (
                [str(_FIRST), str(_SECOND)]
                if earlier_arrived_first and gap >= 600
                else [str(records[order[0]].author)]
            )
            assert sorted(_holders(world)) == sorted(expected)

    check()  # pylint: disable=no-value-for-parameter  # Hypothesis supplies the cases.


def test_a_lock_that_only_waits_never_decides_a_collision() -> None:
    with tempfile.TemporaryDirectory() as folder, PartitionWorld.open(Path(folder)) as world:
        first_scope, second_scope = (station_scope(StationId(uuid.uuid4())) for _ in range(2))
        world.cover(first_scope, *_SEQUENCES[:3])
        second = world.foreign_lock(_SECOND, second_scope, *_SEQUENCES[2:5])
        world.service.lock_partition(
            _FIRST, PartitionLockId(new_record_id(world.clock.now())), first_scope
        )

        # The rival's record reached the cloud store first, while this computer's own lock
        # still waited.
        world.arrive(second)
        assert len(_holders(world)) == 2
        world.arrive(*world.outbox.appended[0])

        assert _holders(world) == [str(_SECOND)]


def test_a_record_that_lands_before_the_checkpoint_gives_the_lock_to_the_earlier_arrival() -> None:
    with tempfile.TemporaryDirectory() as folder, PartitionWorld.open(Path(folder)) as world:
        scope = station_scope(StationId(uuid.uuid4()))
        first = world.foreign_lock(_FIRST, scope, *_SEQUENCES[:3])
        second = world.foreign_lock(_SECOND, scope, *_SEQUENCES[2:5])
        world.history.land(arrival(first, 5))
        world.bus.catch_up()
        assert _holders(world) == [str(_FIRST)]

        # the rival's file carries an earlier stamp but reached this computer later (D-597).
        world.history.land(arrival(second, 3))
        world.bus.catch_up()

        assert _holders(world) == [str(_SECOND)]


def test_a_replay_of_the_arrived_records_rebuilds_the_rows_of_the_live_file(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path / "live") as live:
        scope = station_scope(StationId(uuid.uuid4()))
        live.cover(scope, *_SEQUENCES)
        lock = PartitionLockId(new_record_id(live.clock.now()))
        live.service.lock_partition(_FIRST, lock, scope)
        live.service.accept_partition(
            _FIRST,
            lock,
            [
                proposed_annotation(_SEQUENCES[:3], frozenset({_FIELD}), key="a"),
                proposed_annotation(_SEQUENCES[3:], frozenset({_FIELD}), blind=True, key="b"),
            ],
            REQUEST_SIZE,
        )
        written = [record for act in live.outbox.appended for record in act]
        live.arrive(*written)

        history = History()
        (tmp_path / "rebuilt").mkdir()
        with open_own_file(tmp_path / "rebuilt") as rebuilt:
            bus = RecordBus(history, Waiting(history))
            bus.subscribe(AnnotationSubscriber(rebuilt).subscriber)
            for minute, record in enumerate(written, start=1):
                history.land(arrival(record, minute))
            bus.catch_up()

            assert database_digest(rebuilt.connection) == database_digest(live.own.connection)
            assert len(rebuilt.connection.execute("SELECT 1 FROM batch_membership").fetchall()) == 6


def test_a_replay_of_the_arrived_records_gives_each_batch_the_lock_that_made_it(
    tmp_path: Path,
) -> None:
    with PartitionWorld.open(tmp_path / "live") as live:
        scope = station_scope(StationId(uuid.uuid4()))
        live.cover(scope, *_SEQUENCES)
        lock = PartitionLockId(new_record_id(live.clock.now()))
        live.service.lock_partition(_FIRST, lock, scope)
        live.service.accept_partition(
            _FIRST,
            lock,
            [
                proposed_annotation(_SEQUENCES[:3], frozenset({_FIELD}), key="a"),
                proposed_annotation(_SEQUENCES[3:], frozenset({_FIELD}), key="b"),
            ],
            REQUEST_SIZE,
        )
        written = [record for act in live.outbox.appended for record in act]
        live.arrive(*written)
        assert live.rows("SELECT partition_lock FROM batch") == [(str(lock),)] * 2

        # The digest covers the column, so a replay that left it empty would differ from the
        # live file, where the column names the lock (the planner's ruling of 19 November 2026
        # under D-1114).
        replayed = replayed_digest(tmp_path / "rebuilt", written)

        assert replayed == database_digest(live.own.connection)


def test_a_removal_that_waits_never_changes_what_a_later_arrival_meets(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path / "live") as live:
        scope = station_scope(StationId(uuid.uuid4()))
        live.cover(scope, *_SEQUENCES)
        lock = PartitionLockId(new_record_id(live.clock.now()))
        live.service.lock_partition(_FIRST, lock, scope)
        first = live.outbox.appended[0][0]
        live.arrive(first)
        live.service.accept_partition(
            _FIRST, lock, [proposed_annotation(_SEQUENCES[:3], frozenset({_FIELD}))], REQUEST_SIZE
        )
        accepted = list(live.outbox.appended[1])
        # The other coordinator's lock arrives while the author's removal still waits.
        rival = live.foreign_lock(_SECOND, scope, *_SEQUENCES)
        live.arrive(rival)
        assert _holders(live) == [str(_FIRST)]
        live.arrive(*accepted)

        replayed = replayed_digest(tmp_path / "rebuilt", [first, rival, *accepted])

        assert replayed == database_digest(live.own.connection)
        assert _holders(live) == []


@pytest.mark.parametrize("ending", ["abandon", "accept"])
def test_a_lock_that_loses_on_arrival_takes_the_row_of_the_removal_that_waited(
    tmp_path: Path, ending: str
) -> None:
    with PartitionWorld.open(tmp_path / "live") as live:
        scope = station_scope(StationId(uuid.uuid4()))
        live.cover(scope, *_SEQUENCES)
        # The other coordinator locks first. Her computer has not received that lock when she
        # locks the same station 30 seconds later (UC-06 step 4).
        rival = live.foreign_lock(_SECOND, scope, *_SEQUENCES)
        live.clock.advance(dt.timedelta(seconds=30))
        lock = PartitionLockId(new_record_id(live.clock.now()))
        live.service.lock_partition(_FIRST, lock, scope)
        (own_lock,) = live.outbox.appended[0]
        if ending == "abandon":
            live.service.abandon_partition(_FIRST, lock)
        else:
            live.service.accept_partition(
                _FIRST,
                lock,
                [proposed_annotation(_SEQUENCES[:3], frozenset({_FIELD}))],
                REQUEST_SIZE,
            )
        ended = list(live.outbox.appended[1])
        assert len(live.rows("SELECT id FROM removal_record")) == 1

        # Her lock and her removal both waited while the other lock arrived first, so her lock
        # loses on arrival, and her removal then arrives and finds nothing to end.
        live.arrive(rival)
        live.arrive(own_lock)
        live.arrive(*ended)

        replayed = replayed_digest(tmp_path / "rebuilt", [rival, own_lock, *ended])
        assert live.rows("SELECT id FROM removal_record") == []
        assert _holders(live) == [str(_SECOND)]
        assert replayed == database_digest(live.own.connection)


def test_a_lock_that_does_not_count_takes_the_row_of_the_removal_that_waited(
    tmp_path: Path,
) -> None:
    with PartitionWorld.open(tmp_path / "live") as live:
        scope = station_scope(StationId(uuid.uuid4()))
        live.cover(scope, *_SEQUENCES)
        lock = PartitionLockId(new_record_id(live.clock.now()))
        live.service.lock_partition(_FIRST, lock, scope)
        (own_lock,) = live.outbox.appended[0]
        live.service.abandon_partition(_FIRST, lock)
        ended = list(live.outbox.appended[1])
        assert len(live.rows("SELECT id FROM removal_record")) == 1

        # Her lock and her removal both waited while the arrival check refused her lock, so
        # her removal then arrives and finds nothing to end.
        live.arrive(own_lock, verdict=Verdict.NOT_COUNTED)
        live.arrive(*ended)

        replayed = replayed_digest(tmp_path / "rebuilt", [own_lock, *ended], refused=(own_lock,))
        assert live.rows("SELECT id FROM removal_record") == []
        assert replayed == database_digest(live.own.connection)


def test_a_lock_that_does_not_count_leaves_the_row_of_a_removal_that_arrived(
    tmp_path: Path,
) -> None:
    with PartitionWorld.open(tmp_path) as world:
        scope = station_scope(StationId(uuid.uuid4()))
        world.cover(scope, *_SEQUENCES[:3])
        lock = PartitionLockId(new_record_id(world.clock.now()))
        world.service.lock_partition(_FIRST, lock, scope)
        world.arrive(*world.outbox.appended[0])
        world.service.abandon_partition(_FIRST, lock)
        world.arrive(*world.outbox.appended[1])
        assert world.rows("SELECT removed FROM removal_record") == [(str(lock),)]
        other_scope = station_scope(StationId(uuid.uuid4()))
        other = world.foreign_lock(_SECOND, other_scope, *_SEQUENCES[3:])

        # A lock of another station is dropped; it names nobody else's removal, so the row
        # of her removal, which ended her lock, stays (D-228, D-265).
        world.arrive(other, verdict=Verdict.NOT_COUNTED)

        assert world.rows("SELECT removed FROM removal_record") == [(str(lock),)]


def test_the_records_of_an_act_leave_in_a_signed_file_that_the_rust_check_accepts(
    tmp_path: Path,
) -> None:
    signer = signer_for_test()
    with PartitionWorld.open(tmp_path / "world", key=signer.key) as world:
        scope = station_scope(StationId(uuid.uuid4()))
        world.cover(scope, *_SEQUENCES)
        lock = PartitionLockId(new_record_id(world.clock.now()))
        world.service.lock_partition(_FIRST, lock, scope)
        world.service.accept_partition(
            _FIRST, lock, [proposed_annotation(_SEQUENCES[:2], frozenset({_FIELD}))], REQUEST_SIZE
        )

        checked = write_and_check(world, signer, tmp_path / "0001.jsonl")

    assert checked.verdict is FileVerdict.ACCEPTED
    assert checked.lines == checked.waiting
    assert [record.type for record in checked.waiting] == [
        "PartitionLock",
        "AnnotationBatch",
        "BatchMembership",
        "BatchMembership",
        "RemovalRecord",
    ]
