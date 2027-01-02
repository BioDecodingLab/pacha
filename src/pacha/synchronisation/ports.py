"""The ports of Synchronisation and membership: a protocol for each outside service it uses.

A test plugs a fake in behind each protocol, and an adapter serves it in PACHA (C12 of D-1066).
The class diagram gives the ports that the operations call. The cloud store, each notary, each
source of the time, the stopwatch, the computer's clock and its kept error get protocols of their
own below, so that the adapters of those ports share one fake with their tests; ``adapters/``
holds every adapter.
"""

# pylint: disable=too-many-lines  # One protocol per outside service, with the values each carries.

import datetime as dt
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path, PurePath
from typing import NewType, Protocol

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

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
from pacha.shared_kernel.enumerations import DiskLockAdvice, DiskLockState, StorageKind
from pacha.shared_kernel.identifiers import (
    ClientId,
    ComputerKeyId,
    OrganisationId,
    PersonId,
    StorageAccountId,
    StoragePlaceId,
)
from pacha.shared_kernel.own_lock import DataFolderId, FileKey
from pacha.shared_kernel.record_files import RecordSigner
from pacha.shared_kernel.records import Record
from pacha.shared_kernel.services import MarkedTime
from pacha.shared_kernel.values import Fingerprint, SentFile
from pacha.synchronisation.domain import (
    Bundle,
    ComputerKey,
    DriveFolder,
    RecordFile,
    SpareKey,
    StampAnswer,
    folder_name_of,
)
from pacha.synchronisation.folder_paths import FolderPaths
from pacha.synchronisation.records import Audience


class CloudStoreError(Exception):
    """The cloud store did not do what a port asked, so the act waits for the next exchange."""


class CloudStoreUnreachableError(CloudStoreError):
    """Neither rclone nor the cloud store behind it answered (UC-10 E1)."""


class StoredFileMissingError(CloudStoreError):
    """The cloud store holds no file at the path given."""


class StorageTellsNothingError(CloudStoreError):
    """The storage answered without telling what PACHA asked, so another question may fare better.

    Drive and Graph answer so for a file that they do not describe. Such an answer is no silence
    (``is_silence``).
    """


class CloudStoreRefusedError(CloudStoreError):
    """The cloud store refuses this computer, so its answers wait in the outbox.

    UC-10 E3 and D-591 describe a refused write. A refused reading of the shared folder shows that
    this computer's person lost her access (D-769).
    """


class CloudStoreTokenRefusedError(CloudStoreError):
    """The storage refuses this computer's sign-in, and says nothing about the person's folders.

    The secret of the organisation's client may have expired, or the person may have allowed less
    access than PACHA asked for. Neither ends her access to the shared folder, so this error is no
    CloudStoreRefusedError (D-769). The storage did answer, so it counts as no silence either: a
    silence would refuse the act that renews the secret (UC-46 V3.3).
    """


class ClientNotRecognisedError(CloudStoreTokenRefusedError):
    """The storage does not accept the organisation's client at a sign-in (UC-46 E11, D-772).

    The client's identifier may be unknown to the storage, or its secret missing, wrong or expired.
    """


class ProgramInterfaceNotSwitchedOnError(CloudStoreTokenRefusedError):
    """Nobody switched the storage's interface for programs on for the organisation's client.

    The storage gives the person a token and refuses PACHA's first question with it (UC-46 E11).
    """


class CloudStoreFullError(CloudStoreRefusedError):
    """The cloud store has no room or no item left for a write (UC-10 E3, D-591)."""


class NotaryError(Exception):
    """A notary gave no answer whose stamp checks, so the file may go up stamp pending (D-597)."""


class TimeSourceError(Exception):
    """No source stated a time that PACHA trusts, so the clock keeps the time it had (D-371)."""


class SigningKeyMissingError(Exception):
    """The secure store holds no private key under the fingerprint given (D-885)."""


class SecretStoreError(Exception):
    """The operating system's secure store refused to keep, give or forget a key (D-885)."""


class SignInRefusedError(Exception):
    """The storage gave PACHA no account, since the person declined the access or it is blocked.

    An administrator of her organisation's storage account may block the access (UC-46 E9). A
    person who leaves the storage's page open gives no account either, and PACHA then ends the
    sign-in, although the page stays in her browser. Nothing is recorded. The founder reads what
    the access reaches with ``access_reach`` and signs in again, and PACHA keeps the client she
    pasted.
    """


class SharingLock(StrEnum):
    """Whether «editors can share» is off on the organisation's folders (D-357, D-933)."""

    OFF = "Off"
    ON = "On"
    NOT_ALLOWED = "NotAllowed"
    """The storage has no such setting, as for a Google shared drive: its own sharing rules
    apply, and the access check reports any extra access."""


FolderAccessId = NewType("FolderAccessId", str)
"""Identifies one access to a folder in the storage's own form, such as a permission in Drive."""


@dataclass(frozen=True, slots=True)
class FolderAccess:
    """One access to a folder of the organisation, as the storage reports it (D-357, D-595).

    Attributes:
        access: The storage's identifier of the access, which ``remove_access`` takes back.
        audience: Who the access opens the folder to.
        account: The account, or a group's address, such as «iker@example.org»; None for
            anyone, and where the storage gives an account or a group without its address.
        owner: True for the owner's access, which no storage lets PACHA remove.
        granted_by: The account that gave the access, where the storage reports it.
        granted_at: When the access was given, where the storage reports it.
    """

    access: FolderAccessId
    audience: Audience
    account: StorageAccountId | None
    owner: bool = False
    granted_by: StorageAccountId | None = None
    granted_at: dt.datetime | None = None


