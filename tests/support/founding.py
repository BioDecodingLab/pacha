"""A computer of one test, composed to found an organisation and to replace its client.

The world opens Synchronisation and membership's own SQLite file and the outbox's file in a
folder of the test, plugs the fakes behind the storage, the secure store and the clock, and
subscribes the module's own handlers to a real bus, so that a founding writes real rows and
real waiting records (C12 of D-1066, D-1119). The storage is the real adapter over the fake cloud
store, so a test sees the folders and files that the adapter makes.
"""

import datetime as dt
import hashlib
import json
from collections.abc import Collection, Iterator
from collections.abc import Set as AbstractSet
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final
from uuid import UUID

from pacha.shared_kernel.bus import RecordBus, WaitingRecord, WaitingRecords
from pacha.shared_kernel.dtos import (
    AssignmentSummary,
    BackupHeld,
    FieldStateChange,
    FoundingDetails,
    RecordFileRef,
    SharedFolder,
    StorageAccess,
    StorageClient,
)
from pacha.shared_kernel.enumerations import (
    ClientAudience,
    FolderKind,
    Role,
    StorageKind,
    SynchronisationScope,
    SynchronisationTrigger,
)
from pacha.shared_kernel.files import OwnFile, database_digest
from pacha.shared_kernel.identifiers import ClientId, PersonId, StorageAccountId, StoragePlaceId
from pacha.shared_kernel.own_lock import open_file
from pacha.shared_kernel.records import Record
from pacha.shared_kernel.seen_versions import SeenVersions
from pacha.shared_kernel.services import OUTBOX_FILE, OneFolder, RecordOutbox
from pacha.shared_kernel.values import UncountedAnswer
from pacha.shared_kernel.views import ExchangeLog
from pacha.synchronisation.activity import PersonActivity
from pacha.synchronisation.adapters.organisation_folder import KeptOrganisationFolder
from pacha.synchronisation.assignments import AssignmentsOfAPerson
from pacha.synchronisation.changed_fields import FieldsOfAnExchange
from pacha.synchronisation.domain import LocalSettings
from pacha.synchronisation.exchange_sources import ExchangeRun, FolderList
from pacha.synchronisation.folder_paths import WholeFolder
from pacha.synchronisation.late_acts import UncountedAnswersSource
from pacha.synchronisation.ports import StampChecker
from pacha.synchronisation.records import FOUNDING_RECORD
from pacha.synchronisation.service import Collaborators, Synchronisation
from pacha.synchronisation.subscriber import SynchronisationSubscriber
from pacha.synchronisation.tables import open_own_file
from pacha.synchronisation.waiting_keys import SignUpsToConfirm
from pacha.synchronisation.waiting_records import ThisComputersWaiting
from tests.support.bus import History
from tests.support.clock import FakeClock
from tests.support.secret_stores import FakeComputerKeyStore
from tests.support.storage_console import ConsoleScript, ScriptedStorage
from tests.support.synchronisation import FakeCloudStore, FakeDiskLock, FakeInterfaceLocale

# The one folder that every record of a test goes to, since each test founds one organisation.
SHARED: Final = SharedFolder(folder="shared", shared_by="the founder")
PLACE: Final = StoragePlaceId("Mi unidad")
CLIENT: Final = StorageClient(
    client_id=ClientId("1234-invented.apps.example.org"),
    secret="an invented secret",  # noqa: S106  # An invented value for a fake client.
    secret_expiry=dt.date(2031, 6, 1),
    audience=ClientAudience.EXTERNAL,
    published_confirmed=True,
)
NEW_CLIENT = StorageClient(
    client_id=ClientId("5678-replacement.apps.example.org"),
    secret="another invented secret",  # noqa: S106  # An invented value for a fake client.
    secret_expiry=dt.date(2032, 6, 1),
    audience=CLIENT.audience,
    published_confirmed=True,
)
DETAILS: Final = FoundingDetails(
    organisation_name="Andean Camera Group",
    full_name="Ana Quispe",
    display_name="Ana Q.",
    contact="ana@example.org",
)


