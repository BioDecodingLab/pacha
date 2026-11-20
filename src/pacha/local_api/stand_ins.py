"""The stand-ins that serve each part of a service that a later task builds.

A stand-in refuses every call with NotImplementedError, which the local API answers as an
operation that its task has not built (501, D-1114). Each one waits for the task that builds an
adapter (C12 of D-1066) or reads another module's data through its owner's view (D-1038), and
that task replaces it with one line in ``core.py``.
"""

import datetime as dt
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import NoReturn

from pacha.annotation.domain import LocalWork
from pacha.field_register.domain import Entry
from pacha.media.card_files import CameraTags, CardFile
from pacha.media.domain import BackupPlace, ProtectedPassword
from pacha.shared_kernel.dtos import (
    CardVisit,
    ClassificationTask,
    ControlPhotoOffer,
    DownloadOutcome,
    FileView,
    FormQuestion,
    ImportRequest,
    ModelToImport,
    PartitionScope,
    PendingItem,
    SearchMatch,
    SequenceAnswer,
    UnsavedWork,
)
from pacha.shared_kernel.enumerations import BackupPlaceProblemReason, FolderKind, Role, VisitAction
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    BackupPlaceId,
    CameraId,
    CardId,
    DeploymentId,
    EpicollectEntryId,
    FieldOfASequenceId,
    MediaId,
    ModelId,
    OrganisationId,
    PartitionLockId,
    PersonId,
    SequenceId,
    StationId,
    SurveyId,
    TaskId,
    VisitId,
)
from pacha.shared_kernel.values import Fingerprint, Interval
from pacha.shared_kernel.views import (
    Deployment,
    OwnerFile,
    PendingWorkView,
    SearchView,
    Visit,
)


def not_built(part: str) -> NoReturn:
    """Refuse a call that needs a part no task has built, so the local API answers 501.

    Args:
        part: The part that the call needs, which the error's message names.

    Raises:
        NotImplementedError: Always.
    """
    message = f"no adapter serves {part} yet, so the operation that needs it cannot run"
    raise NotImplementedError(message)


class AnnotationPartsNotBuilt:
    """Serves the three ports of Annotation that no adapter serves yet.

    The reads of other modules' data, the cloud store's marks of a partition lock and this
    computer's unsaved work wait for the tasks that read the views, the cloud store and the local
    work store. Until then each call raises NotImplementedError, which the local API answers as an
    operation that its task has not built (501). An act keeps what it wrote before the call:
    ``abandon_partition`` appends the lock's removal, then meets ``drop_proposal``, so its record
    waits to be sent although the window reads 501.
    """

    def sequences_of(self, scope: PartitionScope) -> frozenset[SequenceId]:
        """Refuse to list the sequences of a level, since no view serves the read.

        Args:
            scope: The level of the request.

        Raises:
            NotImplementedError: Always.
        """
        del scope  # No view reads the level.
        not_built("the sequences of a level")

    def survey_code(self, survey: SurveyId) -> str:
        """Refuse to give a survey's code, since no view serves the read.

        Args:
            survey: The survey.

        Raises:
            NotImplementedError: Always.
        """
        del survey  # No view reads the survey.
        not_built("the code of a survey")

    def last_marked(self, lock: PartitionLockId) -> dt.datetime | None:
        """Refuse to read a lock's last mark, since no adapter reads the cloud store's marks.

        Args:
            lock: The lock.

        Raises:
            NotImplementedError: Always.
        """
        del lock  # No adapter reads the mark.
        not_built("the marks of a partition lock")

    def mark_alive(self, lock: PartitionLockId, at: dt.datetime) -> None:
        """Refuse to mark a lock alive, since no adapter writes the cloud store's marks.

        Args:
            lock: The lock.
            at: The trusted time of the mark.

        Raises:
            NotImplementedError: Always.
        """
        del lock, at  # No adapter writes the mark.
        not_built("the marks of a partition lock")

    def drop_tracks(self, annotator: PersonId, sequence: SequenceId) -> None:
        """Refuse to drop a sequence's tracks, since no adapter serves the unsaved work.

        Args:
            annotator: The annotator.
            sequence: The sequence.

        Raises:
            NotImplementedError: Always.
        """
        del annotator, sequence  # No adapter keeps the work.
        not_built("the unsaved work")

    def keep_answers(
        self, annotator: PersonId, sequence: SequenceId, partial_answer: SequenceAnswer
    ) -> None:
        """Refuse to keep a sequence's answers, since no adapter serves the unsaved work.

        Args:
            annotator: The annotator.
            sequence: The sequence.
            partial_answer: The answers so far.

        Raises:
            NotImplementedError: Always.
        """
        del annotator, sequence, partial_answer  # No adapter keeps the work.
        not_built("the unsaved work")

    def drop_proposal(self, coordinator: PersonId, lock: PartitionLockId) -> None:
        """Refuse to drop a partition's proposal, since no adapter serves the unsaved work.

        Args:
            coordinator: The coordinator.
            lock: The lock of the proposal.

        Raises:
            NotImplementedError: Always.
        """
        del coordinator, lock  # No adapter keeps the work.
        not_built("the unsaved work")

    def keep_work(
        self, member: PersonId, field_of_a_sequence: FieldOfASequenceId, work: UnsavedWork
    ) -> None:
        """Refuse to keep a field's work, since no adapter serves the unsaved work.

        Args:
            member: The member.
            field_of_a_sequence: The field.
            work: The work so far.

        Raises:
            NotImplementedError: Always.
        """
        del member, field_of_a_sequence, work  # No adapter keeps the work.
        not_built("the unsaved work")

    def open_work(self, assignment: AssignmentId) -> LocalWork:
        """Refuse to open an assignment's work, since no adapter serves the unsaved work.

        Args:
            assignment: The assignment.

        Raises:
            NotImplementedError: Always.
        """
        del assignment  # No adapter keeps the work.
        not_built("the unsaved work")


