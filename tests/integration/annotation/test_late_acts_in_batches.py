"""The preview of a decision on late answers tells what the batch does once they count (CE-7).

An annotator answers a sequence without a connection and hands the batch back before her answers
arrive. Each test reads the preview and counts her answers, and the offer of the batch then takes
the people whom the preview said that it lacks (UC-07 E7, D-690). The scenes of a review batch seed
the late answer of an expert instead.
"""

import datetime as dt
import uuid
from collections.abc import Iterable, Iterator
from pathlib import Path
from typing import Final

import pytest

from pacha.annotation.arrived_state import mark_completed
from pacha.annotation.consensus.field_states import FieldStates
from pacha.annotation.consensus.review_queue import ReviewQueue
from pacha.annotation.late_answers import LATE_ACTS_DECISION
from pacha.shared_kernel.dtos import RuleEffect
from pacha.shared_kernel.enumerations import (
    AssignmentKind,
    AssignmentState,
    HandBackReason,
    NotCountedReason,
    ReviewReason,
    Role,
)
from pacha.shared_kernel.files import to_column
from pacha.shared_kernel.identifiers import FieldValueId, PersonId, RecordId
from pacha.shared_kernel.records import Record, Verdict
from tests.support.annotation import PartitionWorld
from tests.support.annotation_founding import founding_record
from tests.support.batch_places import coordinator, hold_the_sequences, still_allowed_on
from tests.support.bus import stamp_at
from tests.support.consensus import FoundedBatch, Voter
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


def _seed_late_expert_answer(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # One late answer has these parts.
    scene: ReviewScene,
    value: FieldValueId,
    *,
    reason: NotCountedReason | None = NotCountedReason.ASSIGNMENT_CLOSED,
    refused: bool = False,
    minute: int = 0,
    written: int | None = None,
    expert: PersonId | None = None,
) -> list[RecordId]:
    """Seed an answer of another expert to the first field, which arrived and does not count.

    Args:
        scene: The review batch that an expert holds.
        value: The value that the other expert chose.
        reason: Why the answer does not count; None when the arrival check refused it, or when its
            take left it out.
        refused: Whether the arrival check refused it.
        minute: The minute of its arrival. The other seeded answers arrived at minute 0.
        written: The minute at which she wrote it; that of its arrival when None.
        expert: The other expert; a new one when None.

    Returns:
        The one answer.
    """
    world = scene.world
    author = expert or scene.another_expert()
    answer = seed_vote(world, author, value, role=Role.EXPERT, row=scene.field)
    with world.own.transaction() as connection:
        connection.execute(
            "UPDATE answer SET counted = 0, not_counted_reason = ?, refused_on_arrival = ?"
            " WHERE id = ?",
            (None if reason is None else reason.value, int(refused), answer),
        )
        connection.execute(
            "UPDATE observation SET arrived_at = ?, classification_timestamp = ? WHERE id = ?",
            (
                to_column(stamp_at(minute)),
                to_column(stamp_at(minute if written is None else written)),
                answer,
            ),
        )
    return [RecordId(uuid.UUID(answer))]


def _seed_the_take_of(world: PartitionWorld, late: Iterable[RecordId]) -> RecordId:
    """Seed the take that left some answers out, and a decision that had named them."""
    take, decision = str(uuid.uuid4()), str(uuid.uuid4())
    with world.own.transaction() as connection:
        for answer in map(str, late):
            connection.execute(
                "INSERT INTO arrived_take (id, holder, kind, qualified)"
                " SELECT ?, classified_by, ?, 0 FROM answer WHERE id = ?",
                (take, AssignmentKind.REVIEW.value, answer),
            )
            connection.execute("UPDATE answer SET assignment = ? WHERE id = ?", (take, answer))
            connection.execute(
                "INSERT INTO late_answer_decision (record, answer) VALUES (?, ?)",
                (decision, answer),
            )
    return RecordId(uuid.UUID(take))


def _send_to_the_experts(scene: ReviewScene, *, share: float = 0.0) -> None:
    """Judge the seeded fields as PACHA does, so that each one enters the review queue.

    Args:
        scene: The review batch, with the votes on its fields.
        share: The share of the Final sequences that the random check draws.
    """
    with scene.world.own.transaction() as connection:
        # A draw reads the rule in force when the last field became Final, and the seeded votes
        # arrived at minute 0 (D-1095).
        connection.execute(
            "UPDATE consensus_rule SET random_check_share = ?, blank_audit_share = 0,"
            " arrived_at = ?",
            (share, to_column(stamp_at(-2))),
        )
        queue = ReviewQueue(connection)
        for row in scene.fields:
            judgement = FieldStates(connection).derive(row)
            assert judgement is not None
            queue.keep(row, judgement)
        queue.draw_sequences_of(scene.fields)


