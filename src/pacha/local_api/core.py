"""The core's composition: each module's file, subscriber and service, with the outbox and the bus.

The start-up opens every module's own file in the data folder (D-1057), subscribes each module's
subscriber to the bus (D-1056), lets every subscriber catch up from its checkpoint (C52 of D-1079)
and makes each service. ``WIRING`` holds one row per module, and each module's table of ports and
adapters joins its row, so a service that gains a store or an adapter changes one line here
(C13 of D-1066). One thread opens the files and runs every call, because the bus and Python's
SQLite connections refuse any other thread.
"""

import asyncio
import datetime as dt
from collections.abc import Callable, Iterable, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from contextlib import AbstractContextManager, ExitStack
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType, TracebackType
from typing import TYPE_CHECKING, Any, Final, NoReturn, Protocol, Self, cast

from pacha.annotation.adapters import LocalStoreDisk, OwnerViews, PartitionViews
from pacha.annotation.service import Annotation
from pacha.annotation.subscriber import AnnotationSubscriber
from pacha.annotation.tables import open_own_file as open_annotation_file
from pacha.desktop_shell.changes import ListChanges
from pacha.desktop_shell.domain import OutsideFacts
from pacha.desktop_shell.service import DesktopShell
from pacha.desktop_shell.subscriber import DesktopShellSubscriber
from pacha.desktop_shell.tables import open_own_file as open_desktop_shell_file
from pacha.desktop_shell.work import ShellWork
from pacha.field_register.ports import RegisterPorts
from pacha.field_register.records import COORDINATOR_RECORD_TYPES as REGISTER_COORDINATOR_TYPES
from pacha.field_register.service import FieldRegister
from pacha.field_register.subscriber import FieldRegisterSubscriber
from pacha.field_register.tables import open_own_file as open_field_register_file
from pacha.local_api.enforcement import EnforcementPoint, LoggedRefusals
from pacha.local_api.media_stand_ins import (
    BackupPlacesNotBuilt,
    MediaCloudNotBuilt,
    MediaPartsNotBuilt,
)
from pacha.local_api.operations import Operation, OperationInput
from pacha.local_api.stand_ins import (
    AnnotationPartsNotBuilt,
    EpicollectNotBuilt,
    FieldRegisterPartsNotBuilt,
    ModelsPartsNotBuilt,
    PendingWorkNotBuilt,
    SearchNotBuilt,
    SecretPlacesNotBuilt,
    not_built,
)
from pacha.media.adapters import ADAPTERS as MEDIA_ADAPTERS
from pacha.media.adapters import AnnotationAssignments
from pacha.media.ports import MediaPorts
from pacha.media.records import COORDINATOR_RECORD_TYPES as MEDIA_COORDINATOR_TYPES
from pacha.media.service import MediaService
from pacha.media.subscriber import MediaSubscriber
from pacha.media.tables import open_own_file as open_media_file
from pacha.models.ports import ModelsPorts
from pacha.models.service import Models
from pacha.models.subscriber import ModelsSubscriber
from pacha.models.tables import open_own_file as open_models_file
from pacha.publication.service import Publication
from pacha.publication.subscriber import PublicationSubscriber
from pacha.publication.tables import open_own_file as open_publication_file
from pacha.shared_kernel.bus import (
    Arrival,
    ArrivedRecords,
    RecordBus,
    Subscriber,
    WaitingRecord,
    WaitingRecords,
)
from pacha.shared_kernel.dtos import SharedFolder
from pacha.shared_kernel.enumerations import DiskLockState, FolderKind, RestartReason, TaskKind
from pacha.shared_kernel.files import Module, OwnFile
from pacha.shared_kernel.identifiers import (
    ComputerKeyId,
    MessageId,
    PersonId,
    TaskId,
)
from pacha.shared_kernel.records import Record
from pacha.shared_kernel.services import (
    OUTBOX_FILE,
    FolderRule,
    RecordOutbox,
    TrustedClock,
    TypeFolderRule,
    Withdrawal,
)
from pacha.shared_kernel.values import ArrivalKey
from pacha.shared_kernel.views import (
    AnswerView,
    AssignmentView,
    BatchView,
    ComputerView,
    MediaView,
    OrganisationView,
    OwnerFile,
    PeopleView,
)
from pacha.shared_kernel.work import BackgroundWork
from pacha.synchronisation.adapters import ADAPTERS as SYNCHRONISATION_ADAPTERS
from pacha.synchronisation.adapters.clock import MonotonicStopwatch
from pacha.synchronisation.adapters.disk_lock import OsDiskLock
from pacha.synchronisation.adapters.lock_marks import LockMarkFiles
from pacha.synchronisation.adapters.notaries import NotaryList, Rfc3161StampChecker
from pacha.synchronisation.adapters.rclone import RcloneStorageProvider
from pacha.synchronisation.domain import LocalSettings
from pacha.synchronisation.exchange_sources import (
    ExchangeParts,
    ExchangeServices,
    FolderList,
    FoundedExchange,
    NoCountersignedKeys,
    ThisComputersWaiting,
)
from pacha.synchronisation.exchange_store import ArrivalHistory
from pacha.synchronisation.ports import CloudStoreError, StoredFile, TimeSourceError
from pacha.synchronisation.role_matrix import ROLE_MATRIX
from pacha.synchronisation.service import Collaborators, Synchronisation
from pacha.synchronisation.subscriber import SynchronisationSubscriber
from pacha.synchronisation.tables import open_own_file as open_synchronisation_file

