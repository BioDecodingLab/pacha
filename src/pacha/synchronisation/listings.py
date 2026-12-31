"""How an exchange finds the record files that changed since this computer's last listing.

Each exchange asks the store only for the record files added, changed, moved or removed since
this computer's last listing (UC-10 main.2). The module's file keeps, for each folder that the
computer reads, the items of its last listing and the storage's mark (D-1057). The changes since
that mark, applied to the kept items, give the listing that a whole listing would give, so the
receiving turn and the repair read the same paths and sizes as before.

The storages differ as follows:

- Google Drive gives its changes from a page token, and OneDrive from a delta link. A file keeps
  its identifier when it moves, so a move shows as the file's new parent or name.
- A network drive keeps no list of changes. The computer lists the folder whole each time and
  compares it with the last listing by path, size and modification time.
- A computer with no mark, or whose mark the storage refuses, lists the folder whole once and
  keeps the mark that the storage gives (UC-10 V2).

The module's file keeps only the items inside the listed folder. A folder that moves in from
elsewhere brings files of which the storage lists no change, so the computer lists that folder
alone and adds its items.

The kept listing follows its folder by the storage's identifier, so each look that applies
changes also asks which folder lies at the listed path. Another folder there, or none, means that
the folder or a folder above it was removed, renamed or moved, and the computer lists the path
whole. A missing folder keeps no mark, so each look lists it whole until it exists.

A listing cut short keeps the old mark and the old items, since the computer writes nothing until
every page has arrived; the next exchange asks again from the old mark (D-590). A path whose
content changed stays marked until the repair finds its copy whole or hands it on to be judged
again, so a turn cut short, or a held file whose upload waits for room, keeps it marked
(UC-10 E13, E14, E21; D-891).
"""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Final, Protocol

from pacha.shared_kernel.dtos import SharedFolder
from pacha.shared_kernel.files import OwnFile
from pacha.synchronisation.file_parts import RECORDS_FOLDER
from pacha.synchronisation.ports import (
    CloudStore,
    FolderItems,
    ItemChange,
    ListedItem,
    ListingMark,
    ListingMarkRefusedError,
    StoreChanges,
    StoredFile,
    StoreItemId,
)

_SEPARATOR: Final = "/"
_SETTLE: Final = 'UPDATE listed_item SET "changed" = 0 WHERE "folder" = ? AND "item" = ?'


@dataclass(frozen=True, slots=True)
class Looked:
    """The record files of some folders as one look found them.

    Attributes:
        files: Each record file by its path from the store's root, as a whole listing gives it.
        changed: The listed paths whose content changed since the repair last looked at them,
            though their size may be the same (UC-10 E13).
    """

    files: Mapping[str, StoredFile]
    changed: frozenset[str]


class RecordListing(Protocol):
    """Lists the record files of the folders that an exchange reads or writes."""

    def look(self, folders: Sequence[SharedFolder]) -> Looked:
        """List the record files of the folders.

        Raises:
            CloudStoreError: When the store did not answer.
        """

    def settle(self, paths: Iterable[str]) -> None:
        """Note that the repair resolved the changed paths, so no later look names them."""


class WholeListings(RecordListing):
    """Lists each folder whole at every look, and names no path as changed.

    A store whose listing has no times serves this way, as every store did before task S2-LIST.
    """

    def __init__(self, cloud: CloudStore) -> None:
        """List through the cloud store.

        Args:
            cloud: The cloud store's files.
        """
        self._cloud = cloud

    def look(self, folders: Sequence[SharedFolder]) -> Looked:
        """List every record file of the folders.

        Args:
            folders: The folders.

        Returns:
            The files, and no changed path.
        """
        return Looked(
            files={
                stored.path: stored
                for folder in folders
                for stored in self._cloud.list_files(records_of(folder))
            },
            changed=frozenset(),
        )

    def settle(self, paths: Iterable[str]) -> None:
        """Keep nothing, since a whole listing names no changed path.

        Args:
            paths: The paths that the repair resolved.
        """
        del paths  # This listing names no changed path, so it has none to clear.


