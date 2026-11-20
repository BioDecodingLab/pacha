"""The contract binding of record_backup_keeper: a coordinator collects a disk (UC-36 V9.2)."""

# pylint: disable=duplicate-code  # Every binding reads its clauses in the same shape.

import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Final

from pacha.media.tables import BackupPlaceRow
from pacha.shared_kernel.identifiers import PersonId
from tests.contract_bindings.media.backups import BackupScene, scene_in
from tests.contracts.operations.contract import Call, Clause

NEW_KEEPER: Final = PersonId(uuid.UUID("0b5e7c41-2a33-4d0e-9f6a-3c1d2e4f5a6b"))
"""The invented coordinator who collects the disk from the coordinator who leaves."""


class KeeperWorld:
    """A world with one disk, kept by the coordinator who opened PACHA."""

    def __init__(self, scene: BackupScene) -> None:
        """Keep the scene."""
        self.scene = scene

    def arrange(self, clause: Clause) -> Call:
        """Record the disk, and give the call that names the new keeper."""
        del clause
        place = self.scene.place()
        return Call(
            self.scene.world.service,
            {
                "coordinator": self.scene.world.coordinator,
                "backup_place": place,
                "keeper": NEW_KEEPER,
            },
        )

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Read P1 to P3; Media holds no people, so the scene's coordinators stand for P3."""
        with self.scene.world.own.bound():
            known = BackupPlaceRow.get_or_none(
                BackupPlaceRow.id == str(call.arguments["backup_place"])
            )
        return {
            "P1": call.arguments["coordinator"] == self.scene.world.coordinator,
            "P2": known is not None,
            "P3": call.arguments["keeper"] == NEW_KEEPER,
        }[precondition.identifier]

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Read Q1: the place names the new keeper."""
        del clause
        with self.scene.world.own.bound():
            row = BackupPlaceRow.get(BackupPlaceRow.id == str(call.arguments["backup_place"]))
        return result is None and row.keeper == str(NEW_KEEPER)

    def snapshot(self) -> bytes:
        """Digest the module's file, the waiting records and the places."""
        return self.scene.snapshot()


@contextmanager
def open_world(folder: Path) -> Iterator[KeeperWorld]:
    """Open a world in the folder."""
    with scene_in(folder) as scene:
        yield KeeperWorld(scene)
