"""Unit tests of the five commands that cancel, delete, free, change or discard a batch (UC-06).

Each test cuts its batches through the commands of UC-06 and lets an annotator take and answer
them, in a world of its own. The act's records land as one file, as another computer's file
would, so the tests read the rows that the subscriber derives once the records arrive (D-370).
A refused act writes no record, and an act that loses on arrival leaves the batch as it was.
"""

import datetime as dt
import json
import uuid
from pathlib import Path

import pytest

from pacha.annotation.errors import PartitionLockLapsed
from pacha.shared_kernel.enumerations import AnswerDisposition, ChangeKind, Role
from pacha.shared_kernel.files import to_column
from pacha.shared_kernel.identifiers import BatchId, PartitionLockId, PersonId
from tests.support.annotation import PartitionWorld
from tests.support.batch_acts import REASON, ActScene, batch_change


def test_a_deleted_batch_frees_its_sequences(tmp_path: Path) -> None:
    """The coordinator deletes a batch that nobody holds, so its sequences enter a partition."""
    with PartitionWorld.open(tmp_path) as world:
        act = ActScene.cut(world)
        world.service.delete_batch(act.coordinator, act.offer.batch)
        act.land()
        state, _, deleted = act.state()
        assert state == "Deleted"
        assert deleted is not None
        act.cuts_again(set(act.offer.sequences), act.offer.fields)


def test_nothing_shows_while_the_deletion_waits_for_its_arrival(tmp_path: Path) -> None:
    """The screen shows the batch removed only once its record arrived as the earliest (V2.2)."""
    with PartitionWorld.open(tmp_path) as world:
        act = ActScene.cut(world)
        world.service.delete_batch(act.coordinator, act.offer.batch)
        assert act.state()[0] == "Open"


def test_a_batch_that_somebody_holds_is_not_deleted(tmp_path: Path) -> None:
    """An assignment holds its batch, even before its person opens it, and nothing is written."""
    with PartitionWorld.open(tmp_path) as world:
        act = ActScene.taken(world)
        written = len(world.outbox.appended)
        with pytest.raises(ValueError, match="cannot be deleted"):
            world.service.delete_batch(act.coordinator, act.offer.batch)
        assert len(world.outbox.appended) == written


def test_a_deletion_loses_to_a_take_that_arrived_first(tmp_path: Path) -> None:
    """An assignment issued at 9:58 beats a deletion made at 10:00, so the take counts (V2.2)."""
    with PartitionWorld.open(tmp_path) as world:
        act = ActScene.cut(world)
        taker = act.scene.person("second annotator", Role.ANNOTATOR)
        take = act.scene.foreign_take(taker, act.offer)
        world.service.delete_batch(act.coordinator, act.offer.batch)
        world.arrive(take)
        act.land()
        assert act.state()[0] == "Open"
        assert world.rows("SELECT counts FROM batch_act") == [(0,)]


def test_a_cancellation_that_keeps_the_answers_closes_the_assignments(tmp_path: Path) -> None:
    """The annotator's assignment closes as Cancelled, and her answers keep counting (UC-06 V6)."""
    with PartitionWorld.open(tmp_path) as world:
        act = ActScene.taken(world)
        act.answer()
        world.service.cancel_batch(act.coordinator, act.offer.batch, REASON, AnswerDisposition.KEEP)
        act.land()
        assert act.state()[:2] == ("Cancelled", REASON)
        assert act.answers is not None
        assert world.rows("SELECT state FROM assignment") == [("Cancelled",)]
        assert world.rows("SELECT reason FROM cancellation") == [(REASON,)]
        assert world.rows("SELECT DISTINCT counted FROM answer") == [(1,)]
        act.cuts_again(set(act.offer.sequences), act.offer.fields)