def _seed_flags(scene: ReviewScene) -> None:
    """Let one annotator flag each field of the batch, and a second one agree with her value."""
    flagging, agreeing = (scene.another_expert(Role.ANNOTATOR) for _ in range(2))
    for row in scene.fields:
        for person in (flagging, agreeing):
            seed_vote(
                scene.world,
                person,
                scene.values[0],
                role=Role.ANNOTATOR,
                row=row,
                flagged=person == flagging,
            )


def _seed_agreement(scene: ReviewScene) -> None:
    """Let three annotators agree on each field of the batch, which makes it Final."""
    for _ in range(3):
        annotator = scene.another_expert(Role.ANNOTATOR)
        for row in scene.fields:
            seed_vote(scene.world, annotator, scene.values[0], role=Role.ANNOTATOR, row=row)


def _state_of_the_holder(scene: ReviewScene) -> AssignmentState:
    """Read the state of the assignment that holds the review batch."""
    query = "SELECT state FROM assignment WHERE id = ?"
    ((state,),) = scene.world.rows(query, str(scene.assignment))
    return AssignmentState(str(state))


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


def test_a_batch_takes_nobody_for_a_freed_sequence_that_a_late_answer_reopens(
    world: PartitionWorld,
) -> None:
    # Three annotators finished the first sequence, so the batch freed it, and the same three hold
    # the second. The late answer contradicts them, and a new partition asks for the first one.
    first, _ = FoundedBatch.found(world, sequences=2).with_the_next_sequence()
    late = _answered_late((first, "Persona"))
    for _ in range(3):
        _answered(first, first)
    world.arrive(*late)

    effect = _preview(world, _answers_in(late))
    _count(world, _answers_in(late))

    assert {each.sequence for each in effect.leaving_final} == {first.sequence}
    assert (_lacks(effect), still_allowed_on(world, first.offer)) == (0, 0)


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


def test_each_holder_whose_sequence_a_late_answer_finishes_is_one_too_many(
    world: PartitionWorld,
) -> None:
    # One annotator answered both sequences, and each of two holders answered another one of them.
    # The late answers finish both, so neither holder has the other's sequence left to answer.
    first, second = FoundedBatch.found(world, sequences=2).with_the_next_sequence()
    late = _answered_late((first, "Animal"), (second, "Animal"))
    _answered(first, first, second)
    holders = {_answered(first, first).assignment, _answered(first, second).assignment}
    world.arrive(*late)

    effect = _preview(world, _answers_in(late))

    assert _lacks(effect) == -2
    assert {each.assignment for each in effect.assignments_becoming_complete} == holders


def test_a_holder_who_called_the_sequence_blank_is_not_one_too_many(
    world: PartitionWorld,
) -> None:
    # A blank has no animal to describe, so she gave no behaviour. The late answer makes both fields
    # Final, and she counts as one who answered the sequence.
    batch = FoundedBatch.found(world)
    late = _answered_late((batch, "Animal"))
    holder = _answered(batch).person
    for _ in range(2):
        _answered(batch, batch)
    blank = batch.kinds[1]["Vacía"]
    seed_vote(world, holder, blank, role=Role.ANNOTATOR, row=batch.kind_row)
    world.arrive(*late)

    effect = _preview(world, _answers_in(late))

    assert len(effect.becoming_final) == 2
    assert _lacks(effect) == 0


def test_an_answer_that_still_waits_moves_nothing_in_the_preview(world: PartitionWorld) -> None:
    # The coordinator annotates too, and her own answer has not left her computer. No decision makes
    # it arrive, so she stays the holder who has still to give the last answer (D-370).
    batch = FoundedBatch.found(world)
    for _ in range(2):
        _answered(batch, batch)
    batch.answer(_answered(batch), *_SEES)
    waiting = _answers_in(world.outbox.appended[-1])

    effect = _preview(world, waiting)

    assert len(waiting) == 2
    assert (effect.becoming_final, _lacks(effect)) == ((), 0)


