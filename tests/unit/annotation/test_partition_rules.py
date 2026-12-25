"""The rules of a lock, a batch code, a difficulty class and the batches of a partition.

Each test arranges the values it needs, acts once and asserts one rule (C18 of D-1066). The rules
come from UC-06 and from D-904 for the lapse of a lock, D-348 for the batch code and D-535 for the
collision of two locks.
"""

import datetime as dt
import uuid
from collections.abc import Callable

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.annotation.domain import (
    LOCK_LAPSE,
    AnnotationBatch,
    BatchMembership,
    PartitionLock,
    ReviewBatch,
    batch_code,
    difficulty_class,
)
from pacha.shared_kernel.enumerations import BatchDifficulty, BatchKind
from pacha.shared_kernel.identifiers import (
    BatchCode,
    BatchId,
    ObservationFieldId,
    PartitionLockId,
    PersonId,
    SequenceId,
    StationId,
)
from pacha.shared_kernel.values import Interval
from tests.support.annotation import proposed_annotation, proposed_review, station_scope
from tests.support.clock import START

_FIRST = PersonId(uuid.UUID(int=1))
_SECOND = PersonId(uuid.UUID(int=2))
_FIELD = ObservationFieldId(uuid.UUID(int=7))
_SEQUENCES = tuple(SequenceId(uuid.UUID(int=100 + number)) for number in range(4))
_BATCH = BatchId(uuid.UUID("01b8fbb5-b5c0-789b-ba1c-d709f5936f7b"))
_MINUTE = dt.timedelta(minutes=1)


def _lock(
    holder: PersonId = _FIRST,
    sequences: tuple[SequenceId, ...] = _SEQUENCES[:2],
    kind: BatchKind = BatchKind.ANNOTATION,
) -> PartitionLock:
    scope = station_scope(StationId(uuid.UUID(int=5)), kind=kind)
    return PartitionLock.create(
        PartitionLockId(uuid.UUID(int=9)),
        holder,
        scope,
        sequences=frozenset(sequences),
        made_at=START,
    )


def test_the_lock_holds_one_second_before_the_tenth_minute() -> None:
    lock = _lock()

    assert lock.holds_at(START + LOCK_LAPSE - dt.timedelta(seconds=1), None)


def test_the_lock_lapses_at_the_tenth_minute() -> None:
    lock = _lock()

    assert not lock.holds_at(START + LOCK_LAPSE, None)


def test_a_later_mark_moves_the_lapse_to_ten_minutes_after_the_mark() -> None:
    lock = _lock()
    mark = START + 8 * _MINUTE

    assert lock.holds_at(mark + 9 * _MINUTE, mark)
    assert not lock.holds_at(mark + 10 * _MINUTE, mark)


def test_a_mark_before_the_lock_was_made_changes_nothing() -> None:
    lock = _lock()

    assert not lock.holds_at(START + LOCK_LAPSE, START - 5 * _MINUTE)


@given(elapsed=st.integers(min_value=0, max_value=3600))
def test_the_lock_holds_exactly_while_less_than_ten_minutes_have_passed(elapsed: int) -> None:
    lock = _lock()
    now = START + dt.timedelta(seconds=elapsed)

    assert lock.holds_at(now, None) == (dt.timedelta(seconds=elapsed) < LOCK_LAPSE)


def test_another_coordinator_sharing_a_sequence_is_blocked() -> None:
    held = _lock(sequences=_SEQUENCES[:2])

    assert held.blocks(_SECOND, BatchKind.ANNOTATION, frozenset(_SEQUENCES[1:3]))


def test_the_holder_is_never_blocked_by_her_own_lock() -> None:
    held = _lock(holder=_FIRST)

    assert not held.blocks(_FIRST, BatchKind.ANNOTATION, frozenset(_SEQUENCES))


def test_levels_with_no_shared_sequence_do_not_collide() -> None:
    held = _lock(sequences=_SEQUENCES[:2])

    assert not held.blocks(_SECOND, BatchKind.ANNOTATION, frozenset(_SEQUENCES[2:]))


