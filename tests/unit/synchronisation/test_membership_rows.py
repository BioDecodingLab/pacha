"""The module's rows and the handlers that write them from the records of a founding.

The records come from a real founding on one computer, and the handlers write them into the
SQLite file of another, as the arrival of a record file does (C52 of D-1079, D-1057).
"""

import datetime as dt
import itertools
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import pytest

from pacha.shared_kernel.bus import LineHandler, RecordBus
from pacha.shared_kernel.enumerations import Role
from pacha.shared_kernel.files import OwnFile, database_digest
from pacha.shared_kernel.identifiers import ClientId, PersonId
from pacha.shared_kernel.records import (
    Record,
    Verdict,
    encode_record,
    fingerprint_of,
    new_record_id,
)
from pacha.shared_kernel.values import ArrivalKey
from pacha.synchronisation import records
from pacha.synchronisation.client_rows import ClientRows
from pacha.synchronisation.records import RecordMaker
from pacha.synchronisation.store import MembershipRows
from pacha.synchronisation.subscriber import HANDLERS, REBUILT, SynchronisationSubscriber
from pacha.synchronisation.tables import open_own_file
from tests.support.bus import History, Waiting, arrival
from tests.support.founding import (
    DETAILS,
    PLACE,
    FoundingWorld,
    access,
    founding_world,
    waiting_records,
)

ORDER = (
    records.FOUNDING_RECORD,
    records.ORGANISATION,
    records.PERSON,
    records.ROLE_GRANT,
)


@contextmanager
def _founded_records(folder: Path) -> Iterator[tuple[FoundingWorld, dict[str, Record]]]:
    (folder / "first").mkdir(parents=True)
    with founding_world(folder / "first") as world:
        world.service.found_organisation(access(), PLACE, DETAILS)
        yield world, waiting_records(world)


@contextmanager
def _another_computer(folder: Path, name: str = "second") -> Iterator[OwnFile]:
    (folder / name).mkdir(parents=True)
    with open_own_file(folder / name) as own:
        yield own


def _handle(own: OwnFile, record: Record, key: ArrivalKey | None = None) -> None:
    # The founding world's outbox stored each record as encode_record(record), so the handler
    # that keeps a fingerprint takes that line's, as the bus would hand it (D-1092).
    handler = HANDLERS[record.type](own)
    with own.transaction():
        if isinstance(handler, LineHandler):
            handler.handle_line(record, key, fingerprint_of(encode_record(record)))
        else:
            handler.handle(record, key)


def _rows(own: OwnFile, table: str) -> list[tuple[object, ...]]:
    sql = f'SELECT * FROM "{table}"'  # noqa: S608  # A constant of the test names the table.
    return own.connection.execute(sql).fetchall()


def test_the_records_of_a_founding_give_the_rows_of_the_organisation(tmp_path: Path) -> None:
    with _founded_records(tmp_path) as (_, made), _another_computer(tmp_path) as own:
        for kind in ORDER:
            _handle(own, made[kind])

        counts = {t: len(_rows(own, t)) for t in ("organisation", "person", "role_grant")}
        counts |= {t: len(_rows(own, t)) for t in ("founding_record", "computer_key")}
        counts |= {t: len(_rows(own, t)) for t in ("spare_key", "join_code", "storage_client")}

    assert counts == dict.fromkeys(counts, 1)


def test_the_second_computer_learns_no_name_and_no_contact(tmp_path: Path) -> None:
    with _founded_records(tmp_path) as (_, made), _another_computer(tmp_path) as own:
        for kind in ORDER:
            _handle(own, made[kind])

        person = own.connection.execute('SELECT "full_name", "contact" FROM "person"').fetchone()

    assert tuple(person) == (None, None)


