"""The ports of the Desktop shell: a protocol for each outside service it uses.

A test plugs a fake in behind each protocol, and an adapter serves it in PACHA (C12 of D-1066).
"""

import datetime as dt
from collections.abc import Callable
from pathlib import Path
from typing import Protocol

from pacha.desktop_shell.domain import BackgroundTask, OutsideFacts, VersionRecord
from pacha.shared_kernel.enumerations import DiskLockState, RestartReason, TaskKind
from pacha.shared_kernel.identifiers import PersonId, StorageAccountId, TaskId
from pacha.shared_kernel.work import TaskProgress


class CloudStorePort(Protocol):
    """Hides the folder of releases in the cloud store behind a protocol, so a test plugs in a fake.

    Until PACHA's preprint is out, the versions come from a folder of releases in the
    organisation's own cloud folder, which PACHA already reads (D-1074). The version records of
    that folder are the records of D-1097, and the folder's reader takes only those whose form
    reads and whose signature the release key made, since any member may drop a file into it.

    Design source: D-592; C12 of D-1066 (a protocol for every outside service).
    """

    def newer_version(self) -> VersionRecord | None:
        """Find the newest version record whose version is newer than the one that runs.

        Steps that call it: download_new_version 2 and get_update_offer 2.

        Returns:
            The record, or None when the folder holds no newer version. The folder's reader
            offers only records that the release key signed, and the service checks the
            signature again before it downloads (download_new_version 3).

        Raises:
            ReleaseFolderUnreachableError: When the cloud store does not answer (B1).
        """

    def fetch_version(self, offer: VersionRecord, task: BackgroundTask) -> None:
        """Start the download of the version that a record offers, for the task that lists it.

        The adapter returns once the copy runs, and the copy runs off the core's thread, since
        a package takes minutes to arrive and the core's thread answers every call of the
        window (D-1059). The task's progress and its end reach the shell's file through
        ``Downloads``, which the core's thread delivers. The task ends Failed when the download
        fails or when the package's digest is not the one that the signed record names, and the
        adapter keeps no package that fails the digest.

        Steps that call it: download_new_version 6.

        Args:
            offer: The record whose signature checked.
            task: The listed task that serves the download. It is new, or it shows Running with no
                copy behind it, as after a retry or a restart, and the adapter runs it again.
        """

    def required_version(self, storage_account: StorageAccountId) -> str:
        """Give the oldest version that reads every record file of the account's shared folder.

        Steps that call it: get_required_version 2.

        Args:
            storage_account: The account that the storage confirmed for the person.

        Returns:
            The version's text, which is the running version when the folder holds no version
            record, since nothing there asks for a newer one.

        Raises:
            ReleaseFolderUnreachableError: When the cloud store does not answer.
        """


class ReleaseFilesPort(Protocol):
    """Hides the files of the folder of releases behind a protocol, so a test plugs in a fake.

    The folder's reader (``ReleaseFolder``) parses the version records and checks the digest of
    each package; this port only carries bytes (C12 of D-1066). The local API's
    ``StoreReleaseFiles`` serves it over the cloud store that PACHA already reads (D-1074).
    """

    def version_records(self, account: StorageAccountId | None) -> list[bytes]:
        """Read the files of the version records that the folder holds.

        Args:
            account: The storage account whose shared folder to read, or None for the
                organisation's own folder, which this computer already reads.

        Returns:
            The bytes of each file, in any order.

        Raises:
            ReleaseFolderUnreachableError: When the cloud store does not answer.
        """

    def copy_package(self, package: str, destination: Path, report: Callable[[int], bool]) -> bool:
        """Copy a version's package from the folder to a local file.

        The copy runs on a thread of its own, so the core's thread goes on serving calls. Any
        member may replace a file of the shared folder, so the caller bounds the copy: it stops
        the copy at once, through ``report``, when the file runs past the size that the signed
        record names.

        Args:
            package: The file's name in the folder, one name without a path.
            destination: The local file to write; it holds nothing yet.
            report: Called with the bytes copied so far after each chunk; it answers False when
                the copy must stop, either because the person cancelled the download or because
                the file is larger than the signed record says.

        Returns:
            True when the whole package arrived; False when ``report`` stopped the copy.

        Raises:
            ReleaseFolderUnreachableError: When the cloud store stops answering.
        """


