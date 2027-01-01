"""The queries that guide the founder: what they read, and what they leave alone.

Each test founds nothing or one organisation over the real SQLite files and the fakes, scripts
what the storage answers, calls one query and reads its result. A query changes nothing, so
most tests also compare the world's digest before and after (UC-46, D-772, D-812, D-1119).
"""

import datetime as dt
from pathlib import Path
from uuid import UUID

import pytest

from pacha.shared_kernel.dtos import (
    ClientCheck,
    ConnectionState,
    ExistingOrganisation,
    FolderCheck,
    FoundingSummary,
)
from pacha.shared_kernel.enumerations import (
    ClientProblem,
    DiskLockState,
    FolderState,
    InterfaceLanguage,
    PlaceKind,
    StorageKind,
)
from pacha.shared_kernel.errors import UnknownIdentifierError
from pacha.shared_kernel.identifiers import OrganisationId, PersonId, StorageAccountId
from pacha.synchronisation.client_rows import ClientRows
from pacha.synchronisation.domain import LocalLogin, read_join_code
from pacha.synchronisation.errors import ComputerLoginInUse
from pacha.synchronisation.ports import (
    CloudStoreUnreachableError,
    SharingLock,
    SignInRefusedError,
)
from pacha.synchronisation.records import FOUNDING_RECORD, FoundingBody, PersonBody, read_body
from pacha.synchronisation.store import MembershipRows
from tests.support.founding import (
    CLIENT,
    DETAILS,
    NEW_CLIENT,
    PLACE,
    FoundingWorld,
    access,
    founder_id,
    founding_world,
    waiting_fingerprint_of_founding,
    waiting_records,
)
from tests.support.storage_console import NETWORK_FOLDER, OWN_DRIVE, SHARED_DRIVE

ACCOUNT = StorageAccountId("ana@example.org")
OTHER_ACCOUNT = StorageAccountId("otra@example.org")
NAME = DETAILS.organisation_name
ONE_MONTH = dt.timedelta(days=30)


def _signed_in(world: FoundingWorld) -> None:
    world.console.accounts[CLIENT.client_id] = ACCOUNT


def _found(world: FoundingWorld) -> None:
    _signed_in(world)
    world.service.found_organisation(access(), PLACE, DETAILS)


def _summary(world: FoundingWorld) -> FoundingSummary:
    return world.service.get_founding_summary(access(), PLACE, NAME)


def test_the_console_reports_what_is_wrong_with_the_client_and_the_page_to_open(
    tmp_path: Path,
) -> None:
    with founding_world(tmp_path) as world:
        problem = ClientProblem.PROGRAM_INTERFACE_NOT_SWITCHED_ON
        world.console.problems[CLIENT.client_id] = frozenset({problem})
        before = world.snapshot()

        check = world.service.get_client_check(StorageKind.GOOGLE_DRIVE, CLIENT)

        assert check.problems == {problem}
        assert check.page_to_open is not None
        assert world.snapshot() == before


def test_a_client_that_the_console_accepts_has_no_problem_and_no_page_to_open(
    tmp_path: Path,
) -> None:
    with founding_world(tmp_path) as world:
        check = world.service.get_client_check(StorageKind.GOOGLE_DRIVE, CLIENT)

        assert check == ClientCheck(problems=frozenset(), page_to_open=None)


def test_a_console_that_does_not_answer_raises_the_stores_error(tmp_path: Path) -> None:
    with founding_world(tmp_path) as world:
        world.console.storage_answers = False

        with pytest.raises(CloudStoreUnreachableError):
            world.service.get_client_check(StorageKind.GOOGLE_DRIVE, CLIENT)


def test_the_account_is_the_one_that_the_sign_in_reports(tmp_path: Path) -> None:
    with founding_world(tmp_path) as world:
        _signed_in(world)
        before = world.snapshot()

        account = world.service.get_storage_account(StorageKind.GOOGLE_DRIVE, CLIENT)

        assert account == ACCOUNT
        assert not world.console.forgotten
        assert world.snapshot() == before


def test_a_login_that_already_uses_the_same_account_is_no_other_login(tmp_path: Path) -> None:
    with founding_world(tmp_path) as world:
        _signed_in(world)
        world.secrets.account_of_login = ACCOUNT

        assert world.service.get_storage_account(StorageKind.GOOGLE_DRIVE, CLIENT) == ACCOUNT


