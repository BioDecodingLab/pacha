"""The preview of a decision on late answers tells what the batch does once they count (CE-7).

An annotator answers a sequence without a connection and hands the batch back before her answers
arrive. Each test reads the preview and counts her answers, and the offer of the batch then takes
the people whom the preview said that it lacks (UC-07 E7, D-690).
"""

import uuid
from collections.abc import Iterable, Iterator
from pathlib import Path
from typing import Final

import pytest

from pacha.annotation.batch_records import mark_completed
from pacha.annotation.late_answers import LATE_ACTS_DECISION
from pacha.shared_kernel.dtos import RuleEffect
from pacha.shared_kernel.enumerations import (
    AssignmentState,
    HandBackReason,
    MembershipEnd,
    NotCountedReason,
    Role,
)
from pacha.shared_kernel.identifiers import FieldValueId, PersonId, RecordId
from pacha.shared_kernel.records import Record, Verdict
from tests.support.annotation import PartitionWorld
from tests.support.annotation_founding import founding_record
from tests.support.batch_places import coordinator, still_allowed_on
from tests.support.consensus import FoundedBatch, Voter
from tests.support.partition_data import end_membership
from tests.support.records import sample_record
from tests.support.review_answers import ReviewScene
from tests.support.review_votes import seed_vote

_SEES: Final = ("Animal", "Camina")
"""What every annotator sees, except where a scene says otherwise."""


@pytest.fixture
def world(tmp_path: Path) -> Iterator[PartitionWorld]:
    """A world in which the consensus rule limits the people of each batch."""
    with PartitionWorld.open(tmp_path / "world", counts_places=True) as opened:
        yield opened


def _answered(taken: FoundedBatch, *sequences: FoundedBatch) -> Voter:
    """Let one more annotator take the batch and answer some of its sequences."""
    voter = taken.take()
    for each in sequences:
        each.answer(voter, *_SEES)
    taken.arrive_waiting()
    return voter


def _answered_late(*answers: tuple[FoundedBatch, str]) -> list[Record]:
    """Let an annotator answer each sequence offline and hand the batch back; keep her records."""
    batch = answers[0][0]
    late = batch.take()
    batch.arrive_waiting()
    with batch.world.outbox.held() as held:
        for each, kind in answers:
            each.answer(late, kind, "Camina")
    batch.world.service.hand_back_assignment(
        late.person, late.assignment, HandBackReason.NO_TIME, None
    )
    batch.arrive_waiting()
    return list(held)


def _answers_in(late: Iterable[Record]) -> list[RecordId]:
    # The act of a first answer also creates the field of the sequence, which is no answer.
    return [record.identifier for record in late if record.type == "Answer"]


def _preview(world: PartitionWorld, late: Iterable[RecordId]) -> RuleEffect:
    return world.service.get_late_acts_effect(coordinator(world), set(late))


def _count(world: PartitionWorld, late: Iterable[RecordId]) -> None:
    body = {"records": [str(each) for each in late], "choice": "Count", "folder": "SharedFolder"}
    decision = sample_record(record_type=LATE_ACTS_DECISION)
    world.arrive(decision.model_copy(update={"body": body}))


def _lacks(effect: RuleEffect) -> int:
    """Read how many people the one batch of the scene would lack; 0 when no list holds it."""
    changes = [*effect.batches_needing_more, *effect.batches_holding_more]
    assert all(change.people_difference > 0 for change in effect.batches_needing_more)
    assert all(change.people_difference < 0 for change in effect.batches_holding_more)
    return sum(change.people_difference for change in changes)


def _late_expert_answer(
    scene: ReviewScene, expert: PersonId, value: FieldValueId
) -> list[RecordId]:
    """Seed an answer of an expert that arrived after her assignment closed."""
    world = scene.world
    answer = seed_vote(world, expert, value, role=Role.EXPERT, row=scene.field)
    with world.own.transaction() as connection:
        connection.execute(
            "UPDATE answer SET counted = 0, not_counted_reason = ? WHERE id = ?",
            (NotCountedReason.ASSIGNMENT_CLOSED.value, answer),
        )
    world.arrive(*scene.scene.written())
    return [RecordId(uuid.UUID(answer))]


def _free_as_complete(batch: FoundedBatch) -> None:
    """Free the complete sequence, as PACHA does once a field that the batch asks was deleted."""
    end_membership(batch.world, batch.offer.batch, batch.sequence, MembershipEnd.COMPLETE)


@pytest.mark.parametrize(
    ("agreeing", "waiting", "lacks"),
    [(1, 0, 1), (1, 1, 0), (2, 1, -1)],
    ids=["asks one more", "its holder gives the last answer", "needs its holder no more"],
)
def test_a_batch_lacks_the_people_whom_its_offer_takes_once_the_late_answer_counts(
    world: PartitionWorld, agreeing: int, waiting: int, lacks: int
) -> None:
    batch = FoundedBatch.found(world)
    late = _answered_late((batch, "Animal"))
    for _ in range(agreeing):
        _answered(batch, batch)
    holders = {_answered(batch).assignment for _ in range(waiting)}
    world.arrive(*late)

    effect = _preview(world, _answers_in(late))
    _count(world, _answers_in(late))

    # Three annotators have to agree on an ordinary field, and she handed her place back.
    assert _lacks(effect) == lacks
    assert still_allowed_on(world, batch.offer) == max(lacks, 0)
    completing = {each.assignment for each in effect.assignments_becoming_complete}
    assert completing == (holders if lacks < 0 else set())


