"""The running core's one cloud store, which picks rclone's remote for each call (D-263, D-583).

The founding, the exchange and every later part reach the store through this one object, so the
files that a founding writes are the ones that the exchange lists. The same object also gives the
following, each for the storage that holds a path:

- the storage's hashes, which the upload of media checks (D-584);
- the storage's room, which the exchange's reserve reads (D-891);
- the folder's whole listing with each file's time, from which an exchange finds the files that
  changed since its last listing (UC-10 main.2);
- rclone's name of the path, through which Media's cloud store and backup places call rclone;
- the bytes of a file in chunks, through which PACHA copies a new version's installer (D-592).

A person signs in and founds while the core runs (UC-46 main.1, UC-44 main.1), so the store reads
which remote serves a path at each call, as ``FoundedExchange`` reads this computer at each run.
"""

import contextlib
import dataclasses
from collections.abc import Iterator, Sequence

from pacha.synchronisation.adapters.folder_access import check_reading
from pacha.synchronisation.adapters.network_drives import DriveRoot, drive_root_of
from pacha.synchronisation.adapters.provider_hashes import RcloneHashes
from pacha.synchronisation.adapters.rclone import RcloneControl, RcloneStore
from pacha.synchronisation.adapters.store_changes import RcloneChanges
from pacha.synchronisation.adapters.store_room import RcloneRoom
from pacha.synchronisation.ports import (
    ChangeList,
    CloudStore,
    CloudStoreError,
    FolderItems,
    HashKind,
    ListingMark,
    NetworkDrives,
    ProviderHashes,
    StoreChanges,
    StoredFile,
    StoredFileMissingError,
    StoreItemId,
    WholeList,
)
from pacha.synchronisation.room_ports import Room, StoreRoom


