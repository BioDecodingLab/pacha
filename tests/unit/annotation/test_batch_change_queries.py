"""The queries that read what a batch change did and what it would do (UC-06 V2, V6, V9, V10)."""

import datetime as dt
import json
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import pytest

from pacha.shared_kernel.enumerations import AnswerDisposition, BatchState, ChangeKind
from pacha.shared_kernel.identifiers import BatchId, PersonId
from tests.support.annotation import PartitionWorld
from tests.support.answers import give_facts
from tests.support.assignment_acts import AssignmentActScene
from tests.support.batch_acts import REASON, ActScene, batch_change


@contextmanager
def held_batch(folder: Path) -> Iterator[ActScene]:
    """Open a world with a batch that an annotator took and the facts of its sequences."""
    with PartitionWorld.open(folder) as world:
        act = ActScene.taken(world, sequences=2)
        give_facts(world, act.offer.sequences)
        yield act


def judged(act: ActScene, identifier: int, *, counts: bool, kind: str, late: bool = False) -> None:
    """Keep the verdict of an act on the scene's batch, as the arrival rule keeps it.

    Identifiers start with the trusted time, so an act that comes after a real one needs an
    identifier above it; ``late`` gives one.
    """
    name = str(uuid.UUID(int=identifier | (0xFF << 120) if late else identifier))
    with act.world.own.transaction() as connection:
        connection.execute(
            "INSERT INTO batch_act (id, counts, batches, author, mark) VALUES (?, ?, ?, ?, ?)",
            (
                name,
                int(counts),
                json.dumps([str(act.offer.batch)]),
                str(act.coordinator),
                json.dumps({"id": name, "kind": kind}),
            ),
        )


def test_a_cancellation_that_counted_reports_the_batch_and_the_closed_assignment(
    tmp_path: Path,
) -> None:
    """The result names the cancelled batch and the assignment that the act closed (UC-06 V6.2)."""
    with held_batch(tmp_path) as act:
        act.world.service.cancel_batch(
            act.coordinator, act.offer.batch, REASON, AnswerDisposition.KEEP
        )
        act.land()
        result = act.world.service.get_batch_change_result(act.coordinator, act.offer.batch)
        assert result.counted is True
        assert result.earlier_act is None
        assert [each.state for each in result.batches] == [BatchState.CANCELLED]
        assert act.answers is not None
        assert [each.holder for each in result.assignments_closed] == [act.answers.holder]
        assert (result.answers_discarded, result.sequences_freed) == (0, 0)


def test_an_act_that_lost_reports_nothing_done_and_names_the_act_that_came_first(
    tmp_path: Path,
) -> None:
    """The earlier act that counted wins, so the later one reports no effect (UC-06 V2.2)."""
    with held_batch(tmp_path) as act:
        judged(act, 1, counts=True, kind="cancel")
        judged(act, 2, counts=False, kind="delete")
        result = act.world.service.get_batch_change_result(act.coordinator, act.offer.batch)
        assert result.counted is False
        assert result.earlier_act == "cancel"
        assert result.assignments_closed == ()
        assert (result.answers_discarded, result.fields_reopened, result.sequences_freed) == (
            0,
            0,
            0,
        )


def test_the_last_act_of_the_coordinator_is_hers_and_another_coordinators_is_not(
    tmp_path: Path,
) -> None:
    """A later act of another coordinator that lost does not turn hers into one that lost."""
    with held_batch(tmp_path) as act:
        judged(act, 1, counts=True, kind="free")
        judged(act, 2, counts=False, kind="cancel")
        with act.world.own.transaction() as connection:
            connection.execute(
                "UPDATE batch_act SET author = ? WHERE id = ?",
                (str(uuid.uuid4()), str(uuid.UUID(int=2))),
            )
        result = act.world.service.get_batch_change_result(act.coordinator, act.offer.batch)
        assert (result.counted, result.earlier_act) == (True, None)


def stranger_wrote(act: ActScene, *identifiers: int) -> None:
    """Give the acts of another coordinator, whom the act's coordinator is not, to the numbers."""
    with act.world.own.transaction() as connection:
        for identifier in identifiers:
            connection.execute(
                "UPDATE batch_act SET author = ? WHERE id = ?",
                (str(uuid.uuid4()), str(uuid.UUID(int=identifier))),
            )


