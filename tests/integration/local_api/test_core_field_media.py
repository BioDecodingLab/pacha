"""Service tests of the main journey's first steps through the composed core and the local API.

A coordinator registers a survey, a camera, a deployment and its retrieval by hand, previews the
card that the retrieval took out, and imports it alone or in an archive. She then reads the
import's result and follows the import and the run over the card in the list of background work
(D-1071, UC-13, UC-14, UC-33, UC-50). After the import she deletes, restores and corrects the
deployment, whose photos decide what the register refuses (UC-13 E3, E6 and E12), and opens a
survey that names its members (UC-35). She also moves a photo to another deployment and reads
which dataset versions the move marked (UC-14 V3, V12).

The core gives the Field register and Media the views of each other's files and of
Synchronisation's file, so every read goes to a real file opened read-only (D-1038, D-1057), and
each record reaches the other module through the bus (D-1056).
"""

import datetime as dt
import time
from collections.abc import Iterator
from contextlib import closing, contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Final
from uuid import UUID, uuid4

import keyring
import pytest
from fastapi.testclient import TestClient
from httpx2 import Response

from pacha.local_api.app import create_app
from pacha.local_api.changes import ChangeFeed
from pacha.local_api.core import Core, CoreThread, KernelPorts
from pacha.local_api.launch_key import LaunchKey
from pacha.local_api.no_record_file_read import NoRecordFileRead
from pacha.media.adapters import ADAPTERS as MEDIA_ADAPTERS
from pacha.media.adapters import MEDIA_STORE_FOLDER
from pacha.media.covered_media import CARD_UPLOAD
from pacha.models.tables import open_own_file
from pacha.shared_kernel.bus import Arrival, ArrivedRecords
from pacha.shared_kernel.dtos import (
    ArchiveConfirmation,
    ArchiveSource,
    ClassificationTask,
    ContributorEntry,
    NewStation,
    Period,
    SurveyData,
)
from pacha.shared_kernel.enumerations import (
    AnswerState,
    BatchState,
    DeploymentState,
    FieldKind,
    FieldState,
    SamplingDesign,
    ScopeLevel,
    TaskKind,
    TaskState,
    VisitAction,
)
from pacha.shared_kernel.files import Module, to_column
from pacha.shared_kernel.identifiers import (
    CameraId,
    DeploymentId,
    ObservationFieldId,
    PersonId,
    SequenceId,
    SurveyId,
    TaskId,
    VisitId,
)
from pacha.shared_kernel.own_lock import open_file
from pacha.shared_kernel.records import Verdict, card_named, make_record
from pacha.shared_kernel.services import OUTBOX_FILE, OneFolder, RecordOutbox
from tests.contract_bindings.field_register.scenes import change
from tests.support.annotation import KEY, SHARED_FOLDER, PartitionWorld
from tests.support.answers import AnswerScene
from tests.support.bus import History, arrival
from tests.support.card_queries import plain_request
from tests.support.classification import CATEGORIES, DETECTOR, add_current_detector
from tests.support.clock import START, FakeClock
from tests.support.consensus import take_batch
from tests.support.detectors import place_tiny_detector
from tests.support.field_register import NEAR, camera_details, new_deployment, new_visit
from tests.support.media_samples import exif, photo
from tests.support.media_world import plain_confirmation
from tests.support.module_files import ModuleFiles
from tests.support.partition_data import arrange_species_field, request_of
from tests.support.partition_views import level_scope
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
FIRST_PHOTO: Final = dt.datetime(2029, 12, 20, 11, 0, tzinfo=dt.UTC)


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
        return self.ask(address, **body).status_code

    def ask(self, address: str, **body: object) -> Response:
        """Call one operation as the coordinator and give the whole response."""
        return self.client.post(
            address, json={"coordinator": str(COORDINATOR), **body}, headers=HEADERS
        )

    def register(self, query: str, *parameters: str) -> list[tuple[object, ...]]:
        """Read the Field register's file, as its owner wrote it."""
        with closing(open_file(self.files.path(Module.FIELD_REGISTER))) as register:
            return register.execute(query, parameters).fetchall()