def test_an_annotation_request_and_a_review_request_never_block_each_other() -> None:
    held = _lock(kind=BatchKind.REVIEW)

    assert not held.blocks(_SECOND, BatchKind.ANNOTATION, frozenset(_SEQUENCES))


@given(
    mine=st.sets(st.sampled_from(_SEQUENCES)),
    theirs=st.sets(st.sampled_from(_SEQUENCES)),
    kinds=st.tuples(st.sampled_from(BatchKind), st.sampled_from(BatchKind)),
)
def test_a_lock_blocks_exactly_when_the_kind_is_shared_and_a_sequence_is(
    mine: set[SequenceId], theirs: set[SequenceId], kinds: tuple[BatchKind, BatchKind]
) -> None:
    held = _lock(sequences=tuple(theirs), kind=kinds[0])

    blocked = held.blocks(_SECOND, kinds[1], frozenset(mine))

    assert blocked == (kinds[0] is kinds[1] and bool(mine & theirs))


@given(sequences=st.sets(st.sampled_from(_SEQUENCES)))
def test_the_row_reads_back_as_the_lock_that_wrote_it(sequences: set[SequenceId]) -> None:
    lock = _lock(sequences=tuple(sequences))

    read = PartitionLock.from_row(str(lock.id), str(lock.holder), lock.column())

    assert (read.id, read.holder, read.scope, read.sequences, read.made_at, read.arrival) == (
        lock.id,
        lock.holder,
        lock.scope,
        lock.sequences,
        lock.made_at,
        None,
    )


def test_the_body_of_the_record_lists_the_sequences_in_order() -> None:
    lock = _lock(sequences=(_SEQUENCES[2], _SEQUENCES[0]))

    assert lock.body()["sequences"] == [str(_SEQUENCES[0]), str(_SEQUENCES[2])]


def test_releasing_a_lock_names_its_own_record() -> None:
    lock = _lock()

    removal = lock.release()

    assert removal.removed == lock.id
    assert removal.body() == {"removed": str(lock.id)}


def test_the_code_of_an_october_batch_ends_with_its_identifier() -> None:
    made_at = dt.datetime(2030, 10, 2, 8, 0, tzinfo=dt.UTC)

    assert batch_code("S26", made_at, _BATCH) == "S26-1002-6f7b"


def test_the_day_is_the_day_in_utc() -> None:
    late_in_quito = dt.datetime(2030, 10, 1, 22, 30, tzinfo=dt.timezone(-dt.timedelta(hours=5)))

    assert batch_code("S26", late_in_quito, _BATCH) == "S26-1002-6f7b"


@pytest.mark.parametrize(
    ("share", "expected"),
    [
        (0.0, BatchDifficulty.EASY),
        (0.33, BatchDifficulty.EASY),
        (1 / 3, BatchDifficulty.MEDIUM),
        (0.66, BatchDifficulty.MEDIUM),
        (2 / 3, BatchDifficulty.HARD),
        (1.0, BatchDifficulty.HARD),
    ],
)
def test_each_edge_of_a_band_belongs_to_the_band_above(
    share: float, expected: BatchDifficulty
) -> None:
    assert difficulty_class(share) is expected


@pytest.mark.parametrize("share", [-0.01, 1.01, float("inf")])
def test_a_share_outside_zero_to_one_has_no_class(share: float) -> None:
    with pytest.raises(ValueError, match="share from 0 to 1"):
        difficulty_class(share)


@given(a=st.floats(min_value=0, max_value=1), b=st.floats(min_value=0, max_value=1))
def test_a_larger_share_never_gives_an_easier_class(a: float, b: float) -> None:
    order = [BatchDifficulty.EASY, BatchDifficulty.MEDIUM, BatchDifficulty.HARD]

    assert (a <= b) <= (order.index(difficulty_class(a)) <= order.index(difficulty_class(b)))


def _annotation(difficulty: float = 0.5) -> Callable[[], AnnotationBatch]:
    p = proposed_annotation(_SEQUENCES[:2], frozenset({_FIELD}), difficulty=difficulty)
    lock = PartitionLockId(uuid.UUID(int=9))
    return lambda: AnnotationBatch.create(
        p, identifier=_BATCH, code=BatchCode("S26-1002-6f7b"), lock=lock
    )


