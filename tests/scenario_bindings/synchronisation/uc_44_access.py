"""The steps of UC-44 V3, E4, E10, E11 and E14: a sign-in that opens no organisation.

Each handler acts on the world of uc_44_world.py. A person arrives without a join code (V3, E11),
with a cut one (E11), with an account that nobody invited (E4), or with a storage that refuses her
(E10, E14). In each case PACHA records nothing, and all but V3 go on to the form once the code or
the account is right. The window words what each query returns, and its component tests check the
Spanish sentences (D-1047). In E14, Google keeps her on its own page, so PACHA knows only that the
client may be full.
"""

import datetime as dt
import re
import uuid
from typing import Final

import pytest

from pacha.shared_kernel.dtos import AccessReach, PendingItem, StorageAccess
from pacha.shared_kernel.enumerations import (
    ClientAudience,
    ItemWarning,
    PendingItemKind,
    Role,
    StorageKind,
)
from pacha.shared_kernel.identifiers import PersonId, StorageAccountId
from pacha.synchronisation.domain import read_join_code
from pacha.synchronisation.ports import SignInRefusedError
from tests.acceptance.steps.scenario import Keyword
from tests.scenario_bindings.synchronisation.uc_44_checks import (
    assert_form_opens,
    assert_nothing_recorded,
    meet_refusal,
    organisations_found,
)
from tests.scenario_bindings.synchronisation.uc_44_world import (
    CELIA,
    CELIA_ACCOUNT,
    INVITEES,
    SignUpWorld,
    Steps,
)
from tests.support.founding import CLIENT, NEW_CLIENT, FoundingWorld
from tests.support.module_files import ModuleFiles
from tests.support.storage_console import DRIVE_ACCESS, OWN_DRIVE
from tests.support.waiting_membership import WaitingMembership
from tests.support.waiting_work import WaitingWork, home_opened_on

ACCESS: Final = Steps(frozenset({"V3", "E4", "E10", "E11", "E14"}))
"""The handlers of UC-44 V3, E4, E10, E11 and E14."""

_CELIAS_DRIVE: Final = StorageAccess(
    storage=StorageKind.GOOGLE_DRIVE, client=CLIENT, account=CELIA_ACCOUNT, login=None
)
"""The Drive that Celia signs in to when she founds an organisation instead (UC-46 main.1)."""
_EMPLOYERS_ACCOUNT: Final = StorageAccountId("irene.moll@empresa.example")
"""Irene's account in her employer's Google Workspace, an invented one."""
_BLOCKED: Final = AccessReach(
    wording="Your administrator has not approved this app", blocked_by_administrator=True
)
"""What Google reports of an app that an organisation's administrator blocks (UC-46 E9)."""
_CUT_LENGTH: Final = 12
"""How many characters of the join code Noa's e-mail program cuts off."""
_SEASON: Final = dt.timedelta(days=365)
"""The time from one season to the next; the first starts at the founding."""
_UNANSWERED: Final = AccessReach(
    wording=DRIVE_ACCESS.wording, blocked_by_administrator=False, client_may_be_full=True
)
"""What PACHA reports after Google kept a person on its own page and sent no answer (UC-44 E14)."""


def _sign_in_refused(world: SignUpWorld, name: str) -> None:
    """Try to sign a person in through the organisation's client, which the storage refuses."""
    laptop = world.computer(name)
    laptop.console.refused.add(CLIENT.client_id)
    meet_refusal(
        world,
        name,
        laptop,
        SignInRefusedError,
        lambda: laptop.service.get_storage_account(StorageKind.GOOGLE_DRIVE, CLIENT),
    )


def _sign_in_and_find(world: SignUpWorld, name: str) -> None:
    """Sign a person in with the account that Celia invited, and list what her code opens."""
    laptop = world.computer(name)
    laptop.console.refused.clear()
    laptop.console.accounts[CLIENT.client_id] = INVITEES[name].account
    world.found[name] = organisations_found(world, name, world.join_code)


def _assert_start_screen(computer: FoundingWorld) -> None:
    """Check that nobody uses PACHA on the computer yet.

    The window then shows its start screen, which says who sends the join code and offers to found
    an organisation instead (UC-44 V3).
    """
    assert computer.service.get_signed_in_person() is None


# V3: a person without a join code founds an organisation ------------------------------------


