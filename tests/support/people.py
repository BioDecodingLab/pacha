"""Computers of one test that record people, and the helpers that arrange a state beside them.

A world of tests/support/founding.py founds an organisation; the helpers here add people to it
the way the operations do, from the same domain classes and the same bus, without calling the
operation under test (D-1047). A second world joins the founder's organisation over the same
fake cloud store, as the computer of a person who signs up (C12 of D-1066, D-1119).
"""

import datetime as dt
import hashlib
import json
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
from typing import Final

from pydantic import JsonValue

from pacha.shared_kernel.dtos import (
    AssignmentSummary,
    PersonChanges,
    PersonData,
    RoleGrantData,
    SignUpRequest,
)
from pacha.shared_kernel.enumerations import (
    AssignmentKind,
    AssignmentState,
    FolderKind,
    InterfaceLanguage,
    PersonStatus,
    Role,
)
from pacha.shared_kernel.files import OwnFile
from pacha.shared_kernel.frozen import FrozenModel
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    BatchId,
    ComputerKeyId,
    OrganisationId,
    PersonId,
    RecordId,
    StorageAccountId,
    TaxonomicGroupId,
)
from pacha.shared_kernel.records import Record, Verdict, encode_record, fingerprint_of, make_record
from pacha.synchronisation.domain import ComputerKey, folder_name_of
from pacha.synchronisation.exchange_sources import ExchangeRun
from pacha.synchronisation.exchange_store import ExchangeStore, ReadRecord
from pacha.synchronisation.ports import PersonFiles, StorageProviderPort
from pacha.synchronisation.records import (
    BLANKING_ACT,
    PERSON,
    PERSON_FILE_ERASURE,
    PersonBody,
    RecordMaker,
)
from pacha.synchronisation.store import MembershipRows
from tests.support.exchange_world import EveryActCounts, waiting_file
from tests.support.founding import (
    DETAILS,
    PLACE,
    SHARED,
    FakeOpenAssignments,
    FoundingWorld,
    NotedExchange,
    access,
    founding_world,
)

ORGANISATION_ROOT: Final = f"{PLACE}/{folder_name_of(DETAILS.organisation_name)}"
"""The folder «PACHA · name» that the founding of ``founded_world`` makes in the fake store."""

# Two taxonomic groups of the organisation's species list, invented for the tests.
BIRDS: Final = TaxonomicGroupId(uuid.UUID("5d1c1f0e-7a52-4c1b-9a35-2b7f3e8d6a10"))
RODENTS: Final = TaxonomicGroupId(uuid.UUID("a3c8e2b4-6f19-4d07-8e51-9c4d7b2a1f33"))
SPECIES_LIST: Final = frozenset({BIRDS, RODENTS})

IRIS_ACCOUNT: Final = StorageAccountId("iris.calderon@example.org")
LENA_ACCOUNT: Final = StorageAccountId("lena.arce@example.org")
IRIS: Final = PersonData(
    full_name="Iris Calderon",
    contact=str(IRIS_ACCOUNT),
    roles=frozenset({Role.ANNOTATOR, Role.EXPERT}),
    specialty=frozenset({BIRDS}),
)
NUNO: Final = PersonData(
    full_name="Nuno Paredes",
    contact="nuno.paredes@example.org",
    roles=frozenset({Role.ANNOTATOR, Role.EXPERT}),
    specialty=frozenset({BIRDS}),
)
SELMA: Final = PersonData(
    full_name="Selma Ortiz",
    contact="selma.ortiz@example.org",
    roles=frozenset({Role.COORDINATOR}),
    specialty=frozenset(),
)


def sign_up_request(
    organisation: OrganisationId,
    *,
    full_name: str = IRIS.full_name,
    display_name: str = "Iris C.",
    language: InterfaceLanguage = InterfaceLanguage.SPANISH,
) -> SignUpRequest:
    """Make the request of an invited person who accepted her organisation's commitment.

    Args:
        organisation: The organisation she joins.
        full_name: The full name she keeps or writes.
        display_name: The display name she writes.
        language: The language she chooses.

    Returns:
        The request.
    """
    return SignUpRequest(
        organisation=organisation,
        full_name=full_name,
        display_name=display_name,
        language=language,
        commitment_accepted=True,
        credentials=None,
    )


