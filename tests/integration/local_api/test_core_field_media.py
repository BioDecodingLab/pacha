"""Service tests of the main journey's first steps through the composed core and the local API.

A coordinator registers a survey, a camera, a deployment and its retrieval by hand, previews the
card that the retrieval took out, and imports it alone or in an archive. She then reads the
import's result and follows the import and the run over the card in the list of background work
(D-1071, UC-13, UC-14, UC-33, UC-50). The core gives the Field register and Media the views of each
other's files and of Synchronisation's file, so every read goes to a real file opened read-only
(D-1038, D-1057), and each record reaches the other module through the bus (D-1056).
"""

import datetime as dt
import time
from collections.abc import Iterator
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from typing import Final
from uuid import UUID, uuid4

import keyring
import pytest
from fastapi.testclient import TestClient

from pacha.local_api.app import create_app
from pacha.local_api.changes import ChangeFeed
from pacha.local_api.core import Core, CoreThread, KernelPorts
from pacha.local_api.launch_key import LaunchKey
from pacha.local_api.no_record_file_read import NoRecordFileRead
from pacha.media.adapters import ADAPTERS as MEDIA_ADAPTERS
from pacha.media.adapters import MEDIA_STORE_FOLDER
from pacha.models.tables import open_own_file
from pacha.shared_kernel.dtos import (
    ArchiveConfirmation,
    ArchiveSource,
    ClassificationTask,
    Period,
    SurveyData,
)
from pacha.shared_kernel.enumerations import (
    DeploymentState,
    FieldKind,
    FieldState,
    SamplingDesign,
    TaskKind,
    TaskState,
    VisitAction,
)
from pacha.shared_kernel.files import Module, to_column
from pacha.shared_kernel.identifiers import (
    CameraId,
    DeploymentId,
    PersonId,
    SurveyId,
    TaskId,
    VisitId,
)
from pacha.shared_kernel.own_lock import open_file
from pacha.shared_kernel.records import card_named
from pacha.shared_kernel.services import OUTBOX_FILE, OneFolder, RecordOutbox
from tests.support.annotation import KEY, SHARED_FOLDER
from tests.support.card_queries import plain_request
from tests.support.classification import CATEGORIES, DETECTOR, add_current_detector
from tests.support.clock import START, FakeClock
from tests.support.detectors import place_tiny_detector
from tests.support.field_register import camera_details, new_deployment, new_visit
from tests.support.media_samples import exif, photo
from tests.support.media_world import plain_confirmation
from tests.support.module_files import ModuleFiles
from tests.support.synchronisation import InMemoryKeyring

THE_KEY: Final = "a-key-made-by-the-window-at-launch-0123456789"
HEADERS: Final = {"Authorization": f"Bearer {THE_KEY}"}
ORGANISATION: Final = "0190f2a4-7c3e-7d1a-9b2c-3d4e5f6071a0"
COORDINATOR: Final = PersonId(UUID("0190f2a4-7c3e-7d1a-9b2c-3d4e5f6071a1"))
# The camera stood at a new station from 1 December 2029 until the retrieval of 5 January 2030,
# two days before the trusted clock's today (tests/support/clock.py).
PLACED: Final = dt.datetime(2029, 12, 1, 15, 0, tzinfo=dt.UTC)
RETRIEVED: Final = dt.datetime(2030, 1, 5, 15, 0, tzinfo=dt.UTC)
CARD_LABEL: Final = "ST22_R1"
# A models worker on a busy node may take some seconds to start, so the wait allows a minute.
WORKER_WAIT: Final = 60.0
# The camera wrote its own clock time, in UTC-5, into three photos ten seconds apart.
PHOTO_TIMES: Final = ("2029:12:20 06:00:00", "2029:12:20 06:00:10", "2029:12:20 06:00:20")


