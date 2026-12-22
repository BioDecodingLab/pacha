"""The cloud store of a computer that reaches no store, which ``Core.open`` composes by default.

Tests that compose the core without a store get this stand-in. The running core reaches its
store through ``SignedInStore`` instead (D-263). The class keeps a file of its own so that
``core.py`` stays under Pylint's limit of 1,000 lines without a silenced check.
"""

from collections.abc import Sequence
from typing import NoReturn

from pacha.synchronisation.ports import CloudStoreError, StoredFile


def _no_store(path: str) -> NoReturn:
    message = f"no storage is signed in on this computer, so PACHA cannot reach {path!r}"
    raise CloudStoreError(message)


class NoStoreSignedIn:
    """The cloud store of a core composed without any store, as a test of the services is.

    Every call finds no store and raises CloudStoreError, as a store that does not answer does,
    so an act writes nothing outside PACHA's files (D-591).
    """

    def write_file(self, path: str, content: bytes) -> None:
        """Refuse to write a file, since no store is reached.

        Args:
            path: The file's path from the store's root.
            content: The file's bytes.

        Raises:
            CloudStoreError: Always.
        """
        del content  # No store keeps the bytes.
        _no_store(path)

    def read_file(self, path: str) -> bytes:
        """Refuse to read a file, since no store is reached.

        Args:
            path: The file's path from the store's root.

        Raises:
            CloudStoreError: Always.
        """
        _no_store(path)

    def reading_in_chunks(self, path: str) -> NoReturn:
        """Refuse to read a file in chunks, since no store is reached.

        Args:
            path: The file's path from the store's root.

        Raises:
            CloudStoreError: Always.
        """
        _no_store(path)

    def list_files(self, folder: str) -> list[StoredFile]:
        """Refuse to list a folder, since no store is reached.

        Args:
            folder: The folder's path from the store's root.

        Raises:
            CloudStoreError: Always.
        """
        _no_store(folder)

    def list_folders(self, folder: str) -> list[str]:
        """Refuse to list the folders inside a folder, since no store is reached.

        Args:
            folder: The folder's path from the store's root.

        Raises:
            CloudStoreError: Always.
        """
        _no_store(folder)

    def remove_file(self, path: str) -> None:
        """Refuse to remove a file, since no store is reached.

        Args:
            path: The file's path from the store's root.

        Raises:
            CloudStoreError: Always.
        """
        _no_store(path)

    def make_folder(self, path: str) -> None:
        """Refuse to create a folder, since no store is reached.

        Args:
            path: The folder's path from the store's root.

        Raises:
            CloudStoreError: Always.
        """
        _no_store(path)

    def make_folders(self, parent: str, names: Sequence[str]) -> None:
        """Refuse to create folders under a parent, since no store is reached.

        Args:
            parent: The parent's path from the store's root.
            names: The names of the folders.

        Raises:
            CloudStoreError: Always.
        """
        del names  # No store creates the folders.
        _no_store(parent)

    def remove_folder(self, path: str) -> None:
        """Refuse to remove a folder, since no store is reached.

        Args:
            path: The folder's path from the store's root.

        Raises:
            CloudStoreError: Always.
        """
        _no_store(path)
