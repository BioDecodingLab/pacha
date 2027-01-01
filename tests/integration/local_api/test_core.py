"""Service tests of the composed core: the real module files, the roles view and the refusal log.

The core opens each module's own file in the test's data folder (D-1057), and the enforcement
point reads the actor's roles from Synchronisation's file through its read-only view (D-190).
An act outside the actor's roles is refused at that point and recorded with actor, action and
time (QA-5, threat LA-3); an act inside her roles reaches its module.
"""

import logging
import time
from collections.abc import Iterable, Iterator
from contextlib import closing
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final
from uuid import UUID

import keyring
import pytest
from fastapi.testclient import TestClient

from pacha.annotation.domain import PartitionLock
from pacha.desktop_shell.changes import ShellList
from pacha.desktop_shell.tables import open_own_file as open_desktop_shell_file
from pacha.desktop_shell.work import ShellWork
from pacha.local_api.app import create_app
from pacha.local_api.changes import ChangeFeed
from pacha.local_api.core import (
    BEFORE_SYNCHRONISATION,
    WIRING,
    Core,
    CoreThread,
    KernelPorts,
)
from pacha.local_api.desktop_shell_parts import ViewReadings
from pacha.local_api.launch_key import LaunchKey
from pacha.local_api.no_record_file_read import NoRecordFileRead
from pacha.local_api.no_trusted_time import NoTrustedTime
from pacha.shared_kernel.bus import (
    Arrival,
    ArrivedRecords,
    Subscriber,
    WaitingRecord,
    WaitingRecords,
)
from pacha.shared_kernel.enumerations import Role, RoleGrantState, TaskKind
from pacha.shared_kernel.files import Module, own_file_path
from pacha.shared_kernel.identifiers import (
    ModelId,
    OrganisationId,
    PartitionLockId,
    PersonId,
    StationId,
)
from pacha.shared_kernel.own_lock import open_file
from pacha.shared_kernel.services import OUTBOX_FILE, OneFolder, RecordOutbox
from pacha.shared_kernel.values import ArrivalKey
from pacha.shared_kernel.views import PeopleView
from tests.support.annotation import KEY, SHARED_FOLDER, fresh_id, station_scope
from tests.support.clock import START, FakeClock
from tests.support.local_api import NEW_PERSON
from tests.support.models import ModelsWorld
from tests.support.module_files import ModuleFiles
from tests.support.role_grants import grant_row
from tests.support.synchronisation import InMemoryKeyring

THE_KEY: Final = "a-key-made-by-the-window-at-launch-0123456789"
HEADERS: Final = {"Authorization": f"Bearer {THE_KEY}"}
# Two invented people of an invented organisation.
ANNOTATOR: Final = PersonId(UUID("0190f2a4-7c3e-7d1a-9b2c-3d4e5f607182"))
COORDINATOR: Final = PersonId(UUID("0190f2a4-7c3e-7d1a-9b2c-3d4e5f607183"))
# create_person asks for the coordinator role in force (UC-36, main flow, step 1).
ACT_OF_COORDINATORS: Final = "/synchronisation/create_person"


@dataclass
class CountedHistory:
    """An empty history that keeps each read of the subscribers, to show who caught up."""

    read_after: list[ArrivalKey | None] = field(default_factory=list)
    read_waiting: int = 0

    def after(self, checkpoint: ArrivalKey | None) -> Iterable[Arrival]:
        """Keep the checkpoint and give no record."""
        self.read_after.append(checkpoint)
        return ()

    def count_through(self, checkpoint: ArrivalKey) -> int:
        """Count no record before any checkpoint."""
        del checkpoint  # The empty history counts nothing.
        return 0

    def waiting(self) -> Iterable[WaitingRecord]:
        """Count the read and give no record."""
        self.read_waiting += 1
        return ()

    def completes_history(self) -> bool:
        """Tell that no record is missing from an empty history."""
        return True


def _grant(files: ModuleFiles, person: PersonId, role: Role, state: RoleGrantState) -> None:
    files.arrange(Module.SYNCHRONISATION, "role_grant", grant_row(person, role, state))


