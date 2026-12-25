"""Where this computer reaches the organisation's folders: one whole folder, or each lone one.

The whole folder is «PACHA · name», with «shared», «coordinators» and «third» inside. Google Drive
and OneDrive may also share one of these three with a person without the folder around it, a lone
folder. For example, a member receives «shared» alone (UC-46 main.1). A storage names a lone folder
by its identifier, so the path of one tells neither the folder's name nor the path of another.

Every other part of PACHA works with the names alone, and ``NamedFolderStore`` turns a name into a
path here (D-581, the arbiter's ruling of 23 December 2026 under D-1114).
"""

from dataclasses import dataclass

from pacha.synchronisation.domain import (
    COORDINATORS_FOLDER,
    ORGANISATION_FOLDER,
    SHARED_FOLDER,
    THIRD_FOLDER,
)


@dataclass(frozen=True, slots=True)
class WholeFolder:
    """The folder «PACHA · name», which holds the organisation's other folders.

    Attributes:
        path: The path from the store's root, such as «Z:/PACHA · Bosque».
    """

    path: str

    def path_of(self, name: str) -> str:
        """Join this folder's path to a name inside the folder.

        Args:
            name: The name, such as «shared/records»; empty for this folder.

        Returns:
            The path from the store's root.
        """
        return self.path if name == ORGANISATION_FOLDER else f"{self.path}/{name}"

    def name_of(self, path: str) -> str:
        """Take this folder's path off a path that the storage gives.

        Args:
            path: The path from the store's root of something inside this folder.

        Returns:
            The name inside this folder.
        """
        return path.removeprefix(f"{self.path}/")

    @property
    def path_in_storage(self) -> str:
        """The path that stands for the organisation in a question about its storage."""
        return self.path


@dataclass(frozen=True, slots=True)
class LoneFolders:
    """The organisation's folders that a storage shares one by one.

    Every member reads the shared folder, so its path is always known. The other two stay None
    until this computer finds the folder that the storage shares with its person.

    Attributes:
        shared: The path of «shared» from the store's root, such as «pacha-drive-…/1AbC».
        coordinators: The path of «coordinators», or None.
        third: The path of «third», or None.
    """

    shared: str
    coordinators: str | None = None
    third: str | None = None

    def path_of(self, name: str) -> str | None:
        """Join the path of the folder that a name starts with to the rest of the name.

        Args:
            name: The name, such as «shared/records».

        Returns:
            The path from the store's root. None for the folder «PACHA · name» itself, which this
            computer does not reach, and for a folder whose path it does not know.
        """
        first, separator, rest = name.partition("/")
        path = self._known().get(first)
        return None if path is None else f"{path}{separator}{rest}"

    def name_of(self, path: str) -> str:
        """Give the name of something that the storage lists inside one of these folders.

        Args:
            path: The path from the store's root.

        Returns:
            The name, such as «shared/records», or the path itself when none of the folders
            holds it.
        """
        for name, folder in self._known().items():
            if path.startswith(f"{folder}/"):
                return f"{name}{path.removeprefix(folder)}"
        return path

    @property
    def path_in_storage(self) -> str:
        """The path that stands for the organisation in a question about its storage.

        One storage holds the three folders, so the shared folder answers for all of them.
        """
        return self.shared

    def _known(self) -> dict[str, str]:
        paths = {
            SHARED_FOLDER: self.shared,
            COORDINATORS_FOLDER: self.coordinators,
            THIRD_FOLDER: self.third,
        }
        return {name: path for name, path in paths.items() if path is not None}


type FolderPaths = WholeFolder | LoneFolders
"""Where this computer reaches the organisation's folders."""


def paths_through(shared_folder: str) -> FolderPaths:
    """Tell where a computer reaches the organisation that it joins through a shared folder.

    Only a folder inside «PACHA · name» has a path that ends in the name «shared», since the path
    of a lone folder ends in the storage's identifier.

    Args:
        shared_folder: The path of the shared folder from the store's root.

    Returns:
        The whole folder around it, or the shared folder alone.
    """
    whole, _, name = shared_folder.rpartition("/")
    return WholeFolder(whole) if whole and name == SHARED_FOLDER else LoneFolders(shared_folder)
