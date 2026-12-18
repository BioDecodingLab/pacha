"""The contract binding of get_deployment_group: CAM 216 continues CAM 207 at ST22 (UC-13 V1.4)."""

# pylint: disable=duplicate-code  # The deployment queries share their preconditions and readings.

import datetime as dt

from pacha.field_register.rules import nights_between
from pacha.shared_kernel.dtos import DeploymentGroupView
from tests.contract_bindings.field_register.deployment_queries import (
    LATER,
    joined_pair,
    live_deployment,
)
from tests.contract_bindings.field_register.queries import QueryBinding, query_opener
from tests.contract_bindings.field_register.table import Arguments, coordinator_holds_role
from tests.support.field_register import COORDINATOR, RegisterWorld

_FIRST_NIGHTS = len(nights_between(dt.date(2026, 5, 15), dt.date(2026, 5, 25)))
_SECOND_NIGHTS = len(nights_between(dt.date(2026, 6, 1), dt.date(2026, 10, 19)))


def _call(world: RegisterWorld) -> Arguments:
    pair = joined_pair(world)
    return {"coordinator": COORDINATOR, "deployment": pair.first.deployment}


def _the_group_in_time_order(world: RegisterWorld, args: Arguments, result: object) -> bool:
    del world  # The scene fixes the expected group.
    assert isinstance(result, DeploymentGroupView)
    return (
        [x.start for x in result.deployments][1] == LATER
        and result.deployments[0].deployment == args["deployment"]
        and result.recording_nights == _FIRST_NIGHTS + _SECOND_NIGHTS
        and result.nights_between_not_counted == 7
    )


open_world = query_opener(
    QueryBinding(
        plain=_call,
        meets={"P1": coordinator_holds_role, "P2": live_deployment},
        result=_the_group_in_time_order,
    )
)
