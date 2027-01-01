"""A fake rclone, browser and storage API that play a sign-in to Google Drive or OneDrive.

The agents hold no account of Google or Microsoft (choice 6 of the test strategy), so each part
answers as the real one does. rclone v1.76.0 gave the replies of its remote control on the node,
and the storages' public documentation gives the form of theirs. Every value is invented.
"""

import json
import socket
import sqlite3
import tempfile
import time
from collections.abc import Callable, Collection, Iterator, Mapping
from contextlib import closing, contextmanager
from dataclasses import dataclass, field
from http import HTTPStatus
from io import BytesIO
from pathlib import Path
from typing import Final
from urllib.parse import parse_qsl, urlsplit, urlunsplit

import pytest
import requests

from pacha.local_api.loopback import LOOPBACK_HOST, bind_loopback_socket
from pacha.shared_kernel.dtos import StorageClient
from pacha.shared_kernel.enumerations import ClientAudience, StorageKind
from pacha.shared_kernel.identifiers import ClientId
from pacha.synchronisation.adapters.browser import Browser
from pacha.synchronisation.adapters.clock import MonotonicStopwatch
from pacha.synchronisation.adapters.rclone_sign_in import RcloneSignIn, stop_open_sign_in
from pacha.synchronisation.adapters.store_changes import (
    DRIVE_API,
    GRAPH_API,
    ApiReply,
    RcloneCalls,
)
from pacha.synchronisation.adapters.web_accounts import WebServices
from pacha.synchronisation.adapters.web_storages import WEB_STORAGES
from pacha.synchronisation.ports import (
    CloudStoreError,
    CloudStoreUnreachableError,
    SignInRefusedError,
)
from tests.support.shared_folder_replies import ReadingApi
from tests.support.synchronisation import FakeStopwatch

TOKEN: Final = "invented-access-token"  # noqa: S105  # An invented value of a fake storage.
"""The token that the fake storage hands out, which no log line and no error may hold."""

RENEWED_TOKEN: Final = f"{TOKEN}-renewed"
"""The token that rclone keeps once it renewed the first one."""

PAGE_PORT: Final = 53682
"""The one port at which every rclone opens its own page of a sign-in."""

PAGE: Final = f"http://127.0.0.1:{PAGE_PORT}/auth?state=invented"
"""The address of rclone's own page, as «config/oauthstatus» gives it."""

JOB: Final = 7
WEB_CLIENT: Final = StorageClient(
    client_id=ClientId("invented-client.example.org"),
    secret="invented-client-secret",  # noqa: S106  # An invented value of a fake storage.
    secret_expiry=None,
    audience=ClientAudience.EXTERNAL,
    published_confirmed=True,
)

DECLINED: Final = (
    'config failed to refresh token: Error: Auth Error\nCode: ""\n'
    "Description: No code returned by remote server: access_denied\nHelp: "
)
"""The words with which rclone ends a sign-in that the person declined."""

STOPPED: Final = "config failed to refresh token: oauth authentication was cancelled"
"""The words with which rclone ends a sign-in that «config/oauthstop» stopped."""

_PORT_TAKEN: Final = (
    "config failed to refresh token: failed to start auth webserver: "
    f"listen tcp 127.0.0.1:{PAGE_PORT}: bind: address already in use"
)
"""The words with which rclone ends a sign-in whose page finds its port taken, on Linux."""

ACCOUNTS: Final[Mapping[StorageKind, str]] = {
    StorageKind.GOOGLE_DRIVE: "lia@example.org",
    StorageKind.ONE_DRIVE: "lia@office.example.org",
}
"""The account that each storage reports for the token."""


TURN_SECONDS: Final = 600.0
"""How long a test waits for its turn at the page, ten minutes.

One run of the suite holds the page for about 20 seconds in all, as timed on 1 January 2027, and up
to 16 runs share the node, so the last test in the queue can wait for over five minutes. To keep
that figure, a test that starts several cores takes a turn around each sign-in and not for its
whole length. One of the turns before a test may also wait up to ``PORT_SECONDS`` for the page's
port."""

PORT_SECONDS: Final = 240.0
"""How long a turn waits until another program leaves the page's port, four minutes.

Linux may keep the port of a connection for one more minute after the connection closed."""

_VISIT_SECONDS: Final = 60.0
_LOOK_SECONDS: Final = 0.05