@dataclass(frozen=True, slots=True)
class FileCopy:
    """A file of the organisation's folder as this computer received it.

    Attributes:
        path: The file's path from the store's root.
        content: The bytes that this computer holds.
    """

    path: str
    content: bytes


@dataclass(frozen=True, slots=True)
class FolderFound:
    """A folder of the organisation's name that the storage holds in the place.

    Attributes:
        folder: The folder's name and the person who shared it, as the storage reports them.
        founding: The organisation and the founder that the folder's founding record names, read
            only when the record's signature checks; None when the folder holds no founding
            record or one whose signature fails (UC-46 E12).
    """

    folder: SharedFolder
    founding: ExistingOrganisation | None


@dataclass(frozen=True, slots=True)
class FoundingRecordReading:
    """What the founding record of a shared folder says, as the storage side reads it.

    A person who signs up may open only a folder whose founding record carries its founder's
    valid signature and matches her join code (D-268, D-772). The record lies in a file of the
    cloud store, which only the storage side reads, so the reading travels with the folder.

    Attributes:
        fingerprint: The SHA-256 of the founding record's line as the file holds it, which a join
            code carries (D-1092).
        organisation: The organisation that the founding record names.
        organisation_name: The name in the Organisation record of the same file; None when the
            file holds none for the organisation.
        signature_valid: Whether the file passes the Rust check against the first trusted key
            that the founding record carries (D-954, D-1046).
        founder_key: The public part of that first trusted key, 32 bytes.
    """

    fingerprint: Fingerprint
    organisation: OrganisationId
    organisation_name: str | None
    signature_valid: bool
    founder_key: bytes


@dataclass(frozen=True, slots=True)
class SharedFolderReading:
    """A folder that the storage shares with a person, with the reading of its founding record.

    Attributes:
        folder: The path of the shared folder from the store's root, and the person who shared it,
            as the storage reports her. The sharer is empty when the storage names nobody.
        name: The folder's name in the storage: «PACHA · name», or «shared» for a lone folder.
        held_by: The owner or the drive that holds the folder, as the storage identifies them. Two
            folders of one founding record under two holders are the original and a copy.
        storage: The storage that holds the folder. A sign-up hands it on with the folder, since
            no record carries it.
        founding_record: The reading of the folder's founding record; None when the folder holds
            none (UC-44 E12).
    """

    folder: SharedFolder
    name: str
    held_by: str
    storage: StorageKind
    founding_record: FoundingRecordReading | None

    def shown(self) -> SharedFolder:
        """Name the folder for a screen, which must not show a path of the store.

        The storage calls every lone folder «shared», so the name comes from the founding record,
        as «PACHA · name». A record that names no organisation leaves the storage's own name.

        Returns:
            The folder's name, with the person who shared it.
        """
        founding = self.founding_record
        organisation = None if founding is None else founding.organisation_name
        name = self.name if organisation is None else folder_name_of(organisation)
        return SharedFolder(folder=name, shared_by=self.folder.shared_by)


class ListingOccasion(StrEnum):
    """When PACHA asks a storage for the folders that it shares with a person.

    The value names the moment and reaches no record.
    """

    SIGN_IN = "SignIn"
    """She signs in to join, so a storage that lists a new folder late is asked again."""
    START = "Start"
    """PACHA opens and offers her another organisation (UC-44 V6), so it asks once and leaves out
    the folder that this computer keeps."""


@dataclass(frozen=True, slots=True)
class PersonFiles:
    """What PACHA writes into a person's two files: her names and her contact.

    The signed records name a person by identifier and carry her display name, so her full name
    and her contact live in a small file of her own, the names in the shared folder and the
    contact in the coordinators' folder (D-770, D-933).

    Attributes:
        person: The person's identifier, which names her files.
        full_name: Her full name.
        display_name: The name that PACHA shows beside her work; None while she has not written it,
            as for a person that a coordinator recorded and who has not signed up (D-810).
        contact: How to reach her; None when nobody gave it.
    """

    person: PersonId
    full_name: str
    display_name: str | None
    contact: str | None


@dataclass(frozen=True, slots=True)
class PersonFileMatch:
    """The person whose shared person file hides a storage account, with the name that file holds.

    The records carry no full name (D-770), so a computer that holds only a person's records
    learns the name that the coordinator recorded from her person file (UC-44 main.3).

    Attributes:
        person: The person whom the file names.
        full_name: The full name that the file holds; None when the file holds no usable name.
    """

    person: PersonId
    full_name: str | None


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
    the store needs no other act. A path joins its parts with «/» from the store's root. The
    exchange receives a store whose root is «PACHA · name», the organisation's folder, so every
    computer reaches a file by the same path (``NamedFolderStore``).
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

    def list_folders(self, folder: str) -> list[str]:
        """Give the names of the folders directly inside a folder, in order.

        The listing goes one level deep, since a network drive may hold millions of files, and
        a listing of the places or of the organisation's folder needs only their names.

        Raises:
            StoredFileMissingError: When no folder lies at the path, so that a caller can tell a
                drive that went away from an empty one.
            CloudStoreRefusedError: When the store denies this computer the folder.
            CloudStoreError: When the store did not answer.
        """

    def remove_file(self, path: str) -> None:
        """Remove the file at a path.

        Raises:
            StoredFileMissingError: When no file lies at the path.
            CloudStoreError: When the store did not answer.
        """

    def make_folder(self, path: str) -> None:
        """Create a folder, with the folders above it; a folder that exists stays as it is.

        A store keeps an empty folder, so founding creates the shared folder and the
        coordinators' folder before anything lies in them (D-779).

        Raises:
            CloudStoreError: When the store did not answer or refused.
        """

    def make_folders(self, parent: str, names: Sequence[str]) -> None:
        """Create a folder of each name under a parent, with «editors can share» off where allowed.

        A folder that exists stays as it is, with everything in it. Where the storage does not
        let a program switch the setting off, the folders still come, with the setting as the
        storage has it (D-357).

        Raises:
            CloudStoreError: When the store did not answer or refused.
        """

    def remove_folder(self, path: str) -> None:
        """Remove a folder with everything in it; a folder that does not exist stays absent.

        Raises:
            CloudStoreError: When the store did not answer or refused.
        """