def test_a_cancellation_that_discards_stops_the_answers_from_counting(tmp_path: Path) -> None:
    """The discarded answer stays in the history, not counted, with the reason (CE-7, D-967)."""
    with PartitionWorld.open(tmp_path) as world:
        act = ActScene.taken(world)
        answers = act.answer()
        world.service.cancel_batch(
            act.coordinator, act.offer.batch, "a faulty model", AnswerDisposition.DISCARD
        )
        act.land()
        assert world.rows("SELECT DISTINCT counted, not_counted_reason FROM answer") == [
            (0, "discarded by a coordinator")
        ]
        assert world.rows("SELECT reason FROM discard") == [("a faulty model",)]
        named = world.rows("SELECT answer FROM discard_discarded_answers ORDER BY answer")
        assert named == [(answer,) for answer in answers]


def test_a_cancellation_that_loses_leaves_the_earlier_one_and_the_answers(tmp_path: Path) -> None:
    """Two coordinators cancel one batch: the earlier record counts, the later one does not."""
    with PartitionWorld.open(tmp_path) as world:
        act = ActScene.taken(world)
        act.answer()
        first = act.cancel_elsewhere("first")
        world.service.cancel_batch(
            act.coordinator, act.offer.batch, "second", AnswerDisposition.DISCARD
        )
        world.arrive_in_one_file(*first)
        act.land()
        assert act.state()[:2] == ("Cancelled", "first")
        assert world.rows("SELECT DISTINCT counted FROM answer") == [(1,)]
        assert world.rows("SELECT reason FROM cancellation") == [("first",)]
        assert world.rows("SELECT 1 FROM discard") == []


def test_a_batch_that_is_not_open_is_not_cancelled(tmp_path: Path) -> None:
    """P3: only an open batch is cancelled, and a refusal writes nothing."""
    with PartitionWorld.open(tmp_path) as world:
        act = ActScene.taken(world)
        world.service.cancel_batch(act.coordinator, act.offer.batch, "one", AnswerDisposition.KEEP)
        act.land()
        written = len(world.outbox.appended)
        with pytest.raises(ValueError, match="only an open batch"):
            world.service.cancel_batch(
                act.coordinator, act.offer.batch, "two", AnswerDisposition.KEEP
            )
        assert len(world.outbox.appended) == written


def test_freeing_the_unanswered_sequences_keeps_the_batch_open(tmp_path: Path) -> None:
    """An annotator answered 1 of 3: the other 2 are free, and the batch goes on (V8)."""
    with PartitionWorld.open(tmp_path) as world:
        act = ActScene.taken(world)
        act.answer()
        world.service.free_unanswered_sequences(
            act.coordinator, act.offer.batch, "the annotator is away", warning_confirmed=True
        )
        act.land()
        first, *rest = act.offer.sequences
        assert act.held() == {first}
        # The batch's own set of sequences and the freed memberships' periods follow the freeing.
        assert world.rows(
            "SELECT sequences FROM annotation_batch WHERE id = ?", str(act.offer.batch)
        ) == [(to_column(frozenset({first})),)]
        ended = world.rows("SELECT period FROM batch_membership WHERE held = 0")
        assert len(ended) == len(rest)
        assert all(json.loads(str(period))["end"] is not None for (period,) in ended)
        assert act.state()[0] == "Open"
        assert world.rows("SELECT reason FROM freeing") == [("the annotator is away",)]
        assert world.rows(
            "SELECT freed_because FROM batch_membership WHERE held = 0 GROUP BY freed_because"
        ) == [("moved out by a coordinator",)]
        act.cuts_again(set(rest), act.offer.fields)
        with pytest.raises(ValueError, match="held by an open"):
            act.cuts_again({first}, act.offer.fields)


def test_freeing_every_sequence_cancels_the_batch(tmp_path: Path) -> None:
    """When nobody answered any sequence, the freeing frees all and cancels the batch (V8.2)."""
    with PartitionWorld.open(tmp_path) as world:
        act = ActScene.taken(world)
        world.service.free_unanswered_sequences(
            act.coordinator, act.offer.batch, REASON, warning_confirmed=False
        )
        act.land()
        assert act.held() == set()
        assert act.state()[:2] == ("Cancelled", REASON)


