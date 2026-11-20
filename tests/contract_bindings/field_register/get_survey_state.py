"""The contract binding of get_survey_state: «Pilot 2024», deleted on 19 October 2026."""

# pylint: disable=duplicate-code  # The survey queries share their preconditions and readings.

from pacha.shared_kernel.enumerations import SurveyState
from tests.contract_bindings.field_register.queries import (
    QueryBinding,
    query_opener,
    returns,
    survey_exists,
)
from tests.contract_bindings.field_register.surveys import deleted
from tests.contract_bindings.field_register.table import Arguments, coordinator_holds_role
from tests.support.field_register import COORDINATOR, RegisterWorld


def _call(world: RegisterWorld) -> Arguments:
    return {"coordinator": COORDINATOR, "survey": deleted(world)}


open_world = query_opener(
    QueryBinding(
        plain=_call,
        meets={
            "P1": coordinator_holds_role,
            "P2": lambda world, args: survey_exists(world, args["survey"]),
        },
        result=returns(SurveyState.DELETED),
    )
)
