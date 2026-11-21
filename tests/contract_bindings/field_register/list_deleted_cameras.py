"""The contract binding of list_deleted_cameras: CAM 203, then CAM 204, deleted (UC-12 V4).

A new camera took the label CAM 204 after its deletion, so restoring it needs a fix (D-674).
"""

# pylint: disable=duplicate-code  # The camera queries share their preconditions and readings.

from pacha.shared_kernel.dtos import DeletedCameraOffer
from tests.contract_bindings.field_register.cameras import deleted, register
from tests.contract_bindings.field_register.queries import QueryBinding, query_opener
from tests.contract_bindings.field_register.table import Arguments, coordinator_holds_role
from tests.support.field_register import COORDINATOR, RegisterWorld


def _call(world: RegisterWorld) -> Arguments:
    deleted(world, "CAM 203")
    deleted(world, "CAM 204")
    register(world, "CAM 204")
    return {"coordinator": COORDINATOR}


def _lists_the_latest_first(world: RegisterWorld, args: Arguments, result: object) -> bool:
    del world, args  # The scene fixes the expected list.
    assert isinstance(result, list)
    items = [item for item in result if isinstance(item, DeletedCameraOffer)]
    return [(item.camera.identifier, item.camera.deleted, item.needs_fix) for item in items] == [
        ("CAM 204", True, True),
        ("CAM 203", True, False),
    ]


open_world = query_opener(
    QueryBinding(plain=_call, meets={"P1": coordinator_holds_role}, result=_lists_the_latest_first)
)
