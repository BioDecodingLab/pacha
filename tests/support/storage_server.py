"""A web storage on the loopback address, whose token service judges a client as Google does.

A real rclone asks it for the tokens, and it names the account of the newest one. No test reaches
Google or Microsoft, for which the agents hold no account (choice 6 of the test strategy).
"""

import base64
import dataclasses
import json
import threading
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Final, Self
from urllib.parse import parse_qs, parse_qsl, urlsplit

import pytest
import requests

from pacha.shared_kernel.enumerations import StorageKind
from pacha.synchronisation.adapters import web_accounts
from pacha.synchronisation.adapters.browser import Browser, SystemBrowser
from pacha.synchronisation.adapters.rclone import RcloneDaemon
from pacha.synchronisation.adapters.store_changes import DRIVE_API, GRAPH_API, RcloneCalls
from pacha.synchronisation.adapters.web_storages import WEB_STORAGES, WebStorage
from tests.support.web_sign_in import WEB_CLIENT, documented_replies, reply_with_fields

_WAIT_SECONDS: Final = 120.0

CONSENT: Final = {"code": "invented-code"}
"""What the storage's page sends back to rclone once the person allowed the access."""


@dataclasses.dataclass(frozen=True)
class TokenRequest:
    """One request for a token, as rclone sends it.

    Attributes:
        kind: The grant that rclone asks for, such as «authorization_code».
        client_id: The client's identifier.
        secret: The client's secret; empty when the request carries none.
    """

    kind: str
    client_id: str
    secret: str

    @classmethod
    def read(cls, authorisation: str, body: str) -> Self:
        """Read the client from the header or from the body.

        rclone v1.76.0 sends the client in the Basic header first. When the token service refuses
        that request, rclone repeats it with the client in the body, without an empty secret.
        """
        fields = dict(parse_qsl(body))
        if authorisation:
            words = base64.b64decode(authorisation.removeprefix("Basic ")).decode()
            client_id, _, secret = words.partition(":")
        else:
            client_id, secret = fields["client_id"], fields.get("client_secret", "")
        return cls(fields["grant_type"], client_id, secret)


@dataclasses.dataclass
class StorageServer:
    """The storage's token service and its API, on the loopback address.

    The token service judges the client as Google does, so a client without its secret gets no
    token.

    Attributes:
        address: The server's address, ending in «/».
        lifetime: How many seconds a token lasts. rclone renews a token 10 seconds before its end.
        tokens: Each token handed out, in order.
        accepted: Each request that got a token, in order.
    """

    address: str
    lifetime: int = 3599
    tokens: list[str] = dataclasses.field(default_factory=list)
    accepted: list[TokenRequest] = dataclasses.field(default_factory=list)

    def give_token(self, asked: TokenRequest) -> tuple[int, Mapping[str, object]]:
        """Hand out a new token, or refuse the client with the words of Google."""
        if asked.client_id != WEB_CLIENT.client_id:
            return _refused(401, "invalid_client", "The OAuth client was not found.")
        if not asked.secret:
            return _refused(400, "invalid_request", "client_secret is missing.")
        if asked.secret != WEB_CLIENT.secret:
            return _refused(401, "invalid_client", "The provided client secret is invalid.")
        self.accepted.append(asked)
        self.tokens.append(f"invented-token-{len(self.tokens) + 1}")
        renewal = f"invented-renewal-{len(self.tokens)}"
        return 200, {
            "access_token": self.tokens[-1],
            "refresh_token": renewal,
            "token_type": "Bearer",
            "expires_in": self.lifetime,
        }

    def rows(self) -> dict[StorageKind, WebStorage]:
        """Give PACHA's row of each web storage, whose sign-in asks this server."""
        pages = {"auth_url": f"{self.address}auth", "token_url": f"{self.address}token"}
        return {
            kind: dataclasses.replace(
                web,
                settings={**web.settings, **pages},
                account_address=at_server(web.account_address, self.address),
            )
            for kind, web in WEB_STORAGES.items()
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


def _refused(status: int, code: str, words: str) -> tuple[int, Mapping[str, object]]:
    """Refuse a request for a token in the form of OAuth 2.0 (RFC 6749, 5.2)."""
    return status, {"error": code, "error_description": words}


@contextmanager
def served_storage() -> Iterator[StorageServer]:
    """Serve the storage until the block ends."""

    class _Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:  # pylint: disable=invalid-name  # The name http.server calls.
            body = self.rfile.read(int(self.headers["Content-Length"])).decode()
            asked = TokenRequest.read(self.headers.get("Authorization", ""), body)
            self._send(*played.give_token(asked))

        def do_CONNECT(self) -> None:  # pylint: disable=invalid-name  # The name http.server calls.
            # An rclone that takes this server for its proxy stays off the network (D-1119).
            self._send(502, {})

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
    played = StorageServer(f"http://127.0.0.1:{server.server_port}/")
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield played
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


@dataclasses.dataclass
class PersonAtPage(Browser):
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


def at_server(url: str, address: str) -> str:
    """Give the address at the test's server of a resource of a storage's API."""
    return url.replace(DRIVE_API, address).replace(GRAPH_API, address)


@contextmanager
def google_on_this_computer(
    rclone: Path, config: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[RcloneCalls]:
    """Serve Google to every core that the test starts, with a person who allows all.

    Args:
        rclone: The rclone program.
        config: The configuration file of an rclone that no core uses.
        monkeypatch: Gives each core the browser of that person and the addresses of the storage.

    Yields:
        The control of that rclone. ``alone_at_rclone_page`` tries the page with it, since a test
        cannot reach the rclone of a running core. The test takes a turn around each sign-in and
        not for its whole length, because other tests wait for the page meanwhile.
    """
    person = PersonAtPage(CONSENT)
    monkeypatch.setattr(SystemBrowser, "open", lambda _, address: person.open(address))
    with RcloneDaemon(rclone, config) as trial_rclone, served_storage() as storage:
        monkeypatch.setattr(web_accounts, "WEB_STORAGES", storage.rows())
        yield trial_rclone