@contextmanager
def _journey_over(files: ModuleFiles, cards: Path, arrived: ArrivedRecords) -> Iterator[Journey]:
    """Compose the core over the data folder, reading the records that arrived from the history.

    The core hands Media every arrived record that it has not handled when it opens, as it does at
    every start of PACHA (C52 of D-1079).
    """
    ports = KernelPorts(
        arrived, NoRecordFileRead(), OneFolder(SHARED_FOLDER), FakeClock(START), KEY
    )
    feed = ChangeFeed()
    with (
        CoreThread(lambda: Core.open(files.folder, ports, feed)) as core,
        TestClient(create_app(LaunchKey(THE_KEY), core, feed)) as client,
    ):
        yield Journey(client, files, cards)


@pytest.fixture
def data_folder(module_files: ModuleFiles, monkeypatch: pytest.MonkeyPatch) -> ModuleFiles:
    # The core reads this computer's secure store, which no test may touch (C12 of D-1066).
    monkeypatch.setattr(keyring, "get_keyring", InMemoryKeyring)
    module_files.arrange_coordinator(ORGANISATION, COORDINATOR, START)
    return module_files


@pytest.fixture
def journey(data_folder: ModuleFiles, tmp_path: Path) -> Iterator[Journey]:
    with _journey_over(data_folder, tmp_path / "cards", NoRecordFileRead()) as running:
        yield running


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


def _import_three_photos(journey: Journey) -> DeploymentId:
    """Import the card that the retrieval took out, and give the deployment that holds it."""
    deployment, visit = _register_the_retrieval(journey)
    card = _card_of_three_photos(journey)
    imported = journey.act("/media/import_card", confirmation=_confirmation(card, visit))
    assert imported == 204
    return deployment


def test_the_core_lists_an_imported_card_as_unsent_until_its_card_upload_counts(
    data_folder: ModuleFiles, tmp_path: Path
) -> None:
    history = History()
    cards = tmp_path / "cards"
    asked = {"person": str(COORDINATOR)}
    with _journey_over(data_folder, cards, history) as journey:
        _import_three_photos(journey)
        listed = journey.ask("/media/list_unsent_media", **asked)
        ((card,),) = data_folder.owner_file(Module.MEDIA).rows("SELECT id FROM card")

    # The exchange that sends the card's files records them in a CardUpload (UC-10 V3.2). The
    # record is made an hour later, because it covers only the media recorded before it (SC14).
    upload = make_record(
        FakeClock(START + dt.timedelta(hours=1)),
        record_type=CARD_UPLOAD,
        version=1,
        author=COORDINATOR,
        key=KEY,
        body={"card": str(card)},
    )
    history.land(arrival(upload, 1))

    with _journey_over(data_folder, cards, history) as journey:
        emptied = journey.ask("/media/list_unsent_media", **asked)

    assert (listed.status_code, listed.json()) == (200, [{"card": CARD_LABEL, "media_count": 3}])
    assert (emptied.status_code, emptied.json()) == (200, [])


def _delete(journey: Journey, deployment: DeploymentId, *, confirmed: bool) -> Response:
    return journey.ask(
        "/field_register/delete_deployment",
        deployment=str(deployment),
        reopen_replaced_deployment=False,
        warning_confirmed=confirmed,
    )


def _is_deleted(journey: Journey, deployment: DeploymentId) -> bool:
    ((deleted_at,),) = journey.register(
        "SELECT deleted_at FROM deployment WHERE id = ?", str(deployment)
    )
    return deleted_at is not None


def test_a_deployment_that_holds_photos_is_deleted_only_once_she_confirms_the_warning(
    journey: Journey,
) -> None:
    deployment = _import_three_photos(journey)

    refused = _delete(journey, deployment, confirmed=False)
    deleted_unconfirmed = _is_deleted(journey, deployment)
    confirmed = _delete(journey, deployment, confirmed=True)

    # The register read the count of the photos from Media's file (UC-13 E3.1).
    assert (refused.status_code, refused.json()) == (409, {"exception": "WarningNotConfirmed"})
    assert not deleted_unconfirmed
    assert (confirmed.status_code, _is_deleted(journey, deployment)) == (204, True)