def test_a_recent_answer_needs_her_confirmation_before_the_freeing(tmp_path: Path) -> None:
    """Someone answered within the days of the notice, so the screen warns first (V8.1, P4)."""
    with PartitionWorld.open(tmp_path) as world:
        act = ActScene.taken(world)
        act.answer()
        written = len(world.outbox.appended)
        with pytest.raises(ValueError, match="confirm the warning"):
            world.service.free_unanswered_sequences(
                act.coordinator, act.offer.batch, "away", warning_confirmed=False
            )
        assert len(world.outbox.appended) == written


def test_a_freeing_loses_to_an_answer_that_arrived_first(tmp_path: Path) -> None:
    """The coordinator frees what the screen shows unanswered, but an answer came first (V8.2)."""
    with PartitionWorld.open(tmp_path) as world:
        act = ActScene.taken(world)
        answered = act.free_while_an_answer_is_in_flight()
        world.arrive_in_one_file(*answered)
        act.land()
        assert act.held() == set(act.offer.sequences)
        assert act.state()[0] == "Open"


def test_the_answers_of_a_complete_batch_are_discarded(tmp_path: Path) -> None:
    """A coordinator discards the answers of a complete batch: they stay, not counted (V10)."""
    with PartitionWorld.open(tmp_path) as world:
        act = ActScene.taken(world)
        answers = act.answer()
        with world.own.transaction() as connection:
            connection.execute("UPDATE batch SET state = 'Complete'")
        world.service.discard_batch_answers(act.coordinator, act.offer.batch, "wrong box tool")
        act.land()
        assert world.rows("SELECT DISTINCT counted, not_counted_reason FROM answer") == [
            (0, "discarded by a coordinator")
        ]
        assert len(answers) == len(world.rows("SELECT 1 FROM discard_discarded_answers"))
        assert world.rows("SELECT reason FROM discard") == [("wrong box tool",)]
        assert act.state()[0] == "Complete"


def test_the_answers_of_a_batch_that_is_not_complete_are_not_discarded(tmp_path: Path) -> None:
    """P3: only a complete batch's answers are discarded, and a refusal writes nothing."""
    with PartitionWorld.open(tmp_path) as world:
        act = ActScene.taken(world)
        written = len(world.outbox.appended)
        with pytest.raises(ValueError, match="only a Complete batch"):
            world.service.discard_batch_answers(act.coordinator, act.offer.batch, "no")
        assert len(world.outbox.appended) == written


def test_a_split_ends_the_batch_and_makes_two_with_new_codes(tmp_path: Path) -> None:
    """A coordinator splits a batch of 4 into two of 2: the old one ends as deleted (V9.4)."""
    with PartitionWorld.open(tmp_path) as world:
        act = ActScene.cut(world, sequences=4)
        lock = act.lock()
        first, second = act.offer.sequences[:2], act.offer.sequences[2:]
        change = batch_change(ChangeKind.SPLIT, (act.offer.batch,), parts=(first, second))
        world.service.change_batch(act.coordinator, lock, change)
        act.land()
        assert act.state()[0] == "Deleted"
        made = list(act.open_batches())
        assert len(made) == 2
        assert {frozenset(act.held(BatchId(uuid.UUID(batch)))) for batch, _ in made} == {
            frozenset(first),
            frozenset(second),
        }
        assert world.rows(
            "SELECT COUNT(DISTINCT partition_lock) FROM batch WHERE state = 'Open'"
        ) == [(1,)]


def test_a_split_keeps_the_rank_of_each_sequence(tmp_path: Path) -> None:
    """A batch cut from a prioritised set keeps the rank of each of its sequences (Q10)."""
    with PartitionWorld.open(tmp_path) as world:
        act = ActScene.cut(world, sequences=2)
        with world.own.transaction() as connection:
            connection.execute("UPDATE batch_membership SET rank = 5")
        lock = act.lock()
        first, second = act.offer.sequences
        change = batch_change(ChangeKind.SPLIT, (act.offer.batch,), parts=((first,), (second,)))
        world.service.change_batch(act.coordinator, lock, change)
        act.land()
        assert world.rows(
            "SELECT m.rank FROM batch_membership m JOIN batch b ON b.id = m.batch"
            " WHERE b.state = 'Open'"
        ) == [(5,), (5,)]


