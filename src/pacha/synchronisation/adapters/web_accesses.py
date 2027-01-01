"""Who can open a folder of Google Drive or OneDrive, read and changed through each storage's API.

The access check of a coordinator's computer reads who can open each folder of the organisation
and removes at once what no role explains (UC-10 E10, D-595, D-877). ``GoogleDriveAccesses`` and
``OneDriveAccesses`` do so for one folder each, with the account's token that rclone keeps. They
also share the folder with a member (UC-36 main-create.2). The following rules hold on both:

- A change that finds the storage silent may have happened. PACHA then reads the accesses again and
  never sends the change twice, so nobody receives an access or a message of the storage twice.
- Where the storage keeps an access, the removal says so, and the alert names it. In a person's own
  drive with «editors can share» off, Google lets only the folder's owner change its accesses.
  Another coordinator's computer then changes nothing and leaves the folder to the owner's (D-933).
- No reading names who gave an access. The signed record of a removal would keep her address even
  after her erasure (D-770).
- No error quotes an answer, which holds people's addresses, because an error reaches a log.

The requests and the answers come from the storages' public documents, read on 31 December 2026 and
1 January 2027:

- developers.google.com/workspace/drive/api describes «permissions», «permissionDetails»,
  «writersCanShare» and the reasons of each error. Its guide of roles calls «writer» of a shared
  drive Contributor, who adds and changes files and deletes none (D-1023), and lets only an
  «organizer» change the drive's members.
- learn.microsoft.com/graph/api describes «permissions» and «invite» of an item, and the
  «revokeGrants» of a link. Graph gives every access to the item's owner alone, and to any other
  caller only her own.
"""

from collections.abc import Iterator, Mapping
from enum import StrEnum
from typing import Final, Protocol
from urllib.parse import quote

from pydantic import BaseModel, ValidationError

from pacha.shared_kernel.identifiers import StorageAccountId
from pacha.synchronisation.adapters.provider_replies import (
    DriveOfFolder,
    DrivePermission,
    DrivePermissionsPage,
    DriveSharing,
    GraphDrive,
    GraphGrantee,
    GraphPermission,
    GraphPermissionsPage,
    ProviderError,
)
from pacha.synchronisation.adapters.store_changes import (
    DRIVE_API,
    GRAPH_API,
    ApiChange,
    ApiReply,
    ProviderApi,
    graph_link,
    read_reply,
)
from pacha.synchronisation.ports import (
    CloudStoreError,
    CloudStoreRefusedError,
    CloudStoreTokenRefusedError,
    CloudStoreUnreachableError,
    FolderAccess,
    FolderAccessId,
    StoredFileMissingError,
)
from pacha.synchronisation.records import Audience


class DriveRole(StrEnum):
    """The roles of Drive with which an account adds and changes files, by Google's own names."""

    OWNER = "owner"
    """The owner of a folder in a person's own drive."""
    MANAGER = "organizer"
    """A member of a shared drive who also changes its members, as a coordinator does (D-878)."""
    CONTENT_MANAGER = "fileOrganizer"
    """A member of a shared drive who deletes files too."""
    CONTRIBUTOR = "writer"
    """Adds and changes files, and in a shared drive deletes none (D-1023)."""


_AUDIENCES: Final[Mapping[str, Audience]] = {
    # Drive's «type» of a permission.
    "user": Audience.ACCOUNT,
    "group": Audience.GROUP,
    "domain": Audience.GROUP,
    "anyone": Audience.ANYONE,
    # Graph's «scope» of a link.
    "anonymous": Audience.ANYONE,
    "organization": Audience.GROUP,
}
"""Who each kind of permission opens a folder to; a new kind adds one row (C13 of D-1066)."""

_UNLISTED: Final = Audience.GROUP
"""The audience of a kind without a row, which admits accounts that PACHA cannot list.

The check therefore keeps such a kind out of the coordinators' folder and the third folder."""

_ALL_DRIVES: Final = {"supportsAllDrives": "true"}
"""Drive finds an item of a shared drive only when the request says that PACHA knows of them."""

_PERMISSION_QUESTION: Final = {
    **_ALL_DRIVES,
    "pageSize": "100",
    "fields": (
        "nextPageToken,permissions(id,type,role,emailAddress,domain,deleted,view,"
        "permissionDetails(permissionType,inheritedFrom))"
    ),
}

_COVERED_BY: Final[Mapping[DriveRole, frozenset[DriveRole]]] = {
    DriveRole.CONTRIBUTOR: frozenset(DriveRole),
    DriveRole.MANAGER: frozenset({DriveRole.MANAGER}),
}
"""The roles of Drive that already give what each role that PACHA gives would.

An account that can only read or comment holds no role of ``DriveRole``, so a share still fails
for it."""

