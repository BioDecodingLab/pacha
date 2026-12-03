"""Unit tests of the ten queries of sign-up: which folders open, the form and the key's state.

The rules come from UC-44 and from D-268, D-772 and D-959.

Each test opens its own computers over SQLite files in its own folder, with the fakes of
tests/support; the shared folders are founding files that the core's own writer signs.
"""

import uuid
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.shared_kernel.dtos import SharedFolder, SignUpPrefill
from pacha.shared_kernel.enumerations import DiskLockAdvice, DiskLockState, KeyState, Role
from pacha.shared_kernel.errors import UnknownIdentifierError
from pacha.shared_kernel.identifiers import ClientId, ComputerKeyId, OrganisationId
from pacha.shared_kernel.values import Fingerprint
from pacha.synchronisation import service
from pacha.synchronisation.adapters.disk_lock import OsDiskLock
from pacha.synchronisation.domain import SHARED_FOLDER, JoinCode, JoinCodeContent
from pacha.synchronisation.service import _founding_fingerprints
from tests.support.computers import sign_up_lena
from tests.support.founding import DETAILS, SHARED
from tests.support.key_registrations import record_file_of
from tests.support.network_drive import record_path
from tests.support.people import (
    IRIS,
    IRIS_ACCOUNT,
    LENA_ACCOUNT,
    founded_world,
    joining_world,
    key_of,
    organisation_of,
)
from tests.support.sign_up_queries import (
    FORGER,
    SHARER,
    founder_account,
    organisation_found,
    share_folders,
)

_NOT_A_CODE = "pacha-join-1.cut-off"
_OTHER_ORGANISATION = OrganisationId(uuid.UUID("00000000-0000-7000-8000-000000000001"))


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


def test_failing_check_names_the_matching_folder_whose_signature_fails(tmp_path: Path) -> None:
    with founded_world(tmp_path) as (world, _):
        scene = share_folders(world, IRIS_ACCOUNT)
        failing = world.service.list_folders_failing_check

        with_forger = failing(IRIS_ACCOUNT, {scene.code, scene.forged_code})
        without = failing(IRIS_ACCOUNT, {scene.code})

        assert with_forger == [SharedFolder(folder=scene.forged.folder, shared_by=FORGER)]
        assert without == []


def test_folders_with_founding_record_leave_out_a_folder_without_one(tmp_path: Path) -> None:
    with founded_world(tmp_path) as (world, _):
        scene = share_folders(world, IRIS_ACCOUNT)
        empty = SharedFolder(folder=f"Empty/{SHARED_FOLDER}", shared_by=SHARER)
        world.cloud.make_folders("Empty", (SHARED_FOLDER,))
        world.console.shared[IRIS_ACCOUNT].append(empty)

        listed = world.service.list_folders_with_founding_record(IRIS_ACCOUNT)

        assert listed == [scene.valid, scene.forged, scene.look_alike]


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


def test_offered_leaves_out_her_own_organisation_and_lists_each_other_once(
    tmp_path: Path,
) -> None:
    with founded_world(tmp_path) as (world, founder):
        scene = share_folders(world, IRIS_ACCOUNT)
        own_root = "Drive/own/PACHA · Own"
        written = record_file_of(key_of(world, founder), world.outbox.records_for(SHARED))
        world.cloud.make_folders(own_root, (SHARED_FOLDER,))
        world.cloud.write_file(record_path(own_root), written.content)
        own = SharedFolder(folder=f"{own_root}/{SHARED_FOLDER}", shared_by=SHARER)
        world.console.shared[founder_account()] = [own, scene.valid, scene.valid, scene.forged]

        offered = world.service.list_organisations_offered(founder)

        assert offered == [organisation_found(scene)]


def test_offered_is_empty_for_a_login_without_an_account(tmp_path: Path) -> None:
    with founded_world(tmp_path) as (world, founder):
        share_folders(world, IRIS_ACCOUNT)
        world.secrets.account_of_login = None

        offered = world.service.list_organisations_offered(founder)

        assert not offered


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


def test_prefill_refuses_an_organisation_that_this_store_did_not_join(tmp_path: Path) -> None:
    with founded_world(tmp_path) as (world, _), pytest.raises(UnknownIdentifierError):
        world.service.get_sign_up_prefill(IRIS_ACCOUNT, _OTHER_ORGANISATION)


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
        with pytest.raises(UnknownIdentifierError):
            laptop.service.get_sign_up_result(IRIS_ACCOUNT, organisation)


def test_result_of_the_founder_holds_the_coordinator_role(tmp_path: Path) -> None:
    with founded_world(tmp_path) as (world, founder):
        result = world.service.get_sign_up_result(founder_account(), organisation_of(world))

        assert result.roles == frozenset({Role.COORDINATOR})
        assert result.computer_key == key_of(world, founder).computer_key


def test_key_state_waits_until_a_countersignature_and_the_founders_counts(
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
        with pytest.raises(UnknownIdentifierError):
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
