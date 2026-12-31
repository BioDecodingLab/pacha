"""Unit tests of the ten queries of sign-up: which folders open, the form and the key's state.

The rules come from UC-44 and from D-268, D-772 and D-959.

Each test opens its own computers over SQLite files in its own folder, with the fakes of
tests/support; the shared folders are founding files that the core's own writer signs.
"""

import uuid
from collections.abc import Callable
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.shared_kernel.dtos import SharedFolder, SignUpPrefill, SignUpResult
from pacha.shared_kernel.enumerations import (
    DiskLockAdvice,
    DiskLockState,
    KeyState,
    Role,
    StorageKind,
)
from pacha.shared_kernel.errors import UnknownIdentifierError
from pacha.shared_kernel.identifiers import ClientId, ComputerKeyId, OrganisationId, PersonId
from pacha.shared_kernel.values import Fingerprint
from pacha.synchronisation import service
from pacha.synchronisation.adapters.disk_lock import OsDiskLock
from pacha.synchronisation.domain import SHARED_FOLDER, JoinCode, JoinCodeContent
from pacha.synchronisation.joining import JoinableFolder
from pacha.synchronisation.ports import (
    FoundingRecordReading,
    ListingOccasion,
    PersonFiles,
    SharedFolderReading,
)
from pacha.synchronisation.records import (
    COMPUTER_KEY_REGISTRATION,
    COUNTERSIGNATURE,
    FOUNDING_RECORD,
)
from pacha.synchronisation.service import _founding_fingerprints
from tests.support.computers import sign_up_lena
from tests.support.founding import DETAILS, SHARED, FoundingWorld, waiting_records
from tests.support.key_registrations import (
    keep_arrived_in_file,
    keep_waiting,
    new_key_file,
    record_file_of,
)
from tests.support.network_drive import founding_file, record_path, with_broken_signature
from tests.support.people import (
    IRIS,
    IRIS_ACCOUNT,
    LENA_ACCOUNT,
    add_person,
    founded_world,
    joining_world,
    key_of,
    organisation_of,
    set_inactive,
    sign_up_request,
    storage_of,
    waiting_of,
)
from tests.support.sign_up_queries import (
    FORGER,
    ORGANISATION,
    ORGANISATION_ID,
    SHARER,
    code_for,
    founder_account,
    organisation_found,
    share_folders,
    shown,
    write_folder,
)

_NOT_A_CODE = "pacha-join-1.cut-off"
_OTHER_ORGANISATION = OrganisationId(uuid.UUID("00000000-0000-7000-8000-000000000001"))
_STRANGER = PersonId(uuid.UUID("00000000-0000-7000-8000-000000000002"))
_SORTS_FIRST = "000000-0123456789abcdef-0001.jsonl"
_SORTS_LAST = "235959-0123456789abcdef-0001.jsonl"


def _share_an_empty_folder(world: FoundingWorld) -> None:
    """Share with Iris a folder that holds no founding record, the case of UC-44 E12."""
    world.cloud.make_folders("Empty", (SHARED_FOLDER,))
    world.console.shared[IRIS_ACCOUNT].append(
        SharedFolder(folder=f"Empty/{SHARED_FOLDER}", shared_by=SHARER)
    )


def test_found_lists_only_a_valid_folder_that_a_pasted_code_matches(tmp_path: Path) -> None:
    with founded_world(tmp_path) as (world, _):
        scene = share_folders(world, IRIS_ACCOUNT)
        found = world.service.list_organisations_found

        both = found(IRIS_ACCOUNT, {scene.code, scene.forged_code})
        forged_only = found(IRIS_ACCOUNT, {scene.forged_code})
        cut_off = found(IRIS_ACCOUNT, {_NOT_A_CODE})

        assert both == [organisation_found(scene)]
        assert forged_only == []
        assert cut_off == []


