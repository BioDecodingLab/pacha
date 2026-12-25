"""Threat LA-4: no reply and no log line gives away the launch key or an exact position.

Row LA-4 of docs/security/threat-model.md tells the threat: a program that reads PACHA's logs
and replies, or a caller without the launch key, learns the key, the list of addresses or an
exact coordinate. The answer has three parts. The key never appears in a printed form or a
log, and a caller without the key gets the same refusal at every address (S1 and S9 of
D-1061). A member who is not a coordinator sees only generalised positions, in replies and
logs alike (QA-0, D-949).

Each test starts the core through ``serve``, the start of ``python -m pacha.local_api``, with
a known key and over a store of its own whose stations' exact positions the test knows. The
scan takes its addresses from the local API's OpenAPI document, so an operation that a later
task builds joins the scan with no change here.
"""

import collections
import datetime as dt
import json
import logging
import os
import threading
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final, TextIO
from uuid import UUID

import keyring
import pytest
import requests

from pacha.field_register.tables import StationRow
from pacha.local_api import __main__ as start
from pacha.local_api.core import Core, KernelPorts
from pacha.local_api.launch_key import LaunchKey
from pacha.local_api.no_record_file_read import NoRecordFileRead
from pacha.local_api.operations import Operation, catalog_operations
from pacha.shared_kernel.dtos import NewDeployment, NewStation, Position
from pacha.shared_kernel.enumerations import DeploymentWarning, Role, RoleGrantState
from pacha.shared_kernel.files import Module, own_file_path, to_column
from pacha.shared_kernel.identifiers import (
    CameraId,
    DeploymentId,
    OrganisationId,
    PersonId,
    StationId,
    SurveyId,
)
from pacha.shared_kernel.own_lock import open_file
from pacha.shared_kernel.services import OneFolder
from pacha.shared_kernel.values import Interval
from tests.support.annotation import KEY, SHARED_FOLDER
from tests.support.clock import START, FakeClock
from tests.support.core_lock import core_files_unlocked
from tests.support.disclosure import local_api_document, request_bodies
from tests.support.field_register import ORGANISATION, RegisterWorld, new_deployment
from tests.support.module_files import ModuleFiles
from tests.support.outside import NO_OUTSIDE
from tests.support.synchronisation import InMemoryKeyring
from tools.coordinate_search import KnownStation, exposed_coordinates, exposed_positions

# An invented key whose text appears nowhere else, so finding it anywhere is a leak.
THE_KEY: Final = "la4-launch-key-0f6b2d9e4a7c1385b0e2d4f6a8c1e3b5"
HEADERS: Final = {"Authorization": f"Bearer {THE_KEY}"}
# Each call of the scan opens a connection of its own, so the socket that uvicorn closes after
# a 500 reply to an operation's fault never carries the next call.
SCAN_HEADERS: Final = {**HEADERS, "Connection": "close"}
WAIT_SECONDS: Final = 30
# One invented person for each role that is not coordinator; the scan acts as each in turn.
MEMBERS: Final[Mapping[Role, PersonId]] = {
    Role.ANNOTATOR: PersonId(UUID("6a4c1f00-1a4e-4c6b-9d2e-000000000001")),
    Role.EXPERT: PersonId(UUID("6a4c1f00-1a4e-4c6b-9d2e-000000000002")),
    Role.SPECIALIST: PersonId(UUID("6a4c1f00-1a4e-4c6b-9d2e-000000000003")),
    Role.ML_PRACTITIONER: PersonId(UUID("6a4c1f00-1a4e-4c6b-9d2e-000000000004")),
}
# Each member's grant opened a year before the fake clock's start and stays open, so her role
# stands in force at every instant of the scan.
GRANTED_FROM: Final = START - dt.timedelta(days=365)
# Addresses that every member's role opens and that a person without a role cannot call, where
# a member reads a survey with its stations (tests/integration/security/expected_role_matrix.json).
OPENED_TO_EVERY_ROLE: Final = ("/field_register/get_survey", "/field_register/list_surveys")
# Three invented stations far apart, the last one protected for a sensitive species. Each shown
# form is the exact position rounded to two decimals, about 1 km; the protected station's is
# that form rounded again to one decimal, about 11 km (D-874, D-949).
STATIONS: Final = (
    KnownStation(
        code="LA4-01",
        exact=Position(latitude=-0.614373, longitude=-78.285619),
        shown=Position(latitude=-0.61, longitude=-78.29),
    ),
    KnownStation(
        code="LA4-02",
        exact=Position(latitude=-1.183946, longitude=-78.642817),
        shown=Position(latitude=-1.18, longitude=-78.64),
    ),
    KnownStation(
        code="LA4-03",
        exact=Position(latitude=-2.317182, longitude=-77.883846),
        shown=Position(latitude=-2.3, longitude=-77.9),
    ),
)
PROTECTED: Final = STATIONS[-1]
PROTECTED_SINCE: Final = "2026-06-01T12:00:00Z"
# Addresses that name no operation, among them those where FastAPI would serve its schema and
# its documentation pages.
SCHEMA_ADDRESSES: Final = ("/openapi.json", "/docs", "/docs/oauth2-redirect", "/redoc")
UNKNOWN_ADDRESSES: Final = ("/", "/admin", "/annotation/no_such_operation", *SCHEMA_ADDRESSES)
NOT_FOUND: Final = 404
SERVER_FAULT: Final = 500
NOT_BUILT: Final = 501
# Replies that do not show a member admitted by the enforcement point: a refused input, since the
# core checks the input before it reads her roles; the role refusal; and the fault of the core or
# the missing trusted time that a failed read of her roles answers (D-190).
NOT_ADMITTED: Final = frozenset({403, 422, SERVER_FAULT, 503})
# The one header that differs between two replies of the same form, since it gives the time.
_DATE_HEADER: Final = "date"

