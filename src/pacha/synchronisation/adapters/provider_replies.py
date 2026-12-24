"""The forms of the Drive API's and Microsoft Graph's answers that PACHA reads.

``store_changes`` reads the lists of changes, and ``web_storages`` the account and its drives.

Pydantic checks each answer at the boundary in strict mode (D-1047), so an answer in a form that
PACHA does not read fails there instead of inside PACHA's rules. Each form names only the
fields that PACHA asks for and ignores the others, which each API may add.
"""

from typing import Annotated, Final

from pydantic import BaseModel, ConfigDict, Discriminator, Field, Tag, model_validator

_STRICT: Final = ConfigDict(strict=True, frozen=True, extra="ignore")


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
