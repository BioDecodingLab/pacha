"""The steps of UC-44 E7: a computer login that another person or another account already uses.

Each handler acts on the world of uc_44_world.py. A login keeps one secure store, with one storage
account and one signing key for each organisation, so PACHA refuses a second person and a second
account there (UC-44 E7, UC-46 E13). For the second account, Iván founds «Red Bosque Seco» on
OneDrive, and Alba tries a core beside her first and then a core under a login of its own.
"""

import re
from typing import Final

from pacha.shared_kernel.dtos import (
    OrganisationFound,
    PersonData,
    SharedFolder,
    SignUpRequest,
)
from pacha.shared_kernel.enumerations import Role, StorageKind
from pacha.shared_kernel.identifiers import StorageAccountId
from pacha.synchronisation.domain import SHARED_FOLDER
from pacha.synchronisation.errors import ComputerLoginInUse
from tests.acceptance.steps.scenario import Keyword
from tests.scenario_bindings.synchronisation.uc_44_checks import meet_refusal
from tests.scenario_bindings.synchronisation.uc_44_world import (
    INVITEES,
    IVAN,
    MICROSOFT_CLIENT,
    ORGANISATION,
    OTHER_ORGANISATION,
    OTHER_ROOT,
    SignUpWorld,
    Steps,
)
from tests.support.founding import FoundingWorld
from tests.support.people import organisation_of, person_row, sign_up_request
from tests.support.storage_console import ConsoleScript

LOGINS: Final = Steps(frozenset({"E7"}))
"""The handlers of UC-44 E7."""

_OWN_LOGIN: Final = "Alba · own login"
"""The core of «Red Bosque Seco» that Alba tries under the login that holds her Google account."""
_SECOND_LOGIN: Final = "Alba · second login"
"""The core of «Red Bosque Seco» under the second login that Alba opens on the computer."""
_MICROSOFT_ACCOUNT: Final = StorageAccountId("alba.ferrer@outlook.example")
"""The Microsoft account at which Iván invites Alba, an invented one."""
_OTHER_ROLE: Final = Role.EXPERT
"""The role that Iván gives Alba, unlike her annotator role in «Fundación Monte Sol»."""


def _microsoft_sign_in() -> ConsoleScript:
    """Script a OneDrive that signs Alba in and shares Iván's folder with that account."""
    shared = SharedFolder(folder=f"{OTHER_ROOT}/{SHARED_FOLDER}", shared_by=IVAN)
    return ConsoleScript(
        accounts={MICROSOFT_CLIENT.client_id: _MICROSOFT_ACCOUNT},
        shared={_MICROSOFT_ACCOUNT: [shared]},
    )


def _answers_for_red_bosque_seco(world: SignUpWorld, core: FoundingWorld) -> SignUpRequest:
    """Find «Red Bosque Seco» with its join code, and give the form that Alba fills in for it."""
    other = world.other()
    organisation = organisation_of(other.office)
    assert core.service.list_organisations_found(_MICROSOFT_ACCOUNT, {other.join_code}) == [
        OrganisationFound(organisation=organisation, name=OTHER_ORGANISATION, shared_by=IVAN)
    ]
    alba = INVITEES["Alba"]
    return sign_up_request(organisation, full_name=alba.full_name, display_name=alba.display_name)


