"""The storage's whole listings and lists of changes, which ``listings`` keeps up to date.

rclone v1.76.0 lists a folder whole through its remote control («operations/list»), and the
commands of its Drive backend give no list of changes. PACHA therefore asks Google Drive and
OneDrive for their changes through each provider's own API, with the account's token that rclone
keeps (D-595); ``requests`` makes the calls (D-1051). The following list gives each storage:

- A network drive keeps no list of changes, so ``RcloneChanges`` lists the folder whole each time,
  with each file's size and modification time, and gives no mark.
- Google Drive gives a page token, and its changes come page by page from that token
  (``GoogleDriveChanges``).
- OneDrive gives a delta link, and its changes come page by page from that link
  (``OneDriveChanges``).

Both web storages list a folder whole through rclone, which gives each item the storage's
identifier, after they take the mark, so no change made during the listing escapes. rclone also
gives the identifier of the folder at a path, which ``listings`` compares with the one it keeps.
Pydantic reads every answer of rclone and of each API in strict mode (D-1047).

Graph's delta of the account's own drive never names the files of a folder that another person
shared, since that folder lies in the other person's drive, and Graph documents a delta of a drive's
root alone. Such a folder keeps no mark, so each look lists it whole.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from typing import Final, Protocol
from urllib.parse import quote

import requests
from pydantic import BaseModel, ValidationError

from pacha.synchronisation.adapters.provider_replies import (
    DriveChange,
    DriveChangesPage,
    DriveStartToken,
    GraphDeleted,
    GraphDeltaPage,
    GraphDeltaStart,
    GraphItem,
)
from pacha.synchronisation.adapters.rclone_replies import (
    AccessToken,
    RemoteToken,
    TimedItem,
    TimedListing,
    TimedStat,
)
from pacha.synchronisation.ports import (
    ChangeList,
    CloudStoreError,
    CloudStoreUnreachableError,
    FolderItems,
    ItemChange,
    ListedItem,
    ListingMark,
    ListingMarkRefusedError,
    StorageTellsNothingError,
    StoreChanges,
    StoredFileMissingError,
    StoreItemId,
    WholeList,
)

DRIVE_API: Final = "https://www.googleapis.com/drive/v3/"
GRAPH_API: Final = "https://graph.microsoft.com/v1.0/"
DRIVE_FOLDER: Final = "application/vnd.google-apps.folder"
_DRIVE_CHANGE_FIELDS: Final = (
    "nextPageToken,newStartPageToken,"
    "changes(fileId,removed,file(name,parents,size,modifiedTime,trashed,mimeType))"
)
# Google Drive answers 400 or 404 to a page token that it no longer reads, and Microsoft Graph
# answers 410 to an expired delta link; each means one whole listing (UC-10 main.2).
_MARK_REFUSED: Final = frozenset({400, 404, 410})
_UNAUTHORISED: Final = 401
_OK: Final = 200
_TIMEOUT_SECONDS: Final = 60.0
_NETWORK_DRIVE_ROOT: Final = StoreItemId("")
# rclone writes an item of OneDrive as «drive#item», while Graph names it by the second part.
_DRIVE_OF_ITEM: Final = "#"
_DRIVE_CHANGE_PARAMS: Final = {
    "pageSize": "1000",
    "includeRemoved": "true",
    "includeItemsFromAllDrives": "true",
    "supportsAllDrives": "true",
    "fields": _DRIVE_CHANGE_FIELDS,
}


class RcloneCalls(Protocol):
    """Runs a command of rclone's remote control, as ``RcloneControl`` does (C12 of D-1066)."""

    def call(self, command: str, params: Mapping[str, object]) -> dict[str, object]:
        """Run one command, such as «operations/list», and give its JSON answer.

        Raises:
            CloudStoreUnreachableError: When the daemon does not answer.
            StoredFileMissingError: When rclone finds no file or folder at the path given.
            CloudStoreError: When rclone reports any other failure.
        """


class TokenSource(Protocol):
    """Gives the access token of the account that rclone keeps for a storage."""

    def access_token(self) -> str:
        """Give the token as rclone last stored it.

        Raises:
            CloudStoreError: When rclone keeps no token for the storage.
        """

    def refresh(self) -> None:
        """Make rclone renew the token, which it does whenever it reaches the storage.

        Raises:
            CloudStoreError: When rclone could not reach the storage.
        """


