"""A person recorded, changed, signed up, deleted or anonymised travels through signed record files.

The coordinator's computer writes its waiting records into a record file with the core's writer,
the Rust check accepts the file, and a computer that never saw the acts reads the file's lines as
arrived records into real SQLite and reaches the coordinator's rows. A replay from the first
record keeps a deleted person gone and an anonymised one blank (D-228, D-581, D-1046, C52 of
D-1079, D-1119).
"""

import sqlite3
import uuid
from pathlib import Path

from pacha.shared_kernel.bus import RecordBus
from pacha.shared_kernel.dtos import PersonChanges
from pacha.shared_kernel.enumerations import PersonStatus, Role
from pacha.shared_kernel.identifiers import OrganisationId, PersonId
from pacha.shared_kernel.own_lock import read_locked
from pacha.shared_kernel.records import Record, decode_record
from pacha.synchronisation import records
from pacha.synchronisation.subscriber import SynchronisationSubscriber
from pacha.synchronisation.tables import open_own_file
from tests.support.bus import History, Waiting, arrival
from tests.support.founding import SHARED, FoundingWorld
from tests.support.people import (
    IRIS,
    IRIS_ACCOUNT,
    NUNO,
    RODENTS,
    SELMA,
    add_person,
    deliver,
    founded_world,
    grant_of,
    joining_world,
    key_of,
    name_person,
    no_changes,
    set_inactive,
    sign_up_request,
)
from tests.support.record_check import FileVerdict, check_file

# The rows that records give. A person's full name and contact come from her files, never from a
# record, so the second computer holds neither.
_ROWS = (
    (
        'SELECT "id", "display_name", "status", "anonymised", "language", "specialties",'
        ' "organisation" FROM "person" ORDER BY "id"'
    ),
    'SELECT * FROM "role_grant" ORDER BY "id"',
    'SELECT * FROM "computer_key" ORDER BY "id"',
    'SELECT * FROM "organisation" ORDER BY "id"',
    'SELECT * FROM "founding_record" ORDER BY "id"',
)
_REMOVAL_ROWS = (
    (
        'SELECT "id", "display_name", "full_name", "contact", "status", "anonymised"'
        ' FROM "person" ORDER BY "id"'
    ),
    'SELECT * FROM "person_removal" ORDER BY "id"',
    'SELECT * FROM "blanking_act" ORDER BY "id"',
)


def _organisation_of(world: FoundingWorld) -> OrganisationId:
    row = world.own.connection.execute('SELECT "id" FROM "organisation"').fetchone()
    return OrganisationId(uuid.UUID(row[0]))


def _send(world: FoundingWorld, author: PersonId, path: Path) -> list[Record]:
    """Write the waiting records into one signed file as synchronise does, and read them back."""
    key = key_of(world, author)
    sent = world.outbox.write_file(
        SHARED,
        world.outbox.records_for(SHARED),
        _organisation_of(world),
        world.secrets.signer_of(key.computer_key),
        path,
    )
    assert sent is not None
    content = read_locked(path)
    checked = check_file(content, key.public_key)
    assert checked.verdict is FileVerdict.ACCEPTED
    assert all(record.matches for record in checked.records)
    # The file holds a first line, one line for each record, and a signed last line.
    return [decode_record(line) for line in content.splitlines()[1:-1]]


def _rows(connection: sqlite3.Connection) -> list[list[tuple[object, ...]]]:
    return [connection.execute(query).fetchall() for query in _ROWS]


