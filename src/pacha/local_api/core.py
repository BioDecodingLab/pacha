"""The core's composition: each module's file, subscriber and service, with the outbox and the bus.

The start-up opens every module's own file in the data folder (D-1057), subscribes each module's
subscriber to the bus (D-1056), judges the records that a power cut left without a verdict (D-577),
lets every subscriber catch up from its checkpoint (C52 of D-1079) and makes each service.
``WIRING`` holds one row per module: its file, its subscriber, the function that composes its
service and its table of ports and adapters. Each module's service is composed in its own file
``<module>_parts.py`` beside this one, so a service that gains a store or an adapter changes that
file alone (C13 of D-1066; the arbiter's ruling of 17 December 2026 under D-1114).
One thread opens the files and runs every call, because the bus and Python's SQLite connections
refuse any other thread.
"""

import functools
from collections.abc import Callable, Mapping
from contextlib import AbstractContextManager, ExitStack, suppress
from dataclasses import dataclass, field
from pathlib import Path
from types import MappingProxyType
from typing import TYPE_CHECKING, Any, Final, Protocol, Self, cast

from pacha.annotation.adapters import ADAPTERS as ANNOTATION_ADAPTERS
from pacha.annotation.calibration_records import (
    COORDINATOR_RECORD_TYPES as ANNOTATION_COORDINATOR_TYPES,
)
from pacha.annotation.local_work import LocalWorkTables
from pacha.annotation.subscriber import AnnotationSubscriber
from pacha.annotation.tables import open_own_file as open_annotation_file
from pacha.desktop_shell.announcements import announce_written_lists
from pacha.desktop_shell.changes import ListChanges
from pacha.desktop_shell.domain import Version
from pacha.desktop_shell.ports import ReleaseFilesPort
from pacha.desktop_shell.releases import Releases
from pacha.desktop_shell.store_notices import ShellStoreNotices
from pacha.desktop_shell.subscriber import DesktopShellSubscriber
from pacha.desktop_shell.tables import open_own_file as open_desktop_shell_file
from pacha.desktop_shell.update_look import UpdateLook
from pacha.desktop_shell.work import ShellWork
from pacha.field_register.adapters import ADAPTERS as REGISTER_ADAPTERS
from pacha.field_register.records import COORDINATOR_RECORD_TYPES as REGISTER_COORDINATOR_TYPES
from pacha.field_register.recycle_bin import RecycleBin
from pacha.field_register.subscriber import FieldRegisterSubscriber
from pacha.field_register.tables import open_own_file as open_field_register_file
from pacha.local_api.annotation_parts import annotation_wiring
from pacha.local_api.composed_module import ComposedModule
from pacha.local_api.core_thread import CoreThread, ThreadsApart, log_failure
from pacha.local_api.desktop_shell_parts import desktop_shell_wiring, shell_subscriber
from pacha.local_api.enforcement import (
    CloudNeeded,
    EnforcementPoint,
    LoggedRefusals,
    ThisComputersStore,
)
from pacha.local_api.exchange_announcements import exchange_announcer
from pacha.local_api.field_register_parts import field_register_wiring
from pacha.local_api.handing_outbox import HandingOutbox
from pacha.local_api.key_in_force import (
    NO_COMPUTER_KEY,
    FixedKey,
    KeyInForce,
    KeyRead,
    clock_of_others,
    key_in_force,
)
from pacha.local_api.media_parts import media_wiring
from pacha.local_api.media_stores import RcloneNames
from pacha.local_api.model_lines import LineParts, ModelLines, model_lines
from pacha.local_api.models_parts import models_wiring
from pacha.local_api.module_starts import ModuleStarts, Start, StartMoment
from pacha.local_api.no_record_file_read import NoRecordFileRead
from pacha.local_api.no_store_signed_in import NoStoreSignedIn
from pacha.local_api.no_trusted_time import NoTrustedTime
from pacha.local_api.operations import Operation, OperationInput
from pacha.local_api.publication_parts import publication_wiring
from pacha.local_api.release_files import NO_RELEASE_FOLDER
from pacha.local_api.shell_releases import UNBUILT, releases_while
from pacha.local_api.started_bin import erase_due, started_bin
from pacha.local_api.synchronisation_in_force import SynchronisationInForce
from pacha.local_api.synchronisation_parts import synchronisation_wiring
from pacha.local_api.version_notes import VersionNotes
from pacha.media.adapters import ADAPTERS as MEDIA_ADAPTERS
from pacha.media.records import COORDINATOR_RECORD_TYPES as MEDIA_COORDINATOR_TYPES
from pacha.media.subscriber import MediaSubscriber
from pacha.media.tables import open_own_file as open_media_file
from pacha.models.subscriber import ModelsSubscriber
from pacha.models.tables import open_own_file as open_models_file
from pacha.publication.subscriber import PublicationSubscriber
from pacha.publication.tables import open_own_file as open_publication_file
from pacha.shared_kernel.bus import ArrivedRecords, RecordBus, Subscriber, WaitingRecords
from pacha.shared_kernel.dtos import SharedFolder
from pacha.shared_kernel.enumerations import FolderKind
from pacha.shared_kernel.files import Module, OwnFile
from pacha.shared_kernel.identifiers import ComputerKeyId
from pacha.shared_kernel.services import (
    OUTBOX_FILE,
    FolderRule,
    RecordOutbox,
    TrustedClock,
    TypeFolderRule,
)
from pacha.shared_kernel.views import (
    AnswerView,
    ExchangeLogView,
    ModelsView,
    OwnerFile,
    PeopleView,
    StoreRoomView,
)
from pacha.synchronisation.adapters import ADAPTERS as SYNCHRONISATION_ADAPTERS
from pacha.synchronisation.adapters.clock import MonotonicStopwatch
from pacha.synchronisation.adapters.notaries import PACHA_NOTARIES, NotaryList, Rfc3161StampChecker
from pacha.synchronisation.adapters.rclone import RcloneStorageProvider
from pacha.synchronisation.asked_ahead import StoreQuestion
from pacha.synchronisation.automatic import (
    AutomaticExchanges,
    DueExchange,
    FoundedMember,
    Synchronises,
)
from pacha.synchronisation.clock_rule import ClockReminder, clock_reminder
from pacha.synchronisation.exchange_sources import (
    ExchangeServices,
    FolderList,
    NoExtraKeys,
)
from pacha.synchronisation.exchange_store import ArrivalHistory
from pacha.synchronisation.incoming import ActJudgement
from pacha.synchronisation.ports import (
    SecretStore,
    SecretStoreError,
    StorageProviderPort,
    TimeSourceError,
)
from pacha.synchronisation.records import COORDINATOR_RECORD_TYPES as SYNC_COORDINATOR_TYPES
from pacha.synchronisation.role_matrix import ROLE_MATRIX
from pacha.synchronisation.schedule import UrgentActs
from pacha.synchronisation.shared_folder_watch import watched_folder
from pacha.synchronisation.subscriber import SynchronisationSubscriber
from pacha.synchronisation.tables import open_own_file as open_synchronisation_file
from pacha.synchronisation.unsent_acts import ActSends, drop_lines_taken_back
from pacha.synchronisation.waiting_keys import SignUpsToConfirm
from pacha.synchronisation.waiting_records import ThisComputersWaiting

