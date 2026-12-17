"""The core's composition: each module's file, subscriber and service, with the outbox and the bus.

The start-up opens every module's own file in the data folder (D-1057), subscribes each module's
subscriber to the bus (D-1056), lets every subscriber catch up from its checkpoint (C52 of D-1079)
and makes each service. ``WIRING`` holds one row per module, and each module's table of ports and
adapters joins its row, so a service that gains a store or an adapter changes one line here
(C13 of D-1066). One thread opens the files and runs every call, because the bus and Python's
SQLite connections refuse any other thread.
"""

# pylint: disable=too-many-lines  # One row of WIRING for each module keeps the wiring in one file.

import datetime as dt
from collections.abc import Callable, Mapping
from contextlib import AbstractContextManager, ExitStack, suppress
from dataclasses import dataclass, field
from pathlib import Path
from types import MappingProxyType
from typing import TYPE_CHECKING, Any, Final, Protocol, Self, cast

from pacha.annotation.adapters import ADAPTERS as ANNOTATION_ADAPTERS
from pacha.annotation.adapters import LocalWorkTables, OwnerViews, PartitionViews
from pacha.annotation.service import Annotation
from pacha.annotation.subscriber import AnnotationSubscriber
from pacha.annotation.tables import open_own_file as open_annotation_file
from pacha.desktop_shell.changes import ListChanges
from pacha.desktop_shell.domain import OutsideFacts, Version
from pacha.desktop_shell.releases import Releases
from pacha.desktop_shell.service import DesktopShell
from pacha.desktop_shell.store_notices import ShellStoreNotices
from pacha.desktop_shell.subscriber import DesktopShellSubscriber
from pacha.desktop_shell.tables import open_own_file as open_desktop_shell_file
from pacha.desktop_shell.work import ShellWork
from pacha.field_register.adapters import ADAPTERS as REGISTER_ADAPTERS
from pacha.field_register.adapters import EpicollectParts
from pacha.field_register.ports import RegisterPorts
from pacha.field_register.records import COORDINATOR_RECORD_TYPES as REGISTER_COORDINATOR_TYPES
from pacha.field_register.recycle_bin import RecycleBin
from pacha.field_register.service import FieldRegister
from pacha.field_register.subscriber import FieldRegisterSubscriber
from pacha.field_register.tables import open_own_file as open_field_register_file
from pacha.local_api.core_thread import CoreThread, ThreadsApart
from pacha.local_api.enforcement import CloudNeeded, EnforcementPoint, LoggedRefusals
from pacha.local_api.exchange_starts import ExchangeStarts
from pacha.local_api.handing_outbox import HandingOutbox
from pacha.local_api.key_in_force import (
    FixedKey,
    KeyInForce,
    KeyRead,
    clock_of_others,
    key_in_force,
)
from pacha.local_api.media_stand_ins import MediaPartsNotBuilt
from pacha.local_api.media_stores import RcloneNames, SignedInBackupPlaces, SignedInMediaCloud
from pacha.local_api.no_record_file_read import NoRecordFileRead
from pacha.local_api.no_store_signed_in import NoStoreSignedIn
from pacha.local_api.no_trusted_time import NoTrustedTime
from pacha.local_api.operations import Operation, OperationInput
from pacha.local_api.publication_parts import publication_wiring
from pacha.local_api.shell_disk_lock import ShellDiskLock
from pacha.local_api.shell_releases import UNBUILT, releases_while
from pacha.local_api.stand_ins import (
    ModelsPartsNotBuilt,
    PendingWorkNotBuilt,
    PersonActivityNotBuilt,
    SearchNotBuilt,
    not_built,
)
from pacha.local_api.started_bin import erase_due, started_bin
from pacha.local_api.store_check_start import store_check_start
from pacha.local_api.synchronisation_in_force import SynchronisationInForce
from pacha.media.adapters import ADAPTERS as MEDIA_ADAPTERS
from pacha.media.adapters import (
    MEDIA_STORE_FOLDER,
    AnnotationAssignments,
    RegisterViews,
    recorded_paths,
)
from pacha.media.ports import MediaPorts
from pacha.media.records import COORDINATOR_RECORD_TYPES as MEDIA_COORDINATOR_TYPES
from pacha.media.service import MediaService
from pacha.media.shared_copies import shared_copy_of
from pacha.media.subscriber import MediaSubscriber
from pacha.media.tables import open_own_file as open_media_file
from pacha.models.adapters import ADAPTERS as MODELS_ADAPTERS
from pacha.models.local_models import MODELS_FOLDER
from pacha.models.ports import ModelsPorts
from pacha.models.service import Models
from pacha.models.subscriber import ModelsSubscriber
from pacha.models.tables import open_own_file as open_models_file
from pacha.publication.subscriber import PublicationSubscriber
from pacha.publication.tables import open_own_file as open_publication_file
from pacha.shared_kernel.bus import ArrivedRecords, RecordBus, Subscriber, WaitingRecords
from pacha.shared_kernel.dtos import SharedFolder
from pacha.shared_kernel.enumerations import (
    FolderKind,
    RestartReason,
    TaskKind,
)
from pacha.shared_kernel.files import Module, OwnFile
from pacha.shared_kernel.identifiers import ComputerKeyId, PersonId, TaskId
from pacha.shared_kernel.services import (
    OUTBOX_FILE,
    FolderRule,
    RecordOutbox,
    TrustedClock,
    TypeFolderRule,
)
from pacha.shared_kernel.views import (
    AnswerView,
    AssignmentView,
    BatchView,
    CardView,
    ComputerView,
    DeploymentView,
    MediaView,
    OrganisationView,
    OwnerFile,
    PeopleView,
    StoreRoomView,
    SyncView,
    TimeLimitView,
)
from pacha.shared_kernel.work import BackgroundWork
from pacha.synchronisation.adapters import ADAPTERS as SYNCHRONISATION_ADAPTERS
from pacha.synchronisation.adapters.clock import MonotonicStopwatch
from pacha.synchronisation.adapters.coordinator_files import CoordinatorFiles
from pacha.synchronisation.adapters.disk_lock import OsDiskLock
from pacha.synchronisation.adapters.lock_marks import LockMarkFiles
from pacha.synchronisation.adapters.notaries import PACHA_NOTARIES, NotaryList, Rfc3161StampChecker
from pacha.synchronisation.adapters.rclone import RcloneStorageProvider
from pacha.synchronisation.automatic import AutomaticExchanges, FoundedMember, Synchronises
from pacha.synchronisation.domain import LocalSettings
from pacha.synchronisation.exchange_sources import (
    ExchangeParts,
    ExchangeServices,
    FolderList,
    FoundedExchange,
    NoExtraKeys,
    ThisComputersWaiting,
)
from pacha.synchronisation.exchange_store import ArrivalHistory
from pacha.synchronisation.media_upload import UploadParts
from pacha.synchronisation.ports import (
    SecretStore,
    StorageProviderPort,
    TimeSourceError,
)
from pacha.synchronisation.records import COORDINATOR_RECORD_TYPES as SYNC_COORDINATOR_TYPES
from pacha.synchronisation.role_matrix import ROLE_MATRIX
from pacha.synchronisation.room_ports import StoreNotices
from pacha.synchronisation.schedule import UrgentActs
from pacha.synchronisation.service import Collaborators, Synchronisation
from pacha.synchronisation.subscriber import SynchronisationSubscriber
from pacha.synchronisation.tables import open_own_file as open_synchronisation_file

