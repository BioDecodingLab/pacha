"""The ports of Media: a protocol for each outside service it uses.

A test plugs a fake in behind each protocol, and an adapter serves it in PACHA (C12 of D-1066).
The class diagram types the files of a card folder as FileView; SourceFolder, MediaStore and
CloudStore take the whole CardFile instead, because the import reads each file's fingerprint,
camera serial number and GPS mark, and checks each copy against the fingerprint. SourceFolder
gives a card's files as CardContents, which also names the files whose bytes cannot be read.
"""

# pylint: disable=too-many-lines  # One protocol for each outside service keeps the ports in one file (C12 of D-1066).

import datetime as dt
from collections.abc import Collection, Mapping, Sequence
from contextlib import AbstractContextManager
from dataclasses import dataclass
from pathlib import PurePosixPath
from typing import Protocol

from pacha.media.card_files import CameraTags, CardContents, CardFile
from pacha.media.domain import ArchiveTree, BackupPlace, ProtectedPassword
from pacha.shared_kernel.dtos import (
    ArchiveSource,
    CardVisit,
    ClassificationTask,
    ControlPhotoOffer,
    DatasetVersionMark,
    ExportScope,
    IndividualAnswer,
    PartitionRequest,
    PreparationStage,
    UnsavedWork,
)
from pacha.shared_kernel.enumerations import (
    BackupPlaceProblemReason,
    CardProblem,
    EvaluationLevel,
    FolderKind,
    InferenceRunState,
    StorageProblem,
    TaskKind,
    TaskState,
)
from pacha.shared_kernel.held_copies import HeldCopy, HeldCopyBytes
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    BackupPlaceId,
    BatchCode,
    BatchId,
    CardId,
    ComputerKeyId,
    DatasetVersionId,
    DeploymentId,
    FieldOfASequenceId,
    MediaId,
    MessageId,
    ObservationFieldId,
    OrganisationId,
    PersonId,
    SequenceId,
    StationId,
    SurveyId,
    TaskId,
    TrackId,
    VisitId,
)
from pacha.shared_kernel.records import Record
from pacha.shared_kernel.services import TrustedClock, Withdrawal
from pacha.shared_kernel.values import Fingerprint, ListedDownload, PersonReading
from pacha.shared_kernel.views import Deployment, NightPlace, Visit
from pacha.shared_kernel.work import BackgroundWork


class SourceFolder(Protocol):
    """Hides the source folder behind a protocol, so a test plugs in a fake.

    Design source: C12 of D-1066 (a protocol for every outside service); named in the outside
    effects of the contracts.
    """

    def files(self, card_folder: str) -> CardContents:
        """Reads every file of a card folder, in the order of their paths, and changes nothing.

        A file whose bytes cannot be read is listed apart, so the others are still read
        (UC-14 main.4).

        Steps that call it: import_card 4, import_archive 11, count_files_already_imported 2,
        get_card_import_preview 2, get_free_space_check 2, list_files_outside_period 2,
        list_files_of_other_camera 2, list_files_without_time 2 and 3 more.

        Raises:
            OSError: When the card folder cannot be listed, or when no file of it can be read
                (UC-14 E18).
        """

    def read_tree(self, source: ArchiveSource) -> ArchiveTree:
        """Asks this service for data and changes nothing.

        Steps that call it: import_archive 3 and get_archive_proposal 2.
        """

    def problem(self, card_folder: str) -> CardProblem:
        """Says why a card folder cannot be read, and changes nothing.

        Steps that call it: get_card_reading_problem 2.
        """

    def storage_problem(self, source: ArchiveSource) -> StorageProblem:
        """Asks this service for data and changes nothing.

        Steps that call it: get_storage_problem 2.
        """


class CardCopier(Protocol):
    """Copies the files of one card into the local store, in the order that the import asks.

    Design source: C10 of D-1066 (a with block for whatever must be closed); MediaStore.copier
    opens one for each card, and closing it removes each hidden copy that the import never asked
    for.
    """

    def copy(self, file: CardFile, path: PurePosixPath, then: Sequence[CardFile]) -> bool:
        """Copies a file into the store and checks the copy, as MediaStore.copy_file does (D-584).

        The import chooses ``path`` once and records it with the medium, so the copy never replaces
        another medium's (MR9 in docs/design/media.md).

        The copier may start copying ``then``, the files that the import expects to ask for next,
        while the import records this one.

        Steps that call it: import_card 11.

        Raises:
            OSError: When the card or the store failed while the file was copied.
        """


