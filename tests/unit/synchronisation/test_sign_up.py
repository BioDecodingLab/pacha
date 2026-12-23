"""sign_up on the computer of a guest, over the real SQLite file and the fakes behind it.

The founder's computer and the guest's share one fake cloud store, and the guest's file holds the
rows that the founder's records give. The tests read the guest's rows, her waiting records, her
secure store and her person file (D-1047, D-1119).
"""

import json
import uuid
from collections.abc import Callable
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.shared_kernel.enumerations import InterfaceLanguage
from pacha.shared_kernel.errors import InvalidInputError
from pacha.shared_kernel.identifiers import OrganisationId, PersonId, StorageAccountId
from pacha.synchronisation import errors, records
from pacha.synchronisation.adapters.rclone import _person_matching, _person_shown_as
from pacha.synchronisation.domain import ContactFingerprint
from pacha.synchronisation.ports import (
    CloudStoreError,
    PersonFileMatch,
    PersonFiles,
    SecretStoreError,
)
from pacha.synchronisation.store import MembershipRows
from tests.support.founding import DETAILS, SHARED, FoundingWorld, founding_world
from tests.support.people import (
    IRIS,
    IRIS_ACCOUNT,
    ORGANISATION_ROOT,
    add_person,
    deliver,
    founded_world,
    joining_world,
    set_inactive,
    sign_up_request,
    storage_of,
)
from tests.support.storage_console import ConsoleScript

_LENA = StorageAccountId("lena.arce@example.org")


def _organisation(world: FoundingWorld) -> OrganisationId:
    row = world.own.connection.execute('SELECT "id" FROM "organisation"').fetchone()
    return OrganisationId(uuid.UUID(row[0]))


def _person_named(world: FoundingWorld, display_name: str) -> PersonId:
    row = world.own.connection.execute(
        'SELECT "id" FROM "person" WHERE "display_name" = ?', (display_name,)
    ).fetchone()
    return PersonId(uuid.UUID(row[0]))


def _has_display_name(world: FoundingWorld, display_name: str) -> bool:
    row = world.own.connection.execute(
        'SELECT 1 FROM "person" WHERE "display_name" = ?', (display_name,)
    ).fetchone()
    return row is not None


def _guest(tmp_path: Path) -> tuple[Path, Path]:
    founder, guest = tmp_path / "founder", tmp_path / "guest"
    founder.mkdir()
    guest.mkdir()
    return founder, guest


def test_a_guest_nobody_recorded_becomes_a_person_with_a_key_of_this_computer(
    tmp_path: Path,
) -> None:
    founder_folder, guest_folder = _guest(tmp_path)
    with (
        founded_world(founder_folder) as (founder, _),
        joining_world(guest_folder, founder) as guest,
    ):
        request = sign_up_request(
            _organisation(guest), full_name="Lena Arce", display_name="Lena A."
        )

        guest.service.sign_up(_LENA, request)

        person = _person_named(guest, "Lena A.")
        row = guest.own.connection.execute(
            'SELECT "full_name", "contact", "language", "status", "organisation"'
            ' FROM "person" WHERE "id" = ?',
            (str(person),),
        ).fetchone()
        assert row == ("Lena Arce", None, "Spanish", "Active", str(request.organisation))
        keys = guest.own.connection.execute(
            'SELECT "computer_key" FROM "computer_key" WHERE "person" = ?', (str(person),)
        ).fetchall()
        assert len(keys) == 1
        assert keys[0][0] in guest.secrets.private_keys
        assert keys[0][0] not in founder.secrets.private_keys


def test_her_records_are_signed_by_her_new_key_and_never_carry_her_full_name(
    tmp_path: Path,
) -> None:
    founder_folder, guest_folder = _guest(tmp_path)
    with (
        founded_world(founder_folder) as (founder, _),
        joining_world(guest_folder, founder) as guest,
    ):
        waiting_before = {r.identifier for r in guest.outbox.records_for(SHARED)}
        request = sign_up_request(
            _organisation(guest), full_name="Lena Arce", display_name="Lena A."
        )

        guest.service.sign_up(_LENA, request)

        made = [r for r in guest.outbox.records_for(SHARED) if r.identifier not in waiting_before]
        person = _person_named(guest, "Lena A.")
        assert sorted(r.type for r in made) == ["ComputerKeyRegistration", "Person"]
        assert {r.author for r in made} == {person}
        (key,) = {r.key for r in made}
        assert key in guest.secrets.private_keys
        assert "Lena Arce" not in " ".join(r.model_dump_json() for r in made)


