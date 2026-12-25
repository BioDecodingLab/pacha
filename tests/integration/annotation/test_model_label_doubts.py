"""A doubted model label through the real bus and the real SQLite file (UC-21 V16.2, D-943).

Models and datasets writes the record of the doubt as a ``ReviewQueueEntry``, the type that an
expert's doubt of a field also has. Only ``model_label`` in the body tells the two apart. The
tests check that the label's field stays with the annotators, and that the subscriber resumes
from its checkpoint and leaves the same rows after a second handing (C52 of D-1079, D-1091).
"""

import uuid
from pathlib import Path
from typing import TYPE_CHECKING

from pacha.annotation.consult_reads import ConsultRows
from pacha.annotation.subscriber import AnnotationSubscriber
from pacha.annotation.tables import open_own_file
from pacha.shared_kernel.enumerations import ReviewReason, Role
from pacha.shared_kernel.files import database_digest
from pacha.shared_kernel.identifiers import BatchId, PartitionLockId, PersonId, SequenceId
from pacha.shared_kernel.records import Record, make_record
from pacha.shared_kernel.values import ArrivalKey
from tests.support.animals_under_review import AnimalsUnderReview
from tests.support.annotation import KEY, PartitionWorld
from tests.support.bus import Waiting, arrival, stamp_at
from tests.support.consensus import FoundedBatch, draw_nothing
from tests.support.review_queries import ReviewQueue
from tests.support.take import Scene

if TYPE_CHECKING:
    from pydantic import JsonValue

_EXPERT = PersonId(uuid.UUID(int=21))


def _doubt(
    world: PartitionWorld, field_row: str, *, of_a_model: bool, expert: PersonId = _EXPERT
) -> Record:
    body: dict[str, JsonValue] = {"field_of_a_sequence": field_row, "raised_by": str(expert)}
    if of_a_model:
        body["model_label"] = str(uuid.uuid4())
    return make_record(
        world.clock,
        record_type="ReviewQueueEntry",
        version=1,
        author=expert,
        key=KEY,
        body=body,
    )


def _batch(world: PartitionWorld) -> tuple[BatchId, list[SequenceId], list[str]]:
    """Put two sequences in a batch and give each the row of the field that the batch asks."""
    scene = Scene(world)
    offer = scene.annotation_batch(sequences=2)
    world.arrive(*scene.written())
    rows = []
    for sequence in offer.sequences:
        world.give_field_of_a_sequence(sequence, offer.fields[0])
        found = world.rows("SELECT id FROM field_of_a_sequence WHERE sequence = ?", str(sequence))
        rows.append(str(found[0][0]))
    return offer.batch, list(offer.sequences), rows


