"""The folders that Google Drive and OneDrive list as shared with a person (UC-44 main.2).

rclone v1.76.0 lists what others share with an account, but it names no sharer, so PACHA asks each
storage's own API with the token that rclone keeps. A listing also shows folders that have nothing
to do with PACHA, so each function keeps only those that ``may_hold_an_organisation``. It neither
logs nor reports any other name, since those folders are private to the person (QA-0).

The questions and the answers come from the storages' public documents, read on 23 December 2026:

- developers.google.com/workspace/drive/api/reference/rest/v3/files/list and its guide of search
  terms describe «sharedWithMe», «sharingUser» and the two parameters of shared drives.
- learn.microsoft.com/graph/api/driveitem-search says that a search of a person's drive also gives
  the items that others share with her, each with a «remoteItem».
"""

from collections.abc import Iterator
from typing import Final

from pacha.synchronisation.adapters.folder_lookup import ListedFolder, may_hold_an_organisation
from pacha.synchronisation.adapters.provider_replies import (
    DriveSharedFolder,
    DriveSharedFolders,
    GraphFound,
    GraphFoundPage,
)
from pacha.synchronisation.adapters.store_changes import (
    DRIVE_API,
    DRIVE_FOLDER,
    GRAPH_API,
    ProviderApi,
    graph_link,
    read_reply,
)
from pacha.synchronisation.domain import SHARED_FOLDER

# Drive compares «name contains» with the start of each word, so «PACHA» finds «PACHA · name».
_DRIVE_QUESTION: Final = {
    "q": (
        "sharedWithMe = true and trashed = false"
        f" and mimeType = '{DRIVE_FOLDER}'"
        f" and (name = '{SHARED_FOLDER}' or name contains 'PACHA')"
    ),
    "supportsAllDrives": "true",
    "includeItemsFromAllDrives": "true",
    "fields": "nextPageToken,files(id,name,driveId,owners,sharingUser)",
}
_GRAPH_WORDS: Final = (SHARED_FOLDER, "PACHA")


def folders_on_google_drive(api: ProviderApi, remote: str) -> list[ListedFolder]:
    """List the folders that others share with a Google account, page by page.

    Args:
        api: The Drive API, with the account's token.
        remote: rclone's name of the account's remote, which starts each folder's path.

    Returns:
        Each folder that may hold an organisation, with its sharer.

    Raises:
        CloudStoreError: When a page did not arrive as documented.
    """
    return [
        _google_folder(found, remote)
        for page in _pages_of_drive(api)
        for found in page.files
        if may_hold_an_organisation(found.name)
    ]


def folders_on_one_drive(api: ProviderApi, remote: str) -> list[ListedFolder]:
    """List the folders that others share with a Microsoft account, one search for each word.

    Args:
        api: Microsoft Graph, with the account's token.
        remote: rclone's name of the account's remote, which starts each folder's path.

    Returns:
        Each folder that may hold an organisation, with its sharer.

    Raises:
        CloudStoreError: When a page did not arrive as documented, or its link to the next page
            leaves Microsoft's address.
    """
    return [
        folder
        for word in _GRAPH_WORDS
        for found in _hits_of_graph(api, word)
        if (folder := _graph_folder(found, remote)) is not None
    ]


def _pages_of_drive(api: ProviderApi) -> Iterator[DriveSharedFolders]:
    question = dict(_DRIVE_QUESTION)
    while True:
        page = read_reply(DriveSharedFolders, api.get(f"{DRIVE_API}files", question))
        yield page
        if page.next_page_token is None:
            return
        question["pageToken"] = page.next_page_token


def _hits_of_graph(api: ProviderApi, word: str) -> Iterator[GraphFound]:
    link: str | None = f"{GRAPH_API}me/drive/search(q='{word}')"
    while link is not None:
        page = read_reply(GraphFoundPage, api.get(link, {}))
        yield from page.items
        link = None if page.next_link is None else graph_link(page.next_link)


def _google_folder(found: DriveSharedFolder, remote: str) -> ListedFolder:
    """Read one folder of Drive; a folder of a shared drive belongs to the drive, to no person."""
    owner = next((person.key for person in found.owners if person.key), None)
    return ListedFolder(
        name=found.name,
        path=f"{remote}/{found.item_id}",
        # Two folders whose holder Drive leaves out never count as one holder's.
        held_by=found.drive or owner or found.item_id,
        shared_by="" if found.sharer is None else found.sharer.shown,
    )


def _graph_folder(found: GraphFound, remote: str) -> ListedFolder | None:
    """Read one hit of Graph's search; None for one that is no folder shared for PACHA.

    The search also gives her own items, which carry no «remoteItem», and every file whose text
    holds the word.
    """
    item = found.remote
    if item is None or item.drive is None or not (found.is_folder or item.is_folder):
        return None
    if not may_hold_an_organisation(found.name):
        return None
    return ListedFolder(
        name=found.name,
        path=f"{remote}/{item.drive},{item.item_id}",
        held_by=item.drive,
        shared_by=item.sharer,
    )
