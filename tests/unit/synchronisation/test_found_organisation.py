"""found_organisation: the organisation, the founder, her keys, her folders and her records.

Each test founds an organisation on a computer of its own, over the fakes of the cloud store and
the secure store, and reads the real rows, the waiting records and the files that the adapter
wrote (D-1047, D-1119).
"""

import hashlib
import json
import tempfile
from dataclasses import dataclass
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from pacha.shared_kernel.dtos import FoundingDetails
from pacha.shared_kernel.enumerations import InterfaceLanguage, Role
from pacha.shared_kernel.identifiers import StorageAccountId
from pacha.shared_kernel.record_files import computer_key_of
from pacha.synchronisation import records
from pacha.synchronisation.domain import (
    COORDINATORS_FOLDER,
    SHARED_FOLDER,
    ComputerKey,
    ContactFingerprint,
    folder_name_of,
    private_key_of_recovery_code,
)
from pacha.synchronisation.ports import (
    CloudStoreError,
    CloudStoreUnreachableError,
    SecretStoreError,
)
from pacha.synchronisation.store import MembershipRows
from tests.support.founding import (
    DETAILS,
    PLACE,
    SHARED,
    FoundingWorld,
    access,
    founding_world,
    waiting_records,
)
from tests.support.plain_copies import contents_in_the_clear
from tests.support.secret_stores import FakeComputerKeyStore
from tests.support.synchronisation import FakeCloudStore

FOLDER = f"{PLACE}/{folder_name_of(DETAILS.organisation_name)}"


def _row(world: FoundingWorld, sql: str) -> tuple[object, ...]:
    row: tuple[object, ...] = world.own.connection.execute(sql).fetchone()
    return row


def _count(world: FoundingWorld, table: str) -> int:
    sql = f'SELECT count(*) FROM "{table}"'  # noqa: S608  # The test names the table.
    return int(world.own.connection.execute(sql).fetchone()[0])


def test_the_organisation_and_its_founder_exist_at_once(tmp_path: Path) -> None:
    with founding_world(tmp_path) as world:
        world.service.found_organisation(access(), PLACE, DETAILS)

        organisation = _row(world, 'SELECT "name" FROM "organisation"')
        person = _row(
            world,
            'SELECT "full_name", "contact", "display_name", "language", "status" FROM "person"',
        )

    assert organisation == (DETAILS.organisation_name,)
    assert person == (
        DETAILS.full_name,
        DETAILS.contact,
        DETAILS.display_name,
        InterfaceLanguage.ENGLISH.value,
        "Active",
    )


def test_the_founder_holds_the_coordinator_role_from_now(tmp_path: Path) -> None:
    with founding_world(tmp_path) as world:
        world.service.found_organisation(access(), PLACE, DETAILS)
        person = records.read_body(records.PersonBody, waiting_records(world)[records.PERSON])

        with world.own.transaction() as connection:
            roles = MembershipRows(connection).roles_in_force(person.person, world.clock.now())

    assert roles == {Role.COORDINATOR}


def test_four_records_wait_in_the_outbox_each_signed_by_the_founders_key(tmp_path: Path) -> None:
    with founding_world(tmp_path) as world:
        world.service.found_organisation(access(), PLACE, DETAILS)

        made = waiting_records(world)
        founding = records.read_body(records.FoundingBody, made[records.FOUNDING_RECORD])
        person = records.read_body(records.PersonBody, made[records.PERSON])

        assert set(made) == {
            records.FOUNDING_RECORD,
            records.ORGANISATION,
            records.PERSON,
            records.ROLE_GRANT,
        }
        assert {record.key for record in made.values()} == {founding.computer_key}
        assert {record.author for record in made.values()} == {person.person}
        assert founding.computer_key in world.secrets.private_keys
        assert world.secrets.signer_of(founding.computer_key).key == founding.computer_key


