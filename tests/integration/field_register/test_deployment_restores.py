"""Deleting, restoring and undoing the restore of a deployment, on the real SQLite file.

The scenes come from tests/contract_bindings/field_register/scenes.py: the deployment «ST22 CAM
207 2026-05-15» is deleted, a later deployment of the same day takes its code, and the restore's
fixes end it at 15:30 UTC with another code.
"""

import datetime as dt
import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Final

import pytest

from pacha.field_register.domain import Camera, CameraEvent, Deployment, PeriodWithoutWork, Visit
from pacha.field_register.errors import RestoreConflictUnresolved, RestoreUndoBlocked
from pacha.field_register.records import Entity, RecordWriter, entity_of
from pacha.field_register.tables import CameraRow, DeploymentRow
from pacha.shared_kernel.dtos import RestoreFixes
from pacha.shared_kernel.enumerations import (
    CameraEventKind,
    CameraState,
    DeploymentState,
    RetrievalResult,
    VisitAction,
)
from pacha.shared_kernel.identifiers import DeploymentId
from pacha.shared_kernel.values import Interval
from tests.contract_bindings.field_register.scenes import (
    FIXES,
    RETRIEVED,
    Placed,
    deleted_with_its_code_taken,
    deployment_row,
    periods_of,
    placed,
    restored_with_fixes,
    retrieve,
)
from tests.support.field_register import (
    COORDINATOR,
    KEY,
    NOW,
    PLACED,
    RegisterWorld,
    new_visit,
)

TAKEN_CODE: Final = "ST22 CAM 207 2026-05-15"
"""The code that the later deployment of the same day took while the first stood deleted."""


def _write(world: RegisterWorld, entity: Entity) -> None:
    """Record an act of a command that another task builds, as its records would arrive."""
    RecordWriter(world.outbox, world.clock, KEY).append(COORDINATOR, entity)


def _restored(world: RegisterWorld, scene: Placed) -> Deployment:
    with world.own.bound():
        return entity_of(Deployment, DeploymentRow.get_by_id(str(scene.deployment)))


def _period_recorded(world: RegisterWorld, scene: Placed) -> None:
    """She records a period without work inside the restored deployment, as UC-13 V10 tells."""
    idle = Interval(PLACED + dt.timedelta(minutes=10), PLACED + dt.timedelta(minutes=20))
    _write(world, PeriodWithoutWork.create(idle, _restored(world, scene), reason="lens fogged"))


def _visit_recorded(world: RegisterWorld, scene: Placed) -> None:
    moment = PLACED + dt.timedelta(minutes=30)
    _write(world, Visit.create(moment, VisitAction.REVISION, _restored(world, scene)))


def _event_recorded(world: RegisterWorld, scene: Placed) -> None:
    with world.own.bound():
        camera = entity_of(Camera, CameraRow.get_by_id(str(scene.camera)))
    kind = CameraEventKind.NOT_FOUND_AT_A_VISIT
    _write(world, CameraEvent.create(kind, dt.date(2026, 6, 1), camera))


def _follower_linked(world: RegisterWorld, scene: Placed) -> None:
    """She links the later deployment of the same day as the one that continues the restored."""
    (later,) = world.rows(DeploymentRow, DeploymentRow.code == TAKEN_CODE)
    follower = DeploymentId(uuid.UUID(later.id))
    world.service.join_deployment_group(COORDINATOR, follower, scene.deployment)


def _media_imported(world: RegisterWorld, scene: Placed) -> None:
    world.media.counts[scene.deployment] = 40


DEPENDENTS: Final[dict[str, Callable[[RegisterWorld, Placed], None]]] = {
    "period": _period_recorded,
    "visit": _visit_recorded,
    "camera-event": _event_recorded,
    "follower": _follower_linked,
    "media": _media_imported,
}
"""Each later record that depends on the restore, one per part of its basis (D-711)."""


