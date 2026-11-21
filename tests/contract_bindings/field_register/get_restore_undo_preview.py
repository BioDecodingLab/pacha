"""The contract binding of get_restore_undo_preview: CAM 203 restored as CAM 203-b (UC-12 V4)."""

# pylint: disable=duplicate-code  # The camera queries share their preconditions and readings.

from pacha.field_register.rules import UndoChange, keyed
from pacha.shared_kernel.dtos import RestoreUndoPreview
from tests.contract_bindings.field_register.camera_queries import live_camera
from tests.contract_bindings.field_register.cameras import restored_as_another
from tests.contract_bindings.field_register.queries import QueryBinding, query_opener, returns
from tests.contract_bindings.field_register.table import Arguments, coordinator_holds_role
from tests.support.field_register import COORDINATOR, RegisterWorld


def _call(world: RegisterWorld) -> Arguments:
    return {"coordinator": COORDINATOR, "camera": restored_as_another(world)}


_CHANGES = (keyed(UndoChange.DELETED_AGAIN), keyed(UndoChange.IDENTIFIER_RETURNS, "CAM 203"))

open_world = query_opener(
    QueryBinding(
        plain=_call,
        meets={"P1": coordinator_holds_role, "P2": live_camera},
        result=returns(RestoreUndoPreview(changes=_CHANGES, blocked_by=None)),
    )
)
