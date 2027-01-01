"""A real rclone asks for the sign-in, keeps the token and ends the page (D-263, D-264).

rclone runs as PACHA starts it, and a web server on the loopback address plays the storage: it
hands out the tokens and names the account. No test reaches Google or Microsoft, for which the
agents hold no account (choice 6 of the test strategy).

rclone's page has one fixed port on a computer, so these tests take turns at it through
``alone_at_rclone_page`` (D-1119).
"""

import dataclasses
import json
import logging
import threading
import time
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Final
from urllib.parse import parse_qs, parse_qsl, urlsplit

import pytest
import requests

from pacha.shared_kernel.enumerations import StorageKind
from pacha.synchronisation.adapters.browser import Browser
from pacha.synchronisation.adapters.rclone import RcloneControl
from pacha.synchronisation.adapters.rclone_sign_in import stop_open_sign_in
from pacha.synchronisation.adapters.store_changes import (
    DRIVE_API,
    GRAPH_API,
    ApiReply,
    ProviderApi,
    RcloneCalls,
)
from pacha.synchronisation.adapters.web_accounts import (
    WebAccounts,
    WebServices,
    api_of,
    status_of,
)
from pacha.synchronisation.adapters.web_storages import WEB_STORAGES
from pacha.synchronisation.ports import CloudStoreError, SignInRefusedError
from tests.support.shared_folder_replies import ReadingApi
from tests.support.web_sign_in import (
    ACCOUNTS,
    WEB_CLIENT,
    alone_at_rclone_page,
    documented_replies,
    reply_with_fields,
)

_WEB: Final = (StorageKind.GOOGLE_DRIVE, StorageKind.ONE_DRIVE)
_WAIT_SECONDS: Final = 120.0
_LOOK_SECONDS: Final = 0.05
_CONSENT: Final = {"code": "invented-code"}
"""What the storage's page sends back to rclone once the person allowed the access."""


@dataclasses.dataclass
class _StorageServer:
    """The storage's token service and its API, on the loopback address.

    Attributes:
        address: The server's address, ending in «/».
        refusal: The code with which the token service refuses the client; empty to accept it.
        tokens: Each token handed out, in order.
    """

    address: str
    refusal: str = ""
    tokens: list[str] = dataclasses.field(default_factory=list)

    def give_token(self) -> tuple[int, Mapping[str, object]]:
        """Hand out a new token, or refuse the client as OAuth 2.0 documents (RFC 6749, 5.2)."""
        if self.refusal:
            return 401, {"error": self.refusal, "error_description": "The client is unknown."}
        self.tokens.append(f"invented-token-{len(self.tokens) + 1}")
        renewal = f"invented-renewal-{len(self.tokens)}"
        return 200, {
            "access_token": self.tokens[-1],
            "refresh_token": renewal,
            "token_type": "Bearer",
            "expires_in": 3599,
        }

    def answer(self, asked: str, authorisation: str) -> tuple[int, Mapping[str, object]]:
        """Answer an address of the API in its documented form, for the newest token only."""
        if not self.tokens or authorisation != f"Bearer {self.tokens[-1]}":
            return 401, {}
        path, params = (
            urlsplit(asked).path.removeprefix("/"),
            dict(parse_qsl(urlsplit(asked).query)),
        )
        replies = documented_replies()
        for url in (f"{DRIVE_API}{path}", f"{GRAPH_API}{path}"):
            if url in replies:
                reply = reply_with_fields(replies, url, params)
                return reply.status, reply.body
        return 404, {}


@contextmanager
def _served() -> Iterator[_StorageServer]:
    class _Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:  # pylint: disable=invalid-name  # The name http.server calls.
            self.rfile.read(int(self.headers["Content-Length"]))
            self._send(*played.give_token())

        def do_GET(self) -> None:  # pylint: disable=invalid-name  # The name http.server calls.
            self._send(*played.answer(self.path, self.headers.get("Authorization", "")))

        def _send(self, status: int, body: Mapping[str, object]) -> None:
            text = json.dumps(body).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(text)))
            self.end_headers()
            self.wfile.write(text)

        def log_message(self, format: str, *args: object) -> None:  # noqa: A002  # pylint: disable=redefined-builtin  # http.server names it.
            # The tests read the answers, not the server's log.
            del format, args

    server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    played = _StorageServer(f"http://127.0.0.1:{server.server_port}/")
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield played
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


