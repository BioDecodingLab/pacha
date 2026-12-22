"""The forms of rclone's answers that ``RcloneStore`` reads (D-263, D-1050).

Pydantic checks each answer of rclone's remote control at the boundary in strict mode (D-1047), so
an answer in a form that PACHA does not read fails there instead of inside the store's logic.
rclone adds fields that PACHA does not read, so each form ignores the fields it does not name.
"""

from pydantic import BaseModel, ConfigDict, Field


class ListedItem(BaseModel):
    """One file of rclone's listing; rclone adds fields that PACHA does not read."""

    model_config = ConfigDict(strict=True, frozen=True, extra="ignore")

    path: str = Field(alias="Path")
    size: int = Field(alias="Size")


class Listing(BaseModel):
    """The answer of rclone's «operations/list»."""

    model_config = ConfigDict(strict=True, frozen=True, extra="ignore")

    items: list[ListedItem] = Field(alias="list")


class ListedFolder(BaseModel):
    """One folder of rclone's listing, by its name inside the folder listed."""

    model_config = ConfigDict(strict=True, frozen=True, extra="ignore")

    name: str = Field(alias="Name")


class FolderListing(BaseModel):
    """The answer of rclone's «operations/list» with the option «dirsOnly»."""

    model_config = ConfigDict(strict=True, frozen=True, extra="ignore")

    items: list[ListedFolder] = Field(alias="list")


class MetadataItem(BaseModel):
    """One kind of metadata that a storage keeps for a file or a folder."""

    model_config = ConfigDict(strict=True, frozen=True, extra="ignore")

    read_only: bool = Field(default=False, alias="ReadOnly")


class MetadataInfo(BaseModel):
    """The metadata that a storage keeps, by name."""

    model_config = ConfigDict(strict=True, frozen=True, extra="ignore")

    system: dict[str, MetadataItem] = Field(default_factory=dict, alias="System")


class FsInfo(BaseModel):
    """The answer of rclone's «operations/fsinfo»; a storage without metadata gives none."""

    model_config = ConfigDict(strict=True, frozen=True, extra="ignore")

    metadata_info: MetadataInfo | None = Field(default=None, alias="MetadataInfo")


class HashedItem(BaseModel):
    """One file of rclone's listing with its hashes, by rclone's name of each hash."""

    model_config = ConfigDict(strict=True, frozen=True, extra="ignore")

    path: str = Field(alias="Path")
    hashes: dict[str, str] = Field(default_factory=dict, alias="Hashes")


class HashedListing(BaseModel):
    """The answer of rclone's «operations/list» with the option «showHash»."""

    model_config = ConfigDict(strict=True, frozen=True, extra="ignore")

    items: list[HashedItem] = Field(alias="list")


class HashedStat(BaseModel):
    """The answer of rclone's «operations/stat» with the option «showHash»; None for no file."""

    model_config = ConfigDict(strict=True, frozen=True, extra="ignore")

    item: HashedItem | None


class OfferedHashes(BaseModel):
    """The hashes that rclone's «operations/fsinfo» names for a storage."""

    model_config = ConfigDict(strict=True, frozen=True, extra="ignore")

    hashes: list[str] = Field(default_factory=list, alias="Hashes")


class TimedItem(BaseModel):
    """One file or folder of rclone's listing, with its time and the storage's identifier.

    rclone gives a folder the size -1, and an identifier only where the storage keeps one, as
    Google Drive and OneDrive do.
    """

    model_config = ConfigDict(strict=True, frozen=True, extra="ignore")

    path: str = Field(alias="Path")
    size: int = Field(alias="Size")
    mod_time: str = Field(alias="ModTime")
    is_dir: bool = Field(alias="IsDir")
    item_id: str | None = Field(default=None, alias="ID")


class TimedListing(BaseModel):
    """The answer of rclone's «operations/list», each item with its time."""

    model_config = ConfigDict(strict=True, frozen=True, extra="ignore")

    items: list[TimedItem] = Field(alias="list")


class TimedStat(BaseModel):
    """The answer of rclone's «operations/stat»; None when nothing lies at the path."""

    model_config = ConfigDict(strict=True, frozen=True, extra="ignore")

    item: TimedItem | None


class RemoteToken(BaseModel):
    """The part of rclone's «config/get» that holds a web storage's token, as JSON text."""

    model_config = ConfigDict(strict=True, frozen=True, extra="ignore")

    token: str


class AccessToken(BaseModel):
    """The token that rclone keeps for a remote, as its JSON text holds it."""

    model_config = ConfigDict(strict=True, frozen=True, extra="ignore")

    access_token: str = Field(min_length=1)