def test_her_person_file_holds_both_names_and_the_fingerprint_of_her_account(
    tmp_path: Path,
) -> None:
    founder_folder, guest_folder = _guest(tmp_path)
    with (
        founded_world(founder_folder) as (founder, _),
        joining_world(guest_folder, founder) as guest,
    ):
        request = sign_up_request(
            _organisation(guest), full_name="Lena Arce", display_name="Lena A."
        )

        guest.service.sign_up(_LENA, request)

        person = _person_named(guest, "Lena A.")
        content = guest.cloud.files[f"{ORGANISATION_ROOT}/shared/people/{person}.json"]
        fields = json.loads(content)
        hidden = fields["contact_fingerprint"]
        assert (fields["full_name"], fields["display_name"]) == ("Lena Arce", "Lena A.")
        assert ContactFingerprint.of(str(_LENA), bytes.fromhex(hidden["salt"])).matches(str(_LENA))
        assert str(_LENA).encode() not in content
        assert f"{ORGANISATION_ROOT}/coordinators/people/{person}.json" not in guest.cloud.files


def test_a_recorded_guest_keeps_her_record_her_roles_and_her_specialty(tmp_path: Path) -> None:
    founder_folder, guest_folder = _guest(tmp_path)
    with (
        founded_world(founder_folder) as (founder, coordinator),
        joining_world(guest_folder, founder) as guest,
    ):
        recorded = add_person(founder, coordinator, IRIS)
        deliver(founder, guest)
        before = guest.own.connection.execute(
            'SELECT "specialties", "status" FROM "person" WHERE "id" = ?', (str(recorded),)
        ).fetchone()

        guest.service.sign_up(IRIS_ACCOUNT, sign_up_request(_organisation(guest)))

        count = guest.own.connection.execute('SELECT count(*) FROM "person"').fetchone()[0]
        after = guest.own.connection.execute(
            'SELECT "specialties", "status", "display_name", "language", "full_name"'
            ' FROM "person" WHERE "id" = ?',
            (str(recorded),),
        ).fetchone()
        grants = guest.own.connection.execute(
            'SELECT count(*) FROM "role_grant" WHERE "person" = ?', (str(recorded),)
        ).fetchone()[0]
        assert count == 2  # The founder and the recorded guest; nobody new.
        assert after[:2] == before
        assert after[2:] == ("Iris C.", "Spanish", IRIS.full_name)
        assert grants == len(IRIS.roles)


def test_a_recorded_guest_signs_with_the_record_that_carries_only_her_display_name_and_language(
    tmp_path: Path,
) -> None:
    founder_folder, guest_folder = _guest(tmp_path)
    with (
        founded_world(founder_folder) as (founder, coordinator),
        joining_world(guest_folder, founder) as guest,
    ):
        recorded = add_person(founder, coordinator, IRIS)
        deliver(founder, guest)
        waiting_before = {r.identifier for r in guest.outbox.records_for(SHARED)}

        guest.service.sign_up(IRIS_ACCOUNT, sign_up_request(_organisation(guest)))

        (person_record,) = [
            r
            for r in guest.outbox.records_for(SHARED)
            if r.identifier not in waiting_before and r.type == records.PERSON
        ]
        body = records.read_body(records.PersonBody, person_record)
        assert (body.person, body.display_name) == (recorded, "Iris C.")
        assert (body.language, body.specialties, body.status) == (
            InterfaceLanguage.SPANISH,
            None,
            None,
        )
        assert person_record.author == recorded


def test_a_guest_on_a_storage_with_no_accounts_is_a_new_person_whose_file_names_no_contact(
    tmp_path: Path,
) -> None:
    founder_folder, guest_folder = _guest(tmp_path)
    with (
        founded_world(founder_folder) as (founder, _),
        joining_world(guest_folder, founder) as guest,
    ):
        guest.service.sign_up(
            None,
            sign_up_request(_organisation(guest), full_name="Lena Arce", display_name="Lena A."),
        )

        person = _person_named(guest, "Lena A.")
        fields = json.loads(guest.cloud.files[f"{ORGANISATION_ROOT}/shared/people/{person}.json"])
        assert fields["contact_fingerprint"] is None


