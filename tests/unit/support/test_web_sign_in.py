"""The stand-ins of a sign-in give one test a turn at rclone's page and answer as a storage does."""

import sqlite3
import tempfile
import time
from pathlib import Path
from typing import Final

import pytest

from pacha.local_api.loopback import bind_loopback_socket
from pacha.shared_kernel.enumerations import StorageKind
from pacha.synchronisation.adapters.store_changes import DRIVE_API, GRAPH_API, ApiReply
from pacha.synchronisation.ports import CloudStoreError
from tests.support.web_sign_in import (
    ACCOUNTS,
    TOKEN,
    DocumentedApi,
    SignInRclone,
    alone_at_rclone_page,
    documented_replies,
    reply_with_fields,
)

_ABOUT: Final = f"{DRIVE_API}about"


@pytest.fixture
def own_queue(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep the lock's file in the test's folder, away from the tests that wait for the page."""
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))


def _closed_port() -> int:
    with bind_loopback_socket() as bound:
        port: int = bound.getsockname()[1]
    return port


@pytest.mark.usefixtures("own_queue")
def test_a_second_test_waits_for_its_turn_and_never_shares_the_page() -> None:
    port = _closed_port()

    with alone_at_rclone_page(port):
        asked = time.monotonic()
        with (
            pytest.raises(sqlite3.OperationalError, match="locked"),
            alone_at_rclone_page(port, seconds=0.1),
        ):
            pytest.fail("two tests held the page at once")
        waited = time.monotonic() - asked

    assert waited >= 0.1


@pytest.mark.usefixtures("own_queue")
def test_a_page_that_another_program_holds_fails_the_turn_by_name() -> None:
    with bind_loopback_socket() as left_behind:
        left_behind.listen()
        port = left_behind.getsockname()[1]

        with (
            pytest.raises(AssertionError, match=f"holds port {port}"),
            alone_at_rclone_page(port),
        ):
            pass


def test_the_storage_answers_a_remote_with_a_token_and_only_the_fields_asked() -> None:
    rclone = SignInRclone(remotes={"hers": {"token": TOKEN}, "nobody": {}})
    replies = documented_replies()
    replies[_ABOUT] = ApiReply(200, {**replies[_ABOUT].body, "kind": "drive#about"})

    answer = DocumentedApi(rclone, "hers", replies).get(_ABOUT, {"fields": "user(emailAddress)"})

    assert answer.body == {"user": {"emailAddress": ACCOUNTS[StorageKind.GOOGLE_DRIVE]}}
    with pytest.raises(CloudStoreError):
        DocumentedApi(rclone, "nobody", replies).get(_ABOUT, {"fields": "user"})


@pytest.mark.parametrize(
    ("url", "params"),
    [(_ABOUT, {}), (_ABOUT, {"$select": "user"}), (f"{GRAPH_API}me", {"fields": "mail"})],
    ids=["Drive without a list", "Drive with Graph's", "Graph with Drive's"],
)
def test_a_storage_refuses_a_request_without_its_own_list_of_fields(
    url: str, params: dict[str, str]
) -> None:
    assert reply_with_fields(documented_replies(), url, params).status == 400


@pytest.mark.parametrize(
    "params",
    [{"command": "drive", "fs": "hers:"}, {"command": "drives", "fs": "hers"}],
    ids=["another command", "a name without its colon"],
)
def test_rclone_lists_shared_drives_only_through_drives_on_a_remote(params: dict[str, str]) -> None:
    rclone = SignInRclone(remotes={"hers": {"token": TOKEN}})

    with pytest.raises(CloudStoreError, match="not found"):
        rclone.call("backend/command", params)
