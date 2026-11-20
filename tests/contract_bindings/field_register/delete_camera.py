"""The contract binding of delete_camera: CAM 205 leaves the lists, with or without deployments."""

from tests.contract_bindings.field_register.cameras import camera_row, placed_since
from tests.contract_bindings.field_register.table import (
    Arguments,
    Binding,
    coordinator_holds_role,
    opener,
)
from tests.support.field_register import COORDINATOR, NOW, RegisterWorld


def _call(world: RegisterWorld) -> Arguments:
    return {
        "coordinator": COORDINATOR,
        "camera": world.camera("CAM 205"),
        "warning_confirmed": False,
    }


open_world = opener(
    Binding(
        plain=_call,
        arranged={"X1": lambda world: placed_since(world, _call(world))},
        meets={
            "P1": coordinator_holds_role,
            "P2": lambda world, args: camera_row(world, args).deleted_at is None,
        },
        holds={
            "Q1": lambda world, args: (
                camera_row(world, args).deleted_at == NOW.isoformat(timespec="microseconds")
            ),
        },
    )
)
