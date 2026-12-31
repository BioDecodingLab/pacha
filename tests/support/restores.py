"""The scene that the tests of the restore and of a lost medium share (UC-14 V5, E13; UC-15 V5).

A coordinator imports one invented card of three photos, the last with GPS, records a disk and
the coordinators' backup password, and backs the card up, each through its own command (D-1056).
A test may first import a second card, into a second deployment or into the same one. A test then
damages a medium as another command would: it appends the medium's record with a new state, so the
rows follow from the records as on any computer.
"""

import dataclasses
import datetime as dt
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from pydantic import JsonValue

from pacha.media import records, restore_rows
from pacha.media.domain import Card
from pacha.media.tables import CardMediumRow, MediaRow, SequenceRow
from pacha.shared_kernel.dtos import BackupRequest, FilePlacement, RestoreRequest
from pacha.shared_kernel.enumerations import FileState
from pacha.shared_kernel.file_standing import GONE, NamedAct
from pacha.shared_kernel.files import to_column
from pacha.shared_kernel.identifiers import BackupPlaceId, CardId, DeploymentId, MediaId
from pacha.shared_kernel.values import Interval
from tests.contract_bindings.media.backups import BackupScene
from tests.support.media_world import KEY, MediaWorld, burst, deployment_view, local

GPS_PHOTO = "IMG_0003.JPG"
"""The card's photo with GPS, whose original the backup locks (D-861)."""

SECOND_CARD = "/cards/CAM04_R1"
"""A second invented card of two photos without GPS, for a second deployment or for the first."""

SECOND_DEPLOYMENT = DeploymentId(uuid.UUID(int=64))
"""The second card's deployment, an invented one."""

SECOND_PHOTOS = ("IMG_0101.JPG", "IMG_0102.JPG")
"""The second card's photos, whose names sort after the first card's."""


