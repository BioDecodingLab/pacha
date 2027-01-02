"""A world of computers that exchange record files through one cloud store.

Each computer has its own data folder, its own SQLite files, its own outbox and its own key, and
all of them share one cloud store, one trusted clock and the same two notaries. A test arranges
the world, makes records on a computer, runs exchanges and reads what arrived on each computer
through the same history that the bus reads (D-1056, D-1057). The fakes stand behind the
protocols of the module (C12 of D-1066), and each test builds a world of its own in its own
folder, so tests run in parallel (D-1119).
"""

# pylint: disable=too-many-lines  # One world wires every part of the exchange, so its parts stay together.

import datetime as dt
import hashlib
import shutil
import uuid
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from contextlib import ExitStack, closing, contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final

from pydantic import JsonValue

from pacha.field_register.records import COORDINATOR_RECORD_TYPES as REGISTER_COORDINATOR_TYPES
from pacha.shared_kernel.bus import Arrival, RecordBus, Subscriber
from pacha.shared_kernel.dtos import SharedFolder
from pacha.shared_kernel.enumerations import (
    FolderKind,
    SynchronisationScope,
    SynchronisationTrigger,
    TaskKind,
)
from pacha.shared_kernel.files import Module, OwnFile, database_digest
from pacha.shared_kernel.identifiers import ComputerKeyId, OrganisationId, PersonId, TaskId
from pacha.shared_kernel.own_lock import open_file
from pacha.shared_kernel.record_files import Ed25519Signer, RecordSigner
from pacha.shared_kernel.records import Record, encode_record, make_record
from pacha.shared_kernel.seen_versions import SeenVersions
from pacha.shared_kernel.services import (
    OUTBOX_FILE,
    FolderRule,
    OneFolder,
    RecordOutbox,
    TrustedClock,
    TypeFolderRule,
)
from pacha.shared_kernel.values import ArrivalKey, Fingerprint
from pacha.shared_kernel.work import BackgroundWork, HardwareUse, Progress, TaskProgress
from pacha.synchronisation.access_check import AccessAlert, AccessCheck
from pacha.synchronisation.act_check import ActCheck, ActRefusal, ArrivedAct, KeyHolders
from pacha.synchronisation.adapters.notaries import NotaryList
from pacha.synchronisation.adapters.rclone import RcloneStorageProvider
from pacha.synchronisation.arrival_check import FORMAT_READERS, FormatReaders
from pacha.synchronisation.blankings import Blankings, StationTexts
from pacha.synchronisation.bundles import (
    BundledArrivals,
    BundleServices,
    Bundling,
)
from pacha.synchronisation.clock_rule import (
    ClockErrorCheck,
    ClockReminder,
)
from pacha.synchronisation.coordinator_days import CoordinatorDays
from pacha.synchronisation.domain import LocalSettings, StampAnswer
from pacha.synchronisation.erased_person_files import ErasedPersonFiles
from pacha.synchronisation.exchange import Exchange
from pacha.synchronisation.exchange_parts import FolderPlan, FolderSharing, ThisComputer
from pacha.synchronisation.exchange_sources import signing_keys
from pacha.synchronisation.exchange_store import (
    ArrivalHistory,
    ExchangeStore,
    FileState,
    OwnWaitingRecords,
    ReceivedFile,
)
from pacha.synchronisation.failed_uploads import FailedUploads, OutboxFailureReports
from pacha.synchronisation.file_findings import FileFindings
from pacha.synchronisation.incoming import ActJudgement, Incoming
from pacha.synchronisation.key_answers import KeyAnswers
from pacha.synchronisation.key_check import KeyCheck
from pacha.synchronisation.key_trust import ChainHolders
from pacha.synchronisation.listings import KeptListings
from pacha.synchronisation.member_contacts import MemberContacts
from pacha.synchronisation.misplaced_copies import CopyRemoval
from pacha.synchronisation.outgoing import Outgoing
from pacha.synchronisation.person_files import PersonFileReading
from pacha.synchronisation.ports import (
    CloudStore,
    CloudStoreUnreachableError,
    ProviderHashes,
    StampChecker,
    StorageProviderPort,
    StoreChanges,
)
from pacha.synchronisation.records import COORDINATOR_RECORD_TYPES, RecordMaker
from pacha.synchronisation.room_ports import StoreNotices, StoreRoom
from pacha.synchronisation.room_watch import RoomWatch
from pacha.synchronisation.service import Collaborators, Synchronisation
from pacha.synchronisation.shared_folder_watch import SharedFolderWatch
from pacha.synchronisation.store_silence import StoreSilence
from pacha.synchronisation.subscriber import SynchronisationSubscriber
from pacha.synchronisation.tables import open_own_file
from pacha.synchronisation.waiting_keys import RefusedKeyNotices, WaitingKeyNotices
from pacha.synchronisation.witnesses import (
    CoordinatorRoles,
    NotaryWatch,
    Witnessing,
)
from tests.support.clock import START, FakeClock
from tests.support.founding import (
    FakeActivity,
    FakeLateWork,
    FakeOpenAssignments,
    NoChangedFields,
)
from tests.support.moved_answers import FieldMoves
from tests.support.records import signer_for_test
from tests.support.secret_stores import FakeComputerKeyStore
from tests.support.synchronisation import (
    FAKE_ANSWER_PREFIX,
    FakeCloudStore,
    FakeDiskLock,
    FakeInterfaceLocale,
    FakeNotary,
    FakeStopwatch,
)

