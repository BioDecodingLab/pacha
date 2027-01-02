"""The media of a take arrive on the holder's computer and leave when the assignment ends.

The take's record reaches Media's subscriber, and Annotation's decision on the take comes from a
fake behind the port Assignments. The cloud store is rclone over a local folder and the local
store a folder of the test's own, so the files really travel (UC-01 main.4, D-593). Another
computer imported the card, so its records carry that computer's key. Every card, person and
batch is invented.
"""

# pylint: disable=too-many-lines  # The tests of one holder's computer share its rclone remote.

import contextlib
import dataclasses
import hashlib
import shutil
import uuid
from collections.abc import Iterator
from pathlib import Path, PurePosixPath

import peewee
import pytest

from pacha.desktop_shell.domain import BackgroundTask
from pacha.media import records, restore_rows
from pacha.media.adapters import LocalMediaStore, recorded_paths
from pacha.media.assignment_media import AssignmentMedia
from pacha.media.backup_destination import MEDIA_FOLDER
from pacha.media.cloud_store import RcloneCloudStore
from pacha.media.local_copy import LocalCopy, stored_paths
from pacha.media.ports import CloudStore, MediaStore
from pacha.media.reactions import TakeHandler
from pacha.media.records import (
    RECORD_VERSION,
    latest_medium_records,
    media_recorded_by,
    medium_body,
)
from pacha.media.retained_files import RetainedFiles
from pacha.media.rules import MINIMUM_FREE_BYTES
from pacha.media.service import MediaService
from pacha.media.shared_copies import shared_copy_of
from pacha.media.store_check import StoreCheck
from pacha.media.subscriber import MediaSubscriber
from pacha.media.tables import (
    TABLES,
    CardMediumRow,
    MediaRow,
    RowRecordRow,
    StoreFindingRow,
    TakenBatchRow,
    open_own_file,
)
from pacha.shared_kernel.bus import RecordBus
from pacha.shared_kernel.dtos import MediaSelection
from pacha.shared_kernel.enumerations import (
    FileState,
    FolderKind,
    PersonStatus,
    Role,
    TaskKind,
    TaskState,
)
from pacha.shared_kernel.files import Module, OwnRows, TablesOutcome, own_file_path, to_column
from pacha.shared_kernel.identifiers import (
    BatchId,
    ComputerKeyId,
    MediaId,
    PersonId,
    SequenceId,
)
from pacha.shared_kernel.own_lock import open_file
from pacha.shared_kernel.records import Record, Verdict, make_record
from pacha.synchronisation.adapters.rclone import RcloneControl, RcloneDaemon
from tests.support.backup_places import no_recorded_path, silent_rclone_control
from tests.support.bus import History, Waiting, arrival
from tests.support.fake_people import FakePeople
from tests.support.media import FakeAssignments, FakeComputers
from tests.support.media_downloads import SignedInReach
from tests.support.media_laptop import take_record
from tests.support.media_samples import photo
from tests.support.media_upload import InlineApart
from tests.support.media_world import KEY, MediaWorld, burst, jpeg, local
from tests.support.store_check import FakeMediaInStore

IVO = PersonId(uuid.UUID(int=7001))
RITA = PersonId(uuid.UUID(int=7003))
BATCH = BatchId(uuid.UUID(int=7002))
SECOND_BATCH = BatchId(uuid.UUID(int=7004))
COORDINATOR = PersonId(uuid.UUID(int=7005))
HIS_COMPUTER = ComputerKeyId("d" * 64)
ANOTHER_COMPUTER = ComputerKeyId("c" * 64)
COORDINATORS_COMPUTER = ComputerKeyId("b" * 64)
CARD = "/cards/CAM03_R4"


