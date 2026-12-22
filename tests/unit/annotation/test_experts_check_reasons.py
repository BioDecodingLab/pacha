"""Why a field of an experts' check waits, as the review screen and the summary show it.

Each test marks the review batch of tests/support/review_queries.py as the batch that an experts'
check gives to one expert (UC-47 V6). The review screen then names the random check to that expert
alone, and the summary of a batch names it only for a check. The file is the module's own SQLite
file, opened by the test.
"""

from pathlib import Path

import pytest

from pacha.shared_kernel.enumerations import ReviewReason, Role
from tests.support.annotation import PartitionWorld
from tests.support.review_queries import ReviewQueue


@pytest.fixture(name="queue")
def _queue(tmp_path: Path) -> object:
    with PartitionWorld.open(tmp_path) as world:
        yield ReviewQueue.take(world)


def _make_check(queue: ReviewQueue) -> None:
    # The batch of an experts' check holds Final fields that no entry of the queue asks for.
    with queue.world.own.transaction() as connection:
        connection.execute("DELETE FROM review_queue_entry")
        connection.execute(
            "UPDATE review_batch SET is_experts_check = 1, checked_by = ?",
            (str(queue.scene.expert),),
        )


def test_a_field_of_an_experts_check_is_left_for_her_as_a_random_check(queue: ReviewQueue) -> None:
    scene = queue.scene
    _make_check(queue)

    shown = queue.world.service.get_next_doubtful_field(scene.expert, None, local_media_only=False)

    assert shown is not None
    assert {shown.sequence, *shown.sequences_left} == set(scene.offer.sequences)
    assert [each.reasons for each in shown.fields] == [frozenset({ReviewReason.RANDOM_CHECK})]


def test_a_field_of_another_experts_check_is_not_left_for_her(queue: ReviewQueue) -> None:
    _make_check(queue)
    with queue.world.own.transaction() as connection:
        connection.execute("UPDATE review_batch SET checked_by = ?", (str(queue.flagger),))

    shown = queue.world.service.get_next_doubtful_field(
        queue.scene.expert, None, local_media_only=False
    )

    assert shown is None


def test_an_expert_outside_the_check_reads_only_the_doubts_reason(queue: ReviewQueue) -> None:
    # Another expert's check batch holds the field that an earlier doubt escalated to her.
    scene = queue.scene
    escalation = scene.escalate_to(scene.expert, scene.fields[1])
    with queue.world.own.transaction() as connection:
        connection.execute(
            "UPDATE review_batch SET is_experts_check = 1, checked_by = ?", (str(queue.flagger),)
        )

    shown = queue.world.service.get_next_doubtful_field(
        scene.expert, escalation, local_media_only=False
    )

    assert shown is not None
    assert [each.reasons for each in shown.fields] == [frozenset({ReviewReason.ANSWERS_DISAGREE})]


def test_a_field_that_a_check_freed_no_longer_has_the_checks_reason(queue: ReviewQueue) -> None:
    scene = queue.scene
    escalation = scene.escalate_to(scene.expert, scene.fields[1])
    with queue.world.own.transaction() as connection:
        connection.execute(
            "UPDATE review_batch SET is_experts_check = 1, checked_by = ?", (str(scene.expert),)
        )
        connection.execute("UPDATE held_field SET held = 0")

    shown = queue.world.service.get_next_doubtful_field(
        scene.expert, escalation, local_media_only=False
    )
    _make_check(queue)
    without_an_entry = queue.world.service.get_next_doubtful_field(
        scene.expert, escalation, local_media_only=False
    )

    assert without_an_entry is None
    assert shown is not None
    assert [each.reasons for each in shown.fields] == [frozenset({ReviewReason.ANSWERS_DISAGREE})]


def test_the_summary_of_an_experts_check_names_the_random_check(queue: ReviewQueue) -> None:
    # An earlier flag left an entry on the first field, and the check still names its own reason.
    scene = queue.scene
    _make_check(queue)
    queue.queue(scene.field, ReviewReason.FLAG, waiting=False)
    coordinator = scene.scene.person("coordinator", Role.COORDINATOR)

    result = queue.world.service.get_batch_change_result(coordinator, scene.offer.batch)

    (summary,) = result.batches
    assert {each.reason for each in summary.doubtful_fields} == {ReviewReason.RANDOM_CHECK}


def test_the_summary_of_an_ordinary_review_batch_keeps_the_reason_of_each_doubt(
    queue: ReviewQueue,
) -> None:
    scene = queue.scene
    coordinator = scene.scene.person("coordinator", Role.COORDINATOR)

    result = queue.world.service.get_batch_change_result(coordinator, scene.offer.batch)

    (summary,) = result.batches
    assert {each.reason for each in summary.doubtful_fields} == {
        ReviewReason.FLAG,
        ReviewReason.ANSWERS_DISAGREE,
    }