def test_a_display_name_that_another_member_uses_is_refused_and_nothing_changes(
    tmp_path: Path,
) -> None:
    founder_folder, guest_folder = _guest(tmp_path)
    with (
        founded_world(founder_folder) as (founder, _),
        joining_world(guest_folder, founder) as guest,
    ):
        before = guest.snapshot()

        with pytest.raises(errors.DisplayNameInUse):
            guest.service.sign_up(
                _LENA, sign_up_request(_organisation(guest), display_name=DETAILS.display_name)
            )

        assert guest.snapshot() == before


def test_a_recorded_guest_who_writes_the_display_name_of_another_member_is_refused(
    tmp_path: Path,
) -> None:
    founder_folder, guest_folder = _guest(tmp_path)
    with (
        founded_world(founder_folder) as (founder, coordinator),
        joining_world(guest_folder, founder) as guest,
    ):
        add_person(founder, coordinator, IRIS)
        deliver(founder, guest)
        before = guest.snapshot()

        with pytest.raises(errors.DisplayNameInUse):
            guest.service.sign_up(
                IRIS_ACCOUNT,
                sign_up_request(_organisation(guest), display_name=DETAILS.display_name),
            )

        assert guest.snapshot() == before


def test_a_display_name_that_differs_by_one_character_is_another_name(tmp_path: Path) -> None:
    founder_folder, guest_folder = _guest(tmp_path)
    with (
        founded_world(founder_folder) as (founder, _),
        joining_world(guest_folder, founder) as guest,
    ):
        guest.service.sign_up(
            _LENA, sign_up_request(_organisation(guest), display_name=DETAILS.display_name + ".")
        )

        assert _has_display_name(guest, DETAILS.display_name + ".")


def _file_of_iris(iris: PersonId) -> PersonFiles:
    """Give the file that her sign-up on another computer writes, with her display name."""
    return PersonFiles(
        person=iris, full_name=IRIS.full_name, display_name="Iris C.", contact=IRIS.contact
    )


def test_a_member_whose_sign_up_has_not_arrived_holds_the_display_name_of_her_file(
    tmp_path: Path,
) -> None:
    founder_folder, guest_folder = _guest(tmp_path)
    with founded_world(founder_folder) as (founder, coordinator):
        iris = add_person(founder, coordinator, IRIS)
        storage_of(founder).write_person_file(_file_of_iris(iris))
        with joining_world(guest_folder, founder) as guest:
            before = guest.snapshot()

            # The coordinator's record of Iris is here, and it carries no display name (D-810).
            with pytest.raises(errors.DisplayNameInUse):
                guest.service.sign_up(
                    _LENA, sign_up_request(_organisation(guest), display_name="Iris C.")
                )

            assert guest.snapshot() == before


def test_a_display_name_that_a_member_changed_is_free_though_her_file_keeps_it(
    tmp_path: Path,
) -> None:
    founder_folder, guest_folder = _guest(tmp_path)
    with founded_world(founder_folder) as (founder, coordinator):
        founder.service.change_display_name(coordinator, "Another name")
        with joining_world(guest_folder, founder) as guest:
            guest.service.sign_up(
                _LENA, sign_up_request(_organisation(guest), display_name=DETAILS.display_name)
            )

            assert _person_named(guest, DETAILS.display_name) != coordinator


def _delete(world: FoundingWorld, coordinator: PersonId, person: PersonId) -> None:
    world.service.delete_person(coordinator, person)


def _anonymise(world: FoundingWorld, coordinator: PersonId, person: PersonId) -> None:
    set_inactive(world, coordinator, person)
    world.service.anonymise_person(coordinator, person)


@pytest.mark.parametrize("leave", [_delete, _anonymise], ids=["deleted", "anonymised"])
def test_the_display_name_of_a_person_who_left_is_free_while_her_file_waits_for_its_erasure(
    tmp_path: Path, leave: Callable[[FoundingWorld, PersonId, PersonId], None]
) -> None:
    founder_folder, guest_folder = _guest(tmp_path)
    with founded_world(founder_folder) as (founder, coordinator):
        iris = add_person(founder, coordinator, IRIS)
        leave(founder, coordinator, iris)
        storage_of(founder).write_person_file(_file_of_iris(iris))
        with joining_world(guest_folder, founder) as guest:
            guest.service.sign_up(
                _LENA, sign_up_request(_organisation(guest), display_name="Iris C.")
            )

            assert _person_named(guest, "Iris C.") != iris


