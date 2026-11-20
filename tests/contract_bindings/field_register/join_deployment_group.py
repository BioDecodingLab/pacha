"""The contract binding of join_deployment_group: CAM 208 continues CAM 207's deployment at ST22."""

# pylint: disable=duplicate-code  # The bindings of related commands read the same rows.

import datetime as dt
import uuid

from pacha.field_register.tables import DeploymentRow
from pacha.shared_kernel.identifiers import DeploymentId
from tests.contract_bindings.field_register.scenes import (
    RETRIEVED,
    deployment_row,
    placed,
    retrieve,
)
from tests.contract_bindings.field_register.table import (
    Arguments,
    Binding,
    coordinator_holds_role,
    opener,
)
from tests.support.field_register import COORDINATOR, RegisterWorld, new_deployment


def _id(args: Arguments, name: str) -> DeploymentId:
    value = args[name]
    assert isinstance(value, uuid.UUID)  # Every arrangement passes a DeploymentId.
    return DeploymentId(value)


def _call(world: RegisterWorld) -> Arguments:
    scene = placed(world)
    retrieve(world, scene.deployment, camera_on=True)
    station = world.station_of(scene.deployment)
    request = new_deployment(
        world.camera("CAM 208"),
        frozenset({scene.survey}),
        start=RETRIEVED + dt.timedelta(days=1),
        station=station,
    )
    return {
        "coordinator": COORDINATOR,
        "deployment": world.place(request),
        "previous": scene.deployment,
    }


def _live(world: RegisterWorld, args: Arguments, name: str) -> bool:
    return deployment_row(world, _id(args, name)).deleted_at is None


def _unlinked_pair(world: RegisterWorld, args: Arguments) -> bool:
    new, before = (
        deployment_row(world, _id(args, "deployment")),
        deployment_row(world, _id(args, "previous")),
    )
    followers = world.rows(DeploymentRow, DeploymentRow.previous == before.id)
    return (
        before.station == new.station
        and before.id != new.id
        and new.previous is None
        and not followers
    )


open_world = opener(
    Binding(
        plain=_call,
        meets={
            "P1": coordinator_holds_role,
            "P2": lambda world, args: _live(world, args, "deployment"),
            "P3": lambda world, args: _live(world, args, "previous"),
            "P4": _unlinked_pair,
        },
        holds={
            "Q1": lambda world, args: (
                deployment_row(world, _id(args, "deployment")).previous
                == str(_id(args, "previous"))
            ),
        },
    )
)
