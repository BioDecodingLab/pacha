"""The contract binding of get_active_deployment: CAM 207's open deployment (UC-13 main-create)."""

# pylint: disable=duplicate-code  # The deployment queries share their preconditions and readings.

import uuid

from pacha.field_register.tables import DeploymentRow
from pacha.shared_kernel.dtos import DeploymentDetail
from pacha.shared_kernel.enumerations import CameraState, DeploymentState
from pacha.shared_kernel.identifiers import DeploymentId
from tests.contract_bindings.field_register.camera_queries import live_camera
from tests.contract_bindings.field_register.queries import OPEN_NIGHTS, QueryBinding, query_opener
from tests.contract_bindings.field_register.scenes import placed
from tests.contract_bindings.field_register.table import Arguments, coordinator_holds_role
from tests.support.field_register import COORDINATOR, PLACED, RegisterWorld


def _call(world: RegisterWorld) -> Arguments:
    return {"coordinator": COORDINATOR, "camera": placed(world).camera}


def _the_open_deployment(world: RegisterWorld, args: Arguments, result: object) -> bool:
    (row,) = world.rows(DeploymentRow)
    assert isinstance(result, DeploymentDetail)
    return (
        result.deployment == DeploymentId(uuid.UUID(row.id))
        and result.camera == args["camera"]
        and result.camera_state is CameraState.DEPLOYED
        and result.state is DeploymentState.ACTIVE
        and result.place.code == "ST22"
        and (result.start, result.end) == (PLACED, None)
        and result.trap_nights == OPEN_NIGHTS
        and [x.survey_name for x in result.survey_efforts] == ["Monitoring 2026"]
        and len(result.visits) == 1
        and result.group is None
    )


open_world = query_opener(
    QueryBinding(
        plain=_call,
        meets={"P1": coordinator_holds_role, "P2": live_camera},
        result=_the_open_deployment,
    )
)
