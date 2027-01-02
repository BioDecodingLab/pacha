"""A composed core whose founder has founded, over a cloud store in memory.

The core runs in the test's process, behind the local API and on a thread of its own. The world's
fake clock moves the time (D-371), and the store loses its connection when a test says so. The core
reads the founder's key from a secure store that the test provides, as an installed PACHA does, so
the enforcement point also finds what the last exchange learned of the store (CE-4).
"""

import datetime as dt
import json
import threading
import uuid
from collections.abc import Callable, Iterator
from contextlib import closing, contextmanager
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Final

import keyring
import pytest
from fastapi.testclient import TestClient
from httpx2 import Response

from pacha.local_api.app import create_app
from pacha.local_api.changes import ChangeFeed
from pacha.local_api.core import Core, KernelPorts, SignedInParts
from pacha.local_api.core_thread import CoreThread
from pacha.local_api.key_in_force import NO_COMPUTER_KEY
from pacha.local_api.launch_key import LaunchKey
from pacha.local_api.store_asking import WaitLimits
from pacha.shared_kernel.dtos import PersonChanges, SharedFolder
from pacha.shared_kernel.enumerations import Role
from pacha.shared_kernel.files import Module, OwnFile, own_file_path
from pacha.shared_kernel.identifiers import ComputerKeyId, OrganisationId, PersonId
from pacha.shared_kernel.own_lock import open_file
from pacha.shared_kernel.records import make_record
from pacha.shared_kernel.services import OUTBOX_FILE, OneFolder, RecordOutbox
from pacha.synchronisation.adapters import ADAPTERS
from pacha.synchronisation.adapters.rclone import RcloneStorageProvider
from pacha.synchronisation.domain import SHARED_FOLDER, folder_name_of
from pacha.synchronisation.exchange_sources import FolderList, ThisComputersKey
from pacha.synchronisation.ports import StoredFile
from pacha.synchronisation.records import PERSON, PersonBody
from tests.support.core_founding import (
    found_on_network_drive,
    wait_for_exchanges,
    world_services,
)
from tests.support.exchange_world import Computer, HalfWritingStore, World, world_in
from tests.support.field_update_contract import change, text
from tests.support.people import grant_of, no_changes
from tests.support.running_cores import call_operation
from tests.support.synchronisation import InMemoryKeyring

_LAUNCH: Final = "a-key-made-by-the-window-at-launch-for-the-founder"
_HEADERS: Final = {"Authorization": f"Bearer {_LAUNCH}"}
_NAME: Final = "Invented Ridge Group"
_PLACE: Final = "Shared drive"
_SHARED: Final = SharedFolder(
    folder=f"{_PLACE}/{folder_name_of(_NAME)}/{SHARED_FOLDER}", shared_by="the founder"
)
MINUTE: Final = dt.timedelta(minutes=1)
"""The step of a test's clock, as the core's own clock ticks (D-583)."""
TO_THE_NEXT_SEND: Final = 15
"""The minutes after which a tick of the clock sends what waits (D-583)."""
_EXCHANGES: Final = 20
"""More exchanges than the stamps of a scene's record files take, two for each file."""


class ThreadNotingStore(HalfWritingStore):
    """A cloud store in memory that notes the thread of each listing, which every exchange makes.

    Attributes:
        threads: The name of each listing's thread, in order.
        listed: Set once a listing has come.
    """

    def __init__(self) -> None:
        """Start with no listing."""
        super().__init__()
        self.threads: list[str] = []
        self.listed = threading.Event()

    def list_files(self, folder: str) -> list[StoredFile]:
        """List a folder's files, and note the thread that asks.

        Args:
            folder: The folder.

        Returns:
            Its files.
        """
        self.threads.append(threading.current_thread().name)
        self.listed.set()
        return super().list_files(folder)


@dataclass(frozen=True)
class LoggedExchange:
    """One row of the exchange log.

    Attributes:
        trigger: What started the exchange.
        started: When it started, at the trusted time.
        files: How many files it sent.
    """

    trigger: str
    started: dt.datetime
    files: int


@dataclass(frozen=True, slots=True)
class FounderInProcess:
    """The founder at a core of the test's own process, a ``Caller`` of the journey's steps.

    Attributes:
        person: The founder, who is a coordinator.
        client: The test client of the core's local API, which takes each call in place of a port.
    """

    person: PersonId
    client: TestClient

    def call(self, operation: str, **arguments: object) -> object:
        """Call an operation of the catalog through the test client and read its result.

        Args:
            operation: The catalog's name of the operation.
            **arguments: Each parameter of the operation, as the service's own type.

        Returns:
            The operation's result as its declared type, or None for a command.

        Raises:
            Refused: When the local API answers with a status other than 200 and 204.
        """

        def post(path: str, body: object) -> Response:
            return self.client.post(path, json=body, headers=_HEADERS)

        return call_operation(operation, arguments, post)


