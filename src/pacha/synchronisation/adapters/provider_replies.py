"""The forms of the Drive API's and Microsoft Graph's answers that PACHA reads.

``store_changes`` reads the lists of changes, ``web_storages`` the account, its drives and a
folder's sharing setting, ``shared_folders`` the folders that others share with the account,
``client_check`` what Google and Microsoft answer about a client, ``web_accesses`` who can open a
folder, and ``file_writers`` the account that wrote a file.

Pydantic checks each answer at the boundary in strict mode (D-1047), so an answer in a form that
PACHA does not read fails there instead of inside PACHA's rules. Each form names only the
fields that PACHA asks for and ignores the others, which each API may add.
"""

import re
from typing import Annotated, Final

from pydantic import BaseModel, ConfigDict, Discriminator, Field, Tag, model_validator

_STRICT: Final = ConfigDict(strict=True, frozen=True, extra="ignore")
# A listing of shared folders also names folders that have nothing to do with PACHA, and a listing
# of accesses and the answers at a sign-in hold people's addresses. An answer that fails its check
# must therefore not repeat its values in the error, which may reach a log (QA-0, D-770).
_PRIVATE: Final = ConfigDict(strict=True, frozen=True, extra="ignore", hide_input_in_errors=True)


class DriveStartToken(BaseModel):
    """The answer of Drive's «changes/startPageToken»."""

    model_config = _STRICT

    start_page_token: str = Field(alias="startPageToken", min_length=1)


class DriveFile(BaseModel):
    """The fields of a changed file that PACHA asks Drive for."""

    model_config = _STRICT

    name: str
    parents: list[str] = Field(default_factory=list)
    # Drive writes a size as decimal text, and a folder or a Google document has none.
    size: str = Field(default="0", pattern=r"^[0-9]+$")
    modified_time: str = Field(alias="modifiedTime")
    trashed: bool = False
    mime_type: str = Field(alias="mimeType")


class DriveChange(BaseModel):
    """One entry of Drive's «changes»; the change of a shared drive itself names no file."""

    model_config = _STRICT

    file_id: str | None = Field(default=None, alias="fileId", min_length=1)
    removed: bool = False
    file: DriveFile | None = None


class DriveChangesPage(BaseModel):
    """One page of Drive's «changes»: the token of the next page, or of the next listing."""

    model_config = _STRICT

    changes: list[DriveChange] = Field(default_factory=list)
    next_page_token: str | None = Field(default=None, alias="nextPageToken", min_length=1)
    new_start_page_token: str | None = Field(default=None, alias="newStartPageToken", min_length=1)

    @model_validator(mode="after")
    def _names_what_follows(self) -> "DriveChangesPage":
        """Refuse a page that names neither the next page nor the next listing's token.

        Raises:
            ValueError: When the page names neither.
        """
        if self.next_page_token is None and self.new_start_page_token is None:
            message = "a page of changes names the next page's token or the new start token"
            raise ValueError(message)
        return self


class GraphParent(BaseModel):
    """The folder that holds an item of Graph; a drive's root names none."""

    model_config = _STRICT

    item_id: str | None = Field(default=None, alias="id", min_length=1)


class GraphDeleted(BaseModel):
    """An item of a delta page that was deleted, which Graph gives with its identifier."""

    model_config = _STRICT

    item_id: str = Field(alias="id", min_length=1)


class GraphPresent(BaseModel):
    """An item of a delta page as it now lies."""

    model_config = _STRICT

    item_id: str = Field(alias="id", min_length=1)
    name: str
    size: int = 0
    modified: str = Field(alias="lastModifiedDateTime")
    parent: GraphParent | None = Field(default=None, alias="parentReference")
    folder: dict[str, object] | None = None


def _kind_of(item: object) -> str:
    """Tell a deleted item, which carries Graph's «deleted» facet, from one that lies in place."""
    return "deleted" if isinstance(item, dict) and "deleted" in item else "present"


GraphItem = Annotated[
    Annotated[GraphDeleted, Tag("deleted")] | Annotated[GraphPresent, Tag("present")],
    Discriminator(_kind_of),
]


