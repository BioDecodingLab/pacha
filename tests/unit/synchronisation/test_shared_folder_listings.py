"""The folders that Google Drive and OneDrive list as shared with a person (UC-44 main.2).

Each test plays the storage's side in the form of its public documentation. A listing also names
folders and files of the person's own life, which PACHA must neither keep nor repeat (QA-0).
"""

from collections.abc import Callable

import pytest

from pacha.synchronisation.adapters.folder_lookup import ListedFolder
from pacha.synchronisation.adapters.shared_folders import (
    folders_on_google_drive,
    folders_on_one_drive,
)
from pacha.synchronisation.adapters.store_changes import ApiReply, ProviderApi
from pacha.synchronisation.ports import CloudStoreError
from tests.support.shared_folder_replies import (
    ScriptedApi,
    drive_folder,
    graph_folder,
    graph_person,
    hits,
    page,
)

_REMOTE = "pacha-drive-0123456789abcdef"
_ONE = "pacha-onedrive-0123456789abcdef"
_CELIA = {
    "displayName": "Celia Ibarra",
    "emailAddress": "celia@example.org",
    "permissionId": "p-celia",
}
_DARIO = {
    "displayName": "Darío Lugo",
    "emailAddress": "dario@example.org",
    "permissionId": "p-dario",
}
# The addresses stand in full, so a wrong one in the code fails here.
_DRIVE_FILES = "https://www.googleapis.com/drive/v3/files"
_SEARCH_SHARED = "https://graph.microsoft.com/v1.0/me/drive/search(q='shared')"
_SEARCH_PACHA = "https://graph.microsoft.com/v1.0/me/drive/search(q='PACHA')"


# Google Drive -----------------------------------------------------------------------------------


def test_drive_is_asked_for_shared_folders_of_both_names_in_every_drive() -> None:
    api = ScriptedApi([page([])])

    listed = folders_on_google_drive(api, _REMOTE)

    assert not listed
    question = {
        "q": (
            "sharedWithMe = true and trashed = false"
            " and mimeType = 'application/vnd.google-apps.folder'"
            " and (name = 'shared' or name contains 'PACHA')"
        ),
        "supportsAllDrives": "true",
        "includeItemsFromAllDrives": "true",
        "fields": "nextPageToken,files(id,name,driveId,owners,sharingUser)",
    }
    assert api.asked == [(_DRIVE_FILES, question)]


def test_drive_gives_a_whole_folder_with_its_sharer_and_its_owner() -> None:
    api = ScriptedApi([page([drive_folder("W", "PACHA · Ridge", sharer=_CELIA, owner=_CELIA)])])

    (folder,) = folders_on_google_drive(api, _REMOTE)

    assert folder == ListedFolder("PACHA · Ridge", f"{_REMOTE}/W", "p-celia", "Celia Ibarra")
    assert folder.shared_folder == f"{_REMOTE}/W/shared"


def test_two_folders_named_shared_from_two_people_keep_two_paths_and_two_holders() -> None:
    entries = [
        drive_folder("A", "shared", sharer=_CELIA, owner=_CELIA),
        drive_folder("B", "shared", sharer=_DARIO, owner=_DARIO),
    ]

    listed = folders_on_google_drive(ScriptedApi([page(entries)]), _REMOTE)

    assert [folder.shared_folder for folder in listed] == [f"{_REMOTE}/A", f"{_REMOTE}/B"]
    assert [folder.held_by for folder in listed] == ["p-celia", "p-dario"]


def test_every_page_of_drive_is_read_with_the_token_of_the_page_before() -> None:
    first = page([drive_folder("A", "shared")], nextPageToken="second")
    api = ScriptedApi([first, page([drive_folder("B", "shared")])])

    listed = folders_on_google_drive(api, _REMOTE)

    assert [folder.path for folder in listed] == [f"{_REMOTE}/A", f"{_REMOTE}/B"]
    (_, before), (_, after) = api.asked
    assert "pageToken" not in before
    assert after == {**before, "pageToken": "second"}


def test_a_folder_of_a_shared_drive_is_held_by_the_drive_and_not_by_a_person() -> None:
    # Google leaves the owner out here, and the entry names one to show which of the two counts.
    entry = drive_folder("A", "shared", sharer=_CELIA, owner=_DARIO, drive="0Afauna")

    (folder,) = folders_on_google_drive(ScriptedApi([page([entry])]), _REMOTE)

    assert (folder.held_by, folder.shared_by) == ("0Afauna", "Celia Ibarra")


@pytest.mark.parametrize(
    ("sharer", "shown"),
    [
        (None, ""),
        ({}, ""),
        ({"emailAddress": "celia@example.org"}, "celia@example.org"),
        ({"displayName": "", "emailAddress": "celia@example.org"}, "celia@example.org"),
    ],
    ids=["nobody", "a person without fields", "an address", "an empty name"],
)
def test_drive_s_sharer_falls_back_to_her_address_and_then_to_nobody(
    sharer: dict[str, str] | None, shown: str
) -> None:
    api = ScriptedApi([page([drive_folder("A", "shared", sharer=sharer)])])

    (folder,) = folders_on_google_drive(api, _REMOTE)

    assert folder.shared_by == shown


@pytest.mark.parametrize(
    ("owner", "held_by"),
    [({"emailAddress": "celia@example.org"}, "celia@example.org"), ({}, "A"), (None, "A")],
    ids=["an address alone", "an owner without fields", "no owner"],
)
def test_a_folder_whose_holder_drive_leaves_out_is_held_by_itself(
    owner: dict[str, str] | None, held_by: str
) -> None:
    api = ScriptedApi([page([drive_folder("A", "shared", owner=owner)])])

    (folder,) = folders_on_google_drive(api, _REMOTE)

    assert folder.held_by == held_by


