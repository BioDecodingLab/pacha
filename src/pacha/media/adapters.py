"""The adapters of Media on this computer, and the table of the port that each serves.

CardFolder reads a card folder on this computer through the readers, LocalMediaStore keeps the
local copies of the media, one folder per card (TC-11), RegisterVisits reads the Field
register's visits through its views, and ModelsAndShellCardWork reads what Models and datasets
and the Desktop shell do with an imported card. Each adapter serves one protocol of ports.py, and
a test plugs a fake in behind the same protocol (C12 of D-1066).
"""

import datetime as dt
import os
import shutil
import stat
import tempfile
from collections.abc import Callable, Collection, Mapping
from concurrent.futures import ThreadPoolExecutor
from contextlib import AbstractContextManager
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Final

from pacha.media.archive import first_photo, marks_card_folder
from pacha.media.backup_destination import RemoteControl
from pacha.media.card_files import CameraTags, CardFile, MediaDigests, fingerprint_of
from pacha.media.change_views import OwnersChangeViews
from pacha.media.cloud_store import RcloneCloudStore
from pacha.media.copies import CopyAhead, HiddenCopy
from pacha.media.covered_media import CoveredMedia
from pacha.media.domain import ArchiveFolder, ArchiveTree
from pacha.media.ports import (
    Assignments,
    CardCopier,
    CardVisits,
    CardWork,
    ChangeViews,
    CloudStore,
    MediaInStore,
    MediaStore,
    SourceFolder,
)
from pacha.media.readers import reader_for
from pacha.media.records import recorded_path
from pacha.media.shared_copies import shared_copy_fingerprint
from pacha.media.store_paths import MediumPaths, PathsAmong, store_path
from pacha.media.store_ports import StoreListing
from pacha.shared_kernel.dtos import (
    ArchiveSource,
    CardVisit,
    ClassificationTask,
    ControlPhotoOffer,
    ExportScope,
)
from pacha.shared_kernel.enumerations import (
    CardProblem,
    FolderKind,
    StorageProblem,
    TaskKind,
    TaskState,
)
from pacha.shared_kernel.files import Module, OwnRows
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    BatchId,
    CardId,
    DeploymentId,
    FieldOfASequenceId,
    MediaId,
    PersonId,
    SequenceId,
    StationId,
    TaskId,
    VisitId,
)
from pacha.shared_kernel.paths import inside, joined
from pacha.shared_kernel.values import ListedDownload
from pacha.shared_kernel.views import (
    AssignmentView,
    BatchView,
    CameraView,
    Deployment,
    DeploymentView,
    InferenceRunView,
    NightPlace,
    OrganisationView,
    OwnerFile,
    StationView,
    SurveyView,
    TaskView,
    Visit,
    VisitView,
)

MEDIA_STORE_FOLDER: Final = "media"
"""The folder of Media's local store inside the data folder, with one folder per card (TC-11).

The design names no place for the store. The data folder already holds every file that the core
keeps on this computer, so the store lies beside Media's own file, and an uninstall that keeps
the data keeps the media too (D-1074)."""

READ_WORKERS: Final = 4
"""The files read at once: one per core of the reference laptop (TC-4)."""

# Windows marks the files that it and other programs add to a card as hidden or as system files.
_HIDDEN_ATTRIBUTES: Final = stat.FILE_ATTRIBUTE_HIDDEN | stat.FILE_ATTRIBUTE_SYSTEM


def is_hidden(name: str, attributes: int) -> bool:
    """Tells whether a file or folder of a card is hidden, so that no camera wrote it.

    A camera names its files with letters and digits, while macOS and Linux hide a name that
    starts with a dot and Windows marks its own files hidden or system. Those files, such as a
    trash folder or a thumbnail cache, are no media of the card.

    Args:
        name: The file's or folder's name.
        attributes: Its Windows file attributes, or 0 on other systems.

    Returns:
        True when the name starts with a dot or the attributes mark it hidden or system.
    """
    return name.startswith(".") or bool(attributes & _HIDDEN_ATTRIBUTES)


