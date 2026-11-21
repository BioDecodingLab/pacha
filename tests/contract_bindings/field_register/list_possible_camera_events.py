"""The contract binding of list_possible_camera_events: CAM 207 Deployed at ST22 (UC-12 E2)."""

# pylint: disable=duplicate-code  # The camera queries share their preconditions and readings.

from pacha.field_register.rules import LOSING_EVENTS, RETRIEVALS
from tests.contract_bindings.field_register.camera_queries import live_camera
from tests.contract_bindings.field_register.queries import QueryBinding, query_opener, returns
from tests.contract_bindings.field_register.scenes import placed
from tests.contract_bindings.field_register.table import Arguments, coordinator_holds_role
from tests.support.field_register import COORDINATOR, RegisterWorld


def _call(world: RegisterWorld) -> Arguments:
    return {"coordinator": COORDINATOR, "camera": placed(world).camera}


open_world = query_opener(
    QueryBinding(
        plain=_call,
        meets={"P1": coordinator_holds_role, "P2": live_camera},
        result=returns(set(RETRIEVALS | LOSING_EVENTS)),
    )
)