def test_the_acts_of_a_coordinator_reach_a_computer_that_reads_them_from_a_signed_file(
    tmp_path: Path,
) -> None:
    (tmp_path / "coordinator").mkdir()
    (tmp_path / "reader").mkdir()
    with founded_world(tmp_path / "coordinator") as (world, coordinator):
        nuno = add_person(world, coordinator, NUNO)
        world.service.create_person(coordinator, IRIS)
        changes = {
            **no_changes(),
            "roles_to_grant": (grant_of(Role.ML_PRACTITIONER),),
            "roles_to_remove": frozenset({Role.EXPERT}),
            "specialty": frozenset({RODENTS}),
            "status": PersonStatus.INACTIVE,
        }
        world.service.update_person(coordinator, nuno, PersonChanges.model_validate(changes))
        sent = _send(world, coordinator, tmp_path / "file-1.jsonl")
        history = History()
        with open_own_file(tmp_path / "reader") as reader:
            bus = RecordBus(history, Waiting(history))
            bus.subscribe(SynchronisationSubscriber(reader).subscriber)
            history.land(*(arrival(record, minute) for minute, record in enumerate(sent)))

            bus.catch_up()

            assert {record.type for record in sent} == {"Organisation", "Person", "RoleGrant"} | {
                records.FOUNDING_RECORD
            }
            assert _rows(reader.connection) == _rows(world.own.connection)


def test_the_records_of_a_sign_up_come_in_a_file_that_its_new_key_signed(tmp_path: Path) -> None:
    (tmp_path / "coordinator").mkdir()
    (tmp_path / "guest").mkdir()
    with (
        founded_world(tmp_path / "coordinator") as (founder, coordinator),
        joining_world(tmp_path / "guest", founder) as guest,
    ):
        recorded = add_person(founder, coordinator, IRIS)
        deliver(founder, guest)
        guest.service.sign_up(IRIS_ACCOUNT, sign_up_request(_organisation_of(guest)))

        sent = _send(guest, recorded, tmp_path / "guest-file-1.jsonl")

        registration = next(r for r in sent if r.type == records.COMPUTER_KEY_REGISTRATION)
        body = records.read_body(records.ComputerKeyRegistrationBody, registration)
        assert registration.key == body.computer_key
        assert registration.author == recorded
        assert bytes.fromhex(body.public_key) == key_of(guest, recorded).public_key


def _removal_rows(connection: sqlite3.Connection) -> list[list[tuple[object, ...]]]:
    return [connection.execute(query).fetchall() for query in _REMOVAL_ROWS]


def _forget_names(connection: sqlite3.Connection) -> list[list[tuple[object, ...]]]:
    """Read the rows without the names that only the coordinator's computer typed (D-770)."""
    people, *rest = _removal_rows(connection)
    return [[(row[0], row[1], row[4], row[5]) for row in people], *rest]


def test_a_deletion_and_an_anonymisation_reach_another_computer_and_survive_a_replay(
    tmp_path: Path,
) -> None:
    (tmp_path / "coordinator").mkdir()
    (tmp_path / "reader").mkdir()
    with founded_world(tmp_path / "coordinator") as (world, coordinator):
        nuno = add_person(world, coordinator, NUNO)
        selma = add_person(world, coordinator, SELMA)
        name_person(world, coordinator, selma, "Selma O.")
        set_inactive(world, coordinator, selma)
        world.service.delete_person(coordinator, nuno)
        world.service.anonymise_person(coordinator, selma)
        sent = _send(world, coordinator, tmp_path / "file-1.jsonl")
        history = History()
        with open_own_file(tmp_path / "reader") as reader:
            bus = RecordBus(history, Waiting(history))
            bus.subscribe(SynchronisationSubscriber(reader).subscriber)
            # Every record but the first lands, then the first lands before the checkpoint, so the
            # subscriber clears its derived rows and replays every record in arrival order.
            history.land(*(arrival(record, minute + 1) for minute, record in enumerate(sent[1:])))
            bus.catch_up()
            history.land(arrival(sent[0], 0))

            bus.catch_up()

            assert records.PERSON_FILE_ERASURE in {record.type for record in sent}
            assert _forget_names(reader.connection) == _forget_names(world.own.connection)
            people = {row[0]: row for row in _removal_rows(reader.connection)[0]}
            assert str(nuno) not in people
            assert people[str(selma)][1:] == (None, None, None, "Inactive", 1)