def card_paths(card_folder: Path) -> list[PurePosixPath]:
    """Lists the path of every visible file of a card folder and of its folders, in order.

    Links are left out, because a camera writes none and a link could lead outside the card.

    Args:
        card_folder: The card folder on this computer.

    Returns:
        The paths inside the card folder, sorted, such as ``DCIM/100MEDIA/IMG_0042.JPG``.

    Raises:
        OSError: When the card folder or one of its folders cannot be listed (UC-14 E18).
    """
    found: list[PurePosixPath] = []
    pending = [PurePosixPath()]
    while pending:
        folder = pending.pop()
        with os.scandir(joined(card_folder, folder)) as entries:
            for entry in entries:
                attributes = getattr(entry.stat(follow_symlinks=False), "st_file_attributes", 0)
                if is_hidden(entry.name, attributes):
                    continue
                if entry.is_dir(follow_symlinks=False):
                    pending.append(folder / entry.name)
                elif entry.is_file(follow_symlinks=False):
                    found.append(folder / entry.name)
    return sorted(found)


def read_card_file(card_folder: Path, file: PurePosixPath) -> CardFile:
    """Reads one file of a card: its bytes once, then its digests and its reader's findings.

    Args:
        card_folder: The card folder on this computer.
        file: The file's path inside the card folder.

    Returns:
        The file's reading.

    Raises:
        OSError: When the file cannot be read, such as a card pulled out of its reader.
    """
    path = joined(card_folder, file)
    content = path.read_bytes()
    modified = dt.datetime.fromtimestamp(path.stat().st_mtime, tz=dt.UTC)
    reading = reader_for(file.name).read(content)
    return CardFile(
        file=str(file),
        file_name=file.name,
        size_bytes=len(content),
        # The file system's time stands in for a missing camera time, which has no time zone
        # either, so it keeps this computer's local clock time (UC-14 E5).
        file_system_time=modified.astimezone().replace(tzinfo=None),
        digests=MediaDigests.of(content),
        reading=reading,
        shared_copy=shared_copy_fingerprint(content) if reading.carries_gps else None,
    )


def _attributes(entry: os.DirEntry[str]) -> int:
    """Give the Windows attributes of an entry, or none on the other systems."""
    return int(getattr(entry.stat(follow_symlinks=False), "st_file_attributes", 0))


def _archive_folder(folder: Path, parents: tuple[str, ...]) -> ArchiveFolder:
    """Read one card folder of an archive: its files' count and size, and its first photo's time."""
    paths = card_paths(folder)
    photo = first_photo(paths)
    reading = None
    if photo is not None:
        reading = reader_for(photo.name).read(joined(folder, photo).read_bytes())
    return ArchiveFolder(
        folder=str(folder),
        name=folder.name,
        parents=parents,
        file_count=len(paths),
        size_bytes=sum(joined(folder, path).stat().st_size for path in paths),
        first_photo_time=None if reading is None else reading.time,
        first_photo_serial=None if reading is None else reading.camera.serial_number,
    )


