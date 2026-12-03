"""The adapter that reads the organisation's Epicollect5 project through its read-only interface.

PACHA connects directly to the project and never writes to it (D-363). ``EpicollectServer``
holds the mechanism: the sign-in with the project's client app (D-677), the reuse of the access
token, Epicollect5's published limits, the timeouts and the retries (UC-13 V9.2). It knows no
entry. ``EpicollectProject`` serves the register's ``EpicollectPort``: it asks the server for the
project's definition and entries, and maps them through ``epicollect_replies`` with the saved
mapping and the register's stations and cameras, which ``RegisterReads`` gives from the
register's own file. The mechanism and the mapping stay apart (C15 of D-1066).

No log line, no error and no reply holds the client secret or a token (QA-0).
"""

import datetime as dt
import functools
import logging
import time
from collections import deque
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from http import HTTPStatus
from pathlib import Path
from typing import ClassVar, Final, Protocol

import requests
from pydantic import BaseModel, JsonValue, ValidationError

from pacha.field_register.client_apps import ClientApp
from pacha.field_register.domain import Entry, Station
from pacha.field_register.epicollect_replies import (
    FILE_SHAPE,
    EntriesReply,
    FormShape,
    ProjectReply,
    SavedMapping,
    TokenReply,
    answers_of_row,
    entry_of,
    form_of,
    page_count,
    project_slug,
    questions_of_rows,
)
from pacha.field_register.import_views import (
    STATION_JOIN_DEFAULTS,
    export_rows,
    place_at_station,
)
from pacha.field_register.ports import (
    EpicollectAccessError,
    EpicollectPort,
    EpicollectReadState,
    RegisterFileUnreadableError,
)
from pacha.shared_kernel.dtos import FormQuestion, ImportRequest
from pacha.shared_kernel.enumerations import ConnectionFailure, VisitAction
from pacha.shared_kernel.identifiers import CameraId, EpicollectEntryId, StationId
from pacha.shared_kernel.values import Interval

EPICOLLECT_SERVER: Final = "https://five.epicollect.net"
"""The address of Epicollect5's interface, under which every project lives."""

_LOG: Final = logging.getLogger(__name__)

# Epicollect5 answers a token that it no longer accepts with one of these statuses.
_REFUSED_TOKEN: Final = frozenset({HTTPStatus.UNAUTHORIZED, HTTPStatus.FORBIDDEN})


@dataclass(frozen=True)
class Limits:
    """Epicollect5's published limits for its interface, as UC-13 V9.2 states them (D-634).

    Attributes:
        reads_per_minute: The requests for entries that a client may make in one minute.
        entries_per_request: The entries that one request may ask for.
        sign_ins_per_hour: The access tokens that a client may ask for in one hour.
        token_margin_seconds: How long before its end PACHA stops using a token, so a request
            never reaches Epicollect5 with a token that runs out on the way.
    """

    reads_per_minute: int = 5
    entries_per_request: int = 500
    sign_ins_per_hour: int = 10
    token_margin_seconds: float = 60.0


EPICOLLECT_LIMITS: Final = Limits()
"""The limits that Epicollect5 published, read on 22 October 2026 (D-634)."""


@dataclass(frozen=True)
class Patience:
    """How long PACHA waits for Epicollect5, and how often it asks again.

    Attributes:
        connect_seconds: The wait for a connection to open.
        answer_seconds: The wait for an answer once the request is sent.
        tries: The attempts of one request that fails to connect or meets a fault of the
            server, the first one included.
        limit_waits: The times PACHA waits on a reached limit before it gives up on a request.
        longest_wait_seconds: The longest wait that a reached limit may ask for.
    """

    connect_seconds: float = 10.0
    answer_seconds: float = 60.0
    tries: int = 3
    limit_waits: int = 3
    longest_wait_seconds: float = 60.0


PATIENCE: Final = Patience()
"""The waits that suit a laptop on a slow rural connection (TC-4)."""