def test_each_look_for_organisations_asks_the_storage_and_the_queries_after_it_do_not(
    tmp_path: Path,
) -> None:
    with founded_world(tmp_path) as (world, _):
        codes = {share_folders(world, IRIS_ACCOUNT).code}

        # She chooses to look again after a coordinator shares a folder with her (UC-44 E5).
        for _look in range(2):
            world.service.list_organisations_found(IRIS_ACCOUNT, codes)
            world.service.list_folders_failing_check(IRIS_ACCOUNT, codes)
            world.service.list_folders_with_founding_record(IRIS_ACCOUNT)

        assert world.console.listed == [ListingOccasion.SIGN_IN] * 2


def test_failing_check_names_the_matching_folder_whose_signature_fails(tmp_path: Path) -> None:
    with founded_world(tmp_path) as (world, _):
        scene = share_folders(world, IRIS_ACCOUNT)
        _share_an_empty_folder(world)
        failing = world.service.list_folders_failing_check

        with_forger = failing(IRIS_ACCOUNT, {scene.code, scene.forged_code})
        without = failing(IRIS_ACCOUNT, {scene.code})

        assert with_forger == [shown(scene.forged)]
        assert without == []


def test_folders_with_founding_record_leave_out_a_folder_without_one(tmp_path: Path) -> None:
    with founded_world(tmp_path) as (world, _):
        scene = share_folders(world, IRIS_ACCOUNT)
        _share_an_empty_folder(world)

        listed = world.service.list_folders_with_founding_record(IRIS_ACCOUNT)

        assert listed == [shown(each) for each in (scene.valid, scene.forged, scene.look_alike)]


def test_a_valid_founding_record_wins_over_a_forged_one_that_sorts_first(tmp_path: Path) -> None:
    with founded_world(tmp_path) as (world, _):
        scene = share_folders(world, IRIS_ACCOUNT)
        forged = founding_file(
            scene.valid.folder, organisation_name=ORGANISATION, organisation=ORGANISATION_ID
        )
        valid_root = scene.valid.folder.removesuffix(f"/{SHARED_FOLDER}")
        world.cloud.write_file(
            record_path(valid_root, _SORTS_FIRST), with_broken_signature(forged.content)
        )
        codes = {scene.code, code_for(forged, scene.organisation)}

        found = world.service.list_organisations_found(IRIS_ACCOUNT, codes)
        failing = world.service.list_folders_failing_check(IRIS_ACCOUNT, codes)

        assert found == [organisation_found(scene)]
        assert failing == []


def test_a_forged_founding_record_still_counts_beside_a_later_file_without_one(
    tmp_path: Path,
) -> None:
    with founded_world(tmp_path) as (world, founder):
        scene = share_folders(world, IRIS_ACCOUNT)
        _, without_founding = new_key_file(founder, world.clock)
        forged_root = scene.forged.folder.removesuffix(f"/{SHARED_FOLDER}")
        world.cloud.write_file(record_path(forged_root, _SORTS_LAST), without_founding.content)

        listed = world.service.list_folders_with_founding_record(IRIS_ACCOUNT)

        assert listed == [shown(each) for each in (scene.valid, scene.forged, scene.look_alike)]


def test_a_drive_folder_opens_only_with_a_valid_founding_record(tmp_path: Path) -> None:
    with founded_world(tmp_path) as (world, _):
        scene = share_folders(world, IRIS_ACCOUNT)
        in_folder = world.service.get_organisation_in_folder

        valid = in_folder(scene.valid.folder.removesuffix(f"/{SHARED_FOLDER}"))
        forged = in_folder(scene.forged.folder.removesuffix(f"/{SHARED_FOLDER}"))
        missing = in_folder("Nowhere/PACHA · Nobody")

        assert valid == organisation_found(scene).model_copy(update={"shared_by": ""})
        assert forged is None
        assert missing is None


def test_a_folder_whose_file_does_not_name_the_organisation_opens_for_nobody() -> None:
    # The person confirms the organisation by its name, so a nameless folder shows her nothing.
    nameless = FoundingRecordReading(
        fingerprint=Fingerprint("0" * 64),
        organisation=ORGANISATION_ID,
        organisation_name=None,
        signature_valid=True,
        founder_key=bytes(32),
    )
    folder = SharedFolder(folder=f"Nameless/{SHARED_FOLDER}", shared_by=SHARER)

    reading = SharedFolderReading(
        folder, "Nameless", "an owner", StorageKind.GOOGLE_DRIVE, nameless
    )

    assert JoinableFolder.of(reading) is None