@dataclass(frozen=True, slots=True)
class ApiReply:
    """One answer of a provider's API.

    Attributes:
        status: The HTTP status.
        body: The JSON object of the answer; empty when the answer held none.
    """

    status: int
    body: Mapping[str, object]


class ApiChange(StrEnum):
    """The HTTP methods with which PACHA changes something through a provider's API."""

    POST = "POST"
    """Asks for an act that the address names, such as a new access to a folder."""
    PATCH = "PATCH"
    """Sets a field of something that exists, such as a folder's sharing setting."""
    DELETE = "DELETE"
    """Removes what the address names, such as an access to a folder."""


class ProviderApi(Protocol):
    """Asks a provider's API and changes through it, with the account's token (C12 of D-1066)."""

    def get(self, url: str, params: Mapping[str, str]) -> ApiReply:
        """Ask the API.

        Raises:
            CloudStoreUnreachableError: When the API did not answer.
        """

    def change(
        self,
        change: ApiChange,
        url: str,
        params: Mapping[str, str],
        body: Mapping[str, object] | None = None,
    ) -> ApiReply:
        """Send one change to the API, once.

        A silent API may have carried out the change, so the caller asks what is there now and
        never sends the change again.

        Raises:
            CloudStoreUnreachableError: When the API did not answer. The error names no address of
                the request, which may hold a person's (D-770).
        """


class RcloneToken(TokenSource):
    """Reads the token from rclone's configuration of the storage's remote."""

    def __init__(self, control: RcloneCalls, remote: str) -> None:
        """Read the token of one remote.

        Args:
            control: The running rclone's remote control.
            remote: rclone's name of the storage's root, such as «pacha-drive:».
        """
        self._control = control
        self._name = remote.split(":", 1)[0]
        self._remote = remote

    def access_token(self) -> str:
        """Give the access token that rclone keeps in the remote's configuration.

        Returns:
            The token.

        Raises:
            CloudStoreError: When the configuration holds no readable token.
        """
        config = self._control.call("config/get", {"name": self._name})
        try:
            kept = RemoteToken.model_validate(config)
            return AccessToken.model_validate_json(kept.token).access_token
        except ValidationError as error:
            message = f"rclone keeps no readable token for {self._name!r}"
            raise CloudStoreError(message) from error

    def refresh(self) -> None:
        """Make rclone reach the storage, which renews an expired token."""
        self._control.call("operations/about", {"fs": self._remote})


class RequestsApi(ProviderApi):
    """Calls a provider's API through ``requests``, renewing the token once when it expired."""

    def __init__(
        self,
        token: TokenSource,
        session: requests.Session | None = None,
        seconds: float = _TIMEOUT_SECONDS,
    ) -> None:
        """Call with the account's token.

        Args:
            token: The account's token, which rclone keeps.
            session: The HTTP session to reuse; a new one by default.
            seconds: How long to wait for the connection, and then for the answer. An exchange
                waits for a page of a thousand changes; a person who signs in waits less.
        """
        self._token = token
        self._session = requests.Session() if session is None else session
        self._seconds = seconds

    def get(self, url: str, params: Mapping[str, str]) -> ApiReply:
        """Ask the API, and once more with a renewed token when it answers 401.

        Args:
            url: The address.
            params: The query's parameters.

        Returns:
            The status and the JSON object of the answer.

        Raises:
            CloudStoreUnreachableError: When the API did not answer.
        """
        return self._renewing_once("GET", url, params, None)

    def change(
        self,
        change: ApiChange,
        url: str,
        params: Mapping[str, str],
        body: Mapping[str, object] | None = None,
    ) -> ApiReply:
        """Send a change to the API, and once more with a renewed token when it answers 401.

        Args:
            change: What the request does.
            url: The address of what it changes.
            params: The query's parameters.
            body: The JSON object to send; None for a request without one.

        Returns:
            The status and the JSON object of the answer.

        Raises:
            CloudStoreUnreachableError: When the API did not answer.
        """
        try:
            return self._renewing_once(change.value, url, params, body)
        except CloudStoreUnreachableError as error:
            # The error of ``requests`` quotes the address asked. Graph's identifier of an access
            # may hold a person's address, and this text reaches a log (D-770).
            cause = type(error.__cause__ or error).__name__
            message = f"the provider's API gave no answer to a {change.value}: {cause}"
            raise CloudStoreUnreachableError(message) from None

    def _renewing_once(
        self, method: str, url: str, params: Mapping[str, str], body: Mapping[str, object] | None
    ) -> ApiReply:
        """Send a request, and again after a 401, with which the API says that it did nothing."""
        reply = self._send(method, url, params, body)
        if reply.status == _UNAUTHORISED:
            self._token.refresh()
            reply = self._send(method, url, params, body)
        return reply

    def _send(
        self, method: str, url: str, params: Mapping[str, str], body: Mapping[str, object] | None
    ) -> ApiReply:
        headers = {"Authorization": f"Bearer {self._token.access_token()}"}
        try:
            answer = self._session.request(
                method, url, params=dict(params), json=body, headers=headers, timeout=self._seconds
            )
        except requests.RequestException as error:
            raise CloudStoreUnreachableError(str(error)) from error
        return api_reply_of(answer)