def test_an_act_that_lost_names_the_act_that_counted_and_not_the_first_one_written(
    tmp_path: Path,
) -> None:
    """Two acts of another coordinator, the second counting, and hers lost: she reads the second."""
    with held_batch(tmp_path) as act:
        judged(act, 1, counts=False, kind="delete")
        judged(act, 2, counts=True, kind="cancel")
        judged(act, 3, counts=False, kind="free")
        stranger_wrote(act, 1, 2)
        result = act.world.service.get_batch_change_result(act.coordinator, act.offer.batch)
        assert (result.counted, result.earlier_act) == (False, "cancel")


def test_an_act_of_hers_with_the_smaller_identifier_still_names_the_act_that_counted(
    tmp_path: Path,
) -> None:
    """An act counts by its arrival, so hers may lose although it was written first (CE-7)."""
    with held_batch(tmp_path) as act:
        judged(act, 1, counts=False, kind="free")
        judged(act, 2, counts=True, kind="cancel")
        stranger_wrote(act, 2)
        result = act.world.service.get_batch_change_result(act.coordinator, act.offer.batch)
        assert (result.counted, result.earlier_act) == (False, "cancel")


def test_each_coordinator_reads_the_verdict_of_her_own_act_when_two_of_them_cancel_one_batch(
    tmp_path: Path,
) -> None:
    """The record keeps its author, so the earlier cancellation is the other coordinator's alone."""
    with held_batch(tmp_path) as act:
        elsewhere = act.cancel_elsewhere("first")
        act.world.service.cancel_batch(
            act.coordinator, act.offer.batch, "second", AnswerDisposition.KEEP
        )
        act.world.arrive_in_one_file(*elsewhere)
        act.land()
        authors = {
            str(row[0]): bool(row[1])
            for row in act.world.rows("SELECT author, counts FROM batch_act")
        }
        winner = next(person for person, counts in authors.items() if counts)
        assert set(authors) == {str(act.coordinator), winner}
        service = act.world.service
        mine = service.get_batch_change_result(act.coordinator, act.offer.batch)
        theirs = service.get_batch_change_result(PersonId(uuid.UUID(winner)), act.offer.batch)
        assert (mine.counted, mine.earlier_act) == (False, "cancel")
        assert (theirs.counted, theirs.earlier_act) == (True, None)


def test_a_discard_of_a_complete_batch_reports_the_answers_and_the_fields_it_reopened(
    tmp_path: Path,
) -> None:
    """A discard is no judged act, so its rows are the proof; a Final field stays Final.

    Four answers sit on the three fields of the batch's sequences, since a second person
    answered one of them, and one of the three fields is still Final.
    """
    with PartitionWorld.open(tmp_path) as world:
        scene = AssignmentActScene.open(world, sequences=3, complete=True)
        give_facts(world, scene.act.offer.sequences)
        assert (
            world.service.get_batch_change_result(scene.coordinator, scene.act.offer.batch).counted
            is False
        )
        scene.discard(scene.listed)
        scene.act.land()
        second = scene.act.scene.seed_answer(
            scene.annotator("Greta"),
            scene.act.offer.sequences[0],
            scene.listed,
            assignment=scene.assignment,
        )
        with world.own.transaction() as connection:
            connection.execute(
                "INSERT INTO discard_discarded_answers (discard, answer) SELECT id, ? FROM discard",
                (second,),
            )
            connection.execute(
                "UPDATE field_of_a_sequence SET state = 'Final' WHERE id = (SELECT f.id FROM"
                " field_of_a_sequence f WHERE f.field = ? LIMIT 1)",
                (str(scene.listed),),
            )
        result = world.service.get_batch_change_result(scene.coordinator, scene.act.offer.batch)
        assert result.counted is True
        assert result.answers_discarded == 4
        assert result.fields_reopened == 2


def test_a_batch_that_no_act_ended_reports_a_change_only_when_its_rows_show_one(
    tmp_path: Path,
) -> None:
    """A batch with no judged act is changed when it is no longer open or holds a deletion stamp.

    The record of a change may not have arrived, and an open batch with no stamp then reports
    the change as not counted (UC-06 V2.2).
    """
    with held_batch(tmp_path) as act:
        service, own = act.world.service, act.world.own

        def counted() -> bool:
            return service.get_batch_change_result(act.coordinator, act.offer.batch).counted

        assert counted() is False
        with own.transaction() as connection:
            connection.execute("UPDATE batch SET state = ?", (BatchState.CANCELLED.value,))
        assert counted() is True
        with own.transaction() as connection:
            connection.execute("UPDATE batch SET state = ?", (BatchState.OPEN.value,))
            connection.execute("UPDATE batch SET deleted_at = '2030-01-01T00:00:00.000000+00:00'")
        assert counted() is True


