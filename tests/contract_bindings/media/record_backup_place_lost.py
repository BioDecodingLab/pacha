"""The contract binding of record_backup_place_lost: a disk that holds the card's copies fails."""

# pylint: disable=duplicate-code  # Every binding reads its clauses in the same shape.

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from pacha.media.tables import BackupPlaceRow
from tests.contract_bindings.media.backups import BackupScene, scene_in
from tests.contracts.operations.contract import Call, Clause


class LostPlaceWorld:
    """A world whose card is backed up on one disk, which the coordinator records lost."""

    def __init__(self, scene: BackupScene) -> None:
        """Keep the scene."""
        self.scene = scene

    def arrange(self, clause: Clause) -> Call:
        """Back the card up on the disk, then give the call."""
        del clause
        scene = self.scene
        scene.import_card()
        place = scene.place()
        scene.password()
        scene.world.service.back_up_media(scene.world.coordinator, scene.request(place))
        return Call(
            scene.world.service,
            {"coordinator": scene.world.coordinator, "backup_place": place},
        )

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Read P1 and P2: the coordinator opened PACHA, and the place is recorded."""
        with self.scene.world.own.bound():
            known = BackupPlaceRow.get_or_none(
                BackupPlaceRow.id == str(call.arguments["backup_place"])
            )
        return {
            "P1": call.arguments["coordinator"] == self.scene.world.coordinator,
            "P2": known is not None,
        }[precondition.identifier]

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Read Q1: the place is lost, and the card no longer counts as backed up (D-913)."""
        del clause
        world = self.scene.world
        with world.own.bound():
            row = BackupPlaceRow.get(BackupPlaceRow.id == str(call.arguments["backup_place"]))
        return result is None and bool(row.lost) and not world.cards()[0].backed_up

    def snapshot(self) -> bytes:
        """Digest the module's file, the waiting records and the places."""
        return self.scene.snapshot()


@contextmanager
def open_world(folder: Path) -> Iterator[LostPlaceWorld]:
    """Open a world in the folder."""
    with scene_in(folder) as scene:
        yield LostPlaceWorld(scene)