_CERTAIN_PEOPLE: Final = "users"
"""The scope of a Graph link that admits only the people whom it lists."""

_GRAPH_WRITES: Final = frozenset({"write", "owner"})
"""The roles of Graph with which an account adds and changes files."""

_DONE: Final = frozenset({200, 204})
"""What a storage answers to a request it carried out: 204 to a removal, whose answer is empty."""

_FAILURES: Final[Mapping[int, type[CloudStoreError]]] = {
    # Graph answers 207 when it did not invite the one account that PACHA named.
    207: CloudStoreRefusedError,
    400: CloudStoreRefusedError,
    401: CloudStoreTokenRefusedError,
    403: CloudStoreRefusedError,
    404: StoredFileMissingError,
}
"""What each status means; any other, such as 429 or 500, waits for the next exchange."""

_TOO_MANY_REQUESTS: Final = frozenset(
    {
        "dailyLimitExceeded",
        "rateLimitExceeded",
        "sharingRateLimitExceeded",
        "userRateLimitExceeded",
    }
)
"""The reasons with which Drive answers 403 to a request that it would accept later."""


class FolderAccesses(Protocol):
    """Reads and changes who can open one folder of a web storage."""

    def read(self) -> list[FolderAccess]:
        """List every access that the storage reports for the folder.

        Raises:
            CloudStoreRefusedError: When the storage keeps the list from this account.
            CloudStoreError: When the storage did not answer, or answered in another form.
        """

    def remove(self, access: FolderAccess) -> bool:
        """Remove an access that the folder gives; False when the storage keeps it.

        Raises:
            CloudStoreError: When the storage did not tell whether the access is gone.
        """

    def remove_from_drive(self, access: FolderAccess) -> bool:
        """Take the holder of an access out of the shared drive that holds the folder.

        Returns:
            True when she is no member of a shared drive; False when the storage keeps her.

        Raises:
            CloudStoreError: When the storage did not tell whether the membership is gone.
        """

    def lock_sharing(self) -> bool:
        """Turn off «editors can share»; False when no such setting was on.

        Raises:
            CloudStoreError: When the setting stays on, or the storage did not answer.
        """

    def share(self, account: StorageAccountId) -> bool:
        """Let an account add and change files in the folder.

        Returns:
            True once it can; False where this computer's account leaves the folder to its owner.

        Raises:
            CloudStoreRefusedError: When the storage refuses, so a coordinator must share the
                folder in the storage itself.
            CloudStoreError: When the storage did not answer.
        """

    def add_drive_member(self, account: StorageAccountId) -> bool:
        """Make an account a manager of the shared drive that holds the folder.

        Returns:
            True once the account is a manager; False when no shared drive holds the folder.

        Raises:
            CloudStoreRefusedError: When the storage refuses.
            CloudStoreError: When the storage did not answer.
        """