class FieldRegisterPartsNotBuilt:
    """Serves the three reads of the Field register that no view serves yet.

    The organisation of the data folder, the cards that Media imported and the confirmed times of
    a deployment's media wait for the task that reads them through the views of their owners
    (D-1038). Until then each call raises NotImplementedError, which the local API answers as an
    operation that its task has not built (501).
    """

    def current(self) -> OrganisationId:
        """Refuse to name the data folder's organisation, since no view serves the read.

        Raises:
            NotImplementedError: Always.
        """
        not_built("the organisation of the data folder")

    def is_imported(self, card: CardId) -> bool:
        """Refuse to tell whether Media imported a card, since no view serves the read.

        Args:
            card: The card.

        Raises:
            NotImplementedError: Always.
        """
        del card  # No view reads the cards.
        not_built("the cards that Media imported")

    def last_confirmed_time(self, deployment: DeploymentId) -> dt.datetime | None:
        """Refuse to give a deployment's last confirmed time, since no view serves the read.

        Args:
            deployment: The deployment.

        Raises:
            NotImplementedError: Always.
        """
        del deployment  # No view reads the media's times.
        not_built("the confirmed times of a deployment's media")


class EpicollectNotBuilt:
    """Serves the Field register's Epicollect project, which no adapter serves yet.

    The register reads the organisation's Epicollect5 project through its read-only interface
    (D-363). No task has built the adapter of that port, so each call raises NotImplementedError,
    which the local API answers as an operation that its task has not built (501).
    """

    def check_access(self, client_id: str, client_secret: str) -> None:
        """Refuse to check a client app's access, since no adapter reaches the project.

        Args:
            client_id: The client app's identifier.
            client_secret: The client app's secret.

        Raises:
            NotImplementedError: Always.
        """
        del client_id, client_secret  # No adapter reaches the project.
        not_built("the Epicollect project")

    def find_entry(
        self, camera: CameraId, station: StationId, day: dt.date, action: VisitAction
    ) -> EpicollectEntryId | None:
        """Refuse to find a visit's entry, since no adapter reaches the project.

        Args:
            camera: The camera.
            station: The station.
            day: The day of the visit.
            action: What the visit did with the camera.

        Raises:
            NotImplementedError: Always.
        """
        del camera, station, day, action  # No adapter reaches the project.
        not_built("the Epicollect project")

    def read_entries(self, request: ImportRequest) -> list[Entry]:
        """Refuse to read the entries of an import, since no adapter reaches the project.

        Args:
            request: The import's request.

        Raises:
            NotImplementedError: Always.
        """
        del request  # No adapter reaches the project.
        not_built("the Epicollect project")

    def read_questions(self, register_file: str | None) -> list[FormQuestion]:
        """Refuse to read the form's questions, since no adapter reaches the project.

        Args:
            register_file: The register file, or None.

        Raises:
            NotImplementedError: Always.
        """
        del register_file  # No adapter reaches the project.
        not_built("the Epicollect project")

    def has_entry(self, identifier: str) -> bool:
        """Refuse to tell whether the project holds an entry, since no adapter reaches it.

        Args:
            identifier: The entry's identifier in the project.

        Raises:
            NotImplementedError: Always.
        """
        del identifier  # No adapter reaches the project.
        not_built("the Epicollect project")

    def read_entries_of_station(
        self,
        station: StationId,
        first_photo_time: dt.datetime | None,
        period: Interval[dt.datetime] | None,
    ) -> list[Entry]:
        """Refuse to read a station's entries, since no adapter reaches the project.

        Args:
            station: The station.
            first_photo_time: The time of a card's first photo, or None.
            period: The period of the entries, or None.

        Raises:
            NotImplementedError: Always.
        """
        del station, first_photo_time, period  # No adapter reaches the project.
        not_built("the Epicollect project")

    def read_chosen_entries(self, entries: set[EpicollectEntryId]) -> list[Entry]:
        """Refuse to read the entries that a coordinator chose, since no adapter reaches them.

        Args:
            entries: The entries, by Epicollect's identifiers.

        Raises:
            NotImplementedError: Always.
        """
        del entries  # No adapter reaches the project.
        not_built("the Epicollect project")


