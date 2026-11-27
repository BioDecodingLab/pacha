"""The contract binding of get_make_model_proposal: BUSHNELL photos of CAM 213 (UC-12 V6)."""

# pylint: disable=duplicate-code  # The camera queries share their preconditions and readings.

from pacha.shared_kernel.dtos import MakeModelProposal
from pacha.shared_kernel.values import CameraNames
from tests.contract_bindings.field_register.camera_queries import assured, live_camera, registered
from tests.contract_bindings.field_register.cameras import camera_of, details
from tests.contract_bindings.field_register.queries import QueryBinding, query_opener
from tests.contract_bindings.field_register.table import Arguments, coordinator_holds_role
from tests.support.field_register import COORDINATOR, RegisterWorld

_PHOTOS = CameraNames(
    camera_make="BUSHNELL", camera_model="119938C", serial_number=None, card="ST11_R2"
)


def _call(world: RegisterWorld) -> Arguments:
    registered(world, details("CAM 201", camera_make="Bushnell", camera_model="119938C"))
    camera = registered(world, details("CAM 213"))
    world.photo_names.names[camera] = _PHOTOS
    return {"coordinator": COORDINATOR, "camera": camera}


def _proposes_the_listed_names(world: RegisterWorld, args: Arguments, result: object) -> bool:
    del world  # The scene fixes the expected proposal.
    return result == MakeModelProposal(
        camera=camera_of(args),
        camera_make="Bushnell",
        camera_model="119938C",
        serial_number=None,
        card="ST11_R2",
    )


open_world = query_opener(
    QueryBinding(
        plain=_call,
        meets={"P1": coordinator_holds_role, "P2": live_camera, "P3": assured},
        result=_proposes_the_listed_names,
    )
)
