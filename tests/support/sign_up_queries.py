"""The contract world of the ten queries of sign-up: folders shared with an account, and a person.

One computer founds the organisation and records a person whom it invites (UC-44 pre). Beside
it, the fake cloud store holds three shared folders, each with a founding file that the core's own
writer signs: the organisation's own, one whose signature a forger broke (UC-44 E5), and a
look-alike organisation with an identifier and a founding record of its own (UC-44 E12). The
script shares all three with the invited person's account. Every name is invented (D-1082). A
binding states only its arguments, the readings of its preconditions and the reading of its
result, and never calls the operation under test (D-1047).
"""

# pylint: disable=duplicate-code  # Bindings of related operations share their set-up.

import uuid
from collections.abc import Callable, Iterator, Mapping
from contextlib import AbstractContextManager, contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from pacha.shared_kernel.dtos import OrganisationFound, SharedFolder, SignUpPrefill, SignUpResult
from pacha.shared_kernel.enumerations import DiskLockAdvice, KeyState, Role
from pacha.shared_kernel.identifiers import ClientId, OrganisationId, PersonId, StorageAccountId
from pacha.shared_kernel.records import encode_record, fingerprint_of
from pacha.synchronisation.domain import (
    SHARED_FOLDER,
    JoinCode,
    JoinCodeContent,
    folder_name_of,
)
from pacha.synchronisation.key_trust import refused
from pacha.synchronisation.records import FoundingBody, read_body
from pacha.synchronisation.store import MembershipRows
from tests.contracts.operations.contract import ContractWorld
from tests.support.founding import (
    DETAILS,
    PLACE,
    FoundingWorld,
    access,
    founding_world,
)
from tests.support.network_drive import (
    FoundingFile,
    founding_file,
    record_path,
    with_broken_signature,
)
from tests.support.people import IRIS, IRIS_ACCOUNT, add_person, key_of, organisation_of
from tests.support.query_world import Precondition, QueryWorld

ORGANISATION: Final = "Fundación Monte Sol"
"""The organisation whose valid folder the store shares, an invented name."""
LOOK_ALIKE: Final = f"Fundación Monte S{chr(0x043E)}l"
"""The same name with the Cyrillic small letter o in place of the Latin one (UC-44 E12)."""
ORGANISATION_ID: Final = OrganisationId(uuid.UUID("0190f2a4-7c3e-7d1a-9b2c-3d4e5f607201"))
"""The organisation of the valid folder, whose identifier the forger copies (UC-44 E5)."""
LOOK_ALIKE_ID: Final = OrganisationId(uuid.UUID("0190f2a4-7c3e-7d1a-9b2c-3d4e5f607202"))
"""The look-alike organisation, which a founding of its own gave its own identifier."""
SHARER: Final = "Celia Ibarra"
FORGER: Final = "Darío Lugo"
STRANGER: Final = "a former volunteer"
DRIVE: Final = "Shared with me"


def shared_folder(organisation_name: str, sharer: str, tag: str) -> SharedFolder:
    """Name the shared folder that ``write_folder`` writes for an organisation's name.

    Args:
        organisation_name: The name in the folder's name «PACHA · name».
        sharer: The person who shares the folder, as the storage reports her.
        tag: The folder that holds it, which keeps two folders of one name apart.

    Returns:
        The shared folder with its sharer.
    """
    root = f"{DRIVE}/{tag}/{folder_name_of(organisation_name)}"
    return SharedFolder(folder=f"{root}/{SHARED_FOLDER}", shared_by=sharer)


def shown(shared: SharedFolder) -> SharedFolder:
    """Name a shared folder as a screen shows it: by «PACHA · name», without its path.

    Args:
        shared: A folder that ``shared_folder`` named.

    Returns:
        The folder «PACHA · name» with the person who shared it.
    """
    root = shared.folder.removesuffix(f"/{SHARED_FOLDER}")
    return SharedFolder(folder=root.rpartition("/")[2], shared_by=shared.shared_by)


