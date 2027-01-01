"""The lists of changes of Google Drive and OneDrive, read from invented replies.

The replies follow the forms that Drive's «changes» and Graph's «delta» document, and rclone's
remote control answers as its documentation shows. No test reaches a real storage: the agents
hold no test account (choice 6 of the test strategy).
"""

import json
import traceback
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from io import BytesIO
from typing import cast

import pytest
import requests

from pacha.synchronisation.adapters.store_changes import (
    DRIVE_API,
    GRAPH_API,
    ApiChange,
    ApiReply,
    GoogleDriveChanges,
    OneDriveChanges,
    RcloneChanges,
    RcloneToken,
    RequestsApi,
    api_reply_of,
)
from pacha.synchronisation.ports import (
    CloudStoreError,
    CloudStoreUnreachableError,
    FolderItems,
    ItemChange,
    ListedItem,
    ListingMark,
    ListingMarkRefusedError,
    StorageTellsNothingError,
    StoredFileMissingError,
    StoreItemId,
)
from tests.support.shared_folder_replies import ReadingApi

FOLDER = "PACHA · Ridge/shared/records"
DRIVE_FIELDS = (
    "nextPageToken,newStartPageToken,"
    "changes(fileId,removed,file(name,parents,size,modifiedTime,trashed,mimeType))"
)
DAY = {"Path": "2030-01-07", "Size": -1, "ModTime": "t", "IsDir": True, "ID": "d1"}
FILE = {"Path": "2030-01-07/a.jsonl", "Size": 9, "ModTime": "t", "IsDir": False, "ID": "f1"}
ROOT: dict[str, object] = {"Path": "", "Size": -1, "ModTime": "t", "IsDir": True, "ID": "r1"}


def _id(text: str) -> StoreItemId:
    return StoreItemId(text)


@dataclass
class _Api(ReadingApi):
    """Answers each request with the next invented reply, and logs it in the shared log."""

    replies: list[ApiReply]
    calls: list[str] = field(default_factory=list)
    asked: list[tuple[str, Mapping[str, str]]] = field(default_factory=list)

    def get(self, url: str, params: Mapping[str, str]) -> ApiReply:
        self.calls.append(f"api {url}")
        self.asked.append((url, dict(params)))
        return self.replies.pop(0)


def _stat_of(item: dict[str, object]) -> dict[str, object]:
    return {"item": item}


@dataclass
class _Rclone:
    """Answers rclone's commands with an invented folder, and logs each in the shared log.

    Attributes:
        calls: The shared log of the API's and rclone's calls.
        items: The items that «operations/list» gives.
        stat: The answer of «operations/stat»; None when rclone finds nothing at the path.
        listed: False when «operations/list» finds nothing at the path.
        config: The answer of «config/get».
    """

    calls: list[str] = field(default_factory=list)
    items: list[dict[str, object]] = field(default_factory=lambda: [DAY, FILE])
    stat: dict[str, object] | None = field(default_factory=lambda: _stat_of(ROOT))
    listed: bool = True
    config: dict[str, object] = field(default_factory=dict)
    params: list[Mapping[str, object]] = field(default_factory=list)

    def call(self, command: str, params: Mapping[str, object]) -> dict[str, object]:
        self.calls.append(f"rclone {command}")
        self.params.append(params)
        if command == "operations/stat":
            if self.stat is None:
                raise StoredFileMissingError(FOLDER)
            return self.stat
        if command == "operations/list":
            if not self.listed:
                raise StoredFileMissingError(FOLDER)
            return {"list": self.items}
        if command == "config/get":
            return self.config
        return {}


def _shared(replies: Iterable[ApiReply]) -> tuple[_Api, _Rclone]:
    calls: list[str] = []
    # _Api empties its list as it answers, and pytest keeps the values of a parametrized case for
    # the whole process. `mutmut run` alone runs every test twice in one process, and its second
    # run would find the case's list empty. A copy leaves the case whole (D-1119).
    return _Api(list(replies), calls), _Rclone(calls)


def test_drive_takes_the_page_token_before_it_lists_and_places_each_item_by_its_parent() -> None:
    api, rclone = _shared([ApiReply(200, {"startPageToken": "41"})])

    whole = GoogleDriveChanges(rclone, "drive:", api).list_whole(FOLDER)

    assert whole.mark == "41"
    assert whole.listed.root == "r1"
    assert set(whole.listed.items) == {
        ListedItem(_id("d1"), _id("r1"), "2030-01-07", folder=True, size=0, modified="t"),
        ListedItem(_id("f1"), _id("d1"), "a.jsonl", folder=False, size=9, modified="t"),
    }
    # A change made while rclone lists comes after the token, so the next list of changes
    # names it.
    assert api.calls == [
        f"api {DRIVE_API}changes/startPageToken",
        "rclone operations/stat",
        "rclone operations/list",
    ]


