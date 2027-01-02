"""The steps of UC-44 E2, E3 and E15: sign-ups that wait for a role, and key registrations refused.

E2 and the first half of E15 run in Celia's organisation on Google Drive. E3 and the second half
of E15 run in Rut's organisation on a network drive without accounts, where PACHA keeps a user
name and a password of its own (D-812). A command that a coordinator's computer runs in answer to
an act, such as ``countersign_key_registration``, sits on the When step of that act, since a Then
step only reads (D-1047). A step whose claim no merged code makes reports pending and names what
it waits for (D-1114).
"""

import datetime as dt
import json
import re
from collections.abc import Mapping, Sequence
from typing import Final

from pacha.shared_kernel.dtos import (
    DriveCredentials,
    OrganisationFound,
    PersonChanges,
    PersonData,
    SharedFolder,
    SignUpRequest,
)
from pacha.shared_kernel.enumerations import (
    DiskLockAdvice,
    DiskLockState,
    FolderKind,
    InterfaceLanguage,
    KeyState,
    NoticeKind,
    Role,
    StorageKind,
)
from pacha.shared_kernel.identifiers import ComputerKeyId, OrganisationId, PersonId
from pacha.shared_kernel.record_files import (
    FORMAT_VERSION,
    Ed25519Signer,
    FirstLine,
    write_record_file,
)
from pacha.shared_kernel.records import Record, encode_record, make_record
from pacha.synchronisation.adapters.named_folder_store import NamedFolderStore
from pacha.synchronisation.arrival_check import FORMAT_READERS
from pacha.synchronisation.domain import (
    COORDINATORS_FOLDER,
    PEOPLE_FOLDER,
    SHARED_FOLDER,
    ComputerKey,
    folder_name_of,
    folders_of,
)
from pacha.synchronisation.exchange_sources import ORGANISATION_FOLDERS, FolderList, NoExtraKeys
from pacha.synchronisation.exchange_store import ExchangeStore, FileState
from pacha.synchronisation.file_parts import fingerprint_of_file, with_stamps
from pacha.synchronisation.folder_paths import WholeFolder
from pacha.synchronisation.incoming import ActJudgement, Incoming
from pacha.synchronisation.key_check import WRONG_WRITER
from pacha.synchronisation.key_trust import TrustedKeys
from pacha.synchronisation.records import (
    COUNTERSIGNATURE,
    FOUNDING_RECORD,
    REGISTRATION_REJECTION,
    VERSION,
    CountersignatureBody,
    RecordMaker,
    RegistrationRejectionBody,
    read_body,
)
from pacha.synchronisation.stamps import encode_stamp
from pacha.synchronisation.store import MembershipRows
from tests.acceptance.steps.scenario import Keyword
from tests.scenario_bindings.synchronisation.uc_44_checks import check_access
from tests.scenario_bindings.synchronisation.uc_44_new_keys import check_new_keys, land_on
from tests.scenario_bindings.synchronisation.uc_44_world import (
    CELIA,
    COMMITMENT,
    DRIVE_ORGANISATION,
    DRIVE_ROOT,
    INVITEES,
    ORGANISATION,
    ROOT,
    RUT,
    SignUpWorld,
    Steps,
    wait,
)
from tests.support.exchange_world import FakeStampChecker
from tests.support.folder_access import account
from tests.support.founding import FoundingWorld
from tests.support.key_registrations import keep_arrived_in_file, keep_waiting_records
from tests.support.mounted_store import MountedStore
from tests.support.network_drive import PASSWORD, record_path
from tests.support.people import (
    grant_of,
    key_of,
    no_changes,
    organisation_of,
)
from tests.support.plain_copies import contents_in_the_clear
from tests.support.synchronisation import FakeNotary

REFUSALS: Final = Steps(frozenset({"E2", "E3", "E15"}))
"""The handlers of UC-44 E2, E3 and E15."""