class GraphDeltaPage(BaseModel):
    """One page of Graph's delta: the next page's link, or the next delta's link."""

    model_config = _STRICT

    items: list[GraphItem] = Field(default_factory=list, alias="value")
    next_link: str | None = Field(default=None, alias="@odata.nextLink")
    delta_link: str | None = Field(default=None, alias="@odata.deltaLink")

    @model_validator(mode="after")
    def _names_what_follows(self) -> "GraphDeltaPage":
        """Refuse a page that names neither the next page nor the next delta.

        Raises:
            ValueError: When the page names neither.
        """
        if self.next_link is None and self.delta_link is None:
            message = "a delta page names the next link or the delta link"
            raise ValueError(message)
        return self


class GraphDeltaStart(BaseModel):
    """The answer of Graph's delta asked from «latest», which names only the delta link."""

    model_config = _STRICT

    delta_link: str = Field(alias="@odata.deltaLink")


class DriveUser(BaseModel):
    """The person whom Drive names as the user of the token."""

    model_config = _STRICT

    email: str = Field(alias="emailAddress", min_length=1)


class DriveAbout(BaseModel):
    """The answer of Drive's «about», of which PACHA asks for the user alone."""

    model_config = _PRIVATE

    user: DriveUser


class DriveRootFolder(BaseModel):
    """The root folder of the account's own drive, by the name that Drive shows for it."""

    model_config = _STRICT

    folder: str = Field(alias="id", min_length=1)
    name: str


class GraphPerson(BaseModel):
    """The person of the token, from Graph's «me»; a personal account may have no «mail»."""

    model_config = _PRIVATE

    mail: str | None = None
    principal: str = Field(alias="userPrincipalName", min_length=1)


class GraphDrive(BaseModel):
    """The account's own OneDrive, from Graph's «me/drive»; Graph may leave out its name."""

    model_config = _PRIVATE

    drive: str = Field(alias="id", min_length=1)
    kind: str = Field(alias="driveType", min_length=1)
    name: str | None = None


class DriveSharing(BaseModel):
    """Whether the editors of a folder may share it, which Drive leaves out in a shared drive."""

    model_config = _STRICT

    editors_can_share: bool | None = Field(default=None, alias="writersCanShare")


class GoogleRefusal(BaseModel):
    """The refusal of Google's address for tokens, by a code of OAuth 2.0 (RFC 6749, 5.2)."""

    model_config = _PRIVATE

    error: str = Field(min_length=1)


class MicrosoftRefusal(BaseModel):
    """The refusal of Microsoft's sign-in, by the numbers of its «AADSTS» codes."""

    model_config = _PRIVATE

    error_codes: list[int] = Field(min_length=1)


class MicrosoftDeviceCode(BaseModel):
    """Microsoft's answer to a client that it recognises, of which PACHA keeps nothing."""

    model_config = _PRIVATE

    device_code: str = Field(min_length=1, repr=False)


class DrivePerson(BaseModel):
    """A person whom Drive names beside a folder; Drive may leave out each field."""

    model_config = _PRIVATE

    name: str = Field(default="", alias="displayName")
    email: str = Field(default="", alias="emailAddress")
    permission: str = Field(default="", alias="permissionId")

    @property
    def shown(self) -> str:
        """The name that a screen shows for her, or else her address."""
        return self.name or self.email

    @property
    def key(self) -> str:
        """What tells her from another owner: Drive's own identifier, or else her address."""
        return self.permission or self.email


class DriveWrittenFile(BaseModel):
    """A file of Drive's «files.get»: its MD5 and the person who last changed it.

    A Google document has no MD5, and Drive leaves the person out when no signed-in user changed
    the file.
    """

    model_config = _PRIVATE

    md5: str = Field(default="", alias="md5Checksum")
    writer: DrivePerson | None = Field(default=None, alias="lastModifyingUser")


class DriveSharedFolder(BaseModel):
    """A folder of Drive's «files» that another person shares with the account."""

    model_config = _PRIVATE

    item_id: str = Field(alias="id", min_length=1)
    name: str
    drive: str | None = Field(default=None, alias="driveId", min_length=1)
    owners: list[DrivePerson] = Field(default_factory=list)
    sharer: DrivePerson | None = Field(default=None, alias="sharingUser")