if TYPE_CHECKING:
    from pacha.desktop_shell.ports import DiskLockPort as ShellDiskLockPort
    from pacha.desktop_shell.ports import ShellReadings

# CoreThread moved to core_thread.py, and every caller that imports it from here keeps working.
__all__ = ["CoreThread"]


class HoldsSubscriber(Protocol):
    """A module's subscriber, which offers the kernel's subscriber that the bus calls."""

    @property
    def subscriber(self) -> Subscriber:
        """The kernel's subscriber of the module."""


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
        notices: The Desktop shell's notices about the cloud store: the room, the record files and
            the media files that the check finds (UC-10 E3.2, E27.1, E20.1, E24.1).
        after_exchange: Where the module's wiring adds the start of its work once an exchange
            completed; every module of one composition shares the registry, which the core reads
            when the composition is done.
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
    work: BackgroundWork
    exchange: ExchangeServices
    storage: StorageProviderPort
    secrets: SecretStore
    releases: Releases
    apart: ThreadsApart
    rclone: RcloneNames | None
    notices: StoreNotices | None = None
    after_exchange: ExchangeStarts = field(default_factory=ExchangeStarts)


def _media_view(folder: Path) -> MediaView:
    # Media's view reads the sequences of a batch through Annotation's view and a camera's
    # deployments through the Field register's, since only their files keep them; every view
    # opens its file read-only (D-1057). Media's view looks for each medium's file in the
    # folder that Media's store uses, so the view and the store agree on what lies here.
    batches = BatchView(OwnerFile.of(folder, Module.ANNOTATION))
    deployments = DeploymentView(OwnerFile.of(folder, Module.FIELD_REGISTER))
    media = OwnerFile.of(folder, Module.MEDIA)
    return MediaView(media, batches, deployments, local_store=folder / MEDIA_STORE_FOLDER)


type ActFinder = Callable[[TaskId, dt.datetime], RestartReason | None]

RESTARTING_ACTS: Final[Mapping[TaskKind, ActFinder]] = MappingProxyType({})
"""For each kind of task, the reading that finds an act since the task stopped that makes its
retry start from the beginning.

Such an act anonymises, blanks, erases or marks the task's data (UC-50 V2.2). No module records
one yet, so the table is empty; the task that builds the first such act adds its view's reading
here as one line (C13 of D-1066)."""

type FactsFinder = Callable[[TaskId], OutsideFacts]

NO_OUTSIDE_FACTS: Final = OutsideFacts(None, None, None)
"""The facts of a task that no module holds, as the shell's port gives them."""

