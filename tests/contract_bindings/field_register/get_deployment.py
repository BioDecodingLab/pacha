"""The contract binding of get_deployment: an annotator reads one (UC-13 Retrieve)."""

# pylint: disable=duplicate-code  # The deployment queries share their preconditions and readings.

from pacha.field_register.camera_views import code_only_place
from pacha.shared_kernel.dtos import DeploymentDetail
from tests.contract_bindings.field_register.deployment_queries import deployment_exists
from tests.contract_bindings.field_register.queries import (
    QueryBinding,
    member_exists,
    query_opener,
)
from tests.contract_bindings.field_register.scenes import placed
from tests.contract_bindings.field_register.table import Arguments
from tests.support.field_register import ANNOTATOR, PLACED, RegisterWorld


def _call(world: RegisterWorld) -> Arguments:
    return {"member": ANNOTATOR, "deployment": placed(world).deployment}


def _as_a_member_without_the_place(world: RegisterWorld, args: Arguments, result: object) -> bool:
    del world  # The scene fixes the expected detail.
    assert isinstance(result, DeploymentDetail)
    return (
        result.deployment == args["deployment"]
        and result.place == code_only_place("ST22")
        and result.set_up_by is None
        and result.start == PLACED
        and all(not visit.answers for visit in result.visits)
    )


open_world = query_opener(
    QueryBinding(
        plain=_call,
        meets={"P1": member_exists, "P2": deployment_exists},
        result=_as_a_member_without_the_place,
    )
)
