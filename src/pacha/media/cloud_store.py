"""The cloud store's media folders, reached through rclone's remote control (D-1050).

The organisation's storage holds a shared folder and a coordinators' folder (D-354). Each folder
keeps the media files in its folder «media», one file per medium, named by the medium's
identifier, as a backup place does. The shared folder holds every file without GPS and the
members' copy of a photo with GPS; the coordinators' folder holds that photo's original. A
computer reaches the coordinators' folder only while a coordinator uses it, so the adapter takes
the folders that this computer reaches.

Media may not import Synchronisation's adapter (C14 of D-1066), so the remote control enters
through the protocol RemoteControl, which that adapter's RcloneControl serves.
"""

import hashlib
from collections.abc import Mapping
from pathlib import Path
from types import MappingProxyType
from typing import Final

from pydantic import BaseModel, ConfigDict

from pacha.media.backup_destination import MEDIA_FOLDER, RemoteControl
from pacha.media.card_files import CardFile
from pacha.media.domain import CardMedium
from pacha.shared_kernel.enumerations import FolderKind
from pacha.shared_kernel.identifiers import MediaId
from pacha.shared_kernel.paths import joined

# A coordinator's computer reads an original with GPS first; a member's computer reaches only
# the shared folder, which holds the copy without GPS (D-354, D-881).
_FETCH_ORDER: Final = (FolderKind.COORDINATORS_FOLDER, FolderKind.SHARED_FOLDER)


class _Free(BaseModel):
    model_config = ConfigDict(strict=True, frozen=True, extra="ignore")

    free: int


class _Stat(BaseModel):
    model_config = ConfigDict(strict=True, frozen=True, extra="ignore")

    item: dict[str, object] | None


class _HashSum(BaseModel):
    model_config = ConfigDict(strict=True, frozen=True, extra="ignore")

    hashsum: list[str]


