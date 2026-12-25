"""Integration tests of ``record_answer`` for a person who holds the field through no assignment.

Only an expert may give such an answer: her correction of a Final field, or her answer to a field
that waits in the review queue (I-19, P4 and X3 of the contract, UC-18).
"""

from pathlib import Path

import pytest

from pacha.annotation.errors import AssignmentNoLongerOpen
from pacha.shared_kernel.enumerations import AssignmentState, FieldKind, FieldState, Role
from pacha.shared_kernel.errors import InvalidInputError
from tests.support.annotation import PartitionWorld
from tests.support.correction_scenes import correction_scene
from tests.support.review_queries import ReviewQueue


def test_an_expert_whose_batch_was_cancelled_corrects_no_field_of_it(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        queue = ReviewQueue.take(world)
        field = queue.scene.fields[0]
        with world.own.transaction() as connection:
            connection.execute(
                "UPDATE field_of_a_sequence SET state = ? WHERE id = ?",
                (FieldState.FINAL.value, str(field)),
            )
            connection.execute(
                "UPDATE assignment SET state = ? WHERE id = ?",
                (AssignmentState.CANCELLED.value, str(queue.scene.assignment)),
            )

        with pytest.raises(AssignmentNoLongerOpen):
            world.service.record_answer(queue.scene.expert, field, queue.scene.value_answer())

        assert not world.rows(
            "SELECT id FROM answer WHERE classified_by = ?", str(queue.scene.expert)
        )


def test_a_specialist_who_holds_nothing_answers_no_field_that_waits_in_the_queue(
    tmp_path: Path,
) -> None:
    with PartitionWorld.open(tmp_path) as world:
        queue = ReviewQueue.take(world)
        specialist = queue.scene.scene.person("Selma", Role.SPECIALIST)

        with pytest.raises(InvalidInputError, match="does not hold it"):
            world.service.record_answer(
                specialist, queue.scene.fields[0], queue.scene.value_answer()
            )


def test_an_expert_answers_no_open_field_that_nobody_corrected(tmp_path: Path) -> None:
    with correction_scene(tmp_path) as scene:
        scene.row = scene.field(FieldKind.LIST_OF_VALUES, "adult", track=scene.animal())

        with pytest.raises(InvalidInputError, match="does not hold it"):
            scene.save("Greta", value="adult")