@pytest.fixture
def client(module_files: ModuleFiles, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    # The core reads this computer's secure store, which no test may touch, and whose answer
    # differs between computers; each test gets an empty one of its own (C12 of D-1066).
    monkeypatch.setattr(keyring, "get_keyring", InMemoryKeyring)
    _grant(module_files, ANNOTATOR, Role.ANNOTATOR, RoleGrantState.GRANTED)
    _grant(module_files, COORDINATOR, Role.COORDINATOR, RoleGrantState.GRANTED)
    feed = ChangeFeed()
    folder = module_files.folder
    with (
        CoreThread(lambda: Core.open(folder, BEFORE_SYNCHRONISATION, feed)) as core,
        TestClient(create_app(LaunchKey(THE_KEY), core, feed)) as test_client,
    ):
        yield test_client


def _create_person_as(actor: PersonId) -> dict[str, object]:
    return {"coordinator": str(actor), "person": NEW_PERSON}


def test_the_core_opens_every_module_file_and_the_outbox(data_folder: Path) -> None:
    with CoreThread(lambda: Core.open(data_folder, BEFORE_SYNCHRONISATION, ChangeFeed())):
        files = {path.name for path in data_folder.iterdir()}

    assert {own_file_path(data_folder, module).name for module in WIRING} <= files
    assert OUTBOX_FILE in files
    assert len(WIRING) == len(Module)


def test_the_start_subscribes_every_module_and_catches_each_up(data_folder: Path) -> None:
    history = CountedHistory()
    ports = KernelPorts(history, history, NoRecordFileRead(), NoTrustedTime(), KEY)

    with CoreThread(lambda: Core.open(data_folder, ports, ChangeFeed())):
        caught_up = (list(history.read_after), history.read_waiting)

    # A new file has no checkpoint, so each subscriber reads the history from its start.
    assert caught_up == ([None] * len(WIRING), len(WIRING))


def test_the_start_catches_up_synchronisation_before_annotation(
    data_folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The bus brings one subscriber up to the last arrived record before the next. Annotation
    # judges the waiver with the grant rows that Synchronisation and membership's subscriber
    # writes, so that subscriber must come first for every computer to judge alike (D-947).
    caught_up: list[Module] = []
    catch_up = Subscriber.catch_up

    def noted(subscriber: Subscriber, arrived: ArrivedRecords, waiting: WaitingRecords) -> None:
        caught_up.append(subscriber.module)
        catch_up(subscriber, arrived, waiting)

    monkeypatch.setattr(Subscriber, "catch_up", noted)

    with CoreThread(lambda: Core.open(data_folder, BEFORE_SYNCHRONISATION, ChangeFeed())):
        order = list(caught_up)

    assert order.index(Module.SYNCHRONISATION) < order.index(Module.ANNOTATION)


def test_an_act_that_dates_a_change_waits_for_the_trusted_time(client: TestClient) -> None:
    # A core that reaches no storage composes a clock that refuses, so the act waits (D-371).
    response = client.post(
        "/desktop_shell/recover_background_work", json={"member": str(ANNOTATOR)}, headers=HEADERS
    )

    assert response.status_code == 503
    assert response.json() == {"exception": "TrustedTimeUnknown"}


def test_a_founding_waits_for_the_trusted_time_before_it_reaches_any_store(
    client: TestClient,
) -> None:
    details = {
        "organisation_name": "Invented Camera Group",
        "full_name": "Invented Founder",
        "display_name": "Founder",
        "contact": "founder@example.org",
    }
    founder = {"storage": "NetworkDrive", "client": None, "account": None, "login": None}

    # Synchronisation dates the new organisation before it writes anything (D-371).
    response = client.post(
        "/synchronisation/found_organisation",
        json={"founder": founder, "place": "Shared drive", "details": details},
        headers=HEADERS,
    )

    assert response.status_code == 503
    assert response.json() == {"exception": "TrustedTimeUnknown"}


def test_a_founding_dates_the_organisation_by_the_kernel_s_clock_then_meets_no_store(
    data_folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # A founding that fails forgets its new key, so the secure store must be a test's own.
    monkeypatch.setattr(keyring, "get_keyring", InMemoryKeyring)
    history = NoRecordFileRead()
    ports = KernelPorts(history, history, history, FakeClock(), KEY)
    feed = ChangeFeed()
    details = {
        "organisation_name": "Invented Camera Group",
        "full_name": "Invented Founder",
        "display_name": "Founder",
        "contact": "founder@example.org",
    }
    founder = {"storage": "NetworkDrive", "client": None, "account": None, "login": None}

    with (
        CoreThread(lambda: Core.open(data_folder, ports, feed)) as core,
        TestClient(create_app(LaunchKey(THE_KEY), core, feed)) as test_client,
    ):
        response = test_client.post(
            "/synchronisation/found_organisation",
            json={"founder": founder, "place": "Shared drive", "details": details},
            headers=HEADERS,
        )

    # The kernel's clock dates the organisation, so the founding goes on to the store, which no
    # sign-in reaches yet; the empty clock would have answered TrustedTimeUnknown (D-371, D-263).
    assert response.status_code == 503
    assert response.json() == {"exception": "CloudStoreUnavailable"}


def test_an_annotation_act_hands_its_record_to_the_core_s_outbox_and_annotation(
    module_files: ModuleFiles,
) -> None:
    _grant(module_files, COORDINATOR, Role.COORDINATOR, RoleGrantState.GRANTED)
    held = PartitionLock(
        PartitionLockId(fresh_id()),
        COORDINATOR,
        station_scope(StationId(fresh_id())),
        frozenset(),
        START,
    )
    row = {"id": str(held.id), "holder": str(COORDINATOR), "scope": held.column()}
    module_files.arrange(Module.ANNOTATION, "partition_lock", row)
    history = NoRecordFileRead()
    folders = OneFolder(SHARED_FOLDER)
    ports = KernelPorts(history, history, folders, FakeClock(), KEY)
    feed = ChangeFeed()

    with (
        CoreThread(lambda: Core.open(module_files.folder, ports, feed)) as core,
        TestClient(create_app(LaunchKey(THE_KEY), core, feed)) as test_client,
    ):
        response = test_client.post(
            "/annotation/abandon_partition",
            json={"coordinator": str(COORDINATOR), "lock": str(held.id)},
            headers=HEADERS,
        )

    with RecordOutbox(module_files.folder / OUTBOX_FILE, folders) as outbox:
        waiting = [(record.type, record.key) for record in outbox.records_for(SHARED_FOLDER)]
    with closing(open_file(module_files.path(Module.ANNOTATION))) as annotation:
        removed = annotation.execute("SELECT removed FROM removal_record").fetchall()
    # The author's own computer shows the act at once: her lock ends in Annotation's file.
    assert response.status_code == 204, response.text
    assert waiting == [("RemovalRecord", KEY)]
    assert removed == [(str(held.id),)]


def test_a_media_act_hands_its_record_to_the_core_s_outbox_and_media(
    module_files: ModuleFiles,
) -> None:
    _grant(module_files, COORDINATOR, Role.COORDINATOR, RoleGrantState.GRANTED)
    station = StationId(fresh_id())
    history = NoRecordFileRead()
    folders = OneFolder(SHARED_FOLDER)
    ports = KernelPorts(history, history, folders, FakeClock(), KEY)
    feed = ChangeFeed()

    with (
        CoreThread(lambda: Core.open(module_files.folder, ports, feed)) as core,
        TestClient(create_app(LaunchKey(THE_KEY), core, feed)) as test_client,
    ):
        response = test_client.post(
            "/media/save_folder_mapping",
            json={"coordinator": str(COORDINATOR), "folder_name": "CAM07", "station": str(station)},
            headers=HEADERS,
        )

    with RecordOutbox(module_files.folder / OUTBOX_FILE, folders) as outbox:
        waiting = [(record.type, record.key) for record in outbox.records_for(SHARED_FOLDER)]
    with closing(open_file(module_files.path(Module.MEDIA))) as media:
        mapped = media.execute("SELECT folder_name, station FROM folder_mapping").fetchall()
    # Media's act runs on the kernel's clock and key, and its record reaches Media's own file
    # through the bus as soon as the outbox holds it (D-577, D-1056).
    assert response.status_code == 204
    assert waiting == [("FolderMapping", KEY)]
    assert mapped == [("CAM07", str(station))]


def test_a_publication_act_reads_synchronisation_s_file_and_appends_to_the_core_s_outbox(
    module_files: ModuleFiles,
) -> None:
    _grant(module_files, COORDINATOR, Role.COORDINATOR, RoleGrantState.GRANTED)
    # Only Synchronisation's file holds the organisation, so the call fails when Publication's
    # view opens another file (D-1057).
    organisation = OrganisationId(fresh_id())
    module_files.arrange(Module.SYNCHRONISATION, "organisation", {"id": str(organisation)})
    history = NoRecordFileRead()
    folders = OneFolder(SHARED_FOLDER)
    ports = KernelPorts(history, history, folders, FakeClock(), KEY)
    feed = ChangeFeed()

    with (
        CoreThread(lambda: Core.open(module_files.folder, ports, feed)) as core,
        TestClient(create_app(LaunchKey(THE_KEY), core, feed)) as test_client,
    ):
        response = test_client.post(
            "/publication/set_default_licences",
            json={
                "coordinator": str(COORDINATOR),
                "default_data_licence": "CC BY 4.0",
                "default_media_licence": "CC BY-NC 4.0",
            },
            headers=HEADERS,
        )

    with RecordOutbox(module_files.folder / OUTBOX_FILE, folders) as outbox:
        waiting = [(record.type, record.key) for record in outbox.records_for(SHARED_FOLDER)]
    # Publication reads the licences in force through Synchronisation's view and signs its
    # record with the kernel's key (D-1057, D-580).
    assert response.status_code == 204, response.text
    assert waiting == [("LicenceRecord", KEY)]


def test_a_card_import_lists_its_task_in_the_shell_s_file_before_it_reads_the_visit(
    module_files: ModuleFiles, tmp_path: Path
) -> None:
    _grant(module_files, COORDINATOR, Role.COORDINATOR, RoleGrantState.GRANTED)
    # The card folder's adapter is real, so the card is an empty folder of the test's own.
    card = tmp_path / "CARD01"
    card.mkdir()
    confirmation: dict[str, object] = {
        "card_folder": str(card),
        "visit": str(fresh_id()),
        "grouping_interval": "PT30S",
        "time_lapse": False,
        "camera_details": None,
        "excluded_files": [],
        "file_placements": [],
        "control_photo_times": [],
        "arrival_photo_answers": [],
        "files_without_time": None,
    }
    history = NoRecordFileRead()
    ports = KernelPorts(history, history, OneFolder(SHARED_FOLDER), FakeClock(), KEY)
    feed = ChangeFeed()

    with (
        CoreThread(lambda: Core.open(module_files.folder, ports, feed)) as core,
        TestClient(create_app(LaunchKey(THE_KEY), core, feed)) as test_client,
    ):
        response = test_client.post(
            "/media/import_card",
            json={"coordinator": str(COORDINATOR), "confirmation": confirmation},
            headers=HEADERS,
        )

    with closing(open_file(module_files.path(Module.DESKTOP_SHELL))) as shell:
        listed = shell.execute("SELECT kind, person FROM background_task").fetchall()
    # The task joins the shell's list before the card is read, and the Field register's view
    # holds no such visit, so the answer is 404 while the list keeps the task (QA-9, D-1059).
    assert response.status_code == 404
    assert listed == [(TaskKind.IMPORT.value, str(COORDINATOR))]


def test_an_open_window_hears_of_a_new_task_within_a_second_of_its_start(
    module_files: ModuleFiles, tmp_path: Path
) -> None:
    _grant(module_files, COORDINATOR, Role.COORDINATOR, RoleGrantState.GRANTED)
    # An import lists its task before it reads the visit, which no register holds here, so the
    # task starts and fails at once (QA-9, D-1059).
    card = tmp_path / "CARD02"
    card.mkdir()
    confirmation: dict[str, object] = {
        "card_folder": str(card),
        "visit": str(fresh_id()),
        "grouping_interval": "PT30S",
        "time_lapse": False,
        "camera_details": None,
        "excluded_files": [],
        "file_placements": [],
        "control_photo_times": [],
        "arrival_photo_answers": [],
        "files_without_time": None,
    }
    history = NoRecordFileRead()
    ports = KernelPorts(history, history, OneFolder(SHARED_FOLDER), FakeClock(), KEY)
    feed = ChangeFeed()

    with (
        CoreThread(lambda: Core.open(module_files.folder, ports, feed)) as core,
        TestClient(create_app(LaunchKey(THE_KEY), core, feed)) as test_client,
        test_client.websocket_connect("/changes", headers=HEADERS) as window,
    ):
        started = time.monotonic()
        test_client.post(
            "/media/import_card",
            json={"coordinator": str(COORDINATOR), "confirmation": confirmation},
            headers=HEADERS,
        )
        # The core announced during the call, so this last announcement closes the messages of
        # the import and no receive can wait for ever.
        feed.announce(ShellList.MEASUREMENT_EVENTS)
        heard = []
        while ShellList.MEASUREMENT_EVENTS not in heard:
            heard.append(ShellList(window.receive_json()["list"]))
        waited = time.monotonic() - started

    assert ShellList.BACKGROUND_TASKS in heard
    assert waited < 1


def _model_from_another_computer(module_files: ModuleFiles, tmp_path: Path) -> ModelId:
    # Another computer imports a public detector, and its model record lands in this file.
    with ModelsWorld.open(tmp_path / "another-computer") as world:
        model = world.detector()
        world.arrive()
        rows = world.rows("SELECT record, model, recorded_at, body FROM model_record")
    columns = ("record", "model", "recorded_at", "body")
    arranged = (dict(zip(columns, row, strict=True)) for row in rows)
    module_files.arrange(Module.MODELS, "model_record", *arranged)
    return model


def test_a_models_act_hands_its_record_to_the_core_s_outbox_and_models(
    module_files: ModuleFiles, tmp_path: Path
) -> None:
    model = _model_from_another_computer(module_files, tmp_path)
    _grant(module_files, COORDINATOR, Role.ML_PRACTITIONER, RoleGrantState.GRANTED)
    history = NoRecordFileRead()
    folders = OneFolder(SHARED_FOLDER)
    ports = KernelPorts(history, history, folders, FakeClock(), KEY)
    feed = ChangeFeed()

    with (
        CoreThread(lambda: Core.open(module_files.folder, ports, feed)) as core,
        TestClient(create_app(LaunchKey(THE_KEY), core, feed)) as test_client,
    ):
        response = test_client.post(
            "/models/delete_model",
            json={"ml_practitioner": str(COORDINATOR), "model": str(model)},
            headers=HEADERS,
        )

    with RecordOutbox(module_files.folder / OUTBOX_FILE, folders) as outbox:
        waiting = [(record.type, record.key) for record in outbox.records_for(SHARED_FOLDER)]
    with closing(open_file(module_files.path(Module.MODELS))) as models:
        removed = models.execute("SELECT model FROM model_removal").fetchall()
    # Models' act runs on the kernel's clock and key, and its record reaches Models' own file
    # through the bus as soon as the outbox holds it (D-577, D-1056).
    assert response.status_code == 204
    assert waiting == [("ModelRemoval", KEY)]
    assert removed == [(str(model),)]


def test_a_lock_before_any_sign_in_waits_in_the_outbox_since_no_store_keeps_its_mark(
    module_files: ModuleFiles,
) -> None:
    _grant(module_files, COORDINATOR, Role.COORDINATOR, RoleGrantState.GRANTED)
    history = NoRecordFileRead()
    folders = OneFolder(SHARED_FOLDER)
    ports = KernelPorts(history, history, folders, FakeClock(), KEY)
    feed = ChangeFeed()
    scope: dict[str, object] = {
        "kind": "Annotation",
        "level": "Survey",
        "survey": "0190f2a4-7c3e-7d1a-9b2c-3d4e5f6071a0",
        "stations": [],
        "deployments": [],
        "prioritised_set": None,
        "batches": [],
    }
    lock = "0190f2a4-7c3e-7d1a-9b2c-3d4e5f6071a1"

    with (
        CoreThread(lambda: Core.open(module_files.folder, ports, feed)) as core,
        TestClient(create_app(LaunchKey(THE_KEY), core, feed)) as test_client,
    ):
        # The views read the level and the lock's record goes to the outbox; the mark then needs
        # the coordinators' folder, which no store reaches before a sign-in (D-904, D-263).
        response = test_client.post(
            "/annotation/lock_partition",
            json={"coordinator": str(COORDINATOR), "lock": lock, "scope": scope},
            headers=HEADERS,
        )

    with RecordOutbox(module_files.folder / OUTBOX_FILE, folders) as outbox:
        waiting = [record.type for record in outbox.records_for(SHARED_FOLDER)]
    assert response.status_code == 503
    assert response.json() == {"exception": "CloudStoreUnavailable"}
    assert waiting == ["PartitionLock"]


def test_the_first_review_partition_on_a_computer_offers_thirty_doubtful_fields(
    client: TestClient,
) -> None:
    # The size lives in Annotation's own file, which holds no accepted partition yet, so the
    # screen offers the starting size of a review partition (UC-06 V5.2).
    response = client.post(
        "/annotation/get_last_batch_size",
        json={"coordinator": str(COORDINATOR), "kind": "Review"},
        headers=HEADERS,
    )

    assert response.status_code == 200, response.text
    assert response.json() == 30


def test_the_desktop_shell_runs_over_its_file_the_disk_lock_and_the_trusted_time(
    data_folder: Path,
) -> None:
    history = NoRecordFileRead()
    ports = KernelPorts(history, history, history, FakeClock(), KEY)
    feed = ChangeFeed()

    with (
        CoreThread(lambda: Core.open(data_folder, ports, feed)) as core,
        TestClient(create_app(LaunchKey(THE_KEY), core, feed)) as test_client,
    ):
        # The recovery checks the disk lock, then dates what it changed (UC-50 V3.1).
        recovered = test_client.post(
            "/desktop_shell/recover_background_work",
            json={"member": str(ANNOTATOR)},
            headers=HEADERS,
        )

    assert recovered.status_code == 204


def _survey_by(coordinator: PersonId) -> dict[str, object]:
    survey = {
        "name": "Invented river survey",
        "period": {"start": "2030-01-01", "end": "2030-12-31"},
        "design": "systematicRandom",
        "contributors": [],
    }
    return {"coordinator": str(coordinator), "survey": survey}


def test_a_field_register_act_in_a_folder_that_joined_no_organisation_answers_404(
    module_files: ModuleFiles,
) -> None:
    _grant(module_files, COORDINATOR, Role.COORDINATOR, RoleGrantState.GRANTED)
    history = NoRecordFileRead()
    ports = KernelPorts(history, history, OneFolder(SHARED_FOLDER), FakeClock(), KEY)
    feed = ChangeFeed()

    with (
        CoreThread(lambda: Core.open(module_files.folder, ports, feed)) as core,
        TestClient(create_app(LaunchKey(THE_KEY), core, feed)) as test_client,
    ):
        response = test_client.post(
            "/field_register/create_survey", json=_survey_by(COORDINATOR), headers=HEADERS
        )

    # Synchronisation's file holds no organisation, which every act of the register names.
    assert response.status_code == 404
    assert response.json() == {"exception": "UnknownIdentifier"}


def test_a_field_register_act_hands_its_records_to_the_core_s_outbox_and_the_register(
    module_files: ModuleFiles,
) -> None:
    _grant(module_files, COORDINATOR, Role.COORDINATOR, RoleGrantState.GRANTED)
    # The data folder's organisation, which the register reads through Synchronisation's view.
    organisation = OrganisationId(fresh_id())
    module_files.arrange(Module.SYNCHRONISATION, "organisation", {"id": str(organisation)})
    history = NoRecordFileRead()
    folders = OneFolder(SHARED_FOLDER)
    ports = KernelPorts(history, history, folders, FakeClock(), KEY)
    feed = ChangeFeed()

    with (
        CoreThread(lambda: Core.open(module_files.folder, ports, feed)) as core,
        TestClient(create_app(LaunchKey(THE_KEY), core, feed)) as test_client,
    ):
        response = test_client.post(
            "/field_register/create_survey", json=_survey_by(COORDINATOR), headers=HEADERS
        )

    with RecordOutbox(module_files.folder / OUTBOX_FILE, folders) as outbox:
        waiting = [(record.type, record.key) for record in outbox.records_for(SHARED_FOLDER)]
    with closing(open_file(module_files.path(Module.FIELD_REGISTER))) as register:
        surveys = register.execute("SELECT name FROM survey").fetchall()
    assert response.status_code == 204
    assert waiting == [("Survey", KEY), ("SurveyForCoordinators", KEY)]
    # The author's own computer shows the act at once: the survey is in the register's file.
    assert surveys == [("Invented river survey",)]


def _ask_shell(test_client: TestClient, operation: str, **body: str) -> tuple[int, object]:
    answer = test_client.post(
        f"/desktop_shell/{operation}", json={"member": str(ANNOTATOR), **body}, headers=HEADERS
    )
    return answer.status_code, answer.json()


def _start_tasks(folder: Path, clock: FakeClock) -> tuple[str, str, str]:
    """List her import and her evaluation, then another person's import, in the shell's file."""
    with open_desktop_shell_file(folder) as own:
        work = ShellWork(own, clock, counter=lambda: 0.0)
        return (
            str(work.start(TaskKind.IMPORT, ANNOTATOR, 120).task),
            str(work.start(TaskKind.EVALUATION, ANNOTATOR, 3).task),
            str(work.start(TaskKind.IMPORT, COORDINATOR, 40).task),
        )


def test_the_shell_lists_background_work_while_only_an_evaluation_s_warning_is_unbuilt(
    data_folder: Path,
) -> None:
    clock = FakeClock()
    imported, evaluation, theirs = _start_tasks(data_folder, clock)
    history = NoRecordFileRead()
    ports = KernelPorts(history, history, history, clock, KEY)
    feed = ChangeFeed()

    with (
        CoreThread(lambda: Core.open(data_folder, ports, feed)) as core,
        TestClient(create_app(LaunchKey(THE_KEY), core, feed)) as test_client,
    ):
        status, tasks = _ask_shell(test_client, "list_background_tasks")
        warnings = [
            _ask_shell(test_client, "get_cancel_warning", task=imported),
            _ask_shell(test_client, "get_cancel_warning", task=evaluation),
        ]
        their_task = _ask_shell(test_client, "get_background_task", task=theirs)

    assert status == 200
    assert isinstance(tasks, list)
    assert sorted(task["task"] for task in tasks) == sorted([imported, evaluation])
    assert {task["organisation"] for task in tasks} == {None}
    assert warnings == [(200, None), (501, {"exception": "OperationNotBuilt"})]
    # A person never reads what another person runs on a shared computer (UC-50 main.2).
    assert their_task == (404, {"exception": "UnknownIdentifier"})


def test_a_call_to_an_unbuilt_operation_logs_its_name_and_no_value_of_the_call(
    data_folder: Path, caplog: pytest.LogCaptureFixture
) -> None:
    clock = FakeClock()
    _imported, evaluation, _theirs = _start_tasks(data_folder, clock)
    history = NoRecordFileRead()
    ports = KernelPorts(history, history, history, clock, KEY)
    feed = ChangeFeed()

    with (
        CoreThread(lambda: Core.open(data_folder, ports, feed)) as core,
        TestClient(create_app(LaunchKey(THE_KEY), core, feed)) as test_client,
    ):
        status, _body = _ask_shell(test_client, "get_cancel_warning", task=evaluation)

    assert status == 501
    (line,) = [record for record in caplog.records if record.name == "pacha.local_api.faults"]
    assert line.getMessage() == "get_cancel_warning is not built yet"
    assert str(evaluation) not in caplog.text


def test_the_shell_reads_access_from_the_roles_in_force(module_files: ModuleFiles) -> None:
    _grant(module_files, ANNOTATOR, Role.ANNOTATOR, RoleGrantState.GRANTED)
    _grant(module_files, COORDINATOR, Role.COORDINATOR, RoleGrantState.EXPIRED)
    people = PeopleView(module_files.owner_file(Module.SYNCHRONISATION), FakeClock())
    readings = ViewReadings(people)

    access = (readings.access_in_force(ANNOTATOR), readings.access_in_force(COORDINATOR))

    assert access == (True, False)


def test_an_act_outside_the_actor_s_roles_is_refused_and_recorded(
    client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.WARNING, logger="pacha.local_api.refusals"):
        response = client.post(
            ACT_OF_COORDINATORS, json=_create_person_as(ANNOTATOR), headers=HEADERS
        )

    assert response.status_code == 403
    assert response.json() == {"exception": "ActOutsideRole"}
    (entry,) = caplog.records
    assert (entry.__dict__["actor"], entry.__dict__["action"]) == (ANNOTATOR, "create_person")


def test_an_act_inside_the_actor_s_roles_passes_the_enforcement_point(
    client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.WARNING, logger="pacha.local_api.refusals"):
        response = client.post(
            ACT_OF_COORDINATORS, json=_create_person_as(COORDINATOR), headers=HEADERS
        )

    # The input is valid and the act inside her roles, so the module answers, whatever it says.
    assert response.status_code not in {403, 422}
    assert caplog.records == []


def test_a_change_to_a_person_that_the_organisation_does_not_hold_answers_404(
    client: TestClient,
) -> None:
    no_changes: dict[str, object] = {
        "roles_to_grant": [],
        "roles_to_remove": [],
        "specialty": None,
        "status": None,
    }
    missing = PersonId(UUID("0190f2a4-7c3e-7d1a-9b2c-3d4e5f6071fe"))

    response = client.post(
        "/synchronisation/update_person",
        json={"coordinator": str(COORDINATOR), "person": str(missing), "changes": no_changes},
        headers=HEADERS,
    )

    # P2 of update_person makes the caller name a person of the organisation (UC-36 pre), so a
    # missing one is the caller's fault, which the outcome table answers with 404.
    assert response.status_code == 404
    assert response.json() == {"exception": "UnknownIdentifier"}


def test_a_sign_up_in_a_store_without_an_organisation_answers_404(client: TestClient) -> None:
    request = {
        "organisation": "0190f2a4-7c3e-7d1a-9b2c-3d4e5f6071fd",
        "full_name": "Invented Volunteer",
        "display_name": "Volunteer",
        "language": "English",
        "commitment_accepted": True,
        "credentials": None,
    }

    response = client.post(
        "/synchronisation/sign_up",
        json={"storage_account": None, "request": request},
        headers=HEADERS,
    )

    # P2 of sign_up makes the caller name an organisation that list_organisations_found returned
    # (UC-44 main.2), and this data folder holds none, so the caller broke it.
    assert response.status_code == 404
    assert response.json() == {"exception": "UnknownIdentifier"}


def test_a_founding_summary_of_an_organisation_never_founded_answers_404(
    client: TestClient,
) -> None:
    founder = {"storage": "NetworkDrive", "client": None, "account": None, "login": None}
    place_and_name = {"place": "Shared drive", "organisation_name": "Invented Camera Group"}

    response = client.post(
        "/synchronisation/get_founding_summary",
        json={"founder": founder, **place_and_name},
        headers=HEADERS,
    )

    # P3 of get_founding_summary names the organisation that found_organisation wrote (UC-46
    # main.4), and this data folder holds none, so the caller broke it.
    assert response.status_code == 404
    assert response.json() == {"exception": "UnknownIdentifier"}


def test_a_kind_of_account_for_a_drive_without_accounts_answers_422(client: TestClient) -> None:
    response = client.post(
        "/synchronisation/get_storage_facts",
        json={"storage": "NetworkDrive", "account_kind": "Personal"},
        headers=HEADERS,
    )

    # P1 of get_storage_facts gives a kind of account only to a storage with accounts, and the
    # screen asks for one only there (UC-46 main.1, E2.1).
    assert response.status_code == 422
    (problem,) = response.json()["problems"]
    assert (problem["location"], problem["kind"]) == (["account_kind"], "precondition")


def test_an_invitation_without_an_address_answers_422_and_says_what_is_missing(
    client: TestClient,
) -> None:
    body = _create_person_as(COORDINATOR)
    body["person"] = {**NEW_PERSON, "contact": " "}

    response = client.post("/synchronisation/create_person", json=body, headers=HEADERS)

    assert response.status_code == 422
    (problem,) = response.json()["problems"]
    assert problem["location"] == ["person"]
    assert problem["message"].endswith("storage account is missing")


def test_disconnecting_the_computer_in_use_answers_422_and_says_how_else(
    client: TestClient, module_files: ModuleFiles
) -> None:
    computer = "0190f2a4-7c3e-7d1a-9b2c-3d4e5f6071c1"
    row = {"person": str(ANNOTATOR), "computer": computer, "computer_key": KEY, "revoked": 0}
    module_files.arrange(Module.SYNCHRONISATION, "computer_key", row)

    response = client.post(
        "/synchronisation/disconnect_computer",
        json={"person": str(ANNOTATOR), "computer": computer, "this_computer": KEY},
        headers=HEADERS,
    )

    assert response.status_code == 422
    (problem,) = response.json()["problems"]
    assert problem["location"] == ["computer"]
    assert "disconnect it from another of your computers" in problem["message"]


def test_a_survey_that_the_register_does_not_hold_answers_404(client: TestClient) -> None:
    missing = "0190f2a4-7c3e-7d1a-9b2c-3d4e5f6071fc"

    response = client.post(
        "/field_register/get_survey",
        json={"member": str(ANNOTATOR), "survey": missing},
        headers=HEADERS,
    )

    # P2 of get_survey names a survey that the list showed (UC-35 main-retrieve.1).
    assert response.status_code == 404
    assert response.json() == {"exception": "UnknownIdentifier"}


@pytest.mark.parametrize(
    ("address", "body"),
    [
        (
            "/field_register/get_card_visit",
            {"coordinator": str(COORDINATOR), "card_folder": "ST22_R6"},
        ),
        (
            "/field_register/get_deployment_status",
            {"member": str(COORDINATOR), "deployment": "0190f2a4-7c3e-7d1a-9b2c-3d4e5f6071fb"},
        ),
        (
            "/field_register/list_card_entries",
            {
                "coordinator": str(COORDINATOR),
                "station": "0190f2a4-7c3e-7d1a-9b2c-3d4e5f6071fa",
                "first_photo_time": "2026-03-01T08:00:00Z",
            },
        ),
    ],
)
def test_an_import_screen_query_of_what_the_register_lacks_answers_404(
    client: TestClient, address: str, body: dict[str, str]
) -> None:
    response = client.post(address, json=body, headers=HEADERS)

    # P2 of each query names a card, deployment or station that the register holds. A card that
    # no visit holds has visits not yet in PACHA (UC-14 V11.1), and the screen tells that 404
    # apart from a fault, which answers 500.
    assert response.status_code == 404
    assert response.json() == {"exception": "UnknownIdentifier"}


def test_a_person_unknown_to_the_organisation_holds_no_role(client: TestClient) -> None:
    stranger = PersonId(UUID("0190f2a4-7c3e-7d1a-9b2c-3d4e5f6071ff"))

    response = client.post(ACT_OF_COORDINATORS, json=_create_person_as(stranger), headers=HEADERS)

    assert response.status_code == 403


def test_the_roles_view_gives_only_granted_roles_of_that_person(module_files: ModuleFiles) -> None:
    _grant(module_files, ANNOTATOR, Role.ANNOTATOR, RoleGrantState.GRANTED)
    _grant(module_files, ANNOTATOR, Role.SPECIALIST, RoleGrantState.EXPIRED)
    _grant(module_files, COORDINATOR, Role.COORDINATOR, RoleGrantState.GRANTED)
    view = PeopleView(module_files.owner_file(Module.SYNCHRONISATION), FakeClock())

    roles = view.roles_in_force(ANNOTATOR)

    assert roles == {Role.ANNOTATOR}