def test_the_two_folders_are_made_with_editors_can_share_off(tmp_path: Path) -> None:
    with founding_world(tmp_path) as world:
        world.service.found_organisation(access(), PLACE, DETAILS)

        locked = world.cloud.sharing_locked

    assert locked == {f"{FOLDER}/{SHARED_FOLDER}", f"{FOLDER}/{COORDINATORS_FOLDER}"}


def test_a_storage_that_cannot_switch_editors_can_share_off_still_gets_the_folders(
    tmp_path: Path,
) -> None:
    cloud = FakeCloudStore(allows_sharing_lock=False)
    with founding_world(tmp_path, cloud=cloud) as world:
        world.service.found_organisation(access(), PLACE, DETAILS)

        assert f"{FOLDER}/{SHARED_FOLDER}" in cloud.folders
        assert f"{FOLDER}/{COORDINATORS_FOLDER}" in cloud.folders
        assert _count(world, "organisation") == 1
    assert not cloud.sharing_locked


def test_the_folder_holds_the_shared_and_the_coordinators_folders(tmp_path: Path) -> None:
    with founding_world(tmp_path) as world:
        world.service.found_organisation(access(), PLACE, DETAILS)

        folders = world.cloud.folders

    assert f"{FOLDER}/{SHARED_FOLDER}" in folders
    assert f"{FOLDER}/{COORDINATORS_FOLDER}" in folders


def test_her_names_go_to_the_shared_folder_and_her_contact_to_the_coordinators(
    tmp_path: Path,
) -> None:
    with founding_world(tmp_path) as world:
        world.service.found_organisation(access(), PLACE, DETAILS)
        person = records.read_body(records.PersonBody, waiting_records(world)[records.PERSON])

        shared = json.loads(world.cloud.files[f"{FOLDER}/shared/people/{person.person}.json"])
        coordinators = json.loads(
            world.cloud.files[f"{FOLDER}/coordinators/people/{person.person}.json"]
        )

    fingerprint = shared.pop("contact_fingerprint")
    assert shared == {
        "person": str(person.person),
        "full_name": DETAILS.full_name,
        "display_name": DETAILS.display_name,
    }
    assert DETAILS.contact not in json.dumps(fingerprint)
    assert coordinators == {"person": str(person.person), "contact": DETAILS.contact}


def _shared_fingerprint(world: FoundingWorld) -> ContactFingerprint:
    """Read the fingerprint of the founder's contact from the shared file, as a member does."""
    person = records.read_body(records.PersonBody, waiting_records(world)[records.PERSON])
    shared = json.loads(world.cloud.files[f"{FOLDER}/shared/people/{person.person}.json"])
    fields = shared["contact_fingerprint"]
    assert fields["algorithm"] == "argon2id"
    return ContactFingerprint(
        bytes.fromhex(fields["salt"]),
        bytes.fromhex(fields["digest"]),
        fields["memory_kib"],
        fields["iterations"],
        fields["lanes"],
    )


def test_the_shared_file_carries_the_salt_beside_a_fingerprint_that_only_her_contact_matches(
    tmp_path: Path,
) -> None:
    with founding_world(tmp_path) as world:
        world.service.found_organisation(access(), PLACE, DETAILS)

        fingerprint = _shared_fingerprint(world)

    assert fingerprint.matches(DETAILS.contact)
    assert not fingerprint.matches("valeria.montes@example.com")
    assert fingerprint.digest.hex() != hashlib.sha256(DETAILS.contact.encode()).hexdigest()


def test_two_founders_with_the_same_contact_get_different_fingerprints(tmp_path: Path) -> None:
    fingerprints = []
    for name in ("first", "second"):
        (tmp_path / name).mkdir()
        with founding_world(tmp_path / name) as world:
            world.service.found_organisation(access(), PLACE, DETAILS)
            fingerprints.append(_shared_fingerprint(world))

    assert fingerprints[0].salt != fingerprints[1].salt
    assert fingerprints[0].digest != fingerprints[1].digest