@dataclasses.dataclass
class _Person(Browser):
    """Follows rclone's page to the storage's, as a browser does, and gives her answer there.

    Attributes:
        answer: What the storage's page sends back to rclone.
        asked: What rclone asked of the storage's page, the last time.
    """

    answer: Mapping[str, str]
    asked: dict[str, str] = dataclasses.field(default_factory=dict)

    def open(self, address: str) -> None:
        """Answer the page."""
        page = requests.get(address, allow_redirects=False, timeout=_WAIT_SECONDS)
        query = parse_qs(urlsplit(page.headers["Location"]).query)
        self.asked = {name: value for name, (value, *_) in query.items()}
        back = {"state": self.asked["state"], **self.answer}
        requests.get(self.asked["redirect_uri"], params=back, timeout=_WAIT_SECONDS)


@dataclasses.dataclass
class _Quitter(Browser):
    """A person who quits PACHA while the page is open."""

    control: RcloneCalls

    def open(self, address: str) -> None:
        """Leave the page, and stop the sign-in as the end of the core does."""
        del address
        stop_open_sign_in(self.control)


def _at_server(url: str, address: str) -> str:
    """Give the address at the test's server of a resource of a storage's API."""
    return url.replace(DRIVE_API, address).replace(GRAPH_API, address)


@dataclasses.dataclass
class _LocalApi(ReadingApi):
    """Sends the calls of the storage's real API to the test's server, with rclone's token."""

    real: ProviderApi
    address: str

    def get(self, url: str, params: Mapping[str, str]) -> ApiReply:
        """Ask the test's server for the same resource."""
        return self.real.get(_at_server(url, self.address), params)


@pytest.fixture
def storage(rclone_control: RcloneControl) -> Iterator[_StorageServer]:
    """Serve a storage, whose page only this test may open meanwhile."""
    with alone_at_rclone_page(rclone_control), _served() as served:
        yield served


def _accounts(control: RcloneControl, storage: _StorageServer, person: Browser) -> WebAccounts:
    pages = {"auth_url": f"{storage.address}auth", "token_url": f"{storage.address}token"}
    storages = {
        kind: dataclasses.replace(web, settings={**web.settings, **pages})
        for kind, web in WEB_STORAGES.items()
    }
    return WebAccounts(
        control,
        WebServices(
            browser=person,
            pause=lambda _: time.sleep(_LOOK_SECONDS),
            api=lambda calls, remote: _LocalApi(api_of(calls, remote), storage.address),
            status=lambda url: status_of(_at_server(url, storage.address)),
            storages=storages,
        ),
    )


def _kept(control: RcloneControl) -> dict[str, object]:
    """Read every remote of rclone's configuration file."""
    return control.call("config/dump", {})


@pytest.mark.parametrize(
    ("kind", "drive"),
    [
        (StorageKind.GOOGLE_DRIVE, {}),
        (StorageKind.ONE_DRIVE, {"drive_id": "b!drive", "drive_type": "business"}),
    ],
)
def test_a_finished_sign_in_leaves_one_remote_with_its_token_in_rclone_s_file(
    kind: StorageKind,
    drive: dict[str, str],
    rclone_control: RcloneControl,
    storage: _StorageServer,
    caplog: pytest.LogCaptureFixture,
) -> None:
    person = _Person(_CONSENT)
    accounts = _accounts(rclone_control, storage, person)

    with caplog.at_level(logging.DEBUG):
        account = accounts.signed_in_account(kind, WEB_CLIENT)

    ((name, settings),) = _kept(rclone_control).items()
    config = Path(str(rclone_control.call("config/paths", {})["config"])).read_text("utf-8")
    accounts.forget_account(kind, account)
    assert account == ACCOUNTS[kind]
    assert name == WEB_STORAGES[kind].remote_of(account)
    assert isinstance(settings, dict)
    assert settings.items() >= {**WEB_STORAGES[kind].settings, **drive}.items()
    (token,) = storage.tokens
    assert json.loads(settings["token"])["access_token"] == token
    # The trial remote and its copy of the token are gone.
    assert config.count(token) == 1
    assert token not in caplog.text
    assert not _kept(rclone_control)