class DriveSharedFolders(BaseModel):
    """One page of Drive's «files», with the token of the next page when one follows."""

    model_config = _PRIVATE

    files: list[DriveSharedFolder] = Field(default_factory=list)
    next_page_token: str | None = Field(default=None, alias="nextPageToken", min_length=1)


class GraphIdentity(BaseModel):
    """A person as Graph names her beside an item; Graph may leave out each field."""

    model_config = _PRIVATE

    identifier: str | None = Field(default=None, alias="id", min_length=1)
    name: str | None = Field(default=None, alias="displayName")
    email: str | None = None


class GraphIdentities(BaseModel):
    """The parties of one act of Graph, of which PACHA reads the person."""

    model_config = _PRIVATE

    user: GraphIdentity | None = None

    @property
    def shown(self) -> str:
        """The person's name, or else her address; empty when Graph names nobody."""
        return "" if self.user is None else self.user.name or self.user.email or ""


class GraphSharing(BaseModel):
    """How an item came to be shared, from Graph's facet «shared»."""

    model_config = _PRIVATE

    shared_by: GraphIdentities | None = Field(default=None, alias="sharedBy")
    owner: GraphIdentities | None = None


class GraphDriveOfItem(BaseModel):
    """The drive that holds an item, from Graph's «parentReference»."""

    model_config = _PRIVATE

    drive: str | None = Field(default=None, alias="driveId", min_length=1)


class GraphRemoteItem(BaseModel):
    """The item in the other person's drive to which a shared item points."""

    model_config = _PRIVATE

    item_id: str = Field(alias="id", min_length=1)
    parent: GraphDriveOfItem | None = Field(default=None, alias="parentReference")
    sharing: GraphSharing | None = Field(default=None, alias="shared")
    folder: dict[str, object] | None = None

    @property
    def drive(self) -> str | None:
        """The identifier of the drive that holds the item, without which PACHA cannot reach it."""
        return None if self.parent is None else self.parent.drive

    @property
    def is_folder(self) -> bool:
        """Whether Graph gives the item the facet of a folder."""
        return self.folder is not None

    @property
    def sharer(self) -> str:
        """Who shared the item, or else its owner; empty when Graph names neither."""
        if self.sharing is None:
            return ""
        parties = (self.sharing.shared_by, self.sharing.owner)
        return next((party.shown for party in parties if party is not None and party.shown), "")


class GraphFound(BaseModel):
    """One hit of Graph's search; an item that another person shares carries «remoteItem»."""

    model_config = _PRIVATE

    name: str = ""
    remote: GraphRemoteItem | None = Field(default=None, alias="remoteItem")
    folder: dict[str, object] | None = None

    @property
    def is_folder(self) -> bool:
        """Whether Graph gives the hit the facet of a folder."""
        return self.folder is not None


class GraphFoundPage(BaseModel):
    """One page of Graph's search, with the link of the next page when one follows."""

    model_config = _PRIVATE

    items: list[GraphFound] = Field(default_factory=list, alias="value")
    next_link: str | None = Field(default=None, alias="@odata.nextLink")


_ErrorCode = Annotated[str, Field(pattern=r"^[A-Za-z0-9_]+$")]
"""A storage's code for an error; a text with any other sign, such as an address, is no code."""


class DriveErrorDetail(BaseModel):
    """One of the errors that Drive lists in a failed answer."""

    model_config = _PRIVATE

    reason: _ErrorCode


class ProviderErrorBody(BaseModel):
    """What a storage says of a failure; its message is left out, since it may quote an address."""

    model_config = _PRIVATE

    code: int | _ErrorCode
    details: list[DriveErrorDetail] = Field(default_factory=list, alias="errors")


class ProviderError(BaseModel):
    """A failed answer of the Drive API or of Microsoft Graph."""

    model_config = _PRIVATE

    error: ProviderErrorBody

    @property
    def reason(self) -> str:
        """The storage's own code: Drive's «reason», or else the «code», which Graph words."""
        return self.error.details[0].reason if self.error.details else str(self.error.code)