class ReleaseKeyPort(Protocol):
    """Hides PACHA's own release key behind a protocol, so a test signs with an invented key.

    The release tasks make the key and its signatures, so the shell checks them through this
    protocol (C50 of D-1075; C12 of D-1066).
    """

    def signature_holds(self, text: bytes, signature: bytes) -> bool:
        """Check a signature against PACHA's release key.

        Args:
            text: What the key signed.
            signature: The signature to check.

        Returns:
            True when the key made the signature over exactly the text.
        """


class DiskLockPort(Protocol):
    """Hides the disk lock behind a protocol, so a test plugs in a fake.

    Design source: D-959; C12 of D-1066 (a protocol for every outside service).
    """

    def check_lock(self) -> DiskLockState:
        """Asks the outside service behind this port to act.

        Steps that call it: recover_background_work 2.
        """


class ShellReadings(Protocol):
    """What the other modules tell the shell about a task, through their read-only views.

    Synchronisation and membership knows whether a person still holds access, and the modules
    that anonymise, blank, erase or mark data know whether such an act touched a task's data
    since it stopped (UC-50 V2.2, V3.1; D-1038). The module that runs a task also knows the
    organisation it works for and, for an upload, its days at the storage's daily limit
    (UC-50 main.2), and Models and datasets knows the time of an evaluation's finished runs
    (UC-50 V1.1). PACHA's start composes this port from those views, and a test plugs in a fake
    (C12 of D-1066).
    """

    def access_in_force(self, person: PersonId) -> bool:
        """Tell whether a person still holds access to the organisation.

        Args:
            person: The person.

        Returns:
            True while she holds a role in force.
        """

    def event_since(self, task: TaskId, kind: TaskKind, since: dt.datetime) -> RestartReason | None:
        """Find an act since a task stopped that makes its retry start from the beginning.

        Args:
            task: The task.
            kind: What the task does.
            since: When the task stopped, by PACHA's trusted time (D-371).

        Returns:
            The act's reason, or None.
        """

    def facts_of(self, task: TaskId, kind: TaskKind) -> OutsideFacts:
        """Give what the module that runs a task knows about it and the shell does not keep.

        Args:
            task: The task.
            kind: What the task does.

        Returns:
            The organisation's name and, for an upload, the days left at the daily limit and the
            room its photos take on this computer. A fact the module does not hold is None.
        """

    def time_of_finished_runs(self, evaluation: TaskId) -> dt.timedelta:
        """Give the working time of the training runs that an evaluation has finished.

        Cancelling the evaluation discards those runs with it, and the cancel warning names
        their hours (UC-50 V1.1; UC-32 V2). The time of the run in progress does not count,
        and an evaluation that has finished no run, such as one still scoring its first design,
        has none.

        Args:
            evaluation: The evaluation's task.

        Returns:
            The working time of the finished runs, which is 0 when none ended.
        """


class TrainingPackSource(Protocol):
    """Where this computer gets PyTorch's training pack, which arrives signed (S5 of D-1061).

    The installer carries ONNX Runtime only, so a computer that trains downloads the pack once
    (C49 of D-1075). The release milestone builds and signs the pack, so the shell reaches it
    through this protocol and tests plug in a fake (C12 of D-1066).
    """

    def is_installed(self) -> bool:
        """Tell whether this computer already holds a pack whose signature checked.

        Returns:
            True once the pack is installed.
        """

    def fetch(self, progress: TaskProgress) -> Path | None:
        """Download the pack, reporting each whole unit through ``progress.advance``.

        Args:
            progress: The report of the shell's download task; ``advance`` answers False once
                the person cancels it, and the download then stops at once.

        Returns:
            The downloaded file, or None when the person cancelled the download.

        Raises:
            TrainingPackUnavailableError: When the download fails, such as without a connection.
        """

    def signature_holds(self, pack: Path) -> bool:
        """Check the downloaded pack against PACHA's release key (C50 of D-1075).

        Args:
            pack: The downloaded file.

        Returns:
            True when the signature checks, the only case in which the pack is installed.
        """

    def install(self, pack: Path) -> None:
        """Install a pack whose signature checked, so that the models worker trains with it.

        Args:
            pack: The downloaded file.
        """
