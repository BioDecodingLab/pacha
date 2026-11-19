"""The contract binding of restore_survey: «Pilot 2024», whose name a new survey took meanwhile."""

import datetime as dt
from typing import Final

from tests.contract_bindings.field_register.surveys import (
    deleted,
    name_fix,
    new_survey,
    survey_of,
    survey_row,
)
from tests.contract_bindings.field_register.table import (
    Arguments,
    Binding,
    coordinator_holds_role,
    opener,
)
from tests.support.field_register import COORDINATOR, RegisterWorld

NAME: Final = "Pilot 2024"
FIXED: Final = "Pilot 2024 (restored)"


def _call(world: RegisterWorld, *, fixed: bool = True) -> Arguments:
    survey = deleted(world, NAME)
    world.clock.advance(dt.timedelta(days=9))
    new_survey(world, NAME)
    return {
        "coordinator": COORDINATOR,
        "survey": survey,
        "fixes": [name_fix(FIXED)] if fixed else [],
    }


open_world = opener(
    Binding(
        plain=_call,
        arranged={"X1": lambda world: _call(world, fixed=False)},
        meets={
            "P1": coordinator_holds_role,
            "P2": lambda world, args: survey_row(world, survey_of(args)).deleted_at is not None,
        },
        holds={
            "Q1": lambda world, args: survey_row(world, survey_of(args)).deleted_at is None,
            "Q2": lambda world, args: survey_row(world, survey_of(args)).name == FIXED,
        },
    )
)
