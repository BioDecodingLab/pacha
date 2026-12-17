"""The review's outcome reads the real SQLite file, with the answers that arrived in order.

Three annotators agree on a value and make the field Final. An expert's disagreeing answer arrives
after them, so the field returns to Open, and the outcome says that the field had become Final
when she answered (UC-16 E6, D-235, D-943). A version of the rule that arrives changes what the
screen shows from its arrival on, and the replay before an answer reads only the versions that
had arrived by then (D-1095). One folder per test, and the rows are the ones that the subscriber
derived from the records (C52 of D-1079).
"""

import uuid
from pathlib import Path

from pacha.annotation.consensus.field_states import FieldStates
from pacha.annotation.consensus.rule import Rule, points_of
from pacha.annotation.defaults import DEFAULT_RULE
from pacha.shared_kernel.enumerations import AssignmentKind, FieldState, Role
from pacha.shared_kernel.identifiers import (
    FieldOfASequenceId,
    ObservationId,
    PersonId,
    RuleVersionNumber,
)
from pacha.shared_kernel.records import Verdict
from tests.support.annotation import PartitionWorld
from tests.support.annotation_founding import ORGANISATION
from tests.support.consensus import VoteScene
from tests.support.rule_contract import bare_parameters


def _answer_of(world: PartitionWorld, person: object, row: FieldOfASequenceId) -> ObservationId:
    ((identifier,),) = world.rows(
        "SELECT a.id FROM answer a JOIN observation o ON o.id = a.id"
        " WHERE a.classified_by = ? AND o.field_of_a_sequence = ?",
        str(person),
        str(row),
    )
    return ObservationId(uuid.UUID(str(identifier)))


def _land_a_version(scene: VoteScene, **changes: object) -> None:
    """Sign a version over version 1 as a coordinator of the founded organisation, and land it."""
    world = scene.world
    world.people.organisation = ORGANISATION
    coordinator = PersonId(uuid.uuid4())
    world.people.give(coordinator, Role.COORDINATOR)
    world.service.update_consensus_rule(
        coordinator, RuleVersionNumber(1), bare_parameters(**changes)
    )
    world.arrive(world.outbox.appended[-1][-1])


def test_an_expert_who_disagrees_with_a_final_field_sees_that_it_was_final_when_she_answered(
    tmp_path: Path,
) -> None:
    with PartitionWorld.open(tmp_path) as world:
        scene = VoteScene.found(world)
        annotators = [scene.first, scene.annotator(), scene.annotator()]
        expert = scene.annotator(AssignmentKind.REVIEW)
        for each in annotators:
            scene.answer(each)
        scene.arrive_written()
        scene.answer(expert, scene.answers.values[1])
        scene.arrive_written()
        row = FieldOfASequenceId(uuid.UUID(str(scene.field_row()["id"])))

        outcome = world.service.get_field_outcome(expert.person, row)

        rule = Rule.of(DEFAULT_RULE)
        assert outcome.was_final_when_answered is True
        assert outcome.state is FieldState.OPEN
        assert [
            (each.value, each.points, each.agreeing_people) for each in outcome.standing.options
        ] == [
            (str(scene.answers.values[0]), rule.annotator * 3, 3),
            (str(scene.answers.values[1]), rule.expert, 2),
        ]
        assert outcome.standing.retirement_threshold == rule.target
        assert outcome.answers_needed != ()
        assert (outcome.answer.points, outcome.answer.counted_as_vote) == (rule.expert, True)