def test_a_merge_joins_two_batches_that_ask_the_same_fields(tmp_path: Path) -> None:
    """Two batches of 3 and 2 merge into one of 5, and both end as deleted (V9.1)."""
    with PartitionWorld.open(tmp_path) as world:
        act = ActScene.cut(world, sequences=3)
        other, lock = act.another_locked()
        change = batch_change(ChangeKind.MERGE, (act.offer.batch, other.batch))
        world.service.change_batch(act.coordinator, lock, change)
        act.land()
        ((merged, _),) = act.open_batches()
        assert act.held(BatchId(uuid.UUID(merged))) == {*act.offer.sequences, *other.sequences}
        assert act.state(other.batch)[0] == "Deleted"


def test_a_move_keeps_both_codes_and_moves_the_sequence(tmp_path: Path) -> None:
    """A sequence moves between two batches: both keep their codes, and the freeing says why."""
    with PartitionWorld.open(tmp_path) as world:
        act = ActScene.cut(world, sequences=3)
        other, lock = act.another_locked()
        moved = act.offer.sequences[0]
        codes = act.open_batches()
        change = batch_change(
            ChangeKind.MOVE, (act.offer.batch, other.batch), sequences=(moved,), reason="a card"
        )
        world.service.change_batch(act.coordinator, lock, change)
        act.land()
        assert act.open_batches() == codes
        assert moved not in act.held()
        assert act.held(other.batch) == {*other.sequences, moved}
        assert world.rows("SELECT reason FROM freeing") == [("a card",)]


def test_a_move_keeps_the_rank_of_each_sequence(tmp_path: Path) -> None:
    """A sequence from a prioritised set keeps its rank in the batch that receives it (V3.2)."""
    with PartitionWorld.open(tmp_path) as world:
        act = ActScene.cut(world, sequences=3)
        other, lock = act.another_locked()
        with world.own.transaction() as connection:
            connection.execute("UPDATE batch_membership SET rank = 5")
        moved = act.offer.sequences[0]
        change = batch_change(
            ChangeKind.MOVE, (act.offer.batch, other.batch), sequences=(moved,), reason="a card"
        )
        world.service.change_batch(act.coordinator, lock, change)
        act.land()
        assert world.rows(
            "SELECT rank FROM batch_membership WHERE batch = ? AND sequence = ? AND held = 1",
            str(other.batch),
            str(moved),
        ) == [(5,)]


def test_a_take_out_frees_the_sequence_for_a_new_partition(tmp_path: Path) -> None:
    """The coordinator takes a sequence out of a batch, which keeps its code, and frees it (V9)."""
    with PartitionWorld.open(tmp_path) as world:
        act = ActScene.cut(world, sequences=3)
        lock = act.lock()
        out = act.offer.sequences[2]
        change = batch_change(
            ChangeKind.TAKE_OUT, (act.offer.batch,), sequences=(out,), reason="a wrong card"
        )
        world.service.change_batch(act.coordinator, lock, change)
        act.land()
        assert act.held() == set(act.offer.sequences[:2])
        # The change leaves the coordinator's lock, which the screen ends, so another may cut.
        world.service.abandon_partition(act.coordinator, lock)
        act.land()
        act.cuts_again({out}, act.offer.fields)


def test_a_take_out_never_leaves_a_batch_empty(tmp_path: Path) -> None:
    """A change never leaves a batch empty: the coordinator deletes the batch instead (V9.1)."""
    with PartitionWorld.open(tmp_path) as world:
        act = ActScene.cut(world, sequences=2)
        lock = act.lock()
        change = batch_change(
            ChangeKind.TAKE_OUT, (act.offer.batch,), sequences=act.offer.sequences, reason="all"
        )
        with pytest.raises(ValueError, match=r"leave batch .* empty"):
            world.service.change_batch(act.coordinator, lock, change)