def test_a_login_that_uses_another_account_refuses_the_sign_in_and_keeps_nothing_of_it(
    tmp_path: Path,
) -> None:
    with founding_world(tmp_path) as world:
        _signed_in(world)
        world.secrets.account_of_login = OTHER_ACCOUNT
        before = world.snapshot()

        with pytest.raises(ComputerLoginInUse):
            world.service.get_storage_account(StorageKind.GOOGLE_DRIVE, CLIENT)

        assert world.console.forgotten == [(StorageKind.GOOGLE_DRIVE, ACCOUNT)]
        assert world.snapshot() == before


def test_a_login_in_use_is_the_reason_given_when_rclone_fails_to_remove_the_sign_in(
    tmp_path: Path,
) -> None:
    with founding_world(tmp_path) as world:
        _signed_in(world)
        world.secrets.account_of_login = OTHER_ACCOUNT
        world.console.silent_on.add(ACCOUNT)

        with pytest.raises(ComputerLoginInUse) as refusal:
            world.service.get_storage_account(StorageKind.GOOGLE_DRIVE, CLIENT)

        assert isinstance(refusal.value.__cause__, CloudStoreUnreachableError)


def test_after_a_founding_the_login_refuses_another_storage_account(tmp_path: Path) -> None:
    with founding_world(tmp_path) as world:
        _found(world)
        world.console.accounts[CLIENT.client_id] = OTHER_ACCOUNT
        before = world.snapshot()

        with pytest.raises(ComputerLoginInUse):
            world.service.get_storage_account(StorageKind.GOOGLE_DRIVE, CLIENT)

        assert world.snapshot() == before


def test_after_a_founding_the_login_accepts_the_same_storage_account_again(tmp_path: Path) -> None:
    with founding_world(tmp_path) as world:
        _found(world)

        assert world.service.get_storage_account(StorageKind.GOOGLE_DRIVE, CLIENT) == ACCOUNT


def test_a_person_who_declines_the_access_gets_no_account(tmp_path: Path) -> None:
    with founding_world(tmp_path) as world:
        world.console.refused.add(CLIENT.client_id)

        with pytest.raises(SignInRefusedError):
            world.service.get_storage_account(StorageKind.GOOGLE_DRIVE, CLIENT)


def test_a_sign_in_keeps_the_clients_secret_in_the_secure_store(tmp_path: Path) -> None:
    with founding_world(tmp_path) as world:
        _signed_in(world)

        world.service.get_storage_account(StorageKind.GOOGLE_DRIVE, CLIENT)

        assert world.secrets.client_secrets == {CLIENT.client_id: CLIENT.secret}


def test_a_sign_in_replaces_the_kept_secret_of_its_client(tmp_path: Path) -> None:
    with founding_world(tmp_path) as world:
        _signed_in(world)
        world.service.get_storage_account(StorageKind.GOOGLE_DRIVE, CLIENT)

        # A member pastes the join code that carries the client's renewed secret (UC-46 V3.3).
        renewed = CLIENT.model_copy(update={"secret": "invented-renewed-secret"})
        world.service.get_storage_account(StorageKind.GOOGLE_DRIVE, renewed)

        assert world.secrets.client_secrets == {CLIENT.client_id: "invented-renewed-secret"}


def test_a_sign_in_without_a_secret_leaves_the_kept_one_as_it_is(tmp_path: Path) -> None:
    with founding_world(tmp_path) as world:
        _signed_in(world)
        world.service.get_storage_account(StorageKind.ONE_DRIVE, CLIENT)

        # OneDrive takes a client without a secret, since nobody has verified that Microsoft
        # needs one (D-899).
        without = CLIENT.model_copy(update={"secret": None})
        world.service.get_storage_account(StorageKind.ONE_DRIVE, without)

        assert world.secrets.client_secrets == {CLIENT.client_id: CLIENT.secret}


def test_a_sign_in_that_the_login_or_the_storage_refuses_keeps_no_secret(tmp_path: Path) -> None:
    with founding_world(tmp_path) as world:
        _found(world)
        kept = dict(world.secrets.client_secrets)
        world.console.accounts[NEW_CLIENT.client_id] = OTHER_ACCOUNT

        with pytest.raises(ComputerLoginInUse):
            world.service.get_storage_account(StorageKind.GOOGLE_DRIVE, NEW_CLIENT)
        world.console.refused.add(NEW_CLIENT.client_id)
        with pytest.raises(SignInRefusedError):
            world.service.get_storage_account(StorageKind.GOOGLE_DRIVE, NEW_CLIENT)

        assert world.secrets.client_secrets == kept