def _annotate_the_sequence(files: ModuleFiles, batch: str) -> None:
    """Write one open field of the card's only sequence, with its answer.

    An open batch holds the sequence and asks no field of it.
    """
    ((sequence,),) = files.owner_file(Module.MEDIA).rows("SELECT id FROM sequence")
    field, answer, holder = uuid4(), uuid4(), uuid4()
    rows: list[tuple[str, dict[str, object]]] = [
        (
            "field_of_a_sequence",
            {
                "id": field,
                "sequence": sequence,
                "field": uuid4(),
                "state": FieldState.OPEN,
                "arrived_at": START,
            },
        ),
        ("observation", {"id": answer, "field_of_a_sequence": field, "arrived_at": START}),
        ("answer", {"id": answer, "state": AnswerState.CURRENT, "counted": True}),
        ("batch", {"id": holder, "code": batch, "state": BatchState.OPEN}),
        ("batch_membership", {"batch": holder, "sequence": sequence, "held": True}),
    ]
    for table, row in rows:
        files.arrange(Module.ANNOTATION, table, row)


def test_the_warning_before_a_deletion_counts_the_answers_and_names_the_open_batches(
    journey: Journey,
) -> None:
    deployment = _import_three_photos(journey)
    _annotate_the_sequence(journey.files, "B26-0903-4f2a")

    warning = journey.ask(
        "/field_register/get_deployment_deletion_warning", deployment=str(deployment)
    )

    # The core joins the photos and their sequence from Media's file with the answer and the
    # batch from Annotation's (UC-13 E3.1, D-1057).
    assert warning.status_code == 200
    assert warning.json() == {
        "photo_count": 3,
        "video_count": 0,
        "answer_count": 1,
        "open_batch_holds": [{"batch": "B26-0903-4f2a", "sequence_count": 1}],
    }


def test_a_deployment_opens_with_its_sequences_by_state_before_and_after_a_restore(
    journey: Journey,
) -> None:
    deployment = _import_three_photos(journey)
    _annotate_the_sequence(journey.files, "B26-0903-4f2a")
    shown = journey.client.post(
        "/field_register/get_deployment",
        json={"member": str(COORDINATOR), "deployment": str(deployment)},
        headers=HEADERS,
    )
    _delete(journey, deployment, confirmed=True)
    journey.act("/field_register/restore_deployment", deployment=str(deployment), fixes=None)

    outcome = journey.ask("/field_register/get_restore_outcome", deployment=str(deployment))

    assert (shown.status_code, outcome.status_code) == (200, 200)
    one_open = [{"state": "Open", "count": 1}]
    assert shown.json()["sequence_counts"] == one_open
    assert outcome.json()["deployment"]["sequence_counts"] == one_open


def test_a_camera_shows_the_deployment_that_it_stands_in_before_any_card_is_imported(
    journey: Journey,
) -> None:
    _register_the_retrieval(journey)
    ((survey,),) = journey.register("SELECT id FROM survey")
    ((camera,),) = journey.register("SELECT id FROM camera")
    placement = new_deployment(
        CameraId(UUID(str(camera))),
        frozenset({SurveyId(UUID(str(survey)))}),
        start=RETRIEVED + dt.timedelta(days=1),
    )
    placed = journey.act(
        "/field_register/create_deployment", new_deployment=placement.model_dump(mode="json")
    )

    active = journey.ask("/field_register/get_active_deployment", camera=str(camera))

    assert (placed, active.status_code) == (204, 200)
    assert (active.json()["state"], active.json()["sequence_counts"]) == ("Active", [])


def test_a_deployment_that_holds_no_medium_is_deleted_without_a_warning(journey: Journey) -> None:
    deployment, _ = _register_the_retrieval(journey)

    deleted = _delete(journey, deployment, confirmed=False)

    assert (deleted.status_code, _is_deleted(journey, deployment)) == (204, True)


def test_a_deleted_deployment_with_photos_comes_back_and_its_restore_is_undone(
    journey: Journey,
) -> None:
    deployment = _import_three_photos(journey)
    _delete(journey, deployment, confirmed=True)

    restored = journey.act(
        "/field_register/restore_deployment", deployment=str(deployment), fixes=None
    )
    deleted_once_restored = _is_deleted(journey, deployment)
    undone = journey.act("/field_register/undo_deployment_restore", deployment=str(deployment))

    # The restore keeps the count of the deployment's photos and the undo compares it, so both
    # acts read Media's file (UC-13 V10, D-711).
    assert (restored, deleted_once_restored) == (204, False)
    assert (undone, _is_deleted(journey, deployment)) == (204, True)