class MediaStore(Protocol):
    """Hides the media store behind a protocol, so a test plugs in a fake.

    Design source: C12 of D-1066 (a protocol for every outside service); named in the outside
    effects of the contracts.
    """

    def free_space(self) -> int:
        """Gives the free bytes of the volume that holds the local store, and changes nothing.

        Steps that call it: import_card 7, import_archive 8 and get_free_space_check 3.
        """

    def copy_file(self, file: CardFile, card_folder: str, path: PurePosixPath) -> bool:
        """Copies a file of a card folder to a path of the store, and checks the copy (D-584).

        The path is the one that the medium's record carries, or will carry: the store never
        builds it from the card folder, whose file may since hold another name (MR9 and MQ13 in
        docs/design/media.md). Returns True when the copy's fingerprint equals the file's; a copy
        that differs leaves the store.

        Steps that call it: import_card 11.

        Raises:
            OSError: When the card or the store cannot be read or written.
            ValueError: When this computer reads the path outside the store.
        """

    def copier(self, card_folder: str) -> AbstractContextManager[CardCopier]:
        """Opens the copier of one card folder, which the import closes after the card.

        A copy made ahead waits under a hidden name until the import asks for its file. Closing
        the copier waits for a copy still running and removes each hidden copy that the import
        never asked for. A stop or a power cut therefore leaves no copy under a name that no
        medium holds (UC-14 V15.2).

        Steps that call it: import_card 11.
        """

    def holds(self, medium: MediaId) -> bool:
        """Tells whether the store holds the file of a medium, and changes nothing.

        Steps that call it: get_media_wait 4, count_fields_waiting_for_media 4,
        list_field_missing_media 4, list_sequence_media 4, list_inference_missing_media 4 and 2
        more.
        """

    def held_among(self, media: Collection[MediaId]) -> frozenset[MediaId]:
        """Name which of some media the store holds a file of, and change nothing.

        The class diagram asks about one medium at a time. The core's thread asks about every
        photo that a person ever took, after each exchange, so one call answers for them all
        and the window waits less than a second (QA-6). A freeing asks about every file of its
        deployments in one call too (QF7 in docs/design/media.md; D-1114).

        Steps that call it: free_space 3, list_free_space_previews 3, get_free_space_result 3,
        AssignmentMedia.start, LocalCopy.start and LocalCopy.erase_if_access_lost.

        Args:
            media: The media.

        Returns:
            The media among them whose file the store holds; none for a path that leaves it.
        """

    def remove_file(self, medium: MediaId) -> None:
        """Removes the local file of a medium; a medium without a local file changes nothing.

        Steps that call it: free_space 6, AssignmentMedia.start and
        LocalCopy.erase_if_access_lost.

        Raises:
            OSError: When this computer refuses to remove the file.
        """

    def remove_copy(self, path: PurePosixPath) -> None:
        """Removes the file at a path that the import chose; a path without a file changes nothing.

        An import drops its copy so when another computer recorded the file meanwhile. That record
        may carry another path, so the medium's identifier would not find this copy (UC-14 E16.1).

        Steps that call it: import_card 11.

        Raises:
            OSError: When this computer refuses to remove the file.
        """

    def read(self, medium: MediaId) -> bytes:
        """Reads the local file of a medium, and changes nothing.

        Steps that call it: get_medium 4 and back_up_media 7.

        Raises:
            FileNotFoundError: When the store holds no file of the medium.
        """

    def receive_file(self, medium: MediaId, content: bytes) -> None:
        """Keep a medium's file that came from the cloud store, at the medium's path in the store.

        The class diagram gives the store no way to keep a file it did not copy from a card, and
        an assignment's media must arrive on the holder's computer (UC-01 main.4). The caller
        checks the content against the medium's fingerprint first (D-584).

        Steps that call it: AssignmentMedia.start and LocalCopy.start.

        Args:
            medium: The medium, whose path the import recorded.
            content: The file's bytes.

        Raises:
            LookupError: When the medium has no path in the store.
            ValueError: When this computer reads the medium's path outside the store.
            OSError: When this computer cannot write the file.
        """


