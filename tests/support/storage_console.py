"""A storage whose sign-in, console, drives and network the test scripts.

The adapters of Google Drive and OneDrive need a real account to sign in and to read a console
(choice 6 of the test strategy), so a test scripts what the provider answers. The folders and
the person files stay with the real adapter over the fake cloud store, so a test that founds an
organisation still sees the folders that PACHA makes (C12 of D-1066, D-1119).
"""

import datetime as dt
from collections.abc import Collection
from dataclasses import dataclass, field
from typing import Final

from pacha.shared_kernel.dtos import (
    AccessReach,
    ClientCheck,
    ConnectionState,
    DiskSpace,
    ExistingOrganisation,
    SharedFolder,
    StorageAccess,
    StorageClient,
    StoragePlace,
)
from pacha.shared_kernel.enumerations import ClientProblem, PlaceKind, StorageKind, StorageUnit
from pacha.shared_kernel.identifiers import (
    ClientId,
    OrganisationId,
    PersonId,
    StorageAccountId,
    StoragePlaceId,
)
from pacha.synchronisation.adapters.folder_lookup import ListedFolder, shared_folder_reading
from pacha.synchronisation.adapters.rclone import RcloneStorageProvider
from pacha.synchronisation.domain import SHARED_FOLDER, DriveFolder, folder_name_of
from pacha.synchronisation.folder_paths import FolderPaths, WholeFolder, paths_through
from pacha.synchronisation.ports import (
    ClientNotRecognisedError,
    CloudStoreRefusedError,
    CloudStoreUnreachableError,
    FolderAccess,
    FolderAccessId,
    FolderFound,
    ListingOccasion,
    OrganisationFolderStore,
    SharedFolderReading,
    SharingLock,
    SignInRefusedError,
    StoredFileMissingError,
)
from pacha.synchronisation.records import Audience
from tests.support.synchronisation import FakeCloudStore

OWN_DRIVE: Final = StoragePlace(
    place=StoragePlaceId("Mi unidad"), name="Mi unidad", kind=PlaceKind.OWN_DRIVE
)
SHARED_DRIVE: Final = StoragePlace(
    place=StoragePlaceId("Fauna"), name="Fauna", kind=PlaceKind.SHARED_DRIVE
)
NETWORK_FOLDER: Final = StoragePlace(
    place=StoragePlaceId("Proyectos"), name="Proyectos", kind=PlaceKind.NETWORK_DRIVE_FOLDER
)
DRIVE_ACCESS: Final = AccessReach(
    wording="See, edit, create and delete all of your Google Drive files",
    blocked_by_administrator=False,
)