def test_a_start_moves_up_to_the_first_photo_although_a_later_one_lost_its_date(
    journey: Journey,
) -> None:
    deployment = _import_three_photos(journey)
    # The clock fell back to 2019 before the third photo, and nothing could rebuild its time.
    with closing(open_file(journey.files.path(Module.MEDIA))) as media:
        media.execute(
            "UPDATE card_medium SET timestamp = ?, time_confirmed = 0, time_unrecoverable = 1"
            " WHERE file_name = 'IMG_0003.JPG'",
            (to_column(dt.datetime(2019, 1, 1, tzinfo=dt.UTC)),),
        )
        media.commit()

    def move_start(start: dt.datetime) -> Response:
        return journey.ask(
            "/field_register/update_deployment",
            deployment=str(deployment),
            change=change(start=start).model_dump(mode="json"),
        )

    refused = move_start(FIRST_PHOTO + dt.timedelta(seconds=1))
    bounds = journey.ask("/media/get_media_time_bounds", deployment=str(deployment)).json()
    moved = move_start(FIRST_PHOTO)

    ((period,),) = journey.register("SELECT period FROM deployment")
    assert refused.json() == {"exception": "DatesExcludeImportedMedia"}
    # Media states the time that decided the refusal, so she knows how far the start may move
    # (UC-13 E6.1, D-664).
    assert dt.datetime.fromisoformat(bounds["first_medium_time"]) == FIRST_PHOTO
    assert moved.status_code == 204
    assert str(to_column(FIRST_PHOTO)) in str(period)


def test_a_period_without_work_that_covers_photos_waits_for_her_confirmation(
    journey: Journey,
) -> None:
    deployment = _import_three_photos(journey)

    def record(first: dt.date, last: dt.date, *, confirmed: bool) -> int:
        return journey.act(
            "/field_register/record_period_without_work",
            deployment=str(deployment),
            period=Period(start=first, end=last).model_dump(mode="json"),
            reason="La cámara se cayó",
            warning_confirmed=confirmed,
        )

    # The three photos date from 20 December, so the first period covers none (UC-13 E12).
    statuses = (
        record(dt.date(2029, 12, 5), dt.date(2029, 12, 8), confirmed=False),
        record(dt.date(2029, 12, 18), dt.date(2029, 12, 22), confirmed=False),
        record(dt.date(2029, 12, 18), dt.date(2029, 12, 22), confirmed=True),
    )

    assert statuses == (204, 409, 204)
    assert journey.register("SELECT COUNT(*) FROM period_without_work") == [(2,)]


def test_a_survey_names_its_members_and_still_opens_once_one_of_them_is_deleted(
    journey: Journey,
) -> None:
    here, gone = str(uuid4()), str(uuid4())
    people = [{"id": here, "display_name": "Freya"}, {"id": gone, "display_name": "Runa"}]
    journey.files.arrange(Module.SYNCHRONISATION, "person", *people)
    survey = SurveyData(
        name="Invented ridge survey",
        period=Period(start=dt.date(2029, 1, 1), end=dt.date(2029, 12, 31)),
        design=SamplingDesign.SYSTEMATIC_RANDOM,
        contributors=tuple(
            ContributorEntry(
                member=PersonId(UUID(member)), typed_name=None, typed_kind=None, role="Field"
            )
            for member in (here, gone)
        ),
    )
    created = journey.act("/field_register/create_survey", survey=survey.model_dump(mode="json"))
    # Runa signed nothing beyond her sign-up, so delete_person takes her (X1 of its contract).
    journey.files.remove(Module.SYNCHRONISATION, "person", gone)
    journey.files.arrange(Module.SYNCHRONISATION, "person_removal", {"id": gone})
    ((survey_id,),) = journey.register("SELECT id FROM survey")

    by_name = journey.ask("/field_register/get_survey_by_name", name="Invented ridge survey")
    opened = journey.client.post(
        "/field_register/get_survey",
        json={"member": str(COORDINATOR), "survey": survey_id},
        headers=HEADERS,
    )

    assert (created, by_name.status_code, opened.status_code) == (204, 200, 200)
    shown = [(item["name"], item["member"]) for item in opened.json()["contributors"]]
    assert shown == [("", gone), ("Freya", here)]
    assert by_name.json() == opened.json()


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