class EpicollectRefusedError(EpicollectAccessError):
    """Epicollect5 refuses the client app, the project or a request (UC-13 E9)."""

    failure: ClassVar[ConnectionFailure] = ConnectionFailure.ACCESS_REFUSED


class EpicollectUnreachableError(EpicollectAccessError):
    """Epicollect5 does not answer, answers with a fault, or keeps a limit reached (UC-13 E9)."""

    failure: ClassVar[ConnectionFailure] = ConnectionFailure.UNREACHABLE


class Pause(Protocol):
    """The time that a wait measures and the wait itself, which a test replaces."""

    def monotonic(self) -> float:
        """Give the seconds of a clock that only moves forward."""

    def sleep(self, seconds: float) -> None:
        """Wait.

        Args:
            seconds: How long.
        """


class SystemPause:
    """The computer's own steady clock and wait."""

    def monotonic(self) -> float:
        """Give the seconds of the computer's steady clock."""
        return time.monotonic()

    def sleep(self, seconds: float) -> None:
        """Wait.

        Args:
            seconds: How long.
        """
        time.sleep(seconds)


class ClientApps(Protocol):
    """Gives the client app that PACHA signs in with; ``CurrentClientApp`` serves it."""

    def current(self) -> ClientApp | None:
        """Give the current client app.

        Returns:
            The app, or None when the project is not connected on any computer.
        """


class RequestWindow:
    """Keeps a kind of request within a number of requests in a sliding period.

    Example: with 5 requests a minute, the sixth request waits until the first is a minute old.
    """

    def __init__(self, count: int, seconds: float, pause: Pause) -> None:
        """Set the limit.

        Args:
            count: The requests that the period allows.
            seconds: The period's length.
            pause: The clock and the wait.
        """
        self._count = count
        self._seconds = seconds
        self._pause = pause
        self._sent: deque[float] = deque()

    def wait_in_seconds(self) -> float:
        """Give how long the next request must wait for its place; 0 when it has one."""
        now = self._pause.monotonic()
        while self._sent and now - self._sent[0] >= self._seconds:
            self._sent.popleft()
        if len(self._sent) < self._count:
            return 0.0
        return self._sent[0] + self._seconds - now

    def take(self) -> None:
        """Wait for a place in the window, then count one request in it."""
        wait = self.wait_in_seconds()
        if wait > 0:
            self._pause.sleep(wait)
            self.wait_in_seconds()
        self._sent.append(self._pause.monotonic())


@dataclass(frozen=True)
class _Token:
    """An access token with the steady time at which PACHA stops using it."""

    value: str
    app: ClientApp
    usable_until: float


