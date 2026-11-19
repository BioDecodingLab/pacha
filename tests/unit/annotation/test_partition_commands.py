"""The three partition commands, run through the service over a real file, bus and outbox.

Each test opens a world in its own folder, arranges the locks and proposals it needs, makes one
call and asserts what the module wrote or refused (C18 of D-1066). The rules come from UC-06 and
from D-535 for the collision of locks, D-904 for their lapse and D-370 for the records.
"""

import datetime as dt
import uuid
from collections.abc import Iterator
from pathlib import Path

import pytest

from pacha.annotation import errors
from pacha.shared_kernel.enumerations import BatchKind
from pacha.shared_kernel.files import database_digest
from pacha.shared_kernel.identifiers import (
    ObservationFieldId,
    PartitionLockId,
    PersonId,
    RecordId,
    SequenceId,
    StationId,
)
from pacha.shared_kernel.records import Record, new_record_id
from tests.support.annotation import (
    KEY,
    REQUEST_SIZE,
    PartitionWorld,
    proposed_annotation,
    proposed_review,
    station_scope,
)

_FIRST = PersonId(uuid.UUID(int=1))
_SECOND = PersonId(uuid.UUID(int=2))
_FIELD = ObservationFieldId(uuid.UUID(int=7))
_SEQUENCES = tuple(SequenceId(uuid.uuid4()) for _ in range(6))
_STATION = StationId(uuid.UUID(int=5))
_OTHER_STATION = StationId(uuid.UUID(int=6))
_MINUTE = dt.timedelta(minutes=1)


@pytest.fixture(name="world")
def _world(tmp_path: Path) -> Iterator[PartitionWorld]:
    with PartitionWorld.open(tmp_path) as opened:
        yield opened


def _new_lock(world: PartitionWorld) -> PartitionLockId:
    return PartitionLockId(new_record_id(world.clock.now()))


def _digest(world: PartitionWorld) -> str:
    return database_digest(world.own.connection)


def _lock_rows(world: PartitionWorld) -> list[tuple[object, ...]]:
    # A removal that only waits ends its lock at once, while the lock's row stays until the
    # removal arrives, so the rows that count leave out the locks that a removal names.
    return world.rows(
        "SELECT id, holder FROM partition_lock"
        " WHERE id NOT IN (SELECT removed FROM removal_record) ORDER BY id"
    )


def test_a_lock_writes_one_record_that_names_her_and_shows_its_row_at_once(
    world: PartitionWorld,
) -> None:
    scope = station_scope(_STATION)
    world.cover(scope, *_SEQUENCES[:2])
    lock = _new_lock(world)

    world.service.lock_partition(_FIRST, lock, scope)

    (record,) = world.outbox.appended[0]
    assert (record.type, record.identifier, record.author, record.key) == (
        "PartitionLock",
        RecordId(lock),
        _FIRST,
        KEY,
    )
    assert record.time == world.clock.now()
    assert _lock_rows(world) == [(str(lock), str(_FIRST))]
    assert world.heartbeats.last_marked(lock) == world.clock.now()


def test_another_coordinator_cannot_lock_a_level_that_shares_a_sequence(
    world: PartitionWorld,
) -> None:
    first_scope, second_scope = station_scope(_STATION), station_scope(_OTHER_STATION)
    world.cover(first_scope, *_SEQUENCES[:3])
    world.cover(second_scope, *_SEQUENCES[2:4])
    world.service.lock_partition(_FIRST, _new_lock(world), first_scope)
    before = _digest(world)

    with pytest.raises(errors.LevelLockedByAnotherCoordinator):
        world.service.lock_partition(_SECOND, _new_lock(world), second_scope)

    assert _digest(world) == before
    assert len(world.outbox.appended) == 1


def test_two_coordinators_lock_levels_that_share_no_sequence(world: PartitionWorld) -> None:
    first_scope, second_scope = station_scope(_STATION), station_scope(_OTHER_STATION)
    world.cover(first_scope, *_SEQUENCES[:2])
    world.cover(second_scope, *_SEQUENCES[2:4])

    world.service.lock_partition(_FIRST, _new_lock(world), first_scope)
    world.service.lock_partition(_SECOND, _new_lock(world), second_scope)

    assert len(_lock_rows(world)) == 2


