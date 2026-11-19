"""create_person over the real SQLite file, the real storage adapter and the fakes behind it.

A coordinator's computer records a person; the tests read the rows of the module's file, the
waiting records and the files of the fake cloud store (D-1047, D-1119). The contract tests check
the clauses of the design; these tests add the classes, the boundaries and the failures.
"""

import json
import uuid
from pathlib import Path

import pytest

from pacha.shared_kernel.dtos import PersonData
from pacha.shared_kernel.enumerations import InterfaceLanguage, Role
from pacha.shared_kernel.identifiers import PersonId
from pacha.synchronisation import errors, records
from pacha.synchronisation.domain import ContactFingerprint
from pacha.synchronisation.ports import CloudStoreError, SigningKeyMissingError
from tests.support.founding import SHARED, FoundingWorld
from tests.support.people import (
    BIRDS,
    IRIS,
    IRIS_ACCOUNT,
    ORGANISATION_ROOT,
    RODENTS,
    add_person,
    add_second_coordinator,
    deliver,
    founded_world,
    joining_world,
    key_of,
    organisation_of,
    person_ids,
    sign_up_request,
)


def _new_person(world: FoundingWorld, founder: PersonId) -> PersonId:
    (person,) = [
        row[0]
        for row in world.own.connection.execute('SELECT "id" FROM "person"')
        if row[0] != str(founder)
    ]
    return PersonId(uuid.UUID(person))


def _grants(world: FoundingWorld, person: PersonId) -> list[tuple[str, str]]:
    rows = world.own.connection.execute(
        'SELECT "role", "validity" FROM "role_grant" WHERE "person" = ? ORDER BY "role"',
        (str(person),),
    ).fetchall()
    return [(row[0], row[1]) for row in rows]


def test_a_person_is_recorded_with_her_names_her_roles_and_her_specialty(tmp_path: Path) -> None:
    with founded_world(tmp_path) as (world, founder):
        world.clock.advance(world.clock.now().resolution)

        world.service.create_person(founder, IRIS)

        person = _new_person(world, founder)
        row = world.own.connection.execute(
            'SELECT "full_name", "contact", "display_name", "status", "specialties"'
            ' FROM "person" WHERE "id" = ?',
            (str(person),),
        ).fetchone()
        assert row[:4] == (IRIS.full_name, IRIS.contact, None, "Active")
        assert json.loads(row[4]) == [str(BIRDS)]
        assert [grant[0] for grant in _grants(world, person)] == ["annotator", "expert"]


@pytest.mark.parametrize(
    ("locale", "language"),
    [
        ("es_EC", InterfaceLanguage.SPANISH),
        ("en_US", InterfaceLanguage.ENGLISH),
        ("fr_FR", InterfaceLanguage.ENGLISH),
        (None, InterfaceLanguage.ENGLISH),
    ],
)
def test_her_language_starts_as_the_computers_when_it_is_spanish_or_english(
    tmp_path: Path, locale: str | None, language: InterfaceLanguage
) -> None:
    with founded_world(tmp_path, locale=locale) as (world, founder):
        world.service.create_person(founder, IRIS)

        person = _new_person(world, founder)
        row = world.own.connection.execute(
            'SELECT "language" FROM "person" WHERE "id" = ?', (str(person),)
        ).fetchone()
        assert row[0] == language.value


@pytest.mark.parametrize(
    "roles",
    [
        frozenset(),
        frozenset({Role.ANNOTATOR}),
        frozenset({Role.ANNOTATOR, Role.EXPERT}),
        frozenset({Role.ANNOTATOR, Role.EXPERT, Role.COORDINATOR, Role.ML_PRACTITIONER}),
    ],
)
def test_each_role_the_coordinator_gave_makes_one_grant_and_none_makes_none(
    tmp_path: Path, roles: frozenset[Role]
) -> None:
    with founded_world(tmp_path) as (world, founder):
        world.service.create_person(founder, IRIS.model_copy(update={"roles": roles}))

        person = _new_person(world, founder)
        assert [grant[0] for grant in _grants(world, person)] == sorted(r.value for r in roles)


