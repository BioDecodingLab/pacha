"""Integration tests of the box commands' records against the real SQLite file and record files."""

from pathlib import Path

from tests.support.annotation import PartitionWorld
from tests.support.annotation_records import write_and_check
from tests.support.boxes import BoxScene
from tests.support.record_check import FileVerdict
from tests.support.records import signer_for_test


def test_the_records_of_a_new_animal_and_a_given_stretch_leave_in_a_file_that_checks(
    tmp_path: Path,
) -> None:
    signer = signer_for_test()
    with PartitionWorld.open(tmp_path / "world", key=signer.key) as world:
        scene = BoxScene.boxed(world)
        answers = scene.answers
        world.service.give_stretch(answers.holder, answers.sequence, scene.stretch(1, 2), None)

        checked = write_and_check(world, signer, tmp_path / "0001.jsonl")

    assert checked.verdict is FileVerdict.ACCEPTED
    assert checked.lines == checked.waiting
    assert {"Track", "FieldOfASequence", "Answer", "BoundingBox"} <= {
        record.type for record in checked.waiting
    }