def test_drive_reads_every_page_of_changes_and_keeps_the_new_start_token() -> None:
    added = {
        "fileId": "f2",
        "removed": False,
        "file": {
            "name": "b.jsonl",
            "parents": ["d1"],
            "size": "120",
            "modifiedTime": "2030-01-07T10:41:00.000Z",
            "mimeType": "application/json",
        },
    }
    day = {
        "fileId": "d2",
        "file": {
            "name": "2030-01-08",
            "parents": ["r1"],
            "modifiedTime": "2030-01-08T08:00:00.000Z",
            "mimeType": "application/vnd.google-apps.folder",
        },
    }
    trashed = {
        "fileId": "f1",
        "file": {"name": "a.jsonl", "trashed": True, "modifiedTime": "t", "mimeType": "x"},
    }
    removed = {
        "fileId": "f4",
        "removed": True,
        "file": {"name": "d.jsonl", "modifiedTime": "t", "mimeType": "application/json"},
    }
    shared_drive = {"changeType": "drive", "driveId": "x"}
    api, rclone = _shared(
        [
            ApiReply(200, {"nextPageToken": "42", "changes": [added, day]}),
            ApiReply(200, {"newStartPageToken": "43", "changes": [trashed, shared_drive, removed]}),
        ]
    )

    since = GoogleDriveChanges(rclone, "drive:", api).changes_since(FOLDER, ListingMark("41"))

    assert since.mark == "43"
    assert since.changes == (
        ItemChange(
            _id("f2"),
            ListedItem(
                _id("f2"),
                _id("d1"),
                "b.jsonl",
                folder=False,
                size=120,
                modified="2030-01-07T10:41:00.000Z",
            ),
        ),
        ItemChange(
            _id("d2"),
            ListedItem(
                _id("d2"),
                _id("r1"),
                "2030-01-08",
                folder=True,
                size=0,
                modified="2030-01-08T08:00:00.000Z",
            ),
        ),
        ItemChange(_id("f1"), None),
        ItemChange(_id("f4"), None),
    )
    # Drive leaves out the items of shared drives unless both flags ask for them.
    assert api.asked == [
        (
            f"{DRIVE_API}changes",
            {
                "pageToken": token,
                "pageSize": "1000",
                "includeRemoved": "true",
                "includeItemsFromAllDrives": "true",
                "supportsAllDrives": "true",
                "fields": DRIVE_FIELDS,
            },
        )
        for token in ("41", "42")
    ]


@pytest.mark.parametrize("status", [400, 404])
def test_drive_refuses_a_page_token_it_no_longer_reads(status: int) -> None:
    api, rclone = _shared([ApiReply(status, {"error": {"message": "Invalid Value"}})])

    with pytest.raises(ListingMarkRefusedError):
        GoogleDriveChanges(rclone, "drive:", api).changes_since(FOLDER, ListingMark("1"))


def test_a_failed_page_is_the_stores_failure_and_no_refusal() -> None:
    # The second answer reads as a page, yet its status alone makes it a failure.
    api, rclone = _shared(
        [
            ApiReply(200, {"nextPageToken": "2", "changes": []}),
            ApiReply(503, {"newStartPageToken": "3", "changes": []}),
        ]
    )

    with pytest.raises(CloudStoreError) as raised:
        GoogleDriveChanges(rclone, "drive:", api).changes_since(FOLDER, ListingMark("1"))

    assert not isinstance(raised.value, ListingMarkRefusedError)


_FILE_FIELDS = {"name": "b.jsonl", "modifiedTime": "t", "mimeType": "application/json"}