def test_a_field_is_not_final_before_the_answer_that_made_it_final(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        scene = VoteScene.found(world)
        annotators = [scene.first, scene.annotator(), scene.annotator()]
        for each in annotators:
            scene.answer(each)
        scene.arrive_written()
        row = FieldOfASequenceId(uuid.UUID(str(scene.field_row()["id"])))
        states = FieldStates(world.own.connection)

        before = [
            states.final_before(row, _answer_of(world, each.person, row)) for each in annotators
        ]

        # The first two answers leave the field Open, and the third answer's own arrival is
        # the one that makes it Final, so the replay before it sees only the first two.
        assert before == [False, False, False]
        reading = states.reading(row)
        assert reading is not None
        assert reading.judgement.state is FieldState.FINAL
        assert not reading.judgement.mixes


def test_the_reading_asks_the_lead_of_the_version_that_arrived_last(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        scene = VoteScene.found(world)
        scene.answer(scene.first)
        scene.arrive_written()
        _land_a_version(scene, ordinary_target=0.97)
        row = FieldOfASequenceId(uuid.UUID(str(scene.field_row()["id"])))

        reading = FieldStates(world.own.connection).reading(row)

        assert reading is not None
        assert reading.target == points_of(0.97)


def test_a_version_that_arrived_after_an_answer_leaves_the_replay_before_it_alone(
    tmp_path: Path,
) -> None:
    with PartitionWorld.open(tmp_path) as world:
        scene = VoteScene.found(world)
        annotators = [scene.first, scene.annotator(), scene.annotator()]
        expert = scene.annotator(AssignmentKind.REVIEW)
        for each in annotators:
            scene.answer(each)
        scene.arrive_written()
        scene.answer(expert, scene.answers.values[1])
        scene.arrive_written()
        _land_a_version(scene, minimum_agreeing_people=4)
        row = FieldOfASequenceId(uuid.UUID(str(scene.field_row()["id"])))

        was_final = FieldStates(world.own.connection).final_before(
            row, _answer_of(world, expert.person, row)
        )

        # Four people would not have made the field Final, yet the version came after her answer,
        # so the field stood Final when she answered.
        assert was_final is True


def test_a_version_that_arrived_before_an_answer_reopens_the_field_for_the_replay(
    tmp_path: Path,
) -> None:
    with PartitionWorld.open(tmp_path) as world:
        scene = VoteScene.found(world)
        annotators = [scene.first, scene.annotator(), scene.annotator()]
        expert = scene.annotator(AssignmentKind.REVIEW)
        for each in annotators:
            scene.answer(each)
        scene.arrive_written()
        _land_a_version(scene, minimum_agreeing_people=4)
        scene.answer(expert, scene.answers.values[1])
        scene.arrive_written()
        row = FieldOfASequenceId(uuid.UUID(str(scene.field_row()["id"])))

        was_final = FieldStates(world.own.connection).final_before(
            row, _answer_of(world, expert.person, row)
        )

        assert was_final is False


def test_an_answer_that_still_waits_sees_the_field_as_it_stands_now(tmp_path: Path) -> None:
    # Right after she saves, her record has no arrival, and every answer that arrived came before
    # it, so the field had become Final when the three annotators' answers made it so (UC-16 E6).
    with PartitionWorld.open(tmp_path) as world:
        scene = VoteScene.found(world)
        annotators = [scene.first, scene.annotator(), scene.annotator()]
        expert = scene.annotator(AssignmentKind.REVIEW)
        for each in annotators:
            scene.answer(each)
        scene.arrive_written()
        scene.answer(expert, scene.answers.values[1])
        row = FieldOfASequenceId(uuid.UUID(str(scene.field_row()["id"])))

        outcome = world.service.get_field_outcome(expert.person, row)

        assert outcome.was_final_when_answered is True


def test_an_answer_that_still_waits_after_two_answers_sees_the_field_not_final(
    tmp_path: Path,
) -> None:
    with PartitionWorld.open(tmp_path) as world:
        scene = VoteScene.found(world)
        expert = scene.annotator(AssignmentKind.REVIEW)
        for each in (scene.first, scene.annotator()):
            scene.answer(each)
        scene.arrive_written()
        scene.answer(expert)
        row = FieldOfASequenceId(uuid.UUID(str(scene.field_row()["id"])))

        outcome = world.service.get_field_outcome(expert.person, row)

        assert outcome.was_final_when_answered is False


def test_an_answer_that_arrived_and_does_not_count_still_marks_its_instant(
    tmp_path: Path,
) -> None:
    with PartitionWorld.open(tmp_path) as world:
        scene = VoteScene.found(world)
        annotators = [scene.first, scene.annotator(), scene.annotator()]
        expert = scene.annotator(AssignmentKind.REVIEW)
        for each in annotators:
            scene.answer(each)
        scene.arrive_written()
        scene.answer(expert, scene.answers.values[1])
        scene.arrive_written(verdict=Verdict.NOT_COUNTED)
        row = FieldOfASequenceId(uuid.UUID(str(scene.field_row()["id"])))

        was_final = FieldStates(world.own.connection).final_before(
            row, _answer_of(world, expert.person, row)
        )

        assert was_final is True


def test_an_answer_that_the_file_does_not_hold_has_no_instant(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        scene = VoteScene.found(world)
        scene.answer(scene.first)
        scene.arrive_written()
        row = FieldOfASequenceId(uuid.UUID(str(scene.field_row()["id"])))

        unknown = FieldStates(world.own.connection).final_before(row, ObservationId(uuid.uuid4()))

        assert unknown is None


def test_a_waiting_answer_of_another_field_marks_no_instant_on_this_one(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        scene = VoteScene.found(world)
        scene.answer(scene.first)
        listed = FieldOfASequenceId(uuid.UUID(str(scene.field_row()["id"])))
        count = FieldOfASequenceId(uuid.UUID(str(scene.field_row(count=True)["id"])))
        # Her answer to the count has no arrival yet, and the list field is another field.
        waiting = _answer_of(world, scene.first.person, count)

        on_the_list = FieldStates(world.own.connection).final_before(listed, waiting)

        assert on_the_list is None