if TYPE_CHECKING:
    from pacha.desktop_shell.ports import DiskLockPort as ShellDiskLockPort
    from pacha.desktop_shell.ports import ShellReadings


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


def _made_without_parts(service: Callable[[], object]) -> Callable[[ComposedModule], object]:
    """Make a service whose class takes no part yet, since its first task adds the constructor."""

    def make(parts: ComposedModule) -> object:
        del parts  # The service's class takes no store, outbox or adapter yet.
        return service()

    return make


class ShellDiskLock:
    """Serves the Desktop shell's disk-lock port with the disk lock of Synchronisation.

    Both modules read the one lock of the disk that holds PACHA's data (D-959). A module never
    imports another module's adapter (C14 of D-1066), so the start joins the two here.
    """

    def __init__(self, lock: OsDiskLock) -> None:
        """Wrap Synchronisation's disk lock.

        Args:
            lock: The lock of the data folder's disk.
        """
        self._lock = lock

    def check_lock(self) -> DiskLockState:
        """Read the lock's state, as the shell does when PACHA opens (UC-50 V3.1).

        Returns:
            The state of the disk's lock.
        """
        return self._lock.state()


class LocalStoreWithoutErasure:
    """Serves Annotation's local store: the free room of its disk, and no erasure of a text yet.

    ``LocalStore`` also drops a message's text from this computer when a coordinator erases it
    (UC-45 V7.3), which no task has built. That call raises NotImplementedError, so the local API
    answers 501, while a take reads the room through the disk's adapter. The task of
    ``erase_message_text`` gives the adapter its method and replaces this class in
    ``_annotation``.
    """

    def __init__(self, disk: LocalStoreDisk) -> None:
        """Read the room through Annotation's adapter of the disk.

        Args:
            disk: The adapter of the disk that holds the local store.
        """
        self._disk = disk

    def free_bytes(self) -> int:
        """Give the free bytes of the local store's disk.

        Returns:
            The bytes that this computer's user may still write there.
        """
        return self._disk.free_bytes()

    def drop_text(self, message: MessageId) -> None:
        """Refuse to drop a message's text, since no task has built the erasure.

        Args:
            message: The message.

        Raises:
            NotImplementedError: Always.
        """
        del message  # No store drops the text yet.
        not_built("the erasure of a message's text from the local store")


