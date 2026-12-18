"""The contract binding of get_period_without_work_check: seven nights, three media (UC-13 E12)."""

# pylint: disable=duplicate-code  # The deployment queries share their preconditions and readings.

import datetime as dt

from pacha.shared_kernel.dtos import Period, PeriodCheck
from tests.contract_bindings.field_register.deployment_queries import live_deployment
from tests.contract_bindings.field_register.queries import QueryBinding, query_opener
from tests.contract_bindings.field_register.scenes import placed
from tests.contract_bindings.field_register.table import Arguments, coordinator_holds_role
from tests.support.field_register import COORDINATOR, RegisterWorld

_PERIOD = Period(start=dt.date(2026, 5, 20), end=dt.date(2026, 5, 27))


def _at(day: int) -> dt.datetime:
    return dt.datetime(2026, 5, day, 12, 0, tzinfo=dt.UTC)


def _call(world: RegisterWorld) -> Arguments:
    deployment = placed(world).deployment
    world.media.add(deployment, _at(21), _at(22), _at(30))
    world.media.add_videos(deployment, _at(23))
    return {"coordinator": COORDINATOR, "deployment": deployment, "period": _PERIOD}


def _what_the_period_covers(world: RegisterWorld, args: Arguments, result: object) -> bool:
    del world, args  # The scene fixes the expected check.
    return result == PeriodCheck(
        outside_deployment=False,
        overlapping_deployment=None,
        photo_count=2,
        video_count=1,
        nights_left_out=7,
    )


open_world = query_opener(
    QueryBinding(
        plain=_call,
        meets={"P1": coordinator_holds_role, "P2": live_deployment},
        result=_what_the_period_covers,
    )
)
