"""The contract binding of save_folder_name_pattern: the pattern of names such as ST03_R1."""

# pylint: disable=duplicate-code  # Every binding reads its clauses in the same shape.

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Final

from pacha.media.tables import FolderNamePatternRow
from tests.contracts.operations.contract import Call, Clause
from tests.support.field_register import ORGANISATION
from tests.support.media_world import MediaWorld

PATTERN: Final = "{station}_R{revision}"


class FolderNamePatternWorld:
    """A world in which a coordinator saves the pattern of her organisation's folder names."""

    def __init__(self, world: MediaWorld) -> None:
        """Keep the world."""
        self.world = world

    def arrange(self, clause: Clause) -> Call:
        """Give the call; the command has no exception and needs no other state."""
        del clause
        return Call(
            self.world.service,
            {"coordinator": self.world.coordinator, "folder_name_pattern": PATTERN},
        )

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Read P1: the coordinator is the one who opened PACHA."""
        return {"P1": call.arguments["coordinator"] == self.world.coordinator}[
            precondition.identifier
        ]

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Read Q1 from the pattern's row: one row, of the organisation, with the pattern."""
        del call
        with self.world.own.bound():
            rows = list(FolderNamePatternRow.select())
        return (
            result is None
            and len(rows) == 1
            and {
                "Q1": rows[0].pattern == PATTERN and rows[0].organisation == str(ORGANISATION),
            }[clause.identifier]
        )

    def snapshot(self) -> bytes:
        """Digest the module's file and the waiting records."""
        return self.world.snapshot()


@contextmanager
def open_world(folder: Path) -> Iterator[FolderNamePatternWorld]:
    """Open a world in the folder."""
    with MediaWorld.open(folder) as world:
        yield FolderNamePatternWorld(world)