if TYPE_CHECKING:
    from pacha.annotation.service import Annotation
    from pacha.desktop_shell.service import DesktopShell
    from pacha.shared_kernel.identifiers import PersonId

# CoreThread moved to core_thread.py, and every caller that imports it from here keeps working.
__all__ = ["CoreThread"]


class HoldsSubscriber(Protocol):
    """A module's subscriber, which offers the kernel's subscriber that the bus calls."""

    @property
    def subscriber(self) -> Subscriber:
        """The kernel's subscriber of the module."""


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
            synchronisation_wiring,
            SYNCHRONISATION_ADAPTERS,
        ),
        Module.MODELS: ModuleWiring(open_models_file, ModelsSubscriber, models_wiring),
        Module.ANNOTATION: ModuleWiring(
            open_annotation_file, AnnotationSubscriber, annotation_wiring, ANNOTATION_ADAPTERS
        ),
        Module.FIELD_REGISTER: ModuleWiring(
            open_field_register_file,
            FieldRegisterSubscriber,
            field_register_wiring,
            REGISTER_ADAPTERS,
        ),
        Module.MEDIA: ModuleWiring(open_media_file, MediaSubscriber, media_wiring, MEDIA_ADAPTERS),
        Module.PUBLICATION: ModuleWiring(
            open_publication_file, PublicationSubscriber, publication_wiring
        ),
        Module.DESKTOP_SHELL: ModuleWiring(
            open_desktop_shell_file, DesktopShellSubscriber, desktop_shell_wiring
        ),
    },
)
"""One row per module: its file, its subscriber, its service and its adapters.

The bus subscribes the modules in this order, and the Desktop shell last. Its catch-up brings each
subscriber up to the last arrived record before it starts the next, so Synchronisation and
membership comes first: its subscriber writes the grants that Annotation's consensus rule reads
(D-947). Models and datasets comes before Annotation: its subscriber writes each detector's
threshold, which tells the detector's boxes that a person saw when she answered (UC-26 V3). In the
other order, a computer that received a threshold and her answer in one exchange would match her
box under the old threshold, and one that received them in two exchanges under the new one (D-694).
``_subscribe`` gives the shell its place and the reason.
"""


