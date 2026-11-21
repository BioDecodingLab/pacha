"""The contract binding of get_allowed_event_dates: CAM 207 at ST22 since 15 May (UC-12 E4)."""

# pylint: disable=duplicate-code  # The camera queries share their preconditions and readings.

import datetime as dt

from pacha.shared_kernel.dtos import AllowedDates
from tests.contract_bindings.field_register.camera_queries import live_camera
from tests.contract_bindings.field_register.queries import QueryBinding, query_opener, returns
from tests.contract_bindings.field_register.scenes import placed
from tests.contract_bindings.field_register.table import Arguments, coordinator_holds_role
from tests.support.field_register import COORDINATOR, RegisterWorld

_PLACED_DAY = dt.date(2026, 5, 15)


def _call(world: RegisterWorld) -> Arguments:
    return {"coordinator": COORDINATOR, "camera": placed(world).camera}


open_world = query_opener(
    QueryBinding(
        plain=_call,
        meets={"P1": coordinator_holds_role, "P2": live_camera},
        # The registration of 19 October is the last event, later than the placement, while
        # the last date verified working may go back to the deployment's start (D-622, E10).
        result=returns(
            AllowedDates(
                earliest=dt.date(2026, 10, 19),
                latest=dt.date(2026, 10, 19),
                earliest_last_verified_working=_PLACED_DAY,
            )
        ),
    )
)
