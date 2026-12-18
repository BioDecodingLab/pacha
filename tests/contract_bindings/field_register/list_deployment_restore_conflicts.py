"""Contract binding of list_deployment_restore_conflicts: what keeps a restore out (UC-13 E13)."""

# pylint: disable=duplicate-code  # The deployment queries share their preconditions and readings.

import datetime as dt

from pacha.shared_kernel.dtos import DeploymentRestoreConflict
from pacha.shared_kernel.enumerations import RestoreConflictKind
from tests.contract_bindings.field_register.deployment_queries import deleted_deployment
from tests.contract_bindings.field_register.queries import QueryBinding, query_opener
from tests.contract_bindings.field_register.scenes import deleted_with_its_code_taken
from tests.contract_bindings.field_register.table import Arguments, coordinator_holds_role
from tests.support.field_register import COORDINATOR, PLACED, RegisterWorld

_LATER = PLACED + dt.timedelta(hours=2)


def _call(world: RegisterWorld) -> Arguments:
    scene = deleted_with_its_code_taken(world)
    return {"coordinator": COORDINATOR, "deployment": scene.deployment}


def _each_conflict_with_its_fix(world: RegisterWorld, args: Arguments, result: object) -> bool:
    del world, args  # The scene fixes the expected conflicts.
    assert isinstance(result, list)
    found = [x for x in result if isinstance(x, DeploymentRestoreConflict)]
    kinds = [x.kind for x in found]
    overlap, taken = found
    assert overlap.conflicting_deployment is not None
    assert overlap.proposed_fix is not None
    assert taken.proposed_fix is not None
    return (
        kinds == [RestoreConflictKind.PERIOD_OVERLAP, RestoreConflictKind.IDENTIFIER_TAKEN]
        and overlap.conflicting_deployment.start == _LATER
        and overlap.proposed_fix.ended_at == _LATER
        and taken.proposed_fix.new_readable_code == "ST22 CAM 207 2026-05-15-2"
    )


open_world = query_opener(
    QueryBinding(
        plain=_call,
        meets={"P1": coordinator_holds_role, "P2": deleted_deployment},
        result=_each_conflict_with_its_fix,
    )
)