def test_a_founder_who_gave_no_contact_has_no_fingerprint(tmp_path: Path) -> None:
    details = DETAILS.model_copy(update={"contact": None})
    with founding_world(tmp_path) as world:
        world.service.found_organisation(access(), PLACE, details)
        person = records.read_body(records.PersonBody, waiting_records(world)[records.PERSON])

        shared = json.loads(world.cloud.files[f"{FOLDER}/shared/people/{person.person}.json"])

    assert shared["contact_fingerprint"] is None


def test_the_recovery_code_is_read_once_and_spells_the_spare_key_of_the_founding_record(
    tmp_path: Path,
) -> None:
    with founding_world(tmp_path) as world:
        world.service.found_organisation(access(), PLACE, DETAILS)
        founding = records.read_body(
            records.FoundingBody, waiting_records(world)[records.FOUNDING_RECORD]
        )

        code = world.secrets.take_recovery_code(founding.spare_key)
        again = world.secrets.take_recovery_code(founding.spare_key)

    assert code is not None
    assert again is None
    spare = private_key_of_recovery_code(code)
    public = spare.public_key().public_bytes_raw()
    assert computer_key_of(public) == founding.spare_key
    assert public.hex() == founding.spare_public_key


def test_the_spare_key_never_reaches_the_disk(tmp_path: Path) -> None:
    with founding_world(tmp_path) as world:
        world.service.found_organisation(access(), PLACE, DETAILS)
        founding = records.read_body(
            records.FoundingBody, waiting_records(world)[records.FOUNDING_RECORD]
        )
        code = world.secrets.recovery_codes[founding.spare_key]

    for content in contents_in_the_clear(tmp_path).values():
        assert code.encode() not in content
        assert code.replace("-", "").encode() not in content


def test_the_clients_secret_never_reaches_a_record(tmp_path: Path) -> None:
    with founding_world(tmp_path) as world:
        world.service.found_organisation(access(), PLACE, DETAILS)

        text = "".join(r.model_dump_json() for r in waiting_records(world).values())

    assert "an invented secret" not in text


def test_a_spanish_computer_gives_the_founder_the_spanish_language(tmp_path: Path) -> None:
    with founding_world(tmp_path, locale="es_EC") as world:
        world.service.found_organisation(access(), PLACE, DETAILS)

        language = _row(world, 'SELECT "language" FROM "person"')
        body = records.read_body(records.PersonBody, waiting_records(world)[records.PERSON])

    assert language == ("Spanish",)
    assert body.language is InterfaceLanguage.SPANISH


def test_a_computer_of_another_language_gives_the_founder_english(tmp_path: Path) -> None:
    with founding_world(tmp_path, locale="fr_FR") as world:
        world.service.found_organisation(access(), PLACE, DETAILS)

        assert _row(world, 'SELECT "language" FROM "person"') == ("English",)


def test_a_network_drive_gives_no_client_and_no_join_code(tmp_path: Path) -> None:
    with founding_world(tmp_path) as world:
        world.service.found_organisation(access(with_client=False), PLACE, DETAILS)

        body = records.read_body(
            records.FoundingBody, waiting_records(world)[records.FOUNDING_RECORD]
        )
        counts = (_count(world, "storage_client"), _count(world, "join_code"))
        founding = _row(world, 'SELECT "client", "join_code" FROM "founding_record"')

    assert body.client is None
    assert not body.join_code
    assert counts == (0, 0)
    assert founding == (None, None)


def test_a_folder_name_with_a_slash_makes_one_folder_and_keeps_the_name_as_written(
    tmp_path: Path,
) -> None:
    details = DETAILS.model_copy(update={"organisation_name": "North/South"})
    with founding_world(tmp_path) as world:
        world.service.found_organisation(access(), PLACE, details)

        folders = world.cloud.folders
        name = _row(world, 'SELECT "name" FROM "organisation"')

    assert f"{PLACE}/PACHA · North-South/shared" in folders
    assert not any("North/South" in folder for folder in folders)
    assert name == ("North/South",)


