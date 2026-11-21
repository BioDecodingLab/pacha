"""Camera histories that the bindings of the camera-event commands of UC-12 share.

CAM 207 stands at ST22 from 15 May 2026 at 14:30 UTC, at UTC-5; the world's clock reads 19 October
2026, which is today in every scene.
"""

import datetime as dt
import uuid
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Final

from pacha.field_register.domain import Deployment, PeriodWithoutWork
from pacha.field_register.records import entity_of
from pacha.field_register.tables import CameraEventRow, DeploymentRow
from pacha.shared_kernel.dtos import CameraEventRecord
from pacha.shared_kernel.enumerations import CameraEventKind, PeriodOrigin, VisitAction
from pacha.shared_kernel.identifiers import CameraEventId, CameraId, DeploymentId
from tests.contract_bindings.field_register.scenes import (
    RETRIEVED,
    deployment_row,
    events_of,
    periods_of,
    placed,
    retrieve,
)
from tests.support.field_register import COORDINATOR, RegisterWorld, new_deployment, new_visit

TODAY: Final = dt.date(2026, 10, 19)
"""Today by PACHA's clock at ST22, the date that a correction takes."""

PLACED_AGAIN: Final = dt.datetime(2026, 6, 1, 14, 0, tzinfo=dt.UTC)
"""When CAM 207 goes back out after its retrieval of 25 May, which blocks an undo (UC-12 E9)."""


@dataclass(frozen=True)
class History:
    """A camera, its deployment and the event that a call names.

    Attributes:
        camera: CAM 207.
        deployment: Its deployment at ST22.
        event: The event that the window names.
    """

    camera: CameraId
    deployment: DeploymentId
    event: CameraEventId


def event(kind: CameraEventKind, day: dt.date = TODAY, **given: object) -> CameraEventRecord:
    """Give an event as the form sends it, with no last date verified working and no reason."""
    empty: dict[str, object] = {"last_verified_working": None, "reason": None}
    return CameraEventRecord.model_validate({"kind": kind, "date": day, **empty, **given})


def stolen(world: RegisterWorld) -> History:
    """Record CAM 207 stolen today, last verified working on 1 June 2026 (UC-12 V5)."""
    scene = placed(world)
    loss = event(CameraEventKind.STOLEN, last_verified_working=dt.date(2026, 6, 1))
    world.service.record_camera_event(COORDINATOR, scene.camera, loss)
    return History(scene.camera, scene.deployment, only_event(world, scene.camera, loss.kind))


def retrieved(world: RegisterWorld, *, camera_on: bool) -> History:
    """Retrieve CAM 207 on 25 May 2026, working or with a failure (UC-13 V11)."""
    scene = placed(world)
    retrieve(world, scene.deployment, camera_on=camera_on)
    kind = (
        CameraEventKind.RETRIEVED_AND_WORKING if camera_on else CameraEventKind.RETRIEVED_AND_FAILED
    )
    return History(scene.camera, scene.deployment, only_event(world, scene.camera, kind))


def swapped(world: RegisterWorld) -> tuple[History, DeploymentId]:
    """Swap CAM 207 at ST22 for CAM 216 on 25 May 2026, and give the replacing deployment."""
    scene = placed(world)
    spare = world.camera("CAM 216")
    visit = new_visit(VisitAction.SWAP, RETRIEVED, camera_brought=spare)
    world.service.add_visit_by_hand(COORDINATOR, scene.deployment, visit)
    kind = CameraEventKind.RETRIEVED_AND_WORKING
    history = History(scene.camera, scene.deployment, only_event(world, scene.camera, kind))
    (row,) = [row for row in deployments_of(world, spare) if row.previous == scene.deployment]
    return history, row.id


def placed_again(world: RegisterWorld, history: History) -> None:
    """Place CAM 207 at ST22 again on 1 June 2026, after its retrieval (UC-12 E9)."""
    first = deployment_of(world, history.deployment)
    request = new_deployment(
        history.camera, first.surveys, start=PLACED_AGAIN, station=first.station
    )
    world.place(request)


def fails_a_check(world: RegisterWorld, history: History) -> None:
    """Record today that the retrieved CAM 207 fails a check, so its last event changes (E5)."""
    later = event(CameraEventKind.FAILS_A_CHECK_BEFORE_GOING_OUT)
    world.service.record_camera_event(COORDINATOR, history.camera, later)


def only_event(world: RegisterWorld, camera: CameraId, kind: CameraEventKind) -> CameraEventId:
    """Give the one event of a kind that the camera has."""
    (row,) = events_of_kind(world, camera, kind)
    return CameraEventId(uuid.UUID(row.id))


def events_of_kind(
    world: RegisterWorld, camera: CameraId, kind: CameraEventKind
) -> list[CameraEventRow]:
    """Read the camera's events of one kind."""
    return [row for row in events_of(world, camera) if row.kind == kind.value]


def deployments_of(world: RegisterWorld, camera: CameraId) -> list[Deployment]:
    """Read the camera's deployments, deleted ones included."""
    rows = world.rows(DeploymentRow, DeploymentRow.camera == str(camera))
    with world.own.bound():
        return [entity_of(Deployment, row) for row in rows]


def deployment_of(world: RegisterWorld, deployment: DeploymentId) -> Deployment:
    """Read one deployment as the class diagram gives it."""
    row = deployment_row(world, deployment)
    with world.own.bound():
        return entity_of(Deployment, row)


def failed_periods(world: RegisterWorld, deployment: DeploymentId) -> list[PeriodWithoutWork]:
    """Read the periods without work that a failed retrieval added to the deployment."""
    with world.own.bound():
        periods = [entity_of(PeriodWithoutWork, row) for row in periods_of(world, deployment)]
    return [period for period in periods if period.origin is PeriodOrigin.FAILED_RETRIEVAL]


def called(arguments: Mapping[str, object]) -> tuple[CameraId, str]:
    """Give the call's camera and the text of the event it names."""
    camera, named = arguments["camera"], arguments["event"]
    assert isinstance(camera, uuid.UUID)
    assert isinstance(named, uuid.UUID)
    return CameraId(camera), str(named)


def correction_of(world: RegisterWorld, arguments: Mapping[str, object]) -> CameraEventRow:
    """Read the one correction that the call wrote."""
    camera, _named = called(arguments)
    (row,) = events_of_kind(world, camera, CameraEventKind.CORRECTION)
    return row


CORRECTION_HOLDS: Final[Mapping[str, Callable[[RegisterWorld, Mapping[str, object]], bool]]] = {
    "Q1": lambda world, args: bool(correction_of(world, args).id),
    "Q2": lambda world, args: correction_of(world, args).kind == "correction",
    "Q3": lambda world, args: correction_of(world, args).date == TODAY.isoformat(),
    "Q4": lambda world, args: correction_of(world, args).camera == str(called(args)[0]),
    "Q5": lambda world, args: correction_of(world, args).corrected == called(args)[1],
}
"""The readings of the correcting event that an undo and a changed result both write (Q1 to Q5)."""
