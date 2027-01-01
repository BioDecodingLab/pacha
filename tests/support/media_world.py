"""Media in a folder of its own, with fakes for everything outside its file.

The world wires the real service, the real subscriber and the kernel's bus over the module's real
SQLite file, and the Desktop shell's real way to start a background task. Its outbox fake keeps
each record and hands it to the bus at once, as PACHA's start wires the real outbox, so a
command's rows appear only when the subscriber applies its records (D-1050, D-1056). The card
folders, the store and the Field register's visits are fakes behind the module's ports (C12 of
D-1066). The contract bindings and the tests of the import arrange their states here.
"""

# pylint: disable=too-many-lines  # Every fake of Media's outside parts sits beside its world.

import contextlib
import dataclasses
import datetime as dt
import uuid
from collections.abc import Callable, Iterator
from pathlib import Path, PurePosixPath
from typing import Final

from PIL import ExifTags

from pacha.desktop_shell.domain import BackgroundTask
from pacha.desktop_shell.store import all_tasks
from pacha.media.adapters import recorded_paths
from pacha.media.card_files import CameraTags, CardFile, FileReading, MediaDigests
from pacha.media.covered_media import CoveredMedia
from pacha.media.local_copy import stored_paths
from pacha.media.ports import MediaPorts
from pacha.media.service import MediaService
from pacha.media.store_paths import PathsAmong
from pacha.media.subscriber import MediaSubscriber
from pacha.media.tables import CardMediumRow, CardRow, MediaRow, SequenceRow, open_own_file
from pacha.shared_kernel.bus import RecordBus
from pacha.shared_kernel.dtos import (
    ArchiveSource,
    CardImportConfirmation,
    CardVisit,
    ClassificationTask,
    ControlPhotoOffer,
    DatasetVersionMark,
    ExportScope,
    ModelInUse,
    SharedFolder,
)
from pacha.shared_kernel.enumerations import (
    DeploymentState,
    MediaKind,
    TaskKind,
    TaskState,
    VisitAction,
)
from pacha.shared_kernel.errors import UnknownIdentifierError
from pacha.shared_kernel.files import OwnRows
from pacha.shared_kernel.identifiers import (
    BatchCode,
    BatchId,
    CameraId,
    CardId,
    ComputerKeyId,
    DeploymentId,
    MediaId,
    OrganisationId,
    PersonId,
    SequenceId,
    StationId,
    TaskId,
    VisitId,
)
from pacha.shared_kernel.records import (
    ArchiveId,
    Record,
    archive_named,
    card_named,
    make_record,
)
from pacha.shared_kernel.services import OUTBOX_FILE, OneFolder, RecordOutbox, Withdrawal
from pacha.shared_kernel.values import Interval, ListedDownload
from pacha.shared_kernel.views import Deployment, NightPlace, OwnerFile, TaskView, Visit
from tests.support.backup_places import FakeBackupDestination, FakeMediaCloud
from tests.support.bus import History, Waiting
from tests.support.desktop_shell import ShellSetup, shell_in
from tests.support.fake_people import FakePeople
from tests.support.field_register import ORGANISATION
from tests.support.held_copies import FakeHeldCopies
from tests.support.kept_digest import KeptDigest
from tests.support.media import (
    FakeAssignments,
    FakeComputers,
    FakeLocalWork,
    FakeMediaStore,
    FakeQueryViews,
    FakeSourceFolder,
)
from tests.support.media_samples import INVENTED_POSITION, exif, photo

KEY: Final = ComputerKeyId("b" * 64)
STATION: Final = StationId(uuid.UUID(int=21))
DEPLOYMENT: Final = DeploymentId(uuid.UUID(int=31))
CAMERA: Final = CameraId(uuid.UUID(int=41))
RETRIEVAL: Final = VisitId(uuid.UUID(int=51))
UTC_MINUS_5: Final = dt.timedelta(hours=-5)
SHARED_FOLDER: Final = SharedFolder(folder="media", shared_by="the organisation")
PERIOD: Final = Interval(
    dt.datetime(2025, 10, 1, 12, 0, tzinfo=dt.UTC), dt.datetime(2025, 11, 3, 20, 0, tzinfo=dt.UTC)
)
"""The deployment's period: from 1 October to 3 November 2025, an invented one."""
RETRIEVED_AT: Final = dt.datetime(2025, 11, 3, 20, 0, tzinfo=dt.UTC)


