"""Tests of the core's start: its data folder, its launch key and its socket (S9 of D-1061)."""

import datetime as dt
import io
import json
import os
import threading
import uuid
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, Final, cast

import pytest
import requests

from pacha.desktop_shell.domain import OutsideFacts
from pacha.local_api import __main__ as start
from pacha.local_api import core
from pacha.local_api.core import (
    BEFORE_SYNCHRONISATION,
    Core,
    CoreThread,
    NoRecordFileRead,
    NoStoreSignedIn,
    NoTrustedTime,
    ViewReadings,
)
from pacha.local_api.launch_key import LaunchKey
from pacha.local_api.media_stand_ins import (
    BackupPlacesNotBuilt,
    MediaCloudNotBuilt,
    MediaPartsNotBuilt,
)
from pacha.local_api.stand_ins import (
    AnnotationPartsNotBuilt,
    EpicollectNotBuilt,
    FieldRegisterPartsNotBuilt,
    ModelsPartsNotBuilt,
    PendingWorkNotBuilt,
    SearchNotBuilt,
    SecretPlacesNotBuilt,
)
from pacha.shared_kernel.dtos import PartitionScope, SequenceAnswer, UnsavedWork
from pacha.shared_kernel.enumerations import (
    BatchKind,
    FolderKind,
    RestartReason,
    Role,
    ScopeLevel,
    TaskKind,
    VisitAction,
)
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    BackupPlaceId,
    CameraId,
    CardId,
    DeploymentId,
    EpicollectEntryId,
    FieldOfASequenceId,
    MediaId,
    ModelId,
    PartitionLockId,
    PersonId,
    SequenceId,
    StationId,
    SurveyId,
    TaskId,
    VisitId,
)
from pacha.shared_kernel.records import new_record_id
from pacha.shared_kernel.values import ArrivalKey
from pacha.shared_kernel.views import OwnerFile, PeopleView
from pacha.synchronisation.ports import CloudStoreError, TimeSourceError
from tests.support.partition_data import request_of
from tests.support.records import sample_record

if TYPE_CHECKING:
    from pacha.media.card_files import CardFile
    from pacha.media.domain import BackupPlace, ProtectedPassword
    from pacha.shared_kernel.dtos import ImportRequest, ModelToImport
    from pacha.shared_kernel.values import Fingerprint

THE_KEY: Final = "a-key-made-by-the-window-at-launch-0123456789"
WAIT_SECONDS: Final = 30
# Each act of the cloud store's port, with an invented organisation's folder, so that a store
# without a sign-in is shown to refuse all seven.
FOLDER: Final = "PACHA · Invented Camera Group"
STORE_ACTS: Final[dict[str, Callable[[NoStoreSignedIn], object]]] = {
    "write_file": lambda store: store.write_file(f"{FOLDER}/person.json", b"{}"),
    "read_file": lambda store: store.read_file(f"{FOLDER}/person.json"),
    "list_files": lambda store: store.list_files(FOLDER),
    "remove_file": lambda store: store.remove_file(f"{FOLDER}/person.json"),
    "make_folder": lambda store: store.make_folder(FOLDER),
    "make_folders": lambda store: store.make_folders(FOLDER, ["shared", "coordinators"]),
    "remove_folder": lambda store: store.remove_folder(FOLDER),
}


def test_the_data_folder_comes_from_its_variable(tmp_path: Path) -> None:
    folder = start.data_folder({"PACHA_DATA_DIR": str(tmp_path)})

    assert folder == tmp_path


@pytest.mark.parametrize("environment", [{}, {"PACHA_DATA_DIR": ""}])
def test_a_start_without_a_data_folder_is_refused(environment: dict[str, str]) -> None:
    with pytest.raises(start.StartError, match="PACHA_DATA_DIR"):
        start.data_folder(environment)


def test_the_key_is_the_first_line_without_its_end() -> None:
    key = start.read_launch_key(io.StringIO(f"{THE_KEY}\r\nmore"))

    assert key.matches(THE_KEY)


def test_a_start_without_a_key_is_refused() -> None:
    with pytest.raises(start.StartError, match="key"):
        start.read_launch_key(io.StringIO(""))