FACTS_OF_TASKS: Final[Mapping[TaskKind, FactsFinder]] = MappingProxyType({})
"""For each kind of task, the reading that gives what its module knows about a task of that kind.

These facts are the organisation's name and, for an upload, the days left at the storage's daily
limit and the room its photos take on this computer (UC-50 main.2). No module serves them through
a view yet, so the table is empty and every task shows none. The task that builds a kind's facts
adds its view's reading here as one line, such as the reading of an upload's days and room
(C13 of D-1066)."""


class ViewReadings:
    """Serves the Desktop shell's readings from the other modules' read-only views (D-1038).

    Until a module serves a reading, the planner's ruling of 18 November 2026 under D-1114 gives
    it an answer. A task gets the facts that no module holds, so the list of background work keeps
    answering, since the main journey follows its import there (UC-50). An evaluation's finished
    runs raise NotImplementedError, so only an evaluation's cancel warning answers 501.
    """

    def __init__(self, people: PeopleView) -> None:
        """Read through Synchronisation's people view.

        Args:
            people: The view of each person's roles in force.
        """
        self._people = people

    def access_in_force(self, person: PersonId) -> bool:
        """Tell whether a person still holds access, that is a role in force (UC-50 V3.1).

        Args:
            person: The person.

        Returns:
            True while she holds a role in force.
        """
        return bool(self._people.roles_in_force(person))

    def event_since(self, task: TaskId, kind: TaskKind, since: dt.datetime) -> RestartReason | None:
        """Find an act since a task stopped that makes its retry start from the beginning.

        Args:
            task: The task.
            kind: What the task does, which picks the reading of ``RESTARTING_ACTS``.
            since: When the task stopped, by PACHA's trusted time (D-371).

        Returns:
            The act's reason, or None when no reading covers the kind or none finds an act.
        """
        find = RESTARTING_ACTS.get(kind)
        return None if find is None else find(task, since)

    def facts_of(self, task: TaskId, kind: TaskKind) -> OutsideFacts:
        """Give what the module that runs a task knows about it and the shell does not keep.

        Args:
            task: The task.
            kind: What the task does, which picks the reading of ``FACTS_OF_TASKS``.

        Returns:
            The facts that the kind's reading gives, or ``NO_OUTSIDE_FACTS`` when no reading
            covers the kind.
        """
        find = FACTS_OF_TASKS.get(kind)
        return NO_OUTSIDE_FACTS if find is None else find(task)

    def time_of_finished_runs(self, evaluation: TaskId) -> dt.timedelta:
        """Refuse to give an evaluation's finished runs, since Models and datasets serves no view.

        The runs come from Models and datasets once its task builds evaluations (UC-32).

        Args:
            evaluation: The evaluation's task.

        Raises:
            NotImplementedError: Always.
        """
        del evaluation  # No view reads the runs.
        not_built("the finished runs of an evaluation")


def _annotation(parts: ComposedModule) -> Annotation:
    return Annotation(
        parts.own,
        outbox=HandingOutbox(parts.outbox, parts.bus),
        clock=parts.clock,
        key=parts.key,
        reads=PartitionViews(parts.own, OwnerViews.in_folder(parts.folder)),
        # A lock's marks live in the coordinators' folder of the store that the exchange reaches
        # (D-904, D-354), so a computer of no organisation answers that the store is unavailable.
        heartbeats=LockMarkFiles(parts.exchange.cloud, parts.exchange.folders),
        # The unsaved work lives in Annotation's own file, where no replay clears it (D-1050).
        work=LocalWorkTables(parts.own),
        people=parts.people,
        media=_media_view(parts.folder),
        # The take measures the folder that Media's store makes when the core opens, so the take
        # and Media's MediaStore.free_space measure one disk (UC-01 E5, D-593).
        store=ANNOTATION_ADAPTERS.local_store(parts.folder / MEDIA_STORE_FOLDER, parts.own),
        # Media lists the backups that still hold an erased text from the erasure's own row
        # (UC-45 V7.3, D-958).
        backups=ANNOTATION_ADAPTERS.backups(parts.own),
        # The consensus rule gives a batch's limit, and the tasks that derive the state of a
        # field serve it. Until then no limit is known, so no take is refused for one (D-901).
        limits=None,
        # A specialist's escalation takes the days of her role grant while it is in force, which
        # Synchronisation's file holds and the trusted clock dates (D-270, D-278, D-1038).
        time_limits=TimeLimitView(OwnerFile.of(parts.folder, Module.SYNCHRONISATION), parts.clock),
    )


