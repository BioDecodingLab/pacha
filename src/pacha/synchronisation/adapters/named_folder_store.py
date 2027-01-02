"""The cloud store by the names of the organisation's folders, which every computer shares.

A record file's signed first line names the folder that holds the file, and every computer compares
that name with the place where it finds the file (D-581, UC-10 E22). Two computers may reach
«PACHA · name» at different paths, such as «Z:/PACHA · Bosque» and «Y:/PACHA · Bosque». The exchange
therefore works with the names «shared», «coordinators» and «third» alone, and no signed line,
record or row of the exchange holds the path of one computer (the arbiter's ruling of 23 December
2026 under D-1114).

``NamedFolderStore`` is the one place that turns a name into a path. For example, the exchange lists
«shared/records», the storage lists «Z:/PACHA · Bosque/shared/records», and the exchange receives
«shared/records/2030-01-07/094500-ab12cd34ef56ab12-0003.jsonl». A computer whose storage shares
«shared» alone lists «pacha-drive-…/1AbC/records» instead, and the exchange receives the same name.
"""

import dataclasses
from collections.abc import Callable, Sequence
from typing import Protocol

from pacha.shared_kernel.identifiers import PersonId, StorageAccountId
from pacha.synchronisation.adapters.rclone import RcloneControl
from pacha.synchronisation.domain import ORGANISATION_FOLDER
from pacha.synchronisation.exchange_parts import FolderSharing
from pacha.synchronisation.folder_paths import FolderPaths
from pacha.synchronisation.ports import (
    ChangeList,
    CloudStore,
    CloudStoreError,
    FileCopy,
    FolderAccess,
    FolderItems,
    HashKind,
    ListingMark,
    ProviderHashes,
    StoreChanges,
    StoredFile,
    StoreItemId,
    WholeList,
)
from pacha.synchronisation.room_ports import Room, StoreRoom


class StoreByPath(CloudStore, ProviderHashes, StoreRoom, StoreChanges, Protocol):
    """The one store of the running core, which takes this computer's paths (``SignedInStore``)."""

    def rclone_name(self, path: str) -> tuple[RcloneControl, str]:
        """Give the running rclone and rclone's own name of a path.

        Raises:
            CloudStoreError: When PACHA has no rclone, or no signed-in storage holds the path.
        """


