"""The contract binding of get_reopen_offer: CAM 216 replaced CAM 207 at ST22 (UC-13 V17)."""

# pylint: disable=duplicate-code  # The deployment queries share their preconditions and readings.

import datetime as dt

from pacha.shared_kernel.dtos import CameraStatus, ReopenOffer
from pacha.shared_kernel.enumerations import CameraState
from tests.contract_bindings.field_register.deployment_queries import live_deployment, swapped
from tests.contract_bindings.field_register.queries import QueryBinding, query_opener
from tests.contract_bindings.field_register.table import Arguments, coordinator_holds_role
from tests.support.field_register import COORDINATOR, RegisterWorld


def _call(world: RegisterWorld) -> Arguments:
    return {"coordinator": COORDINATOR, "deployment": swapped(world).second}


def _the_offer_stands(world: RegisterWorld, args: Arguments, result: object) -> bool:
    del args  # The scene fixes the expected offer.
    assert isinstance(result, ReopenOffer)
    shown = result.replaced_deployment
    status = CameraStatus(
        camera=world.camera_id("CAM 207"),
        state=CameraState.REGISTERED,
        station=None,
        since=dt.date(2026, 5, 25),
    )
    return (
        result.offer_available
        and shown is not None
        and shown.start.date() == dt.date(2026, 5, 15)
        and result.replaced_camera_status == status
    )


open_world = query_opener(
    QueryBinding(
        plain=_call,
        meets={"P1": coordinator_holds_role, "P2": live_deployment},
        result=_the_offer_stands,
    )
)