class PendingWorkNotBuilt(PendingWorkView):
    """The view of the work that waits for each role, which no module serves yet.

    UC-51 main.2 reads each kind of pending item through the view of the module that owns it, and
    no task builds those views yet. Until then a read raises NotImplementedError, so
    get_pending_work answers 501.
    """

    def __init__(self, folder: Path) -> None:
        """Name the data folder as the view's file, since no single module owns the waiting work.

        Args:
            folder: PACHA's data folder, which the stand-in never reads.
        """
        super().__init__(OwnerFile(folder))

    def pending_of(self, member: PersonId, role: Role) -> list[PendingItem]:
        """Refuse to list a role's waiting work, since no view serves the read.

        Args:
            member: The person.
            role: One of her roles in force.

        Raises:
            NotImplementedError: Always.
        """
        del member, role  # No view reads the waiting work.
        not_built("the waiting work of a role")


class SearchNotBuilt(SearchView):
    """The view of the names that a person's roles let her find, which no module serves yet.

    The names belong to several modules, and no task builds their views yet. Until then a read
    raises NotImplementedError, so list_matches answers 501.
    """

    def __init__(self, folder: Path) -> None:
        """Name the data folder as the view's file, since no single module owns the names.

        Args:
            folder: PACHA's data folder, which the stand-in never reads.
        """
        super().__init__(OwnerFile(folder))

    def names_containing(self, name_part: str, roles: set[Role]) -> list[SearchMatch]:
        """Refuse to find names, since no view serves the read.

        Args:
            name_part: The text that a name holds.
            roles: The roles in force of the person who searches.

        Raises:
            NotImplementedError: Always.
        """
        del name_part, roles  # No view reads the names.
        not_built("the names that a person may find")