def test_a_storage_that_is_down_gives_no_account(tmp_path: Path) -> None:
    with founding_world(tmp_path) as world:
        _signed_in(world)
        world.console.storage_answers = False

        with pytest.raises(CloudStoreUnreachableError):
            world.service.get_storage_account(StorageKind.GOOGLE_DRIVE, CLIENT)


@pytest.mark.parametrize(
    ("held", "signing_in", "refuses"),
    [
        (None, ACCOUNT, False),
        (ACCOUNT, ACCOUNT, False),
        (OTHER_ACCOUNT, ACCOUNT, True),
        (OTHER_ACCOUNT, None, False),
        (None, None, False),
    ],
)
def test_a_login_refuses_only_an_account_that_differs_from_the_one_it_holds(
    held: StorageAccountId | None, signing_in: StorageAccountId | None, *, refuses: bool
) -> None:
    assert LocalLogin.of_account(held).holds_another(signing_in) is refuses


def test_the_places_are_those_of_the_account(tmp_path: Path) -> None:
    with founding_world(tmp_path) as world:
        _signed_in(world)

        places = world.service.list_storage_places(access())

        assert places == [OWN_DRIVE, SHARED_DRIVE]
        assert [place.kind for place in places] == [PlaceKind.OWN_DRIVE, PlaceKind.SHARED_DRIVE]


def test_a_network_drive_lists_its_folders(tmp_path: Path) -> None:
    with founding_world(tmp_path) as world:
        assert world.service.list_storage_places(access(with_client=False)) == [NETWORK_FOLDER]


def test_a_storage_that_is_down_lists_no_places(tmp_path: Path) -> None:
    with founding_world(tmp_path) as world:
        world.console.storage_answers = False

        with pytest.raises(CloudStoreUnreachableError):
            world.service.list_storage_places(access())


def test_the_access_reach_is_the_storages_own_wording(tmp_path: Path) -> None:
    with founding_world(tmp_path) as world:
        reach = world.service.get_access_reach(StorageKind.GOOGLE_DRIVE)

        assert reach.wording.startswith("See, edit, create and delete")
        assert not reach.blocked_by_administrator


def test_the_connection_state_tells_a_dead_storage_from_a_dead_network(tmp_path: Path) -> None:
    with founding_world(tmp_path) as world:
        world.console.storage_answers = False

        state = world.service.get_connection_state(StorageKind.GOOGLE_DRIVE)

        assert state == ConnectionState(network_answers=True, storage_answers=False)


def test_a_place_without_a_folder_of_that_name_is_free(tmp_path: Path) -> None:
    with founding_world(tmp_path) as world:
        _signed_in(world)

        check = world.service.get_folder_check(access(), PLACE, NAME)

        assert check == FolderCheck(state=FolderState.FREE, existing=None)


def test_a_folder_with_a_valid_founding_record_names_its_organisation_and_founder(
    tmp_path: Path,
) -> None:
    with founding_world(tmp_path) as world:
        existing = ExistingOrganisation(organisation_name=NAME, founder="Ana Quispe")
        world.console.folders[(PLACE, f"PACHA · {NAME}")] = existing

        check = world.service.get_folder_check(access(), PLACE, NAME)

        assert check == FolderCheck(state=FolderState.ORGANISATION_EXISTS, existing=existing)


def test_a_folder_without_a_valid_founding_record_names_no_organisation(tmp_path: Path) -> None:
    with founding_world(tmp_path) as world:
        world.console.folders[(PLACE, f"PACHA · {NAME}")] = None
        before = world.snapshot()

        check = world.service.get_folder_check(access(), PLACE, NAME)

        assert check == FolderCheck(state=FolderState.NO_VALID_FOUNDING_RECORD, existing=None)
        assert world.snapshot() == before


def test_the_folder_check_reads_the_folder_of_that_name_and_no_other(tmp_path: Path) -> None:
    with founding_world(tmp_path) as world:
        world.console.folders[(PLACE, "PACHA · Another Group")] = None

        check = world.service.get_folder_check(access(), PLACE, NAME)

        assert check.state is FolderState.FREE


