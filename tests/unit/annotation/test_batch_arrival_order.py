"""A coordinator's act counts only when it is the earliest act that the coordinator's screen lacked.

The screen shows an act done once its records arrived, so a change that waits for its arrival
shows nothing, and an act that the coordinator wrote from a screen that lacked an earlier act
loses on arrival (UC-06 V2.2, V6.2, V8.2, V9.4; CE-7, D-370). Each test writes its acts from one
view and lands them in the order that the cloud store gives, which is the order of the arrival
rule.
"""

from pathlib import Path

import pytest

from pacha.shared_kernel.enumerations import AnswerDisposition, ChangeKind, Role
from pacha.shared_kernel.identifiers import BatchId, PartitionLockId, SequenceId
from tests.support.annotation import PartitionWorld
from tests.support.batch_acts import REASON, ActScene, batch_change


def _take_out(act: ActScene, lock: PartitionLockId, sequence: SequenceId, batch: BatchId) -> None:
    change = batch_change(
        ChangeKind.TAKE_OUT, (batch,), sequences=(sequence,), reason="a wrong card"
    )
    act.world.service.change_batch(act.coordinator, lock, change)


def test_a_split_loses_to_a_take_out_that_arrived_first(tmp_path: Path) -> None:
    """The coordinator's view lacks the take-out, so the split would hold the freed sequence."""
    with PartitionWorld.open(tmp_path) as world:
        act = ActScene.cut(world, sequences=4)
        lock = act.lock()
        out, *kept = act.offer.sequences
        written = len(world.outbox.appended)
        _take_out(act, lock, out, act.offer.batch)
        parts = ((out, kept[0]), (kept[1], kept[2]))
        world.service.change_batch(
            act.coordinator, lock, batch_change(ChangeKind.SPLIT, (act.offer.batch,), parts=parts)
        )
        # The take-out lands first. Then another coordinator cuts the sequence that it freed.
        act.land(written)
        world.service.abandon_partition(act.coordinator, lock)
        act.land(written + 2)
        before = len(world.outbox.appended)
        act.cuts_again({out}, act.offer.fields)
        act.land(*range(before, len(world.outbox.appended)))
        act.land(written + 1)

        assert act.state()[0] == "Open"
        assert act.held() == set(kept)
        assert len(act.open_batches()) == 2
        assert act.held_twice() == []
        assert world.rows("SELECT counts FROM batch_act ORDER BY rowid")[:2] == [(1,), (0,)]


@pytest.mark.parametrize("later", ["delete", "cancel"])
def test_a_deletion_or_a_cancellation_loses_to_a_take_out_that_arrived_first(
    tmp_path: Path, later: str
) -> None:
    """Every act loses to an earlier act that the coordinator's screen lacked, not only a change."""
    with PartitionWorld.open(tmp_path) as world:
        act = ActScene.cut(world, sequences=3)
        lock = act.lock()
        written = len(world.outbox.appended)
        _take_out(act, lock, act.offer.sequences[0], act.offer.batch)
        if later == "delete":
            world.service.delete_batch(act.coordinator, act.offer.batch)
        else:
            world.service.cancel_batch(
                act.coordinator, act.offer.batch, REASON, AnswerDisposition.KEEP
            )
        act.land(written, written + 1)

        assert act.state()[0] == "Open"
        assert act.held() == set(act.offer.sequences[1:])
        assert world.rows("SELECT counts FROM batch_act ORDER BY rowid") == [(1,), (0,)]