def _subscribers(
    people: PeopleView, models: ModelsView, exchanges: ExchangeLogView, answers: AnswerView
) -> dict[Module, Callable[[Any], HoldsSubscriber]]:
    """Give the maker of every subscriber but the Desktop shell's, in the order of ``WIRING``.

    Annotation's consensus rule reads the experts on hand when each answer arrived, and its
    handlers of answers and takes read the role that the author held then (UC-10 E9). Annotation's
    handlers of threat category proposals and of the not-public mark read the coordinators when a
    rejection or a lift arrived. Models and datasets' handler of answers reads them when a
    blanking arrived, and the Field register's handler of surveys when a survey's record arrived
    (D-606). Only the start holds the people view that they read, so the three makers take
    it (D-273, D-947, UC-37 P1, UC-11 V5, UC-43 E8). Annotation's rule also reads which of a
    detector's boxes a person saw, which its threshold decides (UC-26 V3, UC-37).

    Annotation also reads which exchange brought each record, so that the report of an exchange
    lists the fields that it changed (UC-10 main.2).

    Args:
        people: The read-only view of Synchronisation and membership's people.
        models: The read-only view of Models and datasets.
        exchanges: The read-only view of Synchronisation and membership's exchange log.
        answers: The read-only view of Annotation's answers, from which Media reads the camera
            setups. ``WIRING`` puts Annotation before Media, so the view is current by then.

    Returns:
        One maker per module of ``WIRING`` but the shell, whose maker ``_subscribe`` takes.
    """
    makers: dict[Module, Callable[[Any], HoldsSubscriber]] = {
        module: wiring.subscriber
        for module, wiring in WIRING.items()
        if module is not Module.DESKTOP_SHELL
    }
    return makers | {
        Module.ANNOTATION: AnnotationSubscriber.reading_people(people, models, exchanges),
        Module.MODELS: ModelsSubscriber.reading_people(people),
        Module.MEDIA: MediaSubscriber.reading_answers(answers),
        Module.FIELD_REGISTER: FieldRegisterSubscriber.reading_people(people),
    }


FOLDER_TABLE: Final[Mapping[str, FolderKind]] = MappingProxyType(
    dict.fromkeys(
        sorted(
            ANNOTATION_COORDINATOR_TYPES
            | REGISTER_COORDINATOR_TYPES
            | MEDIA_COORDINATOR_TYPES
            | SYNC_COORDINATOR_TYPES
        ),
        FolderKind.COORDINATORS_FOLDER,
    )
)
"""The folder of each record type that the shared folder must not hold, from every module's list.

Annotation lists the flags of an audit, which name the annotators who agree with the experts too
often (D-960). The Field register lists its records for coordinators, which carry such values as a
station's exact position, its location's name (D-874) and who set up a deployment. Media lists the
protected backup password (D-861). Synchronisation lists the removal of a misplaced copy, which
names a file of the coordinators' folder (D-970), and the removal of accesses, which names who could
open such a folder (D-877). Only coordinators read the coordinators' folder (D-354). A module that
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


BEFORE_SYNCHRONISATION: Final = KernelPorts(
    None, None, NoRecordFileRead(), NoTrustedTime(), NO_COMPUTER_KEY
)
"""The kernel's ports of a core that reaches no storage, as the tests compose it.

