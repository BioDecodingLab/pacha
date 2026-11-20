"""The ports of the Desktop shell: a protocol for each outside service it uses.

A test plugs a fake in behind each protocol, and an adapter serves it in PACHA (C12 of D-1066).
"""

import datetime as dt
from pathlib import Path
from typing import Protocol

from pacha.desktop_shell.domain import BackgroundTask, OutsideFacts, VersionRecord
from pacha.shared_kernel.enumerations import DiskLockState, RestartReason, TaskKind
from pacha.shared_kernel.identifiers import PersonId, StorageAccountId, TaskId
from pacha.shared_kernel.work import TaskProgress


class CloudStorePort(Protocol):
    """Hides the cloud store behind a protocol, so a test plugs in a fake.

    Design source: D-592; C12 of D-1066 (a protocol for every outside service).
    """

    def newer_version(self) -> VersionRecord | None:
        """Asks this service for data and changes nothing.

        Steps that call it: download_new_version 2 and get_update_offer 2.
        """

    def fetch_version(self, offer: VersionRecord, task: BackgroundTask) -> None:
        """Asks the outside service behind this port to act.

        Steps that call it: download_new_version 6.
        """

    def required_version(self, storage_account: StorageAccountId) -> str:
        """Asks this service for data and changes nothing.

        Steps that call it: get_required_version 2.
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