def test_the_summary_names_the_folder_the_first_key_and_the_spare_keys_recovery_code(
    tmp_path: Path,
) -> None:
    with founding_world(tmp_path) as world:
        _found(world)
        body = read_body(FoundingBody, waiting_records(world)[FOUNDING_RECORD])

        summary = _summary(world)

        assert summary.organisation_name == NAME
        assert summary.folder_name == f"PACHA · {NAME}"
        assert summary.first_trusted_key == body.computer_key
        assert summary.recovery_code == world.secrets.recovery_codes_shown[0].recovery_code


def test_the_recovery_code_is_shown_once_and_the_second_summary_leaves_it_empty(
    tmp_path: Path,
) -> None:
    with founding_world(tmp_path) as world:
        _found(world)

        first, second = _summary(world), _summary(world)

        assert first.recovery_code
        assert second.recovery_code == ""


def test_a_storage_that_fails_leaves_the_recovery_code_for_the_next_summary(tmp_path: Path) -> None:
    with founding_world(tmp_path) as world:
        _found(world)
        world.console.storage_answers = False

        with pytest.raises(CloudStoreUnreachableError):
            _summary(world)
        world.console.storage_answers = True

        assert _summary(world).recovery_code


def test_the_summary_carries_the_join_code_of_the_client_and_the_founding_fingerprint(
    tmp_path: Path,
) -> None:
    with founding_world(tmp_path) as world:
        _found(world)

        summary = _summary(world)

        assert summary.join_code is not None
        content = read_join_code(summary.join_code)
        assert content.client_id == CLIENT.client_id
        assert content.secret == CLIENT.secret
        assert content.founding_fingerprint == waiting_fingerprint_of_founding(world)


def test_a_network_drive_has_a_summary_without_a_join_code(tmp_path: Path) -> None:
    with founding_world(tmp_path) as world:
        world.service.found_organisation(access(with_client=False), PLACE, DETAILS)

        summary = world.service.get_founding_summary(access(with_client=False), PLACE, NAME)

        assert summary.join_code is None


@pytest.mark.parametrize("lock", list(SharingLock))
def test_the_summary_passes_on_what_the_storage_says_of_editors_sharing(
    tmp_path: Path, lock: SharingLock
) -> None:
    with founding_world(tmp_path) as world:
        _found(world)
        world.console.sharing = lock

        assert _summary(world).sharing_lock == str(lock)


@pytest.mark.parametrize("state", list(DiskLockState))
def test_the_summary_says_whether_the_disk_is_locked(tmp_path: Path, state: DiskLockState) -> None:
    with founding_world(tmp_path) as world:
        _found(world)
        world.disk_lock.lock = state

        assert _summary(world).disk_lock is state


def test_the_checklist_starts_with_every_step_unmarked(tmp_path: Path) -> None:
    with founding_world(tmp_path) as world:
        _found(world)

        checklist = _summary(world).checklist

        assert len(checklist) == 7
        assert not any(item.marked for item in checklist)


def test_inviting_a_person_marks_the_step_that_invites_people(tmp_path: Path) -> None:
    with founding_world(tmp_path) as world:
        _found(world)
        organisation = _organisation(world)
        with world.own.transaction() as connection:
            MembershipRows(connection).put_person(
                PersonBody(
                    person=PersonId(UUID(int=9)),
                    organisation=organisation,
                    display_name="Bea",
                    language=InterfaceLanguage.ENGLISH,
                )
            )

        marked = [item.step for item in _summary(world).checklist if item.marked]

        assert marked == ["InvitePeople"]


def _organisation(world: FoundingWorld) -> OrganisationId:
    with world.own.transaction() as connection:
        found = MembershipRows(connection).organisation_id()
    assert found is not None
    return found


def test_the_summary_of_an_organisation_this_store_lacks_is_the_callers_error(
    tmp_path: Path,
) -> None:
    with founding_world(tmp_path) as world:
        _found(world)

        with pytest.raises(LookupError, match="no organisation named"):
            world.service.get_founding_summary(access(), PLACE, "Another Group")


def test_the_join_code_is_that_of_the_summary(tmp_path: Path) -> None:
    with founding_world(tmp_path) as world:
        _found(world)

        code = world.service.get_join_code(founder_id(world))

        assert code == _summary(world).join_code