def local(year: int, month: int, day: int, hour: int = 0, minute: int = 0) -> dt.datetime:
    """Make a camera's local time, which carries no time zone, as a camera writes it.

    Args:
        year: The year.
        month: The month.
        day: The day.
        hour: The hour.
        minute: The minute.

    Returns:
        The time, without a zone.
    """
    return dt.datetime(year, month, day, hour, minute)  # noqa: DTZ001  # A camera writes no zone.


FIRST_PHOTO: Final = local(2025, 11, 2, 10, 0)
"""The camera's time of the first invented photo, local, as the camera writes it."""


@dataclasses.dataclass
class FakeOutbox:
    """Keeps each act's records and hands them to the bus, as PACHA's start wires the outbox.

    Attributes:
        waiting: The records made on this computer, which the bus reads as waiting.
        bus: The bus that hands the records to the subscriber.
        sent: The records that a synchronise sent, which left the outbox and cannot be taken back.
        appended: Every record that this computer appended, in order, whatever became of it.
    """

    waiting: Waiting
    bus: RecordBus
    sent: list[Record] = dataclasses.field(default_factory=list)
    appended: list[Record] = dataclasses.field(default_factory=list)

    def append(self, *records: Record) -> None:
        """Keep the records and hand them to the subscriber.

        Args:
            *records: The records of one act.
        """
        self.appended.extend(records)
        self.waiting.made.extend(records)
        self.bus.hand_on_waiting(records)

    def retract(self, records: list[Record]) -> Withdrawal:
        """Take back the records that still wait, and report those that a synchronise sent.

        Args:
            records: The records to take back.

        Returns:
            The records that waited and those that left, each in the order given.
        """
        waiting = {record.identifier for record in self.waiting.made}
        taken = [record for record in records if record.identifier in waiting]
        gone = {record.identifier for record in taken}
        self.waiting.made[:] = [r for r in self.waiting.made if r.identifier not in gone]
        left = tuple(record for record in records if record.identifier not in gone)
        return Withdrawal(taken_back=tuple(taken), sent=left)

    def send(self, count: int) -> list[Record]:
        """Send the oldest records, as a synchronise does: they leave the outbox for good.

        Args:
            count: How many of the oldest waiting records go.

        Returns:
            The records sent.
        """
        sent = self.waiting.made[:count]
        del self.waiting.made[:count]
        self.sent.extend(sent)
        return sent


@dataclasses.dataclass
class RealOutbox:
    """The kernel's real outbox, wrapped as PACHA's start wraps it: each append reaches the bus.

    Attributes:
        outbox: The kernel's RecordOutbox over its own SQLite file.
        waiting: The records made on this computer, which the bus reads as waiting.
        bus: The bus that hands the records to the subscriber.
        sent: The records that a synchronise sent, which left the outbox and cannot be taken back.
        appended: Every record that this computer appended, in order, whatever became of it.
    """

    outbox: RecordOutbox
    waiting: Waiting
    bus: RecordBus
    sent: list[Record] = dataclasses.field(default_factory=list)
    appended: list[Record] = dataclasses.field(default_factory=list)

    def append(self, *records: Record) -> None:
        """Write the records to the outbox's file, then hand them to the subscriber.

        Args:
            *records: The records of one act.
        """
        self.appended.extend(records)
        self.outbox.append(*records)
        self.waiting.made.extend(records)
        self.bus.hand_on_waiting(records)

    def retract(self, records: list[Record]) -> Withdrawal:
        """Withdraw the records from the outbox's file in one transaction, as PACHA's wrapper does.

        Args:
            records: The records to take back.

        Returns:
            The records that waited and those that a record file carried, in the order given.
        """
        withdrawal = self.outbox.withdraw(records)
        gone = {record.identifier for record in withdrawal.taken_back}
        self.waiting.made[:] = [r for r in self.waiting.made if r.identifier not in gone]
        return withdrawal

    def send(self, count: int) -> list[Record]:
        """Send the oldest records, as a synchronise does: they leave the outbox for good.

        Args:
            count: How many of the oldest waiting records go.

        Returns:
            The records sent.
        """
        sent = self.outbox.records_for(SHARED_FOLDER)[:count]
        self.outbox.remove(sent)
        self.sent.extend(sent)
        gone = {record.identifier for record in sent}
        self.waiting.made[:] = [r for r in self.waiting.made if r.identifier not in gone]
        return sent


