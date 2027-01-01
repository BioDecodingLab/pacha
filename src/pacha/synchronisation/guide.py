"""What Synchronisation and membership knows about each storage, for the founder's screens.

The founding screens tell the founder what her storage offers, what each place implies, which
audience her client has and how to create the client (UC-46 main.1, V4). These facts do not
change from one organisation to the next, so the module keeps them as tables in code, which the
operations ``get_storage_facts``, ``get_place_advice``, ``list_client_audiences`` and
``list_client_guide_steps`` read (D-263, D-772, D-781, D-812, D-1023).

A text that a person reads is a key of an enumeration below. The window holds the Spanish and the
English sentence of each key in its screen-text files, since the core never writes a screen text
(C1 of D-1063) and each person chooses her language (D-775).
"""

from collections.abc import Mapping
from enum import StrEnum
from types import MappingProxyType
from typing import Final

from pacha.shared_kernel.dtos import (
    AudienceOption,
    ChecklistItem,
    ClientGuideStep,
    PlaceAdvice,
    StorageFacts,
)
from pacha.shared_kernel.enumerations import (
    AccountKind,
    AdmittedAccounts,
    ClientAudience,
    PlaceKind,
    RequiredAccount,
    StorageKind,
)
from pacha.shared_kernel.errors import InvalidInputError

GIGABYTE: Final = 1000**3
"""Bytes in a gigabyte, counted in tens as the design counts its terabytes and megabytes."""

PEOPLE_LIMIT: Final = 100
"""The most people an unverified Google client admits over its whole life (D-772)."""

ITEM_LIMIT: Final = 500_000
"""The most items a Google shared drive holds, trash included (UC-10 E27)."""

FILES_PER_SEASON: Final = 390_000
"""The record files and media that a season brings about (D-1023, UC-46 main.1)."""

ALERT_SHARE: Final = 0.8
"""The share of the item limit at which PACHA alerts each coordinator: 400,000 items (UC-10 E27)."""

GOOGLE_PERSONAL_QUOTA: Final = 15 * GIGABYTE
"""The room of a personal Google account, shared with Gmail and Photos (D-781)."""


class PlaceWarning(StrEnum):
    """A warning that goes with a kind of place, which the window words in each language."""

    OWN_DRIVE_FOUNDER_OWNS_EVERY_FILE = "OwnDriveFounderOwnsEveryFile"
    OWN_DRIVE_OWNER_CANNOT_BE_REMOVED = "OwnDriveOwnerCannotBeRemoved"
    OWN_DRIVE_CLOSING_ACCOUNT_DELETES_FILES = "OwnDriveClosingAccountDeletesFiles"
    OWN_DRIVE_SHARED_DRIVE_RECOMMENDED = "OwnDriveSharedDriveRecommended"
    SHARED_DRIVE_MEMBERS_OPEN_EVERY_FOLDER = "SharedDriveMembersOpenEveryFolder"
    SHARED_DRIVE_MEMBERS_ONLY_COORDINATORS = "SharedDriveMembersOnlyCoordinators"
    SHARED_DRIVE_OTHERS_ARE_CONTRIBUTORS = "SharedDriveOthersAreContributors"
    SHARED_DRIVE_EXPERTS_GET_RESTRICTED_FOLDER = "SharedDriveExpertsGetRestrictedFolder"
    NETWORK_DRIVE_PERMISSIONS_KEEP_COORDINATORS_CLOSED = (
        "NetworkDrivePermissionsKeepCoordinatorsClosed"
    )
    NETWORK_DRIVE_ACCESS_CHECK_READS_PERMISSIONS = "NetworkDriveAccessCheckReadsPermissions"


class GuideInstruction(StrEnum):
    """What the founder does on one page of a storage's console, as a key the window words."""

    GOOGLE_CREATE_PROJECT = "GoogleCreateProject"
    GOOGLE_SWITCH_ON_DRIVE_INTERFACE = "GoogleSwitchOnDriveInterface"
    GOOGLE_SET_UP_EXTERNAL_CONSENT_SCREEN = "GoogleSetUpExternalConsentScreen"
    GOOGLE_SET_UP_INTERNAL_CONSENT_SCREEN = "GoogleSetUpInternalConsentScreen"
    GOOGLE_CREATE_DESKTOP_CLIENT = "GoogleCreateDesktopClient"
    GOOGLE_PUBLISH_CLIENT = "GooglePublishClient"
    MICROSOFT_SIGN_IN_TO_AZURE = "MicrosoftSignInToAzure"
    MICROSOFT_REGISTER_APPLICATION = "MicrosoftRegisterApplication"
    MICROSOFT_ADD_DESKTOP_REDIRECT = "MicrosoftAddDesktopRedirect"
    MICROSOFT_ALLOW_FILE_PERMISSIONS = "MicrosoftAllowFilePermissions"
    MICROSOFT_CREATE_CLIENT_CREDENTIAL = "MicrosoftCreateClientCredential"


