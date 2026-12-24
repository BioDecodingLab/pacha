"""Media on the laptop of an Annotation world, for the flows that cross the two modules.

UC-02 E1 and E14 and UC-16 E1 start where a person opens a sequence, in Annotation, go on in Media,
which reads the files and writes the records of a repair or a withdrawal, and end in the Desktop
shell, which tells the coordinators (D-1056). A world of Annotation reads Media through a fake
view, so this module opens Media's real world beside it, with the same identifiers for the
sequences and the media of its first batch. ``carry`` then hands each record that Media wrote to
Annotation's bus and to the shell of a coordinator's computer, in the order written, as the cloud
store would (D-1057, D-370). E14 also opens the annotator's laptop, a second world of Media in
tests/support/media_laptop.py, which receives the same records.
"""

import dataclasses
import datetime as dt
import uuid
from contextlib import ExitStack
from pathlib import Path, PurePosixPath
from typing import Final, Self

from pacha.annotation.local_work import LocalWorkTables
from pacha.desktop_shell.subscriber import DesktopShellSubscriber
from pacha.local_api.kept_work import AnnotationKeptWork
from pacha.media import records
from pacha.media.service import MediaService
from pacha.shared_kernel.bus import RecordBus
from pacha.shared_kernel.dtos import Notice
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import BatchId, MediaId, PersonId, SequenceId
from pacha.shared_kernel.records import Record
from pacha.shared_kernel.views import AssignmentView, OwnerFile
from tests.contract_bindings.media.backups import CARD, PASSWORD, BackupScene
from tests.support.annotation import PartitionWorld
from tests.support.bus import History, Waiting, arrival
from tests.support.desktop_shell import ShellSetup, person_named, shell_in
from tests.support.media_laptop import Laptop, card_files_of
from tests.support.media_world import MediaWorld
from tests.support.notice_audience import FakeAudience
from tests.support.restores import RestoreScene

_A_MINUTE: Final = dt.timedelta(minutes=1)
ALMA: Final = person_named("Alma")
"""The coordinator whose computer the notices reach, an invented person."""
FIRST, SECOND = "IMG_0001.JPG", "IMG_0002.JPG"
"""The two photos of the standard card's first sequence."""


