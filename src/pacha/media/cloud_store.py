"""The cloud store's media folders, reached through rclone's remote control (D-1050).

The organisation's storage holds a shared folder and a coordinators' folder (D-354). Each folder
keeps the media files in its folder «media». A card's file lies there at the path that its import
recorded, ``media/<card folder>/<path in the card>``, where Synchronisation's upload puts it
(D-227). A photo that an expert brought comes from no card, so its medium's identifier names its
file. The shared folder holds every file without GPS and the members' copy of a photo with GPS;
the coordinators' folder holds that photo's original. A computer reaches the coordinators' folder
only while a coordinator uses it, so the adapter takes the folders that this computer reaches.

Media may not import Synchronisation's adapter (C14 of D-1066), so the remote control enters
through the protocol RemoteControl, which that adapter's RcloneControl serves.
"""

import hashlib
from collections.abc import Mapping
from pathlib import Path, PurePosixPath
from types import MappingProxyType
from typing import Final

from pydantic import BaseModel, ConfigDict, Field

from pacha.media.backup_destination import MEDIA_FOLDER, RemoteControl
from pacha.media.card_files import CardFile
from pacha.media.domain import CardMedium
from pacha.media.store_paths import MediumPaths
from pacha.media.store_ports import StoredFile
from pacha.shared_kernel.enumerations import FolderKind
from pacha.shared_kernel.identifiers import MediaId
from pacha.shared_kernel.paths import inside, joined

# A coordinator's computer reads an original with GPS first; a member's computer reaches only
# the shared folder, which holds the copy without GPS (D-354, D-881).
_FETCH_ORDER: Final = (FolderKind.COORDINATORS_FOLDER, FolderKind.SHARED_FOLDER)

_SHA256_LENGTH: Final = 64
"""How many characters rclone gives the hash at the start of each line, before the file's name."""


class _Free(BaseModel):
    model_config = ConfigDict(strict=True, frozen=True, extra="ignore")

    free: int


class _Stat(BaseModel):
    model_config = ConfigDict(strict=True, frozen=True, extra="ignore")

    item: dict[str, object] | None


class _HashSum(BaseModel):
    model_config = ConfigDict(strict=True, frozen=True, extra="ignore")

    hashsum: list[str]


class _Entry(BaseModel):
    model_config = ConfigDict(strict=True, frozen=True, extra="ignore")

    path: str = Field(alias="Path")
    hashes: dict[str, str] = Field(alias="Hashes", default_factory=dict)


class _Entries(BaseModel):
    model_config = ConfigDict(strict=True, frozen=True, extra="ignore")

    items: list[_Entry] = Field(alias="list")