def _media_view(folder: Path) -> MediaView:
    # Media's view reads the sequences of a batch through Annotation's view, since only
    # Annotation's file keeps them; both open their files read-only (D-1057).
    batches = BatchView(OwnerFile.of(folder, Module.ANNOTATION))
    return MediaView(OwnerFile.of(folder, Module.MEDIA), batches)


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


def _no_store(path: str) -> NoReturn:
    message = f"no storage is signed in on this computer, so PACHA cannot reach {path!r}"
    raise CloudStoreError(message)


class NoStoreSignedIn:
    """The cloud store of a computer on which nobody has signed in to a storage yet.

    rclone reaches the organisation's storage through a remote that the person's sign-in
    configures (D-263, D-772), and no task builds the sign-in yet. Until then every call finds no
    store and raises CloudStoreError, as a store that does not answer does, so an act writes
    nothing outside PACHA's files.
    """

    def write_file(self, path: str, content: bytes) -> None:
        """Refuse to write a file, since no store is reached.

        Args:
            path: The file's path from the store's root.
            content: The file's bytes.

        Raises:
            CloudStoreError: Always.
        """
        del content  # No store keeps the bytes.
        _no_store(path)

    def read_file(self, path: str) -> bytes:
        """Refuse to read a file, since no store is reached.

        Args:
            path: The file's path from the store's root.

        Raises:
            CloudStoreError: Always.
        """
        _no_store(path)

    def list_files(self, folder: str) -> list[StoredFile]:
        """Refuse to list a folder, since no store is reached.

        Args:
            folder: The folder's path from the store's root.

        Raises:
            CloudStoreError: Always.
        """
        _no_store(folder)

    def remove_file(self, path: str) -> None:
        """Refuse to remove a file, since no store is reached.

        Args:
            path: The file's path from the store's root.

        Raises:
            CloudStoreError: Always.
        """
        _no_store(path)

    def make_folder(self, path: str) -> None:
        """Refuse to create a folder, since no store is reached.

        Args:
            path: The folder's path from the store's root.

        Raises:
            CloudStoreError: Always.
        """
        _no_store(path)

    def make_folders(self, parent: str, names: Sequence[str]) -> None:
        """Refuse to create folders under a parent, since no store is reached.

        Args:
            parent: The parent's path from the store's root.
            names: The names of the folders.

        Raises:
            CloudStoreError: Always.
        """
        del names  # No store creates the folders.
        _no_store(parent)

    def remove_folder(self, path: str) -> None:
        """Refuse to remove a folder, since no store is reached.

        Args:
            path: The folder's path from the store's root.

        Raises:
            CloudStoreError: Always.
        """
        _no_store(path)


class HandingOutbox:
    """Writes the records of an act to the outbox, then hands them to the bus.

    The outbox ports of Annotation, the Field register, Models and datasets and Media ask for both
    steps, so the author's computer shows the act at once (D-577, D-1056). The bus leaves the
    handing to the outbox's owner, Synchronisation and membership, whose service hands its own
    records after each append. The other four services never hand a record, so the start gives
    each of them this outbox.
    """

    def __init__(self, outbox: RecordOutbox, bus: RecordBus) -> None:
        """Join the core's one outbox and its one bus.

        Args:
            outbox: The outbox in PACHA's data folder.
            bus: The bus that holds every module's subscriber.
        """
        self._outbox = outbox
        self._bus = bus

    def append(self, *records: Record) -> None:
        """Write the records of one act, then hand them to the subscribers of their types.

        Args:
            *records: The records of the act, in the order the act made them.
        """
        self._outbox.append(*records)
        # The records reach the subscribers only after the outbox holds them, so every row that a
        # subscriber writes has its record on disk (D-577).
        self._bus.hand_on_waiting(records)

    def retract(self, records: list[Record]) -> Withdrawal:
        """Take back the records of a cancelled act that still wait, as Media's outbox port asks.

        Media deletes the rows of a cancelled import itself, so only the outbox changes here
        (UC-14 V15).

        Args:
            records: The records of the act, in the order the act made them.

        Returns:
            The records taken back and the records already sent, each in the order given.
        """
        return self._outbox.withdraw(records)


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
        work=AnnotationPartsNotBuilt(),
        people=parts.people,
        media=_media_view(parts.folder),
        # Until a task places the local store's folder, the data folder's disk stands in for the
        # disk that the store fills (UC-01 E5, D-593). That task passes the store's folder here,
        # so the take and Media's MediaStore.free_space measure one disk.
        store=LocalStoreWithoutErasure(LocalStoreDisk(parts.folder)),
        # The consensus rule gives a batch's limit, and the tasks that derive the state of a
        # field serve it. Until then no limit is known, so no take is refused for one (D-901).
        limits=None,
    )