def _synchronisation(parts: ComposedModule) -> Synchronisation:
    adapters = SYNCHRONISATION_ADAPTERS
    secrets = parts.secrets
    # The founding and the exchange reach one cloud store, so the files that a founding writes
    # are the ones that the exchange lists (D-263, D-583).
    exchange = FoundedExchange(
        ExchangeParts(
            own=parts.own,
            outbox=parts.outbox,
            bus=parts.bus,
            work=parts.work,
            clock=parts.clock,
            secrets=secrets,
            services=parts.exchange,
            outgoing=parts.folder / OUTGOING_FOLDER,
            notices=parts.notices,
            # The upload reads the card files through Media's view and writes a GPS photo's
            # shared copy with Media's own function, so both modules make the same bytes
            # (D-881, C14 of D-1066). It sends on a thread of its own (D-1059).
            uploads=UploadParts(
                media=_media_view(parts.folder), shared_copy_of=shared_copy_of, apart=parts.apart
            ),
        )
    )
    collaborators = Collaborators(
        storage=parts.storage,
        secrets=secrets,
        clock=parts.clock,
        settings=LocalSettings(adapters.interface_locale()),
        outbox=parts.outbox,
        bus=parts.bus,
        assignments=AssignmentView(OwnerFile.of(parts.folder, Module.ANNOTATION)),
        disk_lock=OsDiskLock(parts.folder),
        exchange=exchange,
        activity=PersonActivityNotBuilt(),
        waiting=ThisComputersWaiting(parts.own, parts.outbox, parts.exchange.folders, secrets),
    )
    return Synchronisation(parts.own, collaborators)


def _field_register(parts: ComposedModule) -> FieldRegister:
    adapters = REGISTER_ADAPTERS
    store = adapters.secret_store()
    # The client app's second copy lives in the coordinators' folder of the store that the
    # exchange reaches, which only coordinators open (D-354, D-677).
    folder = adapters.coordinators_folder(
        CoordinatorFiles(parts.exchange.cloud, parts.exchange.folders)
    )
    ports = RegisterPorts(
        outbox=HandingOutbox(parts.outbox, parts.bus),
        clock=parts.clock,
        key=parts.key,
        organisations=OrganisationView(OwnerFile.of(parts.folder, Module.SYNCHRONISATION)),
        cards=CardView(OwnerFile.of(parts.folder, Module.MEDIA)),
        confirmed_times=_media_view(parts.folder),
        media=_media_view(parts.folder),
        people=parts.people,
        answers=AnswerView(OwnerFile.of(parts.folder, Module.ANNOTATION)),
        photo_names=_media_view(parts.folder),
        epicollect=adapters.epicollect(EpicollectParts(parts.own, store, folder), adapters.address),
        secrets=store,
        coordinators_folder=folder,
    )
    return FieldRegister(parts.own, ports)


def _models(parts: ComposedModule) -> Models:
    unbuilt = ModelsPartsNotBuilt()
    ports = ModelsPorts(
        outbox=HandingOutbox(parts.outbox, parts.bus),
        clock=parts.clock,
        key=parts.key,
        organisations=OrganisationView(OwnerFile.of(parts.folder, Module.SYNCHRONISATION)),
        source=MODELS_ADAPTERS.source(parts.folder / MODELS_FOLDER),
        cloud=unbuilt,
        room=_media_view(parts.folder),
        cloud_files=unbuilt,
        scopes=unbuilt,
        runs=unbuilt,
        values=unbuilt,
        hardware=unbuilt,
        people=parts.people,
        datasets=unbuilt,
    )
    return Models(parts.own, ports)


def _media(parts: ComposedModule) -> MediaService:
    organisations = OrganisationView(OwnerFile.of(parts.folder, Module.SYNCHRONISATION))
    register = OwnerFile.of(parts.folder, Module.FIELD_REGISTER)
    store = MEDIA_ADAPTERS.media_store(parts.folder / MEDIA_STORE_FOLDER, recorded_paths(parts.own))
    cloud = SignedInMediaCloud(parts.rclone, parts.exchange.folders)
    ports = MediaPorts(
        outbox=HandingOutbox(parts.outbox, parts.bus),
        clock=parts.clock,
        key=parts.key,
        source=MEDIA_ADAPTERS.source_folder(),
        store=store,
        work=parts.work,
        visits=MEDIA_ADAPTERS.card_visits(RegisterViews.over(register), organisations),
        cloud=cloud,
        organisations=organisations,
        destination=SignedInBackupPlaces(parts.rclone, parts.exchange.folders, parts.folder),
        # Models and the shell own a card's run and import task; Media reads their views (D-1057).
        card_work=MEDIA_ADAPTERS.card_work(parts.folder),
        # Annotation decides when a take counts and when its assignment ends, so Media reads
        # both through Annotation's views, opened read-only (D-1057; UC-01 main.4).
        assignments=AnnotationAssignments(
            AssignmentView(OwnerFile.of(parts.folder, Module.ANNOTATION)),
            BatchView(OwnerFile.of(parts.folder, Module.ANNOTATION)),
        ),
        changes=MediaPartsNotBuilt(),
        # Synchronisation registers each computer's key with its person, so Media reads whose
        # computer this is through its view, opened read-only (D-1057; UC-07 main.4).
        computers=ComputerView(OwnerFile.of(parts.folder, Module.SYNCHRONISATION)),
        people=parts.people,
        cloud_holdings=SyncView(OwnerFile.of(parts.folder, Module.SYNCHRONISATION)),
    )
    # The check of the cloud store follows each completed exchange on a thread apart (UC-10 E20.1).
    start = store_check_start(parts.own, ports, cloud, parts.apart, parts.notices)
    parts.after_exchange.add(start)
    return MediaService(parts.own, ports)


