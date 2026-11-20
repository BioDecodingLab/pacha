"""The contract binding of restore_from_backup: a damaged photo returns from the disk (UC-14 V5)."""

# pylint: disable=duplicate-code  # Every binding reads its clauses in the same shape.

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from pacha.media.tables import BackupPlaceRow, CardMediumRow
from pacha.shared_kernel.dtos import RestoreRequest
from pacha.shared_kernel.enumerations import FileState
from pacha.shared_kernel.files import to_column
from tests.contract_bindings.media.backups import PASSWORD
from tests.contracts.operations.contract import Call, Clause
from tests.support.restores import GPS_PHOTO, RestoreScene, restore_scene_in


class RestoreWorld:
    """A world whose card is backed up on a disk, and whose photo with GPS became unreadable."""

    def __init__(self, scene: RestoreScene) -> None:
        """Keep the scene."""
        self.scene = scene

    def arrange(self, clause: Clause) -> Call:
        """Back the card up, damage the photo with GPS, and give the call.

        For X1, the cloud store keeps one byte less than the restore needs: three photos, the
        one with GPS twice, as its original and its members' copy.
        """
        scene = self.scene
        scene.back_up()
        scene.set_state(GPS_PHOTO, FileState.UNREADABLE, "no se abre")
        if clause.identifier == "X1":
            sizes = [int(row.size_bytes) for row in scene.world.media()]
            gps = int(scene.row(GPS_PHOTO).size_bytes)
            scene.world.cloud.free = sum(sizes) + gps - 1
        return Call(
            scene.world.service,
            {
                "coordinator": scene.world.coordinator,
                "request": scene.request(),
                "backup_password": PASSWORD,
            },
        )

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Read P1 to P3: the coordinator, the place and deployment, the password that locked."""
        request = call.arguments["request"]
        assert isinstance(request, RestoreRequest)
        world = self.scene.world
        with world.own.bound():
            place = BackupPlaceRow.get_or_none(BackupPlaceRow.id == str(request.backup))
            deployed = CardMediumRow.get_or_none(
                CardMediumRow.deployment == str(request.deployment)
            )
        password = call.arguments["backup_password"]
        locks = {
            lock
            for copies in world.destination.locked_copies.values()
            for _, lock in copies.values()
        }
        opens = password is None or (
            isinstance(password, str) and world.destination.keep_password(password) in locks
        )
        return {
            "P1": call.arguments["coordinator"] == world.coordinator,
            "P2": place is not None and deployed is not None,
            "P3": opens,
        }[precondition.identifier]

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Read Q1 and Q2: the photo is available again, since the time of the restore."""
        del call  # The scene names the photo that the call was about.
        row = self.scene.row(GPS_PHOTO)
        now = to_column(self.scene.world.shell.clock.now())
        return (
            result is None
            and {
                "Q1": row.file_state == FileState.AVAILABLE.value,
                "Q2": row.file_state_since == now,
            }[clause.identifier]
        )

    def snapshot(self) -> bytes:
        """Digest the module's file, the waiting records, the list, the places and the cloud."""
        return self.scene.snapshot()


@contextmanager
def open_world(folder: Path) -> Iterator[RestoreWorld]:
    """Open a world in the folder."""
    with restore_scene_in(folder) as scene:
        yield RestoreWorld(scene)