@dataclasses.dataclass
class Holder:
    """Ivo's computer: Media's world with the cloud's files of a card imported elsewhere.

    Attributes:
        world: Media's world, whose ports carry his computer's key.
        assignments: Annotation's decision on his take, which the test arranges.
        store: The local store's folder on his computer.
        shared: The cloud store's shared folder, which rclone reads as a remote.
        media: The card's media, each with the bytes that the shared folder holds.
        takes: The records of the takes that the test handed Media.
        in_store: The media that the importing computer recorded as lying in the cloud store,
            which none is until a test says so.
    """

    world: MediaWorld
    assignments: FakeAssignments
    store: Path
    shared: Path
    media: dict[MediaId, bytes]
    takes: list[Record] = dataclasses.field(default_factory=list)
    in_store: FakeMediaInStore = dataclasses.field(default_factory=FakeMediaInStore)

    def take(
        self,
        *,
        key: ComputerKeyId = HIS_COMPUTER,
        holder: PersonId = IVO,
        batch: BatchId = BATCH,
        author: PersonId | None = None,
    ) -> Record:
        """Hand Media the record of a take, or of a coordinator's assignment, of a batch."""
        record = take_record(self.world.shell.clock, batch, holder, key, author)
        self.world.outbox.bus.hand_on_waiting([record])
        self.takes.append(record)
        return record

    def count_take(self, holder: PersonId = IVO, batch: BatchId = BATCH) -> None:
        """Make Annotation count a take, with the card's sequences in the batch."""
        self.assignments.open.add((holder, batch))

    def end_assignment(self) -> None:
        """Make Annotation end every assignment, as a hand-back or the last answer does."""
        self.assignments.open.clear()

    def stored(self) -> dict[MediaId, bytes]:
        """Read the media files that his local store holds."""
        with self.world.own.bound():
            paths = {MediaId(uuid.UUID(r.id)): r.store_path for r in CardMediumRow.select()}
        return {
            medium: (self.store / path).read_bytes()
            for medium, path in paths.items()
            if (self.store / path).is_file()
        }

    def record_whole(self) -> None:
        """Record the card's media as lying in the cloud store, as its importing computer does."""
        self.in_store.media = {MediaId(uuid.UUID(row.id)) for row in self.world.card_media()}

    def prepare(self) -> None:
        """Run the preparation of the media, as the core does after records arrive."""
        AssignmentMedia(self.world.own, self.world.ports, self.in_store).prepare()

    def downloads(self) -> list[TaskState]:
        """Read the states of the downloads that his background work lists, sorted by name.

        The fake clock starts every task at one instant, so the list's own order says nothing.
        """
        return sorted((task.state for task in self._downloads()), key=str)

    def failures(self) -> list[str]:
        """Read why each failed download failed."""
        failed = [task for task in self._downloads() if task.state is TaskState.FAILED]
        return [self.world.failure_of(task) for task in failed]

    def use(
        self,
        *,
        key: ComputerKeyId | None = None,
        store: MediaStore | None = None,
        cloud: CloudStore | None = None,
        computers: FakeComputers | None = None,
    ) -> None:
        """Give Media another key or store, such as a cloud store that no longer answers."""
        ports = self.world.ports
        self.world.ports = dataclasses.replace(
            ports,
            key=key or ports.key,
            store=store or ports.store,
            cloud=cloud or ports.cloud,
            computers=computers or ports.computers,
        )
        self.world.service = MediaService(self.world.own, self.world.ports)

    def shared_file(self, medium: MediaId) -> Path:
        """Give the place of a medium's file in the shared folder."""
        return self.file_under(self.shared, medium)

    def file_under(self, folder: Path, medium: MediaId) -> Path:
        """Give the place of a medium's file in a folder of the store, as the upload has it."""
        path = recorded_paths(self.world.own)(medium)
        assert path is not None, "the card's import recorded a path for each of its media"
        return folder / MEDIA_FOLDER / path

    def _downloads(self) -> list[BackgroundTask]:
        return [task for task in self.world.tasks() if task.kind is TaskKind.DOWNLOAD]


@pytest.fixture(scope="module")
def control(tmp_path_factory: pytest.TempPathFactory) -> Iterator[RcloneControl]:
    binary = shutil.which("rclone")
    assert binary is not None, "the assignment's tests need rclone on the PATH (D-263)"
    with RcloneDaemon(Path(binary), tmp_path_factory.mktemp("rclone") / "rclone.conf") as daemon:
        yield daemon


@pytest.fixture
def holder(tmp_path: Path, control: RcloneControl) -> Iterator[Holder]:
    with MediaWorld.open(tmp_path / "pacha") as world:
        files = burst(local(2025, 10, 5, 10, 0), [5, 5])
        files["DCIM/100MEDIA/IMG_0004.JPG"] = jpeg(local(2025, 10, 5, 10, 1), gps=True)
        world.source.add_card(CARD, files)
        # The world signs the import with its own key, that of the computer that read the card.
        world.import_card(CARD)
        shared = tmp_path / "cloud" / "shared"
        shared.mkdir(parents=True)
        paths = recorded_paths(world.own)
        cloud = RcloneCloudStore(control, {FolderKind.SHARED_FOLDER: str(shared)}, paths)
        rows = world.card_media()
        # The shared folder holds the members' copy of the photo with GPS (D-354, D-881).
        media = {
            MediaId(uuid.UUID(r.id)): _shared_file(
                world.store.copies[PurePosixPath(r.store_path)], gps=r.carries_gps
            )
            for r in rows
        }
        for medium, content in media.items():
            assert cloud.restore_file(medium, content, FolderKind.SHARED_FOLDER)
        sequences = {SequenceId(uuid.UUID(r.sequence)) for r in rows}
        assignments = FakeAssignments(batches={BATCH: sequences})
        store = tmp_path / "laptop" / "media"
        laptop = LocalMediaStore(store, stored_paths(world.own))
        world.ports = dataclasses.replace(
            world.ports, key=HIS_COMPUTER, store=laptop, cloud=cloud, assignments=assignments
        )
        world.service = MediaService(world.own, world.ports)
        yield Holder(world, assignments, store, shared, media)


def _shared_file(original: bytes, *, gps: bool) -> bytes:
    copy = shared_copy_of(original) if gps else original
    assert copy is not None, "the card's photo with GPS is a JPEG, which has a members' copy"
    return copy


def test_his_counted_take_brings_the_media_and_their_end_removes_them(holder: Holder) -> None:
    holder.take()
    holder.count_take()

    holder.prepare()

    assert holder.stored() == holder.media
    assert holder.downloads() == [TaskState.FINISHED]

    holder.end_assignment()
    holder.prepare()

    assert holder.stored() == {}
    assert (
        holder.world.ports.cloud.hash_of(next(iter(holder.media)), FolderKind.SHARED_FOLDER)
        == hashlib.sha256(next(iter(holder.media.values()))).hexdigest()
    )


def test_a_take_that_has_not_counted_brings_nothing(holder: Holder) -> None:
    holder.take()

    holder.prepare()

    assert holder.stored() == {}
    assert holder.downloads() == []


def test_a_take_signed_on_another_computer_brings_nothing_here(holder: Holder) -> None:
    holder.take(key=ANOTHER_COMPUTER)
    holder.count_take()

    holder.prepare()

    assert holder.stored() == {}


