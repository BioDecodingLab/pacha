"""The steps of UC-44 V4, V5 and V6: a second computer of a member, and a second organisation.

Each handler acts on the world of uc_44_world.py. Nuria adds a laptop in V4, and Óscar, a
coordinator whom Celia recorded, stamps its key. In V5 and V6, Iván founds «Red Bosque Seco» over
the same cloud store, and a member's computer runs a core for each organisation beside the other.
A step whose claim no merged code makes reports pending and names what it waits for (D-1114).
"""

import datetime as dt
import re
from typing import Final

from pacha.shared_kernel.dtos import OrganisationFound
from pacha.shared_kernel.enumerations import DiskLockAdvice, DiskLockState, KeyState, Role
from pacha.synchronisation.records import (
    COMPUTER_KEY_REGISTRATION,
    ComputerKeyRegistrationBody,
    read_body,
)
from pacha.synchronisation.store import MembershipRows
from tests.acceptance.steps.scenario import Keyword
from tests.scenario_bindings.synchronisation.uc_44_world import (
    CELIA,
    FIRST_EXCHANGE,
    INVITEES,
    IVAN,
    ORGANISATION,
    OTHER_ORGANISATION,
    RESTRICTED_FIELD,
    THIRD_FOLDER,
    WRITER,
    SignUpWorld,
    Steps,
    wait,
)
from tests.support.founding import CLIENT, SHARED
from tests.support.people import key_of, organisation_of, person_row

JOIN: Final = Steps(frozenset({"V4", "V5", "V6"}))
"""The handlers of UC-44 V4, V5 and V6."""

_SWITCH: Final = (
    "task SH-ORGS (#545), which runs a core for each organisation of a computer, and task W-SWITCH"
    " (#546), the switch that names the organisation she works in"
)
_NETWORK_DRIVE: Final = (
    "register_computer_key on a network drive, which finds nobody while no record keeps a"
    " person's PACHA user name (D-1003); no task on the board builds it yet"
)
_KEY_NOTICE: Final = (
    "task S-KEY-NOTICE (#863), which makes a coordinator's computer tell its coordinator of a new"
    " key that waits, before any stamp"
)
_OTHER_ROLE: Final = Role.EXPERT
"""The role that Iván gives a member of «Red Bosque Seco», unlike her annotator role in «Fundación
Monte Sol»."""


def _organisations_found(world: SignUpWorld, name: str, *codes: str) -> list[OrganisationFound]:
    """List the organisations that a person's computer opens for the join codes she pastes."""
    laptop = world.computer(name)
    # The scripted storage signs her in with her account through the codes' client.
    account = laptop.console.accounts[CLIENT.client_id]
    return laptop.service.list_organisations_found(account, set(codes))


def _monte_sol(world: SignUpWorld) -> OrganisationFound:
    return OrganisationFound(organisation=world.organisation, name=ORGANISATION, shared_by=CELIA)


def _red_bosque_seco(world: SignUpWorld) -> OrganisationFound:
    other = world.other()
    return OrganisationFound(
        organisation=organisation_of(other.office), name=OTHER_ORGANISATION, shared_by=IVAN
    )


# V4: a member adds a computer ---------------------------------------------------------------


@JOIN.step(
    Keyword.GIVEN,
    r'Nuria Bosch, an expert of "(.+)", already has a record and a computer with its own key',
)
def _nuria_has_a_computer(world: SignUpWorld, found: re.Match[str]) -> None:
    assert found[1] == ORGANISATION
    # A later step names Óscar's computer as a coordinator's that receives her registration, so
    # Celia recorded him as a coordinator, and his key counts, before Nuria adds her laptop.
    for name, role in (("Óscar", Role.COORDINATOR), ("Nuria", Role.EXPERT)):
        world.invite(name, role)
        world.share_with(name)
        world.copy_records(name)
        world.sign_up(name, INVITEES[name].display_name)
        world.countersign(name)
    # Óscar's computer stamps with his key, which it must trust first (P1 of
    # countersign_key_registration), so Celia's stamp of his key reaches it.
    world.land_stamp_on_own_computer("Óscar")


@JOIN.step(Keyword.GIVEN, r"the organisation has opened one restricted field to .*")
def _a_restricted_field(world: SignUpWorld, found: re.Match[str]) -> None:
    del world
    wait(found, RESTRICTED_FIELD)


