"""A fake storage that lists like a network drive and one that lists its changes like Drive.

``NetworkListing`` lists a fake store whole, and each file's time of change is a digest of its
bytes, so a rewrite with other bytes of the same size changes it. A test touches a path to write
it again with the same bytes, which changes its time alone. ``LoggedStorage`` gives each
file and folder an identifier and logs each change, as Google Drive's list of changes does
(UC-10 main.2). Its listings hold only the items under the folder listed, as rclone's do.
"""

import hashlib
from dataclasses import dataclass, field
from typing import Final

from pacha.synchronisation.ports import (
    ChangeList,
    CloudStoreUnreachableError,
    FolderItems,
    ItemChange,
    ListedItem,
    ListingMark,
    ListingMarkRefusedError,
    StoreItemId,
    WholeList,
)
from tests.support.synchronisation import FakeCloudStore

RECORDS: Final = "PACHA · Ridge/shared/records"
ORGANISATION_ID: Final = StoreItemId("ridge")
"""The organisation's folder «PACHA · Ridge», at the storage's root."""
SHARED_ID: Final = StoreItemId("shared")
"""The shared folder, which holds the records folder and lies outside every listing."""
FIRST_ROOT: Final = StoreItemId("root")
"""The identifier of the records folder that a new ``LoggedStorage`` holds."""
_PAGE: Final = 2


def _organisation_folders() -> dict[StoreItemId, ListedItem]:
    """Give the organisation's folder and its shared folder, which hold the records folder."""
    return {
        ORGANISATION_ID: ListedItem(
            ORGANISATION_ID, None, "PACHA · Ridge", folder=True, size=0, modified="t"
        ),
        SHARED_ID: ListedItem(
            SHARED_ID, ORGANISATION_ID, "shared", folder=True, size=0, modified="t"
        ),
    }


@dataclass
class NetworkListing:
    """Lists a fake store whole, with no mark, as a network drive does.

    Attributes:
        cloud: The fake store.
        whole_listings: How many whole listings the computer asked for.
        touched: How many times each path was written again with the same bytes.
    """

    cloud: FakeCloudStore
    whole_listings: int = 0
    touched: dict[str, int] = field(default_factory=dict)

    def list_whole(self, folder: str) -> WholeList:
        """List every file under the folder by its path inside it."""
        self.whole_listings += 1
        return WholeList(listed=self.list_folder(folder), mark=None)

    def list_folder(self, folder: str) -> FolderItems:
        """List every file under the folder by its path inside it, as rclone does."""
        prefix = f"{folder}/"
        items = tuple(
            ListedItem(
                item=StoreItemId(path.removeprefix(prefix)),
                parent=StoreItemId(""),
                name=path.removeprefix(prefix),
                folder=False,
                size=len(content),
                modified=f"{hashlib.sha256(content).hexdigest()[:16]}-{self.touched.get(path, 0)}",
            )
            for path, content in sorted(self.cloud.files.items())
            if path.startswith(prefix)
        )
        return FolderItems(root=StoreItemId(""), items=items)

    def identifier_of(self, folder: str) -> StoreItemId:
        """Give the empty path, by which this listing names every folder."""
        del folder
        return StoreItemId("")

    def changes_since(self, folder: str, mark: ListingMark) -> ChangeList:
        """Refuse every mark, as a network drive gives none."""
        message = f"no list of changes for {folder} from {mark}"
        raise ListingMarkRefusedError(message)