ORGANISATION: Final = OrganisationId(uuid.UUID("0b6e4f2a-9c1d-4e7b-8a5f-3d2c1b0a9e8f"))
SHARED: Final = SharedFolder(folder="shared", shared_by="the founder")
PERSON: Final = PersonId(uuid.UUID("6f1c2a4e-0b7d-4c55-9a3e-2d8f1b6c7e90"))


class FakeStampChecker(StampChecker):
    """Accepts the stamps that ``FakeNotary`` makes for a fingerprint, and no other."""

    def certified_time(self, fingerprint: Fingerprint, answer: StampAnswer) -> dt.datetime | None:
        """Read the time of a stamp that names the fingerprint.

        Args:
            fingerprint: The file's fingerprint.
            answer: The notary's answer as the file carries it.

        Returns:
            The stamp's time, or None when the stamp names another fingerprint.
        """
        if answer.response != FAKE_ANSWER_PREFIX + bytes.fromhex(fingerprint):
            return None
        return answer.stamped_at


class EveryActCounts(ActCheck):
    """Counts every act, for the tests of files that build no membership."""

    @property
    def types(self) -> frozenset[str]:
        """Fold no type."""
        return frozenset()

    def judge(
        self,
        earlier: Iterable[ArrivedAct],
        arriving: Iterable[ArrivedAct],
        holders: Mapping[ComputerKeyId, PersonId],
    ) -> Iterator[tuple[ArrivedAct, ActRefusal | None]]:
        """Refuse nothing.

        Args:
            earlier: Unused.
            arriving: The acts to judge.
            holders: Unused.

        Yields:
            Each act with None.
        """
        del earlier, holders  # Nothing is folded, so neither changes a verdict.
        for act in arriving:
            yield act, None


class Registry:
    """The public keys of the computers whose registration reached every computer."""

    def __init__(self) -> None:
        """Start with no key."""
        self._keys: dict[ComputerKeyId, bytes] = {}

    def add(self, signer: RecordSigner) -> None:
        """Register a computer's key.

        Args:
            signer: The computer's signer.
        """
        self._keys[signer.key] = signer.public_key()

    def forget(self, signer: RecordSigner) -> None:
        """Take a key out, as a countersignature that stops counting does.

        Args:
            signer: The computer's signer.
        """
        del self._keys[signer.key]

    def public_key_of(self, key: ComputerKeyId) -> bytes | None:
        """Give the public key of a registered key.

        Args:
            key: The key's full fingerprint.

        Returns:
            The key's bytes, or None when the key is not registered.
        """
        return self._keys.get(key)


class Plan:
    """The folders of the world: every computer writes and reads the shared folder."""

    def written(self) -> Sequence[SharedFolder]:
        """List the folders that the computers write."""
        return (SHARED,)

    def readable(self) -> Sequence[SharedFolder]:
        """List the folders that the computers read."""
        return (SHARED,)


class Signers:
    """Gives each computer's signer from a dictionary, as the secure store does."""

    def __init__(self, signer: Ed25519Signer) -> None:
        """Keep the computer's signer.

        Args:
            signer: The signer.
        """
        self._signer = signer

    def signer_of(self, key: ComputerKeyId) -> RecordSigner:
        """Give the signer when the key is the computer's own.

        Args:
            key: The key asked for.

        Returns:
            The signer.

        Raises:
            KeyError: When the key is another computer's.
        """
        if key != self._signer.key:
            raise KeyError(key)
        return self._signer