def test_a_review_request_is_not_blocked_by_an_annotation_lock(world: PartitionWorld) -> None:
    annotation, review = station_scope(_STATION), station_scope(_STATION, kind=BatchKind.REVIEW)
    world.cover(annotation, *_SEQUENCES[:2])
    world.cover(review, *_SEQUENCES[:2])
    world.service.lock_partition(_FIRST, _new_lock(world), annotation)

    world.service.lock_partition(_SECOND, _new_lock(world), review)

    assert len(_lock_rows(world)) == 2


def test_a_lock_that_lapsed_blocks_nobody(world: PartitionWorld) -> None:
    scope = station_scope(_STATION)
    world.cover(scope, *_SEQUENCES[:2])
    world.service.lock_partition(_FIRST, _new_lock(world), scope)
    world.clock.advance(10 * _MINUTE)

    world.service.lock_partition(_SECOND, _new_lock(world), scope)

    assert len(_lock_rows(world)) == 2


def test_a_second_coordinator_locks_and_accepts_a_level_whose_arrived_lock_lapsed(
    world: PartitionWorld,
) -> None:
    scope = station_scope(_STATION)
    world.cover(scope, *_SEQUENCES)
    # The first lock arrived, and then her computer stopped answering (UC-06 E6).
    first = world.foreign_lock(_FIRST, scope, *_SEQUENCES)
    world.arrive(first)
    world.clock.advance(11 * _MINUTE)
    second = _new_lock(world)
    world.service.lock_partition(_SECOND, second, scope)
    world.arrive(*world.outbox.appended[0])

    assert (str(second), str(_SECOND)) in _lock_rows(world)

    world.service.accept_partition(
        _SECOND, second, [proposed_annotation(_SEQUENCES[:3], frozenset({_FIELD}))], REQUEST_SIZE
    )

    assert len(world.rows("SELECT id FROM batch")) == 1
    assert len(world.rows("SELECT id FROM batch_membership WHERE held = 1")) == 3


@pytest.mark.parametrize(
    ("gap", "holders"),
    [
        (10 * _MINUTE - dt.timedelta(seconds=1), [_FIRST]),
        (10 * _MINUTE, [_FIRST, _SECOND]),
    ],
    ids=["the first lock still holds at 9 minutes 59 seconds", "it lapsed at 10 minutes"],
)
def test_an_arrived_lock_blocks_a_later_lock_only_until_ten_minutes_after_its_record(
    world: PartitionWorld, gap: dt.timedelta, holders: list[PersonId]
) -> None:
    scope = station_scope(_STATION)
    first = world.foreign_lock(_FIRST, scope, *_SEQUENCES[:3])
    world.clock.advance(gap)
    second = world.foreign_lock(_SECOND, scope, *_SEQUENCES[2:5])

    world.arrive(first, second)

    assert sorted(str(row[1]) for row in _lock_rows(world)) == sorted(str(who) for who in holders)


def test_a_lock_that_its_computer_marked_alive_nine_minutes_ago_still_blocks(
    world: PartitionWorld,
) -> None:
    scope = station_scope(_STATION)
    world.cover(scope, *_SEQUENCES[:2])
    lock = _new_lock(world)
    world.service.lock_partition(_FIRST, lock, scope)
    world.clock.advance(15 * _MINUTE)
    world.heartbeats.mark_alive(lock, world.clock.now() - 9 * _MINUTE)

    with pytest.raises(errors.LevelLockedByAnotherCoordinator):
        world.service.lock_partition(_SECOND, _new_lock(world), scope)


def test_a_lock_that_arrives_while_the_level_is_read_still_blocks_the_request(
    world: PartitionWorld,
) -> None:
    first_scope, second_scope = station_scope(_STATION), station_scope(_OTHER_STATION)
    world.cover(first_scope, *_SEQUENCES[:3])
    world.cover(second_scope, *_SEQUENCES[2:4])
    arriving = world.foreign_lock(_FIRST, first_scope, *_SEQUENCES[:3])
    world.reads.hooks.append(lambda: world.arrive(arriving))

    with pytest.raises(errors.LevelLockedByAnotherCoordinator):
        world.service.lock_partition(_SECOND, _new_lock(world), second_scope)


