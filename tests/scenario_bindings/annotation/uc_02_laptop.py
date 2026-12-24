"""The media on Nora's laptop, for the flows of UC-02 in which photos arrive, wait or leave.

Media's real service reads the takes and the assignments through Annotation's own read-only
views, so the flows that cross the two modules prove that Media acts on what Annotation says
(D-1057). Only the disk and the cloud store are fakes.
"""

import dataclasses
import uuid
from collections.abc import Sequence
from contextlib import ExitStack
from pathlib import Path, PurePosixPath
from typing import Final

from pacha.media.adapters import ADAPTERS, recorded_paths
from pacha.media.assignment_media import AssignmentMedia
from pacha.media.service import MediaService
from pacha.media.tables import MediaRow
from pacha.shared_kernel.dtos import MediaWait
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    BatchId,
    ComputerKeyId,
    MediaId,
    PersonId,
    SequenceId,
)
from pacha.shared_kernel.views import AssignmentView, BatchView, OwnerFile
from tests.support.media import FakeComputers, FakeMediaStore
from tests.support.media_downloads import EventfulCloud
from tests.support.media_laptop import take_record
from tests.support.media_world import MediaWorld, burst, local
from tests.support.store_check import FakeMediaInStore

_HER_COMPUTER: Final = ComputerKeyId("d" * 64)
_CARD: Final = "/cards/CAM07_R1"
# Photos further apart than the grouping interval form a sequence each (D-260).
_APART: Final = 100


class _Store(FakeMediaStore):
    """A disk whose free room falls by the declared size of each file that arrives."""

    sizes: dict[MediaId, int]

    def receive_file(self, medium: MediaId, content: bytes) -> None:
        super().receive_file(medium, content)
        self.free_bytes -= self.sizes.get(medium, 0)


class LaptopMedia:
    """Nora's laptop: a card's photos, one in each sequence, in the cloud store and not yet here."""

    def __init__(self, stack: ExitStack, folder: Path, *, photos: int = 1) -> None:
        """Import a card on the organisation's computer, whose photos then lie in the cloud.

        Args:
            stack: Closes the laptop's files when the scenario ends.
            folder: A folder of the scenario's own.
            photos: How many photos the card holds, each a sequence of its own.
        """
        self.world = stack.enter_context(MediaWorld.open(folder / "laptop"))
        card = burst(local(2025, 10, 5, 10, 0), [_APART] * (photos - 1))
        self.world.source.add_card(_CARD, card)
        self.world.import_card(_CARD)
        rows = sorted(self.world.card_media(), key=lambda row: str(row.store_path))
        self.sequences = tuple(SequenceId(uuid.UUID(row.sequence)) for row in rows)
        self.media = {
            SequenceId(uuid.UUID(row.sequence)): MediaId(uuid.UUID(row.id)) for row in rows
        }
        files = {
            self.media[SequenceId(uuid.UUID(row.sequence))]: self.world.store.copies[
                PurePosixPath(row.store_path)
            ]
            for row in rows
        }
        self.cloud = EventfulCloud(files=files)
        self.store = _Store(self.world.source, recorded_paths(self.world.own))
        self.store.sizes = {}
        self.holder: PersonId | None = None

    def wire(self, annotation_folder: Path, holder: PersonId) -> None:
        """Make this the holder's laptop, which reads Annotation's file through its views.

        Args:
            annotation_folder: The folder of Annotation's file.
            holder: The annotator who signed in on the laptop.
        """
        owner = OwnerFile.of(annotation_folder, Module.ANNOTATION)
        self.holder = holder
        self.world.ports = dataclasses.replace(
            self.world.ports,
            key=_HER_COMPUTER,
            store=self.store,
            cloud=self.cloud,
            assignments=ADAPTERS.assignments(AssignmentView(owner), BatchView(owner)),
            computers=FakeComputers(people={_HER_COMPUTER: holder}),
        )

    def weigh(self, sizes: Sequence[int]) -> None:
        """Give each photo the size that the scenario states, in the order Media brings them.

        Media brings the photos of one take in the order of their identifiers, so the first sizes
        are those of the photos that arrive first.

        Args:
            sizes: The bytes of each photo, in the order they arrive.
        """
        with self.world.own.bound():
            for medium, size in zip(sorted(self.media.values(), key=str), sizes, strict=True):
                MediaRow.update(size_bytes=size).where(MediaRow.id == str(medium)).execute()
                self.store.sizes[medium] = size

    def take(self, batch: BatchId) -> None:
        """Note on the laptop that the holder took a batch here, whose media Media then brings.

        Args:
            batch: The batch.
        """
        assert self.holder is not None, "the laptop is wired before a take"
        self.world.shell.later()
        record = take_record(self.world.shell.clock, batch, self.holder, _HER_COMPUTER, self.holder)
        self.world.outbox.waiting.made.append(record)
        self.world.outbox.bus.hand_on_waiting([record])

    def update(self) -> None:
        """Remove the files that no open assignment needs, then bring the missing ones."""
        self.world.shell.later()
        AssignmentMedia(self.world.own, self.world.ports, FakeMediaInStore()).prepare()

    def holds(self, sequence: SequenceId) -> bool:
        """Tell whether the laptop holds the photo of a sequence."""
        return self.media[sequence] in self.store.held_among([self.media[sequence]])

    def wait(self, assignment: AssignmentId) -> MediaWait:
        """Ask Media which photos of an assignment the laptop still lacks (UC-02 E11.1).

        Args:
            assignment: The holder's assignment.

        Returns:
            The sequences waiting and the room they need.
        """
        assert self.holder is not None, "the laptop is wired before a question"
        return MediaService(self.world.own, self.world.ports).get_media_wait(
            self.holder, assignment
        )
