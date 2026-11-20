"""The contract binding of get_deployment_status: CAM 207's deployment at ST22, still Active."""

# pylint: disable=duplicate-code  # The queries share their preconditions and readings.

import uuid

from pacha.field_register.tables import DeploymentRow
from pacha.shared_kernel.dtos import DeploymentStatus
from pacha.shared_kernel.enumerations import DeploymentState
from pacha.shared_kernel.identifiers import DeploymentId
from tests.contract_bindings.field_register.queries import (
    QueryBinding,
    member_exists,
    query_opener,
)
from tests.contract_bindings.field_register.table import Arguments
from tests.support.field_register import ANNOTATOR, PLACED, RegisterWorld


def _call(world: RegisterWorld) -> Arguments:
    deployment = world.deployment(world.camera(), frozenset({world.survey()}))
    return {"member": ANNOTATOR, "deployment": deployment}


def _deployment_exists(world: RegisterWorld, arguments: Arguments) -> bool:
    """Read P2: a deployment with this identifier exists."""
    return len(world.rows(DeploymentRow, DeploymentRow.id == str(arguments["deployment"]))) == 1


def _as_it_is_now(world: RegisterWorld, arguments: Arguments, result: object) -> bool:
    (row,) = world.rows(DeploymentRow, DeploymentRow.id == str(arguments["deployment"]))
    expected = DeploymentStatus(
        deployment=DeploymentId(uuid.UUID(row.id)),
        code=row.code,
        camera=world.camera_id("CAM 207"),
        state=DeploymentState.ACTIVE,
        deleted=False,
        start=PLACED,
        end=None,
    )
    return result == expected


open_world = query_opener(
    QueryBinding(
        plain=_call,
        meets={"P1": member_exists, "P2": _deployment_exists},
        result=_as_it_is_now,
    )
)