_FORGED_TAG: Final = "forged"
_LOOK_ALIKE_TAG: Final = "look-alike"
FORGED_FOLDER: Final = shared_folder(ORGANISATION, FORGER, _FORGED_TAG)
"""The folder whose founding record a forger wrote without the founder's key (UC-44 E5)."""
LOOK_ALIKE_FOLDER: Final = shared_folder(LOOK_ALIKE, STRANGER, _LOOK_ALIKE_TAG)
"""The look-alike organisation's folder, founded under its own key (UC-44 E12)."""


@dataclass(frozen=True, slots=True)
class SharedScene:
    """The three shared folders of the store and the codes that the person may paste.

    Attributes:
        valid: The organisation's own shared folder, whose founding record checks.
        forged: The folder whose founding record lacks its founder's valid signature.
        look_alike: The look-alike organisation's folder, valid and matching no code here.
        code: The organisation's join code, which matches the valid folder.
        forged_code: The forger's code, which carries the fingerprint of the forged record.
        organisation: The organisation that the valid folder's founding record names.
        look_alike_organisation: The organisation that the look-alike folder's record names.
    """

    valid: SharedFolder
    forged: SharedFolder
    look_alike: SharedFolder
    code: str
    forged_code: str
    organisation: OrganisationId
    look_alike_organisation: OrganisationId


def share_folders(world: FoundingWorld, account: StorageAccountId) -> SharedScene:
    """Write the three founding files into the fake store and share their folders with an account.

    Args:
        world: The computer, whose fake store and script receive the folders.
        account: The account that the folders are shared with.

    Returns:
        The folders and the two codes.
    """
    valid = write_folder(world, (ORGANISATION_ID, ORGANISATION), SHARER, "valid")
    forged = write_forged_folder(world, ORGANISATION_ID)
    look_alike = write_look_alike_folder(world)
    folders = [valid[0], FORGED_FOLDER, LOOK_ALIKE_FOLDER]
    world.console.shared[account] = list(folders)
    # The founder's own account sees the same folders, so the founder may be offered them.
    world.console.shared[founder_account()] = list(folders)
    organisation = read_body(FoundingBody, valid[1].records[0]).organisation
    return SharedScene(
        valid=valid[0],
        forged=FORGED_FOLDER,
        look_alike=LOOK_ALIKE_FOLDER,
        code=code_for(valid[1], organisation),
        forged_code=code_for(forged, organisation),
        organisation=organisation,
        look_alike_organisation=read_body(FoundingBody, look_alike.records[0]).organisation,
    )


def write_forged_folder(world: FoundingWorld, organisation: OrganisationId) -> FoundingFile:
    """Write into ``FORGED_FOLDER`` a founding file whose signature no longer checks (UC-44 E5).

    The forger copies the organisation's name and identifier, so only the signature tells the
    folder from the organisation's own (D-268).

    Args:
        world: The computer, whose fake store receives the folder.
        organisation: The organisation whose identifier the forged record names.

    Returns:
        The founding file as the forger wrote it, before he broke its signature.
    """
    named = (organisation, ORGANISATION)
    return write_folder(world, named, FORGER, _FORGED_TAG, broken=True)[1]


def write_look_alike_folder(world: FoundingWorld) -> FoundingFile:
    """Write into ``LOOK_ALIKE_FOLDER`` a valid founding file of the look-alike (UC-44 E12).

    Its founder founded it under his own key and gave it an identifier of its own, so its record
    checks and matches no code of the organisation (D-772).

    Args:
        world: The computer, whose fake store receives the folder.

    Returns:
        The founding file.
    """
    named = (LOOK_ALIKE_ID, LOOK_ALIKE)
    return write_folder(world, named, STRANGER, _LOOK_ALIKE_TAG)[1]