@dataclass
class ConsoleScript:  # pylint: disable=too-many-instance-attributes  # One field for each answer of the provider.
    """What the provider answers in one test, which the test changes before it calls.

    Attributes:
        accounts: The account that each client signs in with.
        refused: The clients whose sign-in the person declines.
        forgotten: The accounts whose sign-in PACHA removed from this computer, in order.
        problems: The problems that the console finds with each client; a client with none
            passes. The page to open is the console's address for the first problem.
        places: The places of each storage.
        reach: The wording of the access of each storage.
        network_answers: Whether the network answers.
        storage_answers: Whether the storage service answers; False makes every call that
            needs the storage fail as a service that is down does.
        folders: The folders that stand in a place, each with what its founding record names;
            None for a folder whose founding record is missing or whose signature fails.
        sharing: What the storage says of «editors can share» on the organisation's folders.
        shared: The folders that the storage shares with each account, each a shared folder of
            the fake store with the person who shared it.
        shares_on: The storage that shares those folders, which is the one that the person who
            joins signed in to.
        accesses: Who can open each folder, by its path, as the storage reports it.
        absent: The folders, by path, of which the storage answers that it holds none.
        kept: The accesses, by the storage's name, that the storage does not let PACHA remove, and
            the folders, by path, whose «editors can share» it does not let PACHA turn off.
        drive_members: The accounts that are members of the shared drive which holds the folders;
            empty for folders outside a shared drive.
        editors_can_share: The folders, by path, whose «editors can share» is on.
        read: The folders whose accesses PACHA read, by path, in the order it read them.
        unread: The folders, by path, on whose accesses the storage falls silent.
        silent_on: The accesses, by the storage's identifier, the folders, by path, and the
            accounts on whose removal or setting the storage falls silent.
        not_shared: The folders, by path, and the accounts that the storage refuses to share.
        gone_for: The accounts for whom the storage no longer finds the folder to share.
        shares: Each folder that PACHA asked to share, by path, with the account, in order; an
            account that PACHA asked to add to the shared drive comes with «drive».
        listed: When PACHA asked for the folders shared with an account, one entry for each time.
        to_receive: What a first exchange would download, with the time it would take.
    """

    accounts: dict[ClientId, StorageAccountId] = field(default_factory=dict)
    refused: set[ClientId] = field(default_factory=set)
    forgotten: list[tuple[StorageKind, StorageAccountId]] = field(default_factory=list)
    problems: dict[ClientId, frozenset[ClientProblem]] = field(default_factory=dict)
    places: dict[StorageKind, list[StoragePlace]] = field(
        default_factory=lambda: {
            StorageKind.GOOGLE_DRIVE: [OWN_DRIVE, SHARED_DRIVE],
            StorageKind.ONE_DRIVE: [OWN_DRIVE],
            StorageKind.NETWORK_DRIVE: [NETWORK_FOLDER],
        }
    )
    reach: dict[StorageKind, AccessReach] = field(
        default_factory=lambda: {StorageKind.GOOGLE_DRIVE: DRIVE_ACCESS}
    )
    network_answers: bool = True
    storage_answers: bool = True
    folders: dict[tuple[StoragePlaceId, str], ExistingOrganisation | None] = field(
        default_factory=dict
    )
    sharing: SharingLock = SharingLock.OFF
    shared: dict[StorageAccountId, list[SharedFolder]] = field(default_factory=dict)
    shares_on: StorageKind = StorageKind.GOOGLE_DRIVE
    accesses: dict[str, list[FolderAccess]] = field(default_factory=dict)
    absent: set[str] = field(default_factory=set)
    kept: set[str] = field(default_factory=set)
    drive_members: set[StorageAccountId] = field(default_factory=set)
    editors_can_share: set[str] = field(default_factory=set)
    read: list[str] = field(default_factory=list)
    unread: set[str] = field(default_factory=set)
    silent_on: set[str] = field(default_factory=set)
    not_shared: set[str] = field(default_factory=set)
    gone_for: set[StorageAccountId] = field(default_factory=set)
    shares: list[tuple[str, StorageAccountId]] = field(default_factory=list)
    listed: list[ListingOccasion] = field(default_factory=list)
    to_receive: tuple[DiskSpace, dt.timedelta] = (
        DiskSpace(amount=1.4, unit=StorageUnit.GIGABYTE),
        dt.timedelta(minutes=3),
    )


def listed_folder(shared: SharedFolder) -> ListedFolder:
    """Give a shared folder of the script as a storage lists it: inside «PACHA · name», or alone.

    The script names no owner, so the sharer stands for the holder of the folder.

    Args:
        shared: The shared folder's path from the store's root, with the person who shared it.

    Returns:
        The folder that the storage lists.
    """
    paths = paths_through(shared.folder)
    path = paths.path_in_storage
    name = path.rpartition("/")[2] if isinstance(paths, WholeFolder) else SHARED_FOLDER
    return ListedFolder(name, path, held_by=shared.shared_by, shared_by=shared.shared_by)


def _google_misses_secret(storage: StorageKind, client: StorageClient) -> bool:
    """Tell whether Google would refuse the client, since every Google client has a secret."""
    return storage is StorageKind.GOOGLE_DRIVE and client.secret is None