_LIDIA: Final = "Lidia Olmos"
"""The annotator whom Rut records, and who signs up on the office's computer."""
_LIDIA_CONTACT: Final = "lidia.olmos@example.org"
_BRUNO: Final = "Bruno Paz"
"""The annotator who signed up in Lidia's name before she arrived."""
_OFFICE: Final = "the office's computer"
"""The office's Windows computer, where Lidia opens PACHA under her own login."""
_LIDIA_LOGIN: Final = DriveCredentials(user_name="lolmos", password=f"{PASSWORD}-lidia")
"""Lidia's PACHA login, whose password differs from Rut's, so a leak names its owner."""
_BRUNOS_PASSWORD: Final = f"{PASSWORD}-bruno"
_ANSWER: Final = "Answer"
"""The type of Annotation's answer record, which Hugo signs with his key."""
_REPLY_BODIES: Final[Mapping[str, type[CountersignatureBody | RegistrationRejectionBody]]] = {
    COUNTERSIGNATURE: CountersignatureBody,
    REGISTRATION_REJECTION: RegistrationRejectionBody,
}
"""The body of each reply that a coordinator's computer gives a key registration (UC-10 E15)."""
_SHARED_FOLDER: Final = SharedFolder(folder=f"{ROOT}/{SHARED_FOLDER}", shared_by=CELIA)
"""The organisation's shared folder as the store names it, which every computer reads."""
_NOTARIES: Final = ("Notaría Uno", "Notaría Dos")
"""The two invented notaries that stamp each file of the forged key (D-371)."""

# What each pending step waits for. The board's tasks build each part; the scenario names it.
_DRIVE_KEY: Final = (
    "task S-NET-KEYS (issue #1154), the answer to a later key on a network drive, which only the"
    " proof of the person's PACHA password gives (D-1003)"
)


# E2: a person nobody recorded ----------------------------------------------------------------


@REFUSALS.step(
    Keyword.GIVEN,
    r'Óscar Font, a coordinator, shared the shared folder, inside "(.+)", with Teo directly in'
    r" Google Drive",
)
def _oscar_shared_the_folder(world: SignUpWorld, found: re.Match[str]) -> None:
    assert found[1] == folder_name_of(ORGANISATION)
    world.invite("Óscar", Role.COORDINATOR)
    shared_by_oscar = SharedFolder(
        folder=_SHARED_FOLDER.folder, shared_by=INVITEES["Óscar"].full_name
    )
    world.share_with("Teo", shared_by_oscar)