def test_offered_lists_each_valid_folder_once_and_leaves_out_her_own_organisation(
    tmp_path: Path,
) -> None:
    with founded_world(tmp_path) as (world, founder):
        scene = share_folders(world, IRIS_ACCOUNT)
        own_root = "Drive/own/PACHA · Own"
        written = record_file_of(key_of(world, founder), world.outbox.records_for(SHARED))
        world.cloud.make_folders(own_root, (SHARED_FOLDER,))
        world.cloud.write_file(record_path(own_root), written.content)
        own = SharedFolder(folder=f"{own_root}/{SHARED_FOLDER}", shared_by=SHARER)
        # The forger founds another folder that names the same organisation under a key of the
        # forger's own, so its founding record also counts.
        twin, _ = write_folder(world, (ORGANISATION_ID, ORGANISATION), FORGER, "twin")
        shared = [own, scene.valid, scene.valid, scene.forged, twin]
        world.console.shared[founder_account()] = shared

        offered = world.service.list_organisations_offered(founder)

        assert offered == [
            organisation_found(scene),
            organisation_found(scene).model_copy(update={"shared_by": FORGER}),
        ]
        # A start asks the storage once and waits for no late listing (UC-44 V6).
        assert world.console.listed == [ListingOccasion.START]


def test_offered_is_empty_for_a_login_without_an_account(tmp_path: Path) -> None:
    with founded_world(tmp_path) as (world, founder):
        share_folders(world, IRIS_ACCOUNT)
        world.secrets.account_of_login = None

        offered = world.service.list_organisations_offered(founder)

        assert not offered


def test_offered_refuses_a_person_that_this_store_does_not_hold(tmp_path: Path) -> None:
    with founded_world(tmp_path) as (world, _), pytest.raises(UnknownIdentifierError):
        world.service.list_organisations_offered(_STRANGER)


def test_prefill_takes_the_name_a_coordinator_recorded_for_the_account(tmp_path: Path) -> None:
    with founded_world(tmp_path) as (world, founder):
        world.service.create_person(founder, IRIS)
        organisation = organisation_of(world)
        prefill = world.service.get_sign_up_prefill

        recorded = prefill(IRIS_ACCOUNT, organisation)
        unknown = prefill(LENA_ACCOUNT, organisation)
        no_account = prefill(None, organisation)

        assert recorded == SignUpPrefill(
            suggested_full_name=IRIS.full_name, recorded_by_coordinator=True, commitment_text=""
        )
        empty = SignUpPrefill(
            suggested_full_name=None, recorded_by_coordinator=False, commitment_text=""
        )
        assert unknown == empty
        assert no_account == empty


def test_prefill_on_a_joining_computer_takes_the_name_from_her_person_file(
    tmp_path: Path,
) -> None:
    (tmp_path / "office").mkdir()
    (tmp_path / "laptop").mkdir()
    with founded_world(tmp_path / "office") as (world, founder):
        world.service.create_person(founder, IRIS)
        # The laptop holds the coordinator's records, which carry no full name (D-770).
        with joining_world(tmp_path / "laptop", world) as laptop:
            prefill = laptop.service.get_sign_up_prefill(IRIS_ACCOUNT, organisation_of(laptop))

    assert prefill.suggested_full_name == IRIS.full_name
    assert prefill.recorded_by_coordinator


def test_prefill_takes_the_name_from_her_person_file_before_her_record_arrives(
    tmp_path: Path,
) -> None:
    (tmp_path / "office").mkdir()
    (tmp_path / "laptop").mkdir()
    with (
        founded_world(tmp_path / "office") as (world, founder),
        joining_world(tmp_path / "laptop", world) as laptop,
    ):
        # The laptop's last exchange came before this act, so only her file reaches it.
        add_person(world, founder, IRIS)

        prefill = laptop.service.get_sign_up_prefill(IRIS_ACCOUNT, organisation_of(laptop))

    assert prefill.suggested_full_name == IRIS.full_name
    assert prefill.recorded_by_coordinator


