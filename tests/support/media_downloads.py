"""An annotator's laptop whose downloads the core starts, for the tests of UC-50 V1, V3 and V5.

Media's file and the shell's list are real, and the cloud store, the local store and Annotation's
decision are fakes, so a test changes what it needs while a file travels. The work apart runs at
once on the test's thread. Every card, person and batch is invented.
"""

import dataclasses
import errno
import uuid
from collections.abc import Callable, Collection, Iterator
from contextlib import contextmanager
from pathlib import Path, PurePosixPath
from typing import Final

from pacha.desktop_shell.domain import BackgroundTask
from pacha.media.adapters import recorded_paths
from pacha.media.assignment_media import AssignmentMedia
from pacha.media.ports import CloudStore
from pacha.media.service import MediaService
from pacha.media.tables import CardMediumRow
from pacha.shared_kernel.enumerations import PersonStatus, TaskKind, TaskState
from pacha.shared_kernel.identifiers import BatchId, ComputerKeyId, MediaId, PersonId, SequenceId
from pacha.shared_kernel.records import Record, Verdict
from tests.support.backup_places import FakeMediaCloud
from tests.support.bus import arrival
from tests.support.media import FakeAssignments, FakeComputers, FakeMediaStore
from tests.support.media_laptop import take_record
from tests.support.media_upload import BusyApart
from tests.support.media_world import KEY, MediaWorld, burst, local
from tests.support.store_check import FakeMediaInStore

ANNOTATOR: Final = PersonId(uuid.UUID(int=7101))
BATCH: Final = BatchId(uuid.UUID(int=7102))
SECOND_BATCH: Final = BatchId(uuid.UUID(int=7103))
THIRD_BATCH: Final = BatchId(uuid.UUID(int=7105))
COORDINATOR: Final = PersonId(uuid.UUID(int=7104))
HER_COMPUTER: Final = ComputerKeyId("d" * 64)
OFFICE_COMPUTER: Final = ComputerKeyId("b" * 64)
CARD: Final = "/cards/CAM03_R4"
PHOTOS: Final = 3
"""The photos of the card, which form one sequence."""


@dataclasses.dataclass
class EventfulCloud(FakeMediaCloud):
    """The cloud store, where something may happen while a file travels.

    Attributes:
        meanwhile: What happens as each file arrives, by how many files were fetched before it.
    """

    meanwhile: dict[int, Callable[[], None]] = dataclasses.field(default_factory=dict)

    def fetch(self, medium: MediaId) -> bytes:
        """Give the medium's file, after what the test planned for this moment."""
        self.meanwhile.pop(len(self.fetched), lambda: None)()
        return super().fetch(medium)


class RefusingStore(FakeMediaStore):
    """The local store, whose disk may refuse a file or stop answering.

    Attributes:
        refused: The media whose files the disk refuses to write or to remove.
        faults: How many of the next questions about its free space the disk fails to answer.
    """

    refused: frozenset[MediaId] = frozenset()
    faults: int = 0

    def free_space(self) -> int:
        """Give the free bytes, or fail as a disk that was pulled out does."""
        if self.faults:
            self.faults -= 1
            raise OSError(errno.EIO, "the disk does not answer")
        return super().free_space()

    def receive_file(self, medium: MediaId, content: bytes) -> None:
        """Keep the file, unless the disk refuses it."""
        self._refuse(medium)
        super().receive_file(medium, content)

    def remove_file(self, medium: MediaId) -> None:
        """Remove the file, unless another program holds it open, as Windows refuses then."""
        self._refuse(medium)
        super().remove_file(medium)

    def _refuse(self, medium: MediaId) -> None:
        if medium in self.refused:
            raise PermissionError(errno.EACCES, "the disk refuses the file")


