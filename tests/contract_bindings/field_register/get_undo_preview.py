"""The contract binding of get_undo_preview: CAM 207 recorded stolen by mistake (UC-12 V5)."""

# pylint: disable=duplicate-code  # The camera queries share their preconditions and readings.

from pacha.shared_kernel.dtos import UndoPreview
from pacha.shared_kernel.enumerations import CameraEventKind, CameraState
from tests.contract_bindings.field_register.camera_events import stolen
from tests.contract_bindings.field_register.camera_queries import assured, live_camera
from tests.contract_bindings.field_register.queries import QueryBinding, query_opener
from tests.contract_bindings.field_register.table import Arguments, coordinator_holds_role
from tests.support.field_register import COORDINATOR, RegisterWorld


def _call(world: RegisterWorld) -> Arguments:
    return {"coordinator": COORDINATOR, "camera": stolen(world).camera}


def _reopens_the_deployment(world: RegisterWorld, args: Arguments, result: object) -> bool:
    del world, args  # The scene fixes the expected preview.
    assert isinstance(result, UndoPreview)
    return (
        result.event_kind is CameraEventKind.STOLEN
        and result.returns_to_state is CameraState.DEPLOYED
        and result.reopens_deployment
        and result.nights_returned_to_effort is None
        and result.newer_deployment is None
        and not result.offers_result_change
    )


open_world = query_opener(
    QueryBinding(
        plain=_call,
        # The scene places no later deployment and no other camera at ST22 (P3).
        meets={"P1": coordinator_holds_role, "P2": live_camera, "P3": assured},
        result=_reopens_the_deployment,
    )
)
