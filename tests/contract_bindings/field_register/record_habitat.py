"""The contract binding of record_habitat: a station of a deployment takes a typed habitat."""

import uuid
from typing import Final

from pacha.field_register.tables import HabitatRow, StationRow
from pacha.shared_kernel.dtos import NewStation
from pacha.shared_kernel.identifiers import StationId
from tests.contract_bindings.field_register.table import (
    Arguments,
    Binding,
    coordinator_holds_role,
    opener,
)
from tests.support.field_register import (
    COORDINATOR,
    NEAR,
    ORGANISATION,
    RegisterWorld,
    new_deployment,
)

NAME: Final = "páramo at a lake shore"
EARLIER: Final = "montane forest"


def _station(world: RegisterWorld) -> StationId:
    return world.station_of(world.deployment(world.camera(), frozenset({world.survey()})))


def _call(world: RegisterWorld) -> Arguments:
    return {"coordinator": COORDINATOR, "station": _station(world), "habitat": NAME}


def _after_another(world: RegisterWorld) -> Arguments:
    # Another habitat holds number 1 already, so the new one must take the next number.
    arguments = _call(world)
    place = NewStation(code="ST23", location_name="Lower stream", coordinates=NEAR)
    surveys = frozenset({world.survey("Dry season 2026")})
    request = new_deployment(world.camera("CAM 216"), surveys, place=place)
    world.service.record_habitat(COORDINATOR, world.station_of(world.place(request)), EARLIER)
    return arguments


def _replacing(world: RegisterWorld) -> Arguments:
    arguments = _call(world)
    station = arguments["station"]
    assert isinstance(station, uuid.UUID)  # The arrangement above passes a StationId.
    world.service.record_habitat(COORDINATOR, StationId(station), EARLIER)
    return arguments


def _habitat(world: RegisterWorld) -> HabitatRow:
    (row,) = world.rows(HabitatRow, HabitatRow.name == NAME)
    return row


def _station_row(world: RegisterWorld, arguments: Arguments) -> StationRow:
    (row,) = world.rows(StationRow, StationRow.id == str(arguments["station"]))
    return row


def _numbered_next(world: RegisterWorld) -> bool:
    others = [row.number for row in world.rows(HabitatRow) if row.name != NAME]
    return _habitat(world).number == max(others, default=0) + 1


def _name_for_coordinators_only(world: RegisterWorld) -> bool:
    habitat = _habitat(world).id
    bodies = {r.type: r.body for r in world.outbox.waiting.made if r.body.get("id") == habitat}
    shared, whole = bodies["Habitat"], bodies["HabitatForCoordinators"]
    return "name" not in shared and whole["name"] == NAME and _habitat(world).name == NAME


open_world = opener(
    Binding(
        plain=_call,
        arranged={"Q2": _after_another, "Q6": _replacing},
        meets={
            "P1": coordinator_holds_role,
            "P2": lambda world, args: bool(
                world.rows(StationRow, StationRow.id == str(args["station"]))
            ),
        },
        holds={
            "Q1": lambda world, _args: len(world.rows(HabitatRow, HabitatRow.name == NAME)) == 1,
            "Q2": lambda world, _args: _numbered_next(world),
            "Q3": lambda world, _args: _name_for_coordinators_only(world),
            "Q4": lambda world, _args: _habitat(world).organisation == str(ORGANISATION),
            "Q5": lambda world, args: _station_row(world, args).habitat == _habitat(world).id,
            "Q6": lambda world, args: (
                _station_row(world, args).habitat == _habitat(world).id
                and len(world.rows(HabitatRow)) == len((NAME, EARLIER))
            ),
        },
    )
)