class CloudStore(Protocol):
    """Hides the cloud store behind a protocol, so a test plugs in a fake.

    Design source: C12 of D-1066 (a protocol for every outside service); named in the outside
    effects of the contracts.
    """

    def copy_file(
        self, file: CardFile, card_folder: str, path: PurePosixPath, folder: FolderKind
    ) -> bool:
        """Copy a file of a card folder into a folder of the cloud store, then check the copy.

        The class diagram passes a FileView; the port takes the whole CardFile, because its
        fingerprint checks the copy (D-584), and the path that the medium's record carries, so the
        copy never replaces another medium's (D-227, MR9 in docs/design/media.md). The folder
        is the caller's, since an original with GPS may reach only the coordinators' folder
        (D-354).

        Steps that call it: import_archive 13.

        Args:
            file: The file, as the card folder's reading gave it.
            card_folder: The card folder on this computer.
            path: The path of the medium's file in both stores, which the import chose.
            folder: The folder of the cloud store that takes the copy.

        Returns:
            True when the copy in the cloud store has the file's fingerprint.

        Raises:
            OSError: When the card folder cannot be read.
        """

    def free_space(self) -> int:
        """Give the bytes free in the cloud store, and change nothing.

        Steps that call it: restore_from_backup 3 and get_restore_plan 4.
        """

    def restore_file(self, medium: MediaId, content: bytes, folder: FolderKind) -> bool:
        """Write a medium's file into a folder of the cloud store, then check it there.

        The check compares the hash that the provider reports with the content's SHA-256
        (D-584).

        Steps that call it: restore_from_backup 9, and LocalCopy.start for a photo that an
        expert brought (UC-49 main-create.2).

        Args:
            medium: The medium, whose file lies at the path that its import recorded, or under
                its identifier for a photo that an expert brought (D-227).
            content: The file's bytes, whose fingerprint the caller checked (D-584).
            folder: The coordinators' folder for an original with GPS or a file marked
                «retener», and the shared folder for every other file (D-354, D-864).

        Returns:
            True when the file in the cloud store equals the content.

        Raises:
            ConnectionError: When the cloud store does not answer or refuses the file, as a
                full store does, so the file waits (UC-01 E9).
        """

    def hash_of(self, medium: MediaId, folder: FolderKind) -> str:
        """Give the SHA-256 of a medium's file in a folder of the cloud store, and change nothing.

        Steps that call it: free_space 4, list_free_space_previews 4, and restore_from_backup
        before it reads a file, so a retry leaves out each file restored and verified (B3).

        Args:
            medium: The medium, whose place in the folder restore_file gives.
            folder: The folder that holds the file, as restore_file takes it (D-354, D-864).

        Returns:
            The SHA-256 in lower-case hexadecimal, which the caller compares with the
            fingerprint of the import (D-584).

        Raises:
            FileNotFoundError: When the folder holds no file of the medium.
            ConnectionError: When the cloud store does not answer or refuses.
        """

    def reachable(self) -> bool:
        """Tell whether this computer reaches the cloud store, and change nothing.

        Steps that call it: get_cloud_connection 2, and back_up_media before it copies a medium
        that this computer does not hold (UC-15 E7).

        Returns:
            True when the cloud store answers.
        """

    def fetch_from(self, medium: MediaId, folder: FolderKind) -> bytes:
        """Download a medium's file from one folder of the cloud store, and change nothing.

        A move of a retained file reads the shared folder after the coordinators' folder failed
        its check, so a damaged file there hides no good one (UC-10 V7.2).

        Steps that call it: RetainedFiles.start.

        Args:
            medium: The medium.
            folder: The folder that holds the file.

        Returns:
            The file's bytes.

        Raises:
            FileNotFoundError: When the folder holds no file of the medium.
            ConnectionError: When the cloud store does not answer or refuses.
        """

    def fetch(self, medium: MediaId) -> bytes:
        """Download a medium's file from the cloud store, and change nothing.

        The coordinators' folder answers first where this computer reaches it, so a coordinator
        receives an original with GPS and a member receives its copy without GPS (D-354).

        Steps that call it: get_medium 5, back_up_media 7 for a medium that this computer does
        not hold («sin copia local», D-969), and AssignmentMedia.start.

        Args:
            medium: The medium.

        Returns:
            The file's bytes.

        Raises:
            FileNotFoundError: When the cloud store holds no file of the medium.
            ConnectionError: When the cloud store does not answer, so the file waits (UC-01
                E9).
        """


class BackupDestination(Protocol):
    """Hides the backup destination behind a protocol, so a test plugs in a fake.

    Design source: C12 of D-1066 (a protocol for every outside service); named in the outside
    effects of the contracts.
    """

    def keep_location(self, place: BackupPlace, location: str) -> None:
        """Keep where a new place lies on this computer, which reaches it (UC-15 V2.1).

        Steps that call it: create_backup_place 5.

        Args:
            place: The new place, whose kind tells how its copies are checked.
            location: The place's disk folder or cloud account, as the coordinator gave it.
        """

    def keep_password(self, backup_password: str) -> ProtectedPassword:
        """Turn the coordinators' backup password into its protected form (UC-15 V8.4).

        Steps that call it: set_backup_password 3.

        Args:
            backup_password: The password in clear text.

        Returns:
            The protected form, which a coordinator's computer turns back into the password.
        """

    def free_space(self, place: BackupPlaceId | str) -> int:
        """Asks this service for data and changes nothing.

        Steps that call it: back_up_media 3, get_backup_plan 5 and get_destination_problem 3.
        """

    def copy_and_check(
        self,
        place: BackupPlaceId,
        medium: MediaId,
        content: bytes,
        locked: ProtectedPassword | None,
    ) -> bool:
        """Write a medium's file to a place, then check the copy there (UC-15 main.4; D-584).

        A disk is read back. A cloud account is compared with the provider's own hash, without
        a download, where the provider gives one.

        Steps that call it: back_up_media 8.

        Args:
            place: The place.
            medium: The medium, whose file the copy is.
            content: The file's bytes, whose fingerprint the caller checked.
            locked: The coordinators' password for an original that carries GPS, which goes into
                the coordinators' part (D-861); None for a file without GPS.

        Returns:
            True when the copy on the place equals the content.
        """

    def check_copy(
        self,
        place: BackupPlaceId,
        medium: MediaId,
        fingerprint: Fingerprint,
        locked: ProtectedPassword | None,
    ) -> bool:
        """Check a copy already on a place against its medium's fingerprint (UC-15 V1.3).

        Steps that call it: back_up_media 8, for a copy checked again.

        Args:
            place: The place.
            medium: The medium.
            fingerprint: The SHA-256 that the import recorded for the medium.
            locked: The coordinators' password when the copy lies in the coordinators' part.

        Returns:
            True when the place holds the copy and it matches the fingerprint.
        """

    def lock_coordinators_part(self, place: BackupPlaceId, password: ProtectedPassword) -> None:
        """Prepare the place's coordinators' part, locked with the coordinators' password (D-861).

        Steps that call it: back_up_media 13.

        Args:
            place: The place.
            password: The password that locks this run.
        """

    def remove_listed_files(
        self,
        place: BackupPlaceId,
        media: set[MediaId],
        passwords: Sequence[ProtectedPassword],
    ) -> None:
        """Remove from both parts of a place the copies of the listed media (D-956).

        A medium that a part does not hold changes nothing there. The coordinators' part hides
        each original under the password that locked it, so each password opens that part once.

        Steps that call it: back_up_media 14, for the files erased with «Borrar el archivo», and
        back_up_media 8, for a copy that failed its check.

        Args:
            place: The place.
            media: The media whose copies leave the place.
            passwords: The passwords that may lock an original with GPS in the coordinators'
                part.
        """

    def restore_record_files(
        self, place: BackupPlaceId | None, backup_password: str | None
    ) -> None:
        """Asks the outside service behind this port to act.

        Steps that call it: restore_from_backup 6.
        """

    def connected(self, place: BackupPlaceId) -> bool:
        """Asks this service for data and changes nothing.

        Steps that call it: get_backup_place_status 3.
        """

    def problem(self, location: str) -> BackupPlaceProblemReason | None:
        """Asks this service for data and changes nothing.

        Steps that call it: get_backup_place_problem 2.
        """

    def opens_coordinators_part(self, place: BackupPlaceId, backup_password: str) -> bool:
        """Tell whether a password opens the coordinators' part of a place, and change nothing.

        Steps that call it: get_restore_password_check 3.

        A place with no coordinators' part opens under any password (UC-15 E6.1).

        Raises:
            ConnectionError: When this computer does not reach the place, so the part can be
                neither opened nor found missing (UC-15 E1).
        """

    def read_file(
        self, place: BackupPlaceId, medium: MediaId, locked: ProtectedPassword | None
    ) -> bytes:
        """Read a medium's copy from one part of a place, and change nothing (UC-15 V5.4).

        Steps that call it: restore_from_backup 8.

        Args:
            place: The place.
            medium: The medium.
            locked: A password that may open the coordinators' part, for an original with GPS;
                None for the plain part.

        Returns:
            The copy's bytes, which the caller checks against the fingerprint (D-584).

        Raises:
            FileNotFoundError: When the part holds no copy of the medium that the password
                opens and rclone reads.
        """


