"""The ports of the Desktop shell: a protocol for each outside service it uses.

A test plugs a fake in behind each protocol, and an adapter serves it in PACHA (C12 of D-1066).
"""

from typing import Protocol

from pacha.desktop_shell.domain import BackgroundTask, VersionRecord
from pacha.shared_kernel.enumerations import DiskLockState
from pacha.shared_kernel.identifiers import StorageAccountId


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