def test_a_record_handled_again_leaves_the_same_file(tmp_path: Path) -> None:
    with _founded_records(tmp_path) as (_, made), _another_computer(tmp_path) as own:
        for kind in ORDER:
            _handle(own, made[kind])
        once = database_digest(own.connection)

        for kind in ORDER:
            _handle(own, made[kind])

        assert database_digest(own.connection) == once


def test_a_record_handled_as_waiting_and_then_as_arrived_leaves_the_same_file(
    tmp_path: Path,
) -> None:
    with (
        _founded_records(tmp_path) as (_, made),
        _another_computer(tmp_path, "waited") as waited,
        _another_computer(tmp_path, "straight") as straight,
    ):
        for index, kind in enumerate(ORDER):
            judged = made[kind].model_copy(update={"verdict": Verdict.COUNTS})
            _handle(waited, made[kind])
            _handle(waited, judged, arrival(judged, index).key)
            _handle(straight, judged, arrival(judged, index).key)

        assert database_digest(waited.connection) == database_digest(straight.connection)


def test_the_rows_do_not_depend_on_the_order_in_which_the_records_arrive(tmp_path: Path) -> None:
    digests = set()
    with _founded_records(tmp_path) as (_, made):
        for number, order in enumerate(itertools.permutations(ORDER)):
            folder = tmp_path / f"order-{number}"
            folder.mkdir()
            with _another_computer(folder) as own:
                for kind in order:
                    _handle(own, made[kind])
                digests.add(database_digest(own.connection))

    assert len(digests) == 1


@pytest.mark.parametrize("kind", ORDER)
def test_a_record_that_failed_the_arrival_check_gives_no_row(tmp_path: Path, kind: str) -> None:
    with _founded_records(tmp_path) as (_, made), _another_computer(tmp_path) as own:
        empty = database_digest(own.connection)
        refused = made[kind].model_copy(
            update={"verdict": Verdict.NOT_COUNTED, "reason": "the key was revoked"}
        )

        _handle(own, refused)

        assert database_digest(own.connection) == empty


@pytest.mark.parametrize("kind", [*ORDER, records.COUNTERSIGNATURE, records.REGISTRATION_REJECTION])
def test_a_record_whose_body_does_not_read_gives_no_row(tmp_path: Path, kind: str) -> None:
    with _founded_records(tmp_path) as (_, made), _another_computer(tmp_path) as own:
        empty = database_digest(own.connection)
        broken = made[records.PERSON].model_copy(
            update={"type": kind, "body": {"unexpected": True}}
        )

        _handle(own, broken)

        assert database_digest(own.connection) == empty


def test_a_later_record_of_a_person_updates_her_display_name_and_keeps_her_names(
    tmp_path: Path,
) -> None:
    with _founded_records(tmp_path) as (_, made), _another_computer(tmp_path) as own:
        for kind in ORDER:
            _handle(own, made[kind])
        person = records.read_body(records.PersonBody, made[records.PERSON])
        with own.transaction() as connection:
            MembershipRows(connection).put_person_names(person.person, "Ana Quispe", "a@b.c")
        renamed = made[records.PERSON].model_copy(
            update={"body": {**made[records.PERSON].body, "display_name": "Ana Q. Q."}}
        )

        _handle(own, renamed)

        row = own.connection.execute(
            'SELECT "display_name", "full_name", "contact" FROM "person"'
        ).fetchone()
    assert tuple(row) == ("Ana Q. Q.", "Ana Quispe", "a@b.c")


def test_an_anonymised_row_forgets_which_person_files_this_computer_read(tmp_path: Path) -> None:
    # Once the arrival check refuses the act, the next exchange must read both files again.
    with _founded_records(tmp_path) as (_, made), _another_computer(tmp_path) as own:
        for kind in ORDER:
            _handle(own, made[kind])
        with own.transaction() as connection:
            connection.execute(
                'UPDATE "person" SET "names_version" = ?, "contact_version" = ?', "ab"
            )
        anonymised = made[records.PERSON].model_copy(
            update={"body": {**made[records.PERSON].body, "anonymised": True}}
        )

        _handle(own, anonymised)

        row = own.connection.execute(
            'SELECT "names_version", "contact_version" FROM "person"'
        ).fetchone()
    assert tuple(row) == (None, None)