def test_making_her_own_lock_again_writes_nothing_and_marks_it_alive(
    world: PartitionWorld,
) -> None:
    scope = station_scope(_STATION)
    world.cover(scope, *_SEQUENCES[:2])
    lock = _new_lock(world)
    world.service.lock_partition(_FIRST, lock, scope)
    world.clock.advance(12 * _MINUTE)

    world.service.lock_partition(_FIRST, lock, scope)

    assert len(world.outbox.appended) == 1
    assert world.heartbeats.last_marked(lock) == world.clock.now()


def test_an_identifier_that_names_another_coordinators_lock_is_refused(
    world: PartitionWorld,
) -> None:
    first_scope, second_scope = station_scope(_STATION), station_scope(_OTHER_STATION)
    world.cover(first_scope, *_SEQUENCES[:2])
    world.cover(second_scope, *_SEQUENCES[2:4])
    lock = _new_lock(world)
    world.service.lock_partition(_FIRST, lock, first_scope)

    with pytest.raises(ValueError, match="names another lock"):
        world.service.lock_partition(_SECOND, lock, second_scope)


def _locked(world: PartitionWorld) -> PartitionLockId:
    scope = station_scope(_STATION)
    world.cover(scope, *_SEQUENCES)
    lock = _new_lock(world)
    world.service.lock_partition(_FIRST, lock, scope)
    return lock


def test_accepting_makes_a_batch_with_its_memberships_and_ends_the_lock(
    world: PartitionWorld,
) -> None:
    lock = _locked(world)
    p = proposed_annotation(_SEQUENCES[:3], frozenset({_FIELD}), blind=True)

    world.service.accept_partition(_FIRST, lock, [p], REQUEST_SIZE)

    ((batch, code, state, on_offer),) = world.rows("SELECT id, code, state, on_offer FROM batch")
    assert code == f"S26-0107-{str(batch)[-4:]}"
    assert (state, on_offer) == ("Open", 1)
    assert world.rows("SELECT blind, held_off_offer FROM annotation_batch") == [(1, 0)]
    assert len(world.rows("SELECT id FROM batch_membership WHERE held = 1")) == 3
    assert _lock_rows(world) == []
    assert world.rows("SELECT removed FROM removal_record") == [(str(lock),)]


def test_accepting_writes_the_batches_and_the_removal_in_one_act(world: PartitionWorld) -> None:
    lock = _locked(world)
    ps = [
        proposed_annotation(_SEQUENCES[:2], frozenset({_FIELD}), key="a"),
        proposed_annotation(_SEQUENCES[2:4], frozenset({_FIELD}), key="b"),
    ]

    world.service.accept_partition(_FIRST, lock, ps, REQUEST_SIZE)

    act = world.outbox.appended[-1]
    assert [record.type for record in act] == [
        "AnnotationBatch",
        "BatchMembership",
        "BatchMembership",
        "AnnotationBatch",
        "BatchMembership",
        "BatchMembership",
        "RemovalRecord",
    ]
    assert len(world.rows("SELECT id FROM batch")) == 2


def test_accepting_a_review_proposal_makes_a_review_batch_that_holds_each_doubtful_field(
    world: PartitionWorld,
) -> None:
    lock = _locked(world)
    for sequence in _SEQUENCES[:2]:
        world.give_field_of_a_sequence(sequence, _FIELD)
    p = proposed_review(tuple((sequence, _FIELD) for sequence in _SEQUENCES[:2]))

    world.service.accept_partition(_FIRST, lock, [p], REQUEST_SIZE)

    assert world.rows("SELECT is_experts_check FROM review_batch") == [(0,)]
    assert len(world.rows("SELECT id FROM held_field WHERE held = 1")) == 2
    assert world.rows("SELECT on_offer FROM batch") == [(1,)]