def _desktop_shell(parts: ComposedModule) -> DesktopShell:
    disk_lock: ShellDiskLockPort = ShellDiskLock(OsDiskLock(parts.folder))
    readings: ShellReadings = ViewReadings(parts.people)
    return DesktopShell(
        parts.own,
        parts.clock,
        disk_lock,
        readings,
        people=parts.people,
        pending_work=PendingWorkNotBuilt(parts.folder),
        search=SearchNotBuilt(parts.folder),
        releases=parts.releases,
    )


@dataclass(frozen=True, slots=True)
class ModuleWiring:
    """How the start-up composes one module.

    Attributes:
        open_file: Opens the module's own file in the data folder.
        subscriber: Makes the module's subscriber over its own file.
        service: Makes the module's service from its composed parts.
        adapters: The module's table of ports and adapters, or None while it has none.
    """

    open_file: Callable[[Path], AbstractContextManager[Any]]
    subscriber: Callable[[Any], HoldsSubscriber]
    service: Callable[[ComposedModule], object]
    adapters: object | None = None


WIRING: Final[Mapping[Module, ModuleWiring]] = MappingProxyType(
    {
        Module.SYNCHRONISATION: ModuleWiring(
            open_synchronisation_file,
            SynchronisationSubscriber,
            _synchronisation,
            SYNCHRONISATION_ADAPTERS,
        ),
        Module.ANNOTATION: ModuleWiring(
            open_annotation_file, AnnotationSubscriber, _annotation, ANNOTATION_ADAPTERS
        ),
        Module.MODELS: ModuleWiring(open_models_file, ModelsSubscriber, _models),
        Module.FIELD_REGISTER: ModuleWiring(
            open_field_register_file,
            FieldRegisterSubscriber,
            _field_register,
            REGISTER_ADAPTERS,
        ),
        Module.MEDIA: ModuleWiring(open_media_file, MediaSubscriber, _media, MEDIA_ADAPTERS),
        Module.PUBLICATION: ModuleWiring(
            open_publication_file, PublicationSubscriber, publication_wiring
        ),
        Module.DESKTOP_SHELL: ModuleWiring(
            open_desktop_shell_file, DesktopShellSubscriber, _desktop_shell
        ),
    },
)
"""One row per module: its file, its subscriber, its service and its adapters.

The bus subscribes the modules in this order. Its catch-up brings each subscriber up to the last
arrived record before it starts the next, so Synchronisation and membership comes first: its
subscriber writes the grants that Annotation's consensus rule reads (D-947).
"""


def _subscribers(people: PeopleView) -> dict[Module, Callable[[Any], HoldsSubscriber]]:
    """Give the maker of each module's subscriber over its own file, in the order of ``WIRING``.

    Annotation's consensus rule reads the experts on hand when each answer arrived, through the
    people view that only the start holds, so its maker takes that view (D-273, D-947).

    Args:
        people: The read-only view of Synchronisation and membership's people.

    Returns:
        One maker per module of ``WIRING``.
    """
    return {
        **{module: wiring.subscriber for module, wiring in WIRING.items()},
        Module.ANNOTATION: AnnotationSubscriber.reading_people(people),
    }


FOLDER_TABLE: Final[Mapping[str, FolderKind]] = MappingProxyType(
    dict.fromkeys(
        sorted(REGISTER_COORDINATOR_TYPES | MEDIA_COORDINATOR_TYPES | SYNC_COORDINATOR_TYPES),
        FolderKind.COORDINATORS_FOLDER,
    )
)
"""The folder of each record type that the shared folder must not hold, from every module's list.

The Field register lists its records for coordinators, which carry such values as a station's
exact position, its location's name (D-874) and who set up a deployment. Media lists the protected
backup password (D-861). Synchronisation lists the removal of a misplaced copy, which names a
file of the coordinators' folder (D-970), and the removal of accesses, which names who could open
such a folder (D-877). Only coordinators read the coordinators' folder (D-354). A module that
restricts a type adds its list here (C13 of D-1066)."""


def folder_rule_of(folders: Mapping[FolderKind, SharedFolder]) -> FolderRule:
    """Give the outbox's folder rule over the organisation's folders.

    The running core files each record by this rule once this computer founded or joined, since
    ``OneFolder`` would send the private records to the shared folder (D-354).

    Args:
        folders: The organisation's folders by kind, the shared and the coordinators' folders
            among them.

    Returns:
        The rule that sends each type of ``FOLDER_TABLE`` to its folder and every other record to
        the shared folder.
    """
    return TypeFolderRule(folders, FOLDER_TABLE)