@dataclasses.dataclass
# pylint: disable-next=too-many-instance-attributes  # One field per read that a test arranges.
class FakeCardVisits:
    """The Field register's visits and deployment, as a test sets them.

    Attributes:
        visit: The visit that took the card out.
        deployment: The deployment of that visit.
        visits: Every visit of the deployment, with its answers on the clock.
        moments: The time of each other visit that a test names.
        taking: The visit that took each card out in each other deployment, for a move.
        deployments: Each other deployment that a test names, by its identifier.
        surveys: The survey name of each deployment that has one.
        cameras: The camera record of each deployment; a deployment without one has none filled.
        entry_photos: The control photos attached to the visits' entries.
        tolerance: The organisation's tolerance for a clock on arrival.
        stations: The station of each code, which the folder name pattern reads.
        station_visits: The visits at each station, which an archive card takes its own from.
        visit_deployments: The deployment of each visit of another camera at a station (D-683).
        registered: False while the register holds no visit of the card's station (UC-14 V11).
        scope_offsets: The deployments that every export scope reaches, each with its offset.
        night_places: Where the sun is read for each deployment that a test measures; a deployment
            without one gives media with no night mark, as a station without a position does.
    """

    visit: CardVisit
    deployment: Deployment
    visits: dict[VisitId, Visit] = dataclasses.field(default_factory=dict)
    moments: dict[VisitId, CardVisit] = dataclasses.field(default_factory=dict)
    taking: dict[tuple[DeploymentId, CardId], VisitId] = dataclasses.field(default_factory=dict)
    deployments: dict[DeploymentId, Deployment] = dataclasses.field(default_factory=dict)
    surveys: dict[DeploymentId, str] = dataclasses.field(default_factory=dict)
    cameras: dict[DeploymentId, CameraTags] = dataclasses.field(default_factory=dict)
    entry_photos: list[ControlPhotoOffer] = dataclasses.field(default_factory=list)
    tolerance: dt.timedelta = dt.timedelta(minutes=30)
    stations: dict[str, StationId] = dataclasses.field(default_factory=dict)
    station_visits: dict[StationId, list[CardVisit]] = dataclasses.field(default_factory=dict)
    visit_deployments: dict[VisitId, Deployment] = dataclasses.field(default_factory=dict)
    registered: bool = True
    scope_offsets: dict[DeploymentId, dt.timedelta] = dataclasses.field(default_factory=dict)
    # Visits that get_visit knows by their identifier but that the station's list does not offer.
    identified: dict[VisitId, CardVisit] = dataclasses.field(default_factory=dict)

    def get_visit(self, visit: VisitId) -> CardVisit:
        """Give a visit that a test named or identified, else the one that took the card out.

        Args:
            visit: The visit's identifier.

        Returns:
            The visit.
        """
        return self.moments.get(visit) or self.identified.get(visit, self.visit)

    night_places: dict[DeploymentId, NightPlace] = dataclasses.field(default_factory=dict)

    def night_place_of(self, deployment: DeploymentId) -> NightPlace | None:
        """Give the place that the test set for the deployment, or None."""
        return self.night_places.get(deployment)

    def get_deployment(self, visit: VisitId) -> Deployment:
        """Give the deployment that the test set for the visit, or else the plain one.

        Args:
            visit: The visit's identifier.

        Returns:
            The deployment.
        """
        return self.visit_deployments.get(visit, self.deployment)

    def get_visits(self, deployment: DeploymentId) -> list[Visit]:
        """Give the visits that the test set.

        Args:
            deployment: The deployment, which the fake does not read.

        Returns:
            The visits.
        """
        del deployment
        return list(self.visits.values())

    def get_visits_by_id(self, deployment: DeploymentId) -> dict[VisitId, Visit]:
        """Give the visits that the test set, by their identifiers.

        Args:
            deployment: The deployment, which the fake does not read.

        Returns:
            The visits.
        """
        del deployment
        return dict(self.visits)

    def find_station(self, code: str) -> StationId | None:
        """Give the station that the test named for a code.

        Args:
            code: The station's code.

        Returns:
            The station, or None.
        """
        return self.stations.get(code)

    def find_visits(
        self, station: StationId | None, deployment: DeploymentId | None
    ) -> list[CardVisit]:
        """Give the visits that the test set at the folder's station, else the plain ones.

        Args:
            station: The folder's station, whose visits a test may set.
            deployment: The deployment she named, which the fake does not read.

        Returns:
            No visit while the register holds none, else the station's visits when the test set
            them, else the visit that took the card out and every other visit that a test named.
        """
        del deployment
        if not self.registered:
            return []
        if station is not None and station in self.station_visits:
            return list(self.station_visits[station])
        return [self.visit, *(v for v in self.moments.values() if v.visit != self.visit.visit)]

    def find_deployment(self, deployment: DeploymentId) -> Deployment:
        """Give a deployment that a test named, or else the visit's deployment.

        Args:
            deployment: The deployment's identifier.

        Returns:
            The deployment.
        """
        return self.deployments.get(deployment, self.deployment)

    def survey_name_of(self, deployment: DeploymentId) -> str | None:
        """Give the survey name that the test set for a deployment.

        Args:
            deployment: The deployment's identifier.

        Returns:
            The name, or None.
        """
        return self.surveys.get(deployment)

    def get_camera(self, deployment: DeploymentId) -> CameraTags:
        """Give the camera record that the test set for a deployment.

        Args:
            deployment: The deployment's identifier.

        Returns:
            The record's make, model and serial number.
        """
        return self.cameras.get(deployment, CameraTags())

    def entry_control_photos(self, deployment: DeploymentId) -> list[ControlPhotoOffer]:
        """Give the control photos of the visits' entries that the test set.

        Args:
            deployment: The deployment, which the fake does not read.

        Returns:
            The offers.
        """
        del deployment
        return list(self.entry_photos)

    def arrival_photo_tolerance(self) -> dt.timedelta:
        """Give the tolerance that the test set, 30 minutes unless it set another."""
        return self.tolerance

    def deployments_in(self, scope: ExportScope) -> dict[DeploymentId, dt.timedelta]:
        """Give the deployments that the test put in every scope."""
        del scope  # The fake reaches the same deployments for every scope.
        return dict(self.scope_offsets)

    def taking_out(self, deployment: DeploymentId, card: CardId) -> VisitId | None:
        """Give the visit that the test set for the card in the deployment, else None.

        Args:
            deployment: The deployment that the card moves to.
            card: The card.

        Returns:
            The visit, or None.
        """
        return self.taking.get((deployment, card))


