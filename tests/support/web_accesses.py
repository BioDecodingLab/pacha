"""Google Drive and OneDrive as their documentation describes who can open a folder.

The agents hold no account of Google or Microsoft (choice 6 of the test strategy), so two fakes
play the storages' side of «permissions». Each keeps the accesses of a few folders, answers page
by page and gives only the fields that PACHA asks for, as the real one does. A test may make a
fake refuse a change, or fall silent before or after it carried the change out. Every person,
account and identifier is invented (D-1082).
"""

import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import Enum, auto
from typing import Final, cast
from urllib.parse import unquote, urlsplit

from pacha.synchronisation.adapters.named_folder_store import NamedFolderStore
from pacha.synchronisation.adapters.rclone import RcloneControl, RcloneStorageProvider
from pacha.synchronisation.adapters.signed_in_store import SignedInStore
from pacha.synchronisation.adapters.store_changes import (
    DRIVE_API,
    GRAPH_API,
    ApiChange,
    ApiReply,
    ProviderApi,
)
from pacha.synchronisation.folder_paths import WholeFolder
from pacha.synchronisation.ports import CloudStoreUnreachableError
from tests.support.network_drive import FakeNetworkDrives
from tests.support.rclones import listening_at

type Entry = dict[str, object]
"""One entry of «permissions», in the storage's own form."""

type Sent = tuple[ApiChange, str, Mapping[str, str], Mapping[str, object] | None]
"""One change that PACHA sent: what it does, its address, its parameters and its body."""

FOLDER: Final = "1AbC"
"""The identifier of the folder that the unit tests ask about."""

GRAPH_DRIVE: Final = "b!9x"
"""The identifier of the invented OneDrive that holds every folder of its fake."""


class Silence(Enum):
    """When a storage stops answering a change."""

    BEFORE = auto()
    """The change never happened."""
    AFTER = auto()
    """The storage carried the change out, and its answer was lost."""


class SilentError(CloudStoreUnreachableError):
    """The error of a fake that stopped answering."""


def drive_entry(
    kind: str, address: str | None = None, role: str = "writer", **more: object
) -> Entry:
    """Write an entry of Drive's «permissions», which Drive names after its holder.

    Args:
        kind: Drive's «type», such as «user».
        address: The account's or the group's address; None for a link.
        role: Drive's «role».
        **more: Any other field, by Drive's own name.

    Returns:
        The entry.
    """
    entry: Entry = {"id": f"p-{address or kind}", "type": kind, "role": role, **more}
    return entry if address is None else {**entry, "emailAddress": address}


def graph_entry(address: str, role: str = "write") -> Entry:
    """Write a person's entry of Graph's «permissions», as Graph documents an accepted invitation.

    The holder comes by name alone, and the invitation holds the address.

    Args:
        address: The address that the folder was shared with.
        role: Graph's role.

    Returns:
        The entry.
    """
    name = {"id": "7", "displayName": "An invented name"}
    return {
        "id": f"p-{address}",
        "roles": [role],
        "grantedToV2": {"user": name, "siteUser": {**name, "loginName": name["displayName"]}},
        "invitation": {"email": address, "signInRequired": True},
    }


def graph_owner(address: str) -> Entry:
    """Write the owner's entry of Graph's «permissions», with the address that Graph may give.

    Args:
        address: The owner's address.

    Returns:
        The entry. Nobody invited the owner, so it holds no invitation.
    """
    person = {"displayName": "An invented name", "email": address}
    return {"id": f"p-{address}", "roles": ["owner"], "grantedToV2": {"user": person}}


def graph_link_entry(name: str, scope: str | None, *people: str) -> Entry:
    """Write a link's entry of Graph's «permissions».

    Args:
        name: What tells the link from another.
        scope: Graph's «scope»; None to leave it out, as Graph does for some links.
        *people: The addresses of those whom the link admits.

    Returns:
        The entry.
    """
    link = {"type": "edit"} if scope is None else {"type": "edit", "scope": scope}
    entry: Entry = {"id": f"link-{name}", "roles": ["write"], "link": link}
    admitted = [
        {"user": {"id": _identifier_of(each), "displayName": "x", "email": each}} for each in people
    ]
    return {**entry, "grantedToIdentitiesV2": admitted} if admitted else entry