def test_a_discard_of_one_answer_is_a_change_that_the_rows_show(tmp_path: Path) -> None:
    """A single discarded answer proves that the discard arrived, as many would (UC-06 V10)."""
    with PartitionWorld.open(tmp_path) as world:
        scene = AssignmentActScene.open(world, sequences=1, complete=True)
        give_facts(world, scene.act.offer.sequences)
        scene.discard(scene.listed)
        scene.act.land()
        result = world.service.get_batch_change_result(scene.coordinator, scene.act.offer.batch)
        assert (result.counted, result.answers_discarded) == (True, 1)


def test_a_split_reports_the_batches_that_it_made(tmp_path: Path) -> None:
    """The deleted batch's sequences now sit in the two batches that the change created."""
    with PartitionWorld.open(tmp_path) as world:
        act = ActScene.cut(world, sequences=3)
        give_facts(world, act.offer.sequences)
        act.split_in_two(act.lock(act.offer))
        act.land()
        result = world.service.get_batch_change_result(act.coordinator, act.offer.batch)
        assert result.counted is True
        assert sorted(each.sequences for each in result.batches) == [1, 2]
        assert all(each.batch != act.offer.batch for each in result.batches)


def test_a_batch_that_a_later_change_deleted_is_no_batch_that_the_split_made(
    tmp_path: Path,
) -> None:
    """A merge may delete one of the two batches of a split, and the split then reports one."""
    with PartitionWorld.open(tmp_path) as world:
        act = ActScene.cut(world, sequences=3)
        give_facts(world, act.offer.sequences)
        act.split_in_two(act.lock(act.offer))
        act.land()
        made = world.service.get_batch_change_result(act.coordinator, act.offer.batch).batches
        with world.own.transaction() as connection:
            connection.execute(
                "UPDATE batch SET deleted_at = '2030-01-01T00:00:00.000000+00:00' WHERE id = ?",
                (str(made[0].batch),),
            )
        again = world.service.get_batch_change_result(act.coordinator, act.offer.batch).batches
        assert [each.batch for each in again] == [made[1].batch]


def a_minute_later(world: PartitionWorld) -> None:
    """Move the trusted time on, so that the next act starts at an instant of its own."""
    world.clock.advance(dt.timedelta(minutes=1))


def test_a_deletion_reports_the_batch_alone_although_others_held_its_sequences(
    tmp_path: Path,
) -> None:
    """The deletion made no batch, so neither the cancelled one nor a later cut is its work."""
    with PartitionWorld.open(tmp_path) as world:
        act = ActScene.cut(world, sequences=3)
        give_facts(world, act.offer.sequences)
        world.service.cancel_batch(act.coordinator, act.offer.batch, REASON, AnswerDisposition.KEEP)
        act.land()
        a_minute_later(world)
        act.cuts_again(set(act.offer.sequences), act.offer.fields)
        act.land()
        [(second, _)] = act.open_batches()
        deleted = BatchId(uuid.UUID(second))
        a_minute_later(world)
        world.service.delete_batch(act.coordinator, deleted)
        act.land()
        a_minute_later(world)
        act.cuts_again(set(act.offer.sequences), act.offer.fields)
        act.land()
        result = world.service.get_batch_change_result(act.coordinator, deleted)
        assert [(each.batch, each.state) for each in result.batches] == [
            (deleted, BatchState.DELETED)
        ]


def test_a_merge_after_a_move_reports_the_merged_batch_alone(tmp_path: Path) -> None:
    """The batch that took the moved sequence holds it since the move, and not since the merge.

    A batch of other sequences is cut at the very instant of the merge, which did not make it.
    """
    with PartitionWorld.open(tmp_path) as world:
        act = ActScene.cut(world, sequences=3)
        target = act.another_batch()
        third = act.another_batch()
        give_facts(world, (*act.offer.sequences, *target.sequences, *third.sequences))
        lock = act.lock(act.offer, target, third)
        a_minute_later(world)
        move = batch_change(
            ChangeKind.MOVE,
            (act.offer.batch, target.batch),
            sequences=act.offer.sequences[:1],
            reason="a card",
        )
        world.service.change_batch(act.coordinator, lock, move)
        act.land()
        a_minute_later(world)
        act.another_batch()
        merge = batch_change(ChangeKind.MERGE, (act.offer.batch, third.batch))
        world.service.change_batch(act.coordinator, lock, merge)
        act.land()
        result = world.service.get_batch_change_result(act.coordinator, act.offer.batch)
        assert [each.sequences for each in result.batches] == [4]