def test_a_late_record_clears_and_replays_the_derived_rows_and_keeps_the_names(
    tmp_path: Path,
) -> None:
    with _founded_records(tmp_path) as (first, made), _another_computer(tmp_path) as own:
        history = History()
        bus = RecordBus(history, Waiting(history))
        bus.subscribe(SynchronisationSubscriber(own).subscriber)
        history.land(*(arrival(made[kind], minute) for minute, kind in enumerate(ORDER, start=10)))
        bus.catch_up()
        person = records.read_body(records.PersonBody, made[records.PERSON]).person
        with own.transaction() as connection:
            MembershipRows(connection).put_person_names(person, "Ana Quispe", "a@b.c")
        before = {t: _rows(own, t) for t in REBUILT}
        key = RecordMaker(
            first.clock, records.read_body(records.FoundingBody, made[ORDER[0]]).computer_key
        )
        extra = key.make(
            records.ROLE_GRANT,
            records.RoleGrantBody(
                person=person, role=Role.EXPERT, valid_from=first.clock.now(), valid_to=None
            ),
            author=person,
        )

        history.land(arrival(extra, minute=1))
        bus.catch_up()

        after = {t: _rows(own, t) for t in REBUILT}
        names = own.connection.execute('SELECT "full_name", "contact" FROM "person"').fetchone()
    assert len(after["role_grant"]) == len(before["role_grant"]) + 1
    assert {t: rows for t, rows in after.items() if t != "role_grant"} == {
        t: rows for t, rows in before.items() if t != "role_grant"
    }
    assert tuple(names) == ("Ana Quispe", "a@b.c")


def test_the_derived_tables_are_the_ones_the_handlers_write_and_the_person_keeps_her_names() -> (
    None
):
    # Her full name and contact come from her person files, so no replay may clear them (D-770).
    assert {column for column, _ in REBUILT["person"].reset} == {
        "display_name",
        "status",
        "anonymised",
        "language",
        "specialties",
        "organisation",
    }
    # The listing of the weights files comes from the cloud store, never from a record.
    assert "weights_file" not in REBUILT
    assert set(REBUILT) == {
        "organisation",
        "role_grant",
        "field_readers",
        "founding_record",
        "computer_key",
        "computer_key_revocation",
        "spare_key",
        "join_code",
        "storage_client",
        "client_record",
        "person",
        "person_removal",
        "blanking_act",
        "model_weights",
        "confidentiality_commitment",
        "display_name_record",
    }


# -- Reads --------------------------------------------------------------------------------


def _grant_rows(
    own: OwnFile, person: PersonId, role: Role, start: dt.datetime, end: dt.datetime | None
) -> None:
    body = records.RoleGrantBody(person=person, role=role, valid_from=start, valid_to=end)
    with own.transaction() as connection:
        MembershipRows(connection).put_role_grant(new_record_id(start), body)


START = dt.datetime(2030, 1, 7, 9, 30, tzinfo=dt.UTC)
ONE_DAY = dt.timedelta(days=1)


@pytest.mark.parametrize(
    ("at", "held"),
    [
        (START - dt.timedelta(microseconds=1), False),
        (START, True),
        (START + ONE_DAY - dt.timedelta(microseconds=1), True),
        (START + ONE_DAY, True),
        (START + ONE_DAY + dt.timedelta(microseconds=1), False),
    ],
    ids=[
        "just before the start",
        "at the start",
        "just before the end",
        "at the end",
        "just after the end",
    ],
)
def test_a_grant_holds_from_its_first_instant_to_its_last_both_included(
    tmp_path: Path, at: dt.datetime, *, held: bool
) -> None:
    person = PersonId(uuid.uuid4())
    with open_own_file(tmp_path) as own:
        _grant_rows(own, person, Role.EXPERT, START, START + ONE_DAY)

        with own.transaction() as connection:
            roles = MembershipRows(connection).roles_in_force(person, at)

    assert (Role.EXPERT in roles) is held


