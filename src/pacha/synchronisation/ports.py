"""The ports of Synchronisation and membership: a protocol for each outside service it uses.

A test plugs a fake in behind each protocol, and an adapter serves it in PACHA (C12 of D-1066).
"""

from typing import Protocol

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
from pacha.shared_kernel.records import Record
from pacha.shared_kernel.values import SentFile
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


class NotaryPort(Protocol):
    """Hides the notary behind a protocol, so a test plugs in a fake.

    Design source: TC-16, D-597; C12 of D-1066 (a protocol for every outside service).
    """

    def stamp(self, file: RecordFile) -> list[StampAnswer]:
        """Asks the outside service behind this port to act.

        Steps that call it: synchronise 7.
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