def _synchronisation(parts: ComposedModule) -> Synchronisation:
    adapters = SYNCHRONISATION_ADAPTERS
    secrets = adapters.secret_store()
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
        )
    )
    collaborators = Collaborators(
        storage=RcloneStorageProvider(parts.exchange.cloud, ()),
        secrets=secrets,
        clock=parts.clock,
        settings=LocalSettings(adapters.interface_locale()),
        outbox=parts.outbox,
        bus=parts.bus,
        assignments=AssignmentView(OwnerFile.of(parts.folder, Module.ANNOTATION)),
        disk_lock=OsDiskLock(parts.folder),
        exchange=exchange,
    )
    return Synchronisation(parts.own, collaborators)


def _field_register(parts: ComposedModule) -> FieldRegister:
    unbuilt = FieldRegisterPartsNotBuilt()
    places = SecretPlacesNotBuilt()
    ports = RegisterPorts(
        outbox=HandingOutbox(parts.outbox, parts.bus),
        clock=parts.clock,
        key=parts.key,
        organisations=unbuilt,
        cards=unbuilt,
        confirmed_times=unbuilt,
        media=_media_view(parts.folder),
        people=parts.people,
        answers=AnswerView(OwnerFile.of(parts.folder, Module.ANNOTATION)),
        epicollect=EpicollectNotBuilt(),
        secrets=places,
        coordinators_folder=places,
    )
    return FieldRegister(parts.own, ports)


def _models(parts: ComposedModule) -> Models:
    unbuilt = ModelsPartsNotBuilt()
    ports = ModelsPorts(
        outbox=HandingOutbox(parts.outbox, parts.bus),
        clock=parts.clock,
        key=parts.key,
        organisations=OrganisationView(OwnerFile.of(parts.folder, Module.SYNCHRONISATION)),
        source=unbuilt,
        cloud=unbuilt,
        room=_media_view(parts.folder),
        cloud_files=unbuilt,
        scopes=unbuilt,
        runs=unbuilt,
    )
    return Models(parts.own, ports)


