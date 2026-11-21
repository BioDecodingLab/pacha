"""The stand-ins that serve each part of Media's service that a later task builds.

Each call raises NotImplementedError through ``not_built`` of ``stand_ins.py``, which the local
API answers as an operation that its task has not built (501, D-1114). Media's three stand-ins
keep a file of their own, because beside the other modules' stand-ins they would go over Pylint's
limit of 1,000 lines for one module.
"""

import datetime as dt
from collections.abc import Mapping, Sequence

from pacha.local_api.stand_ins import not_built
from pacha.media.card_files import CameraTags, CardFile
from pacha.media.domain import BackupPlace, ProtectedPassword
from pacha.shared_kernel.dtos import (
    ArchiveSource,
    CardVisit,
    ClassificationTask,
    ControlPhotoOffer,
    DatasetVersionMark,
)
from pacha.shared_kernel.enumerations import BackupPlaceProblemReason, FolderKind
from pacha.shared_kernel.identifiers import (
    BackupPlaceId,
    BatchCode,
    BatchId,
    CardId,
    DeploymentId,
    MediaId,
    PersonId,
    SequenceId,
    StationId,
    TaskId,
    VisitId,
)
from pacha.shared_kernel.values import Fingerprint
from pacha.shared_kernel.views import Deployment, Visit


# pylint: disable-next=too-many-public-methods  # One stand-in serves four ports.
class MediaPartsNotBuilt:
    """Serves the four ports of Media that no adapter serves yet.

    The local store needs a folder in the data folder and a read of each medium's path, which no
    task has placed yet (TC-11). The Field register's visits and what other modules do with a card
    wait for the adapters over their owners' views (D-1038). Until then each call raises
    NotImplementedError, which the local API answers as an operation that its task has not built
    (501).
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

    def receive_file(self, medium: MediaId, content: bytes) -> None:
        """Refuse to keep a medium's file in the local store, since no task placed it.

        Args:
            medium: The medium.
            content: The file's bytes.

        Raises:
            NotImplementedError: Always.
        """
        del medium, content  # No store holds the medium.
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

    def get_visits(self, deployment: DeploymentId) -> list[Visit]:
        """Refuse to list a deployment's visits, since no adapter reads the Field register's views.

        Args:
            deployment: The deployment.

        Raises:
            NotImplementedError: Always.
        """
        del deployment  # No adapter reads the visits.
        not_built("the visits of the Field register")

    def find_station(self, code: str) -> StationId | None:
        """Refuse to find the station of a folder's code, since no adapter reads the stations.

        Args:
            code: The station's code.

        Raises:
            NotImplementedError: Always.
        """
        del code  # No adapter reads the stations.
        not_built("the stations of the Field register")

    def taking_out(self, deployment: DeploymentId, card: CardId) -> VisitId | None:
        """Refuse to name the visit that took a moved card out, since no adapter reads the visits.

        Args:
            deployment: The deployment that the card moves to.
            card: The card.

        Raises:
            NotImplementedError: Always.
        """
        del deployment, card  # No adapter reads the visits.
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

    def authors_of(self, sequence: SequenceId) -> frozenset[PersonId]:
        """Refuse to name a sequence's authors, since no adapter reads Annotation's view.

        Args:
            sequence: The sequence.

        Raises:
            NotImplementedError: Always.
        """
        del sequence  # No adapter reads the answers.
        not_built("the authors of a sequence's answers")

    def code_of(self, batch: BatchId) -> BatchCode:
        """Refuse to name a batch's code, since no adapter reads Annotation's view.

        Args:
            batch: The batch.

        Raises:
            NotImplementedError: Always.
        """
        del batch  # No adapter reads the batches.
        not_built("the code of a batch")

    def station_protected(self, deployment: DeploymentId) -> bool:
        """Refuse to tell a station's protection, since no adapter reads the Field register.

        Args:
            deployment: The deployment.

        Raises:
            NotImplementedError: Always.
        """
        del deployment  # No adapter reads the stations.
        not_built("the protection of a station")

    def dataset_marks(self, media: frozenset[MediaId]) -> tuple[DatasetVersionMark, ...]:
        """Refuse to mark dataset versions, since no adapter reads Models and datasets.

        Args:
            media: The moved media.

        Raises:
            NotImplementedError: Always.
        """
        del media  # No adapter reads the dataset versions.
        not_built("the dataset versions of moved media")

    def import_started_at(self, card_label: str) -> dt.datetime:
        """Refuse to date a card's latest import, since no adapter reads the shell's tasks.

        Args:
            card_label: The card's label.

        Raises:
            NotImplementedError: Always.
        """
        del card_label  # No adapter reads the tasks.
        not_built("the start of a card's import")

    def archive_task_of(self, source: ArchiveSource) -> TaskId:
        """Refuse to name an archive's import task, since no adapter reads the shell's tasks.

        Args:
            source: The archive.

        Raises:
            NotImplementedError: Always.
        """
        del source  # No adapter reads the tasks.
        not_built("the import task of an archive")


class MediaCloudNotBuilt:
    """Serves Media's cloud store until a person signs in to the organisation's storage.

    Media copies a card's files to the cloud store, restores them, checks their hashes there and
    downloads an assignment's media (UC-14, UC-15, UC-01). The adapter RcloneCloudStore needs the
    rclone names of the folders this computer reaches, which are known only once a person signs
    in, and no task builds the sign-in yet. Until then each call raises NotImplementedError, which
    the local API answers as an operation that its task has not built (501).
    """

    def copy_file(self, file: CardFile, card_folder: str, folder: FolderKind) -> bool:
        """Refuse to copy a medium's file to the cloud store, since no adapter reaches it.

        Args:
            file: The file to copy.
            card_folder: The card folder that holds the file.
            folder: The folder of the cloud store that takes the copy.

        Raises:
            NotImplementedError: Always.
        """
        del file, card_folder, folder  # No adapter reaches the cloud store.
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