@contextmanager
def alone_at_rclone_page(
    control: RcloneCalls,
    port: int = PAGE_PORT,
    seconds: float = TURN_SECONDS,
    port_seconds: float = PORT_SECONDS,
    pause: Callable[[float], None] = time.sleep,
) -> Iterator[None]:
    """Hold the lock that lets one test at a time open the page of a real rclone.

    The page has one fixed port on a computer, so a test takes its turn by locking one file in
    the system's temporary folder, the one file that parallel tests share. The lock holds between
    the workers of pytest and between two runs on one computer. SQLite's lock works on the three
    systems, and the system frees it when a test's process dies (D-1119).

    The lock binds the tests alone. When a program connects to another one on this computer, at
    127.0.0.1, the system may give the page's port to that connection, and rclone then opens no
    page until the connection is gone. The turn therefore starts once rclone has opened its page
    and closed it again. No test may look at the port by binding it, because a guard of the tests
    refuses a fixed port (D-1119).

    Args:
        control: The remote control of a running rclone, which opens the page before the turn.
        port: The page's port, which only a test of this turn changes.
        seconds: How long to wait for the turn.
        port_seconds: How long to wait until rclone can open its page.
        pause: Waits for the seconds given between two tries of the page.

    Raises:
        AssertionError: When a program outside the tests' turns listens at the port, or rclone
            opened no page within ``port_seconds``. The second failure has the error of rclone's
            last try as its cause, because rclone may fail for another reason than its port.
        sqlite3.OperationalError: When another test still holds the page at the end of the wait.
    """
    path = Path(tempfile.gettempdir()) / "pacha-tests-rclone-page.sqlite3"
    with closing(sqlite3.connect(path, timeout=seconds, isolation_level=None)) as lock:
        lock.execute("BEGIN EXCLUSIVE")
        # The wait for the lock takes none of the time that the turn has to wait for the port.
        deadline = time.monotonic() + port_seconds
        while (reason := _why_no_page_opens(control)) is not None:
            # A connection ends by itself, while an rclone that lost its run listens for good.
            assert not _listens(port), f"an rclone that a killed run left behind holds port {port}"
            if time.monotonic() >= deadline:
                message = f"rclone opened no page at port {port} for {port_seconds:g} s"
                raise AssertionError(message) from reason
            pause(_LOOK_SECONDS)
        yield


@dataclass
class _Visitor(Browser):
    """Visits rclone's page until rclone closes the visit, then stops the sign-in.

    After rclone has closed a connection of its page, Linux keeps the page's port for listeners
    such as rclone's for one minute, and gives it to no outgoing connection. The port thus stays
    free for the sign-in of the test that has the turn.

    Attributes:
        control: The rclone whose page opens.
        came: Whether the page opened.
    """

    control: RcloneCalls
    came: bool = False

    def open(self, address: str) -> None:
        """Ask for the page, and leave once rclone has closed the connection after its answer."""
        page = urlsplit(address)
        request = f"GET {page.path}?{page.query} HTTP/1.1\r\nHost: {page.netloc}\r\n\r\n"
        with socket.create_connection((page.hostname, page.port), _VISIT_SECONDS) as visit:
            visit.sendall(request.encode())
            # Linux keeps the port of the end that closes first, so the visitor closes last.
            while visit.recv(4096):
                pass
        # Nobody finishes this sign-in, which would otherwise wait four minutes for a person.
        stop_open_sign_in(self.control)
        self.came = True


def _why_no_page_opens(control: RcloneCalls) -> Exception | None:
    """Let rclone open its page once and close it; give its error when no page opened."""
    visitor = _Visitor(control)
    sign_in = RcloneSignIn(
        control, visitor, MonotonicStopwatch(), pause=lambda _: time.sleep(_LOOK_SECONDS)
    )
    client = {"client_id": WEB_CLIENT.client_id, "client_secret": str(WEB_CLIENT.secret)}
    # The visitor stops this sign-in, so it ends with an error after an open page too.
    with (
        pytest.raises((CloudStoreError, SignInRefusedError)) as ended,
        sign_in.trial("drive", client, frozenset()),
    ):
        pass
    return None if visitor.came else ended.value


def _listens(port: int) -> bool:
    """Tell whether a program listens at the port, and not only connects from it."""
    # The system could give the very port in question to a socket that has none yet, and the
    # socket would then connect to itself.
    with bind_loopback_socket() as probe:
        return probe.connect_ex((LOOPBACK_HOST, port)) == 0