@pytest.mark.parametrize(
    ("arrived", "lacks"), [(True, 1), (False, 0)], ids=["arrived", "still waits"]
)
def test_a_batch_takes_a_person_beside_one_who_finished_it_without_an_answer(
    world: PartitionWorld, *, arrived: bool, lacks: int
) -> None:
    # A first decision finished the sequence before its last holder answered, so her assignment
    # became Complete. She is asked nothing more once another late answer reopens the sequence. A
    # completion that still waits on her computer frees her of nothing yet (D-370).
    batch = FoundedBatch.found(world)
    confirming, late = _answered_late((batch, "Animal")), _answered_late((batch, "Persona"))
    finished = _answered(batch)
    for _ in range(2):
        _answered(batch, batch)
    world.arrive(*confirming, *late)
    hold_the_sequences(world, batch.offer)
    _count(world, _answers_in(confirming))
    with world.own.transaction() as connection:
        connection.execute(
            "UPDATE assignment SET state = ? WHERE id = ?",
            (AssignmentState.COMPLETE.value, str(finished.assignment)),
        )
        if arrived:
            mark_completed(connection, str(finished.assignment))

    effect = _preview(world, _answers_in(late))
    _count(world, _answers_in(late))

    assert (_lacks(effect), still_allowed_on(world, batch.offer)) == (lacks, lacks)


