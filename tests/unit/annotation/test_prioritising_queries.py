"""The queries that rank sequences, count what is left out and read the released sets (UC-20)."""

import json
import uuid
from pathlib import Path

import pytest

from pacha.annotation.errors import NoCurrentSpeciesModel, NothingToPrioritise, SequencesLackResults
from pacha.annotation.prioritising import held_among
from pacha.shared_kernel.dtos import (
    ExclusionCount,
    RankedSequence,
    RankingCriterion,
    SequenceRanking,
)
from pacha.shared_kernel.enumerations import RankingExclusionReason, Role
from pacha.shared_kernel.errors import InvalidInputError
from pacha.shared_kernel.identifiers import ModelId, SequenceId
from pacha.shared_kernel.model_results import DEFAULT_DETECTION_THRESHOLD
from tests.support.annotation import PartitionWorld
from tests.support.annotation_models import FakeModels, a_model
from tests.support.ranking_queries import RankingScene
from tests.support.rows import copied_row


class _Backwards(FakeModels):
    """A models view that lists the sequences with the worst rank first."""

    def __init__(self, other: FakeModels) -> None:
        super().__init__(other.current, other.comparison, other.summaries, other.results)

    def ranking_scores(
        self,
        sequences: list[SequenceId],
        criterion: RankingCriterion | None,
        *,
        with_proposals_only: bool,
    ) -> list[RankedSequence]:
        """Give the stored results as the parent does, in the opposite order."""
        found = super().ranking_scores(
            sequences, criterion, with_proposals_only=with_proposals_only
        )
        return list(reversed(found))


def ranking(scene: RankingScene, *, size: int = 5, only: bool = False) -> SequenceRanking:
    """Ask for the ranking of the scene's scope."""
    return scene.world.service.get_sequence_ranking(
        scene.expert, scene.scope, size, None, with_proposals_only=only
    )


def test_the_ranking_orders_by_rank_and_leaves_out_an_annotated_sequence(tmp_path: Path) -> None:
    """Two unannotated sequences rank; the Final one does not, and the set is the first of them."""
    with PartitionWorld.open(tmp_path) as world:
        scene = RankingScene.open(world)
        result = ranking(scene, size=1)
        assert [each.sequence for each in result.ranked] == [scene.first, scene.second]
        assert result.proposed_set == (scene.first,)
        assert result.model.name == "Andean species 1"
        assert scene.final not in {each.sequence for each in result.ranked}


def test_the_ranking_puts_the_best_rank_first_whatever_order_the_view_gives(tmp_path: Path) -> None:
    """The query sorts by rank, so a view that lists them otherwise does not change the set."""
    with PartitionWorld.open(tmp_path) as world:
        scene = RankingScene.open(world)
        world.models = _Backwards(world.models)
        world.service = world.wired(world.media)
        assert ranking(scene, size=1).proposed_set == (scene.first,)
        assert [each.rank for each in ranking(scene).ranked] == [1, 2]


def test_a_size_above_the_number_ranked_proposes_every_sequence_and_a_size_of_zero_is_refused(
    tmp_path: Path,
) -> None:
    """A larger size is no fault (UC-20 E7); a size of 0 breaks P3 (UC-20 E7.1)."""
    with PartitionWorld.open(tmp_path) as world:
        scene = RankingScene.open(world)
        assert len(ranking(scene, size=50).proposed_set) == 2
        with pytest.raises(InvalidInputError):
            ranking(scene, size=0)


def test_the_ranking_names_its_models_and_takes_the_threshold_of_the_current_detector(
    tmp_path: Path,
) -> None:
    """The threshold is the detector's, 0.2 while none is set, and never the species model's."""
    with PartitionWorld.open(tmp_path) as world:
        scene = RankingScene.open(world)
        assert ranking(scene).detection_threshold == DEFAULT_DETECTION_THRESHOLD == 0.2
        other = ModelId(uuid.uuid4())
        full, short = a_model(other, "Comparison 2", threshold=0.35)
        world.models.comparison = full
        world.models.summaries[other] = short
        assert world.models.current is not None
        world.models.current = world.models.current.model_copy(update={"detection_threshold": 0.3})
        assert ranking(scene).detection_threshold == DEFAULT_DETECTION_THRESHOLD
        world.models.current = world.models.current.model_copy(update={"detection_threshold": None})
        world.models.detector_threshold = 0.35
        result = ranking(scene)
        assert result.detection_threshold == 0.35
        assert result.comparison_model is not None
        assert result.comparison_model.name == "Comparison 2"


