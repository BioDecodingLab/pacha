"""An invented Epicollect5 project behind a local HTTP server, for the adapter's tests.

The server answers on a port that the system chooses, as Epicollect5's interface answers: a
sign-in with a client app gives a token, and a token reads the project's definition and its
entries page by page. Every project, form and answer here is invented (D-1082, C32 of D-1070),
and no test reaches the network (D-1119). ``raw_entry`` writes an ``Entry`` as the interface
gives it, under the keys of ``FORM``, so a test compares the adapter's reading with the fake's.
"""

import json
import threading
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, field
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Final
from urllib.parse import parse_qs, urlsplit

from pydantic import JsonValue

from pacha.field_register.client_apps import ClientApp
from pacha.field_register.domain import Entry, Station
from pacha.field_register.epicollect_replies import SavedMapping, question_key
from pacha.shared_kernel.enumerations import VisitAction, VisitAnswerKind
from pacha.shared_kernel.identifiers import CameraId

PROJECT: Final = "Invented Camera Traps"
"""The invented project's name, which the coordinator gives (UC-13 V8.1)."""

SLUG: Final = "invented-camera-traps"
"""The project's name as its address writes it."""

CLIENT_ID: Final = "4012"
"""The invented client ID of the project's client app."""

CLIENT_SECRET: Final = "Zq8-invented-secret-kV3t9pLw2"  # noqa: S105  # An invented test secret.
"""The invented client secret, which no reply and no log may show (QA-0)."""

TOKEN_PREFIX: Final = "invented-token-"  # noqa: S105  # The start of invented test tokens.
"""How each token that the server gives starts, so a test can look for any of them."""

# The invented form: a readme, then one question per answer that the register reads.
FORM: Final[tuple[tuple[str, str, str | None], ...]] = (
    ("readme", "Fill one entry per visit", None),
    ("date", "Date of the visit", "dd/MM/YYYY"),
    ("time", "Time of the visit", None),
    ("location", "GPS reading", None),
    ("text", "Station name", None),
    ("dropdown", "Action at the camera", None),
    ("text", "Camera", None),
    ("checkbox", "Camera on", None),
    ("text", "Altitude", None),
    ("text", "Card taken out", None),
    ("photo", "Control photo", None),
    ("textarea", "Notes", None),
)

KEYS: Final = {
    question: question_key(position, question)
    for position, (_, question, _) in enumerate((q for q in FORM if q[0] != "readme"), start=1)
}
"""The key of each question of ``FORM``, such as «5_Action_at_the_cam»."""

MAPPING: Final[tuple[tuple[str, VisitAnswerKind], ...]] = (
    (KEYS["Date of the visit"], VisitAnswerKind.DATE_AND_TIME),
    (KEYS["Time of the visit"], VisitAnswerKind.DATE_AND_TIME),
    (KEYS["GPS reading"], VisitAnswerKind.GPS_READING),
    (KEYS["Station name"], VisitAnswerKind.STATION_NAME),
    (KEYS["Action at the camera"], VisitAnswerKind.ACTION),
    (KEYS["Camera"], VisitAnswerKind.CAMERA),
    (KEYS["Camera on"], VisitAnswerKind.CAMERA_ON),
    (KEYS["Altitude"], VisitAnswerKind.ALTITUDE),
    (KEYS["Card taken out"], VisitAnswerKind.CARD_TAKEN_OUT),
    (KEYS["Control photo"], VisitAnswerKind.CONTROL_PHOTO),
)
"""The mapping that a coordinator saves for ``FORM`` (UC-13 V8.3)."""

_ACTION_WORDS: Final = {
    VisitAction.PLACEMENT: "Placement",
    VisitAction.REVISION: "Revision",
    VisitAction.RETRIEVAL: "Retrieval",
    VisitAction.SWAP: "Swap",
    VisitAction.RELOCATION: "Relocation",
}


def raw_entry(entry: Entry) -> dict[str, JsonValue]:
    """Write an entry as the interface gives it, under the keys of ``FORM``.

    Args:
        entry: An entry without kept answers or control photos, as ``tests.support.field_register
            .entry`` gives one.

    Returns:
        The entry's answers by key.
    """
    typed = entry.typed_moment
    reading: dict[str, JsonValue] = {"latitude": "", "longitude": "", "accuracy": ""}
    if entry.gps_reading is not None:
        reading = {
            "latitude": entry.gps_reading.latitude,
            "longitude": entry.gps_reading.longitude,
            "accuracy": 4,
        }
    on = {True: ["Yes"], False: ["No"], None: []}[entry.camera_on]
    return {
        "ec5_uuid": entry.identifier,
        "created_at": entry.created_at.isoformat().replace("+00:00", "Z"),
        "uploaded_at": entry.uploaded_at.isoformat().replace("+00:00", "Z"),
        "title": entry.camera_label,
        KEYS["Date of the visit"]: "" if typed is None else typed.strftime("%d/%m/%Y"),
        KEYS["Time of the visit"]: "" if typed is None else typed.strftime("%H:%M"),
        KEYS["GPS reading"]: reading,
        KEYS["Station name"]: entry.station_name,
        KEYS["Action at the camera"]: _ACTION_WORDS[entry.action],
        KEYS["Camera"]: entry.camera_label,
        KEYS["Camera on"]: list[JsonValue](on),
        KEYS["Altitude"]: "" if entry.altitude_metres is None else str(entry.altitude_metres),
        KEYS["Card taken out"]: "",
        KEYS["Control photo"]: "",
        KEYS["Notes"]: "",
    }


