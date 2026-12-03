"""The hashes that a storage computes for its files, read through rclone's remote control (D-584).

rclone reports each storage's own hashes without downloading the file: Google Drive's MD5,
SHA-1 and SHA-256, OneDrive's QuickXorHash, and for a folder on this computer or a network
drive any hash, which rclone computes by reading the file (D-263).
"""

from pydantic import BaseModel, ValidationError

from pacha.synchronisation.adapters.rclone import RcloneControl
from pacha.synchronisation.adapters.rclone_replies import HashedListing, HashedStat, OfferedHashes
from pacha.synchronisation.ports import (
    CloudStoreError,
    HashKind,
    ProviderHashes,
    StoredFileMissingError,
)


class RcloneHashes(ProviderHashes):
    """Reads a storage's hashes through rclone's commands «fsinfo», «list» and «stat»."""

    def __init__(self, control: RcloneControl, remote: str) -> None:
        """Point the reader at a remote.

        Args:
            control: The control of a running daemon.
            remote: rclone's name of the store's root, as ``RcloneStore`` takes it.
        """
        self._control = control
        self._remote = remote

    def offered(self, folder: str) -> frozenset[HashKind]:
        """Name the hashes that the storage computes; every folder of a remote shares them.

        Args:
            folder: A folder of the store, which the remote's storage holds.

        Returns:
            The hashes that PACHA knows among those the storage computes.
        """
        del folder  # rclone names the hashes of the whole remote.
        reply = self._control.call("operations/fsinfo", {"fs": self._remote})
        names = _read(OfferedHashes, reply, "the hashes of the storage").hashes
        return frozenset(kind for kind in HashKind if kind.value in names)

    def hashes_under(self, folder: str, kind: HashKind) -> dict[str, str]:
        """Give one hash of every file under a folder, at any depth.

        Args:
            folder: The folder's path from the store's root.
            kind: The hash.

        Returns:
            Each file's hash in lower-case hexadecimal, by its path from the store's root.
        """
        options = {"recurse": True, "filesOnly": True, "showHash": True, "hashTypes": [kind.value]}
        params = {"fs": self._remote, "remote": folder, "opt": options}
        try:
            reply = self._control.call("operations/list", params)
        except StoredFileMissingError:
            return {}
        listing = _read(HashedListing, reply, f"the files of {folder}")
        return {
            item.path: item.hashes[kind.value].lower()
            for item in listing.items
            if item.hashes.get(kind.value)
        }

    def hash_of(self, path: str, kind: HashKind) -> str | None:
        """Give one hash of the file at a path.

        Args:
            path: The file's path from the store's root.
            kind: The hash.

        Returns:
            The hash in lower-case hexadecimal, or None when no file lies there or the storage
            does not know its hash.
        """
        options = {"showHash": True, "hashTypes": [kind.value]}
        params = {"fs": self._remote, "remote": path, "opt": options}
        try:
            reply = self._control.call("operations/stat", params)
        except StoredFileMissingError:
            return None
        item = _read(HashedStat, reply, f"the file {path}").item
        found = None if item is None else item.hashes.get(kind.value)
        return found.lower() if found else None


def _read[M: BaseModel](form: type[M], reply: dict[str, object], what: str) -> M:
    """Check one answer of rclone against its form, so a form PACHA does not read fails here."""
    try:
        return form.model_validate(reply)
    except ValidationError as error:
        message = f"rclone gave {what} in a form PACHA does not read: {error}"
        raise CloudStoreError(message) from error
