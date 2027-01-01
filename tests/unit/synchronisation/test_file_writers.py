"""The account that Google Drive and Microsoft Graph name as the writer of a file's bytes.

Each reply is invented in the shape that the public reference of the API documents. No test here
reaches a real storage (D-954).
"""

import base64
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Final

import pacha_loops
import pytest

from pacha.synchronisation.adapters.file_writers import writer_on_google_drive, writer_on_one_drive
from pacha.synchronisation.adapters.store_changes import DRIVE_API, GRAPH_API, ApiReply
from pacha.synchronisation.ports import StorageTellsNothingError, StoreItemId
from tests.support.shared_folder_replies import ReadingApi

_CONTENT: Final = b"an invented record file"
_, _, _MD5, _QUICK_XOR = pacha_loops.digest_media(_CONTENT)
_MD5_TEXT: Final = _MD5.hex()
_XOR_TEXT: Final = base64.b64encode(_QUICK_XOR).decode()
_MISSING: Final = ApiReply(404, {})
_ON_DRIVE: Final = f"{DRIVE_API}files/f1"
_ON_GRAPH: Final = f"{GRAPH_API}drives/b!drive/items/01ABC"
_NEXT_PAGE: Final = (
    f"{_ON_GRAPH}/permissions?$select=id,grantedToV2,grantedTo,invitation&$skiptoken=2"
)


@dataclass
class _Api(ReadingApi):
    """Answers each address by its whole text, and 404 for any other.

    Attributes:
        replies: The answer of each address.
        asked: Each address that a caller asked, with its parameters, in order.
    """

    replies: Mapping[str, ApiReply]
    asked: list[tuple[str, Mapping[str, str]]] = field(default_factory=list)

    def get(self, url: str, params: Mapping[str, str]) -> ApiReply:
        """Note the question, and give the answer of the address."""
        self.asked.append((url, params))
        return self.replies.get(url, _MISSING)


def _drive_with(
    md5: str, writer: Mapping[str, object], permission: ApiReply = _MISSING
) -> tuple[_Api, str | None]:
    file = ApiReply(200, {"md5Checksum": md5, "lastModifyingUser": writer})
    api = _Api({_ON_DRIVE: file, f"{_ON_DRIVE}/permissions/p1": permission})
    return api, writer_on_google_drive(api, StoreItemId("f1"), _CONTENT)


def _graph_with(
    digest: str, user: Mapping[str, object], *pages: Mapping[str, object]
) -> tuple[_Api, str | None]:
    """Ask Graph about a file, whose permissions come in the pages given."""
    file = {"hashes": {"quickXorHash": digest}}
    addresses = [f"{_ON_GRAPH}/permissions", _NEXT_PAGE]
    api = _Api(
        {
            _ON_GRAPH: ApiReply(200, {"lastModifiedBy": {"user": user}, "file": file}),
            **{url: ApiReply(200, page) for url, page in zip(addresses, pages, strict=False)},
        }
    )
    return api, writer_on_one_drive(api, StoreItemId("b!drive#01ABC"), _CONTENT)


def test_drive_names_the_last_writer_of_the_bytes_that_wait_here() -> None:
    writer = {"emailAddress": "nuria@example.org", "permissionId": "p1"}

    api, account = _drive_with(_MD5_TEXT, writer)

    assert account == "nuria@example.org"
    # Drive gives the writer only when «fields» asks for her, and a file of a shared drive only
    # when the request allows for one.
    fields = "md5Checksum,lastModifyingUser(emailAddress,permissionId)"
    assert api.asked == [(_ON_DRIVE, {"fields": fields, "supportsAllDrives": "true"})]


def test_drive_gives_an_address_that_it_left_out_through_the_permission() -> None:
    permission = ApiReply(200, {"emailAddress": "nuria@example.org"})

    api, account = _drive_with(_MD5_TEXT, {"permissionId": "p1"}, permission)

    assert account == "nuria@example.org"
    asked = {"fields": "emailAddress", "supportsAllDrives": "true"}
    assert api.asked[1:] == [(f"{_ON_DRIVE}/permissions/p1", asked)]


