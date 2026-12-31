"""The scenes that the tests of named cameras put in the project, confirm and read back.

A scene is a set of invented entries, the answers that confirm its preview, and the
deployments that each camera holds afterwards (UC-13 E14.1).
"""

import dataclasses
import datetime as dt
import uuid
from collections.abc import Callable, Mapping

from pacha.field_register.domain import Deployment, Entry
from pacha.field_register.tables import (
    CameraEventRow,
    CameraRow,
    DeploymentRow,
)
from pacha.shared_kernel.dtos import (
    BuiltDeployment,
    DoubtResolution,
    GroupingCorrection,
    ImportDoubt,
    Position,
)
from pacha.shared_kernel.enumerations import (
    CameraEventKind,
    CameraState,
    DoubtKind,
    VisitAction,
)
from pacha.shared_kernel.identifiers import CameraId, DeploymentId
from tests.contract_bindings.field_register.epicollect import visit_entry
from tests.support.field_register import HERE, NEAR, RegisterWorld, typed_time
from tests.support.import_confirmation import (
    add_entry,
    confirm,
    deployment_of,
    recorded_of,
    shown_of,
    station_code_of,
    visits_of,
)

PLACED = typed_time(2026, 3, 2, 9, 0)

SWAPPED = typed_time(2026, 4, 2, 9, 0)

REVISED = typed_time(2026, 4, 20, 9, 0)

type Answer = tuple[CameraId | None, dt.datetime | None]
"""Her answer to one kind of doubt: the camera she names and the end date she gives."""

POINTS = {
    "ST40": Position(latitude=-0.57, longitude=-78.27),
    "ST41": HERE,
    "ST43": NEAR,
    "ST44": Position(latitude=-0.69, longitude=-78.33),
    "ST45": Position(latitude=-0.73, longitude=-78.35),
}
"""One point for each station of these scenes, far enough apart that no two stations join."""

type Held = list[tuple[str, list[VisitAction]]]
"""A camera's deployments in the order of their starts: each station's code and its visits."""


def resolved(
    shown: tuple[BuiltDeployment, ...],
    ends: Mapping[DeploymentId, dt.datetime],
    given: Callable[[BuiltDeployment, ImportDoubt], Answer],
) -> tuple[DoubtResolution, ...]:
    """Accept each fix, with an end date for a missing retrieval and her answer to the others."""

    def answer(view: BuiltDeployment, doubt: ImportDoubt) -> DoubtResolution:
        camera, end = given(view, doubt)
        if doubt.kind is DoubtKind.MISSING_RETRIEVAL and doubt.built_deployment is not None:
            end = ends.get(doubt.built_deployment)
        return DoubtResolution(doubt=doubt.doubt, accepted_fix=True, end_date=end, camera=camera)

    return tuple(answer(view, doubt) for view in shown for doubt in view.doubts)


def add(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # One value per answer of an entry.
    world: RegisterWorld,
    number: int,
    action: VisitAction,
    typed: dt.datetime,
    station: str = "ST41",
    *,
    camera: str = "CAM 301",
    brought: str | None = None,
) -> Entry:
    """Put an invented entry in the project, read at its station's point."""
    found = visit_entry(number, action, typed, camera=camera, station=station, brought=brought)
    found = dataclasses.replace(found, gps_reading=POINTS[station])
    world.epicollect.add(found)
    return found


def held_by(world: RegisterWorld, camera: str) -> Held:
    """Give what the register holds for the camera of this label."""
    rows = world.rows(DeploymentRow, DeploymentRow.camera == str(world.camera_id(camera)))
    found = [deployment_of(world, DeploymentId(uuid.UUID(row.id))) for row in rows]
    return [
        (station_code_of(world, d.station), visits_of(world, d.id))
        for d in sorted(found, key=lambda d: d.period.start)
    ]


def confirm_answers(
    world: RegisterWorld,
    shown: tuple[BuiltDeployment, ...],
    answers: Mapping[DoubtKind, Answer] | None = None,
    *,
    only: tuple[BuiltDeployment, ...] | None = None,
    corrections: tuple[GroupingCorrection, ...] = (),
) -> None:
    """Confirm deployments of the preview, accepting each fix and giving her answers."""
    given = answers or {}

    def answer(doubt: ImportDoubt) -> DoubtResolution:
        camera, end = given.get(doubt.kind, (None, None))
        return DoubtResolution(doubt=doubt.doubt, accepted_fix=True, end_date=end, camera=camera)

    resolutions = tuple(answer(d) for view in shown for d in view.doubts)
    confirm(world, only or shown, resolutions, corrections)


def state_of(world: RegisterWorld, camera: CameraId) -> CameraState:
    """Give the camera's state as the register holds it."""
    (row,) = world.rows(CameraRow, CameraRow.id == str(camera))
    return CameraState(row.state)


def events_of(world: RegisterWorld, camera: CameraId) -> list[CameraEventKind]:
    """Give the kinds of the camera's events, sorted."""
    rows = world.rows(CameraEventRow, CameraEventRow.camera == str(camera))
    return sorted(CameraEventKind(row.kind) for row in rows)


def place_both(world: RegisterWorld) -> None:
    """Put CAM 301 at ST41 and CAM 302 at ST43, each with its own placement."""
    add_entry(world, 1, VisitAction.PLACEMENT, PLACED)
    other = visit_entry(
        2, VisitAction.PLACEMENT, typed_time(2026, 3, 1, 9, 0), camera="CAM 302", station="ST43"
    )
    world.epicollect.add(other)


def two_places(world: RegisterWorld) -> tuple[BuiltDeployment, ...]:
    """Show CAM 301 placed at ST41, placed again at ST43 and then revised at ST41."""
    add_entry(world, 1, VisitAction.PLACEMENT, PLACED)
    add_entry(world, 2, VisitAction.PLACEMENT, SWAPPED, "ST43", NEAR)
    add_entry(world, 3, VisitAction.REVISION, REVISED)
    return shown_of(world)


def mar(day: int) -> dt.datetime:
    """Give a time the team typed at 09:00 on a day of March 2026."""
    return typed_time(2026, 3, day, 9, 0)


def apr(day: int) -> dt.datetime:
    """Give a time the team typed at 09:00 on a day of April 2026."""
    return typed_time(2026, 4, day, 9, 0)


def recorded_before(world: RegisterWorld, placement: Entry) -> Deployment:
    """Record the deployment that the placement opens, and take its entry out of the project.

    A later preview then meets the deployment in the register alone.
    """
    (shown,) = shown_of(world)
    confirm_answers(world, (shown,))
    recorded = recorded_of(world, shown)
    del world.epicollect.entries[placement.id]
    return recorded
