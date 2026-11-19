"""The handlers of the partition records: a record that does not count, and who may see a batch.

Each test lands the records of one act through the real bus and asserts the rows that remain
(C18 of D-1066). A record that fails the arrival check stays in the history marked not counted,
and its rows must go (D-370, UC-06 main.4). A field kept to coordinators puts its batch on the
coordinators' offer only (D-1021).
"""

import uuid
from collections.abc import Iterator
from pathlib import Path

import pytest

from pacha.annotation.subscriber import RemovalHandler
from pacha.shared_kernel.enumerations import FieldReaders
from pacha.shared_kernel.identifiers import (
    ObservationFieldId,
    PartitionLockId,
    PersonId,
    RecordId,
    SequenceId,
    StationId,
)
from pacha.shared_kernel.records import Record, Verdict, new_record_id
from tests.support.annotation import (
    REQUEST_SIZE,
    PartitionWorld,
    proposed_annotation,
    proposed_review,
    station_scope,
)
from tests.support.bus import arrival

_COORDINATOR = PersonId(uuid.UUID(int=1))
_OPEN_FIELD = ObservationFieldId(uuid.UUID(int=7))
_KEPT_FIELD = ObservationFieldId(uuid.UUID(int=8))
_SEQUENCES = tuple(SequenceId(uuid.uuid4()) for _ in range(4))
_STATION = StationId(uuid.UUID(int=5))
_BATCH_TABLES = (
    "batch",
    "annotation_batch",
    "annotation_batch_asked_fields",
    "batch_membership",
    "review_batch",
    "held_field",
)


@pytest.fixture(name="world")
def _world(tmp_path: Path) -> Iterator[PartitionWorld]:
    with PartitionWorld.open(tmp_path) as opened:
        yield opened


def _locked(world: PartitionWorld) -> PartitionLockId:
    scope = station_scope(_STATION)
    world.cover(scope, *_SEQUENCES)
    lock = PartitionLockId(new_record_id(world.clock.now()))
    world.service.lock_partition(_COORDINATOR, lock, scope)
    # The lock's record arrived, so the acts that follow arrive after it.
    world.arrive(*world.outbox.appended[0])
    return lock


def _last_act(world: PartitionWorld) -> tuple[Record, ...]:
    return world.outbox.appended[-1]


def _of_type(records: tuple[Record, ...], *types: str) -> list[Record]:
    return [record for record in records if record.type in types]


def _rows_of(world: PartitionWorld, *tables: str) -> dict[str, int]:
    return {
        table: len(world.rows(f"SELECT 1 FROM {table}"))  # noqa: S608  # nosec B608 # Fixed names above.
        for table in tables
    }


def _no_rows(*tables: str) -> dict[str, int]:
    return dict.fromkeys(tables, 0)


def _doubts(world: PartitionWorld, field: ObservationFieldId) -> None:
    for sequence in _SEQUENCES[:2]:
        world.give_field_of_a_sequence(sequence, field)


def test_a_waiting_lock_whose_record_does_not_count_loses_its_row(world: PartitionWorld) -> None:
    scope = station_scope(_STATION)
    world.cover(scope, *_SEQUENCES)
    world.service.lock_partition(
        _COORDINATOR, PartitionLockId(new_record_id(world.clock.now())), scope
    )
    assert len(world.rows("SELECT id FROM partition_lock")) == 1

    world.arrive(*world.outbox.appended[0], verdict=Verdict.NOT_COUNTED)

    assert world.rows("SELECT id FROM partition_lock") == []


def test_a_lock_that_arrives_without_counting_gets_no_row(world: PartitionWorld) -> None:
    scope = station_scope(_STATION)
    foreign = world.foreign_lock(PersonId(uuid.UUID(int=2)), scope, *_SEQUENCES)

    world.arrive(foreign, verdict=Verdict.NOT_COUNTED)

    assert world.rows("SELECT id FROM partition_lock") == []


def test_a_removal_that_does_not_count_leaves_the_lock_holding(world: PartitionWorld) -> None:
    lock = _locked(world)
    world.service.abandon_partition(_COORDINATOR, lock)
    assert len(world.rows("SELECT id FROM removal_record")) == 1

    world.arrive(*_last_act(world), verdict=Verdict.NOT_COUNTED)

    assert world.rows("SELECT id FROM partition_lock") == [(str(lock),)]
    assert world.rows("SELECT id FROM removal_record") == []


def test_a_removal_handed_a_second_time_keeps_its_row_after_it_ended_the_lock(
    world: PartitionWorld,
) -> None:
    lock = _locked(world)
    world.service.abandon_partition(_COORDINATOR, lock)
    (removal,) = _last_act(world)
    world.arrive(removal)
    assert world.rows("SELECT removed FROM removal_record") == [(str(lock),)]

    # The RecordHandler protocol requires that the same handing twice leaves the same rows
    # (C52 of D-1079). The lock row is gone by the second handing, and the removal's row must
    # stay as the first handing left it.
    second = arrival(removal, 99)
    RemovalHandler(world.own).handle(second.record, second.key)

    assert world.rows("SELECT removed FROM removal_record") == [(str(lock),)]
    assert world.rows("SELECT id FROM partition_lock") == []