def token_text(token: str) -> str:
    """Write a token as rclone's configuration file keeps it, in JSON."""
    return json.dumps({"access_token": token, "token_type": "Bearer"})


def chain_of(error: BaseException | None) -> str:
    """Write an error with every error behind it, as a log would."""
    texts = []
    while error is not None:
        texts.append(f"{error!r} {error}")
        error = error.__cause__ or error.__context__
    return "\n".join(texts)


def refused_with(words: str) -> str:
    """Give rclone's words for a storage's page that sent back an error with a description."""
    return f"{DECLINED.removesuffix('Help: ').rstrip()}: {words}\nHelp: "


@dataclass
class SignInRclone(RcloneCalls):  # pylint: disable=too-many-instance-attributes  # One field per thing it plays.
    """Plays rclone's remote control, with the remotes of its configuration file.

    Attributes:
        failure: rclone's words for a sign-in that ends without a token; empty when it succeeds.
        answered: Whether the person finished the storage's page; the fake browser sets it.
        looks_before_page: How many times «config/oauthstatus» still answers without a page.
        page: The address of rclone's own page.
        port_taken: How many sign-ins still find the page's port taken by another program.
        asks: The setting for which rclone asks first; None when it asks for none.
        silent_on: The command that rclone stops answering.
        run: The name of this run of rclone, which each start makes anew.
        odd: Answers in a form that rclone does not document, each in place of its command's own.
        shared_drives: The shared drives of the account; None when it has none.
        remotes: The settings of each remote, by its name.
        items: The storage's identifier of each file, by rclone's name of the root and the file's
            path from it; None for a file whose identifier rclone leaves out.
        calls: Each command, in order.
        answer: The answer that PACHA gave to rclone's question, with its parameters.
    """

    failure: str = ""
    answered: bool = False
    looks_before_page: int = 1
    page: str = PAGE
    port_taken: int = 0
    asks: str | None = "config_is_local"
    silent_on: str = ""
    run: str = "an invented run of rclone"
    odd: Mapping[str, dict[str, object]] = field(default_factory=dict)
    shared_drives: list[dict[str, str]] | None = None
    remotes: dict[str, dict[str, object]] = field(default_factory=dict)
    items: dict[tuple[str, str], str | None] = field(default_factory=dict)
    calls: list[str] = field(default_factory=list)
    answer: Mapping[str, object] = field(default_factory=dict)

    def call(self, command: str, params: Mapping[str, object]) -> dict[str, object]:
        """Answer one command as rclone v1.76.0 does."""
        self.calls.append(command)
        if command == self.silent_on:
            message = f"rclone stopped answering at {command}"
            raise CloudStoreError(message)
        if command == "operations/stat":
            return {"item": self._stat(str(params["fs"]), str(params["remote"]))}
        return self.odd[command] if command in self.odd else self._answer(command, params)

    def _answer(self, command: str, params: Mapping[str, object]) -> dict[str, object]:
        name = str(params.get("name", ""))
        match command:
            case "config/create":
                return self._create(name, params)
            case "config/oauthstatus":
                self.looks_before_page -= 1
                waits = self.looks_before_page < 0
                return (
                    {"status": "running", "authUrl": self.page} if waits else {"status": "stopped"}
                )
            case "job/status":
                return self._job()
            case "config/get" | "config/listremotes":
                kept: dict[str, object] = {"remotes": sorted(self.remotes) or None}
                return kept if command == "config/listremotes" else dict(self.remotes.get(name, {}))
            case "config/delete":
                self.remotes.pop(name, None)
            case "backend/command":
                return self._run_on_drive(str(params["command"]), str(params["fs"]))
            case "operations/about":
                # rclone renews the token of a remote whenever it reaches the storage.
                self._opened(str(params["fs"]))["token"] = token_text(RENEWED_TOKEN)
        return {}

    def _opened(self, fs: str) -> dict[str, object]:
        """Open a remote by its name and a colon.

        rclone reads a name without the colon as a folder of this computer.
        """
        name, colon, _ = fs.partition(":")
        if not colon or name not in self.remotes:
            message = f"rclone opens no remote at {fs!r}: directory not found"
            raise CloudStoreError(message)
        return self.remotes[name]

    def _stat(self, fs: str, path: str) -> dict[str, object] | None:
        """Describe a file as rclone does, or give None when nothing lies at the path."""
        if (fs, path) not in self.items:
            return None
        told = {"Path": path, "Size": 9, "ModTime": "2026-03-02T10:00:00Z", "IsDir": False}
        item = self.items[fs, path]
        return told if item is None else told | {"ID": item}

    def _run_on_drive(self, command: str, fs: str) -> dict[str, object]:
        """Run a command of the Drive backend, of which PACHA needs «drives» alone."""
        self._opened(fs)
        if command != "drives":
            message = f'command "{command}" failed: command not found'
            raise CloudStoreError(message)
        return {"result": self.shared_drives}

    def _create(self, name: str, params: Mapping[str, object]) -> dict[str, object]:
        given, opt = params["parameters"], params["opt"]
        assert isinstance(given, dict)
        assert isinstance(opt, dict)
        # Without this option rclone would ask in a terminal, which the core does not have.
        assert opt["nonInteractive"] is True
        if opt.get("continue"):
            # Without this option rclone would answer only after the person finished the page.
            assert params["_async"] is True
            self.answer = params
            return {"jobid": JOB, "executeId": self.run}
        # rclone starts a remote of the same name afresh.
        self.remotes[name] = {"type": params["type"], **given}
        option = None if self.asks is None else {"Name": self.asks}
        return {"State": "*oauth-islocal,,,", "Option": option, "Error": ""}

    def _job(self) -> dict[str, object]:
        if self.port_taken > 0:
            self.port_taken -= 1
            taken = {"finished": True, "success": False, "error": _PORT_TAKEN}
            return {"executeId": self.run, **taken}
        finished = self.answered or "config/oauthstop" in self.calls
        # Only a page that the person finished gives a token, so a stopped sign-in fails.
        failure = self.failure or ("" if self.answered else STOPPED)
        if finished and not failure:
            self.remotes["pacha-sign-in"]["token"] = token_text(TOKEN)
        return {
            "executeId": self.run,
            "finished": finished,
            "success": finished and not failure,
            "error": failure if finished else "",
        }


