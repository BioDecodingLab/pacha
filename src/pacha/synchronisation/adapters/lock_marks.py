"""The marks that keep a coordinator's partition lock alive, kept in the coordinators' folder.

While a coordinator's request is open, her computer marks her lock alive each time it reads the
locks, and a lock lapses 10 minutes after its last mark (UC-06 main.2, D-904). The marks are no
records, so the cloud store keeps them as plain files in the coordinators' folder, which only
coordinators read (D-354). Each lock has one file in its folder «partition-locks», named by the
lock's identifier, and the file holds the trusted time of the last mark in RFC 3339, in UTC
(D-371). The planner placed the marks there on 18 November 2026 (D-1114).

``LockMarkFiles`` serves Annotation's port ``LockHeartbeats`` without importing Annotation, since
modules meet only through the core's composition (D-1057).
"""

import datetime as dt
from typing import Final

from pacha.shared_kernel.identifiers import PartitionLockId
from pacha.synchronisation.domain import COORDINATORS_FOLDER, SHARED_FOLDER
from pacha.synchronisation.exchange_parts import FolderPlan
from pacha.synchronisation.ports import CloudStore, CloudStoreError, StoredFileMissingError

LOCK_MARKS_FOLDER: Final = "partition-locks"
"""The folder inside the coordinators' folder that holds one file per partition lock."""


class LockMarkFiles:
    """Reads and writes the last mark of each partition lock in the coordinators' folder."""

    def __init__(self, cloud: CloudStore, folders: FolderPlan) -> None:
        """Keep the cloud store and the folders that this computer exchanges.

        Args:
            cloud: The organisation's cloud store, through rclone (D-263).
            folders: The folders of this computer, from which the coordinators' folder follows.
        """
        self._cloud = cloud
        self._folders = folders

    def last_marked(self, lock: PartitionLockId) -> dt.datetime | None:
        """Give the instant of the lock's last mark.

        Args:
            lock: The lock.

        Returns:
            The instant, or None when the lock has no mark file. A file that holds no instant
            with its offset counts as no mark too, so the lock lapses 10 minutes after its own
            record rather than holding for ever (D-904).

        Raises:
            CloudStoreError: When the store does not answer, or this computer exchanges no folder
                of an organisation.
        """
        try:
            content = self._cloud.read_file(self._path_of(lock))
        except StoredFileMissingError:
            return None
        try:
            marked = dt.datetime.fromisoformat(content.decode("utf-8").strip())
        except (UnicodeDecodeError, ValueError):
            return None
        return None if marked.utcoffset() is None else marked.astimezone(dt.UTC)

    def mark_alive(self, lock: PartitionLockId, at: dt.datetime) -> None:
        """Mark the lock alive at an instant, in place of its earlier mark.

        Args:
            lock: The lock.
            at: The trusted time of the mark (D-371), with its offset.

        Raises:
            ValueError: When the instant carries no offset, since a bare clock time could be any
                instant.
            CloudStoreError: When the store did not keep the file, or this computer exchanges no
                folder of an organisation.
        """
        if at.utcoffset() is None:
            message = f"the mark {at} carries no time zone"
            raise ValueError(message)
        stamp = at.astimezone(dt.UTC).isoformat(timespec="microseconds")
        self._cloud.write_file(self._path_of(lock), stamp.encode("utf-8"))

    def _path_of(self, lock: PartitionLockId) -> str:
        """Name the lock's file, beside the shared folder in the organisation's folder (D-779).

        Raises:
            CloudStoreError: When this computer exchanges no folder of an organisation.
        """
        for folder in self._folders.written():
            parent, _, name = folder.folder.rpartition("/")
            if name in {SHARED_FOLDER, COORDINATORS_FOLDER}:
                above = f"{parent}/" if parent else ""
                return f"{above}{COORDINATORS_FOLDER}/{LOCK_MARKS_FOLDER}/{lock}"
        message = "this computer exchanges no folder of an organisation, so no lock has a mark"
        raise CloudStoreError(message)