def test_prefill_on_a_joining_computer_suggests_no_name_when_her_person_file_holds_a_blank_one(
    tmp_path: Path,
) -> None:
    (tmp_path / "office").mkdir()
    (tmp_path / "laptop").mkdir()
    with founded_world(tmp_path / "office") as (world, founder):
        iris = add_person(world, founder, IRIS)
        # Any member can write the shared folder, so her file may hold a blank name.
        blank = PersonFiles(person=iris, full_name=" ", display_name=None, contact=IRIS.contact)
        storage_of(world).write_person_file(blank)
        with joining_world(tmp_path / "laptop", world) as laptop:
            prefill = laptop.service.get_sign_up_prefill(IRIS_ACCOUNT, organisation_of(laptop))

    assert prefill.suggested_full_name is None
    assert prefill.recorded_by_coordinator


def test_prefill_keeps_the_name_her_row_holds_when_her_person_file_names_another(
    tmp_path: Path,
) -> None:
    (tmp_path / "office").mkdir()
    (tmp_path / "laptop").mkdir()
    with founded_world(tmp_path / "office") as (world, founder):
        iris = add_person(world, founder, IRIS)
        with joining_world(tmp_path / "laptop", world) as laptop:
            organisation = organisation_of(laptop)
            laptop.service.sign_up(IRIS_ACCOUNT, sign_up_request(organisation))
            # A coordinator's computer may write her person file again (D-770).
            renamed = PersonFiles(
                person=iris,
                full_name="Iris Calderon Vega",
                display_name="Iris C.",
                contact=IRIS.contact,
            )
            storage_of(world).write_person_file(renamed)

            prefill = laptop.service.get_sign_up_prefill(IRIS_ACCOUNT, organisation)

    assert prefill.suggested_full_name == IRIS.full_name


def test_prefill_names_nobody_for_an_anonymised_person_whose_file_waits_for_its_erasure(
    tmp_path: Path,
) -> None:
    with founded_world(tmp_path) as (world, founder):
        iris = add_person(world, founder, IRIS)
        set_inactive(world, founder, iris)
        world.service.anonymise_person(founder, iris)
        # Her person file goes once the record of the act arrives, so its fingerprint still
        # matches her account here.

        prefill = world.service.get_sign_up_prefill(IRIS_ACCOUNT, organisation_of(world))

    assert prefill == SignUpPrefill(
        suggested_full_name=None, recorded_by_coordinator=False, commitment_text=""
    )


def _anonymise(world: FoundingWorld, coordinator: PersonId, person: PersonId) -> None:
    """Set a person inactive, then anonymise her, as a coordinator does (UC-36)."""
    set_inactive(world, coordinator, person)
    world.service.anonymise_person(coordinator, person)


def _delete(world: FoundingWorld, coordinator: PersonId, person: PersonId) -> None:
    """Delete a person as a coordinator does (UC-36 main-delete)."""
    world.service.delete_person(coordinator, person)


@pytest.mark.parametrize(
    "erase", [pytest.param(_anonymise, id="anonymised"), pytest.param(_delete, id="deleted")]
)
def test_prefill_on_a_joining_computer_takes_her_new_record_past_the_file_of_her_old_one(
    tmp_path: Path, erase: Callable[[FoundingWorld, PersonId, PersonId], None]
) -> None:
    (tmp_path / "office").mkdir()
    (tmp_path / "laptop").mkdir()
    with founded_world(tmp_path / "office") as (world, founder):
        old = add_person(world, founder, IRIS)
        erase(world, founder, old)
        # The coordinator records her again before her old file goes (D-770). add_person moved
        # the clock on, so her old file sorts first and the lookup meets it first.
        world.service.create_person(founder, IRIS)
        with joining_world(tmp_path / "laptop", world) as laptop:
            prefill = laptop.service.get_sign_up_prefill(IRIS_ACCOUNT, organisation_of(laptop))

    assert prefill.suggested_full_name == IRIS.full_name
    assert prefill.recorded_by_coordinator


