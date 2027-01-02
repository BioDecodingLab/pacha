"""What a test of the import's confirmation puts in the project, shows and reads back.

The tests confirm what the preview shows, so these helpers put invented entries in the fake
Epicollect project, answer every doubt the preview shows and find what the command recorded.
"""

import dataclasses
import datetime as dt
import uuid
from collections.abc import Iterable

from pacha.field_register.domain import Deployment, Entry
from pacha.field_register.import_views import planned_visit_id
from pacha.field_register.tables import DeploymentRow, EpicollectEntryRow, StationRow, VisitRow
from pacha.shared_kernel.dtos import (
    BuiltDeployment,
    DoubtResolution,
    GroupingCorrection,
    ImportConfirmation,
    ImportRequest,
    Position,
)
from pacha.shared_kernel.enumerations import GroupingKind, VisitAction
from pacha.shared_kernel.identifiers import CameraId, DeploymentId, StationId
from tests.contract_bindings.field_register.epicollect import OFFSET, one, request, visit_entry
from tests.support.field_register import COORDINATOR, HERE, RegisterWorld


def add_entry(  # noqa: PLR0913, PLR0917  # pylint: disable=too-many-arguments,too-many-positional-arguments  # One value per answer a test sets.
    world: RegisterWorld,
    number: int,
    action: VisitAction,
    typed: dt.datetime,
    station: str = "ST41",
    reading: Position = HERE,
    *,
    camera_on: bool | None = True,
) -> Entry:
    """Put an invented entry of CAM 301 in the project and give it."""
    found = visit_entry(number, action, typed, station=station, camera_on=camera_on)
    found = dataclasses.replace(found, gps_reading=reading)
    world.epicollect.add(found)
    return found


def at_offset(typed: dt.datetime) -> dt.datetime:
    """Place a typed time at the import's offset, as rule 2 of D-652 reads it."""
    return typed.replace(tzinfo=dt.timezone(OFFSET))


def shown_of(world: RegisterWorld) -> tuple[BuiltDeployment, ...]:
    return world.service.get_import_preview(COORDINATOR, request(frozenset())).deployments


def resolve_all(
    shown: Iterable[BuiltDeployment],
    *,
    accepted: bool = True,
    ends: dict[DeploymentId, dt.datetime] | None = None,
) -> tuple[DoubtResolution, ...]:
    """Resolve every doubt shown: her answer to the fix, and her end date of a missing retrieval."""
    return tuple(
        DoubtResolution(
            doubt=doubt.doubt,
            accepted_fix=accepted,
            end_date=(ends or {}).get(view.built_deployment),
            camera=None,
        )
        for view in shown
        for doubt in view.doubts
    )


def confirm(
    world: RegisterWorld,
    confirmed: Iterable[BuiltDeployment],
    resolutions: tuple[DoubtResolution, ...],
    corrections: tuple[GroupingCorrection, ...] = (),
    *,
    asked: ImportRequest | None = None,
) -> None:
    """Confirm deployments of the preview with these answers to their doubts.

    Without a request, the import asks for every entry at the offset of the tests.
    """
    world.service.confirm_import(
        COORDINATOR,
        ImportConfirmation(
            request=asked or request(frozenset()),
            grouping_corrections=corrections,
            confirmed_deployments=frozenset(b.built_deployment for b in confirmed),
            doubt_resolutions=resolutions,
        ),
    )


def camera_correction(typed: str, camera: CameraId, *, restore: bool = False) -> GroupingCorrection:
    """Give her grouping of a typed camera label to a camera of the register.

    A restore also brings back the camera when it was deleted (D-789).
    """
    return GroupingCorrection(
        kind=GroupingKind.CAMERA,
        typed_label=typed,
        camera=camera,
        station=None,
        memory_card=None,
        confirmed_as_new=False,
        restore_deleted_camera=restore,
    )


def deployment_of(world: RegisterWorld, deployment: DeploymentId) -> Deployment:
    return one(world, DeploymentRow, Deployment, DeploymentRow.id == str(deployment))


def holding(world: RegisterWorld, shown: BuiltDeployment) -> DeploymentId:
    """Give the recorded deployment that holds a shown deployment's first visit.

    A new deployment takes its own identifier when PACHA records it, so its entries find it.
    """
    first = shown.visits[0].visit
    for row in world.rows(EpicollectEntryRow):
        if planned_visit_id(row.id) == first:
            (visit,) = world.rows(VisitRow, VisitRow.id == row.visit)
            return DeploymentId(uuid.UUID(visit.deployment))
    message = f"no entry of {shown.built_deployment} is registered"
    raise LookupError(message)


def recorded_of(world: RegisterWorld, shown: BuiltDeployment) -> Deployment:
    return deployment_of(world, holding(world, shown))


def visits_of(world: RegisterWorld, deployment: DeploymentId) -> list[VisitAction]:
    rows = world.rows(VisitRow, VisitRow.deployment == str(deployment))
    return [VisitAction(row.action) for row in sorted(rows, key=lambda r: r.moment)]


def station_code_of(world: RegisterWorld, station: StationId) -> str:
    (row,) = world.rows(StationRow, StationRow.id == str(station))
    return str(row.code)


def codes_of(world: RegisterWorld) -> list[str]:
    return sorted(row.code for row in world.rows(StationRow))


def grouping_correction(
    kind: GroupingKind, typed: str, *, camera: CameraId | None = None
) -> GroupingCorrection:
    """Give her correction of a typed text: to a camera, or else confirmed as new (UC-13 V9.3)."""
    return GroupingCorrection(
        typed_label=typed,
        kind=kind,
        station=None,
        camera=camera,
        memory_card=None,
        confirmed_as_new=camera is None,
        restore_deleted_camera=False,
    )
