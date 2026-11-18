"""The contract binding of create_camera: a camera with a new make, model and owner."""

from typing import Final

import peewee

from pacha.field_register.tables import (
    CameraEventRow,
    CameraMakeRow,
    CameraModelRow,
    CameraRow,
    OwnerRow,
)
from pacha.shared_kernel.dtos import CameraDetails
from pacha.shared_kernel.enumerations import CameraEventKind
from tests.contract_bindings.field_register.table import (
    Arguments,
    Binding,
    coordinator_holds_role,
    opener,
)
from tests.support.field_register import COORDINATOR, NOW, ORGANISATION, RegisterWorld

DETAILS: Final = CameraDetails(
    identifier="CAM 207",
    camera_make="Browning",
    camera_model="Recon Force",
    owner="Andes Wildlife Trust",
    serial_number="SN-0207",
    comment="Strap replaced",
)


def _call(_world: RegisterWorld) -> Arguments:
    return {"coordinator": COORDINATOR, "details": DETAILS}


def _taken(world: RegisterWorld) -> Arguments:
    world.camera(DETAILS.identifier)
    return _call(world)


def _one[M: peewee.Model](world: RegisterWorld, model: type[M]) -> M:
    (row,) = world.rows(model)
    return row


def _camera(world: RegisterWorld) -> CameraRow:
    return _one(world, CameraRow)


def _no_close_names(world: RegisterWorld, _args: Arguments) -> bool:
    # The arranged worlds record no make, model or owner before the call, so no new spelling
    # can be close to a recorded one (UC-12 E6).
    recorded = (world.rows(CameraMakeRow), world.rows(CameraModelRow), world.rows(OwnerRow))
    return not any(recorded)


def _event(world: RegisterWorld) -> CameraEventRow:
    return _one(world, CameraEventRow)


open_world = opener(
    Binding(
        plain=_call,
        arranged={"X1": _taken},
        meets={
            "P1": coordinator_holds_role,
            "P2": lambda _world, _args: DETAILS.camera_make is not None,
            "P3": _no_close_names,
        },
        holds={
            "Q1": lambda world, _args: len(world.rows(CameraRow)) == 1,
            "Q2": lambda world, _args: _camera(world).identifier == "CAM 207",
            "Q3": lambda world, _args: _camera(world).organisation == str(ORGANISATION),
            "Q4": lambda world, _args: _camera(world).serial_number == "SN-0207",
            "Q5": lambda world, _args: _camera(world).comment == "Strap replaced",
            "Q6": lambda world, _args: len(world.rows(CameraMakeRow)) == 1,
            "Q7": lambda world, _args: world.rows(CameraMakeRow)[0].name == "Browning",
            "Q8": lambda world, _args: (
                world.rows(CameraMakeRow)[0].organisation == str(ORGANISATION)
            ),
            "Q9": lambda world, _args: len(world.rows(CameraModelRow)) == 1,
            "Q10": lambda world, _args: world.rows(CameraModelRow)[0].name == "Recon Force",
            "Q11": lambda world, _args: (
                world.rows(CameraModelRow)[0].camera_make == world.rows(CameraMakeRow)[0].id
            ),
            "Q12": lambda world, _args: len(world.rows(OwnerRow)) == 1,
            "Q13": lambda world, _args: world.rows(OwnerRow)[0].name == "Andes Wildlife Trust",
            "Q14": lambda world, _args: world.rows(OwnerRow)[0].code == "AWT",
            "Q15": lambda world, _args: world.rows(OwnerRow)[0].organisation == str(ORGANISATION),
            "Q16": lambda world, _args: (
                _camera(world).camera_make == world.rows(CameraMakeRow)[0].id
            ),
            "Q17": lambda world, _args: (
                _camera(world).camera_model == world.rows(CameraModelRow)[0].id
            ),
            "Q18": lambda world, _args: _camera(world).owner == world.rows(OwnerRow)[0].id,
            "Q19": lambda world, _args: len(world.rows(CameraEventRow)) == 1,
            "Q20": lambda world, _args: _event(world).kind == CameraEventKind.REGISTERED.value,
            "Q21": lambda world, _args: _event(world).date == NOW.date().isoformat(),
            "Q22": lambda world, _args: _event(world).camera == _camera(world).id,
        },
    )
)