def test_a_recorded_guest_who_writes_the_display_name_she_already_has_is_not_refused(
    tmp_path: Path,
) -> None:
    founder_folder, guest_folder = _guest(tmp_path)
    with (
        founded_world(founder_folder) as (founder, coordinator),
        joining_world(guest_folder, founder) as guest,
    ):
        add_person(founder, coordinator, IRIS)
        deliver(founder, guest)
        guest.service.sign_up(IRIS_ACCOUNT, sign_up_request(_organisation(guest)))

        guest.service.sign_up(IRIS_ACCOUNT, sign_up_request(_organisation(guest)))

        assert _has_display_name(guest, "Iris C.")


@pytest.mark.parametrize("recorded", [False, True], ids=["a new person", "a recorded one"])
@pytest.mark.parametrize(
    ("unfinished", "missing"),
    [
        ({"full_name": ""}, "full name"),
        ({"full_name": "  "}, "full name"),
        ({"display_name": ""}, "display name"),
        ({"display_name": "  "}, "display name"),
        ({"commitment_accepted": False}, "commitment"),
    ],
    ids=["no full name", "blank full name", "no display name", "blank display name", "declined"],
)
def test_an_unfinished_form_is_refused_before_anything_is_kept(
    tmp_path: Path, unfinished: dict[str, object], missing: str, *, recorded: bool
) -> None:
    founder_folder, guest_folder = _guest(tmp_path)
    with (
        founded_world(founder_folder) as (founder, coordinator),
        joining_world(guest_folder, founder) as guest,
    ):
        if recorded:
            add_person(founder, coordinator, IRIS)
            deliver(founder, guest)
        form = sign_up_request(_organisation(guest)).model_copy(update=unfinished)
        before = guest.snapshot()

        with pytest.raises(InvalidInputError, match=missing) as refused:
            guest.service.sign_up(IRIS_ACCOUNT, form)

        assert refused.value.location == "request"
        assert guest.snapshot() == before


def test_a_declined_form_is_refused_before_a_silent_storage_is_asked(tmp_path: Path) -> None:
    # The laptop holds no organisation, so every read of a sign-up starts at the storage. A form
    # judged after such a read would meet the storage's error in place of the refusal.
    silent = ConsoleScript(storage_answers=False)
    with founding_world(tmp_path, console=silent) as laptop:
        form = sign_up_request(OrganisationId(uuid.uuid4()))
        declined = form.model_copy(update={"commitment_accepted": False})

        with pytest.raises(InvalidInputError, match="commitment"):
            laptop.service.sign_up(IRIS_ACCOUNT, declined)


def test_a_computer_that_holds_the_key_of_another_person_refuses_another_account(
    tmp_path: Path,
) -> None:
    founder_folder, _ = _guest(tmp_path)
    with founded_world(founder_folder) as (founder, _):
        before = founder.snapshot()

        with pytest.raises(errors.ComputerLoginInUse):
            founder.service.sign_up(
                _LENA, sign_up_request(_organisation(founder), display_name="Lena A.")
            )

        assert founder.snapshot() == before


def test_a_computer_that_holds_the_key_of_another_person_refuses_the_account_of_its_own_login(
    tmp_path: Path,
) -> None:
    founder_folder, _ = _guest(tmp_path)
    with founded_world(founder_folder) as (founder, _):
        founder.secrets.keep_login_account(_LENA)
        before = founder.snapshot()

        with pytest.raises(errors.ComputerLoginInUse):
            founder.service.sign_up(
                _LENA, sign_up_request(_organisation(founder), display_name="Lena A.")
            )

        assert founder.snapshot() == before


def test_a_login_that_already_uses_another_storage_account_refuses_the_sign_up(
    tmp_path: Path,
) -> None:
    founder_folder, guest_folder = _guest(tmp_path)
    with (
        founded_world(founder_folder) as (founder, _),
        joining_world(guest_folder, founder) as guest,
    ):
        guest.secrets.keep_login_account(IRIS_ACCOUNT)
        before = guest.snapshot()

        with pytest.raises(errors.ComputerLoginInUse):
            guest.service.sign_up(_LENA, sign_up_request(_organisation(guest)))

        assert guest.snapshot() == before


