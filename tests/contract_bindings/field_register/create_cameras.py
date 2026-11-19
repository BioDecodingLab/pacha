"""The contract binding of create_cameras: a list of three rows, one of them already registered."""

from typing import Final

import peewee

from pacha.field_register.tables import (
    CameraEventRow,
    CameraMakeRow,
    CameraModelRow,
    OwnerRow,
)
from pacha.field_register.tables import CameraRow as CameraTable
from pacha.shared_kernel.dtos import CameraRow
from pacha.shared_kernel.enumerations import CameraEventKind
from tests.contract_bindings.field_register.table import (
    Arguments,
    Binding,
    coordinator_holds_role,
    opener,
)
from tests.support.field_register import COORDINATOR, NOW, ORGANISATION, RegisterWorld

ROWS: Final = [
    CameraRow(identifier="CAM 205", camera_make=None, camera_model=None, owner=None),
    CameraRow(
        identifier="CAM 214",
        camera_make="Reconyx",
        camera_model="HyperFire 2",
        owner="Andes Wildlife Trust",
    ),
    CameraRow(identifier="CAM 215", camera_make=None, camera_model=None, owner=None),
]
NEW: Final = frozenset({"CAM 214", "CAM 215"})


def _call(world: RegisterWorld) -> Arguments:
    world.camera("CAM 205")
    return {"coordinator": COORDINATOR, "rows": ROWS}


def _one[M: peewee.Model](world: RegisterWorld, model: type[M]) -> M:
    (row,) = world.rows(model)
    return row


def _new(world: RegisterWorld) -> list[CameraTable]:
    return world.rows(CameraTable, CameraTable.identifier.in_(sorted(NEW)))


def _labelled(world: RegisterWorld, identifier: str) -> CameraTable:
    (row,) = world.rows(CameraTable, CameraTable.identifier == identifier)
    return row


def _new_events(world: RegisterWorld) -> list[CameraEventRow]:
    cameras = [row.id for row in _new(world)]
    return world.rows(CameraEventRow, CameraEventRow.camera.in_(cameras))


def _no_close_names(world: RegisterWorld, _args: Arguments) -> bool:
    # The arranged worlds record no make, model or owner before the call, so no new spelling
    # can be close to a recorded one (UC-12 E6).
    recorded = (world.rows(CameraMakeRow), world.rows(CameraModelRow), world.rows(OwnerRow))
    return not any(recorded)


open_world = opener(
    Binding(
        plain=_call,
        meets={
            "P1": coordinator_holds_role,
            "P2": lambda _world, _args: all(
                row.camera_model is None or row.camera_make is not None for row in ROWS
            ),
            "P3": _no_close_names,
        },
        holds={
            "Q1": lambda world, _args: len(world.rows(CameraTable)) == len(ROWS),
            "Q2": lambda world, _args: {row.identifier for row in _new(world)} == NEW,
            "Q3": lambda world, _args: all(
                row.organisation == str(ORGANISATION) for row in _new(world)
            ),
            "Q4": lambda world, _args: len(world.rows(CameraMakeRow)) == 1,
            "Q5": lambda world, _args: _one(world, CameraMakeRow).name == "Reconyx",
            "Q6": lambda world, _args: _one(world, CameraMakeRow).organisation == str(ORGANISATION),
            "Q7": lambda world, _args: len(world.rows(CameraModelRow)) == 1,
            "Q8": lambda world, _args: _one(world, CameraModelRow).name == "HyperFire 2",
            "Q9": lambda world, _args: (
                _one(world, CameraModelRow).camera_make == _one(world, CameraMakeRow).id
            ),
            "Q10": lambda world, _args: len(world.rows(OwnerRow)) == 1,
            "Q11": lambda world, _args: _one(world, OwnerRow).name == "Andes Wildlife Trust",
            "Q12": lambda world, _args: _one(world, OwnerRow).code == "AWT",
            "Q13": lambda world, _args: _one(world, OwnerRow).organisation == str(ORGANISATION),
            "Q14": lambda world, _args: (
                _labelled(world, "CAM 214").camera_make == _one(world, CameraMakeRow).id
            ),
            "Q15": lambda world, _args: (
                _labelled(world, "CAM 214").camera_model == _one(world, CameraModelRow).id
            ),
            "Q16": lambda world, _args: (
                _labelled(world, "CAM 214").owner == _one(world, OwnerRow).id
            ),
            "Q17": lambda world, _args: len(_new_events(world)) == len(NEW),
            "Q18": lambda world, _args: all(
                event.kind == CameraEventKind.REGISTERED.value for event in _new_events(world)
            ),
            "Q19": lambda world, _args: all(
                event.date == NOW.date().isoformat() for event in _new_events(world)
            ),
            "Q20": lambda world, _args: (
                {event.camera for event in _new_events(world)} == {row.id for row in _new(world)}
            ),
        },
    )
)