class RcloneChanges(StoreChanges):
    """A network drive's listing: rclone lists the folder whole, with each file's time."""

    def __init__(self, control: RcloneCalls, remote: str) -> None:
        """List through rclone.

        Args:
            control: The running rclone's remote control.
            remote: rclone's name of the store's root.
        """
        self._control = control
        self._remote = remote

    def list_whole(self, folder: str) -> WholeList:
        """List every file under the folder by its path inside it, without a mark.

        Args:
            folder: The folder's path from the store's root.

        Returns:
            The files; a network drive keeps no list of changes, so the mark is None.

        Raises:
            CloudStoreError: When rclone answers in a form that PACHA does not read.
        """
        return WholeList(listed=self.list_folder(folder), mark=None)

    def list_folder(self, folder: str) -> FolderItems:
        """List every file under the folder, each identified by its path inside the folder.

        Args:
            folder: The folder's path from the store's root.

        Returns:
            The files, under the empty path as the folder's identifier; none for a missing folder.

        Raises:
            CloudStoreError: When rclone answers in a form that PACHA does not read.
        """
        items = tuple(
            ListedItem(
                item=StoreItemId(listed.path),
                parent=_NETWORK_DRIVE_ROOT,
                name=listed.path,
                folder=False,
                size=listed.size,
                modified=listed.mod_time,
            )
            for listed in rclone_items(self._control, self._remote, folder, files_only=True)
        )
        return FolderItems(root=_NETWORK_DRIVE_ROOT, items=items)

    def identifier_of(self, folder: str) -> StoreItemId:
        """Give the empty path, by which a network drive's listing names the folder listed.

        A network drive names each item by its path, so the folder at a path is always the one
        that its listing names there.

        Args:
            folder: The folder's path from the store's root.

        Returns:
            The empty path.
        """
        del folder  # Each listed folder is named by its own path inside it, the empty path.
        return _NETWORK_DRIVE_ROOT

    def changes_since(self, folder: str, mark: ListingMark) -> ChangeList:
        """Refuse every mark, since a network drive gives none.

        Raises:
            ListingMarkRefusedError: Always, so the folder is listed whole.
        """
        message = f"a network drive keeps no list of changes for {folder!r}, mark {mark!r}"
        raise ListingMarkRefusedError(message)