class KeptListings(RecordListing):
    """Keeps each folder's last listing and mark in the module's file, and asks only for changes."""

    def __init__(self, own: OwnFile, changes: StoreChanges) -> None:
        """Keep the listings in the module's file and ask the storage for its changes.

        Args:
            own: The module's own file (D-1057).
            changes: The storage's whole listings and lists of changes.
        """
        self._own = own
        self._changes = changes

    def look(self, folders: Sequence[SharedFolder]) -> Looked:
        """List the record files of the folders from the changes since each folder's mark.

        Args:
            folders: The folders.

        Returns:
            The files, as a whole listing gives them, and the paths whose content changed.

        Raises:
            CloudStoreError: When the store did not answer. Each folder looked before keeps its
                new listing, and the others keep their old one (D-590).
        """
        files: dict[str, StoredFile] = {}
        changed: set[str] = set()
        for shared in folders:
            folder = records_of(shared)
            kept = self._kept(folder)
            listed, mark = self._new_listing(folder, kept)
            flags = _flags_after(kept, listed)
            self._keep(folder, listed, mark, flags)
            for relative, item in files_of(listed.root, _by_identifier(listed)).items():
                path = f"{folder}{_SEPARATOR}{relative}"
                files[path] = StoredFile(path=path, size=item.size)
                if item.item in flags:
                    changed.add(path)
        return Looked(files=files, changed=frozenset(changed))

    def settle(self, paths: Iterable[str]) -> None:
        """Clear the mark of change of each path that the repair resolved.

        Args:
            paths: The paths that the repair resolved, each from the store's root.
        """
        done = set(paths)
        # Most exchanges find no changed path, and reading every kept item would cost each one a
        # pass over the whole listing (QA-6).
        if not done:
            return
        rows = self._own.connection.execute('SELECT "folder", "root" FROM listing_mark').fetchall()
        with self._own.transaction() as connection:
            for folder, root in rows:
                prefix = f"{folder}{_SEPARATOR}"
                items = _items_of(self._own, folder)
                for relative, item in files_of(_root_of(root), items).items():
                    if prefix + relative in done:
                        connection.execute(_SETTLE, (folder, item.item))

    def _kept(self, folder: str) -> "_Kept | None":
        row = self._own.connection.execute(
            'SELECT "root", "mark" FROM listing_mark WHERE "folder" = ?', (folder,)
        ).fetchone()
        if row is None:
            return None
        flagged = self._own.connection.execute(
            'SELECT "item" FROM listed_item WHERE "folder" = ? AND "changed" = 1', (folder,)
        ).fetchall()
        return _Kept(
            listed=FolderItems(
                root=_root_of(row[0]), items=tuple(_items_of(self._own, folder).values())
            ),
            mark=None if row[1] is None else ListingMark(row[1]),
            flagged=frozenset(StoreItemId(item) for (item,) in flagged),
        )

    def _new_listing(
        self, folder: str, kept: "_Kept | None"
    ) -> tuple[FolderItems, ListingMark | None]:
        """Bring the kept listing up to date, or list the folder whole when that cannot be done."""
        if kept is not None and kept.mark is not None:
            try:
                since = self._changes.changes_since(folder, kept.mark)
            except ListingMarkRefusedError:
                # A mark that the storage no longer accepts, such as an expired delta link,
                # leaves one whole listing as the only sure way back (UC-10 main.2).
                pass
            else:
                updated = self._updated(folder, kept.listed, since.changes)
                if updated is not None:
                    return updated, since.mark
        whole = self._changes.list_whole(folder)
        # A missing folder keeps no mark: the changes that later make it name no item of the
        # kept listing, so only a whole listing finds its files (UC-10 main.2).
        return whole.listed, None if whole.listed.root is None else whole.mark

    def _updated(
        self, folder: str, kept: FolderItems, changes: Sequence[ItemChange]
    ) -> FolderItems | None:
        """Apply the changes to the kept listing; None when only a whole listing can follow them."""
        root = self._changes.identifier_of(folder)
        if root is None or root != kept.root:
            # The kept listing follows its folder by identifier. A folder removed, renamed or
            # moved, alone or with a folder above it, leaves its path to another folder or to
            # none, and the changes name no item of what lies there now (UC-10 main.2, E14).
            return None
        after = apply_changes(_by_identifier(kept), changes)
        for path, entering in folders_entering(root, _by_identifier(kept), after).items():
            # A folder that moves in brings files of which the storage lists no change, and a
            # listing of that folder alone finds them.
            part = self._changes.list_folder(f"{folder}{_SEPARATOR}{path}")
            if part.root != entering:
                # Another folder lies at that path by now, so only a whole listing places it.
                return None
            after.update((item.item, item) for item in part.items)
        return FolderItems(root, tuple(inside(root, after).values()))

    def _keep(
        self,
        folder: str,
        listed: FolderItems,
        mark: ListingMark | None,
        flags: frozenset[StoreItemId],
    ) -> None:
        with self._own.transaction() as connection:
            connection.execute('DELETE FROM listed_item WHERE "folder" = ?', (folder,))
            connection.executemany(
                "INSERT INTO listed_item"
                ' ("folder", "item", "parent", "name", "is_folder", "size", "modified", "changed")'
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                [
                    (
                        folder,
                        item.item,
                        item.parent,
                        item.name,
                        int(item.folder),
                        item.size,
                        item.modified,
                        int(item.item in flags),
                    )
                    for item in listed.items
                ],
            )
            connection.execute(
                'INSERT OR REPLACE INTO listing_mark ("folder", "root", "mark") VALUES (?, ?, ?)',
                (folder, listed.root, mark),
            )


