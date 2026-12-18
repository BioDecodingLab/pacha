"""The contract binding of get_camera_status: CAM 207 is Deployed at ST22 since 15 May 2026."""

# pylint: disable=duplicate-code  # The deployment queries share their preconditions and readings.

import datetime as dt
import uuid

from pacha.shared_kernel.dtos import CameraStatus
from pacha.shared_kernel.enumerations import CameraState
from pacha.shared_kernel.identifiers import CameraId
from tests.contract_bindings.field_register.camera_queries import camera_exists
from tests.contract_bindings.field_register.queries import QueryBinding, query_opener
from tests.contract_bindings.field_register.scenes import placed
from tests.contract_bindings.field_register.table import Arguments, coordinator_holds_role
from tests.support.field_register import COORDINATOR, RegisterWorld


def _call(world: RegisterWorld) -> Arguments:
    return {"coordinator": COORDINATOR, "camera": placed(world).camera}


def _deployed_at_its_station(world: RegisterWorld, args: Arguments, result: object) -> bool:
    del world  # The scene fixes the expected status.
    camera = args["camera"]
    assert isinstance(camera, uuid.UUID)  # Every arrangement passes a CameraId.
    expected = CameraStatus(
        camera=CameraId(camera),
        state=CameraState.DEPLOYED,
        station="ST22",
        since=dt.date(2026, 5, 15),
    )
    return result == expected


open_world = query_opener(
    QueryBinding(
        plain=_call,
        meets={"P1": coordinator_holds_role, "P2": camera_exists},
        result=_deployed_at_its_station,
    )
)