class GoogleDriveAccesses(FolderAccesses):
    """Who can open one folder of Google Drive, in a person's drive or in a shared one."""

    def __init__(self, api: ProviderApi, address: str) -> None:
        """Serve one folder.

        Args:
            api: The Drive API, with the account's token.
            address: The folder's address in the API, which ends in its identifier.
        """
        self._api = api
        self._address = address

    def read(self) -> list[FolderAccess]:
        """List every access, page by page.

        Returns:
            The accesses, those that the folder's shared drive gives its members included.

        Raises:
            CloudStoreError: When a page did not arrive as documented.
        """
        return [
            FolderAccess(
                access=FolderAccessId(entry.permission),
                audience=_AUDIENCES.get(entry.kind, _UNLISTED),
                account=_account(entry.email or entry.domain),
                owner=entry.role == DriveRole.OWNER,
            )
            for entry in self._permissions(self._address)
            if entry.opens_the_folder
        ]

    def remove(self, access: FolderAccess) -> bool:
        """Remove an access that the folder gives.

        Drive changes an inherited access only where it was given. ``remove_from_drive`` ends the
        one that a membership gives. One that a folder above gives stays, since that folder may
        hold more than the organisation's files.

        Args:
            access: The access, as ``read`` reported it.

        Returns:
            True when no folder gives the access, also when somebody else removed it first.

        Raises:
            CloudStoreError: When Drive did not tell whether the access is gone.
        """
        if not self._folder_gives(access.access):
            return True
        failure = self._failed_removal(self._address, access.access)
        return failure is None or not self._folder_gives(access.access)

    def remove_from_drive(self, access: FolderAccess) -> bool:
        """Take the holder of an access out of the shared drive that holds the folder.

        Args:
            access: The access, as ``read`` reported it.

        Returns:
            True when no membership gives the access, as in a person's own drive.

        Raises:
            CloudStoreError: When Drive did not tell whether the membership is gone.
        """
        drive = self._drive_of_member(access.access)
        if drive is None:
            return True
        failure = self._failed_removal(_drive_address(drive), access.access)
        return failure is None or self._drive_of_member(access.access) is None

    def lock_sharing(self) -> bool:
        """Turn the folder's «editors can share» off, if it is on (D-933).

        Returns:
            True when the setting was on and is now off; False when it was off already, or when
            the folder lies in a shared drive, which has no such setting.

        Raises:
            CloudStoreRefusedError: When Drive keeps the setting on, as for an account that is not
                the folder's owner.
            CloudStoreError: When Drive did not answer.
        """
        if not self._editors_can_share():
            return False
        failure = _failure_of(
            self._api, ApiChange.PATCH, self._address, _ALL_DRIVES, {"writersCanShare": False}
        )
        if failure is not None and self._editors_can_share():
            raise failure
        return True

    def share(self, account: StorageAccountId) -> bool:
        """Make an account a Contributor of the folder, whose role Drive calls «writer».

        Drive writes to the person, as it does whenever somebody shares a folder with her.

        Args:
            account: The account's address.

        Returns:
            True, once the account can add and change files, as one that could before.

        Raises:
            CloudStoreRefusedError: When Drive refuses, as for an address without an account.
            CloudStoreError: When Drive did not answer.
        """
        return self._give(self._address, DriveRole.CONTRIBUTOR, account)

    def add_drive_member(self, account: StorageAccountId) -> bool:
        """Make an account a manager, Drive's «organizer», of the shared drive with the folder.

        Only a manager changes the drive's members and deletes for good, so a coordinator needs
        this role, and nobody else becomes a member (D-878).

        Args:
            account: The account's address.

        Returns:
            True once the account is a manager; False for a folder of a person's own drive.

        Raises:
            CloudStoreRefusedError: When Drive refuses, as for an account that is no manager.
            CloudStoreError: When Drive did not answer.
        """
        reply = self._api.get(self._address, {**_ALL_DRIVES, "fields": "driveId"})
        drive = _read(DriveOfFolder, reply).drive
        return drive is not None and self._give(_drive_address(drive), DriveRole.MANAGER, account)

    def _give(self, address: str, role: DriveRole, account: StorageAccountId) -> bool:
        body = {"type": "user", "role": role.value, "emailAddress": account}
        failure = _failure_of(
            self._api, ApiChange.POST, f"{address}/permissions", _ALL_DRIVES, body
        )
        if failure is not None and not any(
            _is(account, entry.email) and entry.role in _COVERED_BY[role]
            for entry in self._permissions(address)
            if entry.opens_the_folder
        ):
            raise failure
        return True

    def _editors_can_share(self) -> bool:
        reply = self._api.get(self._address, {**_ALL_DRIVES, "fields": "writersCanShare"})
        return _read(DriveSharing, reply).editors_can_share is True

    def _failed_removal(self, place: str, access: FolderAccessId) -> CloudStoreError | None:
        """Remove an access where it was given, and give what kept Drive from confirming it."""
        url = f"{place}/permissions/{_quoted(access)}"
        return _failure_of(self._api, ApiChange.DELETE, url, _ALL_DRIVES)

    def _folder_gives(self, access: FolderAccessId) -> bool:
        kept = self._permission(access)
        return kept is not None and kept.comes_from_a_folder

    def _drive_of_member(self, access: FolderAccessId) -> str | None:
        """Give the shared drive whose membership gives an access; None when none does."""
        kept = self._permission(access)
        return None if kept is None else kept.comes_from_drive

    def _permission(self, access: FolderAccessId) -> DrivePermission | None:
        entries = self._permissions(self._address)
        return next((entry for entry in entries if entry.permission == access), None)

    def _permissions(self, address: str) -> Iterator[DrivePermission]:
        question = dict(_PERMISSION_QUESTION)
        while True:
            page = _read(
                DrivePermissionsPage, self._api.get(f"{address}/permissions", dict(question))
            )
            yield from page.permissions
            if page.next_page_token is None:
                return
            question["pageToken"] = page.next_page_token


