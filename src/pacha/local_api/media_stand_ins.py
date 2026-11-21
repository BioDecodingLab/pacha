"""The stand-ins that serve each part of Media's service that a later task builds.

Each call raises NotImplementedError through ``not_built`` of ``stand_ins.py``, which the local
API answers as an operation that its task has not built (501, D-1114). Media's three stand-ins
keep a file of their own, because beside the other modules' stand-ins they once went over
Pylint's limit of 1,000 lines for one module.
"""

import datetime as dt
from collections.abc import Sequence

from pacha.local_api.stand_ins import not_built
from pacha.media.card_files import CardFile
from pacha.media.domain import BackupPlace, ProtectedPassword
from pacha.shared_kernel.dtos import ArchiveSource, ClassificationTask, DatasetVersionMark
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
    TaskId,
)
from pacha.shared_kernel.values import Fingerprint


class MediaPartsNotBuilt:
    """Serves CardWork and ChangeViews, the two ports of Media that no adapter serves yet.

    CardWork reads the models' run over a card and the card's import task. ChangeViews reads what
    other modules hold about media that changed after their import: the answers, the batches, the
    dataset versions, the stations and the tasks. Both wait for the adapters over their owners'
    views (D-1038). Until then each call raises NotImplementedError, which the local API answers
    as an operation that its task has not built (501).
    """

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
        """Refuse to tell a station's protection, since no view of the Field register gives it yet.

        Args:
            deployment: The deployment.

        Raises:
            NotImplementedError: Always.
        """
        del deployment  # No view of the Field register gives a station's protection.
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
    (UC-15 E4). The local store lies in the data folder, but the cloud store's folder is known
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
