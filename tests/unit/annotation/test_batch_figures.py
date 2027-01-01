"""Unit tests of the answers and the minutes that a batch still needs (UC-06 main.4, UC-07 main.1).

The page of the batches, the list to assign and the preview of a change each show the two figures,
and one count gives them to all three. Under the default rule a field that nobody answered needs
three answers, so a new batch of three sequences and one field needs nine.
"""

import datetime as dt
import uuid
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import NamedTuple

import pytest

from pacha.shared_kernel.dtos import BatchChange, BatchSummary, BatchToDistribute
from pacha.shared_kernel.enumerations import ChangeKind, MembershipEnd, Role
from pacha.shared_kernel.files import to_column
from pacha.shared_kernel.identifiers import BatchId, PartitionLockId, PersonId
from tests.support.animals_apart import APART, AnimalsApart
from tests.support.annotation import PartitionWorld
from tests.support.annotation_founding import founding_record
from tests.support.answers import give_facts
from tests.support.assign_queries import AssignScene
from tests.support.batch_acts import ActScene, batch_change
from tests.support.offer_scene import OfferScene
from tests.support.partition_data import end_membership
from tests.support.take import Offer

_SECONDS = 40
"""The time of one answer in these tests, which the seeded answer of each scene gives."""


class _Figures(NamedTuple):
    """What one screen shows of a batch: its answers still needed and its minutes to finish."""

    answers: int
    minutes: dt.timedelta


def _needing(answers: int) -> _Figures:
    return _Figures(answers, answers * dt.timedelta(seconds=_SECONDS))


def _of(shown: BatchSummary) -> _Figures:
    return _Figures(shown.answers_still_needed, shown.expected_minutes)


def _on_both_screens(
    world: PartitionWorld, coordinator: PersonId, batch: BatchId
) -> tuple[_Figures, _Figures]:
    """Give the figures of a batch on the page of the batches and in the list to assign."""
    ((lock,),) = world.rows("SELECT partition_lock FROM batch WHERE id = ?", str(batch))
    created = world.service.list_created_batches(coordinator, PartitionLockId(uuid.UUID(str(lock))))
    (summary,) = (each for each in created if each.batch == batch)
    to_assign: BatchToDistribute = world.service.get_batch_to_distribute(coordinator, batch)
    return _of(summary), _Figures(to_assign.answers_needed, to_assign.expected_minutes)


@pytest.fixture(name="scene")
def _scene(tmp_path: Path) -> Iterator[AssignScene]:
    with AssignScene.open(tmp_path / "figures") as made:
        made.offers.timed(made.zoe, count=1, seconds=_SECONDS, proposals=False)
        yield made


def _fresh(scene: AssignScene) -> Offer:
    return scene.fresh


def _answered(scene: AssignScene) -> Offer:
    return scene.answered


def _review(scene: AssignScene) -> Offer:
    return scene.review


@pytest.mark.parametrize(
    ("batch_of", "answers"),
    [(_fresh, 9), (_answered, 3), (_review, 2)],
    ids=["nobody answered it", "each field needs one more", "two doubtful fields"],
)
def test_a_batch_shows_the_same_figures_on_its_page_and_in_the_list_to_assign(
    scene: AssignScene, batch_of: Callable[[AssignScene], Offer], answers: int
) -> None:
    created, to_assign = _on_both_screens(scene.world, scene.coordinator, batch_of(scene).batch)

    assert created == to_assign == _needing(answers)


def test_the_first_answer_lowers_the_figure_on_both_screens(tmp_path: Path) -> None:
    # Two sequences with two fields each need twelve answers, and her answer of the first sequence
    # gives one to each of its fields. The scene seeds the rows of an answered sequence, so the
    # batch counts as new only without them.
    with PartitionWorld.open(tmp_path) as world:
        world.arrive(founding_record(world.clock))
        act = ActScene.taken(world, sequences=2)
        with world.own.transaction() as connection:
            connection.execute("DELETE FROM field_of_a_sequence")
        new = _on_both_screens(world, act.coordinator, act.offer.batch)
        act.answer()

        answered = _on_both_screens(world, act.coordinator, act.offer.batch)

    assert [each.answers for each in new] == [12, 12]
    assert [each.answers for each in answered] == [10, 10]