@dataclass(frozen=True)
class FoundedCore:
    """A composed core whose founder has founded, with its world and its store.

    Attributes:
        core: The core on its thread.
        client: The test client of its local API.
        data: Its data folder.
        world: The test's clock, notaries and registry of keys.
        store: The cloud store.
        founder: The founder's identifier.
    """

    core: CoreThread
    client: TestClient
    data: Path
    world: World
    store: ThreadNotingStore
    founder: str

    def log(self) -> list[LoggedExchange]:
        """Read the exchange log now, also once the core has closed, the oldest exchange first.

        The row of an exchange that still runs counts no sent file yet. A test that needs the row
        of an act's own exchange therefore calls ``wait_for_exchanges`` first.
        """
        query = "SELECT trigger, started_at, sent_files FROM exchange_log ORDER BY rowid"
        rows = _rows(own_file_path(self.data, Module.SYNCHRONISATION), query)
        return [
            LoggedExchange(row[0], dt.datetime.fromisoformat(row[1]), int(row[2])) for row in rows
        ]

    def wait_for_exchanges(self, count: int) -> None:
        """Wait until the log holds so many exchanges and the last of them has ended."""
        wait_for_exchanges(self.client, _HEADERS, self.data, count)

    def rows(self, module: Module, query: str) -> list[tuple[str, ...]]:
        """Read rows of a module's file while no exchange runs, each value as text.

        An act that needs the store is answered in the middle of its exchange. The exchange then
        hands each module once more the records that still wait for their stamps, each in a
        transaction of its own (C52 of D-1079). A camera whose comment changed therefore stands
        for some milliseconds in the file as it was created. No call of the window sees that,
        since an exchange that has begun to run holds the core's thread until its end. The read
        waits there too, behind a query, which starts no exchange. An export reads the files on a
        thread of its own, but its call opens them on the core's thread, and SQLite goes on showing
        them to the export as they stood then, so it never meets the earlier state either (UC-11
        main.2).

        Args:
            module: The module.
            query: What to read from the module's file.

        Returns:
            The rows.
        """
        listed = self.call("/desktop_shell/list_background_tasks", member=self.founder)
        assert listed.status_code == 200, listed.text
        return _rows(own_file_path(self.data, module), query)

    def waiting(self) -> int:
        """Count the records that wait in the outbox now, also in the middle of an exchange.

        A test proves with the count that an act left the outbox before its answer.
        """
        return int(_rows(self.data / OUTBOX_FILE, "SELECT COUNT(*) FROM outbox_records")[0][0])

    def undecided(self) -> int:
        """Count now the records of the acts that the store has neither confirmed nor missed.

        A test also counts them on the core's own thread, where a query would wait for itself.
        """
        rows = _rows(self.data / OUTBOX_FILE, "SELECT COUNT(*) FROM outbox_store_acts")
        return int(rows[0][0])

    def call(self, address: str, **body: object) -> Response:
        """Call one operation by its address and give the whole response."""
        return self.client.post(address, json=body, headers=_HEADERS)

    def ask(self, operation: str, **arguments: object) -> Response:
        """Call an operation of the Field register for the founder, who is a coordinator."""
        return self.call(f"/field_register/{operation}", coordinator=self.founder, **arguments)

    def rename(self, name: str) -> tuple[int, object]:
        """Give the founder another display name, and tell the answer's status and body.

        The act is no urgent act of the table, yet it needs the cloud store (CE-4).
        """
        response = self.call(
            "/synchronisation/change_display_name", person=self.founder, display_name=name
        )
        return response.status_code, response.json() if response.content else None

    def name(self) -> str:
        """Read the founder's display name."""
        return self.rows(Module.SYNCHRONISATION, "SELECT display_name FROM person")[0][0]

    def caller(self) -> FounderInProcess:
        """Give the founder as a caller who walks the steps of the main journey on this core."""
        return FounderInProcess(PersonId(uuid.UUID(self.founder)), self.client)

    def second_computer(self) -> Computer:
        """Give the founder a second computer, whose record files reach the same shared folder.

        Its key joins the world's registry, so what the founder signs there counts on this core.
        """
        organisation = self.rows(Module.SYNCHRONISATION, "SELECT organisation FROM person")[0][0]
        return self.world.computer(
            "laptop",
            author=PersonId(uuid.UUID(self.founder)),
            organisation=OrganisationId(uuid.UUID(organisation)),
            plan=FolderList((_SHARED,)),
        )

    def leave_waiting(self) -> None:
        """Leave one record in the outbox for the next send.

        Only an answer, a flag or a message waits for the next send, and this world has no batch
        to answer. One record of the founder stands for them, since the outbox marks no record
        of an act that waits (CE-4, D-583).
        """
        person, organisation = self.rows(
            Module.SYNCHRONISATION, "SELECT id, organisation FROM person"
        )[0]
        body = PersonBody.model_validate_json(
            json.dumps({"person": person, "organisation": organisation, "display_name": _NAME})
        )
        ((key,),) = self.rows(Module.SYNCHRONISATION, "SELECT computer_key FROM computer_key")
        record = make_record(
            self.world.clock,
            record_type=PERSON,
            version=1,
            author=PersonId(uuid.UUID(person)),
            key=ComputerKeyId(key),
            body=body.model_dump(mode="json", exclude_none=True),
        )
        with RecordOutbox(self.data / OUTBOX_FILE, OneFolder(_SHARED)) as outbox:
            outbox.append(record)

    def record_person(self) -> None:
        """Record an annotator, whose role is an urgent act (UC-10 V1)."""
        person = {
            "full_name": "Invented Annotator",
            "contact": "annotator@example.org",
            "roles": ["annotator"],
            "specialty": [],
        }
        response = self.call(
            "/synchronisation/create_person", coordinator=self.founder, person=person
        )
        assert response.status_code == 204, response.text

    def annotator(self) -> str:
        """Find the person of ``record_person``, the only one beside the founder."""
        people = self.rows(Module.SYNCHRONISATION, "SELECT id FROM person")
        (person,) = {identifier for (identifier,) in people} - {self.founder}
        return person

    def tick_at(self, minutes: int) -> bool:
        """Move the clock to so many minutes after the founding's exchange, and tick there."""
        self.world.clock.advance(self.start + minutes * MINUTE - self.world.clock.current)
        return self.core.tick()

    def let_every_record_arrive(self) -> None:
        """Run exchanges until no record file waits for its stamps, which a later file carries."""
        waiting = "SELECT path FROM received_file WHERE state = 'waiting for stamps'"
        for _ in range(_EXCHANGES):
            # The world moves the notaries with the clock. The clock alone would stamp no file.
            self.world.advance(TO_THE_NEXT_SEND)
            self.core.tick()
            if not _rows(own_file_path(self.data, Module.SYNCHRONISATION), waiting):
                return
        message = f"a record file still waits for its stamps after {_EXCHANGES} exchanges"
        raise AssertionError(message)

    @property
    def start(self) -> dt.datetime:
        """When the founding's exchange started."""
        return self.log()[0].started