def _latest_import(shell: ShellSetup, subject: CardId | ArchiveId) -> BackgroundTask:
    """Find the import that started last of those that name a card or an archive in the list.

    An archive's import names each of its cards too, so a card of an archive finds the archive's
    task (MQ18, MQ19 in docs/design/media.md).
    """
    rows = shell.own.connection.execute(
        "SELECT task FROM task_works_on WHERE works_on = ?", (str(subject),)
    )
    naming = {uuid.UUID(str(task)) for (task,) in rows}
    imports = [
        task
        for task in all_tasks(shell.own.connection)
        if task.kind in {TaskKind.IMPORT, TaskKind.ARCHIVE_IMPORT} and task.task in naming
    ]
    if not imports:
        message = f"this computer lists no import of {subject}"
        raise UnknownIdentifierError(message)
    # Two imports of one instant go by their identifiers, as in the shell's view.
    return max(imports, key=lambda task: (task.started_at, str(task.task)))


@dataclasses.dataclass
class FakeCardWork:
    """The models' run and the import's task of a card, as Models and the shell would give them.

    Attributes:
        shell: The Desktop shell, whose list holds the import's task.
        models: The models in use that classify a card's sequences on this computer.
    """

    shell: ShellSetup
    models: tuple[ModelInUse, ...] = ()

    def classification_of(self, card: CardId) -> ClassificationTask:
        """Give the run of the models in use over a card, with the import's task as its task.

        Args:
            card: The card's identifier.

        Returns:
            The run, which classifies no sequence until a test names models.
        """
        task = _latest_import(self.shell, card).task
        return ClassificationTask(task=task, models=self.models, sequence_count=0)

    def import_task_of(self, card_label: str) -> TaskId:
        """Give the task of the card's latest import in the shell's list.

        Args:
            card_label: The card's name, from its folder.

        Returns:
            The task.
        """
        return _latest_import(self.shell, card_named(card_label)).task

    def standing_of(self, task: TaskId) -> tuple[TaskKind, TaskState] | None:
        """Give the kind and the state of a task in the shell's list, or None when it holds none.

        The shell's view gives the state that the task's module reported last. A cancel or a
        dismissal that the module has not taken yet shows in the list alone.
        """
        return self._list().standing_of(task)

    def unfinished_downloads(self) -> list[ListedDownload]:
        """Give the downloads of the shell's list that have not finished, as its view gives them."""
        return self._list().unfinished_downloads()

    def _list(self) -> TaskView:
        ((_, _, path),) = self.shell.own.connection.execute("PRAGMA database_list")
        return TaskView(OwnerFile(Path(path)))


