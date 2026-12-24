"""The cloud store by the names of the organisation's folders, which every computer shares.

A record file's signed first line names the folder that holds the file, and every computer compares
that name with the place where it finds the file (D-581, UC-10 E22). Two computers may reach
«PACHA · name» at different paths, such as «Z:/PACHA · Bosque» and «Y:/PACHA · Bosque». The exchange
therefore works with the names «shared», «coordinators» and «third» alone, and no signed line,
record or row of the exchange holds the path of one computer (the arbiter's ruling of 23 December
2026 under D-1114).

``NamedFolderStore`` is the one place that turns a name into a path. For example, the exchange lists
«shared/records», the storage lists «Z:/PACHA · Bosque/shared/records», and the exchange receives
«shared/records/2030-01-07/094500-ab12cd34ef56ab12-0003.jsonl».
"""

import dataclasses
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Protocol

from pacha.synchronisation.adapters.rclone import RcloneControl
from pacha.synchronisation.domain import ORGANISATION_FOLDER
from pacha.synchronisation.exchange_parts import FolderSharing
from pacha.synchronisation.ports import (
    ChangeList,
    CloudStore,
    CloudStoreError,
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
            CloudStoreError: When no rclone runs, or no signed-in storage holds the path.
        """


@dataclass(frozen=True, slots=True)
class _KeptFolder:
    """The folder «PACHA · name» at the path where this computer reaches it.

    Attributes:
        path: The path from the storage's root, such as «Z:/PACHA · Bosque».
    """

    path: str

    def path_of(self, name: str) -> str:
        """Join this folder's path to a name inside the folder; the empty name is the folder."""
        return self.path if name == ORGANISATION_FOLDER else f"{self.path}/{name}"

    def name_of(self, path: str) -> str:
        """Take this folder's path off a path that the storage gives."""
        return path.removeprefix(f"{self.path}/")


# pylint: disable-next=too-many-public-methods  # One place joins the path to a name in each method of the five ports.
class NamedFolderStore(CloudStore, ProviderHashes, StoreRoom, StoreChanges, FolderSharing):
    """Serves the exchange over a store whose root is the organisation's folder «PACHA · name».

    Each method takes a name, such as «shared/records», and hands the storage the path at which
    this computer reaches it. A founding or a sign-up keeps that path while the core runs, so each
    call reads the kept path anew. A call before either raises ``CloudStoreError``, since no folder
    exists yet to which the name could belong.
    """

    def __init__(
        self, store: StoreByPath, sharing: FolderSharing, kept_path: Callable[[], str | None]
    ) -> None:
        """Serve the names over the storage's paths.

        Args:
            store: The store of the running core.
            sharing: The storage that reports and removes the accesses of a folder.
            kept_path: Gives the kept path of «PACHA · name», or None before a founding or a
                sign-up. The upload of media calls the store on a thread of its own, so any
                thread may ask for the path.
        """
        self._store = store
        self._sharing = sharing
        self._kept_path = kept_path

    def write_file(self, path: str, content: bytes) -> None:
        """Put a whole file at a path, replacing any file there.

        Args:
            path: The file's path from the organisation's folder.
            content: The file's bytes.

        Raises:
            CloudStoreError: Before a founding or a sign-up, or when the store refuses.
        """
        self._store.write_file(self._folder().path_of(path), content)

    def read_file(self, path: str) -> bytes:
        """Give the bytes of the file at a path.

        Args:
            path: The file's path from the organisation's folder.

        Returns:
            The file's bytes.

        Raises:
            CloudStoreError: Before a founding or a sign-up, or when the store fails.
        """
        return self._store.read_file(self._folder().path_of(path))

    def list_files(self, folder: str) -> list[StoredFile]:
        """Give every file under a folder, at any depth, ordered by path.

        Args:
            folder: The folder's name, or a path inside it.

        Returns:
            Each file by its path from the organisation's folder.

        Raises:
            CloudStoreError: Before a founding or a sign-up, or when the store fails.
        """
        kept = self._folder()
        return [
            dataclasses.replace(stored, path=kept.name_of(stored.path))
            for stored in self._store.list_files(kept.path_of(folder))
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
        return self._store.list_folders(self._folder().path_of(folder))

    def remove_file(self, path: str) -> None:
        """Remove the file at a path.

        Args:
            path: The file's path from the organisation's folder.

        Raises:
            CloudStoreError: Before a founding or a sign-up, or when the store fails.
        """
        self._store.remove_file(self._folder().path_of(path))

    def make_folder(self, path: str) -> None:
        """Create a folder, with the folders above it.

        Args:
            path: The folder's path from the organisation's folder.

        Raises:
            CloudStoreError: Before a founding or a sign-up, or when the store refuses.
        """
        self._store.make_folder(self._folder().path_of(path))

    def make_folders(self, parent: str, names: Sequence[str]) -> None:
        """Create a folder of each name under a parent, with «editors can share» off where allowed.

        Args:
            parent: The parent's path from the organisation's folder; empty for that folder.
            names: The names of the new folders.

        Raises:
            CloudStoreError: Before a founding or a sign-up, or when the store refuses.
        """
        self._store.make_folders(self._folder().path_of(parent), names)

    def remove_folder(self, path: str) -> None:
        """Remove a folder with everything in it.

        Args:
            path: The folder's path from the organisation's folder.

        Raises:
            CloudStoreError: Before a founding or a sign-up, or when the store refuses.
        """
        self._store.remove_folder(self._folder().path_of(path))

    def offered(self, folder: str) -> frozenset[HashKind]:
        """Name the hashes that the storage holding a folder computes.

        Args:
            folder: The folder's name, or a path inside it.

        Returns:
            The hashes.

        Raises:
            CloudStoreError: Before a founding or a sign-up, or when the store fails.
        """
        return self._store.offered(self._folder().path_of(folder))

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
        kept = self._folder()
        found = self._store.hashes_under(kept.path_of(folder), kind)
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
        return self._store.hash_of(self._folder().path_of(path), kind)

    def item_limit(self) -> int | None:
        """Give the most items that the store holds, which belongs to no folder.

        Returns:
            The limit, or None for a store without one.
        """
        return self._store.item_limit()

    def room(self, folder: str) -> Room:
        """Read the room of the store that holds a folder.

        Args:
            folder: The folder's name; empty for the organisation's folder.

        Returns:
            The room.

        Raises:
            CloudStoreError: Before a founding or a sign-up, or when the store fails.
        """
        return self._store.room(self._folder().path_of(folder))

    def items(self, folder: str) -> int:
        """Count the items under a folder.

        Args:
            folder: The folder's name; empty for the organisation's folder.

        Returns:
            The count.

        Raises:
            CloudStoreError: Before a founding or a sign-up, or when the store fails.
        """
        return self._store.items(self._folder().path_of(folder))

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
        return self._store.list_whole(self._folder().path_of(folder))

    def list_folder(self, folder: str) -> FolderItems:
        """List every file and folder under a folder, without a mark.

        Args:
            folder: The folder's name, or a path inside it.

        Returns:
            The items, named as in ``list_whole``.

        Raises:
            CloudStoreError: Before a founding or a sign-up, or when the store fails.
        """
        return self._store.list_folder(self._folder().path_of(folder))

    def identifier_of(self, folder: str) -> StoreItemId | None:
        """Give the storage's identifier of the folder that lies at a path now.

        Args:
            folder: The folder's name, or a path inside it.

        Returns:
            The identifier, or None when nothing lies there.

        Raises:
            CloudStoreError: Before a founding or a sign-up, or when the store fails.
        """
        return self._store.identifier_of(self._folder().path_of(folder))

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
        return self._store.changes_since(self._folder().path_of(folder), mark)

    def accesses_of(self, folder: str) -> list[FolderAccess]:
        """Read who can open one of the organisation's folders.

        Args:
            folder: The folder's name.

        Returns:
            Every access that the storage reports.

        Raises:
            CloudStoreError: Before a founding or a sign-up, or when the storage fails.
        """
        return self._sharing.accesses_of(self._folder().path_of(folder))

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
        return self._sharing.remove_access(self._folder().path_of(folder), access)

    def lock_sharing(self, folder: str) -> bool:
        """Turn off «editors can share» on a folder, where the storage has the setting.

        Args:
            folder: The folder's name.

        Returns:
            True when the setting was on and is now off.

        Raises:
            CloudStoreError: Before a founding or a sign-up, or when the storage fails.
        """
        return self._sharing.lock_sharing(self._folder().path_of(folder))

    def rclone_name(self, path: str) -> tuple[RcloneControl, str]:
        """Give the running rclone and rclone's own name of a path, for Media's own calls.

        The name keeps this computer's path, because rclone needs the whole address.

        Args:
            path: The path from the organisation's folder; empty for that folder.

        Returns:
            The control of the rclone that runs with the core, and rclone's name of the path.

        Raises:
            CloudStoreError: Before a founding or a sign-up, when no rclone runs, or when no
                signed-in storage holds the path.
        """
        return self._store.rclone_name(self._folder().path_of(path))

    def _folder(self) -> _KeptFolder:
        """Read where this computer reaches the organisation's folder now.

        Raises:
            CloudStoreError: Before this computer founded or joined an organisation.
        """
        path = self._kept_path()
        if path is None:
            message = "this computer has founded or joined no organisation, so it keeps no folder"
            raise CloudStoreError(message)
        return _KeptFolder(path)