def test_a_second_preparation_with_nothing_new_lists_no_second_download(holder: Holder) -> None:
    holder.take()
    holder.count_take()
    holder.prepare()

    holder.prepare()

    assert holder.downloads() == [TaskState.FINISHED]
    assert holder.stored() == holder.media


def test_the_files_of_a_card_imported_on_this_computer_stay_after_the_assignment(
    holder: Holder,
) -> None:
    # His computer is the one that read the card, so its key signed the import (MA4).
    holder.use(key=KEY)
    holder.take(key=KEY)
    holder.count_take()
    holder.prepare()

    holder.end_assignment()
    holder.prepare()

    assert holder.stored() == holder.media


def test_only_the_computer_whose_import_counts_recorded_the_card(holder: Holder) -> None:
    media = set(holder.media)

    with holder.world.own.bound():
        assert media_recorded_by(media, KEY) == media
        assert media_recorded_by(media, HIS_COMPUTER) == set()

    # A discarded card withdraws the records of its cancelled import (UC-14 E16.1).
    with holder.world.own.transaction():
        RowRecordRow.update(discarded=True).where(RowRecordRow.computer == KEY).execute()

    with holder.world.own.bound():
        assert media_recorded_by(media, KEY) == set()


def test_a_placement_signed_here_leaves_a_brought_file_to_leave_at_the_end(holder: Holder) -> None:
    holder.take()
    holder.count_take()
    holder.prepare()
    moved = min(holder.media, key=str)
    # A coordinator moves the medium on his computer, so its key signs a record that only places
    # the medium; the recording stays the other computer's (MC9). The open batch holds the
    # medium's sequence, which moves whole, so the medium keeps it (D-681).
    holder.world.outbox.append(_placement(holder, moved))

    with holder.world.own.bound():
        recorded = media_recorded_by(set(holder.media), HIS_COMPUTER)
    holder.end_assignment()
    holder.prepare()

    assert recorded == set()
    assert holder.stored() == {}


def _placement(holder: Holder, medium: MediaId) -> Record:
    """Sign on his computer a record that places a medium again, as a move or a correction does.

    A real act writes the medium's body from its rows and supersedes the latest record behind
    them (MediaService._superseded, MC9). A copy of the recording's body would move the medium
    back to the sequence that the recording named, which a later record replaced and the batch
    never held.
    """
    with holder.world.own.bound():
        body = medium_body(
            CardMediumRow.get_by_id(str(medium)), MediaRow.get_by_id(str(medium)), {}
        )
        latest = latest_medium_records({medium})[medium]
    return make_record(
        holder.world.shell.clock,
        record_type="CardMedium",
        version=RECORD_VERSION,
        author=COORDINATOR,
        key=HIS_COMPUTER,
        body=body,
        superseded_record=latest,
    )


def test_the_files_of_a_sequence_that_left_the_batch_leave_while_the_assignment_stays_open(
    holder: Holder,
) -> None:
    holder.take()
    holder.count_take()
    holder.prepare()
    rows = holder.world.card_media()
    freed = min((SequenceId(uuid.UUID(r.sequence)) for r in rows), key=str)
    leaving = {MediaId(uuid.UUID(r.id)) for r in rows if r.sequence == str(freed)}
    # The sequence leaves the open batch, and Annotation keeps its row with held = 0 (MA4).
    holder.assignments.batches[BATCH].discard(freed)
    holder.assignments.left[BATCH] = {freed}

    holder.prepare()

    staying = {m: c for m, c in holder.media.items() if m not in leaving}
    assert staying, "the card's other sequences keep files in the open assignment"
    assert holder.stored() == staying

    holder.end_assignment()
    holder.prepare()

    assert holder.stored() == {}


def test_the_files_of_a_completed_sequence_stay_while_an_open_assignment_covers_it(
    holder: Holder,
) -> None:
    holder.take()
    holder.count_take()
    holder.prepare()
    rows = holder.world.card_media()
    completed = min((SequenceId(uuid.UUID(r.sequence)) for r in rows), key=str)
    # The batch freed the sequence as complete, and the holder may still correct her answers on
    # it until her assignment ends (UC-02 V10, V12).
    holder.assignments.batches[BATCH].discard(completed)
    holder.assignments.left[BATCH] = {completed}
    holder.assignments.completed[IVO, BATCH] = {completed}

    holder.prepare()

    assert holder.stored() == holder.media

    holder.assignments.completed.clear()
    holder.prepare()

    leaving = {MediaId(uuid.UUID(r.id)) for r in rows if r.sequence == str(completed)}
    assert holder.stored() == {m: c for m, c in holder.media.items() if m not in leaving}


def test_a_lost_medium_of_an_open_batch_is_neither_downloaded_nor_counted_as_failed(
    holder: Holder,
) -> None:
    lost = min(holder.media, key=str)
    # A medium with no copy left is marked lost, so the cloud store holds no file of it (D-302).
    holder.shared_file(lost).unlink()
    with holder.world.own.transaction():
        MediaRow.update(file_state=FileState.LOST.value).where(MediaRow.id == str(lost)).execute()
    holder.take()
    holder.count_take()

    holder.prepare()

    assert holder.stored() == {m: c for m, c in holder.media.items() if m != lost}
    assert holder.downloads() == [TaskState.FINISHED]