class SignedInStore(CloudStore, ProviderHashes, StoreRoom, StoreChanges):
    r"""Sends each call to the remote of the storage that holds its path.

    A network drive needs no sign-in, because the computer reaches it with the office's network
    account (D-812), so a path inside a drive goes to rclone's local backend, at the root of the
    file system that holds the drive. That root is «/» on Linux and macOS, and the drive's own
    root, such as «Z:\», on Windows (``DriveRoot``). Every other path belongs to a web storage,
    whose remote the person's sign-in configures (``web_accounts``). Until issue #1024 sends such
    a path to its remote, the call raises CloudStoreError, so an act writes nothing outside
    PACHA's files (D-591). A drive that is not mounted lists no folder, so no write reaches the
    empty folder where the drive would be.
    """

    def __init__(self, control: RcloneControl | None, drives: NetworkDrives) -> None:
        """Serve the store through a running rclone and this computer's network drives.

        Args:
            control: The control of the rclone that runs with the core, or None when this
                computer has no rclone or its rclone did not start.
            drives: The network drives of this computer, read again at each call, since a drive
                may be mounted or removed while PACHA runs.
        """
        self._control = control
        self._drives = drives

    def write_file(self, path: str, content: bytes) -> None:
        """Put a whole file at a path, replacing any file there.

        Args:
            path: The file's path from the store's root.
            content: The file's bytes.

        Raises:
            CloudStoreError: When no signed-in storage holds the path, or the store refuses.
        """
        store, root = self._store_of(path)
        store.write_file(root.inside(path), content)

    def read_file(self, path: str) -> bytes:
        """Read a whole file.

        Args:
            path: The file's path from the store's root.

        Returns:
            The file's bytes.

        Raises:
            CloudStoreError: When no signed-in storage holds the path, or the store refuses.
        """
        store, root = self._store_of(path)
        return store.read_file(root.inside(path))

    @contextlib.contextmanager
    def reading_in_chunks(self, path: str) -> Iterator[Iterator[bytes]]:
        """Read a file in chunks, so that a large one never fills memory.

        Args:
            path: The file's path from the store's root.

        Yields:
            The file's bytes, one chunk after another.

        Raises:
            CloudStoreError: When no signed-in storage holds the path, the store refuses, or it
                stops answering between two chunks.
        """
        control, root = self._reach(path)
        with control.downloading(root.remote, root.inside(path)) as chunks:
            yield chunks

    def list_files(self, folder: str) -> list[StoredFile]:
        """List the files of a folder and of the folders inside it.

        Args:
            folder: The folder's path from the store's root.

        Returns:
            Each file with its path from the store's root.

        Raises:
            CloudStoreError: When no signed-in storage holds the folder, or the store refuses.
        """
        store, root = self._store_of(folder)
        listed = store.list_files(root.inside(folder))
        return [dataclasses.replace(stored, path=root.outside(stored.path)) for stored in listed]

    def list_folders(self, folder: str) -> list[str]:
        """List the names of the folders directly inside a folder.

        Args:
            folder: The folder's path from the store's root.

        Returns:
            The names of the folders.

        Raises:
            StoredFileMissingError: When the drive holds no such folder.
            CloudStoreRefusedError: When the drive denies this computer the folder.
            CloudStoreError: When no signed-in storage holds the folder, or the store fails.
        """
        store, root = self._store_of(folder)
        # rclone comes first, since its call ends after a set time, while the system may wait
        # without end for a drive that the laptop left at the office.
        try:
            names = store.list_folders(root.inside(folder))
        except StoredFileMissingError:
            check_reading(folder)
            raise
        check_reading(folder)
        return names

    def remove_file(self, path: str) -> None:
        """Remove a file.

        Args:
            path: The file's path from the store's root.

        Raises:
            CloudStoreError: When no signed-in storage holds the path, or the store refuses.
        """
        store, root = self._store_of(path)
        store.remove_file(root.inside(path))

    def make_folder(self, path: str) -> None:
        """Create a folder.

        Args:
            path: The folder's path from the store's root.

        Raises:
            CloudStoreError: When no signed-in storage holds the path, or the store refuses.
        """
        store, root = self._store_of(path)
        store.make_folder(root.inside(path))

    def make_folders(self, parent: str, names: Sequence[str]) -> None:
        """Create a parent folder with the named folders inside it.

        Args:
            parent: The parent's path from the store's root.
            names: The names of the folders inside the parent.

        Raises:
            CloudStoreError: When no signed-in storage holds the parent, or the store refuses.
        """
        store, root = self._store_of(parent)
        store.make_folders(root.inside(parent), names)

    def remove_folder(self, path: str) -> None:
        """Remove a folder with everything in it.

        Args:
            path: The folder's path from the store's root.

        Raises:
            CloudStoreError: When no signed-in storage holds the path, or the store refuses.
        """
        store, root = self._store_of(path)
        store.remove_folder(root.inside(path))

    def offered(self, folder: str) -> frozenset[HashKind]:
        """Name the hashes that the storage holding a folder computes.

        Args:
            folder: The folder's path from the store's root.

        Returns:
            The hashes that PACHA knows among those the storage computes.

        Raises:
            CloudStoreError: When no signed-in storage holds the folder, or the store refuses.
        """
        hashes, root = self._hashes_of(folder)
        return hashes.offered(root.inside(folder))

    def hashes_under(self, folder: str, kind: HashKind) -> dict[str, str]:
        """Give one hash of every file under a folder, at any depth.

        Args:
            folder: The folder's path from the store's root.
            kind: The hash.

        Returns:
            Each file's hash in lower-case hexadecimal, by its path from the store's root.

        Raises:
            CloudStoreError: When no signed-in storage holds the folder, or the store refuses.
        """
        hashes, root = self._hashes_of(folder)
        found = hashes.hashes_under(root.inside(folder), kind)
        return {root.outside(path): digest for path, digest in found.items()}

    def hash_of(self, path: str, kind: HashKind) -> str | None:
        """Give one hash of the file at a path.

        Args:
            path: The file's path from the store's root.
            kind: The hash.

        Returns:
            The hash in lower-case hexadecimal, or None when no file lies there.

        Raises:
            CloudStoreError: When no signed-in storage holds the path, or the store refuses.
        """
        hashes, root = self._hashes_of(path)
        return hashes.hash_of(root.inside(path), kind)

    def item_limit(self) -> int | None:
        """Give no limit on the store's items, since only a network drive reaches the store yet.

        A drive holds any number of items, and only a Google shared drive limits them (D-890).
        Task S2-STORE-ITEMS gives a shared drive its limit.
        """
        return None

    def room(self, folder: str) -> Room:
        """Read the room of the drive that holds a folder, which rclone names from the drive's root.

        Args:
            folder: The organisation's folder, such as «Z:/Proyectos/PACHA · Bosque».

        Returns:
            The free bytes and the size, each None when the storage omits it.

        Raises:
            CloudStoreError: When no signed-in storage holds the folder, or rclone fails.
        """
        room, root = self._room_of(folder)
        return room.room(root.inside(folder))

    def items(self, folder: str) -> int:
        """Count the files under a folder, at any depth, which rclone names from its drive's root.

        Args:
            folder: The organisation's folder, such as «Z:/Proyectos/PACHA · Bosque».

        Returns:
            The count.

        Raises:
            CloudStoreError: When no signed-in storage holds the folder, or rclone fails.
        """
        room, root = self._room_of(folder)
        return room.items(root.inside(folder))

    def list_whole(self, folder: str) -> WholeList:
        """List every file under a folder, with its time, through the storage that holds it.

        A network drive keeps no list of changes, so the listing has no mark. Google Drive and
        OneDrive give theirs once issue #1024 sends their paths here (``store_changes``).

        Args:
            folder: The folder's path from the store's root.

        Returns:
            The files, each by its path inside the folder.

        Raises:
            CloudStoreError: When no signed-in storage holds the folder, or the store refuses.
        """
        control, root = self._reach(folder)
        return RcloneChanges(control, root.remote).list_whole(root.inside(folder))

    def list_folder(self, folder: str) -> FolderItems:
        """List every file under a folder, with its time, through the storage that holds it.

        Args:
            folder: The folder's path from the store's root.

        Returns:
            The files, each by its path inside the folder.

        Raises:
            CloudStoreError: When no signed-in storage holds the folder, or the store refuses.
        """
        control, root = self._reach(folder)
        return RcloneChanges(control, root.remote).list_folder(root.inside(folder))

    def identifier_of(self, folder: str) -> StoreItemId:
        """Give the identifier by which the listing names the folder, through its storage.

        Args:
            folder: The folder's path from the store's root.

        Returns:
            The empty path, since a network drive names each item by its path.

        Raises:
            CloudStoreError: When no signed-in storage holds the folder.
        """
        control, root = self._reach(folder)
        return RcloneChanges(control, root.remote).identifier_of(root.inside(folder))

    def changes_since(self, folder: str, mark: ListingMark) -> ChangeList:
        """Refuse the mark, since a network drive keeps no list of changes.

        Args:
            folder: The folder's path from the store's root.
            mark: The mark of the last listing.

        Raises:
            ListingMarkRefusedError: For a folder on a network drive, which is listed whole.
            CloudStoreError: When no signed-in storage holds the folder.
        """
        control, root = self._reach(folder)
        return RcloneChanges(control, root.remote).changes_since(root.inside(folder), mark)

    def rclone_name(self, path: str) -> tuple[RcloneControl, str]:
        """Give the running rclone and rclone's own name of a path of the store.

        Media's adapters call rclone themselves, because a backup place lies outside the store
        (D-1050), so they reach the organisation's folders by rclone's names. A path inside a
        network drive lies in rclone's local backend, under the root of its drive, so
        «mnt/office/PACHA · Bosque» becomes «/mnt/office/PACHA · Bosque», and
        «Z:/PACHA · Bosque» stays «Z:/PACHA · Bosque».

        Args:
            path: The path from the store's root.

        Returns:
            The control of the rclone that runs with the core, and rclone's name of the path.

        Raises:
            CloudStoreError: When no rclone runs, or no signed-in storage holds the path.
        """
        control, root = self._reach(path)
        # A root's name ends in a slash, «/» or «Z:/», and rclone joins it to a path from the
        # root without a second slash.
        return control, f"{root.remote}{root.inside(path)}"

    def _store_of(self, path: str) -> tuple[CloudStore, DriveRoot]:
        control, root = self._reach(path)
        return RcloneStore(control, root.remote), root

    def _hashes_of(self, path: str) -> tuple[ProviderHashes, DriveRoot]:
        control, root = self._reach(path)
        return RcloneHashes(control, root.remote), root

    def _room_of(self, path: str) -> tuple[StoreRoom, DriveRoot]:
        control, root = self._reach(path)
        return RcloneRoom(control, root.remote), root

    def _reach(self, path: str) -> tuple[RcloneControl, DriveRoot]:
        """Give the running rclone and the root of the drive that holds a path.

        Raises:
            CloudStoreError: When no rclone runs, or no drive of this computer holds the path.
        """
        if self._control is None:
            message = f"PACHA runs no rclone on this computer, so it cannot reach {path!r}"
            raise CloudStoreError(message)
        root = drive_root_of(path, self._drives.drives())
        if root is None:
            message = f"no storage is signed in on this computer, so PACHA cannot reach {path!r}"
            raise CloudStoreError(message)
        return self._control, root