class ChecklistStep(StrEnum):
    """One step of what is left after founding, as a key the window words (UC-46 main.4, D-813)."""

    WRITE_CONFIDENTIALITY_COMMITMENT = "WriteConfidentialityCommitment"
    INVITE_PEOPLE = "InvitePeople"
    GIVE_SPECIES_TABLE = "GiveSpeciesTable"
    IMPORT_CAMERA_REGISTER = "ImportCameraRegister"
    CONNECT_EPICOLLECT = "ConnectEpicollect"
    IMPORT_CARD_ARCHIVE = "ImportCardArchive"
    REVIEW_CONSENSUS_RULE = "ReviewConsensusRule"


# The console pages are the addresses that Google and Microsoft publish in November 2026. A
# page that moves breaks only the link, since each step also names its instruction by key. The
# first run on a real account confirms every address (UC-46 section 46.4).
_GOOGLE_PROJECT: Final = "https://console.cloud.google.com/projectcreate"
_GOOGLE_DRIVE_API: Final = "https://console.cloud.google.com/apis/library/drive.googleapis.com"
_GOOGLE_CONSENT: Final = "https://console.cloud.google.com/apis/credentials/consent"
# Google's help starts on the Clients page both to create a client and to add a secret to one,
# which the founder needs when she lost hers (D-1114).
_GOOGLE_CLIENT: Final = "https://console.developers.google.com/auth/clients"
_AZURE_PORTAL: Final = "https://portal.azure.com/"
_AZURE_APPLICATIONS: Final = (
    "https://portal.azure.com/#view/Microsoft_AAD_RegisteredApps/ApplicationsListBlade"
)

type _Step = tuple[str, GuideInstruction]

_GOOGLE_STEPS_BEFORE_CONSENT: Final[tuple[_Step, ...]] = (
    (_GOOGLE_PROJECT, GuideInstruction.GOOGLE_CREATE_PROJECT),
    (_GOOGLE_DRIVE_API, GuideInstruction.GOOGLE_SWITCH_ON_DRIVE_INTERFACE),
)
_GOOGLE_CLIENT_STEP: Final[_Step] = (_GOOGLE_CLIENT, GuideInstruction.GOOGLE_CREATE_DESKTOP_CLIENT)

# A client that stays in testing mode lets a person's access lapse seven days after she grants
# it, so an External client ends with the step that publishes it. An Internal client of a
# Workspace organisation has no testing mode and no step to publish (D-772).
_GUIDE: Final[Mapping[tuple[StorageKind, ClientAudience | None], tuple[_Step, ...]]] = (
    MappingProxyType(
        {
            (StorageKind.GOOGLE_DRIVE, ClientAudience.EXTERNAL): (
                *_GOOGLE_STEPS_BEFORE_CONSENT,
                (_GOOGLE_CONSENT, GuideInstruction.GOOGLE_SET_UP_EXTERNAL_CONSENT_SCREEN),
                _GOOGLE_CLIENT_STEP,
                (_GOOGLE_CONSENT, GuideInstruction.GOOGLE_PUBLISH_CLIENT),
            ),
            (StorageKind.GOOGLE_DRIVE, ClientAudience.INTERNAL): (
                *_GOOGLE_STEPS_BEFORE_CONSENT,
                (_GOOGLE_CONSENT, GuideInstruction.GOOGLE_SET_UP_INTERNAL_CONSENT_SCREEN),
                _GOOGLE_CLIENT_STEP,
            ),
            (StorageKind.ONE_DRIVE, None): (
                (_AZURE_PORTAL, GuideInstruction.MICROSOFT_SIGN_IN_TO_AZURE),
                (_AZURE_APPLICATIONS, GuideInstruction.MICROSOFT_REGISTER_APPLICATION),
                (_AZURE_APPLICATIONS, GuideInstruction.MICROSOFT_ADD_DESKTOP_REDIRECT),
                (_AZURE_APPLICATIONS, GuideInstruction.MICROSOFT_ALLOW_FILE_PERMISSIONS),
                (_AZURE_APPLICATIONS, GuideInstruction.MICROSOFT_CREATE_CLIENT_CREDENTIAL),
            ),
        }
    )
)

