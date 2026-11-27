"""The contract binding of get_camera: the coordinator opens CAM 207, placed at ST22 (UC-12)."""

# pylint: disable=duplicate-code  # The camera queries share their preconditions and readings.

from pacha.shared_kernel.dtos import CameraProfile
from pacha.shared_kernel.enumerations import CameraEventKind, CameraState
from tests.contract_bindings.field_register.camera_queries import live_camera
from tests.contract_bindings.field_register.queries import QueryBinding, member_exists, query_opener
from tests.contract_bindings.field_register.scenes import placed
from tests.contract_bindings.field_register.table import Arguments
from tests.support.field_register import COORDINATOR, RegisterWorld


def _call(world: RegisterWorld) -> Arguments:
    return {"member": COORDINATOR, "camera": placed(world).camera}


def _shows_the_camera(world: RegisterWorld, args: Arguments, result: object) -> bool:
    del world, args  # The scene fixes the expected profile.
    assert isinstance(result, CameraProfile)
    (deployment,) = result.deployments
    return (
        result.identifier == "CAM 207"
        and result.state is CameraState.DEPLOYED
        and [event.kind for event in result.events] == [CameraEventKind.REGISTERED]
        and deployment.end is None
    )


open_world = query_opener(
    QueryBinding(
        plain=_call,
        meets={"P1": member_exists, "P2": live_camera},
        result=_shows_the_camera,
    )
)