def no_changes() -> "dict[str, object]":
    """Give the fields of a ``PersonChanges`` that change nothing, for a test to override.

    Returns:
        The fields, with no grant, no removal, no specialty and no status.
    """
    return {
        "roles_to_grant": (),
        "roles_to_remove": frozenset[Role](),
        "specialty": None,
        "status": None,
    }


def grant_of(role: Role, **fields: object) -> RoleGrantData:
    """Make a grant of a role with no end and no time limit, for a test to override.

    Args:
        role: The role to grant.
        **fields: The fields of ``RoleGrantData`` to set, such as ``ends_on``.

    Returns:
        The grant data.
    """
    base: dict[str, object] = {
        "role": role,
        "ends_on": None,
        "specialty": frozenset[TaxonomicGroupId](),
        "escalation_days": None,
        "review_batch_days": None,
    }
    return RoleGrantData.model_validate({**base, **fields})


def specialist_grant_of(specialty: frozenset[TaxonomicGroupId]) -> RoleGrantData:
    """Make the grant of a specialist who has an end date and both time limits.

    Args:
        specialty: The taxonomic groups that the grant carries.

    Returns:
        The grant data, which ends on 30 June 2030.
    """
    return grant_of(
        Role.SPECIALIST,
        ends_on=dt.date(2030, 6, 30),
        specialty=specialty,
        escalation_days=3,
        review_batch_days=14,
    )


def an_open_assignment(holder: PersonId) -> AssignmentSummary:
    """Make an assignment that its holder still works on.

    Args:
        holder: The person who holds it.

    Returns:
        The summary that Annotation's view gives.
    """
    return AssignmentSummary(
        assignment=AssignmentId(uuid.uuid4()),
        batch=BatchId(uuid.uuid4()),
        code=None,
        kind=AssignmentKind.ANNOTATION,
        state=AssignmentState.BEING_WORKED,
        sequences_left=None,
        media_size=None,
        holder=holder,
        sequence_count=None,
    )


def person_ids(world: FoundingWorld) -> list[PersonId]:
    """List the people of a computer's file in the order of their identifiers.

    Args:
        world: The computer.

    Returns:
        Their identifiers.
    """
    rows = world.own.connection.execute('SELECT "id" FROM "person" ORDER BY "id"').fetchall()
    return [PersonId(uuid.UUID(row[0])) for row in rows]


def organisation_of(world: FoundingWorld) -> OrganisationId:
    """Give the organisation that a computer's file holds.

    Args:
        world: A computer that founded or joined the organisation.

    Returns:
        The organisation's identifier.
    """
    row = world.own.connection.execute('SELECT "id" FROM "organisation"').fetchone()
    return OrganisationId(uuid.UUID(row[0]))


def founder_of(world: FoundingWorld) -> PersonId:
    """Give the one person that a founding leaves in a computer's file.

    Args:
        world: The computer that founded the organisation.

    Returns:
        The founder.
    """
    (founder,) = person_ids(world)
    return founder


@contextmanager
def founded_world(
    folder: Path,
    *,
    locale: str | None = "en_US",
    assignments: FakeOpenAssignments | None = None,
) -> Iterator[tuple[FoundingWorld, PersonId]]:
    """Open a computer, found the organisation on it and give its founder.

    Args:
        folder: The test's folder for PACHA's data.
        locale: The locale that the computer reports, such as «es_EC».
        assignments: The open assignments that the test gives some people.

    Yields:
        The computer and the founder, who is its one coordinator.
    """
    with founding_world(folder, locale=locale, assignments=assignments) as world:
        world.service.found_organisation(access(), PLACE, DETAILS)
        yield world, founder_of(world)


@contextmanager
def joining_world(
    folder: Path,
    founder: FoundingWorld,
    *,
    locale: str | None = "en_US",
    exchange: ExchangeRun | None = None,
) -> Iterator[FoundingWorld]:
    """Open another computer that holds the founder's records and reads the founder's cloud store.

    Args:
        folder: The folder of the other computer's data, which must exist.
        founder: The computer that founded the organisation.
        locale: The locale that the other computer reports, such as «es_EC».
        exchange: The exchange that ends a sign-up; the default notes it and moves nothing.

    Yields:
        The other computer, whose file holds the rows that the founder's records give.
    """
    with founding_world(
        folder,
        locale=locale,
        cloud=founder.cloud,
        organisation_root=ORGANISATION_ROOT,
        exchange=NotedExchange() if exchange is None else exchange,
    ) as world:
        deliver(founder, world)
        yield world


