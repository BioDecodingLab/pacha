"""The refusals of a change of batches: what two batches share, and what a move or a take-out names.

Two batches merge only when they ask the same fields and are both blind or both not, and
sequences move between them under the same condition (UC-06 V9.1, D-513). A move names two
batches, a take-out names one, and both carry her reason (UC-06 V9.4). Each refusal writes no
record (C10 of D-1066).
"""

from pathlib import Path

import pytest

from pacha.shared_kernel.enumerations import ChangeKind
from pacha.shared_kernel.identifiers import BatchId, PartitionLockId
from tests.support.annotation import PartitionWorld
from tests.support.batch_acts import ActScene, batch_change


def _make_blind(act: ActScene, *batches: BatchId) -> None:
    # No command marks a batch blind after it exists, so the test sets the column that a
    # partition with the blind flag writes (UC-06 V7).
    with act.world.own.transaction() as connection:
        for batch in batches:
            connection.execute("UPDATE annotation_batch SET blind = 1 WHERE id = ?", (str(batch),))


def _join(act: ActScene, kind: ChangeKind, other: BatchId, lock: PartitionLockId) -> None:
    named = (act.offer.batch, other)
    if kind is ChangeKind.MERGE:
        change = batch_change(kind, named)
    else:
        change = batch_change(kind, named, sequences=act.offer.sequences[:1], reason="a card")
    act.world.service.change_batch(act.coordinator, lock, change)


@pytest.mark.parametrize("kind", [ChangeKind.MERGE, ChangeKind.MOVE])
def test_batches_that_ask_other_fields_do_not_exchange_sequences(
    tmp_path: Path, kind: ChangeKind
) -> None:
    """A move, like a merge, needs batches that ask the same fields (D-513)."""
    with PartitionWorld.open(tmp_path) as world:
        act = ActScene.cut(world, sequences=3)
        other, lock = act.another_locked(same_fields=False)
        written = len(world.outbox.appended)
        with pytest.raises(ValueError, match="same fields"):
            _join(act, kind, other.batch, lock)
        assert len(world.outbox.appended) == written


@pytest.mark.parametrize("kind", [ChangeKind.MERGE, ChangeKind.MOVE])
def test_a_blind_batch_does_not_exchange_sequences_with_one_that_is_not(
    tmp_path: Path, kind: ChangeKind
) -> None:
    """The annotators of a blind batch see no proposal, so its answers do not mix with others."""
    with PartitionWorld.open(tmp_path) as world:
        act = ActScene.cut(world, sequences=3)
        other, lock = act.another_locked()
        _make_blind(act, other.batch)
        written = len(world.outbox.appended)
        with pytest.raises(ValueError, match="same fields"):
            _join(act, kind, other.batch, lock)
        assert len(world.outbox.appended) == written


@pytest.mark.parametrize("kind", [ChangeKind.MERGE, ChangeKind.MOVE])
def test_two_blind_batches_exchange_sequences(tmp_path: Path, kind: ChangeKind) -> None:
    """Both batches are blind, so they match and the change is written (D-513)."""
    with PartitionWorld.open(tmp_path) as world:
        act = ActScene.cut(world, sequences=3)
        other, lock = act.another_locked()
        _make_blind(act, act.offer.batch, other.batch)
        written = len(world.outbox.appended)
        _join(act, kind, other.batch, lock)
        assert len(world.outbox.appended) == written + 1


@pytest.mark.parametrize("kind", [ChangeKind.MOVE, ChangeKind.TAKE_OUT])
def test_a_move_or_a_take_out_needs_her_reason(tmp_path: Path, kind: ChangeKind) -> None:
    """The history records why the sequences moved or left, so a change with no reason fails."""
    with PartitionWorld.open(tmp_path) as world:
        act = ActScene.cut(world, sequences=3)
        other, lock = act.another_locked()
        named = (act.offer.batch, other.batch) if kind is ChangeKind.MOVE else (act.offer.batch,)
        written = len(world.outbox.appended)
        change = batch_change(kind, named, sequences=act.offer.sequences[:1], reason=None)
        with pytest.raises(ValueError, match="carry her reason"):
            world.service.change_batch(act.coordinator, lock, change)
        assert len(world.outbox.appended) == written


@pytest.mark.parametrize("kind", [ChangeKind.MOVE, ChangeKind.TAKE_OUT])
def test_a_move_names_two_batches_and_a_take_out_one(tmp_path: Path, kind: ChangeKind) -> None:
    """A move with one batch has no target, and a take-out with two has one batch too many."""
    with PartitionWorld.open(tmp_path) as world:
        act = ActScene.cut(world, sequences=3)
        other, lock = act.another_locked()
        named = (act.offer.batch,) if kind is ChangeKind.MOVE else (act.offer.batch, other.batch)
        written = len(world.outbox.appended)
        change = batch_change(kind, named, sequences=act.offer.sequences[:1], reason="a card")
        with pytest.raises(ValueError, match="carry her reason"):
            world.service.change_batch(act.coordinator, lock, change)
        assert len(world.outbox.appended) == written