# pylint: disable-next=too-many-public-methods  # One place joins the path to a name in each method of the five ports.
class NamedFolderStore(CloudStore, ProviderHashes, StoreRoom, StoreChanges, FolderSharing):
    """Serves the exchange over a store whose root is the organisation's folder «PACHA · name».

    Each method takes a name, such as «shared/records», and hands the storage the path at which
    this computer reaches it. A founding or a sign-up keeps the paths while the core runs, so each
    call reads them anew. A call before either raises ``CloudStoreError``, since no folder exists
    yet to which the name could belong. So does a name in a folder that the storage shares with this
    computer's person nowhere, such as «coordinators» for a member (D-354).
    """

    def __init__(
        self,
        store: StoreByPath,
        sharing: FolderSharing,
        kept_paths: Callable[[], FolderPaths | None],
    ) -> None:
        """Serve the names over the storage's paths.

        Args:
            store: The store of the running core.
            sharing: The storage that reports and removes the accesses of a folder.
            kept_paths: Gives the kept paths of the organisation's folders, or None before a
                founding or a sign-up. The upload of media calls the store on a thread of its
                own, so any thread may ask for them.
        """
        self._store = store
        self._sharing = sharing
        self._kept_paths = kept_paths

    def write_file(self, path: str, content: bytes) -> None:
        """Put a whole file at a path, replacing any file there.

        Args:
            path: The file's path from the organisation's folder.
            content: The file's bytes.

        Raises:
            CloudStoreError: Before a founding or a sign-up, or when the store refuses.
        """
        self._store.write_file(self._path(path), content)

    def read_file(self, path: str) -> bytes:
        """Give the bytes of the file at a path.

        Args:
            path: The file's path from the organisation's folder.

        Returns:
            The file's bytes.

        Raises:
            CloudStoreError: Before a founding or a sign-up, or when the store fails.
        """
        return self._store.read_file(self._path(path))

    def list_files(self, folder: str) -> list[StoredFile]:
        """Give every file under a folder, at any depth, ordered by path.

        Args:
            folder: The folder's name, or a path inside it.

        Returns:
            Each file by its path from the organisation's folder.

        Raises:
            CloudStoreError: Before a founding or a sign-up, or when the store fails.
        """
        kept = self._paths()
        return [
            dataclasses.replace(stored, path=kept.name_of(stored.path))
            for stored in self._store.list_files(_path_in(kept, folder))
        ]

    def list_folders(self, folder: str) -> list[str]:
        """Give the names of the folders directly inside a folder, in order.

        Args:
            folder: The folder's name, or a path inside it.

        Returns:
            The names, without the folder's path.

        Raises:
            CloudStoreError: Before a founding or a sign-up, or when the store fails.
        """
        return self._store.list_folders(self._path(folder))

    def remove_file(self, path: str) -> None:
        """Remove the file at a path.

        Args:
            path: The file's path from the organisation's folder.

        Raises:
            CloudStoreError: Before a founding or a sign-up, or when the store fails.
        """
        self._store.remove_file(self._path(path))

    def make_folder(self, path: str) -> None:
        """Create a folder, with the folders above it.

        Args:
            path: The folder's path from the organisation's folder.

        Raises:
            CloudStoreError: Before a founding or a sign-up, or when the store refuses.
        """
        self._store.make_folder(self._path(path))

    def make_folders(self, parent: str, names: Sequence[str]) -> None:
        """Create a folder of each name under a parent, with «editors can share» off where allowed.

        Args:
            parent: The parent's path from the organisation's folder; empty for that folder.
            names: The names of the new folders.

        Raises:
            CloudStoreError: Before a founding or a sign-up, or when the store refuses.
        """
        self._store.make_folders(self._path(parent), names)

    def remove_folder(self, path: str) -> None:
        """Remove a folder with everything in it.

        Args:
            path: The folder's path from the organisation's folder.

        Raises:
            CloudStoreError: Before a founding or a sign-up, or when the store refuses.
        """
        self._store.remove_folder(self._path(path))

    def offered(self, folder: str) -> frozenset[HashKind]:
        """Name the hashes that the storage holding a folder computes.

        Args:
            folder: The folder's name, or a path inside it.

        Returns:
            The hashes.

        Raises:
            CloudStoreError: Before a founding or a sign-up, or when the store fails.
        """
        return self._store.offered(self._path(folder))

    def hashes_under(self, folder: str, kind: HashKind) -> dict[str, str]:
        """Give one hash of every file under a folder, at any depth.

        Args:
            folder: The folder's name, or a path inside it.
            kind: The hash.

        Returns:
            Each file's hash by the file's path from the organisation's folder.

        Raises:
            CloudStoreError: Before a founding or a sign-up, or when the store fails.
        """
        kept = self._paths()
        found = self._store.hashes_under(_path_in(kept, folder), kind)
        return {kept.name_of(path): digest for path, digest in found.items()}

    def hash_of(self, path: str, kind: HashKind) -> str | None:
        """Give one hash of the file at a path.

        Args:
            path: The file's path from the organisation's folder.
            kind: The hash.

        Returns:
            The hash, or None when the storage gives none.

        Raises:
            CloudStoreError: Before a founding or a sign-up, or when the store fails.
        """
        return self._store.hash_of(self._path(path), kind)

    def item_limit(self) -> int | None:
        """Give the most items that the store holds, which belongs to no folder.

        Returns:
            The limit, or None for a store without one.
        """
        return self._store.item_limit()

    def room(self, folder: str) -> Room:
        """Read the room of the store that holds a folder.

        Args:
            folder: The folder's name; empty for the storage that holds the organisation.

        Returns:
            The room.

        Raises:
            CloudStoreError: Before a founding or a sign-up, or when the store fails.
        """
        return self._store.room(self._path_in_storage(folder))

    def items(self, folder: str) -> int:
        """Count the items under a folder.

        Args:
            folder: The folder's name; empty for the organisation's folder. A computer that
                reaches only lone folders then counts the shared one.

        Returns:
            The count.

        Raises:
            CloudStoreError: Before a founding or a sign-up, or when the store fails.
        """
        return self._store.items(self._path_in_storage(folder))

    def list_whole(self, folder: str) -> WholeList:
        """List every file and folder under a folder, with the mark of now.

        Args:
            folder: The folder's name, or a path inside it.

        Returns:
            The items, which the storage names inside the listed folder, so none holds a path of
            this computer.

        Raises:
            CloudStoreError: Before a founding or a sign-up, or when the store fails.
        """
        return self._store.list_whole(self._path(folder))

    def list_folder(self, folder: str) -> FolderItems:
        """List every file and folder under a folder, without a mark.

        Args:
            folder: The folder's name, or a path inside it.

        Returns:
            The items, named as in ``list_whole``.

        Raises:
            CloudStoreError: Before a founding or a sign-up, or when the store fails.
        """
        return self._store.list_folder(self._path(folder))

    def identifier_of(self, folder: str) -> StoreItemId | None:
        """Give the storage's identifier of the folder that lies at a path now.

        Args:
            folder: The folder's name, or a path inside it.

        Returns:
            The identifier, or None when nothing lies there.

        Raises:
            CloudStoreError: Before a founding or a sign-up, or when the store fails.
        """
        return self._store.identifier_of(self._path(folder))

    def changes_since(self, folder: str, mark: ListingMark) -> ChangeList:
        """List the changes since a mark.

        Args:
            folder: The folder's name, or a path inside it.
            mark: The mark of the last listing.

        Returns:
            The changes and the next mark.

        Raises:
            CloudStoreError: Before a founding or a sign-up, or when the store fails or refuses
                the mark.
        """
        return self._store.changes_since(self._path(folder), mark)

    def accesses_of(self, folder: str) -> list[FolderAccess]:
        """Read who can open one of the organisation's folders.

        Args:
            folder: The folder's name.

        Returns:
            Every access that the storage reports.

        Raises:
            CloudStoreError: Before a founding or a sign-up, or when the storage fails.
        """
        return self._sharing.accesses_of(self._path(folder))

    def account_that_wrote(self, file: FileCopy) -> StorageAccountId | None:
        """Read which account wrote a file of the organisation's folders.

        Args:
            file: The file as this computer received it, by its name from «PACHA · name».

        Returns:
            The account, or None when the storage names none for these bytes.

        Raises:
            CloudStoreError: Before a founding or a sign-up, or when the storage fails.
        """
        return self._sharing.account_that_wrote(FileCopy(self._path(file.path), file.content))

    def write_contact_file(self, person: PersonId, contact: str) -> None:
        """Write a person's contact into her file in the coordinators' folder.

        Args:
            person: The person.
            contact: Her storage account.

        Raises:
            CloudStoreError: When the storage does not keep the file.
        """
        self._sharing.write_contact_file(person, contact)

    def remove_access(self, folder: str, access: FolderAccess) -> bool:
        """Remove one access to a folder, where the storage lets PACHA remove it.

        Args:
            folder: The folder's name.
            access: The access, as ``accesses_of`` reported it.

        Returns:
            True when the access is gone.

        Raises:
            CloudStoreError: Before a founding or a sign-up, or when the storage fails.
        """
        return self._sharing.remove_access(self._path(folder), access)

    def remove_from_drive(self, folder: str, access: FolderAccess) -> bool:
        """Remove an account from the members of the shared drive that holds a folder.

        Args:
            folder: The folder's name.
            access: An access of the account, as ``accesses_of`` reported it.

        Returns:
            True when the account is no member of the drive, or no shared drive holds the folder.

        Raises:
            CloudStoreError: Before a founding or a sign-up, or when the storage fails.
        """
        return self._sharing.remove_from_drive(self._path(folder), access)

    def lock_sharing(self, folder: str) -> bool:
        """Turn off «editors can share» on a folder, where the storage has the setting.

        Args:
            folder: The folder's name.

        Returns:
            True when the setting was on and is now off.

        Raises:
            CloudStoreError: Before a founding or a sign-up, or when the storage fails.
        """
        return self._sharing.lock_sharing(self._path(folder))

    def share_folder(self, folder: str, account: StorageAccountId) -> bool:
        """Share a folder with one account, which may then add and change files in it.

        Args:
            folder: The folder's name.
            account: The account.

        Returns:
            True once the account can add and change files; False on a network drive.

        Raises:
            CloudStoreRefusedError: When the storage refuses to share the folder.
            CloudStoreError: Before a founding or a sign-up, or when the storage fails.
        """
        return self._sharing.share_folder(self._path(folder), account)

    def add_drive_member(self, folder: str, account: StorageAccountId) -> bool:
        """Make a coordinator's account a manager of the shared drive that holds a folder.

        Args:
            folder: The folder's name.
            account: The coordinator's account.

        Returns:
            True once the account is a manager; False when no shared drive holds the folder.

        Raises:
            CloudStoreRefusedError: When the storage refuses.
            CloudStoreError: Before a founding or a sign-up, or when the storage fails.
        """
        return self._sharing.add_drive_member(self._path(folder), account)

    def rclone_name(self, path: str) -> tuple[RcloneControl, str]:
        """Give the running rclone and rclone's own name of a path, for Media's own calls.

        The name keeps this computer's path, because rclone needs the whole address.

        Args:
            path: The path from the organisation's folder; empty for the storage that holds the
                organisation, which a backup place must not share (UC-15 E4).

        Returns:
            The control of the rclone that runs with the core, and rclone's name of the path.

        Raises:
            CloudStoreError: Before a founding or a sign-up, when PACHA has no rclone, or when no
                signed-in storage holds the path.
        """
        return self._store.rclone_name(self._path_in_storage(path))

    def _path(self, name: str) -> str:
        """Give the path at which this computer reaches a name now.

        Raises:
            CloudStoreError: Before this computer founded or joined an organisation, or for a
                folder whose path it does not know.
        """
        return _path_in(self._paths(), name)

    def _path_in_storage(self, name: str) -> str:
        """Give the path for a question about the storage, which any known folder answers.

        A computer that reaches only lone folders knows no path of «PACHA · name», and one storage
        holds the three folders.

        Raises:
            CloudStoreError: As ``_path`` does.
        """
        paths = self._paths()
        return paths.path_in_storage if name == ORGANISATION_FOLDER else _path_in(paths, name)

    def _paths(self) -> FolderPaths:
        """Read where this computer reaches the organisation's folders now.

        Raises:
            CloudStoreError: Before this computer founded or joined an organisation.
        """
        paths = self._kept_paths()
        if paths is None:
            message = "this computer has founded or joined no organisation, so it keeps no folder"
            raise CloudStoreError(message)
        return paths


def _path_in(paths: FolderPaths, name: str) -> str:
    """Give the path of a name, or refuse a folder whose path this computer does not know.

    Raises:
        CloudStoreError: For a folder that the storage shares with this computer's person nowhere.
    """
    path = paths.path_of(name)
    if path is None:
        message = f"the storage shares no folder with this person that holds {name!r}"
        raise CloudStoreError(message)
    return path