# pylint: disable-next=too-many-instance-attributes  # One field per part of the mechanism.
class EpicollectServer:
    """Reaches Epicollect5's interface: signs in, keeps to its limits and asks again on a fault.

    The server signs in with the client app that ``ClientApps`` gives and keeps the token until
    shortly before its end. A refused sign-in or request raises EpicollectRefusedError; a server
    that keeps failing raises EpicollectUnreachableError. PACHA only reads: every request but the
    sign-in is a GET (D-363).
    """

    def __init__(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # The mechanism's parts.
        self,
        address: str,
        apps: ClientApps,
        *,
        session: requests.Session | None = None,
        pause: Pause | None = None,
        limits: Limits = EPICOLLECT_LIMITS,
        patience: Patience = PATIENCE,
    ) -> None:
        """Keep the parts of the mechanism.

        Args:
            address: The interface's address, such as ``EPICOLLECT_SERVER``.
            apps: The client app to sign in with.
            session: The HTTP session; a new one by default.
            pause: The clock and the wait of the limits; the computer's own by default.
            limits: Epicollect5's published limits.
            patience: The timeouts and the retries.
        """
        self._address = address.rstrip("/")
        self._apps = apps
        self._session = session or requests.Session()
        self._pause = pause or SystemPause()
        self._limits = limits
        self._patience = patience
        self._reads = RequestWindow(limits.reads_per_minute, 60.0, self._pause)
        self._sign_ins = RequestWindow(limits.sign_ins_per_hour, 3600.0, self._pause)
        self._token: _Token | None = None

    def check(self, app: ClientApp) -> None:
        """Sign in with a client app, which checks that Epicollect5 accepts it (UC-13 V8.2).

        Args:
            app: The app that the coordinator gave.

        Raises:
            EpicollectRefusedError: Epicollect5 refuses the app.
            EpicollectUnreachableError: Epicollect5 does not answer.
        """
        self._token = self._signed_in(app)

    def project(self, slug: str) -> ProjectReply:
        """Read a project's definition.

        Args:
            slug: The project's name as its address writes it.

        Returns:
            The definition.

        Raises:
            EpicollectAccessError: Epicollect5 refuses or does not answer.
        """
        return self._read(f"/api/export/project/{slug}", {}, ProjectReply)

    def entries(self, slug: str) -> list[dict[str, JsonValue]]:
        """Read every entry of a project's first form, page by page.

        Args:
            slug: The project's name as its address writes it.

        Returns:
            The entries' answers, as Epicollect5 gives them.

        Raises:
            EpicollectAccessError: Epicollect5 refuses or does not answer.
        """
        found: list[dict[str, JsonValue]] = []
        pages, page = 1, 1
        while page <= pages:
            asked = {"per_page": self._limits.entries_per_request, "page": page}
            reply = self._read(f"/api/export/entries/{slug}", asked, EntriesReply)
            found += reply.data.entries
            pages, page = page_count(reply), page + 1
        _LOG.info("Epicollect5 gave %d entries of project %s in %d pages", len(found), slug, pages)
        return found

    def _read[R: BaseModel](self, path: str, parameters: Mapping[str, int], reply: type[R]) -> R:
        """Ask for one reply with a token, signing in again once when Epicollect5 refuses it."""
        for fresh in (False, True):
            token = self._usable_token(fresh=fresh)
            self._reads.take()
            answer = self._send(
                functools.partial(
                    self._session.get,
                    f"{self._address}{path}",
                    params=parameters,
                    headers={"Authorization": f"Bearer {token.value}"},
                    timeout=(self._patience.connect_seconds, self._patience.answer_seconds),
                )
            )
            if answer.status_code in _REFUSED_TOKEN and not fresh:
                # A token may end early on Epicollect5's side, as after a manager renews the
                # app; one new sign-in tells that from a refused app.
                continue
            return _reply_of(answer, reply, path)
        message = f"Epicollect5 refuses PACHA's request for {path}"
        raise EpicollectRefusedError(message)

    def _usable_token(self, *, fresh: bool) -> _Token:
        """Give a token of the current client app, signing in when none is usable."""
        app = self._apps.current()
        if app is None:
            message = "no computer keeps the project's client app, so connect it first (V8)"
            raise EpicollectRefusedError(message)
        token = self._token
        if fresh or token is None or token.app != app or token.usable_until <= self._now():
            token = self._token = self._signed_in(app)
        return token

    def _signed_in(self, app: ClientApp) -> _Token:
        """Ask Epicollect5 for an access token of a client app."""
        wait = self._sign_ins.wait_in_seconds()
        if wait > 0:
            # An hour's wait would hold every other act of the core, so PACHA says when the
            # next sign-in may happen in place of waiting for it.
            allowed = self._limits.sign_ins_per_hour
            message = f"Epicollect5 allows {allowed} sign-ins an hour; the next in {wait:.0f} s"
            raise EpicollectUnreachableError(message)
        self._sign_ins.take()
        answer = self._send(
            lambda: self._session.post(
                f"{self._address}/api/oauth/token",
                json={
                    "grant_type": "client_credentials",
                    "client_id": app.client_id,
                    "client_secret": app.client_secret,
                },
                timeout=(self._patience.connect_seconds, self._patience.answer_seconds),
            )
        )
        reply = _reply_of(answer, TokenReply, "the sign-in")
        usable = self._now() + reply.expires_in - self._limits.token_margin_seconds
        return _Token(reply.access_token, app, usable)

    def _send(self, request: Callable[[], requests.Response]) -> requests.Response:
        """Send a request, waiting on a reached limit and asking again after a fault."""
        tries = limit_waits = 0
        while True:
            try:
                answer = request()
            except requests.RequestException as error:
                tries += 1
                if tries >= self._patience.tries:
                    message = f"Epicollect5 does not answer: {type(error).__name__}"
                    raise EpicollectUnreachableError(message) from None
                self._pause.sleep(2.0**tries)
                continue
            if (
                answer.status_code == HTTPStatus.TOO_MANY_REQUESTS
                and limit_waits < self._patience.limit_waits
            ):
                limit_waits += 1
                self._pause.sleep(self._limit_wait(answer))
                continue
            if (
                answer.status_code >= HTTPStatus.INTERNAL_SERVER_ERROR
                and tries + 1 < self._patience.tries
            ):
                tries += 1
                self._pause.sleep(2.0**tries)
                continue
            return answer

    def _limit_wait(self, answer: requests.Response) -> float:
        """Give the wait that a reached limit asks for, at most the longest allowed."""
        try:
            asked = float(answer.headers.get("Retry-After", ""))
        except ValueError:
            asked = 60.0
        return min(max(asked, 0.0), self._patience.longest_wait_seconds)

    def _now(self) -> float:
        return self._pause.monotonic()