def deliver(source: FoundingWorld, target: FoundingWorld) -> None:
    """Hand every record that waits on one computer to another computer's bus.

    The handlers write the same rows when they handle a record twice, so a test may deliver
    again after a new act.

    Args:
        source: The computer that made the records.
        target: The computer that receives them.
    """
    target.bus.hand_on_waiting(source.outbox.records_for(SHARED))


def add_second_coordinator(
    world: FoundingWorld, second: FoundingWorld, founder: PersonId
) -> PersonId:
    """Make a second coordinator who acts on another computer.

    She signs up on the second computer and the founder gives her the coordinator role. Both
    computers hold her records afterwards, so she may act on the second one, and her acts reach
    the founder's computer through ``deliver``.

    Args:
        world: The founder's computer.
        second: The computer that joined the founder's organisation and where she signs up.
        founder: The coordinator who gives her the role.

    Returns:
        The second coordinator, whose display name is «Lena A.».
    """
    request = sign_up_request(
        organisation_of(second), full_name="Lena Arce", display_name="Lena A."
    )
    second.service.sign_up(LENA_ACCOUNT, request)
    deliver(second, world)
    row = world.own.connection.execute(
        'SELECT "id" FROM "person" WHERE "display_name" = ?', ("Lena A.",)
    ).fetchone()
    lena = PersonId(uuid.UUID(row[0]))
    promotion = PersonChanges.model_validate(
        {**no_changes(), "roles_to_grant": (grant_of(Role.COORDINATOR),)}
    )
    world.service.update_person(founder, lena, promotion)
    deliver(world, second)
    return lena


def key_of(world: FoundingWorld, person: PersonId) -> ComputerKey:
    """Give the key that a computer's secure store holds for a person.

    Args:
        world: The computer.
        person: The person whose key it is.

    Returns:
        The key, with its private part.
    """
    with world.own.transaction() as connection:
        keys = MembershipRows(connection).keys_of(person)
    (held,) = [world.secrets.keys[key] for key in keys if key in world.secrets.keys]
    return held


def maker_of(world: FoundingWorld, coordinator: PersonId) -> RecordMaker:
    """Make the record maker of a person's key that this computer holds."""
    key = key_of(world, coordinator).computer_key
    return RecordMaker(world.clock, key)


def storage_of(world: FoundingWorld) -> StorageProviderPort:
    """Give the storage port through which a computer's operations write the person files.

    Args:
        world: The computer.

    Returns:
        The port, so that a test writes a file as an operation of that computer does.
    """
    return world.service._collaborators.storage  # noqa: SLF001  # pylint: disable=protected-access  # The same port as the operations.


def add_person(world: FoundingWorld, coordinator: PersonId, data: PersonData) -> PersonId:
    """Record a person as a coordinator does, without calling ``create_person``.

    The helper uses the same domain classes, the outbox, the bus and the person files as the
    operation, so a test can arrange a state that already holds her.

    Args:
        world: The coordinator's computer.
        coordinator: The coordinator, whose key signs the records.
        data: What the coordinator gives.

    Returns:
        The new person.
    """
    with world.own.transaction() as connection:
        organisation = MembershipRows(connection).organisation()
    assert organisation is not None
    admitted = organisation.admit(data, InterfaceLanguage.ENGLISH, clock=world.clock)
    maker = maker_of(world, coordinator)
    made = [
        admitted.person.record_of(maker, author=coordinator),
        *(grant.record_of(maker, coordinator) for grant in admitted.grants),
    ]
    storage = storage_of(world)
    storage.write_contact_file(admitted.person.id, data.contact)
    storage.write_person_file(
        PersonFiles(
            person=admitted.person.id,
            full_name=data.full_name,
            display_name=None,
            contact=data.contact,
        )
    )
    world.outbox.append(*made)
    world.bus.hand_on_waiting(made)
    with world.own.transaction() as connection:
        MembershipRows(connection).put_person_names(
            admitted.person.id, data.full_name, data.contact
        )
    world.clock.advance(dt.timedelta(milliseconds=2))
    return admitted.person.id