def test_a_login_that_already_uses_the_account_that_signs_up_is_not_refused(
    tmp_path: Path,
) -> None:
    founder_folder, guest_folder = _guest(tmp_path)
    with (
        founded_world(founder_folder) as (founder, _),
        joining_world(guest_folder, founder) as guest,
    ):
        guest.secrets.keep_login_account(_LENA)

        guest.service.sign_up(_LENA, sign_up_request(_organisation(guest), display_name="Lena A."))

        assert _has_display_name(guest, "Lena A.")


def test_a_sign_up_makes_her_account_the_account_of_this_login(tmp_path: Path) -> None:
    founder_folder, guest_folder = _guest(tmp_path)
    with (
        founded_world(founder_folder) as (founder, _),
        joining_world(guest_folder, founder) as guest,
    ):
        guest.service.sign_up(_LENA, sign_up_request(_organisation(guest), display_name="Lena A."))

        # A later start asks the storage for the folders shared with this account (UC-44 V6.1).
        assert guest.secrets.login_account() == _LENA


def test_a_store_that_does_not_answer_leaves_the_guest_with_no_record_and_no_key(
    tmp_path: Path,
) -> None:
    founder_folder, guest_folder = _guest(tmp_path)
    with (
        founded_world(founder_folder) as (founder, _),
        joining_world(guest_folder, founder) as guest,
    ):
        guest.cloud.unreachable = True
        before = guest.snapshot()

        with pytest.raises(CloudStoreError):
            guest.service.sign_up(_LENA, sign_up_request(_organisation(guest)))

        assert guest.snapshot() == before


