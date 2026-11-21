"""The contract binding of list_camera_restore_conflicts: a new CAM 203 took the label (V4)."""

# pylint: disable=duplicate-code  # The camera queries share their preconditions and readings.

from pacha.shared_kernel.dtos import ConflictFix, RestoreConflict
from pacha.shared_kernel.enumerations import ConflictFixKind, RestoreConflictKind
from tests.contract_bindings.field_register.camera_queries import camera_exists
from tests.contract_bindings.field_register.cameras import deleted, register
from tests.contract_bindings.field_register.queries import QueryBinding, query_opener, returns
from tests.contract_bindings.field_register.table import Arguments, coordinator_holds_role
from tests.support.field_register import COORDINATOR, RegisterWorld


def _call(world: RegisterWorld) -> Arguments:
    camera = deleted(world)
    register(world, "CAM 203")
    return {"coordinator": COORDINATOR, "camera": camera}


_FIX = ConflictFix(kind=ConflictFixKind.ANOTHER_IDENTIFIER, new_identifier="CAM 203-b")

open_world = query_opener(
    QueryBinding(
        plain=_call,
        meets={
            "P1": coordinator_holds_role,
            "P2": lambda world, args: camera_exists(world, args, deleted=True),
        },
        result=returns(
            [RestoreConflict(conflict=RestoreConflictKind.IDENTIFIER_TAKEN, proposed_fix=_FIX)]
        ),
    )
)
