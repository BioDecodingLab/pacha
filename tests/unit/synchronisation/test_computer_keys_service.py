"""The service's three key commands: revoke a computer's key, disconnect one, register a new one.

Each test runs the service over a real module file and outbox, with fakes behind the storage and
the secure store (C12 of D-1066). The contract tests check each clause; these tests check the
cases that the contracts leave to the code. These cases are a computer nobody holds, another
person's computer, an account that names nobody, a network drive and a secure store that refuses.
They also cover the keys that a revocation leaves alone, the computer that a coordinator revokes
while she uses it, and the revocations that keep a person from deletion.
"""

import uuid
from pathlib import Path

import pytest

from pacha.shared_kernel.errors import UnknownIdentifierError
from pacha.shared_kernel.identifiers import ComputerId, StorageAccountId
from pacha.synchronisation import errors
from pacha.synchronisation.domain import ComputerKey
from pacha.synchronisation.exchange_sources import this_computer
from pacha.synchronisation.ports import SecretStoreError
from pacha.synchronisation.records import COMPUTER_KEY_REGISTRATION, FOUNDING_RECORD
from tests.support.computers import (
    arrive,
    computer_of,
    key_rows,
    revocations_of,
    revoked_keys,
    sign_up_lena,
)
from tests.support.people import (
    IRIS_ACCOUNT,
    LENA_ACCOUNT,
    add_second_coordinator,
    arrive_record,
    deliver,
    founded_world,
    joining_world,
    key_of,
    organisation_of,
    person_ids,
    person_row,
    sign_up_request,
    waiting_of,
)
from tests.support.sign_up_queries import ORGANISATION_ID, founder_account


def test_revoking_a_computer_that_nobody_holds_refuses_and_writes_nothing(
    tmp_path: Path,
) -> None:
    with founded_world(tmp_path) as (world, founder):
        before = world.snapshot()

        with pytest.raises(UnknownIdentifierError):
            world.service.revoke_computer_key(founder, founder, ComputerId(uuid.uuid4()))

        assert world.snapshot() == before


def test_revoking_lenas_laptop_as_the_founders_computer_refuses_and_writes_nothing(
    tmp_path: Path,
) -> None:
    for name in ("founder", "laptop"):
        (tmp_path / name).mkdir()
    with (
        founded_world(tmp_path / "founder") as (world, founder),
        joining_world(tmp_path / "laptop", world) as laptop,
    ):
        lena = sign_up_lena(world, laptop)
        before = world.snapshot()

        with pytest.raises(UnknownIdentifierError):
            world.service.revoke_computer_key(founder, founder, computer_of(laptop, lena))

        assert world.snapshot() == before


def test_disconnecting_lenas_laptop_as_the_founders_own_refuses_and_writes_nothing(
    tmp_path: Path,
) -> None:
    for name in ("founder", "laptop"):
        (tmp_path / name).mkdir()
    with (
        founded_world(tmp_path / "founder") as (world, founder),
        joining_world(tmp_path / "laptop", world) as laptop,
    ):
        lena = sign_up_lena(world, laptop)
        founders_key = key_of(world, founder).computer_key
        before = world.snapshot()

        with pytest.raises(UnknownIdentifierError):
            world.service.disconnect_computer(founder, computer_of(laptop, lena), founders_key)

        assert world.snapshot() == before


def test_revoking_lenas_laptop_marks_its_key_once_the_revocation_arrives(tmp_path: Path) -> None:
    for name in ("founder", "laptop"):
        (tmp_path / name).mkdir()
    with (
        founded_world(tmp_path / "founder") as (world, founder),
        joining_world(tmp_path / "laptop", world) as laptop,
    ):
        lena = sign_up_lena(world, laptop)
        lenas_key = key_of(laptop, lena).computer_key
        world.service.revoke_computer_key(founder, lena, computer_of(laptop, lena))
        waiting = revoked_keys(world)

        arrive(world, *revocations_of(world))

        assert waiting == set()
        assert revoked_keys(world) == {lenas_key}
        assert key_of(world, founder).computer_key not in revoked_keys(world)


def test_a_coordinator_who_revokes_the_computer_she_uses_signs_with_it_until_it_arrives(
    tmp_path: Path,
) -> None:
    with founded_world(tmp_path) as (world, founder):
        world.service.make_computer_key(founder)
        (current,) = [
            row
            for row in key_rows(world, founder)
            if row.computer_key in world.secrets.private_keys
        ]
        world.service.revoke_computer_key(founder, founder, current.computer)
        signing = this_computer(world.own, world.secrets)

        arrive(world, *revocations_of(world))

        # The exchange signs the file of the waiting revocation with this key (D-603).
        assert signing is not None
        assert signing.key == current.computer_key
        assert revoked_keys(world) == {current.computer_key}
        assert this_computer(world.own, world.secrets) is None


