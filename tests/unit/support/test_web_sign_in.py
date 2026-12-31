"""The stand-ins of a sign-in give one test a turn at rclone's page and answer as a storage does."""

import sqlite3
import sys
import tempfile
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Final
from urllib.parse import urlsplit

import pytest

from pacha.local_api.loopback import bind_loopback_socket
from pacha.shared_kernel.enumerations import StorageKind
from pacha.synchronisation.adapters.rclone_sign_in import SIGN_IN_SECONDS
from pacha.synchronisation.adapters.store_changes import DRIVE_API, GRAPH_API, ApiReply
from pacha.synchronisation.ports import CloudStoreError
from tests.support.web_server import serve_http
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

_SOCKETS: Final = Path("/proc/net/tcp")
"""Linux's table of the computer's IPv4 sockets, one line for each."""
_CLOSED_HERE_FIRST: Final = {"05", "06"}
"""How the table writes the two states of a connection that its own end closed first."""


@pytest.fixture
def own_queue(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep the lock's file in the test's folder, away from the tests that wait for the page."""
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))


@pytest.fixture
def quiet_port() -> Iterator[int]:
    """Give a port at which nobody listens, kept from every other program during the test."""
    with bind_loopback_socket() as bound:
        yield bound.getsockname()[1]


@pytest.fixture
def page() -> Iterator[str]:
    """Serve the page of the fake rclone, and give its address."""
    with serve_http("GET", lambda _: (200, b"")) as address:
        yield f"{address}auth?state=invented"


def _never_pause(_: float) -> None:
    pytest.fail("the turn waited for a port that it had to give up at once")


@pytest.mark.usefixtures("own_queue")
def test_a_second_test_waits_for_its_turn_and_never_shares_the_page(
    page: str, quiet_port: int
) -> None:
    waiting = SignInRclone(page=page)

    with alone_at_rclone_page(SignInRclone(page=page), quiet_port):
        asked = time.monotonic()
        with (
            pytest.raises(sqlite3.OperationalError, match="locked"),
            alone_at_rclone_page(waiting, quiet_port, seconds=0.1),
        ):
            pytest.fail("two tests held the page at once")
        waited = time.monotonic() - asked

    assert waited >= 0.1
    assert not waiting.calls, "the second test tried rclone's page during the first one's turn"


@pytest.mark.usefixtures("own_queue")
def test_a_turn_starts_once_no_connection_has_the_port_of_rclone_s_page(
    page: str, quiet_port: int
) -> None:
    rclone = SignInRclone(page=page, port_taken=2)
    pauses: list[float] = []

    with alone_at_rclone_page(rclone, quiet_port, pause=pauses.append):
        tries_left = rclone.port_taken

    assert (tries_left, len(pauses)) == (0, 2)
    assert not rclone.remotes


@pytest.mark.usefixtures("own_queue")
def test_a_turn_ends_its_own_sign_in_without_waiting_for_a_person(
    page: str, quiet_port: int
) -> None:
    asked = time.monotonic()

    with alone_at_rclone_page(SignInRclone(page=page), quiet_port):
        waited = time.monotonic() - asked

    assert waited < SIGN_IN_SECONDS


@pytest.mark.skipif(sys.platform != "linux", reason="only Linux lists its sockets in a file")
@pytest.mark.usefixtures("own_queue")
def test_a_turn_starts_with_a_closed_visit_that_keeps_the_port_for_rclone(
    page: str, quiet_port: int
) -> None:
    # Every sign-in through a real rclone leaves such a visit at rclone's fixed port. This page
    # has a port of its own, so the visit in the table can only be the turn's.
    with alone_at_rclone_page(SignInRclone(page=page), quiet_port):
        sockets = _SOCKETS.read_text("ascii")

    # The table starts with a line of titles, then gives each socket's own address and port, those
    # of the other end and the state, the addresses and ports in hexadecimal.
    rows = [line.split() for line in sockets.splitlines()[1:]]
    page_port = f":{urlsplit(page).port:04X}"
    states = {state for _, own, _, state, *_ in rows if own.endswith(page_port)}
    assert states & _CLOSED_HERE_FIRST


@pytest.mark.usefixtures("own_queue")
def test_a_port_that_stays_taken_fails_the_turn_by_name(quiet_port: int) -> None:
    rclone = SignInRclone(port_taken=2)

    with (
        pytest.raises(AssertionError, match=f"no page at port {quiet_port} for 0 s"),
        alone_at_rclone_page(rclone, quiet_port, port_seconds=0, pause=_never_pause),
    ):
        pass


@pytest.mark.usefixtures("own_queue")
def test_a_turn_without_a_page_fails_with_rclone_s_error_as_the_cause(quiet_port: int) -> None:
    rclone = SignInRclone(asks="config_type")

    with (
        pytest.raises(AssertionError, match="no page") as failed,
        alone_at_rclone_page(rclone, quiet_port, port_seconds=0, pause=_never_pause),
    ):
        pass

    assert "asked another question" in str(failed.value.__cause__)


@pytest.mark.usefixtures("own_queue")
def test_a_page_that_another_program_holds_fails_the_turn_by_name() -> None:
    with bind_loopback_socket() as left_behind:
        left_behind.listen()
        port = left_behind.getsockname()[1]

        with (
            pytest.raises(AssertionError, match=f"holds port {port}"),
            alone_at_rclone_page(SignInRclone(port_taken=2), port, pause=_never_pause),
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
