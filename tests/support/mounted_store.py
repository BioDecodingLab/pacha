"""One cloud store that each computer of a test reaches at a path of its own.

Two computers may mount one network drive at two paths, such as «Z:/PACHA · Ridge» and
«Y:/PACHA · Ridge» (D-812). ``MountedStore`` gives a fake store such a path: every path that a
computer asks for starts there, and any other path fails, as it does on a drive that is not
mounted. ``at_path`` puts the running core's ``NamedFolderStore`` over it, so a test's exchange
works with the names of the folders while the store sees each computer's own path.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field, replace

from pacha.shared_kernel.identifiers import PersonId, StorageAccountId
from pacha.synchronisation.adapters.named_folder_store import NamedFolderStore, StoreByPath
from pacha.synchronisation.adapters.network_drives import SystemNetworkDrives
from pacha.synchronisation.adapters.rclone import RcloneControl, RcloneStorageProvider
from pacha.synchronisation.adapters.signed_in_store import SignedInStore
from pacha.synchronisation.exchange_parts import FolderSharing
from pacha.synchronisation.folder_paths import WholeFolder
from pacha.synchronisation.ports import (
    ChangeList,
    CloudStoreError,
    FileCopy,
    FolderAccess,
    FolderAccessId,
    FolderItems,
    HashKind,
    ListingMark,
    NetworkDrives,
    StoreChanges,
    StoredFile,
    StoreItemId,
    WholeList,
)
from pacha.synchronisation.records import Audience
from pacha.synchronisation.room_ports import Room
from tests.support.media_upload import StoreHashes
from tests.support.rclones import listening_at
from tests.support.store_changes import NetworkListing
from tests.support.synchronisation import FakeCloudStore


@dataclass
# pylint: disable-next=too-many-ancestors,too-many-instance-attributes,too-many-public-methods  # It stands in for the one store that serves each of these ports.
class MountedStore(StoreByPath, FolderSharing):
    """A fake store that one computer reaches at a path.

    Attributes:
        files: The fake store, which other computers may share.
        path: The path at which the computer reaches the store's root; empty for a computer that
            names each file as the store does.
        asked: Each path that a call gave, in order.
        accesses: Who can open each folder, by the folder's place in ``files``.
        drive_members: The accounts that a call made managers of the drive, in order.
        writers: The account that wrote each file, by the file's place in ``files``.
        contacts: The contact that a call wrote for each person.
        control: The control that ``rclone_name`` gives, which answers nothing.
        listing_of: Makes the listings of the fake store; by default a network drive's, which
            refuses every mark.
    """

    files: FakeCloudStore
    path: str
    asked: list[str] = field(default_factory=list)
    accesses: dict[str, list[FolderAccess]] = field(default_factory=dict)
    drive_members: list[StorageAccountId] = field(default_factory=list)
    writers: dict[str, StorageAccountId] = field(default_factory=dict)
    contacts: dict[PersonId, str] = field(default_factory=dict)
    control: RcloneControl = field(
        default_factory=lambda: RcloneControl(listening_at("http://127.0.0.1:9/"))
    )
    listing_of: Callable[[FakeCloudStore], StoreChanges] = NetworkListing

    def _inside(self, path: str) -> str:
        """Note a path, and take the computer's own part off it."""
        self.asked.append(path)
        if path == self.path:
            return ""
        if not path.startswith(self._prefix):
            message = f"no drive of this computer holds {path!r}"
            raise CloudStoreError(message)
        return path.removeprefix(self._prefix)

    @property
    def _prefix(self) -> str:
        """The computer's own part of each path."""
        return f"{self.path}/" if self.path else ""

    def write_file(self, path: str, content: bytes) -> None:
        """Put a file into the shared fake."""
        self.files.write_file(self._inside(path), content)

    def read_file(self, path: str) -> bytes:
        """Read a file of the shared fake."""
        return self.files.read_file(self._inside(path))

    def list_files(self, folder: str) -> list[StoredFile]:
        """List the files under a folder, each by this computer's path."""
        listed = self.files.list_files(self._inside(folder))
        return [replace(stored, path=f"{self._prefix}{stored.path}") for stored in listed]

    def list_folders(self, folder: str) -> list[str]:
        """List the names of the folders inside a folder."""
        return self.files.list_folders(self._inside(folder))

    def remove_file(self, path: str) -> None:
        """Remove a file of the shared fake."""
        self.files.remove_file(self._inside(path))

    def make_folder(self, path: str) -> None:
        """Create a folder in the shared fake."""
        self.files.make_folder(self._inside(path))

    def make_folders(self, parent: str, names: Sequence[str]) -> None:
        """Create folders under a parent in the shared fake."""
        self.files.make_folders(self._inside(parent), names)

    def remove_folder(self, path: str) -> None:
        """Remove a folder of the shared fake."""
        self.files.remove_folder(self._inside(path))

    def offered(self, folder: str) -> frozenset[HashKind]:
        """Name every hash, which the fake's storage computes."""
        return StoreHashes(self.files).offered(self._inside(folder))

    def hashes_under(self, folder: str, kind: HashKind) -> dict[str, str]:
        """Give the hash of each file under a folder, by this computer's path."""
        found = StoreHashes(self.files).hashes_under(self._inside(folder), kind)
        return {f"{self._prefix}{path}": digest for path, digest in found.items()}

    def hash_of(self, path: str, kind: HashKind) -> str | None:
        """Give the hash of one file."""
        return StoreHashes(self.files).hash_of(self._inside(path), kind)

    def item_limit(self) -> int | None:
        """Give the item limit of an invented shared drive."""
        return 500_000

    def room(self, folder: str) -> Room:
        """Give an invented room for a folder that this computer reaches."""
        self._inside(folder)
        return Room(free=2_000, total=9_000)

    def items(self, folder: str) -> int:
        """Count the files under a folder; the root holds every file."""
        inside = self._inside(folder)
        return len(self.files.list_files(inside) if inside else self.files.files)

    def list_whole(self, folder: str) -> WholeList:
        """List a folder's files with their times and the mark of now, if the storage gives one."""
        return self.listing_of(self.files).list_whole(self._inside(folder))

    def list_folder(self, folder: str) -> FolderItems:
        """List a folder's files with their times."""
        return self.listing_of(self.files).list_folder(self._inside(folder))

    def identifier_of(self, folder: str) -> StoreItemId | None:
        """Give the identifier by which the storage's listing names a folder."""
        return self.listing_of(self.files).identifier_of(self._inside(folder))

    def changes_since(self, folder: str, mark: ListingMark) -> ChangeList:
        """List the changes since a mark, or refuse the mark as a network drive does."""
        return self.listing_of(self.files).changes_since(self._inside(folder), mark)

    def accesses_of(self, folder: str) -> list[FolderAccess]:
        """Give the accesses that the test set for a folder."""
        return self.accesses.get(self._inside(folder), [])

    def remove_access(self, folder: str, access: FolderAccess) -> bool:
        """Remove an access that the test set."""
        self.accesses[self._inside(folder)].remove(access)
        return True

    def remove_from_drive(self, folder: str, access: FolderAccess) -> bool:
        """Report that the account is no member of the drive that holds the folder."""
        del access
        self._inside(folder)
        return True

    def account_that_wrote(self, file: FileCopy) -> StorageAccountId | None:
        """Name the account that the test set for the file; None for any other."""
        return self.writers.get(self._inside(file.path))

    def write_contact_file(self, person: PersonId, contact: str) -> None:
        """Keep the contact, whose place in the coordinators' folder the real adapter knows."""
        self.contacts[person] = contact

    def lock_sharing(self, folder: str) -> bool:
        """Report that «editors can share» was on for a folder that this computer reaches."""
        self._inside(folder)
        return True

    def share_folder(self, folder: str, account: StorageAccountId) -> bool:
        """Give an account an access to a folder that this computer reaches."""
        given = FolderAccess(FolderAccessId(account), Audience.ACCOUNT, account)
        self.accesses.setdefault(self._inside(folder), []).append(given)
        return True

    def add_drive_member(self, folder: str, account: StorageAccountId) -> bool:
        """Note the account as a manager of the drive that holds the folder."""
        self._inside(folder)
        self.drive_members.append(account)
        return True

    def rclone_name(self, path: str) -> tuple[RcloneControl, str]:
        """Give the control and the path itself, as rclone names a file of a drive."""
        self._inside(path)
        return self.control, path


def at_path(files: FakeCloudStore, path: str) -> NamedFolderStore:
    """Give the store of an exchange on a computer that reaches the organisation's folder at a path.

    Args:
        files: The fake store, whose root is the organisation's folder.
        path: The path at which the computer reaches that folder.

    Returns:
        The store that takes the names of the folders.
    """
    mounted = MountedStore(files, path)
    return NamedFolderStore(mounted, mounted, lambda: WholeFolder(path))


def over_drives(
    control: RcloneControl | None, root: str, drives: NetworkDrives | None = None
) -> NamedFolderStore:
    """Give the store of the names over the real store of the sign-in, as the running core does.

    Args:
        control: The control of rclone, or None for a computer that reaches no store.
        root: The path of «PACHA · name» on one of the drives.
        drives: The computer's drives; those of ``PACHA_NETWORK_DRIVES`` by default.

    Returns:
        The store that takes the names of the folders.
    """
    held = SystemNetworkDrives() if drives is None else drives
    store = SignedInStore(control, held)
    provider = RcloneStorageProvider(store, (), drives=held)
    return NamedFolderStore(store, provider, lambda: WholeFolder(root))