@dataclasses.dataclass
class SignedInReach:
    """Gives the cloud store, or refuses before a sign-in as the core's own store does.

    Attributes:
        cloud: The cloud store.
        signed_in: Whether this computer reaches it.
        asked: The media of each request.
    """

    cloud: CloudStore
    signed_in: bool = True
    asked: list[set[MediaId]] = dataclasses.field(default_factory=list)

    def cloud_for(self, media: Collection[MediaId]) -> CloudStore:
        """Give the store and note which media it must know."""
        if not self.signed_in:
            message = "no store is signed in"
            raise ConnectionError(message)
        self.asked.append(set(media))
        return self.cloud


@dataclasses.dataclass
class HerLaptop:
    """An annotator's computer, whose batch holds a card that another computer imported."""

    world: MediaWorld
    assignments: FakeAssignments
    computers: FakeComputers
    store: RefusingStore
    cloud: EventfulCloud
    reach: SignedInReach
    apart: BusyApart = dataclasses.field(default_factory=BusyApart)

    def take(
        self,
        batch: BatchId = BATCH,
        *,
        signed_by: tuple[PersonId, ComputerKeyId] = (ANNOTATOR, HER_COMPUTER),
    ) -> None:
        """Hand Media the record that gives her a batch, which Annotation counts.

        Args:
            batch: The batch.
            signed_by: Who gave it and on which computer: she herself, or a coordinator.
        """
        # Two records of one instant have no order, so the trusted time moves between them.
        self.world.shell.later()
        signer, key = signed_by
        record = take_record(self.world.shell.clock, batch, ANNOTATOR, key, signer)
        self.world.outbox.waiting.made.append(record)
        self.world.outbox.bus.hand_on_waiting([record])
        self.assignments.open.add((ANNOTATOR, batch))

    def add_batch(self, batch: BatchId = SECOND_BATCH, photos: int = 2) -> None:
        """Put the photos of another card, imported elsewhere too, into a batch of their own."""
        world = self.world
        earlier = {row.sequence for row in world.card_media()}
        card = f"/cards/CAM{batch.int}_R1"
        world.source.add_card(card, burst(local(2025, 10, 6, 10, 0), [5] * (photos - 1)))
        importing = dataclasses.replace(world.ports, key=KEY, store=world.store)
        MediaService(world.own, importing).import_card(world.coordinator, world.confirmation(card))
        rows = [row for row in world.card_media() if row.sequence not in earlier]
        self.cloud.files.update(_files_of(world, rows))
        self.assignments.batches[batch] = _sequences_of(rows)

    def drop_the_store(self) -> None:
        """Make the cloud store fall silent."""
        self.cloud.answers = False

    def start(self) -> bool:
        """Start the preparation, as the core does after an exchange, a minute later."""
        self.world.shell.later()
        media = AssignmentMedia(self.world.own, self.world.ports, FakeMediaInStore())
        return media.start(self.apart, self.reach)

    def held(self) -> int:
        """Count the files that her local store holds."""
        return len(self.store.copies)

    def tasks(self) -> list[BackgroundTask]:
        """Give the downloads that her background work lists, in the order they started."""
        listed = [task for task in self.world.tasks() if task.kind is TaskKind.DOWNLOAD]
        return sorted(listed, key=lambda task: task.started_at)

    def states(self) -> list[TaskState]:
        """Give the state of each listed download."""
        return [task.state for task in self.tasks()]

    def cancel(self) -> None:
        """Cancel the download that runs, as she does in «Follow background work»."""
        (task,) = (task for task in self.tasks() if task.state is TaskState.RUNNING)
        self.world.shell.service.cancel_task(ANNOTATOR, task.task)

    def start_again(self, verdict: Verdict | None = Verdict.COUNTS) -> None:
        """Start each cancelled download again (UC-50 V5.1).

        Args:
            verdict: The verdict that the act's record arrives with, or None while it waits.
        """
        cancelled = [task for task in self.tasks() if task.state is TaskState.CANCELLED]
        for task in cancelled:
            self.world.service.restart_photo_transfer(ANNOTATOR, task.task)
            if verdict is not None:
                arrived = self.world.outbox.waiting.history.arrivals
                self.arrive(self.world.outbox.appended[-1], len(arrived) + 1, verdict)

    def press_start_again(self) -> Record:
        """Start her only download again, and give the act's record, which still waits."""
        (task,) = self.tasks()
        self.world.service.restart_photo_transfer(ANNOTATOR, task.task)
        return self.world.outbox.appended[-1]

    def arrive(self, record: Record, minute: int, verdict: Verdict = Verdict.COUNTS) -> None:
        """Make a record arrive, and let Media catch up."""
        self.world.outbox.waiting.history.land(arrival(record, minute, verdict))
        self.world.outbox.bus.catch_up()

    def replay(self) -> None:
        """Make another person's take arrive before every record, so Media replays all (D-694)."""
        late = take_record(self.world.shell.clock, BATCH, COORDINATOR, OFFICE_COMPUTER)
        self.arrive(late, 0)

    def photos_of(self, batch: BatchId) -> set[MediaId]:
        """Give the photos of a batch's sequences."""
        sequences = {str(sequence) for sequence in self.assignments.batches[batch]}
        rows = self.world.card_media()
        return {MediaId(uuid.UUID(row.id)) for row in rows if row.sequence in sequences}

    def progress(self) -> tuple[TaskState, int, int | None]:
        """Give the state of her only download, and how many photos of how many it shows."""
        (task,) = self.tasks()
        return task.state, task.progress.units_done, task.progress.units_total

    def lose_access(self) -> None:
        """Make her inactive, as a coordinator's record does once it arrives (UC-36)."""
        self.computers.statuses[ANNOTATOR] = PersonStatus.INACTIVE

    def failed(self) -> BackgroundTask:
        """Give the only download that failed."""
        (task,) = (task for task in self.tasks() if task.state is TaskState.FAILED)
        return task

    def questions_of_a_start(self) -> int:
        """Count the statements that a start puts to Media's file."""
        asked: list[str] = []
        with self.world.own.transaction() as connection:
            connection.set_trace_callback(asked.append)
        asked.clear()
        self.start()
        connection.set_trace_callback(None)
        return len(asked)


