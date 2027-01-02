"""The readings and checks that several parts of the UC-44 binding share.

A sign-up starts with the organisations that a pasted join code opens, goes on with the form, and
records nothing while a refusal stops it. Most functions below read one of these states from the
world of uc_44_world.py. Two of them act, so only a When step calls them (D-1047):
``meet_refusal`` carries out the act that PACHA refuses, and ``check_access`` runs the access check
of Celia's computer.
"""

from collections.abc import Callable

import pytest

from pacha.shared_kernel.dtos import OrganisationFound
from pacha.shared_kernel.enumerations import FolderKind
from pacha.synchronisation.access_check import AccessAlert, AccessCheck, Completeness
from pacha.synchronisation.domain import COORDINATORS_FOLDER, SHARED_FOLDER
from pacha.synchronisation.exchange_sources import FolderList, ThisComputersWaiting
from pacha.synchronisation.records import RecordMaker
from tests.scenario_bindings.synchronisation.uc_44_world import (
    CELIA,
    COMMITMENT,
    INVITEES,
    ORGANISATION,
    ROOT,
    SignUpWorld,
)
from tests.support.founding import CLIENT, SHARED, FoundingWorld
from tests.support.people import storage_of


def organisations_found(world: SignUpWorld, name: str, *codes: str) -> list[OrganisationFound]:
    """List the organisations that a person's computer opens for the join codes she pastes.

    Args:
        world: The world.
        name: The person's first name.
        codes: The codes; none for a person who pastes no code.

    Returns:
        The organisations, for the account that her storage confirms at this sign-in.
    """
    laptop = world.computer(name)
    # The scripted storage signs her in with her account through the code's client.
    account = laptop.console.accounts[CLIENT.client_id]
    return laptop.service.list_organisations_found(account, set(codes))


def monte_sol(world: SignUpWorld) -> OrganisationFound:
    """Give what PACHA shows of «Fundación Monte Sol», whose folder Celia shares."""
    return OrganisationFound(organisation=world.organisation, name=ORGANISATION, shared_by=CELIA)


def meet_refusal(
    world: SignUpWorld,
    name: str,
    computer: FoundingWorld,
    refusal: type[Exception],
    carry_out: Callable[[], object],
) -> None:
    """Carry out an act that PACHA refuses, and keep its refusal for the Then steps.

    Args:
        world: The world, whose ``refused`` keeps the refusal under the person's name.
        name: The first name of the person who acts.
        computer: The core that she acts on.
        refusal: The error with which PACHA must refuse the act.
        carry_out: Carries out the act.

    Raises:
        AssertionError: When the refused act changed a file, a key or the cloud store.
    """
    before = computer.snapshot()
    with pytest.raises(refusal) as met:
        carry_out()
    assert computer.snapshot() == before, f"the refused act of {name} left something behind"
    world.refused[name] = met.value


def assert_nothing_recorded(laptop: FoundingWorld) -> None:
    """Check that a computer holds no person, no key, no waiting record and no login account.

    Args:
        laptop: The computer of a person who has not signed up.
    """
    (people,) = laptop.own.connection.execute('SELECT COUNT(*) FROM "person"').fetchone()
    assert people == 0
    assert laptop.arrivals.arrivals == {}, "the computer copied records of the organisation"
    assert not laptop.outbox.records_for(SHARED)
    assert not laptop.secrets.private_keys
    assert laptop.secrets.login_account() is None


def assert_form_opens(world: SignUpWorld, name: str, *, recorded: bool = True) -> None:
    """Check that the sign-up goes on: PACHA found the organisation, and its form opens.

    Her computer holds no record of the organisation yet, so the form reads the shared folder.

    Args:
        world: The world.
        name: The person's first name.
        recorded: Whether Celia recorded her, so that the form fills in her full name (D-810).
    """
    assert world.found[name] == [monte_sol(world)]
    laptop = world.computer(name)
    prefill = laptop.service.get_sign_up_prefill(INVITEES[name].account, world.organisation)
    assert prefill.recorded_by_coordinator is recorded
    assert prefill.suggested_full_name == (INVITEES[name].full_name if recorded else None)
    assert prefill.commitment_text == COMMITMENT


def check_access(world: SignUpWorld) -> None:
    """Run the access check of an exchange on Celia's computer, as each exchange runs it.

    Args:
        world: The scenario's world, whose notices keep what the check tells Celia.
    """
    office = world.office
    kinds = {
        f"{ROOT}/{SHARED_FOLDER}": FolderKind.SHARED_FOLDER,
        f"{ROOT}/{COORDINATORS_FOLDER}": FolderKind.COORDINATORS_FOLDER,
    }
    alert = AccessAlert(world.notices, RecordMaker(office.clock, world.celia_key), office.outbox)
    check = AccessCheck(
        office.own,
        storage=storage_of(office),
        kinds=kinds,
        clock=office.clock,
        alert=alert,
        waiting=ThisComputersWaiting(office.own, office.outbox, FolderList((SHARED,))),
    )
    check.run(world.people[CELIA], Completeness(contacts=True, files=True, unapplied=frozenset()))
