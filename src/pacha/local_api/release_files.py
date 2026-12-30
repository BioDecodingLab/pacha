"""The folder of releases in the organisation's cloud folder, read through the signed-in store.

The folder «releases» lies at the top of the organisation's shared folder, beside «models» and
«media», so every member's computer reads it (D-1074). The folder holds each installer beside its
version record, with no subfolder. The planner chose the place under D-1114, and the project
lead may reopen it. The adapter lives beside the local API, since it joins a port of the Desktop
shell to the store of Synchronisation and membership, and no module imports another (D-1038).
Any member may drop a file into the folder, so the reader of the records trusts only those that
the release key signed (C50 of D-1075); the adapter only carries bytes.
"""

import logging
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager
from pathlib import Path
from typing import Final, Protocol

from pacha.desktop_shell.domain import LARGEST_RECORD
from pacha.desktop_shell.errors import ReleaseFolderUnreachableError
from pacha.desktop_shell.ports import ReleaseFilesPort
from pacha.local_api.no_store_signed_in import NoStoreSignedIn
from pacha.shared_kernel.identifiers import StorageAccountId
from pacha.synchronisation.domain import SHARED_FOLDER
from pacha.synchronisation.folder_paths import FolderPaths
from pacha.synchronisation.ports import CloudStoreError, StoredFile, StoredFileMissingError

_LOG: Final = logging.getLogger(__name__)

RELEASES_FOLDER: Final = "releases"
"""The folder of the organisation's shared folder that holds the versions of PACHA (D-1074)."""

RECORD_ENDING: Final = ".version-record.json"
"""The end of the name of each version record, as the release job writes it (D-1097)."""


class ReleaseStore(Protocol):
    """The three reads of the cloud store that the folder of releases takes (C12 of D-1066)."""

    def list_files(self, folder: str) -> list[StoredFile]:
        """Give every file under a folder, at any depth; a missing folder has none.

        Raises:
            CloudStoreError: When the store does not answer.
        """

    def read_file(self, path: str) -> bytes:
        """Give the bytes of the file at a path.

        Raises:
            StoredFileMissingError: When no file lies at the path.
            CloudStoreError: When the store does not answer.
        """

    def reading_in_chunks(self, path: str) -> AbstractContextManager[Iterator[bytes]]:
        """Read a file chunk by chunk, so that a large one never fills memory.

        Raises:
            CloudStoreError: When no file lies at the path, or the store does not answer.
        """


class StoreReleaseFiles(ReleaseFilesPort):
    """Serves the files of the folder of releases over the cloud store of the sign-in.

    Before this computer keeps the organisation's folder, every call raises
    ReleaseFolderUnreachableError, as for a store that does not answer: no folder is in reach.
    """

    def __init__(self, store: ReleaseStore, organisation: Callable[[], FolderPaths | None]) -> None:
        """Read the folder through a store, below the organisation's shared folder.

        Args:
            store: The cloud store that the core reads every file through.
            organisation: Tells where this computer reaches the organisation's folders, or None
                before it founded or joined. The copy calls it on a thread of its own, so it must
                serve any thread.
        """
        self._store = store
        self._organisation = organisation

    def version_records(self, account: StorageAccountId | None) -> list[bytes]:
        """Read every version record that lies directly in the folder of releases.

        The account picks no folder of its own yet, so every call reads the folder that this
        computer keeps. A joining computer keeps it once its sign-up wrote the person file, so
        a call before the sign-up finds none (UC-44 E1). A later task looks for the folder of
        the account among those that a web storage shares with it (D-1114).

        Args:
            account: The storage account whose folder to read, or None for the organisation's.

        Returns:
            The bytes of each file that carries a record's name and is no larger than one.

        Raises:
            ReleaseFolderUnreachableError: When this computer keeps no organisation's folder, or
                the cloud store does not answer.
        """
        del account  # One kept folder serves both reads, as the method's docstring says.
        folder = self._releases_folder()
        try:
            records = []
            for stored in self._store.list_files(folder):
                content = self._record_at(folder, stored)
                if content is not None:
                    records.append(content)
        except CloudStoreError as error:
            message = f"the cloud store did not give the version records of {folder}"
            raise ReleaseFolderUnreachableError(message) from error
        return records

    def copy_package(self, package: str, destination: Path, report: Callable[[int], bool]) -> bool:
        """Copy a package from the folder, chunk by chunk, until it ends or ``report`` says stop.

        Args:
            package: The file's name in the folder, one name without a path.
            destination: The local file to write; it holds nothing yet.
            report: Called with the bytes copied so far after each chunk; False stops the copy.

        Returns:
            True when the whole package arrived; False when ``report`` stopped the copy.

        Raises:
            ReleaseFolderUnreachableError: When this computer keeps no organisation's folder, or
                the cloud store does not give the whole file.
        """
        path = f"{self._releases_folder()}/{package}"
        copied = 0
        try:
            with self._store.reading_in_chunks(path) as chunks, destination.open("wb") as copy:
                for chunk in chunks:
                    copy.write(chunk)
                    copied += len(chunk)
                    if not report(copied):
                        return False
        except CloudStoreError as error:
            message = f"the cloud store did not give the package {package}"
            raise ReleaseFolderUnreachableError(message) from error
        return True

    def _releases_folder(self) -> str:
        organisation = self._organisation()
        releases = None
        if organisation is not None:
            releases = organisation.path_of(f"{SHARED_FOLDER}/{RELEASES_FOLDER}")
        if releases is None:
            message = "this computer keeps no organisation's folder, so no release is in reach"
            raise ReleaseFolderUnreachableError(message)
        return releases

    def _record_at(self, folder: str, stored: StoredFile) -> bytes | None:
        name = stored.path.removeprefix(f"{folder}/")
        # The folder holds no subfolder, and the installers sit beside their records.
        if "/" in name or not name.endswith(RECORD_ENDING):
            return None
        if stored.size > LARGEST_RECORD:
            # A member may drop a large file under a record's name, which a read would hold
            # whole in memory, only for the reader to refuse it.
            _LOG.warning("a file of the folder of releases is too large to be a record: %s", name)
            return None
        try:
            return self._store.read_file(stored.path)
        except StoredFileMissingError:
            # A coordinator may replace a release between the listing and the read, and the
            # other records still offer their versions.
            return None


NO_RELEASE_FOLDER: Final = StoreReleaseFiles(NoStoreSignedIn(), lambda: None)
"""The folder of releases of a core composed without a store, which no call reaches."""