class LocalWorkStore(Protocol):
    """Hides the local work store behind a protocol, so a test plugs in a fake.

    The work is no record: it stays on the computer of the person who did it (D-1050). The
    design's methods name no person, but the store keeps work for each person, since one computer
    may serve several. Each method therefore takes the member first (RP4 in
    docs/design/media.md).

    Design source: C12 of D-1066 (a protocol for every outside service); named in the outside
    effects of the contracts.
    """

    def keep_unsaved_work(
        self, member: PersonId, sequence: SequenceId, unsaved_work: UnsavedWork
    ) -> None:
        """Keep what a member had done on a sequence that goes to repair.

        Steps that call it: send_sequence_to_repair 5.

        Args:
            member: The member whose work it is.
            sequence: The sequence.
            unsaved_work: Her tracks, answers and chosen value so far.
        """

    def keep_unsaved_choice(
        self, member: PersonId, track: TrackId, unsaved_choice: IndividualAnswer
    ) -> None:
        """Keep the choice that a member had made for an animal that goes to repair.

        Steps that call it: send_track_to_repair 6.

        Args:
            member: The member whose choice it is.
            track: The animal's track.
            unsaved_choice: Her choice so far.
        """

    def drop_unsaved_work(self, person: PersonId, sequence: SequenceId) -> None:
        """Drop what a person had done on a sequence that leaves her batch.

        Steps that call it: remove_sequence_from_batch 4.

        Args:
            person: The annotator.
            sequence: The sequence.
        """


class Outbox(Protocol):
    """The outbox of Synchronisation and membership, where each act's records wait to be sent.

    A command ends by appending its records here, and the module's rows change only when the bus
    hands the records to the module's subscriber (D-1056, D-1050). The kernel's RecordOutbox
    serves the protocol; PACHA's start wraps it so that each append also hands the records to the
    bus, as pacha.shared_kernel.bus asks of the outbox's owner.
    """

    def append(self, *records: Record) -> None:
        """Keep the records of one act, in the order they were made.

        Args:
            *records: The records.
        """

    def retract(self, records: list[Record]) -> Withdrawal:
        """Take back the records that still wait, and report those that a record file carried.

        A cancelled import takes back the records it made, so the records of the files not yet
        sent leave nothing of the card in the cloud store (UC-14 V15). The kernel's
        ``RecordOutbox.withdraw`` serves it in one transaction, so no record file leaves between
        the two steps. The caller names the sent records in a discarded card (MI5 in
        docs/design/media.md).

        Args:
            records: The records to take back.

        Returns:
            The records taken back and the records already sent, each in the order given.
        """