@dataclass
class ListedTask:
    """One task that the fake list of background work holds.

    Attributes:
        kind: What the task does.
        person: The person who started it.
        state: ``running``, ``finished`` or ``failed``.
        failure: Why the task failed.
        task: The identifier of the task.
    """

    kind: TaskKind
    person: PersonId
    state: str = "running"
    failure: str | None = None
    task: TaskId = field(default_factory=lambda: TaskId(uuid.uuid4()))


class _Progress(TaskProgress):
    def __init__(self, task: ListedTask) -> None:
        self._task = task

    @property
    def task(self) -> TaskId:
        return self._task.task

    @property
    def progress(self) -> Progress:
        return Progress(0, None, dt.timedelta(0))

    def advance(self, units_done: int) -> bool:
        del units_done  # The exchange counts no unit, so there is nothing to keep.
        return True

    def set_total(self, units_total: int) -> None:
        del units_total  # The exchange counts no unit, so there is nothing to keep.

    def finish(self, result: str | None = None) -> None:
        del result  # The fake keeps the state only.
        self._task.state = "finished"

    def fail(self, failure: str) -> None:
        self._task.state = "failed"
        self._task.failure = failure

    def stopped(self) -> None:
        self._task.state = "failed"

    def work_on(self, subject: uuid.UUID) -> None:
        del subject  # The exchange works on no card, so there is nothing to keep.


class RecordingWork(BackgroundWork):
    """Lists the tasks that a computer starts, so a test reads them."""

    def __init__(self) -> None:
        """Start with an empty list."""
        self.tasks: list[ListedTask] = []

    def start(
        self,
        kind: TaskKind,
        person: PersonId,
        units_total: int | None,
        hardware: HardwareUse = HardwareUse.NONE,
        *,
        works_on: uuid.UUID | None = None,
    ) -> TaskProgress:
        """List a task and give its progress report back.

        Args:
            kind: What the task does.
            person: The person who started it.
            units_total: Unused; the exchange counts no unit.
            hardware: Unused.
            works_on: Unused; the exchange works on no card.

        Returns:
            The task's progress report.
        """
        # The exchange holds no hardware, counts no unit and works on no card.
        del units_total, hardware, works_on
        task = ListedTask(kind, person)
        self.tasks.append(task)
        return _Progress(task)

    def resume(self, task: TaskId, *, waits: bool = False) -> TaskProgress:
        """Run a listed task again, as the upload of a card does after a failure.

        Args:
            task: The task.
            waits: Unused; no work of an exchange waits for its turn.

        Returns:
            The task's progress report.

        Raises:
            LookupError: When the list holds no such task.
        """
        del waits  # The upload of a card sends its files at once.
        found = next((listed for listed in self.tasks if listed.task == task), None)
        if found is None:
            raise LookupError(task)
        found.state = "running"
        return _Progress(found)

    def retried(self, kind: TaskKind) -> list[TaskId]:
        """Give no task, since the upload asks ``is_failed`` after its own tasks.

        Args:
            kind: What the tasks do.

        Returns:
            Always an empty list.
        """
        del kind
        return []

    def holds(self, task: TaskId) -> bool:
        """Answer yes, since no test of this list drops a task from it.

        Args:
            task: The task.

        Returns:
            True.
        """
        del task
        return True

    def is_stopping(self, task: TaskId) -> bool:
        """Answer no, since no test of this list cancels a task.

        Args:
            task: The task.

        Returns:
            False.
        """
        del task
        return False

    def is_cancelled(self, task: TaskId) -> bool:
        """Answer no, since no test of this list cancels a task.

        Args:
            task: The task.

        Returns:
            False.
        """
        del task  # The upload asks before it goes on with a card's task.
        return False

    def is_failed(self, task: TaskId) -> bool:
        """Tell whether a listed task failed, which the upload of a card asks at each run.

        Args:
            task: The task.

        Returns:
            True when the list holds the task and its last run failed.
        """
        return any(listed.task == task and listed.state == "failed" for listed in self.tasks)