class ModelsPartsNotBuilt:
    """Serves the three ports of Models and datasets that no adapter serves yet.

    The public model source (S12 of D-1061), the cloud store's removal of a weights file and the
    weights files that the cloud store holds wait for the tasks that build their adapters and read
    the views of Synchronisation and membership (D-1038). Until then each call raises
    NotImplementedError, which the local API answers as an operation that its task has not built
    (501).
    """

    def check_runnable(self, model_to_import: ModelToImport) -> bool:
        """Refuse to check that a model runs, since no adapter reads the model source.

        Args:
            model_to_import: The model.

        Raises:
            NotImplementedError: Always.
        """
        del model_to_import  # No adapter reads the source.
        not_built("the model source")

    def weights_size(self, model_to_import: ModelToImport) -> float:
        """Refuse to size a model's weights, since no adapter reads the model source.

        Args:
            model_to_import: The model.

        Raises:
            NotImplementedError: Always.
        """
        del model_to_import  # No adapter reads the source.
        not_built("the model source")

    def store_weights(self, model_to_import: ModelToImport) -> None:
        """Refuse to store a model's weights, since no adapter reads the model source.

        Args:
            model_to_import: The model.

        Raises:
            NotImplementedError: Always.
        """
        del model_to_import  # No adapter reads the source.
        not_built("the model source")

    def last_download(self, model_to_import: ModelToImport) -> DownloadOutcome:
        """Refuse to report a model's download, since no adapter reads the model source.

        Args:
            model_to_import: The model.

        Raises:
            NotImplementedError: Always.
        """
        del model_to_import  # No adapter reads the source.
        not_built("the model source")

    def categories_of(self, model_to_import: ModelToImport) -> list[str]:
        """Refuse to list a model's categories, since no adapter reads the model source.

        Args:
            model_to_import: The model.

        Raises:
            NotImplementedError: Always.
        """
        del model_to_import  # No adapter reads the source.
        not_built("the model source")

    def remove_file(self, model: ModelId) -> None:
        """Refuse to remove a weights file, since no adapter writes the cloud store.

        Args:
            model: The model whose weights file goes.

        Raises:
            NotImplementedError: Always.
        """
        del model  # No adapter writes the cloud store.
        not_built("the removal of weights files from the cloud store")

    def may_delete(self, member: PersonId) -> bool:
        """Refuse to say whether an account may delete weights files, since no view serves it.

        Args:
            member: The person.

        Raises:
            NotImplementedError: Always.
        """
        del member  # No view reads the storage accounts.
        not_built("the weights files of the cloud store")

    def file_exists(self, m: ModelId) -> bool:
        """Refuse to say whether the cloud store holds a weights file, since no view serves it.

        Args:
            m: The model.

        Raises:
            NotImplementedError: Always.
        """
        del m  # No view reads the cloud files.
        not_built("the weights files of the cloud store")