def test_a_split_and_a_merge_of_a_review_batch_report_the_batches_that_each_made(
    tmp_path: Path,
) -> None:
    """A review batch holds doubtful fields where an annotation batch holds sequences (UC-06 V9).

    A review batch of other fields is cut at the very instant of the split, which did not make it.
    """
    with PartitionWorld.open(tmp_path) as world:
        act = ActScene.cut(world)
        review = act.scene.review_batch(doubts=4)
        act.land()
        give_facts(world, review.sequences)
        lock = act.lock(review)
        a_minute_later(world)
        act.scene.review_batch()
        split = batch_change(
            ChangeKind.SPLIT, (review.batch,), parts=(review.sequences[:2], review.sequences[2:])
        )
        world.service.change_batch(act.coordinator, lock, split)
        act.land()
        parts = world.service.get_batch_change_result(act.coordinator, review.batch).batches
        assert [each.sequences for each in parts] == [2, 2]
        a_minute_later(world)
        first, second = (each.batch for each in parts)
        world.service.change_batch(
            act.coordinator, lock, batch_change(ChangeKind.MERGE, (first, second))
        )
        act.land()
        [merged] = world.service.get_batch_change_result(act.coordinator, first).batches
        assert (merged.sequences, merged.state) == (4, BatchState.OPEN)


def test_an_act_that_lost_reports_the_batch_that_it_named_and_not_the_batches_that_another_made(
    tmp_path: Path,
) -> None:
    """Her cancellation lost to a split, so the result names her batch and none of the two parts."""
    with PartitionWorld.open(tmp_path) as world:
        act = ActScene.cut(world, sequences=3)
        give_facts(world, act.offer.sequences)
        act.split_in_two(act.lock(act.offer))
        act.land()
        judged(act, 9, counts=False, kind="cancel", late=True)
        result = world.service.get_batch_change_result(act.coordinator, act.offer.batch)
        assert (result.counted, result.earlier_act) == (False, "change")
        assert [each.batch for each in result.batches] == [act.offer.batch]


def test_the_preview_of_a_split_gives_each_part_a_provisional_batch(tmp_path: Path) -> None:
    """A split shows one open batch for each part, with the part's sequences and a new code."""
    with PartitionWorld.open(tmp_path) as world:
        act = ActScene.cut(world, sequences=3)
        give_facts(world, act.offer.sequences)
        sequences = act.offer.sequences
        change = batch_change(
            ChangeKind.SPLIT, (act.offer.batch,), parts=(sequences[:2], sequences[2:])
        )
        before = len(world.outbox.appended)
        parts = world.service.list_batches_after_change(act.coordinator, change)
        assert [each.sequences for each in parts] == [2, 1]
        assert {each.batch for each in parts}.isdisjoint({act.offer.batch})
        assert len(world.outbox.appended) == before


def test_the_preview_of_a_take_out_and_a_move_keeps_the_codes(tmp_path: Path) -> None:
    """A take-out shrinks the batch, and a move shrinks the source and grows the target."""
    with PartitionWorld.open(tmp_path) as world:
        act = ActScene.cut(world, sequences=3)
        other = act.another_batch(sequences=2)
        give_facts(world, (*act.offer.sequences, *other.sequences))
        taken = batch_change(
            ChangeKind.TAKE_OUT, (act.offer.batch,), sequences=act.offer.sequences[:1]
        )
        [shrunk] = world.service.list_batches_after_change(act.coordinator, taken)
        assert (shrunk.batch, shrunk.sequences) == (act.offer.batch, 2)
        moved = batch_change(
            ChangeKind.MOVE,
            (act.offer.batch, other.batch),
            sequences=act.offer.sequences[:1],
        )
        source, target = world.service.list_batches_after_change(act.coordinator, moved)
        assert (source.batch, source.sequences) == (act.offer.batch, 2)
        assert (target.batch, target.sequences) == (other.batch, 3)


def test_the_preview_of_a_merge_shows_one_batch_with_every_sequence(tmp_path: Path) -> None:
    """A merge of two batches that ask the same fields shows one batch of five sequences."""
    with PartitionWorld.open(tmp_path) as world:
        act = ActScene.cut(world, sequences=3)
        other = act.another_batch(sequences=2)
        give_facts(world, (*act.offer.sequences, *other.sequences))
        merge = batch_change(ChangeKind.MERGE, (act.offer.batch, other.batch))
        [merged] = world.service.list_batches_after_change(act.coordinator, merge)
        assert merged.sequences == 5


