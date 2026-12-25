"""The scene of the check of the cloud store: an imported card and a coordinator.

The scene takes a world whose card is imported, registers its coordinator's computer, and uploads
each medium's files where a restore would put them: a file without GPS in the shared folder, and a
photo with GPS as its original in the coordinators' folder and its members' copy in the shared
folder (UC-15 V5.4). A test then spoils, removes or plants a file in the fake store, as someone
with edit rights on the folder would (UC-10 E20, E24), and runs the check.
"""

import shutil
import uuid
from collections.abc import Collection, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING

from pacha.media import file_changes, records, restore_rows
from pacha.media.covered_media import CARD_UPLOAD, CoveredMedia
from pacha.media.local_copy import brought_medium
from pacha.media.ports import CloudStore
from pacha.media.restores import restore_parts
from pacha.media.shared_copies import shared_copy_of
from pacha.media.store_check import StoreCheck, StoreReport
from pacha.media.store_ports import FindingNotices
from pacha.media.tables import MediaRow, StoreFindingRow
from pacha.shared_kernel.enumerations import FileState, FolderKind, NoticeKind, Role
from pacha.shared_kernel.file_standing import NamedAct
from pacha.shared_kernel.files import Module, to_column
from pacha.shared_kernel.identifiers import ComputerKeyId, MediaId, PersonId, SequenceId
from pacha.shared_kernel.records import Record, make_record
from pacha.shared_kernel.views import OwnerFile, SequenceView
from pacha.synchronisation.adapters.rclone import RcloneControl, RcloneDaemon
from tests.support.bus import arrival
from tests.support.fake_people import FakePeople
from tests.support.media import FakeComputers
from tests.support.media_world import KEY, MediaWorld

if TYPE_CHECKING:
    from pydantic import JsonValue

SHARED = FolderKind.SHARED_FOLDER
COORDINATORS = FolderKind.COORDINATORS_FOLDER
OTHER_KEY = ComputerKeyId("d" * 64)
"""The key of another coordinator's computer."""


@dataclass
class FakeMediaInStore:
    """Serves MediaInStore from the media that a test says the importing computer recorded.

    Attributes:
        media: The media that have the record.
    """

    media: set[MediaId] = field(default_factory=set)

    def recorded(self, media: Collection[MediaId]) -> frozenset[MediaId]:
        """Name the given media that the test recorded as lying in the store."""
        return frozenset(set(media) & self.media)


@dataclass
class FakeFindingNotices:
    """Records each notice that the check tells, as the call reaches the Desktop shell.

    The shell lists a notice once for each person, kind and occasion, so a test that reads
    ``told`` sees every call, and one that reads ``listed`` sees what the shell would list. A
    test that wants the real shell sets ``onward``, which then receives each call too.

    Attributes:
        told: Each call, as the person, the kind, the text and the occasion.
        onward: The port that each call is handed on to, such as the shell's; None for none.
    """

    told: list[tuple[PersonId, NoticeKind, str, str]] = field(default_factory=list)
    onward: FindingNotices | None = None

    def tell(self, person: PersonId, kind: NoticeKind, text: str, occasion: str) -> None:
        """Keep the call, and hand it on."""
        self.told.append((person, kind, text, occasion))
        if self.onward is not None:
            self.onward.tell(person, kind, text, occasion)

    def listed(self) -> list[tuple[PersonId, NoticeKind, str, str]]:
        """Give each notice that the shell would list: the first call of each occasion."""
        once: dict[tuple[PersonId, NoticeKind, str], tuple[PersonId, NoticeKind, str, str]] = {}
        for call in self.told:
            once.setdefault((call[0], call[1], call[3]), call)
        return list(once.values())