class CardFolder:
    """Serves SourceFolder from a card folder on this computer, such as a card in its reader."""

    def __init__(self, workers: int = READ_WORKERS) -> None:
        """Keeps how many files to read at once.

        Args:
            workers: The number of files read at once; the Rust digests and the readers release
                Python's interpreter lock, so threads read files in parallel.
        """
        self._workers = workers

    def files(self, card_folder: str) -> list[CardFile]:
        """Reads every visible file of a card folder, in the order of their paths.

        Args:
            card_folder: The card folder on this computer.

        Returns:
            One CardFile for each file.

        Raises:
            OSError: When the card folder, or a file in it, cannot be read (UC-14 E18).
        """
        folder = Path(card_folder)
        paths = card_paths(folder)
        with ThreadPoolExecutor(max_workers=self._workers) as pool:
            return list(pool.map(lambda file: read_card_file(folder, file), paths))

    def read_tree(self, source: ArchiveSource) -> ArchiveTree:
        """Reads the card folders of an archive on this computer, one photo each (UC-14 V9.2).

        A card folder is the first folder on the way down that holds a photo, a clip or a
        camera's DCIM folder; everything under it belongs to the card. Any other file, such as
        a spreadsheet beside the card folders, marks no card. The adapter reads the top folder
        on this computer, whatever the location says (MI29 in docs/design/media.md).

        Args:
            source: The archive's location and top folder.

        Returns:
            The card folders, in the order of their paths.

        Raises:
            OSError: When the top folder or a folder under it cannot be listed (UC-14 E14).
        """
        top = Path(source.top_folder)
        found: list[ArchiveFolder] = []
        pending: list[tuple[Path, tuple[str, ...]]] = [(top, ())]
        while pending:
            folder, parents = pending.pop()
            with os.scandir(folder) as scanned:
                entries = [
                    entry
                    for entry in scanned
                    if not is_hidden(entry.name, _attributes(entry)) and not entry.is_symlink()
                ]
            if any(marks_card_folder(entry.name, is_folder=entry.is_dir()) for entry in entries):
                found.append(_archive_folder(folder, parents))
                continue
            below = parents if folder == top else (*parents, folder.name)
            pending.extend((Path(entry.path), below) for entry in entries if entry.is_dir())
        return ArchiveTree(tuple(sorted(found, key=lambda card: card.folder)))

    def problem(self, card_folder: str) -> CardProblem:
        """Says why a card folder cannot be read: always unreadable.

        This computer cannot tell a lost card from a broken one, since neither gives a folder it
        can read. Only the coordinator knows that a card is lost, and records it (UC-13 V12).

        Args:
            card_folder: The card folder that could not be read.

        Returns:
            Unreadable.
        """
        del card_folder
        return CardProblem.UNREADABLE

    def storage_problem(self, source: ArchiveSource) -> StorageProblem:
        """Says why a storage provider refuses an archive, once a task builds its client.

        Args:
            source: The archive's location and top folder.

        Raises:
            NotImplementedError: Always, until a task builds a storage provider's client (UC-14
                E14).
        """
        del source
        message = "get_storage_problem says why a storage provider refuses an archive"
        raise NotImplementedError(message)


