"""Camera states that the bindings of the camera commands share: deleted, restored, changed."""

import datetime as dt
import uuid
from collections.abc import Mapping
from typing import Final

from pacha.field_register.domain import Camera
from pacha.field_register.records import RecordWriter, entity_of
from pacha.field_register.tables import CameraRow
from pacha.shared_kernel.dtos import CameraDetails, ConflictFix
from pacha.shared_kernel.enumerations import ConflictFixKind
from pacha.shared_kernel.identifiers import CameraId, PersonId
from tests.support.field_register import COORDINATOR, KEY, RegisterWorld

OTHER_COORDINATOR: Final = PersonId(uuid.UUID(int=3))
"""A coordinator on another computer, whose records reach this one."""

LATER: Final = dt.timedelta(days=13)
"""The time between a deletion and a restore, as from 6 to 19 October in UC-12 V4."""

ANOTHER_LABEL: Final = ConflictFix(
    kind=ConflictFixKind.ANOTHER_IDENTIFIER, new_identifier="CAM 203-b"
)
"""The fix that PACHA proposes when a new camera took the label of a deleted one (UC-12 V4)."""


def details(identifier: str, **given: str) -> CameraDetails:
    """Give the details of a camera, with every detail that the test leaves out empty."""
    fields = dict.fromkeys(("camera_make", "camera_model", "owner", "serial_number", "comment"))
    return CameraDetails.model_validate({"identifier": identifier, **fields, **given})


def register(world: RegisterWorld, identifier: str) -> CameraId:
    """Register a camera through the service, even under a label that a deleted camera holds."""
    world.service.create_camera(COORDINATOR, details(identifier))
    (row,) = world.rows(
        CameraRow, CameraRow.identifier == identifier, CameraRow.deleted_at.is_null()
    )
    return CameraId(uuid.UUID(row.id))


def row_of(world: RegisterWorld, camera: CameraId) -> CameraRow:
    """Read a camera's row."""
    (row,) = world.rows(CameraRow, CameraRow.id == str(camera))
    return row


def deleted(world: RegisterWorld, identifier: str = "CAM 203") -> CameraId:
    """Register a camera and delete it at the world's clock, which then moves on."""
    camera = register(world, identifier)
    world.service.delete_camera(COORDINATOR, camera, warning_confirmed=True)
    world.clock.advance(LATER)
    return camera


def restored_as_another(world: RegisterWorld) -> CameraId:
    """Delete CAM 203, let a new camera take its label, and restore it as CAM 203-b (UC-12 V4)."""
    camera = deleted(world)
    register(world, "CAM 203")
    world.service.restore_camera(COORDINATOR, camera, [ANOTHER_LABEL])
    return camera


def changed_by_another(world: RegisterWorld, camera: CameraId, comment: str) -> None:
    """Change a camera's comment through a record of another coordinator (UC-12 E5)."""
    with world.own.bound():
        current = entity_of(Camera, row_of(world, camera))
    revised = current.revise(None, None, comment, None, None, None)
    RecordWriter(world.outbox, world.clock, KEY, world.own).append(OTHER_COORDINATOR, revised)


def camera_of(arguments: Mapping[str, object]) -> CameraId:
    """Read the camera argument of a call."""
    camera = arguments["camera"]
    assert isinstance(camera, uuid.UUID)
    return CameraId(camera)


def camera_row(world: RegisterWorld, arguments: Mapping[str, object]) -> CameraRow:
    """Read the row of the camera that a call names."""
    return row_of(world, camera_of(arguments))


def placed_since(world: RegisterWorld, arguments: Mapping[str, object]) -> Mapping[str, object]:
    """Place the camera of a call at a new station the next day, and give the call."""
    world.clock.advance(dt.timedelta(days=1))
    world.deployment(camera_of(arguments), frozenset({world.survey()}))
    return arguments