def card_upload(world: MediaWorld, card: str, key: ComputerKeyId | None = None) -> Record:
    """Make the CardUpload record of a card, after the media that the computer imported of it.

    The clock moves first, because a record covers only the media that its computer recorded
    before it, and the order of two records of one computer is the order of their identifiers
    (SC14 in docs/design/media.md).

    Args:
        world: Media's world, whose computer signs the record.
        card: The card's identifier.
        key: The key that signs the record; the world's own by default.

    Returns:
        The record, which no outbox holds yet.
    """
    world.shell.later()
    return make_record(
        world.shell.clock,
        record_type=CARD_UPLOAD,
        version=1,
        author=world.coordinator,
        key=world.ports.key if key is None else key,
        body={"card": card},
    )


def record_card_uploads(world: MediaWorld) -> list[Record]:
    """Make the CardUpload record of each imported card arrive in Media's file.

    Args:
        world: Media's world, whose computer imported the cards.

    Returns:
        The records, one for each card.
    """
    history = world.outbox.waiting.history
    made: list[Record] = []
    for card in world.cards():
        record = card_upload(world, card.id)
        world.outbox.append(record)
        history.land(arrival(record, len(history.arrivals) + 1))
        made.append(record)
    world.outbox.bus.catch_up()
    return made


@dataclass
class StoreScene:  # pylint: disable=too-many-public-methods  # One method per act on the store.
    """A coordinator's computer that checks the media of the cards it imported.

    Attributes:
        world: Media in a folder of its own, whose card is imported.
        files: The bytes of each imported file, by its name on the card.
        in_store: The media that a CardUpload record covers, as Media's file holds them.
        computers: Synchronisation's people of the computers' keys, as the world's fake holds them.
        people: The people view, as the world's fake holds it.
        notices: The notices that the check told the coordinator.
    """

    world: MediaWorld
    files: dict[str, bytes]
    in_store: CoveredMedia
    computers: FakeComputers
    people: FakePeople
    notices: FakeFindingNotices = field(default_factory=FakeFindingNotices)

    @classmethod
    def over(cls, world: MediaWorld) -> "StoreScene":
        """Register the world's coordinator on its computer, and read the imported files."""
        computers, people = world.ports.computers, world.ports.people
        assert isinstance(computers, FakeComputers)  # nosec B101 # The world builds these fakes.
        assert isinstance(people, FakePeople)  # nosec B101 # The world builds these fakes.
        computers.people[KEY] = world.coordinator
        people.give(world.coordinator, Role.COORDINATOR)
        files = {PurePosixPath(path).name: content for path, content in world.store.copies.items()}
        return cls(world, files, CoveredMedia(world.own), computers, people)

    def hold_roles(self, *roles: Role) -> None:
        """Give the computer's person the roles that she holds now."""
        self.people.give(self.world.coordinator, *roles)

    def lose_access(self) -> None:
        """Make a removal of the computer's person arrive, as UC-36 main-delete.2 leaves it."""
        self.computers.removed.add(self.world.coordinator)

    def forget_computer(self) -> None:
        """Make the computer's key name no person, as before its registration arrives."""
        self.computers.people.clear()

    @property
    def check(self) -> StoreCheck:
        """Make the check over the world's file, ports and fake store."""
        return StoreCheck(
            self.world.own, self.world.ports, self.world.cloud, self.in_store, self.notices
        )

    def medium(self, name: str) -> MediaId:
        """Give the identifier of the medium of a card file."""
        rows = {row.file_name: row.id for row in self.world.card_media()}
        return MediaId(uuid.UUID(rows[name]))

    def upload(self, cloud: CloudStore | None = None) -> None:
        """Put each medium's files into the folders where a restore would put them.

        Args:
            cloud: The store that takes them; the world's fake when None.
        """
        store = self.world.cloud if cloud is None else cloud
        with self.world.own.bound():
            media = restore_rows.find_restore_media(None)
        for medium in media:
            content = self.files[medium.file_name]
            for part in restore_parts(medium, with_password=True):
                original = part.fingerprint == medium.fingerprint
                data = content if original else shared_copy_of(content)
                assert data is not None  # nosec B101 # A photo with GPS has a members' copy.
                store.restore_file(medium.id, data, part.folder)

    def record_whole(self) -> None:
        """Make each imported card's CardUpload record arrive, as its importing computer sends it.

        The world signs every import with its own key, so each record covers every medium of its
        card. The clock moves first, because a record covers only the media that its computer
        recorded before it (SC14 in docs/design/media.md).
        """
        record_card_uploads(self.world)

    def bring_photo(self, content: bytes = b"a reference photo of a puma") -> MediaId:
        """Record a reference photo that an expert brought, after its file reached the store.

        The file lies in the shared folder first and its record follows, as MA15 writes them,
        so the photo has a row in the table «media» and none in «card_medium».

        Args:
            content: The photo's bytes without metadata.

        Returns:
            The brought photo's medium.
        """
        medium = MediaId(uuid.UUID(int=9300))
        self.world.cloud.restored[medium, SHARED] = content
        clock = self.world.shell.clock
        photo = brought_medium(medium, content, self.world.coordinator, clock.now())
        records.RecordWriter(self.world.outbox, clock, KEY).append(self.world.coordinator, photo)
        self.world.shell.later()
        return medium

    def brought_row(self, medium: MediaId) -> MediaRow:
        """Read the row of the table «media» of a brought photo."""
        with self.world.own.bound():
            return MediaRow.get(MediaRow.id == str(medium))

    def spoil(self, name: str, folder: FolderKind = SHARED) -> None:
        """Replace a medium's file in a folder with other bytes, as someone with edit rights."""
        self.world.cloud.restored[self.medium(name), folder] = b"a photo of a puma from elsewhere"

    def remove(self, name: str, folder: FolderKind = SHARED) -> None:
        """Delete a medium's file from a folder of the store."""
        del self.world.cloud.restored[self.medium(name), folder]

    def plant(self, name: str = "puma.jpg", folder: FolderKind = SHARED) -> None:
        """Drop a file that no import names into a folder of the store."""
        self.world.cloud.planted[folder, name] = b"a puma photo that no import names"

    def erase(
        self,
        name: str,
        *,
        by_another: ComputerKeyId | None = None,
        files_leave: bool = True,
        arrives: bool = True,
        reason: str | None = "a request of the photographed person",
    ) -> None:
        """Erase a medium as «Borrar el archivo» does.

        Args:
            name: The medium's file name on the card.
            by_another: The key of another coordinator's computer that signed the act, or None
                when this computer signed it.
            files_leave: Whether the signer's computer already removed the files from the store.
            arrives: Whether the act arrived and counts, or still waits for its arrival check.
            reason: The reason of the act, or None for a file that left with the emptied bin.
        """
        medium = self.medium(name)
        with self.world.own.bound():
            found = restore_rows.find_medium(medium)
        assert found is not None  # nosec B101 # The scene imported the card.
        changes: dict[str, JsonValue] = {
            "file_state": FileState.ERASED.value,
            "file_state_reason": reason,
            "file_state_since": str(to_column(self.world.shell.clock.now())),
        }
        writer = records.RecordWriter(self.world.outbox, self.world.shell.clock, by_another or KEY)
        writer.append_bodies(
            self.world.coordinator, ("CardMedium", records.medium_body(*found, changes))
        )
        self.world.shell.later()
        if arrives:
            self.arrive_waiting()
        if files_leave:
            self.take_files(name)
        if files_leave and arrives and by_another is None:
            # The removal of this computer keeps which files it took out of the store.
            with self.world.own.transaction():
                file_changes.note_gone_from_store([medium], self.world.shell.clock.now())

    def claim_erased_in_a_repair(self, name: str) -> None:
        """Make a repair arrive that an altered program signed and that names the file erased."""
        with self.world.own.bound():
            found = restore_rows.find_medium(self.medium(name))
        assert found is not None  # nosec B101 # The scene imported the card.
        now = self.world.shell.clock.now()
        body = records.repair_body(*found, NamedAct.SEQUENCE_TO_REPAIR, now)
        writer = records.RecordWriter(self.world.outbox, self.world.shell.clock, KEY)
        writer.append_bodies(
            self.world.coordinator,
            ("CardMedium", {**body, "file_state": FileState.ERASED.value}),
        )
        self.world.shell.later()
        self.arrive_waiting()

    def take_files(self, name: str) -> None:
        """Take a medium's files out of the store, as the removal of an erased one does."""
        for folder in (SHARED, COORDINATORS):
            self.world.cloud.restored.pop((self.medium(name), folder), None)

    def put_back(self, name: str) -> None:
        """Put a medium's file into the shared folder again, as someone with edit rights."""
        self.world.cloud.restored[self.medium(name), SHARED] = self.files[name]

    def return_erased(self, name: str) -> None:
        """Bring back the file of a photo that another coordinator erased.

        The check runs in between, so this computer knew the file gone (GF16 in
        docs/design/media.md).
        """
        self.erase(name, by_another=OTHER_KEY)
        self.run()
        self.put_back(name)

    def arrive_waiting(self) -> None:
        """Make each record that waits in the outbox arrive and count, after those that arrived."""
        history = self.world.outbox.waiting.history
        landed = {arrived.record.identifier for arrived in history.arrivals.values()}
        for record in self.world.outbox.appended:
            if record.identifier not in landed:
                history.land(arrival(record, len(history.arrivals) + 1))
        self.world.outbox.bus.catch_up()

    def run(self) -> StoreReport | None:
        """Run the check once."""
        return self.check.run()

    def state(self, name: str) -> FileState:
        """Read the state that the row of a card file shows now."""
        return FileState(self.world.media_by_name()[name].file_state)

    def reason(self, name: str) -> str | None:
        """Read the reason that the row of a card file shows now."""
        return self.world.media_by_name()[name].file_state_reason

    def finding_of(self, key: str) -> StoreFindingRow:
        """Read the row of the table store_finding that a medium's mark, or a file, has."""
        with self.world.own.bound():
            return StoreFindingRow.get(StoreFindingRow.id == key)

    def findings(self) -> list[tuple[str, str]]:
        """Read each finding as its problem and its name, in the order of the table."""
        with self.world.own.bound():
            rows = StoreFindingRow.select().order_by(StoreFindingRow.problem, StoreFindingRow.name)
            # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
            return [(row.problem, row.name) for row in rows]

    def offered(self, name: str) -> bool:
        """Tell whether a batch would offer a medium, as Annotation's partition reads it.

        The partition reads the state of each medium through Media's view of the sequence and
        offers a sequence only when every medium of it is available (UC-06 E2, E5).
        """
        view = SequenceView(OwnerFile.of(self.world.folder / "media", Module.MEDIA))
        medium = self.medium(name)
        sequence = SequenceId(uuid.UUID(self._sequence_of(medium)))
        reading = view.readings_of({sequence})[sequence]
        return all(medium.state is FileState.AVAILABLE for medium in reading.media)

    def _sequence_of(self, medium: MediaId) -> str:
        return next(row.sequence for row in self.world.card_media() if row.id == str(medium))


def name_in_store(scene: StoreScene, name: str) -> str:
    """Give the name that the store's listing gives a card file: its recorded path (D-227).

    Args:
        scene: The scene whose card holds the file.
        name: The file's name on the card.

    Returns:
        The path of the file under the store's media folder.
    """
    return str(scene.world.cloud.paths(scene.medium(name)))


def store_folders(root: Path) -> dict[FolderKind, Path]:
    """Make the shared folder and the coordinators' folder that rclone reads as a cloud store.

    Args:
        root: The test's own folder.

    Returns:
        The two folders, both empty.
    """
    made = {SHARED: root / "shared", COORDINATORS: root / "coordinators"}
    for folder in made.values():
        folder.mkdir()
    return made


@contextmanager
def rclone_control(folder: Path) -> Iterator[RcloneControl]:
    """Run an rclone daemon of the test's own, and stop it at the end of the block.

    Args:
        folder: The folder that takes the daemon's settings.

    Yields:
        The daemon's remote control.
    """
    binary = shutil.which("rclone")
    if binary is None:
        message = "the cloud store's tests need rclone on the PATH (D-263)"
        raise RuntimeError(message)
    with RcloneDaemon(Path(binary), folder / "rclone.conf") as daemon:
        yield daemon