@dataclasses.dataclass
class FakeChangeViews:
    """What other modules hold about changed media, as a test sets it.

    Attributes:
        shell: The Desktop shell, whose list holds the import tasks of the cards and archives.
        authors: The people who answered each sequence.
        codes: The code of each batch.
        protected: The deployments whose station is protected.
        marks: The marks of the dataset versions, each with its media now at another station.
    """

    shell: ShellSetup
    authors: dict[SequenceId, frozenset[PersonId]] = dataclasses.field(default_factory=dict)
    codes: dict[BatchId, BatchCode] = dataclasses.field(default_factory=dict)
    protected: set[DeploymentId] = dataclasses.field(default_factory=set)
    marks: tuple[DatasetVersionMark, ...] = ()

    def authors_of(self, sequence: SequenceId) -> frozenset[PersonId]:
        """Give the authors that the test set for the sequence, else nobody."""
        return self.authors.get(sequence, frozenset())

    def code_of(self, batch: BatchId) -> BatchCode:
        """Give the code that the test set for the batch.

        Raises:
            UnknownIdentifierError: When the test set no code, as for a batch that Annotation lacks.
        """
        if batch not in self.codes:
            message = f"the test set no code for the batch {batch}"
            raise UnknownIdentifierError(message)
        return self.codes[batch]

    def station_protected(self, deployment: DeploymentId) -> bool:
        """Tell whether the test protected the deployment's station.

        The fake knows only the protected deployments. It therefore answers False for a deployment
        that the register lacks, which the adapter refuses. In the running core,
        ``get_media_move_result``, the one caller, looks the deployment up first, and that read
        refuses it.
        """
        return deployment in self.protected

    def dataset_marks(self, media: frozenset[MediaId]) -> tuple[DatasetVersionMark, ...]:
        """Give the marks that the test set, each with its media among those asked for."""
        named = [(mark, mark.media_now_elsewhere & media) for mark in self.marks]
        return tuple(
            mark.model_copy(update={"media_now_elsewhere": moved}) for mark, moved in named if moved
        )

    def import_started_at(self, card_label: str) -> dt.datetime:
        """Give the start of the card's latest import in the shell's list, an archive's too."""
        return _latest_import(self.shell, card_named(card_label)).started_at

    def archive_task_of(self, source: ArchiveSource) -> TaskId:
        """Give the task of the archive's latest import in the shell's list."""
        return _latest_import(self.shell, archive_named(source)).task


@dataclasses.dataclass
class FakeOrganisation:
    """The organisation of the data folder and its default grouping interval, as a test sets them.

    Attributes:
        organisation: The organisation's identifier.
        grouping_interval: The default grouping interval (D-260).
        bin_days: The days that a file waits in «Papelera» (D-968).
    """

    organisation: OrganisationId = ORGANISATION
    grouping_interval: dt.timedelta = dt.timedelta(seconds=30)
    bin_days: int = 30

    def current(self) -> OrganisationId:
        """Give the organisation.

        Returns:
            Its identifier.
        """
        return self.organisation

    def get_default_grouping_interval(self) -> dt.timedelta:
        """Give the default grouping interval.

        Returns:
            The interval.
        """
        return self.grouping_interval

    def recycle_bin_days(self) -> int:
        """Give the days that a file waits in «Papelera».

        Returns:
            The setting.
        """
        return self.bin_days


class WatchedStore(FakeMediaStore):
    """A fake store that tells a test when a file has been copied, so it can act between files.

    Attributes:
        copied: How many files the store copied so far.
        after_copy: What to do after each copy, with the count; None to do nothing.
        spoiled: The paths of the files whose copy fails its check.
    """

    def __init__(
        self,
        source: FakeSourceFolder,
        paths: Callable[[MediaId], PurePosixPath | None],
        paths_among: PathsAmong | None = None,
    ) -> None:
        """Start empty, with nothing to do after a copy.

        Args:
            source: The fake card folders whose files the store copies.
            paths: Gives the path of each medium's file inside the store.
            paths_among: Gives the paths of many media at once, as FakeMediaStore takes it.
        """
        super().__init__(source, paths, paths_among)
        self.copied = 0
        self.after_copy: Callable[[int], None] | None = None
        self.spoiled: set[str] = set()

    def copy_file(self, file: CardFile, card_folder: str, path: PurePosixPath) -> bool:
        """Copy a file as the fake does, then run the test's hook.

        Args:
            file: The file.
            card_folder: The card folder's path.
            path: The path of the copy inside the store.

        Returns:
            Whether the copy matched the file's fingerprint.
        """
        # A spoiled file fails its check, as a copy cut short does (UC-14 E3.1).
        matched = super().copy_file(file, card_folder, path) and file.file not in self.spoiled
        self.copied += 1
        if self.after_copy is not None:
            self.after_copy(self.copied)
        return matched


