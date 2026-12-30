"""What the start-up gives each module's service when it composes it.

Each module's service is composed in a file of its own, ``<module>_parts.py`` (C13 of D-1066; the
arbiter's ruling of 17 December 2026 under D-1114). Every such file takes a ``ComposedModule`` and
may not import ``core.py``, which imports them all, so the class keeps this file of its own.
"""

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pacha.annotation.local_work import LocalWorkTables
from pacha.desktop_shell.changes import ListChanges
from pacha.desktop_shell.releases import Releases
from pacha.desktop_shell.work import ShellWork
from pacha.local_api.core_thread import ThreadsApart
from pacha.local_api.media_stores import RcloneNames
from pacha.local_api.model_lines import ModelLines
from pacha.local_api.module_starts import ModuleStarts
from pacha.local_api.version_notes import VersionNotes
from pacha.shared_kernel.bus import RecordBus
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import ComputerKeyId
from pacha.shared_kernel.services import RecordOutbox, TrustedClock
from pacha.shared_kernel.views import PeopleView
from pacha.synchronisation.exchange_sources import ExchangeServices
from pacha.synchronisation.ports import SecretStore, StorageProviderPort
from pacha.synchronisation.room_ports import StoreNotices


@dataclass(frozen=True, slots=True)
class ComposedModule:  # pylint: disable=too-many-instance-attributes  # One field per part a service takes.
    """What the start-up gives a module's service when it makes it.

    Attributes:
        module: The module.
        own: The module's own file, open for writing (D-1057).
        outbox: The outbox, where every new record waits until it is sent (D-577).
        bus: The bus that hands each record to its subscribers (D-1056).
        adapters: The module's table of ports and adapters, or None while it has none.
        changes: Where the Desktop shell names each list that changed (D-1059).
        clock: The time that PACHA trusts (D-371).
        folder: PACHA's data folder, whose disk the disk lock checks (D-959).
        people: Synchronisation's view of each person's status and roles in force (D-1038).
        key: This computer's key, which names the author's computer in every record (D-580).
        work: The Desktop shell's list of background work, where a module starts its long work
            (D-1059).
        exchange: The services outside PACHA that the exchange of Synchronisation and membership
            uses (D-583).
        storage: Synchronisation and membership's storage provider, over the exchange's store,
            which outlives a new composition of the services.
        secrets: The operating system's secure store, one for the whole core (D-885).
        releases: What the Desktop shell offers and downloads a version of PACHA with, one for the
            whole core so that a download in flight outlives a new composition (D-592).
        apart: The threads of long work, whose writes return to the core's thread (D-1059).
        rclone: Names each path of the store as rclone reaches it; None when no rclone runs.
        unsaved_work: Annotation's tables of the unsaved work on this computer, which Media's
            repair acts keep or drop (UC-02 E1.2, E14.2).
        notices: The Desktop shell's notices about the cloud store: the room, the record files and
            the media files that the check finds (UC-10 E3.2, E27.1, E20.1, E24.1).
        lines: The models worker and the lines that send it jobs, one set for the whole core, so
            that the queue of runs outlives a new composition (D-1114).
        starts: Where the module's wiring adds the starts of its long work, such as Media's
            erasure at PACHA's opening; every module of one composition shares the registry,
            which the core reads when the composition is done.
        seen: The versions that each person last saw, one set for the whole core, so that a new
            composition forgets none (CE-5).
    """

    module: Module
    own: Any
    outbox: RecordOutbox
    bus: RecordBus
    adapters: object | None
    changes: ListChanges
    clock: TrustedClock
    folder: Path
    people: PeopleView
    key: ComputerKeyId
    work: ShellWork
    exchange: ExchangeServices
    storage: StorageProviderPort
    secrets: SecretStore
    releases: Releases
    apart: ThreadsApart
    rclone: RcloneNames | None
    unsaved_work: LocalWorkTables
    notices: StoreNotices
    lines: ModelLines
    starts: ModuleStarts
    seen: VersionNotes