class RcloneCloudStore:
    """Copies, checks and downloads media files in the folders of the cloud store."""

    def __init__(self, control: RemoteControl, folders: Mapping[FolderKind, str]) -> None:
        """Point the store at a daemon and at the folders that this computer reaches.

        Args:
            control: The remote control of a running rclone daemon.
            folders: rclone's name of each folder this computer reaches, such as
                «drive:PACHA/compartida»; the shared folder is required.

        Raises:
            ValueError: When the folders lack the shared folder.
        """
        if FolderKind.SHARED_FOLDER not in folders:
            message = "the cloud store needs the shared folder, which every member reaches"
            raise ValueError(message)
        self._control = control
        self._folders = MappingProxyType(dict(folders))

    def copy_file(self, file: CardFile, card_folder: str, folder: FolderKind) -> bool:
        """Copy a file of a card folder into a folder of the cloud store, then check the copy.

        Args:
            file: The file, as the card folder's reading gave it.
            card_folder: The card folder on this computer.
            folder: The folder that takes the copy.

        Returns:
            True when the copy has the file's fingerprint (D-584).

        Raises:
            OSError: When the card folder cannot be read.
        """
        content = joined(Path(card_folder), file.file).read_bytes()
        medium = CardMedium.id_of(file.fingerprint)
        return self.restore_file(medium, content, folder)

    def free_space(self) -> int:
        """Give the bytes free in the shared folder's account.

        Returns:
            The free bytes that the provider reports.
        """
        answer = self._control.call(
            "operations/about", {"fs": self._root(FolderKind.SHARED_FOLDER)}
        )
        return _Free.model_validate(answer).free

    def restore_file(self, medium: MediaId, content: bytes, folder: FolderKind) -> bool:
        """Write a medium's file into a folder of the cloud store, then check it there.

        Args:
            medium: The medium, whose identifier names the file.
            content: The file's bytes.
            folder: The folder that takes the file.

        Returns:
            True when the file in the cloud store has the content's SHA-256 (D-584), and False
            when the folder holds no file of the medium after the write.

        Raises:
            ConnectionError: When rclone or the provider behind it does not answer or refuses
                the file, as a full store does, so the file waits for the next run.
        """
        root = self._root(folder)
        try:
            self._control.upload(root, MEDIA_FOLDER, str(medium), content)
            found = self.hash_of(medium, folder)
        except FileNotFoundError:
            return False
        # The remote control raises Synchronisation's errors, which Media may not import (C14 of
        # D-1066). Each one means that rclone or the provider did not take the file, so the port's
        # own error carries it to the caller, which writes no record for the file.
        # pylint: disable-next=broad-exception-caught  # Raised again as the port's error.
        except Exception as error:
            message = f"the cloud store did not take the file of the medium {medium}"
            raise ConnectionError(message) from error
        return found == hashlib.sha256(content).hexdigest()

    def hash_of(self, medium: MediaId, folder: FolderKind) -> str:
        """Give the SHA-256 of a medium's file in a folder of the cloud store.

        A provider that computes no SHA-256, such as OneDrive, gives an empty hash, so the file is
        read back and hashed here.

        Args:
            medium: The medium.
            folder: The folder that holds the file.

        Returns:
            The SHA-256 in lower-case hexadecimal.

        Raises:
            FileNotFoundError: When the folder holds no file of the medium.
        """
        root = self._root(folder)
        if not self._holds(root, medium):
            message = f"the cloud store's {folder} holds no file of the medium {medium}"
            raise FileNotFoundError(message)
        params = {"fs": f"{_slashed(root)}{MEDIA_FOLDER}/{medium}", "hashType": "sha256"}
        answer = _HashSum.model_validate(self._control.call("operations/hashsum", params))
        found = answer.hashsum[0].split()[0] if answer.hashsum else ""
        if found:
            return found
        return hashlib.sha256(self._control.download(root, f"{MEDIA_FOLDER}/{medium}")).hexdigest()

    def reachable(self) -> bool:
        """Tell whether the shared folder lists, which every member reaches.

        Returns:
            True when the cloud store answers.

        Raises:
            Exception: The remote control's own error, when the daemon no longer answers.
        """
        try:
            self._control.call(
                "operations/list", {"fs": self._root(FolderKind.SHARED_FOLDER), "remote": ""}
            )
        # The remote control raises Synchronisation's errors, which Media may not import (C14 of
        # D-1066), so the store asks the daemon whether it still answers instead.
        # pylint: disable-next=broad-exception-caught  # A silent daemon raises again below.
        except Exception:  # noqa: BLE001  # A silent daemon raises again below.
            self._control.call("core/version", {})
            return False
        return True

    def fetch(self, medium: MediaId) -> bytes:
        """Download a medium's file from the first folder that holds it.

        Args:
            medium: The medium.

        Returns:
            The file's bytes.

        Raises:
            FileNotFoundError: When no folder that this computer reaches holds the file.
            ConnectionError: When rclone or the provider behind it does not answer (UC-01 E9).
        """
        try:
            content = self._first_copy(medium)
        # The remote control raises Synchronisation's errors, which Media may not import (C14 of
        # D-1066). Each one means that rclone or the provider did not answer, so the port's own
        # error carries it to the download, which then waits for the next run.
        # pylint: disable-next=broad-exception-caught  # Raised again as the port's error.
        except Exception as error:
            message = f"the cloud store did not answer for the medium {medium}"
            raise ConnectionError(message) from error
        if content is None:
            message = f"no folder of the cloud store that this computer reaches holds {medium}"
            raise FileNotFoundError(message)
        return content

    def _first_copy(self, medium: MediaId) -> bytes | None:
        """Download a medium's file from the first folder that holds it, or give None."""
        for folder in _FETCH_ORDER:
            root = self._folders.get(folder)
            if root is not None and self._holds(root, medium):
                return self._control.download(root, f"{MEDIA_FOLDER}/{medium}")
        return None

    def _root(self, folder: FolderKind) -> str:
        found = self._folders.get(folder)
        if found is None:
            message = f"this computer does not reach the cloud store's {folder}"
            raise PermissionError(message)
        return found

    def _holds(self, root: str, medium: MediaId) -> bool:
        params = {"fs": root, "remote": f"{MEDIA_FOLDER}/{medium}"}
        return _Stat.model_validate(self._control.call("operations/stat", params)).item is not None


def _slashed(root: str) -> str:
    """Give a root ready for a path: «remote:» stays as it is, and a folder gains a slash."""
    return root if root.endswith((":", "/")) else f"{root}/"