def test_a_secure_store_that_refuses_the_key_leaves_the_guest_with_no_record(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    founder_folder, guest_folder = _guest(tmp_path)
    with (
        founded_world(founder_folder) as (founder, _),
        joining_world(guest_folder, founder) as guest,
    ):

        def refuse(_key: object) -> None:
            message = "the secure store is set to refuse"
            raise SecretStoreError(message)

        monkeypatch.setattr(guest.secrets, "store_key", refuse)
        waiting = guest.outbox.records_for(SHARED)

        with pytest.raises(SecretStoreError):
            guest.service.sign_up(_LENA, sign_up_request(_organisation(guest)))

        assert guest.outbox.records_for(SHARED) == waiting
        # A login that kept the account of a failed sign-up would refuse her other accounts.
        assert guest.secrets.login_account() is None


def test_a_secure_store_that_refuses_her_account_leaves_the_guest_with_no_record(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    founder_folder, guest_folder = _guest(tmp_path)
    with (
        founded_world(founder_folder) as (founder, _),
        joining_world(guest_folder, founder) as guest,
    ):

        def refuse(_account: StorageAccountId) -> None:
            message = "the secure store is set to refuse the account"
            raise SecretStoreError(message)

        monkeypatch.setattr(guest.secrets, "keep_login_account", refuse)
        waiting = guest.outbox.records_for(SHARED)

        with pytest.raises(SecretStoreError):
            guest.service.sign_up(_LENA, sign_up_request(_organisation(guest)))

        assert guest.outbox.records_for(SHARED) == waiting


# -- The shared person file that a member can write ---------------------------------------


def _file_for(person: PersonId, account: str) -> bytes:
    fingerprint = ContactFingerprint.create(account)
    hidden = {
        "algorithm": "argon2id",
        "salt": fingerprint.salt.hex(),
        "digest": fingerprint.digest.hex(),
        "memory_kib": fingerprint.memory_kib,
        "iterations": fingerprint.iterations,
        "lanes": fingerprint.lanes,
    }
    return json.dumps({"person": str(person), "contact_fingerprint": hidden}).encode()


def test_a_shared_file_names_its_person_only_for_the_account_it_hides() -> None:
    person = PersonId(uuid.uuid4())
    content = _file_for(person, "lena.arce@example.org")

    assert _person_matching(content, StorageAccountId("lena.arce@example.org")) == PersonFileMatch(
        person, None
    )
    assert _person_matching(content, StorageAccountId("lena.arce@example.com")) is None


@pytest.mark.parametrize(
    ("written", "full_name"),
    [
        pytest.param("Lena Arce", "Lena Arce", id="a name"),
        pytest.param("  ", None, id="a blank name"),
        pytest.param(5, None, id="a name that is a number"),
    ],
)
def test_a_matching_file_gives_the_full_name_it_holds_and_no_blank_one(
    written: object, full_name: str | None
) -> None:
    person = PersonId(uuid.uuid4())
    fields = json.loads(_file_for(person, "lena.arce@example.org"))
    fields["full_name"] = written

    found = _person_matching(json.dumps(fields).encode(), StorageAccountId("lena.arce@example.org"))

    assert found == PersonFileMatch(person, full_name)


_NAMED = '{"person": "6f1c2a4e-0b7d-4c55-9a3e-2d8f1b6c7e90", "contact_fingerprint": %s}'


@pytest.mark.parametrize(
    "content",
    [
        pytest.param(b"", id="empty"),
        pytest.param(b"not json", id="not json"),
        pytest.param(b"[]", id="a list"),
        pytest.param(b'{"person": "x"}', id="no fingerprint"),
        pytest.param((_NAMED % "null").encode(), id="a null fingerprint"),
        pytest.param((_NAMED % '{"salt": "zz"}').encode(), id="a salt that is no hexadecimal"),
        pytest.param((_NAMED % "5").encode(), id="a fingerprint that is a number"),
        pytest.param(b"[" * 20_000, id="lists nested too deep to read"),
    ],
)
def test_a_file_that_is_not_what_the_founding_writes_gives_no_match_and_no_error(
    content: bytes,
) -> None:
    assert _person_matching(content, StorageAccountId("lena.arce@example.org")) is None


def test_a_matching_file_whose_person_is_a_number_gives_no_match_and_no_error() -> None:
    fields = json.loads(_file_for(PersonId(uuid.uuid4()), "lena.arce@example.org"))
    content = json.dumps({**fields, "person": 5}).encode()

    assert _person_matching(content, StorageAccountId("lena.arce@example.org")) is None


@pytest.mark.parametrize(
    "content",
    [
        pytest.param(b"\xff", id="not text"),
        pytest.param(b"[]", id="a list"),
        pytest.param(b"{}", id="no display name"),
        pytest.param(b'{"display_name": "Lena A."}', id="no person"),
        pytest.param(b'{"display_name": "Lena A.", "person": 5}', id="a person that is a number"),
        pytest.param(b"[" * 20_000, id="lists nested too deep to read"),
    ],
)
def test_a_file_that_is_not_what_the_founding_writes_gives_nobody_a_display_name(
    content: bytes,
) -> None:
    assert _person_shown_as(content, "Lena A.") is None


@pytest.mark.parametrize("held", ["lena a.", "Lena", "Lena A. Arce"])
def test_a_file_that_holds_a_similar_display_name_gives_nobody(held: str) -> None:
    content = json.dumps({"person": str(uuid.uuid4()), "display_name": held}).encode()

    assert _person_shown_as(content, "Lena A.") is None


def test_a_file_cannot_choose_the_cost_of_the_computation() -> None:
    person = PersonId(uuid.uuid4())
    fields = json.loads(_file_for(person, "lena.arce@example.org"))
    fields["contact_fingerprint"]["memory_kib"] = 2**40
    fields["contact_fingerprint"]["iterations"] = 2**30

    content = json.dumps(fields).encode()

    found = _person_matching(content, StorageAccountId("lena.arce@example.org"))

    assert found == PersonFileMatch(person, None)


@given(account=st.text(min_size=1, max_size=40), other=st.text(min_size=1, max_size=40))
def test_the_fingerprint_of_an_account_matches_that_account_and_no_other(
    account: str, other: str
) -> None:
    person = PersonId(uuid.uuid4())
    content = _file_for(person, account)

    assert _person_matching(content, StorageAccountId(account)) == PersonFileMatch(person, None)
    if other != account:
        assert _person_matching(content, StorageAccountId(other)) is None


def test_a_person_takes_no_blank_full_name_from_her_file(tmp_path: Path) -> None:
    with founded_world(tmp_path) as (world, founder):
        with world.own.transaction() as connection:
            person = MembershipRows(connection).person(founder)
        assert person is not None

        with pytest.raises(ValueError, match="D-811"):
            person.take_full_name(" ")
