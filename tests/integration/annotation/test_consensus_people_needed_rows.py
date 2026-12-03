"""FieldStates counts the people each field takes, from Annotation's file, and writes nothing.

The annotator answers through the real service and her records land through the real bus, so the
file holds the rows that every computer derives (D-1091). A batch asks fields that a sequence has
no row for yet, and such a field counts as an ordinary species (UC-07 step 2, D-541).
"""

import uuid
from collections.abc import Iterator
from pathlib import Path

import pytest

from pacha.annotation.consensus.field_states import FieldStates
from pacha.annotation.consensus.judgement import FieldJudgement
from pacha.shared_kernel.enumerations import FieldState
from pacha.shared_kernel.identifiers import FieldOfASequenceId, ObservationFieldId
from tests.support.annotation import PartitionWorld
from tests.support.consensus import VoteScene


@pytest.fixture
def scene(tmp_path: Path) -> Iterator[VoteScene]:
    """A founded organisation whose first annotator answered the list field once."""
    with PartitionWorld.open(tmp_path / "world") as world:
        made = VoteScene.found(world)
        made.answer(made.first)
        made.arrive_written()
        yield made


def _field(scene: VoteScene) -> FieldOfASequenceId:
    return FieldOfASequenceId(uuid.UUID(str(scene.field_row()["id"])))


def _people(judged: FieldJudgement | None) -> tuple[object, ...] | None:
    return None if judged is None else (judged.state, judged.more_annotators, judged.more_experts)


def test_the_judgement_of_a_field_counts_its_people_and_leaves_its_row_alone(
    scene: VoteScene,
) -> None:
    # A changed row shows whether the judgement wrote: the subscriber would write 2 back.
    with scene.world.own.transaction() as connection:
        connection.execute(
            "UPDATE field_of_a_sequence SET answers_still_needed = 99 WHERE id = ?",
            (str(_field(scene)),),
        )

    judged = FieldStates(scene.world.own.connection).judgement(_field(scene))

    assert (_people(judged), scene.field_row()["answers_still_needed"]) == (
        (FieldState.OPEN, 2, 1),
        99,
    )


def test_an_asked_field_without_a_row_takes_the_people_of_an_ordinary_species(
    scene: VoteScene,
) -> None:
    # The answer on the sequence's own row of the field changes nothing for another sequence.
    judged = FieldStates(scene.world.own.connection).unanswered(scene.answers.listed)

    assert _people(judged) == (FieldState.UNANNOTATED, 3, 2)


def test_a_field_the_file_does_not_hold_has_no_judgement(scene: VoteScene) -> None:
    states = FieldStates(scene.world.own.connection)

    judged = (
        states.judgement(FieldOfASequenceId(uuid.uuid4())),
        states.unanswered(ObservationFieldId(uuid.uuid4())),
    )

    assert judged == (None, None)


def test_a_field_whose_organisation_has_no_rule_yet_has_no_judgement(scene: VoteScene) -> None:
    # The founding's rule judges every field once it arrives (D-1098).
    with scene.world.own.transaction() as connection:
        connection.execute("DELETE FROM consensus_rule")
    states = FieldStates(scene.world.own.connection)

    judged = (states.judgement(_field(scene)), states.unanswered(scene.answers.listed))

    assert judged == (None, None)