def _media(parts: ComposedModule) -> MediaService:
    unbuilt = MediaPartsNotBuilt()
    ports = MediaPorts(
        outbox=HandingOutbox(parts.outbox, parts.bus),
        clock=parts.clock,
        key=parts.key,
        source=MEDIA_ADAPTERS.source_folder(),
        store=unbuilt,
        work=parts.work,
        visits=unbuilt,
        cloud=MediaCloudNotBuilt(),
        organisations=OrganisationView(OwnerFile.of(parts.folder, Module.SYNCHRONISATION)),
        destination=BackupPlacesNotBuilt(),
        card_work=unbuilt,
        # Annotation decides when a take counts and when its assignment ends, so Media reads
        # both through Annotation's views, opened read-only (D-1057; UC-01 main.4).
        assignments=AnnotationAssignments(
            AssignmentView(OwnerFile.of(parts.folder, Module.ANNOTATION)),
            BatchView(OwnerFile.of(parts.folder, Module.ANNOTATION)),
        ),
        changes=unbuilt,
        # Synchronisation registers each computer's key with its person, so Media reads whose
        # computer this is through its view, opened read-only (D-1057; UC-07 main.4).
        computers=ComputerView(OwnerFile.of(parts.folder, Module.SYNCHRONISATION)),
    )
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
        Module.ANNOTATION: ModuleWiring(open_annotation_file, AnnotationSubscriber, _annotation),
        Module.SYNCHRONISATION: ModuleWiring(
            open_synchronisation_file,
            SynchronisationSubscriber,
            _synchronisation,
            SYNCHRONISATION_ADAPTERS,
        ),
        Module.MODELS: ModuleWiring(open_models_file, ModelsSubscriber, _models),
        Module.FIELD_REGISTER: ModuleWiring(
            open_field_register_file, FieldRegisterSubscriber, _field_register
        ),
        Module.MEDIA: ModuleWiring(open_media_file, MediaSubscriber, _media, MEDIA_ADAPTERS),
        Module.PUBLICATION: ModuleWiring(
            open_publication_file, PublicationSubscriber, _made_without_parts(Publication)
        ),
        Module.DESKTOP_SHELL: ModuleWiring(
            open_desktop_shell_file, DesktopShellSubscriber, _desktop_shell
        ),
    },
)
"""One row per module: its file, its subscriber, its service and its adapters."""


FOLDER_TABLE: Final[Mapping[str, FolderKind]] = MappingProxyType(
    dict.fromkeys(
        sorted(REGISTER_COORDINATOR_TYPES | MEDIA_COORDINATOR_TYPES), FolderKind.COORDINATORS_FOLDER
    )
)
"""The folder of each record type that the shared folder must not hold, from every module's list.

The Field register lists its records for coordinators, which carry such values as a station's
exact position, its location's name (D-874) and who set up a deployment. Media lists the protected
backup password (D-861). Only coordinators read the coordinators' folder (D-354). A module that
restricts a type adds its list here (C13 of D-1066)."""


def folder_rule_of(folders: Mapping[FolderKind, SharedFolder]) -> FolderRule:
    """Give the outbox's folder rule over the organisation's folders.

    No start-up calls this yet: the core still opens with ``BEFORE_SYNCHRONISATION``, whose folder
    rule refuses every record. The task that gives ``KernelPorts`` the real history and clock must
    pass this rule, since ``OneFolder`` would send the private records to the shared folder (D-354).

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
        folders: The rule that names the folder of each new record. The task that gives the
            real clock passes ``folder_rule_of`` over the organisation's folders.
        clock: The time that PACHA trusts, which the organisation's storage states (D-371).
        key: This computer's key by its full fingerprint, which every record names (D-580).
    """

    arrived: ArrivedRecords | None
    waiting: WaitingRecords | None
    folders: FolderRule
    clock: TrustedClock
    key: ComputerKeyId


class OrganisationFolderUnknownError(RuntimeError):
    """A record needs a shared folder before this computer founded or joined an organisation."""


class NoRecordFileRead:
    """The history of a computer that has read no record file yet.

    Synchronisation and membership reads the record files and the outbox into the bus's history
    once its exchange runs; until then no record has arrived, none waits, and no record has a
    folder, because no organisation is founded or joined on this computer.
    """

    def after(self, checkpoint: ArrivalKey | None) -> Iterable[Arrival]:
        """Give no record, since none arrived.

        Args:
            checkpoint: The subscriber's checkpoint.

        Returns:
            No arrival.
        """
        del checkpoint  # Every checkpoint lies after the empty history.
        return ()

    def count_through(self, checkpoint: ArrivalKey) -> int:
        """Count no record, since none arrived.

        Args:
            checkpoint: The subscriber's checkpoint.

        Returns:
            0.
        """
        del checkpoint  # The empty history counts nothing before any checkpoint.
        return 0

    def waiting(self) -> Iterable[WaitingRecord]:
        """Give no record, since none waits.

        Returns:
            No record.
        """
        return ()

    def folder_of(self, record: Record) -> SharedFolder:
        """Refuse to file a record, since no organisation gives this computer a folder.

        Args:
            record: The record to file.

        Raises:
            OrganisationFolderUnknownError: Always.
        """
        message = f"record {record.identifier} has no shared folder before an organisation exists"
        raise OrganisationFolderUnknownError(message)