The bus reads the exchange's history. The folder rule and the clock refuse, since no storage
gives a folder or states the time (D-371). The running core composes its own ports instead."""

_HAND_BACK_OVERDUE: Final = "hand_back_overdue_assignments"
"""The catalog's name of PACHA's hand-back, which the enforcement point reads (S1 of D-1061)."""

_DOWNLOAD_NEW_VERSION: Final = "download_new_version"
"""The catalog's name of the act that the daily look makes (S1 of D-1061)."""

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
) -> RecordBus:
    """Make the bus over the history that the ports give, or over the exchange's own history."""
    arrived = ArrivalHistory(own) if ports.arrived is None else ports.arrived
    waiting = ports.waiting
    if waiting is None:
        sign_ups = SignUpsToConfirm(own, outbox, ports.clock, exchange.stamps)
        waiting = ThisComputersWaiting(own, outbox, exchange.folders, sign_ups)
    return RecordBus(arrived, waiting)


@dataclass(frozen=True, slots=True)
class SignedInParts:
    """The parts that the store, the clock and this computer's key give the core.

    Attributes:
        ports: The kernel's history, folder rule and clock.
        exchange: The services outside PACHA that the exchange uses (D-583).
        keys: This computer's key at each call (D-580).
        storage: Synchronisation and membership's storage provider, over the store of the sign-in,
            which takes this computer's own paths.
        secrets: The operating system's secure store (D-885).
        rclone: Gives rclone's name of each folder in «PACHA · name»; None when no rclone runs.
        release_files: The folder of releases over the store; by default none is in reach.
    """

    ports: KernelPorts
    exchange: ExchangeServices
    keys: KeyInForce
    storage: StorageProviderPort
    secrets: SecretStore
    rclone: RcloneNames | None = None
    release_files: ReleaseFilesPort = NO_RELEASE_FOLDER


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
    work: ShellWork
    signed: SignedInParts
    releases: Releases
    lines: ModelLines
    apart: ThreadsApart
    seen: VersionNotes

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
        # The lines of the models worker keep their queue across compositions, so they take the
        # key of this one for their next record (D-580, D-1114).
        self.lines.signing.follow(key)
        made: dict[Module, object] = {}
        starts = ModuleStarts()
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
                    LocalWorkTables(self.files[Module.ANNOTATION]),
                    ShellStoreNotices(self.files[Module.DESKTOP_SHELL], signed.ports.clock),
                    self.lines,
                    starts,
                    self.seen,
                )
            )
        return Composed(key, MappingProxyType(made), starts.made())


@dataclass(frozen=True, slots=True)
class Composed:
    """The services of one composition and the key that they name.

    Attributes:
        key: This computer's key, None before it founded or joined an organisation, or why the
            secure store did not give it.
        services: The service of each module.
        starts: The starts of the modules' long work, by the moment that calls them.
    """

    key: KeyRead
    services: Mapping[Module, object]
    starts: Mapping[StartMoment, tuple[Start, ...]] = field(
        default_factory=lambda: ModuleStarts().made()
    )


def _subscribe(
    bus: RecordBus,
    files: Mapping[Module, OwnFile],
    makers: Mapping[Module, Callable[[Any], HoldsSubscriber]],
    shell: Callable[[OwnFile], HoldsSubscriber],
) -> None:
    """Subscribe every module to the records, each over its own file, and the Desktop shell last.

    The shell tells people what a record changed, and it reads that from the notes that Annotation
    and Media write while they handle the record, and from the roles that Synchronisation and
    membership keeps. A shell that came before one of them would find no note, tell nobody and move
    its checkpoint past the record. This function therefore gives the shell its place, so no order
    of the rows of ``WIRING`` changes it (D-1056, D-1057, C14 of D-1066).

    Args:
        bus: The bus, which has no subscriber yet.
        files: Each module's own file, open for writing.
        makers: The maker of every other module's subscriber, as ``_subscribers`` gives them.
        shell: The maker of the shell's subscriber, which asks the other modules' views
            (pacha.local_api.desktop_shell_parts).
    """
    for module, subscriber in makers.items():
        bus.subscribe(subscriber(files[module]).subscriber)
    bus.subscribe(shell(files[Module.DESKTOP_SHELL]).subscriber)


