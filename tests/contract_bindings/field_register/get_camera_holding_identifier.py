"""The contract binding of get_camera_holding_identifier: a live and a deleted CAM 203 (E1)."""

# pylint: disable=duplicate-code  # The camera queries share their preconditions and readings.

from pacha.shared_kernel.dtos import CameraSummary
from tests.contract_bindings.field_register.camera_queries import assured
from tests.contract_bindings.field_register.cameras import deleted, register
from tests.contract_bindings.field_register.queries import QueryBinding, query_opener
from tests.contract_bindings.field_register.table import Arguments, coordinator_holds_role
from tests.support.field_register import COORDINATOR, RegisterWorld


def _call(world: RegisterWorld) -> Arguments:
    deleted(world)
    register(world, "CAM 203")
    return {"coordinator": COORDINATOR, "identifier": "CAM 203"}


def _gives_the_live_holder(world: RegisterWorld, args: Arguments, result: object) -> bool:
    del world, args  # The scene fixes the expected holder.
    assert isinstance(result, CameraSummary)
    return result.identifier == "CAM 203" and not result.deleted


open_world = query_opener(
    QueryBinding(
        plain=_call,
        meets={"P1": coordinator_holds_role, "P2": assured},
        result=_gives_the_live_holder,
    )
)