def hand_in(
    world: FoundingWorld,
    coordinator: PersonId,
    record_type: str,
    body: FrozenModel,
    *,
    superseded_record: RecordId | None = None,
) -> RecordId:
    """Hand a coordinator's record to the bus, as another computer's act that arrived.

    Args:
        world: The computer that receives it.
        coordinator: The coordinator who made the act and whose key signs it.
        record_type: The record's type, such as ``PERSON``.
        body: What the record carries.
        superseded_record: The record that this one replaces, such as the grant that a removal
            ends.

    Returns:
        The record's identifier.
    """
    record = maker_of(world, coordinator).make(
        record_type, body, author=coordinator, superseded_record=superseded_record
    )
    world.outbox.append(record)
    world.bus.hand_on_waiting([record])
    world.clock.advance(dt.timedelta(milliseconds=2))
    return record.identifier


def set_inactive(world: FoundingWorld, coordinator: PersonId, person: PersonId) -> None:
    """Make a person inactive through a record, as a coordinator's earlier act.

    Args:
        world: The computer.
        coordinator: The coordinator who made the act.
        person: The person to set inactive.
    """
    with world.own.transaction() as connection:
        organisation = MembershipRows(connection).organisation()
    assert organisation is not None
    body = PersonBody(person=person, organisation=organisation.id, status=PersonStatus.INACTIVE)
    hand_in(world, coordinator, PERSON, body)


def name_person(
    world: FoundingWorld, coordinator: PersonId, person: PersonId, display_name: str
) -> None:
    """Give a person a display name through a record, as her sign-up on another computer does.

    Args:
        world: The computer that receives the record.
        coordinator: The coordinator whose key signs the record that stands in for hers.
        person: The person who takes the name.
        display_name: The name.
    """
    body = PersonBody(person=person, organisation=organisation_of(world), display_name=display_name)
    hand_in(world, coordinator, PERSON, body)


def arrive_record(world: FoundingWorld, record: Record) -> None:
    """Keep a record in the record table as the exchange keeps each record that arrives (S9).

    The exchange keeps every arrived record, whatever its type, and the bus hands a record only to
    the modules that subscribe to its type. A test that needs a record of another module, such as
    an answer, writes its row here.

    Args:
        world: The computer that received the record.
        record: The record, with its verdict.
    """
    keep_arrived(world.own, record)


def land_waiting(world: FoundingWorld, stamp: dt.datetime) -> None:
    """Keep every record that waits on a computer as arrived and counted at one stamp.

    The exchange keeps a record that arrived earlier at its first arrival (D-601, D-1091), so a
    test may land again after a new act.

    Args:
        world: The computer whose waiting records arrive in one file.
        stamp: The file's later notary stamp, such as 11:30 on 7 January 2030.
    """
    records = world.outbox.records_for(SHARED)
    name = stamp.strftime("%H%M%S")
    store = ExchangeStore(world.own)
    # The arrival check reads the key that signed each record's file (UC-10 E15). The computer
    # wrote every record here, so its first record's key signs the file.
    store.settle(
        replace(waiting_file(name, hashlib.sha256(name.encode()).hexdigest()), key=records[0].key),
        [ReadRecord.read(encode_record(record)) for record in records],
        stamp,
    )
    # A kept record counts only once the arrival check judges it at the end of its turn (D-370).
    # The stand-in check counts every act, as a check of the founder's own acts does.
    store.judge_acts(EveryActCounts(), {})


def keep_arrived(own: OwnFile, record: Record, *, arrived_at: dt.datetime | None = None) -> None:
    """Keep a record in the record table of a module's file, as ``arrive_record`` does.

    Args:
        own: The module's own file.
        record: The record; one without a verdict counts.
        arrived_at: The later notary stamp of the record's file; None for the record's own time.
    """
    with own.transaction() as connection:
        connection.execute(
            'INSERT INTO "record" ("id", "identifier", "type", "version", "author", "key", "time",'
            ' "superseded_record", "body", "verdict", "reason", "arrived_at", "file", "line")'
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                str(record.identifier),
                str(record.identifier),
                record.type,
                record.version,
                str(record.author),
                record.key,
                record.time.isoformat(),
                None if record.superseded_record is None else str(record.superseded_record),
                json.dumps(record.body),
                Verdict.COUNTS if record.verdict is None else record.verdict,
                record.reason,
                # The exchange keeps the arrival and the file of each record; the record's own
                # time, unless the test gives an arrival, and a fingerprint made from its
                # identifier stand in for them (D-1091).
                (record.time if arrived_at is None else arrived_at).isoformat(),
                hashlib.sha256(str(record.identifier).encode()).hexdigest(),
                fingerprint_of(encode_record(record)),
            ),
        )