def test_a_sequence_without_a_stored_result_refuses_the_ranking_unless_proposals_are_asked(
    tmp_path: Path,
) -> None:
    """E3 names the lack; asking for proposals alone ranks the sequences that hold one."""
    with PartitionWorld.open(tmp_path) as world:
        scene = RankingScene.open(world)
        del world.models.results[scene.second]
        with pytest.raises(SequencesLackResults, match="1 of 2"):
            ranking(scene)
        # The first sequence holds no proposal, so asking for proposals alone ranks nothing.
        assert ranking(scene, only=True).ranked == ()


def test_a_sequence_that_media_cannot_rank_is_left_out_before_the_models_are_asked(
    tmp_path: Path,
) -> None:
    """A withdrawn or unreadable sequence is no sequence of the ranking (UC-20 E6)."""
    with PartitionWorld.open(tmp_path) as world:
        scene = RankingScene.open(world)
        world.media.unrankable.add(scene.second)
        assert [each.sequence for each in ranking(scene).ranked] == [scene.first]


def test_the_ranking_is_refused_without_a_current_model_and_without_an_unannotated_sequence(
    tmp_path: Path,
) -> None:
    """X1 comes before X2: no model is checked first, then the scope."""
    with PartitionWorld.open(tmp_path) as world:
        scene = RankingScene.open(world)
        with world.own.transaction() as connection:
            connection.execute("UPDATE field_of_a_sequence SET state = 'Final'")
        with pytest.raises(NothingToPrioritise):
            ranking(scene)
        world.models.current = None
        with pytest.raises(NoCurrentSpeciesModel):
            ranking(scene)


def test_the_counts_of_a_ranking_keep_only_the_reasons_that_left_something_out(
    tmp_path: Path,
) -> None:
    """A reason with no sequence shows no line; only the scope's sequences count (UC-20 E6.1)."""
    with PartitionWorld.open(tmp_path) as world:
        scene = RankingScene.open(world)
        world.media.left_out = {
            RankingExclusionReason.WITHDRAWN_FROM_ANNOTATION: set(),
            RankingExclusionReason.EVERY_MEDIUM_ERASED: {scene.first, SequenceId(uuid.uuid4())},
            RankingExclusionReason.EVERY_MEDIUM_RETAINED: {
                scene.first,
                scene.second,
                scene.final,
                SequenceId(uuid.uuid4()),
            },
        }
        counts = world.service.list_excluded_sequence_counts(scene.expert, scene.scope)
        assert counts == [
            ExclusionCount(reason=RankingExclusionReason.EVERY_MEDIUM_ERASED, count=1),
            ExclusionCount(reason=RankingExclusionReason.EVERY_MEDIUM_RETAINED, count=3),
        ]


def test_a_sequence_names_the_open_batch_that_holds_it_and_the_set_that_waits(
    tmp_path: Path,
) -> None:
    """A sequence held twice names both, and a free sequence is left out of the list."""
    with PartitionWorld.open(tmp_path) as world:
        scene = RankingScene.open(world)
        held = list(scene.batch_sequences)
        with world.own.transaction() as connection:
            connection.execute(
                "UPDATE prioritised_set SET sequences = ?",
                (json.dumps([str(held[0]), str(scene.first)]),),
            )
        free = SequenceId(uuid.uuid4())
        found = {
            each.sequence: each
            for each in world.service.list_held_sequences(scene.expert, {*held, scene.first, free})
        }
        assert set(found) == {*held, scene.first}
        assert found[held[0]].held_by is not None
        assert found[held[0]].in_set is not None
        assert found[held[1]].held_by is not None
        assert found[held[1]].in_set is None
        assert found[scene.first].held_by is None
        assert found[scene.first].in_set is not None