def code_for(written: FoundingFile, organisation: OrganisationId) -> str:
    """Write the join code that carries the fingerprint of a file's founding record (D-772).

    Args:
        written: A founding file, whose first record is the founding record.
        organisation: The organisation that the code names.

    Returns:
        The code as a coordinator sends it.
    """
    content = JoinCodeContent(
        client_id=ClientId("1111-invented.apps.example.org"),
        secret="invented-client-secret",  # noqa: S106  # An invented value of a fake storage.
        founding_fingerprint=fingerprint_of(encode_record(written.records[0])),
    )
    return JoinCode(organisation).text(content)


def write_folder(
    world: FoundingWorld,
    named: tuple[OrganisationId, str],
    sharer: str,
    tag: str,
    *,
    broken: bool = False,
) -> tuple[SharedFolder, FoundingFile]:
    """Write an organisation's folder with its founding file into the fake store.

    Each call signs its file with a new founder's key.

    Args:
        world: The computer, whose fake store receives the folder.
        named: The organisation that the file names, with its name.
        sharer: The person who shares the folder, as the storage reports her.
        tag: The folder that holds it, which keeps two folders of one name apart.
        broken: Whether a forger broke the file's signature (UC-44 E5).

    Returns:
        The shared folder and its founding file.
    """
    organisation, name = named
    shared = shared_folder(name, sharer, tag)
    root = shared.folder.removesuffix(f"/{SHARED_FOLDER}")
    written = founding_file(shared.folder, organisation_name=name, organisation=organisation)
    content = with_broken_signature(written.content) if broken else written.content
    world.cloud.make_folders(root, (SHARED_FOLDER,))
    world.cloud.write_file(record_path(root), content)
    return shared, written


def binding(
    arguments: Callable[[FoundingWorld, SharedScene], Mapping[str, object]],
    preconditions: Mapping[str, Precondition],
    result: Callable[[FoundingWorld, SharedScene, object], bool],
) -> Callable[[Path], AbstractContextManager[ContractWorld]]:
    """Make the ``open_world`` of one query's binding over the shared scene.

    The computer founds the organisation, records the invited person Iris with her account as
    her contact, and the store shares the three folders with her account.

    Args:
        arguments: Gives the arguments of a plain call.
        preconditions: Reads each precondition by its code.
        result: Reads the result against the scene.

    Returns:
        The function that opens the binding's world.
    """

    @contextmanager
    def open_world(folder: Path) -> Iterator[ContractWorld]:
        with founding_world(folder) as world:
            world.service.found_organisation(access(), PLACE, DETAILS)
            add_person(world, founder(world), IRIS)
            scene = share_folders(world, IRIS_ACCOUNT)

            def reads(founded: FoundingWorld) -> Mapping[str, object]:
                return arguments(founded, scene)

            def checks(founded: FoundingWorld, _: Mapping[str, object], found: object) -> bool:
                return result(founded, scene, found)

            yield QueryWorld(world, arguments=reads, preconditions=preconditions, result=checks)

    return open_world


def founder_account() -> StorageAccountId:
    """Give the account that the founder signed in with, which her rows hold as her contact."""
    account = access().account
    assert account is not None, "the founder signs in with a Google account"
    return account


def founder(world: FoundingWorld) -> PersonId:
    """Give the founder, the person whose contact on this computer is her own account."""
    with world.own.transaction() as connection:
        found = MembershipRows(connection).person_by_contact(founder_account())
    assert found is not None, "the founding keeps the founder's contact"
    return found.id


def account_is_confirmed(world: FoundingWorld, arguments: Mapping[str, object]) -> bool:
    """Read P1 of the folder queries: the storage confirmed the account (UC-44 main.2)."""
    return arguments["storage_account"] in {IRIS_ACCOUNT, founder_account()} or (
        arguments["storage_account"] in world.console.shared
    )


