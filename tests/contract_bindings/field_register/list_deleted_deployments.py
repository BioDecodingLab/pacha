"""The contract binding of list_deleted_deployments: one deleted deployment (UC-13 V10)."""

# pylint: disable=duplicate-code  # The deployment queries share their preconditions and readings.

from pacha.field_register.tables import DeploymentRow
from pacha.shared_kernel.dtos import DeletedDeploymentOffer
from tests.contract_bindings.field_register.queries import QueryBinding, query_opener
from tests.contract_bindings.field_register.scenes import deleted_with_its_code_taken
from tests.contract_bindings.field_register.table import Arguments, coordinator_holds_role
from tests.support.field_register import COORDINATOR, RegisterWorld


def _call(world: RegisterWorld) -> Arguments:
    deleted_with_its_code_taken(world)
    return {"coordinator": COORDINATOR}


def _the_deployment_needs_a_fix(world: RegisterWorld, args: Arguments, result: object) -> bool:
    del args  # The scene fixes the expected list.
    (deleted,) = world.rows(DeploymentRow, DeploymentRow.deleted_at.is_null(is_null=False))
    assert isinstance(result, list)
    offers = [x for x in result if isinstance(x, DeletedDeploymentOffer)]
    return [(str(x.deployment.deployment), x.needs_fix) for x in offers] == [(deleted.id, True)]


open_world = query_opener(
    QueryBinding(
        plain=_call,
        meets={"P1": coordinator_holds_role},
        result=_the_deployment_needs_a_fix,
    )
)
