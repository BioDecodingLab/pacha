"""The plain files of the coordinators' folder, which only coordinators read (D-354).

Some of a module's data is no record, because it must change or leave the folder at once: a
partition lock's last mark (D-904) and the client app of the Epicollect5 project (D-677). The
cloud store keeps such data as plain files in the coordinators' folder, beside the shared folder
in the organisation's folder (D-779). ``CoordinatorFiles`` serves the Field register's port
``FolderFiles`` without importing the register, since modules meet only through the core's
composition (D-1057).
"""

from pacha.synchronisation.domain import COORDINATORS_FOLDER, SHARED_FOLDER
from pacha.synchronisation.exchange_parts import FolderPlan
from pacha.synchronisation.ports import CloudStore, CloudStoreError, StoredFileMissingError


class CoordinatorFilesUnreachableError(CloudStoreError, ConnectionError):
    """The store does not reach the coordinators' folder, or this computer exchanges none.

    The error is a CloudStoreError, so the local API answers 503, and a ConnectionError, which a
    module that may not import Synchronisation catches (C14 of D-1066).
    """


def coordinators_folder_path(folders: FolderPlan) -> str | None:
    """Give the path of the coordinators' folder of this computer's organisation.

    Args:
        folders: The folders of this computer.

    Returns:
        The path, beside the shared folder that this computer writes (D-779); None when this
        computer exchanges no folder of an organisation.
    """
    for folder in folders.written():
        parent, _, name = folder.folder.rpartition("/")
        if name in {SHARED_FOLDER, COORDINATORS_FOLDER}:
            above = f"{parent}/" if parent else ""
            return f"{above}{COORDINATORS_FOLDER}"
    return None


class CoordinatorFiles:
    """Reads, writes and removes plain files of the coordinators' folder by their names."""

    def __init__(self, cloud: CloudStore, folders: FolderPlan) -> None:
        """Keep the cloud store and the folders that this computer exchanges.

        Args:
            cloud: The organisation's cloud store, through rclone (D-263).
            folders: The folders of this computer, from which the coordinators' folder follows.
        """
        self._cloud = cloud
        self._folders = folders

    def read(self, name: str) -> bytes | None:
        """Give a file's bytes.

        Args:
            name: The file's name inside the coordinators' folder.

        Returns:
            The bytes, or None when the folder holds no such file.

        Raises:
            CoordinatorFilesUnreachableError: When the store does not answer or refuses.
        """
        path = self._path_of(name)
        try:
            return self._cloud.read_file(path)
        except StoredFileMissingError:
            return None
        except CloudStoreError as error:
            raise CoordinatorFilesUnreachableError(str(error)) from error

    def write(self, name: str, content: bytes) -> None:
        """Put a whole file in the folder, in place of any file of that name.

        Args:
            name: The file's name inside the coordinators' folder.
            content: The file's bytes.

        Raises:
            CoordinatorFilesUnreachableError: When the store does not keep the file.
        """
        path = self._path_of(name)
        try:
            self._cloud.write_file(path, content)
        except CloudStoreError as error:
            raise CoordinatorFilesUnreachableError(str(error)) from error

    def remove(self, name: str) -> None:
        """Remove a file; a file that the folder lacks stays absent.

        Args:
            name: The file's name inside the coordinators' folder.

        Raises:
            CoordinatorFilesUnreachableError: When the store does not answer.
        """
        path = self._path_of(name)
        try:
            self._cloud.remove_file(path)
        except StoredFileMissingError:
            return
        except CloudStoreError as error:
            raise CoordinatorFilesUnreachableError(str(error)) from error

    def _path_of(self, name: str) -> str:
        folder = coordinators_folder_path(self._folders)
        if folder is None:
            message = "this computer exchanges no folder of an organisation"
            raise CoordinatorFilesUnreachableError(message)
        return f"{folder}/{name}"