@pytest.mark.parametrize("stale", ["source", "target"])
def test_a_split_loses_to_a_move_that_arrived_first(tmp_path: Path, stale: str) -> None:
    """A move changes both its batches, so a split of either from the old view loses (V9.4)."""
    with PartitionWorld.open(tmp_path) as world:
        act = ActScene.cut(world, sequences=3)
        other, lock = act.another_locked()
        moved = act.offer.sequences[0]
        written = len(world.outbox.appended)
        world.service.change_batch(
            act.coordinator,
            lock,
            batch_change(
                ChangeKind.MOVE, (act.offer.batch, other.batch), sequences=(moved,), reason="a card"
            ),
        )
        split = act.offer if stale == "source" else other
        first, second = split.sequences[:1], split.sequences[1:]
        world.service.change_batch(
            act.coordinator,
            lock,
            batch_change(ChangeKind.SPLIT, (split.batch,), parts=(first, second)),
        )
        act.land(written, written + 1)

        assert len(act.open_batches()) == 2
        assert act.held() == {*act.offer.sequences[1:]}
        assert act.held(other.batch) == {*other.sequences, moved}
        assert world.rows("SELECT counts FROM batch_act ORDER BY rowid") == [(1,), (0,)]


def test_two_take_outs_in_a_row_both_count(tmp_path: Path) -> None:
    """The screen shows the first take-out once it arrived, so the second rests on it (V9.4)."""
    with PartitionWorld.open(tmp_path) as world:
        act = ActScene.cut(world, sequences=4)
        lock = act.lock()
        _take_out(act, lock, act.offer.sequences[3], act.offer.batch)
        act.land()
        _take_out(act, lock, act.offer.sequences[2], act.offer.batch)
        act.land()

        assert act.held() == set(act.offer.sequences[:2])
        assert world.rows("SELECT counts FROM batch_act ORDER BY rowid") == [(1,), (1,)]


def test_nothing_shows_while_a_split_waits_for_its_arrival(tmp_path: Path) -> None:
    """The coordinator's file shows the old batch alone until the split arrived (V9.4, I-27)."""
    with PartitionWorld.open(tmp_path) as world:
        act = ActScene.cut(world, sequences=4)
        lock = act.lock()
        act.split_in_two(lock)

        assert [batch for batch, _ in act.open_batches()] == [str(act.offer.batch)]
        assert world.rows("SELECT COUNT(*) FROM batch_membership") == [(4,)]
        assert act.held_twice() == []

        act.land()
        assert len(act.open_batches()) == 2
        assert act.held_twice() == []


def test_nothing_shows_while_a_review_split_waits_for_its_arrival(tmp_path: Path) -> None:
    """The held fields of a review batch's parts show only once the split arrived (V9.4)."""
    with PartitionWorld.open(tmp_path) as world:
        act = ActScene.cut(world)
        review = act.scene.review_batch(doubts=4)
        act.land()
        lock = act.lock(review)
        first, second = review.sequences[:2], review.sequences[2:]
        world.service.change_batch(
            act.coordinator,
            lock,
            batch_change(ChangeKind.SPLIT, (review.batch,), parts=(first, second)),
        )

        assert len(act.open_batches()) == 2
        assert world.rows("SELECT COUNT(*) FROM held_field") == [(4,)]

        act.land()
        assert len(act.open_batches()) == 3
        assert world.rows("SELECT COUNT(*) FROM held_field") == [(8,)]


def test_nothing_shows_while_a_move_waits_for_its_arrival(tmp_path: Path) -> None:
    """A move's freeing and its new membership change no row before the move arrived (V9.4)."""
    with PartitionWorld.open(tmp_path) as world:
        act = ActScene.cut(world, sequences=3)
        other, lock = act.another_locked()
        moved = act.offer.sequences[0]
        world.service.change_batch(
            act.coordinator,
            lock,
            batch_change(
                ChangeKind.MOVE, (act.offer.batch, other.batch), sequences=(moved,), reason="a card"
            ),
        )

        assert act.held() == set(act.offer.sequences)
        assert act.held(other.batch) == set(other.sequences)

        act.land()
        assert act.held(other.batch) == {*other.sequences, moved}