@pytest.mark.parametrize(
    "page",
    [
        {"changes": []},
        {
            "newStartPageToken": "2",
            "changes": [
                {"fileId": "f2", "file": {"name": "b.jsonl", "mimeType": "application/json"}}
            ],
        },
        {"newStartPageToken": "2", "changes": [{"fileId": "", "file": _FILE_FIELDS}]},
        {
            "newStartPageToken": "2",
            "changes": [{"fileId": "f2", "file": {"modifiedTime": "t", "mimeType": "x"}}],
        },
        {
            "newStartPageToken": "2",
            "changes": [{"fileId": "f2", "file": {"name": "b.jsonl", "modifiedTime": "t"}}],
        },
        {"nextPageToken": "", "changes": []},
        {"newStartPageToken": "", "changes": []},
        {
            "newStartPageToken": "2",
            "changes": [{"fileId": "f2", "file": {**_FILE_FIELDS, "size": "12a"}}],
        },
        {
            "newStartPageToken": "2",
            "changes": [{"fileId": "f2", "file": {**_FILE_FIELDS, "size": 12}}],
        },
        {"newStartPageToken": "2", "changes": "none"},
    ],
    ids=[
        "no-token",
        "no-time",
        "empty-file-id",
        "no-name",
        "no-mime-type",
        "empty-next-page-token",
        "empty-start-token",
        "size-not-decimal",
        "size-not-text",
        "changes-not-a-list",
    ],
)
def test_a_drive_page_in_another_form_is_the_stores_failure(page: dict[str, object]) -> None:
    api, rclone = _shared([ApiReply(200, page)])

    with pytest.raises(CloudStoreError) as raised:
        GoogleDriveChanges(rclone, "drive:", api).changes_since(FOLDER, ListingMark("1"))

    assert not isinstance(raised.value, ListingMarkRefusedError)


def test_onedrive_follows_the_next_links_and_keeps_the_new_delta_link() -> None:
    file = {
        "id": "f3",
        "name": "c.jsonl",
        "size": 88,
        "lastModifiedDateTime": "2030-01-07T10:42:00Z",
        "parentReference": {"id": "d1"},
        "file": {},
    }
    folder = {
        "id": "d2",
        "name": "2030-01-08",
        "size": 300,
        "lastModifiedDateTime": "2030-01-08T08:00:00Z",
        "parentReference": {"id": "r1"},
        "folder": {"childCount": 0},
    }
    following = f"{GRAPH_API}me/drive/root/delta?token=next"
    api, rclone = _shared(
        [
            ApiReply(200, {"value": [file], "@odata.nextLink": following}),
            ApiReply(
                200,
                {
                    "value": [folder, {"id": "f1", "deleted": {}}],
                    "@odata.deltaLink": f"{GRAPH_API}me/drive/root/delta?token=L2",
                },
            ),
        ]
    )
    first = f"{GRAPH_API}me/drive/root/delta?token=L1"

    since = OneDriveChanges(rclone, "od:", api).changes_since(FOLDER, ListingMark(first))

    assert since.mark == f"{GRAPH_API}me/drive/root/delta?token=L2"
    assert since.changes == (
        ItemChange(
            _id("f3"),
            ListedItem(
                _id("f3"),
                _id("d1"),
                "c.jsonl",
                folder=False,
                size=88,
                modified="2030-01-07T10:42:00Z",
            ),
        ),
        ItemChange(
            _id("d2"),
            ListedItem(
                _id("d2"),
                _id("r1"),
                "2030-01-08",
                folder=True,
                size=0,
                modified="2030-01-08T08:00:00Z",
            ),
        ),
        ItemChange(_id("f1"), None),
    )
    assert [url for url, _ in api.asked] == [first, following]


def test_onedrive_takes_the_latest_delta_link_before_it_lists() -> None:
    link = f"{GRAPH_API}me/drive/root/delta?token=L0"
    api, rclone = _shared([ApiReply(200, {"@odata.deltaLink": link}), ApiReply(200, {"id": "r1"})])

    whole = OneDriveChanges(rclone, "od:", api).list_whole(FOLDER)

    assert whole.mark == link
    assert whole.listed.root == "r1"
    assert api.asked[0][1] == {"token": "latest"}
    # The link comes first, so a change made while rclone lists follows it; the folder is then
    # looked up in the account's own drive.
    assert api.calls == [
        f"api {GRAPH_API}me/drive/root/delta",
        "rclone operations/stat",
        "rclone operations/list",
        f"api {GRAPH_API}me/drive/items/r1",
    ]


def test_a_onedrive_folder_outside_the_accounts_own_drive_keeps_no_delta_link() -> None:
    link = f"{GRAPH_API}me/drive/root/delta?token=L0"
    api, rclone = _shared(
        [ApiReply(200, {"@odata.deltaLink": link}), ApiReply(404, {"error": {"code": "x"}})]
    )

    whole = OneDriveChanges(rclone, "od:", api).list_whole(FOLDER)

    # The account's delta never names the files of another person's drive, so each look lists
    # this folder whole.
    assert whole.mark is None
    assert len(whole.listed.items) == 2