class Collector:
    """A handler that remembers each record that reached it, with its arrival."""

    def __init__(self) -> None:
        """Start with nothing."""
        self.handled: list[tuple[Record, ArrivalKey | None]] = []

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Remember a record.

        Args:
            record: The record.
            arrival: Its arrival key, or None while it waits.
        """
        self.handled.append((record, arrival))


class HalfWritingStore(FakeCloudStore):
    """A fake cloud store that can lose its connection halfway through a write (UC-10 E2).

    Attributes:
        cut_next_write: True to write half of the next file's bytes and then fail.
        lose_next_answer: True to write the next file whole and then fail, as a connection does
            that drops between the last byte and the store's answer (UC-01 E9).
        refuse: The error to raise on every write, or None.
    """

    def __init__(self) -> None:
        """Start with no fault."""
        super().__init__()
        self.cut_next_write = False
        self.lose_next_answer = False
        self.refuse: Callable[[], Exception] | None = None

    def write_file(self, path: str, content: bytes) -> None:
        """Write a file, or stop halfway or right after it when a test cut the connection.

        Args:
            path: The file's path.
            content: The file's bytes.

        Raises:
            CloudStoreUnreachableError: When the connection was cut.
        """
        if self.refuse is not None:
            raise self.refuse()
        if self.cut_next_write:
            self.cut_next_write = False
            self.files[path] = content[: len(content) // 2]
            message = "the connection stopped halfway through the file"
            raise CloudStoreUnreachableError(message)
        super().write_file(path, content)
        if self.lose_next_answer:
            self.lose_next_answer = False
            message = "the connection stopped before the store's answer"
            raise CloudStoreUnreachableError(message)


@dataclass(frozen=True)
class RoomWatchParts:
    """The room reading and the notices that a computer's exchange watches the store with.

    Attributes:
        room: The reading of the store's room and items.
        notices: Where the coordinator's notices go; None lists none.
    """

    room: StoreRoom
    notices: StoreNotices | None = None


@dataclass
class Computer:  # pylint: disable=too-many-instance-attributes  # A test reaches each part.
    """One computer of the world, with its files and its exchange.

    Attributes:
        name: The computer's name in the test.
        folder: Its data folder.
        signer: Its key's signer.
        own: Its Synchronisation file.
        outbox: Its outbox.
        store: The exchange's rows in its file.
        work: Its list of background work.
        exchange: Its exchange.
        incoming: Its exchange's receiving half, which a benchmark times alone.
        judgement: The judgement of the acts that arrived, which its exchange runs and a test of
            PACHA's start runs again.
        bus: Its event bus.
        service: Its service of Synchronisation.
        collector: What its bus handed to the module's subscriber, by arrival.
        history: The arrived records, as the bus reads them.
        waiting_records: The records made here that have not arrived, as the bus reads them.
        secrets: The secure store of its service, which keeps the keys that it makes.
    """

    name: str
    folder: Path
    signer: Ed25519Signer
    own: OwnFile
    outbox: RecordOutbox
    store: ExchangeStore
    work: RecordingWork
    exchange: Exchange
    incoming: Incoming
    judgement: ActJudgement
    bus: RecordBus
    service: Synchronisation
    collector: Collector
    history: ArrivalHistory
    waiting_records: OwnWaitingRecords
    clock: TrustedClock = field(repr=False)
    author: PersonId = PERSON
    secrets: FakeComputerKeyStore = field(default_factory=FakeComputerKeyStore, repr=False)

    @property
    def key(self) -> ComputerKeyId:
        """The computer's key."""
        return self.signer.key

    def record(self, record_type: str = "Answer", /, **body: JsonValue) -> Record:
        """Make a record of this computer, as its key signs it; it joins no outbox yet.

        The slash keeps every name free for the body, since a drawn body may hold any key, such
        as «self».

        Args:
            record_type: The record's type.
            **body: The record's body.

        Returns:
            The record.
        """
        return make_record(
            self.clock,
            record_type=record_type,
            version=1,
            author=self.author,
            key=self.key,
            body=dict(body),
        )

    def append(self, count: int = 1, record_type: str = "Answer") -> list[Record]:
        """Make records and put them in the outbox, as an act does.

        Args:
            count: How many records.
            record_type: Their type.

        Returns:
            The records, in order.
        """
        made = [self.record(record_type, n=n) for n in range(count)]
        self.outbox.append(*made)
        return made

    def synchronise(
        self,
        trigger: SynchronisationTrigger = SynchronisationTrigger.REQUEST,
        scope: SynchronisationScope = SynchronisationScope.RECORDS_AND_MEDIA,
    ) -> None:
        """Run one exchange through the service, as the local API does.

        Args:
            trigger: What starts the exchange.
            scope: Whether it carries media too.
        """
        self.service.synchronise(PERSON, trigger, scope)

    def waiting(self) -> list[Record]:
        """List the records made here that have not arrived, in the order they were made."""
        return [item.record for item in self.waiting_records.waiting()]

    def arrived(self) -> list[Arrival]:
        """List the records that arrived on this computer, in arrival order.

        A vacated place moves only the subscribers' checkpoints, so the list leaves it out.
        """
        return [item for item in self.history.after(None) if not item.vacated]