@pytest.mark.parametrize(
    "name", ["PACHA fotos", "PACHA", "PACHA · ", "Shared", "shared fotos", "pacha · Ridge"]
)
def test_a_folder_of_another_name_never_counts_on_either_storage(name: str) -> None:
    drive = ScriptedApi([page([drive_folder("X", name, sharer=_CELIA)])])
    graph = ScriptedApi([hits([graph_folder("X", name)]), hits([])])

    assert not folders_on_google_drive(drive, _REMOTE)
    assert not folders_on_one_drive(graph, _ONE)


# OneDrive ---------------------------------------------------------------------------------------


def test_onedrive_is_searched_for_each_word_and_gives_each_folder_by_its_drive() -> None:
    shared = {"sharedBy": graph_person("Celia Ibarra"), "owner": graph_person("Darío Lugo")}
    api = ScriptedApi(
        [
            hits([graph_folder("01J7", "shared", shared=shared)]),
            hits([graph_folder("01K8", "PACHA · Ridge", drive="b!dario")]),
        ]
    )

    listed = folders_on_one_drive(api, _ONE)

    assert listed == [
        ListedFolder("shared", f"{_ONE}/b!celia,01J7", "b!celia", "Celia Ibarra"),
        ListedFolder("PACHA · Ridge", f"{_ONE}/b!dario,01K8", "b!dario", ""),
    ]
    assert api.asked == [(_SEARCH_SHARED, {}), (_SEARCH_PACHA, {})]


def test_every_page_of_a_search_is_read_before_the_next_word() -> None:
    link = f"{_SEARCH_SHARED}?$skiptoken=2"
    api = ScriptedApi(
        [
            hits([graph_folder("1", "shared")], next_link=link),
            hits([graph_folder("2", "shared")]),
            hits([]),
        ]
    )

    listed = folders_on_one_drive(api, _ONE)

    assert [folder.path for folder in listed] == [f"{_ONE}/b!celia,1", f"{_ONE}/b!celia,2"]
    assert [url for url, _ in api.asked] == [_SEARCH_SHARED, link, _SEARCH_PACHA]


def test_a_link_that_leaves_microsoft_never_receives_the_token() -> None:
    api = ScriptedApi([hits([], next_link="https://example.org/v1.0/next"), hits([])])

    with pytest.raises(CloudStoreError, match="outside its address"):
        folders_on_one_drive(api, _ONE)

    assert [url for url, _ in api.asked] == [_SEARCH_SHARED]


@pytest.mark.parametrize(
    ("shared", "shown"),
    [
        (None, ""),
        ({}, ""),
        ({"owner": graph_person("Celia Ibarra")}, "Celia Ibarra"),
        ({"sharedBy": {}, "owner": graph_person("Celia Ibarra")}, "Celia Ibarra"),
        ({"sharedBy": {"user": {"email": "celia@example.org"}}}, "celia@example.org"),
    ],
    ids=["nothing", "nobody", "an owner", "a sharer without a person", "an address"],
)
def test_graph_s_sharer_comes_before_the_owner_and_may_be_nobody(
    shared: dict[str, object] | None, shown: str
) -> None:
    api = ScriptedApi([hits([graph_folder("1", "shared", shared=shared)]), hits([])])

    (folder,) = folders_on_one_drive(api, _ONE)

    assert folder.shared_by == shown


def _without(key: str) -> dict[str, object]:
    """Write a shared folder whose «remoteItem» lacks one of its parts."""
    hit = graph_folder("1", "shared")
    remote = hit["remoteItem"]
    assert isinstance(remote, dict)
    return {**hit, "remoteItem": {name: part for name, part in remote.items() if name != key}}


@pytest.mark.parametrize(
    "hit",
    [
        {"id": "own", "name": "shared", "folder": {"childCount": 3}},
        _without("folder"),
        _without("parentReference"),
        {"id": "nameless"},
    ],
    ids=["her own folder", "a file that mentions the word", "no drive to reach it", "no name"],
)
def test_a_hit_that_is_no_reachable_shared_folder_is_dropped(hit: dict[str, object]) -> None:
    assert not folders_on_one_drive(ScriptedApi([hits([hit]), hits([])]), _ONE)


def test_a_folder_counts_when_the_hit_and_not_its_remote_item_has_the_folder_s_facet() -> None:
    hit = {**_without("folder"), "folder": {"childCount": 1}}

    (folder,) = folders_on_one_drive(ScriptedApi([hits([hit]), hits([])]), _ONE)

    assert folder.path == f"{_ONE}/b!celia,1"


# Both storages ----------------------------------------------------------------------------------


@pytest.mark.parametrize("list_folders", [folders_on_google_drive, folders_on_one_drive])
def test_a_refused_question_is_the_storage_s_failure_and_no_empty_listing(
    list_folders: Callable[[ProviderApi, str], object],
) -> None:
    refused = ApiReply(403, {"error": {"code": 403, "message": "invented refusal"}})

    with pytest.raises(CloudStoreError, match="403"):
        list_folders(ScriptedApi([refused]), _REMOTE)


@pytest.mark.parametrize(
    ("list_folders", "answer"),
    [
        (folders_on_google_drive, page([{"id": 7, "name": "Análisis de sangre"}])),
        (folders_on_one_drive, hits([{"name": ["Análisis de sangre"]}])),
    ],
    ids=["Google Drive", "OneDrive"],
)
def test_an_answer_in_another_form_fails_without_naming_a_folder_of_hers(
    list_folders: Callable[[ProviderApi, str], object], answer: ApiReply
) -> None:
    with pytest.raises(CloudStoreError) as caught:
        list_folders(ScriptedApi([answer]), _REMOTE)

    assert "sangre" not in f"{caught.value} {caught.value.__cause__}"
