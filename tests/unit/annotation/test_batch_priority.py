"""The priority of a batch of ranked sequences after a change, and in the preview of one (D-533).

The scenes cut a station, which ranks nothing, so each test writes on the memberships the ranks
that a cut of a released set would give them (UC-06 V3.2).
"""

import datetime as dt
import uuid
from collections.abc import Sequence
from pathlib import Path

from pacha.shared_kernel.dtos import BatchChange
from pacha.shared_kernel.enumerations import ChangeKind
from pacha.shared_kernel.identifiers import BatchId, SequenceId
from tests.support.annotation import PartitionWorld
from tests.support.answers import give_facts
from tests.support.batch_acts import ActScene, batch_change


def _rank(
    world: PartitionWorld, batch: BatchId, sequences: Sequence[SequenceId], first: int
) -> None:
    with world.own.transaction() as connection:
        for rank, sequence in enumerate(sequences, start=first):
            connection.execute(
                "UPDATE batch_membership SET rank = ? WHERE batch = ? AND sequence = ?",
                (rank, str(batch), str(sequence)),
            )


def _previewed(act: ActScene, change: BatchChange) -> list[int | None]:
    shown = act.world.service.list_batches_after_change(act.coordinator, change)
    return [each.priority for each in shown]


def test_a_batch_that_loses_the_sequence_of_its_best_rank_takes_the_next(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        act = ActScene.cut(world, sequences=4)
        _rank(world, act.offer.batch, act.offer.sequences, first=1)
        take_out = batch_change(
            ChangeKind.TAKE_OUT,
            (act.offer.batch,),
            sequences=(act.offer.sequences[0],),
            reason="a wrong card",
        )

        world.service.change_batch(act.coordinator, act.lock(), take_out)
        act.land()

        rows = world.rows(
            "SELECT priority FROM annotation_batch WHERE id = ?", str(act.offer.batch)
        )
        assert rows == [(2,)]


def test_the_preview_of_a_split_gives_each_part_the_best_rank_it_would_hold(
    tmp_path: Path,
) -> None:
    with PartitionWorld.open(tmp_path) as world:
        act = ActScene.cut(world, sequences=4)
        give_facts(world, act.offer.sequences)
        _rank(world, act.offer.batch, act.offer.sequences, first=1)
        one, two, three, four = act.offer.sequences
        split = batch_change(
            ChangeKind.SPLIT, (act.offer.batch,), parts=((one, two), (three, four))
        )

        assert _previewed(act, split) == [1, 3]


def test_the_preview_of_a_merge_gives_the_best_rank_of_both_batches(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        act = ActScene.cut(world, sequences=2)
        other = act.another_batch(sequences=2)
        give_facts(world, (*act.offer.sequences, *other.sequences))
        _rank(world, act.offer.batch, act.offer.sequences, first=1)
        _rank(world, other.batch, other.sequences, first=3)
        merge = batch_change(ChangeKind.MERGE, (other.batch, act.offer.batch))

        assert _previewed(act, merge) == [1]


def test_the_preview_of_a_move_gives_each_batch_the_best_rank_it_would_hold(
    tmp_path: Path,
) -> None:
    with PartitionWorld.open(tmp_path) as world:
        act = ActScene.cut(world, sequences=4)
        other = act.another_batch(sequences=2)
        give_facts(world, (*act.offer.sequences, *other.sequences))
        _rank(world, act.offer.batch, act.offer.sequences, first=1)
        _rank(world, other.batch, other.sequences, first=5)
        move = batch_change(
            ChangeKind.MOVE,
            (act.offer.batch, other.batch),
            sequences=(act.offer.sequences[0],),
            reason="a wrong card",
        )

        assert _previewed(act, move) == [2, 1]


def test_the_preview_reads_no_rank_of_a_sequence_that_its_batch_no_longer_holds(
    tmp_path: Path,
) -> None:
    with PartitionWorld.open(tmp_path) as world:
        act = ActScene.cut(world, sequences=4)
        give_facts(world, act.offer.sequences)
        _rank(world, act.offer.batch, act.offer.sequences, first=1)
        first = act.offer.sequences[0]
        take_out = batch_change(
            ChangeKind.TAKE_OUT, (act.offer.batch,), sequences=(first,), reason="a wrong card"
        )
        world.service.change_batch(act.coordinator, act.lock(), take_out)
        act.land()
        # The next day her lock has lapsed, and a later cut takes the sequence, so both batches of
        # the merge have held it.
        world.clock.advance(dt.timedelta(days=1))
        act.cuts_again({first}, act.offer.fields)
        act.land()
        again = BatchId(uuid.UUID(str(act.records_of("AnnotationBatch")[-1].identifier)))
        merge = batch_change(ChangeKind.MERGE, (act.offer.batch, again))

        assert _previewed(act, merge) == [2]