@dataclasses.dataclass
# pylint: disable-next=too-many-instance-attributes  # One field per computer and fake that a flow reaches.
class MediaBeside:
    """Media's world, imported and backed up, beside an Annotation world and a coordinator's shell.

    Attributes:
        scene: Media's world with its imported card, and its backup unless the card is a custom one.
        annotation: The Annotation world that reads the records Media writes.
        coordinators: The Desktop shell of the coordinator's computer, whose file lists the notices.
        audience: Who the coordinators are and what each medium's sequence is called.
        history: The records that arrived at the coordinator's computer.
        bus: The bus of the coordinator's computer, with the shell's subscriber.
        coordinator: The coordinator whose computer the notices reach.
        carried: How many of Media's records reached the other computers already.
        minute: The minute of the last arrival at the coordinator's computer.
        laptop: The annotator's laptop, once a flow opens it (UC-02 E14).
    """

    scene: RestoreScene
    annotation: PartitionWorld
    coordinators: ShellSetup
    audience: FakeAudience
    history: History
    bus: RecordBus
    coordinator: PersonId
    carried: int = 0
    minute: int = 0
    laptop: Laptop | None = None

    @classmethod
    def open(
        cls,
        annotation: PartitionWorld,
        folder: Path,
        stack: ExitStack,
        *,
        files: dict[str, bytes] | None = None,
        coordinator: PersonId = ALMA,
    ) -> Self:
        """Open Media's world beside the Annotation world, with a card imported.

        Args:
            annotation: The Annotation world of the scenario.
            folder: The scenario's folder, which holds the other computers beside the first.
            stack: Closes what this opens, at the scenario's end.
            files: The files of a card to import, by their path in the card; the standard card of
                two photos in one sequence and a third in another, backed up on a disk, by default.
            coordinator: The coordinator whose computer the notices reach.

        Returns:
            The worlds, joined, with the records of the import handed over.
        """
        media = stack.enter_context(MediaWorld.open(folder / "media-computer"))
        scene = RestoreScene(BackupScene(media))
        if files is None:
            scene.backups.import_card()
        else:
            media.source.add_card(CARD, files)
            media.import_card(CARD)
        media.shell.later()
        if files is None:
            scene.back_up()
        (folder / "coordinators-shell").mkdir(parents=True, exist_ok=True)
        shell = stack.enter_context(shell_in(folder / "coordinators-shell"))
        audience = FakeAudience(coordinator_set=frozenset({coordinator}))
        history = History()
        bus = RecordBus(history, Waiting(history))
        bus.subscribe(DesktopShellSubscriber(shell.own, audience).subscriber)
        beside = cls(scene, annotation, shell, audience, history, bus, coordinator)
        beside._keep_the_work_in_annotation()  # The same class wires its own parts.
        beside.carry()
        return beside

    def _keep_the_work_in_annotation(self) -> None:
        """Make Media's repair acts keep and drop the work in Annotation's own tables.

        The core joins the two modules in the same way (docs/design/media.md, RP4 to RP6), and the
        Annotation world then reads the kept work back through the same tables.
        """
        tables = LocalWorkTables(self.annotation.own)
        reviews = AssignmentView(OwnerFile.of(self.annotation.folder, Module.ANNOTATION))
        world = self.media
        world.ports = dataclasses.replace(
            world.ports, local_work=AnnotationKeptWork(tables, reviews)
        )
        world.service = MediaService(world.own, world.ports)
        self.annotation.service = self.annotation.wired(self.annotation.media, work=tables)

    @property
    def media(self) -> MediaWorld:
        """Media's world."""
        return self.scene.world

    def sequence_of(self, file_name: str) -> SequenceId:
        """Give the identifier of the sequence that holds a card file."""
        return SequenceId(uuid.UUID(self.scene.sequence_of(file_name).id))

    def medium_of(self, file_name: str) -> MediaId:
        """Give the identifier of the medium of a card file."""
        return self.scene.medium(file_name)

    def break_photo(self, file_name: str) -> None:
        """Make a photo fail to open here and after PACHA fetches it again from the cloud store.

        This computer holds no copy of the file, and the cloud store's copy does not decode
        (UC-02 E1.1, UC-16 E1.1).

        Args:
            file_name: The photo's name in the card.
        """
        medium = self.medium_of(file_name)
        with self.media.own.bound():
            path = PurePosixPath(records.media_named([medium])[0].store_path)
        del self.media.store.copies[path]
        self.media.cloud.files[medium] = b"a file that no reader opens"

    def carry(self) -> None:
        """Hand the records that Media wrote since the last call to the other computers.

        The Annotation world and the coordinator's computer each receive them in the order
        written, one minute apart, as the cloud store hands them to every computer (D-370).
        """
        written = self.media.outbox.appended
        fresh = written[self.carried :]
        self.carried = len(written)
        self.annotation.arrive(*fresh)
        self._arrive_at_the_coordinators(fresh)
        if self.laptop is not None:
            self.laptop.receive(fresh)
            self.laptop.update()

    def _arrive_at_the_coordinators(self, fresh: list[Record]) -> None:
        for record in fresh:
            self.minute += 1
            self.history.land(arrival(record, self.minute))
        self.bus.catch_up()

    def open_laptop(
        self,
        folder: Path,
        stack: ExitStack,
        *,
        holder: PersonId,
        batch: BatchId,
        sequences: set[SequenceId],
    ) -> Laptop:
        """Open the annotator's laptop, which takes the batch and holds the copies of its media.

        Args:
            folder: The scenario's folder.
            stack: Closes the laptop's world at the scenario's end.
            holder: The annotator.
            batch: The batch that she takes on the laptop.
            sequences: The sequences of the batch.

        Returns:
            The laptop, which receives every record that ``carry`` hands on from now on.
        """
        laptop = Laptop.open(folder, stack)
        laptop.receive(self.media.outbox.appended[: self.carried])
        laptop.take(holder, batch, sequences, card_files_of(self.media))
        self.laptop = laptop
        return laptop

    def notices(self) -> list[Notice]:
        """List the notices that the coordinator's computer shows her."""
        return self.coordinators.service.list_notices(self.coordinator, None)

    def restore(self, after: dt.timedelta = _A_MINUTE) -> None:
        """Restore every unreadable medium from the verified backup, as the coordinator does.

        The restore reads the disk that the standard card was backed up on (UC-14 V5, UC-15 V5).
        It comes later than the repair, since two records of one instant leave their order to
        their identifiers (D-371).

        Args:
            after: How long after the repair the coordinator restores.
        """
        self.media.shell.elapse(after.total_seconds())
        self.media.service.restore_from_backup(
            self.media.coordinator, self.scene.request(whole=True), PASSWORD
        )
        self.media.shell.later()
        self.carry()


def snapshot_of(beside: MediaBeside | None) -> bytes:
    """Digest Media's world and the coordinator's shell, which a Then step must leave as it found.

    Args:
        beside: The worlds that the flow opened, or None before it opened them.

    Returns:
        The digest, empty before the flow opened the worlds.
    """
    if beside is None:
        return b""
    return beside.scene.snapshot() + beside.coordinators.snapshot()
