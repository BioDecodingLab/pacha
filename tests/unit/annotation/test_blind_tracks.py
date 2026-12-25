"""The animals that the screen of a blind batch shows its annotator (UC-02 V17, UC-06 V7).

A blind batch measures what people see without a model. No scenario brings a sequence back to her
after a coordinator discarded her answer, or lets her set work aside on it or leave it open.
"""

import datetime as dt
import uuid
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

from pacha.annotation.errors import SequenceNoLongerInBatch
from pacha.annotation.service import Annotation
from pacha.shared_kernel.dtos import (
    BatchNaming,
    BehaviourSpanView,
    BoxPlacement,
    FrameRef,
    NamedPerson,
    SequenceAnswer,
)
from pacha.shared_kernel.enumerations import BoxKind, MembershipEnd, NotCountedReason, Role
from pacha.shared_kernel.identifiers import AssignmentId, ModelId, PersonId, SequenceId
from tests.support.annotation import PartitionWorld
from tests.support.annotation_founding import founding_record
from tests.support.answers import AnswerScene
from tests.support.boxes import BOX
from tests.support.take import Scene
from tests.support.track_queries import her_listed_answer, seed_box

_SECOND = dt.timedelta(seconds=1)


def _make_every_batch_blind(world: PartitionWorld) -> None:
    with world.own.transaction() as connection:
        connection.execute("UPDATE annotation_batch SET blind = 1")


@pytest.fixture(name="scene")
def _blind_scene(tmp_path: Path) -> Iterator[AnswerScene]:
    """An annotator's taken batch of one sequence with one track, in a blind batch."""
    with PartitionWorld.open(tmp_path) as world:
        scene = AnswerScene.take(world)
        world.media.orders[scene.sequence] = scene.media
        _make_every_batch_blind(world)
        yield scene


def _discard_her_answer(scene: AnswerScene) -> None:
    # A coordinator discards the answer, so the sequence comes back to her (UC-06 V10).
    with scene.world.own.transaction() as connection:
        connection.execute(
            "UPDATE answer SET counted = 0, not_counted_reason = ?",
            (NotCountedReason.DISCARDED_BY_A_COORDINATOR.value,),
        )


@pytest.mark.parametrize(
    "keep",
    [Annotation.set_aside_sequence, Annotation.keep_partial_answer],
    ids=["set aside", "left open"],
)
def test_a_blind_batch_shows_the_work_that_she_set_aside_or_left_open_as_she_left_it(
    scene: AnswerScene,
    keep: Callable[[Annotation, PersonId, AssignmentId, SequenceId, SequenceAnswer], None],
) -> None:
    span = BehaviourSpanView(behaviour="Feeding", start=_SECOND, end=2 * _SECOND)
    partial = scene.answer(spans=(span,))
    keep(scene.world.service, scene.holder, scene.assignment, scene.sequence, partial)

    shown = scene.world.service.get_next_sequence(scene.holder, scene.assignment)

    assert shown is not None
    # She placed no box on the track, so only her answer keeps it on the screen.
    (view,) = [each for each in shown.tracks if each.track == scene.track]
    assert (view.boxes, view.behaviour_spans) == ((), (span,))


def test_a_blind_batch_reads_the_spans_of_a_discarded_answer_from_her_records(
    scene: AnswerScene,
) -> None:
    span = BehaviourSpanView(behaviour=str(scene.values[0]), start=_SECOND, end=2 * _SECOND)
    scene.record(scene.answer(spans=(span,)))
    _discard_her_answer(scene)

    shown = scene.world.service.get_next_sequence(scene.holder, scene.assignment)

    assert shown is not None
    (view,) = [each for each in shown.tracks if each.track == scene.track]
    assert view.behaviour_spans == (span,)


def test_a_blind_batch_keeps_a_track_with_her_box_that_her_set_aside_work_leaves_out(
    scene: AnswerScene,
) -> None:
    scene.record()
    seed_box(scene, BoxKind.PLACED, observation=her_listed_answer(scene))
    _discard_her_answer(scene)
    no_track = scene.answer().model_copy(update={"track_answers": ()})
    scene.world.service.set_aside_sequence(scene.holder, scene.assignment, scene.sequence, no_track)

    shown = scene.world.service.get_next_sequence(scene.holder, scene.assignment)

    assert shown is not None
    assert [each.track for each in shown.tracks] == [scene.track]


def test_a_blind_batch_gives_no_proposal_on_an_animal_that_she_boxed(scene: AnswerScene) -> None:
    proposal = scene.propose(scene.values[0], 0.8, ModelId(uuid.uuid4()))
    seed_box(scene, BoxKind.DETECTED, observation=proposal)
    scene.record()
    seed_box(scene, BoxKind.PLACED, observation=her_listed_answer(scene))
    _discard_her_answer(scene)

    shown = scene.world.service.get_next_sequence(scene.holder, scene.assignment)

    assert shown is not None
    assert [each.track for each in shown.tracks] == [scene.track]
    assert shown.proposals == ()