@JOIN.step(Keyword.GIVEN, r"Nuria's new laptop is a Mac with FileVault on")
def _nurias_new_laptop(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    laptop = world.new_laptop("Nuria")
    laptop.disk_lock.lock = DiskLockState.LOCKED
    laptop.disk_lock.offered = DiskLockAdvice.FILE_VAULT


@JOIN.step(
    Keyword.WHEN,
    r"Nuria opens PACHA on the new laptop, pastes the organisation's join code again and signs"
    r" in with her Google account",
)
def _nuria_signs_in_on_the_new_laptop(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    laptop = world.new_laptop("Nuria")
    account = laptop.console.accounts[CLIENT.client_id]
    world.found["Nuria"] = laptop.service.list_organisations_found(account, {world.join_code})
    world.copy_records("Nuria", laptop=laptop)
    # She already has a record, so PACHA registers the laptop's key instead of a sign-up, and
    # Óscar's computer is the first coordinator's computer to receive it (UC-44 V4.1).
    laptop.service.register_computer_key(account, world.organisation, None)
    world.countersign("Nuria", by="Óscar", laptop=laptop)


@JOIN.step(
    Keyword.THEN,
    r"PACHA checks the organisation's founding record against her code and recognises her account",
)
def _her_account_is_recognised(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    assert world.found["Nuria"] == [_monte_sol(world)]
    (registration,) = world.new_laptop("Nuria").outbox.records_for(SHARED)
    # PACHA found the record that Celia made for her account, and registers the key under it.
    assert read_body(ComputerKeyRegistrationBody, registration).person == world.people["Nuria"]


@JOIN.step(Keyword.THEN, r"PACHA finds the laptop's disk locked and shows no warning")
def _no_warning_for_the_laptop(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    laptop = world.new_laptop("Nuria")
    assert laptop.service.get_disk_lock_advice(world.key_of("Nuria", laptop=laptop)) is None


@JOIN.step(
    Keyword.THEN,
    r"PACHA creates this laptop's signing key for the organisation, registers it under her"
    r" record beside her other computer and lists it among her connected devices",
)
def _the_new_key_is_listed(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    laptop = world.new_laptop("Nuria")
    first, new = world.key_of("Nuria"), world.key_of("Nuria", laptop=laptop)
    result = laptop.service.get_sign_up_result(INVITEES["Nuria"].account, world.organisation)
    assert result.computer_key == new
    assert new in laptop.secrets.keys
    with laptop.own.transaction() as connection:
        assert set(MembershipRows(connection).keys_of(world.people["Nuria"])) == {first, new}
    devices = laptop.service.list_connected_devices(world.people["Nuria"], new)
    assert len(devices) == len({first, new})
    assert [device.in_use for device in devices].count(True) == 1
    assert not any(device.revoked for device in devices)


@JOIN.step(Keyword.THEN, r"PACHA tells the coordinators that Nuria added a computer")
def _the_coordinators_are_told(world: SignUpWorld, found: re.Match[str]) -> None:
    del world
    # The shell lists ComputerAdded only once a stamp makes the registration count, and this
    # step comes before Óscar's computer stamps the key (UC-44 V4.1).
    wait(found, _KEY_NOTICE)


@JOIN.step(
    Keyword.THEN,
    r"PACHA copies the third folder, which holds the restricted field's values, to the laptop and"
    r" keeps it under its own lock",
)
def _the_third_folder_on_the_laptop(world: SignUpWorld, found: re.Match[str]) -> None:
    del world
    wait(found, THIRD_FOLDER)


@JOIN.step(
    Keyword.THEN,
    r"the computer of Óscar Font, a coordinator, is the first to receive the registration, checks"
    r" that Nuria's Google account wrote it, and stamps the new key",
)
def _oscar_stamps_the_key(world: SignUpWorld, found: re.Match[str]) -> None:
    laptop = world.new_laptop("Nuria")
    (stamp,) = world.stamps_of("Nuria", by="Óscar", laptop=laptop)
    assert stamp.author == world.people["Óscar"]
    assert stamp.key == world.key_of("Óscar")
    # Óscar's computer stamps only with a key that it trusts, his own, which Celia stamped (P1 of
    # countersign_key_registration).
    oscar = world.computer("Óscar")
    assert oscar.service.get_computer_key_state(stamp.key) is KeyState.COUNTERSIGNED
    wait(found, WRITER)


@JOIN.step(Keyword.THEN, r"the other computers trust the new key by that stamp")
def _the_others_trust_the_key(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    laptop = world.new_laptop("Nuria")
    new = world.key_of("Nuria", laptop=laptop)
    # Celia's computer never stamped the key, so Óscar's stamp made it trusted (D-954).
    assert not world.stamps_of("Nuria", laptop=laptop)
    assert world.state_before_stamp["Nuria"] is KeyState.WAITING
    assert world.member_computer().service.get_computer_key_state(new) is KeyState.COUNTERSIGNED


@JOIN.step(Keyword.THEN, r"her record, her role and her other computer's key stay as they are")
def _nothing_else_changed(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    account = INVITEES["Nuria"].account
    laptop = world.new_laptop("Nuria")
    result = laptop.service.get_sign_up_result(account, world.organisation)
    before = world.results["Nuria"]
    assert (result.organisation, result.roles) == (before.organisation, before.roles)
    member = world.member_computer()
    assert member.service.get_computer_key_state(before.computer_key) is KeyState.COUNTERSIGNED
    assert before.computer_key in world.computer("Nuria").secrets.keys


@JOIN.step(Keyword.THEN, r"PACHA does not ask her again for her names or the commitment")
def _no_second_sign_up(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    made = world.new_laptop("Nuria").outbox.records_for(SHARED)
    # A sign-up writes a Person record with her names; the laptop wrote its key's registration
    # alone, so she gave no names and accepted no commitment there.
    assert [record.type for record in made] == [COMPUTER_KEY_REGISTRATION]


@JOIN.step(Keyword.THEN, r"her review batch arrives at the first synchronisation")
def _her_batch_arrives(world: SignUpWorld, found: re.Match[str]) -> None:
    del world
    wait(found, FIRST_EXCHANGE)


@JOIN.step(Keyword.WHEN, r'Lidia Olmos, a member of "(.+)" on its network drive, adds .*')
@JOIN.step(Keyword.THEN, r"the computer of Rut Campos, the coordinator, stamps the new key, .*")
def _a_laptop_on_a_network_drive(world: SignUpWorld, found: re.Match[str]) -> None:
    del world
    wait(found, _NETWORK_DRIVE)


# V5: the folders of two organisations -------------------------------------------------------


@JOIN.step(Keyword.GIVEN, r'"(.+)" and "(.+)" each shared their folder with Adrián C\.')
def _two_organisations_invite_adrian(world: SignUpWorld, found: re.Match[str]) -> None:
    assert (found[1], found[2]) == (ORGANISATION, OTHER_ORGANISATION)
    world.invite("Adrián", Role.ANNOTATOR)
    world.invite_to_other("Adrián", _OTHER_ROLE)
    # The next step says that Celia shared the folder of «Fundación Monte Sol», and shares it.


@JOIN.step(Keyword.GIVEN, r'Celia shared the folder of "(.+)"')
def _celia_shared_her_folder(world: SignUpWorld, found: re.Match[str]) -> None:
    assert found[1] == ORGANISATION
    world.share_with("Adrián")


@JOIN.step(Keyword.WHEN, r"Adrián pastes the join code of each organisation and signs in")
def _adrian_pastes_two_codes(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    world.found["Adrián"] = _organisations_found(
        world, "Adrián", world.join_code, world.other().join_code
    )


@JOIN.step(Keyword.THEN, r"PACHA opens only the folders whose founding records match the two codes")
def _each_code_opens_its_folder(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    both = {_monte_sol(world), _red_bosque_seco(world)}
    assert set(world.found["Adrián"]) == both
    assert len(world.found["Adrián"]) == len(both)
    # Both folders are shared with him, yet each code opens its own folder alone (UC-44 V5.1).
    assert _organisations_found(world, "Adrián", world.join_code) == [_monte_sol(world)]
    assert _organisations_found(world, "Adrián", world.other().join_code) == [
        _red_bosque_seco(world)
    ]


@JOIN.step(
    Keyword.THEN, r'PACHA shows each organisation and who shared its folder, Celia for "(.+)"'
)
def _each_sharer_shows(world: SignUpWorld, found: re.Match[str]) -> None:
    sharers = {organisation.name: organisation.shared_by for organisation in world.found["Adrián"]}
    assert sharers == {found[1]: CELIA, OTHER_ORGANISATION: IVAN}


@JOIN.step(
    Keyword.WHEN,
    r"Adrián confirms both, gives his names in each and accepts each organisation's commitment,"
    r" whose text that organisation wrote",
)
def _adrian_joins_both(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    world.copy_records("Adrián")
    world.sign_up("Adrián", INVITEES["Adrián"].display_name)
    world.join_other("Adrián", "Adrián")


@JOIN.step(
    Keyword.THEN,
    r"PACHA keeps each organisation apart on his computer, with its own data, its own"
    r" synchronisation, and his role and his display name there",
)
def _each_organisation_apart(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    other = world.other()
    sides = (
        (world.computer("Adrián"), world.organisation, world.people, Role.ANNOTATOR, "Adrián C."),
        (other.cores["Adrián"], organisation_of(other.office), other.people, _OTHER_ROLE, "Adrián"),
    )
    account = INVITEES["Adrián"].account
    for core, organisation, people, role, display_name in sides:
        # Each core's file holds its own organisation and its own people alone.
        assert organisation_of(core) == organisation
        held = core.own.connection.execute('SELECT "id" FROM "person"').fetchall()
        assert {row[0] for row in held} <= {str(person) for person in people.values()}
        # Each core sends its own records: every record that waits is his, under his identifier
        # in that organisation.
        assert {r.author for r in core.outbox.records_for(SHARED)} == {people["Adrián"]}
        assert core.service.get_sign_up_result(account, organisation).roles == {role}
        row = person_row(core, people["Adrián"])
        assert row is not None
        assert row["display_name"] == display_name


@JOIN.step(
    Keyword.THEN,
    r"each organisation has a key of this computer made for that organisation alone, so that no"
    r" key links the two",
)
def _a_key_for_each_organisation(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    other, laptop = world.other(), world.computer("Adrián")
    core = other.cores["Adrián"]
    first = world.key_of("Adrián")
    second = key_of(core, other.people["Adrián"]).computer_key
    assert first != second
    assert {first, second} <= set(laptop.secrets.keys)
    # Each organisation's rows and records know its own key of this computer alone.
    for side, key, foreign in ((laptop, first, second), (core, second, first)):
        with side.own.transaction() as connection:
            rows = MembershipRows(connection)
            assert foreign not in {held for _, held in rows.people_with_keys()}
        assert {r.key for r in side.outbox.records_for(SHARED)} == {key}


@JOIN.step(Keyword.THEN, r"a switch at the top names the organisation he works in")
def _the_switch(world: SignUpWorld, found: re.Match[str]) -> None:
    del world
    wait(found, _SWITCH)


# V6: a later invitation ---------------------------------------------------------------------


@JOIN.step(Keyword.GIVEN, r'Alba Ferrer, an annotator, signed up with "(.+)" a month ago')
def _alba_signed_up(world: SignUpWorld, found: re.Match[str]) -> None:
    assert found[1] == ORGANISATION
    world.invite("Alba", Role.ANNOTATOR)
    world.share_with("Alba")
    world.copy_records("Alba")
    world.sign_up("Alba", INVITEES["Alba"].display_name)
    world.computer("Alba").clock.advance(dt.timedelta(days=30))


@JOIN.step(Keyword.GIVEN, r'"(.+)" has shared its folder with her')
def _another_organisation_shares(world: SignUpWorld, found: re.Match[str]) -> None:
    assert found[1] == OTHER_ORGANISATION
    world.invite_to_other(world.signing, _OTHER_ROLE)


@JOIN.step(Keyword.WHEN, r"PACHA starts next")
def _pacha_starts(world: SignUpWorld, found: re.Match[str]) -> None:
    del world, found
    # A start changes nothing in her computer's files: the window asks the core for the folders
    # it may offer, which the next step reads (UC-44 V6.1).


@JOIN.step(
    Keyword.THEN,
    r'PACHA finds the new folder, checks its founding record and asks whether she joins "(.+)"',
)
def _pacha_offers_the_new_folder(world: SignUpWorld, found: re.Match[str]) -> None:
    name = world.signing
    offered = world.computer(name).service.list_organisations_offered(world.people[name])
    # The folder of her own organisation is shared with her too, and the offer leaves it out
    # (D-776).
    assert offered == [_red_bosque_seco(world)]
    assert offered[0].name == found[1]


@JOIN.step(
    Keyword.WHEN,
    r'Alba pastes the join code of "(.+)", gives her display name there and accepts its'
    r" commitment, whose text that organisation wrote",
)
def _alba_joins_the_other(world: SignUpWorld, found: re.Match[str]) -> None:
    assert found[1] == OTHER_ORGANISATION
    world.found["Alba"] = _organisations_found(world, "Alba", world.other().join_code)
    assert world.found["Alba"] == [_red_bosque_seco(world)], "the code opens Iván's folder"
    world.join_other("Alba", "Alba")


@JOIN.step(Keyword.THEN, r'"(.+)" appears in her switch, apart from "(.+)"')
def _the_switch_lists_both(world: SignUpWorld, found: re.Match[str]) -> None:
    assert (found[1], found[2]) == (OTHER_ORGANISATION, ORGANISATION)
    other, account = world.other(), INVITEES["Alba"].account
    joined = other.cores["Alba"].service.get_sign_up_result(account, organisation_of(other.office))
    assert joined.roles == {_OTHER_ROLE}
    # Her first organisation keeps her result as her sign-up left it.
    first = world.computer("Alba").service.get_sign_up_result(account, world.organisation)
    assert first == world.results["Alba"]
    wait(found, _SWITCH)