def test_accepting_keeps_the_size_of_her_request_for_the_kind_of_her_lock(
    world: PartitionWorld,
) -> None:
    scope = station_scope(_STATION, kind=BatchKind.REVIEW)
    world.cover(scope, *_SEQUENCES)
    lock = _new_lock(world)
    world.service.lock_partition(_FIRST, lock, scope)
    for sequence in _SEQUENCES[:2]:
        world.give_field_of_a_sequence(sequence, _FIELD)
    p = proposed_review(tuple((sequence, _FIELD) for sequence in _SEQUENCES[:2]))

    # Her request asked 30 doubtful fields and the batch holds 2, so 30 is what she used.
    world.service.accept_partition(_FIRST, lock, [p], 30)

    assert world.work.sizes == {(_FIRST, BatchKind.REVIEW): 30}


def test_a_request_size_of_one_makes_batches_and_keeps_the_size(world: PartitionWorld) -> None:
    lock = _locked(world)

    # One is the lower end of get_batch_size_range, so the refusal starts below it.
    world.service.accept_partition(
        _FIRST, lock, [proposed_annotation(_SEQUENCES[:1], frozenset({_FIELD}))], 1
    )

    assert world.work.sizes == {(_FIRST, BatchKind.ANNOTATION): 1}
    assert len(world.rows("SELECT id FROM batch")) == 1


def test_a_request_size_under_one_makes_no_batch_and_keeps_no_size(world: PartitionWorld) -> None:
    lock = _locked(world)
    before = _digest(world)

    with pytest.raises(ValueError, match="one or more"):
        world.service.accept_partition(
            _FIRST, lock, [proposed_annotation(_SEQUENCES[:2], frozenset({_FIELD}))], 0
        )

    assert _digest(world) == before
    assert world.work.sizes == {}


def test_a_lock_that_lapsed_makes_no_batch(world: PartitionWorld) -> None:
    lock = _locked(world)
    world.clock.advance(11 * _MINUTE)
    before = _digest(world)

    with pytest.raises(errors.PartitionLockLapsed):
        world.service.accept_partition(
            _FIRST, lock, [proposed_annotation(_SEQUENCES[:2], frozenset({_FIELD}))], REQUEST_SIZE
        )

    assert _digest(world) == before


def test_a_lock_that_does_not_exist_makes_no_batch(world: PartitionWorld) -> None:
    with pytest.raises(errors.PartitionLockLapsed):
        world.service.accept_partition(_FIRST, _new_lock(world), [], REQUEST_SIZE)


def test_a_lock_of_another_coordinator_makes_no_batch(world: PartitionWorld) -> None:
    lock = _locked(world)

    with pytest.raises(errors.PartitionLockLapsed):
        world.service.accept_partition(
            _SECOND, lock, [proposed_annotation(_SEQUENCES[:2], frozenset({_FIELD}))], REQUEST_SIZE
        )


def test_a_sequence_that_an_open_batch_holds_enters_no_second_batch(world: PartitionWorld) -> None:
    lock = _locked(world)
    world.service.accept_partition(
        _FIRST, lock, [proposed_annotation(_SEQUENCES[:2], frozenset({_FIELD}))], REQUEST_SIZE
    )
    second = _new_lock(world)
    world.service.lock_partition(_FIRST, second, station_scope(_STATION))
    before = _digest(world)

    with pytest.raises(ValueError, match="held by an open annotation batch"):
        world.service.accept_partition(
            _FIRST,
            second,
            [proposed_annotation(_SEQUENCES[1:3], frozenset({_FIELD}))],
            REQUEST_SIZE,
        )

    assert _digest(world) == before


def test_two_proposed_batches_never_name_one_sequence(world: PartitionWorld) -> None:
    lock = _locked(world)
    ps = [
        proposed_annotation(_SEQUENCES[:2], frozenset({_FIELD}), key="a"),
        proposed_annotation(_SEQUENCES[1:3], frozenset({_FIELD}), key="b"),
    ]

    with pytest.raises(ValueError, match="two proposed batches name one"):
        world.service.accept_partition(_FIRST, lock, ps, REQUEST_SIZE)