@ACCESS.step(Keyword.GIVEN, r"no organisation exists yet")
def _no_organisation(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    assert_nothing_recorded(world.before_the_founding())


@ACCESS.step(Keyword.GIVEN, r"Celia has no join code")
def _celia_has_no_code(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    assert not world.join_code, "only a founding gives a join code"


@ACCESS.step(Keyword.WHEN, r"Celia opens PACHA")
def _celia_opens_pacha(world: SignUpWorld, found: re.Match[str]) -> None:
    del world, found
    # A start changes nothing: the window asks who uses this computer, which the next step reads.


@ACCESS.step(Keyword.THEN, r"PACHA says that a coordinator of her organisation sends the join code")
@ACCESS.step(Keyword.THEN, r"beside that message PACHA offers to found an organisation")
def _the_start_screen_shows(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    _assert_start_screen(world.before_the_founding())


@ACCESS.step(Keyword.WHEN, r"Celia chooses to found the organisation")
@ACCESS.step(Keyword.THEN, r"the use case continues in Found the organisation")
def _the_founding_begins(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    # The founding starts with the places of her storage where the organisation's folder may lie
    # (UC-46 main.1).
    places = world.before_the_founding().service.list_storage_places(_CELIAS_DRIVE)
    assert OWN_DRIVE in places


@ACCESS.step(Keyword.THEN, r"Sign up records nothing")
def _sign_up_recorded_nothing(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    assert_nothing_recorded(world.before_the_founding())


# E4: an account that nobody invited ---------------------------------------------------------


@ACCESS.step(
    Keyword.GIVEN, r"Celia, a coordinator, invited Adrián C\. at his first Google account only"
)
def _celia_invites_adrian(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    world.invite("Adrián", Role.ANNOTATOR)
    world.share_with("Adrián")


@ACCESS.step(Keyword.WHEN, r"Adrián signs in with his second Google account, (\S+)")
def _adrian_uses_his_second_account(world: SignUpWorld, found: re.Match[str]) -> None:
    second = StorageAccountId(found[1])
    assert second != INVITEES["Adrián"].account
    world.computer("Adrián").console.accounts[CLIENT.client_id] = second
    world.found["Adrián"] = organisations_found(world, "Adrián", world.join_code)


@ACCESS.step(
    Keyword.THEN,
    r"PACHA says that no organisation's folder was shared with that account, and names the account",
)
def _no_folder_for_that_account(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    laptop = world.computer("Adrián")
    # The message names the account that the When step signed in with, so that he sees which of
    # his two accounts the storage confirmed.
    named = laptop.service.get_storage_account(StorageKind.GOOGLE_DRIVE, CLIENT)
    assert named == laptop.console.accounts[CLIENT.client_id]
    assert world.found["Adrián"] == []
    assert laptop.service.list_folders_with_founding_record(named) == []


@ACCESS.step(
    Keyword.THEN,
    r"PACHA says that a coordinator must share the folder with him, and offers to found an"
    r" organisation instead",
)
def _founding_is_offered(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    laptop = world.computer("Adrián")
    _assert_start_screen(laptop)
    assert_nothing_recorded(laptop)


@ACCESS.step(Keyword.WHEN, r"Adrián declines and signs in again with the invited account")
def _adrian_uses_the_invited_account(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    _sign_in_and_find(world, "Adrián")


@ACCESS.step(
    Keyword.THEN,
    r"PACHA finds the shared folder that Celia shared with that account, and the sign-up goes on",
)
def _adrians_sign_up_goes_on(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    assert_form_opens(world, "Adrián")


# E10: the storage's access declined or blocked ----------------------------------------------


@ACCESS.step(
    Keyword.GIVEN,
    r"Celia, a coordinator, invited Adrián C\. and Irene Moll at their Google accounts",
)
def _celia_invites_two(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    for name, role in (("Adrián", Role.ANNOTATOR), ("Irene", Role.EXPERT)):
        world.invite(name, role)
        world.share_with(name)


@ACCESS.step(
    Keyword.WHEN,
    r"Adrián signs in with Google and declines on the consent page the access to Drive that PACHA"
    r" asks for",
)
def _adrian_declines_the_access(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    _sign_in_refused(world, "Adrián")


@ACCESS.step(
    Keyword.THEN,
    r"PACHA says that it needs that access to open the organisation's folder, what that access"
    r" reaches, and that nothing was recorded",
)
def _the_access_is_explained(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    laptop = world.computer("Adrián")
    assert isinstance(world.refused["Adrián"], SignInRefusedError)
    # Google's own words say what the access reaches, and nobody but Adrián stopped it.
    assert laptop.service.get_access_reach(StorageKind.GOOGLE_DRIVE) == DRIVE_ACCESS
    assert_nothing_recorded(laptop)


@ACCESS.step(Keyword.WHEN, r"Adrián signs in again and allows the access")
def _adrian_allows_the_access(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    _sign_in_and_find(world, "Adrián")


@ACCESS.step(
    Keyword.WHEN,
    r"Irene, an expert, first signs in with her employer's Google Workspace account, whose"
    r" administrator blocks apps such as PACHA",
)
def _irenes_employer_blocks_pacha(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    console = world.computer("Irene").console
    console.accounts[CLIENT.client_id] = _EMPLOYERS_ACCOUNT
    console.reach[StorageKind.GOOGLE_DRIVE] = _BLOCKED
    _sign_in_refused(world, "Irene")


@ACCESS.step(
    Keyword.THEN,
    r"PACHA says that her organisation's administrator blocks the access, as Google reports it,"
    r" and that nothing was recorded",
)
def _the_block_is_explained(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    laptop = world.computer("Irene")
    assert isinstance(world.refused["Irene"], SignInRefusedError)
    assert laptop.service.get_access_reach(StorageKind.GOOGLE_DRIVE) == _BLOCKED
    assert_nothing_recorded(laptop)


@ACCESS.step(Keyword.WHEN, r"Irene signs in with the Google account that Celia invited")
def _irene_uses_the_invited_account(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    # Her own account belongs to no Workspace, so no administrator stands between it and PACHA.
    world.computer("Irene").console.reach[StorageKind.GOOGLE_DRIVE] = DRIVE_ACCESS
    _sign_in_and_find(world, "Irene")


@ACCESS.step(Keyword.THEN, r"the sign-up goes on")
def _the_sign_up_goes_on(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    # E10 signs two people in, one after the other, and each When step fills her entry of
    # ``found``, so the last entry belongs to the person whom the step speaks of.
    assert_form_opens(world, list(world.found)[-1])


# E11: a missing or cut join code ------------------------------------------------------------


@ACCESS.step(Keyword.GIVEN, r"Noa Prieto installed PACHA on her laptop at home")
def _noa_installed_pacha(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    # Celia recorded Noa and shared the folder, so only the code stops the sign-up.
    world.invite("Noa", Role.ANNOTATOR)
    world.share_with("Noa")


@ACCESS.step(Keyword.WHEN, r"Noa opens PACHA without a join code")
def _noa_has_no_code(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    world.found["Noa"] = organisations_found(world, "Noa")


@ACCESS.step(
    Keyword.THEN,
    r"PACHA says that a coordinator of her organisation sends the code when inviting her",
)
def _noa_learns_who_sends_the_code(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    # The folder is shared with her account, and PACHA opens it for no one without a code (D-772).
    assert world.found["Noa"] == []
    _assert_start_screen(world.computer("Noa"))


@ACCESS.step(Keyword.THEN, r"PACHA records nothing")
def _nothing_recorded_for_noa(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    assert_nothing_recorded(world.computer("Noa"))


@ACCESS.step(
    Keyword.WHEN,
    r"Noa asks Celia, a coordinator, for the code and pastes the code Celia sends, with its end"
    r" cut off by her e-mail program",
)
def _noa_pastes_a_cut_code(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    world.found["Noa"] = organisations_found(world, "Noa", world.join_code[:-_CUT_LENGTH])


@ACCESS.step(Keyword.THEN, r"PACHA says that this code is not valid")
def _the_cut_code_is_not_valid(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    with pytest.raises(ValueError, match="JoinCodeContent"):
        read_join_code(world.join_code[:-_CUT_LENGTH])
    assert world.found["Noa"] == []


@ACCESS.step(Keyword.WHEN, r"Noa copies the whole code again and pastes it")
def _noa_pastes_the_whole_code(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    _sign_in_and_find(world, "Noa")


# E14: Google admits no more people through an unverified client -----------------------------


def _places_after(world: SignUpWorld, *, newcomers: int) -> PendingItem:
    """Register the computers of more volunteers and read the places on Celia's first screen.

    A volunteer's place needs only her computer's row in Celia's file, so the step arranges the
    rows and signs nobody up.
    """
    office = world.office
    membership = WaitingMembership(WaitingWork(ModuleFiles(office.folder), office.clock))
    for _ in range(newcomers):
        membership.computer(PersonId(uuid.uuid4()))
    (coordinator,) = home_opened_on(office.folder, office.clock, world.people[CELIA]).roles
    (places,) = (
        item for item in coordinator.items if item.kind is PendingItemKind.CLIENT_PLACES_USED
    )
    return places


@ACCESS.step(
    Keyword.GIVEN,
    r"the organisation's client is not verified, and the organisation takes 30 volunteers a season",
)
def _the_client_is_not_verified(world: SignUpWorld, found: re.Match[str]) -> None:
    del world, found
    # Google counts the people of a client whose users lie outside one Workspace (UC-46 E12).
    assert CLIENT.audience is ClientAudience.EXTERNAL


@ACCESS.step(
    Keyword.GIVEN,
    r"Celia, a coordinator, saw the warning of Consult pending work at the 80th place .*",
)
def _celia_saw_the_warning(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    world.office.clock.advance(2 * _SEASON)
    # Celia herself holds the first place, since she founded the organisation through the client.
    places = _places_after(world, newcomers=79)
    assert (places.count, places.warning) == (80, ItemWarning.CLIENT_PLACES_NEAR_LIMIT)


@ACCESS.step(Keyword.GIVEN, r"100 people have signed up through the client by the fourth season")
def _the_client_is_full(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    # The client in force is the one of the newest record, and an identifier starts with its time.
    # Celia's clock therefore reaches the fourth season before she replaces the client.
    world.office.clock.advance(_SEASON)
    assert _places_after(world, newcomers=20).count == 100
    # Google keeps the count, so the scripted storage refuses the next account through the client.
    world.invite("Mía", Role.ANNOTATOR)
    world.share_with("Mía")
    console = world.computer("Mía").console
    console.refused.add(CLIENT.client_id)
    console.reach[StorageKind.GOOGLE_DRIVE] = _UNANSWERED


@ACCESS.step(Keyword.WHEN, r"Mía Carrasco, a new volunteer, pastes the join code and signs in")
def _google_refuses_mia(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    _sign_in_refused(world, "Mía")


@ACCESS.step(Keyword.THEN, r"Google refuses her")
def _mia_was_refused(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    assert isinstance(world.refused["Mía"], SignInRefusedError)
    assert_nothing_recorded(world.computer("Mía"))


@ACCESS.step(Keyword.THEN, r"PACHA tells her that the organisation's client is full, .*")
def _mia_learns_the_client_is_full(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    laptop = world.computer("Mía")
    reach = laptop.service.get_access_reach(StorageKind.GOOGLE_DRIVE)
    # The window words the two sentences of the step from this mark.
    assert (reach.client_may_be_full, reach.blocked_by_administrator) == (True, False)
    assert_nothing_recorded(laptop)


@ACCESS.step(Keyword.THEN, r"PACHA alerts the coordinators at once")
def _the_coordinators_are_alerted(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    # Google took the client's last place before Mía came, so Celia's first screen already tells
    # her. Mía's computer reaches no folder of the organisation and sends nothing.
    places = _places_after(world, newcomers=0)
    assert (places.count, places.warning) == (100, ItemWarning.CLIENT_FULL)


@ACCESS.step(Keyword.WHEN, r"Celia replaces the client and sends Mía the new join code")
def _celia_replaces_the_client(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    celia, old_code = world.people[CELIA], world.join_code
    world.office.service.replace_storage_client(celia, NEW_CLIENT)
    world.join_code = world.office.service.get_join_code(celia)
    assert world.join_code != old_code


@ACCESS.step(Keyword.WHEN, r"Mía pastes the new join code and signs in")
def _mia_uses_the_new_code(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    laptop = world.computer("Mía")
    # The new code names the new client, through which Google admits her account.
    client = read_join_code(world.join_code).client_id
    laptop.console.accounts[client] = INVITEES["Mía"].account
    account = laptop.service.get_storage_account(StorageKind.GOOGLE_DRIVE, NEW_CLIENT)
    world.found["Mía"] = laptop.service.list_organisations_found(account, {world.join_code})


@ACCESS.step(Keyword.THEN, r"Google admits her, and her sign-up goes on")
def _mia_is_admitted(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    assert_form_opens(world, "Mía")