def test_a_batch_that_somebody_holds_does_not_change(tmp_path: Path) -> None:
    """P4: nobody holds a batch of the change, and a refusal writes nothing."""
    with PartitionWorld.open(tmp_path) as world:
        act = ActScene.taken(world)
        lock = act.lock()
        written = len(world.outbox.appended)
        change = batch_change(
            ChangeKind.TAKE_OUT, (act.offer.batch,), sequences=act.offer.sequences[:1], reason="x"
        )
        with pytest.raises(ValueError, match="is held, has answers"):
            world.service.change_batch(act.coordinator, lock, change)
        assert len(world.outbox.appended) == written


def test_a_change_needs_her_lock_to_hold(tmp_path: Path) -> None:
    """A lock that no longer holds refuses the change (UC-06 E6, D-904)."""
    with PartitionWorld.open(tmp_path) as world:
        act = ActScene.cut(world)
        change = batch_change(
            ChangeKind.TAKE_OUT, (act.offer.batch,), sequences=act.offer.sequences[:1], reason="x"
        )
        with pytest.raises(PartitionLockLapsed):
            world.service.change_batch(act.coordinator, PartitionLockId(uuid.uuid4()), change)


@pytest.mark.parametrize(("minutes", "holds"), [(9, True), (11, False)])
def test_a_lock_lapses_ten_minutes_after_her_computer_stops_answering(
    tmp_path: Path, minutes: int, *, holds: bool
) -> None:
    """The last mark of the lock decides: 9 minutes old holds, 11 minutes old refuses (D-904)."""
    with PartitionWorld.open(tmp_path) as world:
        act = ActScene.cut(world)
        lock = act.lock()
        world.clock.advance(dt.timedelta(minutes=30))
        world.heartbeats.mark_alive(lock, world.clock.now() - dt.timedelta(minutes=minutes))
        written = len(world.outbox.appended)
        change = batch_change(
            ChangeKind.TAKE_OUT, (act.offer.batch,), sequences=act.offer.sequences[:1], reason="x"
        )
        if holds:
            world.service.change_batch(act.coordinator, lock, change)
            assert len(world.outbox.appended) == written + 1
        else:
            with pytest.raises(PartitionLockLapsed):
                world.service.change_batch(act.coordinator, lock, change)
            assert len(world.outbox.appended) == written


def test_a_change_under_the_lock_of_another_coordinator_is_refused(tmp_path: Path) -> None:
    """A lock that holds but belongs to a second coordinator is no lock of the first (UC-06 E6)."""
    with PartitionWorld.open(tmp_path) as world:
        act = ActScene.cut(world)
        other = act.scene.person("second coordinator", Role.COORDINATOR)
        lock = act.lock(holder=other)
        written = len(world.outbox.appended)
        change = batch_change(
            ChangeKind.TAKE_OUT, (act.offer.batch,), sequences=act.offer.sequences[:1], reason="x"
        )
        with pytest.raises(PartitionLockLapsed):
            world.service.change_batch(act.coordinator, lock, change)
        assert len(world.outbox.appended) == written


def test_a_batch_with_answers_and_no_holder_is_not_changed(tmp_path: Path) -> None:
    """A hand-back leaves the answers and no holder, and the answers alone refuse the change."""
    with PartitionWorld.open(tmp_path) as world:
        act = ActScene.taken(world)
        act.answer()
        with world.own.transaction() as connection:
            connection.execute("UPDATE assignment SET state = 'Handed back'")
        lock = act.lock()
        written = len(world.outbox.appended)
        change = batch_change(
            ChangeKind.TAKE_OUT, (act.offer.batch,), sequences=act.offer.sequences[1:], reason="x"
        )
        with pytest.raises(ValueError, match="is held, has answers"):
            world.service.change_batch(act.coordinator, lock, change)
        assert len(world.outbox.appended) == written


