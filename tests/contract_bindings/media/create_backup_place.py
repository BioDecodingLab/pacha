"""The contract binding of create_backup_place: a disk kept by the coordinator who opened PACHA."""

# pylint: disable=duplicate-code  # Every binding reads its clauses in the same shape.

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from pacha.media.tables import BackupPlaceRow
from pacha.shared_kernel.dtos import NewBackupPlace
from pacha.shared_kernel.enumerations import BackupPlaceKind
from tests.contract_bindings.media.backups import LOCATION, NAME, BackupScene, scene_in
from tests.contracts.operations.contract import Call, Clause
from tests.support.field_register import ORGANISATION


class PlaceWorld:
    """A world in which a coordinator records a place; X1 records one of that name first."""

    def __init__(self, scene: BackupScene) -> None:
        """Keep the scene."""
        self.scene = scene

    def arrange(self, clause: Clause) -> Call:
        """Give the call; for X1, a place of the same name exists already."""
        if clause.identifier == "X1":
            self.scene.place()
        world = self.scene.world
        return Call(
            world.service, {"coordinator": world.coordinator, "new_place": self.scene.new_place()}
        )

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Read P1 to P3: the coordinator and the keeper opened PACHA; the disk lies apart."""
        world = self.scene.world
        new_place = call.arguments["new_place"]
        assert isinstance(new_place, NewBackupPlace)  # The call's argument, as arrange gave it.
        checks = {
            "P1": call.arguments["coordinator"] == world.coordinator,
            "P2": new_place.keeper == world.coordinator,
            "P3": new_place.location == LOCATION,
        }
        return checks[precondition.identifier]

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Read Q1 to Q5 from the place's row and the location the destination keeps."""
        del call
        with self.scene.world.own.bound():
            rows = list(BackupPlaceRow.select())
        if result is not None or len(rows) != 1:
            return False
        row = rows[0]
        return {
            "Q1": list(self.scene.world.destination.locations.values()) == [LOCATION],
            "Q2": row.name == NAME,
            "Q3": row.kind == BackupPlaceKind.DISK.value,
            "Q4": row.keeper == str(self.scene.world.coordinator),
            "Q5": row.organisation == str(ORGANISATION),
        }[clause.identifier]

    def snapshot(self) -> bytes:
        """Digest the module's file, the waiting records and the places."""
        return self.scene.snapshot()


@contextmanager
def open_world(folder: Path) -> Iterator[PlaceWorld]:
    """Open a world in the folder."""
    with scene_in(folder) as scene:
        yield PlaceWorld(scene)