@dataclass
class World:  # pylint: disable=too-many-instance-attributes  # A test reaches each shared part.
    """The shared parts of the world and the computers in it.

    Attributes:
        root: The folder that holds every computer's data folder.
        clock: The one trusted clock.
        cloud: The cloud store.
        registry: The registered public keys.
        notaries: The two fake notaries of the list.
        stopwatch: The counter that the notary list reads.
        computers: The computers by name.
        acts: The arrival check of acts that every computer runs; by default every act counts,
            so a test of files needs no membership.
        outgoing: The folder name that each computer packs its files in.
        reached: The store as a computer reaches it, by the computer's name, for one whose path to
            the organisation's folder is its own; any other computer reaches ``cloud`` itself.
    """

    root: Path
    clock: FakeClock
    cloud: CloudStore
    registry: Registry
    notaries: list[FakeNotary]
    stopwatch: FakeStopwatch
    stack: ExitStack
    acts: ActCheck = field(default_factory=EveryActCounts)
    computers: dict[str, Computer] = field(default_factory=dict)
    reached: dict[str, CloudStore] = field(default_factory=dict)

    def advance(self, minutes: float = 5) -> dt.datetime:
        """Move the trusted clock and the notaries' counter forward together.

        Args:
            minutes: How far.

        Returns:
            The new instant.
        """
        self.stopwatch.advance(minutes * 60)
        return self.clock.advance(dt.timedelta(minutes=minutes))

    def silence_notaries(self, *, silent: bool = True) -> None:
        """Make both notaries stay silent, or answer again.

        Args:
            silent: True to silence them.
        """
        for notary in self.notaries:
            notary.silent = silent

    @property
    def store(self) -> HalfWritingStore:
        """The cloud store, which a test may cut, fill or silence.

        Raises:
            TypeError: When the world runs over another store, such as rclone's.
        """
        if not isinstance(self.cloud, HalfWritingStore):
            message = f"this world's store is {type(self.cloud).__name__}, which has no faults"
            raise TypeError(message)
        return self.cloud

    def digest(self) -> bytes:
        """Digest every computer's file, outbox and local files, and the store's files.

        Returns:
            One digest that changes when anything a computer or the store keeps changes.
        """
        digest = hashlib.sha256()
        for name in sorted(self.computers):
            computer = self.computers[name]
            digest.update(str(database_digest(computer.own.connection)).encode())
            for record in computer.outbox.records_for(SHARED):
                digest.update(encode_record(record))
            for local in sorted((computer.folder / "outgoing").glob("*")):
                digest.update(local.read_bytes())
            digest.update(repr(computer.work.tasks).encode())
        if isinstance(self.cloud, FakeCloudStore):
            digest.update(_files_digest(self.cloud))
        return digest.digest()

    def computer(  # noqa: PLR0913  # pylint: disable=too-many-arguments,too-many-locals  # One computer wires every part of the module, and a test may set each.
        self,
        name: str,
        *,
        register: bool = True,
        signer: Ed25519Signer | None = None,
        clock: TrustedClock | None = None,
        plan: FolderPlan | None = None,
        organisation: OrganisationId = ORGANISATION,
        reacts: bool = False,
        countersigned: bool = False,
        author: PersonId = PERSON,
        room: RoomWatchParts | None = None,
        notices: StoreNotices | None = None,
        kinds: Mapping[str, FolderKind] | None = None,
        bundles: bool = False,
        hashes: ProviderHashes | None = None,
        sharing: FolderSharing | None = None,
        storage: StorageProviderPort | None = None,
        backup: Path | None = None,
        coordinators: CoordinatorRoles | None = None,
        clock_error: ClockErrorCheck | None = None,
        named_holders: Mapping[ComputerKeyId, PersonId] | None = None,
        changes: StoreChanges | None = None,
        moves: FieldMoves | None = None,
        readers: FormatReaders = FORMAT_READERS,
        blanks: bool = False,
        stations: StationTexts | None = None,
        days: bool = False,
    ) -> Computer:
        """Add a computer with its own folder, key, files and exchange.

        Args:
            name: The computer's name; it names its data folder.
            register: Whether every computer already holds the registration of its key.
            signer: The key to use, for a computer restored from a backup; a new key by default.
            clock: The clock this computer reads, such as one from time servers; the world's by
                default.
            plan: The folders it exchanges; the world's shared folder by default.
            organisation: The organisation that its files name.
            reacts: Whether the module's own subscriber writes the rows of the arrived records,
                as on a real computer; by default a collector only remembers them.
            countersigned: Whether the computer checks the files with the sources of keys
                that the running core composes, the registry asked last (D-954).
            author: The person whose records the computer makes.
            room: The room reading that the exchange watches; None sends every record.
            notices: Where the exchange tells the computer's coordinator of the files that
                fail the arrival check and of the new keys that wait; None tells no one.
            kinds: The kind of each folder by its name, which lets the computer remove the
                misplaced copies that it finds; None removes none.
            bundles: Whether the computer receives past weeks from their weekly bundles and,
                as a coordinator's, packs them, as the running core does (D-596).
            hashes: The hashes that the storage reports, which check each uploaded bundle; None
                reads each bundle back (D-584).
            sharing: The storage that the access check reads, with ``kinds`` and ``notices``;
                None runs no access check (UC-10 E10).
            storage: The storage adapter of the service, such as one that knows the organisation's
                folders; one that knows no folder by default.
            backup: A folder that ``back_up`` wrote, whose files the computer opens as a restore
                leaves them (UC-10 E12); None gives new files.
            coordinators: Who held the coordinator role, which decides whether a witness counts
                (D-908); None counts no witness.
            clock_error: The check of the computer's clock; with ``notices``, each exchange
                reminds the computer's person of a clock that is off. With ``coordinators``, the
                computer witnesses the files that wait for their stamps when its person is a
                coordinator.
            named_holders: Keys that the test adds to the chain of trust with their holders, as
                a coordinator's countersignature would; None adds none (D-954).
            changes: The store's whole listings and lists of changes, which the computer's
                kept listing and its reading of the person files ask (UC-10 main.2); None lists
                each folder whole and reads no person file.
            moves: Who may read each field, so that the computer files the answers by their
                field's readers and copies the earlier ones; None files every answer in the
                plan's first folder (UC-43 V7.4).
            readers: The formats of the record file that the computer's version of PACHA reads
                (D-1093); by default those of the version under test.
            blanks: Whether the computer blanks what the acts of a coordinator name, as the
                running core does (D-953); ``coordinators`` then says who is one.
            stations: The protected stations whose fine position a coordinator's computer blanks;
                None blanks no position (UC-10 V8).
            days: Whether a coordinator's computer signs its day, and whether ``notices`` tell of
                three days without one, as the running core does (UC-10 E28).

        Returns:
            The computer.
        """
        folder = self.root / name
        if backup is None:
            folder.mkdir(parents=True)
        else:
            shutil.copytree(backup, folder)
        cloud = self.reached.get(name, self.cloud)
        clock = self.clock if clock is None else clock
        plan = Plan() if plan is None else plan
        signer = signer_for_test() if signer is None else signer
        if register:
            self.registry.add(signer)
        own = self.stack.enter_context(open_own_file(folder))
        rule: FolderRule = OneFolder(plan.written()[0])
        if kinds is not None:
            # A computer that knows the folder kinds files the coordinators' records as the
            # running core does, once it writes the coordinators' folder, the Field register's
            # positions included (D-354).
            folders = {kinds[f.folder]: f for f in plan.written() if f.folder in kinds}
            kind = FolderKind.COORDINATORS_FOLDER
            types = COORDINATOR_RECORD_TYPES | REGISTER_COORDINATOR_TYPES
            rule = TypeFolderRule(folders, dict.fromkeys(types, kind) if kind in folders else {})
        if moves is not None:
            rule = moves.rule(rule)
        outbox = self.stack.enter_context(RecordOutbox(folder / OUTBOX_FILE, rule))
        store = ExchangeStore(own)
        history = ArrivalHistory(own)
        key = signer.key
        this = ThisComputer(organisation=organisation, key=key)
        waiting = OwnWaitingRecords(store, outbox, plan.written())
        bus = RecordBus(history, waiting)
        collector = Collector()
        if reacts:
            bus.subscribe(SynchronisationSubscriber(own).subscriber)
        else:
            bus.subscribe(
                Subscriber(Module.SYNCHRONISATION, own, {"Answer": collector}, rebuilt={})
            )
        work = RecordingWork()
        secrets = FakeComputerKeyStore()
        notary = NotaryWatch(NotaryList(self.notaries, self.stopwatch))
        chain: KeyHolders = ChainHolders(own)
        if named_holders is not None:
            chain = NamedHolders(chain, named_holders)
        outgoing = Outgoing(
            computer=this,
            outbox=outbox,
            store=store,
            folders=plan,
            signers=Signers(signer),
            cloud=cloud,
            notary=notary,
            clock=clock,
            outgoing=folder / "outgoing",
        )
        listing = None if changes is None else KeptListings(own, changes)
        blankings = None
        if blanks:
            assert coordinators is not None  # nosec B101 # Only a coordinator's act blanks.
            blankings = Blankings(
                own=own,
                roles=coordinators,
                clock=clock,
                maker=RecordMaker(clock, key),
                outbox=outbox,
                bus=bus,
                kinds={} if kinds is None else kinds,
                fields=None if moves is None else moves.fields,
                stations=stations,
            )
        judgement = ActJudgement(store, self.acts, chain)
        incoming = Incoming(
            store=store,
            cloud=cloud,
            folders=plan,
            listing=listing,
            keys=(
                signing_keys(own, outbox, plan, signer, self.registry)
                if countersigned
                else self.registry
            ),
            readers=readers,
            stamps=FakeStampChecker(),
            clock=clock,
            organisation=organisation,
            judgement=judgement,
            coordinators=coordinators,
            bundles=BundledArrivals(own, cloud, clock) if bundles else None,
            blankings=blankings,
        )
        exchange = Exchange(
            computer=this,
            store=store,
            outgoing=outgoing,
            incoming=incoming,
            outbox=outbox,
            cloud=cloud,
            folders=plan,
            signers=Signers(signer),
            readers=readers,
            bus=bus,
            work=work,
            clock=clock,
            silence=StoreSilence(own, signer.key),
            shared=SharedFolderWatch(own, cloud=cloud, folders=plan, clock=clock),
            room=None
            if room is None
            else RoomWatch(own, room=room.room, clock=clock, notices=room.notices),
            findings=None if notices is None else FileFindings(own, clock=clock, notices=notices),
            new_keys=None
            if notices is None
            else WaitingKeyNotices(own, clock=clock, notices=notices),
            keys=None
            if sharing is None
            else KeyCheck(
                own=own,
                waiting=waiting,
                this_key=key,
                contacts=MemberContacts(own, cloud, sharing),
                answers=KeyAnswers(
                    own, signers=Signers(signer), outbox=outbox, bus=bus, clock=clock
                ),
                clock=clock,
                stamps=FakeStampChecker(),
            ),
            refusals=None
            if sharing is None or notices is None
            else RefusedKeyNotices(
                own, this_key=key, storage=sharing, clock=clock, notices=notices
            ),
            copies=None
            if kinds is None
            else CopyRemoval(
                own=own,
                cloud=cloud,
                kinds=kinds,
                outbox=outbox,
                bus=bus,
                maker=RecordMaker(clock, key),
                clock=clock,
            ),
            bundles=None
            if not bundles
            else Bundling(
                BundleServices(
                    own=own,
                    cloud=cloud,
                    hashes=hashes,
                    folders=plan,
                    outbox=outbox,
                    bus=bus,
                    maker=RecordMaker(clock, key),
                    clock=clock,
                    failures=FailedUploads(
                        own, OutboxFailureReports(RecordMaker(clock, key), outbox, bus)
                    ),
                    notices=notices,
                )
            ),
            access=None
            if sharing is None or kinds is None or notices is None
            else AccessCheck(
                own,
                storage=sharing,
                kinds=kinds,
                clock=clock,
                alert=AccessAlert(notices=notices, maker=RecordMaker(clock, key), outbox=outbox),
                waiting=waiting,
            ),
            witnessing=None
            if coordinators is None or clock_error is None
            else Witnessing(
                computer=this,
                store=store,
                outbox=outbox,
                folders=plan,
                notary=notary,
                clock=clock,
                roles=coordinators,
                clock_error=clock_error,
                holders=chain,
                notices=notices,
            ),
            listing=listing,
            third=None if moves is None else moves.third(own, cloud, outbox),
            mover=None if moves is None else moves.mover(own, outbox, RecordMaker(clock, key)),
            blankings=blankings,
            reminder=None
            if clock_error is None or notices is None
            else ClockReminder(clock_error, notices),
            days=None
            if not days
            else CoordinatorDays(
                own=own,
                folders=plan,
                outbox=outbox,
                bus=bus,
                maker=RecordMaker(clock, key),
                clock=clock,
                notices=notices,
            ),
            erased=None
            if kinds is None
            else ErasedPersonFiles(own, cloud, {kind: text for text, kind in kinds.items()}, clock),
            people=None if changes is None else PersonFileReading(own, cloud, changes, plan),
        )
        made = Computer(
            name=name,
            folder=folder,
            signer=signer,
            own=own,
            outbox=outbox,
            store=store,
            work=work,
            exchange=exchange,
            incoming=incoming,
            judgement=judgement,
            bus=bus,
            service=Synchronisation(
                own,
                Collaborators(
                    storage=storage or RcloneStorageProvider(cloud, ()),
                    secrets=secrets,
                    clock=clock,
                    settings=LocalSettings(FakeInterfaceLocale("en_US")),
                    outbox=outbox,
                    bus=bus,
                    assignments=FakeOpenAssignments(),
                    disk_lock=FakeDiskLock(),
                    exchange=exchange,
                    activity=FakeActivity(),
                    waiting=waiting,
                    annotation=FakeLateWork(),
                    people_read=SeenVersions.following(bus),
                    fields=NoChangedFields(),
                ),
            ),
            collector=collector,
            history=history,
            waiting_records=waiting,
            clock=clock,
            author=author,
            secrets=secrets,
        )
        self.computers[name] = made
        return made