class NoExchange:
    """The exchange of a computer whose test runs none, so a run fails the test."""

    def run(
        self, member: PersonId, trigger: SynchronisationTrigger, scope: SynchronisationScope
    ) -> None:
        """Fail, since the test composed no exchange.

        Raises:
            AssertionError: Always.
        """
        del member, trigger, scope  # No exchange runs.
        message = "this test composes no exchange; tests/support/exchange_world.py composes one"
        raise AssertionError(message)

    def remove_misplaced_copy(
        self, coordinator: PersonId, misplaced_copy: RecordFileRef, found_in: FolderKind
    ) -> None:
        """Fail, since the test composed no exchange, which holds the cloud store.

        Raises:
            AssertionError: Always.
        """
        del coordinator, misplaced_copy, found_in  # No copy is removed.
        message = "this test composes no exchange; tests/support/exchange_world.py composes one"
        raise AssertionError(message)

    def pack_bundles(self, coordinator: PersonId) -> None:
        """Fail, since the test composed no exchange, which holds the cloud store.

        Raises:
            AssertionError: Always.
        """
        del coordinator  # No bundle is packed.
        message = "this test composes no exchange; tests/support/exchange_world.py composes one"
        raise AssertionError(message)

    def packs_for(self, member: PersonId) -> bool:
        """Pack nothing, since the test composed no exchange.

        Returns:
            False.
        """
        del member  # No exchange ran.
        return False


@dataclass
class NotedExchange(NoExchange):
    """The exchange of a computer that signs a person up, which notes each run and moves nothing.

    A sign-up ends with an exchange (UC-44 main.4). The records of the sign-up stay in the outbox,
    as they do on a computer that is offline, so a test reads there what the sign-up wrote.

    Attributes:
        runs: The person, the trigger and the scope of each run, in order.
        failure: What the next runs raise once noted; None lets them end.
    """

    runs: list[tuple[PersonId, SynchronisationTrigger, SynchronisationScope]] = field(
        default_factory=list
    )
    failure: Exception | None = None

    def run(
        self, member: PersonId, trigger: SynchronisationTrigger, scope: SynchronisationScope
    ) -> None:
        """Note the run, and raise the failure that the test arranged.

        Args:
            member: The person whose act started the exchange.
            trigger: What started the exchange.
            scope: Whether the exchange carries media too, or the records only.
        """
        self.runs.append((member, trigger, scope))
        if self.failure is not None:
            raise self.failure


class NoChangedFields(FieldsOfAnExchange):
    """Annotation's view of the fields that an exchange changed, for a test that annotates none."""

    def changed_by(
        self, exchanges: Collection[ExchangeLog], reader: PersonId, roles: AbstractSet[Role]
    ) -> list[FieldStateChange]:
        """Give no field.

        Args:
            exchanges: The exchanges that the report covers.
            reader: The person who reads the report.
            roles: The roles that she holds now.

        Returns:
            An empty list.
        """
        del exchanges, reader, roles
        return []


@dataclass
class FakeOpenAssignments(AssignmentsOfAPerson):
    """Annotation's view of open assignments, with the people a test gives one.

    Attributes:
        holders: The people who hold an open assignment, each with one summary.
    """

    holders: dict[PersonId, AssignmentSummary] = field(default_factory=dict)

    def open_of(self, person: PersonId) -> list[AssignmentSummary]:
        """Give the open assignments of a person: one for a holder, none for anyone else.

        Args:
            person: The person asked about.

        Returns:
            Her open assignments.
        """
        return [self.holders[person]] if person in self.holders else []

    def held_by(self, person: PersonId) -> list[AssignmentSummary]:
        """Give the same assignments, since the fake knows none that ended.

        Args:
            person: The person asked about.

        Returns:
            Her open assignments.
        """
        return self.open_of(person)


@dataclass
class FakeLateWork:
    """Stands in for Annotation's view of the late answers (``UncountedAnswersSource``).

    Attributes:
        uncounted: The answers that Annotation keeps as not counted.
        source: Annotation's real view, when a test opens its file beside this computer.
    """

    uncounted: list[UncountedAnswer] = field(default_factory=list)
    source: UncountedAnswersSource | None = None

    def uncounted_answers(self) -> list[UncountedAnswer]:
        """Give the answers that do not count."""
        return self.uncounted if self.source is None else self.source.uncounted_answers()


@dataclass
class FakeActivity:
    """Stands in for the views of other modules that count a person's work (C12 of D-1066).

    Attributes:
        backups: The backups that hold each person's files, by person.
        imported: What each person imported, by person.
        started: The runs that each person started, by person.
        accepted: The models that each person accepted, by person.
    """

    backups: dict[PersonId, list[BackupHeld]] = field(default_factory=dict)
    imported: dict[PersonId, int] = field(default_factory=dict)
    started: dict[PersonId, int] = field(default_factory=dict)
    accepted: dict[PersonId, int] = field(default_factory=dict)

    def backups_holding_person_files(self, person: PersonId) -> list[BackupHeld]:
        """Give the backups that the test said hold the person's files."""
        return list(self.backups.get(person, []))

    def imported_by(self, person: PersonId) -> int:
        """Give what the test said the person imported."""
        return self.imported.get(person, 0)

    def started_by(self, person: PersonId) -> int:
        """Give the runs that the test said the person started."""
        return self.started.get(person, 0)

    def accepted_by(self, person: PersonId) -> int:
        """Give the models that the test said the person accepted."""
        return self.accepted.get(person, 0)