class CardVisits(Protocol):
    """Reads the visits, deployments and cameras of the Field register, which Media never writes.

    An adapter over VisitView, DeploymentView, CameraView, SurveyView and OrganisationView serves
    it (D-1038, D-1057). The design names the reads of the import and of a move; this port adds
    the visits of a deployment by their identifiers, because the view's Visit carries none, and
    the other reads that the import's queries name (MQ1 in docs/design/media.md). One of them,
    find_deployment, also gives a clock correction the UTC offset of a typed time (MC4).
    """

    def get_visit(self, visit: VisitId) -> CardVisit:
        """Give the visit that took a card out.

        Args:
            visit: The visit's identifier.

        Returns:
            The visit with its deployment.
        """

    def night_place_of(self, deployment: DeploymentId) -> NightPlace | None:
        """Give where the sun is read for a deployment's station, to tell a night medium (D-874).

        Args:
            deployment: The deployment.

        Returns:
            The station's generalised position and height band, or None while unknown.
        """

    def get_deployment(self, visit: VisitId) -> Deployment:
        """Give the deployment of a visit, with its period and its UTC offset.

        Args:
            visit: The visit's identifier.

        Returns:
            The deployment.
        """

    def get_visits(self, deployment: DeploymentId) -> list[Visit]:
        """Give every visit of a deployment, with its answers on the camera's clock.

        Args:
            deployment: The deployment.

        Returns:
            The visits.
        """

    def find_station(self, code: str) -> StationId | None:
        """Give the station with a code, which the folder name pattern reads (UC-14 V9.2).

        Args:
            code: The station's code, such as ST03.

        Returns:
            The station, or None when no station has the code.
        """

    def taking_out(self, deployment: DeploymentId, card: CardId) -> VisitId | None:
        """Give the visit that took a card out in a deployment that the card moves to.

        The design returns a VisitId. A deployment may hold no such visit yet, as when the field
        team's entry has not arrived, so the port gives None then (MC4 in docs/design/media.md).

        Args:
            deployment: The deployment that the card moves to.
            card: The card.

        Returns:
            The visit, or None when the deployment holds none that took the card out.
        """

    def get_visits_by_id(self, deployment: DeploymentId) -> Mapping[VisitId, Visit]:
        """Give every visit of a deployment by its identifier, with its answers on the clock.

        Args:
            deployment: The deployment.

        Returns:
            The visits, by their identifiers.
        """

    def find_visits(
        self, station: StationId | None, deployment: DeploymentId | None
    ) -> list[CardVisit]:
        """Give the visits that may have taken a card out of a folder's station.

        Steps that call it: get_card_import_preview 3. An archive card reads the whole list of
        its station's visits, because Media reads the card's first photo at each visit's offset
        (D-683).

        Args:
            station: The station that the folder's name matches, or None when none matches.
            deployment: The deployment that the coordinator named, or None.

        Returns:
            The visits at the station, else those of the deployment, else every visit whose
            deployment may hold the card; the service picks the one that took the card out.
        """

    def find_deployment(self, deployment: DeploymentId) -> Deployment:
        """Give a deployment by its identifier, with its period, its offset and its code.

        Args:
            deployment: The deployment's identifier.

        Returns:
            The deployment.
        """

    def survey_name_of(self, deployment: DeploymentId) -> str | None:
        """Give the name of a deployment's survey.

        Args:
            deployment: The deployment's identifier.

        Returns:
            The survey's name, or None when the deployment belongs to no survey.
        """

    def get_camera(self, deployment: DeploymentId) -> CameraTags:
        """Give the make, model and serial number that the camera record of a deployment holds.

        The serial in a card's first photo tells apart two cameras of one station (D-683).

        Args:
            deployment: The deployment's identifier.

        Returns:
            The camera record's three fields, each None when the record leaves it empty.
        """

    def entry_control_photos(self, deployment: DeploymentId) -> list[ControlPhotoOffer]:
        """Give the control photos attached to the entries of a deployment's visits (UC-14 E4.1).

        Args:
            deployment: The deployment's identifier.

        Returns:
            One offer per photo of a phone or of the camera's screen, with its visit and the time
            it shows; a visit with such a photo took its control photos with a phone (D-1094).
        """

    def arrival_photo_tolerance(self) -> dt.timedelta:
        """Give how far a clock may lie from a visit's time and still count as right.

        Returns:
            The organisation's tolerance, 30 minutes by default (UC-14 E19, D-1036).
        """

    def deployments_in(self, scope: ExportScope) -> dict[DeploymentId, dt.timedelta]:
        """Give the deployments that an export's scope reaches, each with its clock's UTC offset.

        Steps that call it: list_media_not_on_this_computer 2 (UC-11 E5.1).

        Args:
            scope: The surveys, deployments and period that the coordinator chose.

        Returns:
            The offset of each deployment's clock, by deployment, as the register's view gives it.
        """


class CardWork(Protocol):
    """Reads what the other modules do with an imported card, which Media never writes.

    An adapter over InferenceRunView of Models and datasets and TaskView of the Desktop shell
    serves it (D-1038, D-1059). It also tells where a task of the list stands, because a card's
    photo transfer is such a task and Media starts it again (UC-50 V5).
    """

    def classification_of(self, card: CardId) -> ClassificationTask:
        """Give the models in use and the sequences they classify for a card on this computer.

        Args:
            card: The card's identifier.

        Returns:
            The run of the models in use over the card's sequences (D-833).

        Raises:
            UnknownIdentifierError: When this computer ran no model over the card and lists no
                import of it.
        """

    def import_task_of(self, card_label: str) -> TaskId:
        """Give the background task of a card's import on this computer (UC-50).

        Args:
            card_label: The card's name, from its folder.

        Returns:
            The task.

        Raises:
            UnknownIdentifierError: When this computer lists no import of the card.
        """

    def standing_of(self, task: TaskId) -> tuple[TaskKind, TaskState] | None:
        """Give what a task of the list of background work is and where it stands.

        Steps that call it: restart_photo_transfer 1.

        Args:
            task: The task.

        Returns:
            Its kind and its state, or None when this computer's list holds no such task.
        """

    def unfinished_downloads(self) -> list[ListedDownload]:
        """Give each download of the list that has not finished, with the take that it names.

        Steps that call it: AssignmentMedia.start, which goes on with a take's download and
        leaves a cancelled one stopped (UC-50 V1, V3).

        Returns:
            The downloads of this computer's list of background work.
        """