def test_an_animal_that_two_people_boxed_apart_asks_for_its_answers_once(tmp_path: Path) -> None:
    # Two sequences with two fields each need twelve answers. The two people agree on both fields
    # of their one animal, and each of these fields then needs one more answer. The fields of the
    # track that joined the other keep their rows, and each row still says three.
    with AnimalsApart.open(tmp_path) as scene:
        world, batch = scene.computers[0], scene.batch.offer
        give_facts(world, batch.sequences)
        coordinator = world.people.give(PersonId(uuid.uuid4()), Role.COORDINATOR)
        for who, share in enumerate((1.0, 0.9)):
            scene.answer(who, scene.box(who, share), "Camina")
        scene.exchange()

        created, to_assign = _on_both_screens(world, coordinator, batch.batch)

    assert (created.answers, to_assign.answers) == (8, 8)


def test_a_box_or_a_removal_that_waits_changes_no_figure(tmp_path: Path) -> None:
    # Two sequences with two fields each need twelve answers, and her answer on an animal leaves
    # ten. A second animal there asks for three answers more, on what it is, until she clears it
    # away. A record that waits stands on her computer alone, so each figure moves only once the
    # record arrives (D-370).
    with AnimalsApart.open(tmp_path) as scene:
        world, batch = scene.computers[0], scene.batch.offer
        give_facts(world, batch.sequences)
        coordinator = world.people.give(PersonId(uuid.uuid4()), Role.COORDINATOR)

        def waiting_then_arrived() -> list[tuple[int, int]]:
            figures = [_on_both_screens(world, coordinator, batch.batch)]
            scene.exchange()
            figures.append(_on_both_screens(world, coordinator, batch.batch))
            return [(created.answers, to_assign.answers) for created, to_assign in figures]

        scene.answer(0, scene.box(0), "Camina")
        answered = waiting_then_arrived()
        scene.box(0, APART)
        boxed = waiting_then_arrived()
        world.service.clear_proposals(scene.voters[0].person, scene.sequences[0])
        cleared = waiting_then_arrived()

    assert answered == [(12, 12), (10, 10)]
    assert boxed == [(10, 10), (13, 13)]
    assert cleared == [(13, 13), (10, 10)]


def test_the_minutes_follow_the_answers_that_arrive_after_the_first_look(
    scene: AssignScene,
) -> None:
    # The first look keeps the median of 40 seconds. Two answers of 90 seconds then move it.
    first = _on_both_screens(scene.world, scene.coordinator, scene.fresh.batch)
    scene.offers.timed(scene.zoe, count=2, seconds=90, proposals=False)

    second = _on_both_screens(scene.world, scene.coordinator, scene.fresh.batch)

    assert first == (_needing(9), _needing(9))
    assert second == (_Figures(9, 9 * dt.timedelta(seconds=90)),) * 2


def test_the_minutes_forget_the_answers_that_a_rollback_took_back(scene: AssignScene) -> None:
    connection = scene.world.own.connection
    connection.execute("BEGIN")
    connection.execute("UPDATE answer SET time_taken = 2 * time_taken")
    inside = _on_both_screens(scene.world, scene.coordinator, scene.fresh.batch)
    connection.rollback()

    after = _on_both_screens(scene.world, scene.coordinator, scene.fresh.batch)

    assert inside == (_Figures(9, 9 * dt.timedelta(seconds=2 * _SECONDS)),) * 2
    assert after == (_needing(9), _needing(9))


def test_the_results_of_many_batches_read_the_times_of_the_answers_once(
    scene: AssignScene,
) -> None:
    # «Lotes» asks for the result of one batch at a time, and the times of a season's answers take
    # seconds to read (QA-6).
    statements: list[str] = []
    connection = scene.world.own.connection
    connection.set_trace_callback(statements.append)

    for offer in (scene.fresh, scene.answered, scene.review):
        scene.world.service.get_batch_change_result(scene.coordinator, offer.batch)

    connection.set_trace_callback(None)
    assert sum("time_taken" in statement for statement in statements) == 1