@dataclass
class LoggedStorage:
    """A storage with identifiers and a log of changes, as Google Drive keeps them.

    The listed folder is whatever folder lies at the path ``RECORDS``, found by name from the
    storage's root, so a test may remove, rename or move it, or a folder above it, and make
    another one at its path. Each page of changes carries two changes.

    Attributes:
        items: Each file and folder by identifier.
        log: Each change in order; a mark is a position in it.
        forgotten: The positions before this one are no longer accepted as marks.
        cut_after: The pages that still arrive before the connection is lost; None for no cut.
        whole_listings: How many whole listings the computer asked for.
        folder_listings: The paths of the folders that the computer listed alone.
    """

    items: dict[StoreItemId, ListedItem] = field(default_factory=_organisation_folders)
    log: list[ItemChange] = field(default_factory=list)
    forgotten: int = 0
    cut_after: int | None = None
    whole_listings: int = 0
    folder_listings: list[str] = field(default_factory=list)
    _next: int = 0

    @classmethod
    def with_records(cls) -> "LoggedStorage":
        """Give a storage whose records folder exists, under the identifier «root»."""
        storage = cls()
        storage.items[FIRST_ROOT] = ListedItem(
            FIRST_ROOT, SHARED_ID, "records", folder=True, size=0, modified="t"
        )
        return storage

    def put(
        self, parent: StoreItemId, name: str, *, size: int = 10, folder: bool = False
    ) -> StoreItemId:
        """Add a file or folder, and log the change; return its identifier."""
        self._next += 1
        item = StoreItemId(f"id{self._next}")
        self.set(ListedItem(item, parent, name, folder, 0 if folder else size, f"t{len(self.log)}"))
        return item

    def set(self, listed: ListedItem) -> None:
        """Place an item as given, and log the change."""
        self.items[listed.item] = listed
        self.log.append(ItemChange(listed.item, listed))

    def remove(self, item: StoreItemId) -> None:
        """Remove an item with everything under it, and log the change of the item alone."""
        gone = {item} | {other for other in self.items if self._under(other, item)}
        self.items = {key: value for key, value in self.items.items() if key not in gone}
        self.log.append(ItemChange(item, None))

    def records(self) -> StoreItemId | None:
        """Give the identifier of the records folder; None when it is missing."""
        return self.identifier_of(RECORDS)

    def files(self) -> dict[str, int]:
        """Give each file under the records folder by its path from the store's root, with its size.

        The fake walks up each file's chain of folders on its own, apart from ``listings``.
        """
        root = self.records()
        if root is None:
            return {}
        placed = {item: self._path(item, root) for item in self.items}
        return {
            f"{RECORDS}/{path}": self.items[item].size
            for item, path in placed.items()
            if path is not None and not self.items[item].folder
        }

    def list_whole(self, folder: str) -> WholeList:
        """List the folder's subtree, with the mark of now."""
        self.whole_listings += 1
        mark = ListingMark(str(len(self.log)))
        return WholeList(listed=self._subtree(folder), mark=mark)

    def list_folder(self, folder: str) -> FolderItems:
        """List the folder's subtree, without a mark."""
        self.folder_listings.append(folder)
        return self._subtree(folder)

    def identifier_of(self, folder: str) -> StoreItemId | None:
        """Give the identifier of the folder at the path, found by name from the storage's root."""
        found: StoreItemId | None = None
        for name in folder.split("/"):
            found = next(
                (
                    key
                    for key, item in sorted(self.items.items())
                    if item.folder and item.parent == found and item.name == name
                ),
                None,
            )
            if found is None:
                return None
        return found

    def changes_since(self, folder: str, mark: ListingMark) -> ChangeList:
        """List the changes of the whole storage since the mark, page by page, as Drive does."""
        del folder
        start = int(mark)
        if start < self.forgotten:
            message = f"the mark {mark} expired"
            raise ListingMarkRefusedError(message)
        for pages, position in enumerate(range(start, len(self.log), _PAGE), start=1):
            if self.cut_after is not None and pages > self.cut_after:
                message = f"the connection was lost at change {position}"
                raise CloudStoreUnreachableError(message)
        return ChangeList(changes=tuple(self.log[start:]), mark=ListingMark(str(len(self.log))))

    def _subtree(self, folder: str) -> FolderItems:
        top = self.identifier_of(folder)
        if top is None:
            return FolderItems(root=None, items=())
        items = tuple(item for key, item in self.items.items() if self._under(key, top))
        return FolderItems(root=top, items=items)

    def _under(self, item: StoreItemId, top: StoreItemId) -> bool:
        return item != top and self._path(item, top) is not None

    def _path(self, item: StoreItemId, top: StoreItemId) -> str | None:
        names: list[str] = []
        current = self.items.get(item)
        while current is not None and len(names) <= len(self.items):
            names.append(current.name)
            if current.parent == top:
                return "/".join(reversed(names))
            current = None if current.parent is None else self.items.get(current.parent)
        return None
