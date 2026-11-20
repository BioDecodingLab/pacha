"""The contract binding of get_trap_nights_change: removing CAM 207's deployment (UC-35 E3.1)."""

# pylint: disable=duplicate-code  # The survey queries share their preconditions and readings.

from pacha.field_register.tables import DeploymentRow
from pacha.shared_kernel.dtos import SurveyChanges, TrapNightsChange
from tests.contract_bindings.field_register.queries import (
    OPEN_NIGHTS,
    QueryBinding,
    query_opener,
    returns,
    survey_exists,
)
from tests.contract_bindings.field_register.surveys import changes, scene
from tests.contract_bindings.field_register.table import Arguments, coordinator_holds_role
from tests.support.field_register import COORDINATOR, RegisterWorld


def _call(world: RegisterWorld) -> Arguments:
    arranged = scene(world)
    removed = changes(deployments_to_remove=frozenset({arranged.grouped}))
    return {"coordinator": COORDINATOR, "survey": arranged.survey, "changes": removed}


def _named_deployments_exist(world: RegisterWorld, args: Arguments) -> bool:
    given = args["changes"]
    assert isinstance(given, SurveyChanges)
    named = {str(x) for x in given.deployments_to_add | given.deployments_to_remove}
    return len(world.rows(DeploymentRow, DeploymentRow.id.in_(sorted(named)))) == len(named)


open_world = query_opener(
    QueryBinding(
        plain=_call,
        meets={
            "P1": coordinator_holds_role,
            "P2": lambda world, args: survey_exists(world, args["survey"], deleted=False),
            "P3": _named_deployments_exist,
        },
        result=returns(TrapNightsChange(before=OPEN_NIGHTS, after=0)),
    )
)