@pytest.mark.parametrize(
    ("storage", "start"),
    [
        (GoogleDriveChanges, {"startPageToken": ""}),
        (OneDriveChanges, {"@odata.deltaLink": "https://example.org/delta"}),
        (OneDriveChanges, {}),
    ],
    ids=["drive-empty-page-token", "onedrive-link-outside-graph", "onedrive-no-delta-link"],
)
def test_a_start_of_the_changes_in_another_form_is_the_stores_failure_and_lists_nothing(
    storage: type[GoogleDriveChanges | OneDriveChanges], start: dict[str, object]
) -> None:
    api, rclone = _shared([ApiReply(200, start)])

    with pytest.raises(CloudStoreError):
        storage(rclone, "drive:", api).list_whole(FOLDER)

    assert not [call for call in rclone.calls if call.startswith("rclone")]


@pytest.mark.parametrize(
    "storage", [GoogleDriveChanges, OneDriveChanges], ids=["drive", "onedrive"]
)
def test_a_web_storage_names_the_folder_at_a_path_from_rclones_stat_alone(
    storage: type[GoogleDriveChanges | OneDriveChanges],
) -> None:
    api, rclone = _shared([])

    named = storage(rclone, "drive:", api).identifier_of(FOLDER)

    assert named == "r1"
    assert rclone.calls == ["rclone operations/stat"]
    assert rclone.params == [{"fs": "drive:", "remote": FOLDER}]


def test_an_item_of_another_drive_goes_by_the_identifier_that_graph_gives_it() -> None:
    # rclone writes it as «drive#item», while the list of changes and a shared folder's
    # «remoteItem» name the item alone.
    api, rclone = _shared([])
    rclone.stat = _stat_of({**ROOT, "ID": "b!celia#01J7"})

    assert OneDriveChanges(rclone, "od:", api).identifier_of(FOLDER) == "01J7"


@pytest.mark.parametrize(
    "storage", [GoogleDriveChanges, OneDriveChanges], ids=["drive", "onedrive"]
)
def test_the_root_of_a_store_goes_by_the_identifier_that_its_path_gives(
    storage: type[GoogleDriveChanges | OneDriveChanges],
) -> None:
    api, rclone = _shared([])
    changes = storage(rclone, "drive,root_folder_id=1AbC:", api, _id("1AbC"))

    assert changes.identifier_of("") == "1AbC"
    # rclone gives the root no identifier, so nothing asks for one.
    assert not rclone.calls
    assert changes.identifier_of("records") == "r1"
    assert changes.list_folder("").root == "1AbC"


def test_onedrive_keeps_no_delta_link_for_a_missing_folder_and_looks_nothing_up() -> None:
    link = f"{GRAPH_API}me/drive/root/delta?token=L0"
    api, rclone = _shared([ApiReply(200, {"@odata.deltaLink": link})])
    rclone.stat = None

    whole = OneDriveChanges(rclone, "od:", api).list_whole(FOLDER)

    assert whole.mark is None
    assert [url for url, _ in api.asked] == [f"{GRAPH_API}me/drive/root/delta"]


def test_onedrive_refuses_an_expired_delta_link() -> None:
    api, rclone = _shared([ApiReply(410, {"error": {"code": "resyncRequired"}})])

    with pytest.raises(ListingMarkRefusedError):
        OneDriveChanges(rclone, "od:", api).changes_since(
            FOLDER, ListingMark(f"{GRAPH_API}me/drive/root/delta?token=L1")
        )


@pytest.mark.parametrize(
    "replies",
    [
        (ApiReply(200, {"value": [], "@odata.nextLink": "https://example.org/next"}),),
        (ApiReply(200, {"value": [], "@odata.deltaLink": "https://example.org/delta"}),),
    ],
    ids=["next-link", "delta-link"],
)
def test_a_link_outside_microsoft_graph_is_never_followed(replies: tuple[ApiReply, ...]) -> None:
    api, rclone = _shared(replies)
    first = f"{GRAPH_API}me/drive/root/delta?token=L1"

    with pytest.raises(CloudStoreError):
        OneDriveChanges(rclone, "od:", api).changes_since(FOLDER, ListingMark(first))

    assert [url for url, _ in api.asked] == [first]


def test_a_kept_delta_link_outside_microsoft_graph_is_never_followed() -> None:
    api, rclone = _shared([])

    with pytest.raises(CloudStoreError):
        OneDriveChanges(rclone, "od:", api).changes_since(
            FOLDER, ListingMark("https://example.org/delta")
        )

    assert not api.asked