def test_a_revocation_reaches_the_revoked_laptop_and_marks_its_own_key(tmp_path: Path) -> None:
    for name in ("founder", "laptop"):
        (tmp_path / name).mkdir()
    with (
        founded_world(tmp_path / "founder") as (world, founder),
        joining_world(tmp_path / "laptop", world) as laptop,
    ):
        lena = sign_up_lena(world, laptop)
        lenas_key = key_of(laptop, lena).computer_key
        world.service.revoke_computer_key(founder, lena, computer_of(laptop, lena))

        arrive(laptop, *revocations_of(world))

        assert revoked_keys(laptop) == {lenas_key}


def test_disconnecting_signs_with_the_computer_she_uses_and_keeps_its_key(tmp_path: Path) -> None:
    with founded_world(tmp_path) as (world, founder):
        (first,) = key_rows(world, founder)
        world.service.make_computer_key(founder)
        (this_one,) = [row for row in key_rows(world, founder) if row != first]

        world.service.disconnect_computer(founder, first.computer, this_one.computer_key)

        (record,) = revocations_of(world)
        arrive(world, record)
        assert record.key == this_one.computer_key
        assert revoked_keys(world) == {first.computer_key}


def test_of_two_registered_keys_that_the_secure_store_holds_the_newest_signs(
    tmp_path: Path,
) -> None:
    with founded_world(tmp_path) as (world, founder):
        world.service.make_computer_key(founder)
        older = dict(world.secrets.private_keys)
        world.service.make_computer_key(founder)
        (newest,) = world.secrets.private_keys
        # Making a key forgets the one before, and a restore of the system's own secure store
        # brings the older key back beside the newest (UC-10 E12.3, D-601).
        world.secrets.private_keys.update(older)

        signing = this_computer(world.own, world.secrets)

    assert signing is not None
    assert signing.key == newest


def test_registering_a_key_for_an_organisation_that_is_not_here_refuses_and_writes_nothing(
    tmp_path: Path,
) -> None:
    with founded_world(tmp_path) as (world, _founder):
        before = world.snapshot()

        with pytest.raises(UnknownIdentifierError):
            world.service.register_computer_key(founder_account(), ORGANISATION_ID, None)

        assert world.snapshot() == before


def test_registering_with_an_account_that_names_nobody_refuses_and_writes_nothing(
    tmp_path: Path,
) -> None:
    for name in ("founder", "laptop"):
        (tmp_path / name).mkdir()
    with (
        founded_world(tmp_path / "founder") as (world, _founder),
        joining_world(tmp_path / "laptop", world) as laptop,
    ):
        before = laptop.snapshot()

        with pytest.raises(UnknownIdentifierError):
            laptop.service.register_computer_key(
                StorageAccountId("nobody@example.org"), organisation_of(laptop), None
            )

        assert laptop.snapshot() == before


def test_registering_on_a_network_drive_refuses_and_writes_nothing(tmp_path: Path) -> None:
    for name in ("founder", "laptop"):
        (tmp_path / name).mkdir()
    with (
        founded_world(tmp_path / "founder") as (world, _founder),
        joining_world(tmp_path / "laptop", world) as laptop,
    ):
        before = laptop.snapshot()

        # No record keeps a person's PACHA user name, so nothing finds her without an account
        # yet (UC-44 V4, E3); the design page lists this open point.
        with pytest.raises(UnknownIdentifierError, match="network drive"):
            laptop.service.register_computer_key(None, organisation_of(laptop), None)

        assert laptop.snapshot() == before


def test_registering_under_a_login_that_holds_another_account_refuses(tmp_path: Path) -> None:
    for name in ("founder", "first", "second"):
        (tmp_path / name).mkdir()
    with (
        founded_world(tmp_path / "founder") as (world, _founder),
        joining_world(tmp_path / "first", world) as first,
    ):
        sign_up_lena(world, first)
        with joining_world(tmp_path / "second", world) as second:
            deliver(first, second)
            second.secrets.keep_login_account(StorageAccountId("other@example.org"))
            before = second.snapshot()

            with pytest.raises(errors.ComputerLoginInUse):
                second.service.register_computer_key(LENA_ACCOUNT, organisation_of(second), None)

            assert second.snapshot() == before


def test_registering_a_new_laptop_makes_her_account_the_account_of_its_login(
    tmp_path: Path,
) -> None:
    for name in ("founder", "first", "second"):
        (tmp_path / name).mkdir()
    with (
        founded_world(tmp_path / "founder") as (world, _founder),
        joining_world(tmp_path / "first", world) as first,
    ):
        sign_up_lena(world, first)
        with joining_world(tmp_path / "second", world) as second:
            deliver(first, second)

            second.service.register_computer_key(LENA_ACCOUNT, organisation_of(second), None)

            # A later start on the new laptop asks for the folders shared with it (UC-44 V6.1).
            assert second.secrets.login_account() == LENA_ACCOUNT


