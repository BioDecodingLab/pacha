"""The contract binding of record_reference_distance: a photo taken 2.5 m from the camera."""

import uuid
from typing import Final

from pacha.field_register.records import REFERENCE_DISTANCE
from pacha.shared_kernel.identifiers import MediaId
from tests.contract_bindings.field_register.table import (
    Arguments,
    Binding,
    coordinator_holds_role,
    opener,
)
from tests.support.field_register import COORDINATOR, RegisterWorld

MEDIUM: Final = MediaId(uuid.UUID(int=0xD15))
DISTANCE: Final = 2.5


def _call(world: RegisterWorld) -> Arguments:
    world.media.known.add(MEDIUM)
    return {"coordinator": COORDINATOR, "medium": MEDIUM, "distance": DISTANCE}


def _medium_known(world: RegisterWorld, args: Arguments) -> bool:
    return args["medium"] in world.media.known


def _recorded(world: RegisterWorld) -> bool:
    records = [r for r in world.outbox.waiting.made if r.type == REFERENCE_DISTANCE]
    bodies = [r.body for r in records]
    return bodies == [{"medium": str(MEDIUM), "distance_metres": DISTANCE}] and all(
        r.author == COORDINATOR for r in records
    )


open_world = opener(
    Binding(
        plain=_call,
        meets={"P1": coordinator_holds_role, "P2": _medium_known},
        holds={"Q1": lambda world, _args: _recorded(world)},
    )
)