class GoogleDriveChanges(StoreChanges):
    """Google Drive's listing: a page token, then its changes page by page."""

    def __init__(
        self,
        control: RcloneCalls,
        remote: str,
        api: ProviderApi,
        root: StoreItemId | None = None,
    ) -> None:
        """List through rclone and the Drive API.

        Args:
            control: The running rclone's remote control.
            remote: rclone's name of the store's root.
            api: The Drive API, with the account's token.
            root: The storage's identifier of the store's root. rclone gives an identifier to
                everything under a root and none to the root itself.
        """
        self._control = control
        self._remote = remote
        self._api = api
        self._root = root

    def list_whole(self, folder: str) -> WholeList:
        """Take the page token of now, then list the folder through rclone.

        Args:
            folder: The folder's path from the store's root.

        Returns:
            The items by the storage's identifiers, and the page token.

        Raises:
            CloudStoreError: When the API or rclone did not answer as documented.
        """
        reply = self._api.get(f"{DRIVE_API}changes/startPageToken", {"supportsAllDrives": "true"})
        mark = ListingMark(read_reply(DriveStartToken, reply).start_page_token)
        return WholeList(listed=self.list_folder(folder), mark=mark)

    def list_folder(self, folder: str) -> FolderItems:
        """List the folder through rclone, each item by Drive's identifier.

        Args:
            folder: The folder's path from the store's root.

        Returns:
            The items; none for a missing folder.

        Raises:
            CloudStoreError: When rclone did not answer as documented.
        """
        return identified_items(self._control, self._remote, folder, self._root)

    def identifier_of(self, folder: str) -> StoreItemId | None:
        """Give Drive's identifier of the folder at the path, through rclone.

        Args:
            folder: The folder's path from the store's root.

        Returns:
            The identifier; None when nothing lies at the path.

        Raises:
            CloudStoreError: When rclone did not answer as documented.
        """
        return folder_identifier(self._control, self._remote, folder, self._root)

    def changes_since(self, folder: str, mark: ListingMark) -> ChangeList:
        """List every change since the page token, page by page.

        Args:
            folder: The folder's path from the store's root; Drive lists the account's changes.
            mark: The page token of the last listing.

        Returns:
            The changes, and the new page token.

        Raises:
            ListingMarkRefusedError: When Drive no longer reads the token.
            CloudStoreError: When a page did not arrive.
        """
        del folder  # Drive lists the changes of the whole account; ``listings`` keeps its own.
        changes: list[ItemChange] = []
        token = str(mark)
        while True:
            # Drive leaves out the items of shared drives unless both flags ask for them, and an
            # organisation's folder may lie in a shared drive.
            reply = self._api.get(
                f"{DRIVE_API}changes", {"pageToken": token, **_DRIVE_CHANGE_PARAMS}
            )
            if reply.status in _MARK_REFUSED:
                message = f"Drive refused the page token {token!r}"
                raise ListingMarkRefusedError(message)
            page = read_reply(DriveChangesPage, reply)
            changes.extend(filter(None, map(_drive_change, page.changes)))
            if page.new_start_page_token is not None:
                return ChangeList(
                    changes=tuple(changes), mark=ListingMark(page.new_start_page_token)
                )
            token = str(page.next_page_token)


class OneDriveChanges(StoreChanges):
    """OneDrive's listing: a delta link, then its changes page by page."""

    def __init__(
        self,
        control: RcloneCalls,
        remote: str,
        api: ProviderApi,
        root: StoreItemId | None = None,
    ) -> None:
        """List through rclone and Microsoft Graph.

        Args:
            control: The running rclone's remote control.
            remote: rclone's name of the store's root.
            api: Microsoft Graph, with the account's token.
            root: The storage's identifier of the store's root. rclone gives an identifier to
                everything under a root and none to the root itself.
        """
        self._control = control
        self._remote = remote
        self._api = api
        self._root = root

    def list_whole(self, folder: str) -> WholeList:
        """Take the delta link of now, then list the folder through rclone.

        Args:
            folder: The folder's path from the store's root.

        Returns:
            The items by the storage's identifiers, and the delta link; no link for a folder
            outside the account's own drive, whose changes that delta never names.

        Raises:
            CloudStoreError: When Graph or rclone did not answer as documented.
        """
        # Graph's «token» names where the delta starts, here now; it is no secret.
        latest = {"token": "latest"}  # nosec B105  # A starting point of the delta, no password.
        reply = self._api.get(f"{GRAPH_API}me/drive/root/delta", latest)
        mark = ListingMark(graph_link(read_reply(GraphDeltaStart, reply).delta_link))
        listed = self.list_folder(folder)
        return WholeList(listed=listed, mark=mark if self._in_own_drive(listed.root) else None)

    def list_folder(self, folder: str) -> FolderItems:
        """List the folder through rclone, each item by Graph's identifier.

        Args:
            folder: The folder's path from the store's root.

        Returns:
            The items; none for a missing folder.

        Raises:
            CloudStoreError: When rclone did not answer as documented.
        """
        return identified_items(self._control, self._remote, folder, self._root)

    def identifier_of(self, folder: str) -> StoreItemId | None:
        """Give Graph's identifier of the folder at the path, through rclone.

        Args:
            folder: The folder's path from the store's root.

        Returns:
            The identifier; None when nothing lies at the path.

        Raises:
            CloudStoreError: When rclone did not answer as documented.
        """
        return folder_identifier(self._control, self._remote, folder, self._root)

    def changes_since(self, folder: str, mark: ListingMark) -> ChangeList:
        """Follow the delta link and every next link until Graph gives a new delta link.

        Args:
            folder: The folder's path from the store's root; Graph lists the drive's changes.
            mark: The delta link of the last listing.

        Returns:
            The changes, and the new delta link.

        Raises:
            ListingMarkRefusedError: When Graph answers that the link expired.
            CloudStoreError: When a page did not arrive.
        """
        del folder  # Graph lists the changes of the whole drive; ``listings`` keeps its own.
        changes: list[ItemChange] = []
        link = graph_link(str(mark))
        while True:
            reply = self._api.get(link, {})
            if reply.status in _MARK_REFUSED:
                message = "Microsoft Graph refused the delta link"
                raise ListingMarkRefusedError(message)
            page = read_reply(GraphDeltaPage, reply)
            changes.extend(_graph_change(item) for item in page.items)
            if page.delta_link is not None:
                return ChangeList(
                    changes=tuple(changes), mark=ListingMark(graph_link(page.delta_link))
                )
            link = graph_link(str(page.next_link))

    def _in_own_drive(self, root: StoreItemId | None) -> bool:
        """Tell whether the folder lies in the account's own drive, whose delta names its changes.

        Graph finds an item through «me/drive» only in the account's own drive, so any other
        answer leaves the folder without a mark, and each look lists it whole.
        """
        if root is None:
            return False
        reply = self._api.get(
            f"{GRAPH_API}me/drive/items/{quote(root, safe='')}", {"$select": "id"}
        )
        return reply.status == _OK