def _rows(path: Path, query: str) -> list[tuple[str, ...]]:
    with closing(open_file(path, read_only=True)) as connection:
        return [tuple(str(value) for value in row) for row in connection.execute(query)]


type Change = Callable[[FoundedCore, str], Response]
"""The founder's change of one object on a core, which gives it a text and returns the answer."""


def camera_change(founded: FoundedCore) -> Change:
    """Create a camera, and give the change of its comment.

    Args:
        founded: The core that creates the camera.

    Returns:
        The change.
    """
    camera = {
        "identifier": "CAM 212",
        "camera_make": None,
        "camera_model": None,
        "owner": None,
        "serial_number": None,
        "comment": None,
    }
    created = founded.ask("create_camera", details=camera)
    assert created.status_code == 204, created.text
    held = founded.ask("get_camera_holding_identifier", identifier="CAM 212").json()["camera"]
    return lambda core, comment: core.ask(
        "update_camera", camera=held, details={**camera, "comment": comment}
    )


def role_change(founded: FoundedCore) -> Change:
    """Record a person, and give the grant of a second role to her, which carries no text.

    Args:
        founded: The core that records the person.

    Returns:
        The change.
    """
    founded.record_person()
    person = founded.annotator()
    grant = grant_of(Role.ML_PRACTITIONER)
    changes = PersonChanges.model_validate({**no_changes(), "roles_to_grant": (grant,)})
    return lambda core, _: core.call(
        "/synchronisation/update_person",
        coordinator=core.founder,
        person=person,
        changes=changes.model_dump(mode="json"),
    )