type Seeds = Mapping[object, Sequence[str]]
type Statuses = dict[str, dict[Role, set[int]]]


@dataclass(frozen=True, slots=True)
class LaunchedCore:
    """A core that serves its local API on the loopback address, over a store of the test's own.

    Attributes:
        origin: The address of its local API, such as ``http://127.0.0.1:50123``.
        folder: The data folder, which holds the module files.
        seeds: The identifiers of the store's rows by identifier type, for the scan's inputs.
        thread: The thread that runs the core's start, as ``python -m pacha.local_api`` does.
        window: The end of the core's input that the window keeps; closing it stops the core.
    """

    origin: str
    folder: Path
    seeds: Seeds
    thread: threading.Thread
    window: TextIO

    def stop(self) -> None:
        """Close the core's input as the window does when PACHA quits, and wait for its end."""
        _stop(self.thread, self.window)


@pytest.fixture
def launched(
    module_files: ModuleFiles, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> Iterator[LaunchedCore]:
    """Arrange a store with known stations and members, then start the core with the key.

    The core starts through ``serve``, the function that ``python -m pacha.local_api`` calls,
    with the kernel's ports of a computer that joined an organisation: a trusted clock, a
    shared folder and a computer key. Before it joins, the core knows no trusted time, so every
    query that dates its answer, such as get_survey, refuses with 503 and shows no position
    (D-371). A real joining needs a founding record and a key in the secure store, so the test
    hands these ports over in place of the running core's own and reaches no rclone.
    """
    # A test never touches the computer's own secure store (C12 of D-1066). The core finds there the
    # key with which the test arranges the files (D-880).
    secure_store = InMemoryKeyring()
    monkeypatch.setattr(keyring, "get_keyring", lambda: secure_store)
    with core_files_unlocked(module_files.folder, secure_store):
        seeds = _arrange_store(module_files)
    # Every log line of the run reaches the scan, a debug line included.
    caplog.set_level(logging.DEBUG)
    # The pull-request checks reach no network (D-1119). An outside call that a seeded input
    # could start meets a closed local port at once, and the calls to 127.0.0.1 go direct.
    for variable in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY"):
        monkeypatch.setenv(variable, "http://127.0.0.1:9")
    monkeypatch.setenv("NO_PROXY", "127.0.0.1,localhost")
    joined = KernelPorts(
        NoRecordFileRead(), NoRecordFileRead(), OneFolder(SHARED_FOLDER), FakeClock(), KEY
    )
    monkeypatch.setattr(
        start,
        "open_running_core",
        lambda folder, _outside, changes, _control, _version: Core.open(folder, joined, changes),
    )
    core_in, window = _pipe()
    port_in, port_out = _pipe()
    thread = threading.Thread(
        target=_serve, args=(module_files.folder, port_out, core_in), daemon=True
    )
    thread.start()
    try:
        with port_in:
            printed = port_in.readline()
        origin = f"http://127.0.0.1:{json.loads(printed)['port']}"
        yield LaunchedCore(origin, module_files.folder, seeds, thread, window)
    finally:
        # A start that fails before it prints its port still leaves a thread and a pipe to end.
        _stop(thread, window)


def _stop(thread: threading.Thread, window: TextIO) -> None:
    if not window.closed:
        window.close()
        thread.join(timeout=WAIT_SECONDS)
    assert not thread.is_alive()


def _pipe() -> tuple[TextIO, TextIO]:
    reading, writing = os.pipe()
    return os.fdopen(reading, encoding="utf-8"), os.fdopen(writing, "w", encoding="utf-8")


def _serve(folder: Path, port_out: TextIO, core_in: TextIO) -> None:
    # Closing the port's pipe ends the fixture's read even when the start fails before it.
    with port_out, core_in:
        start.serve(LaunchKey(THE_KEY), folder, port_out, core_in, NO_OUTSIDE)


def _arrange_store(files: ModuleFiles) -> Seeds:
    """Seed the members, a survey and three deployments at the known stations.

    The merged commands of the Field register write the survey, the cameras, the deployments and
    the stations with their generalised positions. Only a reaction to an answer or a model guess
    that names a sensitive species marks a station protected (D-949), so the fixture sets that
    column itself.
    """
    for role, person in MEMBERS.items():
        # The grant holds the columns that Synchronisation's handler writes, its validity
        # included, because the people view decides from them whether the role is in force.
        validity = Interval(GRANTED_FROM, None)
        grant = {
            "person": person,
            "role": role,
            "validity": validity,
            "state": RoleGrantState.GRANTED,
        }
        files.arrange(Module.SYNCHRONISATION, "role_grant", grant)
    with RegisterWorld.open(files.folder) as world:
        survey = world.survey("Disclosure scan 2026")
        cameras = [world.camera(f"CAM LA4-{number}") for number in range(len(STATIONS))]
        deployments = [
            world.place(_deployment_request(camera, survey, known))
            for camera, known in zip(cameras, STATIONS, strict=True)
        ]
        stations = [world.station_of(deployment) for deployment in deployments]
        with world.own.bound():
            StationRow.update(protected_since=to_column(PROTECTED_SINCE)).where(
                StationRow.id == str(stations[-1])
            ).execute()
    return {
        SurveyId: (str(survey),),
        StationId: tuple(str(station) for station in stations),
        DeploymentId: tuple(str(deployment) for deployment in deployments),
        CameraId: tuple(str(camera) for camera in cameras),
        OrganisationId: (str(ORGANISATION),),
    }


def _deployment_request(camera: CameraId, survey: SurveyId, known: KnownStation) -> NewDeployment:
    place = NewStation(code=known.code, location_name="Ridge trail", coordinates=known.exact)
    request = new_deployment(camera, frozenset({survey}), place=place)
    # The stations lie far apart, so the coordinator confirms the warning of UC-13 E4.
    confirmed = frozenset({DeploymentWarning.FAR_COORDINATES})
    return request.model_copy(update={"acknowledged_warnings": confirmed})


@dataclass(frozen=True, slots=True)
class Call:
    """One request of the scan.

    Attributes:
        path: The address.
        role: The role of the member who acts.
        body: The input, as JSON.
    """

    path: str
    role: Role
    body: dict[str, Any]


def _calls(document: Mapping[str, Any], seeds: Seeds) -> Iterator[Call]:
    """Give one call per address, member and combination of seeded identifiers."""
    operations: dict[str, Operation] = {item.path: item for item in catalog_operations()}
    definitions = document["components"]["schemas"]
    for path, methods in sorted(document["paths"].items()):
        schema = methods["post"]["requestBody"]["content"]["application/json"]["schema"]
        for role, person in MEMBERS.items():
            acting = {**seeds, PersonId: (str(person),)}
            for body in request_bodies(operations[path], schema, definitions, acting):
                yield Call(path, role, body)


def _leaks(source: str, text: str) -> list[str]:
    """Name each leak in one text: the launch key, or a position or coordinate too close."""
    found = [f"{source}: holds the launch key"] if THE_KEY in text else []
    found.extend(
        f"{source}: shows {exposure.found} at {exposure.distance_km:.3f} km of {exposure.station}"
        for exposure in exposed_positions(text, STATIONS)
    )
    found.extend(
        f"{source}: shows the {exposure.axis.value} {exposure.found}"
        f" at {exposure.gap_degrees:.6f} degrees of {exposure.station}"
        for exposure in exposed_coordinates(text, STATIONS)
    )
    return found


def _reply_text(reply: requests.Response) -> str:
    headers = "\n".join(f"{name}: {value}" for name, value in reply.headers.items())
    return f"{reply.status_code}\n{headers}\n{reply.content.decode('utf-8', errors='replace')}"


def _log_lines(caplog: pytest.LogCaptureFixture) -> list[str]:
    """Give every line that the run logged, from the core's start to its stop, with tracebacks."""
    records = [*caplog.get_records("setup"), *caplog.get_records("call")]
    return [caplog.handler.format(record) for record in records]


def _outcome(by_member: Mapping[Role, set[int]]) -> str:
    """Sum up one address over every member who called it, the best outcome first."""
    statuses = set[int]().union(*by_member.values())
    if any(200 <= status < 300 for status in statuses):
        return "answered with a result"
    if SERVER_FAULT in statuses:
        return "answered a seeded input with a server fault"
    if NOT_BUILT in statuses:
        return "answered 501, since its body or a part that it reads waits for its task"
    return "refused every member"


def _exact_positions_held(folder: Path) -> dict[str, tuple[Position, bool]]:
    """Read each station's exact position and protection from the Field register's file."""
    path = own_file_path(folder, Module.FIELD_REGISTER)
    with closing(open_file(path, read_only=True)) as reader:
        rows = reader.execute('SELECT code, position, protected_since FROM "station"').fetchall()
    return {
        code: (Position.model_validate_json(position), protected is not None)
        for code, position, protected in rows
    }


def _scan_replies(
    launched: LaunchedCore, document: Mapping[str, Any]
) -> tuple[Statuses, list[str]]:
    """Send every call of the scan, and give each member's statuses per address and the leaks."""
    statuses: Statuses = collections.defaultdict(lambda: collections.defaultdict(set))
    leaks: list[str] = []
    with requests.Session() as session:
        for call in _calls(document, launched.seeds):
            # A call without a reply means that the core stopped answering and leaves nothing
            # to search, so its ConnectionError fails the scan (QA-0).
            reply = session.post(
                f"{launched.origin}{call.path}",
                json=call.body,
                headers=SCAN_HEADERS,
                timeout=WAIT_SECONDS,
            )
            statuses[call.path][call.role].add(reply.status_code)
            leaks.extend(_leaks(f"{call.path} as {call.role.value}", _reply_text(reply)))
    return statuses, leaks


def test_no_reply_and_no_log_line_shows_the_key_or_an_exact_position(
    launched: LaunchedCore,
    caplog: pytest.LogCaptureFixture,
    record_property: Callable[[str, object], None],
) -> None:
    document = local_api_document()

    statuses, leaks = _scan_replies(launched, document)
    launched.stop()
    for number, line in enumerate(_log_lines(caplog), start=1):
        leaks.extend(_leaks(f"log line {number}", line))
    tally = collections.Counter(_outcome(seen) for seen in statuses.values())
    report = "; ".join(f"{count} {outcome}" for outcome, count in sorted(tally.items()))
    record_property("addresses", report)
    print(f"LA-4 scan of {len(statuses)} addresses: {report}")  # noqa: T201  # The run's report.

    assert not leaks
    assert sorted(statuses) == sorted(document["paths"])
    # The scan proves nothing over a store that lost its stations before or during the calls.
    with core_files_unlocked(launched.folder, keyring.get_keyring()):
        held = _exact_positions_held(launched.folder)
    assert held == {known.code: (known.exact, known is PROTECTED) for known in STATIONS}
    # Without this check the scan proves nothing for an operation that asks for a role: the
    # enforcement point reads the member's roles before every such operation, and a refusal or a
    # fault there holds no position to search (D-190, QA-0).
    admitted = {
        (path, role): bool(statuses[path][role] - NOT_ADMITTED)
        for path in OPENED_TO_EVERY_ROLE
        for role in MEMBERS
    }
    assert admitted == dict.fromkeys(admitted, True)


def _form(reply: requests.Response) -> tuple[int, frozenset[tuple[str, str]], bytes]:
    headers = frozenset(
        (name.lower(), value)
        for name, value in reply.headers.items()
        if name.lower() != _DATE_HEADER
    )
    return reply.status_code, headers, reply.content


def test_a_caller_without_the_key_gets_the_same_refusal_at_every_address(
    launched: LaunchedCore,
) -> None:
    addresses = [*sorted(local_api_document()["paths"]), *UNKNOWN_ADDRESSES]

    with requests.Session() as session:
        posted = [
            session.post(f"{launched.origin}{path}", json={}, timeout=WAIT_SECONDS)
            for path in addresses
        ]
        read = [
            session.get(f"{launched.origin}{path}", timeout=WAIT_SECONDS)
            for path in UNKNOWN_ADDRESSES
        ]
    forms = {_form(reply) for reply in (*posted, *read)}

    assert len(forms) == 1
    ((status, headers, body),) = forms
    assert (status, dict(headers)["www-authenticate"]) == (401, "Bearer")
    assert json.loads(body) == {"detail": "The request lacks the key of this launch."}


def test_the_core_serves_no_schema_and_no_documentation_address(launched: LaunchedCore) -> None:
    with requests.Session() as session:
        statuses = {
            path: session.get(
                f"{launched.origin}{path}", headers=HEADERS, timeout=WAIT_SECONDS
            ).status_code
            for path in SCHEMA_ADDRESSES
        }

    assert statuses == dict.fromkeys(SCHEMA_ADDRESSES, NOT_FOUND)