@dataclass
class PersonAtBrowser(Browser):
    """The person, who finishes the storage's page as soon as she sees it, unless she is away.

    Attributes:
        rclone: The rclone whose page she answers.
        away: True for a person who leaves the page open.
        pages: Each page that PACHA opened.
    """

    rclone: SignInRclone
    away: bool = False
    pages: list[str] = field(default_factory=list)

    def open(self, address: str) -> None:
        """Take the page, and finish it unless she is away."""
        self.pages.append(address)
        self.rclone.answered = not self.away


def documented_replies() -> dict[str, ApiReply]:
    """Give the storages' answers in the form of their documentation, by address."""
    return {
        f"{DRIVE_API}about": ApiReply(
            200, {"user": {"emailAddress": ACCOUNTS[StorageKind.GOOGLE_DRIVE]}}
        ),
        f"{DRIVE_API}files/root": ApiReply(200, {"id": "0Aroot", "name": "Mi unidad"}),
        f"{GRAPH_API}me": ApiReply(
            200,
            {
                "mail": ACCOUNTS[StorageKind.ONE_DRIVE],
                "userPrincipalName": "lia_principal@office.example.org",
            },
        ),
        f"{GRAPH_API}me/drive": ApiReply(
            200, {"id": "b!drive", "driveType": "business", "name": "Archivos de Lia"}
        ),
    }


def reply_with_fields(
    replies: Mapping[str, ApiReply], url: str, params: Mapping[str, str]
) -> ApiReply:
    """Answer an address with the fields asked and no other.

    Drive takes the list of fields as «fields», an object's own in brackets, and Graph takes it as
    «$select». Drive refuses «about» without its list. The stand-in refuses every address without
    one, since PACHA asks a storage for nothing about a person that it does not read.
    """
    # The link of a next page of Graph holds the list in its own address.
    held = dict(parse_qsl(urlsplit(url).query))
    asked = (held | dict(params)).get("$select" if url.startswith(GRAPH_API) else "fields")
    if asked is None:
        return ApiReply(400, {"error": {"code": 400, "errors": [{"reason": "required"}]}})
    reply = replies[url]
    if reply.status != HTTPStatus.OK:
        return reply
    named = asked.replace("(", ",").split(",")
    # Graph applies the list to each item of a page, and not to the page itself.
    page = reply.body.get("value")
    if isinstance(page, list):
        return ApiReply(200, {**reply.body, "value": [_only(named, item) for item in page]})
    return ApiReply(reply.status, _only(named, reply.body))


