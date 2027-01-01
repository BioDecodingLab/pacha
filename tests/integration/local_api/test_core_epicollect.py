"""Service tests of the Epicollect5 connection through the composed core and the local API.

A coordinator connects the organisation's project, saves the form's mapping and asks for the
preview of an import, which also reads Media's file for the stretches whose times cannot be
rebuilt (UC-13 V8, V9, E14.1). The core gives the Field register its real adapters: the
Epicollect adapter reads an invented project from a local server, the secure store runs on an
in-memory keyring or on keyring's fail backend, and the coordinators' folder lies in a fake cloud
store. No reply, no log line
and no file of the data folder holds the client secret or a token (QA-0).
"""

import dataclasses
import datetime as dt
import logging
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from typing import Final
from uuid import UUID, uuid4

import keyring
import pytest
from fastapi.testclient import TestClient
from httpx2 import Response

from pacha.field_register.adapters import ADAPTERS
from pacha.field_register.client_apps import CLIENT_APP_FILE, ClientApp, KeyringClientApp
from pacha.local_api import core, field_register_parts
from pacha.local_api.app import create_app
from pacha.local_api.changes import ChangeFeed
from pacha.local_api.core import Core, CoreThread, KernelPorts
from pacha.local_api.launch_key import LaunchKey
from pacha.local_api.no_record_file_read import NoRecordFileRead
from pacha.shared_kernel.dtos import ImportRequest, Period, SharedFolder
from pacha.shared_kernel.enumerations import VisitAction
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import PersonId
from pacha.shared_kernel.services import OneFolder
from pacha.shared_kernel.values import Interval
from pacha.synchronisation.exchange_sources import FolderList
from tests.support.annotation import KEY, SHARED_FOLDER
from tests.support.clock import START, FakeClock
from tests.support.epicollect_server import (
    CLIENT_ID,
    CLIENT_SECRET,
    MAPPING,
    PROJECT,
    TOKEN_PREFIX,
    RunningServer,
    epicollect_server,
    raw_entry,
)
from tests.support.field_register import entry, typed_time
from tests.support.module_files import ModuleFiles
from tests.support.plain_copies import contents_in_the_clear
from tests.support.synchronisation import (
    FakeCloudStore,
    InMemoryKeyring,
    keyring_without_a_backend,
)

THE_KEY: Final = "a-key-made-by-the-window-at-launch-for-epicollect"
HEADERS: Final = {"Authorization": f"Bearer {THE_KEY}"}
ORGANISATION: Final = "0190f2a4-7c3e-7d1a-9b2c-3d4e5f60f0a0"
COORDINATOR: Final = PersonId(UUID("0190f2a4-7c3e-7d1a-9b2c-3d4e5f60f0a1"))
# The exchange's folders, from which the coordinators' folder follows (D-779).
FOLDERS: Final = FolderList(
    (SharedFolder(folder="Drive/Invented Camera Group/shared", shared_by="the founder"),)
)
# A second invented client app, which the project does not accept.
OTHER_ID: Final = "4013"
OTHER_SECRET: Final = "Wm4-another-invented-secret"  # noqa: S105  # An invented test secret.
SEASON: Final = [
    entry(1, VisitAction.PLACEMENT, typed_time(2026, 1, 2, 10, 0)),
    entry(2, VisitAction.RETRIEVAL, typed_time(2026, 1, 16, 9, 45)),
]


@dataclass
class Connected:
    """The local API of a composed core over an invented project, with every reply it gave.

    Attributes:
        client: The local API's test client.
        server: The local server of the invented project.
        cloud: The fake cloud store, which holds the coordinators' folder.
        files: The data folder's module files.
        replies: Every reply that a test's calls received.
    """

    client: TestClient
    server: RunningServer
    cloud: FakeCloudStore
    files: ModuleFiles
    replies: list[Response]

    def call(self, address: str, **body: object) -> Response:
        """Send one call as the coordinator, and keep its reply."""
        reply = self.client.post(
            f"/field_register/{address}",
            json={"coordinator": str(COORDINATOR), **body},
            headers=HEADERS,
        )
        self.replies.append(reply)
        return reply


@pytest.fixture
def secure_store() -> Callable[[], KeyringClientApp]:
    """Make the register's secure store over keyring's default, which each test sets in memory."""
    return KeyringClientApp


@pytest.fixture
def connected(
    module_files: ModuleFiles,
    monkeypatch: pytest.MonkeyPatch,
    secure_store: Callable[[], KeyringClientApp],
) -> Iterator[Connected]:
    # The core reads this computer's secure store, which no test may touch (C12 of D-1066).
    monkeypatch.setattr(keyring, "get_keyring", InMemoryKeyring)
    module_files.arrange_coordinator(ORGANISATION, COORDINATOR, START)
    cloud = FakeCloudStore()
    exchange = dataclasses.replace(core.NO_STORE_SIGNED_IN, cloud=cloud, folders=FOLDERS)
    history = NoRecordFileRead()
    ports = KernelPorts(history, history, OneFolder(SHARED_FOLDER), FakeClock(START), KEY)
    feed = ChangeFeed()
    folder = module_files.folder
    with epicollect_server() as server:
        server.project.entries = [raw_entry(e) for e in SEASON]
        # The core reaches the local server in place of Epicollect5's own address.
        local = dataclasses.replace(ADAPTERS, address=server.address, secret_store=secure_store)
        monkeypatch.setattr(field_register_parts, "REGISTER_ADAPTERS", local)
        with (
            CoreThread(lambda: Core.open(folder, ports, feed, exchange)) as running,
            TestClient(create_app(LaunchKey(THE_KEY), running, feed)) as client,
        ):
            yield Connected(client, server, cloud, module_files, [])