def rclone_items(
    control: RcloneCalls, remote: str, folder: str, *, files_only: bool
) -> list[TimedItem]:
    """List the items under a folder through rclone, each with its time and identifier.

    Args:
        control: The running rclone's remote control.
        remote: rclone's name of the store's root.
        folder: The folder's path from the store's root.
        files_only: True to leave the folders out.

    Returns:
        The items, each by its path inside the folder; none when the folder is missing.

    Raises:
        CloudStoreError: When rclone answers in a form that PACHA does not read.
    """
    params = {"fs": remote, "remote": folder, "opt": {"recurse": True, "filesOnly": files_only}}
    try:
        reply = control.call("operations/list", params)
    except StoredFileMissingError:
        return []
    try:
        listed = TimedListing.model_validate(reply).items
    except ValidationError as error:
        message = f"rclone listed {folder} in a form PACHA does not read: {error}"
        raise CloudStoreError(message) from error
    # rclone names each item from the remote's root, and the listing keeps it from the folder.
    prefix = f"{folder}/"
    return [item.model_copy(update={"path": item.path.removeprefix(prefix)}) for item in listed]


def identified_items(
    control: RcloneCalls, remote: str, folder: str, root: StoreItemId | None = None
) -> FolderItems:
    """List a web storage's folder through rclone, each item by the storage's identifier.

    rclone gives each item its path inside the folder, so an item's parent is the item whose
    path holds it, or the folder itself.

    Args:
        control: The running rclone's remote control.
        remote: rclone's name of the store's root.
        folder: The folder's path from the store's root; empty for the root itself.
        root: The storage's identifier of the store's root, where the caller knows it.

    Returns:
        The folder's identifier and its items; no identifier and no item when it is missing.

    Raises:
        CloudStoreError: When rclone gives an item without an identifier.
    """
    listed_folder = folder_identifier(control, remote, folder, root)
    if listed_folder is None:
        return FolderItems(root=None, items=())
    listed = rclone_items(control, remote, folder, files_only=False)
    ids = {item.path: _identifier(item) for item in listed}
    return FolderItems(
        root=listed_folder,
        items=tuple(
            ListedItem(
                item=ids[item.path],
                parent=ids.get(item.path.rpartition("/")[0], listed_folder),
                name=item.path.rpartition("/")[2],
                folder=item.is_dir,
                size=max(item.size, 0),
                modified=item.mod_time,
            )
            for item in listed
        ),
    )


def stored_item(control: RcloneCalls, remote: str, path: str) -> StoreItemId | None:
    """Give rclone's identifier of what lies at a path, from rclone's «operations/stat».

    Args:
        control: The running rclone's remote control.
        remote: rclone's name of the store's root.
        path: The path of the file or folder from the store's root.

    Returns:
        The identifier as rclone writes it, which ``drive_and_item`` splits; None when nothing
        lies at the path.

    Raises:
        StorageTellsNothingError: When rclone answers in a form that PACHA does not read, or gives
            no identifier.
        CloudStoreError: When rclone or the storage does not answer.
    """
    try:
        found = TimedStat.model_validate(
            control.call("operations/stat", {"fs": remote, "remote": path})
        ).item
    except StoredFileMissingError:
        return None
    except ValidationError as error:
        message = f"rclone gave {path} in a form PACHA does not read: {error}"
        raise StorageTellsNothingError(message) from error
    return None if found is None else _rclone_identifier(found)


