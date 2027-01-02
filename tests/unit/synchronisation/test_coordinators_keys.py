"""Which keys lock an unsent answer: those of the coordinators' computers that count (D-993).

Elin founded the invented organisation, and the tests let further computers and people arrive on
Iris's laptop through the module's own subscriber. A key that locks by mistake would let its holder
read a restricted answer, and a key left out would keep a coordinator from it (D-360).

The last test asks which keys may sign the end of a role, which decides whether a file that this
computer never applied stops the shares of the access check (D-190, D-896).
"""

import datetime as dt
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

from pacha.shared_kernel.enumerations import Role
from pacha.shared_kernel.identifiers import ComputerKeyId
from pacha.synchronisation.exchange_sources import NoExtraKeys
from pacha.synchronisation.key_trust import TrustedKeys, keys_that_may_end_roles
from pacha.synchronisation.records import REGISTRATION_REJECTION, RegistrationRejectionBody
from pacha.synchronisation.unsent_answers import coordinators_keys
from tests.support.unsent_answers import ExpertsLaptop, Laptop, experts_laptop, someone


@pytest.fixture
def laptop(tmp_path: Path) -> Iterator[ExpertsLaptop]:
    """Open Iris's laptop, which knows her own key and Elin's."""
    with experts_laptop(tmp_path) as opened:
        yield opened


def _locking(laptop: ExpertsLaptop) -> dict[ComputerKeyId, bytes]:
    trusted = TrustedKeys(laptop.own, NoExtraKeys())
    found = coordinators_keys(laptop.own, trusted, laptop.clock.now())
    return {locking.key: locking.public_key for locking in found}


def test_only_the_counting_keys_of_the_two_coordinators_lock(laptop: ExpertsLaptop) -> None:
    ferran, _elins_old, _elins_new = laptop.admit_coordinators()

    # Iris's own key, the revoked key and the key without a registration stay out.
    assert _locking(laptop) == {
        laptop.founder.key: laptop.founder.public_key,
        ferran.key: ferran.public_key,
    }


def test_a_second_computer_of_a_coordinator_locks_once_its_registration_arrives(
    laptop: ExpertsLaptop,
) -> None:
    elins_new = Laptop(laptop.founder.person)
    laptop.countersign(elins_new)
    laptop.register(elins_new)

    assert set(_locking(laptop)) == {laptop.founder.key, elins_new.key}


def _written_by_another_member(laptop: ExpertsLaptop, key: Laptop) -> None:
    # Any member can write a registration that names a coordinator, and only a countersignature
    # proves whose key it is (UC-10 E15).
    laptop.register(key, by=laptop.iris)


def _refused(laptop: ExpertsLaptop, key: Laptop) -> None:
    laptop.register(key)
    laptop.countersign(key)
    body = RegistrationRejectionBody(
        person=key.person,
        computer_key=key.key,
        signed_by=laptop.founder.key,
        reason="another account wrote it",
    )
    laptop.arrive(REGISTRATION_REJECTION, body, by=laptop.founder)


@pytest.mark.parametrize("arrive", [_written_by_another_member, _refused])
def test_a_key_that_the_chain_of_trust_does_not_hold_never_locks(
    laptop: ExpertsLaptop, arrive: Callable[[ExpertsLaptop, Laptop], None]
) -> None:
    arrive(laptop, Laptop(laptop.founder.person))

    assert set(_locking(laptop)) == {laptop.founder.key}


def test_an_expert_who_registers_her_own_trusted_key_under_a_coordinator_locks_nothing(
    laptop: ExpertsLaptop,
) -> None:
    # Iris's key is trusted as hers, and the countersignature decides whose key it is (D-954).
    laptop.register(Laptop(laptop.founder.person, laptop.iris.private), by=laptop.iris)

    assert set(_locking(laptop)) == {laptop.founder.key}


def test_a_coordinators_key_whose_only_registration_names_another_person_locks_nothing(
    laptop: ExpertsLaptop,
) -> None:
    # The countersignature gives the key to Elin, and Elin's own registration has not arrived.
    elins_new = Laptop(laptop.founder.person)
    laptop.countersign(elins_new)
    laptop.register(Laptop(laptop.iris.person, elins_new.private), by=laptop.iris)

    assert set(_locking(laptop)) == {laptop.founder.key}


def test_a_coordinator_whose_role_ended_or_who_is_inactive_locks_nothing(
    laptop: ExpertsLaptop,
) -> None:
    ferran, greta = Laptop(someone()), Laptop(someone())
    end = laptop.clock.now() + dt.timedelta(days=1)
    laptop.admit(ferran, Role.COORDINATOR, until=end)
    laptop.admit(greta, Role.COORDINATOR)
    assert set(_locking(laptop)) == {laptop.founder.key, ferran.key, greta.key}

    laptop.set_inactive(greta.person)
    laptop.clock.advance(dt.timedelta(days=2))

    assert set(_locking(laptop)) == {laptop.founder.key}


def test_only_the_keys_of_present_and_former_coordinators_may_end_roles(
    laptop: ExpertsLaptop,
) -> None:
    ferran, greta = Laptop(someone()), Laptop(someone())
    laptop.admit(ferran, Role.COORDINATOR)
    laptop.admit(greta, Role.COORDINATOR, until=laptop.clock.now() + dt.timedelta(days=1))
    refused = Laptop(laptop.founder.person)
    _refused(laptop, refused)
    # Nobody's answer touches the founder's first key, where trust starts (D-954).
    body = RegistrationRejectionBody(
        person=laptop.founder.person,
        computer_key=laptop.founder.key,
        signed_by=ferran.key,
        reason="another account wrote it",
    )
    laptop.arrive(REGISTRATION_REJECTION, body, by=ferran)
    laptop.clock.advance(dt.timedelta(days=2))

    # Iris's key is trusted too, and no act of an expert ends a role (D-190).
    assert keys_that_may_end_roles(laptop.own, laptop.clock.now()) == {
        laptop.founder.key: laptop.founder.person,
        ferran.key: ferran.person,
        greta.key: greta.person,
    }