ListingMark = NewType("ListingMark", str)
"""The storage's mark of a listing, from which its list of changes goes on.

Google Drive calls it a page token and OneDrive a delta link (UC-10 main.2).
"""

StoreItemId = NewType("StoreItemId", str)
"""The storage's own identifier of a file or folder, such as a Drive file's ID.

A network drive gives none, so there an item's path inside the listed folder serves as its
identifier, and the listed folder's own identifier is the empty path.
"""


class ListingMarkRefusedError(CloudStoreError):
    """The storage no longer accepts a listing's mark, such as an expired delta link."""


@dataclass(frozen=True, slots=True)
class ListedItem:
    """One file or folder of a storage's listing, by the storage's own identifier.

    Attributes:
        item: The storage's identifier of the file or folder.
        parent: The identifier of the folder that holds the item; None when the storage names
            no parent that the account sees, as for the root of a drive.
        name: The item's name inside its parent; on a network drive, its path inside the listed
            folder.
        folder: True for a folder.
        size: The size in bytes; 0 for a folder.
        modified: The storage's time of the item's last change, as the storage writes it.
    """

    item: StoreItemId
    parent: StoreItemId | None
    name: str
    folder: bool
    size: int
    modified: str


@dataclass(frozen=True, slots=True)
class ItemChange:
    """One entry of a storage's list of changes.

    Attributes:
        item: The storage's identifier of the file or folder that changed.
        listed: The item as it now lies; None when it was removed or put in the bin.
    """

    item: StoreItemId
    listed: ListedItem | None


@dataclass(frozen=True, slots=True)
class FolderItems:
    """Every file and folder under a folder, at any depth.

    Attributes:
        root: The storage's identifier of the folder; None when nothing lies at its path.
        items: Every file and folder under it; the folder itself is not among them.
    """

    root: StoreItemId | None
    items: tuple[ListedItem, ...]


@dataclass(frozen=True, slots=True)
class WholeList:
    """A folder's whole listing, with the mark from which later changes count.

    Attributes:
        listed: Every file and folder under the folder.
        mark: The mark that the storage gave just before it listed; None for a storage that
            keeps no list of changes, such as a network drive.
    """

    listed: FolderItems
    mark: ListingMark | None


@dataclass(frozen=True, slots=True)
class ChangeList:
    """The changes of a storage since a mark, oldest first, with the mark that follows them.

    Attributes:
        changes: Each change; the latest change of an item gives its state.
        mark: The mark from which the next list of changes goes on.
    """

    changes: tuple[ItemChange, ...]
    mark: ListingMark


class StoreChanges(Protocol):
    """Gives a folder's whole listing and the storage's list of changes since a listing.

    Google Drive lists its changes from a page token and OneDrive from a delta link. A network
    drive keeps no list of changes, so its whole listing has no mark (UC-10 main.2).
    """

    def list_whole(self, folder: str) -> WholeList:
        """List every file and folder under a folder, at any depth, with the mark of now.

        Args:
            folder: The folder's path from the store's root.

        Returns:
            The items, and the mark that the storage gave before it listed them, so that no
            change made during the listing escapes the next list of changes. A missing folder
            lists no item and has no identifier.

        Raises:
            CloudStoreError: When the store did not answer.
        """

    def list_folder(self, folder: str) -> FolderItems:
        """List every file and folder under a folder, at any depth, without a mark.

        A folder that moves into a kept listing brings files of which the storage lists no
        change, so the kept listing lists that folder alone.

        Args:
            folder: The folder's path from the store's root.

        Returns:
            The items; a missing folder lists no item and has no identifier.

        Raises:
            CloudStoreError: When the store did not answer.
        """

    def identifier_of(self, folder: str) -> StoreItemId | None:
        """Give the storage's identifier of the folder that lies at a path now.

        A kept listing follows its folder by this identifier. A folder renamed or moved, alone
        or with a folder above it, leaves its path to another folder or to none, which only a
        whole listing finds.

        Args:
            folder: The folder's path from the store's root.

        Returns:
            The identifier; None when nothing lies at the path.

        Raises:
            CloudStoreError: When the store did not answer.
        """

    def changes_since(self, folder: str, mark: ListingMark) -> ChangeList:
        """List the changes since a mark, every page of them.

        Args:
            folder: The folder's path from the store's root.
            mark: The mark of the last listing.

        Returns:
            The changes, of the folder and possibly of others, and the next mark.

        Raises:
            ListingMarkRefusedError: When the storage no longer accepts the mark.
            CloudStoreError: When the store did not answer, on any page.
        """