def drive_and_item(identifier: StoreItemId) -> tuple[str, StoreItemId]:
    """Split rclone's identifier of an item into its drive and the storage's own identifier.

    For example, «b!9x#01J7» of OneDrive gives «b!9x» and «01J7».

    Args:
        identifier: The identifier as rclone writes it.

    Returns:
        The drive, empty where rclone names none, as on Google Drive; then the identifier.
    """
    drive, _, item = identifier.rpartition(_DRIVE_OF_ITEM)
    return drive, StoreItemId(item)


def folder_identifier(
    control: RcloneCalls, remote: str, folder: str, root: StoreItemId | None = None
) -> StoreItemId | None:
    """Give a web storage's identifier of the folder at a path, from rclone's «operations/stat».

    Args:
        control: The running rclone's remote control.
        remote: rclone's name of the store's root.
        folder: The folder's path from the store's root; empty for the root itself.
        root: The storage's identifier of the store's root, where the caller knows it.

    Returns:
        The identifier; None when nothing lies at the path.

    Raises:
        CloudStoreError: When rclone answers in a form that PACHA does not read, or gives the
            folder no identifier.
    """
    if not folder and root is not None:
        return root
    found = stored_item(control, remote, folder)
    return None if found is None else drive_and_item(found)[1]


def _identifier(item: TimedItem) -> StoreItemId:
    return drive_and_item(_rclone_identifier(item))[1]


def _rclone_identifier(item: TimedItem) -> StoreItemId:
    if item.item_id is None:
        message = f"rclone gave {item.path!r} no identifier, which a web storage keeps"
        raise StorageTellsNothingError(message)
    return StoreItemId(item.item_id)


def api_reply_of(answer: requests.Response) -> ApiReply:
    """Take the status and the JSON object of a provider's answer.

    Args:
        answer: The answer, as ``requests`` gives it.

    Returns:
        The same answer, with an empty body when it held no JSON object.
    """
    try:
        body: object = answer.json()
    except requests.JSONDecodeError:
        body = {}
    return ApiReply(answer.status_code, body if isinstance(body, dict) else {})


def read_reply[Reply: BaseModel](form: type[Reply], reply: ApiReply) -> Reply:
    """Read an answer of 200 in its documented form; any other answer is the store's failure.

    Args:
        form: The answer's documented form.
        reply: The answer of the provider's API.

    Returns:
        The answer in that form.

    Raises:
        CloudStoreError: When the API answered with another status or in another form.
    """
    if reply.status != _OK:
        message = f"the provider's API answered {reply.status}: {dict(reply.body)!r}"
        raise CloudStoreError(message)
    try:
        return form.model_validate(dict(reply.body))
    except ValidationError as error:
        message = f"the provider's API answered in a form PACHA does not read: {error}"
        raise CloudStoreError(message) from error


def graph_link(link: str) -> str:
    """Keep the account's token on Microsoft's host: follow only a link of Graph's own address.

    Args:
        link: The address of a next page or of a delta, as Graph gave it.

    Returns:
        The same address.

    Raises:
        CloudStoreError: When the address leaves Graph.
    """
    if not link.startswith(GRAPH_API):
        message = f"Microsoft Graph gave a link outside its address: {link!r}"
        raise CloudStoreError(message)
    return link


def _drive_change(change: DriveChange) -> ItemChange | None:
    """Read one change of Drive; None for the change of a shared drive, which names no file."""
    if change.file_id is None:
        return None
    item = StoreItemId(change.file_id)
    file = change.file
    if change.removed or file is None or file.trashed:
        return ItemChange(item=item, listed=None)
    return ItemChange(
        item=item,
        listed=ListedItem(
            item=item,
            parent=StoreItemId(file.parents[0]) if file.parents else None,
            name=file.name,
            folder=file.mime_type == DRIVE_FOLDER,
            size=int(file.size),
            modified=file.modified_time,
        ),
    )


def _graph_change(entry: GraphItem) -> ItemChange:
    """Read one item of a delta page of Microsoft Graph."""
    item = StoreItemId(entry.item_id)
    if isinstance(entry, GraphDeleted):
        return ItemChange(item=item, listed=None)
    folder = entry.folder is not None
    parent = None if entry.parent is None else entry.parent.item_id
    return ItemChange(
        item=item,
        listed=ListedItem(
            item=item,
            parent=None if parent is None else StoreItemId(parent),
            name=entry.name,
            folder=folder,
            size=0 if folder else entry.size,
            modified=entry.modified,
        ),
    )