class RcloneCloudStore:
    """Copies, checks and downloads media files in the folders of the cloud store."""

    def __init__(
        self, control: RemoteControl, folders: Mapping[FolderKind, str], paths: MediumPaths
    ) -> None:
        """Point the store at a daemon and at the folders that this computer reaches.

        Args:
            control: The remote control of a running rclone daemon.
            folders: rclone's name of each folder this computer reaches, such as
                «drive:PACHA/compartida»; the shared folder is required.
            paths: Gives the path that the import of each card's medium recorded, and None for
                a photo that an expert brought. ``recorded_paths`` reads Media's own file, so
                over that lookup only the core's thread may call a method that takes a medium.
                ``listing``, ``sha256_of`` and ``delete_file`` name files alone and may run on a
                thread apart, as every method may over the fixed paths of
                ``CloudReach.cloud_for``.

        Raises:
            ValueError: When the folders lack the shared folder.
        """
        if FolderKind.SHARED_FOLDER not in folders:
            message = "the cloud store needs the shared folder, which every member reaches"
            raise ValueError(message)
        self._control = control
        self._folders = MappingProxyType(dict(folders))
        self._paths = paths

    def copy_file(
        self, file: CardFile, card_folder: str, path: PurePosixPath, folder: FolderKind
    ) -> bool:
        """Copy a file of a card folder into a folder of the cloud store, then check the copy.

        Args:
            file: The file, as the card folder's reading gave it.
            card_folder: The card folder on this computer.
            path: The path that the medium's record carries, under the media folder.
            folder: The folder that takes the copy.

        Returns:
            True when the copy has the file's fingerprint (D-584).

        Raises:
            OSError: When the card folder cannot be read.
        """
        content = joined(Path(card_folder), file.file).read_bytes()
        # The import may copy the file before it records the medium, so the lookup may not know
        # the medium yet, and the caller gives the path that the import chose.
        place = PurePosixPath(MEDIA_FOLDER) / path
        return self._write(CardMedium.id_of(file.fingerprint), place, content, folder)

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

        The file replaces the one at the medium's place, so a restore over a damaged file leaves
        one whole file there.

        Args:
            medium: The medium.
            content: The file's bytes.
            folder: The folder that takes the file.

        Returns:
            True when the file in the cloud store has the content's SHA-256 (D-584), and False
            when the folder holds no file of the medium after the write. A medium whose recorded
            path leaves the media folder has no place there, so nothing is written and one such
            photo never stops the restore of the others (UC-15 V5.4).

        Raises:
            ConnectionError: When rclone or the provider behind it does not answer or refuses
                the file, as a full store does, so the file waits for the next run.
        """
        try:
            place = self._place_of(medium)
        except FileNotFoundError:
            return False
        return self._write(medium, place, content, folder)

    def _write(
        self, medium: MediaId, place: PurePosixPath, content: bytes, folder: FolderKind
    ) -> bool:
        """Write a file at a place of a folder, and tell whether its SHA-256 there is right."""
        root = self._root(folder)
        try:
            self._control.upload(root, str(place.parent), place.name, content)
            found = self._hash_at(root, place)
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
            FileNotFoundError: When the folder holds no file of the medium, or the medium's
                recorded path leaves the media folder.
            ConnectionError: When rclone or the provider behind it does not answer or refuses.
        """
        root, place = self._root(folder), self._place_of(medium)
        try:
            return self._hash_at(root, place)
        except FileNotFoundError:
            raise
        # The remote control raises Synchronisation's errors, which Media may not import (C14 of
        # D-1066); each one leaves the file unread, so the port's own error carries it.
        # pylint: disable-next=broad-exception-caught  # Raised again as the port's error.
        except Exception as error:
            message = f"the cloud store did not give the SHA-256 of the medium {medium}"
            raise ConnectionError(message) from error

    def _hash_at(self, root: str, place: PurePosixPath) -> str:
        """Give the SHA-256 of the file at a place, reading it back when the provider gives none."""
        if not self._holds_path(root, str(place)):
            message = f"the cloud store holds no file at {_slashed(root)}{place}"
            raise FileNotFoundError(message)
        params = {"fs": f"{_slashed(root)}{place}", "hashType": "sha256"}
        answer = _HashSum.model_validate(self._control.call("operations/hashsum", params))
        # rclone fills the place of an absent hash with blanks before the file's name, so a name
        # must never read as a hash: an erased file would then stay in the store (UC-10 V7.2).
        found = answer.hashsum[0][:_SHA256_LENGTH].strip().lower() if answer.hashsum else ""
        if found:
            return found
        return hashlib.sha256(self._control.download(root, str(place))).hexdigest()

    def listing(self, folder: FolderKind) -> list[StoredFile]:
        """List every file under the media folder of one folder, with its SHA-256.

        A provider that computes no SHA-256, such as OneDrive, gives an empty hash, so the file is
        read back and hashed here.

        Args:
            folder: The folder to list.

        Returns:
            Each file in the order of its name.

        Raises:
            PermissionError: When this computer does not reach the folder.
            ConnectionError: When rclone or the provider behind it does not answer, fails to list
                a media folder that exists, or fails to read back a file that it gave no SHA-256.
        """
        root = self._root(folder)
        options = {"recurse": True, "filesOnly": True, "showHash": True, "hashTypes": ["sha256"]}
        params = {"fs": root, "remote": MEDIA_FOLDER, "opt": options}
        try:
            entries = _Entries.model_validate(self._control.call("operations/list", params))
        # The remote control raises Synchronisation's errors, which Media may not import (C14 of
        # D-1066). A folder without a media folder lists no file, but a listing that failed on a
        # media folder that exists, as a rate limit or a timeout of 390,000 files does, must not
        # read as an empty folder: the check would then mark every medium missing (QA-9). Only
        # the store's own answer that the media folder is absent gives no file.
        # pylint: disable-next=broad-exception-caught  # Raised again as the port's error.
        except Exception as error:
            if self._is_gone(root, MEDIA_FOLDER):
                return []
            message = f"the cloud store did not list the files of its {folder}"
            raise ConnectionError(message) from error
        try:
            stored = [self._stored(root, entry) for entry in entries.items]
        # The read-back of a file without a SHA-256 raises the remote control's errors too, and a
        # file that left between the listing and its read-back is gone. Either way the listing is
        # no whole picture of the store, so the check must change nothing (QA-9).
        # pylint: disable-next=broad-exception-caught  # Raised again as the port's error.
        except Exception as error:
            message = f"the cloud store did not give back the files of its {folder}"
            raise ConnectionError(message) from error
        return sorted(stored, key=lambda found: found.name)

    def sha256_of(self, folder: FolderKind, name: str) -> str | None:
        """Give the SHA-256 of one file under the media folder of a folder.

        Args:
            folder: The folder that holds the file.
            name: The file's name, as ``listing`` gives it.

        Returns:
            The SHA-256 in lower-case hexadecimal, read back as ``hash_of`` does when the provider
            gives none, or None when no file lies there.

        Raises:
            PermissionError: When this computer does not reach the folder.
            ConnectionError: When rclone or the provider behind it does not answer or refuses.
        """
        root = self._root(folder)
        try:
            return self._hash_at(root, PurePosixPath(MEDIA_FOLDER) / name)
        except FileNotFoundError:
            return None
        # The remote control raises Synchronisation's errors, which Media may not import (C14 of
        # D-1066); each one leaves the file unread, so the port's own error carries it.
        # pylint: disable-next=broad-exception-caught  # Raised again as the port's error.
        except Exception as error:
            message = f"the cloud store did not give the SHA-256 of the file {name}"
            raise ConnectionError(message) from error

    def delete_file(self, folder: FolderKind, name: str) -> None:
        """Delete one file under the media folder of a folder.

        Args:
            folder: The folder that holds the file.
            name: The file's name, as ``listing`` gave it.

        Raises:
            PermissionError: When this computer does not reach the folder.
            ConnectionError: When rclone or the provider behind it does not answer or refuses.
        """
        root = self._root(folder)
        params = {"fs": root, "remote": f"{MEDIA_FOLDER}/{name}"}
        try:
            self._control.call("operations/deletefile", params)
        # The remote control raises Synchronisation's errors, which Media may not import (C14 of
        # D-1066); each one means that the file stays, so the port's own error carries it. A file
        # that another coordinator's computer deleted first is gone, which is the aim.
        # pylint: disable-next=broad-exception-caught  # Raised again as the port's error.
        except Exception as error:
            if self._is_gone(root, f"{MEDIA_FOLDER}/{name}"):
                return
            message = f"the cloud store did not delete the file {name}"
            raise ConnectionError(message) from error

    def _stored(self, root: str, entry: _Entry) -> StoredFile:
        """Make a listed file's value, reading it back when the provider gave no SHA-256."""
        # rclone gives each path from the root of the folder, so the media folder leads it.
        name = entry.path.removeprefix(f"{MEDIA_FOLDER}/")
        found = entry.hashes.get("sha256", "")
        if not found:
            content = self._control.download(root, f"{MEDIA_FOLDER}/{name}")
            found = hashlib.sha256(content).hexdigest()
        return StoredFile(name, found.lower())

    def _is_gone(self, root: str, path: str) -> bool:
        """Tell whether the store answers that no file lies at a path."""
        try:
            return not self._holds_path(root, path)
        # A silent store raises here too, which means that the file may still lie there.
        # pylint: disable-next=broad-exception-caught  # A store that fails again keeps the file.
        except Exception:  # noqa: BLE001  # A store that fails again keeps the file.
            return False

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
            FileNotFoundError: When no folder that this computer reaches holds the file, or the
                medium's recorded path leaves the media folder.
            ConnectionError: When rclone or the provider behind it does not answer (UC-01 E9).
        """
        place = self._place_of(medium)
        try:
            content = self._first_copy(place)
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

    def fetch_from(self, medium: MediaId, folder: FolderKind) -> bytes:
        """Download a medium's file from one folder.

        Args:
            medium: The medium.
            folder: The folder that holds the file.

        Returns:
            The file's bytes.

        Raises:
            FileNotFoundError: When the folder holds no file of the medium, or the medium's
                recorded path leaves the media folder.
            ConnectionError: When rclone or the provider behind it does not answer or refuses.
        """
        root, place = self._root(folder), self._place_of(medium)
        try:
            content = (
                self._control.download(root, str(place))
                if self._holds_path(root, str(place))
                else None
            )
        # The remote control raises Synchronisation's errors, which Media may not import (C14 of
        # D-1066); each one leaves the file unread, so the port's own error carries it.
        # pylint: disable-next=broad-exception-caught  # Raised again as the port's error.
        except Exception as error:
            message = f"the cloud store did not answer for the medium {medium}"
            raise ConnectionError(message) from error
        if content is None:
            message = f"the folder holds no file of the medium {medium}"
            raise FileNotFoundError(message)
        return content

    def _first_copy(self, place: PurePosixPath) -> bytes | None:
        """Download the file at a place from the first folder that holds it, or give None."""
        for folder in _FETCH_ORDER:
            root = self._folders.get(folder)
            if root is not None and self._holds_path(root, str(place)):
                return self._control.download(root, str(place))
        return None

    def _place_of(self, medium: MediaId) -> PurePosixPath:
        """Give the place of a medium's file, such as ``media/ST22_R1/DCIM/IMG_0001.JPG``.

        The path of a card's medium arrives in a record of another computer, so a path that
        climbs out with «..» must never make a restore write over the organisation's record
        files. The media folder holds no file of such a medium.

        Raises:
            FileNotFoundError: When the recorded path is absolute or leaves the media folder.
        """
        recorded = self._paths(medium)
        path = PurePosixPath(str(medium)) if recorded is None else recorded
        try:
            return inside(PurePosixPath(MEDIA_FOLDER), path)
        except ValueError as error:
            message = f"the recorded path of the medium {medium} leaves the media folder"
            raise FileNotFoundError(message) from error

    def _root(self, folder: FolderKind) -> str:
        found = self._folders.get(folder)
        if found is None:
            message = f"this computer does not reach the cloud store's {folder}"
            raise PermissionError(message)
        return found

    def _holds_path(self, root: str, path: str) -> bool:
        params = {"fs": root, "remote": path}
        return _Stat.model_validate(self._control.call("operations/stat", params)).item is not None


def _slashed(root: str) -> str:
    """Give a root ready for a path: «remote:» stays as it is, and a folder gains a slash."""
    return root if root.endswith((":", "/")) else f"{root}/"
