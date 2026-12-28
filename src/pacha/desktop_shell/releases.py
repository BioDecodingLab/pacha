"""The folder of releases: where PACHA finds a newer version of itself and downloads it (D-592).

Until PACHA's preprint is out, the versions come from a folder of releases in the organisation's
own cloud folder, which PACHA already reads (D-1074). Each version has a version record there,
signed by PACHA's release key, and its installer beside it (D-1097; C50 of D-1075).
``ReleaseFolder`` reads the records, trusts only those that the release key signed, picks the
newest of them, and downloads its package as background work of the shell on a thread of its own
(D-1059). The files reach it through ``ReleaseFilesPort``, which only carries bytes, so the cloud
store stays behind a protocol (C12 of D-1066).
"""

import logging
import sys
import uuid
from dataclasses import dataclass
from enum import StrEnum
from functools import partial
from pathlib import Path
from typing import Final

from pacha.desktop_shell.domain import BackgroundTask, Version, VersionRecord, digest_of
from pacha.desktop_shell.downloads import Downloads, Ended, Report
from pacha.desktop_shell.errors import ReleaseFolderUnreachableError, UnreadableVersionRecordError
from pacha.desktop_shell.ports import CloudStorePort, ReleaseFilesPort, ReleaseKeyPort
from pacha.shared_kernel.enumerations import TaskState
from pacha.shared_kernel.identifiers import StorageAccountId, TaskId
from pacha.shared_kernel.views import OutboxView
from pacha.shared_kernel.work import BackgroundWork

_LOG: Final = logging.getLogger(__name__)

# The namespace of the identifiers that PACHA names from a fixed text, as runs.py does for the
# training pack's download (D-1096).
_RELEASE_TASKS: Final = uuid.UUID("5d0b8e37-2c91-4a64-9f1e-7b3a6c8d4e02")

VERSION_DOWNLOAD: Final = TaskId(uuid.uuid5(_RELEASE_TASKS, "new version"))
"""The one task that lists the download of a new version of PACHA.

This computer downloads one version at a time, so one task lists every download, and a look and
a retry find the task that an earlier one listed, even after a restart. A look that finds the
task Running with no copy behind it, as after a retry or a power cut, resumes it with the
version that the folder offers now. A look that finds it ended starts it again from its first
unit, so the list never holds two tasks for one download (UC-50 V2.1, V3.1).
"""


PACKAGE_SUFFIXES: Final = {"linux": ".AppImage", "win32": ".exe", "darwin": ".dmg"}
"""The end of the installer's file name for each system, as ``sys.platform`` names it.

The release job writes one version record for each installer (D-1074), so the folder holds three
records for one version, and a computer takes the record whose package is its system's (C46 to
C48 of D-1075). A new system is one more row.
"""


EVERY_PACKAGE: Final = ""
"""A suffix that every package name ends with, so a folder that takes it offers every record.

Only a test that needs no system passes it. PACHA's start passes its own system's suffix, or None
on a system without an installer, which offers nothing (C7 of D-1066).
"""


def package_suffix_of(platform: str = sys.platform) -> str | None:
    """Name the end of the installer's file name that a system installs.

    Args:
        platform: The system, as ``sys.platform`` names it.

    Returns:
        The suffix, such as «.AppImage», or None for a system that PACHA builds no installer for,
        which ``ReleaseFolder`` then offers no version.
    """
    return PACKAGE_SUFFIXES.get(platform)


def result_of(version: Version) -> str:
    """Name what a finished download of a version produced, as its task lists it.

    A task of another kind of download, such as a card's photos, never produces this text, so the
    shell tells a kept version from them by it (UC-10 V5.1).

    Args:
        version: The version that the download kept.

    Returns:
        The text «PACHA» and the version.
    """
    return f"PACHA {version}"


PARTIAL_SUFFIX: Final = ".part"
"""The end of the name under which a package arrives, so a half-copied file never looks ready."""

RECORD_FILE: Final = "version-record.json"
"""The signed record that the download keeps beside its package.

The install at the next start checks the signature and the digest again from this file, so the
check does not depend on the folder of releases, which may be out of reach by then (D-592).
"""


class DownloadFailure(StrEnum):
    """Why the download of a version failed, as its task's failure names it for the window."""

    NOT_DOWNLOADED = "NotDownloaded"
    SIGNATURE_INVALID = "SignatureInvalid"