def back_up(computer: Computer, folder: Path) -> Path:
    """Copy a computer's files into a new folder, as a backup program copies the disk.

    SQLite's backup copies each file with what its write-ahead log holds, so the copy reads as the
    computer's files read at that instant.

    Args:
        computer: The computer.
        folder: A folder that does not exist yet.

    Returns:
        The folder, which ``World.computer`` opens through its ``backup`` argument.
    """
    folder.mkdir(parents=True)
    for database in computer.folder.glob("*.sqlite3"):
        with (
            closing(open_file(database)) as source,
            closing(open_file(folder / database.name)) as copy,
        ):
            source.backup(copy)
    for local in (computer.folder / "outgoing").glob("*"):
        (folder / "outgoing").mkdir(exist_ok=True)
        shutil.copy2(local, folder / "outgoing" / local.name)
    return folder


def waiting_file(name: str, fingerprint: str) -> ReceivedFile:
    """Give a file that waits for its stamps, as the store keeps it until ``settle`` accepts it.

    Args:
        name: The file's name in the folder of records of 7 January 2030.
        fingerprint: The file's own fingerprint, as the check gave it.

    Returns:
        The file, seen at the fake clock's start.
    """
    return ReceivedFile(
        path=f"shared/records/2030-01-07/{name}.jsonl",
        key=None,
        folder=None,
        number=None,
        fingerprint=Fingerprint(fingerprint),
        state=FileState.WAITING_FOR_STAMPS,
        reason=None,
        arrived_at=None,
        seen_at=START,
        content=None,
    )


