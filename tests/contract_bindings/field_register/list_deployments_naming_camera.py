"""The contract binding of list_deployments_naming_camera: CAM 207's open deployment (UC-12 E3)."""

# pylint: disable=duplicate-code  # The camera queries share their preconditions and readings.

from pacha.shared_kernel.dtos import DeploymentSummary
from tests.contract_bindings.field_register.camera_queries import live_camera
from tests.contract_bindings.field_register.queries import QueryBinding, query_opener
from tests.contract_bindings.field_register.scenes import placed
from tests.contract_bindings.field_register.table import Arguments, coordinator_holds_role
from tests.support.field_register import COORDINATOR, PLACED, RegisterWorld


def _call(world: RegisterWorld) -> Arguments:
    return {"coordinator": COORDINATOR, "camera": placed(world).camera}


def _lists_the_open_deployment(world: RegisterWorld, args: Arguments, result: object) -> bool:
    del world  # The scene fixes the expected deployment.
    assert isinstance(result, list)
    items = [item for item in result if isinstance(item, DeploymentSummary)]
    return [(item.camera, item.start, item.end) for item in items] == [
        (args["camera"], PLACED, None)
    ]


open_world = query_opener(
    QueryBinding(
        plain=_call,
        meets={"P1": coordinator_holds_role, "P2": live_camera},
        result=_lists_the_open_deployment,
    )
)