def storage_has_accounts(_world: FoundingWorld, arguments: Mapping[str, object]) -> bool:
    """Read P2 of list_organisations_found: the account is no network drive's (UC-44 E3)."""
    return arguments["storage_account"] is not None


def codes_read(_world: FoundingWorld, arguments: Mapping[str, object]) -> bool:
    """Read P3 of list_organisations_found: every pasted code is a code (UC-44 E11)."""
    codes = arguments["join_codes"]
    assert isinstance(codes, set)
    return bool(codes) and all(str(code).startswith("pacha-join-1.") for code in codes)


def organisation_is_joined(world: FoundingWorld, arguments: Mapping[str, object]) -> bool:
    """Read P2 of the prefill and the result: the organisation is this computer's (D-776)."""
    return arguments["organisation"] == organisation_of(world)


def person_exists(world: FoundingWorld, arguments: Mapping[str, object]) -> bool:
    """Read P1 of the queries that take a person: a row of her exists."""
    row = world.own.connection.execute(
        'SELECT COUNT(*) FROM "person" WHERE "id" = ?', (str(arguments["person"]),)
    ).fetchone()
    return bool(row[0])


def key_is_registered(world: FoundingWorld, arguments: Mapping[str, object]) -> bool:
    """Read P1 of the key queries: the key is registered on this computer (UC-44 E15.3)."""
    row = world.own.connection.execute(
        'SELECT COUNT(*) FROM "computer_key" WHERE "computer_key" = ?',
        (str(arguments["this_computer"]),),
    ).fetchone()
    return bool(row[0])


def founder_holds_key(world: FoundingWorld, arguments: Mapping[str, object]) -> bool:
    """Read P3 of get_sign_up_result: her record matches the account and her key is here."""
    del arguments
    return key_of(world, founder(world)).computer_key in world.secrets.keys


def login_holds_her_alone(world: FoundingWorld, arguments: Mapping[str, object]) -> bool:
    """Read P4 of get_sign_up_result: the login holds no other account (UC-44 E7)."""
    kept = world.secrets.login_account()
    return kept is None or kept == arguments["storage_account"]


def key_not_rejected(world: FoundingWorld, arguments: Mapping[str, object]) -> bool:
    """Read P5 of get_sign_up_result: no rejection names the founder's key (UC-44 E15)."""
    del arguments
    return not refused(world.own, key_of(world, founder(world)).computer_key)


def organisation_found(scene: SharedScene) -> OrganisationFound:
    """Give what the screen shows of the valid folder (UC-44 main.2)."""
    return OrganisationFound(organisation=scene.organisation, name=ORGANISATION, shared_by=SHARER)


def look_alike_found(scene: SharedScene) -> OrganisationFound:
    """Give what the screen shows of the look-alike folder, whose founding record also counts."""
    return OrganisationFound(
        organisation=scene.look_alike_organisation, name=LOOK_ALIKE, shared_by=STRANGER
    )


def founder_result(world: FoundingWorld) -> SignUpResult:
    """Give the sign-up result of the founder, who signs up first on her own computer."""
    with world.own.transaction() as connection:
        organisation = MembershipRows(connection).organisation()
    assert organisation is not None
    return SignUpResult(
        organisation=organisation.name,
        roles=frozenset({Role.COORDINATOR}),
        account=founder_account(),
        computer_key=key_of(world, founder(world)).computer_key,
    )


def iris_prefill() -> SignUpPrefill:
    """Give the form that the recorded Iris starts with: the name the coordinator wrote."""
    return SignUpPrefill(
        suggested_full_name=IRIS.full_name, recorded_by_coordinator=True, commitment_text=""
    )


KEY_STATE_OF_FOUNDER: Final = KeyState.COUNTERSIGNED
"""The founder's first key, which the founding record carries, counts without a countersignature."""
OFFERED_LOCK: Final = DiskLockAdvice.BIT_LOCKER
"""The lock that the fake disk of a test offers by default."""
