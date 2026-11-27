"""The contract binding of get_undo_refusal: CAM 216 replaced CAM 207 and holds photos (E8)."""

# pylint: disable=duplicate-code  # The camera queries share their preconditions and readings.

import uuid

from pacha.field_register.tables import DeploymentRow
from pacha.shared_kernel.dtos import UndoRefusal
from pacha.shared_kernel.enumerations import UndoRefusalReason
from pacha.shared_kernel.identifiers import DeploymentId
from tests.contract_bindings.field_register.camera_events import swapped
from tests.contract_bindings.field_register.camera_queries import live_camera
from tests.contract_bindings.field_register.queries import QueryBinding, query_opener
from tests.contract_bindings.field_register.table import Arguments, coordinator_holds_role
from tests.support.field_register import COORDINATOR, RegisterWorld


def _call(world: RegisterWorld) -> Arguments:
    history, replacing = swapped(world)
    world.media.counts[replacing] = 3918
    return {"coordinator": COORDINATOR, "camera": history.camera}


def _media_held(world: RegisterWorld, args: Arguments) -> bool:
    del args  # The newer deployment is the one deployment that holds media.
    rows = world.rows(DeploymentRow)
    return any(world.media.media_count(DeploymentId(uuid.UUID(row.id))) > 0 for row in rows)


def _names_the_newer_deployment(world: RegisterWorld, args: Arguments, result: object) -> bool:
    assert isinstance(result, UndoRefusal)
    assert result.ended_deployment is not None
    later = result.later_deployment
    return (
        result.reason is UndoRefusalReason.NEWER_DEPLOYMENT_HOLDS_MEDIA
        and later.camera != args["camera"]
        and world.media.media_count(later.deployment) > 0
        and result.ended_deployment.camera == args["camera"]
        and result.offers_result_change
    )


open_world = query_opener(
    QueryBinding(
        plain=_call,
        meets={"P1": coordinator_holds_role, "P2": live_camera, "P3": _media_held},
        result=_names_the_newer_deployment,
    )
)
