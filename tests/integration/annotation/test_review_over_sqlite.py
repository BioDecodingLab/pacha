"""The review's outcome reads the real SQLite file, with the answers that arrived in order.

Three annotators agree on a value and make the field Final. An expert's disagreeing answer arrives
after them, so the field returns to Open, and the outcome says that the field had become Final
when she answered (UC-16 E6, D-235, D-943). One folder per test, and the rows are the ones that
the subscriber derived from the records (C52 of D-1079).
"""

import uuid
from pathlib import Path

from pacha.annotation.consensus.field_states import FieldStates
from pacha.annotation.consensus.rule import Rule
from pacha.annotation.defaults import DEFAULT_RULE
from pacha.shared_kernel.enumerations import AssignmentKind, FieldState
from pacha.shared_kernel.identifiers import FieldOfASequenceId, ObservationId
from tests.support.annotation import PartitionWorld
from tests.support.consensus import VoteScene


def _answer_of(world: PartitionWorld, person: object, row: FieldOfASequenceId) -> ObservationId:
    ((identifier,),) = world.rows(
        "SELECT a.id FROM answer a JOIN observation o ON o.id = a.id"
        " WHERE a.classified_by = ? AND o.field_of_a_sequence = ?",
        str(person),
        str(row),
    )
    return ObservationId(uuid.UUID(str(identifier)))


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