@dataclass
class FakeStorageApi(ProviderApi):
    """What both fakes share: the entries of each folder, the pages and the failures.

    Attributes:
        entries: The entries that each folder or shared drive itself holds, by its identifier.
        page_size: How many entries a page holds.
        silence: When the storage falls silent on a change; None while it answers.
        reads_after: How many readings the storage still answers; None for all of them.
        sent: Each change that PACHA sent, with its address, its parameters and its body, in
            order.
    """

    entries: dict[str, list[Entry]] = field(default_factory=dict)
    page_size: int = 2
    silence: Silence | None = None
    reads_after: int | None = None
    sent: list[Sent] = field(default_factory=list)

    def get(self, url: str, params: Mapping[str, str]) -> ApiReply:
        """Answer a reading, unless the storage answers no more."""
        if self.reads_after == 0:
            message = "the storage gave no answer to a reading"
            raise SilentError(message)
        if self.reads_after is not None:
            self.reads_after -= 1
        return self.answer(url, params)

    def change(
        self,
        change: ApiChange,
        url: str,
        params: Mapping[str, str],
        body: Mapping[str, object] | None = None,
    ) -> ApiReply:
        """Carry a change out and answer, unless the storage falls silent before or after it."""
        self.sent.append((change, url, params, body))
        message = "the storage gave no answer to a change"
        if self.silence is Silence.BEFORE:
            raise SilentError(message)
        reply = self.carry_out(change, url, params, body or {})
        if self.silence is Silence.AFTER:
            raise SilentError(message)
        return reply

    def answer(self, url: str, params: Mapping[str, str]) -> ApiReply:
        """Answer a reading in the storage's own form."""
        raise NotImplementedError

    def carry_out(
        self, change: ApiChange, url: str, params: Mapping[str, str], body: Mapping[str, object]
    ) -> ApiReply:
        """Carry a change out as the storage would."""
        raise NotImplementedError

    def held(self, item: str) -> set[str]:
        """Give the identifier of each entry that a folder or a shared drive itself holds."""
        return {str(entry["id"]) for entry in self.entries.get(item, [])}

    def without(self, item: str, permission: str) -> bool:
        """Take an entry out of a folder or a shared drive, and say whether it was there."""
        held = self.entries.get(item, [])
        left = [entry for entry in held if entry["id"] != permission]
        self.entries[item] = left
        return len(left) < len(held)


def refusal(status: int, reason: str) -> ApiReply:
    """Write a failed answer of Drive, whose message quotes an address as a real one may."""
    quoted = "The address iker@example.org has no account."
    return ApiReply(
        status,
        {"error": {"code": status, "message": quoted, "errors": [{"reason": reason}]}},
    )


@dataclass
class FakeGoogleDrive(FakeStorageApi):
    """Google Drive's «files» and «permissions».

    Attributes:
        drives: The shared drive that holds a folder, by the folder's identifier.
        above: The entries that a folder above gives to the folders of a shared drive.
        editors_can_share: The folders of a person's own drive whose editors may share them.
        refuses: The answer to every change, for an account that lacks the right; None for one
            that has it.
    """

    drives: dict[str, str] = field(default_factory=dict)
    above: list[Entry] = field(default_factory=list)
    editors_can_share: set[str] = field(default_factory=set)
    refuses: ApiReply | None = None

    def answer(self, url: str, params: Mapping[str, str]) -> ApiReply:
        """Answer «files/{id}» or a page of its «permissions», with the fields asked alone."""
        item, *part = _parts(url, f"{DRIVE_API}files/")
        asked = set(re.findall(r"\w+", params["fields"]))
        if params.get("supportsAllDrives") != "true":
            return refusal(404, "notFound")
        if part != ["permissions"]:
            own = {} if item in self.drives else {"writersCanShare": item in self.editors_can_share}
            held = {"driveId": self.drives[item]} if item in self.drives else {}
            return ApiReply(200, _only(asked, {"id": item, **own, **held}))
        start = int(params.get("pageToken", "0"))
        entries = self._effective(item)
        page = {"permissions": entries[start : start + self.page_size]}
        more = start + self.page_size < len(entries)
        token = {"nextPageToken": str(start + self.page_size)} if more else {}
        return ApiReply(200, _only(asked, {**page, **token}))

    def carry_out(
        self, change: ApiChange, url: str, params: Mapping[str, str], body: Mapping[str, object]
    ) -> ApiReply:
        """Add or remove an entry, or set «writersCanShare»."""
        item, *part = _parts(url, f"{DRIVE_API}files/")
        if self.refuses is not None:
            return self.refuses
        if params.get("supportsAllDrives") != "true":
            return refusal(404, "notFound")
        match change, part:
            case ApiChange.DELETE, ["permissions", permission]:
                return self._remove(item, permission)
            case ApiChange.PATCH, []:
                if body == {"writersCanShare": False}:
                    self.editors_can_share.discard(item)
                return ApiReply(200, {"id": item})
            case ApiChange.POST, ["permissions"]:
                address = str(body["emailAddress"])
                added = drive_entry(str(body["type"]), address, str(body["role"]))
                self.entries.setdefault(item, []).append(added)
                return ApiReply(200, {"id": added["id"]})
        return refusal(404, "notFound")

    def _remove(self, item: str, permission: str) -> ApiReply:
        """Remove an entry that the folder or the drive itself holds, but never an owner's."""
        entry = next((each for each in self._effective(item) if each["id"] == permission), None)
        if entry is None:
            return refusal(404, "notFound")
        if entry["role"] == "owner":
            return refusal(403, "insufficientFilePermissions")
        if not self.without(item, permission):
            return refusal(403, "cannotModifyInheritedTeamDrivePermission")
        return ApiReply(204, {})

    def _effective(self, item: str) -> list[Entry]:
        """List who can open a folder, each account once with every source of its access."""
        drive = self.drives.get(item)
        if drive is None:
            return self.entries.get(item, [])
        sources = (
            (self.entries.get(item, []), {"permissionType": "file", "inherited": False}),
            (self.above, {"permissionType": "file", "inherited": True, "inheritedFrom": "above"}),
            (
                self.entries.get(drive, []),
                {"permissionType": "member", "inherited": True, "inheritedFrom": drive},
            ),
        )
        listed: dict[object, Entry] = {}
        for entries, source in sources:
            for entry in entries:
                known = listed.setdefault(entry["id"], {**entry, "permissionDetails": []})
                cast("list[object]", known["permissionDetails"]).append(source)
        return list(listed.values())