@dataclass(frozen=True, slots=True)
class KernelPorts:
    """The parts of the shared kernel that Synchronisation and membership serves.

    A running PACHA gives no history, and the bus then reads the one that the exchange of
    Synchronisation and membership keeps in its own file. A test gives a history it arranged.

    Attributes:
        arrived: The records that arrived on this computer, in arrival order (D-1091); None for
            the exchange's history.
        waiting: The records of this computer that have not arrived yet; None for the exchange's
            history.
        folders: The rule that names the folder of each new record; the running core passes
            ``folder_rule_of`` over the organisation's folders.
        clock: The time that PACHA trusts, which the organisation's storage states (D-371).
        key: This computer's key by its full fingerprint, which every record names (D-580). A
            core whose key follows the secure store reads it from ``KeyInForce`` instead.
    """

    arrived: ArrivedRecords | None
    waiting: WaitingRecords | None
    folders: FolderRule
    clock: TrustedClock
    key: ComputerKeyId


NO_COMPUTER_KEY: Final = ComputerKeyId("")
"""The key of a computer that has founded or joined no organisation, and so holds no key.

A record names its computer's key by the key's fingerprint of 64 hexadecimal digits (D-580), and
``Record`` refuses this empty text by that pattern. A module reads the trusted time before it
makes a record, and a module composed without a key gets a clock that refuses, so an act answers
503 before the key matters."""

BEFORE_SYNCHRONISATION: Final = KernelPorts(
    None, None, NoRecordFileRead(), NoTrustedTime(), NO_COMPUTER_KEY
)
"""The kernel's ports of a core that reaches no storage, as the tests compose it.

The bus reads the exchange's history. The folder rule and the clock refuse, since no storage
gives a folder or states the time (D-371). The running core composes its own ports instead."""

OUTGOING_FOLDER: Final = "outgoing"
"""The folder of PACHA's data folder where a packed record file waits until the store holds it."""

_HAND_BACK_OVERDUE: Final = "hand_back_overdue_assignments"
"""The catalog's name of PACHA's hand-back, which the enforcement point reads (S1 of D-1061)."""

NO_STORE_SIGNED_IN: Final = ExchangeServices(
    cloud=NoStoreSignedIn(),
    folders=FolderList(()),
    notary=NotaryList.from_table(PACHA_NOTARIES, MonotonicStopwatch()),
    stamps=Rfc3161StampChecker.from_table(PACHA_NOTARIES),
    extra_keys=NoExtraKeys(),
    time=NoTrustedTime(),
)
"""The exchange's services of a core that reaches no store: PACHA's notaries, and nothing else.

Every call to the store raises CloudStoreError, as a store that does not answer does, so a
founding stops at its folders and answers 503 (UC-46 E4). ``synchronise`` then answers 503 for
another reason: a computer of no organisation has no store to exchange with. The empty folder
list keeps an exchange from calling the store at all. The running core builds its own list of
notaries once, so the pause of 15 seconds holds for its whole process (D-371)."""


def _bus_of(
    ports: KernelPorts,
    exchange: ExchangeServices,
    own: OwnFile,
    outbox: RecordOutbox,
    secrets: SecretStore,
) -> RecordBus:
    """Make the bus over the history that the ports give, or over the exchange's own history."""
    arrived = ArrivalHistory(own) if ports.arrived is None else ports.arrived
    waiting = ports.waiting
    if waiting is None:
        waiting = ThisComputersWaiting(own, outbox, exchange.folders, secrets)
    return RecordBus(arrived, waiting)


@dataclass(frozen=True, slots=True)
class SignedInParts:
    """The parts that the store, the clock and this computer's key give the core.

    Attributes:
        ports: The kernel's history, folder rule and clock.
        exchange: The services outside PACHA that the exchange uses (D-583).
        keys: This computer's key at each call (D-580).
        storage: Synchronisation and membership's storage provider, over the exchange's store.
        secrets: The operating system's secure store (D-885).
        rclone: Names each path of the store as rclone reaches it; None when no rclone runs.
    """

    ports: KernelPorts
    exchange: ExchangeServices
    keys: KeyInForce
    storage: StorageProviderPort
    secrets: SecretStore
    rclone: RcloneNames | None = None


type PartsOf = Callable[[OwnFile], SignedInParts]
"""Makes the signed-in parts over Synchronisation and membership's own file, once it is open."""


@dataclass(frozen=True, slots=True)
class _Shared:  # pylint: disable=too-many-instance-attributes  # One field per part a service shares.
    """What every composition of the services shares, since the files stay open across them."""

    files: Mapping[Module, Any]
    outbox: RecordOutbox
    bus: RecordBus
    changes: ListChanges
    folder: Path
    people: PeopleView
    work: BackgroundWork
    signed: SignedInParts
    releases: Releases
    apart: ThreadsApart = field(default_factory=ThreadsApart)

    def services(self, key: KeyRead) -> "Composed":
        """Make each module's service with what the core read of this computer's key.

        Args:
            key: The key in force, None before this computer founded or joined, or why the
                secure store did not give it.

        Returns:
            The service of each module, with the key that they name.
        """
        signed = self.signed
        others = clock_of_others(key, signed.ports.clock)
        made: dict[Module, object] = {}
        after = ExchangeStarts()
        for module, wiring in WIRING.items():
            made[module] = wiring.service(
                ComposedModule(
                    module,
                    self.files[module],
                    self.outbox,
                    self.bus,
                    wiring.adapters,
                    self.changes,
                    signed.ports.clock if module is Module.SYNCHRONISATION else others,
                    self.folder,
                    self.people,
                    key if isinstance(key, str) else NO_COMPUTER_KEY,
                    self.work,
                    signed.exchange,
                    signed.storage,
                    signed.secrets,
                    self.releases,
                    self.apart,
                    signed.rclone,
                    ShellStoreNotices(self.files[Module.DESKTOP_SHELL], signed.ports.clock),
                    after,
                )
            )
        return Composed(key, MappingProxyType(made), after.made())


