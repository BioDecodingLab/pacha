"""The ports of Synchronisation and membership: a protocol for each outside service it uses.

A test plugs a fake in behind each protocol, and an adapter serves it in PACHA (C12 of D-1066).
The class diagram gives the ports that the operations call. The cloud store, each notary, the
web storage's time and the stopwatch get protocols of their own below, so that the adapters of
those ports share one fake with their tests; ``adapters/`` holds every adapter.
"""

import datetime as dt
from dataclasses import dataclass
from typing import Protocol

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from pacha.shared_kernel.dtos import (
    AccessReach,
    ClientCheck,
    ConnectionState,
    DiskSpace,
    SharedFolder,
    StorageAccess,
    StoragePlace,
)
from pacha.shared_kernel.enumerations import DiskLockState
from pacha.shared_kernel.identifiers import (
    ComputerKeyId,
    OrganisationId,
    PersonId,
    StorageAccountId,
    StoragePlaceId,
)
from pacha.shared_kernel.record_files import RecordSigner
from pacha.shared_kernel.records import Record
from pacha.shared_kernel.values import Fingerprint, SentFile
from pacha.synchronisation.domain import (
    Bundle,
    ComputerKey,
    DriveFolder,
    RecordFile,
    SpareKey,
    StampAnswer,
    StorageClient,
    StorageProvider,
)


class CloudStoreError(Exception):
    """The cloud store did not do what a port asked, so the act waits for the next exchange."""


class CloudStoreUnreachableError(CloudStoreError):
    """Neither rclone nor the cloud store behind it answered (UC-10 E1)."""


class StoredFileMissingError(CloudStoreError):
    """The cloud store holds no file at the path given."""


class NotaryError(Exception):
    """A notary gave no answer whose stamp checks, so the file may go up stamp pending (D-597)."""


class TimeSourceError(Exception):
    """The web storage gave no reply that carries its time, so the time stays unchecked (D-371)."""


class SigningKeyMissingError(Exception):
    """The secure store holds no private key under the fingerprint given (D-885)."""


class SecretStoreError(Exception):
    """The operating system's secure store refused to keep, give or forget a key (D-885)."""


@dataclass(frozen=True, slots=True)
class StoredFile:
    """One file of the cloud store, as a listing gives it.

    Attributes:
        path: The file's path from the store's root, its parts joined by «/».
        size: The file's size in bytes.
    """

    path: str
    size: int


class CloudStore(Protocol):
    """Reads and writes the files of the organisation's cloud store, which rclone reaches.

    rclone is PACHA's single connection to the cloud store (D-263), and only copying is used, so
    the store needs no other act. A path joins its parts with «/» from the store's root.
    """

    def write_file(self, path: str, content: bytes) -> None:
        """Put a whole file at a path, replacing any file there.

        Raises:
            CloudStoreError: When the store did not keep the file.
        """

    def read_file(self, path: str) -> bytes:
        """Give the bytes of the file at a path.

        Raises:
            StoredFileMissingError: When no file lies at the path.
            CloudStoreError: When the store did not answer.
        """

    def list_files(self, folder: str) -> list[StoredFile]:
        """Give every file under a folder, at any depth, ordered by path; a missing folder has none.

        Raises:
            CloudStoreError: When the store did not answer.
        """

    def remove_file(self, path: str) -> None:
        """Remove the file at a path.

        Raises:
            StoredFileMissingError: When no file lies at the path.
            CloudStoreError: When the store did not answer.
        """


class TimeStampAuthority(Protocol):
    """One notary: a time-stamp authority that stamps a fingerprint under RFC 3161 (TC-16, D-371).

    A stamp needs only the fingerprint, so a computer may ask for it long after the file left
    (D-597).
    """

    @property
    def name(self) -> str:
        """The name by which PACHA lists the notary."""

    def stamp_fingerprint(self, fingerprint: Fingerprint) -> StampAnswer:
        """Ask the notary to stamp a fingerprint, and check its answer.

        Raises:
            NotaryError: When the notary does not answer, refuses, or answers with a stamp that
                fails its check.
        """


class ServerTime(Protocol):
    """Gives the time that the web storage states in its reply to a small request (D-371)."""

    def server_time(self) -> dt.datetime:
        """Ask the web storage for its time, in UTC.

        Raises:
            TimeSourceError: When no reply carries the time.
        """


class Stopwatch(Protocol):
    """Counts the seconds that pass on this computer, with a counter that nobody can set (D-371)."""

    def seconds(self) -> float:
        """Give the counter's reading; only the difference between two readings means anything."""