@dataclass
class FakeOneDrive(FakeStorageApi):
    """Microsoft Graph's «permissions», «invite» and «revokeGrants» of the folders of one drive.

    Attributes:
        above: The entries that a folder above gives to every folder.
        invited: The status with which Graph answers an invitation.
        revoked: The status with which Graph answers the request to take a person out of a link.
        own_drive: The drive of the account that asks; another one than ``GRAPH_DRIVE`` for a
            caller who does not own the folders. Graph promises no case for an identifier, so this
            one and the folders' addresses differ in theirs.
        asked_for_own_drive: How many times PACHA asked for that drive.
    """

    above: list[Entry] = field(default_factory=list)
    invited: int = 200
    revoked: int = 200
    own_drive: str = GRAPH_DRIVE.upper()
    asked_for_own_drive: int = 0

    def answer(self, url: str, params: Mapping[str, str]) -> ApiReply:
        """Answer a page of an item's «permissions», with the link of the next one."""
        if url == f"{GRAPH_API}me/drive":
            self.asked_for_own_drive += 1
            return ApiReply(200, _only(set(params["$select"].split(",")), _own(self.own_drive)))
        address, _, start = url.partition("?$skiptoken=")
        item, part = _item_of_graph(address)
        assert part == ["permissions"], url
        entries = [*self.entries.get(item, []), *self.above]
        end = int(start or 0) + self.page_size
        link = {"@odata.nextLink": f"{address}?$skiptoken={end}"} if end < len(entries) else {}
        return ApiReply(200, {"value": entries[int(start or 0) : end], **link})

    def carry_out(
        self, change: ApiChange, url: str, params: Mapping[str, str], body: Mapping[str, object]
    ) -> ApiReply:
        """Invite an account, remove an entry or take a person out of a link."""
        del params  # PACHA sends Graph none with a change.
        item, part = _item_of_graph(url)
        match change, part:
            case ApiChange.POST, ["invite"]:
                return self._invite(item, _address_in(body["recipients"]))
            case ApiChange.POST, ["permissions", link, "revokeGrants"]:
                return self._revoke(item, link, _address_in(body["grantees"]))
            case ApiChange.DELETE, ["permissions", permission]:
                return self._remove(item, permission)
        return _graph_refusal(404, "itemNotFound")

    def _invite(self, item: str, address: str) -> ApiReply:
        if self.invited == 200:
            invited = graph_entry(address)
            self.entries.setdefault(item, []).append(invited)
            return ApiReply(200, {"value": [invited]})
        failed = {"code": "notAllowed", "message": f"{address} has no account"}
        return ApiReply(self.invited, {"value": [{"error": failed}]})

    def _revoke(self, item: str, link: str, address: str) -> ApiReply:
        """Take a person out of a link for certain people, which stays for the others.

        Graph knows each account by its identifier, also one whose address its answers leave out.
        """
        entry = next((each for each in self.entries.get(item, []) if each["id"] == link), {})
        people = cast("list[Entry]", entry.get("grantedToIdentitiesV2", []))
        if self.revoked != 200 or not people:
            return _graph_refusal(400 if self.revoked == 200 else self.revoked, "invalidRequest")
        entry["grantedToIdentitiesV2"] = [
            each
            for each in people
            if cast("Entry", each["user"]).get("id") != _identifier_of(address)
        ]
        return ApiReply(200, entry)

    def _remove(self, item: str, permission: str) -> ApiReply:
        if self.without(item, permission):
            return ApiReply(204, {})
        if any(entry["id"] == permission for entry in self.above):
            return _graph_refusal(403, "accessDenied")
        return _graph_refusal(404, "itemNotFound")