@dataclass(frozen=True, slots=True)
class Composed:
    """The services of one composition and the key that they name.

    Attributes:
        key: This computer's key, None before it founded or joined an organisation, or why the
            secure store did not give it.
        services: The service of each module.
        after_exchange: The starts that follow a completed exchange, as the modules added them.
    """

    key: KeyRead
    services: Mapping[Module, object]
    after_exchange: tuple[Callable[[], object], ...] = ()


def _fixed_parts(ports: KernelPorts, exchange: ExchangeServices) -> PartsOf:
    def parts_of(own: OwnFile) -> SignedInParts:
        del own  # The fixed parts read no file.
        storage = RcloneStorageProvider(
            exchange.cloud, (), drives=SYNCHRONISATION_ADAPTERS.network_drives()
        )
        secrets = SYNCHRONISATION_ADAPTERS.secret_store()
        return SignedInParts(ports, exchange, FixedKey(ports.key), storage, secrets)

    return parts_of


def _exchanges_of(exchange: Synchronises, shared: _Shared) -> AutomaticExchanges:
    """Make the exchanges that nobody asks for, with the listener that notes each urgent act."""
    urgent = UrgentActs()
    shared.bus.listen(urgent)
    signed = shared.signed
    return AutomaticExchanges(
        exchange=exchange,
        # The member reads this computer's key from the core's one secure store (D-885).
        member=FoundedMember(shared.files[Module.SYNCHRONISATION], signed.secrets),
        clock=signed.ports.clock,
        urgent=urgent,
    )