def test_two_computers_found_two_organisations_with_keys_of_their_own(tmp_path: Path) -> None:
    keys = []
    for name in ("first", "second"):
        (tmp_path / name).mkdir()
        with founding_world(tmp_path / name) as world:
            world.service.found_organisation(access(), PLACE, DETAILS)
            keys.append(next(iter(world.secrets.private_keys)))

    assert keys[0] != keys[1]


# -- The founding that does not finish (UC-46 E3 and E4) ----------------------------------

# A founding makes two folders and writes two person files, so a store that allows 0, 1, 2 or 3
# writes refuses the first, second, third or fourth.
WRITES_BEFORE_THE_REFUSAL = [0, 1, 2, 3]


@pytest.mark.parametrize("allowed", WRITES_BEFORE_THE_REFUSAL)
def test_a_refused_write_leaves_no_folder_no_key_no_row_and_no_record(
    tmp_path: Path, allowed: int
) -> None:
    cloud = FakeCloudStore(writes_allowed=allowed)
    with founding_world(tmp_path, cloud=cloud) as world:
        with pytest.raises(CloudStoreError):
            world.service.found_organisation(access(), PLACE, DETAILS)

        assert not any(folder.startswith(FOLDER) for folder in cloud.folders)
        assert not any(path.startswith(FOLDER) for path in cloud.files)
        assert not world.secrets.private_keys
        assert world.secrets.login_account() is None
        assert _count(world, "organisation") == _count(world, "person") == 0
        assert _count(world, "founding_record") == 0
        assert world.outbox.records_for(SHARED) == []


def test_a_cloud_store_that_cannot_be_reached_stops_the_founding_with_no_note_about_folders(
    tmp_path: Path,
) -> None:
    cloud = FakeCloudStore(unreachable=True)
    with founding_world(tmp_path, cloud=cloud) as world:
        with pytest.raises(CloudStoreUnreachableError) as raised:
            world.service.found_organisation(access(), PLACE, DETAILS)

        assert _count(world, "organisation") == 0
    # No folder was created, so PACHA has none to report (UC-46 E3).
    assert not getattr(raised.value, "__notes__", [])


@dataclass
class _DropsAfterTheFolders(FakeCloudStore):
    """A store whose connection drops at its first file write while ``dropping`` is set."""

    dropping: bool = True

    def write_file(self, path: str, content: bytes) -> None:
        if self.dropping:
            self.unreachable = True
        super().write_file(path, content)


@dataclass
class _RefusesRemoval(FakeCloudStore):
    """A store that refuses to remove a folder while ``refusing_removal`` is set."""

    refusing_removal: bool = True

    def remove_folder(self, path: str) -> None:
        if self.refusing_removal:
            message = "the fake cloud store refuses to remove a folder"
            raise CloudStoreError(message)
        super().remove_folder(path)


def test_a_connection_lost_after_the_folders_leaves_them_until_the_store_answers(
    tmp_path: Path,
) -> None:
    cloud = _DropsAfterTheFolders()
    other = DETAILS.model_copy(update={"organisation_name": "Another group"})
    with founding_world(tmp_path, cloud=cloud) as world:
        with pytest.raises(CloudStoreUnreachableError) as raised:
            world.service.found_organisation(access(), PLACE, DETAILS)
        stood = {folder for folder in cloud.folders if folder.startswith(FOLDER)}
        assert _count(world, "organisation") == 0
        assert not world.secrets.private_keys
        assert world.secrets.login_account() is None

        # The store answers again; the next call that reaches it removes the three folders.
        cloud.unreachable = False
        cloud.dropping = False
        world.service.found_organisation(access(), PLACE, other)

        assert stood == {FOLDER, f"{FOLDER}/{SHARED_FOLDER}", f"{FOLDER}/{COORDINATORS_FOLDER}"}
        assert not any(folder.startswith(FOLDER) for folder in cloud.folders)
        assert _count(world, "organisation") == 1
    notes = " ".join(raised.value.__notes__)
    assert "could not remove the folders it created" in notes
    assert "when the store answers again" in notes