@pytest.mark.parametrize("dependent", sorted(DEPENDENTS))
def test_a_later_record_that_depends_on_the_restore_blocks_its_undo(
    tmp_path: Path, dependent: str
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        scene = restored_with_fixes(world)
        DEPENDENTS[dependent](world, scene)
        with pytest.raises(RestoreUndoBlocked):
            world.service.undo_deployment_restore(COORDINATOR, scene.deployment)


def test_an_undone_restore_puts_back_the_time_of_the_first_deletion(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        scene = deleted_with_its_code_taken(world)
        world.clock.advance(dt.timedelta(days=1))
        world.service.restore_deployment(COORDINATOR, scene.deployment, FIXES)
        world.clock.advance(dt.timedelta(days=1))
        world.service.undo_deployment_restore(COORDINATOR, scene.deployment)
        deleted_at = deployment_row(world, scene.deployment).deleted_at
        assert deleted_at == NOW.isoformat(timespec="microseconds")


def test_an_undone_restore_gives_the_camera_its_state_from_before_the_restore(
    tmp_path: Path,
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        scene = placed(world)
        open_before = deployment_row(world, scene.deployment)
        world.service.delete_deployment(
            COORDINATOR, scene.deployment, reopen_replaced_deployment=False, warning_confirmed=False
        )
        fixes = FIXES.model_copy(update={"new_readable_code": None})
        world.service.restore_deployment(COORDINATOR, scene.deployment, fixes)
        (camera,) = world.rows(CameraRow, CameraRow.id == str(scene.camera))
        assert camera.state == CameraState.FAULTY.value
        world.service.undo_deployment_restore(COORDINATOR, scene.deployment)
        # The correction cancels the restore's failed retrieval, so the registration decides.
        (camera,) = world.rows(CameraRow, CameraRow.id == str(scene.camera))
        assert camera.state == CameraState.REGISTERED.value
        # Q2 and Q4 of undo_deployment_restore give back the open end and drop the restore's
        # ending event, so the deployment stands open again (D-711).
        undone = deployment_row(world, scene.deployment)
        assert undone.state == DeploymentState.ACTIVE.value
        assert (undone.period, undone.ending_event, undone.end_cause) == (
            open_before.period,
            None,
            None,
        )


@pytest.mark.parametrize(
    "ended_at",
    [PLACED - dt.timedelta(hours=1), NOW + dt.timedelta(hours=1)],
    ids=["before-its-start", "after-today"],
)
def test_a_restore_end_outside_its_start_and_today_is_refused(
    tmp_path: Path, ended_at: dt.datetime
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        scene = deleted_with_its_code_taken(world)
        fixes = FIXES.model_copy(update={"ended_at": ended_at})
        with pytest.raises(RestoreConflictUnresolved, match="cannot end"):
            world.service.restore_deployment(COORDINATOR, scene.deployment, fixes)


def test_a_restore_that_keeps_a_taken_code_is_refused(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        scene = deleted_with_its_code_taken(world)
        fixes = RestoreFixes(
            ended_at=FIXES.ended_at,
            retrieval_result=RetrievalResult.RETRIEVED_FAILED,
            new_readable_code=None,
        )
        with pytest.raises(RestoreConflictUnresolved, match="still conflicts"):
            world.service.restore_deployment(COORDINATOR, scene.deployment, fixes)


@pytest.mark.parametrize(
    ("reopen", "state"),
    [(False, DeploymentState.ENDED), (True, DeploymentState.ACTIVE)],
    ids=["offer-declined", "offer-accepted"],
)
def test_a_deleted_swap_reopens_the_replaced_deployment_only_when_she_accepts(
    tmp_path: Path, *, reopen: bool, state: DeploymentState
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        scene = placed(world)
        swap = new_visit(VisitAction.SWAP, RETRIEVED, camera_brought=world.camera("CAM 216"))
        world.service.add_visit_by_hand(COORDINATOR, scene.deployment, swap)
        (new,) = world.rows(DeploymentRow, DeploymentRow.previous == str(scene.deployment))
        world.service.delete_deployment(
            COORDINATOR,
            DeploymentId(uuid.UUID(new.id)),
            reopen_replaced_deployment=reopen,
            warning_confirmed=False,
        )
        replaced = deployment_row(world, scene.deployment)
        assert replaced.state == state.value
        assert (replaced.ending_event is None) is reopen


def test_a_restores_idle_period_starts_at_the_last_visit_that_found_the_camera_working(
    tmp_path: Path,
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        scene = placed(world)
        checked = PLACED + dt.timedelta(minutes=30)
        revision = new_visit(VisitAction.REVISION, checked, camera_on=True)
        world.service.add_visit_by_hand(COORDINATOR, scene.deployment, revision)
        world.service.delete_deployment(
            COORDINATOR, scene.deployment, reopen_replaced_deployment=False, warning_confirmed=False
        )
        fixes = FIXES.model_copy(update={"new_readable_code": None})
        world.service.restore_deployment(COORDINATOR, scene.deployment, fixes)
        (row,) = periods_of(world, scene.deployment)
        with world.own.bound():
            idle = entity_of(PeriodWithoutWork, row)
        # Q10: the camera worked at the revision, so only the time after it was lost (D-664).
        assert idle.period == Interval(checked, FIXES.ended_at)


@pytest.mark.parametrize(
    "fixes",
    [
        None,
        RestoreFixes(
            ended_at=RETRIEVED - dt.timedelta(days=1),
            retrieval_result=RetrievalResult.RETRIEVED_FAILED,
            new_readable_code=None,
        ),
    ],
    ids=["no-fixes", "another-end"],
)
def test_an_undone_restore_of_an_ended_deployment_gives_back_its_retrieval(
    tmp_path: Path, fixes: RestoreFixes | None
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        scene = placed(world)
        retrieve(world, scene.deployment, camera_on=True)
        ended = deployment_row(world, scene.deployment)
        world.service.delete_deployment(
            COORDINATOR, scene.deployment, reopen_replaced_deployment=False, warning_confirmed=False
        )
        world.service.restore_deployment(COORDINATOR, scene.deployment, fixes)
        world.service.undo_deployment_restore(COORDINATOR, scene.deployment)
        undone = deployment_row(world, scene.deployment)
        # The undo puts back the event that ended the deployment before its deletion, where Q4
        # of undo_deployment_restore would leave an ended deployment without one (D-674).
        assert (undone.ending_event, undone.end_cause, undone.period) == (
            ended.ending_event,
            ended.end_cause,
            ended.period,
        )
        assert ended.ending_event is not None