def _reply_of[R: BaseModel](answer: requests.Response, reply: type[R], what: str) -> R:
    """Read an answer as its reply, or raise the failure that its status names.

    The error names the status only: Epicollect5's text may repeat what PACHA sent (QA-0).
    """
    status = answer.status_code
    if status == HTTPStatus.TOO_MANY_REQUESTS or status >= HTTPStatus.INTERNAL_SERVER_ERROR:
        message = f"Epicollect5 answers {what} with status {answer.status_code}"
        raise EpicollectUnreachableError(message)
    if status != HTTPStatus.OK:
        message = f"Epicollect5 refuses {what} with status {answer.status_code}"
        raise EpicollectRefusedError(message)
    try:
        return reply.model_validate_json(answer.content)
    except ValidationError:
        message = f"Epicollect5 answers {what} with a reply that PACHA cannot read"
        raise EpicollectUnreachableError(message) from None


class RegisterReads(Protocol):
    """What the adapter reads from the register's own file, which ``OwnFileReads`` serves."""

    def project_name(self) -> str | None:
        """Give the name of the connected project; None while none is connected."""

    def mapping(self) -> SavedMapping:
        """Give the saved mapping of the form's questions (UC-13 V8.3)."""

    def stations(self) -> list[Station]:
        """Give the stations of PACHA's list."""

    def camera_labels(self, camera: CameraId) -> set[str]:
        """Give every label that names a camera in the register: its identifier and spellings.

        Args:
            camera: The camera.
        """