def test_an_update_that_replaces_media_s_tables_still_removes_the_files_at_the_end(
    holder: Holder, tmp_path: Path
) -> None:
    holder.take()
    holder.count_take()
    holder.prepare()

    with _updated(holder.world.own, tmp_path / "updated") as updated:
        assert updated.outcome is TablesOutcome.REPLACED
        _replay(updated, [*holder.world.outbox.appended, *holder.takes])
        holder.end_assignment()
        laptop = LocalMediaStore(holder.store, stored_paths(updated))
        ports = dataclasses.replace(holder.world.ports, store=laptop)
        AssignmentMedia(updated, ports, holder.in_store).prepare()

    assert holder.stored() == {}


@contextlib.contextmanager
def _updated(own: OwnRows, folder: Path) -> Iterator[OwnRows]:
    """Open a copy of Media's file as the next version of PACHA finds it, with older tables."""
    folder.mkdir()
    source = open_file(Path(own.database.database))
    copy = open_file(own_file_path(folder, Module.MEDIA))
    with contextlib.closing(source), contextlib.closing(copy):
        source.backup(copy)
        copy.execute(f"PRAGMA user_version = {TABLES.version - 1}")
    with open_own_file(folder) as updated:
        yield updated


def _replay(own: OwnRows, records: list[Record]) -> None:
    """Hand every record again to a new subscriber, as the start after an update does."""
    history = History()
    waiting = Waiting(history, list(records))
    bus = RecordBus(history, waiting)
    bus.subscribe(MediaSubscriber(own).subscriber)
    bus.catch_up()


def test_a_file_whose_bytes_match_neither_fingerprint_is_not_kept(holder: Holder) -> None:
    holder.record_whole()
    spoiled = next(iter(holder.media))
    holder.shared_file(spoiled).write_bytes(photo("PNG"))
    holder.take()
    holder.count_take()

    holder.prepare()

    assert holder.stored() == {m: c for m, c in holder.media.items() if m != spoiled}
    assert holder.downloads() == [TaskState.FAILED]
    assert holder.failures() == ["1 file did not arrive whole from the cloud store"]
    assert _shown(holder, spoiled) == (FileState.UNVERIFIED.value, "Altered")
    assert {_shown(holder, m)[0] for m in holder.media if m != spoiled} == {"available"}


def test_a_whole_file_ends_its_mark_although_the_disk_refuses_the_file(holder: Holder) -> None:
    # The mark tells about the cloud store's file, and the download found that file whole, so
    # the medium is available again for every batch (UC-10 E20.2).
    holder.record_whole()
    spoiled = next(iter(holder.media))
    holder.shared_file(spoiled).write_bytes(photo("PNG"))
    holder.take()
    holder.count_take()
    holder.prepare()
    marked = _shown(holder, spoiled)[0]
    holder.shared_file(spoiled).write_bytes(holder.media[spoiled])
    holder.use(store=_RefusesEveryFile(holder.store, stored_paths(holder.world.own)))

    holder.prepare()

    assert spoiled not in holder.stored()
    assert (marked, _shown(holder, spoiled)[0]) == ("unverified", "available")


def test_a_medium_that_no_folder_holds_fails_the_download_and_arrives_at_a_later_run(
    holder: Holder,
) -> None:
    holder.record_whole()
    missing = next(iter(holder.media))
    holder.shared_file(missing).unlink()
    holder.take()
    holder.count_take()

    holder.prepare()

    assert missing not in holder.stored()
    assert holder.failures() == ["1 file did not arrive whole from the cloud store"]
    assert _shown(holder, missing) == (FileState.UNVERIFIED.value, "Missing")
    records_made = len(holder.world.outbox.appended)

    holder.shared_file(missing).write_bytes(holder.media[missing])
    holder.prepare()

    assert holder.stored() == holder.media
    assert holder.downloads() == [TaskState.FAILED, TaskState.FINISHED]
    assert _shown(holder, missing) == (FileState.AVAILABLE.value, None)
    assert len(holder.world.outbox.appended) == records_made


def test_a_download_that_finds_another_problem_under_its_own_mark_marks_that_problem(
    holder: Holder,
) -> None:
    holder.record_whole()
    medium = next(iter(holder.media))
    holder.shared_file(medium).unlink()
    holder.take()
    holder.count_take()
    holder.prepare()
    assert _shown(holder, medium) == (FileState.UNVERIFIED.value, "Missing")

    holder.shared_file(medium).write_bytes(photo("PNG"))
    holder.prepare()

    assert _shown(holder, medium) == (FileState.UNVERIFIED.value, "Altered")
    assert _owner_of_the_mark(holder, medium) == "a download"


def test_the_media_of_a_card_that_still_uploads_are_marked_by_no_download(holder: Holder) -> None:
    media = iter(holder.media)
    missing, altered = next(media), next(media)
    holder.shared_file(missing).unlink()
    holder.shared_file(altered).write_bytes(photo("PNG"))
    holder.take()
    holder.count_take()

    holder.prepare()

    assert holder.failures() == ["2 files did not arrive whole from the cloud store"]
    assert {_shown(holder, m)[0] for m in holder.media} == {FileState.AVAILABLE.value}
    with holder.world.own.bound():
        assert StoreFindingRow.get_or_none() is None

    holder.record_whole()
    holder.prepare()

    assert _shown(holder, missing) == (FileState.UNVERIFIED.value, "Missing")
    assert _shown(holder, altered) == (FileState.UNVERIFIED.value, "Altered")