def test_a_batch_that_asks_no_field_is_refused() -> None:
    p = proposed_annotation(_SEQUENCES[:2], frozenset())

    with pytest.raises(ValueError, match="at least one observation field"):
        AnnotationBatch.create(
            p,
            identifier=_BATCH,
            code=BatchCode("S26-1002-6f7b"),
            lock=PartitionLockId(uuid.UUID(int=9)),
        )


def test_an_annotation_batch_is_not_made_from_a_review_proposal() -> None:
    p = proposed_review(((_SEQUENCES[0], _FIELD),))

    with pytest.raises(ValueError, match="not an annotation batch"):
        AnnotationBatch.create(
            p,
            identifier=_BATCH,
            code=BatchCode("S26-1002-6f7b"),
            lock=PartitionLockId(uuid.UUID(int=9)),
        )


def test_the_new_batch_is_open_and_on_offer_with_the_difficulty_class_of_its_estimate() -> None:
    batch = _annotation(difficulty=0.9)()

    assert (batch.state.value, batch.on_offer, batch.computed_difficulty) == (
        "Open",
        True,
        BatchDifficulty.HARD,
    )
    assert batch.difficulty_override is None


def test_each_sequence_gets_an_open_membership_from_the_time_of_the_batch() -> None:
    batch = _annotation()()
    p = proposed_annotation(_SEQUENCES[:2], frozenset({_FIELD}))

    memberships = batch.admit_sequences(p, made_at=START, ranks={})

    assert [(m.batch, m.sequence, m.period, m.rank) for m in memberships] == [
        (_BATCH, sequence, Interval(START, None), None) for sequence in _SEQUENCES[:2]
    ]
    assert batch.sequences == set(_SEQUENCES[:2])
    assert len({m.id for m in memberships}) == 2


def test_a_proposal_without_sequences_is_refused() -> None:
    batch = _annotation()()
    p = proposed_annotation((), frozenset({_FIELD}))

    with pytest.raises(ValueError, match="never empty"):
        batch.admit_sequences(p, made_at=START, ranks={})


def test_a_proposal_that_names_a_sequence_twice_is_refused() -> None:
    batch = _annotation()()
    p = proposed_annotation((_SEQUENCES[0], _SEQUENCES[0]), frozenset({_FIELD}))

    with pytest.raises(ValueError, match="twice"):
        batch.admit_sequences(p, made_at=START, ranks={})


def test_a_review_batch_holds_each_doubtful_field_from_the_time_of_the_batch() -> None:
    p = proposed_review(((_SEQUENCES[0], _FIELD), (_SEQUENCES[1], _FIELD)))
    review = ReviewBatch.create(
        p,
        identifier=_BATCH,
        code=BatchCode("S26-1002-6f7b"),
        lock=PartitionLockId(uuid.UUID(int=9)),
    )

    held = review.hold_fields(p, made_at=START)

    assert [(h.review_batch, h.sequence, h.field, h.period) for h in held] == [
        (_BATCH, sequence, _FIELD, Interval(START, None)) for sequence in _SEQUENCES[:2]
    ]
    assert review.is_experts_check is False
    assert review.species_group == "birds"


def test_a_review_proposal_without_doubtful_fields_is_refused() -> None:
    p = proposed_review(())
    review = ReviewBatch.create(
        p,
        identifier=_BATCH,
        code=BatchCode("S26-1002-6f7b"),
        lock=PartitionLockId(uuid.UUID(int=9)),
    )

    with pytest.raises(ValueError, match="never empty"):
        review.hold_fields(p, made_at=START)


def test_the_body_of_a_membership_is_its_batch_sequence_period_and_rank() -> None:
    member = BatchMembership.create(_BATCH, _SEQUENCES[0], Interval(START, None), None)

    assert member.body() == {
        "batch": str(_BATCH),
        "sequence": str(_SEQUENCES[0]),
        "period": {"start": "2030-01-07T09:30:00.000000+00:00", "end": None},
        "rank": None,
    }
