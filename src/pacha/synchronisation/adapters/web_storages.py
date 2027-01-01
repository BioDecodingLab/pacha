"""What PACHA knows of each web storage: one row for Google Drive, one for OneDrive.

Each row holds the settings of rclone's remote, the questions about the client and the account, the
drives and the shared folders where an organisation may lie, a folder's sharing setting, who can
open it and the storage's own words. The storage's API answers with the token that rclone keeps,
and ``requests`` makes the calls (D-1051). Google's shared drives come from rclone, whose Drive
backend lists them page by page. A new web storage adds one row to ``WEB_STORAGES`` and changes no
working code (C13 of D-1066).

The words and the codes come from the storages' public documents, read on 24 December 2026:

- developers.google.com/workspace/drive/api/guides/api-specific-auth describes the scope «drive»,
  and its guide of errors names «domainPolicy».
- developers.google.com/identity/protocols/oauth2/native-app names «admin_policy_enforced» and
  «org_internal».
- learn.microsoft.com/graph/permissions-reference describes «Files.ReadWrite.All», whose Spanish
  text Microsoft publishes in github.com/microsoftgraph/microsoft-graph-devx-content.
- learn.microsoft.com/entra/identity-platform/reference-error-codes names each «AADSTS» code.

Google names an interface that is off with one code in its newer form of an answer and another in
its older form. Two documents, read on 1 January 2027, give the codes:

- google/api/error_reason.proto in github.com/googleapis/googleapis describes «SERVICE_DISABLED».
- developers.google.com/webmaster-tools/v1/errors, the guide of another interface of Google, lists
  «accessNotConfigured», which the guide of Drive leaves out.

Two documents, read on 31 December 2026, tell which storage has the setting «editors can share»:

- developers.google.com/workspace/drive/api/reference/rest/v3/files describes «writersCanShare»,
  which Drive leaves out for a folder of a shared drive.
- learn.microsoft.com/graph/api/resources/driveitem names no such setting for a folder of OneDrive.
"""

import hashlib
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Final

from pydantic import ValidationError

from pacha.shared_kernel.dtos import StorageClient, StoragePlace
from pacha.shared_kernel.enumerations import PlaceKind, StorageKind
from pacha.shared_kernel.identifiers import StorageAccountId, StoragePlaceId
from pacha.synchronisation.adapters.client_check import (
    GOOGLE_QUESTION,
    MICROSOFT_QUESTION,
    MICROSOFT_SCOPES,
    ClientQuestion,
)
from pacha.synchronisation.adapters.file_writers import (
    writer_on_google_drive,
    writer_on_one_drive,
)
from pacha.synchronisation.adapters.folder_lookup import ListedFolder
from pacha.synchronisation.adapters.provider_replies import (
    DriveAbout,
    DriveRootFolder,
    DriveSharing,
    GraphDrive,
    GraphPerson,
)
from pacha.synchronisation.adapters.rclone_replies import SharedDrives
from pacha.synchronisation.adapters.shared_folders import (
    folders_on_google_drive,
    folders_on_one_drive,
)
from pacha.synchronisation.adapters.store_changes import (
    DRIVE_API,
    GRAPH_API,
    ApiReply,
    GoogleDriveChanges,
    OneDriveChanges,
    ProviderApi,
    RcloneCalls,
    read_reply,
)
from pacha.synchronisation.adapters.web_accesses import (
    FolderAccesses,
    GoogleDriveAccesses,
    OneDriveAccesses,
)
from pacha.synchronisation.ports import (
    CloudStoreError,
    SharingLock,
    StoreChanges,
    StoreItemId,
)

FOLDER_OPTION: Final = "root_folder_id"
"""rclone's option that opens a remote at one folder, named by the storage's identifier.

rclone v1.76.0 documents the option for both web storages."""

DRIVE_OPTION: Final = "drive_id"
"""rclone's option that opens a OneDrive remote at one drive, named by Graph's identifier."""

type ChangesOf = Callable[[RcloneCalls, str, ProviderApi, StoreItemId | None], StoreChanges]
"""Gives the listing of a root: rclone, its name of the root, the API and the root's identifier."""

type AskStorage = Callable[[str, Mapping[str, str]], ApiReply]
"""Asks the storage's API at an address, with the query's parameters."""

type AccessesOf = Callable[[ProviderApi, str], FolderAccesses]
"""Gives who can open a folder: the storage's API and the folder's address in it."""

type WriterOf = Callable[[ProviderApi, StoreItemId, bytes], StorageAccountId | None]
"""Gives the account that wrote a file: the API, rclone's identifier of the file and its bytes."""

_ONE_DRIVE_NAME: Final = "OneDrive"
# As many hexadecimal characters of the account's digest as ``remote_of`` writes.
_DIGEST_LENGTH: Final = 16