class NoTrustedTime:
    """The trusted time of a computer that belongs to no organisation yet.

    PACHA takes the time from the replies of the organisation's storage and never from the
    computer's clock (D-371). Before an organisation exists, no storage states the time, so an
    act that dates something waits until Synchronisation and membership gives the real clock.
    """

    def now(self) -> dt.datetime:
        """Refuse to give a time, since no storage states one.

        Raises:
            TimeSourceError: Always.
        """
        message = "no storage states the time before this computer joins an organisation"
        raise TimeSourceError(message)


NO_COMPUTER_KEY: Final = ComputerKeyId("")
"""The key of a computer that has founded or joined no organisation, and so holds no key.

A record names its computer's key by the key's fingerprint of 64 hexadecimal digits (D-580), and
``Record`` refuses this empty text by that pattern. Annotation reads the trusted time before it
makes a record, and the clock of ``BEFORE_SYNCHRONISATION`` refuses first, so an act answers 503
before the key matters. The task that gives ``KernelPorts`` the real clock gives the real key
beside it."""

BEFORE_SYNCHRONISATION: Final = KernelPorts(
    None, None, NoRecordFileRead(), NoTrustedTime(), NO_COMPUTER_KEY
)
"""The kernel's ports of a computer on which nobody has signed in to a storage yet.

The bus reads the exchange's history. The folder rule and the clock refuse, since no storage
gives a folder or states the time before a sign-in (D-371), and no task builds the sign-in yet."""

OUTGOING_FOLDER: Final = "outgoing"
"""The folder of PACHA's data folder where a packed record file waits until the store holds it."""

NO_STORE_SIGNED_IN: Final = ExchangeServices(
    cloud=NoStoreSignedIn(),
    folders=FolderList(()),
    notary=NotaryList((), MonotonicStopwatch()),
    stamps=Rfc3161StampChecker({}),
    countersigned=NoCountersignedKeys(),
)
"""The exchange's services before a sign-in: no store, no folder, no notary and no trusted roots.

Every call to the store raises CloudStoreError, as a store that does not answer does, so a
founding stops at its folders and answers 503 (UC-46 E4). ``synchronise`` then answers 503 for
another reason: a computer of no organisation has no store to exchange with. The empty folder
list keeps an exchange from calling the store at all."""


def _bus_of(
    ports: KernelPorts, exchange: ExchangeServices, own: OwnFile, outbox: RecordOutbox
) -> RecordBus:
    """Make the bus over the history that the ports give, or over the exchange's own history."""
    arrived = ArrivalHistory(own) if ports.arrived is None else ports.arrived
    waiting = ports.waiting
    if waiting is None:
        secrets = SYNCHRONISATION_ADAPTERS.secret_store()
        waiting = ThisComputersWaiting(own, outbox, exchange.folders, secrets)
    return RecordBus(arrived, waiting)