class OneDriveAccesses(FolderAccesses):
    """Who can open one folder of OneDrive."""

    def __init__(self, api: ProviderApi, address: str) -> None:
        """Serve one folder.

        Args:
            api: Microsoft Graph, with the account's token.
            address: The folder's address in Graph, by its drive and its identifier.
        """
        self._api = api
        self._address = address

    def read(self) -> list[FolderAccess]:
        """List every access, page by page.

        Returns:
            The accesses. A link for certain people gives one access for each of them, all under
            the link's identifier. Graph gives the whole list to the folder's owner alone.

        Raises:
            CloudStoreError: When a page did not arrive as documented.
        """
        return [access for entry in self._permissions() for access in _graph_accesses(entry)]

    def remove(self, access: FolderAccess) -> bool:
        """Remove an access from the folder, and no other access.

        A link for certain people opens the folder to each of them, members included. PACHA takes
        the one person out of it with Graph's «revokeGrants» and deletes a link only once it lists
        nobody but her. An account that Graph now gives without its address may be another
        person's, so such a link stays too. When Graph refuses to take her out, she stays on the
        link and the alert names her, because deleting the link would shut out the members whom it
        admits (UC-10 E10.2).

        Args:
            access: The access, as ``read`` reported it.

        Returns:
            True when the access is gone, also when somebody else removed it first. False when
            Graph keeps it, as an access that a folder above gives, or when others share the link
            with a group whose address Graph left out.

        Raises:
            CloudStoreError: When Graph did not tell whether the access is gone.
        """
        entry = self._entry_of(access)
        if entry is None:
            return True
        url = f"{self._address}/permissions/{_quoted(access.access)}"
        if entry.scope == _CERTAIN_PEOPLE and _graph_accesses(entry) != [access]:
            if access.account is None:
                # «revokeGrants» names the one to take out by an address.
                return False
            grantees = {"grantees": [{"email": access.account}]}
            failure = _failure_of(self._api, ApiChange.POST, f"{url}/revokeGrants", {}, grantees)
        else:
            failure = _failure_of(self._api, ApiChange.DELETE, url, {})
        return failure is None or self._entry_of(access) is None

    def remove_from_drive(self, access: FolderAccess) -> bool:
        """Change nothing, since OneDrive has no shared drive.

        Returns:
            True, since nobody is a member.
        """
        del access  # No membership gives it.
        return True

    def lock_sharing(self) -> bool:
        """Change nothing, since OneDrive has no «editors can share» on a folder.

        Returns:
            False.
        """
        return False

    def share(self, account: StorageAccountId) -> bool:
        """Give an account the role «write» on the folder, which it opens signed in.

        Graph writes to the person only when a request asks for it, and PACHA leaves that message
        at the storage's default.

        Only the folder's owner shares it. Graph gives any other caller no access but her own, so
        another coordinator's computer would take every member for one who lacks the folder.

        Args:
            account: The account's address.

        Returns:
            True once the account can add and change files, as one that could before; False for a
            caller who is not the folder's owner.

        Raises:
            CloudStoreRefusedError: When Graph refuses the account.
            CloudStoreError: When Graph did not answer.
        """
        if not self._lies_in_own_drive():
            return False
        body = {"recipients": [{"email": account}], "requireSignIn": True, "roles": ["write"]}
        failure = _failure_of(self._api, ApiChange.POST, f"{self._address}/invite", {}, body)
        if failure is not None and not any(
            _is(account, access.account)
            for entry in self._permissions()
            if _GRAPH_WRITES.intersection(entry.roles)
            for access in _graph_accesses(entry)
        ):
            raise failure
        return True

    def add_drive_member(self, account: StorageAccountId) -> bool:
        """Change nothing, since OneDrive has no shared drive.

        Returns:
            False.
        """
        del account  # No drive takes it as a member.
        return False

    def _lies_in_own_drive(self) -> bool:
        """Tell whether the folder lies in the OneDrive of the account that asks.

        A personal OneDrive does not document an owner's entry among the accesses, so the drives
        are compared. Their identifiers are compared without case, which Graph does not promise.
        """
        reply = self._api.get(f"{GRAPH_API}me/drive", {"$select": "id,driveType"})
        own = _quoted(_read(GraphDrive, reply).drive)
        return self._address.casefold().startswith(f"{GRAPH_API}drives/{own}/".casefold())

    def _entry_of(self, access: FolderAccess) -> GraphPermission | None:
        """Find the entry that gives an access now; None once none does."""
        return next((entry for entry in self._permissions() if _gives(entry, access)), None)

    def _permissions(self) -> Iterator[GraphPermission]:
        link: str | None = f"{self._address}/permissions"
        while link is not None:
            page = _read(GraphPermissionsPage, self._api.get(link, {}))
            yield from page.permissions
            link = None if page.next_link is None else graph_link(page.next_link)