class _StoreThatLosesTheRows(RcloneCloudStore):
    """The cloud store, where the rows of a medium go as its file turns out to be missing.

    Another computer may cancel the import that recorded the medium while this one downloads, and
    the withdrawal of its records drops the rows (UC-14 V15.2).
    """

    def __init__(
        self, control: RcloneControl, folders: dict[FolderKind, str], own: OwnRows
    ) -> None:
        super().__init__(control, folders, recorded_paths(own))
        self._own = own

    def fetch(self, medium: MediaId) -> bytes:
        try:
            return super().fetch(medium)
        except FileNotFoundError:
            with self._own.transaction():
                peewee.ModelDelete(CardMediumRow).where(CardMediumRow.id == str(medium)).execute()
                peewee.ModelDelete(MediaRow).where(MediaRow.id == str(medium)).execute()
            raise


def test_a_download_whose_medium_a_replay_dropped_marks_nothing_and_goes_on(
    holder: Holder, control: RcloneControl
) -> None:
    holder.record_whole()
    lost = next(iter(holder.media))
    holder.shared_file(lost).unlink()
    folders = {FolderKind.SHARED_FOLDER: str(holder.shared)}
    holder.use(cloud=_StoreThatLosesTheRows(control, folders, holder.world.own))
    holder.take()
    holder.count_take()

    holder.prepare()

    assert holder.stored() == {m: c for m, c in holder.media.items() if m != lost}
    assert holder.failures() == ["1 file did not arrive whole from the cloud store"]
    with holder.world.own.bound():
        assert StoreFindingRow.get_or_none() is None


@dataclasses.dataclass
class CoordinatorsComputer:
    """Ivo's computer as a coordinator's: it reaches both folders and runs the check.

    Attributes:
        holder: The holder, whose media a CardUpload covers in the cloud store.
        store: The cloud store over the shared folder and the coordinators' folder.
        folder: The coordinators' folder.
    """

    holder: Holder
    store: RcloneCloudStore
    folder: Path

    def check(self) -> None:
        """Run the check of the cloud store, as the core does after an exchange."""
        holder = self.holder
        StoreCheck(holder.world.own, holder.world.ports, self.store, holder.in_store, None).run()

    def take(self) -> None:
        """Count the coordinator's own take of the batch and prepare its media."""
        self.holder.take(holder=COORDINATOR)
        self.holder.count_take(holder=COORDINATOR)
        self.holder.prepare()


@pytest.fixture
def coordinators(holder: Holder, control: RcloneControl, tmp_path: Path) -> CoordinatorsComputer:
    folder = tmp_path / "cloud" / "coordinators"
    folder.mkdir()
    store = RcloneCloudStore(
        control,
        {FolderKind.SHARED_FOLDER: str(holder.shared), FolderKind.COORDINATORS_FOLDER: str(folder)},
        recorded_paths(holder.world.own),
    )
    for row in holder.world.card_media():
        if row.carries_gps:
            original = holder.world.store.copies[PurePosixPath(row.store_path)]
            assert store.restore_file(
                MediaId(uuid.UUID(row.id)), original, FolderKind.COORDINATORS_FOLDER
            )
    holder.use(cloud=store)
    computers, people = holder.world.ports.computers, holder.world.ports.people
    assert isinstance(computers, FakeComputers)  # nosec B101 # The world builds these fakes.
    assert isinstance(people, FakePeople)  # nosec B101 # The world builds these fakes.
    computers.people[HIS_COMPUTER] = COORDINATOR
    people.give(COORDINATOR, Role.COORDINATOR)
    holder.record_whole()
    return CoordinatorsComputer(holder, store, folder)


def _owner_of_the_mark(holder: Holder, medium: MediaId) -> str:
    """Tell who set the mark that a medium carries: the check or a download."""
    with holder.world.own.bound():
        finding = StoreFindingRow.get(StoreFindingRow.id == str(medium))
    return "a download" if finding.by_download else "the check"


def _finding_of(holder: Holder, medium: MediaId) -> StoreFindingRow:
    """Read the finding that marks a medium."""
    with holder.world.own.bound():
        return StoreFindingRow.get(StoreFindingRow.id == str(medium))


def _photo_with_gps(holder: Holder) -> MediaId:
    return next(MediaId(uuid.UUID(r.id)) for r in holder.world.card_media() if r.carries_gps)


def test_a_coordinators_download_of_an_intact_original_leaves_the_mark_of_an_altered_copy(
    coordinators: CoordinatorsComputer,
) -> None:
    holder = coordinators.holder
    gps = _photo_with_gps(holder)
    holder.shared_file(gps).write_bytes(b"a photo with GPS from elsewhere")
    coordinators.check()
    assert _shown(holder, gps) == (FileState.UNVERIFIED.value, "Altered")

    coordinators.take()

    assert gps in holder.stored()
    assert _shown(holder, gps) == (FileState.UNVERIFIED.value, "Altered")
    holder.shared_file(gps).write_bytes(holder.media[gps])
    coordinators.check()
    assert _shown(holder, gps) == (FileState.AVAILABLE.value, None)


def test_a_download_that_fits_leaves_a_mark_that_the_check_took_over_from_a_download(
    coordinators: CoordinatorsComputer,
) -> None:
    holder = coordinators.holder
    gps = _photo_with_gps(holder)
    original = holder.file_under(coordinators.folder, gps)
    original.write_bytes(b"an original with GPS from elsewhere")
    holder.shared_file(gps).write_bytes(b"a copy with GPS from elsewhere")
    coordinators.take()
    assert _owner_of_the_mark(holder, gps) == "a download"

    coordinators.check()

    assert _owner_of_the_mark(holder, gps) == "the check"
    original.write_bytes(holder.media[gps])
    holder.prepare()
    assert _shown(holder, gps) == (FileState.UNVERIFIED.value, "Altered")


