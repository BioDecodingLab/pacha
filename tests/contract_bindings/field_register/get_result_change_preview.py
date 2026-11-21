"""The contract binding of get_result_change_preview: CAM 207 retrieved working on 25 May (V8)."""

# pylint: disable=duplicate-code  # The camera queries share their preconditions and readings.

from pacha.shared_kernel.dtos import ResultChangePreview
from pacha.shared_kernel.enumerations import CameraState, RetrievalResult
from tests.contract_bindings.field_register.camera_events import retrieved
from tests.contract_bindings.field_register.camera_queries import assured, live_camera
from tests.contract_bindings.field_register.queries import QueryBinding, query_opener
from tests.contract_bindings.field_register.table import Arguments, coordinator_holds_role
from tests.support.field_register import COORDINATOR, RegisterWorld


def _call(world: RegisterWorld) -> Arguments:
    return {"coordinator": COORDINATOR, "camera": retrieved(world, camera_on=True).camera}


def _ten_nights_leave(world: RegisterWorld, args: Arguments, result: object) -> bool:
    del world, args  # The scene fixes the expected preview.
    assert isinstance(result, ResultChangePreview)
    # Nothing shows the camera working after its placement on 15 May, so the nights up to the
    # retrieval of 25 May leave the effort (D-784).
    return (
        result.new_result is RetrievalResult.RETRIEVED_FAILED
        and result.new_state is CameraState.FAULTY
        and result.nights_leaving_effort == 10
        and result.nights_returning_to_effort is None
    )


open_world = query_opener(
    QueryBinding(
        plain=_call,
        meets={"P1": coordinator_holds_role, "P2": live_camera, "P3": assured},
        result=_ten_nights_leave,
    )
)
