"""The states that the bindings of the deployment commands of UC-13 share.

Each function arranges its state through the service, as a coordinator would, and returns the
identifiers that the binding needs. The deployment «ST22 CAM 207 2026-05-15» starts on 15 May
2026 at 14:30 UTC, at UTC-5, so its local day is 15 May.
"""

import datetime as dt
import uuid
from dataclasses import dataclass
from typing import Final

import peewee

from pacha.field_register.domain import Station
from pacha.field_register.records import RecordWriter
from pacha.field_register.tables import CameraEventRow, DeploymentRow, PeriodWithoutWorkRow
from pacha.shared_kernel.dtos import DeploymentChange, NewStation, Position, RestoreFixes
from pacha.shared_kernel.enumerations import RetrievalResult, VisitAction
from pacha.shared_kernel.identifiers import CameraId, DeploymentId, PersonId, StationId, SurveyId
from tests.support.field_register import (
    COORDINATOR,
    KEY,
    NEAR,
    ORGANISATION,
    PLACED,
    RegisterWorld,
    new_deployment,
    new_visit,
)

SECOND_COORDINATOR: Final = PersonId(uuid.UUID(int=3))
"""Another coordinator, who changes a deployment on another computer (UC-13 E7)."""

RETRIEVED: Final = PLACED + dt.timedelta(days=10)
"""The end of the deployment in the arranged changes: 25 May 2026 at 14:30 UTC."""


@dataclass(frozen=True)
class Placed:
    """One deployment of camera CAM 207 at ST22, in the survey «Monitoring 2026».

    Attributes:
        camera: CAM 207.
        survey: The survey.
        deployment: The deployment.
    """

    camera: CameraId
    survey: SurveyId
    deployment: DeploymentId


def placed(world: RegisterWorld) -> Placed:
    """Place CAM 207 at the new station ST22 on 15 May 2026."""
    camera, survey = world.camera(), world.survey()
    return Placed(camera, survey, world.deployment(camera, frozenset({survey})))


def change(**given: object) -> DeploymentChange:
    """Give a change that changes only the fields given, with no warning confirmed."""
    empty = dict.fromkeys(DeploymentChange.model_fields, None)
    empty["acknowledged_warnings"] = frozenset()
    return DeploymentChange.model_validate({**empty, **given})


def retrieve(world: RegisterWorld, deployment: DeploymentId, *, camera_on: bool) -> None:
    """End the deployment with a retrieval visit on 25 May 2026, with the camera on or off."""
    visit = new_visit(VisitAction.RETRIEVAL, RETRIEVED, camera_on=camera_on)
    world.service.add_visit_by_hand(COORDINATOR, deployment, visit)


def second_station(world: RegisterWorld, camera: str = "CAM 216") -> StationId:
    """Place another camera at a new station ST23, about 5 km from ST22, and give the station."""
    place = NewStation(code="ST23", location_name="Lower ford", coordinates=NEAR)
    request = new_deployment(world.camera(camera), frozenset({world.survey("Other 2026")}))
    other = world.place(request.model_copy(update={"new_station": place}))
    return world.station_of(other)


def station_out_of_range(world: RegisterWorld) -> StationId:
    """Record a station whose latitude lies out of range, as an old register could hold one."""
    bad = Station.create(
        "ST90",
        ORGANISATION,
        location_name="Typed wrong",
        position=Position(latitude=-95.0, longitude=-78.3),
    )
    RecordWriter(world.outbox, world.clock, KEY, world.own).append(COORDINATOR, bad)
    return StationId(bad.id)


def data_of(row: peewee.Model) -> dict[str, object]:
    """Give a row's columns by name, as Peewee read them."""
    return {str(name): value for name, value in row.__data__.items()}


def deployment_row(world: RegisterWorld, deployment: DeploymentId) -> DeploymentRow:
    """Read one deployment's row."""
    (row,) = world.rows(DeploymentRow, DeploymentRow.id == str(deployment))
    return row


def events_of(world: RegisterWorld, camera: CameraId) -> list[CameraEventRow]:
    """Read the events of a camera."""
    return world.rows(CameraEventRow, CameraEventRow.camera == str(camera))


def periods_of(world: RegisterWorld, deployment: DeploymentId) -> list[PeriodWithoutWorkRow]:
    """Read the periods without work of a deployment."""
    return world.rows(PeriodWithoutWorkRow, PeriodWithoutWorkRow.deployment == str(deployment))


def deleted_with_its_code_taken(world: RegisterWorld) -> Placed:
    """Delete the deployment, then let a later deployment of the same day take its code.

    CAM 207 goes back to ST22 at 16:30 UTC on 15 May and comes out at 17:30, so the new
    deployment takes the code «ST22 CAM 207 2026-05-15» and the camera is Registered again.
    """
    scene = placed(world)
    world.service.delete_deployment(
        COORDINATOR, scene.deployment, reopen_replaced_deployment=False, warning_confirmed=False
    )
    later = PLACED + dt.timedelta(hours=2)
    request = new_deployment(
        scene.camera,
        frozenset({scene.survey}),
        start=later,
        station=world.station_of(scene.deployment),
    )
    again = world.place(request)
    out = new_visit(VisitAction.RETRIEVAL, later + dt.timedelta(hours=1))
    world.service.add_visit_by_hand(COORDINATOR, again, out)
    return scene


FIXES: Final = RestoreFixes(
    ended_at=PLACED + dt.timedelta(hours=1),
    retrieval_result=RetrievalResult.RETRIEVED_FAILED,
    new_readable_code="ST22 CAM 207 2026-05-15-2",
)
"""The fixes that end the restored deployment before the later one and give it another code."""


def restored_with_fixes(world: RegisterWorld) -> Placed:
    """Restore the deployment of deleted_with_its_code_taken with FIXES."""
    scene = deleted_with_its_code_taken(world)
    world.service.restore_deployment(COORDINATOR, scene.deployment, FIXES)
    return scene
