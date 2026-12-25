"""The steps of UC-44 V8: a person whom Celia invited as a coordinator.

Each handler acts on the world of uc_44_world.py. Eva signs up as every invited person does, and
her role opens the organisation's three folders to her computer's exchange (D-354, D-955). Her
laptop keeps every copy under PACHA's own lock (D-880). The scenario pends at the check of who
wrote her key's registration, which no code makes yet (D-954).
"""

import re
from typing import Final

from pacha.shared_kernel.enumerations import (
    DiskLockAdvice,
    FolderKind,
    NoticeKind,
    Role,
)
from pacha.synchronisation.domain import COORDINATORS_FOLDER
from pacha.synchronisation.exchange_sources import ORGANISATION_FOLDERS
from tests.acceptance.steps.scenario import Keyword
from tests.scenario_bindings.synchronisation.uc_44_checks import check_access
from tests.scenario_bindings.synchronisation.uc_44_restricted import (
    RESTRICTED_TEXTS,
    check_own_lock,
    copy_restricted_folders,
    folders_read_on,
    open_a_field_to_experts,
)
from tests.scenario_bindings.synchronisation.uc_44_world import (
    CELIA,
    CELIA_ACCOUNT,
    INVITEES,
    ROOT,
    WRITER,
    SignUpWorld,
    Steps,
    wait,
)
from tests.support.folder_access import account

COORDINATOR: Final = Steps(frozenset({"V8"}))
"""The handlers of UC-44 V8."""

_COORDINATORS_FOLDER: Final = f"{ROOT}/{COORDINATORS_FOLDER}"


@COORDINATOR.step(
    Keyword.GIVEN, r'Celia, a coordinator, records Eva Montes as a coordinator in "Personas"'
)
def _celia_records_eva(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    world.invite("Eva", Role.COORDINATOR)


@COORDINATOR.step(
    Keyword.GIVEN,
    r"PACHA shares with Eva's Google account the shared folder, the coordinators' folder and the"
    r" third folder",
)
def _pacha_shares_three_folders(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    open_a_field_to_experts(world)
    contact = str(INVITEES["Eva"].account)
    invitation = world.office.service.get_person_invitation(world.people[CELIA], contact)
    assert invitation.shared_folders == set(FolderKind)
    world.share_with("Eva")
    world.office.console.accesses[_COORDINATORS_FOLDER] = [
        account(CELIA_ACCOUNT, owner=True),
        account(INVITEES["Eva"].account),
    ]


@COORDINATOR.step(Keyword.GIVEN, r'Eva\'s Windows laptop has "Cifrado de dispositivo" on')
def _evas_laptop_is_locked(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    world.open_laptop("Eva", locale="es_ES", locked=True, offered=DiskLockAdvice.DEVICE_ENCRYPTION)


@COORDINATOR.step(Keyword.WHEN, r"Eva signs up and PACHA checks the disk of her laptop")
def _eva_signs_up(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    world.sign_up("Eva", INVITEES["Eva"].display_name)
    copy_restricted_folders(world, world.computer("Eva"))
    # Celia's computer receives the registration, stamps it and checks who opens the folders, as
    # its next exchange does, since the Then steps only read (D-1047).
    world.countersign("Eva")
    check_access(world)


@COORDINATOR.step(Keyword.THEN, r"PACHA finds the disk locked and shows no warning")
def _no_warning_for_eva(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    laptop = world.computer("Eva")
    assert laptop.service.get_disk_lock_advice(world.key_of("Eva")) is None


@COORDINATOR.step(Keyword.THEN, r"PACHA shows her as a coordinator and copies the three folders")
def _eva_is_a_coordinator(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    laptop = world.computer("Eva")
    result = laptop.service.get_sign_up_result(INVITEES["Eva"].account, world.organisation)
    assert result.roles == {Role.COORDINATOR}
    assert world.holds_the_shared_folder("Eva")
    three = [ORGANISATION_FOLDERS[kind] for kind in FolderKind]
    assert list(folders_read_on(laptop)) == three


@COORDINATOR.step(
    Keyword.THEN,
    r"PACHA keeps the copies of the coordinators' folder and the third folder, .*, under its own"
    r" lock, with the key in Windows' key store",
)
def _the_copies_under_the_lock(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    check_own_lock(world.computer("Eva"), *RESTRICTED_TEXTS)


@COORDINATOR.step(
    Keyword.THEN,
    r"Celia's computer checks that Eva's Google account wrote her key registration, and stamps it",
)
def _celia_stamps_evas_key(world: SignUpWorld, found: re.Match[str]) -> None:
    (stamp,) = world.stamps_of("Eva")
    assert stamp.author == world.people[CELIA]
    wait(found, WRITER)


@COORDINATOR.step(
    Keyword.THEN,
    r"no other member gains access to the coordinators' folder, and the access check reports"
    r" nothing",
)
def _the_access_check_is_silent(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    opened = world.office.console.accesses[_COORDINATORS_FOLDER]
    assert {access.account for access in opened} == {CELIA_ACCOUNT, INVITEES["Eva"].account}
    assert world.notices.episodes(NoticeKind.FOLDER_ACCESS) == set()
