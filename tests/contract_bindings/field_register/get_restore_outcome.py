"""The contract binding of get_restore_outcome: a restore with an end and a new code (UC-13 E13)."""

# pylint: disable=duplicate-code  # The deployment queries share their preconditions and readings.

from pacha.shared_kernel.dtos import RestoreOutcome
from tests.contract_bindings.field_register.deployment_queries import live_deployment
from tests.contract_bindings.field_register.queries import QueryBinding, query_opener
from tests.contract_bindings.field_register.scenes import FIXES, restored_with_fixes
from tests.contract_bindings.field_register.table import Arguments, coordinator_holds_role
from tests.support.field_register import COORDINATOR, RegisterWorld


def _call(world: RegisterWorld) -> Arguments:
    return {"coordinator": COORDINATOR, "deployment": restored_with_fixes(world).deployment}


def _what_the_undo_gives_back(world: RegisterWorld, args: Arguments, result: object) -> bool:
    del world  # The scene fixes the expected outcome.
    assert isinstance(result, RestoreOutcome)
    return (
        result.deployment.deployment == args["deployment"]
        and result.deployment.code == FIXES.new_readable_code
        and result.deployment.end == FIXES.ended_at
        and result.undo_available
        and result.undo_changes
        == ("deleted_again", "end_returns_open", "code_returns:ST22 CAM 207 2026-05-15")
        and result.undo_blocked_by == ()
    )


open_world = query_opener(
    QueryBinding(
        plain=_call,
        meets={"P1": coordinator_holds_role, "P2": live_deployment},
        result=_what_the_undo_gives_back,
    )
)
