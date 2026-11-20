"""The contract binding of restore_camera: CAM 203 returns as CAM 203-b, its label taken."""

from tests.contract_bindings.field_register.cameras import (
    ANOTHER_LABEL,
    camera_row,
    deleted,
    register,
)
from tests.contract_bindings.field_register.table import (
    Arguments,
    Binding,
    coordinator_holds_role,
    opener,
)
from tests.support.field_register import COORDINATOR, RegisterWorld


def _label_taken(world: RegisterWorld) -> Arguments:
    camera = deleted(world)
    register(world, "CAM 203")
    return {"coordinator": COORDINATOR, "camera": camera, "fixes": []}


def _call(world: RegisterWorld) -> Arguments:
    return {**_label_taken(world), "fixes": [ANOTHER_LABEL]}


def _fixes_name_labels(_world: RegisterWorld, arguments: Arguments) -> bool:
    fixes = arguments["fixes"]
    assert isinstance(fixes, list)
    return all(fix.new_identifier is not None for fix in fixes)


open_world = opener(
    Binding(
        plain=_call,
        arranged={"X1": _label_taken},
        meets={
            "P1": coordinator_holds_role,
            "P2": lambda world, args: camera_row(world, args).deleted_at is not None,
            "P3": _fixes_name_labels,
        },
        holds={
            "Q1": lambda world, args: camera_row(world, args).deleted_at is None,
            "Q2": lambda world, args: camera_row(world, args).identifier == "CAM 203-b",
        },
    )
)