def _changed_sequences(journey: Journey) -> Response:
    """Ask which sequences the card's latest import changed (UC-14 V1.4)."""
    ((visit,),) = journey.register("SELECT id FROM visit WHERE action = 'retrieval'")
    return journey.ask("/media/list_changed_sequences", card_label=CARD_LABEL, visit=str(visit))


def test_a_first_import_lists_its_sequence_as_new_and_answered_by_nobody(journey: Journey) -> None:
    _import_three_photos(journey)
    ((sequence,),) = journey.files.owner_file(Module.MEDIA).rows("SELECT id FROM sequence")

    response = _changed_sequences(journey)

    assert response.status_code == 200
    assert response.json() == [
        {
            "sequence": sequence,
            "gained_or_changed_photos": True,
            "is_new": True,
            "carries_answers": False,
            "authors": [],
        }
    ]


@dataclass(frozen=True)
class AnnotatedElsewhere:
    """What two annotators did to one sequence on another computer.

    Attributes:
        arrivals: The arrivals of the batch, of its two takes and of the answers.
        author: The annotator whose answers count.
        batch: The code of the batch that holds the sequence.
    """

    arrivals: tuple[Arrival, ...]
    author: PersonId
    batch: str


def _annotate_elsewhere(folder: Path, sequence: SequenceId) -> AnnotatedElsewhere:
    """Cut a batch over the sequence on another computer, where two annotators answer.

    The arrival check refuses the second annotator's answers, as it does once her key is revoked.
    """
    with PartitionWorld.open(folder) as world:
        scene = AnswerScene.take(world, held=(sequence,))
        scene.record()
        revoked = take_batch(world, scene.offer)
        world.service.record_sequence_answers(
            revoked.person, revoked.assignment, sequence, scene.answer()
        )
        written = [record for act in world.outbox.appended for record in act]
        ((code,),) = world.rows("SELECT code FROM batch")
    refused = [r.type == "Answer" and r.author == revoked.person for r in written]
    assert any(refused)
    arrivals = tuple(
        arrival(record, minute, Verdict.NOT_COUNTED if refuses else Verdict.COUNTS)
        for minute, (record, refuses) in enumerate(zip(written, refused, strict=True), start=1)
    )
    return AnnotatedElsewhere(arrivals, scene.holder, str(code))


def test_an_answered_sequence_names_its_batch_and_only_the_author_whose_answer_was_accepted(
    data_folder: ModuleFiles, tmp_path: Path
) -> None:
    history = History()
    cards = tmp_path / "cards"
    with _journey_over(data_folder, cards, history) as journey:
        _import_three_photos(journey)
    media = data_folder.owner_file(Module.MEDIA)
    ((card,),) = media.rows("SELECT id FROM card")
    ((sequence,),) = media.rows("SELECT id FROM sequence")
    elsewhere = _annotate_elsewhere(tmp_path / "another", SequenceId(UUID(str(sequence))))
    history.land(*elsewhere.arrivals)

    with _journey_over(data_folder, cards, history) as journey:
        changed = _changed_sequences(journey)
        blocking = journey.ask("/media/list_sequences_blocking_regroup", card=str(card))

    # Media noted both holds from the records, and Annotation's file gave the author and the code
    # through its views (UC-14 V1.4, E12.1; D-1057).
    assert (changed.status_code, blocking.status_code) == (200, 200)
    [shown] = changed.json()
    assert (shown["carries_answers"], shown["authors"]) == (True, [str(elsewhere.author)])
    assert blocking.json() == [
        {"sequence": sequence, "carries_answers": True, "open_batch": elsewhere.batch}
    ]


def _place_at_another_station(journey: Journey) -> DeploymentId:
    """Register a second camera and its deployment at a new station, over the same dates."""
    ((survey,),) = journey.register("SELECT id FROM survey")
    camera = camera_details("CAM 216")
    created = journey.act("/field_register/create_camera", details=camera.model_dump(mode="json"))
    ((camera_id,),) = journey.register("SELECT id FROM camera WHERE identifier = 'CAM 216'")
    placement = new_deployment(
        CameraId(UUID(str(camera_id))),
        frozenset({SurveyId(UUID(str(survey)))}),
        start=PLACED,
        place=NewStation(code="ST23", location_name="Lower ridge", coordinates=NEAR),
    )
    placed = journey.act(
        "/field_register/create_deployment", new_deployment=placement.model_dump(mode="json")
    )
    assert (created, placed) == (204, 204)
    ((deployment,),) = journey.register(
        "SELECT id FROM deployment WHERE camera = ?", str(camera_id)
    )
    return DeploymentId(UUID(str(deployment)))