class MediaPartsNotBuilt:
    """Serves the three ports of Media that no adapter serves yet.

    The local store needs a folder and a read of each medium's path, which no task placed yet
    (TC-11). The visits and the other modules' work on a card wait for adapters over their
    owners' views (D-1038), so each call answers 501, as an operation not built yet.
    """

    def free_space(self) -> int:
        """Refuse to measure the local store, since no task placed it.

        Raises:
            NotImplementedError: Always.
        """
        not_built("the local store")

    def copy_file(self, file: CardFile, card_folder: str) -> bool:
        """Refuse to copy a card's file into the local store, since no task placed it.

        Args:
            file: The file of the card folder.
            card_folder: The card folder.

        Raises:
            NotImplementedError: Always.
        """
        del file, card_folder  # No store holds the copy.
        not_built("the local store")

    def holds(self, medium: MediaId) -> bool:
        """Refuse to say whether the local store holds a medium, since no task placed it.

        Args:
            medium: The medium.

        Raises:
            NotImplementedError: Always.
        """
        del medium  # No store holds the medium.
        not_built("the local store")

    def remove_file(self, medium: MediaId) -> None:
        """Refuse to remove a medium from the local store, since no task placed it.

        Args:
            medium: The medium.

        Raises:
            NotImplementedError: Always.
        """
        del medium  # No store holds the medium.
        not_built("the local store")

    def read(self, medium: MediaId) -> bytes:
        """Refuse to read a medium from the local store, since no task placed it.

        Args:
            medium: The medium.

        Raises:
            NotImplementedError: Always.
        """
        del medium  # No store holds the medium.
        not_built("the local store")

    def get_visit(self, visit: VisitId) -> CardVisit:
        """Refuse to read a visit, since no adapter reads the Field register's views.

        Args:
            visit: The visit.

        Raises:
            NotImplementedError: Always.
        """
        del visit  # No adapter reads the visits.
        not_built("the visits of the Field register")

    def get_deployment(self, visit: VisitId) -> Deployment:
        """Refuse to read a visit's deployment, since no adapter reads the Field register's views.

        Args:
            visit: The visit.

        Raises:
            NotImplementedError: Always.
        """
        del visit  # No adapter reads the deployments.
        not_built("the deployments of the Field register")

    def taking_out(self, deployment: DeploymentId, card: CardId) -> VisitId | None:
        """Refuse to name the visit that took a card out, since no adapter reads the visits."""
        del deployment, card  # No adapter reads the visits.
        not_built("the visits of the Field register")

    def get_visits(self, deployment: DeploymentId) -> list[Visit]:
        """Refuse to list a deployment's visits, since no adapter reads the Field register's views.

        Args:
            deployment: The deployment.

        Raises:
            NotImplementedError: Always.
        """
        del deployment  # No adapter reads the visits.
        not_built("the visits of the Field register")

    def get_visits_by_id(self, deployment: DeploymentId) -> Mapping[VisitId, Visit]:
        """Refuse to list a deployment's visits, since no adapter reads the Field register's views.

        Args:
            deployment: The deployment.

        Raises:
            NotImplementedError: Always.
        """
        del deployment  # No adapter reads the visits.
        not_built("the visits of the Field register")

    def find_visits(
        self, station: StationId | None, deployment: DeploymentId | None
    ) -> list[CardVisit]:
        """Refuse to find the visits that took a card out, since no adapter reads the visits.

        Args:
            station: The station of the card folder, if known.
            deployment: The deployment of the card folder, if known.

        Raises:
            NotImplementedError: Always.
        """
        del station, deployment  # No adapter reads the visits.
        not_built("the visits of the Field register")

    def find_deployment(self, deployment: DeploymentId) -> Deployment:
        """Refuse to read a deployment, since no adapter reads the Field register's views.

        Args:
            deployment: The deployment.

        Raises:
            NotImplementedError: Always.
        """
        del deployment  # No adapter reads the deployments.
        not_built("the deployments of the Field register")

    def survey_name_of(self, deployment: DeploymentId) -> str | None:
        """Refuse to name a deployment's survey, since no adapter reads the Field register's views.

        Args:
            deployment: The deployment.

        Raises:
            NotImplementedError: Always.
        """
        del deployment  # No adapter reads the surveys.
        not_built("the surveys of the Field register")

    def get_camera(self, deployment: DeploymentId) -> CameraTags:
        """Refuse to read a deployment's camera, since no adapter reads the Field register's views.

        Args:
            deployment: The deployment.

        Raises:
            NotImplementedError: Always.
        """
        del deployment  # No adapter reads the cameras.
        not_built("the cameras of the Field register")

    def entry_control_photos(self, deployment: DeploymentId) -> list[ControlPhotoOffer]:
        """Refuse to list a deployment's control photos, since no adapter reads them.

        Args:
            deployment: The deployment.

        Raises:
            NotImplementedError: Always.
        """
        del deployment  # No adapter reads the control photos.
        not_built("the control photos of the Field register")

    def arrival_photo_tolerance(self) -> dt.timedelta:
        """Refuse to give the arrival photo's tolerance, since no adapter reads the organisation.

        Raises:
            NotImplementedError: Always.
        """
        not_built("the organisation's tolerance of the arrival photo")

    def classification_of(self, card: CardId) -> ClassificationTask:
        """Refuse to read a card's classification, since no adapter reads the inference runs.

        Args:
            card: The card.

        Raises:
            NotImplementedError: Always.
        """
        del card  # No adapter reads the runs.
        not_built("the classification of a card")

    def import_task_of(self, card_label: str) -> TaskId:
        """Refuse to name a card's import task, since no adapter reads the shell's tasks.

        Args:
            card_label: The card's label.

        Raises:
            NotImplementedError: Always.
        """
        del card_label  # No adapter reads the tasks.
        not_built("the import task of a card")


