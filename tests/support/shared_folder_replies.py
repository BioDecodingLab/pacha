"""Invented answers of Drive's and Graph's listings of shared folders, by the documentation's form.

The agents hold no account of Google or Microsoft (choice 6 of the test strategy), so a test plays
the storage's side with these answers. Every name, person and identifier is invented (D-1082).
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import NoReturn

from pacha.synchronisation.adapters.store_changes import ApiChange, ApiReply, ProviderApi


def drive_folder(
    item: str,
    name: str,
    *,
    sharer: Mapping[str, str] | None = None,
    owner: Mapping[str, str] | None = None,
    drive: str | None = None,
) -> dict[str, object]:
    """Write a folder as Drive's «files» lists it, without the fields that Drive leaves out.

    Args:
        item: The folder's identifier.
        name: The folder's name.
        sharer: The person who shared it, by Drive's fields; None when Drive names nobody.
        owner: The folder's owner; None for a folder of a shared drive, which no person owns.
        drive: The identifier of the shared drive that holds it; None for a person's folder.

    Returns:
        The entry of the page.
    """
    folder: dict[str, object] = {"id": item, "name": name}
    if sharer is not None:
        folder["sharingUser"] = dict(sharer)
    if owner is not None:
        folder["owners"] = [dict(owner)]
    if drive is not None:
        folder["driveId"] = drive
    return folder


def graph_folder(
    item: str,
    name: str,
    *,
    drive: str = "b!celia",
    shared: Mapping[str, object] | None = None,
) -> dict[str, object]:
    """Write a folder of another person's drive as Graph's search lists it.

    Args:
        item: The folder's identifier in the other person's drive.
        name: The folder's name.
        drive: The identifier of that drive.
        shared: Graph's facet «shared», which names the sharer or the owner; None without it.

    Returns:
        The hit of the page.
    """
    remote: dict[str, object] = {
        "id": item,
        "name": name,
        "folder": {"childCount": 1},
        "parentReference": {"driveId": drive, "driveType": "business"},
    }
    if shared is not None:
        remote["shared"] = dict(shared)
    return {"id": f"hit-{item}", "name": name, "remoteItem": remote}


def graph_person(name: str) -> dict[str, object]:
    """Write a person as Graph names her inside the facet «shared»."""
    return {"user": {"displayName": name, "id": "invented-object"}}


class ReadingApi(ProviderApi):
    """A storage's API for a part of PACHA that only asks; a change fails the test."""

    def change(
        self,
        change: ApiChange,
        url: str,
        params: Mapping[str, str],
        body: Mapping[str, object] | None = None,
    ) -> NoReturn:
        """Fail, because the part under test changes nothing in the storage."""
        message = f"PACHA sent a {change.value} to {url} with {dict(params)} and {body}"
        raise AssertionError(message)


@dataclass
class ScriptedApi(ReadingApi):
    """A storage's API that gives the next answer of its script, and notes each question.

    Attributes:
        replies: The answers, in the order in which PACHA asks.
        asked: Each address with the parameters of its question.
    """

    replies: Sequence[ApiReply]
    asked: list[tuple[str, dict[str, str]]] = field(default_factory=list)

    def get(self, url: str, params: Mapping[str, str]) -> ApiReply:
        """Give the answer whose turn it is; a question beyond the script fails the test."""
        self.asked.append((url, dict(params)))
        return self.replies[len(self.asked) - 1]


def page(entries: Sequence[Mapping[str, object]], **more: object) -> ApiReply:
    """Write a page of Drive's «files», with any other field, such as «nextPageToken»."""
    return ApiReply(200, {"files": [dict(entry) for entry in entries], **more})


def hits(entries: Sequence[Mapping[str, object]], next_link: str | None = None) -> ApiReply:
    """Write a page of Graph's search, with the link of the next page when one follows."""
    link = {} if next_link is None else {"@odata.nextLink": next_link}
    return ApiReply(200, {"value": [dict(entry) for entry in entries], **link})
