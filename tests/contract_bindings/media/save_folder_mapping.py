"""The contract binding of save_folder_mapping: a folder name that no pattern matches."""

# pylint: disable=duplicate-code  # Every binding reads its clauses in the same shape.

import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Final

from pacha.media.tables import FolderMappingRow
from pacha.shared_kernel.identifiers import StationId
from tests.contracts.operations.contract import Call, Clause
from tests.support.media_world import MediaWorld

FOLDER: Final = "ODD_NAME_7"
STATION: Final = StationId(uuid.UUID(int=77))


class FolderMappingWorld:
    """A world in which a coordinator maps one folder name to a station."""

    def __init__(self, world: MediaWorld) -> None:
        """Keep the world."""
        self.world = world

    def arrange(self, clause: Clause) -> Call:
        """Give the call; the command has no exception and needs no other state."""
        del clause
        return Call(
            self.world.service,
            {"coordinator": self.world.coordinator, "folder_name": FOLDER, "station": STATION},
        )

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Read P1 to P3 in the arranged state.

        The coordinator is the one who opened PACHA, and the station and the name are those that
        the call names.
        """
        return {
            "P1": call.arguments["coordinator"] == self.world.coordinator,
            "P2": call.arguments["station"] == STATION,
            "P3": call.arguments["folder_name"] == FOLDER,
        }[precondition.identifier]

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Read Q1 and Q2 from the mapping's row."""
        del call
        with self.world.own.bound():
            rows = list(FolderMappingRow.select())
        return (
            result is None
            and len(rows) == 1
            and {"Q1": rows[0].folder_name == FOLDER, "Q2": rows[0].station == str(STATION)}[
                clause.identifier
            ]
        )

    def snapshot(self) -> bytes:
        """Digest the module's file and the waiting records."""
        return self.world.snapshot()


@contextmanager
def open_world(folder: Path) -> Iterator[FolderMappingWorld]:
    """Open a world in the folder."""
    with MediaWorld.open(folder) as world:
        yield FolderMappingWorld(world)