class Core:
    """The composed core: one service per module behind the one enforcement point.

    Only the thread that opened the core may call it, as the bus requires. A founding makes this
    computer's key while the core runs, so the core reads the key before each call. The core
    makes the services again when the key changed, or when the secure store answers after a
    silence (D-580, D-885). Time alone ends a kept answer's days in the register's «Papelera»,
    and no record arrives at that moment, so the core erases the due answers at each start, once
    every subscriber has caught up, and again before each call. Every reader of the register's
    file reads it within a call, so none sees a text past its days, even after days in the system
    tray (D-968, D-1060).
    """

    def __init__(
        self,
        shared: _Shared,
        composed: Composed,
        enforcement: EnforcementPoint,
        recycle_bin: RecycleBin,
        closing: ExitStack,
    ) -> None:
        """Keep the parts that ``Core.compose`` makes, and make the automatic exchanges over them.

        Args:
            shared: What every composition of the services shares.
            composed: The services of the key in force at the start.
            enforcement: The one enforcement point (D-190).
            recycle_bin: The register's «Papelera», which erases the kept answers past its days.
            closing: What closes the module files and the outbox.
        """
        self._shared = shared
        self._composed = composed
        self._enforcement = enforcement
        self._closing = closing
        self._recycle_bin = recycle_bin
        self.exchanges: Final = _exchanges_of(
            SynchronisationInForce(self._services_in_force), shared
        )
        """The exchanges that the clock, an urgent act and the closing start (D-565)."""
        self.apart: Final = shared.apart
        """The threads of long work, whose steps ``CoreThread`` runs on the core's thread."""

    @classmethod
    def open(
        cls,
        folder: Path,
        ports: KernelPorts,
        changes: ListChanges,
        exchange: ExchangeServices = NO_STORE_SIGNED_IN,
        running: Version = UNBUILT,
    ) -> Self:
        """Open every module's file in the data folder and compose the services with fixed parts.

        Args:
            folder: PACHA's data folder, which holds one file per module and the outbox.
            ports: The history, the folder rule, the clock and this computer's key, which
                Synchronisation and membership serves.
            changes: Where the Desktop shell names each list that changed.
            exchange: The services outside PACHA that the exchange uses; by default PACHA's
                notaries and their roots, with no store, no folder and no trusted time.
            running: The version of PACHA that runs, as ``compose`` takes it.

        Returns:
            The core, with every subscriber caught up from its checkpoint.
        """
        return cls.compose(folder, changes, _fixed_parts(ports, exchange), running)

    @classmethod
    def compose(
        cls, folder: Path, changes: ListChanges, parts_of: PartsOf, running: Version = UNBUILT
    ) -> Self:
        """Open every module's file in the data folder and compose the services.

        Args:
            folder: PACHA's data folder, which holds one file per module and the outbox.
            changes: Where the Desktop shell names each list that changed.
            parts_of: Makes the parts that the store, the clock and the key give, over
                Synchronisation and membership's own file.
            running: The version of PACHA that runs, which the window handed the core at its
                launch (S9 of D-1061); a core that no installer started counts as the first.

        Returns:
            The core, with every subscriber caught up from its checkpoint and the register's
            kept answers past their days in «Papelera» erased.
        """
        folder.mkdir(parents=True, exist_ok=True)
        with ExitStack() as closing:
            files = {
                module: closing.enter_context(wiring.open_file(folder))
                for module, wiring in WIRING.items()
            }
            # The clock and the kept folder live in Synchronisation's file, so its parts come
            # after the files open, and the outbox, whose rule reads the folder, after them.
            signed = parts_of(files[Module.SYNCHRONISATION])
            outbox = closing.enter_context(RecordOutbox(folder / OUTBOX_FILE, signed.ports.folders))
            # The view dates a reading of a dated grant by the trusted clock of Synchronisation
            # and membership, so a specialist's role ends at its end date (D-278, D-371).
            people = PeopleView(OwnerFile.of(folder, Module.SYNCHRONISATION), signed.ports.clock)
            # PACHA checks the time when it opens (D-371). An offline start goes on.
            with suppress(TimeSourceError):
                signed.exchange.time.check()
            # The bus reads the history from Synchronisation's own file (D-1057, D-1091).
            bus = _bus_of(
                signed.ports, signed.exchange, files[Module.SYNCHRONISATION], outbox, signed.secrets
            )
            for module, subscriber in _subscribers(people).items():
                bus.subscribe(subscriber(files[module]).subscriber)
            # Every module lists its long work through the shell's file, which only the shell's
            # code writes, so every file opens before the first service is made (D-1057, D-1059).
            work = ShellWork(files[Module.DESKTOP_SHELL], signed.ports.clock)
            shared = _Shared(
                files,
                outbox,
                bus,
                changes,
                folder,
                people,
                work,
                signed,
                releases_while(closing, folder, work, running),
            )
            # The threads of long work stop before the files close, since their steps write them.
            closing.callback(shared.apart.close)
            bus.catch_up()
            return cls(
                shared,
                # The key comes after the catch-up, which may replay the founding records it reads.
                shared.services(key_in_force(signed.keys, None)),
                # The point reads the store's state from Synchronisation's file, opened
                # read-only, so that a full store refuses an act before it saves (D-594, D-1057).
                EnforcementPoint(
                    ROLE_MATRIX,
                    people,
                    LoggedRefusals(),
                    StoreRoomView(OwnerFile.of(folder, Module.SYNCHRONISATION)),
                ),
                # The bin needs no key, since its erasure writes no record (D-580, D-1056).
                started_bin(folder, files[Module.FIELD_REGISTER], signed.ports.clock),
                closing.pop_all(),
            )

    def call(self, operation: Operation, checked: OperationInput) -> object:
        """Run one operation for its actor, after the enforcement point admits the act.

        Args:
            operation: The operation.
            checked: Its input, checked at the boundary.

        Returns:
            What the operation returns.
        """
        services = self._services_in_force()
        arguments = operation.arguments_of(checked)
        actor = cast("PersonId | None", arguments.get(operation.actor or ""))
        self._enforcement.admit(operation.name, actor, arguments)
        erase_due(self._recycle_bin)
        return operation.method(services[operation.module], **arguments)

    def hand_back_overdue_assignments(self) -> None:
        """Hand back each assignment whose time limit has passed, at the trusted time.

        The clock's tick calls it after each exchange that completed (UC-05 V4.1, UC-19 E5.1).
        The act passes the one enforcement point, so a store that refuses writes or counts as full
        stops it, as it stops a person's hand-back (D-190, D-594). A core without a trusted time
        hands back nothing either, since no computer's clock decides when a limit passes (D-371,
        TC-16). Before this computer's key has a person, Annotation writes nothing.
        """
        services = self._services_in_force()
        try:
            self._enforcement.admit(_HAND_BACK_OVERDUE, None)
            now = self._shared.signed.ports.clock.now()
        except (CloudNeeded, TimeSourceError):
            # The next completed exchange tries again, so a refusal here is no failure.
            return
        cast("Annotation", services[Module.ANNOTATION]).hand_back_overdue_assignments(now)

    def start_after_exchange(self) -> None:
        """Start the work that each module owes after an exchange that completed.

        The clock's tick calls it, so Media's check of the cloud store follows each exchange of a
        coordinator's computer (UC-10 E20.1). Each start runs its work apart.
        """
        # A founding that made the key, or a secure store that answers again, leaves the composition
        # without it, and the composition holds the starts, so the call refreshes it first (D-580,
        # D-885).
        self._services_in_force()
        for start in self._composed.after_exchange:
            start()

    def _services_in_force(self) -> Mapping[Module, object]:
        key = key_in_force(self._shared.signed.keys, self._composed.key)
        if key != self._composed.key:
            # A founding made the key in an earlier call, or the secure store answers again, so
            # every later record names the key (D-580, D-885).
            self._composed = self._shared.services(key)
        return self._composed.services

    def close(self) -> None:
        """Close the module files and the outbox."""
        self._closing.close()
