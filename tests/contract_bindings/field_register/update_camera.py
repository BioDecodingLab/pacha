"""The contract binding of update_camera: CAM 207 becomes CAM 208, with a new make and owner."""

from typing import Final

import peewee

from pacha.field_register.tables import (
    CameraMakeRow,
    CameraModelRow,
    CameraSpellingRow,
    OwnerRow,
)
from pacha.shared_kernel.dtos import CameraDetails
from tests.contract_bindings.field_register.cameras import (
    camera_of,
    camera_row,
    changed_by_another,
    details,
)
from tests.contract_bindings.field_register.table import (
    Arguments,
    Binding,
    coordinator_holds_role,
    opener,
)
from tests.support.field_register import COORDINATOR, ORGANISATION, RegisterWorld

DETAILS: Final = details(
    "CAM 208",
    camera_make="Browning",
    camera_model="Recon Force",
    owner="Andes Wildlife Trust",
    serial_number="SN-0208",
    comment="Strap replaced",
)


def _call(world: RegisterWorld) -> Arguments:
    return {"coordinator": COORDINATOR, "camera": world.camera("CAM 207"), "details": DETAILS}


def _taken(world: RegisterWorld) -> Arguments:
    arguments = _call(world)
    world.camera("CAM 208")
    return arguments


def _changed_meanwhile(world: RegisterWorld) -> Arguments:
    # She saves a first note, so PACHA knows the version she has; a note from the field computer
    # then arrives before she saves again (UC-12 E5).
    arguments = _call(world)
    camera = camera_of(arguments)
    world.service.update_camera(COORDINATOR, camera, details("CAM 207", comment="64 GB card"))
    changed_by_another(world, camera, "Battery changed on 17 October")
    return arguments


def _one[M: peewee.Model](world: RegisterWorld, model: type[M]) -> M:
    (row,) = world.rows(model)
    return row


def _exists_not_deleted(world: RegisterWorld, arguments: Arguments) -> bool:
    return camera_row(world, arguments).deleted_at is None


def _no_close_names(world: RegisterWorld, _args: Arguments) -> bool:
    # The arranged worlds record no make, model or owner before the call, so no new spelling
    # can be close to a recorded one (UC-12 E6).
    recorded = (world.rows(CameraMakeRow), world.rows(CameraModelRow), world.rows(OwnerRow))
    return not any(recorded)


def _model_has_make(_world: RegisterWorld, arguments: Arguments) -> bool:
    given = arguments["details"]
    return isinstance(given, CameraDetails) and (
        given.camera_model is None or given.camera_make is not None
    )


open_world = opener(
    Binding(
        plain=_call,
        arranged={"X1": _taken, "X2": _changed_meanwhile},
        meets={
            "P1": coordinator_holds_role,
            "P2": _exists_not_deleted,
            "P3": _model_has_make,
            "P4": _no_close_names,
        },
        holds={
            "Q1": lambda world, args: camera_row(world, args).identifier == "CAM 208",
            "Q2": lambda world, _args: len(world.rows(CameraSpellingRow)) == 1,
            "Q3": lambda world, _args: _one(world, CameraSpellingRow).text == "CAM 207",
            "Q4": lambda world, args: (
                _one(world, CameraSpellingRow).camera == camera_row(world, args).id
            ),
            "Q5": lambda world, args: camera_row(world, args).serial_number == "SN-0208",
            "Q6": lambda world, args: camera_row(world, args).comment == "Strap replaced",
            "Q7": lambda world, _args: len(world.rows(CameraMakeRow)) == 1,
            "Q8": lambda world, _args: _one(world, CameraMakeRow).name == "Browning",
            "Q9": lambda world, _args: _one(world, CameraMakeRow).organisation == str(ORGANISATION),
            "Q10": lambda world, _args: len(world.rows(CameraModelRow)) == 1,
            "Q11": lambda world, _args: _one(world, CameraModelRow).name == "Recon Force",
            "Q12": lambda world, _args: (
                _one(world, CameraModelRow).camera_make == _one(world, CameraMakeRow).id
            ),
            "Q13": lambda world, _args: len(world.rows(OwnerRow)) == 1,
            "Q14": lambda world, _args: _one(world, OwnerRow).name == "Andes Wildlife Trust",
            "Q15": lambda world, _args: _one(world, OwnerRow).code == "AWT",
            "Q16": lambda world, _args: _one(world, OwnerRow).organisation == str(ORGANISATION),
            "Q17": lambda world, args: (
                camera_row(world, args).camera_make == _one(world, CameraMakeRow).id
            ),
            "Q18": lambda world, args: (
                camera_row(world, args).camera_model == _one(world, CameraModelRow).id
            ),
            "Q19": lambda world, args: camera_row(world, args).owner == _one(world, OwnerRow).id,
        },
    )
)
