"""The contract binding of get_close_recorded_name: «Reconix» beside the recorded «Reconyx»."""

# pylint: disable=duplicate-code  # The survey queries share their preconditions and readings.

from pacha.shared_kernel.dtos import CameraDetails
from pacha.shared_kernel.enumerations import CameraListKind
from tests.contract_bindings.field_register.queries import QueryBinding, query_opener, returns
from tests.contract_bindings.field_register.table import Arguments, coordinator_holds_role
from tests.support.field_register import COORDINATOR, RegisterWorld


def _call(world: RegisterWorld) -> Arguments:
    details = CameraDetails(
        identifier="CAM 205",
        camera_make="Reconyx",
        camera_model="HyperFire 2",
        owner=None,
        serial_number=None,
        comment=None,
    )
    world.service.create_camera(COORDINATOR, details)
    return {"coordinator": COORDINATOR, "kind": CameraListKind.MAKE, "name": "Reconix"}


open_world = query_opener(
    QueryBinding(
        plain=_call,
        meets={"P1": coordinator_holds_role},
        result=returns("Reconyx"),
    )
)
