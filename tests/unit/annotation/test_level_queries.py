"""Tests of the count of a scope's sequences at each evidence level (UC-21 E1)."""

import datetime as dt
import uuid
from pathlib import Path

from pacha.shared_kernel.dtos import AnalysisFilters, Period
from pacha.shared_kernel.enumerations import EvidenceLevel, Role
from pacha.shared_kernel.identifiers import DeploymentId, PersonId, SurveyId
from tests.support.annotation import PartitionWorld
from tests.support.escalation_queries import EscalationQueue
from tests.support.level_queries import filters_of, scope_of
from tests.support.review_votes import ReviewVotes


def _counts(
    scene: EscalationQueue, survey: SurveyId, filters: AnalysisFilters | None = None
) -> dict[EvidenceLevel, int]:
    found = scene.queue.world.service.list_sequence_counts_by_level(
        scene.expert, filters or filters_of(survey)
    )
    return {each.level: each.sequences for each in found}


def _scope(scene: EscalationQueue) -> SurveyId:
    survey = SurveyId(uuid.uuid4())
    review = scene.queue.scene
    scene.queue.world.reads.agreed[scope_of(survey)] = frozenset(review.offer.sequences)
    return survey


def test_each_level_counts_the_sequences_that_it_would_analyse(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        scene = EscalationQueue.take(world)
        survey, votes, review = _scope(scene), ReviewVotes(scene.queue), scene.queue.scene
        annotator = review.scene.person("annotator", Role.ANNOTATOR)
        votes.cast(annotator, review.values[0], role=Role.ANNOTATOR, row=review.fields[2])
        votes.cast(scene.expert, review.values[0], role=Role.EXPERT, row=review.fields[1])
        scene.settle_with_her_vote()

        counts = _counts(scene, survey)

        assert counts == {
            EvidenceLevel.FINAL_FIELDS: 1,
            EvidenceLevel.FINAL_FIELDS_AND_EXPERT_ANSWERS: 2,
            EvidenceLevel.EVERY_HUMAN_ANSWER: 3,
            EvidenceLevel.MODELS_ONLY: 0,
        }


def test_a_scope_with_no_sequence_counts_none_at_every_level(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        scene = EscalationQueue.take(world)

        counts = _counts(scene, SurveyId(uuid.uuid4()))

        assert set(counts) == set(EvidenceLevel)
        assert not any(counts.values())


def test_an_answer_that_a_coordinator_discarded_counts_for_no_level(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        scene = EscalationQueue.take(world)
        survey, votes, review = _scope(scene), ReviewVotes(scene.queue), scene.queue.scene
        annotator: PersonId = review.scene.person("annotator", Role.ANNOTATOR)
        votes.cast(annotator, review.values[0], role=Role.ANNOTATOR)
        scene.queue.discard_answers_of(annotator)

        assert _counts(scene, survey)[EvidenceLevel.EVERY_HUMAN_ANSWER] == 0


def test_an_expert_answer_that_does_not_count_adds_no_sequence_to_the_expert_level(
    tmp_path: Path,
) -> None:
    with PartitionWorld.open(tmp_path) as world:
        scene = EscalationQueue.take(world)
        survey, votes, review = _scope(scene), ReviewVotes(scene.queue), scene.queue.scene
        votes.cast(scene.expert, review.values[0], role=Role.EXPERT, row=review.fields[1])
        with world.own.transaction() as connection:
            connection.execute("UPDATE answer SET counted = 0")

        counts = _counts(scene, survey)

        assert counts[EvidenceLevel.FINAL_FIELDS_AND_EXPERT_ANSWERS] == 0
        assert counts[EvidenceLevel.EVERY_HUMAN_ANSWER] == 1


def test_a_discarded_expert_answer_adds_no_sequence_to_the_expert_level(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        scene = EscalationQueue.take(world)
        survey, votes, review = _scope(scene), ReviewVotes(scene.queue), scene.queue.scene
        votes.cast(scene.expert, review.values[0], role=Role.EXPERT, row=review.fields[1])
        scene.queue.discard_answers_of(scene.expert)

        assert _counts(scene, survey)[EvidenceLevel.FINAL_FIELDS_AND_EXPERT_ANSWERS] == 0


def test_the_scope_takes_the_deployments_of_the_filters(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        scene = EscalationQueue.take(world)
        survey, votes, review = _scope(scene), ReviewVotes(scene.queue), scene.queue.scene
        votes.cast(scene.expert, review.values[0], role=Role.EXPERT, row=review.fields[1])
        deployment = DeploymentId(uuid.uuid4())
        # Only the scope that names the deployment holds the sequence that the expert answered.
        world.reads.agreed[scope_of(survey)] = frozenset()
        scope = scope_of(survey).model_copy(update={"deployments": frozenset({deployment})})
        world.reads.agreed[scope] = frozenset(review.offer.sequences[1:])
        narrowed = filters_of(survey).model_copy(
            update={"included_deployments": frozenset({deployment})}
        )

        assert _counts(scene, survey, narrowed)[EvidenceLevel.EVERY_HUMAN_ANSWER] == 1
        assert _counts(scene, survey)[EvidenceLevel.EVERY_HUMAN_ANSWER] == 0


def test_the_scope_takes_the_period_of_the_filters(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        scene = EscalationQueue.take(world)
        survey, votes, review = _scope(scene), ReviewVotes(scene.queue), scene.queue.scene
        votes.cast(scene.expert, review.values[0], role=Role.EXPERT, row=review.fields[1])
        period = Period(start=dt.date(2030, 1, 1), end=dt.date(2030, 1, 31))
        scope = scope_of(survey).model_copy(
            update={"period_start": period.start, "period_end": period.end}
        )
        # Only the scope that names the period holds the sequence that the expert answered.
        world.reads.agreed[scope_of(survey)] = frozenset()
        world.reads.agreed[scope] = frozenset(review.offer.sequences[1:])
        narrowed = filters_of(survey).model_copy(update={"period": period})

        assert _counts(scene, survey, narrowed)[EvidenceLevel.EVERY_HUMAN_ANSWER] == 1
        assert _counts(scene, survey)[EvidenceLevel.EVERY_HUMAN_ANSWER] == 0