def _keep_record(folder: Path, offer: VersionRecord) -> None:
    """Write the signed record beside its package, whole or not at all.

    The file takes its name only once it is complete, so a power cut never leaves half a record
    that the install step would read (D-577).
    """
    partial_file = folder / (RECORD_FILE + PARTIAL_SUFFIX)
    partial_file.write_bytes(offer.file())
    partial_file.replace(folder / RECORD_FILE)


@dataclass(frozen=True, slots=True)
class Releases:
    """What the shell needs to offer and download a version of PACHA.

    Attributes:
        cloud: The folder of releases.
        key: PACHA's own release key, which checks the signature of each version record.
        outbox: The records of this computer that wait to be sent, which the restart warning
            names (UC-10 V5.2).
        version: The version of PACHA that runs.
        downloads: The copies that run now, which the core's clock delivers to the shell's file
            and a read of the list delivers once they ended. The folder and the shell share this
            one object.
    """

    cloud: CloudStorePort
    key: ReleaseKeyPort
    outbox: OutboxView
    version: Version
    downloads: Downloads


class ReleaseFolder:
    """Reads the version records of the folder of releases and downloads the newest package.

    The folder is shared, so any member may drop a file into it. The folder therefore trusts only
    the records whose signature the release key made, and it ignores the others before it chooses
    the offer or the version that the folder needs (D-592; C50 of D-1075). A package arrives in
    ``<updates>/<version>/<package>``, and only after its SHA-256 equals the digest of the signed
    record, so the window's install step at the next start never meets a package that the release
    key did not sign.
    """

    def __init__(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # One per part it uses.
        self,
        files: ReleaseFilesPort,
        key: ReleaseKeyPort,
        work: BackgroundWork,
        updates: Path,
        running: Version,
        *,
        package_suffix: str | None,
    ) -> None:
        """Read the folder through the files port and report downloads through the shell's work.

        Args:
            files: The bytes of the folder of releases.
            key: PACHA's own release key, which checks the signature of each version record.
            work: The shell's side of the kernel's background work, which resumes the task that
                the shell listed.
            updates: The folder of PACHA's data folder that holds the downloaded packages.
            running: The version of PACHA that runs.
            package_suffix: The end of the file name of the installer that this system installs,
                such as «.AppImage». The folder offers only a record whose package ends so. None,
                for a system without an installer, offers nothing, and ``EVERY_PACKAGE`` offers
                every record, as a test that needs no system does. A caller must say which, so a
                lost argument never brings back another system's installer.
        """
        self._files = files
        self._suffix = package_suffix
        self._key = key
        self._work = work
        self._updates = updates
        self._running = running
        self.downloads: Final = Downloads()
        """The copies that run now; the shell delivers their reports on the core's thread."""

    def newer_version(self) -> VersionRecord | None:
        """Find the newest signed version record for this system that is newer than the running one.

        The folder holds one record for each installer of a version, and a computer offers only the
        record of the installer that its system installs, so a Linux computer never downloads
        the macOS disk image (C46 to C48 of D-1075).

        Of several records of the newest version, the offer is the one whose signed text sorts
        last, so the order in which the store lists the files never changes the offer.

        Returns:
            The record, or None when no signed record offers a newer version, or when this system
            has no installer, since a record of another system's installer cannot install here.

        Raises:
            ReleaseFolderUnreachableError: When the cloud store does not answer.
        """
        if self._suffix is None:
            return None
        records = [
            record for record in self._records(None) if record.package.endswith(self._suffix)
        ]
        if not records:
            return None
        # A version has one record for each installer (C46 to C48 of D-1075), and the store
        # lists the folder's files in no fixed order, so a tie of versions needs an order of its
        # own. The signed text alone decides the tie, since the text holds every field but the
        # signature, and the release key's Ed25519 signature is one per text (C50 of D-1075).
        newest = max(records, key=lambda record: (record.version, record.signed_text()))
        return newest if newest.version > self._running else None

    def required_version(self, storage_account: StorageAccountId) -> str:
        """Give the oldest version that reads every record file of the account's folder.

        Args:
            storage_account: The account that the storage confirmed for the person.

        Returns:
            The highest version that a signed record names for the folder, or the running version
            when the folder holds no signed record. A version never lowers what an earlier one
            needs, since every version reads every earlier format and the files stay (D-592).

        Raises:
            ReleaseFolderUnreachableError: When the cloud store does not answer.
        """
        records = self._records(storage_account)
        needed = max((record.store_needs for record in records), default=self._running)
        return str(needed)

    def fetch_version(self, offer: VersionRecord, task: BackgroundTask) -> None:
        """Start the download of the package of an offered version and return.

        The copy runs on a thread of its own, so the core's thread goes on answering the window
        and the exchanges meanwhile. The task ends Finished with the text of ``result_of`` as its
        result, Failed when the folder stops answering or the package is not the one that the
        signed record names, and Cancelled when the person cancels it. The bytes copied so far,
        and then the end, reach the shell's file at the next beat of the downloads on the core's
        thread (``Downloads.deliver``). A read of the list of tasks writes only an end that no
        beat has written yet (``Downloads.deliver_ends``). A package that an earlier download
        already kept needs no second copy.

        Args:
            offer: The record whose signature checked.
            task: The listed task that serves the download, new, retried or resumed after a
                restart; it runs from here on.
        """
        progress = self._work.resume(task.task)
        progress.set_total(offer.size)
        # A person may have cancelled the task before the copy starts, and the first report is
        # where she hears of it (UC-50 V1.2, TaskProgress.advance).
        if not progress.advance(progress.progress.units_done):
            progress.stopped()
            return
        self.downloads.start(
            progress, partial(self._copy, offer), DownloadFailure.NOT_DOWNLOADED.value
        )

    def _copy(self, offer: VersionRecord, report: Report) -> Ended:
        """Copy and check one package; this runs on the copy's own thread, never the core's."""
        target = self._updates / str(offer.version) / offer.package
        if target.is_file() and digest_of(target) == offer.digest:
            _keep_record(target.parent, offer)
            report(offer.size)
            return Ended(TaskState.FINISHED, result_of(offer.version))
        partial_file = target.with_name(target.name + PARTIAL_SUFFIX)
        partial_file.parent.mkdir(parents=True, exist_ok=True)
        partial_file.unlink(missing_ok=True)
        # A member may replace the package with a larger file, which would fill the disk before
        # the digest told the difference, so the copy stops at the size that the record signs.
        too_large = False

        def counted(done: int) -> bool:
            nonlocal too_large
            if done > offer.size:
                too_large = True
                return False
            return report(done)

        try:
            arrived = self._files.copy_package(offer.package, partial_file, counted)
        except ReleaseFolderUnreachableError:
            partial_file.unlink(missing_ok=True)
            return Ended(TaskState.FAILED, DownloadFailure.NOT_DOWNLOADED.value)
        if too_large:
            partial_file.unlink(missing_ok=True)
            return Ended(TaskState.FAILED, DownloadFailure.SIGNATURE_INVALID.value)
        if not arrived:
            partial_file.unlink(missing_ok=True)
            return Ended(TaskState.CANCELLED)
        if digest_of(partial_file) != offer.digest:
            partial_file.unlink()
            return Ended(TaskState.FAILED, DownloadFailure.SIGNATURE_INVALID.value)
        partial_file.replace(target)
        _keep_record(target.parent, offer)
        report(offer.size)
        return Ended(TaskState.FINISHED, result_of(offer.version))

    def _records(self, account: StorageAccountId | None) -> list[VersionRecord]:
        """Read every version record of the folder that follows the form and that the key signed.

        A record that fails either test is skipped and logged, so one forged file neither sets
        the offer, nor sets the version that the folder needs, nor blocks the signed records that
        sit beside it (D-1097; C50 of D-1075).
        """
        records: list[VersionRecord] = []
        for content in self._files.version_records(account):
            try:
                record = VersionRecord.read(content)
            except UnreadableVersionRecordError as unreadable:
                # The folder is shared, so a file that is no record is no reason to stop the
                # look for a version. The log names the file's fault for the person who
                # maintains the folder.
                _LOG.warning("a file of the folder of releases was skipped: %s", unreadable)
                continue
            if self._key.signature_holds(record.signed_text(), record.signature):
                records.append(record)
            else:
                # Any member may drop a record into the folder, so the key's signature is the
                # only proof that PACHA's release made it (C50 of D-1075).
                _LOG.warning(
                    "a version record of the folder was skipped: the release key did not sign "
                    "version %s",
                    record.version,
                )
        return records
