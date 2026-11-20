"""The contract binding of record_period_without_work: seven nights of a running deployment.

The deployment of the world starts on 15 May 2026 at UTC-5 and still runs on 19 October 2026,
the clock's day, so the period from 20 to 27 September 2026 lies inside it.
"""

import datetime as dt
import uuid
from typing import Final

from pacha.field_register.domain import PeriodWithoutWork
from pacha.field_register.records import entity_of
from pacha.field_register.tables import DeploymentRow, PeriodWithoutWorkRow
from pacha.shared_kernel.dtos import Period
from pacha.shared_kernel.identifiers import DeploymentId
from pacha.shared_kernel.values import Interval
from tests.contract_bindings.field_register.table import (
    Arguments,
    Binding,
    coordinator_holds_role,
    opener,
)
from tests.support.field_register import COORDINATOR, UTC_MINUS_5, RegisterWorld

PERIOD: Final = Period(start=dt.date(2026, 9, 20), end=dt.date(2026, 9, 27))
LOCAL: Final = dt.timezone(UTC_MINUS_5)
STAY: Final = Interval(
    dt.datetime(2026, 9, 20, tzinfo=LOCAL), dt.datetime(2026, 9, 27, tzinfo=LOCAL)
)
REASON: Final = "La cámara se cayó"
OVERTURNED: Final = dt.datetime(2026, 9, 22, 12, 0, tzinfo=dt.UTC)


def _call(
    world: RegisterWorld,
    period: Period = PERIOD,
    reason: str | None = None,
    *,
    confirmed: bool = False,
) -> Arguments:
    deployment = world.deployment(world.camera(), frozenset({world.survey()}))
    return {
        "coordinator": COORDINATOR,
        "deployment": deployment,
        "period": period,
        "reason": reason,
        "warning_confirmed": confirmed,
    }


def _over_media(world: RegisterWorld, *, confirmed: bool) -> Arguments:
    arguments = _call(world, reason=REASON if confirmed else None, confirmed=confirmed)
    deployment = arguments["deployment"]
    assert isinstance(deployment, uuid.UUID)  # The arrangement above passes a DeploymentId.
    world.media.add(DeploymentId(deployment), OVERTURNED)
    return arguments


def _period(world: RegisterWorld, arguments: Arguments) -> PeriodWithoutWork:
    rows = world.rows(
        PeriodWithoutWorkRow, PeriodWithoutWorkRow.deployment == str(arguments["deployment"])
    )
    (row,) = rows
    with world.own.bound():
        return entity_of(PeriodWithoutWork, row)


def _live(world: RegisterWorld, arguments: Arguments) -> bool:
    deployment = str(arguments["deployment"])
    rows = world.rows(DeploymentRow, DeploymentRow.id == deployment)
    return len(rows) == 1 and rows[0].deleted_at is None


open_world = opener(
    Binding(
        plain=_call,
        arranged={
            # The period starts a fortnight before the placement of 15 May 2026.
            "X1": lambda world: _call(world, Period(start=dt.date(2026, 5, 1), end=PERIOD.end)),
            "X2": lambda world: _over_media(world, confirmed=False),
            "Q4": lambda world: _over_media(world, confirmed=True),
        },
        meets={
            "P1": coordinator_holds_role,
            "P2": _live,
            "P3": lambda _world, args: not args["warning_confirmed"] or bool(args["reason"]),
        },
        holds={
            "Q1": lambda world, args: _period(world, args).nights == len(range(20, 27)),
            "Q2": lambda world, args: _period(world, args).period == STAY,
            "Q3": lambda world, args: _period(world, args).deployment == args["deployment"],
            "Q4": lambda world, args: _period(world, args).reason == REASON,
        },
    )
)
