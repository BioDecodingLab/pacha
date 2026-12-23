"""The laptop of an annotator, for the flows where a file must leave it at an update.

UC-02 E14 ends on the laptop: the erased files that the annotator's take brought leave it at its
next update (D-956). Another computer imported the card, so this module opens a second world of
Media, with a key of its own. The laptop receives Media's records as the cloud store hands them,
holds the copies that its holder's take brought, and runs the preparation that the core runs
after records arrive (UC-01 main.4). It changes nothing of the first world. ``take_record`` also
serves the tests of Media that hand a take to a world of their own.
"""

import dataclasses
import uuid
from contextlib import ExitStack
from pathlib import Path, PurePosixPath
from typing import Final, Self

from pacha.media.assignment_media import AssignmentMedia
from pacha.media.reactions import TAKE
from pacha.media.service import MediaService
from pacha.shared_kernel.identifiers import BatchId, ComputerKeyId, MediaId, PersonId, SequenceId
from pacha.shared_kernel.records import Record, make_record
from pacha.shared_kernel.services import TrustedClock
from tests.support.media import FakeAssignments
from tests.support.media_world import MediaWorld
from tests.support.store_check import FakeMediaInStore

LAPTOP_KEY: Final = ComputerKeyId("a" * 64)
"""The key of the laptop, which no record of the card's import carries."""


def take_record(
    clock: TrustedClock,
    batch: BatchId,
    holder: PersonId,
    key: ComputerKeyId,
    signer: PersonId | None = None,
) -> Record:
    """Make the record that gives a person a batch, as Annotation writes it (UC-01 main.3).

    Args:
        clock: The trusted clock, whose time orders two records.
        batch: The batch.
        holder: The person who holds it.
        key: The key of the computer that signs the record.
        signer: Who gives the batch: the holder herself when None, or a coordinator (UC-07 main.4).

    Returns:
        The record.
    """
    author = signer or holder
    return make_record(
        clock,
        record_type=TAKE,
        version=1,
        author=author,
        key=key,
        body={"batch": str(batch), "holder": str(holder), "assigned_by": str(author)},
    )


@dataclasses.dataclass
class Laptop:
    """A second world of Media: an annotator's laptop, with its own store and cloud store.

    Attributes:
        world: Media's world of the laptop, whose key differs from the importing computer's.
        assignments: Annotation's decision on the take, which the test arranges.
    """

    world: MediaWorld
    assignments: FakeAssignments

    @classmethod
    def open(cls, folder: Path, stack: ExitStack) -> Self:
        """Open the laptop's world in a folder of its own.

        Args:
            folder: The scenario's folder, which holds the other computers beside the laptop.
            stack: Closes the world at the scenario's end.

        Returns:
            The laptop, which holds no record yet.
        """
        world = stack.enter_context(MediaWorld.open(folder / "laptop", key=LAPTOP_KEY))
        assignments = FakeAssignments()
        world.ports = dataclasses.replace(world.ports, assignments=assignments)
        world.service = MediaService(world.own, world.ports)
        return cls(world, assignments)

    def receive(self, records: list[Record]) -> None:
        """Hand the laptop the records that the importing computer wrote, in the order written.

        Args:
            records: The records, as the cloud store hands them to every computer.
        """
        self.world.outbox.bus.hand_on_waiting(records)

    def take(
        self,
        holder: PersonId,
        batch: BatchId,
        sequences: set[SequenceId],
        files: dict[MediaId, bytes],
    ) -> None:
        """Let the holder take a batch here, and bring her media from the cloud store.

        Args:
            holder: The annotator, whose take Annotation counts.
            batch: The batch that she takes.
            sequences: The sequences that it holds.
            files: The cloud store's file of each medium of the card.
        """
        record = take_record(self.world.shell.clock, batch, holder, LAPTOP_KEY)
        self.world.outbox.bus.hand_on_waiting([record])
        self.assignments.batches[batch] = sequences
        self.assignments.open.add((holder, batch))
        self.world.cloud.files.update(files)
        self.update()

    def update(self) -> None:
        """Run the preparation that the core runs after records arrive (UC-01 main.4, D-956)."""
        AssignmentMedia(self.world.own, self.world.ports, FakeMediaInStore()).prepare()

    def holds(self) -> frozenset[MediaId]:
        """Name the media of the card whose copy the laptop's store holds."""
        return frozenset(
            MediaId(uuid.UUID(row.id))
            for row in self.world.card_media()
            if self.world.store.holds(MediaId(uuid.UUID(row.id)))
        )


def card_files_of(world: MediaWorld) -> dict[MediaId, bytes]:
    """Read the file of each medium that the importing computer's store holds.

    Args:
        world: Media's world of the importing computer.

    Returns:
        The bytes of each medium, which the cloud store gives every other computer.
    """
    return {
        MediaId(uuid.UUID(row.id)): world.store.copies[PurePosixPath(row.store_path)]
        for row in world.card_media()
    }