@pytest.mark.parametrize(
    "specialty", [frozenset(), frozenset({BIRDS}), frozenset({BIRDS, RODENTS})]
)
def test_the_person_holds_exactly_the_groups_of_her_specialty(
    tmp_path: Path, specialty: frozenset[object]
) -> None:
    with founded_world(tmp_path) as (world, founder):
        world.service.create_person(founder, IRIS.model_copy(update={"specialty": specialty}))

        person = _new_person(world, founder)
        row = world.own.connection.execute(
            'SELECT "specialties" FROM "person" WHERE "id" = ?', (str(person),)
        ).fetchone()
        assert set(json.loads(row[0])) == {str(group) for group in specialty}


def test_her_records_are_signed_with_the_coordinators_key_and_name_her_only_by_identifier(
    tmp_path: Path,
) -> None:
    with founded_world(tmp_path) as (world, founder):
        before = {r.identifier for r in world.outbox.records_for(SHARED)}

        world.service.create_person(founder, IRIS)

        made = [r for r in world.outbox.records_for(SHARED) if r.identifier not in before]
        person = _new_person(world, founder)
        assert sorted(r.type for r in made) == ["Person", "RoleGrant", "RoleGrant"]
        assert {r.author for r in made} == {founder}
        assert {r.key for r in made} == {key_of(world, founder).computer_key}
        text = " ".join(r.model_dump_json() for r in made)
        assert IRIS.full_name not in text
        assert IRIS.contact not in text
        assert str(person) in text


def test_her_shared_file_holds_the_fingerprint_of_her_contact_and_her_contact_stays_apart(
    tmp_path: Path,
) -> None:
    with founded_world(tmp_path) as (world, founder):
        world.service.create_person(founder, IRIS)

        person = _new_person(world, founder)
        shared = world.cloud.files[f"{ORGANISATION_ROOT}/shared/people/{person}.json"]
        coordinators = world.cloud.files[f"{ORGANISATION_ROOT}/coordinators/people/{person}.json"]
        fields = json.loads(shared)
        hidden = fields["contact_fingerprint"]
        assert IRIS.contact.encode() not in shared
        assert (fields["full_name"], fields["display_name"]) == (IRIS.full_name, None)
        assert ContactFingerprint.of(IRIS.contact, bytes.fromhex(hidden["salt"])).matches(
            IRIS.contact
        )
        assert json.loads(coordinators) == {"contact": IRIS.contact, "person": str(person)}


def test_a_contact_that_another_person_holds_is_refused_and_nothing_changes(
    tmp_path: Path,
) -> None:
    with founded_world(tmp_path) as (world, founder):
        add_person(world, founder, IRIS)
        before = world.snapshot()

        with pytest.raises(errors.ContactAlreadyRegistered):
            world.service.create_person(
                founder, IRIS.model_copy(update={"full_name": "Another Name"})
            )

        assert world.snapshot() == before


def _contact_of(world: FoundingWorld, person: PersonId) -> object:
    row = world.own.connection.execute(
        'SELECT "contact" FROM "person" WHERE "id" = ?', (str(person),)
    ).fetchone()
    return row[0]


def _person_named(world: FoundingWorld, display_name: str) -> PersonId:
    row = world.own.connection.execute(
        'SELECT "id" FROM "person" WHERE "display_name" = ?', (display_name,)
    ).fetchone()
    return PersonId(uuid.UUID(row[0]))


def test_a_member_who_signed_up_herself_is_refused_by_her_account_in_the_shared_files(
    tmp_path: Path,
) -> None:
    founder_folder, guest_folder = tmp_path / "founder", tmp_path / "guest"
    founder_folder.mkdir()
    guest_folder.mkdir()
    with (
        founded_world(founder_folder) as (world, founder),
        joining_world(guest_folder, world) as guest,
    ):
        guest.service.sign_up(IRIS_ACCOUNT, sign_up_request(organisation_of(guest)))
        deliver(guest, world)
        # Only her shared file holds her account, since no record carries a contact (D-770).
        assert _contact_of(world, _person_named(world, "Iris C.")) is None
        before = world.snapshot()

        with pytest.raises(errors.ContactAlreadyRegistered):
            world.service.create_person(
                founder, IRIS.model_copy(update={"full_name": "Another Name"})
            )

        assert world.snapshot() == before


