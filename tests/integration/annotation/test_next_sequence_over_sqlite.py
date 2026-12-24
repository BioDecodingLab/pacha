"""Integration test of the annotation screen's queries over Annotation's real SQLite file."""

from pathlib import Path

from pacha.shared_kernel.dtos import AnswerCounts
from tests.support.annotation import PartitionWorld
from tests.support.answers import AnswerScene


def test_a_saved_answer_leaves_nothing_to_answer_and_reads_back_as_saved(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        scene = AnswerScene.take(world)
        world.media.orders[scene.sequence] = scene.media
        service = world.service
        before = service.get_next_sequence(scene.holder, scene.assignment)

        scene.record()

        assert before is not None
        assert before.sequence == scene.sequence
        assert service.count_sequences_left(scene.holder, scene.assignment) == 0
        assert service.get_next_sequence(scene.holder, scene.assignment) is None
        assert service.get_answer_counts(scene.holder, scene.assignment) == AnswerCounts(
            answered=1, flagged=0, blank=0
        )
        current = service.get_current_answer(scene.holder, scene.sequence)
        assert current is not None
        assert current.track_answers[0].track == scene.track


def test_a_sequence_whose_photos_are_here_comes_first_and_else_the_first_one_left(
    tmp_path: Path,
) -> None:
    with PartitionWorld.open(tmp_path) as world:
        scene = AnswerScene.take(world, sequences=3)
        first, second, _ = scene.offer.sequences
        for sequence in scene.offer.sequences:
            world.media.orders[sequence] = scene.media

        without = world.service.get_next_sequence(scene.holder, scene.assignment)
        world.media.here.add(second)
        with_one = world.service.get_next_sequence(scene.holder, scene.assignment)

        assert without is not None
        assert with_one is not None
        assert (without.sequence, with_one.sequence) == (first, second)