@pytest.mark.parametrize("query", ["get_sign_up_prefill", "get_sign_up_result"])
def test_the_form_and_the_result_refuse_an_organisation_that_this_store_did_not_join(
    tmp_path: Path, query: str
) -> None:
    with founded_world(tmp_path) as (world, _):
        asked = getattr(world.service, query)

        with pytest.raises(UnknownIdentifierError, match="holds no organisation"):
            asked(founder_account(), _OTHER_ORGANISATION)


def test_result_names_the_member_her_roles_and_this_computers_key(tmp_path: Path) -> None:
    (tmp_path / "office").mkdir()
    (tmp_path / "laptop").mkdir()
    with (
        founded_world(tmp_path / "office") as (world, _),
        joining_world(tmp_path / "laptop", world) as laptop,
    ):
        lena = sign_up_lena(world, laptop)
        organisation = organisation_of(laptop)

        result = laptop.service.get_sign_up_result(LENA_ACCOUNT, organisation)

        assert result.organisation == DETAILS.organisation_name
        assert result.roles == frozenset()
        assert result.account == LENA_ACCOUNT
        assert result.computer_key == key_of(laptop, lena).computer_key


def test_result_on_a_network_drive_names_the_member_whose_key_this_login_holds(
    tmp_path: Path,
) -> None:
    (tmp_path / "office").mkdir()
    (tmp_path / "laptop").mkdir()
    with (
        founded_world(tmp_path / "office") as (world, _),
        joining_world(tmp_path / "laptop", world) as laptop,
    ):
        lena = sign_up_lena(world, laptop, account=None)

        result = laptop.service.get_sign_up_result(None, organisation_of(laptop))

        assert result == SignUpResult(
            organisation=DETAILS.organisation_name,
            roles=frozenset(),
            account=None,
            computer_key=key_of(laptop, lena).computer_key,
        )


def test_result_refuses_an_account_that_names_nobody_here(tmp_path: Path) -> None:
    (tmp_path / "office").mkdir()
    (tmp_path / "laptop").mkdir()
    with (
        founded_world(tmp_path / "office") as (world, _),
        joining_world(tmp_path / "laptop", world) as laptop,
    ):
        sign_up_lena(world, laptop)

        # The login holds Lena's key, yet an account names a person only through her contact.
        with pytest.raises(UnknownIdentifierError, match="matches the account"):
            laptop.service.get_sign_up_result(IRIS_ACCOUNT, organisation_of(laptop))


def test_result_refuses_a_recorded_person_whose_key_this_computer_lacks(tmp_path: Path) -> None:
    with founded_world(tmp_path) as (world, founder):
        add_person(world, founder, IRIS)

        with pytest.raises(UnknownIdentifierError, match="holds no key"):
            world.service.get_sign_up_result(IRIS_ACCOUNT, organisation_of(world))


def test_result_of_the_founder_holds_the_coordinator_role(tmp_path: Path) -> None:
    with founded_world(tmp_path) as (world, founder):
        result = world.service.get_sign_up_result(founder_account(), organisation_of(world))

        assert result.roles == frozenset({Role.COORDINATOR})
        assert result.computer_key == key_of(world, founder).computer_key


def test_key_state_waits_for_a_countersignature_and_the_founders_first_key_counts(
    tmp_path: Path,
) -> None:
    (tmp_path / "office").mkdir()
    (tmp_path / "laptop").mkdir()
    with (
        founded_world(tmp_path / "office") as (world, founder),
        joining_world(tmp_path / "laptop", world) as laptop,
    ):
        lena = sign_up_lena(world, laptop)
        lena_key = key_of(laptop, lena).computer_key
        founder_key = key_of(world, founder).computer_key

        waiting = laptop.service.get_computer_key_state(lena_key)
        founders = world.service.get_computer_key_state(founder_key)

        assert waiting is KeyState.WAITING
        assert founders is KeyState.COUNTERSIGNED