class MediaCloudNotBuilt:
    """Serves Media's cloud store, which no adapter serves yet.

    Media copies a card's files to the cloud store, restores them and checks their hashes there
    (UC-14, UC-15). No task has built the adapter of that port, and the cloud store's folder is
    known only once a person signs in. Until then each call raises NotImplementedError, which the
    local API answers as an operation that its task has not built (501).
    """

    def copy_file(self, file: FileView, card_folder: str) -> bool:
        """Refuse to copy a medium's file to the cloud store, since no adapter reaches it.

        Args:
            file: The file to copy.
            card_folder: The card folder that holds the file.

        Raises:
            NotImplementedError: Always.
        """
        del file, card_folder  # No adapter reaches the cloud store.
        not_built("Media's cloud store")

    def free_space(self) -> int:
        """Refuse to measure the cloud store, since no adapter reaches it.

        Raises:
            NotImplementedError: Always.
        """
        not_built("Media's cloud store")

    def restore_file(self, medium: MediaId, content: bytes, folder: FolderKind) -> bool:
        """Refuse to restore a medium's file in the cloud store, since no adapter reaches it.

        Args:
            medium: The medium.
            content: The file's bytes.
            folder: The folder of the cloud store that takes the file.

        Raises:
            NotImplementedError: Always.
        """
        del medium, content, folder  # No adapter reaches the cloud store.
        not_built("Media's cloud store")

    def hash_of(self, medium: MediaId, folder: FolderKind) -> str:
        """Refuse to read a medium's hash in the cloud store, since no adapter reaches it.

        Args:
            medium: The medium.
            folder: The folder of the cloud store that holds the file.

        Raises:
            NotImplementedError: Always.
        """
        del medium, folder  # No adapter reaches the cloud store.
        not_built("Media's cloud store")

    def reachable(self) -> bool:
        """Refuse to tell whether the cloud store answers, since no adapter reaches it.

        Raises:
            NotImplementedError: Always.
        """
        not_built("Media's cloud store")

    def fetch(self, medium: MediaId) -> bytes:
        """Refuse to download a medium's file from the cloud store, since no adapter reaches it.

        Args:
            medium: The medium.

        Raises:
            NotImplementedError: Always.
        """
        del medium  # No adapter reaches the cloud store.
        not_built("Media's cloud store")