def _connect_and_map(connected: Connected) -> None:
    connect = connected.call(
        "connect_epicollect_project",
        project_name=PROJECT,
        client_id=CLIENT_ID,
        client_secret=CLIENT_SECRET,
    )
    matches = [{"question": key, "meaning": meaning} for key, meaning in MAPPING]
    mapping = connected.call("save_form_mapping", matches=matches)
    # A command that returns nothing answers 204 No Content.
    assert (connect.status_code, mapping.status_code) == (204, 204)


REQUEST: Final = ImportRequest(
    register_file=None,
    period=Period(start=dt.date(2026, 1, 1), end=dt.date(2026, 1, 31)),
    utc_offset=dt.timedelta(hours=-5),
    surveys=frozenset(),
)


def _preview(connected: Connected) -> Response:
    return connected.call("get_import_preview", request=REQUEST.model_dump(mode="json"))


def _refuse_every_app(connected: Connected) -> None:
    """Make the project refuse every client app and every token it gave (UC-13 E9)."""
    connected.server.project.apps.clear()
    connected.server.project.tokens.clear()


def test_a_connected_project_previews_its_entries_as_one_deployment(connected: Connected) -> None:
    _connect_and_map(connected)

    preview = _preview(connected)

    assert preview.status_code == 200
    (deployment,) = preview.json()["deployments"]
    assert len(deployment["visits"]) == len(SEASON)


def test_the_connection_keeps_the_client_app_in_the_coordinators_folder(
    connected: Connected,
) -> None:
    _connect_and_map(connected)

    kept = connected.cloud.files[f"Drive/Invented Camera Group/coordinators/{CLIENT_APP_FILE}"]

    assert ClientApp.from_bytes(kept) == ClientApp(CLIENT_ID, CLIENT_SECRET)


def test_the_connection_shows_when_the_project_was_last_read(connected: Connected) -> None:
    _connect_and_map(connected)
    _preview(connected)

    state = connected.call("get_epicollect_connection")

    assert (state.status_code, state.json()["project_name"], state.json()["failure"]) == (
        200,
        PROJECT,
        None,
    )
    assert state.json()["last_read_at"] is not None


