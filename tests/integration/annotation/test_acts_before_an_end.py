"""Acts of other people that arrive before the records of what a person did with her own batch.

A person ends her batch, and her computer shows her assignment Complete as soon as the record of
that end is on its disk. No other computer knows of that end before its record arrives, and an act
of another person may have reached the store first. Such an act finds her assignment still working
on every computer, hers included, since each act is judged by the records that arrived before it
(D-370, D-694). The same holds for a field that an expert escalated from her review batch, and for
a review batch that she took while her take waits. Each scene runs on her computer, and a file
rebuilt from the arrived records stands for every other one (QA-4, C52 of D-1079).
"""

from collections import Counter
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

from pacha.annotation.review_reads import ReviewReads
from pacha.shared_kernel.dtos import Doubt
from pacha.shared_kernel.enumerations import (
    AnswerDisposition,
    AssignmentState,
    BatchState,
    HandBackReason,
    Role,
)
from pacha.shared_kernel.files import database_digest, to_column
from pacha.shared_kernel.records import Record
from tests.support.animals_under_review import AnimalsUnderReview
from tests.support.annotation import PartitionWorld
from tests.support.annotation_records import record_seeded_fields, replayed_digest
from tests.support.batch_places import coordinator, counted, newcomers
from tests.support.bus import stamp_at
from tests.support.consensus import FoundedBatch, Voter, take_batch
from tests.support.discards import discard_record
from tests.support.media_facts import MediaFacts
from tests.support.review_queries import ReviewQueue
from tests.support.review_votes import ReviewVotes
from tests.support.take import Offer

type _Act = Callable[[FoundedBatch, Voter], None]
"""An act on the batch of a person, which she or a coordinator does on another computer."""


@pytest.fixture(name="batch")
def _batch(tmp_path: Path) -> Iterator[FoundedBatch]:
    with PartitionWorld.open(tmp_path / "hers", counts_places=True) as world:
        batch = FoundedBatch.found(world, sequences=2)
        record_seeded_fields(world)
        yield batch


def _cancel(batch: FoundedBatch, holder: Voter) -> None:
    who = coordinator(batch.world)
    batch.world.service.cancel_assignment(who, holder.assignment, "de viaje", set())


def _reassign(batch: FoundedBatch, holder: Voter) -> None:
    world = batch.world
    named = world.people.give(newcomers(world, batch.offer, 1)[0].author, Role.ANNOTATOR)
    world.service.reassign_assignment(
        coordinator(world), holder.assignment, named, "de viaje", set()
    )


def _hand_back(batch: FoundedBatch, holder: Voter) -> None:
    batch.world.service.hand_back_assignment(
        holder.person, holder.assignment, HandBackReason.NO_TIME, None
    )


def _cancel_the_batch(batch: FoundedBatch, _: Voter | None = None) -> None:
    batch.world.service.cancel_batch(
        coordinator(batch.world), batch.offer.batch, "se repite", AnswerDisposition.KEEP
    )


def _free_the_unanswered(batch: FoundedBatch, _: Voter) -> None:
    batch.world.service.free_unanswered_sequences(
        coordinator(batch.world), batch.offer.batch, "de viaje", warning_confirmed=True
    )


def _act_arrives_before_her_end(batch: FoundedBatch, act: _Act) -> Voter:
    # She answers one of the two sequences, and the act is done on another computer. Hers has not
    # read that act yet when she answers the other sequence and ends the batch.
    first, second = batch.with_the_next_sequence()
    holder = batch.take()
    first.answer(holder, "Animal", "Camina")
    batch.arrive_waiting()
    elsewhere = _on_another_computer(batch.world, lambda: act(batch, holder))
    second.answer(holder, "Animal", "Camina")
    batch.world.service.end_batch(holder.person, holder.assignment)

    batch.world.arrive_in_one_file(*elsewhere)
    return holder


def _on_another_computer(world: PartitionWorld, act: Callable[[], None]) -> list[Record]:
    with world.outbox.held() as records:
        act()
    return list(records)  # pylint: disable=not-an-iterable  # held() yields a list.


def _state_and_end(world: PartitionWorld, holder: Voter) -> tuple[object, object]:
    ((state, ended),) = world.rows(
        "SELECT state, completed_at FROM assignment WHERE id = ?", str(holder.assignment)
    )
    return state, ended


def _assert_every_other_computer_agrees(world: PartitionWorld, folder: Path) -> None:
    # A stamp that several records share is that of the act, whose records travel in one file.
    landed = sorted(world.history.arrivals.items())
    stamps = Counter(key.stamp for key, _ in landed)
    of_the_act = [each.record for key, each in landed if stamps[key.stamp] > 1]
    rebuilt = replayed_digest(
        folder / "another", [each.record for _, each in landed], live=world, one_file=of_the_act
    )
    assert rebuilt == database_digest(world.own.connection)