class HashKind(StrEnum):
    """A hash that a storage computes for its files, by rclone's name of it (D-584)."""

    SHA256 = "sha256"
    QUICK_XOR = "quickxor"
    SHA1 = "sha1"
    MD5 = "md5"


class ProviderHashes(Protocol):
    """Gives the hashes that the storage behind the cloud store computes for its files.

    Google Drive gives MD5, SHA-1 and SHA-256 and OneDrive gives QuickXorHash, each without a
    download, so PACHA checks an uploaded file by its hash and never reads it back (D-584).
    A path joins its parts with «/» from the store's root, as in ``CloudStore``.
    """

    def offered(self, folder: str) -> frozenset[HashKind]:
        """Name the hashes that the storage holding a folder computes.

        Returns:
            The hashes; none for a storage that computes no hash PACHA knows.

        Raises:
            CloudStoreError: When the store did not answer.
        """

    def hashes_under(self, folder: str, kind: HashKind) -> dict[str, str]:
        """Give one hash of every file under a folder, at any depth.

        Returns:
            Each file's hash in lower-case hexadecimal, by the file's path; none for a missing
            folder, and no entry for a file whose hash the storage does not know.

        Raises:
            CloudStoreError: When the store did not answer.
        """

    def hash_of(self, path: str, kind: HashKind) -> str | None:
        """Give one hash of the file at a path.

        Returns:
            The hash in lower-case hexadecimal, or None when no file lies at the path or the
            storage does not know its hash.

        Raises:
            CloudStoreError: When the store did not answer.
        """


class NetworkDrives(Protocol):
    """Names the network drives of this computer, where an organisation without accounts works.

    The computer reaches a network drive with the office's network account, as it reaches any
    shared folder, so PACHA reads the drives that the operating system has mounted (D-812).
    """

    def drives(self) -> list[PurePath]:
        """List the folder at which this computer reaches each of its network drives.

        Returns:
            Each drive's folder as an absolute path in the system's own form, such as
            «/mnt/office» on Linux or the root of drive Z: on Windows; none when the computer
            reaches no network drive.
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


class StampChecker(Protocol):
    """Reads the time that a notary's stamp certifies for a file's fingerprint (TC-16, D-371).

    The check runs on the computer that receives the file, so a stamp that fails it counts for
    nothing and the file waits for a good one (D-597).
    """

    def certified_time(self, fingerprint: Fingerprint, answer: StampAnswer) -> dt.datetime | None:
        """Check a notary's answer against a fingerprint and read the time it certifies.

        Args:
            fingerprint: The file's fingerprint, which the notary stamped.
            answer: The notary's answer as the file carries it.

        Returns:
            The certified time in UTC, or None when the answer does not check out.
        """


class ServerTime(Protocol):
    """Gives the time that one source states: a web storage, a time server or a drive (D-371)."""

    def server_time(self) -> dt.datetime:
        """Ask the source for its time, in UTC, as it stood when the answer came.

        Raises:
            TimeSourceError: When no reply carries the time.
        """


class Stopwatch(Protocol):
    """Counts the seconds that pass on this computer, with a counter that nobody can set (D-371)."""

    def seconds(self) -> float:
        """Give the counter's reading; only the difference between two readings means anything."""


class ComputerClock(Protocol):
    """The computer's own clock, which its user can set and which therefore decides nothing.

    PACHA reads it only to measure its error at each check of the time, and after a restart
    without a connection to add that error back (D-371).
    """

    def reading(self) -> dt.datetime:
        """Give the time that the computer's clock shows, in UTC."""


class ClockErrorStore(Protocol):
    """Keeps the last known error of the computer's clock across restarts (D-371, D-1057)."""

    def keep(self, error: dt.timedelta, measured_at: dt.datetime) -> None:
        """Keep the error that a check measured, in place of the one kept before.

        Args:
            error: How far the trusted time lies ahead of the computer's clock; negative when
                the computer's clock runs ahead.
            measured_at: The trusted time of the check, in UTC.
        """

    def last(self) -> dt.timedelta | None:
        """Give the error that the last check kept, or None when no check ever gave a time."""


class OrganisationFolderStore(Protocol):
    """Keeps where the organisation's folders lie in the store, across restarts (D-1057).

    The folder «PACHA · name», or each lone folder that a storage shares without it, lies where this
    computer's person found it at a founding or a sign-up. Each computer may reach it by another
    path, as two computers mount one network drive at different folders, so no record carries the
    place and the module's file keeps it. A record file names its folder inside «PACHA · name», and
    ``NamedFolderStore`` turns that name into a path.
    No record names the storage either, so the file keeps it beside the place.
    """

    def keep(
        self, paths: FolderPaths, storage: StorageKind, founder_key: bytes | None = None
    ) -> None:
        """Keep the paths of the folders and their storage, in place of the ones kept before.

        Args:
            paths: Where this computer reaches the organisation's folders.
            storage: The storage that holds the folder, which ``get_storage_client`` gives.
            founder_key: The public part of the founder's first key, which a computer that joined
                keeps with the folder; None after a founding on this computer (D-954).
        """

    def forget(self) -> None:
        """Forget the kept paths, as a founding that failed and removed its folder requires."""

    def last(self) -> FolderPaths | None:
        """Give the kept paths, or None before this computer founded or joined an organisation."""


class TimeCheck(Protocol):
    """Reads the time from its sources again, when PACHA opens and at every synchronisation."""

    def check(self) -> MarkedTime:
        """Ask the sources of the time and keep what they state (D-371).

        Raises:
            TimeSourceError: When no source gave a time that PACHA trusts; the last time stays.
        """


