"""The scene that the contract bindings of the backup commands share (UC-15).

A coordinator imports one invented card of three photos, the last with GPS, then records a
backup place and gives the coordinators' backup password, each through its own command, so the
rows follow from the records as on any computer (D-1056).
"""

import dataclasses
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Final

from pacha.media.tables import BackupPlaceRow, VerifiedCopyRow
from pacha.shared_kernel.dtos import BackupRequest, NewBackupPlace
from pacha.shared_kernel.enumerations import BackupPlaceKind
from pacha.shared_kernel.identifiers import BackupPlaceId, CardId
from tests.support.media_world import MediaWorld, burst, jpeg, local

CARD: Final = "/cards/CAM03_R4"
LOCATION: Final = "/backups/disk-a"
NAME: Final = "Disco A"
PASSWORD: Final = "a long invented phrase"  # noqa: S105  # An invented password, no secret.


@dataclasses.dataclass
class BackupScene:
    """One imported card, and a place and a password when a binding asks for them.

    Attributes:
        world: Media in a folder of its own.
    """

    world: MediaWorld

    def import_card(self) -> None:
        """Import the card: two photos without GPS and one with it."""
        files = burst(local(2025, 10, 5, 10, 0), [2])
        files["DCIM/100MEDIA/IMG_0003.JPG"] = jpeg(local(2025, 10, 5, 10, 1), gps=True)
        self.world.source.add_card(CARD, files)
        self.world.import_card(CARD)

    def new_place(self, name: str = NAME) -> NewBackupPlace:
        """Give a disk kept by the coordinator who opened PACHA."""
        return NewBackupPlace(
            name=name, kind=BackupPlaceKind.DISK, location=LOCATION, keeper=self.world.coordinator
        )

    def place(self, name: str = NAME) -> BackupPlaceId:
        """Record a place and give its identifier."""
        self.world.service.create_backup_place(self.world.coordinator, self.new_place(name))
        with self.world.own.bound():
            row = BackupPlaceRow.get(BackupPlaceRow.name == name)
        return BackupPlaceId(uuid.UUID(row.id))

    def password(self) -> None:
        """Give the coordinators' backup password."""
        self.world.service.set_backup_password(self.world.coordinator, PASSWORD, PASSWORD)

    def card(self) -> CardId:
        """Give the identifier of the imported card."""
        return CardId(uuid.UUID(self.world.cards()[0].id))

    def request(self, place: BackupPlaceId, **changes: object) -> BackupRequest:
        """Ask to back up the card onto the place, with fields to change."""
        fields: dict[str, object] = {
            "deployments": frozenset(),
            "cards": frozenset({self.card()}),
            "every_card_not_backed_up": False,
            "backup_place": place,
            "verify_again": False,
            "only_what_the_place_lacks": False,
        }
        fields.update(changes)
        return BackupRequest.model_validate(fields)

    def copies(self) -> list[VerifiedCopyRow]:
        """Read the verified copies."""
        with self.world.own.bound():
            return list(VerifiedCopyRow.select().order_by(VerifiedCopyRow.media))

    def snapshot(self) -> bytes:
        """Digest the module's file, the waiting records, the list and the places."""
        places = sorted((str(k), v) for k, v in self.world.destination.locations.items())
        held = sorted(
            (str(place), str(medium))
            for place, copies in self.world.destination.copies.items()
            for medium in copies
        )
        return self.world.snapshot() + repr((places, held)).encode()


@contextmanager
def scene_in(folder: Path) -> Iterator[BackupScene]:
    """Open a backup scene in a folder of its own."""
    with MediaWorld.open(folder) as world:
        yield BackupScene(world)