class Assignments(Protocol):
    """The takes and batches of Annotation, which AssignmentView and BatchView read (D-1038).

    Annotation decides whether a take counts and when its assignment ends (UC-01 main.4, E9), so
    Media asks it and never repeats that rule.
    """

    def is_open(self, person: PersonId, batch: BatchId) -> bool:
        """Tell whether a person holds an assignment of a batch that counted and has not ended.

        Steps that call it: list_media_shortfalls 3 and AssignmentMedia.start.

        Args:
            person: The holder.
            batch: The batch.

        Returns:
            True while the assignment is Issued or Being worked.
        """

    def sequences_of(self, batch: BatchId) -> set[SequenceId]:
        """List the sequences that a batch holds now.

        Steps that call it: AssignmentMedia.start.

        Args:
            batch: The batch, of either kind.

        Returns:
            The sequences; none for a batch that Annotation's file lacks.
        """

    def completed_sequences_covered(self, person: PersonId, batch: BatchId) -> set[SequenceId]:
        """List the sequences that a batch freed as complete and that a person's work covers.

        Steps that call it: AssignmentMedia.start.

        Args:
            person: The holder.
            batch: The batch.

        Returns:
            The sequences that her open assignment of the batch covers; none without one.
        """

    def get_batch_sequences(self, assignment: AssignmentId) -> set[SequenceId]:
        """List the sequences that the batch of an assignment holds now.

        Steps that call it: get_media_wait 2.

        Args:
            assignment: The assignment.

        Returns:
            The sequences; empty for an assignment that Annotation's file lacks.
        """

    def review_fields_of(self, member: PersonId) -> dict[FieldOfASequenceId, SequenceId]:
        """Give each field that a member's open review assignments hold, with its sequence.

        The view gives the sequence beside each field, so Media reads one view for both steps
        that the diagram draws (FieldOfASequenceView.get_sequence).

        Steps that call it: count_fields_waiting_for_media 2 and 3.

        Args:
            member: The member.

        Returns:
            The fields and their sequences.
        """

    def sequences_ever_in(self, batch: BatchId) -> set[SequenceId]:
        """List every sequence that a batch has held, those that left it included.

        Steps that call it: AssignmentMedia.start, which removes the files of an ended
        assignment.

        Args:
            batch: The batch.

        Returns:
            The sequences; none for a batch that Annotation's file lacks.
        """


class ChangeViews(Protocol):
    """Reads what other modules hold about media that changed after their import.

    Annotation owns the answers and batches, Models and datasets the dataset versions, the Field
    register the stations and the Desktop shell the tasks, so an adapter over their read-only
    views serves this port (D-1038, D-1057). Media notes only which sequences an answer or an
    open batch holds (pacha.media.reactions).
    """

    def authors_of(self, sequence: SequenceId) -> frozenset[PersonId]:
        """Give the people who answered a sequence (ObservationView, UC-14 V1.4).

        An answer that the arrival check refused names nobody, since it holds no sequence either.

        Args:
            sequence: The sequence.

        Returns:
            The answers' authors; empty when nobody answered it.
        """

    def code_of(self, batch: BatchId) -> BatchCode:
        """Give the readable code of an open batch (BatchView, UC-14 E12.1).

        Args:
            batch: The batch that holds a sequence.

        Returns:
            The batch's code.

        Raises:
            UnknownIdentifierError: When Annotation's file holds no such batch.
        """

    def station_protected(self, deployment: DeploymentId) -> bool:
        """Tell whether the station of a deployment is protected (StationView, D-949).

        Args:
            deployment: The deployment.

        Returns:
            True when the station has a protection date.

        Raises:
            UnknownIdentifierError: When the Field register holds no such deployment.
        """

    def dataset_marks(self, media: frozenset[MediaId]) -> tuple[DatasetVersionMark, ...]:
        """Give each dataset version that holds one of the media now at another station.

        Args:
            media: The media that a move moved.

        Returns:
            One mark per such version that is not removed, with its evaluations and those media
            (DatasetVersionView, UC-14 V12.3). The tuple is empty when no version holds any of the
            media, or when each one stands at the station where the versions found it.
        """

    def import_started_at(self, card_label: str) -> dt.datetime:
        """Give when the card's latest import started on this computer (TaskView, UC-14 V1.4).

        Args:
            card_label: The card's name, from its folder.

        Returns:
            The start of the latest import task of the card, an archive's included.

        Raises:
            UnknownIdentifierError: When this computer lists no import of the card.
        """

    def archive_task_of(self, source: ArchiveSource) -> TaskId:
        """Give the background task of an archive's import on this computer (TaskView, UC-50).

        Args:
            source: The archive.

        Returns:
            The task of the archive's latest import.

        Raises:
            UnknownIdentifierError: When this computer lists no import of the archive.
        """


