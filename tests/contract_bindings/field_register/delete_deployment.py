"""The contract binding of delete_deployment: a swap's deployment deleted, the replaced reopened."""

# pylint: disable=duplicate-code  # The bindings of related commands read the same rows.

import uuid

from pacha.field_register.tables import DeploymentRow
from pacha.shared_kernel.enumerations import DeploymentState, VisitAction
from pacha.shared_kernel.identifiers import DeploymentId
from tests.contract_bindings.field_register.scenes import (
    RETRIEVED,
    data_of,
    deployment_row,
    placed,
)
from tests.contract_bindings.field_register.table import (
    Arguments,
    Binding,
    coordinator_holds_role,
    opener,
)
from tests.support.field_register import COORDINATOR, NOW, RegisterWorld, new_visit


def _deployment(args: Arguments) -> DeploymentId:
    value = args["deployment"]
    assert isinstance(value, uuid.UUID)  # Every arrangement passes a DeploymentId.
    return DeploymentId(value)


def _call(world: RegisterWorld) -> Arguments:
    scene = placed(world)
    return {
        "coordinator": COORDINATOR,
        "deployment": scene.deployment,
        "reopen_replaced_deployment": False,
        "warning_confirmed": False,
    }


def _swapped(world: RegisterWorld) -> Arguments:
    """Swap CAM 207 for CAM 216 on 25 May, then delete the new deployment and reopen the old."""
    scene = placed(world)
    brought = world.camera("CAM 216")
    swap = new_visit(VisitAction.SWAP, RETRIEVED, camera_brought=brought)
    world.service.add_visit_by_hand(COORDINATOR, scene.deployment, swap)
    (row,) = world.rows(DeploymentRow, DeploymentRow.previous == str(scene.deployment))
    return {
        "coordinator": COORDINATOR,
        "deployment": DeploymentId(uuid.UUID(row.id)),
        "reopen_replaced_deployment": True,
        "warning_confirmed": False,
    }


def _holds_media(world: RegisterWorld) -> Arguments:
    arguments = _call(world)
    world.media.counts[_deployment(arguments)] = 12
    return arguments


def _offer_exists(world: RegisterWorld, args: Arguments) -> bool:
    if not args["reopen_replaced_deployment"]:
        return True
    row = deployment_row(world, _deployment(args))
    return row.previous is not None and world.media.media_count(_deployment(args)) == 0


def _replaced(world: RegisterWorld, args: Arguments) -> dict[str, object]:
    previous = deployment_row(world, _deployment(args)).previous
    return data_of(deployment_row(world, DeploymentId(uuid.UUID(previous))))


open_world = opener(
    Binding(
        plain=_call,
        arranged={"X1": _holds_media, "Q2": _swapped, "Q3": _swapped},
        meets={
            "P1": coordinator_holds_role,
            "P2": lambda world, args: deployment_row(world, _deployment(args)).deleted_at is None,
            "P3": _offer_exists,
        },
        holds={
            "Q1": lambda world, args: (
                deployment_row(world, _deployment(args)).deleted_at
                == NOW.isoformat(timespec="microseconds")
            ),
            "Q2": lambda world, args: (
                _replaced(world, args)["ending_event"] is None
                and _replaced(world, args)["state"] == DeploymentState.ACTIVE.value
            ),
            "Q3": lambda world, args: '"end":null' in str(_replaced(world, args)["period"]),
        },
    )
)
