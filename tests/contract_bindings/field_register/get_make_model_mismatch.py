"""The contract binding of get_make_model_mismatch: Bushnell photos on a Reconyx (UC-12 E7)."""

# pylint: disable=duplicate-code  # The camera queries share their preconditions and readings.

from pacha.shared_kernel.dtos import MakeModelMismatch
from pacha.shared_kernel.values import CameraNames
from tests.contract_bindings.field_register.camera_queries import live_camera, reconyx
from tests.contract_bindings.field_register.cameras import camera_of
from tests.contract_bindings.field_register.queries import QueryBinding, query_opener
from tests.contract_bindings.field_register.table import Arguments, coordinator_holds_role
from tests.support.field_register import COORDINATOR, RegisterWorld

_PHOTOS = CameraNames(
    camera_make="BUSHNELL", camera_model="119938C", serial_number=None, card="ST06_R5"
)


def _call(world: RegisterWorld) -> Arguments:
    camera = reconyx(world)
    world.photo_names.names[camera] = _PHOTOS
    return {"coordinator": COORDINATOR, "camera": camera}


def _shows_both_names(world: RegisterWorld, args: Arguments, result: object) -> bool:
    del world, args  # The scene fixes the expected names.
    assert isinstance(result, MakeModelMismatch)
    recorded = (result.recorded_make, result.recorded_model)
    photos = (result.photos_make, result.photos_model, result.card)
    return recorded == ("Reconyx", "HyperFire 2") and photos == ("BUSHNELL", "119938C", "ST06_R5")


open_world = query_opener(
    QueryBinding(
        plain=_call,
        meets={
            "P1": coordinator_holds_role,
            "P2": live_camera,
            "P3": lambda world, args: world.photo_names.names[camera_of(args)] == _PHOTOS,
        },
        result=_shows_both_names,
    )
)