def test_a_complete_batch_needs_no_answer_and_no_time(scene: AssignScene) -> None:
    for sequence in scene.answered.sequences:
        scene.make_final(scene.row_of(sequence), waits_on_coordinators=False)
        end_membership(scene.world, scene.answered.batch, sequence, MembershipEnd.COMPLETE)

    created, to_assign = _on_both_screens(scene.world, scene.coordinator, scene.answered.batch)

    assert created == to_assign == _needing(0)


@pytest.mark.parametrize(
    "because",
    [MembershipEnd.COMPLETE, MembershipEnd.MOVED_OUT_BY_A_COORDINATOR],
    ids=["complete", "moved out"],
)
def test_a_sequence_that_left_the_batch_adds_nothing_to_its_figures(
    scene: AssignScene, because: MembershipEnd
) -> None:
    end_membership(scene.world, scene.fresh.batch, scene.fresh.sequences[0], because)

    created, to_assign = _on_both_screens(scene.world, scene.coordinator, scene.fresh.batch)

    assert created == to_assign == _needing(6)


@pytest.mark.parametrize(
    ("batch_of", "in_repair", "answers"),
    [(_fresh, True, 6), (_fresh, False, 9), (_review, True, 1), (_review, False, 2)],
    ids=["annotation, damaged", "annotation, open again", "review, damaged", "review, open again"],
)
def test_a_sequence_in_repair_adds_nothing_until_its_media_open_again(
    scene: AssignScene, batch_of: Callable[[AssignScene], Offer], *, in_repair: bool, answers: int
) -> None:
    offer = batch_of(scene)
    returned = None if in_repair else to_column(scene.world.clock.now())
    with scene.world.own.transaction() as connection:
        connection.execute(
            "INSERT INTO sequence_repair (sequence, in_repair, returned_at) VALUES (?, ?, ?)",
            (str(offer.sequences[0]), int(in_repair), returned),
        )

    created, to_assign = _on_both_screens(scene.world, scene.coordinator, offer.batch)

    assert created == to_assign == _needing(answers)


def _split(first: Offer, _: Offer) -> BatchChange:
    parts = (first.sequences[:2], first.sequences[2:])
    return batch_change(ChangeKind.SPLIT, (first.batch,), parts=parts)


def _take_out(first: Offer, _: Offer) -> BatchChange:
    return batch_change(ChangeKind.TAKE_OUT, (first.batch,), sequences=first.sequences[:1])


def _move(first: Offer, second: Offer) -> BatchChange:
    both = (first.batch, second.batch)
    return batch_change(ChangeKind.MOVE, both, sequences=first.sequences[:1])


def _merge(first: Offer, second: Offer) -> BatchChange:
    return batch_change(ChangeKind.MERGE, (first.batch, second.batch))


@pytest.mark.parametrize(
    ("change_of", "answers"),
    [(_split, [6, 3]), (_take_out, [6]), (_move, [6, 9]), (_merge, [15])],
    ids=["split", "take out", "move", "merge"],
)
def test_the_preview_of_a_change_counts_the_sequences_that_each_batch_would_hold(
    tmp_path: Path, change_of: Callable[[Offer, Offer], BatchChange], answers: list[int]
) -> None:
    # The first batch holds three sequences and the second two, all with one field to answer.
    with PartitionWorld.open(tmp_path) as world:
        world.arrive(founding_record(world.clock))
        act = ActScene.cut(world, sequences=3)
        other = act.another_batch(sequences=2)
        give_facts(world, (*act.offer.sequences, *other.sequences))
        zoe = act.scene.person("zoe", Role.ANNOTATOR)
        OfferScene(act.scene).timed(zoe, count=1, seconds=_SECONDS, proposals=False)

        previewed = world.service.list_batches_after_change(
            act.coordinator, change_of(act.offer, other)
        )

    assert [_of(each) for each in previewed] == [_needing(each) for each in answers]