def test_a_late_answer_that_reopens_a_freed_sequence_leaves_nobody_work_on_it(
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
    newcomer = _answered(first)
    world.arrive(*late)

    effect = _preview(world, _answers_in(late))

    # The new holder answered neither sequence. The late answer completes the second one, and the
    # batch had freed the first one, so nothing is left for them.
    assert {each.sequence for each in effect.leaving_final} == {first.sequence}
    assert [(each.sequence, each.becomes_done) for each in effect.sequences_done_changing] == [
        (second.sequence, True)
    ]
    assert newcomer.assignment in {each.assignment for each in effect.assignments_becoming_complete}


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


def _review_with_a_late_answer(
    world: PartitionWorld, *, agrees: bool
) -> tuple[ReviewScene, list[RecordId]]:
    """Let an expert hold a review batch to which another expert's answer came too late.

    One expert who agrees with the annotators makes each flagged field Final. The late expert agrees
    on the one field of the batch. Otherwise she contradicts the holder, who has one more field.

    Args:
        world: A fresh world.
        agrees: Whether the late expert agrees.

    Returns:
        The batch, and the late answer.
    """
    world.arrive(founding_record(world.clock))
    scene = ReviewScene.take(world, doubts=1 if agrees else 2)
    _seed_flags(scene)
    if not agrees:
        seed_vote(world, scene.expert, scene.values[0], role=Role.EXPERT, row=scene.field)
    _send_to_the_experts(scene)
    late = _seed_late_expert_answer(scene, scene.values[0 if agrees else 1])
    world.arrive(*scene.scene.written())
    return scene, late


@pytest.mark.parametrize(
    ("agrees", "lacks"), [(True, -1), (False, 1)], ids=["agrees", "contradicts"]
)
def test_a_review_batch_lacks_the_experts_whom_its_offer_takes_once_a_late_answer_counts(
    world: PartitionWorld, *, agrees: bool, lacks: int
) -> None:
    scene, late = _review_with_a_late_answer(world, agrees=agrees)
    before = still_allowed_on(world, scene.offer)

    effect = _preview(world, late)
    _count(world, late)

    assert (before, _lacks(effect)) == (0, lacks)
    assert still_allowed_on(world, scene.offer) == max(lacks, 0)
    assert (_state_of_the_holder(scene) is AssignmentState.COMPLETE) == (lacks < 0)


@pytest.mark.parametrize("agrees", [True, False], ids=["agrees", "contradicts"])
def test_an_experts_check_is_in_neither_list_whatever_a_late_answer_does(
    world: PartitionWorld, *, agrees: bool
) -> None:
    # PACHA cuts a check for one expert, who owes a blind answer on every row of it (UC-47 V6).
    scene, late = _review_with_a_late_answer(world, agrees=agrees)
    with world.own.transaction() as connection:
        connection.execute(
            "UPDATE review_batch SET is_experts_check = 1, checked_by = ?", (str(scene.expert),)
        )

    effect = _preview(world, late)
    _count(world, late)

    assert (_lacks(effect), still_allowed_on(world, scene.offer)) == (0, 0)
    assert _state_of_the_holder(scene) is not AssignmentState.COMPLETE


def _drawn_review_with_a_late_answer(
    world: PartitionWorld, *, reason: NotCountedReason | None, minute: int, refused: bool = False
) -> tuple[ReviewScene, list[RecordId]]:
    """Let an expert hold a field that the random check drew at minute 0.

    The draw asks for one blind answer that arrives after it (D-731).

    Args:
        world: A fresh world.
        reason: Why another expert's answer does not count; None when the arrival check refused it,
            or when its take left it out.
        minute: The minute at which that answer arrived.
        refused: Whether the arrival check refused it.

    Returns:
        The batch, and the late answer.
    """
    world.arrive(founding_record(world.clock))
    scene = ReviewScene.take(world, doubts=1)
    _seed_agreement(scene)
    _send_to_the_experts(scene, share=1.0)
    late = _seed_late_expert_answer(
        scene, scene.values[0], reason=reason, refused=refused, minute=minute
    )
    world.arrive(*scene.scene.written())
    # The coordinator reads the preview after the draw.
    world.clock.advance(dt.timedelta(hours=1))
    return scene, late


@pytest.mark.parametrize(
    ("minute", "lacks"), [(1, -1), (-1, 0)], ids=["after the draw", "before the draw"]
)
def test_a_late_answer_frees_the_holder_of_a_drawn_field_when_it_arrived_after_the_draw(
    world: PartitionWorld, minute: int, lacks: int
) -> None:
    # An answer that Annotation refused keeps its own arrival once a decision counts it.
    closed = NotCountedReason.ASSIGNMENT_CLOSED
    scene, late = _drawn_review_with_a_late_answer(world, reason=closed, minute=minute)

    effect = _preview(world, late)
    _count(world, late)

    assert _lacks(effect) == lacks
    assert (_state_of_the_holder(scene) is AssignmentState.COMPLETE) == (lacks < 0)


def test_an_answer_that_the_arrival_check_refused_checks_a_field_drawn_before_the_decision(
    world: PartitionWorld,
) -> None:
    # The history hands such an answer again at the arrival of the decision, which comes after the
    # draw, although the answer itself came before it.
    _, late = _drawn_review_with_a_late_answer(world, reason=None, refused=True, minute=-1)

    assert _lacks(_preview(world, late)) == -1


@pytest.mark.parametrize(
    ("minute", "lacks"), [(1, -1), (-1, 0)], ids=["after the draw", "before the draw"]
)
def test_an_answer_that_a_late_take_brings_in_counts_from_the_earlier_decision_that_named_it(
    world: PartitionWorld, minute: int, lacks: int
) -> None:
    # The history handed the answer at the arrival of that decision, and the take left it out, since
    # its holder became an expert only later. A draw after the decision asks for another answer.
    _, late = _drawn_review_with_a_late_answer(world, reason=None, minute=minute)
    take = _seed_the_take_of(world, late)

    assert _lacks(_preview(world, [take])) == lacks


def test_the_preview_foretells_no_draw_of_the_sequence_that_a_late_answer_finishes(
    world: PartitionWorld,
) -> None:
    # The draw hashes the arrival stamp of the decision, which has none yet (D-1085). The rule here
    # draws every sequence, so the field would still ask for the holder if the preview drew.
    world.arrive(founding_record(world.clock))
    scene = ReviewScene.take(world, doubts=1)
    _seed_flags(scene)
    _send_to_the_experts(scene, share=1.0)
    late = _seed_late_expert_answer(scene, scene.values[0])
    world.arrive(*scene.scene.written())

    assert _lacks(_preview(world, late)) == -1


def test_an_older_late_answer_ends_no_wait_of_a_doubt_that_came_after_her_newer_one(
    world: PartitionWorld,
) -> None:
    # An expert answered one field twice, and her newer answer arrived first. The audit then
    # disagreed with the field, and her older answer arrived last. Once both count, only the newer
    # one stands, and the doubt still waits for an answer that arrives after it (UC-47 V3.2).
    world.arrive(founding_record(world.clock))
    scene = ReviewScene.take(world, doubts=1)
    _seed_agreement(scene)
    _send_to_the_experts(scene)
    expert, value = scene.another_expert(), scene.values[0]
    late = [
        *_seed_late_expert_answer(scene, value, written=-1, minute=1, expert=expert),
        *_seed_late_expert_answer(scene, value, written=-2, minute=3, expert=expert),
    ]
    _seed_disagreement_of_the_audit(scene, minute=2)
    world.arrive(*scene.scene.written())
    world.clock.advance(dt.timedelta(hours=1))

    effect = _preview(world, late)
    _count(world, late)

    assert _lacks(effect) == 0
    assert world.rows("SELECT waiting FROM review_queue_entry") == [(1,)]
    assert _state_of_the_holder(scene) is not AssignmentState.COMPLETE


def _seed_disagreement_of_the_audit(scene: ReviewScene, *, minute: int) -> None:
    """Let a doubt of the audit wait on the first field since a minute."""
    with scene.world.own.transaction() as connection:
        connection.execute(
            "INSERT INTO review_queue_entry (id, reason, entered_queue_at, waiting,"
            " field_of_a_sequence, entered_queue_record) VALUES (?1, ?2, ?3, 1, ?4, ?1)",
            (
                str(uuid.uuid4()),
                ReviewReason.DISAGREEMENT_OF_THE_AUDIT.value,
                to_column(stamp_at(minute)),
                str(scene.field),
            ),
        )