def field_change(founded: FoundedCore) -> Change:
    """Find the fixed field «Sexo», and give the change of its description.

    Args:
        founded: The core that lists the fields.

    Returns:
        The change.
    """
    listed = founded.call("/annotation/list_observation_fields", member=founded.founder).json()
    (sex,) = [each["field"] for each in listed if each["name"] == "Sexo"]
    return lambda core, description: core.call(
        "/annotation/update_observation_field",
        member=core.founder,
        field=sex,
        changes=change(texts=(text("description", description),)).model_dump(mode="json"),
    )


@contextmanager
def founding_world(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, store: ThreadNotingStore | None = None
) -> Iterator[tuple[World, ThreadNotingStore]]:
    """Give a world and a store for cores that share one secure store of the test's own.

    The node's keyring refuses every key, and every part of an installed core reads the one secure
    store of its computer.

    Args:
        tmp_path: The test's folder.
        monkeypatch: Puts the secure store in the keyring's place.
        store: The world's cloud store; None makes one.

    Yields:
        The world and its cloud store.
    """
    secure_store = InMemoryKeyring()
    monkeypatch.setattr(keyring, "get_keyring", lambda: secure_store)
    cloud = ThreadNotingStore() if store is None else store
    with world_in(tmp_path / "world", cloud) as world:
        yield world, cloud


@contextmanager
def core_over(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # Each test sets the one part of the core that it is about.
    world: World,
    store: ThreadNotingStore,
    data: Path,
    ticks: dt.timedelta | None = None,
    feed: ChangeFeed | None = None,
    *,
    limits: WaitLimits | None = None,
) -> Iterator[tuple[CoreThread, TestClient]]:
    """Run a core on a data folder, with the world's store, notaries and clock.

    Args:
        world: The world.
        store: Its cloud store.
        data: The data folder.
        ticks: How often the core's own clock ticks; None lets the test tick.
        feed: The feed that names what changed to each window; None makes one.
        limits: How long an exchange waits for the store; PACHA's own limits when None.

    Yields:
        The core on its thread, and the test client of its local API.
    """

    def parts_of(own: OwnFile) -> SignedInParts:
        services = world_services(world, store, _SHARED)
        secrets = ADAPTERS.secret_store()
        storage = RcloneStorageProvider(services.cloud, (), drives=ADAPTERS.network_drives())
        ports = KernelPorts(None, None, OneFolder(_SHARED), world.clock, NO_COMPUTER_KEY)
        return SignedInParts(ports, services, ThisComputersKey(own, secrets), storage, secrets)

    changes = ChangeFeed() if feed is None else feed
    with (
        CoreThread(lambda: Core.compose(data, changes, parts_of), ticks, limits) as core,
        TestClient(create_app(LaunchKey(_LAUNCH), core, changes)) as client,
    ):
        yield core, client


@contextmanager
def founded_core(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    ticks: dt.timedelta | None = None,
    store: ThreadNotingStore | None = None,
) -> Iterator[FoundedCore]:
    """Run a core on a fresh data folder and found the organisation on it.

    Args:
        tmp_path: The test's folder.
        monkeypatch: Puts the test's secure store in the keyring's place.
        ticks: How often the core's own clock ticks; None lets the test tick.
        store: The cloud store; None makes one.

    Yields:
        The founded core.
    """
    data = tmp_path / "pacha"
    with (
        founding_world(tmp_path, monkeypatch, store) as (world, cloud),
        core_over(world, cloud, data, ticks) as (core, client),
    ):
        yield FoundedCore(core, client, data, world, cloud, found_in(client, data))


@contextmanager
def reopened_core(founded: FoundedCore, limits: WaitLimits) -> Iterator[FoundedCore]:
    """Open a core that closed once more on its folder, with waits of the test's own.

    The founding itself needs PACHA's own limits, since a store that answers under a limit of some
    milliseconds may still come late on a busy machine.

    Args:
        founded: The founded core, which has closed.
        limits: How long an exchange waits for the store.

    Yields:
        The core, opened again.
    """
    with core_over(founded.world, founded.store, founded.data, limits=limits) as (core, client):
        yield replace(founded, core=core, client=client)


def found_in(client: TestClient, data: Path) -> str:
    """Found the organisation through a core's local API.

    Args:
        client: The test client of the core.
        data: The core's data folder.

    Returns:
        The founder's identifier.
    """
    found_on_network_drive(client, _HEADERS, _NAME, _PLACE, data)
    return _rows(own_file_path(data, Module.SYNCHRONISATION), "SELECT id FROM person")[0][0]
