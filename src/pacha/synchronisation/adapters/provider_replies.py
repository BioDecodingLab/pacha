"""The forms of the Drive API's and Microsoft Graph's answers that PACHA reads.

``store_changes`` reads the lists of changes, ``web_storages`` the account, its drives and a
folder's sharing setting, ``shared_folders`` the folders that others share with the account, and
``client_check`` what Google and Microsoft answer about a client.

Pydantic checks each answer at the boundary in strict mode (D-1047), so an answer in a form that
PACHA does not read fails there instead of inside PACHA's rules. Each form names only the
fields that PACHA asks for and ignores the others, which each API may add.
"""

from typing import Annotated, Final

from pydantic import BaseModel, ConfigDict, Discriminator, Field, Tag, model_validator

_STRICT: Final = ConfigDict(strict=True, frozen=True, extra="ignore")
# A listing of shared folders also names folders that have nothing to do with PACHA, so an answer
# that fails its check must not repeat its values in the error, which reaches a log (QA-0).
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

    model_config = _STRICT

    user: DriveUser


class DriveRootFolder(BaseModel):
    """The root folder of the account's own drive, by the name that Drive shows for it."""

    model_config = _STRICT

    folder: str = Field(alias="id", min_length=1)
    name: str


class GraphPerson(BaseModel):
    """The person of the token, from Graph's «me»; a personal account may have no «mail»."""

    model_config = _STRICT

    mail: str | None = None
    principal: str = Field(alias="userPrincipalName", min_length=1)


class GraphDrive(BaseModel):
    """The account's own OneDrive, from Graph's «me/drive»; Graph may leave out its name."""

    model_config = _STRICT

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

    name: str | None = Field(default=None, alias="displayName")
    email: str | None = None


class GraphIdentities(BaseModel):
    """The parties of one act of Graph, of which PACHA shows the person."""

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
