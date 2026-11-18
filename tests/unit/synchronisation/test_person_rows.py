"""The rows that a Person, a RoleGrant and a ComputerKeyRegistration record give, record by record.

A record names only what it changes, so each handler leaves every other column as it was, and
handling a record twice leaves the same rows (C52 of D-1079, D-1047, D-1119).
"""

import datetime as dt
import tempfile
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from hypothesis import given, settings
from hypothesis import strategies as st

from pacha.shared_kernel.enumerations import InterfaceLanguage, PersonStatus, Role
from pacha.shared_kernel.files import OwnFile, database_digest, to_column
from pacha.shared_kernel.identifiers import (
    ComputerId,
    ComputerKeyId,
    OrganisationId,
    PersonId,
    RecordId,
    TaxonomicGroupId,
)
from pacha.shared_kernel.records import new_record_id
from pacha.synchronisation import records
from pacha.synchronisation.store import MembershipRows
from pacha.synchronisation.tables import open_own_file
from tests.support.clock import START

_PERSON = PersonId(uuid.UUID("6f1c2a4e-0b7d-4c55-9a3e-2d8f1b6c7e90"))
_ORGANISATION = OrganisationId(uuid.UUID("0b6e4f2a-9c1d-4e7b-8a5f-3d2c1b0a9e8f"))
_GROUP = TaxonomicGroupId(uuid.UUID("5d1c1f0e-7a52-4c1b-9a35-2b7f3e8d6a10"))
_OTHER_GROUP = TaxonomicGroupId(uuid.UUID("a3c8e2b4-6f19-4d07-8e51-9c4d7b2a1f33"))


@contextmanager
def _file(folder: Path) -> Iterator[OwnFile]:
    with open_own_file(folder) as own:
        yield own


def _body(**fields: object) -> records.PersonBody:
    return records.PersonBody.model_validate_json(
        records.PersonBody(person=_PERSON, organisation=_ORGANISATION)
        .model_copy(update=fields)
        .model_dump_json()
    )


def _put(own: OwnFile, body: records.PersonBody) -> None:
    with own.transaction() as connection:
        MembershipRows(connection).put_person(body)


def _person_row(own: OwnFile) -> tuple[object, ...]:
    row: tuple[object, ...] = own.connection.execute(
        'SELECT "display_name", "language", "status", "specialties" FROM "person"'
    ).fetchone()
    return row


def test_a_first_record_without_a_status_or_language_starts_active_and_in_english(
    tmp_path: Path,
) -> None:
    with _file(tmp_path) as own:
        _put(own, _body())

        assert _person_row(own) == (None, "English", "Active", "[]")


def test_a_record_that_names_one_attribute_leaves_the_others_as_they_were(tmp_path: Path) -> None:
    with _file(tmp_path) as own:
        _put(own, _body(display_name="Iris C.", language=InterfaceLanguage.SPANISH))

        _put(own, _body(status=PersonStatus.INACTIVE))
        assert _person_row(own) == ("Iris C.", "Spanish", "Inactive", "[]")
        _put(own, _body(specialties=frozenset({_GROUP})))
        assert _person_row(own) == ("Iris C.", "Spanish", "Inactive", f'["{_GROUP}"]')
        _put(own, _body(specialties=frozenset()))

        assert _person_row(own) == ("Iris C.", "Spanish", "Inactive", "[]")


def test_a_record_handled_twice_leaves_the_same_rows(tmp_path: Path) -> None:
    with _file(tmp_path) as own:
        body = _body(display_name="Iris C.", specialties=frozenset({_GROUP}))
        _put(own, body)
        once = database_digest(own.connection)

        _put(own, body)

        assert database_digest(own.connection) == once


_UPDATES = st.fixed_dictionaries(
    {},
    optional={
        "display_name": st.sampled_from(["Iris C.", "Nuno P."]),
        "language": st.sampled_from(list(InterfaceLanguage)),
        "specialties": st.frozensets(st.sampled_from([_GROUP, _OTHER_GROUP])),
        "status": st.sampled_from(list(PersonStatus)),
    },
)


@settings(max_examples=25)
@given(updates=st.lists(_UPDATES, max_size=6))
def test_each_attribute_ends_as_the_last_record_that_named_it_left_it(
    updates: list[dict[str, object]],
) -> None:
    expected: dict[str, object] = {
        "display_name": None,
        "language": InterfaceLanguage.ENGLISH,
        "specialties": frozenset(),
        "status": PersonStatus.ACTIVE,
    }
    with tempfile.TemporaryDirectory() as folder, _file(Path(folder)) as own:
        _put(own, _body())
        for update in updates:
            expected.update(update)
            _put(own, _body(**update))

        assert _person_row(own) == (
            expected["display_name"],
            to_column(expected["language"]),
            to_column(expected["status"]),
            to_column(expected["specialties"]),
        )