def _give_her_a_plain_batch_that_lost_the_sequence(scene: AnswerScene) -> None:
    # A coordinator took the sequence out of a plain batch, cut it into her blind one, and gave
    # her the plain batch last (UC-06 V9, UC-01 E1).
    maker = Scene(scene.world)
    coordinator = maker.person("coordinator", Role.COORDINATOR)
    plain = maker.annotation_batch(sequences=1, fields=2)
    scene.world.clock.advance(_SECOND)
    her = NamedPerson(person=scene.holder, time_limit=None)
    scene.world.service.assign_batch(
        coordinator, {BatchNaming(batch=plain.batch, people=frozenset({her}))}
    )
    with scene.world.own.transaction() as connection:
        connection.execute(
            "INSERT INTO batch_membership"
            " (id, rank, period, held, freed_because, sequence, batch, freeing, arrived)"
            " SELECT ?, rank, period, 0, ?, sequence, ?, NULL, 1 FROM batch_membership"
            " WHERE batch = ?",
            (
                str(uuid.uuid4()),
                MembershipEnd.MOVED_OUT_BY_A_COORDINATOR.value,
                str(plain.batch),
                str(scene.offer.batch),
            ),
        )


def _seed_an_animal_of_the_detector(scene: AnswerScene) -> None:
    proposal = scene.propose(scene.values[0], 0.8, ModelId(uuid.uuid4()))
    seed_box(scene, BoxKind.DETECTED, observation=proposal)


def _free_the_blind_batch_as_complete(scene: AnswerScene) -> None:
    with scene.world.own.transaction() as connection:
        connection.execute(
            "UPDATE batch_membership SET held = 0, freed_because = ? WHERE batch = ?",
            (MembershipEnd.COMPLETE.value, str(scene.offer.batch)),
        )


def test_a_blind_batch_stays_blind_beside_a_later_plain_batch_that_lost_the_sequence(
    scene: AnswerScene,
) -> None:
    _seed_an_animal_of_the_detector(scene)
    _give_her_a_plain_batch_that_lost_the_sequence(scene)

    # place_box gives the animal it starts the founding field «Tipo de observación».
    scene.world.arrive(founding_record(scene.world.clock))

    shown = scene.world.service.get_next_sequence(scene.holder, scene.assignment)
    listed = scene.world.service.list_tracks(scene.holder, scene.sequence)
    frame = FrameRef(medium=scene.media[0], instant=None)
    scene.world.service.place_box(
        scene.holder, scene.sequence, BoxPlacement(track=None, frame=frame, box=BOX)
    )

    assert shown is not None
    assert (list(shown.tracks), listed) == ([], [])
    # The box she places goes to the blind batch, which holds the sequence.
    (drawn,) = scene.world.service.list_tracks(scene.holder, scene.sequence)
    assert drawn.track != scene.track


def test_a_plain_batch_that_lost_the_sequence_refuses_her_box_after_she_ended_the_blind_one(
    scene: AnswerScene,
) -> None:
    # She changes nothing through a Complete assignment, so her Issued one on the plain batch
    # decides, although the blind batch still holds the sequence (UC-02 V10).
    scene.record()
    scene.world.service.end_batch(scene.holder, scene.assignment)
    _give_her_a_plain_batch_that_lost_the_sequence(scene)
    # place_box needs the founding field «Tipo de observación», so only the guard can stop it.
    scene.world.arrive(founding_record(scene.world.clock))
    frame = FrameRef(medium=scene.media[0], instant=None)

    with pytest.raises(SequenceNoLongerInBatch):
        scene.world.service.place_box(
            scene.holder, scene.sequence, BoxPlacement(track=None, frame=frame, box=BOX)
        )


def test_a_blind_batch_that_completed_the_sequence_stays_blind_beside_that_plain_batch(
    scene: AnswerScene,
) -> None:
    _seed_an_animal_of_the_detector(scene)
    _give_her_a_plain_batch_that_lost_the_sequence(scene)
    _free_the_blind_batch_as_complete(scene)

    listed = scene.world.service.list_tracks(scene.holder, scene.sequence)

    assert listed == []


def test_a_plain_batch_that_holds_a_reopened_sequence_comes_before_the_blind_one_that_completed_it(
    scene: AnswerScene,
) -> None:
    _seed_an_animal_of_the_detector(scene)
    _give_her_a_plain_batch_that_lost_the_sequence(scene)
    _free_the_blind_batch_as_complete(scene)
    # The sequence reopened, and a coordinator cut it into the plain batch (UC-06 V11.2).
    with scene.world.own.transaction() as connection:
        connection.execute(
            "UPDATE batch_membership SET held = 1, freed_because = NULL WHERE batch <> ?",
            (str(scene.offer.batch),),
        )

    listed = scene.world.service.list_tracks(scene.holder, scene.sequence)

    assert [each.track for each in listed] == [scene.track]