def _photos(journey: Journey) -> list[str]:
    """Give the identifiers of the card's three photos, in the order of their names."""
    media = journey.files.owner_file(Module.MEDIA)
    return [str(photo) for (photo,) in media.rows("SELECT id FROM card_medium ORDER BY file_name")]


def _move(journey: Journey, *media: str) -> Response:
    """Move media to a deployment at another station, and ask for the result of the move."""
    act = {"media": list(media), "deployment": str(_place_at_another_station(journey))}
    assert journey.act("/media/move_media", **act) == 204
    return journey.ask("/media/get_media_move_result", **act)


def test_the_result_of_a_move_marks_nothing_while_no_dataset_version_holds_the_photo(
    journey: Journey,
) -> None:
    _import_three_photos(journey)
    first, *_ = _photos(journey)

    result = _move(journey, first)

    assert result.status_code == 200
    shown = result.json()
    figures = (shown["source"]["media_count"], shown["target"]["media_count"])
    assert (shown["moved_media"], figures) == (1, (2, 1))
    assert shown["marked_dataset_versions"] == []


def test_the_result_of_a_move_marks_the_dataset_version_that_holds_the_moved_photo(
    journey: Journey,
) -> None:
    deployment = _import_three_photos(journey)
    first, second, third = _photos(journey)
    ((station,),) = journey.register("SELECT station FROM deployment WHERE id = ?", str(deployment))
    # A version saved before the move holds two of the photos at the station where they stood.
    version = str(uuid4())
    held = [
        {"dataset_version": version, "medium": photo, "station_when_saved": station}
        for photo in (first, second)
    ]
    journey.files.arrange(Module.MODELS, "held_medium", *held)
    [evaluation] = journey.files.arrange(Module.MODELS, "evaluation", {"dataset_version": version})

    result = _move(journey, first, third)

    # Models and datasets kept the move and both stations from the records of Media and of the
    # register, and Media read the mark through its view at once (UC-14 V12.3, D-1056, D-1057).
    assert result.status_code == 200
    assert result.json()["marked_dataset_versions"] == [
        {
            "dataset_version": version,
            "evaluations": [evaluation],
            "media_now_elsewhere": [first],
        }
    ]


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


_SPECIES: Final = ObservationFieldId(UUID("0190f2a4-7c3e-7d1a-9b2c-3d4e5f6071c1"))
"""The one field that the partition of the night test asks."""


def test_a_card_with_night_photos_raises_the_night_share_of_the_running_core(
    journey: Journey,
) -> None:
    deployment, visit = _register_the_retrieval(journey)
    card = journey.cards / CARD_LABEL
    (card / "DCIM" / "100MEDIA").mkdir(parents=True)
    # The station stands near the equator and the camera five hours behind UTC, so 22:00 is night.
    for number, taken in enumerate(("2029:12:20 22:00:00", "2029:12:21 12:00:00"), start=1):
        content = photo("JPEG", tags=exif(taken))
        (card / "DCIM" / "100MEDIA" / f"IMG_{number:04}.JPG").write_bytes(content)

    imported = journey.act("/media/import_card", confirmation=_confirmation(card, visit))

    result = journey.ask("/media/get_card_import_result", card_label=CARD_LABEL, visit=str(visit))
    assert (imported, result.json()["night_share"]) == (204, 0.5)
    # UC-06 main.2: the batches of the deployment count the marks that the import wrote.
    scope = level_scope(ScopeLevel.DEPLOYMENTS, deployments=frozenset({deployment}))
    arrange_species_field(journey.files, _SPECIES)
    request = request_of(scope, frozenset({_SPECIES}))
    proposal = journey.ask(
        "/annotation/get_partition_proposal",
        lock="0190f2a4-7c3e-7d1a-9b2c-3d4e5f6071d1",
        request=request.model_dump(mode="json"),
    )
    assert proposal.status_code == 200, proposal.text
    assert [batch["night_share"] for batch in proposal.json()["batches"]] == [0.5]