class BackupPlacesNotBuilt:
    """Serves Media's backup destination until its adapter receives its parts.

    `RcloneBackupDestination` serves the port, but it needs a running rclone daemon, the folder of
    the local store and the cloud store's folder, so that no place shares their disk or account
    (UC-15 E4). No task has placed the local store (TC-11), and the cloud store's folder is known
    only once a person signs in. Until then each call raises NotImplementedError, which the local
    API answers as an operation that its task has not built (501).
    """

    def keep_location(self, place: BackupPlace, location: str) -> None:
        """Refuse to keep where a place lies, since the destination lacks its parts.

        Args:
            place: The new place.
            location: The place's disk folder or cloud account.

        Raises:
            NotImplementedError: Always.
        """
        del place, location  # No destination keeps the location.
        not_built("the backup destination")

    def keep_password(self, backup_password: str) -> ProtectedPassword:
        """Refuse to protect the coordinators' password, since the destination lacks its parts.

        Args:
            backup_password: The password in clear text.

        Raises:
            NotImplementedError: Always.
        """
        del backup_password  # No destination protects the password.
        not_built("the backup destination")

    def free_space(self, place: BackupPlaceId | str) -> int:
        """Refuse to measure a place, since the destination lacks its parts.

        Args:
            place: The place, or its location.

        Raises:
            NotImplementedError: Always.
        """
        del place  # No destination reaches the place.
        not_built("the backup destination")

    def copy_and_check(
        self,
        place: BackupPlaceId,
        medium: MediaId,
        content: bytes,
        locked: ProtectedPassword | None,
    ) -> bool:
        """Refuse to copy a medium's file to a place, since the destination lacks its parts.

        Args:
            place: The place.
            medium: The medium.
            content: The file's bytes.
            locked: The coordinators' password for an original that carries GPS, or None.

        Raises:
            NotImplementedError: Always.
        """
        del place, medium, content, locked  # No destination reaches the place.
        not_built("the backup destination")

    def check_copy(
        self,
        place: BackupPlaceId,
        medium: MediaId,
        fingerprint: Fingerprint,
        locked: ProtectedPassword | None,
    ) -> bool:
        """Refuse to check a copy on a place, since the destination lacks its parts.

        Args:
            place: The place.
            medium: The medium.
            fingerprint: The medium's recorded SHA-256.
            locked: The coordinators' password when the copy lies in their part, or None.

        Raises:
            NotImplementedError: Always.
        """
        del place, medium, fingerprint, locked  # No destination reaches the place.
        not_built("the backup destination")

    def lock_coordinators_part(self, place: BackupPlaceId, password: ProtectedPassword) -> None:
        """Refuse to lock a place's coordinators' part, since the destination lacks its parts.

        Args:
            place: The place.
            password: The password that locks the run.

        Raises:
            NotImplementedError: Always.
        """
        del place, password  # No destination reaches the place.
        not_built("the backup destination")

    def remove_listed_files(
        self,
        place: BackupPlaceId,
        media: set[MediaId],
        passwords: Sequence[ProtectedPassword],
    ) -> None:
        """Refuse to remove copies from a place, since the destination lacks its parts.

        Args:
            place: The place.
            media: The media whose copies leave the place.
            passwords: The passwords that may lock an original in the coordinators' part.

        Raises:
            NotImplementedError: Always.
        """
        del place, media, passwords  # No destination reaches the place.
        not_built("the backup destination")

    def restore_record_files(
        self, place: BackupPlaceId | None, backup_password: str | None
    ) -> None:
        """Refuse to restore the record files from a place, since the destination lacks its parts.

        Args:
            place: The place, or None.
            backup_password: The coordinators' backup password, or None.

        Raises:
            NotImplementedError: Always.
        """
        del place, backup_password  # No destination reaches the place.
        not_built("the backup destination")

    def connected(self, place: BackupPlaceId) -> bool:
        """Refuse to tell whether a place is connected, since the destination lacks its parts.

        Args:
            place: The place.

        Raises:
            NotImplementedError: Always.
        """
        del place  # No destination reaches the place.
        not_built("the backup destination")

    def problem(self, location: str) -> BackupPlaceProblemReason | None:
        """Refuse to check a new place's location, since the destination lacks its parts.

        Args:
            location: The place's disk folder or cloud account.

        Raises:
            NotImplementedError: Always.
        """
        del location  # No destination reaches the location.
        not_built("the backup destination")

    def opens_coordinators_part(self, place: BackupPlaceId, backup_password: str) -> bool:
        """Refuse to try a password on a place, since the destination lacks its parts.

        Args:
            place: The place.
            backup_password: The password to try.

        Raises:
            NotImplementedError: Always.
        """
        del place, backup_password  # No destination reaches the place.
        not_built("the backup destination")

    def read_file(
        self, place: BackupPlaceId, medium: MediaId, locked: ProtectedPassword | None
    ) -> bytes:
        """Refuse to read a medium's file from a place, since the destination lacks its parts.

        Args:
            place: The place.
            medium: The medium.
            locked: A password that may open the coordinators' part, or None for the plain part.

        Raises:
            NotImplementedError: Always.
        """
        del place, medium, locked  # No destination reaches the place.
        not_built("the backup destination")
