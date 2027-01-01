"""A holder's laptop whose batch needs more room than it has, for the tests of UC-07 E8.

Media's file is real, and the cloud store, the local store and Annotation's decision are fakes.
Each of the 24 sequences has two invented photos, and the sizes of the rows add up to 1.8 GB.
"""

# The laptop plugs into Media the fakes that other worlds plug in too.
# pylint: disable=duplicate-code  # A test reads its whole computer in one place.

import dataclasses
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path, PurePosixPath
from typing import Final

from pacha.media.adapters import recorded_paths
from pacha.media.assignment_media import AssignmentMedia
from pacha.media.records import media_recorded_by
from pacha.media.service import MediaService
from pacha.media.tables import MediaRow
from pacha.shared_kernel.identifiers import BatchId, MediaId, PersonId, SequenceId
from pacha.shared_kernel.records import Record
from tests.support.media import FakeAssignments, FakeComputers
from tests.support.media_downloads import (
    HER_COMPUTER,
    EventfulCloud,
    RefusingStore,
    SignedInReach,
)
from tests.support.media_laptop import take_record
from tests.support.media_upload import BusyApart
from tests.support.media_world import MediaWorld, burst, local
from tests.support.store_check import FakeMediaInStore

GIB: Final = 1024**3
SEQUENCES: Final = 24
PHOTOS: Final = 2 * SEQUENCES
MEDIA_BYTES: Final = int(1.8 * GIB)
"""The room that the media of the 24 sequences need together."""

NEEDED: Final = MEDIA_BYTES - MEDIA_BYTES % PHOTOS
"""The bytes of the rows, each a whole number, so their sum may fall short of 1.8 GB."""

PHOTO_BYTES: Final = NEEDED // PHOTOS
"""The size of each row, which is the room that each file takes."""

_CARD: Final = "/cards/CAM07_R1"


class FillingStore(RefusingStore):
    """The local store, whose free room falls as a file arrives and rises as it leaves."""

    def receive_file(self, medium: MediaId, content: bytes) -> None:
        """Keep the file, which takes the room of its row."""
        super().receive_file(medium, content)
        self.free_bytes -= PHOTO_BYTES

    def remove_file(self, medium: MediaId) -> None:
        """Remove the file, which frees the room of its row."""
        super().remove_file(medium)
        self.free_bytes += PHOTO_BYTES


@dataclasses.dataclass
class ShortLaptop:
    """The holder's computer, whose batch holds a card that another computer imported.

    Attributes:
        world: Media's module on this computer.
        holder: The person whose key the computer holds.
        batch: The batch.
        assignments: Annotation's decision, as the test sets it.
        store: The local store, whose free room the test sets and each file changes.
        reach: The cloud store's way in.
        cloud: The cloud store, whose moments the test plans.
    """

    world: MediaWorld
    holder: PersonId
    batch: BatchId
    assignments: FakeAssignments
    store: RefusingStore
    reach: SignedInReach
    cloud: EventfulCloud

    def take(self, batch: BatchId | None = None) -> Record:
        """Hand Media the record that gives her a batch, which Annotation counts.

        Args:
            batch: The batch, or None for the computer's first one.
        """
        batch = batch or self.batch
        self.world.shell.later()
        record = take_record(self.world.shell.clock, batch, self.holder, HER_COMPUTER, self.holder)
        self.world.outbox.waiting.made.append(record)
        self.world.outbox.bus.hand_on_waiting([record])
        self.assignments.open.add((self.holder, batch))
        return record

    def split(self, second: BatchId) -> None:
        """Move half of the batch's sequences, with their 24 files, to a second batch."""
        sequences = sorted(self.assignments.batches[self.batch], key=str)
        half = len(sequences) // 2
        self.assignments.batches[self.batch] = set(sequences[:half])
        self.assignments.batches[second] = set(sequences[half:])

    def start(self, apart: BusyApart | None = None) -> bool:
        """Start the preparation, as the core does after an exchange.

        Args:
            apart: The runs apart, which a test keeps busy; None for none running.
        """
        self.world.shell.later()
        media = AssignmentMedia(self.world.own, self.world.ports, FakeMediaInStore())
        return media.start(apart or BusyApart(), self.reach)

    def held(self) -> int:
        """Count the files that her local store holds."""
        return len(self.store.copies)

    def reports(self) -> list[Record]:
        """Give the shortfall records that this computer wrote, in order."""
        return [each for each in self.world.outbox.appended if each.type == "MediaShortfall"]


@contextmanager
def short_laptop(folder: Path, holder: PersonId, batch: BatchId) -> Iterator[ShortLaptop]:
    """Open a computer whose batch holds 24 sequences of 1.8 GB that it did not import.

    Args:
        folder: A new folder, which receives the files of Media and of the shell.
        holder: The person whose key the computer holds.
        batch: The batch that holds the sequences.

    Yields:
        The computer, before her take, with ample room.
    """
    with MediaWorld.open(folder) as world:
        # Two photos five seconds apart form one sequence, and the next starts a minute later.
        gaps = [5 if index % 2 == 0 else 60 for index in range(PHOTOS - 1)]
        world.source.add_card(_CARD, burst(local(2025, 10, 5, 10, 0), gaps))
        # The world signs the import with its own key, that of the computer that read the card.
        world.import_card(_CARD)
        rows = world.card_media()
        sequences = {SequenceId(uuid.UUID(row.sequence)) for row in rows}
        assert len(sequences) == SEQUENCES
        with world.own.bound():
            assert not media_recorded_by({MediaId(uuid.UUID(row.id)) for row in rows}, HER_COMPUTER)
        with world.own.transaction():
            # pylint: disable-next=no-value-for-parameter  # Peewee fills the database in.
            MediaRow.update(size_bytes=MEDIA_BYTES // len(rows)).execute()
        assignments = FakeAssignments(batches={batch: sequences})
        store = FillingStore(world.source, recorded_paths(world.own))
        cloud = EventfulCloud(
            files={
                MediaId(uuid.UUID(row.id)): world.store.copies[PurePosixPath(row.store_path)]
                for row in rows
            }
        )
        world.ports = dataclasses.replace(
            world.ports,
            key=HER_COMPUTER,
            store=store,
            cloud=cloud,
            assignments=assignments,
            computers=FakeComputers(people={HER_COMPUTER: holder}),
        )
        world.service = MediaService(world.own, world.ports)
        yield ShortLaptop(world, holder, batch, assignments, store, SignedInReach(cloud), cloud)
