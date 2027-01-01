"""What a first exchange downloads, and how long that takes (UC-10 V2.1, V2.3, D-596).

A new computer receives the season as weekly bundles, and the weeks that no bundle holds yet as
their record files. The storage's listing gives the size of both, so the plan opens no file.

rclone measures every transfer since it started, and its bytes over their time give the speed of
this computer's downloads. A computer that has downloaded nothing yet reads one file of the plan
and times it. Both measures come from small files, for which the storage takes longer per byte
than for a bundle, so the time that the plan shows is more often too long than too short.
"""

import datetime as dt
import math
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Final, Protocol

from pydantic import ValidationError

from pacha.shared_kernel.dtos import DiskSpace
from pacha.shared_kernel.enumerations import StorageUnit
from pacha.synchronisation.adapters.rclone_replies import TransferStats
from pacha.synchronisation.adapters.store_changes import RcloneCalls
from pacha.synchronisation.bundles import BUNDLES_FOLDER
from pacha.synchronisation.domain import (
    COORDINATORS_FOLDER,
    SHARED_FOLDER,
    THIRD_FOLDER,
    Week,
)
from pacha.synchronisation.file_parts import RECORDS_FOLDER
from pacha.synchronisation.folder_paths import FolderPaths
from pacha.synchronisation.ports import (
    CloudStore,
    CloudStoreError,
    CloudStoreRefusedError,
    Stopwatch,
    StoredFile,
    StoredFileMissingError,
)

_FOLDERS: Final = (SHARED_FOLDER, THIRD_FOLDER, COORDINATORS_FOLDER)
_MEGABYTE: Final = 1_000_000
_GIGABYTE: Final = 1_000_000_000
_DAY_LETTERS: Final = len("2030-01-07")
"""A bundle's name opens with its week's Monday, written as a record file's day is (D-596)."""


class DownloadPace(Protocol):
    """Tells how fast this computer has downloaded from the cloud store (C12 of D-1066)."""

    def seconds_per_byte(self) -> float | None:
        """Give the time that one byte took, or None while no download was measured.

        Raises:
            CloudStoreError: When the program that measures the downloads does not answer.
        """


class RclonePace(DownloadPace):
    """The pace that the running rclone measured since it started (UC-10 V2.1)."""

    def __init__(self, rclone: RcloneCalls | None) -> None:
        """Read the pace from a running rclone.

        Args:
            rclone: The control of the running rclone; None on a computer without one, where no
                download is measured.
        """
        self._rclone = rclone

    def seconds_per_byte(self) -> float | None:
        """Divide the time that rclone's transfers took by their bytes.

        Returns:
            The seconds of one byte; None when rclone moved nothing since it started.

        Raises:
            CloudStoreError: When rclone does not answer, or answers in a form PACHA does not read.
        """
        if self._rclone is None:
            return None
        reply = self._rclone.call("core/stats", {})
        try:
            stats = TransferStats.model_validate(reply)
        except ValidationError as error:
            message = f"rclone gave its transfers in a form PACHA does not read: {error}"
            raise CloudStoreError(message) from error
        if not stats.bytes or not stats.transfer_time:
            return None
        return stats.transfer_time / stats.bytes


@dataclass(frozen=True, slots=True)
class _Plan:
    """What a first exchange downloads, leaving out any file of no bytes, which gives no speed.

    Attributes:
        bundles: One bundle for each week of a folder that has one.
        record_files: The record files of every other week.
    """

    bundles: tuple[StoredFile, ...]
    record_files: tuple[StoredFile, ...]

    @property
    def size(self) -> int:
        """The bytes of every file of the plan."""
        return sum(file.size for file in (*self.bundles, *self.record_files))

    @property
    def sample(self) -> StoredFile:
        """The file that measures a download: the largest record file, or else the smallest bundle.

        A larger file gives a truer speed, and a week's bundle is too large to read twice.
        """
        if self.record_files:
            return max(self.record_files, key=lambda file: file.size)
        return min(self.bundles, key=lambda file: file.size)


