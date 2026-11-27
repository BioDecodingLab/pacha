"""The contract binding of list_cameras: CAM 207 at ST22 and CAM 216 Registered (UC-12 Listing)."""

# pylint: disable=duplicate-code  # The camera queries share their preconditions and readings.

from pacha.shared_kernel.dtos import CameraSummary
from tests.contract_bindings.field_register.camera_queries import no_owner_filter
from tests.contract_bindings.field_register.cameras import deleted
from tests.contract_bindings.field_register.queries import QueryBinding, member_exists, query_opener
from tests.contract_bindings.field_register.scenes import placed
from tests.contract_bindings.field_register.table import Arguments
from tests.support.field_register import COORDINATOR, RegisterWorld


def _call(world: RegisterWorld) -> Arguments:
    placed(world)
    world.camera("CAM 216")
    deleted(world)
    return {"member": COORDINATOR, "state": None, "owner": None}


def _lists_the_live_cameras(world: RegisterWorld, args: Arguments, result: object) -> bool:
    del world, args  # The scene fixes the expected list.
    assert isinstance(result, list)
    items = [item for item in result if isinstance(item, CameraSummary)]
    return [(item.identifier, item.station, item.deleted) for item in items] == [
        ("CAM 207", "ST22", False),
        ("CAM 216", None, False),
    ]


open_world = query_opener(
    QueryBinding(
        plain=_call,
        meets={
            "P1": member_exists,
            "P2": no_owner_filter,
            "P3": no_owner_filter,
        },
        result=_lists_the_live_cameras,
    )
)
