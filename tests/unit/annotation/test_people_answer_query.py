"""Tests of the query for the answer that holds a person or a vehicle (UC-11 V5)."""

import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from pacha.shared_kernel.enumerations import BoxKind, Role
from pacha.shared_kernel.identifiers import FieldOfASequenceId, PersonId
from tests.support.annotation import PartitionWorld
from tests.support.answers import AnswerScene
from tests.support.review_votes import seed_vote
from tests.support.track_queries import seed_box


@contextmanager
def open_scene(folder: Path) -> Iterator[tuple[AnswerScene, PersonId]]:
    with PartitionWorld.open(folder) as world:
        scene = AnswerScene.take(world)
        world.media.orders[scene.sequence] = scene.media
        yield scene, world.people.give(PersonId(uuid.uuid4()), Role.COORDINATOR)


def _holding(scene: AnswerScene, coordinator: PersonId) -> object:
    return scene.world.service.get_answer_holding_person_or_vehicle(coordinator, scene.media[0])


def test_a_sequence_that_nobody_answered_holds_no_person(tmp_path: Path) -> None:
    with open_scene(tmp_path) as (scene, coordinator):
        assert _holding(scene, coordinator) is None


def test_an_answer_of_a_plain_value_on_an_animal_holds_no_person(tmp_path: Path) -> None:
    with open_scene(tmp_path) as (scene, coordinator):
        with scene.world.own.transaction() as connection:
            connection.execute("UPDATE track SET kind = 'animal'")
        scene.record()

        assert _holding(scene, coordinator) is None


def test_an_answer_that_drew_a_box_on_a_person_names_the_kind_of_the_track(tmp_path: Path) -> None:
    with open_scene(tmp_path) as (scene, coordinator):
        scene.record()
        rows = scene.world.rows(
            "SELECT a.id FROM answer a JOIN observation o ON o.id = a.id"
            " WHERE o.field_of_a_sequence = ?",
            scene.row_of(scene.listed),
        )
        seed_box(scene, BoxKind.PLACED, observation=str(rows[0][0]))

        holding = _holding(scene, coordinator)

        assert getattr(holding, "value", None) == "person"
        assert getattr(holding, "author", None) == scene.holder


def test_a_box_on_a_person_track_that_the_detector_found_holds_no_person(tmp_path: Path) -> None:
    with open_scene(tmp_path) as (scene, coordinator):
        scene.record()
        rows = scene.world.rows(
            "SELECT a.id FROM answer a JOIN observation o ON o.id = a.id"
            " WHERE o.field_of_a_sequence = ?",
            scene.row_of(scene.listed),
        )
        seed_box(scene, BoxKind.PLACED, observation=str(rows[0][0]))
        with scene.world.own.transaction() as connection:
            connection.execute("UPDATE track SET origin = 'detected'")

        assert _holding(scene, coordinator) is None


def test_an_answer_that_the_annotator_removed_holds_no_person_any_more(tmp_path: Path) -> None:
    with open_scene(tmp_path) as (scene, coordinator):
        scene.record(scene.answer(scene.chose(scene.person)))
        before = _holding(scene, coordinator)
        with scene.world.own.transaction() as connection:
            connection.execute("INSERT INTO removal_record (id, removed) SELECT id, id FROM answer")

        assert before is not None
        assert _holding(scene, coordinator) is None


def test_several_answers_that_hold_a_person_name_the_one_with_the_lowest_identifier(
    tmp_path: Path,
) -> None:
    with open_scene(tmp_path) as (scene, coordinator):
        scene.record(scene.answer(scene.chose(scene.person)))
        other = PersonId(uuid.uuid4())
        # The seeded answer is saved after hers and has the lower identifier, so only the sort
        # puts it first.
        seed_vote(
            scene.world,
            other,
            scene.person,
            role=Role.ANNOTATOR,
            row=FieldOfASequenceId(uuid.UUID(str(scene.row_of(scene.listed)))),
            identifier=uuid.UUID(int=1),
        )

        holding = _holding(scene, coordinator)

        assert getattr(holding, "author", None) == other