def record_by(
    world: FoundingWorld, author: PersonId, record_type: str, body: dict[str, JsonValue]
) -> Record:
    """Make a record that a person signed on another computer, with a key this one does not hold.

    Args:
        world: The computer whose clock times the record.
        author: The person who signed it.
        record_type: The record's type, such as «Answer».
        body: What the record carries.

    Returns:
        The record, which counts.
    """
    record = make_record(
        world.clock,
        record_type=record_type,
        version=1,
        author=author,
        key=ComputerKeyId("c0" * 32),
        body=body,
        superseded_record=None,
    )
    world.clock.advance(dt.timedelta(milliseconds=2))
    return record.model_copy(update={"verdict": Verdict.COUNTS})


def waiting_of(world: FoundingWorld, record_type: str) -> list[Record]:
    """List the records of one type that wait in a computer's outbox, in the order they were made.

    Args:
        world: The computer.
        record_type: The type, such as ``PERSON_REMOVAL``.

    Returns:
        The records.
    """
    return [record for record in world.outbox.records_for(SHARED) if record.type == record_type]


def person_row(world: FoundingWorld, person: PersonId) -> dict[str, object] | None:
    """Read a person's row of the module's file by column, or None when she has no row.

    Args:
        world: The computer.
        person: The person.

    Returns:
        The row's columns by name.
    """
    cursor = world.own.connection.execute('SELECT * FROM "person" WHERE "id" = ?', (str(person),))
    row = cursor.fetchone()
    if row is None:
        return None
    return dict(zip([column[0] for column in cursor.description], row, strict=True))


def blanking_acts_of(world: FoundingWorld, person: PersonId) -> int:
    """Count the rows of blanking acts that name a person in a computer's file.

    Args:
        world: The computer.
        person: The person.

    Returns:
        The number of rows.
    """
    row = world.own.connection.execute(
        'SELECT COUNT(*) FROM "blanking_act" WHERE "person" = ?', (str(person),)
    ).fetchone()
    return int(row[0])


def files_erased_by(world: FoundingWorld, coordinator: PersonId, person: PersonId) -> bool:
    """Tell whether one erasure of each of a person's two files waits, signed by a coordinator.

    Args:
        world: The coordinator's computer.
        coordinator: The coordinator who deleted or anonymised the person.
        person: The person.

    Returns:
        True when the erasures name her shared file and her coordinators' file, once each.
    """
    erasures = waiting_of(world, PERSON_FILE_ERASURE)
    folders = {record.body["folder"] for record in erasures}
    return (
        folders == {FolderKind.SHARED_FOLDER.value, FolderKind.COORDINATORS_FOLDER.value}
        and len(erasures) == len(folders)
        and all(record.author == coordinator for record in erasures)
        and all(record.body["person"] == str(person) for record in erasures)
    )


def blanked_by(world: FoundingWorld, coordinator: PersonId, person: PersonId) -> bool:
    """Tell whether one blanking act of a person waits, signed by a coordinator, and has its row.

    Args:
        world: The coordinator's computer.
        coordinator: The coordinator who deleted or anonymised the person.
        person: The person.

    Returns:
        True when the record and its row exist once each.
    """
    acts = waiting_of(world, BLANKING_ACT)
    return (
        blanking_acts_of(world, person) == 1
        and len(acts) == 1
        and acts[0].author == coordinator
        and acts[0].body == {"person": str(person)}
    )


def holds_coordinator_role(world: FoundingWorld, person: PersonId) -> bool:
    """Tell whether a person holds the coordinator role now, by a computer's rows.

    Args:
        world: The computer.
        person: The person.

    Returns:
        True when a grant of the role is in force at the fake clock's instant.
    """
    with world.own.transaction() as connection:
        held = MembershipRows(connection).roles_in_force(person, world.clock.now())
    return Role.COORDINATOR in held
