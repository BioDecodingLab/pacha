"""Tests of the core's start: its data folder, its launch key and its socket (S9 of D-1061)."""

import base64
import datetime as dt
import hashlib
import io
import json
import os
import sys
import threading
import uuid
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, Final, cast

import pytest
import requests

from pacha.desktop_shell.domain import OutsideFacts, Version
from pacha.desktop_shell.release_key import PUBLIC_HALF_VARIABLE
from pacha.desktop_shell.releases import RECORD_FILE
from pacha.local_api import __main__ as start
from pacha.local_api import core
from pacha.local_api.core import (
    BEFORE_SYNCHRONISATION,
    Core,
    CoreThread,
    NoRecordFileRead,
    ViewReadings,
)
from pacha.local_api.launch_key import LaunchKey
from pacha.local_api.no_store_signed_in import NoStoreSignedIn
from pacha.local_api.no_trusted_time import NoTrustedTime
from pacha.local_api.outside import REPLACED_SERVICES_VARIABLE, OutsideServices
from pacha.local_api.stand_ins import (
    ModelsPartsNotBuilt,
    PendingWorkNotBuilt,
    SearchNotBuilt,
)
from pacha.shared_kernel.enumerations import (
    RestartReason,
    Role,
    TaskKind,
)
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import (
    ModelId,
    PersonId,
    TaskId,
)
from pacha.shared_kernel.records import new_record_id
from pacha.shared_kernel.values import ArrivalKey
from pacha.shared_kernel.views import OwnerFile, PeopleView
from pacha.synchronisation.adapters.clock import TIME_SERVERS
from pacha.synchronisation.adapters.notaries import PACHA_NOTARIES
from pacha.synchronisation.ports import CloudStoreError, TimeSourceError
from tests.support.clock import FakeClock
from tests.support.outside import NO_OUTSIDE
from tests.support.records import sample_record
from tests.support.releases import OTHER_KEY, InventedReleaseKey, Release, release

if TYPE_CHECKING:
    from pacha.shared_kernel.dtos import ModelToImport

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


def test_the_running_version_comes_from_the_variable_that_the_window_sets() -> None:
    assert start.VERSION_VARIABLE == "PACHA_VERSION"
    assert start.running_version({"PACHA_VERSION": "1.1"}) == Version(1, 1)
    assert start.running_version({"PACHA_VERSION": "2.4.1"}) == Version(2, 4, 1)


@pytest.mark.parametrize("environment", [{}, {"PACHA_VERSION": ""}])
def test_a_core_that_no_window_started_counts_as_the_first_version(
    environment: dict[str, str],
) -> None:
    assert start.running_version(environment) == Version(0)


def test_a_candidate_runs_as_the_numbers_before_its_pre_release_part() -> None:
    assert start.running_version({"PACHA_VERSION": "1.0.0-rc.1"}) == Version(1, 0, 0)


@pytest.mark.parametrize("text", ["latest", "1.x", "v1.1", "-rc.1", "1.1.1.1"])
def test_a_start_with_a_version_that_is_none_is_refused(text: str) -> None:
    with pytest.raises(start.StartError, match="PACHA_VERSION"):
        start.running_version({"PACHA_VERSION": text})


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


def _start_with_a_missing_file_of_services(
    monkeypatch: pytest.MonkeyPatch, folder: Path
) -> list[OutsideServices]:
    """Arrange ``main`` with a missing file of replaced services, and record what it serves."""
    monkeypatch.setenv("PACHA_DATA_DIR", str(folder))
    monkeypatch.setenv(REPLACED_SERVICES_VARIABLE, str(folder / "missing.json"))
    monkeypatch.setattr("sys.stdin", io.StringIO(f"{THE_KEY}\n"))
    served: list[OutsideServices] = []
    monkeypatch.setattr(start, "_keep_log", lambda _folder: None)
    monkeypatch.setattr(start, "serve", lambda *arguments: served.append(arguments[4]))
    return served


