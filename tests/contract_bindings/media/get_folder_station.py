"""The contract binding of get_folder_station: a camera whose code she mapped once."""

# pylint: disable=duplicate-code  # Every binding reads its clauses in the same shape.

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Final

from pacha.shared_kernel.dtos import FolderStation
from tests.contracts.operations.contract import Call, Clause
from tests.support.media_world import STATION, MediaWorld

LATER_CARD: Final = "/cards/Copia de CAM22_R2"
"""A copy of the camera's second card, whose name no station of the register matches."""


class FolderStationWorld:
    """A world whose saved pattern reads CAM22 and whose saved mapping gives it a station."""

    def __init__(self, world: MediaWorld) -> None:
        """Keep the world."""
        self.world = world

    def arrange(self, clause: Clause) -> Call:
        """Save the pattern and the mapping of the code, and give the call for the later card."""
        del clause
        service, coordinator = self.world.service, self.world.coordinator
        service.save_folder_name_pattern(coordinator, "{station}_R{revision}")
        service.save_folder_mapping(coordinator, "CAM22", STATION)
        return Call(service, {"coordinator": coordinator, "card_folder": LATER_CARD})

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Read P1: the coordinator is the one who opened PACHA."""
        return {"P1": call.arguments["coordinator"] == self.world.coordinator}[
            precondition.identifier
        ]

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Read both fields: the mapped station, and the code that the pattern reads."""
        del clause, call
        return result == FolderStation(station=STATION, folder_name="CAM22")

    def snapshot(self) -> bytes:
        """Digest the module's file and the waiting records."""
        return self.world.snapshot()


@contextmanager
def open_world(folder: Path) -> Iterator[FolderStationWorld]:
    """Open a world in the folder."""
    with MediaWorld.open(folder) as world:
        yield FolderStationWorld(world)