@dataclasses.dataclass
class RestoreScene:
    """One imported card, backed up on one disk unless a test asks for no backup.

    Attributes:
        backups: The scene of the backup commands.
        place: The disk, once the card is backed up.
    """

    backups: BackupScene
    place: BackupPlaceId | None = None

    @property
    def world(self) -> MediaWorld:
        """Give Media's world."""
        return self.backups.world

    def know_second_deployment(self) -> None:
        """Show the second deployment in the view of deployments, with or without media."""
        self.world.reads.deployments[SECOND_DEPLOYMENT] = deployment_view().model_copy(
            update={"code": "CAM04"}
        )

    def import_second_card(self, deployment: DeploymentId = SECOND_DEPLOYMENT) -> None:
        """Import the second card, before the backup.

        Args:
            deployment: The deployment of its files, the second one unless a test names the first.
        """
        first = local(2025, 10, 6, 9, 0)
        files = {
            f"DCIM/100MEDIA/{name}": content
            for name, content in zip(SECOND_PHOTOS, burst(first, [2]).values(), strict=True)
        }
        self.world.source.add_card(SECOND_CARD, files)
        self.know_second_deployment()
        placements = tuple(FilePlacement(file=file, deployment=deployment) for file in files)
        self.world.import_card(SECOND_CARD, file_placements=placements)
        self.world.shell.later()

    def back_up(self) -> BackupPlaceId:
        """Record the disk and the password, then back every card up onto the disk."""
        self.place = self.backups.place()
        self.backups.password()
        self.back_up_onto(self.place)
        return self.place

    def back_up_onto(self, place: BackupPlaceId) -> None:
        """Back every card up onto a place already recorded, under the password in force."""
        self.world.service.back_up_media(self.world.coordinator, self._every_card(place))

    def damage_copy(self, *file_names: str) -> None:
        """Spoil the copy of each file on the disk, then check every copy on the disk again once.

        The spoiled copies then count no more, while the disk stays in use (UC-14 E13; MB14). One
        check serves all the files, since a second run would copy a file whose copy stopped
        counting again.
        """
        assert self.place is not None, "back the card up first"
        for file_name in file_names:
            self.world.destination.copies[self.place][self.medium(file_name)] = b"damaged on disk"
        self.world.service.back_up_media(
            self.world.coordinator, self._every_card(self.place, verify_again=True)
        )
        self.world.shell.later()

    def know_empty_card(self, label: str) -> Card:
        """Record a card that holds no media, such as a deployment's second card before its import.

        Args:
            label: The card's folder name.

        Returns:
            The card, in the first deployment.
        """
        start = dt.datetime(2025, 5, 1, tzinfo=dt.UTC)
        card = Card.create(
            label, None, self.deployment(), None, period=Interval(start, start + dt.timedelta(30))
        )
        self.append("Card", records.body_of(card))
        return card

    def medium(self, file_name: str) -> MediaId:
        """Give the identifier of the medium of a card file."""
        rows = {row.file_name: row.id for row in self.world.card_media()}
        return MediaId(uuid.UUID(rows[file_name]))

    def deployment(self) -> DeploymentId:
        """Give the deployment of the first card."""
        return DeploymentId(uuid.UUID(self.world.card_media()[0].deployment))

    def _every_card(self, place: BackupPlaceId, **changes: object) -> BackupRequest:
        """Ask to back up every imported card onto the place."""
        cards = frozenset(CardId(uuid.UUID(row.id)) for row in self.world.cards())
        return self.backups.request(place, cards=cards, **changes)

    def set_state(
        self,
        file_name: str,
        state: FileState,
        reason: str | None = None,
        *,
        since: str | None = None,
    ) -> None:
        """Append a medium's record with a state, as the command that gave it would.

        Args:
            file_name: The medium's file name on the card.
            state: The state of its file.
            reason: The reason of the state.
            since: When the file took the state, or None for the clock's present time. A copy of
                an earlier state, as a clock correction writes it, gives that state's time.
        """
        with self.world.own.bound():
            found = restore_rows.find_medium(self.medium(file_name))
        assert found is not None, f"{file_name} has no medium"
        now = self.world.shell.clock.now()
        changes: records.Body = {
            "file_state": state.value,
            "file_state_reason": reason,
            "file_state_since": since or str(to_column(now)),
        }
        if since is None:
            changes |= restore_keys(found, state, now)
        self.append("CardMedium", records.medium_body(*found, changes))

    def append(self, record_type: str, body: dict[str, JsonValue]) -> None:
        """Append a record as another command, or another computer, would write it."""
        writer = records.RecordWriter(self.world.outbox, self.world.shell.clock, KEY)
        writer.append_bodies(self.world.coordinator, (record_type, body))
        self.world.shell.later()

    def row(self, file_name: str) -> MediaRow:
        """Read the row of the table «media» of a card file."""
        with self.world.own.bound():
            return MediaRow.get(MediaRow.id == str(self.medium(file_name)))

    def sequence_of(self, file_name: str) -> SequenceRow:
        """Read the row of the sequence that holds a card file."""
        with self.world.own.bound():
            medium = CardMediumRow.get(CardMediumRow.id == str(self.medium(file_name)))
            return SequenceRow.get(SequenceRow.id == medium.sequence)

    def request(self, *, whole: bool = False, named: bool = True) -> RestoreRequest:
        """Ask to restore the card's deployment, or everything, from the disk or any place."""
        return RestoreRequest(
            backup=self.place if named else None,
            deployment=None if whole else self.deployment(),
        )

    def snapshot(self) -> bytes:
        """Digest the module's file, the waiting records, the list, the places and the cloud."""
        restored = sorted(
            (str(medium), folder.value, content)
            for (medium, folder), content in self.world.cloud.restored.items()
        )
        return self.backups.snapshot() + repr(restored).encode()


def restore_keys(
    found: tuple[CardMediumRow, MediaRow], state: FileState, since: dt.datetime
) -> dict[str, JsonValue]:
    """Give the keys by which a coordinator's restore from «Papelera» names itself.

    Args:
        found: The medium's rows.
        state: The state that the act gives its file.
        since: The time of the act.

    Returns:
        The three keys when the act takes the file out of «Papelera», which no other act does
        (GF9 in docs/design/media.md), and nothing for any other change.
    """
    medium, row = found
    if FileState(row.file_state) is not FileState.IN_THE_RECYCLE_BIN or state in GONE:
        return {}
    return records.act_keys(medium, NamedAct.RESTORED_FROM_BIN, since)


@contextmanager
def restore_scene_in(folder: Path) -> Iterator[RestoreScene]:
    """Open a scene whose card is imported, in a folder of its own."""
    with MediaWorld.open(folder) as world:
        scene = RestoreScene(BackupScene(world))
        scene.backups.import_card()
        world.shell.later()
        yield scene