class DriveOfFolder(BaseModel):
    """The shared drive that holds a folder, which Drive leaves out for a person's own folder."""

    model_config = _STRICT

    drive: str | None = Field(default=None, alias="driveId", min_length=1)


class DrivePermissionDetail(BaseModel):
    """One source of an account's access to an item.

    Drive says where an access comes from for the items of a shared drive alone.
    """

    model_config = _PRIVATE

    source: str = Field(alias="permissionType")
    inherited_from: str | None = Field(default=None, alias="inheritedFrom", min_length=1)

    @property
    def member_of(self) -> str | None:
        """The shared drive whose membership gives the access; None for any other source."""
        return self.inherited_from if self.source == "member" else None


class DrivePermission(BaseModel):
    """One entry of a folder's «permissions» in Drive; Drive leaves out what an entry lacks.

    An address may also come empty. It then counts as left out, because one entry that fails its
    check would leave the whole folder unread.
    """

    model_config = _PRIVATE

    permission: str = Field(alias="id", min_length=1)
    kind: str = Field(alias="type")
    role: str
    email: str | None = Field(default=None, alias="emailAddress")
    domain: str | None = None
    deleted: bool = False
    view: str | None = None
    details: list[DrivePermissionDetail] = Field(default_factory=list, alias="permissionDetails")

    @property
    def opens_the_folder(self) -> bool:
        """Whether anybody opens the folder by this entry.

        Drive keeps the entry of an account that was deleted. It also gives an entry of the view
        «metadata» to whoever opens the folder above one with limited access: she sees the inner
        folder's name and opens nothing.
        """
        return not self.deleted and self.view != "metadata"

    @property
    def comes_from_a_folder(self) -> bool:
        """Whether the folder gives the access, or a folder above it.

        Folders alone give the accesses of a person's own drive. Drive names no shared drive in the
        sources of such an access, and may list no source at all.
        """
        return not self.details or any(detail.member_of is None for detail in self.details)

    @property
    def comes_from_drive(self) -> str | None:
        """The shared drive whose membership gives the access; None when no membership does."""
        return next((each.member_of for each in self.details if each.member_of), None)


class DrivePermissionsPage(BaseModel):
    """One page of a folder's «permissions», with the token of the next page when one follows."""

    model_config = _PRIVATE

    permissions: list[DrivePermission] = Field(default_factory=list)
    next_page_token: str | None = Field(default=None, alias="nextPageToken", min_length=1)


_WORK_LOGIN: Final = re.compile(r"i:0#\.f\|membership\|([^#|]+@[^#|]+)")
"""The «loginName» of an account of work or school, which ends in the account's address.

Graph's pages show only a name in «loginName», and SharePoint writes other forms too. PACHA takes
the address from this form alone, because another may end in an address that is not the person's: a
personal account may end in a number of Microsoft's, and a guest carries a «#» after the last bar.
An account without an address stays until a coordinator looks, while a wrong address would pass for
a stranger's."""


class GraphAccount(BaseModel):
    """An account or a group to which Graph gives an access; Graph may leave out each field."""

    model_config = _PRIVATE

    identifier: str | None = Field(default=None, alias="id")
    email: str | None = None
    login: str | None = Field(default=None, alias="loginName")

    @property
    def address(self) -> str | None:
        """The account's address, where Graph gives one.

        Graph documents no «email» here, and only one form of «loginName» holds the address, as in
        «i:0#.f|membership|iker@example.org».
        """
        login = _WORK_LOGIN.fullmatch(self.login or "")
        return self.email or (None if login is None else login[1])


class GraphGrantee(BaseModel):
    """Who holds an access in Graph: a person, or else a group, a site's group or a program."""

    model_config = _PRIVATE

    user: GraphAccount | None = None
    site_user: GraphAccount | None = Field(default=None, alias="siteUser")
    group: GraphAccount | None = None

    @property
    def is_person(self) -> bool:
        """Whether Graph names one person's account."""
        return self.user is not None or self.site_user is not None

    @property
    def address(self) -> str | None:
        """The address that Graph gives for the account or the group; None when it gives none."""
        parties = (self.user, self.site_user, self.group)
        return next((party.address for party in parties if party and party.address), None)