def _files_of(world: MediaWorld, rows: list[CardMediumRow]) -> dict[MediaId, bytes]:
    """Give the file of each medium, as the computer that read the card uploaded it."""
    return {
        MediaId(uuid.UUID(row.id)): world.store.copies[PurePosixPath(row.store_path)]
        for row in rows
    }


def _sequences_of(rows: list[CardMediumRow]) -> set[SequenceId]:
    return {SequenceId(uuid.UUID(row.sequence)) for row in rows}


@contextmanager
def her_laptop(folder: Path) -> Iterator[HerLaptop]:
    """Open an annotator's laptop whose batch holds the three photos of an invented card.

    Args:
        folder: A new folder, which receives the files of Media and of the shell.

    Yields:
        The laptop, before her take.
    """
    with MediaWorld.open(folder) as world:
        world.source.add_card(CARD, burst(local(2025, 10, 5, 10, 0), [5, 5]))
        # The world signs the import with its own key, that of the computer that read the card.
        world.import_card(CARD)
        rows = world.card_media()
        assert len(rows) == PHOTOS
        assignments = FakeAssignments(batches={BATCH: _sequences_of(rows)})
        computers = FakeComputers(people={HER_COMPUTER: ANNOTATOR, OFFICE_COMPUTER: COORDINATOR})
        store = RefusingStore(world.source, recorded_paths(world.own))
        cloud = EventfulCloud(files=_files_of(world, rows))
        world.ports = dataclasses.replace(
            world.ports,
            key=HER_COMPUTER,
            store=store,
            cloud=cloud,
            assignments=assignments,
            computers=computers,
        )
        world.service = MediaService(world.own, world.ports)
        yield HerLaptop(world, assignments, computers, store, cloud, SignedInReach(cloud))