def definition() -> dict[str, JsonValue]:
    """Give the invented project's definition, as the interface gives it."""
    inputs: list[JsonValue] = [
        {
            "ref": f"form-1_input-{number}",
            "type": kind,
            "question": question,
            "datetime_format": date_format,
            "possible_answers": [],
        }
        for number, (kind, question, date_format) in enumerate(FORM)
    ]
    form: dict[str, JsonValue] = {"ref": "form-1", "name": "Visits", "inputs": inputs}
    project: dict[str, JsonValue] = {"name": PROJECT, "slug": SLUG, "forms": [form]}
    return {"data": {"id": "project-1", "type": "project", "project": project}}


@dataclass
# pylint: disable-next=too-many-instance-attributes  # One field per part of the server's state.
class InventedProject:
    """What the server holds and how it answers: its entries, apps, tokens and limits.

    Attributes:
        entries: The project's entries, as the interface gives them, in order.
        apps: The client apps that the project accepts, each as its ID and secret.
        tokens: The tokens in force; removing one makes the server refuse it.
        limit_answers: How many of the next requests meet a reached limit.
        fault_answers: How many of the next requests meet a fault of the server, status 500.
        unreadable_answers: How many of the next requests meet a page of status 200 in HTML,
            such as a maintenance page, in place of Epicollect5's JSON.
        retry_after: The wait that a reached limit asks for, in seconds or as an HTTP date;
            None sends no Retry-After header.
        asked: Each request, as its method, path and query.
        token_seconds: How long a new token stays valid.
    """

    entries: list[dict[str, JsonValue]] = field(default_factory=list)
    apps: set[tuple[str, str]] = field(default_factory=lambda: {(CLIENT_ID, CLIENT_SECRET)})
    tokens: set[str] = field(default_factory=set)
    limit_answers: int = 0
    fault_answers: int = 0
    unreadable_answers: int = 0
    retry_after: str | None = "7"
    asked: list[tuple[str, str, dict[str, list[str]]]] = field(default_factory=list)
    token_seconds: int = 7200

    def sign_ins(self) -> int:
        """Count the sign-ins that reached the server."""
        return sum(1 for method, path, _ in self.asked if method == "POST")


