"""The search for the organisations that a person may join through a web storage (UC-44 main.2).

A person reaches an organisation in one of two ways: another person shares a folder with her, or
«PACHA · name» lies in a drive of her own or in a shared drive. The search asks for both, keeps each
folder once, and reads its founding record. ``joining`` then decides which folder counts.
"""

from collections.abc import Iterable, Iterator
from typing import Protocol

from pacha.shared_kernel.enumerations import StorageKind
from pacha.shared_kernel.identifiers import StorageAccountId
from pacha.synchronisation.adapters.folder_lookup import (
    ListedFolder,
    may_hold_an_organisation,
    shared_folder_reading,
)
from pacha.synchronisation.adapters.web_accounts import WebAccounts
from pacha.synchronisation.domain import SHARED_FOLDER
from pacha.synchronisation.folder_paths import FolderPaths
from pacha.synchronisation.ports import (
    CloudStore,
    CloudStoreRefusedError,
    ListingOccasion,
    SharedFolderReading,
    StoreItemId,
)


class IdentifyingStore(CloudStore, Protocol):
    """A cloud store that also names a folder by the storage's own identifier (``StoreChanges``)."""

    def identifier_of(self, folder: str) -> StoreItemId | None:
        """Give the storage's identifier of the folder at a path; None when nothing lies there.

        Raises:
            CloudStoreError: When the store did not answer.
        """


class SharedFolderSearch:
    """Finds the folders of an account that may hold an organisation, each with its reading."""

    def __init__(self, store: IdentifyingStore, web: WebAccounts) -> None:
        """Search through the running core's store and accounts.

        A person waits for the search, so both should give up on a silent storage sooner than an
        exchange does (``RcloneControl.giving_up_after``).

        Args:
            store: The cloud store that reaches each folder by its path.
            web: The accounts of Google Drive and OneDrive on this computer.
        """
        self._store = store
        self._web = web

    def folders_shared_with(
        self, account: StorageAccountId, occasion: ListingOccasion, kept: FolderPaths | None
    ) -> list[SharedFolderReading]:
        """List the folders that may hold an organisation, each with its founding record.

        Args:
            account: The account, which signed in on this computer.
            occasion: Whether she signs in now or PACHA opens.
            kept: The folders of the organisation that this computer keeps, or None. A start leaves
                them out, since PACHA runs in that organisation already (UC-44 V6).

        Returns:
            The folders that the storage shares with her, and then those of her own places.

        Raises:
            CloudStoreError: When nobody signed in with the account, or a storage did not answer.
        """
        known = self._identifiers_of(kept if occasion is ListingOccasion.START else None)
        return [
            reading
            for storage in self._web.storages_of(account)
            for folder in self._each_once(self._listed(storage, account, occasion), known)
            if (reading := self._reading_of(folder, storage)) is not None
        ]

    def _identifiers_of(self, kept: FolderPaths | None) -> set[StoreItemId]:
        """Give the identifier of the shared folder that this computer keeps, or an empty set."""
        shared = None if kept is None else kept.path_of(SHARED_FOLDER)
        try:
            identifier = None if shared is None else self._store.identifier_of(shared)
        except CloudStoreRefusedError:
            # The storage withdrew the kept folder from her, so it lists that folder no more.
            identifier = None
        return set() if identifier is None else {identifier}

    def _listed(
        self, storage: StorageKind, account: StorageAccountId, occasion: ListingOccasion
    ) -> list[ListedFolder]:
        return [
            *self._web.shared_folders(storage, account, occasion),
            *self._in_her_places(storage, account),
        ]

    def _in_her_places(
        self, storage: StorageKind, account: StorageAccountId
    ) -> Iterator[ListedFolder]:
        """Look for «PACHA · name» at the top of each drive that a founder could have picked."""
        for place in self._web.places_for(storage, account):
            for name in self._store.list_folders(place.place):
                if name != SHARED_FOLDER and may_hold_an_organisation(name):
                    # A place ends in the drive's identifier, and nobody shared her own folder.
                    drive = place.place.rpartition("/")[2]
                    yield ListedFolder(name, f"{place.place}/{name}", held_by=drive, shared_by="")

    def _each_once(
        self, listed: Iterable[ListedFolder], known: set[StoreItemId]
    ) -> Iterator[ListedFolder]:
        """Leave out a folder that the storage gave in another way too, and one already known.

        The storage may list «PACHA · name» and also the «shared» inside it, each by an identifier
        of its own, so the identifier of «shared» tells that both are one folder. A whole folder
        comes first, since it reaches the coordinators' files too.
        """
        seen = set(known)
        for folder in sorted(listed, key=lambda each: each.lone):
            try:
                identifier = self._store.identifier_of(folder.shared_folder)
            except CloudStoreRefusedError:
                # A folder that she may see and not open holds nothing for her, and it must not
                # hide the others.
                continue
            # «PACHA · name» without «shared» inside is no organisation's folder (D-354).
            if identifier is not None and identifier not in seen:
                seen.add(identifier)
                yield folder

    def _reading_of(self, folder: ListedFolder, storage: StorageKind) -> SharedFolderReading | None:
        """Read the founding record; None for a folder that refuses her what is inside it."""
        try:
            return shared_folder_reading(self._store, folder, storage)
        except CloudStoreRefusedError:
            return None
