"""The contract binding of record_deployment_without_media: CAM 207 came back with an empty card."""

# pylint: disable=duplicate-code  # The bindings of related commands read the same rows.

import uuid
from typing import Final

from pacha.shared_kernel.enumerations import DeploymentState
from pacha.shared_kernel.identifiers import DeploymentId
from tests.contract_bindings.field_register.scenes import deployment_row, placed, retrieve
from tests.contract_bindings.field_register.table import (
    Arguments,
    Binding,
    coordinator_holds_role,
    opener,
)
from tests.support.field_register import COORDINATOR, RegisterWorld

REASON: Final = "the card came back empty"


def _deployment(args: Arguments) -> DeploymentId:
    value = args["deployment"]
    assert isinstance(value, uuid.UUID)  # Every arrangement passes a DeploymentId.
    return DeploymentId(value)


def _call(world: RegisterWorld) -> Arguments:
    scene = placed(world)
    retrieve(world, scene.deployment, camera_on=True)
    return {"coordinator": COORDINATOR, "deployment": scene.deployment, "reason": REASON}


open_world = opener(
    Binding(
        plain=_call,
        meets={
            "P1": coordinator_holds_role,
            "P2": lambda world, args: deployment_row(world, _deployment(args)).deleted_at is None,
            "P3": lambda world, args: (
                deployment_row(world, _deployment(args)).state == DeploymentState.ENDED.value
            ),
        },
        holds={
            "Q1": lambda world, args: (
                deployment_row(world, _deployment(args)).no_media_reason == REASON
            ),
        },
    )
)