class Core:
    """The composed core: one service per module behind the one enforcement point.

    Only the thread that opened the core may call it, as the bus requires.
    """

    def __init__(
        self,
        services: Mapping[Module, object],
        enforcement: EnforcementPoint,
        closing: ExitStack,
    ) -> None:
        """Keep the composed parts; ``Core.open`` makes them.

        Args:
            services: The service of each module.
            enforcement: The one enforcement point (D-190).
            closing: What closes the module files and the outbox.
        """
        self._services = services
        self._enforcement = enforcement
        self._closing = closing

    @classmethod
    def open(
        cls,
        folder: Path,
        ports: KernelPorts,
        changes: ListChanges,
        exchange: ExchangeServices = NO_STORE_SIGNED_IN,
    ) -> Self:
        """Open every module's file in the data folder and compose the services.

        Args:
            folder: PACHA's data folder, which holds one file per module and the outbox.
            ports: The history, the folder rule, the clock and this computer's key, which
                Synchronisation and membership serves.
            changes: Where the Desktop shell names each list that changed.
            exchange: The services outside PACHA that the exchange uses; none before a sign-in.

        Returns:
            The core, with every subscriber caught up from its checkpoint.
        """
        folder.mkdir(parents=True, exist_ok=True)
        with ExitStack() as closing:
            outbox = closing.enter_context(RecordOutbox(folder / OUTBOX_FILE, ports.folders))
            # The view opens Synchronisation's file only when it reads, so it exists before
            # the loop opens that file.
            people = PeopleView(OwnerFile.of(folder, Module.SYNCHRONISATION))
            files = {
                module: closing.enter_context(wiring.open_file(folder))
                for module, wiring in WIRING.items()
            }
            # The bus reads the history from Synchronisation's own file, so that file opens
            # before the bus exists (D-1057, D-1091).
            bus = _bus_of(ports, exchange, files[Module.SYNCHRONISATION], outbox)
            # Every module lists its long work through the shell's file, which only the shell's
            # code writes, so every file opens before the first service is made (D-1057, D-1059).
            work = ShellWork(files[Module.DESKTOP_SHELL], ports.clock)
            services: dict[Module, object] = {}
            for module, wiring in WIRING.items():
                bus.subscribe(wiring.subscriber(files[module]).subscriber)
                services[module] = wiring.service(
                    ComposedModule(
                        module,
                        files[module],
                        outbox,
                        bus,
                        wiring.adapters,
                        changes,
                        ports.clock,
                        folder,
                        people,
                        ports.key,
                        work,
                        exchange,
                    )
                )
            bus.catch_up()
            enforcement = EnforcementPoint(ROLE_MATRIX, people, LoggedRefusals())
            return cls(MappingProxyType(services), enforcement, closing.pop_all())

    def call(self, operation: Operation, checked: OperationInput) -> object:
        """Run one operation for its actor, after the enforcement point admits the act.

        Args:
            operation: The operation.
            checked: Its input, checked at the boundary.

        Returns:
            What the operation returns.
        """
        arguments = operation.arguments_of(checked)
        actor = cast("PersonId | None", arguments.get(operation.actor or ""))
        self._enforcement.admit(operation.name, actor)
        return operation.method(self._services[operation.module], **arguments)

    def close(self) -> None:
        """Close the module files and the outbox."""
        self._closing.close()


class CoreThread:
    """Runs every call of the local API on the one thread that opened the core.

    Calls therefore run one at a time. A long act returns once it has listed its background work,
    which runs apart, so one call never holds the others for long (D-1059).
    """

    def __init__(self, open_core: Callable[[], Core]) -> None:
        """Start the thread and open the core on it.

        Args:
            open_core: Opens the core; the thread runs it first.
        """
        self._thread = ThreadPoolExecutor(max_workers=1, thread_name_prefix="pacha-core")
        try:
            self._core = self._thread.submit(open_core).result()
        except BaseException:
            self._thread.shutdown()
            raise

    async def run(self, operation: Operation, checked: OperationInput) -> object:
        """Run one call on the core's thread, without blocking the event loop.

        Args:
            operation: The operation.
            checked: Its input, checked at the boundary.

        Returns:
            What the operation returns.
        """
        return await asyncio.wrap_future(self._thread.submit(self._core.call, operation, checked))

    def close(self) -> None:
        """Close the core on its thread, then stop the thread."""
        try:
            self._thread.submit(self._core.close).result()
        finally:
            self._thread.shutdown()

    def __enter__(self) -> Self:
        """Use the thread in a with block, which closes the core at its end.

        Returns:
            The thread itself.
        """
        return self

    def __exit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        trace: TracebackType | None,
    ) -> None:
        """Close the core when the with block ends, whatever ended it."""
        self.close()