def _only(named: Collection[str], body: Mapping[str, object]) -> dict[str, object]:
    return {name: value for name, value in body.items() if name in named}


@dataclass
class DocumentedApi(ReadingApi):
    """The API of one remote, which answers only while rclone keeps a token for that remote."""

    rclone: SignInRclone
    remote: str
    replies: Mapping[str, ApiReply]

    def get(self, url: str, params: Mapping[str, str]) -> ApiReply:
        """Answer the address from the invented replies."""
        if "token" not in self.rclone.remotes.get(self.remote, {}):
            message = f"rclone keeps no readable token for {self.remote!r}"
            raise CloudStoreError(message)
        return reply_with_fields(self.replies, url, params)


@dataclass
class StorageServers:
    """The storages' servers, which answer whatever ``requests`` sends them.

    Attributes:
        accepted: The token that opens the API; a request without it gets 401.
        replies: The answers by address.
    """

    accepted: str = TOKEN
    replies: Mapping[str, ApiReply] = field(default_factory=documented_replies)

    def send(self, request: requests.PreparedRequest) -> requests.Response:
        """Answer a request in place of ``requests.Session.send``."""
        address = urlsplit(str(request.url))
        url = urlunsplit(address._replace(query=""))
        opens = request.headers.get("Authorization") == f"Bearer {self.accepted}"
        params = dict(parse_qsl(address.query))
        reply = reply_with_fields(self.replies, url, params) if opens else ApiReply(401, {})
        answer = requests.Response()
        answer.status_code = reply.status
        answer.raw = BytesIO(json.dumps(reply.body).encode())
        return answer


def refusals_without_a_token() -> dict[str, int]:
    """Give the status with which each storage refuses its account's address without a token."""
    return {web.account_address: 401 for web in WEB_STORAGES.values()}


def replies_about_a_right_client() -> dict[str, ApiReply]:
    """Give each storage's answer to the question about a client that it recognises, by address."""
    refused_token = {"error": "invalid_grant", "error_description": "Bad Request"}
    device_code = {
        "device_code": "invented-device-code",
        "user_code": "INVENTED1",
        "verification_uri": "https://microsoft.com/devicelogin",
        "expires_in": 900,
        "interval": 5,
        "message": "To sign in, use a web browser to open the page.",
    }
    return {
        WEB_STORAGES[StorageKind.GOOGLE_DRIVE].client_question.address: ApiReply(
            400, refused_token
        ),
        WEB_STORAGES[StorageKind.ONE_DRIVE].client_question.address: ApiReply(200, device_code),
    }


@dataclass
class SignInWorld:  # pylint: disable=too-many-instance-attributes  # One field per outside part.
    """The parts outside PACHA of one sign-in, joined.

    Attributes:
        rclone: The fake rclone.
        person: The person at her browser.
        stopwatch: The time, which only a pause moves.
        replies: The storages' answers by address, which a test may replace.
        statuses: The status that each address gives without a token, the documented refusal unless
            a test changes it; a missing one is silent.
        client_replies: The answer of each address to a question about a client; a missing one is
            silent.
        asked: Each question about a client, with its address and its fields.
    """

    rclone: SignInRclone = field(default_factory=SignInRclone)
    stopwatch: FakeStopwatch = field(default_factory=FakeStopwatch)
    replies: dict[str, ApiReply] = field(default_factory=documented_replies)
    statuses: dict[str, int] = field(default_factory=refusals_without_a_token)
    client_replies: dict[str, ApiReply] = field(default_factory=replies_about_a_right_client)
    asked: list[tuple[str, dict[str, str]]] = field(default_factory=list)
    person: PersonAtBrowser = field(init=False)

    def __post_init__(self) -> None:
        """Seat the person before the browser of this rclone."""
        self.person = PersonAtBrowser(self.rclone)

    def services(self) -> WebServices:
        """Give the parts as ``WebAccounts`` takes them."""
        return WebServices(
            browser=self.person,
            stopwatch=self.stopwatch,
            pause=self.stopwatch.advance,
            api=lambda _, remote: DocumentedApi(self.rclone, remote, self.replies),
            status=self.statuses.get,
            send_form=self._answer_about_client,
        )

    def _answer_about_client(self, address: str, fields: Mapping[str, str]) -> ApiReply:
        self.asked.append((address, dict(fields)))
        if address not in self.client_replies:
            message = "nothing answered in time"
            raise CloudStoreUnreachableError(message)
        return self.client_replies[address]
