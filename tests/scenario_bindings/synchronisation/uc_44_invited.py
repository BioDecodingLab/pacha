"""The steps of UC-44 main and V7: an invited sign-up, and the warning of a disk without its lock.

Each handler acts on the world of uc_44_world.py. A sentence of the screen is read from the
value that the operation returns, since the window words each value, as the disk's lock that
``get_disk_lock_advice`` names. A step whose claim no merged code makes reports pending and names
what it waits for, so that no scenario passes on a claim that nobody checked (D-1114).
"""

import datetime as dt
import re
from typing import Final

from pacha.shared_kernel.dtos import OrganisationFound
from pacha.shared_kernel.enumerations import (
    ClientAudience,
    DiskLockAdvice,
    FolderKind,
    KeyState,
    Role,
)
from pacha.synchronisation.domain import folder_name_of
from pacha.synchronisation.records import PERSON, PersonBody, read_body
from pacha.synchronisation.store import MembershipRows
from tests.acceptance.steps.scenario import Keyword
from tests.scenario_bindings.synchronisation.uc_44_restricted import (
    check_own_lock,
    copy_restricted_folders,
    open_a_field_to_experts,
)
from tests.scenario_bindings.synchronisation.uc_44_world import (
    CELIA,
    INVITEES,
    ORGANISATION,
    SignUpWorld,
    Steps,
    wait,
)
from tests.support.founding import CLIENT
from tests.support.people import person_row

INVITED: Final = Steps(frozenset({"main", "V7"}))
"""The handlers of UC-44 main and V7."""

_LOCKS: Final = {"Cifrado de dispositivo": DiskLockAdvice.DEVICE_ENCRYPTION}
"""The lock that each step names by its Windows name, as the system offers it."""
_ROLES: Final = {"annotator": Role.ANNOTATOR, "expert": Role.EXPERT}
"""The role that each step names."""

# What each pending step waits for. The board's tasks build each part; the scenario names it.
_SWITCH: Final = "English screen texts and their switch, which no task on the board builds (D-775)"
_SCREEN: Final = (
    "a step that reads the window, since no operation of the core carries this text; the"
    " component test of the sign-up screens proves it"
)
_GOOGLE: Final = (
    "Google's consent screen, which no fake plays; a check needs a Google test account"
    " (choice 6 of the test strategy)"
)
_ACCESS: Final = (
    "a step that opens a restricted field to experts and specialists: the store holds the third"
    " folder only from then on, and no step of the main flow opens one"
)


# The main flow ------------------------------------------------------------------------------


@INVITED.step(
    Keyword.GIVEN,
    r'Celia Ibarra, a coordinator of "(.+)", recorded Adrián Cuevas as an annotator and sent him'
    r" the join code",
)
def _celia_recorded_adrian(world: SignUpWorld, found: re.Match[str]) -> None:
    assert found[1] == ORGANISATION
    world.invite("Adrián", Role.ANNOTATOR)
    assert world.join_code, "the founding gave the code that Celia sends"


@INVITED.step(
    Keyword.GIVEN,
    r'Celia shared the organisation\'s shared folder, inside "(.+)", with Adrián\'s Google account',
)
def _celia_shared_the_folder(world: SignUpWorld, found: re.Match[str]) -> None:
    assert found[1] == folder_name_of(ORGANISATION)
    world.share_with("Adrián")


@INVITED.step(Keyword.GIVEN, r"the organisation's client is not verified by Google")
def _the_client_is_not_verified(world: SignUpWorld, found: re.Match[str]) -> None:
    del world, found
    # Google keeps whether it verified a client, and PACHA holds no such state. Google verifies
    # only an External client, and the scene's client is one (D-772).
    assert CLIENT.audience is ClientAudience.EXTERNAL


@INVITED.step(Keyword.GIVEN, r'Adrián\'s Windows laptop runs in Spanish and has "(.+)" on')
def _adrians_laptop(world: SignUpWorld, found: re.Match[str]) -> None:
    world.open_laptop("Adrián", locale="es_ES", locked=True, offered=_LOCKS[found[1]])