def test_key_state_is_countersigned_once_a_coordinators_countersignature_arrives(
    tmp_path: Path,
) -> None:
    (tmp_path / "office").mkdir()
    (tmp_path / "laptop").mkdir()
    with (
        founded_world(tmp_path / "office") as (world, founder),
        joining_world(tmp_path / "laptop", world) as laptop,
    ):
        lena = sign_up_lena(world, laptop)
        lena_key = key_of(laptop, lena)
        founding = waiting_records(world)[FOUNDING_RECORD]
        registration = waiting_of(laptop, COMPUTER_KEY_REGISTRATION)
        keep_waiting(world.own, lena_key, record_file_of(lena_key, registration), world.clock)
        signer = key_of(world, founder).computer_key
        world.service.countersign_key_registration(signer, lena_key.computer_key)
        (countersignature,) = waiting_of(world, COUNTERSIGNATURE)
        # The founding record and the countersignature reach the laptop in files of the
        # founder's key, as the exchange keeps them (D-954).
        keep_arrived_in_file(laptop.own, founding, founding.key)
        keep_arrived_in_file(laptop.own, countersignature, signer)

        state = laptop.service.get_computer_key_state(lena_key.computer_key)

        assert state is KeyState.COUNTERSIGNED


def test_key_state_refuses_a_key_that_was_never_registered_here(tmp_path: Path) -> None:
    with founded_world(tmp_path) as (world, _), pytest.raises(UnknownIdentifierError):
        world.service.get_computer_key_state(ComputerKeyId("0" * 64))


def test_a_refusal_wins_over_the_trust_of_the_founders_key(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with founded_world(tmp_path) as (world, founder):
        founder_key = key_of(world, founder).computer_key
        # key_trust's own tests arrange a counted refusal; here only its precedence is at stake.
        monkeypatch.setattr(service, "refused", lambda _own, key: key == founder_key)

        state = world.service.get_computer_key_state(founder_key)

        assert state is KeyState.REJECTED


def test_disk_lock_advice_only_for_a_disk_that_is_not_locked(tmp_path: Path) -> None:
    with founded_world(tmp_path) as (world, founder):
        key = key_of(world, founder).computer_key
        world.disk_lock.offered = DiskLockAdvice.FILE_VAULT

        open_disk = world.service.get_disk_lock_advice(key)
        world.disk_lock.lock = DiskLockState.LOCKED
        locked_disk = world.service.get_disk_lock_advice(key)

        assert open_disk is DiskLockAdvice.FILE_VAULT
        assert locked_disk is None


@pytest.mark.parametrize(
    ("system", "edition", "offered"),
    [
        ("Darwin", None, DiskLockAdvice.FILE_VAULT),
        ("Linux", None, DiskLockAdvice.LUKS),
        ("Windows", "CoreSingleLanguage\n", DiskLockAdvice.DEVICE_ENCRYPTION),
        ("Windows", "Professional\n", DiskLockAdvice.BIT_LOCKER),
        ("Windows", None, DiskLockAdvice.BIT_LOCKER),
    ],
)
def test_the_system_names_the_lock_it_offers(
    system: str, edition: str | None, offered: DiskLockAdvice
) -> None:
    disk = OsDiskLock(Path("C:/datos"), system=system, run=lambda _arguments: edition)

    named = disk.offered_lock()

    assert named is offered


@given(
    fingerprints=st.sets(st.text("0123456789abcdef", min_size=64, max_size=64), max_size=3),
    junk=st.sets(st.text(max_size=20), max_size=3),
)
def test_only_the_codes_that_read_give_a_fingerprint(
    fingerprints: set[str], junk: set[str]
) -> None:
    codes = {
        JoinCode(_OTHER_ORGANISATION).text(
            JoinCodeContent(
                client_id=ClientId("invented"),
                secret=None,
                founding_fingerprint=Fingerprint(fingerprint),
            )
        )
        for fingerprint in fingerprints
    }

    read = _founding_fingerprints(codes | junk)

    assert read == fingerprints