def test_an_annotation_batch_that_does_not_count_leaves_no_row_of_it(
    world: PartitionWorld,
) -> None:
    world.give_field(_OPEN_FIELD, FieldReaders.EVERY_MEMBER)
    lock = _locked(world)
    world.service.accept_partition(
        _COORDINATOR,
        lock,
        [proposed_annotation(_SEQUENCES[:2], frozenset({_OPEN_FIELD}))],
        REQUEST_SIZE,
    )
    act = _last_act(world)
    # The memberships arrived and counted; the batch's own record did not.
    world.arrive(*_of_type(act, "BatchMembership"))
    assert _rows_of(world, "batch_membership") == {"batch_membership": 2}

    world.arrive(*_of_type(act, "AnnotationBatch"), verdict=Verdict.NOT_COUNTED)

    assert _rows_of(world, *_BATCH_TABLES) == _no_rows(*_BATCH_TABLES)


def test_a_membership_that_does_not_count_leaves_the_batch_without_that_sequence(
    world: PartitionWorld,
) -> None:
    world.give_field(_OPEN_FIELD, FieldReaders.EVERY_MEMBER)
    lock = _locked(world)
    world.service.accept_partition(
        _COORDINATOR,
        lock,
        [proposed_annotation(_SEQUENCES[:2], frozenset({_OPEN_FIELD}))],
        REQUEST_SIZE,
    )
    batch, first, second = _of_type(_last_act(world), "AnnotationBatch", "BatchMembership")
    world.arrive(batch, first)

    world.arrive(second, verdict=Verdict.NOT_COUNTED)

    assert world.rows("SELECT id FROM batch_membership") == [(str(first.identifier),)]
    assert world.rows("SELECT sequences FROM annotation_batch") == [
        (f'["{first.body["sequence"]}"]',)
    ]


def test_a_review_batch_that_does_not_count_leaves_no_row_of_it(world: PartitionWorld) -> None:
    world.give_field(_OPEN_FIELD, FieldReaders.EVERY_MEMBER)
    _doubts(world, _OPEN_FIELD)
    lock = _locked(world)
    world.service.accept_partition(
        _COORDINATOR,
        lock,
        [proposed_review(tuple((sequence, _OPEN_FIELD) for sequence in _SEQUENCES[:2]))],
        REQUEST_SIZE,
    )
    act = _last_act(world)
    world.arrive(*_of_type(act, "HeldField"))
    assert _rows_of(world, "held_field") == {"held_field": 2}

    world.arrive(*_of_type(act, "ReviewBatch"), verdict=Verdict.NOT_COUNTED)

    assert _rows_of(world, *_BATCH_TABLES) == _no_rows(*_BATCH_TABLES)


def test_a_held_field_that_does_not_count_leaves_the_review_batch_without_it(
    world: PartitionWorld,
) -> None:
    world.give_field(_OPEN_FIELD, FieldReaders.EVERY_MEMBER)
    _doubts(world, _OPEN_FIELD)
    lock = _locked(world)
    world.service.accept_partition(
        _COORDINATOR,
        lock,
        [proposed_review(tuple((sequence, _OPEN_FIELD) for sequence in _SEQUENCES[:2]))],
        REQUEST_SIZE,
    )
    batch, first, second = _of_type(_last_act(world), "ReviewBatch", "HeldField")
    world.arrive(batch, first)

    world.arrive(second, verdict=Verdict.NOT_COUNTED)

    assert len(world.rows("SELECT id FROM held_field")) == 1


def _offer(world: PartitionWorld) -> list[tuple[object, ...]]:
    return world.rows("SELECT coordinators_only FROM batch")


def test_a_batch_that_asks_a_field_kept_to_coordinators_goes_to_them_only(
    world: PartitionWorld,
) -> None:
    world.give_field(_OPEN_FIELD, FieldReaders.EVERY_MEMBER)
    world.give_field(_KEPT_FIELD, FieldReaders.COORDINATORS_ONLY)
    lock = _locked(world)

    world.service.accept_partition(
        _COORDINATOR,
        lock,
        [proposed_annotation(_SEQUENCES[:2], frozenset({_OPEN_FIELD, _KEPT_FIELD}))],
        REQUEST_SIZE,
    )

    assert _offer(world) == [(1,)]


def test_a_batch_that_asks_only_fields_open_to_everyone_is_offered_to_everyone(
    world: PartitionWorld,
) -> None:
    world.give_field(_OPEN_FIELD, FieldReaders.EVERY_MEMBER)
    world.give_field(_KEPT_FIELD, FieldReaders.COORDINATORS_ONLY)
    lock = _locked(world)

    world.service.accept_partition(
        _COORDINATOR,
        lock,
        [proposed_annotation(_SEQUENCES[:2], frozenset({_OPEN_FIELD}))],
        REQUEST_SIZE,
    )

    assert _offer(world) == [(0,)]