def test_a_sequence_held_by_two_open_batches_names_the_one_with_the_first_code(
    tmp_path: Path,
) -> None:
    """The code orders the batches, so a batch with an earlier code names the sequence's holder."""
    with PartitionWorld.open(tmp_path) as world:
        scene = RankingScene.open(world)
        sequence = scene.batch_sequences[0]
        (original,) = (str(row[0]) for row in world.rows("SELECT id FROM batch"))
        other, membership = str(uuid.uuid4()), str(uuid.uuid4())
        with world.own.transaction() as connection:
            copied_row(connection, "batch", id=other, code="A-first")
            copied_row(connection, "annotation_batch", id=other)
            copied_row(connection, "batch_membership", id=membership, batch=other)
            connection.execute(
                "UPDATE batch_membership SET sequence = ?, held = 1 WHERE id = ?",
                (str(sequence), membership),
            )
        [found] = world.service.list_held_sequences(scene.expert, {sequence})
        assert str(found.held_by) == other
        with world.own.transaction() as connection:
            connection.execute("UPDATE batch SET code = 'z-last' WHERE id = ?", (other,))
        [found] = world.service.list_held_sequences(scene.expert, {sequence})
        assert str(found.held_by) == original


def test_a_cancelled_batch_holds_nothing_and_the_first_set_released_wins(tmp_path: Path) -> None:
    """Only an open batch holds a sequence, and two sets name the one that came first."""
    with PartitionWorld.open(tmp_path) as world:
        scene = RankingScene.open(world)
        sequence = scene.batch_sequences[0]
        with world.own.transaction() as connection:
            connection.execute("UPDATE batch SET state = 'Cancelled'")
            connection.execute(
                "INSERT INTO prioritised_set (id, released_at, size, sequences, ranked_by,"
                " released_by) VALUES (?, '2030-01-01T00:00:00.000000+00:00', 1, ?, ?, ?)",
                (
                    str(uuid.UUID(int=7)),
                    json.dumps([str(sequence)]),
                    str(scene.model),
                    str(scene.expert),
                ),
            )
            connection.execute(
                "UPDATE prioritised_set SET sequences = ? WHERE id = ?",
                (json.dumps([str(sequence)]), scene.set_id),
            )
        found = held_among(world.own.connection, [sequence])
        assert len(found) == 1
        only = found[0]
        assert only.held_by is None
        assert str(only.in_set) == str(uuid.UUID(int=7))


def test_the_latest_set_is_the_newest_of_the_expert_and_none_means_no_set(tmp_path: Path) -> None:
    """Another expert's newer set is not hers, and an expert with no set is refused."""
    with PartitionWorld.open(tmp_path) as world:
        scene = RankingScene.open(world)
        with world.own.transaction() as connection:
            connection.execute(
                "INSERT INTO prioritised_set (id, released_at, size, sequences, ranked_by,"
                " released_by) VALUES (?, '2031-01-01T00:00:00.000000+00:00', 1, ?, ?, ?)",
                (
                    str(uuid.UUID(int=9)),
                    json.dumps([str(scene.first)]),
                    str(scene.model),
                    str(uuid.uuid4()),
                ),
            )
            connection.execute(
                "INSERT INTO prioritised_set (id, released_at, size, sequences, ranked_by,"
                " released_by) VALUES (?, '2029-01-01T00:00:00.000000+00:00', 1, ?, ?, ?)",
                (
                    str(uuid.UUID(int=8)),
                    json.dumps([str(scene.first)]),
                    str(scene.model),
                    str(scene.expert),
                ),
            )
        latest = world.service.get_latest_prioritised_set(scene.expert)
        assert str(latest.set) == scene.set_id
        assert latest.model.name == "Andean species 1"
        with pytest.raises(InvalidInputError):
            world.service.get_latest_prioritised_set(scene.scene.person("newcomer", Role.EXPERT))