def deployment_view(
    period: Interval[dt.datetime] = PERIOD, *, deleted_at: dt.datetime | None = None
) -> Deployment:
    """Make the view of an invented deployment in UTC-5, such as the Andes use.

    Args:
        period: The deployment's period.
        deleted_at: When another computer deleted it, or None.

    Returns:
        The view.
    """
    return Deployment(
        code="CAM03",
        period=period,
        utc_offset=UTC_MINUS_5,
        camera_delay=None,
        capture_setting=None,
        camera_height=None,
        camera_tilt=None,
        camera_heading=None,
        detection_distance=None,
        angle_of_view_degrees=None,
        marked_area_square_metres=None,
        setup_by=None,
        no_media_reason=None,
        state=DeploymentState.ACTIVE,
        end_cause=None,
        trap_nights=0,
        covered_trap_nights=0,
        feature_type=None,
        bait_use=False,
        timestamp_issues=False,
        deleted_at=deleted_at,
    )


def _outbox_for(
    stack: contextlib.ExitStack, folder: Path, own: OwnRows, *, real: bool
) -> "FakeOutbox | RealOutbox":
    """Wire the bus and the subscriber over the module's file, and give the outbox that feeds it.

    Args:
        stack: The stack that closes the real outbox's file at the end of the world.
        folder: The data folder of the test.
        own: The module's own file.
        real: Whether to open the kernel's real outbox in place of the fake.

    Returns:
        The outbox whose append reaches the subscriber.
    """
    history = History()
    waiting = Waiting(history)
    bus = RecordBus(history, waiting)
    bus.subscribe(MediaSubscriber(own).subscriber)
    if not real:
        return FakeOutbox(waiting, bus)
    outbox = stack.enter_context(RecordOutbox(folder / OUTBOX_FILE, OneFolder(SHARED_FOLDER)))
    return RealOutbox(outbox, waiting, bus)


def invented_visits() -> FakeCardVisits:
    """Make the visit that took an invented card out, with its deployment, as the register does.

    Returns:
        The reads of the Field register.
    """
    return FakeCardVisits(
        CardVisit(
            visit=RETRIEVAL,
            action=VisitAction.RETRIEVAL,
            moment=RETRIEVED_AT,
            camera=CAMERA,
            deployment=DEPLOYMENT,
            deployment_state=DeploymentState.ACTIVE,
            station="CAM03",
        ),
        deployment_view(),
        stations={"CAM03": STATION},
    )


def plain_confirmation(card_folder: str, **changes: object) -> CardImportConfirmation:
    """Make what a coordinator confirms for a card: 30 seconds and nothing else.

    Args:
        card_folder: The card folder's path.
        **changes: Fields to set in place of the plain ones.

    Returns:
        The confirmation.
    """
    plain = CardImportConfirmation(
        card_folder=card_folder,
        visit=RETRIEVAL,
        grouping_interval=dt.timedelta(seconds=30),
        time_lapse=False,
        camera_details=None,
        excluded_files=frozenset(),
        file_placements=(),
        control_photo_times=(),
        arrival_photo_answers=(),
        files_without_time=None,
    )
    return plain.model_copy(update=changes)


def jpeg(taken: dt.datetime, *, gps: bool = False, serial: str | None = None) -> bytes:
    """Make an invented photo that its camera dated at a time; each call gives other bytes.

    Args:
        taken: The camera's local time.
        gps: Whether the photo carries an invented GPS position.
        serial: Another camera's serial number, in place of the invented camera's.

    Returns:
        The JPEG's bytes.
    """
    tags = exif(
        time=taken.strftime("%Y:%m:%d %H:%M:%S"), position=INVENTED_POSITION if gps else None
    )
    if serial is not None:
        tags.get_ifd(ExifTags.IFD.Exif)[ExifTags.Base.BodySerialNumber] = serial
    return photo("JPEG", tags=tags)


def burst(first: dt.datetime, gaps: list[int], *, gps: bool = False) -> dict[str, bytes]:
    """Make the photos of a card, one every given number of seconds after the one before.

    Args:
        first: The camera's time of the first photo.
        gaps: The seconds from each photo to the next; one photo more than the gaps.
        gps: Whether the photos carry GPS.

    Returns:
        The photos by their path in the card folder, numbered as a camera does.
    """
    moment, files = first, {}
    for number, gap in enumerate([*gaps, 0], start=1):
        files[f"DCIM/100MEDIA/IMG_{number:04d}.JPG"] = jpeg(moment, gps=gps)
        moment += dt.timedelta(seconds=gap)
    return files