class FirstDownload:
    """Sizes and times what a new computer downloads in its first exchange (D-596)."""

    def __init__(self, store: CloudStore, pace: DownloadPace, stopwatch: Stopwatch) -> None:
        """Measure over the files of one store.

        Args:
            store: The cloud store's files, read with this computer's sign-in.
            pace: The pace of the downloads so far.
            stopwatch: Times the one file that is read when no download was measured.
        """
        self._store = store
        self._pace = pace
        self._stopwatch = stopwatch

    def size(self, folders: FolderPaths) -> DiskSpace:
        """Sum the bundles and record files of the folders that the storage lets this computer open.

        Args:
            folders: Where this computer reaches each folder of the organisation.

        Returns:
            The size, in megabytes under a gigabyte and in gigabytes from there on.

        Raises:
            CloudStoreError: When the store did not answer.
        """
        size = self._plan(folders).size
        if size < _GIGABYTE:
            return DiskSpace(amount=size / _MEGABYTE, unit=StorageUnit.MEGABYTE)
        return DiskSpace(amount=size / _GIGABYTE, unit=StorageUnit.GIGABYTE)

    def time(self, folders: FolderPaths) -> dt.timedelta:
        """Give the time that the download takes at the pace measured on this computer.

        Args:
            folders: Where this computer reaches each folder of the organisation.

        Returns:
            The time, rounded up to a whole second; none when nothing waits in the store.

        Raises:
            CloudStoreError: When the store or rclone did not answer.
        """
        plan = self._plan(folders)
        if not plan.size:
            return dt.timedelta()
        pace = self._pace.seconds_per_byte()
        if pace is None:
            pace = self._pace_of(plan.sample)
        return dt.timedelta(seconds=math.ceil(plan.size * pace))

    def _pace_of(self, sample: StoredFile) -> float:
        """Read one file, time it and keep nothing of it."""
        start = self._stopwatch.seconds()
        self._store.read_file(sample.path)
        return (self._stopwatch.seconds() - start) / sample.size

    def _plan(self, folders: FolderPaths) -> _Plan:
        bundles: list[StoredFile] = []
        record_files: list[StoredFile] = []
        for name in _FOLDERS:
            path = folders.path_of(name)
            if path is None:
                continue
            try:
                by_week = self._bundles_of(path)
                loose = list(self._record_files_of(path, set(by_week)))
            except CloudStoreRefusedError:
                # Her roles do not open this folder, so her computer downloads nothing from it.
                continue
            bundles += by_week.values()
            record_files += loose
        return _Plan(tuple(bundles), tuple(record_files))

    def _bundles_of(self, folder: str) -> dict[Week, StoredFile]:
        """Give the bundle of each week: the largest one when a week has several.

        Two computers may pack one week, and a blanking packs a week again (D-601, D-987). The
        Bundle records tell which one counts. The plan reads no record, so it takes the largest and
        never shows too small a size. A bundle of no bytes holds no record, so its week counts by
        its record files.
        """
        found: dict[Week, StoredFile] = {}
        for file in self._store.list_files(f"{folder}/{BUNDLES_FOLDER}"):
            week = _week_named(file.path.rpartition("/")[2][:_DAY_LETTERS])
            if week is None:
                continue
            largest = found[week].size if week in found else 0
            if file.size > largest:
                found[week] = file
        return found

    def _record_files_of(self, folder: str, bundled: set[Week]) -> Iterator[StoredFile]:
        """Give the record files of the weeks that no bundle holds, listing only their days."""
        records = f"{folder}/{RECORDS_FOLDER}"
        try:
            days = self._store.list_folders(records)
        except StoredFileMissingError:
            # Google Drive hides a folder that is not shared with the account, and a folder where
            # nobody sent a record yet has no folder of records.
            return
        for day in days:
            week = _week_named(day)
            if week is not None and week not in bundled:
                files = self._store.list_files(f"{records}/{day}")
                yield from (file for file in files if file.size > 0)


def _week_named(day: str) -> Week | None:
    """Give the week of a day written as 2030-01-07, or None for a name that is no day."""
    try:
        return Week.of(dt.date.fromisoformat(day))
    except ValueError:
        return None