def test_a_person_whom_another_coordinator_recorded_is_refused_by_her_account(
    tmp_path: Path,
) -> None:
    founder_folder, second_folder = tmp_path / "founder", tmp_path / "second"
    founder_folder.mkdir()
    second_folder.mkdir()
    with (
        founded_world(founder_folder) as (world, founder),
        joining_world(second_folder, world) as second,
    ):
        lena = add_second_coordinator(world, second, founder)
        second.service.create_person(lena, IRIS)
        deliver(second, world)
        (iris,) = set(person_ids(world)) - {founder, lena}
        # Lena's computer typed the contact; this one holds only the fingerprint in the file.
        assert _contact_of(world, iris) is None
        before = world.snapshot()

        with pytest.raises(errors.ContactAlreadyRegistered):
            world.service.create_person(founder, IRIS.model_copy(update={"full_name": "Another"}))

        assert world.snapshot() == before


def test_a_contact_that_the_rows_hold_is_refused_while_the_store_does_not_answer(
    tmp_path: Path,
) -> None:
    with founded_world(tmp_path) as (world, founder):
        add_person(world, founder, IRIS)
        world.cloud.unreachable = True
        before = world.snapshot()

        # The rows answer, so the lookup needs no store; the store would raise CloudStoreError.
        with pytest.raises(errors.ContactAlreadyRegistered):
            world.service.create_person(founder, IRIS)

        assert world.snapshot() == before


def test_a_contact_that_differs_by_one_character_is_another_contact(tmp_path: Path) -> None:
    with founded_world(tmp_path) as (world, founder):
        add_person(world, founder, IRIS)

        world.service.create_person(
            founder, IRIS.model_copy(update={"contact": IRIS.contact + "x"})
        )

        count = world.own.connection.execute('SELECT count(*) FROM "person"').fetchone()[0]
        assert count == 3  # The founder, Iris and the new person.


def test_a_store_that_does_not_answer_leaves_no_record_and_no_row(tmp_path: Path) -> None:
    with founded_world(tmp_path) as (world, founder):
        world.cloud.unreachable = True
        before = world.snapshot()

        with pytest.raises(CloudStoreError):
            world.service.create_person(founder, IRIS)

        assert world.snapshot() == before


def test_a_store_that_refuses_the_second_file_leaves_no_record_and_no_shared_file(
    tmp_path: Path,
) -> None:
    with founded_world(tmp_path) as (world, founder):
        waiting = world.outbox.records_for(SHARED)
        world.cloud.writes_allowed = 1

        with pytest.raises(CloudStoreError):
            world.service.create_person(founder, IRIS)

        shared = [path for path in world.cloud.files if "/shared/people/" in path]
        assert shared == [f"{ORGANISATION_ROOT}/shared/people/{founder}.json"]
        assert world.outbox.records_for(SHARED) == waiting
        assert world.own.connection.execute('SELECT count(*) FROM "person"').fetchone()[0] == 1


def test_a_computer_without_the_coordinators_key_cannot_sign_her_act(tmp_path: Path) -> None:
    with founded_world(tmp_path) as (world, founder):
        world.secrets.private_keys.clear()
        before = world.snapshot()

        with pytest.raises(SigningKeyMissingError):
            world.service.create_person(founder, IRIS)

        assert world.snapshot() == before


def test_a_body_that_a_record_carries_reads_back_as_the_person_the_coordinator_gave(
    tmp_path: Path,
) -> None:
    data = PersonData(
        full_name="Nuno Paredes",
        contact="nuno@example.org",
        roles=frozenset({Role.ML_PRACTITIONER}),
        specialty=frozenset({RODENTS}),
    )
    with founded_world(tmp_path) as (world, founder):
        world.service.create_person(founder, data)

        (person_record,) = [
            r
            for r in world.outbox.records_for(SHARED)
            if r.type == "Person" and r.author == founder and r.body.get("display_name") is None
        ]
        body = records.read_body(records.PersonBody, person_record)
        assert body.specialties == frozenset({RODENTS})
        assert body.person == _new_person(world, founder)