def test_a_batch_with_answers_and_no_holder_is_not_deleted(tmp_path: Path) -> None:
    """The answers of a batch that was handed back refuse its deletion too (D-518)."""
    with PartitionWorld.open(tmp_path) as world:
        act = ActScene.taken(world)
        act.answer()
        with world.own.transaction() as connection:
            connection.execute("UPDATE assignment SET state = 'Handed back'")
        written = len(world.outbox.appended)
        with pytest.raises(ValueError, match="cannot be deleted"):
            world.service.delete_batch(act.coordinator, act.offer.batch)
        assert len(world.outbox.appended) == written


def test_a_change_that_loses_leaves_the_old_batch_and_makes_no_new_one(tmp_path: Path) -> None:
    """A take arrives first, so the split does not count and its new batches vanish (V9.4)."""
    with PartitionWorld.open(tmp_path) as world:
        act = ActScene.cut(world, sequences=4)
        lock = act.lock()
        taker = act.scene.person("second annotator", Role.ANNOTATOR)
        take = act.scene.foreign_take(taker, act.offer)
        act.split_in_two(lock)
        world.arrive(take)
        act.land()
        assert [batch for batch, _ in act.open_batches()] == [str(act.offer.batch)]
        assert act.held() == set(act.offer.sequences)


def test_a_review_batch_splits_by_its_doubtful_fields(tmp_path: Path) -> None:
    """A review batch of 4 doubtful fields splits into two review batches of 2 (UC-06 V9)."""
    with PartitionWorld.open(tmp_path) as world:
        scene_batch = ActScene.cut(world)
        review = scene_batch.scene.review_batch(doubts=4)
        scene_batch.land()
        lock = scene_batch.lock(review)
        first, second = review.sequences[:2], review.sequences[2:]
        world.service.change_batch(
            scene_batch.coordinator,
            lock,
            batch_change(ChangeKind.SPLIT, (review.batch,), parts=(first, second)),
        )
        scene_batch.land()
        assert scene_batch.state(review.batch)[0] == "Deleted"
        counts = world.rows(
            "SELECT COUNT(*) FROM held_field h JOIN batch b ON b.id = h.review_batch"
            " WHERE b.state = 'Open' GROUP BY h.review_batch"
        )
        assert counts == [(2,), (2,)]


def test_an_unknown_coordinator_id_is_no_problem_for_the_record(tmp_path: Path) -> None:
    """A record names the person who acted, whoever the fake people view holds (UC-06 pre)."""
    with PartitionWorld.open(tmp_path) as world:
        act = ActScene.cut(world)
        world.service.delete_batch(PersonId(uuid.uuid4()), act.offer.batch)
        act.land()
        assert act.state()[0] == "Deleted"


def test_a_second_discard_names_no_answer_that_stopped_counting_already(tmp_path: Path) -> None:
    """Two coordinators discard one batch's answers: the second discard names none again."""
    with PartitionWorld.open(tmp_path) as world:
        act = ActScene.taken(world)
        answers = act.answer()
        with world.own.transaction() as connection:
            connection.execute("UPDATE batch SET state = 'Complete'")
        world.service.discard_batch_answers(act.coordinator, act.offer.batch, "first")
        act.land()
        world.service.discard_batch_answers(act.coordinator, act.offer.batch, "second")
        act.land()
        # The history keeps both discards, and the second names no answer that the first took.
        assert world.rows("SELECT COUNT(*) FROM discard") == [(2,)]
        assert world.rows("SELECT COUNT(*) FROM discard_discarded_answers") == [(len(answers),)]


def test_an_assignment_that_closed_already_is_not_cancelled_again(tmp_path: Path) -> None:
    """A hand-back closed the assignment first, so the batch's cancellation adds no closing."""
    with PartitionWorld.open(tmp_path) as world:
        act = ActScene.taken(world)
        world.service.cancel_batch(act.coordinator, act.offer.batch, REASON, AnswerDisposition.KEEP)
        with world.own.transaction() as connection:
            connection.execute("UPDATE assignment SET state = 'Handed back'")
        act.land()
        assert world.rows("SELECT state FROM assignment") == [("Handed back",)]
        assert world.rows("SELECT id FROM assignment_closing") == []
        assert act.state()[0] == "Cancelled"