def test_a_review_batch_that_holds_a_field_kept_to_coordinators_goes_to_them_only(
    world: PartitionWorld,
) -> None:
    world.give_field(_KEPT_FIELD, FieldReaders.COORDINATORS_ONLY)
    _doubts(world, _KEPT_FIELD)
    lock = _locked(world)

    world.service.accept_partition(
        _COORDINATOR,
        lock,
        [proposed_review(tuple((sequence, _KEPT_FIELD) for sequence in _SEQUENCES[:2]))],
        REQUEST_SIZE,
    )

    assert _offer(world) == [(1,)]


def test_a_review_batch_that_holds_only_fields_open_to_everyone_is_offered_to_everyone(
    world: PartitionWorld,
) -> None:
    world.give_field(_OPEN_FIELD, FieldReaders.EVERY_MEMBER)
    _doubts(world, _OPEN_FIELD)
    lock = _locked(world)

    world.service.accept_partition(
        _COORDINATOR,
        lock,
        [proposed_review(tuple((sequence, _OPEN_FIELD) for sequence in _SEQUENCES[:2]))],
        REQUEST_SIZE,
    )

    assert _offer(world) == [(0,)]


def test_a_review_batch_goes_to_coordinators_only_whichever_record_arrives_first(
    world: PartitionWorld, tmp_path: Path
) -> None:
    world.give_field(_KEPT_FIELD, FieldReaders.COORDINATORS_ONLY)
    _doubts(world, _KEPT_FIELD)
    lock = _locked(world)
    world.service.accept_partition(
        _COORDINATOR,
        lock,
        [proposed_review(tuple((sequence, _KEPT_FIELD) for sequence in _SEQUENCES[:2]))],
        REQUEST_SIZE,
    )
    batch, *held = _of_type(_last_act(world), "ReviewBatch", "HeldField")

    # Another computer never saw these records waiting, so its file holds only what arrives. The
    # holdings reach it before the batch's own record does.
    with PartitionWorld.open(tmp_path / "other") as other:
        other.give_field(_KEPT_FIELD, FieldReaders.COORDINATORS_ONLY)
        _doubts(other, _KEPT_FIELD)
        other.arrive(*held)
        other.arrive(batch)

        assert _offer(other) == [(1,)]


def test_a_review_batch_returns_to_everyone_when_its_only_kept_holding_does_not_count(
    world: PartitionWorld,
) -> None:
    world.give_field(_OPEN_FIELD, FieldReaders.EVERY_MEMBER)
    world.give_field(_KEPT_FIELD, FieldReaders.COORDINATORS_ONLY)
    world.give_field_of_a_sequence(_SEQUENCES[0], _OPEN_FIELD)
    world.give_field_of_a_sequence(_SEQUENCES[1], _KEPT_FIELD)
    lock = _locked(world)
    world.service.accept_partition(
        _COORDINATOR,
        lock,
        [proposed_review(((_SEQUENCES[0], _OPEN_FIELD), (_SEQUENCES[1], _KEPT_FIELD)))],
        REQUEST_SIZE,
    )
    batch, open_holding, kept_holding = _of_type(_last_act(world), "ReviewBatch", "HeldField")
    assert kept_holding.body["field"] == str(_KEPT_FIELD)
    assert _offer(world) == [(1,)]

    world.arrive(batch, open_holding)
    world.arrive(kept_holding, verdict=Verdict.NOT_COUNTED)

    assert _offer(world) == [(0,)]


def test_a_held_field_that_names_an_annotation_batch_leaves_the_offer_of_that_batch(
    world: PartitionWorld,
) -> None:
    world.give_field(_OPEN_FIELD, FieldReaders.EVERY_MEMBER)
    world.give_field(_KEPT_FIELD, FieldReaders.COORDINATORS_ONLY)
    world.give_field_of_a_sequence(_SEQUENCES[0], _OPEN_FIELD)
    lock = _locked(world)
    world.service.accept_partition(
        _COORDINATOR,
        lock,
        [
            proposed_annotation(_SEQUENCES[1:3], frozenset({_KEPT_FIELD})),
            proposed_review(((_SEQUENCES[0], _OPEN_FIELD),)),
        ],
        REQUEST_SIZE,
    )
    (annotation,) = _of_type(_last_act(world), "AnnotationBatch")
    (holding,) = _of_type(_last_act(world), "HeldField")
    # A holding record that names an annotation batch never comes from the service. The rule of
    # D-1021 reads the held fields of a review batch only, so the annotation batch keeps the
    # offer that its asked fields gave it.
    stray = holding.model_copy(
        update={
            "identifier": RecordId(new_record_id(world.clock.now())),
            "body": {**holding.body, "review_batch": str(annotation.identifier)},
        }
    )

    world.arrive(annotation, stray)

    assert world.rows(
        "SELECT coordinators_only FROM batch WHERE id = ?", str(annotation.identifier)
    ) == [(1,)]