def test_a_batch_that_asks_no_field_makes_no_record_at_all(world: PartitionWorld) -> None:
    lock = _locked(world)
    before = _digest(world)
    ps = [
        proposed_annotation(_SEQUENCES[:2], frozenset({_FIELD}), key="a"),
        proposed_annotation(_SEQUENCES[2:4], frozenset(), key="b"),
    ]

    with pytest.raises(ValueError, match="at least one observation field"):
        world.service.accept_partition(_FIRST, lock, ps, REQUEST_SIZE)

    assert _digest(world) == before
    assert len(world.outbox.appended) == 1


def test_a_doubtful_field_that_does_not_exist_is_refused(world: PartitionWorld) -> None:
    lock = _locked(world)
    p = proposed_review(((_SEQUENCES[0], _FIELD),))

    with pytest.raises(ValueError, match="does not exist"):
        world.service.accept_partition(_FIRST, lock, [p], REQUEST_SIZE)


def test_abandoning_ends_the_lock_makes_no_batch_and_drops_the_proposal(
    world: PartitionWorld,
) -> None:
    lock = _locked(world)

    world.service.abandon_partition(_FIRST, lock)

    assert _lock_rows(world) == []
    assert world.rows("SELECT id FROM batch") == []
    assert world.work.dropped == [(_FIRST, lock)]
    assert world.outbox.appended[-1][0].type == "RemovalRecord"


def test_abandoning_a_lock_that_already_ended_still_drops_the_proposal(
    world: PartitionWorld,
) -> None:
    lock = _locked(world)
    world.service.abandon_partition(_FIRST, lock)

    world.service.abandon_partition(_FIRST, lock)

    assert len(world.outbox.appended) == 2
    assert world.work.dropped == [(_FIRST, lock), (_FIRST, lock)]


def test_abandoning_the_lock_of_another_coordinator_is_refused(world: PartitionWorld) -> None:
    lock = _locked(world)

    with pytest.raises(ValueError, match="held by another coordinator"):
        world.service.abandon_partition(_SECOND, lock)


def test_a_removal_by_another_person_leaves_the_lock_in_place(world: PartitionWorld) -> None:
    lock = _locked(world)
    # The lock's own record arrives first, so the row that the assertion reads is the one that
    # the removal's handler leaves, not one that the bus hands again from the waiting records.
    world.arrive(*world.outbox.appended[0])
    removal = Record(
        identifier=RecordId(new_record_id(world.clock.now())),
        type="RemovalRecord",
        version=1,
        author=_SECOND,
        key=KEY,
        time=world.clock.now(),
        superseded_record=None,
        body={"removed": str(lock)},
    )

    world.arrive(removal)

    assert len(_lock_rows(world)) == 1


def test_a_removal_that_waits_ends_the_lock_for_every_read_and_keeps_its_row(
    world: PartitionWorld,
) -> None:
    lock = _locked(world)
    world.arrive(*world.outbox.appended[0])

    world.service.abandon_partition(_FIRST, lock)

    # The row stays until the removal arrives, so a later arrival still meets the lock.
    assert world.rows("SELECT id FROM partition_lock") == [(str(lock),)]
    assert _lock_rows(world) == []
    with pytest.raises(errors.PartitionLockLapsed):
        world.service.accept_partition(
            _FIRST, lock, [proposed_annotation(_SEQUENCES[:2], frozenset({_FIELD}))], REQUEST_SIZE
        )


def test_a_lock_that_its_holder_abandoned_frees_the_level_at_once(
    world: PartitionWorld,
) -> None:
    lock = _locked(world)
    world.service.abandon_partition(_FIRST, lock)

    world.service.lock_partition(_SECOND, _new_lock(world), station_scope(_STATION))

    assert [holder for _, holder in _lock_rows(world)] == [str(_SECOND)]


def test_a_waiting_removal_by_another_person_ends_no_lock(world: PartitionWorld) -> None:
    lock = _locked(world)
    forged = Record(
        identifier=RecordId(new_record_id(world.clock.now())),
        type="RemovalRecord",
        version=1,
        author=_SECOND,
        key=KEY,
        time=world.clock.now(),
        superseded_record=None,
        body={"removed": str(lock)},
    )

    world.bus.hand_on_waiting([forged])

    assert len(_lock_rows(world)) == 1
    assert world.rows("SELECT id FROM removal_record") == []