@pytest.mark.parametrize(
    "item",
    [
        {"id": "f3", "lastModifiedDateTime": "t"},
        {"id": "f3", "name": "c.jsonl"},
        {"id": "", "name": "c.jsonl", "lastModifiedDateTime": "t"},
        {"id": "", "deleted": {}},
        {"id": "f3", "name": "c.jsonl", "lastModifiedDateTime": "t", "parentReference": {"id": ""}},
        {"id": "f3", "name": "c.jsonl", "size": "88", "lastModifiedDateTime": "t"},
    ],
    ids=["no-name", "no-time", "empty-id", "empty-deleted-id", "empty-parent-id", "size-as-text"],
)
def test_a_graph_item_in_another_form_is_the_stores_failure(item: dict[str, object]) -> None:
    link = f"{GRAPH_API}me/drive/root/delta?token=L2"
    api, rclone = _shared([ApiReply(200, {"value": [item], "@odata.deltaLink": link})])

    with pytest.raises(CloudStoreError):
        OneDriveChanges(rclone, "od:", api).changes_since(
            FOLDER, ListingMark(f"{GRAPH_API}me/drive/root/delta?token=L1")
        )


@pytest.mark.parametrize(
    "stat", [None, {"item": None}], ids=["stat-finds-nothing", "stat-gives-no-item"]
)
def test_a_missing_folder_has_no_identifier_and_no_item(stat: dict[str, object] | None) -> None:
    api, rclone = _shared([])
    rclone.stat = stat

    listed = GoogleDriveChanges(rclone, "drive:", api).list_folder(FOLDER)

    assert listed == FolderItems(root=None, items=())


@pytest.mark.parametrize(
    ("stat", "items", "failure"),
    [
        # An answer about one file is no silence, so the questions about other files go on.
        ({"item": {"Path": "", "IsDir": "yes"}}, [DAY], StorageTellsNothingError),
        (_stat_of(ROOT), [{"Path": 3}], CloudStoreError),
    ],
    ids=["stat", "list"],
)
def test_an_rclone_answer_in_another_form_is_the_stores_failure(
    stat: dict[str, object], items: list[dict[str, object]], failure: type[CloudStoreError]
) -> None:
    api, rclone = _shared([])
    rclone.stat = stat
    rclone.items = items

    with pytest.raises(failure):
        GoogleDriveChanges(rclone, "drive:", api).list_folder(FOLDER)


def test_an_item_without_the_storages_identifier_is_the_stores_failure() -> None:
    api, rclone = _shared([])
    rclone.items = [{**FILE, "ID": None}]

    with pytest.raises(CloudStoreError):
        GoogleDriveChanges(rclone, "drive:", api).list_folder(FOLDER)


def test_a_network_drive_lists_a_missing_folder_as_empty() -> None:
    rclone = _Rclone(listed=False)

    whole = RcloneChanges(rclone, "/mnt/office").list_whole(FOLDER)

    assert not whole.listed.items
    assert whole.mark is None


def test_a_network_drive_names_the_folder_at_any_path_by_the_empty_path_without_rclone() -> None:
    rclone = _Rclone()

    named = RcloneChanges(rclone, "/mnt/office").identifier_of(FOLDER)

    assert named == ""
    assert not rclone.calls


def test_the_network_drive_names_each_file_by_its_path_inside_the_folder() -> None:
    rclone = _Rclone(items=[{**FILE, "Path": f"{FOLDER}/2030-01-07/a.jsonl", "ID": None}])

    whole = RcloneChanges(rclone, "/mnt/office").list_whole(FOLDER)

    assert whole.listed.items == (
        ListedItem(
            _id("2030-01-07/a.jsonl"),
            _id(""),
            "2030-01-07/a.jsonl",
            folder=False,
            size=9,
            modified="t",
        ),
    )
    assert rclone.params == [
        {"fs": "/mnt/office", "remote": FOLDER, "opt": {"recurse": True, "filesOnly": True}}
    ]


def test_the_access_token_is_read_from_the_token_that_rclone_keeps() -> None:
    kept = {"access_token": "invented-access", "token_type": "Bearer", "expiry": "2030-01-07"}
    rclone = _Rclone(config={"type": "drive", "token": json.dumps(kept)})

    read = RcloneToken(rclone, "pacha-drive:").access_token()

    assert read == kept["access_token"]
    assert rclone.params == [{"name": "pacha-drive"}]