# pylint: disable-next=too-many-instance-attributes  # The parts, the state and two kept reads.
class EpicollectProject(EpicollectPort):
    """Serves the register's ``EpicollectPort`` over Epicollect5's interface (D-363).

    Each read takes the whole project, 500 entries a request, and keeps it for a minute, so the
    queries of one screen share one read within the limit of 5 requests a minute. An export
    file, when a request gives one, takes the place of the project (UC-13 V6, D-676).
    """

    def __init__(
        self,
        server: EpicollectServer,
        reads: RegisterReads,
        *,
        now: Callable[[], dt.datetime] | None = None,
        pause: Pause | None = None,
        keep_seconds: float = 60.0,
    ) -> None:
        """Keep the mechanism and the register's reads.

        Args:
            server: The mechanism that reaches Epicollect5.
            reads: The register's own file, read only.
            now: The time a read happened, which ``read_state`` shows; the computer's clock by
                default. The time only tells the coordinator when PACHA last read the project
                and decides nothing, so a read works without the notaries (TC-16).
            pause: The steady clock that ages a kept read; the computer's own by default.
            keep_seconds: How long one read of the project serves the next reads.
        """
        self._server = server
        self._reads = reads
        self._now = now or (lambda: dt.datetime.now(dt.UTC))
        self._pause = pause or SystemPause()
        self._keep_seconds = keep_seconds
        self._state = EpicollectReadState(last_read_at=None, failure=None)
        self._rows_kept: tuple[float, list[dict[str, JsonValue]]] | None = None
        self._form_kept: tuple[float, tuple[list[FormQuestion], FormShape]] | None = None

    def check_access(self, client_id: str, client_secret: str) -> None:
        """Sign in with the client app that a coordinator gives (UC-13 V8.2, V13.2).

        Args:
            client_id: The app's client ID.
            client_secret: The app's client secret.

        Raises:
            EpicollectAccessError: Epicollect5 refuses the app or does not answer.
        """
        self._server.check(ClientApp(client_id, client_secret))

    def read_state(self) -> EpicollectReadState:
        """Give when PACHA last read the project, and why its latest attempt failed (UC-13 E9.1).

        Returns:
            The state since this core started.
        """
        return self._state

    def read_questions(self, register_file: str | None) -> list[FormQuestion]:
        """Give the form's questions by position, or the columns of an export file (UC-13 E8).

        Args:
            register_file: The export file, or None for the connected project.

        Returns:
            The questions.

        Raises:
            EpicollectAccessError: Epicollect5 refuses or does not answer.
            RegisterFileUnreadableError: The file is no readable export of the project.
        """
        if register_file is not None:
            return questions_of_rows(_rows(register_file))
        return list(self._project_form()[0])

    def read_entries(self, request: ImportRequest) -> list[Entry]:
        """Give the entries of a request's period, or every entry of its export file (UC-13 V9).

        An entry belongs to the period when the phone created it on one of the period's days,
        read in UTC.

        Args:
            request: The import's request.

        Returns:
            The entries that the saved mapping reads, in the project's order.

        Raises:
            EpicollectAccessError: Epicollect5 refuses or does not answer.
            RegisterFileUnreadableError: The request's file is no readable export.
        """
        if request.register_file is not None:
            mapping = self._reads.mapping()
            rows = (answers_of_row(row) for row in _rows(request.register_file))
            return [e for row in rows if (e := entry_of(row, mapping, FILE_SHAPE)) is not None]
        period = request.period
        return [
            entry
            for entry in self._project_entries()
            if period is None or period.start <= entry.created_at.date() <= period.end
        ]

    def read_chosen_entries(self, entries: set[EpicollectEntryId]) -> list[Entry]:
        """Give the entries that a coordinator chose, by their identifiers (UC-14 V11.2).

        Args:
            entries: The entries' identifiers.

        Returns:
            The chosen entries that the project holds.

        Raises:
            EpicollectAccessError: Epicollect5 refuses or does not answer.
        """
        return [entry for entry in self._project_entries() if entry.id in entries]

    def has_entry(self, identifier: str) -> bool:
        """Tell whether the project still holds an entry (UC-13 V16.1).

        Args:
            identifier: Epicollect's identifier of the entry.

        Returns:
            True while the project holds it.

        Raises:
            EpicollectAccessError: Epicollect5 refuses or does not answer.
        """
        return any(row.get("ec5_uuid") == identifier for row in self._project_rows())

    def read_entries_of_station(
        self,
        station: StationId,
        first_photo_time: dt.datetime | None,
        period: Interval[dt.datetime] | None,
    ) -> list[Entry]:
        """Give every entry that the station's name and GPS reading place at a station.

        The service picks the entries around the photo or inside the period itself, so the
        adapter gives every entry of the station (D-653, D-654).

        Args:
            station: The station.
            first_photo_time: The card's first photo; the read does not narrow by it.
            period: The period of the unregistered entries; the read does not narrow by it.

        Returns:
            The station's entries.

        Raises:
            EpicollectAccessError: Epicollect5 refuses or does not answer.
        """
        del first_photo_time, period  # The port lets the adapter give every entry of the station.
        return self._of_station(station, self._project_entries())

    def find_entry(
        self, camera: CameraId, station: StationId, day: dt.date, action: VisitAction
    ) -> EpicollectEntryId | None:
        """Find the entry of a visit: its camera, its station, its day and its action (E15.1).

        A visit's day is the day typed in the entry, or the day the phone created it.

        Args:
            camera: The camera, which the entry names by its identifier or a spelling.
            station: The station, where the entry's name and reading place it.
            day: The visit's day.
            action: The visit's action.

        Returns:
            The entry's identifier, the earliest when several match; None when none does.

        Raises:
            EpicollectAccessError: Epicollect5 refuses or does not answer.
        """
        labels = self._reads.camera_labels(camera)
        matching = sorted(
            (entry.typed_moment or entry.created_at.replace(tzinfo=None), entry.identifier)
            for entry in self._of_station(station, self._project_entries())
            if entry.camera_label in labels
            and entry.action is action
            and (entry.typed_moment or entry.created_at).date() == day
        )
        return EpicollectEntryId(matching[0][1]) if matching else None

    def _of_station(self, station: StationId, entries: Sequence[Entry]) -> list[Entry]:
        stations = self._reads.stations()
        return [
            entry
            for entry in entries
            if place_at_station(
                entry.station_name, entry.gps_reading, stations, STATION_JOIN_DEFAULTS
            ).station
            == station
        ]

    def _project_entries(self) -> list[Entry]:
        """Map the project's entries through the saved mapping and the form's shape."""
        rows = self._project_rows()
        mapping, shape = self._reads.mapping(), self._project_form()[1]
        return [e for row in rows if (e := entry_of(row, mapping, shape)) is not None]

    def _project_rows(self) -> list[dict[str, JsonValue]]:
        """Give the project's entries from the last read while it is recent, else read again."""
        if (kept := self._recent(self._rows_kept)) is not None:
            return kept
        rows = self._noted(self._server.entries)
        self._rows_kept = (self._pause.monotonic(), rows)
        return rows

    def _project_form(self) -> tuple[list[FormQuestion], FormShape]:
        """Give the connected form's questions and shape, from a recent read of its definition."""
        if (kept := self._recent(self._form_kept)) is not None:
            return kept
        form = form_of(self._noted(self._server.project))
        self._form_kept = (self._pause.monotonic(), form)
        return form

    def _recent[T](self, kept: tuple[float, T] | None) -> T | None:
        """Give what a read kept while it is younger than the kept time; None otherwise."""
        if kept is None or self._pause.monotonic() - kept[0] >= self._keep_seconds:
            return None
        return kept[1]

    def _noted[T](self, read: Callable[[str], T]) -> T:
        """Read the connected project, noting the time of a read or the reason it failed."""
        name = self._reads.project_name()
        if name is None:
            message = "the organisation has connected no Epicollect5 project (UC-13 V8)"
            raise EpicollectRefusedError(message)
        try:
            found = read(project_slug(name))
        except (EpicollectRefusedError, EpicollectUnreachableError) as error:
            self._state = EpicollectReadState(self._state.last_read_at, error.failure)
            raise
        self._state = EpicollectReadState(last_read_at=self._now(), failure=None)
        return found


def _rows(register_file: str) -> list[Mapping[str, object]]:
    """Read an export file's rows, or refuse a file that is no export (UC-13 E10)."""
    rows = export_rows(Path(register_file))
    if rows is None:
        message = f"{register_file} is no export of the project in CSV or JSON"
        raise RegisterFileUnreadableError(message)
    return rows