_PLACE_WARNINGS: Final[Mapping[PlaceKind, tuple[PlaceWarning, ...]]] = MappingProxyType(
    {
        PlaceKind.OWN_DRIVE: (
            PlaceWarning.OWN_DRIVE_FOUNDER_OWNS_EVERY_FILE,
            PlaceWarning.OWN_DRIVE_OWNER_CANNOT_BE_REMOVED,
            PlaceWarning.OWN_DRIVE_CLOSING_ACCOUNT_DELETES_FILES,
            PlaceWarning.OWN_DRIVE_SHARED_DRIVE_RECOMMENDED,
        ),
        PlaceKind.SHARED_DRIVE: (
            PlaceWarning.SHARED_DRIVE_MEMBERS_OPEN_EVERY_FOLDER,
            PlaceWarning.SHARED_DRIVE_MEMBERS_ONLY_COORDINATORS,
            PlaceWarning.SHARED_DRIVE_OTHERS_ARE_CONTRIBUTORS,
            PlaceWarning.SHARED_DRIVE_EXPERTS_GET_RESTRICTED_FOLDER,
        ),
        PlaceKind.NETWORK_DRIVE_FOLDER: (
            PlaceWarning.NETWORK_DRIVE_PERMISSIONS_KEEP_COORDINATORS_CLOSED,
            PlaceWarning.NETWORK_DRIVE_ACCESS_CHECK_READS_PERMISSIONS,
        ),
    }
)

_CHECKLIST: Final = tuple(ChecklistStep)


def has_accounts(storage: StorageKind) -> bool:
    """Tell whether a storage has accounts, so that the organisation registers a client of its own.

    A plain network drive has none, so founding skips the guide that creates a client and
    members need no join code (D-812).

    Args:
        storage: The storage the founder picked.

    Returns:
        False for a network drive, True for a cloud storage.
    """
    return storage is not StorageKind.NETWORK_DRIVE


def storage_facts(storage: StorageKind, account_kind: AccountKind | None) -> StorageFacts:
    """Give what a storage offers for a kind of account, before the founder founds (D-781).

    Args:
        storage: The storage the founder picked.
        account_kind: Her kind of account; None for a network drive, which has none.

    Returns:
        The facts. A field that the design states for no storage stays empty: Microsoft's room
        and limits are not in the design, so the result leaves them empty.

    Raises:
        InvalidInputError: When a storage with accounts comes without a kind of account, or a
            network drive comes with one, which P1 of ``get_storage_facts`` leaves to the screen
            (UC-46 main.1, E2.1); the local API answers 422.
    """
    if has_accounts(storage) != (account_kind is not None):
        field = "account_kind"
        message = "only a storage with accounts has one kind of account, and it needs that kind"
        raise InvalidInputError(field, message)
    google = storage is StorageKind.GOOGLE_DRIVE
    return StorageFacts(
        storage=storage,
        account_kind=account_kind,
        needs_client=has_accounts(storage),
        needs_join_code=has_accounts(storage),
        keeps_own_login=not has_accounts(storage),
        quota=GOOGLE_PERSONAL_QUOTA if google and account_kind is AccountKind.PERSONAL else None,
        people_limit=PEOPLE_LIMIT if google else None,
        item_limit=ITEM_LIMIT if google else None,
        files_per_season=FILES_PER_SEASON,
        alert_share=ALERT_SHARE if google else None,
        required_account=(
            RequiredAccount.AZURE_ACCOUNT if storage is StorageKind.ONE_DRIVE else None
        ),
    )


def place_advice(place_kind: PlaceKind) -> PlaceAdvice:
    """Give the warnings that go with a kind of place (D-354, D-357, D-1023).

    Args:
        place_kind: The kind of place the founder picked.

    Returns:
        The kind and its warnings, in the order the screen shows them.
    """
    warnings = _PLACE_WARNINGS[place_kind]
    return PlaceAdvice(kind=place_kind, warnings=tuple(str(warning) for warning in warnings))