@dataclass(frozen=True)
class Journey:
    """The local API of a composed core, with the folders that its acts write.

    Attributes:
        client: The local API's test client.
        files: The data folder's module files.
        cards: The folder that holds the invented card folders.
    """

    client: TestClient
    files: ModuleFiles
    cards: Path

    def act(self, address: str, **body: object) -> int:
        """Send one command as the coordinator and give its status."""
        response = self.client.post(
            address, json={"coordinator": str(COORDINATOR), **body}, headers=HEADERS
        )
        return response.status_code

    def register(self, query: str, *parameters: str) -> list[tuple[object, ...]]:
        """Read the Field register's file, as its owner wrote it."""
        with closing(open_file(self.files.path(Module.FIELD_REGISTER))) as register:
            return register.execute(query, parameters).fetchall()


@pytest.fixture
def journey(
    module_files: ModuleFiles, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[Journey]:
    # The core reads this computer's secure store, which no test may touch (C12 of D-1066).
    monkeypatch.setattr(keyring, "get_keyring", InMemoryKeyring)
    module_files.arrange_coordinator(ORGANISATION, COORDINATOR, START)
    history = NoRecordFileRead()
    ports = KernelPorts(history, history, OneFolder(SHARED_FOLDER), FakeClock(START), KEY)
    feed = ChangeFeed()
    folder = module_files.folder
    with (
        CoreThread(lambda: Core.open(folder, ports, feed)) as core,
        TestClient(create_app(LaunchKey(THE_KEY), core, feed)) as client,
    ):
        yield Journey(client, module_files, tmp_path / "cards")


def _register_the_retrieval(journey: Journey) -> tuple[DeploymentId, VisitId]:
    """Register the survey, the camera, the deployment and its retrieval, as UC-13 does."""
    survey = SurveyData(
        name="Invented valley survey",
        period=Period(start=dt.date(2029, 1, 1), end=dt.date(2030, 12, 31)),
        design=SamplingDesign.SYSTEMATIC_RANDOM,
        contributors=(),
    )
    camera = camera_details("CAM 207")
    statuses = [
        journey.act("/field_register/create_survey", survey=survey.model_dump(mode="json")),
        journey.act("/field_register/create_camera", details=camera.model_dump(mode="json")),
    ]
    ((survey_id,),) = journey.register("SELECT id FROM survey")
    ((camera_id,),) = journey.register("SELECT id FROM camera")
    placement = new_deployment(
        CameraId(UUID(str(camera_id))), frozenset({SurveyId(UUID(str(survey_id)))}), start=PLACED
    )
    statuses.append(
        journey.act(
            "/field_register/create_deployment", new_deployment=placement.model_dump(mode="json")
        )
    )
    ((deployment,),) = journey.register("SELECT id FROM deployment")
    retrieval = new_visit(VisitAction.RETRIEVAL, RETRIEVED)
    statuses.append(
        journey.act(
            "/field_register/add_visit_by_hand",
            deployment=str(deployment),
            visit=retrieval.model_dump(mode="json"),
        )
    )
    ((visit,),) = journey.register("SELECT id FROM visit WHERE action = 'retrieval'")
    assert statuses == [204, 204, 204, 204]
    return DeploymentId(UUID(str(deployment))), VisitId(UUID(str(visit)))


def _set_the_grouping_interval(journey: Journey, interval: dt.timedelta) -> None:
    """Give the invented organisation its grouping interval, as its founding does (D-260)."""
    with closing(open_file(journey.files.path(Module.SYNCHRONISATION))) as owner:
        owner.execute(
            "UPDATE organisation SET default_grouping_interval = ?", (to_column(interval),)
        )
        owner.commit()


def _card_of_three_photos(journey: Journey) -> Path:
    """Write an invented card folder with three photos of the camera's own clock times."""
    folder = journey.cards / CARD_LABEL / "DCIM" / "100MEDIA"
    folder.mkdir(parents=True)
    for number, taken in enumerate(PHOTO_TIMES, start=1):
        (folder / f"IMG_{number:04}.JPG").write_bytes(photo("JPEG", tags=exif(taken)))
    return journey.cards / CARD_LABEL


def _make_a_species_final(files: ModuleFiles, scientific_name: str) -> None:
    """Write a Final species field of the imported card's only sequence, as its answers do."""
    ((sequence,),) = files.owner_file(Module.MEDIA).rows("SELECT id FROM sequence")
    field, value, of_the_sequence = uuid4(), uuid4(), uuid4()
    rows: list[tuple[str, dict[str, object]]] = [
        ("observation_field", {"id": field, "kind": FieldKind.SPECIES}),
        ("field_value", {"id": value, "field": field}),
        ("species", {"id": value, "scientific_name": scientific_name}),
        (
            "field_of_a_sequence",
            {
                "id": of_the_sequence,
                "sequence": sequence,
                "field": field,
                "state": FieldState.FINAL,
            },
        ),
        (
            "field_of_a_sequence_final_values",
            {"field_of_a_sequence": of_the_sequence, "field_value": value},
        ),
    ]
    for table, row in rows:
        files.arrange(Module.ANNOTATION, table, row)


def _confirmation(card: Path, visit: VisitId) -> dict[str, object]:
    return plain_confirmation(str(card), visit=visit).model_dump(mode="json")


def test_the_register_records_a_retrieval_typed_by_hand_for_the_data_folder_s_organisation(
    journey: Journey,
) -> None:
    deployment, _ = _register_the_retrieval(journey)

    cameras = journey.register("SELECT identifier, organisation FROM camera")
    ended = journey.register("SELECT state FROM deployment WHERE id = ?", str(deployment))
    # The register read the organisation from Synchronisation's file, so the camera belongs to it;
    # the retrieval found no medium with a confirmed time, which the view gives as none (D-664).
    assert cameras == [("CAM 207", ORGANISATION)]
    assert ended == [(DeploymentState.ENDED.value,)]


def test_a_survey_shows_the_species_that_a_final_field_of_its_card_names(
    journey: Journey,
) -> None:
    _, visit = _register_the_retrieval(journey)
    card = _card_of_three_photos(journey)
    imported = journey.act("/media/import_card", confirmation=_confirmation(card, visit))
    _make_a_species_final(journey.files, "Tapirus pinchaque")
    ((survey,),) = journey.register("SELECT id FROM survey")

    response = journey.client.post(
        "/field_register/get_survey",
        json={"member": str(COORDINATOR), "survey": survey},
        headers=HEADERS,
    )

    # The core joins the survey's period from the register's file, the card's sequence from
    # Media's and the species from Annotation's (UC-35 main-retrieve.2, D-1057).
    assert (imported, response.status_code) == (204, 200)
    assert response.json()["species"] == ["Tapirus pinchaque"]


def test_the_register_proposes_the_make_and_model_that_the_imported_card_s_photos_name(
    journey: Journey,
) -> None:
    # The camera's record holds only its label, and the card's photos name the invented camera.
    _, visit = _register_the_retrieval(journey)
    card = _card_of_three_photos(journey)
    imported = journey.act("/media/import_card", confirmation=_confirmation(card, visit))
    ((camera,),) = journey.register("SELECT id FROM camera")

    response = journey.client.post(
        "/field_register/get_make_model_proposal",
        json={"coordinator": str(COORDINATOR), "camera": camera},
        headers=HEADERS,
    )

    # Media's view read the card through the register's deployments, so the address answers
    # in place of 501 (UC-12 V6.1, D-1057).
    assert (imported, response.status_code) == (204, 200)
    assert response.json() == {
        "camera": camera,
        "camera_make": "ACME",
        "camera_model": "TR-1",
        "serial_number": "SN0042",
        "card": CARD_LABEL,
    }


def test_a_card_that_the_retrieval_took_out_imports_its_photos_through_the_views(
    journey: Journey,
) -> None:
    deployment, visit = _register_the_retrieval(journey)
    card = _card_of_three_photos(journey)

    status = journey.act("/media/import_card", confirmation=_confirmation(card, visit))
    tasks = journey.client.post(
        "/desktop_shell/list_background_tasks", json={"member": str(COORDINATOR)}, headers=HEADERS
    )

    with closing(open_file(journey.files.path(Module.MEDIA))) as media:
        imported = media.execute(
            "SELECT deployment, store_path FROM card_medium ORDER BY store_path"
        ).fetchall()
        ((card_id,),) = media.execute("SELECT id FROM card").fetchall()
    stored = sorted(
        path.relative_to(journey.files.folder / MEDIA_STORE_FOLDER).as_posix()
        for path in (journey.files.folder / MEDIA_STORE_FOLDER).rglob("*.JPG")
    )
    taken_out = journey.register("SELECT card_taken_out FROM visit WHERE action = 'retrieval'")
    with RecordOutbox(journey.files.folder / OUTBOX_FILE, OneFolder(SHARED_FOLDER)) as outbox:
        made = [record.type for record in outbox.records_for(SHARED_FOLDER)]
    paths = [f"{CARD_LABEL}/DCIM/100MEDIA/IMG_{number:04}.JPG" for number in (1, 2, 3)]
    assert status == 204
    # Media read the visit, its deployment and its visits through the register's views, copied
    # each photo into the local store and recorded it under the deployment (UC-14 main.3, TC-11).
    assert imported == [(str(deployment), path) for path in paths]
    assert stored == paths
    assert {"Card", "CardMedium", "Sequence"} <= set(made)
    # The register reacted to Media's card record, so the retrieval now names the card (D-1056).
    assert taken_out == [(card_id,)]
    # The shell's list shows the import, done with its three files (UC-50 main.2, QA-9).
    assert tasks.status_code == 200
    ((listed,),) = [
        [(t["kind"], t["state"], t["units_done"], t["units_total"])] for t in tasks.json()
    ]
    assert listed == (TaskKind.IMPORT.value, TaskState.FINISHED.value, 3, 3)


def test_the_preview_of_a_card_names_the_retrieval_and_its_clock_check_answers(
    journey: Journey,
) -> None:
    _, visit = _register_the_retrieval(journey)
    card = _card_of_three_photos(journey)
    asked = {"coordinator": str(COORDINATOR)}

    preview = journey.client.post(
        "/media/get_card_import_preview",
        json={**asked, "request": plain_request(str(card)).model_dump(mode="json")},
        headers=HEADERS,
    )
    clock = journey.client.post(
        "/media/get_clock_check", json={**asked, "card": str(card)}, headers=HEADERS
    )

    # The preview found the retrieval among every visit of the register, through its views, as
    # the first visit after the card's first photo that took a card out (UC-14 main.2, D-683).
    assert preview.status_code == 200
    shown = preview.json()
    assert (shown["visit"]["visit"], shown["visit"]["station"]) == (str(visit), "ST22")
    assert (shown["file_count"], shown["other_visit_candidates"]) == (3, [])
    # The clock check read the deployment, its visits and the entries' control photos (E4.1).
    assert clock.status_code == 200
    assert clock.json()["control_photo_offers"] == []


def test_media_reads_the_task_and_the_empty_run_of_a_card_that_the_core_imported(
    journey: Journey,
) -> None:
    _, visit = _register_the_retrieval(journey)
    card = _card_of_three_photos(journey)
    status = journey.act("/media/import_card", confirmation=_confirmation(card, visit))
    tasks = journey.client.post(
        "/desktop_shell/list_background_tasks", json={"member": str(COORDINATOR)}, headers=HEADERS
    )
    work = MEDIA_ADAPTERS.card_work(journey.files.folder)

    named = work.import_task_of(CARD_LABEL)
    classification = work.classification_of(card_named(CARD_LABEL))

    assert status == 204
    assert [TaskId(UUID(t["task"])) for t in tasks.json()] == [named]
    # The organisation has no current model, so no run follows the import, and the result shows
    # the empty run under the import's own task (MQ18 in docs/design/media.md).
    assert classification == ClassificationTask(task=named, models=(), sequence_count=0)


def test_the_result_of_a_card_s_first_import_names_its_task_and_counts_no_repeated_file(
    journey: Journey,
) -> None:
    _, visit = _register_the_retrieval(journey)
    card = _card_of_three_photos(journey)
    status = journey.act("/media/import_card", confirmation=_confirmation(card, visit))
    tasks = journey.client.post(
        "/desktop_shell/list_background_tasks", json={"member": str(COORDINATOR)}, headers=HEADERS
    )

    response = journey.client.post(
        "/media/get_card_import_result",
        json={"coordinator": str(COORDINATOR), "card_label": str(card), "visit": str(visit)},
        headers=HEADERS,
    )

    assert (status, response.status_code) == (204, 200)
    [listed] = [task["task"] for task in tasks.json()]
    result = response.json()
    # Media read the start of the import's task through the shell's view, so the first import
    # replaced no file and added none to an earlier import (UC-14 main.4; MQ16 of media.md).
    assert (result["import_task"], result["media_recorded"]) == (listed, 3)
    assert (result["replaced_files"], result["added_files"]) == (0, 0)


def _wait_for_the_run(journey: Journey) -> dict[str, object]:
    """Give the task of the one inference run once it ended, asking the list as the window does."""
    deadline = time.monotonic() + WORKER_WAIT
    while True:
        listed = journey.client.post(
            "/desktop_shell/list_background_tasks",
            json={"member": str(COORDINATOR)},
            headers=HEADERS,
        )
        (task,) = [task for task in listed.json() if task["kind"] == TaskKind.INFERENCE]
        if task["state"] != TaskState.RUNNING or time.monotonic() > deadline:
            return dict(task)
        time.sleep(0.05)


def test_an_imported_card_gets_one_run_that_ends_with_its_proposals(journey: Journey) -> None:
    # The run starts behind the import's own call, with no second look of anybody's (D-833).
    folder = journey.files.folder
    with open_own_file(folder) as own:
        add_current_detector(own)
    place_tiny_detector(folder, DETECTOR, CATEGORIES)
    _, visit = _register_the_retrieval(journey)
    card = _card_of_three_photos(journey)

    status = journey.act("/media/import_card", confirmation=_confirmation(card, visit))
    task = _wait_for_the_run(journey)

    result = journey.client.post(
        "/media/get_card_import_result",
        json={"coordinator": str(COORDINATOR), "card_label": CARD_LABEL, "visit": str(visit)},
        headers=HEADERS,
    ).json()
    with RecordOutbox(folder / OUTBOX_FILE, OneFolder(SHARED_FOLDER)) as outbox:
        made = outbox.records_for(SHARED_FOLDER)
    runs = [record.body for record in made if record.type == "InferenceRun"]
    proposed = {record.body["sequence"] for record in made if record.type == "Proposal"}
    assert status == 204
    assert (task["state"], task["task"]) == (
        TaskState.FINISHED,
        result["classification"]["task"],
    )
    assert [run["state"] for run in runs] == ["Running", "Finished"]
    assert runs[0]["id"] == runs[1]["id"]
    assert proposed == {record.body["id"] for record in made if record.type == "Sequence"}


def test_the_result_of_an_archive_s_import_names_its_task_and_the_card_it_grouped(
    journey: Journey,
) -> None:
    deployment, _ = _register_the_retrieval(journey)
    _set_the_grouping_interval(journey, dt.timedelta(seconds=30))
    archive = ArchiveSource(
        location="this computer", top_folder=str(_card_of_three_photos(journey).parent)
    )
    confirmation = ArchiveConfirmation(
        source=archive,
        confirmed_deployments=frozenset({str(deployment)}),
        survey_choices=(),
        folder_mappings=(),
        skipped_folders=frozenset(),
    )
    statuses = [
        journey.act("/media/save_folder_name_pattern", folder_name_pattern="{station}_R{revision}"),
        journey.act("/media/import_archive", confirmation=confirmation.model_dump(mode="json")),
    ]
    tasks = journey.client.post(
        "/desktop_shell/list_background_tasks", json={"member": str(COORDINATOR)}, headers=HEADERS
    )

    response = journey.client.post(
        "/media/get_archive_import_result",
        json={"coordinator": str(COORDINATOR), "source": archive.model_dump(mode="json")},
        headers=HEADERS,
    )

    assert (statuses, response.status_code) == ([204, 204], 200)
    [listed] = [task["task"] for task in tasks.json()]
    result = response.json()
    [card] = result["imported_cards"]
    # The archive's task joined the list under the archive's name, and the card's import under
    # the same task, so both results name it (UC-14 V9.4; MQ19 of docs/design/media.md).
    assert (result["task"], card["import_task"], card["media_recorded"]) == (listed, listed, 3)
    # The import read the organisation's interval of 30 seconds from Synchronisation's file, so
    # the three photos ten seconds apart make one sequence (UC-14 V9.3, D-260).
    assert card["sequence_count"] == 1