def _check_of_the_start(signed: SignedInParts, shell: OwnFile) -> ClockReminder | None:
    """Check the time when PACHA opens, and give what reminds its person of a clock that is off.

    An offline start goes on without a checked time (D-371).
    """
    notices = ShellStoreNotices(shell, signed.ports.clock)
    reminder = clock_reminder(signed.exchange.clock_error, notices)
    if reminder is not None:
        reminder.check()
        return reminder
    with suppress(TimeSourceError):
        signed.exchange.time.check()
    return None


def _remind(reminder: ClockReminder, computer: FoundedMember) -> None:
    """Remind this computer's person of a clock that the start found off (UC-10 E19.2).

    A computer of no organisation has no person to remind.
    """
    person = computer.member()
    if person is not None:
        reminder.tell(person)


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


class Core:  # pylint: disable=too-many-instance-attributes  # One per part that it runs.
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
        recycle_bin: RecycleBin,
        closing: ExitStack,
    ) -> None:
        """Keep the parts that ``Core.compose`` makes, and make the rest of the core over them.

        Args:
            shared: What every composition of the services shares.
            composed: The services of the key in force at the start.
            recycle_bin: The register's «Papelera», which erases the kept answers past its days.
            closing: What closes the module files and the outbox.
        """
        self._shared = shared
        self._composed = composed
        # The point reads the store's state from Synchronisation's file, opened read-only, so that a
        # full or silent store refuses an act before it saves (CE-4, D-594, D-1057). Every caller
        # of the point refreshes the composition first, so its key is the one in force.
        self._enforcement: Final = EnforcementPoint(
            ROLE_MATRIX,
            shared.people,
            LoggedRefusals(),
            ThisComputersStore(
                StoreRoomView(OwnerFile.of(shared.folder, Module.SYNCHRONISATION)),
                lambda: self._composed.key,
            ),
        )
        self._closing = closing
        self._recycle_bin = recycle_bin
        self.exchanges: Final = _exchanges_of(
            SynchronisationInForce(self._services_in_force), shared
        )
        """The exchanges that the clock, an urgent act and the closing start (D-565)."""
        self.sends: Final = ActSends(shared.outbox)
        """The acts whose answer waits for their send to the cloud store (UC-01 E6)."""
        shared.bus.listen_to_sends(self.sends)
        self._updates: Final = UpdateLook(shared.signed.ports.clock)
        self.lines: Final = shared.lines
        """The models worker and its three lines, which outlive each composition (D-1114)."""
        self.at_hand: Final = shared.signed.exchange.at_hand
        """Where ``CoreThread`` puts what was asked ahead of the exchange that it runs."""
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
            # The window reads a list again only when the core names it, so the shell's file
            # names its lists from its first write on (D-1059).
            announce_written_lists(files[Module.DESKTOP_SHELL], changes)
            # The clock and the kept folder live in Synchronisation's file, so its parts come
            # after the files open, and the outbox, whose rule reads the folder, after them.
            signed = parts_of(files[Module.SYNCHRONISATION])
            # A new record waits to be sent, so the pill reads how many wait (UC-10, D-1114).
            outbox = closing.enter_context(
                RecordOutbox(
                    folder / OUTBOX_FILE, signed.ports.folders, exchange_announcer(changes)
                )
            )
            # The view dates a reading of a dated grant by the trusted clock of Synchronisation
            # and membership, so a specialist's role ends at its end date (D-278, D-371).
            people = PeopleView(OwnerFile.of(folder, Module.SYNCHRONISATION), signed.ports.clock)
            reminder = _check_of_the_start(signed, files[Module.DESKTOP_SHELL])
            # The bus reads the history from Synchronisation's own file (D-1057, D-1091).
            bus = _bus_of(signed.ports, signed.exchange, files[Module.SYNCHRONISATION], outbox)
            # Annotation asks for the exchange of every record it judges, and a replay hands it a
            # season's records again, so the file of the exchanges opens once for all of them. Media
            # asks for the camera setup of every answer, and the audience of the shell's notices
            # reads Annotation's file, in the same way. Each connection closes before the module
            # that owns the file closes it.
            _subscribe(
                bus,
                files,
                _subscribers(
                    people,
                    ModelsView(OwnerFile.of(folder, Module.MODELS)),
                    ExchangeLogView(
                        closing.enter_context(
                            OwnerFile.of(folder, Module.SYNCHRONISATION).held_open()
                        )
                    ),
                    AnswerView(
                        closing.enter_context(OwnerFile.of(folder, Module.ANNOTATION).held_open())
                    ),
                ),
                closing.enter_context(shell_subscriber(folder, people, outbox)),
            )
            # Every module lists its long work through the shell's file, which only the shell's
            # code writes, so every file opens before the first service is made (D-1057, D-1059).
            work = ShellWork(files[Module.DESKTOP_SHELL], signed.ports.clock)
            apart = ThreadsApart()
            shared = _Shared(
                files,
                outbox,
                bus,
                changes,
                folder,
                people,
                work,
                signed,
                releases_while(closing, folder, work, running, signed.release_files),
                model_lines(
                    LineParts(
                        files[Module.MODELS],
                        HandingOutbox(outbox, bus),
                        work,
                        folder,
                        signed.ports.clock,
                        apart,
                    )
                ),
                apart,
                VersionNotes.following(bus),
            )
            # The threads of long work stop before the files close, since their steps write them,
            # and the conclusions of work that changed something outside PACHA's files run
            # here, while the files are open (D-1059).
            closing.callback(apart.close)
            # The worker stops before those threads do, because a timing waits on one of them for
            # the worker's answer and would hold the close until its model has run (UC-26 E4).
            closing.callback(shared.lines.close)
            # An exchange keeps every new file before it judges any act, so a power cut between
            # the two leaves records without a verdict. The modules read the history only up to the
            # first of them, and a replay would lose what the later ones give until another file
            # arrived. The judgement therefore comes before the catch-up (D-370, D-577).
            ActJudgement.of_membership(files[Module.SYNCHRONISATION]).judge()
            bus.catch_up()
            # A cut may have stopped PACHA after the outbox took an act back and before a module
            # dropped the act's rows (UC-01 E6, D-577).
            drop_lines_taken_back(outbox, bus)
            # The reminder follows the catch-up, whose replay would clear it, since no record
            # carries it (C52 of D-1079).
            if reminder is not None:
                _remind(reminder, FoundedMember(files[Module.SYNCHRONISATION], signed.secrets))
            return cls(
                shared,
                # The key comes after the catch-up, which may replay the founding records it reads.
                shared.services(key_in_force(signed.keys, None)),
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

        Raises:
            CloudStoreUnreachableError: When the act needs a cloud store that does not answer, or
                builds on an act that the store has not confirmed (CE-4, UC-01 E9).
        """
        # A call that PACHA refuses below saves no act, so its answer waits for no exchange.
        self.sends.forget_last_act()
        services = self._services_in_force()
        arguments = operation.arguments_of(checked)
        actor = cast("PersonId | None", arguments.get(operation.actor or ""))
        self._enforcement.admit(operation.name, actor, arguments)
        self.sends.refuse_on_undecided(operation.name, arguments)
        erase_due(self._recycle_bin)
        with self.sends.act_of(operation.name, arguments):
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

    def store_question(self) -> StoreQuestion | None:
        """Give the question that comes before an exchange, for a thread apart to ask.

        Returns:
            The question about this computer's shared folder, or None on a computer of no
            organisation, which has no store to ask.
        """
        services = self._shared.signed.exchange
        folder = watched_folder(services.folders, services.kept)
        return None if folder is None else StoreQuestion(folder, services.cloud, services.time)

    def decide_acts_left_open(self) -> DueExchange | None:
        """Give the exchange that PACHA owes at its opening after a power cut (UC-01 E9, D-577).

        The core's thread asks for it before any call of the window. Until the exchange ends,
        ``ActSends.refuse_on_undecided`` keeps a call from changing an object whose earlier change
        PACHA may still take back.

        Returns:
            The exchange, or None when the cut left no act undecided.
        """
        return self.exchanges.at_opening() if self._shared.outbox.undecided_acts() else None

    def start_before_calls(self) -> None:
        """Start the work that must come before the first call of the window.

        Media erases the copy of a person who lost her access before anyone can open it (UC-36
        main-delete.2, D-769).
        """
        self._start(StartMoment.BEFORE_CALLS)

    def start_at_opening(self) -> None:
        """Start the work that each module owes once PACHA opened.

        It follows the exchange that decides the acts left open, since a take's media may leave
        only once PACHA knows that the take counts (UC-01 E9.1).
        """
        self._start(StartMoment.OPENING)

    def start_after_arrival(self) -> None:
        """Start the work that each module owes after an exchange handed over what arrived.

        Every exchange but the closing one calls it, because records may arrive before the store
        stops answering. Media then prepares the media of the takes and sends the photos brought
        here (UC-01 main.4, UC-49 main-create.2). After a store that did not answer at all, each
        module does only its work on this computer, and PACHA asks the store nothing more until the
        next exchange (UC-10 V1). The copy of an erased photo therefore leaves a computer without a
        connection too, when the closing exchange brought the erasure (UC-10 V7.2, D-956).
        """
        reached = self.exchanges.last_reached()
        self._start(StartMoment.ARRIVAL if reached else StartMoment.SILENT_STORE)

    def start_after_exchange(self) -> None:
        """Start the work that each module owes after an exchange that completed.

        The clock's tick calls it, so Media's check of the cloud store follows each exchange of a
        coordinator's computer (UC-10 E20.1).
        """
        self._start(StartMoment.COMPLETED_EXCHANGE)

    def start_after_call(self) -> None:
        """Start the work that each module owes after a call of the window has returned.

        The core's thread calls it after every call, also after one that failed, since its
        records may be saved all the same. The run over an imported card therefore starts right
        behind the import (UC-14 main.4, D-833).
        """
        # The call read the key when it began, so this look asks the secure store nothing. A key
        # that the call itself made signs from the next moment on, and no work waits for it yet.
        self._run_starts(StartMoment.CALL)

    def _start(self, moment: StartMoment) -> None:
        # A founding or a sign-up that made the key, or a secure store that answers again, leaves
        # the composition without it, and the composition holds the starts, so the call refreshes
        # it first (D-580, D-885).
        self._services_in_force()
        self._run_starts(moment)

    def _run_starts(self, moment: StartMoment) -> None:
        for start in self._composed.starts[moment]:
            # One module's failure must not keep the others from their work.
            log_failure(f"a start of the moment {moment.name}", start)

    def look_for_new_version(self) -> None:
        """Look for a new version of PACHA when the day's look is due (UC-10 V5.1; D-592).

        The clock's tick calls it, so the first look follows PACHA's opening. A computer of no
        organisation has no folder of releases, so its ticks count no look, and the first tick
        after a founding or a sign-up looks at once, as an exchange does. A core without a
        trusted time looks at no tick, since no computer's clock decides when a day has passed
        (D-371). While the last exchange found no store, the day's look waits and does not count,
        so PACHA looks at the first tick after an exchange that reached the store.
        """
        # A computer without a trusted time, or whose secure store is silent, meets that fault at
        # every tick, and a log line each time would push the refused acts out of the log (QA-5).
        # The exchange of the same tick already logs the store's refusal.
        with suppress(SecretStoreError, TimeSourceError):
            member = self._this_member()
            if member is not None and self.exchanges.last_reached():
                self._updates.tick(functools.partial(self._download_new_version, member))

    def deliver_downloads(self) -> None:
        """Write what each running download of a version reached into the shell's file.

        The core's thread calls it at each beat of ``DOWNLOAD_BEAT``. The write names the list of
        background work, so the open window shows the progress within the second of QA-9. No read
        of the list writes that progress, so no read asks the window for another one (D-1059).
        """
        self._shared.releases.downloads.deliver()

    def _this_member(self) -> "PersonId | None":
        return FoundedMember(
            self._shared.files[Module.SYNCHRONISATION], self._shared.signed.secrets
        ).member()

    def _download_new_version(self, member: "PersonId") -> None:
        services = self._services_in_force()
        self._enforcement.admit(_DOWNLOAD_NEW_VERSION, member, {"member": member})
        cast("DesktopShell", services[Module.DESKTOP_SHELL]).download_new_version(member)

    def _services_in_force(self) -> Mapping[Module, object]:
        key = key_in_force(self._shared.signed.keys, self._composed.key)
        if key != self._composed.key:
            # A founding or a sign-up made the key in an earlier call, or the secure store answers
            # again, so every later record names the key (D-580, D-885).
            self._composed = self._shared.services(key)
        return self._composed.services

    def close(self) -> None:
        """Close the module files and the outbox."""
        self._closing.close()
