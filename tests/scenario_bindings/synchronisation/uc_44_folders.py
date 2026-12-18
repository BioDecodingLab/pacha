"""The steps of UC-44 E5 and E12: a forged founding record, and a look-alike organisation's folder.

Each handler acts on the world of uc_44_world.py. In E5, Darío Lugo shares with Hugo a folder
named like the organisation's, whose founding record he wrote without the founder's key. In E12, a
former volunteer founds a look-alike organisation under his own key and shares its folder with
Irene. tests/support/sign_up_queries.py writes both folders into the world's cloud store. PACHA
opens a folder only when its founding record carries its founder's valid signature and matches the
fingerprint in a pasted join code (D-268, D-772), so each step reads which query lists each
folder. Every person and folder is invented (D-1082).
"""

import re
from typing import Final

from pacha.shared_kernel.dtos import OrganisationFound
from pacha.shared_kernel.enumerations import Role
from pacha.synchronisation.adapters.folder_lookup import shared_folder_reading
from pacha.synchronisation.domain import SHARED_FOLDER, JoinCode, JoinCodeContent, folder_name_of
from tests.acceptance.steps.scenario import Keyword
from tests.scenario_bindings.synchronisation.uc_44_world import (
    CELIA,
    COMMITMENT,
    INVITEES,
    ORGANISATION,
    SignUpWorld,
    Steps,
)
from tests.support.founding import CLIENT
from tests.support.sign_up_queries import (
    FORGED_FOLDER,
    LOOK_ALIKE,
    LOOK_ALIKE_FOLDER,
    write_forged_folder,
    write_look_alike_folder,
)

FOLDERS: Final = Steps(frozenset({"E5", "E12"}))
"""The handlers of UC-44 E5 and E12."""

_CYRILLIC_O: Final = chr(0x043E)
"""The Cyrillic small letter o, which the look-alike's name holds in place of the Latin one."""


def _organisations_found(world: SignUpWorld, name: str, code: str) -> list[OrganisationFound]:
    """List the organisations that a person's computer opens for the join code she pastes."""
    laptop = world.computer(name)
    # The scripted storage signs her in with her account through the code's client.
    account = laptop.console.accounts[CLIENT.client_id]
    return laptop.service.list_organisations_found(account, {code})


def _monte_sol(world: SignUpWorld) -> OrganisationFound:
    return OrganisationFound(organisation=world.organisation, name=ORGANISATION, shared_by=CELIA)


def _darios_code(world: SignUpWorld) -> str:
    """Give the join code that Darío made from his forged founding record (UC-44 E5).

    He copied the organisation's identifier and client into it, beside the fingerprint of his
    record as his folder holds it. The code is therefore a function of the store, and each step
    that needs it builds it again.
    """
    folder = shared_folder_reading(
        world.office.cloud, FORGED_FOLDER.folder, FORGED_FOLDER.shared_by
    )
    assert folder.founding_record is not None, "Darío's folder holds his founding record"
    content = JoinCodeContent(
        client_id=CLIENT.client_id,
        secret=None,
        founding_fingerprint=folder.founding_record.fingerprint,
    )
    return JoinCode(world.organisation).text(content)


def _assert_nothing_recorded(world: SignUpWorld, name: str) -> None:
    """Check that a person's computer made no record, no person, no key and kept no account."""
    laptop = world.computer(name)
    assert world.waiting(name) == []
    (people,) = laptop.own.connection.execute('SELECT COUNT(*) FROM "person"').fetchone()
    assert people == 0
    assert not laptop.secrets.private_keys
    assert laptop.secrets.login_account() is None


# E5: a founding record without its founder's valid signature --------------------------------


@FOLDERS.step(
    Keyword.GIVEN,
    r'(Darío Lugo), a former volunteer, shared with Hugo Lara, an annotator, a folder named "(.+)"',
)
def _dario_shares_his_folder(world: SignUpWorld, found: re.Match[str]) -> None:
    assert found[1] == FORGED_FOLDER.shared_by
    assert found[2] == folder_name_of(ORGANISATION)
    # Hugo is an annotator, so Celia recorded him, and recording a person shares the
    # organisation's shared folder with his account (UC-36 main-create.2).
    world.invite("Hugo", Role.ANNOTATOR)
    world.share_with("Hugo")
    root = FORGED_FOLDER.folder.removesuffix(f"/{SHARED_FOLDER}")
    world.office.cloud.make_folders(root, (SHARED_FOLDER,))
    world.share_with("Hugo", FORGED_FOLDER)