def test_main_answers_2_without_its_data_folder(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv("PACHA_DATA_DIR", raising=False)
    monkeypatch.setattr("sys.stdin", io.StringIO(f"{THE_KEY}\n"))

    status = start.main()

    assert status == 2
    assert "PACHA_DATA_DIR" in capsys.readouterr().err


def test_serve_reports_a_listening_port_and_stops_at_the_end_of_its_input(
    data_folder: Path,
) -> None:
    reading, writing = os.pipe()
    port_out = io.StringIO()
    with os.fdopen(reading, encoding="utf-8") as window_in:
        server = threading.Thread(
            target=start.serve, args=(LaunchKey(THE_KEY), data_folder, port_out, window_in)
        )
        server.start()
        port = _port_once_written(port_out)
        refused = requests.post(
            f"http://127.0.0.1:{port}/desktop_shell/download_new_version", timeout=WAIT_SECONDS
        )
        os.close(writing)
        server.join(timeout=WAIT_SECONDS)

    assert refused.status_code == 401
    assert not server.is_alive()


def _port_once_written(port_out: io.StringIO) -> int:
    for _ in range(WAIT_SECONDS * 100):
        written = port_out.getvalue()
        if written.endswith("\n"):
            port: int = json.loads(written)["port"]
            return port
        threading.Event().wait(0.01)
    message = "the core reported no port"
    raise AssertionError(message)


def test_the_empty_history_counts_nothing_and_files_nothing() -> None:
    history = NoRecordFileRead()

    stamp = dt.datetime(2030, 1, 7, tzinfo=dt.UTC)
    checkpoint = ArrivalKey(stamp=stamp, record=new_record_id(stamp))

    assert history.count_through(checkpoint) == 0
    with pytest.raises(RuntimeError, match="no shared folder"):
        history.folder_of(sample_record())


def test_a_core_that_fails_to_open_stops_its_thread() -> None:
    def failing() -> Core:
        message = "the disk refused the file"
        raise OSError(message)

    before = set(threading.enumerate())

    with pytest.raises(OSError, match="refused"):
        CoreThread(failing)

    left = [thread.name for thread in set(threading.enumerate()) - before if thread.is_alive()]
    assert [name for name in left if name.startswith("pacha-core")] == []


def test_the_empty_history_gives_no_arrival() -> None:
    assert not list(NoRecordFileRead().after(None))


def test_a_running_pacha_reads_the_history_that_the_exchange_keeps() -> None:
    assert BEFORE_SYNCHRONISATION.arrived is None
    assert BEFORE_SYNCHRONISATION.waiting is None


def test_no_time_is_trusted_before_an_organisation_exists() -> None:
    with pytest.raises(TimeSourceError, match="organisation"):
        NoTrustedTime().now()


# Each method of the three ports of Annotation that no adapter serves yet, with invented values.
PERSON: Final = PersonId(uuid.UUID("0190f2a4-7c3e-7d1a-9b2c-3d4e5f6071b0"))
SEQUENCE: Final = SequenceId(uuid.UUID("0190f2a4-7c3e-7d1a-9b2c-3d4e5f6071b1"))
LOCK: Final = PartitionLockId(uuid.UUID("0190f2a4-7c3e-7d1a-9b2c-3d4e5f6071b2"))
SCOPE: Final = PartitionScope(
    kind=BatchKind.ANNOTATION,
    level=ScopeLevel.SURVEY,
    survey=SurveyId(uuid.UUID("0190f2a4-7c3e-7d1a-9b2c-3d4e5f6071b3")),
    stations=frozenset(),
    deployments=frozenset(),
    prioritised_set=None,
    batches=frozenset(),
)
MARKED_AT: Final = dt.datetime(2030, 1, 7, tzinfo=dt.UTC)
ANSWER: Final = SequenceAnswer(
    sequence=SEQUENCE,
    track_answers=(),
    blank=True,
    marked_camera_setup=False,
    raised_counts=(),
    comment=None,
    time_on_screen=dt.timedelta(seconds=4),
    second_look_confirmed=False,
)
WORK: Final = UnsavedWork(tracks=(), track_answers=(), chosen_value=None)
UNBUILT_ACTS: Final[dict[str, Callable[[AnnotationPartsNotBuilt], object]]] = {
    "sequences_of": lambda parts: parts.sequences_of(SCOPE),
    "survey_code": lambda parts: parts.survey_code(SurveyId(uuid.uuid4())),
    "last_marked": lambda parts: parts.last_marked(LOCK),
    "mark_alive": lambda parts: parts.mark_alive(LOCK, MARKED_AT),
    "drop_tracks": lambda parts: parts.drop_tracks(PERSON, SEQUENCE),
    "keep_answers": lambda parts: parts.keep_answers(PERSON, SEQUENCE, ANSWER),
    "drop_proposal": lambda parts: parts.drop_proposal(PERSON, LOCK),
    "keep_work": lambda parts: parts.keep_work(PERSON, FieldOfASequenceId(uuid.uuid4()), WORK),
    "open_work": lambda parts: parts.open_work(AssignmentId(uuid.uuid4())),
    "facts_of": lambda parts: parts.facts_of([SEQUENCE]),
    "model_untested": lambda parts: parts.model_untested(request_of(SCOPE, frozenset())),
    "keep_batch_size": lambda parts: parts.keep_batch_size(PERSON, BatchKind.ANNOTATION, 100),
    "last_batch_size": lambda parts: parts.last_batch_size(PERSON, BatchKind.REVIEW),
}


@pytest.mark.parametrize("act", UNBUILT_ACTS.values(), ids=UNBUILT_ACTS.keys())
def test_every_part_of_annotation_without_an_adapter_answers_as_not_built(
    act: Callable[[AnnotationPartsNotBuilt], object],
) -> None:
    with pytest.raises(NotImplementedError, match="no adapter serves"):
        act(AnnotationPartsNotBuilt())


# The stand-ins never read their arguments, so an unchecked model, card file and request serve.
TO_IMPORT: Final = cast("ModelToImport", object())
A_FILE: Final = cast("CardFile", object())
A_PLACE: Final = cast("BackupPlace", object())
A_PASSWORD: Final = cast("ProtectedPassword", object())
A_FINGERPRINT: Final = cast("Fingerprint", object())
A_REQUEST: Final = cast("ImportRequest", object())
PLACE: Final = BackupPlaceId(uuid.UUID("0190f2a4-7c3e-7d1a-9b2c-3d4e5f6071b7"))
LOCATION: Final = "/media/invented-backup-disk"
MODEL: Final = ModelId(uuid.UUID("0190f2a4-7c3e-7d1a-9b2c-3d4e5f6071b3"))
MEDIUM: Final = MediaId(uuid.UUID("0190f2a4-7c3e-7d1a-9b2c-3d4e5f6071b4"))
VISIT: Final = VisitId(uuid.UUID("0190f2a4-7c3e-7d1a-9b2c-3d4e5f6071b5"))
DEPLOYED: Final = DeploymentId(uuid.UUID("0190f2a4-7c3e-7d1a-9b2c-3d4e5f6071b6"))
STATION: Final = StationId(uuid.UUID("0190f2a4-7c3e-7d1a-9b2c-3d4e5f6071b8"))
ENTRY: Final = EpicollectEntryId("invented-entry")
OUTSIDE_PARTS: Final[dict[str, Callable[[], object]]] = {
    "check_runnable": lambda: ModelsPartsNotBuilt().check_runnable(TO_IMPORT),
    "weights_size": lambda: ModelsPartsNotBuilt().weights_size(TO_IMPORT),
    "store_weights": lambda: ModelsPartsNotBuilt().store_weights(TO_IMPORT),
    "last_download": lambda: ModelsPartsNotBuilt().last_download(TO_IMPORT),
    "categories_of": lambda: ModelsPartsNotBuilt().categories_of(TO_IMPORT),
    "remove_file of weights": lambda: ModelsPartsNotBuilt().remove_file(MODEL),
    "may_delete": lambda: ModelsPartsNotBuilt().may_delete(PERSON),
    "file_exists": lambda: ModelsPartsNotBuilt().file_exists(MODEL),
    "free_space": lambda: MediaPartsNotBuilt().free_space(),
    "copy_file": lambda: MediaPartsNotBuilt().copy_file(A_FILE, "CARD01"),
    "holds": lambda: MediaPartsNotBuilt().holds(MEDIUM),
    "remove_file of a medium": lambda: MediaPartsNotBuilt().remove_file(MEDIUM),
    "read": lambda: MediaPartsNotBuilt().read(MEDIUM),
    "receive_file": lambda: MediaPartsNotBuilt().receive_file(MEDIUM, b"photo"),
    "get_visit": lambda: MediaPartsNotBuilt().get_visit(VISIT),
    "get_deployment": lambda: MediaPartsNotBuilt().get_deployment(VISIT),
    "get_visits": lambda: MediaPartsNotBuilt().get_visits(DEPLOYED),
    "find_station": lambda: MediaPartsNotBuilt().find_station("ST03"),
    "taking_out": lambda: MediaPartsNotBuilt().taking_out(DEPLOYED, CardId(uuid.uuid4())),
    "get_visits_by_id": lambda: MediaPartsNotBuilt().get_visits_by_id(DEPLOYED),
    "find_visits": lambda: MediaPartsNotBuilt().find_visits(StationId(uuid.uuid4()), None),
    "find_deployment": lambda: MediaPartsNotBuilt().find_deployment(DEPLOYED),
    "survey_name_of": lambda: MediaPartsNotBuilt().survey_name_of(DEPLOYED),
    "get_camera": lambda: MediaPartsNotBuilt().get_camera(DEPLOYED),
    "entry_control_photos": lambda: MediaPartsNotBuilt().entry_control_photos(DEPLOYED),
    "arrival_photo_tolerance": lambda: MediaPartsNotBuilt().arrival_photo_tolerance(),
    "classification_of": lambda: MediaPartsNotBuilt().classification_of(CardId(uuid.uuid4())),
    "import_task_of": lambda: MediaPartsNotBuilt().import_task_of("CARD01"),
    "copy_file to the cloud": lambda: MediaCloudNotBuilt().copy_file(
        A_FILE, "CARD01", FolderKind.SHARED_FOLDER
    ),
    "free_space of the cloud": lambda: MediaCloudNotBuilt().free_space(),
    "restore_file": lambda: MediaCloudNotBuilt().restore_file(
        MEDIUM, b"", FolderKind.SHARED_FOLDER
    ),
    "hash_of": lambda: MediaCloudNotBuilt().hash_of(MEDIUM, FolderKind.COORDINATORS_FOLDER),
    "reachable": lambda: MediaCloudNotBuilt().reachable(),
    "fetch": lambda: MediaCloudNotBuilt().fetch(MEDIUM),
    "keep_location": lambda: BackupPlacesNotBuilt().keep_location(A_PLACE, LOCATION),
    "keep_password": lambda: BackupPlacesNotBuilt().keep_password("invented words"),
    "free_space of a place": lambda: BackupPlacesNotBuilt().free_space(PLACE),
    "copy_and_check": lambda: BackupPlacesNotBuilt().copy_and_check(PLACE, MEDIUM, b"", None),
    "check_copy": lambda: BackupPlacesNotBuilt().check_copy(PLACE, MEDIUM, A_FINGERPRINT, None),
    "lock_coordinators_part": lambda: BackupPlacesNotBuilt().lock_coordinators_part(
        PLACE, A_PASSWORD
    ),
    "remove_listed_files": lambda: BackupPlacesNotBuilt().remove_listed_files(
        PLACE, {MEDIUM}, [A_PASSWORD]
    ),
    "restore_record_files": lambda: BackupPlacesNotBuilt().restore_record_files(None, None),
    "connected": lambda: BackupPlacesNotBuilt().connected(PLACE),
    "problem": lambda: BackupPlacesNotBuilt().problem(LOCATION),
    "opens_coordinators_part": lambda: BackupPlacesNotBuilt().opens_coordinators_part(
        PLACE, "invented words"
    ),
    "read_file from a place": lambda: BackupPlacesNotBuilt().read_file(PLACE, MEDIUM, A_PASSWORD),
    "check_access": lambda: EpicollectNotBuilt().check_access("invented-id", "invented-secret"),
    "find_entry": lambda: EpicollectNotBuilt().find_entry(
        CameraId(uuid.uuid4()), STATION, dt.date(2030, 1, 7), VisitAction.REVISION
    ),
    "read_entries": lambda: EpicollectNotBuilt().read_entries(A_REQUEST),
    "read_questions": lambda: EpicollectNotBuilt().read_questions(None),
    "has_entry": lambda: EpicollectNotBuilt().has_entry(ENTRY),
    "read_entries_of_station": lambda: EpicollectNotBuilt().read_entries_of_station(
        STATION, None, None
    ),
    "read_chosen_entries": lambda: EpicollectNotBuilt().read_chosen_entries({ENTRY}),
    "keep_secret": lambda: SecretPlacesNotBuilt().keep_secret("invented-id", "invented-secret"),
    "replace_secret": lambda: SecretPlacesNotBuilt().replace_secret(
        "invented-id", "invented-secret"
    ),
    "remove_secret": lambda: SecretPlacesNotBuilt().remove_secret(),
    "keep_private_values": lambda: SecretPlacesNotBuilt().keep_private_values(
        None, ("ST41", None), [], []
    ),
}


@pytest.mark.parametrize("act", OUTSIDE_PARTS.values(), ids=OUTSIDE_PARTS.keys())
def test_every_outside_part_without_an_adapter_answers_as_not_built(
    act: Callable[[], object],
) -> None:
    with pytest.raises(NotImplementedError, match="no adapter serves"):
        act()


@pytest.mark.parametrize("act", STORE_ACTS.values(), ids=STORE_ACTS.keys())
def test_every_act_on_the_store_fails_before_anyone_signs_in(
    act: Callable[[NoStoreSignedIn], object],
) -> None:
    with pytest.raises(CloudStoreError, match=f"no storage is signed in.*{FOLDER}"):
        act(NoStoreSignedIn())


def test_no_view_names_an_act_that_restarts_a_retry_yet(data_folder: Path) -> None:
    readings = ViewReadings(PeopleView(OwnerFile.of(data_folder, Module.SYNCHRONISATION)))
    stopped = dt.datetime(2030, 1, 7, tzinfo=dt.UTC)

    reason = readings.event_since(TaskId(uuid.uuid4()), TaskKind.IMPORT, stopped)

    assert reason is None


def test_a_reading_of_the_table_names_the_act_for_its_kind_of_task(
    data_folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    erased: dict[TaskId, dt.datetime] = {}

    def file_erased(task: TaskId, since: dt.datetime) -> RestartReason | None:
        erased[task] = since
        return RestartReason.FILE_ERASED

    monkeypatch.setattr(core, "RESTARTING_ACTS", {TaskKind.UPLOAD: file_erased})
    readings = ViewReadings(PeopleView(OwnerFile.of(data_folder, Module.SYNCHRONISATION)))
    task, stopped = TaskId(uuid.uuid4()), dt.datetime(2030, 1, 7, tzinfo=dt.UTC)

    reasons = (
        readings.event_since(task, TaskKind.UPLOAD, stopped),
        readings.event_since(task, TaskKind.IMPORT, stopped),
    )

    assert reasons == (RestartReason.FILE_ERASED, None)
    assert erased == {task: stopped}


# The reads that no view serves yet: three of the Field register's ports and one of each of the
# shell's two views.
UNREAD: Final[dict[str, Callable[[Path], object]]] = {
    "current": lambda _: FieldRegisterPartsNotBuilt().current(),
    "is_imported": lambda _: FieldRegisterPartsNotBuilt().is_imported(CardId(uuid.uuid4())),
    "last_confirmed_time": lambda _: FieldRegisterPartsNotBuilt().last_confirmed_time(
        DeploymentId(uuid.uuid4())
    ),
    "pending_of": lambda folder: PendingWorkNotBuilt(folder).pending_of(PERSON, Role.ANNOTATOR),
    "names_containing": lambda folder: SearchNotBuilt(folder).names_containing(
        "río", {Role.COORDINATOR}
    ),
}


@pytest.mark.parametrize("read", UNREAD.values(), ids=UNREAD.keys())
def test_every_read_that_no_view_serves_answers_as_not_built(
    read: Callable[[Path], object], data_folder: Path
) -> None:
    with pytest.raises(NotImplementedError, match="no adapter serves"):
        read(data_folder)


@pytest.mark.parametrize("kind", list(TaskKind))
def test_no_view_gives_the_outside_facts_of_a_task_yet(data_folder: Path, kind: TaskKind) -> None:
    readings = ViewReadings(PeopleView(OwnerFile.of(data_folder, Module.SYNCHRONISATION)))

    facts = readings.facts_of(TaskId(uuid.uuid4()), kind)

    assert facts == OutsideFacts(None, None, None)


def test_a_reading_of_the_facts_table_gives_the_facts_of_its_kind_of_task(
    data_folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    upload = OutsideFacts("Invented Camera Group", 2.5, 3_000_000)
    asked: list[TaskId] = []

    def facts_of_upload(task: TaskId) -> OutsideFacts:
        asked.append(task)
        return upload

    monkeypatch.setattr(core, "FACTS_OF_TASKS", {TaskKind.UPLOAD: facts_of_upload})
    readings = ViewReadings(PeopleView(OwnerFile.of(data_folder, Module.SYNCHRONISATION)))
    task = TaskId(uuid.uuid4())

    facts = (readings.facts_of(task, TaskKind.UPLOAD), readings.facts_of(task, TaskKind.IMPORT))

    assert facts == (upload, OutsideFacts(None, None, None))
    assert asked == [task]


def test_the_finished_runs_of_an_evaluation_answer_as_not_built(data_folder: Path) -> None:
    readings = ViewReadings(PeopleView(OwnerFile.of(data_folder, Module.SYNCHRONISATION)))

    with pytest.raises(NotImplementedError, match="finished runs of an evaluation"):
        readings.time_of_finished_runs(TaskId(uuid.uuid4()))
