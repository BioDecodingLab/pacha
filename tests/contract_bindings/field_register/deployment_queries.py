"""Scenes and readings that the contract bindings of the UC-13 deployment queries share.

Each scene runs the deployment commands on the shared RegisterWorld, as a coordinator would.
CAM 207 stands at ST22 from 15 May 2026 in most of them, as scenes.placed gives it, and a later
camera continues it at the same station (D-1047, D-1119).
"""

import datetime as dt
import uuid
from dataclasses import dataclass
from typing import Final

from pacha.field_register.tables import DeploymentRow
from pacha.shared_kernel.identifiers import CameraId, DeploymentId, StationId
from tests.contract_bindings.field_register.scenes import RETRIEVED, Placed, placed, retrieve
from tests.contract_bindings.field_register.table import Arguments
from tests.support.field_register import COORDINATOR, RegisterWorld, new_deployment

LATER: Final = dt.datetime(2026, 6, 1, 14, 30, tzinfo=dt.UTC)
"""When CAM 216 starts at ST22 in the pairs below: 1 June 2026, 7 nights after CAM 207's end."""


@dataclass(frozen=True)
class Pair:
    """Two deployments of one station, the later one linked to the earlier.

    Attributes:
        first: CAM 207's deployment, ended on 25 May 2026 by a retrieval.
        camera: CAM 216, which continues it.
        second: CAM 216's deployment, which names the first as the one before it.
        station: The station ST22.
    """

    first: Placed
    camera: CameraId
    second: DeploymentId
    station: StationId


def joined_pair(world: RegisterWorld, *, start: dt.datetime = LATER) -> Pair:
    """End CAM 207's deployment on 25 May, then place CAM 216 at ST22 and link the two."""
    first = placed(world)
    retrieve(world, first.deployment, camera_on=True)
    station = world.station_of(first.deployment)
    camera = world.camera("CAM 216")
    request = new_deployment(camera, frozenset({first.survey}), start=start, station=station)
    second = world.place(request)
    world.service.join_deployment_group(COORDINATOR, second, first.deployment)
    return Pair(first, camera, second, station)


def swapped(world: RegisterWorld) -> Pair:
    """End CAM 207's deployment on 25 May and place CAM 216 at ST22 at the same instant."""
    return joined_pair(world, start=RETRIEVED)


def deployment_exists(
    world: RegisterWorld, arguments: Arguments, *, deleted: bool | None = None
) -> bool:
    """Read P2 of the queries about a deployment: it exists, deleted or not as the contract asks."""
    value = arguments["deployment"]
    assert isinstance(value, uuid.UUID)  # Every arrangement passes a DeploymentId.
    rows = world.rows(DeploymentRow, DeploymentRow.id == str(value))
    return len(rows) == 1 and (deleted is None or (rows[0].deleted_at is not None) == deleted)


def live_deployment(world: RegisterWorld, arguments: Arguments) -> bool:
    """Read P2 of the queries about a deployment that is not deleted."""
    return deployment_exists(world, arguments, deleted=False)


def deleted_deployment(world: RegisterWorld, arguments: Arguments) -> bool:
    """Read P2 of list_deployment_restore_conflicts: the deployment is deleted."""
    return deployment_exists(world, arguments, deleted=True)