@REFUSALS.step(
    Keyword.GIVEN,
    r'PACHA has turned off "editors can share" there, so only a coordinator can share it',
)
def _editors_cannot_share(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    # The store lists the setting on, and the access check of Celia's exchange turns it off (D-933).
    world.office.console.editors_can_share.add(_SHARED_FOLDER.folder)
    check_access(world)
    assert _SHARED_FOLDER.folder not in world.office.console.editors_can_share


@REFUSALS.step(Keyword.GIVEN, r"no coordinator recorded Teo")
def _nobody_recorded_teo(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    with world.office.own.transaction() as connection:
        assert MembershipRows(connection).person_by_contact(str(INVITEES["Teo"].account)) is None


@REFUSALS.step(Keyword.GIVEN, r"Celia, a coordinator, sent Teo the join code at his request")
def _celia_sent_the_code(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    assert world.join_code, "the founding gave the code that Celia sends"


@REFUSALS.step(Keyword.WHEN, r"Teo pastes the join code and signs in")
def _teo_signs_in(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    # His laptop opens at its first use, with the disk lock that the scene finds on (E2.3).
    laptop = world.open_laptop(
        "Teo", locale="es_ES", locked=True, offered=DiskLockAdvice.DEVICE_ENCRYPTION
    )
    world.found["Teo"] = laptop.service.list_organisations_found(
        INVITEES["Teo"].account, {world.join_code}
    )
    assert [each.name for each in world.found["Teo"]] == [ORGANISATION]


@REFUSALS.step(Keyword.THEN, r"PACHA tells him that he is a member awaiting a role")
def _teo_awaits_a_role(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    laptop = world.computer("Teo")
    prefill = laptop.service.get_sign_up_prefill(INVITEES["Teo"].account, world.organisation)
    # No coordinator recorded him, so the form fills in no name and he awaits a role (D-774).
    assert not prefill.recorded_by_coordinator
    assert prefill.suggested_full_name is None


@REFUSALS.step(
    Keyword.WHEN,
    r'Teo writes his full name, (.+), and the display name "(.+)", and accepts the'
    r" organisation's commitment",
)
def _teo_signs_up(world: SignUpWorld, found: re.Match[str]) -> None:
    world.sign_up("Teo", found[2], full_name=found[1])
    # Celia's computer receives his sign-up, countersigns his key and runs the access check of
    # its exchange (UC-44 E2.3, UC-10 E10).
    shared, accesses = f"{ROOT}/{SHARED_FOLDER}", world.office.console.accesses
    accesses[shared] = [*accesses.get(shared, []), account(INVITEES["Teo"].account)]
    world.countersign("Teo")
    # This world gives Teo's row before the person files are read, so the access check, whose own
    # tests hold his access, reads the folder without it.
    accesses[shared].pop()
    check_access(world)


@REFUSALS.step(
    Keyword.THEN,
    r"PACHA finds his disk locked, creates this computer's key for the organisation and copies"
    r" the shared folder alone",
)
def _teo_holds_a_key(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    laptop = world.computer("Teo")
    result = laptop.service.get_sign_up_result(INVITEES["Teo"].account, world.organisation)
    assert laptop.service.get_disk_lock_advice(result.computer_key) is None
    assert result.computer_key in laptop.secrets.keys
    assert result.roles == frozenset()
    assert world.holds_the_shared_folder("Teo")


@REFUSALS.step(
    Keyword.THEN,
    r"Celia's computer, the first coordinator's computer to receive his sign-up, writes the Google"
    r" account the folder was shared with into his person file in the coordinators' folder",
)
def _celia_writes_his_contact(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    path = f"{ROOT}/{COORDINATORS_FOLDER}/{PEOPLE_FOLDER}/{world.people['Teo']}.json"
    assert json.loads(world.office.cloud.files[path])["contact"] == INVITEES["Teo"].account


@REFUSALS.step(
    Keyword.THEN,
    r"Celia's computer checks that the same account wrote his key registration, and stamps it",
)
def _celia_stamps_teos_key(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    (stamp,) = world.stamps_of("Teo")
    assert stamp.author == world.people[CELIA]
    assert world.member_computer().service.get_computer_key_state(world.key_of("Teo")) is (
        KeyState.COUNTERSIGNED
    )


@REFUSALS.step(Keyword.THEN, r"PACHA alerts the coordinators at once")
def _the_coordinators_are_alerted(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    assert str(world.people["Teo"]) in _awaiting_now(world)


@REFUSALS.step(
    Keyword.THEN,
    r"the access check keeps Teo in its report until a coordinator gives him a role",
)
def _teo_stays_in_the_report(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    with world.office.own.transaction() as connection:
        roles = MembershipRows(connection).roles_in_force(
            world.people["Teo"], world.office.clock.now()
        )
    assert roles == frozenset()
    assert str(world.people["Teo"]) in _awaiting_now(world)


@REFUSALS.step(Keyword.THEN, r"the coordinators' folder stays closed to him")
def _the_coordinators_folder_stays_closed(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    assert FolderKind.COORDINATORS_FOLDER not in folders_of(world.results["Teo"].roles)


@REFUSALS.step(Keyword.WHEN, r'Celia gives Teo the ML practitioner role in "Personas"')
def _celia_gives_teo_a_role(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    changes = PersonChanges.model_validate(
        {**no_changes(), "roles_to_grant": (grant_of(Role.ML_PRACTITIONER),)}
    )
    world.office.service.update_person(world.people[CELIA], world.people["Teo"], changes)
    # Celia's next exchange, a quarter of an hour later, runs the access check again.
    world.office.clock.advance(dt.timedelta(minutes=15))
    check_access(world)


@REFUSALS.step(Keyword.THEN, r"the access check no longer keeps Teo in its report")
def _teo_leaves_the_report(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    teo = str(world.people["Teo"])
    assert any(teo in (text or "") for text in world.notices.told.values()), "a check named him"
    assert teo not in _awaiting_now(world)


def _awaiting_now(world: SignUpWorld) -> str:
    """Give the text of the notice of members awaiting a role from the check of this instant.

    A check names its notice by its instant, and a check that finds no such member lists none,
    so the text is then empty.

    Args:
        world: The scenario's world.

    Returns:
        The notice's text, which lists each member awaiting a role.
    """
    occasion = world.office.clock.now().isoformat()
    key = (world.people[CELIA], NoticeKind.MEMBER_AWAITING_ROLE, occasion)
    return world.notices.told.get(key) or ""


# E3: a network drive without accounts --------------------------------------------------------


def _open_the_drives_folder(computer: FoundingWorld) -> list[OrganisationFound]:
    """Open the organisation's folder on the drive, as each person does before her form (E3).

    The window hands the folder in its «/» form, as the drive lists it (UC-44 E3.2).
    """
    opened = computer.service.get_organisation_in_folder(f"/{DRIVE_ROOT}")
    return [] if opened is None else [opened]


@REFUSALS.step(
    Keyword.GIVEN,
    r'"(.+)" keeps its folder "(.+)" on a network drive at its office, which has no accounts',
)
def _the_drive_organisation(world: SignUpWorld, found: re.Match[str]) -> None:
    assert (found[1], found[2]) == (DRIVE_ORGANISATION, folder_name_of(DRIVE_ORGANISATION))
    # Rut's computer founds the organisation, whose shared folder now stands on the drive.
    assert f"{DRIVE_ROOT}/{SHARED_FOLDER}" in world.drive_office.cloud.folders


@REFUSALS.step(Keyword.GIVEN, r'Rut Campos, its coordinator, recorded Lidia Olmos in "Personas"')
def _rut_recorded_lidia(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    data = PersonData(
        full_name=_LIDIA,
        contact=_LIDIA_CONTACT,
        roles=frozenset({Role.ANNOTATOR}),
        specialty=frozenset(),
    )
    world.drive_office.service.create_person(world.people[RUT], data)


@REFUSALS.step(
    Keyword.GIVEN,
    r'Bruno Paz, an annotator, had opened the drive\'s folder and signed up as "(.+)", with a'
    r" password he chose and Lidia's full name",
)
def _bruno_signed_up_as_lidia(world: SignUpWorld, found: re.Match[str]) -> None:
    bruno = world.drive_computer(_BRUNO)
    _open_the_drives_folder(bruno)
    login = DriveCredentials(user_name=found[1], password=_BRUNOS_PASSWORD)
    bruno.service.sign_up(None, _drive_request(world, found[1], login))


@REFUSALS.step(
    Keyword.GIVEN, r'Rut saw the sign-up "(.+)" waiting, asked Lidia in person and removed it'
)
def _rut_removed_brunos_sign_up(world: SignUpWorld, found: re.Match[str]) -> None:
    rut = world.drive_office
    _bring_sign_up(world, _BRUNO, world.signed_up_person(_BRUNO))
    with rut.own.transaction() as connection:
        rows = MembershipRows(connection)
        awaiting = rows.awaiting_role({})
        assert len(awaiting) == 1, "Bruno's sign-up is the one member awaiting a role"
        waiting = awaiting[0]
        shown = rows.person(waiting)
    assert shown is not None
    assert shown.display_name == found[1]
    rut.service.delete_person(world.people[RUT], waiting)


@REFUSALS.step(Keyword.GIVEN, r'the office\'s Windows computer has "Cifrado de dispositivo" on')
def _the_office_disk_is_locked(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    office = world.drive_computer(_OFFICE)
    office.disk_lock.lock = DiskLockState.LOCKED
    office.disk_lock.offered = DiskLockAdvice.DEVICE_ENCRYPTION


@REFUSALS.step(Keyword.WHEN, r"Lidia opens PACHA under her own login on the office's computer")
def _lidia_opens_pacha(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    world.drive_computer(_OFFICE)


@REFUSALS.step(Keyword.THEN, r"PACHA asks for no join code and opens no client")
def _no_join_code(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    facts = world.drive_computer(_OFFICE).service.get_storage_facts(StorageKind.NETWORK_DRIVE, None)
    assert not facts.needs_join_code
    assert not facts.needs_client


@REFUSALS.step(
    Keyword.THEN,
    r"PACHA says that the drive has no accounts, so it keeps a user name and a password of its"
    r" own, in protected form",
)
def _pacha_keeps_its_own_login(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    facts = world.drive_computer(_OFFICE).service.get_storage_facts(StorageKind.NETWORK_DRIVE, None)
    assert facts.keeps_own_login
    assert facts.account_kind is None


@REFUSALS.step(
    Keyword.WHEN,
    r'Lidia opens the drive\'s folder directly and gives the user name "(.+)" and a password',
)
def _lidia_opens_the_folder(world: SignUpWorld, found: re.Match[str]) -> None:
    assert found[1] == _LIDIA_LOGIN.user_name
    office = world.drive_computer(_OFFICE)
    world.found[_LIDIA] = _open_the_drives_folder(office)


@REFUSALS.step(
    Keyword.THEN,
    r"PACHA reads the founding record of the folder, finds its founder\'s signature valid and"
    r' shows "(.+)"',
)
def _pacha_shows_the_drive_organisation(world: SignUpWorld, found: re.Match[str]) -> None:
    (organisation,) = world.found[_LIDIA]
    assert organisation.name == found[1]
    assert organisation.organisation == _drive_organisation(world)


@REFUSALS.step(
    Keyword.WHEN,
    r'Lidia writes her full name and the display name "(.+)", and accepts the organisation\'s'
    r" commitment",
)
def _lidia_signs_up(world: SignUpWorld, found: re.Match[str]) -> None:
    office = world.drive_computer(_OFFICE)
    prefill = office.service.get_sign_up_prefill(None, _drive_organisation(world))
    assert prefill.commitment_text == COMMITMENT, "she accepts the text that Rut wrote"
    office.service.sign_up(None, _drive_request(world, found[1], _LIDIA_LOGIN))
    world.people[_LIDIA] = world.signed_up_person(_OFFICE)
    # Rut's computer receives her sign-up at its next exchange (UC-44 E2.3).
    _bring_sign_up(world, _OFFICE, world.people[_LIDIA])


@REFUSALS.step(Keyword.THEN, r"PACHA finds the disk locked and shows no warning")
def _no_warning_on_the_office(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    office = world.drive_computer(_OFFICE)
    assert office.service.get_disk_lock_advice(_lidias_key(world)) is None


@REFUSALS.step(
    Keyword.THEN,
    r"PACHA creates this computer's key for the organisation and registers it under her record",
)
def _lidias_key_is_registered(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    office = world.drive_computer(_OFFICE)
    key = office.service.get_sign_up_result(None, _drive_organisation(world)).computer_key
    assert key in office.secrets.keys
    with office.own.transaction() as connection:
        assert key in MembershipRows(connection).keys_of(world.people[_LIDIA])


@REFUSALS.step(
    Keyword.THEN,
    r"PACHA keeps no password in plain form and writes nothing outside the organisation's folder",
)
def _no_password_in_plain_form(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    office = world.drive_computer(_OFFICE)
    password = _LIDIA_LOGIN.password.encode()
    for path, content in contents_in_the_clear(office.folder).items():
        assert password not in content, path
    for written, content in office.cloud.files.items():
        assert written.startswith(f"{DRIVE_ROOT}/"), written
        assert password not in content, written


@REFUSALS.step(Keyword.THEN, r"her sign-up waits as a member awaiting a role")
def _lidia_awaits_a_role(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    office = world.drive_computer(_OFFICE)
    result = office.service.get_sign_up_result(None, _drive_organisation(world))
    assert result.roles == frozenset()
    with world.drive_office.own.transaction() as connection:
        assert world.people[_LIDIA] in MembershipRows(connection).awaiting_role({})


@REFUSALS.step(Keyword.THEN, r"no computer stamps Lidia's key while her sign-up waits")
def _nobody_stamps_lidias_key(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    assert _naming(world.waiting(RUT), COUNTERSIGNATURE, _lidias_key(world)) == []


@REFUSALS.step(Keyword.WHEN, r'Rut confirms Lidia\'s sign-up in "Personas" a day later')
def _rut_confirms_lidia(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    rut = world.drive_office
    rut.clock.advance(dt.timedelta(days=1))
    changes = PersonChanges.model_validate(
        {**no_changes(), "roles_to_grant": (grant_of(Role.ANNOTATOR),)}
    )
    rut.service.update_person(world.people[RUT], world.people[_LIDIA], changes)
    # Rut's role for Lidia arrives, and her computer then stamps the key that waited (D-1003).
    _check_the_drive(world)


@REFUSALS.step(Keyword.THEN, r"Rut's computer stamps Lidia's key")
def _rut_stamps_lidias_key(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    (stamp,) = _naming(world.waiting(RUT), COUNTERSIGNATURE, _lidias_key(world))
    assert stamp.author == world.people[RUT]


def _check_the_drive(world: SignUpWorld) -> None:
    """Check the new keys that wait on Rut's computer, whose drive names no writer (UC-44 E3)."""
    rut = world.drive_office
    rut_key = key_of(rut, world.people[RUT]).computer_key
    land_on(rut, world.waiting(RUT), rut_key)
    drive = StorageKind.NETWORK_DRIVE
    check_new_keys(rut, world.people[RUT], rut_key, DRIVE_ROOT, world.notices, storage=drive)


def _bring_sign_up(world: SignUpWorld, name: str, person: PersonId) -> None:
    """Bring a sign-up on the drive to Rut's computer, as her next exchange does (UC-44 E2.3).

    Her computer holds no registration of the new key, so the file waits for its key and only the
    list of the sign-ups that wait shows the person (UC-44 E2.4).

    Args:
        world: The scenario's world.
        name: The name under which the world keeps the computer where the person signed up.
        person: The person who signed up.
    """
    rut, computer = world.drive_office, world.drive_computer(name)
    keep_waiting_records(rut.own, key_of(computer, person), world.made_on(computer), rut.clock)
    rut.bus.catch_up()
    # The check of the same exchange stamps no key of a sign-up that nobody confirmed (D-1003).
    _check_the_drive(world)


def _drive_request(world: SignUpWorld, display_name: str, login: DriveCredentials) -> SignUpRequest:
    """Make the sign-up form of a person who signs up on the drive in Lidia's full name.

    Args:
        world: The scenario's world.
        display_name: The display name that she writes.
        login: The user name and password that she gives PACHA.

    Returns:
        The request, with the organisation's commitment accepted.
    """
    return SignUpRequest(
        organisation=_drive_organisation(world),
        full_name=_LIDIA,
        display_name=display_name,
        language=InterfaceLanguage.SPANISH,
        commitment_accepted=True,
        credentials=login,
    )


def _drive_organisation(world: SignUpWorld) -> OrganisationId:
    """Give the organisation that Rut founded on the drive."""
    return organisation_of(world.drive_office)


def _lidias_key(world: SignUpWorld) -> ComputerKeyId:
    """Give the key that the office's computer made for Lidia."""
    return key_of(world.drive_computer(_OFFICE), world.people[_LIDIA]).computer_key


def _naming(records: list[Record], kind: str, key: ComputerKeyId) -> list[Record]:
    """Keep the countersignatures or the rejections among the records that name a key.

    Args:
        records: The records to search.
        kind: ``COUNTERSIGNATURE`` or ``REGISTRATION_REJECTION``; any other type raises KeyError.
        key: The key, by its full fingerprint.

    Returns:
        The records of that type that name the key, in their order.
    """
    body = _REPLY_BODIES[kind]
    return [
        record
        for record in records
        if record.type == kind and read_body(body, record).computer_key == key
    ]


# E15: a key registration written by the wrong account ----------------------------------------


@REFUSALS.step(
    Keyword.GIVEN,
    r"Nuria, an expert, has her own Google account as the contact in her person file in the"
    r" coordinators' folder",
)
def _nuria_is_recorded(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    world.invite("Nuria", Role.EXPERT)
    world.share_with("Nuria")
    # Nuria signed up on her own laptop, whose key Celia's computer countersigned, so the
    # rejection has a key of hers to leave as it is (UC-44 E15).
    world.sign_up("Nuria", INVITEES["Nuria"].display_name)
    world.countersign("Nuria")
    # Celia's computer received its own founding record and its countersignature of Nuria's key
    # at its exchanges, so its chain of trust names Nuria's key before Hugo acts (D-954).
    for record in world.waiting(CELIA):
        if record.type == FOUNDING_RECORD or record in world.stamps_of("Nuria"):
            keep_arrived_in_file(world.office.own, record, world.celia_key)
    world.invite("Hugo", Role.ANNOTATOR)


@REFUSALS.step(
    Keyword.WHEN,
    r"Hugo, an annotator, writes from his own Google account a key registration under Nuria's"
    r" person record into the shared folder",
)
def _hugo_writes_a_registration(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    hugo, office, member = world.computer("Hugo"), world.office, world.member_computer()
    # Hugo signs up through no form here, so no exchange of a sign-up brings Celia's records, which
    # the Then steps read on his computer.
    world.copy_records(hugo)
    # A changed PACHA on Hugo's computer makes a key under Nuria's identifier and signs its
    # registration with it, as a new computer of hers would (UC-44 V4.1).
    forged = ComputerKey.create(world.people["Nuria"], clock=hugo.clock)
    hugo.secrets.store_key(forged)
    registration = forged.record_of(
        RecordMaker(hugo.clock, forged.computer_key), act="register_computer_key"
    )
    hugo.outbox.append(registration)
    hugo.bus.hand_on_waiting([registration])
    # The key's first file reaches Celia's and the member's computers, where it waits for a
    # countersignature (UC-10 V6).
    _send_forged_file(world, forged, [registration])
    for computer in (office, member):
        _read_the_shared_folder(world, computer)
    # Celia's computer finds that Hugo's account wrote it and rejects the key. The rejection
    # reaches every computer in a file of Celia's key, since trust reads the key that signed the
    # file (UC-44 E15.1, D-954). Hugo's computer receives the founding record with it, as the
    # others hold it already.
    office.console.writers[forged.computer_key] = INVITEES["Hugo"].account
    check_new_keys(office, world.people[CELIA], world.celia_key, ROOT, world.notices)
    (rejection,) = _naming(world.waiting(CELIA), REGISTRATION_REJECTION, forged.computer_key)
    founding = [r for r in world.waiting(CELIA) if r.type == FOUNDING_RECORD]
    for computer in (office, member):
        keep_arrived_in_file(computer.own, rejection, world.celia_key)
    for record in [*founding, rejection]:
        keep_arrived_in_file(hugo.own, record, world.celia_key)


@REFUSALS.step(Keyword.WHEN, r"Hugo signs (\d+) answers with that key")
def _hugo_signs_answers(world: SignUpWorld, found: re.Match[str]) -> None:
    hugo = world.computer("Hugo")
    forged = key_of(hugo, world.people["Nuria"])
    answers = [
        make_record(
            hugo.clock,
            record_type=_ANSWER,
            version=VERSION,
            author=world.people["Nuria"],
            key=forged.computer_key,
            body={"sequence": f"sequence-{number}"},
        )
        for number in range(int(found[1]))
    ]
    hugo.outbox.append(*answers)
    # His changed PACHA sends the answers in the key's next file, which Celia's and the member's
    # computers read at their next exchange, once the rejection has reached them (UC-10 E15).
    _send_forged_file(world, forged, answers)
    for computer in (world.office, world.member_computer()):
        _read_the_shared_folder(world, computer)


@REFUSALS.step(
    Keyword.THEN,
    r"Celia's computer, the first coordinator's computer to receive the registration, finds that"
    r" Hugo's account wrote it",
)
def _celia_finds_hugos_account(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    assert _refusal_told(world)["account"] == INVITEES["Hugo"].account


@REFUSALS.step(
    Keyword.THEN,
    r"Celia's computer does not stamp the registration and marks it rejected with the reason",
)
def _celia_rejects(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    key = _forged_key(world)
    assert _naming(world.waiting(CELIA), COUNTERSIGNATURE, key) == []
    (rejection,) = _naming(world.waiting(CELIA), REGISTRATION_REJECTION, key)
    assert read_body(RegistrationRejectionBody, rejection).reason == WRONG_WRITER


@REFUSALS.step(
    Keyword.THEN,
    r"PACHA alerts every coordinator, naming Nuria's record, Hugo's account and his computer",
)
def _the_coordinators_hear_of_the_rejection(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    # A coordinator reads which computer it is by the first characters of its key's fingerprint.
    assert _refusal_told(world) == {
        "account": INVITEES["Hugo"].account,
        "computer_key": _forged_key(world),
        "person": str(world.people["Nuria"]),
    }


def _refusal_told(world: SignUpWorld) -> dict[str, str]:
    """Read the notice that tells Celia, the coordinator here, of the refused key."""
    key = (world.people[CELIA], NoticeKind.KEY_REGISTRATION_REFUSED, _forged_key(world))
    told: dict[str, str] = json.loads(world.notices.told[key] or "")
    return told


@REFUSALS.step(
    Keyword.THEN,
    r"no computer trusts the key, and PACHA never applies the (\d+) answers signed with it",
)
def _nobody_trusts_the_key(world: SignUpWorld, found: re.Match[str]) -> None:
    key = _forged_key(world)
    # Hugo's computer registered the key, so its query gives the key's state (UC-44 E15.3).
    assert world.computer("Hugo").service.get_computer_key_state(key) is KeyState.REJECTED
    for computer in (world.office, world.member_computer()):
        # A computer keeps a file waiting, and applies none of its records, while it does not
        # trust the file's key. Both files of the forged key, the registration's and the
        # answers', must therefore still wait (UC-44 E15.2, UC-10 V6).
        waiting = ExchangeStore(computer.own).files_in(FileState.WAITING_FOR_KEY)
        held_back = [file for file in waiting if file.key == key]
        assert len(held_back) == 2, f"waiting files of the key: {len(held_back)} of 2"
        applied = computer.own.connection.execute(
            'SELECT COUNT(*) FROM "record" WHERE "key" = ? AND "type" = ?', (key, _ANSWER)
        ).fetchone()[0]
        assert applied == 0, f"{applied} of the {found[1]} answers arrived"


@REFUSALS.step(
    Keyword.THEN,
    r"at its next synchronisation Hugo's PACHA says that the computer was not accepted and that a"
    r" coordinator must check it",
)
def _hugos_pacha_says_so(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    hugo = world.computer("Hugo")
    # The window words the rejected state as a computer that a coordinator must check.
    assert hugo.service.get_computer_key_state(_forged_key(world)) is KeyState.REJECTED


@REFUSALS.step(Keyword.THEN, r"Nuria's record, her role and her own keys stay as they are")
def _nurias_record_stays(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    nuria, her_key = world.people["Nuria"], world.key_of("Nuria")
    member = world.member_computer()
    for computer in (world.office, member):
        with computer.own.transaction() as connection:
            rows = MembershipRows(connection)
            assert rows.roles_in_force(nuria, computer.clock.now()) == {Role.EXPERT}
            # Her laptop's key alone stays hers, unrevoked; the forged key never joins it.
            assert rows.keys_of(nuria) == [her_key]
    # Celia's countersignature of her key reached the member's computer, which still trusts it.
    assert member.service.get_computer_key_state(her_key) is KeyState.COUNTERSIGNED


@REFUSALS.step(
    Keyword.WHEN,
    r'on the network drive of "(.+)", Bruno Paz, an annotator, writes a registration of a key of'
    r" his own under the record of Lidia Olmos, on the day she adds a second laptop",
)
def _bruno_writes_a_registration(world: SignUpWorld, found: re.Match[str]) -> None:
    del world
    assert found[1] == DRIVE_ORGANISATION
    wait(found, _DRIVE_KEY)


@REFUSALS.step(
    Keyword.THEN,
    r"the computer of Rut Campos, the coordinator, finds that the registration does not prove"
    r" that its author knows Lidia's PACHA password",
)
@REFUSALS.step(Keyword.THEN, r"Rut's computer does not stamp it and alerts the coordinators")
@REFUSALS.step(Keyword.THEN, r"no computer trusts that key")
def _the_drive_registration_is_refused(world: SignUpWorld, found: re.Match[str]) -> None:
    del world
    wait(found, _DRIVE_KEY)


def _forged_key(world: SignUpWorld) -> ComputerKeyId:
    """Give the key that Hugo made under Nuria's identifier."""
    return key_of(world.computer("Hugo"), world.people["Nuria"]).computer_key


def _send_forged_file(world: SignUpWorld, forged: ComputerKey, records: Sequence[Record]) -> None:
    """Write the next record file of the forged key into the store, stamped by two notaries.

    Hugo's changed PACHA sends the file as any computer sends one, and two notaries stamp it, so
    only the trust in its key holds it back on the computers that read it (D-371, UC-10 V6).

    Args:
        world: The scenario's world.
        forged: The key that Hugo made under Nuria's identifier, with its private part.
        records: The file's records, in their order.
    """
    store = world.office.cloud
    sent = sorted(path for path in store.files if f"-{forged.computer_key[:16]}-" in path)
    signer = Ed25519Signer(forged.private)
    first = FirstLine(
        format=FORMAT_VERSION,
        organisation=world.organisation,
        folder=SHARED_FOLDER,
        key=signer.key,
        number=len(sent) + 1,
        previous=fingerprint_of_file(store.files[sent[-1]]) if sent else None,
    )
    written = write_record_file(first, [encode_record(record) for record in records], signer)
    clock = world.computer("Hugo").clock
    stamps = [
        encode_stamp(FakeNotary(name, clock).stamp_fingerprint(written.fingerprint))
        for name in _NOTARIES
    ]
    # A file's name gives its time of day, its key's first 16 characters and its number (D-582);
    # the time stays fixed, since no step reads it.
    name = f"093000-{forged.computer_key[:16]}-{first.number:04d}.jsonl"
    store.write_file(record_path(ROOT, name), with_stamps(written.content, stamps))


def _read_the_shared_folder(world: SignUpWorld, computer: FoundingWorld) -> None:
    """Run the receiving half of an exchange, which judges each new file of the shared folder.

    The half checks a file against the public key that the computer's chain of trust gives the
    file's key. A file of a key that no coordinator's computer countersigned therefore waits and
    applies nothing (UC-10 V6, D-954). The exchange also trusts the computer's own key, which
    signs no file of the forged key, so the half leaves that source out.

    Args:
        world: The scenario's world.
        computer: Celia's computer or the member's.
    """
    # The exchange names each folder, and the running core's store joins the kept path to it.
    mounted = MountedStore(computer.cloud, "")
    Incoming(
        store=ExchangeStore(computer.own),
        cloud=NamedFolderStore(mounted, mounted, lambda: WholeFolder(ROOT)),
        folders=FolderList((ORGANISATION_FOLDERS[FolderKind.SHARED_FOLDER],)),
        keys=TrustedKeys(computer.own, NoExtraKeys()),
        readers=FORMAT_READERS,
        stamps=FakeStampChecker(),
        clock=computer.clock,
        organisation=world.organisation,
        judgement=ActJudgement.of_membership(computer.own),
    ).receive()
