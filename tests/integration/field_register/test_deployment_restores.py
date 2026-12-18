"""The restore of a deleted deployment on the register's real SQLite file (UC-13 V10, E13).

Each test arranges the deployments through the commands, as a coordinator would, and reads the
conflicts that keep a deleted deployment from coming back, the fixes that the register proposes
and what the undo of a restore gives back and blocks (D-1057). The queries change nothing.
"""

import datetime as dt
from pathlib import Path

from pacha.shared_kernel.dtos import CameraEventRecord, NewStation, Period, RestoreFixes
from pacha.shared_kernel.enumerations import (
    BlockReason,
    CameraEventKind,
    CameraState,
    DeploymentState,
    RestoreConflictKind,
    RetrievalResult,
)
from pacha.shared_kernel.identifiers import DeploymentId
from tests.contract_bindings.field_register.deployment_queries import joined_pair
from tests.contract_bindings.field_register.scenes import placed
from tests.support.field_register import (
    COORDINATOR,
    NEAR,
    PLACED,
    RegisterWorld,
    new_deployment,
)

_UTC = dt.UTC


def _delete(world: RegisterWorld, deployment: DeploymentId) -> None:
    world.service.delete_deployment(
        COORDINATOR, deployment, reopen_replaced_deployment=False, warning_confirmed=False
    )


# What keeps a deleted deployment from coming back (UC-13 V10, E13, D-674).


def test_a_deleted_deployment_with_no_conflict_needs_no_fix(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        scene = placed(world)
        _delete(world, scene.deployment)

        offers = world.service.list_deleted_deployments(COORDINATOR)
        conflicts = world.service.list_deployment_restore_conflicts(COORDINATOR, scene.deployment)

    assert [(x.deployment.deployment, x.needs_fix) for x in offers] == [(scene.deployment, False)]
    assert not conflicts


def test_a_camera_that_went_out_elsewhere_blocks_the_restore_until_its_end_is_proposed(
    tmp_path: Path,
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        scene = placed(world)
        _delete(world, scene.deployment)
        out = PLACED + dt.timedelta(days=20)
        ridge = NewStation(code="ST23", location_name="Lower ridge", coordinates=NEAR)
        world.place(new_deployment(scene.camera, frozenset({scene.survey}), start=out, place=ridge))

        conflicts = world.service.list_deployment_restore_conflicts(COORDINATOR, scene.deployment)
        (offer,) = world.service.list_deleted_deployments(COORDINATOR)
        camera_conflict = conflicts[0]
        assert camera_conflict.proposed_fix is not None
        world.service.restore_deployment(
            COORDINATOR, scene.deployment, camera_conflict.proposed_fix
        )
        after = world.service.list_deleted_deployments(COORDINATOR)

    assert [x.kind for x in conflicts] == [
        RestoreConflictKind.CAMERA_UNAVAILABLE,
        RestoreConflictKind.PERIOD_OVERLAP,
    ]
    assert camera_conflict.camera_status is not None
    assert (camera_conflict.camera_status.state, camera_conflict.camera_status.station) == (
        CameraState.DEPLOYED,
        "ST23",
    )
    assert camera_conflict.proposed_fix == RestoreFixes(
        ended_at=out,
        retrieval_result=RetrievalResult.RETRIEVED_WORKING,
        new_readable_code=None,
    )
    assert conflicts[1].conflicting_deployment is not None
    assert conflicts[1].conflicting_deployment.start == out
    assert offer.needs_fix is True
    assert after == []


def test_a_camera_that_fails_a_check_after_the_deletion_proposes_an_end_before_the_event(
    tmp_path: Path,
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        scene = placed(world)
        _delete(world, scene.deployment)
        failed = CameraEventRecord(
            kind=CameraEventKind.FAILS_A_CHECK_BEFORE_GOING_OUT,
            date=dt.date(2026, 10, 19),
            last_verified_working=None,
            reason=None,
        )
        world.service.record_camera_event(COORDINATOR, scene.camera, failed)

        (conflict,) = world.service.list_deployment_restore_conflicts(COORDINATOR, scene.deployment)
        assert conflict.proposed_fix is not None
        world.service.restore_deployment(COORDINATOR, scene.deployment, conflict.proposed_fix)
        after = world.service.list_deleted_deployments(COORDINATOR)
        camera = world.service.get_camera_status(COORDINATOR, scene.camera)

    # The deployment ends at the close of 18 October, the day before the event, so the retrieval
    # that the restore records leaves the failed check as the camera's last event.
    assert conflict.kind is RestoreConflictKind.CAMERA_UNAVAILABLE
    assert conflict.proposed_fix == RestoreFixes(
        ended_at=dt.datetime(2026, 10, 19, 4, 59, 59, 999000, tzinfo=_UTC),
        retrieval_result=RetrievalResult.RETRIEVED_WORKING,
        new_readable_code=None,
    )
    assert after == []
    assert (camera.state, camera.since) == (CameraState.FAULTY, dt.date(2026, 10, 19))


def test_a_restore_that_conflicts_with_an_earlier_deployment_proposes_no_end(
    tmp_path: Path,
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        pair = joined_pair(world)
        # The first deployment ended on 25 May; the camera of the second went out earlier still.
        _delete(world, pair.first.deployment)
        survey = frozenset({pair.first.survey})
        earlier = PLACED - dt.timedelta(days=10)
        ridge = NewStation(code="ST23", location_name="Lower ridge", coordinates=NEAR)
        world.place(new_deployment(pair.first.camera, survey, start=earlier, place=ridge))

        conflicts = world.service.list_deployment_restore_conflicts(
            COORDINATOR, pair.first.deployment
        )

    overlap = next(x for x in conflicts if x.kind is RestoreConflictKind.PERIOD_OVERLAP)
    assert overlap.proposed_fix is None


# What the undo of a restore gives back, and what blocks it (UC-13 V10.2, E13.3, D-674, D-711).


def test_a_deployment_that_no_restore_stands_behind_has_nothing_to_undo(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        scene = placed(world)

        outcome = world.service.get_restore_outcome(COORDINATOR, scene.deployment)

    assert (outcome.undo_available, outcome.undo_changes, outcome.undo_blocked_by) == (
        False,
        (),
        (),
    )
    assert outcome.deployment.state is DeploymentState.ACTIVE


def test_a_period_without_work_recorded_after_a_restore_blocks_its_undo(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        scene = placed(world)
        _delete(world, scene.deployment)
        world.service.restore_deployment(COORDINATOR, scene.deployment, None)
        before = world.service.get_restore_outcome(COORDINATOR, scene.deployment)
        world.service.record_period_without_work(
            COORDINATOR,
            scene.deployment,
            Period(start=dt.date(2026, 9, 20), end=dt.date(2026, 9, 27)),
            None,
            warning_confirmed=False,
        )

        after = world.service.get_restore_outcome(COORDINATOR, scene.deployment)

    assert (before.undo_available, before.undo_changes) == (True, ("deleted_again",))
    assert (after.undo_available, after.undo_blocked_by) == (
        False,
        (BlockReason.PERIOD_WITHOUT_WORK_RECORDED,),
    )
    assert after.undo_changes == ("deleted_again",)