@pytest.mark.parametrize(
    ("close", "state", "later_takes"),
    [
        pytest.param(_cancel, AssignmentState.CANCELLED, [True, True, True], id="a cancellation"),
        pytest.param(
            # The person who replaces her holds one of the three places.
            _reassign,
            AssignmentState.REASSIGNED,
            [True, True, False],
            id="a reassignment",
        ),
        pytest.param(
            _hand_back,
            AssignmentState.HANDED_BACK,
            [True, True, True],
            id="her own hand-back on another computer",
        ),
    ],
)
def test_a_closing_that_arrives_before_her_end_closes_her_assignment_and_frees_her_place(
    batch: FoundedBatch,
    tmp_path: Path,
    close: _Act,
    state: AssignmentState,
    later_takes: list[bool],
) -> None:
    holder = _act_arrives_before_her_end(batch, close)
    at_the_closing, _ = _state_and_end(batch.world, holder)

    batch.arrive_waiting()
    takes = newcomers(batch.world, batch.offer, 3)
    batch.world.arrive(*takes)

    assert at_the_closing == state.value
    assert counted(batch.world, takes) == later_takes
    _assert_every_other_computer_agrees(batch.world, tmp_path)


def test_a_cancelled_batch_closes_the_assignment_whose_end_has_not_arrived(
    batch: FoundedBatch, tmp_path: Path
) -> None:
    holder = _act_arrives_before_her_end(batch, _cancel_the_batch)
    at_the_closing, _ = _state_and_end(batch.world, holder)

    batch.arrive_waiting()

    assert at_the_closing == AssignmentState.CANCELLED.value
    _assert_every_other_computer_agrees(batch.world, tmp_path)


def test_a_cancelled_batch_stays_open_for_a_holder_the_coordinator_had_not_seen(
    batch: FoundedBatch, tmp_path: Path
) -> None:
    # The coordinator cancels the batch before the take of its second holder reaches her.
    batch.take()
    batch.arrive_waiting()
    cancelling = _on_another_computer(batch.world, lambda: _cancel_the_batch(batch))
    unseen = batch.take()
    batch.arrive_waiting()
    for sequence in batch.with_the_next_sequence():
        sequence.answer(unseen, "Animal", "Camina")
    batch.world.service.end_batch(unseen.person, unseen.assignment)

    batch.world.arrive_in_one_file(*cancelling)

    # Her end has not arrived, so she still holds the batch and the act names no closing for her
    # (UC-06 V6.2).
    assert batch.world.rows("SELECT DISTINCT state FROM batch") == [(BatchState.OPEN.value,)]
    batch.arrive_waiting()
    _assert_every_other_computer_agrees(batch.world, tmp_path)


def test_a_freeing_dates_the_end_of_an_assignment_whose_own_end_has_not_arrived(
    batch: FoundedBatch, tmp_path: Path
) -> None:
    holder = _act_arrives_before_her_end(batch, _free_the_unanswered)
    freed_at = stamp_at(batch.world.minutes)

    batch.arrive_waiting()

    # The freeing left her nothing to answer, so it completed her assignment before her own end
    # did (UC-06 V8.2).
    assert _state_and_end(batch.world, holder) == (
        AssignmentState.COMPLETE.value,
        to_column(freed_at),
    )
    _assert_every_other_computer_agrees(batch.world, tmp_path)


@pytest.mark.parametrize(
    "ended_by_her", [True, False], ids=["on her computer, which shows her end", "on another one"]
)
def test_a_cancellation_finds_a_review_batch_complete_once_its_last_doubt_ended(
    tmp_path: Path, *, ended_by_her: bool
) -> None:
    with PartitionWorld.open(tmp_path) as world:
        queue = ReviewQueue.take(world, doubts=1)
        scene, votes = queue.scene, ReviewVotes(queue)
        coordinating = scene.another_expert(Role.COORDINATOR)
        flag = votes.flag(queue.flagger, "the ears are hidden")
        cancelling = _on_another_computer(
            world,
            lambda: world.service.cancel_assignment(
                coordinating, scene.assignment, "de viaje", set()
            ),
        )
        if ended_by_her:
            world.service.end_batch(scene.expert, scene.assignment)

        world.arrive(votes.discard(coordinating, flag))
        emptied_at = stamp_at(world.minutes)
        world.arrive(*cancelling)

        # The discard of the only flag left the expert nothing to answer, which completed her
        # batch before the cancellation arrived (UC-16 V14).
        assert _state_and_end(world, Voter(scene.expert, scene.assignment)) == (
            AssignmentState.COMPLETE.value,
            to_column(emptied_at),
        )


# --- A field that an expert escalated from her review batch


@pytest.fixture(name="review")
def _review(tmp_path: Path) -> Iterator[AnimalsUnderReview]:
    with AnimalsUnderReview.open(tmp_path / "hers", apart=True, counts_places=True) as review:
        yield review