def test_a_batch_takes_a_person_for_the_sequence_that_a_late_answer_brings_back(
    world: PartitionWorld,
) -> None:
    # Three annotators finished the first sequence, so the batch freed it, and hold the second.
    first, _ = FoundedBatch.found(world, sequences=2).with_the_next_sequence()
    late = _answered_late((first, "Persona"))
    for _ in range(3):
        _answered(first, first)
    world.arrive(*late)
    _free_as_complete(first)

    effect = _preview(world, _answers_in(late))
    _count(world, _answers_in(late))

    assert (_lacks(effect), still_allowed_on(world, first.offer)) == (1, 1)


def test_a_batch_that_lacks_as_many_people_as_before_is_in_neither_list(
    world: PartitionWorld,
) -> None:
    # Nobody answered the second sequence, so the batch takes two people beside its holder either
    # way.
    first, _ = FoundedBatch.found(world, sequences=2).with_the_next_sequence()
    late = _answered_late((first, "Animal"))
    _answered(first)
    world.arrive(*late)

    effect = _preview(world, _answers_in(late))

    assert (_lacks(effect), still_allowed_on(world, first.offer)) == (0, 2)


def test_a_holder_who_answered_a_finished_sequence_is_one_too_many_for_the_other(
    world: PartitionWorld,
) -> None:
    # Three annotators finished the first sequence, and one of them answered the second. The late
    # answer leaves the second sequence one answer short, and two holders can give it.
    first, second = FoundedBatch.found(world, sequences=2).with_the_next_sequence()
    late = _answered_late((second, "Animal"))
    _answered(first, first, second)
    _answered(first, first)
    _answered(first, first)
    world.arrive(*late)

    effect = _preview(world, _answers_in(late))

    assert _lacks(effect) == -1


def test_a_batch_takes_a_person_beside_one_who_finished_it_without_an_answer(
    world: PartitionWorld,
) -> None:
    # A first decision finished the sequence before its last holder answered, so her assignment
    # became Complete. She is asked nothing more once another late answer reopens the sequence.
    batch = FoundedBatch.found(world)
    confirming, late = _answered_late((batch, "Animal")), _answered_late((batch, "Persona"))
    finished = _answered(batch)
    for _ in range(2):
        _answered(batch, batch)
    world.arrive(*confirming, *late)
    _count(world, _answers_in(confirming))
    with world.own.transaction() as connection:
        connection.execute(
            "UPDATE assignment SET state = ? WHERE id = ?",
            (AssignmentState.COMPLETE.value, str(finished.assignment)),
        )
        mark_completed(connection, str(finished.assignment))

    effect = _preview(world, _answers_in(late))
    _count(world, _answers_in(late))

    assert (_lacks(effect), still_allowed_on(world, batch.offer)) == (1, 1)


def test_an_assignment_stays_open_when_a_late_answer_brings_a_sequence_back(
    world: PartitionWorld,
) -> None:
    # Three annotators finished the first sequence, one of them gave her place to a new holder, and
    # two finished the second. The late author contradicts the first and agrees on the second.
    first, second = FoundedBatch.found(world, sequences=2).with_the_next_sequence()
    late = _answered_late((first, "Persona"), (second, "Animal"))
    _answered(first, first, second)
    _answered(first, first, second)
    leaving = _answered(first, first)
    world.service.hand_back_assignment(
        leaving.person, leaving.assignment, HandBackReason.NO_TIME, None
    )
    first.arrive_waiting()
    _answered(first)
    world.arrive(*late)
    _free_as_complete(first)

    effect = _preview(world, _answers_in(late))

    # The new holder answered neither sequence, so the first one is left for them again.
    assert sorted(each.becomes_done for each in effect.sequences_done_changing) == [False, True]
    assert effect.assignments_becoming_complete == ()


def test_a_first_answer_that_the_arrival_check_refused_fills_a_place_once_it_counts(
    world: PartitionWorld,
) -> None:
    batch = FoundedBatch.found(world)
    late = _answered_late((batch, "Animal"))
    _answered(batch)
    world.arrive(*late, verdict=Verdict.NOT_COUNTED)

    effect = _preview(world, _answers_in(late))

    # The fields take two more people beside her, and the holder is one of them.
    assert _lacks(effect) == 1


@pytest.mark.parametrize(
    ("agrees", "lacks"), [(True, -1), (False, 1)], ids=["agrees", "contradicts"]
)
def test_a_review_batch_lacks_the_experts_whom_its_offer_takes_once_a_late_answer_counts(
    world: PartitionWorld, *, agrees: bool, lacks: int
) -> None:
    # One expert who agrees with the annotator makes each doubtful field Final. A late expert agrees
    # on the one field of the batch. Otherwise she contradicts the holder, who has one more field.
    world.arrive(founding_record(world.clock))
    scene = ReviewScene.take(world, doubts=1 if agrees else 2)
    annotator, expert = (scene.another_expert(role) for role in (Role.ANNOTATOR, Role.EXPERT))
    for row in scene.fields:
        seed_vote(world, annotator, scene.values[0], role=Role.ANNOTATOR, row=row)
    if not agrees:
        seed_vote(world, scene.expert, scene.values[0], role=Role.EXPERT, row=scene.field)
    chosen = scene.values[0 if agrees else 1]
    late = _late_expert_answer(scene, expert, chosen)
    before = still_allowed_on(world, scene.offer)

    effect = _preview(world, late)
    _count(world, late)

    assert (before, _lacks(effect)) == (0, lacks)
    assert still_allowed_on(world, scene.offer) == max(lacks, 0)
