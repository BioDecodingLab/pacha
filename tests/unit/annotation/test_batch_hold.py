"""Tests of the hold that a hand-back for a media problem puts on an annotation batch (UC-05 V5).

The scenario of UC-05 V5 proves that a counted hand-back holds the batch. These tests check the
rule against the releases in both arrival orders, whichever record the computer handles first,
and that a hand-back which does not count holds nothing (D-1091, the arbiter's ruling of
24 December 2026 under D-1114).
"""

from pathlib import Path

import pytest

from pacha.annotation.batch_versions import BatchVersionRows
from pacha.shared_kernel.enumerations import HandBackReason
from pacha.shared_kernel.records import Record, Verdict
from tests.support.annotation import PartitionWorld
from tests.support.assign_contract import hold_off
from tests.support.batch_acts import ActScene


def _held(world: PartitionWorld, act: ActScene) -> bool:
    rows = world.rows(
        "SELECT held_off_offer FROM annotation_batch WHERE id = ?", str(act.offer.batch)
    )
    return rows == [(1,)]


def _hand_back(world: PartitionWorld, act: ActScene, reason: HandBackReason) -> Record:
    assert act.answers is not None
    with world.outbox.held() as records:
        world.service.hand_back_assignment(act.answers.holder, act.answers.assignment, reason, None)
    (record,) = records
    return record


def _media_hand_back(world: PartitionWorld, act: ActScene) -> Record:
    return _hand_back(world, act, HandBackReason.A_PROBLEM_WITH_THE_MEDIA)


def _release(world: PartitionWorld, act: ActScene) -> Record:
    # The coordinator releases a held batch on her computer, and the record waits for its stamp.
    hold_off(world, act.offer)
    with world.outbox.held() as records:
        world.service.release_batch(act.coordinator, act.offer.batch)
    (record,) = records
    return record


@pytest.mark.parametrize("handled", [(0, 1), (1, 0)], ids=["in order", "late file"])
@pytest.mark.parametrize("release_first", [False, True], ids=["then release", "after release"])
def test_the_release_that_arrives_after_the_hand_back_alone_clears_the_hold(
    tmp_path: Path, *, release_first: bool, handled: tuple[int, int]
) -> None:
    with PartitionWorld.open(tmp_path) as world:
        act = ActScene.taken(world)
        hand_back = _media_hand_back(world, act)
        release = _release(world, act)
        # receive stamps the records in this order, and lands them in the order of ``handled``, so
        # that a late file makes the subscriber clear its rows and replay every record.
        stamped = [release, hand_back] if release_first else [hand_back, release]

        world.receive(stamped, handled)

        assert _held(world, act) is release_first


def test_a_release_that_waits_for_its_stamp_clears_an_arrived_hand_back(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        act = ActScene.taken(world)
        world.arrive(_media_hand_back(world, act))
        assert _held(world, act)

        world.service.release_batch(act.coordinator, act.offer.batch)

        assert not _held(world, act)


def test_a_hand_back_that_the_arrival_check_refuses_holds_nothing(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        act = ActScene.taken(world)

        world.arrive(_media_hand_back(world, act), verdict=Verdict.NOT_COUNTED)

        assert not _held(world, act)


def test_a_hand_back_holds_its_own_batch_only(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        act = ActScene.taken(world)
        other = act.scene.annotation_batch(sequences=1, fields=1)
        act.land()
        world.arrive(_media_hand_back(world, act))

        BatchVersionRows(world.own.connection).show(other.batch)

        rows = world.rows(
            "SELECT held_off_offer FROM annotation_batch WHERE id = ?", str(other.batch)
        )
        assert (_held(world, act), rows) == (True, [(0,)])


def test_a_hand_back_as_too_hard_leaves_the_batch_on_the_offer(tmp_path: Path) -> None:
    with PartitionWorld.open(tmp_path) as world:
        act = ActScene.taken(world)
        world.arrive(_hand_back(world, act, HandBackReason.TOO_HARD))

        BatchVersionRows(world.own.connection).show(act.offer.batch)

        assert not _held(world, act)