def _refuse(key: ComputerKey) -> None:
    message = f"the secure store is locked and refuses key {key.computer_key}"
    raise OSError(message)


def test_a_secure_store_that_refuses_the_new_key_leaves_no_registration(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for name in ("founder", "first", "second"):
        (tmp_path / name).mkdir()
    with (
        founded_world(tmp_path / "founder") as (world, _founder),
        joining_world(tmp_path / "first", world) as first,
    ):
        lena = sign_up_lena(world, first)
        with joining_world(tmp_path / "second", world) as second:
            deliver(first, second)
            monkeypatch.setattr(second.secrets, "store_key", _refuse)

            with pytest.raises(OSError, match="secure store"):
                second.service.register_computer_key(LENA_ACCOUNT, organisation_of(second), None)

            mine = [r for r in waiting_of(second, COMPUTER_KEY_REGISTRATION) if r.author == lena]
            assert mine == []
            assert len(key_rows(second, lena)) == 1
            # A login that kept her account would refuse another person's account (UC-44 E7).
            assert second.secrets.login_account() is None


def test_a_secure_store_that_refuses_her_account_leaves_no_registration(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for name in ("founder", "first", "second"):
        (tmp_path / name).mkdir()
    with (
        founded_world(tmp_path / "founder") as (world, _founder),
        joining_world(tmp_path / "first", world) as first,
    ):
        lena = sign_up_lena(world, first)
        with joining_world(tmp_path / "second", world) as second:
            deliver(first, second)

            def refuse(_account: StorageAccountId) -> None:
                message = "the secure store is set to refuse the account"
                raise SecretStoreError(message)

            monkeypatch.setattr(second.secrets, "keep_login_account", refuse)

            with pytest.raises(SecretStoreError):
                second.service.register_computer_key(LENA_ACCOUNT, organisation_of(second), None)

            mine = [r for r in waiting_of(second, COMPUTER_KEY_REGISTRATION) if r.author == lena]
            assert mine == []


def test_a_repeated_founding_record_keeps_the_revocation_of_the_first_key(tmp_path: Path) -> None:
    with founded_world(tmp_path) as (world, founder):
        (first,) = key_rows(world, founder)
        world.service.make_computer_key(founder)
        (this_one,) = [row for row in key_rows(world, founder) if row != first]
        world.service.disconnect_computer(founder, first.computer, this_one.computer_key)
        arrive(world, *revocations_of(world))

        world.bus.hand_on_waiting(waiting_of(world, FOUNDING_RECORD))

        assert revoked_keys(world) == {first.computer_key}


def test_a_person_who_disconnected_her_own_laptop_can_still_be_deleted(tmp_path: Path) -> None:
    for name in ("founder", "laptop"):
        (tmp_path / name).mkdir()
    with (
        founded_world(tmp_path / "founder") as (world, founder),
        joining_world(tmp_path / "laptop", world) as laptop,
    ):
        lena = sign_up_lena(world, laptop)
        (first,) = key_rows(laptop, lena)
        laptop.service.make_computer_key(lena)
        (this_one,) = [row for row in key_rows(laptop, lena) if row != first]
        laptop.service.disconnect_computer(lena, first.computer, this_one.computer_key)
        deliver(laptop, world)
        (revocation,) = revocations_of(laptop)
        arrive(world, revocation)
        arrive_record(world, revocation)

        world.service.delete_person(founder, lena)

        assert person_row(world, lena) is None


def test_a_coordinator_who_revoked_another_persons_laptop_is_kept_from_deletion(
    tmp_path: Path,
) -> None:
    # Lena's one act beyond her sign-up revokes Iris's key, which is no key of Lena's, so the
    # revocation points at Lena and keeps her (UC-36 E2).
    for name in ("founder", "second", "laptop"):
        (tmp_path / name).mkdir()
    with (
        founded_world(tmp_path / "founder") as (world, founder),
        joining_world(tmp_path / "second", world) as second,
        joining_world(tmp_path / "laptop", world) as laptop,
    ):
        lena = add_second_coordinator(world, second, founder)
        known = set(person_ids(world))
        laptop.service.sign_up(IRIS_ACCOUNT, sign_up_request(organisation_of(laptop)))
        deliver(laptop, world)
        deliver(laptop, second)
        (iris,) = set(person_ids(world)) - known
        second.service.revoke_computer_key(lena, iris, computer_of(laptop, iris))
        deliver(second, world)
        (revocation,) = revocations_of(second)
        arrive(world, revocation)
        arrive_record(world, revocation)

        with pytest.raises(errors.PersonHoldsRecords):
            world.service.delete_person(founder, lena)

        assert person_row(world, lena) is not None