def test_a_removal_that_the_store_refuses_waits_and_stops_a_founding_in_the_same_folder(
    tmp_path: Path,
) -> None:
    cloud = _RefusesRemoval(writes_allowed=2)
    with founding_world(tmp_path, cloud=cloud) as world:
        with pytest.raises(CloudStoreError) as first:
            world.service.found_organisation(access(), PLACE, DETAILS)
        cloud.writes_allowed = None

        # The screen never makes this call, since get_folder_check answers E12 for the old
        # folders, but the local API accepts it, and the old folders would hide the new ones.
        before = world.snapshot()
        with pytest.raises(CloudStoreError, match="refuses to remove"):
            world.service.found_organisation(access(), PLACE, DETAILS)
        assert world.snapshot() == before

        cloud.refusing_removal = False
        world.service.found_organisation(access(), PLACE, DETAILS)

        assert _count(world, "organisation") == 1
    assert any("when the store answers again" in note for note in first.value.__notes__)


def test_a_founding_in_another_folder_goes_on_while_an_old_removal_waits(tmp_path: Path) -> None:
    cloud = _RefusesRemoval(writes_allowed=2)
    other = DETAILS.model_copy(update={"organisation_name": "Another group"})
    third = DETAILS.model_copy(update={"organisation_name": "Third group"})
    with founding_world(tmp_path, cloud=cloud) as world:
        with pytest.raises(CloudStoreError):
            world.service.found_organisation(access(), PLACE, DETAILS)
        cloud.writes_allowed = None

        world.service.found_organisation(access(), PLACE, other)

        assert _count(world, "organisation") == 1
        assert f"{PLACE}/{folder_name_of(other.organisation_name)}/{SHARED_FOLDER}" in cloud.folders
        # The removal failed again, so it waits for the next founding, which carries it out.
        assert any(folder.startswith(FOLDER) for folder in cloud.folders)
        cloud.refusing_removal = False
        world.service.found_organisation(access(), PLACE, third)
        assert not any(folder.startswith(FOLDER) for folder in cloud.folders)


def _people_files(cloud: FakeCloudStore) -> set[str]:
    return {path for path in cloud.files if path.startswith(f"{FOLDER}/")}


def test_a_waiting_removal_leaves_the_organisation_that_another_computer_founded_there(
    tmp_path: Path,
) -> None:
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    cloud = FakeCloudStore(unreachable=True)
    other = DETAILS.model_copy(update={"organisation_name": "Another group"})
    with founding_world(tmp_path / "a", cloud=cloud) as first:
        with pytest.raises(CloudStoreUnreachableError):
            first.service.found_organisation(access(), PLACE, DETAILS)
        # No folder stands, so the first computer keeps a removal for a folder that nobody made.
        cloud.unreachable = False
        with founding_world(tmp_path / "b", cloud=cloud) as second:
            second.service.found_organisation(access(), PLACE, DETAILS)
            founded = set(cloud.files) | cloud.folders

            first.service.found_organisation(access(), PLACE, other)

            # The second computer's folders and person files all stand; the first computer's
            # removal found a person file that is not its founder's and dropped itself.
            assert founded <= set(cloud.files) | cloud.folders
            assert _count(second, "organisation") == 1
        assert _count(first, "organisation") == 1
        assert len(_people_files(cloud)) == 2


