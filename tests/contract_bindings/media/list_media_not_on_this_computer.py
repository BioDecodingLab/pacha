"""The contract binding of list_media_not_on_this_computer: the season, with one file on disk.

The season holds five media that a package may name and a sixth in «Papelera». The local store
holds the first medium's file, so the query lists the other four in the order of their moments,
and the medium in «Papelera» is no one's concern (UC-11 E5.1, D-956).
"""

import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from pacha.shared_kernel.enumerations import Role
from pacha.shared_kernel.identifiers import MediaId
from tests.contracts.operations.contract import Call, Clause
from tests.support.export_scope import EAST, WEST, scope_exists, season_scope
from tests.support.media_world import MediaWorld
from tests.support.module_files import ModuleFiles
from tests.support.publication_season import OFFSET, arrange_season

_HELD = uuid.UUID(int=1101)
_MISSING = [uuid.UUID(int=number) for number in (1102, 1106, 1104, 1105)]
"""The media that the query lists, in the order of their moments."""


@dataclass
class MissingMediaBinding:
    """The world of the query: Media's module, with the season in its file."""

    world: MediaWorld
    files: ModuleFiles

    def arrange(self, clause: Clause) -> Call:
        """Write the season, keep one file in the store, and give the call."""
        del clause
        arrange_season(self.files)
        self.world.reads.scope_offsets = {EAST: OFFSET, WEST: OFFSET}
        self.world.people.give(self.world.coordinator, Role.COORDINATOR)
        self.world.store.copies[PurePosixPath("cards/IMG_0001.JPG")] = b"a photo"
        return Call(
            self.world.service,
            {"coordinator": self.world.coordinator, "scope": season_scope()},
        )

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Read a precondition before the call."""
        if precondition.param == "coordinator":
            reading = self.world.people.readings.get(self.world.coordinator)
            return reading is not None and Role.COORDINATOR in reading.roles_in_force
        return scope_exists(self.files, call)

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Read the result: the four media whose files this computer lacks."""
        del clause, call
        return result == [MediaId(medium) for medium in _MISSING] and _HELD not in _MISSING

    def snapshot(self) -> bytes:
        """Digest Media's file, the store and the records waiting."""
        return self.world.snapshot()


@contextmanager
def open_world(folder: Path) -> Iterator[MissingMediaBinding]:
    """Open Media's module with the season's files beside its own."""
    with MediaWorld.open(folder) as world:
        yield MissingMediaBinding(world, ModuleFiles(folder / "media"))