# pylint: disable-next=too-many-public-methods  # The design gives the port one method for each step that reaches the storage.
class StorageProviderPort(Protocol):
    """Hides the storage provider behind a protocol, so a test plugs in a fake.

    Design source: D-176, the anticorruption layer of TC-7; C12 of D-1066 (a protocol for every
    outside service).
    """

    def enter_shared_folder(
        self, shared: SharedFolder, storage: StorageKind, founder_key: bytes
    ) -> None:
        """Take the shared folder through which this computer joins its organisation.

        Steps that call it: get_sign_up_prefill 3 and sign_up 5, before the first read of a person
        file.

        The design draws no message for it. A computer that founds learns its folder from
        ``create_folders``, and a computer that joins learns it here, since no record carries
        the place (D-1057). The step only names the folder: the store changes nothing.

        Args:
            shared: The organisation's shared folder, as ``folders_shared_with`` or ``folder_at``
                gave it: one inside «PACHA · name», or a lone one.
            storage: The storage that holds the folder, as the same reading names it.
            founder_key: The public part of the first trusted key that the folder's founding
                record carries. The computer checks the founder's files with it (D-954).
        """

    def write_person_file(self, files: PersonFiles) -> None:
        """Writes the person's file in the shared folder of the organisation this computer is in.

        Steps that call it: sign_up 10 and create_person (the effect outside PACHA's files).

        The file holds her names and the fingerprint of her contact, as the founding writes it.
        The design passes the person, her full name and her display name. The fingerprint needs
        her contact, so the step passes the whole of ``PersonFiles``; the coordinators' file is
        ``write_contact_file``, since a member's computer cannot open that folder (D-770).

        Raises:
            CloudStoreError: When the store did not keep the file, or the adapter knows no folder
                of the organisation.
        """

    def write_contact_file(self, person: PersonId, contact: str) -> None:
        """Writes the person's contact into her file in the coordinators' folder.

        Steps that call it: create_person (the effect outside PACHA's files).

        Raises:
            CloudStoreError: When the store did not keep the file, or the adapter knows no folder
                of the organisation.
        """

    def people_of_account(self, storage_account: StorageAccountId) -> Iterator[PersonFileMatch]:
        """Yields each person whose shared person file holds the fingerprint of the account.

        Steps that call it: sign_up 2 (a recorded person matches by the fingerprint of her
        contact, D-770).

        Two files match one account when an anonymised or deleted person returns as a new person
        before her old file goes, which waits for the record of the act (D-770). The files come one
        at a time, so a caller that stops at the person it takes reads no further file.

        Yields:
            Each matching person, with the full name of her file, in the order of the file names.

        Raises:
            CloudStoreError: When the store did not answer, or the adapter knows no folder of the
                organisation.
        """

    def people_with_display_name(self, display_name: str) -> Iterator[PersonId]:
        """Yields each person whose shared person file holds a display name.

        Steps that call it: sign_up 3.

        The design draws no message for it, since its step reads the module's own rows. A new
        computer holds no other member's record before its first exchange, so there the shared
        files alone tell who uses the name (UC-44 E6, E13). A file keeps the name that its person
        signed up with, also after a later record of hers gives another.

        Args:
            display_name: The display name as the person who signs up wrote it.

        Yields:
            Each person whose file holds exactly that name, in the order of the file names.

        Raises:
            CloudStoreError: When the store did not answer, or the adapter knows no folder of the
                organisation.
        """

    def create_folders(self, place: StoragePlaceId, name: str) -> None:
        """Asks the outside service behind this port to act.

        Steps that call it: found_organisation 10.
        """

    def write_person_files(
        self,
        place: StoragePlaceId,
        organisation_name: str,
        files: PersonFiles,
        storage: StorageKind,
    ) -> None:
        """Writes a person's two files into the folders that ``create_folders`` made.

        Steps that call it: found_organisation 11.

        The design passes the person's identifier. The adapter cannot read the person's names
        from PACHA's own file (D-1057), so the step passes them, and the folders by their place
        and the organisation's name, which name them (D-779).

        Args:
            place: The place that the founder picked.
            organisation_name: The organisation's name, which names the folder.
            files: What the two files hold.
            storage: The storage that the founder chose. The adapter keeps it with the folder that
                the files reached, since no record carries either.

        Raises:
            CloudStoreError: When the store did not keep a file.
        """

    def remove_folders(self, place: StoragePlaceId, organisation_name: str) -> None:
        """Removes the folder that ``create_folders`` made, with everything in it.

        Steps that call it: found_organisation B1.

        A write of step 4 that fails leaves PACHA with no record of the organisation, so it
        removes the folders of this attempt (UC-46 E4, D-370).

        Raises:
            CloudStoreError: When the store did not answer or refused.
        """

    def holds_only_files_of(
        self, place: StoragePlaceId, organisation_name: str, person: PersonId
    ) -> bool:
        """Tells whether the folder holds nothing beyond that founder's two person files.

        Steps that call it: found_organisation B1.

        A removal that waited for the store must take only what its own attempt made. Another
        computer may have founded an organisation in the same place since, and the removal would
        delete it, so the removal runs only when this check answers True.

        Raises:
            CloudStoreError: When the store did not answer or refused.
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

    def folders_shared_with(
        self, storage_account: StorageAccountId, occasion: ListingOccasion
    ) -> list[SharedFolderReading]:
        """List the folders that the storage shares with the account, each with its founding record.

        Steps that call it: list_organisations_found 2, list_organisations_offered 3,
        list_folders_failing_check 2 and list_folders_with_founding_record 2.

        The design returns each folder alone and asks it about its founding record. The record
        lies in a file of the cloud store, which only the storage side reads, so the port returns
        each folder with that reading, as ``folder_named`` does.

        A founder and a coordinator hold «PACHA · name» in a drive of their own or a shared drive,
        so the list also holds the folders of that name there. A folder that the storage gives in
        two ways counts once.

        Args:
            storage_account: The account that the storage confirmed.
            occasion: Whether she signs in now or PACHA opens.

        Returns:
            Each folder that may hold an organisation; none when the storage shares none.

        Raises:
            CloudStoreError: When the storage did not answer, or nobody signed in with the
                account on this computer.
        """

    def folder_at(self, drive_folder: DriveFolder) -> SharedFolderReading | None:
        """Open a network drive's folder and read its founding record.

        Steps that call it: get_organisation_in_folder 2.

        Returns:
            The organisation's shared folder with the reading of its founding record; None when
            the drive holds no such folder.

        Raises:
            CloudStoreError: When the drive did not answer.
        """

    def commitment_text_in(
        self, shared: SharedFolder, organisation: OrganisationId, founder_key: bytes
    ) -> str:
        """Read the commitment that a shared folder holds, for a person who has not joined yet.

        Steps that call it: get_sign_up_prefill 3, on a computer that holds no organisation.

        The design reads the text from this computer's rows, which the first exchange fills only
        after the sign-up. The record files hold the text before that, and only the storage side
        reads them (UC-44 main.3, D-959).

        Args:
            shared: The organisation's shared folder, as ``folders_shared_with`` or ``folder_at``
                gave it.
            organisation: The organisation that the person confirmed.
            founder_key: The public part of the first trusted key that the folder's founding
                record carries, whose files alone count (D-954).

        Returns:
            The founder's latest text among her first files; empty when they hold none.

        Raises:
            CloudStoreError: When the storage did not answer, or when the reading finds no text
                and notices that a founder's file is damaged, edited or missing. The reading
                cannot notice that the founder's last file was removed or renamed, or that someone
                rewrote the text's line as a blanked record of another type. The answer is then
                the last text that is left, or the empty one. A computer that holds a removed or
                rewritten file sends the file again (UC-10 E13, E14). No computer sends a renamed
                file again (UC-10 E21), so someone must give the file its name back.
        """

    def check_client(self, storage: StorageKind, client: StorageClient) -> ClientCheck:
        """Asks the storage about the client and reports what is wrong or missing.

        Steps that call it: get_client_check 2. The storage answers before anybody signs in, so it
        cannot show every problem (``client_check``).

        The design passes the client's own class, which keeps no secret and no mark of the
        founder's confirmation. The check needs both, so the step passes the client that the
        operation received, as the contract's body does.

        Raises:
            CloudStoreError: When the storage did not answer, or with something that PACHA does not
                know (UC-46 E3).
        """

    def signed_in_account(self, storage: StorageKind, client: StorageClient) -> StorageAccountId:
        """Signs the person in through the client and gives the account the storage reports.

        Steps that call it: get_storage_account 2.

        Raises:
            SignInRefusedError: When the person declines the access or leaves its page open, or an
                administrator blocks it.
            ClientNotRecognisedError: When the storage does not accept the client (UC-46 E11).
            ProgramInterfaceNotSwitchedOnError: When nobody switched the storage's interface for
                programs on for the client (UC-46 E11).
            CloudStoreError: When the storage did not answer (UC-46 E3), or refuses the sign-in
                for another reason.
        """

    def forget_account(self, storage: StorageKind, account: StorageAccountId) -> None:
        """Removes the sign-in of an account that this computer login may not use (UC-46 E13).

        Steps that call it: get_storage_account 2, for an account that it refuses. The design
        names no such step. The sign-in of the port already keeps the account's access on this
        computer, and E13 leaves nothing of a second account there (D-933).

        Raises:
            CloudStoreError: When the storage adapter could not remove it.
        """

    def places_for(self, access: StorageAccess) -> list[StoragePlace]:
        """Lists the places where the person may put the organisation's folders.

        Steps that call it: list_storage_places 2.

        Raises:
            CloudStoreError: When the storage did not answer (UC-46 E3).
        """

    def access_reach(self, storage: StorageKind) -> AccessReach:
        """Gives what the access PACHA asks reaches, in the storage's words.

        The answer also tells whether an administrator blocked the last sign-in, and whether a full
        Google client may have ended it (UC-44 E14).

        Steps that call it: get_access_reach 2.

        Raises:
            CloudStoreError: When the storage asks for no access, as a network drive.
        """

    def connection_state(self, storage: StorageKind) -> ConnectionState:
        """Tests the network and the storage service, each apart.

        Steps that call it: get_connection_state 2.
        """

    def folder_named(self, place: StoragePlaceId, organisation_name: str) -> FolderFound | None:
        """Finds the folder «PACHA · name» in the place and reads its founding record.

        Steps that call it: get_folder_check 2.

        The design returns the folder alone and asks it whether its founding record is valid.
        The check needs the record file and the Rust check of its signature, which only the
        storage side can read, so the port returns the folder with that reading.

        Returns:
            The folder, or None when the place holds none of that name.

        Raises:
            CloudStoreError: When the storage did not answer.
        """

    def sharing_lock_of(self, organisation: OrganisationId) -> SharingLock:
        """Reads whether «editors can share» is off on the organisation's two folders.

        Steps that call it: get_founding_summary 3.

        Raises:
            CloudStoreError: When the storage did not answer.
        """

    def accesses_of(self, folder: str) -> list[FolderAccess]:
        """Read who can open one of the organisation's folders, from the storage, read-only.

        Steps that call it: synchronise, the access check of UC-10 E10.1. Google Drive and
        OneDrive report it through their own interfaces, and a network drive through its own
        permissions (D-595, D-812). The list includes the access of each member of a shared
        drive that holds the folder, since her membership opens the folder too. The design draws
        no message for the check.

        Args:
            folder: The folder's path from the store's root.

        Returns:
            Every access that the storage reports for the folder.

        Raises:
            CloudStoreError: When the storage did not answer.
        """

    def account_that_wrote(self, file: FileCopy) -> StorageAccountId | None:
        """Read which account last wrote a file, from the storage, read-only.

        Steps that call it: synchronise, the check of each new computer key (UC-10 V6.1, UC-44
        main.4). The design draws no message for the check.

        Args:
            file: The file as this computer received it. The account counts for these bytes alone,
                since anyone who writes in the folder may have replaced them since (D-954).

        Returns:
            The account. None on a network drive, which has no accounts; also when the storage
            names no account, holds other bytes now or holds no such file any more.

        Raises:
            CloudStoreError: When the storage did not answer.
        """

    def remove_access(self, folder: str, access: FolderAccess) -> bool:
        """Remove one access that a folder gives, where the storage lets PACHA remove it.

        ``remove_from_drive`` ends the access that a membership of a shared drive gives.

        Steps that call it: synchronise, the access check of UC-10 E10.2.

        Args:
            folder: The folder's path from the store's root.
            access: The access, as ``accesses_of`` reported it.

        Returns:
            True when the folder gives the access no more; False when the storage keeps it, such
            as an owner's.

        Raises:
            CloudStoreError: When the storage did not answer.
        """

    def remove_from_drive(self, folder: str, access: FolderAccess) -> bool:
        """Remove an account from the members of the shared drive that holds a folder.

        A member of a shared drive opens every folder of the drive, and ``remove_access`` ends
        only the access that the folder itself gives. The access check calls both for each access
        that it withdraws, because only a coordinator belongs in the drive (D-878, D-769). The
        account then loses every folder of the drive that nothing else shares with it.

        Steps that call it: synchronise, the access check of UC-10 E8 and E10.2. The design draws
        no message for it.

        Args:
            folder: The folder's path from the store's root.
            access: An access of the account, as ``accesses_of`` reported it.

        Returns:
            True when the account is no member of the drive, or no shared drive holds the folder;
            False when the storage keeps her membership.

        Raises:
            CloudStoreError: When the storage did not answer.
        """

    def lock_sharing(self, folder: str) -> bool:
        """Turn off «editors can share» on a folder, where the storage has the setting.

        Steps that call it: synchronise, the access check of UC-10 E10.2 (D-933).

        Args:
            folder: The folder's path from the store's root.

        Returns:
            True when the setting was on and is now off; False when it was off already or the
            storage has no such setting.

        Raises:
            CloudStoreError: When the storage did not answer, or keeps the setting on.
        """

    def share_folder(self, folder: str, account: StorageAccountId) -> bool:
        """Share a folder with one account, which may then add and change files in it.

        UC-36 main-create.2 asks for it. The design draws no message for it, and task S-SHARE-GRANT
        calls it for each folder that a member's roles open.

        Args:
            folder: The folder's path from the store's root.
            account: The account that signs in to the storage, which is the person's contact
                (D-933).

        Returns:
            True once the account can add and change files; False on a network drive, where PACHA
            shares nothing (D-812).

        Raises:
            CloudStoreRefusedError: When the storage refuses to share the folder, so a coordinator
                must share it in the storage itself.
            CloudStoreError: When the storage did not answer, so a later exchange may try again.
        """

    def add_drive_member(self, folder: str, account: StorageAccountId) -> bool:
        """Make a coordinator's account a manager of the shared drive that holds a folder.

        A member of the drive opens every folder in it, so nobody but a coordinator becomes one
        (D-878). ``remove_from_drive`` undoes it. Task S-SHARE-GRANT calls it.

        Args:
            folder: The folder's path from the store's root.
            account: The coordinator's account.

        Returns:
            True once the account is a manager; False when no shared drive holds the folder, as on
            OneDrive and on a network drive.

        Raises:
            CloudStoreRefusedError: When the storage refuses, as for a caller that is no manager.
            CloudStoreError: When the storage did not answer.
        """

    def size_to_receive(self, member: PersonId) -> DiskSpace:
        """Sum the weekly bundles and record files that a first exchange downloads.

        The sum covers the organisation's folders that the storage lets the person's account open.
        A week that a bundle holds counts once, by its bundle, and every other week by its record
        files (UC-10 V2.3, D-596). The adapter reads the store's listing and downloads nothing.

        Steps that call it: get_first_synchronisation_plan 3.

        Args:
            member: The person of this computer, whose account the storage reads the folders with.

        Returns:
            The size, in megabytes under a gigabyte and in gigabytes from there on.

        Raises:
            CloudStoreError: When the storage did not answer, or this computer knows no folder.
        """

    def time_to_receive(self, member: PersonId) -> dt.timedelta:
        """Give the time that a first exchange takes to download what the person may read.

        The time is the size that ``size_to_receive`` sums, at the download speed that PACHA
        measured on this computer (UC-10 V2.1). With no measured download yet, the adapter reads
        one file of the plan, times it and keeps nothing of it.

        Steps that call it: get_first_synchronisation_plan 3.

        Args:
            member: The person of this computer.

        Returns:
            The time, rounded up to a whole second.

        Raises:
            CloudStoreError: When the storage did not answer, or this computer knows no folder.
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
        """Keeps the spare key's recovery code in memory until the founder has read it once.

        Steps that call it: found_organisation 13.

        PACHA keeps no copy of the code on the computer, so a founder who leaves without
        writing it down makes a new spare key later (D-1004).
        """

    def take_recovery_code(self, spare_key: ComputerKeyId) -> str | None:
        """Give the recovery code that ``show_recovery_code`` kept, once, and forget it.

        Steps that call it: get_founding_summary 5.

        Returns:
            The code, or None when none is kept, as after a restart of PACHA or a second call.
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

    def keep_client_secret(self, client: ClientId, secret: str) -> None:
        """Keep the secret of the organisation's storage client, under the client's identifier.

        No record file carries the secret (D-772). Each computer therefore keeps it here when it
        founds the organisation, replaces its client or signs in, so that ``get_join_code`` hands
        it on from any coordinator's computer (UC-36 Create). A second call for the same client
        replaces the secret, as a renewed secret does (UC-46 V3).

        Raises:
            SecretStoreError: When the secure store refuses to keep the secret.
        """

    def client_secret_of(self, client: ClientId) -> str | None:
        """Give the secret kept for a client, or None when this computer keeps none.

        Raises:
            SecretStoreError: When the secure store refuses to give the secret.
        """

    def login_account(self) -> StorageAccountId | None:
        """Give the storage account that PACHA already uses under this computer login.

        The secure store belongs to one login, so the answer holds for that login alone (D-885).
        None means that no organisation was founded or joined under this login yet.

        Raises:
            SecretStoreError: When the secure store refuses to give the account.
        """

    def keep_login_account(self, account: StorageAccountId) -> None:
        """Keep the one storage account of this computer login.

        The person who uses the login reaches every organisation founded or joined under it through
        that account (UC-46 E13.1). The founding of the first organisation calls it, so that
        ``get_storage_account`` refuses a second account under the same login. A second call
        replaces the account.

        Raises:
            SecretStoreError: When the secure store refuses to keep the account.
        """

    def keep_folder_key(self, folder: DataFolderId, key: FileKey) -> None:
        """Keep the key that locks the files of a data folder on this computer (D-880).

        The core calls it once for each data folder, before it creates the folder's first file.

        Raises:
            SecretStoreError: When the secure store refuses to keep the key, or does not give it
                back afterwards. A file locked with such a key would never open again.
        """

    def folder_key_of(self, folder: DataFolderId) -> FileKey | None:
        """Give the key that locks the files of a data folder.

        Returns:
            The key, or None when the store holds none, or holds something else in its place:
            in both cases the folder's files never open again.

        Raises:
            SecretStoreError: When the secure store does not answer, as while it is locked. The
                key may still be there, so the caller must not give the files up.
        """


class NotaryPort(Protocol):
    """Hides the notary behind a protocol, so a test plugs in a fake.

    Design source: TC-16, D-597; C12 of D-1066 (a protocol for every outside service).
    """

    def stamp(self, file: RecordFile) -> list[StampAnswer]:
        """Asks the outside service behind this port to act.

        Steps that call it: synchronise 7.
        """

    def stamp_fingerprint(
        self, fingerprint: Fingerprint, besides: frozenset[str] = frozenset()
    ) -> list[StampAnswer]:
        """Ask two notaries to stamp a fingerprint, as ``stamp`` does for a file's fingerprint.

        A file sent stamp pending gets its stamps later from its fingerprint alone, on its
        author's computer or on a coordinator's (D-597). A file that holds one stamp asks only
        for the second, from the next notary of the list (UC-10 E11.2).

        Args:
            fingerprint: The SHA-256 to stamp, in hexadecimal.
            besides: The names of the notaries whose stamps the file already holds; the list
                skips them, and each such stamp counts toward the two.

        Returns:
            One answer per notary that stamped, at most two less the notaries ``besides``
            names; none when no notary answered.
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

    def offered_lock(self) -> DiskLockAdvice:
        """Name the lock that this computer's operating system offers (D-959).

        Steps that call it: get_disk_lock_advice 3, the design's ``DiskLockAdvice.forThisSystem``.
        Only the operating system knows its own edition, so the port answers for it.
        """


class DocumentsFolder(Protocol):
    """Puts a new file where the person finds her own documents.

    The file of her unsent answers goes there, because she gives it to a coordinator herself
    (D-929).
    """

    def keep_new(self, name: str, content: bytes) -> Path:
        """Put a file into the folder whole, and never in place of a file already there.

        Args:
            name: The file's name, with its suffix. When the folder holds a file of that name, the
                new one takes the next free number after the name.
            content: The whole file.

        Returns:
            Where the file is.

        Raises:
            OSError: When the system refuses the folder or the file.
        """


class InterfaceLocale(Protocol):
    """Hides the reading of the computer's interface language behind a protocol.

    Each system keeps the language of its interface in another place, so a test plugs in a
    fake that gives a set name. Design source: Q9 of found_organisation; C12 of D-1066 (a
    protocol for every outside service).
    """

    def __call__(self) -> str | None:
        """Read the locale of the language that this computer's interface uses.

        Returns:
            The locale's name as the system gives it, such as «es_EC», «es-EC» or
            «Spanish_Ecuador.1252», or None when the system names none.
        """