# pylint: disable-next=abstract-method  # The founding tests use none of the methods that wait.
class ScriptedStorage(RcloneStorageProvider):
    """The real adapter for folders and files, with the provider's answers from a script."""

    def __init__(
        self,
        store: FakeCloudStore,
        script: ConsoleScript,
        *,
        organisation: FolderPaths | None = None,
        kept: OrganisationFolderStore | None = None,
    ) -> None:
        """Serve the port over a store and a script.

        Args:
            store: The fake cloud store, whose folders the check reads.
            script: What the provider answers.
            organisation: Where the computer reaches the folders of an organisation that another
                computer founded, for a computer that joins it; None for a computer that founds
                its own.
            kept: Where the adapter keeps the folder and its storage; None keeps them in memory
                only.
        """
        super().__init__(store, [], organisation=organisation, kept=kept)
        self._fake = store
        self.script = script

    def check_client(self, storage: StorageKind, client: StorageClient) -> ClientCheck:
        """Give the problems that the script holds for the client, with the console page."""
        self._reach_storage()
        found = self.script.problems.get(client.client_id, frozenset())
        if _google_misses_secret(storage, client):
            found |= {ClientProblem.CLIENT_NOT_RECOGNISED}
        return ClientCheck(
            problems=found, page_to_open="https://console.example.org/clients" if found else None
        )

    def signed_in_account(self, storage: StorageKind, client: StorageClient) -> StorageAccountId:
        """Give the account of the client, or refuse as the person or the storage does.

        The person declines on the storage's page, before the storage judges the client's secret.
        """
        self._reach_storage()
        if client.client_id in self.script.refused:
            message = f"the person declined the access for client {client.client_id}"
            raise SignInRefusedError(message)
        if _google_misses_secret(storage, client):
            message = "the storage does not accept the client, with invalid_request"
            raise ClientNotRecognisedError(message)
        return self.script.accounts[client.client_id]

    def forget_account(self, storage: StorageKind, account: StorageAccountId) -> None:
        """Note the account whose sign-in PACHA removes, unless the script falls silent on it."""
        if account in self.script.silent_on:
            message = "rclone stopped answering"
            raise CloudStoreUnreachableError(message)
        self.script.forgotten.append((storage, account))

    def places_for(self, access: StorageAccess) -> list[StoragePlace]:
        """Give the places that the script holds for the storage."""
        self._reach_storage()
        return list(self.script.places[access.storage])

    def access_reach(self, storage: StorageKind) -> AccessReach:
        """Give the wording that the script holds for the storage."""
        return self.script.reach[storage]

    def connection_state(self, storage: StorageKind) -> ConnectionState:
        """Give the state of the network and of the service, as the script holds them."""
        del storage
        return ConnectionState(
            network_answers=self.script.network_answers, storage_answers=self.script.storage_answers
        )

    def folder_named(self, place: StoragePlaceId, organisation_name: str) -> FolderFound | None:
        """Give the folder that stands in the place under the organisation's folder name.

        The script names a folder with a founding record that checks, or one without. A folder
        that only the fake store holds, such as the remains of a founding, has no founding record.
        """
        self._reach_storage()
        name = folder_name_of(organisation_name)
        key = (place, name)
        path = f"{place}/{name}"
        if key not in self.script.folders and path not in self._fake.folders:
            return None
        folder = SharedFolder(folder=path, shared_by="the founder")
        return FolderFound(folder=folder, founding=self.script.folders.get(key))

    def folders_shared_with(
        self, storage_account: StorageAccountId, occasion: ListingOccasion
    ) -> list[SharedFolderReading]:
        """Read the founding record of each folder that the script shares with the account.

        The script plays the provider's listing; the real ``shared_folder_reading`` reads each
        folder's record files from the fake store, through the Rust check of a record file.
        """
        self._reach_storage()
        self.script.listed.append(occasion)
        return [
            shared_folder_reading(self._fake, listed_folder(shared), self.script.shares_on)
            for shared in self.script.shared.get(storage_account, [])
        ]

    def folder_at(self, drive_folder: DriveFolder) -> SharedFolderReading | None:
        """Read the founding record of a folder of the fake store, as a network drive holds it.

        The real adapter first asks the computer's network drives, which a test does not have, so
        the fake store stands for the drive.
        """
        self._reach_storage()
        shared = f"{drive_folder.path.strip('/')}/{SHARED_FOLDER}"
        if shared not in self._fake.folders:
            return None
        opened = listed_folder(SharedFolder(folder=shared, shared_by=""))
        return shared_folder_reading(self._fake, opened, StorageKind.NETWORK_DRIVE)

    def sharing_lock_of(self, organisation: OrganisationId) -> SharingLock:
        """Give what the script holds for the folders' sharing setting."""
        del organisation
        self._reach_storage()
        return self.script.sharing

    def accesses_of(self, folder: str) -> list[FolderAccess]:
        """Give the accesses that the script holds for the folder, a drive's members included."""
        self._reach(folder, self.script.unread)
        self.script.read.append(folder)
        if folder in self.script.absent:
            message = f"the storage holds no folder {folder}"
            raise StoredFileMissingError(message)
        own = self.script.accesses.get(folder, [])
        named = {access.account for access in own}
        return own + [
            FolderAccess(
                access=FolderAccessId(f"member-{account}"),
                audience=Audience.ACCOUNT,
                account=account,
            )
            for account in sorted(self.script.drive_members - named)
        ]

    def remove_access(self, folder: str, access: FolderAccess) -> bool:
        """Remove the access from the script, unless the script keeps it or falls silent on it.

        The folder's own access leaves. The one that a membership of the shared drive gives stays
        until ``remove_from_drive`` ends the membership.
        """
        self._reach(access.access, self.script.silent_on)
        if access.access in self.script.kept:
            return False
        own = self.script.accesses.get(folder, [])
        if access in own:
            own.remove(access)
            return True
        return access.account not in self.script.drive_members

    def remove_from_drive(self, folder: str, access: FolderAccess) -> bool:
        """Remove the account from the script's drive.

        The script may keep the membership or fall silent on it, by the name ``member-<account>``
        that ``accesses_of`` gives the member's access.
        """
        del folder
        membership = f"member-{access.account}"
        self._reach(membership, self.script.silent_on)
        if access.account is None or access.account not in self.script.drive_members:
            return True
        if membership in self.script.kept:
            return False
        self.script.drive_members.remove(access.account)
        return True

    def lock_sharing(self, folder: str) -> bool:
        """Turn the folder's «editors can share» off in the script, if it was on."""
        self._reach(folder, self.script.silent_on)
        if folder in self.script.kept:
            message = f"the storage keeps the setting of {folder} on"
            raise CloudStoreRefusedError(message)
        if folder not in self.script.editors_can_share:
            return False
        self.script.editors_can_share.remove(folder)
        return True

    def share_folder(self, folder: str, account: StorageAccountId) -> bool:
        """Open the folder to the account in the script, unless the script refuses or is silent."""
        self._ask_to_share(folder, folder, account)
        self.script.accesses.setdefault(folder, []).append(
            FolderAccess(
                access=FolderAccessId(f"shared-{account}"),
                audience=Audience.ACCOUNT,
                account=account,
            )
        )
        return True

    def add_drive_member(self, folder: str, account: StorageAccountId) -> bool:
        """Add the account to the script's shared drive; False when it holds no member."""
        del folder
        if not self.script.drive_members:
            return False
        self._ask_to_share("drive", str(account), account)
        self.script.drive_members.add(account)
        return True

    def _ask_to_share(self, place: str, name: str, account: StorageAccountId) -> None:
        """Note one request to share, and answer as the script says for the name or account."""
        self._reach_storage()
        self.script.shares.append((place, account))
        if self.script.silent_on & {name, account}:
            message = "the storage service stopped answering"
            raise CloudStoreUnreachableError(message)
        if self.script.not_shared & {name, account}:
            message = f"the storage refuses to share {place}"
            raise CloudStoreRefusedError(message)
        if account in self.script.gone_for:
            message = f"the storage finds no folder to share for {place}"
            raise StoredFileMissingError(message)

    def size_to_receive(self, member: PersonId) -> DiskSpace:
        """Give the volume that the script holds for a first exchange."""
        del member
        self._reach_storage()
        return self.script.to_receive[0]

    def time_to_receive(self, member: PersonId) -> dt.timedelta:
        """Give the time that the script holds for a first exchange."""
        del member
        self._reach_storage()
        return self.script.to_receive[1]

    def _reach(self, name: str, silent: Collection[str]) -> None:
        """Reach the storage for one folder or access, and fall silent when the script says so."""
        self._reach_storage()
        if name in silent:
            message = "the storage service stopped answering"
            raise CloudStoreUnreachableError(message)

    def _reach_storage(self) -> None:
        if not self.script.storage_answers:
            message = "the storage service does not answer"
            raise CloudStoreUnreachableError(message)
