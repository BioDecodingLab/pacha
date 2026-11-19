"""The ports of Media: a protocol for each outside service it uses.

A test plugs a fake in behind each protocol, and an adapter serves it in PACHA (C12 of D-1066).
The class diagram types the files of a card folder as FileView; SourceFolder and MediaStore take
the whole CardFile instead, because the import reads each file's fingerprint, camera serial
number and GPS mark, and checks each copy against the fingerprint.
"""

from dataclasses import dataclass
from typing import Protocol

from pacha.media.card_files import CardFile
from pacha.media.domain import ArchiveTree, BackupPlace, CardMedium, ProtectedPassword
from pacha.shared_kernel.dtos import (
    ArchiveSource,
    CardVisit,
    FileView,
    IndividualAnswer,
    UnsavedWork,
)
from pacha.shared_kernel.enumerations import BackupPlaceProblemReason, CardProblem, StorageProblem
from pacha.shared_kernel.identifiers import (
    BackupPlaceId,
    ComputerKeyId,
    DeploymentId,
    MediaId,
    PersonId,
    SequenceId,
    TrackId,
    VisitId,
)
from pacha.shared_kernel.records import Record
from pacha.shared_kernel.services import TrustedClock
from pacha.shared_kernel.views import Deployment, Visit
from pacha.shared_kernel.work import BackgroundWork


class SourceFolder(Protocol):
    """Hides the source folder behind a protocol, so a test plugs in a fake.

    Design source: C12 of D-1066 (a protocol for every outside service); named in the outside
    effects of the contracts.
    """

    def files(self, card_folder: str) -> list[CardFile]:
        """Reads every file of a card folder, in the order of their paths, and changes nothing.

        Steps that call it: import_card 4, import_archive 11, count_files_already_imported 2,
        get_card_import_preview 2, get_free_space_check 2, list_files_outside_period 2,
        list_files_of_other_camera 2, list_files_without_time 2 and 3 more.

        Raises:
            OSError: When the card folder, or a file in it, cannot be read (UC-14 E18).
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


class MediaStore(Protocol):
    """Hides the media store behind a protocol, so a test plugs in a fake.

    Design source: C12 of D-1066 (a protocol for every outside service); named in the outside
    effects of the contracts.
    """

    def free_space(self) -> int:
        """Gives the free bytes of the volume that holds the local store, and changes nothing.

        Steps that call it: import_card 7, import_archive 8 and get_free_space_check 3.
        """

    def copy_file(self, file: CardFile, card_folder: str) -> bool:
        """Copies a file of a card folder into the store, and checks the copy (D-584).

        Returns True when the copy's fingerprint equals the file's; a copy that differs leaves
        the store.

        Steps that call it: import_card 11.

        Raises:
            ValueError: When the card folder has no name of its own, such as a drive root, since
                the store keeps one folder per card, named after it (TC-11).
        """

    def holds(self, medium: MediaId) -> bool:
        """Tells whether the store holds the file of a medium, and changes nothing.

        Steps that call it: free_space 3, list_free_space_previews 3, get_free_space_result 3,
        get_media_wait 4, count_fields_waiting_for_media 4, list_field_missing_media 4,
        list_sequence_media 4, list_inference_missing_media 4 and 2 more.
        """

    def remove_file(self, medium: MediaId) -> None:
        """Removes the local file of a medium; a medium without a local file changes nothing.

        Steps that call it: free_space 6.
        """

    def read(self, medium: MediaId) -> bytes:
        """Reads the local file of a medium, and changes nothing.

        Steps that call it: get_medium 4 and back_up_media 7.

        Raises:
            FileNotFoundError: When the store holds no file of the medium.
        """


class CloudStore(Protocol):
    """Hides the cloud store behind a protocol, so a test plugs in a fake.

    Design source: C12 of D-1066 (a protocol for every outside service); named in the outside
    effects of the contracts.
    """

    def copy_file(self, file: FileView, card_folder: str) -> bool:
        """Asks the outside service behind this port to act.

        Steps that call it: import_archive 13.
        """

    def free_space(self) -> int:
        """Asks this service for data and changes nothing.

        Steps that call it: restore_from_backup 3 and get_restore_plan 4.
        """

    def restore_file(self, medium: MediaId, content: bytes) -> bool:
        """Asks the outside service behind this port to act.

        Steps that call it: restore_from_backup 9.
        """

    def hash_of(self, medium: MediaId) -> str:
        """Asks this service for data and changes nothing.

        Steps that call it: free_space 4 and list_free_space_previews 4.
        """

    def reachable(self) -> bool:
        """Asks this service for data and changes nothing.

        Steps that call it: get_cloud_connection 2.
        """

    def fetch(self, medium: MediaId) -> bytes:
        """Asks this service for data and changes nothing.

        Steps that call it: get_medium 5.
        """


class BackupDestination(Protocol):
    """Hides the backup destination behind a protocol, so a test plugs in a fake.

    Design source: C12 of D-1066 (a protocol for every outside service); named in the outside
    effects of the contracts.
    """

    def keep_location(self, place: BackupPlace, location: str) -> None:
        """Asks the outside service behind this port to act.

        Steps that call it: create_backup_place 5.
        """

    def keep_password(self, backup_password: str) -> ProtectedPassword:
        """Asks the outside service behind this port to act.

        Steps that call it: set_backup_password 3.
        """

    def free_space(self, place: BackupPlaceId | str) -> int:
        """Asks this service for data and changes nothing.

        Steps that call it: back_up_media 3, get_backup_plan 5 and get_destination_problem 3.
        """

    def copy_and_check(self, place: BackupPlaceId, medium: MediaId, content: bytes) -> bool:
        """Asks the outside service behind this port to act.

        Steps that call it: back_up_media 8.
        """

    def lock_coordinators_part(self, place: BackupPlaceId) -> None:
        """Asks the outside service behind this port to act.

        Steps that call it: back_up_media 13.
        """

    def remove_listed_files(self, place: BackupPlaceId, media: set[CardMedium]) -> None:
        """Asks the outside service behind this port to act.

        Steps that call it: back_up_media 14.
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
        """Asks this service for data and changes nothing.

        Steps that call it: get_restore_password_check 3.
        """

    def read_file(self, place: BackupPlaceId | None, medium: MediaId) -> bytes:
        """Asks this service for data and changes nothing.

        Steps that call it: restore_from_backup 8.
        """