@pytest.mark.parametrize(
    ("md5", "writer"),
    [
        ("0" * 32, {"emailAddress": "nuria@example.org", "permissionId": "p1"}),
        (_MD5_TEXT, {"permissionId": "p1"}),
        (_MD5_TEXT, {}),
    ],
    ids=["other-bytes", "permission-gone", "no-writer"],
)
def test_drive_names_nobody_for_other_bytes_or_without_an_address(
    md5: str, writer: dict[str, object]
) -> None:
    _, account = _drive_with(md5, writer)

    assert account is None


def test_a_file_that_the_storage_no_longer_holds_has_no_writer() -> None:
    assert writer_on_google_drive(_Api({}), StoreItemId("f1"), _CONTENT) is None
    assert writer_on_one_drive(_Api({}), StoreItemId("d1#f1"), _CONTENT) is None


def test_onedrive_names_the_writer_whose_address_its_answer_holds() -> None:
    api, account = _graph_with(_XOR_TEXT, {"id": "u1", "email": "nuria@example.org"})

    assert account == "nuria@example.org"
    assert api.asked == [(_ON_GRAPH, {"$select": "lastModifiedBy,file"})]


def test_onedrive_finds_the_address_of_the_writer_on_a_later_page_of_the_permissions() -> None:
    of_mia = {"id": "p2", "grantedToV2": {"user": {"id": "u2", "email": "mia@example.org"}}}
    of_nuria = {
        "id": "p1",
        "grantedToV2": {"user": {"id": "u1"}},
        "invitation": {"email": "nuria@example.org"},
    }
    # Graph lists the links and the groups among the people, and neither names a person.
    of_a_link = {"id": "p3", "link": {"scope": "users"}}
    of_a_group = {"id": "p4", "grantedToV2": {"group": {"id": "g1"}}}

    api, account = _graph_with(
        _XOR_TEXT,
        {"id": "u1"},
        {"value": [of_a_link, of_a_group, of_mia], "@odata.nextLink": _NEXT_PAGE},
        {"value": [of_nuria]},
    )

    assert account == "nuria@example.org"
    assert api.asked[1:] == [
        (f"{_ON_GRAPH}/permissions", {"$select": "id,grantedToV2,grantedTo,invitation"}),
        (_NEXT_PAGE, {}),
    ]


def test_a_next_page_outside_graph_is_never_asked() -> None:
    # The request carries the account's token, which no other host may read.
    elsewhere = {"value": [], "@odata.nextLink": "https://graph.example.org/v1.0/next"}

    with pytest.raises(StorageTellsNothingError, match="outside its address"):
        _graph_with(_XOR_TEXT, {"id": "u1"}, elsewhere)


def test_onedrive_reads_an_item_that_rclone_names_without_a_drive_from_the_account_s_own() -> None:
    api = _Api({})

    writer_on_one_drive(api, StoreItemId("01ABC"), _CONTENT)

    assert [url for url, _ in api.asked] == [f"{GRAPH_API}me/drive/items/01ABC"]


@pytest.mark.parametrize(
    ("digest", "user"),
    [
        ("AAAA", {"id": "u1", "email": "nuria@example.org"}),
        (_XOR_TEXT, {"id": "u1"}),
        (_XOR_TEXT, {}),
    ],
    ids=["other-bytes", "no-permission", "no-writer"],
)
def test_onedrive_names_nobody_for_other_bytes_or_a_writer_without_a_permission(
    digest: str, user: dict[str, object]
) -> None:
    # Graph may leave an identifier out, and two that it leaves out name no common account.
    of_mia = {"id": "p2", "grantedToV2": {"user": {"email": "mia@example.org"}}}

    _, account = _graph_with(digest, user, {"value": [of_mia]})

    assert account is None


@pytest.mark.parametrize("reply", [ApiReply(403, {}), ApiReply(200, {"file": "odd"})])
def test_an_answer_that_describes_no_file_is_no_silence_of_the_storage(reply: ApiReply) -> None:
    # The check stops at a silence, and an answer about one file must stop no other key.
    drive = _Api({_ON_DRIVE: ApiReply(reply.status, {"md5Checksum": 7})})

    with pytest.raises(StorageTellsNothingError):
        writer_on_google_drive(drive, StoreItemId("f1"), _CONTENT)
    with pytest.raises(StorageTellsNothingError):
        writer_on_one_drive(_Api({_ON_GRAPH: reply}), StoreItemId("b!drive#01ABC"), _CONTENT)