def test_a_download_that_finds_another_problem_leaves_the_mark_that_the_check_set(
    coordinators: CoordinatorsComputer,
) -> None:
    holder = coordinators.holder
    plain = next(medium for medium in holder.media if medium != _photo_with_gps(holder))
    holder.shared_file(plain).write_bytes(photo("PNG"))
    coordinators.check()
    holder.shared_file(plain).unlink()

    coordinators.take()

    with holder.world.own.bound():
        finding = StoreFindingRow.get(StoreFindingRow.id == str(plain))
    assert (finding.problem, finding.by_download) == ("Altered", False)
    assert _shown(holder, plain) == (FileState.UNVERIFIED.value, "Altered")


def test_a_download_that_finds_the_file_altered_dates_only_the_mark_that_it_confirms(
    coordinators: CoordinatorsComputer,
) -> None:
    holder = coordinators.holder
    gps = _photo_with_gps(holder)
    altered, whole = [medium for medium in holder.media if medium != gps][:2]
    holder.shared_file(altered).write_bytes(photo("PNG"))
    holder.shared_file(whole).write_bytes(photo("PNG"))
    coordinators.check()
    checked = {medium: _finding_of(holder, medium) for medium in (altered, whole)}
    holder.shared_file(whole).write_bytes(holder.media[whole])
    holder.world.shell.later()

    coordinators.take()

    confirmed = _finding_of(holder, altered)
    assert confirmed.found_at == checked[altered].found_at
    assert confirmed.last_found_at == str(to_column(holder.world.shell.clock.now()))
    assert confirmed.last_found_at != checked[altered].last_found_at
    assert _finding_of(holder, whole).last_found_at == checked[whole].last_found_at


def test_a_restore_timed_before_a_download_that_finds_the_file_altered_leaves_the_checks_mark(
    coordinators: CoordinatorsComputer,
) -> None:
    holder = coordinators.holder
    plain = next(medium for medium in holder.media if medium != _photo_with_gps(holder))
    holder.shared_file(plain).write_bytes(photo("PNG"))
    coordinators.check()
    holder.world.shell.later()
    restored_at = str(to_column(holder.world.shell.clock.now()))
    holder.world.shell.later()

    coordinators.take()
    _restore_record_at(holder, plain, restored_at)

    assert _shown(holder, plain) == (FileState.UNVERIFIED.value, "Altered")
    assert _owner_of_the_mark(holder, plain) == "the check"


def test_a_restore_record_ends_the_mark_that_a_download_set_once_the_assignment_ended(
    holder: Holder,
) -> None:
    holder.record_whole()
    missing = next(iter(holder.media))
    holder.shared_file(missing).unlink()
    holder.take()
    holder.count_take()
    holder.prepare()
    assert _shown(holder, missing) == (FileState.UNVERIFIED.value, "Missing")
    holder.end_assignment()
    holder.shared_file(missing).write_bytes(holder.media[missing])

    _restore_record(holder, missing)
    holder.prepare()

    assert _shown(holder, missing) == (FileState.AVAILABLE.value, None)
    with holder.world.own.bound():
        assert StoreFindingRow.get_or_none() is None


def _restore_record(holder: Holder, medium: MediaId) -> None:
    """Hand Media the record that a coordinator's restore writes: the medium available, anew."""
    holder.world.shell.later()
    _restore_record_at(holder, medium, str(to_column(holder.world.shell.clock.now())))
    holder.world.shell.later()


def _restore_record_at(holder: Holder, medium: MediaId, restored_at: str) -> None:
    """Hand Media a restore's record that gives the medium available at the time of the restore."""
    with holder.world.own.bound():
        found = restore_rows.find_medium(medium)
    assert found is not None  # nosec B101 # The holder imported the card.
    changes: records.Body = {
        "file_state": FileState.AVAILABLE.value,
        "file_state_reason": None,
        "file_state_since": restored_at,
    }
    writer = records.RecordWriter(
        holder.world.outbox, holder.world.shell.clock, COORDINATORS_COMPUTER
    )
    writer.append_bodies(COORDINATOR, ("CardMedium", records.medium_body(*found, changes)))
    holder.world.shell.later()


def _shown(holder: Holder, medium: MediaId) -> tuple[str, str | None]:
    """Read the state and the reason that the row of a medium shows on this computer."""
    with holder.world.own.bound():
        row = MediaRow.get(MediaRow.id == str(medium))
    return row.file_state, row.file_state_reason


def test_a_silent_cloud_store_fails_the_download_and_stops_the_run_until_the_next(
    holder: Holder,
) -> None:
    first, *others = sorted(holder.assignments.batches[BATCH], key=str)
    holder.assignments.batches = {BATCH: {first}, SECOND_BATCH: set(others)}
    holder.take()
    holder.count_take()
    holder.take(holder=RITA, batch=SECOND_BATCH)
    holder.count_take(RITA, SECOND_BATCH)
    live = holder.world.ports.cloud
    holder.use(cloud=_silent_cloud(holder.shared))

    holder.prepare()

    # Ivo's download comes first by identifier, and Rita's waits behind the outage (UC-01 E9).
    assert holder.stored() == {}
    assert holder.downloads() == [TaskState.FAILED]
    assert holder.failures() == ["the cloud store does not answer, so the media wait for it"]

    holder.use(cloud=live)
    holder.prepare()

    assert holder.stored() == holder.media
    assert holder.downloads() == [TaskState.FAILED, TaskState.FINISHED, TaskState.FINISHED]