def test_a_cancellation_loses_to_a_take_that_arrived_first(tmp_path: Path) -> None:
    """A take that the screen had not shown has no closing in the act, so the act loses (V6.2)."""
    with PartitionWorld.open(tmp_path) as world:
        act = ActScene.taken(world)
        taker = act.scene.person("second annotator", Role.ANNOTATOR)
        take = act.scene.foreign_take(taker, act.offer)
        world.service.cancel_batch(act.coordinator, act.offer.batch, REASON, AnswerDisposition.KEEP)
        world.arrive(take)
        act.land()

        # The batch stays open, and no assignment stays Issued on a Cancelled batch.
        assert act.state()[0] == "Open"
        assert world.rows("SELECT DISTINCT state FROM assignment") == [("Issued",)]
        assert world.rows("SELECT counts FROM batch_act") == [(0,)]


@pytest.mark.parametrize("act_kind", ["delete", "cancel"])
def test_a_take_that_still_waits_for_its_arrival_holds_nothing_against_an_act(
    tmp_path: Path, act_kind: str
) -> None:
    """A take written after the coordinator's act has not arrived, so it is no earlier (D-370).

    Every computer reaches its verdict from the records that arrived before the act, and the take
    arrives later everywhere. A computer that counted the waiting take as a holder would judge the
    act lost while every other computer judges it counted, and no replay would mend the gap (D-694).
    """
    with PartitionWorld.open(tmp_path) as world:
        act = ActScene.cut(world, sequences=3)
        annotator = act.scene.person("annotator", Role.ANNOTATOR)
        world.media.sizes[act.offer.batch] = 1_000
        written = len(world.outbox.appended)
        if act_kind == "delete":
            world.service.delete_batch(act.coordinator, act.offer.batch)
        else:
            world.service.cancel_batch(
                act.coordinator, act.offer.batch, REASON, AnswerDisposition.KEEP
            )
        world.service.take_batch(annotator, act.offer.batch)
        act.land(written)

        ended = "Deleted" if act_kind == "delete" else "Cancelled"
        assert act.state()[0] == ended
        assert world.rows("SELECT counts FROM batch_act") == [(1,)]


def test_a_cancellation_closes_every_assignment_that_her_screen_showed(tmp_path: Path) -> None:
    """Two annotators hold the batch and both takes arrived, so both close as Cancelled (V6.2)."""
    with PartitionWorld.open(tmp_path) as world:
        act = ActScene.taken(world)
        taker = act.scene.person("second annotator", Role.ANNOTATOR)
        world.arrive(act.scene.foreign_take(taker, act.offer))
        world.service.cancel_batch(act.coordinator, act.offer.batch, REASON, AnswerDisposition.KEEP)
        act.land()

        assert act.state()[0] == "Cancelled"
        assert world.rows("SELECT state FROM assignment") == [("Cancelled",), ("Cancelled",)]
        assert len(world.rows("SELECT id FROM assignment_closing")) == 2


def test_a_cancellation_that_discards_loses_to_an_answer_that_arrived_first(tmp_path: Path) -> None:
    """An answer that the screen lacked is one the discard could not name, so it loses (V6.2)."""
    with PartitionWorld.open(tmp_path) as world:
        act = ActScene.taken(world)
        assert act.answers is not None
        with world.outbox.held() as in_flight:
            act.answers.record()
        answered = list(in_flight)  # pylint: disable=not-an-iterable  # held() yields a list.
        world.service.cancel_batch(
            act.coordinator, act.offer.batch, REASON, AnswerDisposition.DISCARD
        )
        world.arrive_in_one_file(*answered)
        act.land()

        # The batch stays open, nothing is discarded, and the answer keeps counting.
        assert act.state()[0] == "Open"
        assert world.rows("SELECT DISTINCT counted FROM answer") == [(1,)]
        assert world.rows("SELECT 1 FROM discard") == []
        assert world.rows("SELECT DISTINCT state FROM assignment") == [("Being worked",)]
        assert world.rows("SELECT counts FROM batch_act") == [(0,)]