class QueryViews(Protocol):
    """Reads what other modules hold that Media's queries on media combine with its own rows.

    Annotation owns the fields and the partitions, Models and datasets the dataset versions and
    the runs of models, and the Field register the surveys and deployments, so an adapter over
    their read-only views serves this port (D-1038, D-1057). Media reads each answer once and joins
    it with its own media (QR1 in docs/design/media.md).
    """

    def sequence_of_field(self, field: FieldOfASequenceId) -> SequenceId:
        """Give the sequence that a field of a sequence belongs to (FieldOfASequenceView).

        Steps that call it: list_field_missing_media 2.

        Args:
            field: The field.

        Returns:
            Its sequence.
        """

    def sequences_in(self, request: PartitionRequest) -> set[SequenceId]:
        """Give the sequences that a partition request's scope covers (BatchView, UC-06 E5.1).

        Steps that call it: list_unverified_sequences 2.

        Args:
            request: The request, whose scope the view reads.

        Returns:
            The sequences of the scope; the request's period and filters narrow nothing (QR1 in
            docs/design/media.md).
        """

    def message_erased_at(self, message: MessageId) -> dt.datetime:
        """Give the moment a coordinator erased a message's text (MessageView, UC-45 V7.3).

        Steps that call it: list_backups_not_cleaned 2.

        Args:
            message: The message.

        Returns:
            The time of the earliest erasure.

        Raises:
            UnknownIdentifierError: When no coordinator erased its text.
        """

    def deployments_of_survey(self, survey: SurveyId) -> set[DeploymentId]:
        """Give the deployments that a survey groups (SurveyView, UC-52 V1.1).

        Steps that call it: list_imports 2, and list_inference_missing_media for a survey.

        Args:
            survey: The survey.

        Returns:
            The deployments; none for a survey that the Field register lacks.
        """

    def media_of_version(
        self, version: DatasetVersionId, level: EvaluationLevel | None
    ) -> set[MediaId]:
        """Give the media that a dataset version holds for a level (DatasetVersionView, UC-29).

        Steps that call it: list_unreadable_media 2.

        Args:
            version: The dataset version.
            level: The evaluation level, or None for the media of groups 2 to 5 that a training
                run reads (UC-29 main.1, UC-32 E5.1).

        Returns:
            The media.
        """

    def stages_of(self, sequence: SequenceId) -> tuple[PreparationStage, ...]:
        """Give each stage that the sequence's batch needs, with whether it ended (UC-02 E7.1).

        Steps that call it: get_preparation_progress 2.

        Args:
            sequence: The sequence.

        Returns:
            The stages in the order the models run, the detector first.
        """

    def run_state_after(self, card: CardId) -> InferenceRunState | None:
        """Give the state of the latest run of the models over a card (UC-52 V1.2, D-833).

        Steps that call it: list_imports 5.

        Args:
            card: The card.

        Returns:
            The state, or None when no run covered the card (QR6 in docs/design/media.md).
        """

    def batches_needing_here(
        self, media: frozenset[MediaId], coordinator: PersonId
    ) -> tuple[BatchCode, ...]:
        """Give the open batches of the coordinator's own assignments that need these files.

        Steps that call it: list_free_space_previews 5.

        Args:
            media: The media whose local files a freeing would remove.
            coordinator: The coordinator, whose own batches count and nobody else's (D-976).

        Returns:
            The batches' codes.
        """

    def versions_referencing(self, media: frozenset[MediaId]) -> tuple[str, ...]:
        """Give the names of the dataset versions that reference these files (UC-41 E3).

        Steps that call it: list_free_space_previews 6.

        Args:
            media: The media whose local files a freeing would remove.

        Returns:
            The versions' names.
        """

    def get_blanking_time(self, field: ObservationFieldId) -> dt.datetime:
        """Give the time of the last act that blanked answers of a field (BlankingView).

        Steps that call it: list_backups_holding_field_answers 2.

        Args:
            field: The observation field.

        Returns:
            The trusted time at which the act was made, which every backup run after it follows.

        Raises:
            shared_kernel.errors.UnknownIdentifierError: No act blanked an answer of the field.
        """

    def runs_reading_here(
        self, media: frozenset[MediaId], this_computer: ComputerKeyId
    ) -> tuple[str, ...]:
        """Give the names of the runs on this computer that read these files (UC-41 E5).

        Each run is named after what it covered, its card or the person's choice (D-856).

        Steps that call it: list_free_space_previews 7.

        Args:
            media: The media whose local files a freeing would remove.
            this_computer: The computer, whose runs count and no other computer's (D-976).

        Returns:
            The runs' names.
        """


class Organisations(Protocol):
    """The organisation of the data folder, which OrganisationView reads from its owner (D-1038)."""

    def current(self) -> OrganisationId:
        """Give the one organisation of the folder.

        Returns:
            Its identifier.
        """

    def get_default_grouping_interval(self) -> dt.timedelta:
        """Give the interval that groups an archive's files into sequences (D-260).

        Returns:
            The interval: 30 seconds unless a coordinator changed it.
        """

    def recycle_bin_days(self) -> int:
        """Give the days that a file waits in «Papelera», still restorable (D-968).

        Returns:
            The organisation's setting, which starts at 30.
        """