def test_a_new_client_gives_a_new_code_with_the_same_founding_fingerprint(tmp_path: Path) -> None:
    with founding_world(tmp_path) as world:
        _found(world)
        coordinator = founder_id(world)
        old = read_join_code(world.service.get_join_code(coordinator))
        world.clock.advance(ONE_MONTH)

        world.service.replace_storage_client(coordinator, NEW_CLIENT)
        new = read_join_code(world.service.get_join_code(coordinator))

        assert new.client_id == NEW_CLIENT.client_id != old.client_id
        assert new.secret == NEW_CLIENT.secret
        assert new.founding_fingerprint == old.founding_fingerprint


def test_a_renewed_secret_of_the_same_client_gives_a_code_with_the_new_secret(
    tmp_path: Path,
) -> None:
    with founding_world(tmp_path) as world:
        _found(world)
        coordinator = founder_id(world)
        renewed = CLIENT.model_copy(update={"secret": "a renewed secret"})
        world.clock.advance(ONE_MONTH)

        world.service.replace_storage_client(coordinator, renewed)
        content = read_join_code(world.service.get_join_code(coordinator))

        assert content.client_id == CLIENT.client_id
        assert content.secret == "a renewed secret"  # noqa: S105  # An invented value.


def test_a_computer_that_keeps_no_secret_gives_a_code_without_one(tmp_path: Path) -> None:
    with founding_world(tmp_path) as world:
        _found(world)
        world.secrets.client_secrets.clear()

        content = read_join_code(world.service.get_join_code(founder_id(world)))

        assert content.secret is None
        assert content.client_id == CLIENT.client_id


def test_an_organisation_on_a_network_drive_has_an_empty_join_code(tmp_path: Path) -> None:
    with founding_world(tmp_path) as world:
        world.service.found_organisation(access(with_client=False), PLACE, DETAILS)

        assert world.service.get_join_code(founder_id(world)) == ""


def test_a_store_that_founded_nothing_has_no_join_code(tmp_path: Path) -> None:
    with (
        founding_world(tmp_path) as world,
        pytest.raises(UnknownIdentifierError, match="no organisation"),
    ):
        world.service.get_join_code(PersonId(UUID(int=9)))


def test_founding_keeps_the_clients_secret_in_the_secure_store(tmp_path: Path) -> None:
    with founding_world(tmp_path) as world:
        _found(world)

        assert world.secrets.client_secrets == {CLIENT.client_id: CLIENT.secret}


def test_founding_on_a_network_drive_keeps_no_client_secret(tmp_path: Path) -> None:
    with founding_world(tmp_path) as world:
        world.service.found_organisation(access(with_client=False), PLACE, DETAILS)

        assert not world.secrets.client_secrets


def test_a_client_without_a_secret_keeps_none(tmp_path: Path) -> None:
    with founding_world(tmp_path) as world:
        _signed_in(world)
        founder = access()
        assert founder.client is not None
        without = founder.model_copy(
            update={"client": founder.client.model_copy(update={"secret": None})}
        )

        world.service.found_organisation(without, PLACE, DETAILS)

        assert not world.secrets.client_secrets


def test_replacing_the_client_keeps_the_new_secret_and_leaves_the_old_one(tmp_path: Path) -> None:
    with founding_world(tmp_path) as world:
        _found(world)
        world.clock.advance(ONE_MONTH)

        world.service.replace_storage_client(founder_id(world), NEW_CLIENT)

        assert world.secrets.client_secrets == {
            CLIENT.client_id: CLIENT.secret,
            NEW_CLIENT.client_id: NEW_CLIENT.secret,
        }


def test_the_founding_records_fingerprint_is_the_outboxs_own(tmp_path: Path) -> None:
    with founding_world(tmp_path) as world:
        _found(world)

        with world.own.transaction() as connection:
            kept = MembershipRows(connection).founding_fingerprint()

        assert kept == waiting_fingerprint_of_founding(world)


def test_the_client_the_join_code_names_is_the_one_in_force(tmp_path: Path) -> None:
    with founding_world(tmp_path) as world:
        _found(world)
        world.clock.advance(ONE_MONTH)
        world.service.replace_storage_client(founder_id(world), NEW_CLIENT)

        with world.own.transaction() as connection:
            in_force = ClientRows(connection).in_force()

        assert in_force is not None
        assert in_force.client_id == NEW_CLIENT.client_id