def test_the_preview_refuses_a_held_batch(tmp_path: Path) -> None:
    """A batch that somebody holds cannot change, so its preview is refused (P3, D-518)."""
    with held_batch(tmp_path) as act:
        change = batch_change(
            ChangeKind.TAKE_OUT, (act.offer.batch,), sequences=act.offer.sequences[:1]
        )
        with pytest.raises(ValueError, match="is held"):
            act.world.service.list_batches_after_change(act.coordinator, change)


def test_the_preview_refuses_a_batch_with_an_answer_that_nobody_holds_any_more(
    tmp_path: Path,
) -> None:
    """The refusal rests on the answers too, so a Complete assignment keeps the batch as it is."""
    with held_batch(tmp_path) as act:
        act.answer()
        with act.world.own.transaction() as connection:
            connection.execute("UPDATE assignment SET state = 'Complete'")
        change = batch_change(
            ChangeKind.TAKE_OUT, (act.offer.batch,), sequences=act.offer.sequences[:1]
        )
        with pytest.raises(ValueError, match="has answers"):
            act.world.service.list_batches_after_change(act.coordinator, change)


def test_the_preview_refuses_a_take_out_of_every_sequence_and_a_move_of_one_batch(
    tmp_path: Path,
) -> None:
    """The command refuses both, and the preview that comes before it refuses them too."""
    with PartitionWorld.open(tmp_path) as world:
        act = ActScene.cut(world, sequences=2)
        give_facts(world, act.offer.sequences)
        emptied = batch_change(
            ChangeKind.TAKE_OUT, (act.offer.batch,), sequences=act.offer.sequences
        )
        with pytest.raises(ValueError, match="empty"):
            world.service.list_batches_after_change(act.coordinator, emptied)
        moving = batch_change(
            ChangeKind.MOVE, (act.offer.batch,), sequences=act.offer.sequences[:1]
        )
        with pytest.raises(ValueError, match="two batches"):
            world.service.list_batches_after_change(act.coordinator, moving)


def test_a_take_out_reports_the_sequences_that_the_change_freed(tmp_path: Path) -> None:
    """The memberships that a coordinator ended are counted for the batch she changed (A233)."""
    with PartitionWorld.open(tmp_path) as world:
        act = ActScene.cut(world, sequences=3)
        give_facts(world, act.offer.sequences)
        lock = act.lock(act.offer)
        change = batch_change(
            ChangeKind.TAKE_OUT,
            (act.offer.batch,),
            sequences=act.offer.sequences[:2],
            reason="a card",
        )
        world.service.change_batch(act.coordinator, lock, change)
        act.land()
        result = world.service.get_batch_change_result(act.coordinator, act.offer.batch)
        assert result.counted is True
        assert result.sequences_freed == 2
        assert [each.sequences for each in result.batches] == [1]


def test_an_act_that_lost_after_a_cancellation_reports_none_of_its_effects(tmp_path: Path) -> None:
    """The rows show the cancelled assignment, but the later act lost, so it reports no effect."""
    with held_batch(tmp_path) as act:
        service = act.world.service
        service.cancel_batch(act.coordinator, act.offer.batch, REASON, AnswerDisposition.KEEP)
        act.land()
        assert (
            len(
                service.get_batch_change_result(act.coordinator, act.offer.batch).assignments_closed
            )
            == 1
        )
        judged(act, 2, counts=False, kind="delete", late=True)
        result = service.get_batch_change_result(act.coordinator, act.offer.batch)
        assert (result.counted, result.earlier_act) == (False, "cancel")
        assert result.assignments_closed == ()


def test_a_batch_that_freed_a_sequence_is_no_batch_that_a_split_made(tmp_path: Path) -> None:
    """Only a batch that holds a sequence of the deleted one now stands for what the split made."""
    with PartitionWorld.open(tmp_path) as world:
        act = ActScene.cut(world, sequences=3)
        other = act.another_batch(sequences=1)
        give_facts(world, (*act.offer.sequences, *other.sequences))
        act.split_in_two(act.lock(act.offer))
        act.land()
        with world.own.transaction() as connection:
            connection.execute(
                "UPDATE batch_membership SET sequence = ?, held = 0 WHERE batch = ?",
                (str(act.offer.sequences[0]), str(other.batch)),
            )
        result = world.service.get_batch_change_result(act.coordinator, act.offer.batch)
        assert sorted(each.sequences for each in result.batches) == [1, 2]