def _grant(role: Role = Role.EXPERT, removed: dt.datetime | None = None) -> records.RoleGrantBody:
    return records.RoleGrantBody(
        person=_PERSON, role=role, valid_from=START, valid_to=None, removed_at=removed
    )


def _grant_rows(own: OwnFile) -> list[tuple[object, ...]]:
    rows = own.connection.execute(
        'SELECT "id", "role", "removed_at", "state" FROM "role_grant" ORDER BY "id"'
    ).fetchall()
    return [tuple(row) for row in rows]


def test_a_record_that_supersedes_a_grant_and_carries_a_removal_withdraws_that_grant(
    tmp_path: Path,
) -> None:
    given = RecordId(uuid.UUID(str(new_record_id(START))))
    ending = RecordId(uuid.UUID(str(new_record_id(START + dt.timedelta(hours=1)))))
    with _file(tmp_path) as own:
        with own.transaction() as connection:
            MembershipRows(connection).put_role_grant(given, _grant())
        with own.transaction() as connection:
            MembershipRows(connection).put_role_grant(
                ending, _grant(removed=START + dt.timedelta(hours=1)), given
            )

        assert _grant_rows(own) == [
            (
                str(given),
                "expert",
                (START + dt.timedelta(hours=1)).isoformat(timespec="microseconds"),
                "Withdrawn",
            )
        ]


def test_a_record_that_supersedes_a_grant_and_carries_no_removal_gives_a_grant(
    tmp_path: Path,
) -> None:
    given = RecordId(uuid.UUID(str(new_record_id(START))))
    later = RecordId(uuid.UUID(str(new_record_id(START + dt.timedelta(hours=1)))))
    with _file(tmp_path) as own:
        with own.transaction() as connection:
            MembershipRows(connection).put_role_grant(given, _grant())
        with own.transaction() as connection:
            MembershipRows(connection).put_role_grant(later, _grant(), given)

        assert _grant_rows(own) == [
            (str(given), "expert", None, "Granted"),
            (str(later), "expert", None, "Granted"),
        ]


def test_a_removal_of_a_grant_that_has_not_arrived_gives_no_row(tmp_path: Path) -> None:
    unknown = RecordId(uuid.UUID(str(new_record_id(START))))
    ending = RecordId(uuid.UUID(str(new_record_id(START + dt.timedelta(hours=1)))))
    with _file(tmp_path) as own, own.transaction() as connection:
        MembershipRows(connection).put_role_grant(
            ending, _grant(removed=START + dt.timedelta(hours=1)), unknown
        )

    with _file(tmp_path) as own:
        assert _grant_rows(own) == []


def test_a_grant_keeps_the_time_limits_of_a_specialist(tmp_path: Path) -> None:
    given = RecordId(uuid.UUID(str(new_record_id(START))))
    body = _grant(Role.SPECIALIST).model_copy(
        update={"escalation_days": 3, "review_batch_days": 14}
    )
    with _file(tmp_path) as own:
        with own.transaction() as connection:
            MembershipRows(connection).put_role_grant(given, body)

        row = own.connection.execute(
            'SELECT "escalation_days", "review_batch_days" FROM "role_grant"'
        ).fetchone()
        assert tuple(row) == (3, 14)


def test_a_key_registration_repeated_after_a_revocation_leaves_the_key_revoked(
    tmp_path: Path,
) -> None:
    record = RecordId(uuid.UUID(str(new_record_id(START))))
    body = records.ComputerKeyRegistrationBody(
        person=_PERSON,
        computer=ComputerId(uuid.uuid4()),
        computer_key=ComputerKeyId("ab" * 32),
        public_key="cd" * 32,
    )
    with _file(tmp_path) as own:
        with own.transaction() as connection:
            MembershipRows(connection).put_computer_key_registration(record, body)
        own.connection.execute('UPDATE "computer_key" SET "revoked" = 1')
        own.connection.commit()

        with own.transaction() as connection:
            MembershipRows(connection).put_computer_key_registration(record, body)

        assert own.connection.execute('SELECT "revoked" FROM "computer_key"').fetchall() == [(1,)]