def test_a_refused_founding_does_not_remove_the_organisation_that_stands_in_its_folder(
    tmp_path: Path,
) -> None:
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    cloud = FakeCloudStore()
    with founding_world(tmp_path / "b", cloud=cloud) as second:
        second.service.found_organisation(access(), PLACE, DETAILS)
        founded = set(cloud.files) | cloud.folders
    with founding_world(tmp_path / "a", cloud=cloud) as first:
        cloud.writes_allowed = 0

        # The local API accepts a founding under a name that a folder already holds, which the
        # screen prevents with get_folder_check; the refusal must still spare that folder.
        with pytest.raises(CloudStoreError):
            first.service.found_organisation(access(), PLACE, DETAILS)

        assert founded <= set(cloud.files) | cloud.folders


def test_a_refusal_in_a_folder_that_another_computer_founded_promises_no_removal(
    tmp_path: Path,
) -> None:
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    cloud = FakeCloudStore()
    with founding_world(tmp_path / "b", cloud=cloud) as second:
        second.service.found_organisation(access(), PLACE, DETAILS)
        founded = set(cloud.files) | cloud.folders
    with founding_world(tmp_path / "a", cloud=cloud) as first:
        # Another computer founded this name between the screen's check and this call, so the
        # two folders exist and their two writes succeed, and the store refuses the person file.
        cloud.writes_allowed = 2

        with pytest.raises(CloudStoreError) as raised:
            first.service.found_organisation(access(), PLACE, DETAILS)

        assert founded <= set(cloud.files) | cloud.folders
    # The folders belong to the other organisation, so PACHA made none and has no removal to
    # promise (B1 of found_organisation: only the folders of this attempt).
    assert not getattr(raised.value, "__notes__", [])


@dataclass
class _KeyStoreThatRefusesOnce(FakeComputerKeyStore):
    """A secure store that refuses to keep the founder's key while ``refusing`` is set."""

    refusing: bool = True

    def store_key(self, key: ComputerKey) -> None:
        if self.refusing:
            message = "the secure store is locked"
            raise SecretStoreError(message)
        super().store_key(key)


def test_a_waiting_removal_takes_the_founders_two_person_files_with_the_folders(
    tmp_path: Path,
) -> None:
    cloud = _RefusesRemoval()
    secrets = _KeyStoreThatRefusesOnce()
    other = DETAILS.model_copy(update={"organisation_name": "Another group"})
    with founding_world(tmp_path, cloud=cloud, secrets=secrets) as world:
        # The folders and both person files exist when the secure store refuses and the removal
        # fails, so the leftover holds the founder's files.
        with pytest.raises(SecretStoreError):
            world.service.found_organisation(access(), PLACE, DETAILS)
        assert len(_people_files(cloud)) == 2
        cloud.refusing_removal = False
        secrets.refusing = False

        world.service.found_organisation(access(), PLACE, other)

        assert not _people_files(cloud)
        assert not any(folder.startswith(FOLDER) for folder in cloud.folders)


def test_a_founding_keeps_the_founders_account_as_the_account_of_the_login(
    tmp_path: Path,
) -> None:
    with founding_world(tmp_path) as world:
        world.service.found_organisation(access(), PLACE, DETAILS)

        assert world.secrets.login_account() == access().account


def test_a_founding_on_a_network_drive_leaves_the_login_without_an_account(
    tmp_path: Path,
) -> None:
    with founding_world(tmp_path) as world:
        world.service.found_organisation(access(with_client=False), PLACE, DETAILS)

        assert world.secrets.login_account() is None


def test_a_login_that_already_holds_an_account_keeps_it_through_a_founding(
    tmp_path: Path,
) -> None:
    earlier = StorageAccountId("earlier@example.org")
    secrets = FakeComputerKeyStore(account_of_login=earlier)
    with founding_world(tmp_path, secrets=secrets) as world:
        world.service.found_organisation(access(), PLACE, DETAILS)

        assert world.secrets.login_account() == earlier