@pytest.mark.parametrize(
    "config",
    [
        {"type": "drive"},
        {"type": "drive", "token": "not json"},
        {"token": json.dumps({})},
        {"token": json.dumps({"access_token": ""})},
    ],
    ids=["no-token", "token-not-json", "no-access-token", "empty-access-token"],
)
def test_a_remote_without_a_readable_token_is_the_stores_failure(
    config: dict[str, object],
) -> None:
    rclone = _Rclone(config=config)

    with pytest.raises(CloudStoreError):
        RcloneToken(rclone, "pacha-drive:").access_token()


def test_renewing_the_token_makes_rclone_reach_the_storage() -> None:
    rclone = _Rclone()

    RcloneToken(rclone, "pacha-drive:").refresh()

    assert rclone.calls == ["rclone operations/about"]
    assert rclone.params == [{"fs": "pacha-drive:"}]


@dataclass
class _Token:
    tokens: list[str]
    refreshed: int = 0

    def access_token(self) -> str:
        return self.tokens[self.refreshed]

    def refresh(self) -> None:
        self.refreshed += 1


@dataclass(frozen=True)
class _Reply:
    status_code: int

    def json(self) -> object:
        return {"startPageToken": "7"}


class _Session:
    """Answers with set statuses and records each request and its authorisation header."""

    def __init__(self, statuses: list[int]) -> None:
        self.statuses = statuses
        self.headers_seen: list[str] = []
        self.sent: list[tuple[object, ...]] = []

    def request(self, method: str, url: str, **kwargs: object) -> _Reply:
        self.sent.append((method, url, kwargs["params"], kwargs["json"]))
        headers = kwargs["headers"]
        assert isinstance(headers, dict)
        self.headers_seen.append(str(headers["Authorization"]))
        return _Reply(self.statuses.pop(0))


def test_an_expired_token_is_renewed_once_and_the_request_sent_again() -> None:
    session = _Session([401, 200])
    token = _Token(["old", "new"])

    reply = RequestsApi(token, cast("requests.Session", session)).get(
        f"{DRIVE_API}changes/startPageToken", {}
    )

    assert reply == ApiReply(200, {"startPageToken": "7"})
    assert session.headers_seen == ["Bearer old", "Bearer new"]


def test_an_answer_whose_json_is_no_object_has_an_empty_body() -> None:
    answer = requests.Response()
    answer.status_code = 200
    answer.raw = BytesIO(b'["a list"]')

    assert api_reply_of(answer) == ApiReply(200, {})


@pytest.mark.parametrize(
    ("change", "method"),
    [(ApiChange.POST, "POST"), (ApiChange.PATCH, "PATCH"), (ApiChange.DELETE, "DELETE")],
)
def test_a_change_that_meets_an_expired_token_is_sent_again_with_the_new_one(
    change: ApiChange, method: str
) -> None:
    session = _Session([401, 200])
    api = RequestsApi(_Token(["old", "new"]), cast("requests.Session", session))
    asked, body = {"supportsAllDrives": "true"}, {"writersCanShare": False}

    reply = api.change(change, f"{DRIVE_API}files/1AbC", asked, body)

    assert reply.status == 200
    assert session.sent == [(method, f"{DRIVE_API}files/1AbC", asked, body)] * 2
    assert session.headers_seen == ["Bearer old", "Bearer new"]


class _Down:
    """A session whose storage is silent, and whose error quotes the address as requests does."""

    def __init__(self) -> None:
        self.sent = 0

    def request(self, method: str, url: str, **kwargs: object) -> _Reply:
        del method, kwargs
        self.sent += 1
        message = f"no route to {url}"
        raise requests.ConnectionError(message)


def test_an_api_that_does_not_answer_is_an_unreachable_store() -> None:
    with pytest.raises(CloudStoreUnreachableError):
        RequestsApi(_Token(["t"]), cast("requests.Session", _Down())).get(DRIVE_API, {})


def test_a_change_without_an_answer_goes_out_once_and_its_error_quotes_no_address() -> None:
    session = _Down()
    api = RequestsApi(_Token(["t"]), cast("requests.Session", session))
    address = f"{GRAPH_API}permissions/iker@example.org"

    with pytest.raises(CloudStoreUnreachableError) as silent:
        api.change(ApiChange.DELETE, address, {})

    assert session.sent == 1
    # Graph's identifier of an access may hold a person's address, and a log keeps the whole trace.
    trace = "".join(traceback.format_exception(silent.value))
    assert "iker" not in trace
    assert "ConnectionError" in str(silent.value)