class Computers(Protocol):
    """The people of the computers' keys, which ComputerView reads from Synchronisation (D-1038).

    Media serves the media of an assignment on its holder's computer, so it asks whose computer a
    key signs for (UC-07 main.4). It erases the local copy of a person who lost her access, so it
    asks for that too (UC-36 main-delete.2, main-update.2).
    """

    def person_of(self, key: ComputerKeyId) -> PersonId | None:
        """Give the person whose computer a key signs for.

        Steps that call it: AssignmentMedia.start, LocalCopy.start and
        LocalCopy.erase_if_access_lost.

        Args:
            key: The computer's key, by its full fingerprint.

        Returns:
            The person; None while the key's registration has not arrived.
        """

    def has_lost_access(self, key: ComputerKeyId) -> bool:
        """Tell whether the person of this computer has lost her access to the organisation.

        Synchronisation owns the rule (D-769, D-929), and only it can tell a shared folder that
        the storage refuses from a provider that does not answer.

        Steps that call it: AssignmentMedia.start, LocalCopy.start and
        LocalCopy.erase_if_access_lost.

        Args:
            key: This computer's key, by its full fingerprint.

        Returns:
            True while she is deleted or inactive, or while the storage refuses this computer the
            shared folder.
        """


class MediaInStore(Protocol):
    """Tells which media the computer that imported them recorded as lying in the cloud store.

    The record is the importing computer's statement that the media it imported of a card
    reached the store with their fingerprints (UC-10 V3, step 2). No contract names it, so the
    planner fixed the record ``CardUpload`` (D-1114). Each computer derives from it, in arrival
    order, which media the store must hold, and a medium that its computer imports later waits
    for the record that follows its own upload. ``CoveredMedia`` serves the port in the running
    core, from Media's own file.

    Design source: C12 of D-1066 (a protocol for every outside service).
    """

    def recorded(self, media: Collection[MediaId]) -> frozenset[MediaId]:
        """Name the media among the given ones whose upload the importing computer recorded.

        Steps that call it: StoreCheck.run, AssignmentMedia when a download finds a problem, and
        list_unsent_media 3.

        Args:
            media: The media to look up among those that a CardUpload covers.

        Returns:
            The media with that record.
        """


class HeldCopyList(Protocol):
    """Lists the record files that this computer holds, which a backup copies (UC-15 main.4).

    ``RecordView`` serves it from Synchronisation's files, opened read-only (D-1057). Only an
    exchange that completed leaves the list whole and without the texts that acts took. After an
    update, or after an exchange that stopped or was cut off, files may be missing and a text of an
    erased message may still be there. A backup therefore copies only after an exchange that
    completed and before the next one starts (UC-15, D-957, S2 of D-1061).
    """

    def held_copies(self, folder: FolderKind) -> list[HeldCopy]:
        """List the record files of one folder of the cloud store.

        Args:
            folder: The shared, the coordinators' or the third folder.

        Returns:
            One entry for each file, ordered by name; ``HeldCopyBytes`` reads its bytes.
        """


class MemberRoles(Protocol):
    """Reads a person's roles in force through Synchronisation's people view (D-1038).

    Design source: the step people.roles_in_force of get_medium; C12 of D-1066.
    """

    def get_person(self, person: PersonId) -> PersonReading:
        """Read a person's status and the roles she holds now.

        Steps that call it: get_medium 3.
        """


@dataclass(frozen=True, kw_only=True)
# pylint: disable-next=too-many-instance-attributes  # One port per outside service (C12 of D-1066).
class MediaPorts:
    """What Media's service needs from outside its own file.

    Attributes:
        outbox: Where each command appends its records.
        clock: The trusted clock, which dates each record and each medium (D-371).
        key: This computer's key, by its full fingerprint, which signs each record (D-580).
        source: The card folder.
        store: The local files of this computer.
        work: The Desktop shell's way to start a background task (D-1059).
        visits: The visits, deployments and stations of the Field register.
        cloud: The cloud store, which serves the media that this computer does not hold.
        organisations: The organisation of the data folder and its default grouping interval,
            from Synchronisation and membership.
        destination: The backup places that this computer reaches.
        card_work: The models' run and the import's task of each card (BC3 and BC7 views).
        assignments: The takes and batches of Annotation, whose media this computer prepares.
        changes: What other modules hold about media that changed after their import.
        computers: The person of each computer's key, from Synchronisation and membership.
        people: The roles in force of each person, from Synchronisation (D-1038).
        in_store: Which media their importing computer recorded as lying in the cloud store, from
            Media's own file (UC-10 V3.2).
        held_copies: Which record files this computer holds, from Synchronisation (D-1038).
        held_copy_bytes: The bytes of each of those files, which a backup copies (D-972).
        local_work: The unsaved work of this computer's people, which a repair keeps or drops.
        queries: What other modules hold that the queries on media combine with Media's rows.
    """

    outbox: Outbox
    clock: TrustedClock
    key: ComputerKeyId
    source: SourceFolder
    store: MediaStore
    work: BackgroundWork
    visits: CardVisits
    cloud: CloudStore
    organisations: Organisations
    destination: BackupDestination
    card_work: CardWork
    assignments: Assignments
    changes: ChangeViews
    computers: Computers
    people: MemberRoles
    in_store: MediaInStore
    held_copies: HeldCopyList
    held_copy_bytes: HeldCopyBytes
    local_work: LocalWorkStore
    queries: QueryViews