class _AccountRefusingKeyStore(FakeComputerKeyStore):
    """A secure store that keeps the founder's key but refuses to keep her account."""

    def keep_login_account(self, account: StorageAccountId) -> None:
        del account  # The store refuses every account, whichever it is.
        message = "the secure store is locked"
        raise SecretStoreError(message)


def test_a_secure_store_that_refuses_the_account_removes_the_folders_and_the_key(
    tmp_path: Path,
) -> None:
    cloud = FakeCloudStore()
    with founding_world(tmp_path, cloud=cloud, secrets=_AccountRefusingKeyStore()) as world:
        with pytest.raises(SecretStoreError, match="locked"):
            world.service.found_organisation(access(), PLACE, DETAILS)

        assert not any(folder.startswith(FOLDER) for folder in cloud.folders)
        assert not world.secrets.private_keys
        assert _count(world, "organisation") == 0
        assert world.secrets.login_account() is None
        # The recovery code was shown before the account step; the undo takes it out of memory.
        assert not world.secrets.recovery_codes


class _RefusingKeyStore(FakeComputerKeyStore):
    """A secure store that refuses to keep the founder's key."""

    def store_key(self, key: ComputerKey) -> None:
        del key  # The store refuses every key, whichever it is.
        message = "the secure store is locked"
        raise SecretStoreError(message)


def test_a_secure_store_that_refuses_the_key_removes_the_folders_and_records_nothing(
    tmp_path: Path,
) -> None:
    cloud = FakeCloudStore()
    with founding_world(tmp_path, cloud=cloud, secrets=_RefusingKeyStore()) as world:
        with pytest.raises(SecretStoreError, match="locked"):
            world.service.found_organisation(access(), PLACE, DETAILS)

        assert not any(folder.startswith(FOLDER) for folder in cloud.folders)
        assert _count(world, "organisation") == 0
        assert not world.secrets.recovery_codes
        assert world.secrets.login_account() is None


def test_after_a_refused_founding_the_same_founding_succeeds_when_the_store_answers(
    tmp_path: Path,
) -> None:
    cloud = FakeCloudStore(writes_allowed=1)
    with founding_world(tmp_path, cloud=cloud) as world:
        with pytest.raises(CloudStoreError):
            world.service.found_organisation(access(), PLACE, DETAILS)
        cloud.writes_allowed = None

        world.service.found_organisation(access(), PLACE, DETAILS)

        assert _count(world, "organisation") == 1
        assert f"{FOLDER}/shared" in cloud.folders


def test_a_blank_name_stops_the_founding_before_any_outside_effect(tmp_path: Path) -> None:
    details = DETAILS.model_copy(update={"organisation_name": " "})
    with founding_world(tmp_path) as world:
        before = world.snapshot()

        with pytest.raises(ValueError, match="needs a name"):
            world.service.found_organisation(access(), PLACE, details)

        assert world.snapshot() == before


# -- Any valid details ----------------------------------------------------------------------

NAMES = st.text(
    alphabet=st.characters(blacklist_categories=("Cs", "Cc")), min_size=1, max_size=40
).filter(lambda text: text.strip() != "")


@settings(max_examples=25)
@given(organisation=NAMES, full_name=NAMES, display_name=NAMES, contact=st.text(max_size=40))
def test_any_valid_details_found_an_organisation_named_as_written(
    organisation: str, full_name: str, display_name: str, contact: str
) -> None:
    details = FoundingDetails(
        organisation_name=organisation,
        full_name=full_name,
        display_name=display_name,
        contact=contact,
    )
    with tempfile.TemporaryDirectory() as folder, founding_world(Path(folder)) as world:
        world.service.found_organisation(access(), PLACE, details)

        row = _row(
            world,
            'SELECT "name", "full_name", "display_name", "contact" FROM "person", "organisation"',
        )

        assert row == (organisation, full_name, display_name, contact)
        assert f"{PLACE}/{folder_name_of(organisation)}/shared" in world.cloud.folders