def _cut_two_flagged_fields(review: AnimalsUnderReview, *flaggers: Voter) -> Offer:
    for animal, flagger in zip((review.batch, review.second), flaggers, strict=True):
        review.flag(animal, flagger)
    kind, _ = review.batch.kinds
    return review.cut_over((review.batch.sequence, kind), (review.second.sequence, kind))


def _take_two_flagged_fields(review: AnimalsUnderReview) -> tuple[Offer, Voter]:
    offered = _cut_two_flagged_fields(review, *review.annotators)
    return offered, review.take(offered)


def _escalate_the_first(review: AnimalsUnderReview) -> None:
    # The record of her act waits until the test lands it.
    review.world.service.escalate_fields(
        review.her.person, {review.batch.kind_row}, Doubt(reason=None, text="una sombra"), None
    )


def _discard_the_flag_of(review: AnimalsUnderReview, annotator: Voter) -> None:
    (flag,) = review.answers_of(annotator)
    review.world.arrive(discard_record(review.world, coordinator(review.world), flag))


def test_a_doubt_that_ends_leaves_her_the_field_whose_escalation_has_not_arrived(
    review: AnimalsUnderReview, tmp_path: Path
) -> None:
    offered, taken = _take_two_flagged_fields(review)
    _escalate_the_first(review)

    _discard_the_flag_of(review, review.annotators[1])
    at_the_discard = _state_and_end(review.world, taken)
    takes = newcomers(review.world, offered, 2)
    review.world.arrive(*takes)
    review.batch.arrive_waiting()

    # The batch still holds the first field, which takes two experts, and she is one of them until
    # her escalation arrives (UC-07 V3).
    assert at_the_discard == (AssignmentState.ISSUED.value, None)
    assert counted(review.world, takes) == [True, False]
    _assert_every_other_computer_agrees(review.world, tmp_path)


def test_the_last_doubt_ends_her_batch_also_on_a_field_whose_escalation_has_not_arrived(
    review: AnimalsUnderReview, tmp_path: Path
) -> None:
    _, taken = _take_two_flagged_fields(review)
    _escalate_the_first(review)
    _discard_the_flag_of(review, review.annotators[1])

    _discard_the_flag_of(review, review.annotators[0])
    emptied_at = stamp_at(review.world.minutes)
    review.batch.arrive_waiting()

    assert _state_and_end(review.world, taken) == (
        AssignmentState.COMPLETE.value,
        to_column(emptied_at),
    )
    _assert_every_other_computer_agrees(review.world, tmp_path)


def test_a_withdrawal_ends_the_hold_of_a_field_whose_escalation_has_not_arrived(
    review: AnimalsUnderReview, tmp_path: Path
) -> None:
    _, taken = _take_two_flagged_fields(review)
    _escalate_the_first(review)
    review.world.arrive(MediaFacts(review.world).sequence(review.batch.sequence, withdrawn=True))

    _discard_the_flag_of(review, review.annotators[1])
    emptied_at = stamp_at(review.world.minutes)
    review.batch.arrive_waiting()

    # A withdrawn sequence leaves every batch (D-537), so the discard took her last field.
    assert _state_and_end(review.world, taken) == (
        AssignmentState.COMPLETE.value,
        to_column(emptied_at),
    )
    _assert_every_other_computer_agrees(review.world, tmp_path)


def test_a_field_of_an_experts_check_waits_for_her_until_her_escalation_of_it_arrives(
    review: AnimalsUnderReview,
) -> None:
    # A field of a check waits for her while the check holds it, with no entry of the queue.
    offered, taken = _take_two_flagged_fields(review)
    review.make_experts_check(offered, taken.person)
    with review.world.own.transaction() as connection:
        connection.execute("UPDATE review_queue_entry SET waiting = 0")
    _escalate_the_first(review)
    reads = ReviewReads(review.world.own.connection)

    arrived = reads.held_rows(taken.person, arrived_only=True)
    on_her_screens = reads.held_rows(taken.person)

    first, second = review.batch.kind_row, review.second.kind_row
    assert {row.field for row in arrived if row.waiting} == {first, second}
    assert {row.field for row in on_her_screens if row.waiting} == {second}


# --- A review batch whose take has not arrived


def test_a_doubt_that_ends_before_her_take_arrives_leaves_her_review_batch_issued(
    review: AnimalsUnderReview, tmp_path: Path
) -> None:
    _, annotator = review.annotators
    offered = _cut_two_flagged_fields(review, review.her, annotator)
    taken = take_batch(review.world, offered, review.her.person)

    # The field that she flagged is left to another expert (UC-16 E2), so this discard ends the
    # only doubt that she could answer.
    _discard_the_flag_of(review, annotator)
    at_the_discard = _state_and_end(review.world, taken)
    review.batch.arrive_waiting()

    assert at_the_discard == (AssignmentState.ISSUED.value, None)
    _assert_every_other_computer_agrees(review.world, tmp_path)