def test_no_reply_no_log_line_and_no_file_holds_the_secret_or_a_token(
    connected: Connected, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    _connect_and_map(connected)
    _preview(connected)
    connected.call("get_epicollect_connection")
    connected.call("list_form_questions")

    texts = [reply.text for reply in connected.replies] + [caplog.text]
    kept = contents_in_the_clear(connected.files.folder).values()

    assert [t for t in texts if CLIENT_SECRET in t or TOKEN_PREFIX in t] == []
    assert [b for b in kept if CLIENT_SECRET.encode() in b or TOKEN_PREFIX.encode() in b] == []
    assert {reply.status_code for reply in connected.replies} == {200, 204}


def test_a_client_app_that_epicollect_refuses_answers_503_and_connects_nothing(
    connected: Connected,
) -> None:
    _refuse_every_app(connected)

    connect = connected.call(
        "connect_epicollect_project",
        project_name=PROJECT,
        client_id=CLIENT_ID,
        client_secret=CLIENT_SECRET,
    )

    # B1 of connect_epicollect_project: Epicollect5's refusal is a failure of an outside
    # service, which the local API answers as a call that cannot run for now.
    assert (connect.status_code, connect.json()) == (503, {"exception": "EpicollectUnavailable"})
    assert connected.call("get_epicollect_connection").json()["project_name"] is None


def _without_a_keyring() -> KeyringClientApp:
    return KeyringClientApp(keyring_without_a_backend())


@pytest.mark.parametrize("secure_store", [_without_a_keyring], ids=["keyring without a backend"])
def test_a_computer_whose_keyring_has_no_backend_answers_503_and_connects_nothing(
    connected: Connected,
) -> None:
    connect = connected.call(
        "connect_epicollect_project",
        project_name=PROJECT,
        client_id=CLIENT_ID,
        client_secret=CLIENT_SECRET,
    )

    # The status table of docs/architecture.md answers a refusing secure store as a call that
    # cannot run for now, as for the computer keys; no secret is kept, so nothing connects (D-677).
    assert (connect.status_code, connect.json()) == (503, {"exception": "SecureStoreUnavailable"})
    assert connected.call("get_epicollect_connection").json()["project_name"] is None


def test_a_refused_read_answers_503_and_the_connection_shows_the_refusal(
    connected: Connected,
) -> None:
    _connect_and_map(connected)
    _refuse_every_app(connected)

    preview = _preview(connected)
    state = connected.call("get_epicollect_connection")

    assert (preview.status_code, preview.json()) == (503, {"exception": "EpicollectUnavailable"})
    assert (state.json()["failure"], state.json()["last_read_at"]) == ("AccessRefused", None)


def test_a_new_client_app_that_epicollect_refuses_answers_503_and_keeps_the_old_one(
    connected: Connected,
) -> None:
    _connect_and_map(connected)

    replace = connected.call(
        "replace_epicollect_client_app", client_id=OTHER_ID, client_secret=OTHER_SECRET
    )

    assert (replace.status_code, replace.json()) == (503, {"exception": "EpicollectUnavailable"})
    kept = connected.cloud.files[f"Drive/Invented Camera Group/coordinators/{CLIENT_APP_FILE}"]
    assert ClientApp.from_bytes(kept) == ClientApp(CLIENT_ID, CLIENT_SECRET)


def test_a_confirmed_import_records_its_deployment_through_the_core(
    connected: Connected,
) -> None:
    _connect_and_map(connected)
    (deployment,) = _preview(connected).json()["deployments"]
    confirmation = {
        "request": REQUEST.model_dump(mode="json"),
        "grouping_corrections": [],
        "confirmed_deployments": [deployment["built_deployment"]],
        "doubt_resolutions": [],
    }

    confirm = connected.call("confirm_import", confirmation=confirmation)

    # The register holds the deployment's entries now, so a new preview offers it no more
    # (UC-13 V6.1), and the coordinators' folder gains no file beside the client app (FREPI-6).
    assert confirm.status_code == 204
    assert _preview(connected).json()["deployments"] == []
    assert list(connected.cloud.files) == [
        f"Drive/Invented Camera Group/coordinators/{CLIENT_APP_FILE}"
    ]


def test_the_preview_marks_the_stretch_whose_times_media_could_not_rebuild(
    connected: Connected,
) -> None:
    # A first import records the placement and the revision of 20 January, which took out the
    # card. The camera's clock had failed after a last confirmed photo of 10 January. The import
    # of February reads the retrieval, which continues the deployment.
    revision = entry(3, VisitAction.REVISION, typed_time(2026, 1, 20, 9, 45))
    retrieval = entry(4, VisitAction.RETRIEVAL, typed_time(2026, 2, 10, 9, 45))
    connected.server.project.entries = [raw_entry(e) for e in (SEASON[0], revision, retrieval)]
    _connect_and_map(connected)
    early = REQUEST.model_copy(
        update={"period": Period(start=dt.date(2026, 1, 1), end=dt.date(2026, 1, 25))}
    )
    late = REQUEST.model_copy(
        update={"period": Period(start=dt.date(2026, 2, 1), end=dt.date(2026, 2, 28))}
    )
    (first,) = connected.call("get_import_preview", request=early.model_dump(mode="json")).json()[
        "deployments"
    ]
    confirmed = connected.call(
        "confirm_import",
        confirmation={
            "request": early.model_dump(mode="json"),
            "grouping_corrections": [],
            "confirmed_deployments": [first["built_deployment"]],
            "doubt_resolutions": [],
        },
    )
    assert confirmed.status_code == 204
    register = connected.files.owner_file(Module.FIELD_REGISTER)
    # The latest visit of the register is the revision, which took out the card.
    ((deployment, taking_out),) = register.rows(
        'SELECT "deployment", "id" FROM "visit" ORDER BY "moment" DESC LIMIT 1'
    )
    card = str(uuid4())
    connected.files.arrange(
        Module.MEDIA,
        "card",
        {"id": card, "period": Interval(START, None), "taken_out_at": taking_out},
    )
    last_confirmed = dt.datetime(2026, 1, 10, 17, 0, tzinfo=dt.UTC)
    fallen = dt.datetime(2019, 1, 1, tzinfo=dt.UTC)
    connected.files.arrange(
        Module.MEDIA,
        "card_medium",
        *(
            {
                "card": card,
                "deployment": deployment,
                "store_path": f"ST41_R1/IMG_{number}.JPG",
                "file_name": f"IMG_{number}.JPG",
                "camera_timestamp": time,
                "timestamp": time,
                "time_confirmed": time != fallen,
                "time_unrecoverable": time == fallen,
            }
            for number, time in ((1, last_confirmed), (2, fallen))
        ),
    )

    preview = connected.call("get_import_preview", request=late.model_dump(mode="json"))

    (continued,) = preview.json()["deployments"]
    assert continued["built_deployment"] == deployment
    assert [(d["kind"], d["reason"]) for d in continued["doubts"]] == [
        (
            "UnrecoverableTimes",
            (
                "No se pudieron reconstruir las horas entre el 10 ene 2026 y el 20 ene 2026: "
                "10 noches."
            ),
        )
    ]