class LocalWorkStore(Protocol):
    """Hides the local work store behind a protocol, so a test plugs in a fake.

    Design source: C12 of D-1066 (a protocol for every outside service); named in the outside
    effects of the contracts.
    """

    def keep_unsaved_work(self, sequence: SequenceId, unsaved_work: UnsavedWork) -> None:
        """Asks the outside service behind this port to act.

        Steps that call it: send_sequence_to_repair 5.
        """

    def keep_unsaved_choice(self, track: TrackId, unsaved_choice: IndividualAnswer) -> None:
        """Asks the outside service behind this port to act.

        Steps that call it: send_track_to_repair 6.
        """

    def drop_unsaved_work(self, person: PersonId, sequence: SequenceId) -> None:
        """Asks the outside service behind this port to act.

        Steps that call it: remove_sequence_from_batch 4.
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

    def retract(self, records: list[Record]) -> list[Record]:
        """Take back the records that still wait, so they never leave this computer.

        A cancelled import takes back the records it made, and the records of the files not yet
        sent leave nothing of the card in the cloud store (UC-14 V15). A record that a record file
        already carried stays, and the result leaves it out, so the caller keeps its row and its
        copy. The wrapper that PACHA's start builds over the kernel's RecordOutbox serves
        this: it finds which records still wait through ``records_for`` and removes those through
        ``remove``, in one step, since a send may begin between the two calls.

        Args:
            records: The records to take back.

        Returns:
            The records it took back, in the order given; a record that no longer waited is left
            out.
        """


class CardVisits(Protocol):
    """Reads the visits and deployments of the Field register, which Media never writes.

    An adapter over VisitView and DeploymentView serves it (D-1038, D-1057). The design names
    the reads of the import; this port adds the visits of a deployment for the clock's readings.
    """

    def get_visit(self, visit: VisitId) -> CardVisit:
        """Give the visit that took a card out.

        Args:
            visit: The visit's identifier.

        Returns:
            The visit with its deployment.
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


@dataclass(frozen=True, kw_only=True)
class MediaPorts:
    """What Media's service needs from outside its own file.

    Attributes:
        outbox: Where each command appends its records.
        clock: The trusted clock, which dates each record and each medium (D-371).
        key: This computer's key, by its full fingerprint, which signs each record (D-580).
        source: The card folder.
        store: The local files of this computer.
        work: The Desktop shell's way to start a background task (D-1059).
        visits: The visits and deployments of the Field register.
    """

    outbox: Outbox
    clock: TrustedClock
    key: ComputerKeyId
    source: SourceFolder
    store: MediaStore
    work: BackgroundWork
    visits: CardVisits