@LOGINS.step(
    Keyword.GIVEN,
    r"Hugo, an annotator, already uses PACHA under a login of the organisation's computer",
)
def _hugo_uses_the_computer(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    # Celia recorded Alba too, so only the login stops her sign-up in the next step.
    for name in ("Hugo", "Alba"):
        world.invite(name, Role.ANNOTATOR)
        world.share_with(name)
    world.copy_records("Hugo")
    world.sign_up("Hugo", INVITEES["Hugo"].display_name)


@LOGINS.step(Keyword.WHEN, r"Alba Ferrer signs up under that same login")
def _alba_uses_hugos_login(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    computer, alba = world.computer("Hugo"), INVITEES["Alba"]
    request = sign_up_request(
        world.organisation, full_name=alba.full_name, display_name=alba.display_name
    )
    meet_refusal(
        world,
        "Alba",
        computer,
        ComputerLoginInUse,
        lambda: computer.service.sign_up(alba.account, request),
    )


@LOGINS.step(Keyword.THEN, r"PACHA says that each person needs her own computer login, .*")
def _each_person_needs_a_login(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    assert isinstance(world.refused["Alba"], ComputerLoginInUse)
    signed_in = world.computer("Hugo").service.get_signed_in_person()
    assert signed_in is not None
    assert signed_in.person == world.people["Hugo"], "the login stays Hugo's"


@LOGINS.step(Keyword.THEN, r"nothing is recorded")
def _nothing_recorded_for_alba(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    computer = world.computer("Hugo")
    assert {record.author for record in world.made_on(computer)} == {world.people["Hugo"]}
    assert set(computer.secrets.private_keys) == {world.key_of("Hugo")}
    row = person_row(computer, world.people["Alba"])
    assert row is not None, "Hugo's computer holds the record that Celia made of Alba"
    assert row["display_name"] is None


@LOGINS.step(Keyword.WHEN, r"Alba signs up under her own login")
def _alba_uses_her_login(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    world.copy_records("Alba")
    world.sign_up("Alba", INVITEES["Alba"].display_name)


@LOGINS.step(Keyword.THEN, r"the sign-up goes on under her own login")
def _alba_is_signed_up(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    signed_in = world.computer("Alba").service.get_signed_in_person()
    assert signed_in is not None
    assert signed_in.person == world.people["Alba"]
    assert world.results["Alba"].roles == {Role.ANNOTATOR}


@LOGINS.step(
    Keyword.WHEN,
    r'Alba, who works for "(.+)" with her Google account under her own login, is invited by "(.+)"'
    r" on OneDrive",
)
def _ivan_invites_alba(world: SignUpWorld, found: re.Match[str]) -> None:
    assert (found[1], found[2]) == (ORGANISATION, OTHER_ORGANISATION)
    other = world.other(StorageKind.ONE_DRIVE)
    # Iván knows her by her Microsoft account, so his record names no Google account of hers.
    invited = PersonData(
        full_name=INVITEES["Alba"].full_name,
        contact=str(_MICROSOFT_ACCOUNT),
        roles=frozenset({_OTHER_ROLE}),
        specialty=frozenset(),
    )
    other.office.service.create_person(other.people[IVAN], invited)


@LOGINS.step(
    Keyword.WHEN, r'Alba signs in to "(.+)" with a Microsoft account under that same login'
)
def _alba_uses_a_second_account(world: SignUpWorld, found: re.Match[str]) -> None:
    assert found[1] == OTHER_ORGANISATION
    own_login = world.computer("Alba")
    core = world.other_core("Alba", _microsoft_sign_in(), label=_OWN_LOGIN, beside=own_login)
    world.other().cores[_OWN_LOGIN] = core
    request = _answers_for_red_bosque_seco(world, core)
    # The sign-in already refuses the second account, and the sign-up refuses it again, since a
    # request can reach it without that sign-in.
    for act in (
        lambda: core.service.get_storage_account(StorageKind.ONE_DRIVE, MICROSOFT_CLIENT),
        lambda: core.service.sign_up(_MICROSOFT_ACCOUNT, request),
    ):
        meet_refusal(world, "Alba", core, ComputerLoginInUse, act)


@LOGINS.step(
    Keyword.THEN,
    r"PACHA says that a login holds one storage account, so a person with two storage accounts"
    r" uses two logins",
)
def _one_account_for_a_login(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    assert isinstance(world.refused["Alba"], ComputerLoginInUse)
    # The refusal left her Google account as the one account of the login.
    assert world.computer("Alba").secrets.login_account() == INVITEES["Alba"].account


@LOGINS.step(Keyword.THEN, r"PACHA records nothing")
def _nothing_recorded_for_the_second_account(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    core = world.other().cores[_OWN_LOGIN]
    assert not world.made_on(core)
    # Her login keeps the one key that she made for «Fundación Monte Sol».
    assert set(core.secrets.private_keys) == {world.key_of("Alba")}


@LOGINS.step(Keyword.WHEN, r"Alba opens a second login on the computer and signs up there")
def _alba_opens_a_second_login(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    core = world.other_core("Alba", _microsoft_sign_in(), label=_SECOND_LOGIN)
    world.other().cores[_SECOND_LOGIN] = core
    account = core.service.get_storage_account(StorageKind.ONE_DRIVE, MICROSOFT_CLIENT)
    core.service.sign_up(account, _answers_for_red_bosque_seco(world, core))


@LOGINS.step(Keyword.THEN, r"the sign-up goes on under the second login")
def _alba_is_signed_up_there(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    core = world.other().cores[_SECOND_LOGIN]
    organisation = organisation_of(world.other().office)
    result = core.service.get_sign_up_result(_MICROSOFT_ACCOUNT, organisation)
    assert result.account == _MICROSOFT_ACCOUNT
    assert result.roles == {_OTHER_ROLE}


@LOGINS.step(Keyword.WHEN, r"Alba logs out of the second login and logs in to her own")
def _alba_returns_to_her_login(world: SignUpWorld, found: re.Match[str]) -> None:
    del world, found
    # The operating system changes the login, and PACHA asks who uses it at its next start.


@LOGINS.step(
    Keyword.THEN,
    r'PACHA shows "(.+)" there, while "(.+)" opens only under the second login',
)
def _each_login_shows_its_organisation(world: SignUpWorld, found: re.Match[str]) -> None:
    cores = world.other().cores
    own = world.computer("Alba").service.get_signed_in_person()
    second = cores[_SECOND_LOGIN].service.get_signed_in_person()
    assert own is not None
    assert second is not None
    assert (own.organisation_name, second.organisation_name) == (found[1], found[2])
    assert cores[_OWN_LOGIN].service.get_signed_in_person() is None
