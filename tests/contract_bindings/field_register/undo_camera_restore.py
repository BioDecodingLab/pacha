"""The contract binding of undo_camera_restore: CAM 203-b goes back to the deleted CAM 203."""

from tests.contract_bindings.field_register.cameras import (
    camera_row,
    placed_since,
    restored_as_another,
)
from tests.contract_bindings.field_register.table import (
    Arguments,
    Binding,
    coordinator_holds_role,
    opener,
)
from tests.support.field_register import COORDINATOR, NOW, RegisterWorld


def _call(world: RegisterWorld) -> Arguments:
    return {"coordinator": COORDINATOR, "camera": restored_as_another(world)}


def _depended_on(world: RegisterWorld) -> Arguments:
    # A deployment placed with the restored camera depends on the restore (D-674).
    return placed_since(world, _call(world))


open_world = opener(
    Binding(
        plain=_call,
        arranged={"X1": _depended_on},
        meets={
            "P1": coordinator_holds_role,
            "P2": lambda world, args: camera_row(world, args).deleted_at is None,
            "P3": lambda world, args: camera_row(world, args).last_restore is not None,
        },
        holds={
            # The deletion happened at NOW and the restore 13 days later, so only the first
            # deletion's time can stand here.
            "Q1": lambda world, args: (
                camera_row(world, args).deleted_at == NOW.isoformat(timespec="microseconds")
            ),
            "Q2": lambda world, args: camera_row(world, args).identifier == "CAM 203",
        },
    )
)