def _own(drive: str) -> Entry:
    """Describe the drive of the account that asks, as Graph's «me/drive» does."""
    return {"id": drive, "driveType": "business", "name": "OneDrive"}


def _graph_refusal(status: int, code: str) -> ApiReply:
    """Write a failed answer of Graph, whose message quotes an address as a real one may."""
    return ApiReply(status, {"error": {"code": code, "message": "iker@example.org"}})


def _identifier_of(address: str) -> str:
    """Give the identifier by which Graph knows an account, whatever its answers say of it."""
    return f"user-{address}"


def _address_in(recipients: object) -> str:
    """Give the address of the one recipient that a request names."""
    (recipient,) = cast("list[Mapping[str, str]]", recipients)
    return recipient["email"]


def _parts(url: str, address: str) -> list[str]:
    """Give the parts of a request's path after the storage's address, which it must start with.

    A sign that the request leaves unquoted ends a part or the path, as it does for a real storage.
    """
    assert url.startswith(address), url
    path = urlsplit(url).path.removeprefix(urlsplit(address).path)
    return [unquote(part) for part in path.split("/")]


def _item_of_graph(url: str) -> tuple[str, list[str]]:
    """Give the item that a request to Graph names, and what follows it in the path."""
    drive, items, item, *part = _parts(url, f"{GRAPH_API}drives/")
    assert (drive, items) == (GRAPH_DRIVE, "items"), url
    return item, part


def _only(asked: set[str], value: object) -> dict[str, object]:
    """Keep the fields that the question names, at every depth."""
    return cast("dict[str, object]", _filtered(asked, value))


def _filtered(asked: set[str], value: object) -> object:
    if isinstance(value, list):
        return [_filtered(asked, each) for each in value]
    if isinstance(value, dict):
        return {name: _filtered(asked, each) for name, each in value.items() if name in asked}
    return value


class FolderNames(RcloneControl):
    """rclone over a web storage whose folders carry their own names as their identifiers."""

    def __init__(self) -> None:
        """Hold no address of a real rclone, since ``call`` answers by itself."""
        super().__init__(listening_at("http://127.0.0.1:9/"))

    def call(self, command: str, params: Mapping[str, object]) -> dict[str, object]:
        """Name the folder at a path, which is all that the accesses ask of rclone."""
        assert command == "operations/stat"
        name = str(params["remote"]).rpartition("/")[2]
        return {"item": {"Path": name, "Size": -1, "ModTime": "t", "IsDir": True, "ID": name}}


def core_store_over(api: ProviderApi) -> NamedFolderStore:
    """Give the running core's store of the names over an organisation of a fake web storage.

    The organisation's folders «shared», «third» and «coordinators» carry those names as their
    identifiers in the fake.

    Args:
        api: The fake storage.

    Returns:
        The store, whose access check reads and changes the fake.
    """
    google = "pacha-drive-0123456789abcdef/1AbC"
    path = (
        google
        if isinstance(api, FakeGoogleDrive)
        else (f"pacha-onedrive-0123456789abcdef/{GRAPH_DRIVE},01J7")
    )
    drives = FakeNetworkDrives()
    store = SignedInStore(FolderNames(), drives, api_of=lambda _control, _remote: api)
    storage = RcloneStorageProvider(store, (), drives=drives, accesses_at=store.accesses_at)
    return NamedFolderStore(store, storage, lambda: WholeFolder(path))