@dataclass(frozen=True, slots=True)
class SignedInRemote:
    """The remote of a signed-in account, reached through rclone and through the storage's API.

    Attributes:
        name: rclone's name of the remote, without the colon.
        control: The running rclone's remote control.
        api: The storage's API, with the token that rclone keeps for the remote.
    """

    name: str
    control: RcloneCalls
    api: ProviderApi


@dataclass(frozen=True, slots=True)
class WebStorage:  # pylint: disable=too-many-instance-attributes  # One field per difference.
    """What differs between one web storage and another.

    Attributes:
        remote_type: rclone's name of the storage's kind.
        remote_prefix: How the names of the storage's remotes start.
        settings: The settings of rclone's remote beside the client, such as the access to ask.
        client_question: Asks the storage about a client before anybody signs in.
        account_address: The address of the storage's API that names the account of a token. The
            storage also answers there without a token, with a refusal, so the connection's test
            asks the same address.
        account_fields: The query's parameters of that address.
        account_in: Reads the account from the answer.
        drive_settings: Asks for the settings of the remote that only the signed-in account gives.
        places: Lists the drives in which the organisation's folder may lie.
        shared_folders: Lists the folders that others share with the account, each path under the
            remote's name.
        looks_at_sign_in: How many times a sign-in asks for those folders while the storage lists
            none. A storage that lists a new folder at once needs one look.
        root_options: rclone's options that open the remote at a drive or a folder, in the order
            in which a path of the store writes their values.
        changes: Gives the storage's listing of a folder, with its list of changes.
        writer_of: Asks the storage's API which account wrote the bytes of a file.
        sharing_lock: Reads «editors can share» of a folder, named by the storage's identifier; None
            for a storage whose interface names no such setting.
        item_address: The address of an item in the storage's API, in which braces hold the place
            of the item's identifier and of the ``root_options`` that the address names.
        accesses: Reads and changes who can open the folder at such an address.
        access_wording: What the access reaches, in the storage's own Spanish words.
        blocks: The codes with which the storage says that an administrator blocks the access.
        interface_off: The codes with which the storage says that nobody switched its interface for
            programs on for the client; none for a storage whose interface is always on.
    """

    remote_type: str
    remote_prefix: str
    settings: Mapping[str, str]
    client_question: ClientQuestion
    account_address: str
    account_fields: Mapping[str, str]
    account_in: Callable[[ApiReply], StorageAccountId]
    drive_settings: Callable[[AskStorage], Mapping[str, str]]
    places: Callable[[SignedInRemote], list[StoragePlace]]
    shared_folders: Callable[[ProviderApi, str], list[ListedFolder]]
    looks_at_sign_in: int
    root_options: tuple[str, ...]
    changes: ChangesOf
    writer_of: WriterOf
    sharing_lock: Callable[[ProviderApi, StoreItemId], SharingLock] | None
    item_address: str
    accesses: AccessesOf
    access_wording: str
    blocks: frozenset[str]
    interface_off: frozenset[str]

    def sign_in_settings(self, client: StorageClient) -> dict[str, str]:
        """Give the settings of rclone's remote with the organisation's own client (D-772).

        Args:
            client: The client. Without a secret, rclone sends the storage an empty one.

        Returns:
            The settings.
        """
        return {
            **self.settings,
            "client_id": client.client_id,
            "client_secret": client.secret or "",
        }

    def remote_of(self, account: StorageAccountId) -> str:
        """Name the remote that keeps an account's sign-in.

        A path of the store starts with the remote's name and reaches logs, so the name carries a
        digest in place of the account, which is a person's address (QA-0).

        Args:
            account: The account, as the storage reports it.

        Returns:
            The remote's name, the same at each sign-in of the account.
        """
        digest = hashlib.sha256(account.encode()).hexdigest()[:_DIGEST_LENGTH]
        return f"{self.remote_prefix}-{digest}"

    def names_remote(self, name: str) -> bool:
        """Tell whether a name has the form that ``remote_of`` gives to a remote of this storage.

        Args:
            name: The name, such as the first part of a store path.

        Returns:
            True for the storage's prefix with a digest after it.
        """
        digest = rf"[0-9a-f]{{{_DIGEST_LENGTH}}}"
        return re.fullmatch(f"{re.escape(self.remote_prefix)}-{digest}", name) is not None


def _place(remote: SignedInRemote, drive: str, name: str, kind: PlaceKind) -> StoragePlace:
    """Name a drive by its remote and the storage's identifier, which outlives a new name."""
    return StoragePlace(place=StoragePlaceId(f"{remote.name}/{drive}"), name=name, kind=kind)


def _google_account(reply: ApiReply) -> StorageAccountId:
    return StorageAccountId(read_reply(DriveAbout, reply).user.email)