def client_audiences(storage: StorageKind, account_kind: AccountKind) -> list[AudienceOption]:
    """List the audiences of the clients that a Google Workspace organisation may create (V4).

    Args:
        storage: The storage the founder picked.
        account_kind: Her kind of account.

    Returns:
        The Internal and the External option for a Google Workspace account; no option for any
        other, since only Google distinguishes the two (D-772).
    """
    if storage is not StorageKind.GOOGLE_DRIVE or account_kind is not AccountKind.ORGANISATION:
        return []
    return [
        AudienceOption(
            audience=ClientAudience.INTERNAL,
            shows_warning=False,
            people_limit=None,
            admits=AdmittedAccounts.WORKSPACE_ACCOUNTS_ONLY,
        ),
        AudienceOption(
            audience=ClientAudience.EXTERNAL,
            shows_warning=True,
            people_limit=PEOPLE_LIMIT,
            admits=AdmittedAccounts.ANY_GOOGLE_ACCOUNT,
        ),
    ]


def client_guide_steps(
    storage: StorageKind, account_kind: AccountKind, audience: ClientAudience | None
) -> list[ClientGuideStep]:
    """List the pages of the console where the founder creates the organisation's client.

    A personal Google account can only create an External client. A Workspace account that has
    not picked an audience yet gets the External steps, the longer guide, which an Internal
    pick shortens.

    Args:
        storage: The storage the founder picked.
        account_kind: Her kind of account.
        audience: The audience she picked, for a Google Workspace account only.

    Returns:
        The steps in order, none marked done; no step for a network drive, which needs no client
        (D-812).
    """
    del account_kind  # The steps follow the storage and the audience; both kinds share them.
    if not has_accounts(storage):
        return []
    key = (
        storage,
        None if storage is StorageKind.ONE_DRIVE else audience or ClientAudience.EXTERNAL,
    )
    return [
        ClientGuideStep(page=page, instruction=str(instruction), confirmed_by_founder=False)
        for page, instruction in _GUIDE[key]
    ]


def page_of(instruction: GuideInstruction) -> str:
    """Give the console page on which the founder follows an instruction of the guide.

    The check of the client opens this page to mend a problem (UC-46 E11.1).

    Args:
        instruction: The instruction.

    Returns:
        The page's address, the same one that the guide shows.
    """
    return next(page for steps in _GUIDE.values() for page, step in steps if step is instruction)


def is_external_google_client(storage: StorageKind | None, audience: ClientAudience | None) -> bool:
    """Tell whether anyone outside a Google Workspace organisation signs in through the client.

    The founder publishes such a client, and Google admits ``PEOPLE_LIMIT`` people through it. An
    Internal client of a Workspace organisation has neither step nor limit (D-772).

    Args:
        storage: The storage of the client; None where this computer does not know it yet.
        audience: The client's audience. A Google client whose audience nobody gave counts as
            External, the audience that the guide sets up for it. An Azure application has none.

    Returns:
        True for a Google client of audience External or of an unnamed audience.
    """
    if audience is None:
        return storage is StorageKind.GOOGLE_DRIVE
    return audience is ClientAudience.EXTERNAL and storage in (None, StorageKind.GOOGLE_DRIVE)


def founding_checklist(
    *, committed: bool, invited: bool, done_elsewhere: frozenset[ChecklistStep] = frozenset()
) -> tuple[ChecklistItem, ...]:
    """List what is left after founding, each step marked as the founder goes (UC-46 main.4).

    This module knows whether a coordinator wrote the confidentiality commitment and whether
    anyone but the founder belongs to the organisation. The other five steps leave their traces
    in the files of other modules, which the coordinators' home reads (UC-51 main.2). The summary
    of the founding reads none of them, so there those five stay unmarked.

    Args:
        committed: Whether a coordinator wrote a commitment that the arrival check has not
            refused (D-959, D-992).
        invited: Whether a person other than the founder belongs to the organisation.
        done_elsewhere: The steps whose traces the files of other modules hold.

    Returns:
        The seven steps in the order of UC-46 main.4: the confidentiality commitment (D-959),
        then the six steps of D-813.
    """
    marked = {
        ChecklistStep.WRITE_CONFIDENTIALITY_COMMITMENT: committed,
        ChecklistStep.INVITE_PEOPLE: invited,
    }
    return tuple(
        ChecklistItem(step=str(step), marked=marked.get(step, step in done_elsewhere))
        for step in _CHECKLIST
    )
