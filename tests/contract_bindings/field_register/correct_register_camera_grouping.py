"""The contract binding of correct_register_camera_grouping: a spelling moves (UC-12 V9)."""

from pacha.field_register.tables import CameraSpellingRow
from tests.contract_bindings.field_register.cameras import camera_of, camera_row, details
from tests.contract_bindings.field_register.table import (
    Arguments,
    Binding,
    coordinator_holds_role,
    opener,
)
from tests.support.field_register import COORDINATOR, RegisterWorld


def _taken(world: RegisterWorld) -> Arguments:
    # CAM 210 was renamed CAM 211, so PACHA keeps «CAM 210» as a spelling of that camera; the
    # register's «CAM 210» in fact named CAM 230.
    renamed = world.camera("CAM 210")
    world.service.update_camera(COORDINATOR, renamed, details("CAM 211"))
    return {"coordinator": COORDINATOR, "spelling": "CAM 210", "camera": world.camera("CAM 230")}


def _new(world: RegisterWorld) -> Arguments:
    return {"coordinator": COORDINATOR, "spelling": "CAMCT22", "camera": world.camera("CAM 230")}


def _spelling(world: RegisterWorld, arguments: Arguments) -> CameraSpellingRow:
    (row,) = world.rows(CameraSpellingRow, CameraSpellingRow.text == arguments["spelling"])
    return row


open_world = opener(
    Binding(
        plain=_taken,
        arranged={"Q2": _new, "Q3": _new, "Q4": _new},
        meets={
            "P1": coordinator_holds_role,
            "P2": lambda world, args: camera_row(world, args).deleted_at is None,
        },
        holds={
            "Q1": lambda world, args: _spelling(world, args).camera == str(camera_of(args)),
            "Q2": lambda world, args: bool(_spelling(world, args).id),
            "Q3": lambda world, args: _spelling(world, args).text == "CAMCT22",
            "Q4": lambda world, args: _spelling(world, args).camera == str(camera_of(args)),
        },
    )
)
