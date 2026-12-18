"""The contract binding of get_proposed_previous_deployment: the one that ended last."""

# pylint: disable=duplicate-code  # The deployment queries share their preconditions and readings.

import uuid

from pacha.field_register.tables import DeploymentRow, StationRow
from pacha.shared_kernel.dtos import ProposedPreviousDeployment
from tests.contract_bindings.field_register.camera_queries import live_camera
from tests.contract_bindings.field_register.deployment_queries import LATER, joined_pair
from tests.contract_bindings.field_register.queries import QueryBinding, query_opener
from tests.contract_bindings.field_register.table import Arguments, coordinator_holds_role
from tests.support.field_register import COORDINATOR, RegisterWorld


def _call(world: RegisterWorld) -> Arguments:
    pair = joined_pair(world)
    return {
        "coordinator": COORDINATOR,
        "camera": pair.camera,
        "station": pair.station,
        "start": LATER,
    }


def _station_exists(world: RegisterWorld, args: Arguments) -> bool:
    station = args["station"]
    assert isinstance(station, uuid.UUID)  # Every arrangement passes a StationId.
    return len(world.rows(StationRow, StationRow.id == str(station))) == 1


def _the_one_that_ended_last(world: RegisterWorld, args: Arguments, result: object) -> bool:
    (earlier,) = world.rows(DeploymentRow, DeploymentRow.camera == str(world.camera_id("CAM 207")))
    (new,) = world.rows(DeploymentRow, DeploymentRow.camera == str(args["camera"]))
    assert isinstance(result, ProposedPreviousDeployment)
    return (
        str(result.new_deployment) == new.id
        and result.proposed is not None
        and str(result.proposed.deployment) == earlier.id
        and [str(x.deployment) for x in result.station_deployments] == [earlier.id]
    )


open_world = query_opener(
    QueryBinding(
        plain=_call,
        meets={"P1": coordinator_holds_role, "P2": live_camera, "P3": _station_exists},
        result=_the_one_that_ended_last,
    )
)
