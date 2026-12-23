"""The adapters of Synchronisation and membership on this computer, and the port each serves.

Each adapter serves one protocol of ports.py, and a test plugs a fake in behind the same
protocol (C12 of D-1066). The core's start-up reads ``ADAPTERS`` to compose the module's
service, so a new adapter adds one field here and changes no working code (C13 of D-1066).
"""

from dataclasses import dataclass
from typing import Final

from pacha.shared_kernel.services import TrustedClock
from pacha.synchronisation.adapters.clock import (
    KeptClockError,
    MonotonicStopwatch,
    StoreClock,
    SystemClock,
    WebStorageTime,
)
from pacha.synchronisation.adapters.disk_lock import OsDiskLock
from pacha.synchronisation.adapters.documents_folder import OsDocumentsFolder
from pacha.synchronisation.adapters.key_store import KeyringSecretStore
from pacha.synchronisation.adapters.network_drives import SystemNetworkDrives
from pacha.synchronisation.adapters.notaries import NotaryList, Rfc3161Notary, Rfc3161StampChecker
from pacha.synchronisation.adapters.organisation_folder import KeptOrganisationFolder
from pacha.synchronisation.adapters.provider_hashes import RcloneHashes
from pacha.synchronisation.adapters.rclone import RcloneStorageProvider, RcloneStore
from pacha.synchronisation.adapters.store_changes import RcloneChanges
from pacha.synchronisation.adapters.system_language import OsInterfaceLocale
from pacha.synchronisation.ports import (
    ClockErrorStore,
    CloudStore,
    ComputerClock,
    DiskLockPort,
    DocumentsFolder,
    InterfaceLocale,
    NetworkDrives,
    NotaryPort,
    OrganisationFolderStore,
    ProviderHashes,
    SecretStore,
    ServerTime,
    StampChecker,
    Stopwatch,
    StorageProviderPort,
    StoreChanges,
    TimeCheck,
    TimeStampAuthority,
)


@dataclass(frozen=True, slots=True)
class PortsAndAdapters:  # pylint: disable=too-many-instance-attributes  # One field per port.
    """The adapter class that serves each port of Synchronisation and membership.

    mypy checks each adapter against its port, so an adapter that misses a method of its port
    fails the type check.

    Attributes:
        storage_provider: The adapter of StorageProviderPort, over the cloud store.
        cloud_store: The adapter of CloudStore, through rclone (D-263).
        provider_hashes: The adapter of ProviderHashes, the storage's hashes through rclone (D-584).
        store_changes: The adapter of StoreChanges, a network drive's listing through rclone; the
            module also holds those of Google Drive and OneDrive (UC-10 main.2).
        secret_store: The adapter of SecretStore, through keyring (D-885).
        notary: The adapter of NotaryPort, over the list of notaries (D-371).
        time_stamp_authority: The adapter of each notary, under RFC 3161 (TC-16).
        stamp_checker: The adapter of StampChecker, which checks the stamps of arriving files.
        disk_lock: The adapter of DiskLockPort (D-959).
        trusted_clock: The adapter of the kernel's TrustedClock, which every module reads (D-371).
        time_check: The adapter of TimeCheck, which asks the sources of the time again (D-371).
        server_time: The adapter of ServerTime, the web storage's time (D-371).
        stopwatch: The adapter of Stopwatch, a counter that runs through sleep (D-371).
        computer_clock: The adapter of ComputerClock, read only to measure its error (D-371).
        clock_error_store: The adapter of ClockErrorStore, in the module's own file (D-1057).
        interface_locale: The adapter of InterfaceLocale, the language of the computer's interface
            (Q9 of found_organisation).
        network_drives: The adapter of NetworkDrives, the drives of a storage without accounts
            (D-812).
        organisation_folder_store: The adapter of OrganisationFolderStore, in the module's own
            file (D-1057).
        documents_folder: The adapter of DocumentsFolder, the folder that the system names (D-929).
    """

    storage_provider: type[StorageProviderPort]
    cloud_store: type[CloudStore]
    provider_hashes: type[ProviderHashes]
    store_changes: type[StoreChanges]
    secret_store: type[SecretStore]
    notary: type[NotaryPort]
    time_stamp_authority: type[TimeStampAuthority]
    stamp_checker: type[StampChecker]
    disk_lock: type[DiskLockPort]
    trusted_clock: type[TrustedClock]
    time_check: type[TimeCheck]
    server_time: type[ServerTime]
    stopwatch: type[Stopwatch]
    computer_clock: type[ComputerClock]
    clock_error_store: type[ClockErrorStore]
    interface_locale: type[InterfaceLocale]
    network_drives: type[NetworkDrives]
    organisation_folder_store: type[OrganisationFolderStore]
    documents_folder: type[DocumentsFolder]


ADAPTERS: Final = PortsAndAdapters(
    storage_provider=RcloneStorageProvider,
    cloud_store=RcloneStore,
    provider_hashes=RcloneHashes,
    store_changes=RcloneChanges,
    secret_store=KeyringSecretStore,
    notary=NotaryList,
    time_stamp_authority=Rfc3161Notary,
    stamp_checker=Rfc3161StampChecker,
    disk_lock=OsDiskLock,
    trusted_clock=StoreClock,
    time_check=StoreClock,
    server_time=WebStorageTime,
    stopwatch=MonotonicStopwatch,
    computer_clock=SystemClock,
    clock_error_store=KeptClockError,
    interface_locale=OsInterfaceLocale,
    network_drives=SystemNetworkDrives,
    organisation_folder_store=KeptOrganisationFolder,
    documents_folder=OsDocumentsFolder,
)
"""The adapters that serve the ports of Synchronisation and membership on this computer."""