class StorageProviderPort(Protocol):
    """Hides the storage provider behind a protocol, so a test plugs in a fake.

    Design source: D-176, the anticorruption layer of TC-7; C12 of D-1066 (a protocol for every
    outside service).
    """

    def write_person_file(self, person: PersonId, full_name: str, display_name: str) -> None:
        """Asks the outside service behind this port to act.

        Steps that call it: sign_up 10.
        """

    def create_folders(self, place: StoragePlaceId, name: str) -> None:
        """Asks the outside service behind this port to act.

        Steps that call it: found_organisation 10.
        """

    def write_person_files(self, person: PersonId) -> None:
        """Asks the outside service behind this port to act.

        Steps that call it: found_organisation 11.
        """

    def files_of_key(self, this_key: ComputerKeyId) -> list[SentFile]:
        """Asks this service for data and changes nothing.

        Steps that call it: synchronise 2.
        """

    def send(self, file: RecordFile) -> None:
        """Asks the outside service behind this port to act.

        Steps that call it: synchronise 9.
        """

    def receive_files(self) -> list[Record]:
        """Asks the outside service behind this port to act.

        Steps that call it: synchronise 11.
        """

    def write_bundle(self, bundle: Bundle) -> None:
        """Asks the outside service behind this port to act.

        Steps that call it: pack_bundles 5.
        """

    def folders_shared_with(self, storage_account: StorageAccountId) -> list[SharedFolder]:
        """Asks this service for data and changes nothing.

        Steps that call it: list_organisations_found 2, list_organisations_offered 3,
        list_folders_failing_check 2 and list_folders_with_founding_record 2.
        """

    def folder_at(self, drive_folder: DriveFolder) -> SharedFolder | None:
        """Asks this service for data and changes nothing.

        Steps that call it: get_organisation_in_folder 2.
        """

    def check_client(self, storage: StorageProvider, client: StorageClient) -> ClientCheck:
        """Asks this service for data and changes nothing.

        Steps that call it: get_client_check 2.
        """

    def signed_in_account(
        self, storage: StorageProvider, client: StorageClient
    ) -> StorageAccountId:
        """Asks this service for data and changes nothing.

        Steps that call it: get_storage_account 2.
        """

    def places_for(self, access: StorageAccess) -> list[StoragePlace]:
        """Asks this service for data and changes nothing.

        Steps that call it: list_storage_places 2.
        """

    def access_reach(self, storage: StorageProvider) -> AccessReach:
        """Asks this service for data and changes nothing.

        Steps that call it: get_access_reach 2.
        """

    def connection_state(self, storage: StorageProvider) -> ConnectionState:
        """Asks this service for data and changes nothing.

        Steps that call it: get_connection_state 2.
        """

    def folder_named(self, place: StoragePlaceId, organisation_name: str) -> SharedFolder | None:
        """Asks this service for data and changes nothing.

        Steps that call it: get_folder_check 2.
        """

    def sharing_lock_of(self, organisation: OrganisationId) -> str:
        """Asks this service for data and changes nothing.

        Steps that call it: get_founding_summary 3.
        """

    def size_to_receive(self, member: PersonId) -> DiskSpace:
        """Asks this service for data and changes nothing.

        Steps that call it: get_first_synchronisation_plan 3.
        """


class SecretStore(Protocol):
    """Hides the secret store behind a protocol, so a test plugs in a fake.

    Design source: D-885 (the operating system's secure store); C12 of D-1066 (a protocol for every
    outside service).
    """

    def store_key(self, key: ComputerKey) -> None:
        """Asks the outside service behind this port to act.

        Steps that call it: sign_up 9, register_computer_key 5, found_organisation 12 and
        make_computer_key 3.
        """

    def show_recovery_code(self, spare: SpareKey) -> None:
        """Asks the outside service behind this port to act.

        Steps that call it: found_organisation 13.
        """

    def keep_private_key(self, private: Ed25519PrivateKey) -> ComputerKeyId:
        """Keep a computer key's private part, under the fingerprint of its public part.

        No contract step names how the signer of a record file reaches its private key, so this
        method and the next two give that path (D-885, D-581).

        Returns:
            The key's full fingerprint, under which the store keeps it.

        Raises:
            SecretStoreError: When the secure store refuses to keep the key.
        """

    def signer_of(self, key: ComputerKeyId) -> RecordSigner:
        """Give a signer that holds the private key kept under a fingerprint.

        Raises:
            SigningKeyMissingError: When the store keeps no key under the fingerprint.
            SecretStoreError: When the secure store refuses to give the key.
        """

    def forget_private_key(self, key: ComputerKeyId) -> None:
        """Remove the private key kept under a fingerprint; a key the store lacks stays absent.

        Raises:
            SecretStoreError: When the secure store refuses to remove the key.
        """


class NotaryPort(Protocol):
    """Hides the notary behind a protocol, so a test plugs in a fake.

    Design source: TC-16, D-597; C12 of D-1066 (a protocol for every outside service).
    """

    def stamp(self, file: RecordFile) -> list[StampAnswer]:
        """Asks the outside service behind this port to act.

        Steps that call it: synchronise 7.
        """

    def stamp_fingerprint(self, fingerprint: Fingerprint) -> list[StampAnswer]:
        """Ask two notaries to stamp a fingerprint, as ``stamp`` does for a file's fingerprint.

        A file sent stamp pending gets its stamps later from its fingerprint alone, on its
        author's computer or on a coordinator's (D-597).

        Returns:
            One answer per notary that stamped, at most two; none when no notary answered.
        """


class DiskLockPort(Protocol):
    """Hides the disk lock behind a protocol, so a test plugs in a fake.

    Design source: D-959; C12 of D-1066 (a protocol for every outside service).
    """

    def is_locked(self, this_computer: ComputerKeyId) -> bool:
        """Asks this service for data and changes nothing.

        Steps that call it: get_disk_lock_advice 2.
        """

    def state(self) -> DiskLockState:
        """Asks this service for data and changes nothing.

        Steps that call it: get_founding_summary 4.
        """
