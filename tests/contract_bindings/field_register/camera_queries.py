"""Scenes and readings that the contract bindings of the UC-12 camera queries share.

Each scene runs the camera commands of UC-12 on the shared RegisterWorld; CAM 207 stands at
ST22 from 15 May 2026 in most of them, as scenes.placed gives it (D-1047, D-1119).
"""

import uuid

from pacha.field_register.tables import CameraRow
from pacha.shared_kernel.dtos import CameraDetails
from pacha.shared_kernel.identifiers import CameraId
from tests.contract_bindings.field_register.cameras import details
from tests.contract_bindings.field_register.table import Arguments
from tests.support.field_register import COORDINATOR, RegisterWorld


def camera_exists(world: RegisterWorld, arguments: Arguments, *, deleted: bool = False) -> bool:
    """Read P2 of a camera query: the camera exists, deleted or not as the contract asks."""
    rows = world.rows(CameraRow, CameraRow.id == str(arguments["camera"]))
    return len(rows) == 1 and (rows[0].deleted_at is not None) == deleted


def live_camera(world: RegisterWorld, arguments: Arguments) -> bool:
    """Read P2 of the queries about a camera that is not deleted."""
    return camera_exists(world, arguments)


def registered(world: RegisterWorld, given: CameraDetails) -> CameraId:
    """Register a camera with its details and give its identifier."""
    world.service.create_camera(COORDINATOR, given)
    (row,) = world.rows(
        CameraRow, CameraRow.identifier == given.identifier, CameraRow.deleted_at.is_null()
    )
    return CameraId(uuid.UUID(row.id))


def reconyx(world: RegisterWorld, identifier: str = "CAM 204") -> CameraId:
    """Register a Reconyx HyperFire 2, the make and model of UC-12 E7."""
    return registered(world, details(identifier, camera_make="Reconyx", camera_model="HyperFire 2"))


def assured(world: RegisterWorld, arguments: Arguments) -> bool:
    """Read a precondition that the scene makes true by its arrangement, as its docstring says."""
    del world, arguments  # The scene arranges the condition, so no reading is needed.
    return True


def no_owner_filter(world: RegisterWorld, arguments: Arguments) -> bool:
    """Read P2 and P3 of list_cameras: the call filters by no owner, so both hold."""
    del world  # The call alone decides.
    return arguments["owner"] is None