def _google_places(remote: SignedInRemote) -> list[StoragePlace]:
    """List the account's own drive, then each shared drive."""
    reply = remote.api.get(f"{DRIVE_API}files/root", {"fields": "id,name"})
    own = read_reply(DriveRootFolder, reply)
    asked = {"command": "drives", "fs": f"{remote.name}:"}
    try:
        shared = SharedDrives.model_validate(remote.control.call("backend/command", asked))
    except ValidationError as error:
        message = f"rclone listed the shared drives in a form PACHA does not read: {error}"
        raise CloudStoreError(message) from error
    return [
        _place(remote, own.folder, own.name, PlaceKind.OWN_DRIVE),
        *(
            _place(remote, drive.drive, drive.name, PlaceKind.SHARED_DRIVE)
            for drive in shared.drives or ()
        ),
    ]


def _google_sharing_lock(api: ProviderApi, folder: StoreItemId) -> SharingLock:
    asked = {"fields": "writersCanShare", "supportsAllDrives": "true"}
    setting = read_reply(DriveSharing, api.get(f"{DRIVE_API}files/{folder}", asked))
    if setting.editors_can_share is None:
        # Drive leaves the setting out for a folder of a shared drive, which has sharing rules of
        # its own (D-357).
        return SharingLock.NOT_ALLOWED
    return SharingLock.ON if setting.editors_can_share else SharingLock.OFF


def _microsoft_account(reply: ApiReply) -> StorageAccountId:
    person = read_reply(GraphPerson, reply)
    return StorageAccountId(person.mail or person.principal)


def _own_one_drive(ask: AskStorage) -> GraphDrive:
    fields = {"$select": "id,name,driveType"}
    return read_reply(GraphDrive, ask(f"{GRAPH_API}me/drive", fields))


def _one_drive_settings(ask: AskStorage) -> Mapping[str, str]:
    """Name the drive and its kind, without which rclone opens no OneDrive remote."""
    drive = _own_one_drive(ask)
    return {"drive_id": drive.drive, "drive_type": drive.kind}


def _one_drive_places(remote: SignedInRemote) -> list[StoragePlace]:
    drive = _own_one_drive(remote.api.get)
    return [_place(remote, drive.drive, drive.name or _ONE_DRIVE_NAME, PlaceKind.OWN_DRIVE)]


WEB_STORAGES: Final[Mapping[StorageKind, WebStorage]] = {
    StorageKind.GOOGLE_DRIVE: WebStorage(
        remote_type="drive",
        remote_prefix="pacha-drive",
        # The narrower scope «drive.file» opens only the files that this client made, and a
        # person's folder came from another computer.
        settings={"scope": "drive"},
        client_question=GOOGLE_QUESTION,
        account_address=f"{DRIVE_API}about",
        account_fields={"fields": "user(emailAddress)"},
        account_in=_google_account,
        drive_settings=lambda _: {},
        places=_google_places,
        shared_folders=folders_on_google_drive,
        looks_at_sign_in=1,
        root_options=(FOLDER_OPTION,),
        changes=GoogleDriveChanges,
        writer_of=writer_on_google_drive,
        sharing_lock=_google_sharing_lock,
        item_address=f"{DRIVE_API}files/{{item}}",
        accesses=GoogleDriveAccesses,
        access_wording="Permite ver y administrar todos tus archivos de Drive",
        blocks=frozenset({"admin_policy_enforced", "org_internal", "domainPolicy"}),
        interface_off=frozenset({"SERVICE_DISABLED", "accessNotConfigured"}),
    ),
    StorageKind.ONE_DRIVE: WebStorage(
        remote_type="onedrive",
        remote_prefix="pacha-onedrive",
        # rclone's default also asks for the sites of SharePoint, which PACHA never reads.
        settings={"access_scopes": MICROSOFT_SCOPES},
        client_question=MICROSOFT_QUESTION,
        account_address=f"{GRAPH_API}me",
        account_fields={"$select": "mail,userPrincipalName"},
        account_in=_microsoft_account,
        drive_settings=_one_drive_settings,
        places=_one_drive_places,
        shared_folders=folders_on_one_drive,
        # Microsoft documents no time after which its search lists a folder that somebody has just
        # shared, so a person whose coordinator shared it a minute ago gets two more looks.
        looks_at_sign_in=3,
        root_options=(DRIVE_OPTION, FOLDER_OPTION),
        changes=OneDriveChanges,
        writer_of=writer_on_one_drive,
        sharing_lock=None,
        item_address=f"{GRAPH_API}drives/{{{DRIVE_OPTION}}}/items/{{item}}",
        accesses=OneDriveAccesses,
        access_wording=(
            "Permite que la aplicación lea, cree, actualice y elimine todos los archivos a los "
            "que puede tener acceso"
        ),
        # The first two codes say that an administrator must consent first, the third that nobody
        # assigned the person to the client, and the last that a rule of conditional access
        # refuses her.
        blocks=frozenset({"AADSTS90094", "AADSTS90095", "AADSTS50105", "AADSTS53003"}),
        interface_off=frozenset(),
    ),
}
"""Each web storage that PACHA signs in to (D-264)."""