def test_each_storage_s_page_asks_for_the_access_that_pacha_names(
    rclone_control: RcloneControl, storage: _StorageServer
) -> None:
    person = _Person(_CONSENT)
    accounts = _accounts(rclone_control, storage, person)
    asked = {}

    for kind in _WEB:
        account = accounts.signed_in_account(kind, WEB_CLIENT)
        accounts.forget_account(kind, account)
        asked[kind] = person.asked["scope"]
        assert person.asked["client_id"] == WEB_CLIENT.client_id

    assert asked == {
        StorageKind.GOOGLE_DRIVE: "https://www.googleapis.com/auth/drive",
        StorageKind.ONE_DRIVE: "Files.ReadWrite.All User.Read offline_access",
    }


def test_a_second_sign_in_of_an_account_replaces_its_token(
    rclone_control: RcloneControl, storage: _StorageServer
) -> None:
    accounts = _accounts(rclone_control, storage, _Person(_CONSENT))
    kind = StorageKind.GOOGLE_DRIVE
    accounts.signed_in_account(kind, WEB_CLIENT)

    account = accounts.signed_in_account(kind, WEB_CLIENT)

    (settings,) = _kept(rclone_control).values()
    accounts.forget_account(kind, account)
    assert isinstance(settings, dict)
    assert json.loads(settings["token"])["access_token"] == storage.tokens[1]


@pytest.mark.parametrize(
    ("kind", "sent_back", "blocked"),
    [
        (StorageKind.GOOGLE_DRIVE, {"error": "access_denied"}, False),
        (StorageKind.GOOGLE_DRIVE, {"error": "admin_policy_enforced"}, True),
        (StorageKind.ONE_DRIVE, {"error": "access_denied"}, False),
        (
            StorageKind.ONE_DRIVE,
            {
                "error": "access_denied",
                "error_description": "AADSTS90094: An administrator must consent first.",
            },
            True,
        ),
    ],
    ids=["Google, declined", "Google, blocked", "Microsoft, declined", "Microsoft, blocked"],
)
def test_a_refusal_on_the_storage_s_page_reaches_pacha_through_rclone(
    kind: StorageKind,
    sent_back: dict[str, str],
    blocked: bool,  # noqa: FBT001  # A parameter of the table above.
    rclone_control: RcloneControl,
    storage: _StorageServer,
) -> None:
    accounts = _accounts(rclone_control, storage, _Person(sent_back))

    with pytest.raises(SignInRefusedError):
        accounts.signed_in_account(kind, WEB_CLIENT)

    assert accounts.access_reach(kind).blocked_by_administrator is blocked
    assert not storage.tokens
    assert not _kept(rclone_control)


def test_a_client_that_the_token_service_refuses_is_named_by_its_code(
    rclone_control: RcloneControl, storage: _StorageServer
) -> None:
    storage.refusal = "invalid_client"
    accounts = _accounts(rclone_control, storage, _Person(_CONSENT))

    with pytest.raises(CloudStoreError, match=r"with invalid_client$"):
        accounts.signed_in_account(StorageKind.GOOGLE_DRIVE, WEB_CLIENT)

    assert not _kept(rclone_control)


def test_a_stopped_sign_in_ends_and_frees_the_page_for_the_next(
    rclone_control: RcloneControl, storage: _StorageServer
) -> None:
    kind = StorageKind.GOOGLE_DRIVE

    with pytest.raises(SignInRefusedError, match="stopped"):
        _accounts(rclone_control, storage, _Quitter(rclone_control)).signed_in_account(
            kind, WEB_CLIENT
        )

    accounts = _accounts(rclone_control, storage, _Person(_CONSENT))
    account = accounts.signed_in_account(kind, WEB_CLIENT)
    accounts.forget_account(kind, account)
    assert account == ACCOUNTS[kind]