@dataclasses.dataclass
# pylint: disable-next=too-many-instance-attributes  # One field per fake that a test arranges.
class MediaWorld:
    """Media of one test: its file, its service and its fakes.

    Attributes:
        folder: The data folder of the test.
        own: The module's own file.
        service: The service under test.
        outbox: The outbox fake, which holds every record made.
        source: The fake card folders.
        store: The fake local store.
        shell: The Desktop shell, whose list holds the import's task.
        reads: The Field register's visits and deployment.
        destination: The fake backup places.
        cloud: The fake cloud store.
        coordinator: The coordinator who opened PACHA, whose access the shell holds.
        ports: The ports that the service was given, which a test may change for its own service.
        people: The people whom the organisation holds, which a test gives her roles.
        queries: What the other modules' views answer to the queries on media.
        digest: The digest of the module's file, kept until the file changes.
    """

    folder: Path
    own: OwnRows
    service: MediaService
    outbox: "FakeOutbox | RealOutbox"
    source: FakeSourceFolder
    store: WatchedStore
    shell: ShellSetup
    reads: FakeCardVisits
    destination: FakeBackupDestination
    cloud: FakeMediaCloud
    coordinator: PersonId
    ports: MediaPorts
    people: FakePeople
    queries: FakeQueryViews
    digest: KeptDigest = dataclasses.field(init=False)

    def __post_init__(self) -> None:
        """Keep a digest of this world's own file, which no other world reads."""
        self.digest = KeptDigest(self.own)

    @classmethod
    @contextlib.contextmanager
    # pylint: disable-next=too-many-locals  # One local per fake that the world hands to its test.
    def open(
        cls, folder: Path, *, real_outbox: bool = False, key: ComputerKeyId = KEY
    ) -> Iterator["MediaWorld"]:
        """Open a fresh world in a folder, and close its files at the end.

        Args:
            folder: A folder of the test's own.
            real_outbox: Whether the records go to the kernel's real outbox, in its own SQLite
                file, in place of the fake that keeps them in memory.
            key: The key of the world's computer, which signs every record that it makes.

        Yields:
            The world.
        """
        (folder / "media").mkdir(parents=True, exist_ok=True)
        (folder / "shell").mkdir(parents=True, exist_ok=True)
        with contextlib.ExitStack() as stack:
            own = stack.enter_context(open_own_file(folder / "media"))
            shell = stack.enter_context(shell_in(folder / "shell"))
            outbox = _outbox_for(stack, folder, own, real=real_outbox)
            source = FakeSourceFolder()
            store = WatchedStore(source, recorded_paths(own), stored_paths(own))
            reads = invented_visits()
            destination = FakeBackupDestination()
            cloud = FakeMediaCloud(paths=recorded_paths(own))
            people = FakePeople()
            queries = FakeQueryViews()
            record_files = FakeHeldCopies()
            reads.station_visits[STATION] = [reads.visit]
            ports = MediaPorts(
                outbox=outbox,
                clock=shell.clock,
                key=key,
                source=source,
                store=store,
                work=shell.work,
                visits=reads,
                cloud=cloud,
                organisations=FakeOrganisation(),
                destination=destination,
                card_work=FakeCardWork(shell),
                assignments=FakeAssignments(),
                changes=FakeChangeViews(shell),
                computers=FakeComputers(),
                people=people,
                in_store=CoveredMedia(own),
                held_copies=record_files,
                held_copy_bytes=record_files,
                local_work=FakeLocalWork(),
                queries=queries,
            )
            service = MediaService(own, ports)
            yield cls(
                folder,
                own,
                service,
                outbox,
                source,
                store,
                shell,
                reads,
                destination,
                cloud,
                shell.member,
                ports,
                people,
                queries,
            )

    def confirmation(self, card_folder: str, **changes: object) -> CardImportConfirmation:
        """Make what a coordinator confirms for a card: 30 seconds and nothing else.

        Args:
            card_folder: The card folder's path.
            **changes: Fields to set in place of the plain ones.

        Returns:
            The confirmation.
        """
        return plain_confirmation(card_folder, **changes)

    def import_card(self, card_folder: str, **changes: object) -> None:
        """Import a card as its coordinator, with the plain confirmation.

        Args:
            card_folder: The card folder's path.
            **changes: Fields of the confirmation to set.
        """
        self.service.import_card(self.coordinator, self.confirmation(card_folder, **changes))

    def cancel_import_at(self, count: int) -> None:
        """Make the import's task end with a cancel in the list once the store copied a file.

        Args:
            count: The number of files copied when the person cancels.
        """

        def cancel(copied: int) -> None:
            if copied != count:
                return
            running = next(
                task
                for task in self.tasks()
                if task.kind is TaskKind.IMPORT and task.state is TaskState.RUNNING
            )
            self.shell.service.cancel_task(self.coordinator, running.task)

        self.store.after_copy = cancel

    def hold(self, record_type: str, sequence: SequenceId, **body: str) -> Record:
        """Hand Media one of Annotation's records that holds a sequence, as another computer sends.

        Args:
            record_type: Answer, BatchMembership or HeldField.
            sequence: The sequence that the record names.
            **body: The other keys of the body, such as ``batch``.

        Returns:
            The record, which the bus handed to the subscriber as waiting.
        """
        record = make_record(
            self.shell.clock,
            record_type=record_type,
            version=1,
            author=self.coordinator,
            key=KEY,
            body={"sequence": str(sequence), **body},
        )
        self.outbox.bus.hand_on_waiting([record])
        return record

    def change_views(self) -> FakeChangeViews:
        """Give the fake of the other modules' views that the change queries read."""
        views = self.ports.changes
        assert isinstance(views, FakeChangeViews), "MediaWorld.open gives the fake"
        return views

    def tasks(self) -> list[BackgroundTask]:
        """Read the shell's list of background tasks as the shell keeps it."""
        return all_tasks(self.shell.own.connection)

    def failure_of(self, task: BackgroundTask) -> str:
        """Read why the shell's list says a task failed.

        Args:
            task: A task of the list.

        Returns:
            The reason that the module gave when it failed the task.
        """
        row = self.shell.own.connection.execute(
            "SELECT failure FROM background_task WHERE id = ?", (str(task.task),)
        ).fetchone()
        return str(row[0])

    def media(self) -> list[MediaRow]:
        """Read the media rows, in the order of their file names."""
        with self.own.bound():
            return list(MediaRow.select().join(CardMediumRow, on=MediaRow.id == CardMediumRow.id))

    def media_by_name(self) -> dict[str, MediaRow]:
        """Read the media rows by the name of their card file."""
        names = {row.id: row.file_name for row in self.card_media()}
        return {names[row.id]: row for row in self.media()}

    def card_media(self) -> list[CardMediumRow]:
        """Read the card media rows, in the order of their file names."""
        with self.own.bound():
            return list(CardMediumRow.select().order_by(CardMediumRow.file_name))

    def cards(self) -> list[CardRow]:
        """Read the card rows."""
        with self.own.bound():
            return list(CardRow.select())

    def sequences(self) -> list[SequenceRow]:
        """Read the sequence rows."""
        with self.own.bound():
            return list(SequenceRow.select())

    def snapshot(self, *, with_list: bool = True) -> bytes:
        """Digest the module's file, the records waiting, the store and the shell's list.

        The rows of the file are digested again only when the file changed (KeptDigest).

        Args:
            with_list: Whether the digest includes the shell's list of background work, which an
                import changes even when it changes nothing else, as it lists its own task.

        Returns:
            The digest's text.
        """
        digest = self.digest.current()
        copies = sorted(str(path) for path in self.store.copies)
        waiting = [str(record.identifier) for record in self.outbox.waiting.made]
        listed = self.shell.snapshot().decode() if with_list else ""
        return f"{digest}|{copies}|{waiting}|{listed}".encode()


def invented_file(name: str, taken: dt.datetime | None, seed: int = 0) -> CardFile:
    """Make a file of an invented card without any bytes, for tests of rules that read none.

    Args:
        name: The file's path inside the card folder.
        taken: The camera's local time, or None for a file without a readable time.
        seed: A number that makes the file's fingerprint differ from another's.

    Returns:
        The file, whose digests the seed fixes.
    """
    return CardFile(
        file=name,
        file_name=name.rsplit("/", maxsplit=1)[-1],
        size_bytes=10,
        file_system_time=local(2025, 11, 5, 8, 0),
        digests=MediaDigests(seed.to_bytes(32, "big"), b"\0" * 20, b"\0" * 16, b"\0" * 20),
        reading=FileReading(
            kind=MediaKind.STILL,
            time=taken,
            duration=None,
            camera=CameraTags(),
            carries_gps=False,
            unreadable=None,
        ),
    )