def test_a_cancellation_that_keeps_the_answers_keeps_one_that_arrived_first(tmp_path: Path) -> None:
    """The coordinator keeps the answers, so an answer that arrived first stays counted (V6.2)."""
    with PartitionWorld.open(tmp_path) as world:
        act = ActScene.taken(world)
        assert act.answers is not None
        with world.outbox.held() as in_flight:
            act.answers.record()
        answered = list(in_flight)  # pylint: disable=not-an-iterable  # held() yields a list.
        world.service.cancel_batch(act.coordinator, act.offer.batch, REASON, AnswerDisposition.KEEP)
        world.arrive_in_one_file(*answered)
        act.land()

        assert act.state()[:2] == ("Cancelled", REASON)
        assert world.rows("SELECT DISTINCT counted FROM answer") == [(1,)]
        assert world.rows("SELECT counts FROM batch_act") == [(1,)]


def test_a_cancellation_that_discards_names_the_answers_that_her_screen_showed(
    tmp_path: Path,
) -> None:
    """An answer that landed before the coordinator wrote is in the discard, so it loses nothing."""
    with PartitionWorld.open(tmp_path) as world:
        act = ActScene.taken(world)
        answers = act.answer()
        world.service.cancel_batch(
            act.coordinator, act.offer.batch, REASON, AnswerDisposition.DISCARD
        )
        act.land()

        assert act.state()[0] == "Cancelled"
        named = world.rows("SELECT answer FROM discard_discarded_answers ORDER BY answer")
        assert named == [(answer,) for answer in answers]


def test_a_cancellation_that_discards_names_an_answer_that_arrived_not_counted(
    tmp_path: Path,
) -> None:
    """The screen showed the answer even though it counts for nothing, so the discard counts (V6.2).

    The annotator's assignment closed before the annotator's answer reached the cloud store, so
    the answer arrived not counted, with its reason. It is in the coordinator's file when the
    coordinator writes, and only an answer that the file lacked makes the discard lose.
    """
    with PartitionWorld.open(tmp_path) as world:
        act = ActScene.taken(world)
        assert act.answers is not None
        with world.outbox.held() as in_flight:
            act.answers.record()
        answered = list(in_flight)  # pylint: disable=not-an-iterable  # held() yields a list.
        with world.own.transaction() as connection:
            connection.execute(
                "UPDATE assignment SET state = 'Handed back' WHERE id = ?",
                (str(act.answers.assignment),),
            )
        world.arrive_in_one_file(*answered)
        arrived = world.rows("SELECT DISTINCT counted, not_counted_reason FROM answer")
        world.service.cancel_batch(
            act.coordinator, act.offer.batch, REASON, AnswerDisposition.DISCARD
        )
        act.land()

        assert arrived == [(0, "assignment closed")]
        assert act.state()[0] == "Cancelled"
        assert world.rows("SELECT counts FROM batch_act") == [(1,)]
        # The answer was not counted, so the discard names nothing and the answer keeps its reason.
        assert world.rows("SELECT 1 FROM discard_discarded_answers") == []
        assert world.rows("SELECT DISTINCT not_counted_reason FROM answer") == [
            ("assignment closed",)
        ]


@pytest.mark.parametrize("act_kind", ["delete", "cancel", "free"])
def test_an_act_counts_after_her_own_take_out_that_arrived(tmp_path: Path, act_kind: str) -> None:
    """The screen showed the coordinator's counted take-out, so no later act loses to it (V9.4)."""
    with PartitionWorld.open(tmp_path) as world:
        act = ActScene.cut(world, sequences=3)
        lock = act.lock()
        _take_out(act, lock, act.offer.sequences[0], act.offer.batch)
        act.land()
        batch = act.offer.batch
        match act_kind:
            case "delete":
                world.service.delete_batch(act.coordinator, batch)
            case "cancel":
                world.service.cancel_batch(act.coordinator, batch, REASON, AnswerDisposition.KEEP)
            case _:
                world.service.free_unanswered_sequences(
                    act.coordinator, batch, REASON, warning_confirmed=False
                )
        act.land()

        ended = "Deleted" if act_kind == "delete" else "Cancelled"
        assert act.state()[0] == ended
        assert world.rows("SELECT counts FROM batch_act ORDER BY rowid") == [(1,), (1,)]