def test_the_packed_core_serves_the_release_s_services_although_a_file_is_named(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    # PyInstaller marks the program of an installation as frozen.
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    served = _start_with_a_missing_file_of_services(monkeypatch, tmp_path)

    status = start.main()

    assert status == 0
    assert [outside.notaries for outside in served] == [PACHA_NOTARIES]
    assert [len(outside.time.outside) for outside in served] == [len(TIME_SERVERS)]


def test_main_hands_serve_the_version_that_the_window_set(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("PACHA_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("PACHA_VERSION", "1.1.2")
    monkeypatch.setattr("sys.stdin", io.StringIO(f"{THE_KEY}\n"))
    monkeypatch.setattr(start, "_keep_log", lambda _folder: None)
    served: list[object] = []
    monkeypatch.setattr(start, "serve", lambda *arguments: served.append(arguments[5]))

    status = start.main()

    assert (status, served) == (0, [Version(1, 1, 2)])


def test_main_answers_2_when_the_window_gave_no_version_that_it_can_read(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("PACHA_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("PACHA_VERSION", "latest")
    monkeypatch.setattr("sys.stdin", io.StringIO(f"{THE_KEY}\n"))

    status = start.main()

    assert status == 2
    assert "PACHA_VERSION" in capsys.readouterr().err


def test_a_core_from_the_source_answers_2_when_its_file_of_services_is_missing(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delattr(sys, "frozen", raising=False)
    served = _start_with_a_missing_file_of_services(monkeypatch, tmp_path)

    status = start.main()

    assert status == 2
    assert not served
    assert REPLACED_SERVICES_VARIABLE in capsys.readouterr().err


def test_serve_reports_a_listening_port_and_stops_at_the_end_of_its_input(
    data_folder: Path,
) -> None:
    reading, writing = os.pipe()
    port_out = io.StringIO()
    with os.fdopen(reading, encoding="utf-8") as window_in:
        server = threading.Thread(
            target=start.serve,
            args=(LaunchKey(THE_KEY), data_folder, port_out, window_in, NO_OUTSIDE),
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


def test_serve_starts_a_clock_that_ticks_once_a_minute(
    data_folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Without its clock the installed core never synchronises by itself. The clock ticks once a
    # minute, and each tick lets ExchangeTimer start the exchange that is due (UC-10 V1, D-583).
    ticks_asked: list[dt.timedelta | None] = []
    real_thread = CoreThread

    def spy(open_core: Callable[[], Core], ticks: dt.timedelta | None = None) -> CoreThread:
        ticks_asked.append(ticks)
        return real_thread(open_core, ticks)

    monkeypatch.setattr(start, "CoreThread", spy)
    reading, writing = os.pipe()
    port_out = io.StringIO()
    with os.fdopen(reading, encoding="utf-8") as window_in:
        server = threading.Thread(
            target=start.serve,
            args=(LaunchKey(THE_KEY), data_folder, port_out, window_in, NO_OUTSIDE),
        )
        server.start()
        # The core thread exists once the port is written, so the spy has seen its clock.
        _port_once_written(port_out)
        os.close(writing)
        server.join(timeout=WAIT_SECONDS)

    assert ticks_asked == [dt.timedelta(minutes=1)]
    assert not server.is_alive()


def _people(data_folder: Path) -> PeopleView:
    # No test of this file arranges a grant, so the clock never decides a reading.
    return PeopleView(OwnerFile.of(data_folder, Module.SYNCHRONISATION), FakeClock())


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


@pytest.mark.parametrize("read", [NoTrustedTime.now, NoTrustedTime.marked_now, NoTrustedTime.check])
def test_now_marked_now_and_check_each_refuse_before_a_key_or_without_a_storage(
    read: Callable[[NoTrustedTime], object],
) -> None:
    with pytest.raises(TimeSourceError, match="holds a key, or in a core that reaches no storage"):
        read(NoTrustedTime())


# An invented person, whom the calls of the stand-ins below name.
PERSON: Final = PersonId(uuid.UUID("0190f2a4-7c3e-7d1a-9b2c-3d4e5f6071b0"))
# The stand-ins never read their arguments, so an unchecked model serves.
TO_IMPORT: Final = cast("ModelToImport", object())
MODEL: Final = ModelId(uuid.UUID("0190f2a4-7c3e-7d1a-9b2c-3d4e5f6071b3"))
OUTSIDE_PARTS: Final[dict[str, Callable[[], object]]] = {
    "check_runnable": lambda: ModelsPartsNotBuilt().check_runnable(TO_IMPORT),
    "weights_size": lambda: ModelsPartsNotBuilt().weights_size(TO_IMPORT),
    "store_weights": lambda: ModelsPartsNotBuilt().store_weights(TO_IMPORT),
    "last_download": lambda: ModelsPartsNotBuilt().last_download(TO_IMPORT),
    "categories_of": lambda: ModelsPartsNotBuilt().categories_of(TO_IMPORT),
    "remove_file of weights": lambda: ModelsPartsNotBuilt().remove_file(MODEL),
    "may_delete": lambda: ModelsPartsNotBuilt().may_delete(PERSON),
    "file_exists": lambda: ModelsPartsNotBuilt().file_exists(MODEL),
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
    readings = ViewReadings(_people(data_folder))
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
    readings = ViewReadings(_people(data_folder))
    task, stopped = TaskId(uuid.uuid4()), dt.datetime(2030, 1, 7, tzinfo=dt.UTC)

    reasons = (
        readings.event_since(task, TaskKind.UPLOAD, stopped),
        readings.event_since(task, TaskKind.IMPORT, stopped),
    )

    assert reasons == (RestartReason.FILE_ERASED, None)
    assert erased == {task: stopped}


# The reads that no view serves yet: one of each of the shell's two views.
UNREAD: Final[dict[str, Callable[[Path], object]]] = {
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
    readings = ViewReadings(_people(data_folder))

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
    readings = ViewReadings(_people(data_folder))
    task = TaskId(uuid.uuid4())

    facts = (readings.facts_of(task, TaskKind.UPLOAD), readings.facts_of(task, TaskKind.IMPORT))

    assert facts == (upload, OutsideFacts(None, None, None))
    assert asked == [task]


def test_the_finished_runs_of_an_evaluation_answer_as_not_built(data_folder: Path) -> None:
    readings = ViewReadings(_people(data_folder))

    with pytest.raises(NotImplementedError, match="finished runs of an evaluation"):
        readings.time_of_finished_runs(TaskId(uuid.uuid4()))


# The window's question at each start: which downloaded version may install now ---------------


def _keep_a_download(data: Path, made: Release) -> Path:
    """Arrange what a finished download leaves in the data folder."""
    where = data / "updates" / str(made.record.version)
    where.mkdir(parents=True)
    (where / made.record.package).write_bytes(made.package)
    (where / RECORD_FILE).write_bytes(made.file)
    return where


def _ask_which_version_installs(
    monkeypatch: pytest.MonkeyPatch, data: Path, *, running: str, public_half: str
) -> tuple[int, str]:
    monkeypatch.setenv("PACHA_DATA_DIR", str(data))
    monkeypatch.setenv("PACHA_VERSION", running)
    monkeypatch.setenv(PUBLIC_HALF_VARIABLE, public_half)
    # The question never reads the launch key, so a closed input would stop a core that did.
    monkeypatch.setattr("sys.stdin", io.StringIO(""))
    monkeypatch.setattr(start, "_keep_log", lambda _folder: None)
    out = io.StringIO()
    monkeypatch.setattr("sys.stdout", out)

    return start.main([start.READY_UPDATE_FLAG]), out.getvalue()


def test_the_core_names_the_downloaded_version_that_the_release_key_signed(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    key = InventedReleaseKey()
    made = release("1.1", signed_by=key)
    where = _keep_a_download(tmp_path, made)

    status, written = _ask_which_version_installs(
        monkeypatch, tmp_path, running="1.0", public_half=key.public_half()
    )

    assert status == 0
    assert json.loads(written) == {
        "version": "1.1",
        "package": str(where / made.record.package),
        "size": len(made.package),
        "sha512": base64.b64encode(hashlib.sha512(made.package).digest()).decode("ascii"),
    }


def test_the_core_names_nothing_when_the_window_handed_it_no_half(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _keep_a_download(tmp_path, release("1.1"))

    status, written = _ask_which_version_installs(
        monkeypatch, tmp_path, running="1.0", public_half=""
    )

    assert (status, json.loads(written)) == (0, {})


def test_the_core_names_nothing_when_the_download_is_signed_by_another_key(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _keep_a_download(tmp_path, release("1.1", signed_by=OTHER_KEY))

    status, written = _ask_which_version_installs(
        monkeypatch, tmp_path, running="1.0", public_half=InventedReleaseKey().public_half()
    )

    assert (status, json.loads(written)) == (0, {})


def test_the_question_removes_the_download_that_the_running_version_caught_up_with(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    key = InventedReleaseKey()
    caught_up = _keep_a_download(tmp_path, release("1.0", signed_by=key))
    newer = _keep_a_download(tmp_path, release("1.1", signed_by=key))

    _status, written = _ask_which_version_installs(
        monkeypatch, tmp_path, running="1.0", public_half=key.public_half()
    )

    assert not caught_up.exists()
    assert newer.is_dir()
    assert json.loads(written)["version"] == "1.1"


def test_the_core_names_nothing_when_no_version_was_downloaded(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    status, written = _ask_which_version_installs(
        monkeypatch, tmp_path, running="1.0", public_half=InventedReleaseKey().public_half()
    )

    assert (status, json.loads(written)) == (0, {})


def test_the_question_answers_2_without_its_data_folder(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv("PACHA_DATA_DIR", raising=False)

    status = start.main([start.READY_UPDATE_FLAG])

    assert status == 2
    assert "PACHA_DATA_DIR" in capsys.readouterr().err


def test_main_answers_2_to_an_argument_that_it_does_not_know(
    capsys: pytest.CaptureFixture[str],
) -> None:
    status = start.main(["--install-everything"])

    assert status == 2
    assert "--install-everything" in capsys.readouterr().err


def test_main_logs_the_version_that_starts(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    monkeypatch.setenv("PACHA_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("PACHA_VERSION", "1.1.2")
    monkeypatch.setattr("sys.stdin", io.StringIO(f"{THE_KEY}\n"))
    monkeypatch.setattr(start, "_keep_log", lambda _folder: None)
    monkeypatch.setattr(start, "serve", lambda *_arguments: None)

    with caplog.at_level("INFO", logger="pacha.local_api.start"):
        start.main()

    assert "PACHA 1.1.2 starts its core" in caplog.text