def test_a_doubted_model_label_leaves_its_field_with_the_annotators(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        batch, (labelled, _), (labelled_row, answered_row) = _batch(world)

        world.arrive(
            _doubt(world, labelled_row, of_a_model=True),
            _doubt(world, answered_row, of_a_model=False),
        )

        waiting = world.service.list_waiting_sequences(_EXPERT, batch)
        for_experts = [str(each.row) for each in ConsultRows(world.own.connection).waiting_queue()]
        kept = {
            str(row): waits
            for row, waits in world.rows(
                "SELECT field_of_a_sequence, waiting FROM review_queue_entry"
            )
        }

    assert {each.sequence for each in waiting} == {labelled}
    assert for_experts == [answered_row]
    assert kept == {labelled_row: 0, answered_row: 1}


def test_a_doubted_model_label_waits_for_no_expert_in_any_state_of_its_field(
    tmp_path: Path,
) -> None:
    with PartitionWorld.open(tmp_path) as world:
        batch = FoundedBatch.found(world)
        draw_nothing(world)
        *agreeing, dissenting = (batch.take() for _ in range(4))
        batch.arrive_waiting()
        states = []
        # The field is Open after two answers, Final after three and Open again after a dissent.
        for voters, kind in (
            (agreeing[:2], "Animal"),
            (agreeing[2:], "Animal"),
            ([dissenting], "Persona"),
        ):
            for voter in voters:
                batch.answer(voter, kind, "Camina")
            batch.arrive_waiting()
            world.arrive(_doubt(world, str(batch.kind_row), of_a_model=True))
            states.append(batch.states()[0][0])

        marks = world.rows("SELECT waiting FROM review_queue_entry")
        for_experts = ConsultRows(world.own.connection).waiting_queue()

    assert states == ["Open", "Final", "Open"]
    assert marks == [(0,), (0,), (0,)]
    assert not for_experts


def test_after_a_restart_a_doubted_model_label_is_applied_once(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        _, _, (first_row, second_row) = _batch(world)
        first = _doubt(world, first_row, of_a_model=True)
        world.arrive(first)
        second = _doubt(world, second_row, of_a_model=True)
        history, minute = world.history, world.minutes
    # The computer is off while the second doubt reaches the cloud store.
    history.land(arrival(second, minute + 1))

    with open_own_file(tmp_path) as own:
        subscriber = AnnotationSubscriber(own).subscriber
        kept = subscriber.checkpoint
        subscriber.catch_up(history, Waiting(history))
        once = database_digest(own.connection)
        subscriber.catch_up(history, Waiting(history))
        twice = database_digest(own.connection)
        moved = subscriber.checkpoint
        entries = own.connection.execute("SELECT COUNT(*) FROM review_queue_entry").fetchone()

    assert kept == ArrivalKey(stamp_at(minute), first.identifier)
    assert moved == ArrivalKey(stamp_at(minute + 1), second.identifier)
    assert twice == once
    assert tuple(entries) == (2,)


def test_an_experts_doubt_of_a_model_label_takes_no_field_from_her_review(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        scene = ReviewQueue.take(world).scene

        world.arrive(_doubt(world, str(scene.field), of_a_model=True, expert=scene.expert))
        shown = world.service.get_next_doubtful_field(scene.expert, None, local_media_only=False)

    assert shown is not None
    assert shown.sequence == scene.sequence


def test_the_doubt_of_a_model_label_changes_no_figure_of_a_review_batch(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        scene = ReviewQueue.take(world).scene
        coordinator = scene.another_expert(Role.COORDINATOR)
        batch = scene.offer.batch
        ((lock,),) = world.rows("SELECT partition_lock FROM batch WHERE id = ?", str(batch))
        # The batch keeps the second field, which never entered the queue of doubts.
        with world.own.transaction() as connection:
            connection.execute(
                "DELETE FROM review_queue_entry WHERE field_of_a_sequence = ?",
                (str(scene.fields[1]),),
            )

        def figures() -> object:
            (summary,) = world.service.list_created_batches(
                coordinator, PartitionLockId(uuid.UUID(str(lock)))
            )
            return summary.doubtful_fields, world.service.get_batch_progress(coordinator, batch)

        before = figures()
        world.arrive(
            *(
                _doubt(world, str(row), of_a_model=True, expert=scene.expert)
                for row in scene.fields[:2]
            )
        )
        after = figures()

    assert after == before


def test_an_animal_with_a_doubted_model_label_asks_no_expert_beside_a_flagged_one(
    tmp_path: Path,
) -> None:
    with AnimalsUnderReview.open(tmp_path) as review:
        review.flag(review.batch, review.annotators[0])
        review.annotate(review.second, "Animal", review.annotators[1])
        offered = review.cut()

        review.world.arrive(_doubt(review.world, str(review.second.kind_row), of_a_model=True))

        assert review.asking(review.rows_held(offered)) == {"first"}


def test_a_batch_keeps_the_reason_of_another_entry_that_stopped_waiting(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        scene = ReviewQueue.take(world).scene
        coordinator = scene.another_expert(Role.COORDINATOR)
        ((lock,),) = world.rows(
            "SELECT partition_lock FROM batch WHERE id = ?", str(scene.offer.batch)
        )
        with world.own.transaction() as connection:
            connection.execute(
                "UPDATE review_queue_entry SET waiting = 0 WHERE field_of_a_sequence = ?",
                (str(scene.fields[1]),),
            )

        (summary,) = world.service.list_created_batches(
            coordinator, PartitionLockId(uuid.UUID(str(lock)))
        )

    assert sorted(each.reason for each in summary.doubtful_fields) == sorted(
        [ReviewReason.FLAG, ReviewReason.ANSWERS_DISAGREE, ReviewReason.ANSWERS_DISAGREE]
    )
