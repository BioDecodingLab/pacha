"""The ports of the Desktop shell: a protocol for each outside service it uses.

A test plugs a fake in behind each protocol, and an adapter serves it in PACHA (C12 of D-1066).
"""

import datetime as dt
from typing import Protocol

from pacha.desktop_shell.domain import BackgroundTask, VersionRecord
from pacha.shared_kernel.enumerations import DiskLockState, RestartReason, TaskKind
from pacha.shared_kernel.identifiers import PersonId, StorageAccountId, TaskId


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
    since it stopped (UC-50 V2.2, V3.1; D-1038). PACHA's start composes this port from those
    views, and a test plugs in a fake (C12 of D-1066).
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
