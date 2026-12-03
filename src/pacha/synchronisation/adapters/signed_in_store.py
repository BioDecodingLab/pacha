"""The running core's one cloud store, which picks rclone's remote for each call (D-263, D-583).

The founding, the exchange and every later part reach the store through this one object, so the
files that a founding writes are the ones that the exchange lists. The same object gives the
hashes of the storage that holds a path, which the upload of media checks (D-584), and rclone's
name of a path, through which Media's cloud store and backup places call rclone. A person signs
in and founds while the core runs (UC-46 main.1, UC-44 main.1), so the store reads which remote
serves a path at each call, as ``FoundedExchange`` reads this computer at each run.
"""

from collections.abc import Sequence
from typing import Final

from pacha.synchronisation.adapters.network_drives import store_path
from pacha.synchronisation.adapters.provider_hashes import RcloneHashes
from pacha.synchronisation.adapters.rclone import RcloneControl, RcloneStore
from pacha.synchronisation.ports import (
    CloudStore,
    CloudStoreError,
    HashKind,
    NetworkDrives,
    ProviderHashes,
    StoredFile,
)

LOCAL_ROOT: Final = "/"
"""rclone's name for the root of the file system, where its local backend serves every drive."""


class SignedInStore(CloudStore, ProviderHashes):
    """Sends each call to the remote of the storage that holds its path.

    A network drive needs no sign-in, because the computer reaches it with the office's network
    account (D-812), so a path inside a drive goes to rclone's local backend. Every other path
    belongs to a web storage, whose remote the person's sign-in configures; task S19 builds that
    sign-in. Until then such a call raises CloudStoreError, so an act writes nothing outside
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
        self._store_of(path).write_file(path, content)

    def read_file(self, path: str) -> bytes:
        """Read a whole file.

        Args:
            path: The file's path from the store's root.

        Returns:
            The file's bytes.

        Raises:
            CloudStoreError: When no signed-in storage holds the path, or the store refuses.
        """
        return self._store_of(path).read_file(path)

    def list_files(self, folder: str) -> list[StoredFile]:
        """List the files of a folder and of the folders inside it.

        Args:
            folder: The folder's path from the store's root.

        Returns:
            Each file with its path from the store's root.

        Raises:
            CloudStoreError: When no signed-in storage holds the folder, or the store refuses.
        """
        return self._store_of(folder).list_files(folder)

    def list_folders(self, folder: str) -> list[str]:
        """List the names of the folders directly inside a folder.

        Args:
            folder: The folder's path from the store's root.

        Returns:
            The names of the folders.

        Raises:
            CloudStoreError: When no signed-in storage holds the folder, or the store refuses.
        """
        return self._store_of(folder).list_folders(folder)

    def remove_file(self, path: str) -> None:
        """Remove a file.

        Args:
            path: The file's path from the store's root.

        Raises:
            CloudStoreError: When no signed-in storage holds the path, or the store refuses.
        """
        self._store_of(path).remove_file(path)

    def make_folder(self, path: str) -> None:
        """Create a folder.

        Args:
            path: The folder's path from the store's root.

        Raises:
            CloudStoreError: When no signed-in storage holds the path, or the store refuses.
        """
        self._store_of(path).make_folder(path)

    def make_folders(self, parent: str, names: Sequence[str]) -> None:
        """Create a parent folder with the named folders inside it.

        Args:
            parent: The parent's path from the store's root.
            names: The names of the folders inside the parent.

        Raises:
            CloudStoreError: When no signed-in storage holds the parent, or the store refuses.
        """
        self._store_of(parent).make_folders(parent, names)

    def remove_folder(self, path: str) -> None:
        """Remove a folder with everything in it.

        Args:
            path: The folder's path from the store's root.

        Raises:
            CloudStoreError: When no signed-in storage holds the path, or the store refuses.
        """
        self._store_of(path).remove_folder(path)

    def offered(self, folder: str) -> frozenset[HashKind]:
        """Name the hashes that the storage holding a folder computes.

        Args:
            folder: The folder's path from the store's root.

        Returns:
            The hashes that PACHA knows among those the storage computes.

        Raises:
            CloudStoreError: When no signed-in storage holds the folder, or the store refuses.
        """
        return self._hashes_of(folder).offered(folder)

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
        return self._hashes_of(folder).hashes_under(folder, kind)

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
        return self._hashes_of(path).hash_of(path, kind)

    def rclone_name(self, path: str) -> tuple[RcloneControl, str]:
        """Give the running rclone and rclone's own name of a path of the store.

        Media's adapters call rclone themselves, because a backup place lies outside the store
        (D-1050), so they reach the organisation's folders by rclone's names. A path inside a
        network drive lies in rclone's local backend, so «mnt/office/PACHA · Bosque» becomes
        «/mnt/office/PACHA · Bosque».

        Args:
            path: The path from the store's root.

        Returns:
            The control of the rclone that runs with the core, and rclone's name of the path.

        Raises:
            CloudStoreError: When no rclone runs, or no signed-in storage holds the path.
        """
        control, remote = self._remote_of(path)
        # The store gives a remote's root, «/» of the local backend or «name:» of a web storage,
        # and rclone joins such a root to a path without a slash between them.
        return control, f"{remote}{path}"

    def _store_of(self, path: str) -> CloudStore:
        return RcloneStore(*self._remote_of(path))

    def _hashes_of(self, path: str) -> ProviderHashes:
        return RcloneHashes(*self._remote_of(path))

    def _remote_of(self, path: str) -> tuple[RcloneControl, str]:
        """Give the running rclone and its remote that holds a path, or raise CloudStoreError."""
        if self._control is None:
            message = f"PACHA runs no rclone on this computer, so it cannot reach {path!r}"
            raise CloudStoreError(message)
        if any(_within(path, store_path(drive)) for drive in self._drives.drives()):
            return self._control, LOCAL_ROOT
        message = f"no storage is signed in on this computer, so PACHA cannot reach {path!r}"
        raise CloudStoreError(message)


def _within(path: str, folder: str) -> bool:
    # A drive mounted at the root of the file system holds every path.
    return not folder or path == folder or path.startswith(f"{folder}/")