@dataclass(frozen=True)
class FixedCoordinators(CoordinatorRoles):
    """Names the coordinators of a test, each with the instant from which she holds the role.

    Attributes:
        since: Each coordinator's first instant in the role.
    """

    since: Mapping[PersonId, dt.datetime]

    def is_coordinator(self, person: PersonId, at: dt.datetime) -> bool:
        """Tell whether the person held the role at the instant.

        Args:
            person: The person.
            at: The instant.

        Returns:
            True from her first instant in the role on.
        """
        first = self.since.get(person)
        return first is not None and at >= first

    def was_coordinator(self, person: PersonId, by: dt.datetime) -> bool:
        """Tell whether the person held the role by the instant, which no role of a test ends."""
        return self.is_coordinator(person, by)


@dataclass(frozen=True)
class NamedHolders(KeyHolders):
    """Adds the keys that a test names to the chain of trust, as a countersignature would.

    Attributes:
        chain: The chain that the computer's own records give.
        named: The keys that the test adds, with their holders.
    """

    chain: KeyHolders
    named: Mapping[ComputerKeyId, PersonId]

    def holders(self) -> Mapping[ComputerKeyId, PersonId]:
        """Give the chain's holders and the named ones.

        Returns:
            Each key's holder.
        """
        return {**self.chain.holders(), **self.named}


def _files_digest(cloud: FakeCloudStore) -> bytes:
    digest = hashlib.sha256()
    for name, content in sorted(cloud.files.items()):
        digest.update(name.encode())
        digest.update(content)
    return digest.digest()


@contextmanager
def world_in(
    root: Path, cloud: CloudStore | None = None, start: dt.datetime = START
) -> Iterator[World]:
    """Open a world in a folder; the files close at the end of the with block.

    Args:
        root: The test's own folder.
        cloud: The cloud store; a fake that can stop halfway by default.
        start: The first instant of the world's clock.

    Yields:
        The world, with no computer yet.
    """
    clock = FakeClock(start)
    notaries = [FakeNotary("first notary", clock), FakeNotary("second notary", clock)]
    with ExitStack() as stack:
        yield World(
            root=root,
            clock=clock,
            cloud=HalfWritingStore() if cloud is None else cloud,
            registry=Registry(),
            notaries=notaries,
            stopwatch=FakeStopwatch(),
            stack=stack,
        )