def access(*, with_client: bool = True) -> StorageAccess:
    """Give the storage access of a founder who signed in through a client, or of a network drive.

    Args:
        with_client: True for a storage account and its client; False for a network drive, which
            needs neither (D-812).

    Returns:
        The access.
    """
    if with_client:
        return StorageAccess(
            storage=StorageKind.GOOGLE_DRIVE,
            client=CLIENT,
            account=StorageAccountId("ana@example.org"),
            login=None,
        )
    return StorageAccess(storage=StorageKind.NETWORK_DRIVE, client=None, account=None, login=None)


@dataclass(frozen=True)
class _NotLanded(WaitingRecords):
    """This computer's waiting records, without those that the test landed.

    An exchange takes a sent record out of the outbox and keeps its arrived line in the module's
    file. A test lands a record in ``arrivals`` without an exchange, so the outbox still holds it.

    Attributes:
        kept: The records in the outbox and in the files that wait for their stamps.
        arrivals: The records that the test landed.
    """

    kept: WaitingRecords
    arrivals: History

    def waiting(self) -> list[WaitingRecord]:
        """List the waiting records whose line the test has not landed.

        Returns:
            The records, in the order this computer made them.
        """
        landed = {item.fingerprint for item in self.arrivals.arrivals.values()}
        return [item for item in self.kept.waiting() if item.fingerprint not in landed]

    def completes_history(self) -> bool:
        """Tell that no record is missing, since a landed record leaves this list at once."""
        return True


@dataclass
class FoundingWorld:  # pylint: disable=too-many-instance-attributes  # One handle for each part of a computer.
    """One computer in one test: its files, its fakes and the service composed over them.

    Attributes:
        folder: The test's data folder, which holds the module's file and the outbox's file.
        own: The module's own SQLite file.
        outbox: The records that wait to be sent.
        bus: The event bus, with the module's subscriber on it.
        cloud: The fake cloud store behind the storage adapter.
        secrets: The fake secure store.
        clock: The fake trusted clock.
        console: What the scripted provider answers; the test changes it before it calls.
        disk_lock: The fake disk lock.
        service: The service under test.
        arrivals: The records that arrived, which the bus reads; a test lands a record here and
            calls ``bus.catch_up``, as the exchange does once a file passes the check.
        activity: What the views of other modules say of each person's work and backups.
        late_work: What Annotation's views say of the late acts.
    """

    folder: Path
    own: OwnFile
    outbox: RecordOutbox
    bus: RecordBus
    cloud: FakeCloudStore
    secrets: FakeComputerKeyStore
    clock: FakeClock
    console: ConsoleScript
    disk_lock: FakeDiskLock
    service: Synchronisation
    arrivals: History = field(default_factory=History)
    activity: FakeActivity = field(default_factory=FakeActivity)
    late_work: FakeLateWork = field(default_factory=FakeLateWork)

    def snapshot(self) -> bytes:
        """Digest the module's file, the waiting records, the cloud store and the secure store.

        From the secure store, the digest takes the private keys and the login's storage account.
        The digest leaves out a client's secret, which a failed founding leaves in place and the
        retry replaces (UC-46 E9). The digest also leaves out an unread recovery code, which lives
        only in memory until ``get_founding_summary`` takes it (D-1004).

        Returns:
            A digest that changes when any of them changes.
        """
        digest = hashlib.sha256()
        digest.update(str(database_digest(self.own.connection)).encode())
        for record in self.outbox.records_for(SHARED):
            digest.update(record.model_dump_json().encode())
        digest.update(json.dumps(sorted(self.cloud.files)).encode())
        digest.update(json.dumps(sorted(self.cloud.folders)).encode())
        digest.update(json.dumps(sorted(self.secrets.private_keys)).encode())
        digest.update(repr(self.secrets.login_account()).encode())
        return digest.digest()