class LocalMediaStore:
    """Serves MediaStore from a folder on this computer, which holds one folder per card (TC-11)."""

    def __init__(self, root: Path, paths_among: PathsAmong) -> None:
        """Opens the store's folder, and creates it when it does not exist yet.

        Args:
            root: The folder of the local store.
            paths_among: Gives the paths of some media's files inside the store, as the import
                recorded them.
        """
        root.mkdir(parents=True, exist_ok=True)
        self._root = root
        self._paths_among = paths_among

    def free_space(self) -> int:
        """Gives the free bytes of the volume that holds the store.

        Returns:
            The free bytes that this computer's user may write.
        """
        return shutil.disk_usage(self._root).free

    def copy_file(self, file: CardFile, card_folder: str, path: PurePosixPath) -> bool:
        """Copies a file of a card folder to a path of the store, and checks the copy (D-584).

        The copy reaches the disk under a hidden name, as stage_file writes it, and then takes
        its final name, so the store never shows a half-written or altered copy.

        Args:
            file: The file, as the card folder's reading gave it.
            card_folder: The card folder on this computer.
            path: The path that the medium's record carries.

        Returns:
            True when the copy's fingerprint equals the file's fingerprint.

        Raises:
            OSError: When the card or the store cannot be read or written.
            ValueError: When this computer reads the path outside the store.
        """
        staged = self.stage_file(file, card_folder, path)
        if staged is None:
            return False
        staged.keep(path)
        return True

    def stage_file(
        self, file: CardFile, card_folder: str, beside: PurePosixPath
    ) -> HiddenCopy | None:
        """Copies a file of a card folder under a hidden name in the store, and checks the copy.

        The copy reads the file once and checks the bytes it writes by their SHA-256 alone, the
        fingerprint. Bytes that differ from the reading of the card write nothing. The hidden copy
        reaches the disk before this returns, and takes its final name only through keep.

        Args:
            file: The file, as the card folder's reading gave it.
            card_folder: The card folder on this computer.
            beside: A path of the store in whose folder the hidden copy waits. The copy's own path
                may differ from it in the file's name alone.

        Returns:
            The hidden copy, or None when the bytes differ from the file's fingerprint.

        Raises:
            OSError: When the card or the store cannot be read or written.
            ValueError: When this computer reads the path outside the store.
        """
        source = joined(Path(card_folder), file.file)
        target = self._inside(beside)
        content = source.read_bytes()
        # The check hashes the bytes that the copy writes. Reading the copy back would return
        # the same bytes from the system's file cache, so it would check nothing more and cost
        # one more pass over the file (D-584).
        if fingerprint_of(content) != file.fingerprint:
            return None
        target.parent.mkdir(parents=True, exist_ok=True)
        handle, name = tempfile.mkstemp(dir=target.parent, prefix=f".{target.name}.")
        partial = Path(name)
        written = False
        try:
            with os.fdopen(handle, "wb") as copy:
                copy.write(content)
                copy.flush()
                # The copy must survive a power cut before the import records it (QA-4).
                os.fsync(copy.fileno())
            written = True
        finally:
            # A copy cut short by an error leaves no hidden file behind.
            if not written:
                partial.unlink(missing_ok=True)
        return HiddenCopy(partial, self._root)

    def copier(self, card_folder: str) -> AbstractContextManager[CardCopier]:
        """Opens the copier of one card folder, which copies the next file while the import records.

        Args:
            card_folder: The card folder on this computer.

        Returns:
            The copier, which the import closes after the card.
        """
        # The import gives a file another path only by its name, so the folder of the first path
        # that it tries holds the hidden copy whichever path it chooses (MR9 in
        # docs/design/media.md).
        return CopyAhead(
            lambda file: self.stage_file(file, card_folder, store_path(card_folder, file))
        )

    def holds(self, medium: MediaId) -> bool:
        """Tells whether the store holds the file of a medium.

        Args:
            medium: The medium.

        Returns:
            True when the medium has a path and a file lies there.
        """
        return medium in self.held_among([medium])

    def held_among(self, media: Collection[MediaId]) -> frozenset[MediaId]:
        """Names which of some media the store holds a file of.

        Args:
            media: The media.

        Returns:
            The media that have a path inside the store where a file lies.
        """
        paths = self._paths_among(media)
        return frozenset(medium for medium, path in paths.items() if self._has_file_at(path))

    def remove_file(self, medium: MediaId) -> None:
        """Removes the local file of a medium; a medium without a local file changes nothing.

        Args:
            medium: The medium.

        Raises:
            OSError: When this computer refuses to remove the file.
        """
        path = self._path_of(medium)
        if path is not None:
            self.remove_copy(path)

    def remove_copy(self, path: PurePosixPath) -> None:
        """Removes the file at a path of the store; a path without a file changes nothing.

        Args:
            path: The path that the import chose for a copy.

        Raises:
            OSError: When this computer refuses to remove the file.
            ValueError: When this computer reads the path outside the store.
        """
        self._inside(path).unlink(missing_ok=True)

    def receive_file(self, medium: MediaId, content: bytes) -> None:
        """Keep a medium's file that came from the cloud store, at the path the import recorded.

        The file is written under a hidden temporary name and renamed once it reached the disk,
        so the store never shows a half-written file after a power cut (QA-4).

        Args:
            medium: The medium.
            content: The file's bytes, which the caller checked (D-584).

        Raises:
            LookupError: When the medium has no path in the store.
            ValueError: When this computer reads the medium's path outside the store.
            OSError: When the store cannot be written.
        """
        path = self._path_of(medium)
        if path is None:
            message = f"the medium {medium} has no path in the local store"
            raise LookupError(message)
        target = self._inside(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        handle, name = tempfile.mkstemp(dir=target.parent, prefix=f".{target.name}.")
        partial = Path(name)
        try:
            with os.fdopen(handle, "wb") as copy:
                copy.write(content)
                copy.flush()
                os.fsync(copy.fileno())
            partial.replace(target)
        finally:
            partial.unlink(missing_ok=True)

    def read(self, medium: MediaId) -> bytes:
        """Reads the local file of a medium.

        Args:
            medium: The medium.

        Returns:
            The file's bytes.

        Raises:
            FileNotFoundError: When the store holds no file of the medium.
        """
        path = self._path_of(medium)
        if path is None:
            raise FileNotFoundError(medium)
        return self._inside(path).read_bytes()

    def _path_of(self, medium: MediaId) -> PurePosixPath | None:
        return self._paths_among([medium]).get(medium)

    def _has_file_at(self, path: PurePosixPath) -> bool:
        """Tells whether a file of the store lies at a path.

        No file of the store lies at a path that leaves it. One such path must not stop the
        question about the other media, or no download and no erasure would run (D-769).
        """
        try:
            return self._inside(path).is_file()
        except ValueError:
            return False

    def _inside(self, path: PurePosixPath) -> Path:
        """Gives the place of a path inside the store, and refuses one that would leave it.

        Raises:
            ValueError: When the path is absolute, or when this computer's system reads it
                outside the store or climbing out of it with «..».
        """
        try:
            return inside(self._root, path)
        except ValueError as leaving:
            message = f"{path} leaves the local store"
            raise ValueError(message) from leaving


class AnnotationAssignments:
    """Serves Assignments from Annotation's views of its assignments and batches (D-1038).

    Each read opens Annotation's file read-only, so Media never repeats Annotation's rule of when
    a take counts and when its assignment ends (D-1057).
    """

    def __init__(self, assignments: AssignmentView, batches: BatchView) -> None:
        """Keep the two views over Annotation's file.

        Args:
            assignments: Annotation's view of its assignments.
            batches: Annotation's view of its batches.
        """
        self._assignments = assignments
        self._batches = batches

    def is_open(self, person: PersonId, batch: BatchId) -> bool:
        """Tell whether a person holds an assignment of a batch that counted and has not ended.

        Args:
            person: The holder.
            batch: The batch.

        Returns:
            True while the assignment is Issued or Being worked.
        """
        return self._assignments.is_open(person, batch)

    def sequences_of(self, batch: BatchId) -> set[SequenceId]:
        """List the sequences that a batch holds now.

        Args:
            batch: The batch.

        Returns:
            The sequences.
        """
        return self._batches.sequences_of(batch)

    def get_batch_sequences(self, assignment: AssignmentId) -> set[SequenceId]:
        """List the sequences that the batch of an assignment holds now.

        Args:
            assignment: The assignment.

        Returns:
            The sequences.
        """
        return self._assignments.get_batch_sequences(assignment)

    def review_fields_of(self, member: PersonId) -> dict[FieldOfASequenceId, SequenceId]:
        """Give each field that a member's open review assignments hold, with its sequence.

        Args:
            member: The member.

        Returns:
            The fields and their sequences.
        """
        return self._assignments.review_fields_of(member)

    def sequences_ever_in(self, batch: BatchId) -> set[SequenceId]:
        """List every sequence that a batch has held, those that left it included.

        Args:
            batch: The batch.

        Returns:
            The sequences.
        """
        return self._batches.sequences_ever_in(batch)


def recorded_paths(own: OwnRows) -> MediumPaths:
    """Gives the cloud store's lookup of a medium's path, from the path that its import recorded.

    Args:
        own: Media's own file, whose ``card_medium`` rows keep each path that the import chose.

    Returns:
        The lookup, which reads the file at each call, so it knows every medium imported since.
        It gives None for a medium of no card, such as a photo that an expert brought.
    """

    def path_of(medium: MediaId) -> PurePosixPath | None:
        with own.bound():
            return recorded_path(medium)

    return path_of


@dataclass(frozen=True, slots=True)
class RegisterViews:
    """The views of the Field register's file that Media reads, each opened read-only (D-1038).

    Attributes:
        visits: The view of the visits and of the control photos of their entries.
        deployments: The view of the deployments.
        cameras: The view of the cameras' makes, models and serial numbers.
        surveys: The view of the surveys that group the deployments.
        stations: The view of the stations.
    """

    visits: VisitView
    deployments: DeploymentView
    cameras: CameraView
    surveys: SurveyView
    stations: StationView

    @classmethod
    def over(cls, register: OwnerFile) -> "RegisterViews":
        """Open every view over the Field register's file.

        Args:
            register: The Field register's own file, which the views only read.

        Returns:
            The views.
        """
        return cls(
            visits=VisitView(register),
            deployments=DeploymentView(register),
            cameras=CameraView(register),
            surveys=SurveyView(register),
            stations=StationView(register),
        )


class RegisterVisits:
    """Serves CardVisits from the views of the Field register's file, which Media only reads.

    Media never opens the Field register's file for writing, so each read goes through a view,
    opened read-only (D-1038, D-1057). The register decides what its rows mean, such as which
    deployment a coordinator deleted, and Media never repeats that rule.
    """

    def __init__(self, register: RegisterViews, organisations: OrganisationView) -> None:
        """Keeps the views that the reads go through.

        Args:
            register: The views of the Field register's file.
            organisations: The view of the organisation's settings, in Synchronisation's file.
        """
        self._register = register
        self._organisations = organisations

    def get_visit(self, visit: VisitId) -> CardVisit:
        """Gives a visit with its deployment, as the import names it (UC-14 main.2).

        Args:
            visit: The visit's identifier.

        Returns:
            The visit with its deployment.
        """
        return self._register.visits.get_visit(visit)

    def night_place_of(self, deployment: DeploymentId) -> NightPlace | None:
        """Gives the station's generalised position and height band, which tell night (D-874).

        Args:
            deployment: The deployment.

        Returns:
            The place, or None while the station has no position.
        """
        return self._register.deployments.night_place_of(deployment)

    def get_deployment(self, visit: VisitId) -> Deployment:
        """Gives the deployment of a visit, with its period and its UTC offset.

        Args:
            visit: The visit's identifier.

        Returns:
            The deployment.
        """
        return self._register.deployments.get_deployment(visit)

    def get_visits(self, deployment: DeploymentId) -> list[Visit]:
        """Gives every visit of a deployment, with its answers on the camera's clock (D-1036).

        Args:
            deployment: The deployment.

        Returns:
            The visits, in time order.
        """
        return self._register.visits.get_visits(deployment)

    def find_station(self, code: str) -> StationId | None:
        """Gives the station with the code that a folder's name carries (UC-14 V9.2).

        Args:
            code: The station's code, such as ST03.

        Returns:
            The station, or None when no station has the code.
        """
        return self._register.stations.find_station(code)

    def taking_out(self, deployment: DeploymentId, card: CardId) -> VisitId | None:
        """Gives the visit that took a card out in a deployment that the card moves to.

        Args:
            deployment: The deployment that the card moves to.
            card: The card.

        Returns:
            The visit, or None while the deployment holds none (MC4 in docs/design/media.md).
        """
        return self._register.visits.taking_out(deployment, card)

    def get_visits_by_id(self, deployment: DeploymentId) -> Mapping[VisitId, Visit]:
        """Gives every visit of a deployment by its identifier, with its answers on the clock.

        Args:
            deployment: The deployment.

        Returns:
            The visits, by their identifiers, in time order.
        """
        return self._register.visits.get_visits_by_id(deployment)

    def find_visits(
        self, station: StationId | None, deployment: DeploymentId | None
    ) -> list[CardVisit]:
        """Gives the visits that may have taken a card out (MQ1 in docs/design/media.md).

        Args:
            station: The station that the folder's name matches, or None.
            deployment: The deployment that the coordinator named, or None.

        Returns:
            The visits at the station, else those of the deployment, else those of every
            deployment that no coordinator deleted.
        """
        return self._register.visits.find_card_visits(station, deployment)

    def find_deployment(self, deployment: DeploymentId) -> Deployment:
        """Gives a deployment by its identifier, with its period, its offset and its code.

        Args:
            deployment: The deployment's identifier.

        Returns:
            The deployment.
        """
        return self._register.deployments.find_deployment(deployment)

    def survey_name_of(self, deployment: DeploymentId) -> str | None:
        """Gives the name of a survey that groups a deployment.

        Args:
            deployment: The deployment's identifier.

        Returns:
            The first name of its surveys, or None when no survey groups it.
        """
        return self._register.surveys.survey_name_of(deployment)

    def get_camera(self, deployment: DeploymentId) -> CameraTags:
        """Gives the make, model and serial number that the camera record of a deployment holds.

        Args:
            deployment: The deployment's identifier.

        Returns:
            The record's three fields, each None when the record leaves it empty.
        """
        identity = self._register.cameras.identity_of(deployment)
        return CameraTags(identity.make, identity.model, identity.serial_number)

    def entry_control_photos(self, deployment: DeploymentId) -> list[ControlPhotoOffer]:
        """Gives the control photos attached to the entries of a deployment's visits.

        Args:
            deployment: The deployment's identifier.

        Returns:
            One offer per photo, with its visit (UC-14 E4.1, D-1094).
        """
        return self._register.visits.entry_control_photos(deployment)

    def arrival_photo_tolerance(self) -> dt.timedelta:
        """Gives how far a clock may lie from a visit's time and still count as right.

        Returns:
            The organisation's tolerance, as Synchronisation's view gives it (UC-14 E19).
        """
        return self._organisations.get_arrival_tolerance()

    def deployments_in(self, scope: ExportScope) -> dict[DeploymentId, dt.timedelta]:
        """Gives the deployments of an export's scope with the offset of each clock.

        Args:
            scope: The surveys, deployments and period that the coordinator chose.

        Returns:
            The offset from UTC of each deployment, by deployment (UC-11 E5.1).
        """
        return self._register.deployments.offsets_in_scope(scope)


class ModelsAndShellCardWork:
    """Serves CardWork from the views of Models and datasets and of the Desktop shell (D-1038).

    The run of the models after a card's import lives in the file of Models and datasets, and the
    import's task in the list of background work, which the shell's file holds (D-1059). Each read
    opens its owner's file read-only, and Media never writes either file (D-1057).
    """

    def __init__(self, runs: InferenceRunView, tasks: TaskView) -> None:
        """Keep the two views that the reads go through.

        Args:
            runs: The view of the inference runs, over the file of Models and datasets.
            tasks: The view of the list of background work, over the shell's file.
        """
        self._runs = runs
        self._tasks = tasks

    @classmethod
    def over(cls, folder: Path) -> "ModelsAndShellCardWork":
        """Open both views over the owners' files in a data folder.

        Args:
            folder: The data folder, which holds the file of Models and datasets and the shell's
                file; the views only read them.

        Returns:
            The adapter.
        """
        return cls(
            InferenceRunView(OwnerFile.of(folder, Module.MODELS)),
            TaskView(OwnerFile.of(folder, Module.DESKTOP_SHELL)),
        )

    def classification_of(self, card: CardId) -> ClassificationTask:
        """Give the run of the models in use over a card, or an empty run without one.

        Args:
            card: The card.

        Returns:
            The run that PACHA started here after the card's import (D-833). Without one, as in
            an organisation with no current model, an empty run under the import's own task.

        Raises:
            UnknownIdentifierError: When this computer ran no model over the card and lists no
                import of it.
        """
        try:
            return self._runs.classification_of(card)
        except LookupError:
            # No model in use means no run, so the result names no model and no sequence, and
            # the coordinator follows the import's own task (MQ18 in docs/design/media.md).
            return ClassificationTask(
                task=self._tasks.import_task_of(card), models=(), sequence_count=0
            )

    def import_task_of(self, card_label: str) -> TaskId:
        """Give the task of the card's latest import on this computer (UC-50).

        Args:
            card_label: The card's name, from its folder.

        Returns:
            The task.

        Raises:
            UnknownIdentifierError: When this computer lists no import of the card.
        """
        return self._tasks.import_task_of(card_label)

    def standing_of(self, task: TaskId) -> tuple[TaskKind, TaskState] | None:
        """Give the kind and the state of a task of this computer's list of background work.

        Args:
            task: The task.

        Returns:
            Its kind and its state, or None when the list holds no such task.
        """
        return self._tasks.standing_of(task)

    def unfinished_downloads(self) -> list[ListedDownload]:
        """Give each download of this computer's list that has not finished and names its work.

        Returns:
            The downloads, as the shell's file keeps them.
        """
        return self._tasks.unfinished_downloads()


@dataclass(frozen=True, slots=True)
class PortsAndAdapters:  # pylint: disable=too-many-instance-attributes  # One field per port.
    """The adapter that serves each port of Media on this computer (C12 of D-1066).

    mypy checks each adapter against its port, so an adapter that misses a method of the class
    diagram fails the type check. Each field gives how to make the adapter from what the core
    holds. A port that gains its adapter adds one field here.

    Attributes:
        source_folder: The adapter of SourceFolder.
        media_store: The adapter of MediaStore, made from the store's folder and the lookup of
            some media's paths.
        cloud_store: The adapter of CloudStore, made from the remote control of rclone's
            daemon, rclone's name of each folder that this computer reaches and the lookup of
            each medium's path.
        assignments: The adapter of Assignments, made from Annotation's views of its
            assignments and batches.
        card_visits: The adapter of CardVisits, made from the Field register's views and the
            view of the organisation's settings.
        card_work: The adapter of CardWork, made from the data folder, whose files of Models
            and datasets and of the shell it reads through their views.
        changes: The adapter of ChangeViews, made from the data folder, whose owners' files it
            reads through their views.
        store_listing: The adapter of StoreListing, made from the remote control and the folders,
            as the adapter of CloudStore is, since it names each file as the store does.
        in_store: The adapter of MediaInStore, made from the module's own file, which the
            handler of CardUpload records fills.
    """

    source_folder: Callable[[], SourceFolder]
    media_store: Callable[[Path, PathsAmong], MediaStore]
    cloud_store: Callable[[RemoteControl, Mapping[FolderKind, str], MediumPaths], CloudStore]
    assignments: Callable[[AssignmentView, BatchView], Assignments]
    card_visits: Callable[[RegisterViews, OrganisationView], CardVisits]
    card_work: Callable[[Path], CardWork]
    changes: Callable[[Path], ChangeViews]
    store_listing: Callable[[RemoteControl, Mapping[FolderKind, str], MediumPaths], StoreListing]
    in_store: Callable[[OwnRows], MediaInStore]


ADAPTERS: Final = PortsAndAdapters(
    source_folder=CardFolder,
    media_store=LocalMediaStore,
    cloud_store=RcloneCloudStore,
    assignments=AnnotationAssignments,
    card_visits=RegisterVisits,
    card_work=ModelsAndShellCardWork.over,
    changes=OwnersChangeViews.over,
    store_listing=RcloneCloudStore,
    in_store=CoveredMedia,
)
"""The adapters that serve Media's ports on this computer."""