class _Handler(BaseHTTPRequestHandler):
    """Answers one request from the server's invented project."""

    project: InventedProject

    def do_POST(self) -> None:  # pylint: disable=invalid-name  # The name http.server calls.
        """Answer a sign-in with a token, or refuse a client app that the project lacks."""
        self.project.asked.append(("POST", self.path, {}))
        if self._fault_met() or self._limit_reached() or self._unreadable_met():
            return
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if self.path != "/api/oauth/token" or body.get("grant_type") != "client_credentials":
            self._answer(HTTPStatus.NOT_FOUND, {"errors": [{"code": "ec5_404"}]})
            return
        if (body.get("client_id"), body.get("client_secret")) not in self.project.apps:
            # Epicollect5 answers an unknown client app this way, as it did on 27 November 2026.
            refusal: dict[str, JsonValue] = {
                "code": "ec5_253",
                "title": "Invalid client credentials.",
            }
            self._answer(HTTPStatus.BAD_REQUEST, {"errors": [refusal]})
            return
        token = f"{TOKEN_PREFIX}{len(self.project.tokens) + self.project.sign_ins()}"
        self.project.tokens.add(token)
        reply: dict[str, JsonValue] = {
            "token_type": "Bearer",
            "expires_in": self.project.token_seconds,
        }
        self._answer(HTTPStatus.OK, {**reply, "access_token": token})

    def do_GET(self) -> None:  # pylint: disable=invalid-name  # The name http.server calls.
        """Answer a read of the definition or of a page of entries with a token in force."""
        parts = urlsplit(self.path)
        query = parse_qs(parts.query)
        self.project.asked.append(("GET", parts.path, query))
        if self._fault_met() or self._limit_reached() or self._unreadable_met():
            return
        scheme, _, token = self.headers.get("Authorization", "").partition(" ")
        if scheme != "Bearer" or token not in self.project.tokens:
            self._answer(HTTPStatus.UNAUTHORIZED, {"errors": [{"code": "ec5_77"}]})
        elif parts.path == f"/api/export/project/{SLUG}":
            self._answer(HTTPStatus.OK, definition())
        elif parts.path == f"/api/export/entries/{SLUG}":
            self._answer(HTTPStatus.OK, self._page(query))
        else:
            self._answer(HTTPStatus.NOT_FOUND, {"errors": [{"code": "ec5_11"}]})

    def _page(self, query: Mapping[str, list[str]]) -> dict[str, JsonValue]:
        size, page = int(query["per_page"][0]), int(query["page"][0])
        entries = self.project.entries
        last = max(1, -(-len(entries) // size))
        meta: dict[str, JsonValue] = {
            "total": len(entries),
            "current_page": page,
            "last_page": last,
        }
        found: list[JsonValue] = list(entries[(page - 1) * size : page * size])
        return {"meta": meta, "data": {"id": SLUG, "type": "entries", "entries": found}}

    def _fault_met(self) -> bool:
        if self.project.fault_answers <= 0:
            return False
        self.project.fault_answers -= 1
        self._answer(HTTPStatus.INTERNAL_SERVER_ERROR, {"errors": [{"code": "invented-fault"}]})
        return True

    def _limit_reached(self) -> bool:
        if self.project.limit_answers <= 0:
            return False
        self.project.limit_answers -= 1
        self._answer(HTTPStatus.TOO_MANY_REQUESTS, {"errors": [{"code": "ec5_255"}]})
        return True

    def _unreadable_met(self) -> bool:
        if self.project.unreadable_answers <= 0:
            return False
        self.project.unreadable_answers -= 1
        self._send(HTTPStatus.OK, b"<html><body>Back soon</body></html>", "text/html")
        return True

    def _answer(self, status: HTTPStatus, body: Mapping[str, JsonValue]) -> None:
        self._send(status, json.dumps(body).encode("utf-8"), "application/json")

    def _send(self, status: HTTPStatus, content: bytes, content_type: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(content)))
        if status is HTTPStatus.TOO_MANY_REQUESTS and self.project.retry_after is not None:
            self.send_header("Retry-After", self.project.retry_after)
        self.end_headers()
        self.wfile.write(content)

    def log_message(self, format: str, *args: object) -> None:  # noqa: A002  # http.server's name.
        """Keep the server quiet, so a test's output shows only its own lines."""
        del format, args  # The server's own log would repeat every request.


@dataclass(frozen=True)
class RunningServer:
    """A server that answers for an invented project.

    Attributes:
        address: The server's address, such as «http://127.0.0.1:41873».
        project: What the server holds; a test changes it between requests.
    """

    address: str
    project: InventedProject


@contextmanager
def epicollect_server(project: InventedProject | None = None) -> Iterator[RunningServer]:
    """Run a server for an invented project, and stop it at the end.

    Args:
        project: What the server holds; a new project with no entries by default.

    Yields:
        The running server.
    """
    held = project or InventedProject()
    handler = type("Handler", (_Handler,), {"project": held})
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield RunningServer(f"http://127.0.0.1:{server.server_address[1]}", held)
        finally:
            server.shutdown()
            thread.join()


@dataclass
class FakePause:
    """A steady clock that moves only when the adapter waits or a test moves it.

    Attributes:
        now: The clock's seconds.
        waits: Each wait that the adapter asked for, in order.
    """

    now: float = 1000.0
    waits: list[float] = field(default_factory=list)

    def monotonic(self) -> float:
        """Give the clock's seconds."""
        return self.now

    def sleep(self, seconds: float) -> None:
        """Note the wait and move the clock by it."""
        self.waits.append(seconds)
        self.now += seconds


@dataclass(frozen=True)
class FixedApp:
    """The client app that every computer of the test keeps."""

    app: ClientApp | None

    def current(self) -> ClientApp | None:
        """Give the app."""
        return self.app


@dataclass
class FakeReads:
    """The register's file, as the adapter reads it: one connection, the mapping, the lists."""

    name: str | None = PROJECT
    lines: SavedMapping = MAPPING
    listed: list[Station] = field(default_factory=list)
    labels: dict[CameraId, set[str]] = field(default_factory=dict)

    def project_name(self) -> str | None:
        """Give the connected project's name."""
        return self.name

    def mapping(self) -> SavedMapping:
        """Give the saved mapping."""
        return self.lines

    def stations(self) -> list[Station]:
        """Give the listed stations."""
        return self.listed

    def camera_labels(self, camera: CameraId) -> set[str]:
        """Give a camera's labels."""
        return self.labels.get(camera, set())


@dataclass
class FakeFolderFiles:
    """The coordinators' folder in memory: its files by name, and whether the store answers."""

    files: dict[str, bytes] = field(default_factory=dict)
    answers: bool = True

    def read(self, name: str) -> bytes | None:
        """Give a file, or None."""
        self._answer()
        return self.files.get(name)

    def write(self, name: str, content: bytes) -> None:
        """Keep a file."""
        self._answer()
        self.files[name] = content

    def remove(self, name: str) -> None:
        """Drop a file."""
        self._answer()
        self.files.pop(name, None)

    def _answer(self) -> None:
        if not self.answers:
            message = "the invented store does not answer"
            raise ConnectionError(message)