@contextmanager
def founding_world(  # noqa: PLR0913  # pylint: disable=too-many-arguments,too-many-locals  # One argument for each part of a computer that a test may prepare.
    folder: Path,
    *,
    locale: str | None = "en_US",
    cloud: FakeCloudStore | None = None,
    secrets: FakeComputerKeyStore | None = None,
    assignments: AssignmentsOfAPerson | None = None,
    activity: PersonActivity | None = None,
    organisation_root: str | None = None,
    console: ConsoleScript | None = None,
    clock: FakeClock | None = None,
    exchange: ExchangeRun | None = None,
    stamps: StampChecker | None = None,
    fields: FieldsOfAnExchange | None = None,
) -> Iterator[FoundingWorld]:
    """Open a computer in a folder, and close its files when the block ends.

    Args:
        folder: The test's folder for PACHA's data; it must exist.
        locale: The locale that the computer reports, such as «es_EC»; None for no locale.
        cloud: A cloud store the test prepared, such as one that refuses a write.
        secrets: A secure store the test prepared.
        assignments: The reader of a person's assignments; the default fake holds none.
        activity: The reader of what a person imported, started and accepted, and of the backups;
            the default is the world's ``FakeActivity``.
        organisation_root: The folder «PACHA · name» of an organisation that another computer
            founded, for a computer that joins it; None for a computer that founds its own.
        console: What the provider answers; the default script has no account, no folder and a
            storage that answers.
        clock: The trusted clock; the default starts at the clock's invented instant.
        exchange: The exchange that ``synchronise`` runs; the default fails the test, since most
            tests compose none.
        stamps: The check of a notary's stamp, with which a coordinator's computer lists the
            sign-ups that wait on a network drive, as the composed core does (UC-44 E2.4); None
            for a computer that lists its own records alone.
        fields: The view of the fields that an exchange changed; the default fake lists none.

    Yields:
        The world.
    """
    cloud = FakeCloudStore() if cloud is None else cloud
    secrets = FakeComputerKeyStore() if secrets is None else secrets
    clock = FakeClock() if clock is None else clock
    console = ConsoleScript() if console is None else console
    disk_lock = FakeDiskLock()
    fake_activity = FakeActivity()
    with open_own_file(folder) as own, RecordOutbox(folder / OUTBOX_FILE, OneFolder(SHARED)) as out:
        arrivals = History()
        sign_ups = None if stamps is None else SignUpsToConfirm(own, out, clock, stamps)
        kept = ThisComputersWaiting(own, out, FolderList((SHARED,)), sign_ups)
        bus = RecordBus(arrivals, _NotLanded(kept, arrivals))
        bus.subscribe(SynchronisationSubscriber(own).subscriber)
        late_work = FakeLateWork()
        collaborators = Collaborators(
            storage=ScriptedStorage(
                cloud,
                console,
                organisation=None if organisation_root is None else WholeFolder(organisation_root),
                kept=KeptOrganisationFolder(own),
            ),
            secrets=secrets,
            clock=clock,
            settings=LocalSettings(FakeInterfaceLocale(locale)),
            outbox=out,
            bus=bus,
            assignments=FakeOpenAssignments() if assignments is None else assignments,
            disk_lock=disk_lock,
            exchange=NoExchange() if exchange is None else exchange,
            activity=fake_activity if activity is None else activity,
            # The queries read this computer's records that have not arrived from the outbox
            # and the module's file, as the composed core does (D-1091).
            waiting=kept,
            annotation=late_work,
            people_read=SeenVersions.following(bus),
            fields=NoChangedFields() if fields is None else fields,
        )
        yield FoundingWorld(
            folder,
            own,
            out,
            bus,
            cloud,
            secrets,
            clock,
            console,
            disk_lock,
            Synchronisation(own, collaborators),
            arrivals,
            fake_activity,
            late_work=late_work,
        )


def waiting_records(world: FoundingWorld) -> dict[str, Record]:
    """Give the records that wait in the outbox, by type; each type is written once.

    Args:
        world: The computer.

    Returns:
        The records, such as the FoundingRecord and the Organisation record.
    """
    waiting = world.outbox.records_for(SHARED)
    by_type = {record.type: record for record in waiting}
    assert len(by_type) == len(waiting), "founding writes one record of each type"
    return by_type


def founder_id(world: FoundingWorld) -> PersonId:
    """Read the identifier of the only person of a founded organisation, the founder.

    Args:
        world: A computer that has founded an organisation.

    Returns:
        Her identifier.
    """
    row = world.own.connection.execute('SELECT "id" FROM "person"').fetchone()
    return PersonId(UUID(row[0]))


def waiting_fingerprint_of_founding(world: FoundingWorld) -> str:
    """Read the fingerprint that the outbox keeps for the founding record's line.

    The outbox computes it when it stores the line, apart from the code under test, so a test
    compares what the module's file and the join code carry against it (D-1092).

    Args:
        world: A computer that has founded an organisation.

    Returns:
        The SHA-256 of the line, in lower-case hexadecimal.
    """
    founding = waiting_records(world)[FOUNDING_RECORD]
    connection = open_file(world.folder / OUTBOX_FILE)
    try:
        row = connection.execute(
            "SELECT fingerprint FROM outbox_records WHERE identifier = ?",
            (str(founding.identifier),),
        ).fetchone()
    finally:
        connection.close()
    return str(row[0])