def _silent_cloud(shared: Path) -> RcloneCloudStore:
    """Point a cloud store at a remote control that no longer answers, as an outage leaves it."""
    folders = {FolderKind.SHARED_FOLDER: str(shared)}
    return RcloneCloudStore(silent_rclone_control(), folders, no_recorded_path)


def test_a_cancel_stops_the_download_after_its_file_and_the_next_run_brings_the_rest(
    holder: Holder,
) -> None:
    holder.use(store=_CancelsAtTheFirstFile(holder))
    holder.take()
    holder.count_take()

    holder.prepare()

    assert len(holder.stored()) == 1
    assert holder.downloads() == [TaskState.CANCELLED]

    holder.use(store=LocalMediaStore(holder.store, stored_paths(holder.world.own)))
    holder.prepare()

    assert holder.stored() == holder.media
    assert holder.downloads() == [TaskState.CANCELLED, TaskState.FINISHED]


def test_an_erased_medium_leaves_while_the_other_files_of_the_assignment_stay(
    holder: Holder,
) -> None:
    holder.take()
    holder.count_take()
    holder.prepare()
    erased = next(iter(holder.media))
    # An erasure of «Papelera» marks the medium so; its file leaves at the next update (D-956).
    with holder.world.own.transaction():
        MediaRow.update(file_state=FileState.ERASED.value).where(
            MediaRow.id == str(erased)
        ).execute()

    holder.prepare()

    assert holder.stored() == {m: c for m, c in holder.media.items() if m != erased}
    assert holder.downloads() == [TaskState.FINISHED]


@pytest.mark.parametrize(("role", "keeps"), [(Role.ANNOTATOR, False), (Role.COORDINATOR, True)])
def test_only_a_coordinator_s_computer_brings_a_retained_file(
    holder: Holder, role: Role, *, keeps: bool
) -> None:
    computers, people = holder.world.ports.computers, holder.world.ports.people
    assert isinstance(computers, FakeComputers)  # nosec B101 # The world builds these fakes.
    assert isinstance(people, FakePeople)  # nosec B101 # The world builds these fakes.
    computers.people[HIS_COMPUTER] = IVO
    people.give(IVO, role)
    retained = next(iter(holder.media))
    with holder.world.own.transaction():
        MediaRow.update(file_state=FileState.RETAINED.value).where(
            MediaRow.id == str(retained)
        ).execute()
    holder.take()
    holder.count_take()

    holder.prepare()

    assert (retained in holder.stored()) is keeps
    assert holder.downloads() == [TaskState.FINISHED]


def test_without_room_above_the_2_gb_floor_no_medium_arrives(holder: Holder) -> None:
    smallest = min(row.size_bytes for row in holder.world.media())
    holder.use(store=_NearlyFull(holder, MINIMUM_FREE_BYTES + smallest - 1))
    holder.take()
    holder.count_take()

    holder.prepare()

    assert holder.stored() == {}
    assert holder.downloads() == [TaskState.FAILED]
    assert holder.failures() == [
        f"{len(holder.media)} files did not arrive, because the computer keeps 2 GB free"
    ]


def test_room_for_the_largest_file_above_the_2_gb_floor_brings_every_medium(
    holder: Holder,
) -> None:
    largest = max(row.size_bytes for row in holder.world.media())
    holder.use(store=_NearlyFull(holder, MINIMUM_FREE_BYTES + largest))
    holder.take()
    holder.count_take()

    holder.prepare()

    assert holder.stored() == holder.media


def test_a_take_handed_twice_keeps_one_row_and_a_refused_take_leaves_none(
    holder: Holder,
) -> None:
    record = holder.take()
    with holder.world.own.transaction():
        TakeHandler(holder.world.own).handle(record, None)

    with holder.world.own.bound():
        assert TakenBatchRow.get_or_none(TakenBatchRow.id == str(record.identifier)) is not None

    refused = record.model_copy(update={"verdict": Verdict.NOT_COUNTED})
    with holder.world.own.transaction():
        TakeHandler(holder.world.own).handle(refused, None)

    with holder.world.own.bound():
        assert TakenBatchRow.get_or_none(TakenBatchRow.id == str(record.identifier)) is None


class _RefusesEveryFile(LocalMediaStore):
    """A local store whose disk refuses every file, as a folder without write permission does."""

    def receive_file(self, medium: MediaId, content: bytes) -> None:
        raise PermissionError(medium, content)


class _NearlyFull(LocalMediaStore):
    """A local store whose volume reports a fixed free room, as a nearly full disk does."""

    def __init__(self, holder: Holder, free: int) -> None:
        super().__init__(holder.store, stored_paths(holder.world.own))
        self._free = free

    def free_space(self) -> int:
        return self._free


class _CancelsAtTheFirstFile(LocalMediaStore):
    """A local store whose holder cancels the download once its first file arrives (UC-50 V1)."""

    def __init__(self, holder: Holder) -> None:
        super().__init__(holder.store, stored_paths(holder.world.own))
        self._holder = holder
        self._cancelled = False

    def receive_file(self, medium: MediaId, content: bytes) -> None:
        super().receive_file(medium, content)
        if self._cancelled:
            return
        self._cancelled = True
        world = self._holder.world
        running = next(
            task
            for task in world.tasks()
            if task.kind is TaskKind.DOWNLOAD and task.state is TaskState.RUNNING
        )
        world.shell.service.cancel_task(IVO, running.task)


def _registered(holder: Holder) -> FakeComputers:
    """Register Ivo's two computers and the coordinator's, as Synchronisation's file holds them."""
    computers = FakeComputers(
        people={HIS_COMPUTER: IVO, ANOTHER_COMPUTER: IVO, COORDINATORS_COMPUTER: COORDINATOR}
    )
    holder.use(computers=computers)
    return computers