@FOLDERS.step(
    Keyword.GIVEN, r"Darío wrote its founding record by hand, without the founder's signature"
)
def _dario_forges_the_record(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    # Darío copies the organisation's name and identifier, so only the signature tells his
    # record from Celia's (D-268).
    write_forged_folder(world.office, world.organisation)


@FOLDERS.step(
    Keyword.GIVEN,
    r"Darío sent Hugo a join code he made himself, which carries the fingerprint of that record",
)
def _dario_sends_his_code(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    assert _darios_code(world) != world.join_code, "his code names his record, not Celia's"


@FOLDERS.step(Keyword.WHEN, r"Hugo pastes Darío's code and signs in")
def _hugo_pastes_darios_code(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    world.found["Hugo"] = _organisations_found(world, "Hugo", _darios_code(world))


@FOLDERS.step(
    Keyword.THEN,
    r"PACHA says that the folder's founding record fails its check and names (.+) as the one who"
    r" shared it",
)
def _the_record_fails_its_check(world: SignUpWorld, found: re.Match[str]) -> None:
    laptop = world.computer("Hugo")
    account = laptop.console.accounts[CLIENT.client_id]
    failing = laptop.service.list_folders_failing_check(account, {_darios_code(world)})
    # Celia's folder, shared with him too, matches no code that he pasted, so it is not listed.
    assert failing == [FORGED_FOLDER]
    assert failing[0].shared_by == found[1]


@FOLDERS.step(Keyword.THEN, r'PACHA does not show the folder as "(.+)"')
def _the_folder_is_not_shown(world: SignUpWorld, found: re.Match[str]) -> None:
    assert found[1] == ORGANISATION
    # Darío's code matches his folder alone, whose record fails, so PACHA shows no organisation.
    assert world.found["Hugo"] == []


@FOLDERS.step(Keyword.THEN, r"PACHA records nothing")
def _nothing_recorded_for_hugo(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    _assert_nothing_recorded(world, "Hugo")


@FOLDERS.step(
    Keyword.WHEN,
    r"Hugo tells Celia, a coordinator, and pastes the organisation's join code that she sends him",
)
def _hugo_pastes_celias_code(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    world.found["Hugo"] = _organisations_found(world, "Hugo", world.join_code)
    # He confirms the organisation found, and his sign-up goes on at step 3. Until task S-JOIN
    # (#712) gives a joining computer its first exchange, the world hands Celia's records over,
    # as it does in the main flow.
    world.copy_records("Hugo")


@FOLDERS.step(Keyword.THEN, r"PACHA does not open Darío's folder")
def _darios_folder_stays_closed(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    # His folder names the organisation and its name, so only the sharer tells it apart.
    assert all(shown.shared_by != FORGED_FOLDER.shared_by for shown in world.found["Hugo"])
    # Celia's code matches no forged record, so PACHA names no folder as failing its check, and
    # the sign-up goes on with her folder (UC-44 E5.1).
    laptop = world.computer("Hugo")
    account = laptop.console.accounts[CLIENT.client_id]
    assert laptop.service.list_folders_failing_check(account, {world.join_code}) == []


@FOLDERS.step(
    Keyword.THEN, r"PACHA finds the organisation's shared folder that Celia shared with him"
)
def _celias_folder_is_found(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    assert world.found["Hugo"] == [_monte_sol(world)]


@FOLDERS.step(Keyword.THEN, r"PACHA asks him for his full name and his display name")
def _the_form_asks_for_both_names(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    laptop = world.computer("Hugo")
    prefill = laptop.service.get_sign_up_prefill(INVITEES["Hugo"].account, world.organisation)
    # The form fills in the full name that Celia recorded, and he writes his display name
    # himself (D-810).
    assert prefill.suggested_full_name == INVITEES["Hugo"].full_name
    assert prefill.recorded_by_coordinator
    assert prefill.commitment_text == COMMITMENT


# E12: a look-alike organisation's folder ------------------------------------------------------


@FOLDERS.step(
    Keyword.GIVEN,
    r'a former volunteer founded "(.+)", spelled with a Cyrillic "(.)" in place of the Latin "(.)",'
    r" in his own Drive on the organisation's own client",
)
def _a_look_alike_is_founded(world: SignUpWorld, found: re.Match[str]) -> None:
    assert found[1] == ORGANISATION
    assert found[2] == _CYRILLIC_O
    assert LOOK_ALIKE != ORGANISATION
    assert LOOK_ALIKE.replace(found[2], found[3]) == ORGANISATION
    # The client plays no part: a code matches a folder by its founding record's fingerprint
    # alone (D-772).
    write_look_alike_folder(world.office)


@FOLDERS.step(Keyword.GIVEN, r"he shared that folder with Irene, an expert")
def _he_shares_it_with_irene(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    world.share_with("Irene", LOOK_ALIKE_FOLDER)


@FOLDERS.step(
    Keyword.GIVEN,
    r"Celia, a coordinator, sent Irene the join code but has not yet shared the organisation's"
    r" shared folder with her",
)
def _celia_sends_the_code_alone(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    # Celia invites Irene through the storage alone, so no record of hers shares the folder.
    assert world.join_code, "the founding gave the code that Celia sends"


@FOLDERS.step(Keyword.WHEN, r"Irene pastes the join code and signs in")
def _irene_pastes_the_code(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    world.found["Irene"] = _organisations_found(world, "Irene", world.join_code)


@FOLDERS.step(Keyword.THEN, r"PACHA does not open the one folder shared with her")
def _the_look_alike_stays_closed(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    assert world.found["Irene"] == []


@FOLDERS.step(
    Keyword.THEN,
    r"PACHA says that the folder does not match her code, names who shared it, and records nothing",
)
def _the_look_alike_is_named(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    laptop = world.computer("Irene")
    account = laptop.console.accounts[CLIENT.client_id]
    # The screen names each folder that holds a founding record and opened for no code.
    assert laptop.service.list_folders_with_founding_record(account) == [LOOK_ALIKE_FOLDER]
    # The look-alike's own founder signed its record, so PACHA never says that it fails its
    # check, as it says of Darío's forged record in E5.
    assert laptop.service.list_folders_failing_check(account, {world.join_code}) == []
    _assert_nothing_recorded(world, "Irene")


@FOLDERS.step(
    Keyword.WHEN, r"Irene asks Celia to share the folder, Celia shares it, and Irene signs up again"
)
def _celia_shares_the_folder(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    world.share_with("Irene")
    world.found["Irene"] = _organisations_found(world, "Irene", world.join_code)


@FOLDERS.step(Keyword.THEN, r"PACHA finds the folder that matches her code")
def _the_organisation_is_found(world: SignUpWorld, found: re.Match[str]) -> None:
    del found
    # The look-alike's folder stays shared with her and stays closed.
    assert world.found["Irene"] == [_monte_sol(world)]