@INVITED.step(Keyword.WHEN, r"Adrián opens PACHA for the first time")
def _adrian_opens_pacha(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    world.computer("Adrián")


@INVITED.step(Keyword.THEN, r'PACHA starts in Spanish, with the switch "Español \| English" .*')
def _the_language_switch(world: SignUpWorld, found: re.Match[str]) -> None:
    del world
    wait(found, _SWITCH)


@INVITED.step(Keyword.THEN, r"PACHA tells him that the log of record files shows, .*")
@INVITED.step(Keyword.THEN, r"PACHA tells him that every member can read the log, .*")
@INVITED.step(Keyword.THEN, r"PACHA tells him that the other members can read his answers, .*")
def _a_text_of_the_sign_up_screen(world: SignUpWorld, found: re.Match[str]) -> None:
    del world
    wait(found, _SCREEN)


@INVITED.step(Keyword.WHEN, r"Adrián pastes the join code and signs in with his Google account")
def _adrian_signs_in(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    laptop = world.computer("Adrián")
    # The scripted storage signs him in with his account through the code's client.
    account = laptop.console.accounts[CLIENT.client_id]
    world.found["Adrián"] = laptop.service.list_organisations_found(account, {world.join_code})


@INVITED.step(Keyword.THEN, r"Google shows its warning once, since .*")
def _google_warns_once(world: SignUpWorld, found: re.Match[str]) -> None:
    del world
    wait(found, _GOOGLE)


@INVITED.step(
    Keyword.THEN,
    r"PACHA finds the shared folder that Celia shared with him and checks its founding record"
    r" against the fingerprint in his code",
)
def _pacha_checks_the_founding_record(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    expected = OrganisationFound(
        organisation=world.organisation, name=ORGANISATION, shared_by=CELIA
    )
    assert world.found["Adrián"] == [expected]


@INVITED.step(Keyword.THEN, r'PACHA shows "(.+)" and that Celia shared its folder')
def _pacha_shows_the_organisation(world: SignUpWorld, found: re.Match[str]) -> None:
    (organisation,) = world.found["Adrián"]
    assert organisation.name == found[1]
    assert organisation.shared_by == CELIA


@INVITED.step(Keyword.WHEN, r"Adrián confirms the organisation")
def _adrian_confirms(world: SignUpWorld, found: re.Match[str]) -> None:
    del world, found
    # His choice stays in the window, which then asks the core for the form of the next step.


@INVITED.step(Keyword.THEN, r"PACHA fills in his full name, (.+), from Celia's record")
def _pacha_fills_in_the_full_name(world: SignUpWorld, found: re.Match[str]) -> None:
    laptop = world.computer("Adrián")
    prefill = laptop.service.get_sign_up_prefill(INVITEES["Adrián"].account, world.organisation)
    assert prefill.suggested_full_name == found[1]
    assert prefill.recorded_by_coordinator


@INVITED.step(
    Keyword.WHEN,
    r'Adrián keeps his full name, writes the display name "(.+)" and accepts the organisation\'s'
    r" commitment .*",
)
def _adrian_signs_up(world: SignUpWorld, found: re.Match[str]) -> None:
    world.sign_up("Adrián", found[1])
    world.countersign("Adrián")


@INVITED.step(Keyword.THEN, r"PACHA finds his disk locked and shows no warning")
def _no_warning_for_his_disk(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    laptop = world.computer("Adrián")
    assert laptop.service.get_disk_lock_advice(world.key_of("Adrián")) is None


@INVITED.step(
    Keyword.THEN, r"PACHA shows him as an annotator, with his account matched to his record"
)
def _he_is_an_annotator(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    account = INVITEES["Adrián"].account
    laptop = world.computer("Adrián")
    result = laptop.service.get_sign_up_result(account, world.organisation)
    assert result.roles == {Role.ANNOTATOR}
    assert result.account == account
    # His sign-up took the person whom Celia recorded, and made no second one.
    rows = laptop.own.connection.execute('SELECT "id" FROM "person"').fetchall()
    assert str(world.people["Adrián"]) in {row[0] for row in rows}
    assert len(rows) == len(world.people)


@INVITED.step(
    Keyword.THEN,
    r"PACHA shows this computer's key for the organisation created and listed among his devices",
)
def _his_key_is_listed(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    laptop = world.computer("Adrián")
    key = world.key_of("Adrián")
    assert key in laptop.secrets.keys
    (device,) = laptop.service.list_connected_devices(world.people["Adrián"], key)
    assert device.in_use
    assert not device.revoked


@INVITED.step(Keyword.THEN, r"PACHA signs his display name with that key as a record of its own")
def _his_display_name_is_a_record(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    names = {
        read_body(PersonBody, record).display_name
        for record in world.made_on(world.computer("Adrián"))
        if record.type == PERSON and record.key == world.key_of("Adrián")
    }
    assert names == {INVITEES["Adrián"].display_name}


@INVITED.step(Keyword.THEN, r"PACHA copies the shared folder alone")
def _the_shared_folder_alone(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    assert world.holds_the_shared_folder("Adrián")


@INVITED.step(Keyword.THEN, r"Celia's computer, the first coordinator's computer to receive .*")
def _celias_computer_checks_the_writer(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    # The check stamps a key only when the account that wrote it is the contact Celia recorded.
    account = world.office.console.writers[world.key_of("Adrián")]
    assert account == INVITEES["Adrián"].account
    assert len(world.stamps_of("Adrián")) == 1


@INVITED.step(Keyword.THEN, r"Celia's computer stamps his key")
def _celia_stamps_his_key(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    (stamp,) = world.stamps_of("Adrián")
    assert stamp.author == world.people[CELIA]
    assert stamp.key == world.celia_key


@INVITED.step(
    Keyword.THEN,
    r"the other members' computers trust his key by Celia's stamp, not by the storage's record"
    r" of who wrote the file",
)
def _the_others_trust_his_key(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    # His registration alone left the key waiting; the stamp in a file of Celia's key made it
    # trusted (D-954).
    assert world.state_before_stamp["Adrián"] is KeyState.WAITING
    member = world.member_computer()
    assert member.service.get_computer_key_state(world.key_of("Adrián")) is KeyState.COUNTERSIGNED


@INVITED.step(
    Keyword.THEN,
    r"his role stays annotator, and the coordinators' folder and the third folder stay closed to"
    r" him",
)
def _his_role_stays(world: SignUpWorld, found: re.Match[str]) -> None:
    with world.office.own.transaction() as connection:
        roles = MembershipRows(connection).roles_in_force(
            world.people["Adrián"], world.office.clock.now()
        )
    assert roles == {Role.ANNOTATOR}
    wait(found, _ACCESS)


# V7: a disk without its lock -----------------------------------------------------------------


@INVITED.step(Keyword.GIVEN, r"Celia, a coordinator, recorded (Noa) Prieto as an (annotator)")
@INVITED.step(Keyword.GIVEN, r"Celia recorded (Ainhoa) Lerma as an (expert)")
def _celia_recorded_her(world: SignUpWorld, found: re.Match[str]) -> None:
    world.invite(found[1], _ROLES[found[2]])
    # Recording a person shares the shared folder with her account (UC-36 main-create.2), and
    # the scripted storage plays that share.
    world.share_with(found[1])


@INVITED.step(Keyword.GIVEN, r"the organisation has opened one restricted field to .*")
def _a_restricted_field(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    open_a_field_to_experts(world)


@INVITED.step(Keyword.GIVEN, r'(Noa|Ainhoa)\'s Windows laptop (?:at home )?has "(.+)" off')
def _her_disk_is_not_locked(world: SignUpWorld, found: re.Match[str]) -> None:
    world.open_laptop(found[1], locale="es_ES", locked=False, offered=_LOCKS[found[2]])


@INVITED.step(Keyword.WHEN, r"(Noa|Ainhoa) signs up and PACHA checks the disk of her laptop")
def _she_signs_up(world: SignUpWorld, found: re.Match[str]) -> None:
    world.sign_up(found[1], INVITEES[found[1]].display_name)
    # Noa is an annotator, whose role opens no restricted folder; Ainhoa's opens the third one.
    copy_restricted_folders(world, world.computer(found[1]))


@INVITED.step(
    Keyword.THEN,
    r"PACHA warns her that this computer's disk is not locked and says how to turn the lock on",
)
@INVITED.step(Keyword.THEN, r"PACHA warns her again")
def _pacha_warns_her(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    laptop = world.computer(world.signing)
    advice = laptop.service.get_disk_lock_advice(world.key_of(world.signing))
    # The window words the steps of the lock that the advice names.
    assert advice is laptop.disk_lock.offered


@INVITED.step(
    Keyword.THEN,
    r"PACHA saves her record as an (annotator|expert),? (?:creates and registers her key, )?and"
    r" copies the shared folder.*",
)
def _her_record_and_key(world: SignUpWorld, found: re.Match[str]) -> None:
    name = world.signing
    laptop = world.computer(name)
    result = laptop.service.get_sign_up_result(INVITEES[name].account, world.organisation)
    assert result.roles == {_ROLES[found[1]]}
    assert result.computer_key in laptop.secrets.keys
    with laptop.own.transaction() as connection:
        assert result.computer_key in MembershipRows(connection).keys_of(world.people[name])
    assert world.holds_the_shared_folder(name)
    if "third folder" in found[0]:
        check_own_lock(laptop, FolderKind.THIRD_FOLDER)


@INVITED.step(Keyword.WHEN, r"PACHA starts the next morning")
def _the_next_morning(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    world.computer(world.signing).clock.advance(dt.timedelta(hours=16))


@INVITED.step(Keyword.WHEN, r'Noa turns "(.+)" on and PACHA starts again')
def _she_locks_the_disk(world: SignUpWorld, found: re.Match[str]) -> None:
    laptop = world.computer("Noa")
    assert laptop.disk_lock.offered is _LOCKS[found[1]]
    world.open_laptop("Noa", locale="es_ES", locked=True, offered=_LOCKS[found[1]])


@INVITED.step(Keyword.THEN, r"PACHA shows no warning")
def _no_warning(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    laptop = world.computer(world.signing)
    assert laptop.service.get_disk_lock_advice(world.key_of(world.signing)) is None


@INVITED.step(Keyword.THEN, r"her record, her role and her key stay as they were")
def _nothing_changed(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    name = world.signing
    laptop = world.computer(name)
    result = laptop.service.get_sign_up_result(INVITEES[name].account, world.organisation)
    assert result == world.results[name]
    assert person_row(laptop, world.people[name]) == world.rows[name]


@INVITED.step(Keyword.THEN, r"PACHA keeps the copy of the third folder under its own lock, .*")
def _the_third_folder_under_its_own_lock(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    check_own_lock(world.computer(world.signing), FolderKind.THIRD_FOLDER)