def _drive_address(drive: str) -> str:
    """Give the address of a shared drive, whose members Drive lists as a file's accesses."""
    return f"{DRIVE_API}files/{_quoted(drive)}"


def _quoted(identifier: str) -> str:
    """Write an identifier into an address, where no sign of it may end its part."""
    return quote(identifier, safe="")


def _account(address: str | None) -> StorageAccountId | None:
    """Give the account of an address; None for none, which a storage may also write as empty."""
    return StorageAccountId(address) if address else None


def _is(account: StorageAccountId, address: str | None) -> bool:
    """Tell whether an address is the account's; storages compare addresses without case."""
    return address is not None and address.casefold() == account.casefold()


def _gives(entry: GraphPermission, access: FolderAccess) -> bool:
    """Tell whether an entry of Graph gives, or may give, an access that PACHA read before.

    A link for certain people outlives the removal of one of them, so the entry's identifier is not
    enough, and PACHA looks for the holder among those whom the entry admits now.
    """
    return entry.permission == access.access and any(
        _may_be_the_same(access, listed) for listed in _graph_accesses(entry)
    )


def _may_be_the_same(before: FolderAccess, now: FolderAccess) -> bool:
    """Tell whether two readings of one entry may name the same holder.

    Graph may give an address in one answer and leave it out of another. The access would then pass
    for a removed one, and the alert would say so while it still opens the folder.
    """
    if before.audience is not now.audience:
        return False
    return before.account is None or now.account is None or _is(before.account, now.account)


def _graph_accesses(entry: GraphPermission) -> list[FolderAccess]:
    """Read one entry of Graph: the access of its one holder, or what a link opens."""
    scope = entry.scope
    if scope is None:
        return [_held_by_one(entry)]
    if scope == "existingAccess":
        # The link admits only those whom another access admits already.
        return []
    if scope == _CERTAIN_PEOPLE:
        return [_held_by(entry, each) for each in entry.people]
    return [_held(entry, _AUDIENCES.get(scope, _UNLISTED), None)]


def _held_by_one(entry: GraphPermission) -> FolderAccess:
    """Read the access of the one account or group that holds an entry.

    Graph names nobody until somebody accepts the invitation. From then on it may give the holder
    by name alone, and the invitation still holds the address that the folder was shared with.
    """
    invited = None if entry.invitation is None else entry.invitation.email
    if entry.grantee is None and entry.invitation is not None:
        return _held(entry, Audience.ACCOUNT, invited)
    return _held_by(entry, entry.grantee or GraphGrantee(), invited)


def _held_by(
    entry: GraphPermission, grantee: GraphGrantee, invited: str | None = None
) -> FolderAccess:
    """Read the access of one grantee, by the address invited where Graph gives no other."""
    audience = Audience.ACCOUNT if grantee.is_person else Audience.GROUP
    return _held(entry, audience, grantee.address or invited)


def _held(entry: GraphPermission, audience: Audience, address: str | None) -> FolderAccess:
    return FolderAccess(
        access=FolderAccessId(entry.permission),
        audience=audience,
        account=_account(address),
        owner="owner" in entry.roles,
    )


def _failure_of(
    api: ProviderApi,
    change: ApiChange,
    url: str,
    params: Mapping[str, str],
    body: Mapping[str, object] | None = None,
) -> CloudStoreError | None:
    """Send one change, and give what kept the storage from confirming it; None for a success."""
    try:
        reply = api.change(change, url, params, body)
    except CloudStoreError as error:
        return error
    return None if reply.status in _DONE else _refusal(reply)


def _read[Reply: BaseModel](form: type[Reply], reply: ApiReply) -> Reply:
    """Read an answer about a folder's accesses, whose error quotes no address."""
    if reply.status not in _DONE:
        raise _refusal(reply)
    return read_reply(form, reply)


def _refusal(reply: ApiReply) -> CloudStoreError:
    """Give the error of a failed answer, which names its status and the storage's code alone.

    The storage's own message may quote the address of the account that PACHA asked for (D-770).
    """
    try:
        reason = ProviderError.model_validate(dict(reply.body)).reason
    except ValidationError:
        reason = "no code"
    message = f"the storage answered {reply.status}, {reason}, about a folder's accesses"
    if reason in _TOO_MANY_REQUESTS:
        return CloudStoreUnreachableError(message)
    return _FAILURES.get(reply.status, CloudStoreUnreachableError)(message)