@pytest.mark.parametrize(
    ("removed", "by", "given"),
    [
        (None, START + 2 * ONE_DAY, True),
        (START + ONE_DAY, START + 2 * ONE_DAY, True),
        (None, START - ONE_DAY, False),
        (START - ONE_DAY, START + 2 * ONE_DAY, False),
    ],
    ids=["after its end", "after its removal", "before its start", "removed before its start"],
)
def test_a_grant_that_ended_had_given_its_role_unless_it_never_began(
    tmp_path: Path, removed: dt.datetime | None, by: dt.datetime, *, given: bool
) -> None:
    body = records.RoleGrantBody(
        person=PersonId(uuid.uuid4()),
        role=Role.EXPERT,
        valid_from=START,
        valid_to=START + ONE_DAY,
    )
    grant = new_record_id(START)
    with open_own_file(tmp_path) as own, own.transaction() as connection:
        rows = MembershipRows(connection)
        rows.put_role_grant(grant, body)
        if removed is not None:
            removal = body.model_copy(update={"removed_at": removed})
            rows.put_role_grant(new_record_id(START), removal, grant)

        roles = rows.roles_given_by(body.person, by)

    assert (Role.EXPERT in roles) is given


def test_a_grant_with_no_end_holds_for_ever(tmp_path: Path) -> None:
    person = PersonId(uuid.uuid4())
    with open_own_file(tmp_path) as own:
        _grant_rows(own, person, Role.COORDINATOR, START, None)

        with own.transaction() as connection:
            roles = MembershipRows(connection).roles_in_force(person, START + 100_000 * ONE_DAY)

    assert roles == {Role.COORDINATOR}


def test_keeping_the_names_of_a_person_who_has_no_row_raises_lookup_error(tmp_path: Path) -> None:
    with (
        open_own_file(tmp_path) as own,
        own.transaction() as connection,
        pytest.raises(LookupError, match="no person"),
    ):
        MembershipRows(connection).put_person_names(PersonId(uuid.uuid4()), "Ana Quispe", None)


def test_before_founding_the_store_has_no_organisation_no_founding_record_and_no_client(
    tmp_path: Path,
) -> None:
    with open_own_file(tmp_path) as own, own.transaction() as connection:
        rows = MembershipRows(connection)

        assert rows.organisation_id() is None
        assert rows.founding_record() is None
        assert rows.latest_client_record() is None
        assert ClientRows(connection).in_force() is None


def test_the_client_in_force_is_the_one_of_the_newest_record(tmp_path: Path) -> None:
    with _founded_records(tmp_path) as (first, made), _another_computer(tmp_path) as own:
        for kind in ORDER:
            _handle(own, made[kind])
        founding = records.read_body(records.FoundingBody, made[records.FOUNDING_RECORD])
        maker = RecordMaker(first.clock, founding.computer_key)
        replaced = []
        for number in (1, 2):
            first.clock.advance(dt.timedelta(days=number))
            replaced.append(
                maker.make(
                    records.CLIENT_RECORD,
                    records.ClientRecordBody(
                        organisation=founding.organisation,
                        client=records.ClientFacts(
                            client_id=ClientId(f"client-{number}"),
                            secret_expiry=None,
                            audience=None,
                        ),
                    ),
                    author=founding.coordinator,
                )
            )

        for record in reversed(replaced):
            _handle(own, record)

        with own.transaction() as connection:
            rows = MembershipRows(connection)
            in_force = ClientRows(connection).in_force()
            assert in_force is not None
            assert in_force.client_id == "client-2"
            assert rows.latest_client_record() == replaced[1].identifier