class GraphLinkFacet(BaseModel):
    """The link that a permission of Graph stands for."""

    model_config = _PRIVATE

    scope: str | None = None


class GraphInvitation(BaseModel):
    """The invitation by which somebody shared an item with an address.

    Microsoft says that the person must sign in where «signInRequired» is true. Without a sign-in,
    whoever holds the link that the person received opens the item.
    """

    model_config = _PRIVATE

    email: str | None = None
    sign_in_required: bool | None = Field(default=None, alias="signInRequired")


class GraphPermission(BaseModel):
    """One entry of an item's «permissions» in Graph.

    Graph still gives the two older fields that «grantedToV2» and «grantedToIdentitiesV2» replace,
    and some of its documented answers hold an older one alone.
    """

    model_config = _PRIVATE

    permission: str = Field(alias="id", min_length=1)
    roles: list[str] = Field(default_factory=list)
    grantee_now: GraphGrantee | None = Field(default=None, alias="grantedToV2")
    grantee_before: GraphGrantee | None = Field(default=None, alias="grantedTo")
    people_now: list[GraphGrantee] = Field(default_factory=list, alias="grantedToIdentitiesV2")
    people_before: list[GraphGrantee] = Field(default_factory=list, alias="grantedToIdentities")
    link: GraphLinkFacet | None = None
    invitation: GraphInvitation | None = None

    @property
    def grantee(self) -> GraphGrantee | None:
        """Who holds the access; None while nobody accepted an invitation, and for most links."""
        return self.grantee_now or self.grantee_before

    @property
    def people(self) -> list[GraphGrantee]:
        """The people whom a link admits; empty for a link that names none."""
        return self.people_now or self.people_before

    @property
    def scope(self) -> str | None:
        """Whom the entry admits, in Graph's words; None where one account or group holds it.

        Graph leaves the scope out of some links. A link that names people then admits them alone.
        A personal OneDrive also writes a link into the entry of an invited person, as rclone's
        page on OneDrive shows (rclone.org/onedrive, «Metadata»). That person alone holds the
        access only where the invitation requires a sign-in. Any other link without a scope opens
        the folder to whoever has it, and so does an invitation that requires no sign-in
        (UC-10 E10.2, D-877).
        """
        signs_in = None if self.invitation is None else self.invitation.sign_in_required
        if self.link is None:
            return "anonymous" if signs_in is False else None
        if self.link.scope is not None:
            return self.link.scope
        if self.people:
            return "users"
        return None if signs_in else "anonymous"


class GraphPermissionsPage(BaseModel):
    """One page of an item's «permissions», with the link of the next page when one follows."""

    model_config = _PRIVATE

    permissions: list[GraphPermission] = Field(default_factory=list, alias="value")
    next_link: str | None = Field(default=None, alias="@odata.nextLink")


class GraphHashes(BaseModel):
    """The hashes that Graph gives of a file; OneDrive gives the QuickXorHash of each one."""

    model_config = _PRIVATE

    quick_xor: str = Field(default="", alias="quickXorHash")


class GraphFile(BaseModel):
    """Graph's facet of a file."""

    model_config = _PRIVATE

    hashes: GraphHashes = GraphHashes()


class GraphWrittenItem(BaseModel):
    """A file of Graph with its hash, in Base64, and the person who last changed it."""

    model_config = _PRIVATE

    modified_by: GraphIdentities | None = Field(default=None, alias="lastModifiedBy")
    file: GraphFile = GraphFile()

    @property
    def writer(self) -> GraphIdentity | None:
        """The person who last changed the file; None when Graph names none, as for a program."""
        return None if self.modified_by is None else self.modified_by.user

    @property
    def quick_xor(self) -> str:
        """The file's QuickXorHash in Base64; empty when Graph gives none."""
        return self.file.hashes.quick_xor