def test_a_coordinator_s_assignment_brings_the_media_to_the_holder_s_computer(
    holder: Holder,
) -> None:
    _registered(holder)
    holder.take(key=COORDINATORS_COMPUTER, author=COORDINATOR)
    holder.count_take()

    holder.prepare()

    assert holder.stored() == holder.media
    assert holder.downloads() == [TaskState.FINISHED]


def test_a_coordinator_s_assignment_brings_nothing_to_her_own_computer(holder: Holder) -> None:
    _registered(holder)
    holder.use(key=COORDINATORS_COMPUTER)
    holder.take(key=COORDINATORS_COMPUTER, author=COORDINATOR)
    holder.count_take()

    holder.prepare()

    assert holder.stored() == {}


def test_his_take_on_his_other_computer_stays_on_that_computer(holder: Holder) -> None:
    _registered(holder)
    holder.take(key=ANOTHER_COMPUTER)
    holder.count_take()

    holder.prepare()

    assert holder.stored() == {}


def test_an_assignment_whose_signer_is_not_registered_yet_waits(holder: Holder) -> None:
    computers = _registered(holder)
    del computers.people[COORDINATORS_COMPUTER]
    holder.take(key=COORDINATORS_COMPUTER, author=COORDINATOR)
    holder.count_take()
    holder.prepare()

    assert holder.stored() == {}

    computers.people[COORDINATORS_COMPUTER] = COORDINATOR
    holder.prepare()

    assert holder.stored() == holder.media


def test_a_reassigned_or_cancelled_assignment_leaves_the_holder_s_computer(holder: Holder) -> None:
    _registered(holder)
    holder.take(key=COORDINATORS_COMPUTER, author=COORDINATOR)
    holder.count_take()
    holder.prepare()

    # Annotation closes his assignment as Reassigned, Cancelled or Handed back (UC-07 V1, V2).
    holder.end_assignment()
    holder.prepare()

    assert holder.stored() == {}


def _gone_after_his_assignment(holder: Holder, how: str) -> FakeComputers:
    """Bring a coordinator's assignment to Ivo's computer, then end his access there.

    His removal or his inactive status arrives while Annotation's fake still counts the
    assignment open, so only the end of his access stops the preparation.
    """
    computers = _registered(holder)
    holder.take(key=COORDINATORS_COMPUTER, author=COORDINATOR)
    holder.count_take()
    holder.prepare()
    if how == "deleted":
        computers.removed.add(IVO)
    else:
        computers.statuses[IVO] = PersonStatus.INACTIVE
    return computers


@pytest.mark.parametrize("how", ["deleted", "set-inactive"])
def test_a_holder_who_lost_access_erases_the_media_after_the_shared_folder_is_withdrawn(
    holder: Holder, how: str
) -> None:
    _gone_after_his_assignment(holder, how)
    # The delete or the inactive status withdraws the shared folder from his storage account
    # (UC-36 main-delete.2, main-update.2), so rclone no longer lists it.
    holder.shared.rename(holder.shared.with_name("withdrawn"))
    assert not holder.world.ports.cloud.reachable()

    erased = LocalCopy(holder.world.own, holder.world.ports).erase_if_access_lost()

    assert erased == len(holder.media)
    assert holder.stored() == {}


@pytest.mark.parametrize("how", ["deleted", "set-inactive"])
def test_a_holder_who_lost_access_downloads_none_of_the_erased_media_again(
    holder: Holder, how: str
) -> None:
    _gone_after_his_assignment(holder, how)
    LocalCopy(holder.world.own, holder.world.ports).erase_if_access_lost()

    # Where the storage cannot remove his share, the shared folder still lists for him.
    holder.prepare()

    assert holder.stored() == {}
    assert holder.downloads() == [TaskState.FINISHED]


def test_a_holder_made_active_again_downloads_the_media_again(holder: Holder) -> None:
    computers = _gone_after_his_assignment(holder, "set-inactive")
    LocalCopy(holder.world.own, holder.world.ports).erase_if_access_lost()
    holder.prepare()
    assert holder.stored() == {}

    # A role granted to him again makes him active, and his PACHA downloads the copy again
    # (UC-36 V3).
    computers.statuses[IVO] = PersonStatus.ACTIVE
    holder.prepare()

    assert holder.stored() == holder.media
    assert LocalCopy(holder.world.own, holder.world.ports).erase_if_access_lost() == 0


def test_a_retained_file_moves_to_the_coordinators_folder_through_rclone(
    coordinators: CoordinatorsComputer,
) -> None:
    holder, world = coordinators.holder, coordinators.holder.world
    plain = next(row for row in world.card_media() if not row.carries_gps)
    medium = MediaId(uuid.UUID(plain.id))
    selection = MediaSelection(media=frozenset({medium}), card=None, deployment=None)
    world.service.change_file_state(COORDINATOR, selection, FileState.RETAINED, "orden de un juez")
    history = world.outbox.waiting.history
    record = world.outbox.appended[-1]
    history.land(arrival(record, len(history.arrivals) + 1, Verdict.COUNTS))
    world.outbox.bus.catch_up()

    reach = SignedInReach(coordinators.store)
    RetainedFiles(world.own, world.ports).start(InlineApart(), reach, lambda: coordinators.store)

    assert not holder.shared_file(medium).exists()
    assert holder.file_under(coordinators.folder, medium).read_bytes() == holder.media[medium]