@dataclass(frozen=True, slots=True)
class _Kept:
    """A folder's last listing as the module's file keeps it."""

    listed: FolderItems
    mark: ListingMark | None
    flagged: frozenset[StoreItemId]


def records_of(folder: SharedFolder) -> str:
    """Give the path of the folder's «records» folder, which holds its record files (D-582).

    Args:
        folder: One of the organisation's folders.

    Returns:
        The path from the store's root.
    """
    return f"{folder.folder}{_SEPARATOR}{RECORDS_FOLDER}"


def apply_changes(
    items: Mapping[StoreItemId, ListedItem], changes: Iterable[ItemChange]
) -> dict[StoreItemId, ListedItem]:
    """Apply a list of changes to a listing's items, oldest change first.

    The storage lists the changes of the whole account, so the items that follow may lie outside
    the listed folder; ``inside`` keeps the others.

    Args:
        items: The items by identifier.
        changes: The changes, oldest first.

    Returns:
        The items after the changes; a removed item is gone.
    """
    after = dict(items)
    for change in changes:
        if change.listed is None:
            after.pop(change.item, None)
        else:
            after[change.item] = change.listed
    return after


def folders_entering(
    root: StoreItemId,
    before: Mapping[StoreItemId, ListedItem],
    after: Mapping[StoreItemId, ListedItem],
) -> dict[str, StoreItemId]:
    """Name each folder that the changes placed inside the listed folder, where it was not before.

    A folder created or moved elsewhere in the account, or the listed folder itself, changes
    nothing inside the listing. A folder inside another one that enters comes with it, so only
    the outermost one is named.

    Args:
        root: The storage's identifier of the listed folder.
        before: The items of the last listing, each inside the listed folder, by identifier.
        after: The items after the changes, by identifier.

    Returns:
        Each entering folder's identifier by its path inside the listed folder.
    """
    placed = paths_of(root, after)
    entering = {item for item in placed if after[item].folder and item not in before}
    return {placed[item]: item for item in sorted(entering) if after[item].parent not in entering}


def inside(
    root: StoreItemId | None, items: Mapping[StoreItemId, ListedItem]
) -> dict[StoreItemId, ListedItem]:
    """Keep the items whose chain of folders reaches the listed folder.

    Args:
        root: The storage's identifier of the listed folder; None when it is missing.
        items: The items by identifier.

    Returns:
        The items inside the listed folder, by identifier.
    """
    return {item: items[item] for item in paths_of(root, items)}


def files_of(
    root: StoreItemId | None, items: Mapping[StoreItemId, ListedItem]
) -> dict[str, ListedItem]:
    """Give each file whose chain of folders reaches the listed folder, by its path inside it.

    Args:
        root: The storage's identifier of the listed folder; None when it is missing.
        items: The items by identifier.

    Returns:
        The files by their path inside the listed folder, its parts joined by «/».
    """
    return {
        path: items[item] for item, path in paths_of(root, items).items() if not items[item].folder
    }


def paths_of(
    root: StoreItemId | None, items: Mapping[StoreItemId, ListedItem]
) -> dict[StoreItemId, str]:
    """Give the path inside the listed folder of each item whose chain of folders reaches it.

    Args:
        root: The storage's identifier of the listed folder; None when it is missing.
        items: The items by identifier.

    Returns:
        Each placed item's path by its identifier; an item outside the listed folder has none.
    """
    if root is None:
        return {}
    paths: dict[StoreItemId, str | None] = {}

    def path_of(item: ListedItem, seen: frozenset[StoreItemId]) -> str | None:
        if item.item in paths:
            return paths[item.item]
        if item.parent == root:
            found: str | None = item.name
        else:
            parent = None if item.parent is None else items.get(item.parent)
            # A parent outside the listing, or a loop of parents, places the item nowhere.
            above = (
                None if parent is None or item.item in seen else path_of(parent, seen | {item.item})
            )
            found = None if above is None else f"{above}{_SEPARATOR}{item.name}"
        paths[item.item] = found
        return found

    placed: dict[StoreItemId, str] = {}
    for item in items.values():
        path = path_of(item, frozenset())
        if path is not None:
            placed[item.item] = path
    return placed


def changed_paths(before: Mapping[str, ListedItem], after: Mapping[str, ListedItem]) -> set[str]:
    """Name the paths that both listings hold with other content.

    ``content_of`` tells one content from another. A path that only one listing holds was added or
    removed, which the receiving turn and the repair already see.

    Args:
        before: The files of the earlier listing, by path.
        after: The files of the later listing, by path.

    Returns:
        The paths whose content changed.
    """
    return {
        path
        for path, item in after.items()
        if path in before and content_of(before[path]) != content_of(item)
    }


def content_of(item: ListedItem) -> tuple[StoreItemId, int, str]:
    """Give what tells one content of a listed file from another without a download.

    Args:
        item: The file as the storage lists it.

    Returns:
        Its identifier, its size and its time of change. A path holds other content once one of
        the three differs.
    """
    return (item.item, item.size, item.modified)


def _by_identifier(listed: FolderItems) -> dict[StoreItemId, ListedItem]:
    return {item.item: item for item in listed.items}


def _root_of(column: str | None) -> StoreItemId | None:
    return None if column is None else StoreItemId(column)


def _flags_after(kept: _Kept | None, listed: FolderItems) -> frozenset[StoreItemId]:
    """Name the items whose content changed, the ones that the repair has not resolved included."""
    if kept is None:
        return frozenset()
    before = files_of(kept.listed.root, _by_identifier(kept.listed))
    after = files_of(listed.root, _by_identifier(listed))
    changed = {after[path].item for path in changed_paths(before, after)}
    # A flag stays on its item wherever the item moved. ``_keep`` writes a row only for an item
    # still listed, so the flag of a removed item goes with its row.
    return frozenset(changed | kept.flagged)


def _items_of(own: OwnFile, folder: str) -> dict[StoreItemId, ListedItem]:
    rows = own.connection.execute(
        'SELECT "item", "parent", "name", "is_folder", "size", "modified"'
        ' FROM listed_item WHERE "folder" = ?',
        (folder,),
    ).fetchall()
    return {
        StoreItemId(item): ListedItem(
            item=StoreItemId(item),
            parent=StoreItemId(parent),
            name=name,
            folder=bool(is_folder),
            size=size,
            modified=modified,
        )
        for item, parent, name, is_folder, size, modified in rows
    }
