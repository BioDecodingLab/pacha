"""The running core exports a season through the real files, the staging folder and the destination.

The core composes Publication's service in ``publication_parts.py``. The tests of the export build
their own composition, so only this test shows that the core's composition reads the right files,
shares one staging folder between the service and the destination and hands the records to the bus
(UC-11 main.3, main.4; D-1056, D-1057). The export runs apart from the core's thread, so the core
answers a cancel while it runs and the cancel stops it (UC-50 E2; D-1055, D-1059).
"""

# pylint: disable=duplicate-code  # Every test of the running core opens it in the same few lines.

import json
import queue
import threading
from collections.abc import Callable, Iterator, Sequence
from contextlib import closing, contextmanager
from pathlib import Path
from typing import Final
from uuid import UUID

import keyring
import pytest
from fastapi.testclient import TestClient
from pydantic import TypeAdapter

from pacha.desktop_shell import store
from pacha.desktop_shell.domain import BackgroundTask
from pacha.local_api.app import create_app
from pacha.local_api.changes import ChangeFeed
from pacha.local_api.core import Core, CoreThread, KernelPorts
from pacha.local_api.launch_key import LaunchKey
from pacha.local_api.no_record_file_read import NoRecordFileRead
from pacha.local_api.publication_parts import (
    STAGING_FOLDER,
)
from pacha.media.adapters import MEDIA_STORE_FOLDER
from pacha.publication import service
from pacha.publication.destination import FolderDestination, PackageLock
from pacha.publication.records import RecordType
from pacha.publication.staging import FileCopy
from pacha.shared_kernel.dtos import BackgroundTask as ListedTask
from pacha.shared_kernel.dtos import ExportRequest
from pacha.shared_kernel.enumerations import (
    EvidenceLevel,
    ExportPurpose,
    MediaContent,
    RestartReason,
    TaskState,
)
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import ComputerKeyId, PublishedPackageId
from pacha.shared_kernel.own_lock import open_file
from pacha.shared_kernel.services import OUTBOX_FILE, OneFolder, RecordOutbox
from tests.support.annotation import KEY, SHARED_FOLDER
from tests.support.clock import FakeClock
from tests.support.export_fakes import plain_request
from tests.support.media_samples import INVENTED_POSITION, exif, photo
from tests.support.module_files import ModuleFiles
from tests.support.publication import (
    RULE_VERSION,
    SEASON_COORDINATOR,
    arrange_earlier_package,
    arrange_season_folder,
)
from tests.support.synchronisation import InMemoryKeyring

THE_KEY: Final = "a-key-made-by-the-window-at-launch-0123456789"
HEADERS: Final = {"Authorization": f"Bearer {THE_KEY}"}
EARLIER: Final = PublishedPackageId(UUID(int=8000))
"""The package that the second test's new version follows: version 1.0 of the season's survey."""
# The wait for the export's thread ends at once when it works, so a broken export fails the test
# instead of hanging the run (D-1119).
_PATIENCE: Final = 60.0
_ENDED: Final = frozenset({TaskState.FINISHED, TaskState.FAILED, TaskState.CANCELLED})


def _kept_rows(files: ModuleFiles, query: str) -> list[tuple[object, ...]]:
    """Read rows of Publication's own file, which its subscriber wrote."""
    with closing(open_file(files.path(Module.PUBLICATION))) as own:
        return own.execute(query).fetchall()


def _store_photos(files: ModuleFiles) -> None:
    """Keep two invented photos in Media's local store, where the season's media name them."""
    cards = files.folder / MEDIA_STORE_FOLDER / "cards"
    cards.mkdir(parents=True)
    for name in ("IMG_0001.JPG", "IMG_0002.JPG"):
        (cards / name).write_bytes(photo("JPEG", tags=exif(position=INVENTED_POSITION)))


@contextmanager
def _running_core(files: ModuleFiles) -> Iterator[TestClient]:
    """Open the core on its own thread and give a client of its local API."""
    history = NoRecordFileRead()
    ports = KernelPorts(history, history, OneFolder(SHARED_FOLDER), FakeClock(), KEY)
    feed = ChangeFeed()
    with (
        CoreThread(lambda: Core.open(files.folder, ports, feed)) as core,
        TestClient(create_app(LaunchKey(THE_KEY), core, feed)) as client,
    ):
        yield client


def _post_export(client: TestClient, request: ExportRequest) -> int:
    """Ask the core for an export and give the status of its answer."""
    return client.post(
        "/publication/export_package",
        json={
            "coordinator": str(SEASON_COORDINATOR),
            "request": json.loads(request.model_dump_json()),
        },
        headers=HEADERS,
    ).status_code


def _the_task(files: ModuleFiles) -> BackgroundTask:
    """Read the one task that the shell's file lists, which is the export."""
    with closing(open_file(files.path(Module.DESKTOP_SHELL))) as shell:
        (task,) = store.all_tasks(shell)
    return task


def _listed_task(client: TestClient) -> ListedTask:
    """Ask the running core for the one task that it lists, which is the export."""
    answer = client.post(
        "/desktop_shell/list_background_tasks",
        json={"member": str(SEASON_COORDINATOR)},
        headers=HEADERS,
    )
    (task,) = TypeAdapter(list[ListedTask]).validate_json(answer.content)
    return task


def _wait_for(client: TestClient, reached: Callable[[ListedTask], bool]) -> ListedTask:
    """Ask the running core for the export's task until it is where the test waits for it.

    The wait never reads the shell's file. The core's step for a copied file commits the unit there
    first and tells the export of a cancel after that, so a test that read the file could go on
    between the two. The core's thread runs one step or call at a time, so its answer shows the
    unit only once the whole step has run (D-1057, D-1119).
    """
    waiting = threading.Event()
    for _ in range(int(_PATIENCE / 0.05)):
        task = _listed_task(client)
        if reached(task):
            return task
        waiting.wait(0.05)
    message = f"the export's task did not get where the test waits: {_listed_task(client)}"
    raise AssertionError(message)


def _waiting_records(files: ModuleFiles) -> list[tuple[str, ComputerKeyId]]:
    """Read the type and the key of each record that waits in the outbox."""
    with RecordOutbox(files.folder / OUTBOX_FILE, OneFolder(SHARED_FOLDER)) as outbox:
        return [(record.type, record.key) for record in outbox.records_for(SHARED_FOLDER)]


def _export(
    files: ModuleFiles, request: ExportRequest
) -> tuple[int, list[tuple[str, ComputerKeyId]]]:
    """Ask the running core for an export, wait until it ends, and read the records that wait."""
    with _running_core(files) as client:
        status = _post_export(client, request)
        # The call answers once the export is listed, and the export goes on apart (D-1059).
        _wait_for(client, lambda task: task.state in _ENDED)
    return status, _waiting_records(files)


@pytest.mark.parametrize("level", [EvidenceLevel.FINAL_FIELDS, EvidenceLevel.MODELS_ONLY])
def test_the_core_writes_a_season_s_package_at_each_level_and_keeps_its_two_records(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, level: EvidenceLevel
) -> None:
    # The core reads this computer's secure store, which no test may touch (C12 of D-1066).
    monkeypatch.setattr(keyring, "get_keyring", InMemoryKeyring)
    files = arrange_season_folder(tmp_path / "pacha-data")
    destination = tmp_path / "destination"
    request = plain_request(destination).model_copy(
        update={"purpose": ExportPurpose.PUBLICATION, "evidence_level": level}
    )

    status, waiting = _export(files, request)

    (package,) = destination.iterdir()
    # The bus hands each record to Publication's own subscriber as soon as the outbox keeps it, so
    # the rows exist without any exchange (D-1056). The staging folder holds nothing afterwards.
    assert status == 204
    assert (package / "datapackage.json").is_file()
    assert not any((files.folder / STAGING_FOLDER).iterdir())
    assert waiting == [(RecordType.PACKAGE, KEY), (RecordType.RELEASE, KEY)]
    assert _kept_rows(files, "SELECT version_number FROM published_package") == [("1.0",)]
    assert _kept_rows(files, "SELECT consensus_rule_version FROM release_record") == [
        (RULE_VERSION,)
    ]


def test_the_core_numbers_a_new_version_and_copies_the_photos_from_media_s_store(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(keyring, "get_keyring", InMemoryKeyring)
    files = arrange_season_folder(tmp_path / "pacha-data")
    # Publication's own file keeps the earlier package, and Media's store keeps two photos.
    arrange_earlier_package(files, EARLIER)
    _store_photos(files)
    destination = tmp_path / "destination"
    request = plain_request(destination).model_copy(
        update={
            "purpose": ExportPurpose.PUBLICATION,
            "earlier_package": EARLIER,
            "media_content": MediaContent.FILES,
        }
    )

    status, _ = _export(files, request)

    (package,) = destination.iterdir()
    assert status == 204
    assert len(list((package / "media").iterdir())) == 2
    assert _kept_rows(files, "SELECT version_number FROM published_package ORDER BY 1") == [
        ("1.0",),
        ("1.1",),
    ]


class _Gate:
    """Holds the export's thread before each file that it reports, until the test lets it go.

    The export's thread blocks here, away from the core's thread, so the test decides what the
    core does while an export runs and how many files the export reports meanwhile.
    """

    def __init__(self) -> None:
        self.reached = threading.Event()
        self._permits: queue.SimpleQueue[None] = queue.SimpleQueue()

    def let_one_through(self) -> None:
        """Let the export report one more file."""
        self._permits.put(None)

    def open_for_good(self) -> None:
        """Let the export run to its end, which a test needs before the core closes."""
        for _ in range(1000):
            self._permits.put(None)

    def guarding(self, copy: type[FileCopy]) -> Callable[..., FileCopy]:
        """Make the copy of the package's files that waits here before each report."""

        def make(plan: object, store_folder: Path, after_each: Callable[[], None]) -> FileCopy:
            def report() -> None:
                self.reached.set()
                # A queue that stays empty for the whole patience raises, so a test that forgot
                # to let a file go fails instead of hanging the run.
                self._permits.get(timeout=_PATIENCE)
                after_each()

            return copy(plan, store_folder, report)  # type: ignore[arg-type]  # The service passes its plan.

        return make


def test_a_cancel_reaches_an_export_that_runs_and_stops_it_whole(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(keyring, "get_keyring", InMemoryKeyring)
    files = arrange_season_folder(tmp_path / "pacha-data")
    _store_photos(files)
    gate = _Gate()
    monkeypatch.setattr(service, "FileCopy", gate.guarding(FileCopy))
    destination = tmp_path / "destination"
    request = plain_request(destination).model_copy(
        update={"purpose": ExportPurpose.PUBLICATION, "media_content": MediaContent.FILES}
    )

    with _running_core(files) as client:
        try:
            posted = _post_export(client, request)
            assert gate.reached.wait(_PATIENCE), "the export did not copy its first file"
            running = _the_task(files)
            # The export holds the thread of its own and none of the core's, so the core answers
            # the cancel while the export still has files to copy (QA-9, UC-50 E2).
            cancelled = client.post(
                "/desktop_shell/cancel_task",
                json={"member": str(SEASON_COORDINATOR), "task": str(running.task)},
                headers=HEADERS,
            ).status_code
            stopping = _the_task(files)
            # The export learns of the cancel when the core runs the report of its first file, and
            # it stops at the next file. The test therefore lets the second file through only once
            # the core has answered that the first one is done.
            gate.let_one_through()
            _wait_for(client, lambda task: (task.units_done or 0) >= 1)
            gate.let_one_through()
            ended = _wait_for(client, lambda task: task.state in _ENDED)
        finally:
            gate.open_for_good()

    assert (posted, cancelled) == (204, 204)
    assert (running.state, stopping.state) == (TaskState.RUNNING, TaskState.STOPPING)
    assert (ended.state, ended.failure) == (TaskState.CANCELLED, None)
    assert not destination.exists() or not any(destination.iterdir())
    assert not any((files.folder / STAGING_FOLDER).iterdir())
    assert _waiting_records(files) == []


def _held_write(monkeypatch: pytest.MonkeyPatch) -> tuple[threading.Event, threading.Event]:
    """Hold the thread apart inside the write, as the copy of 14 GB holds it for minutes.

    Returns:
        The event that the write sets when it begins, and the event that lets it go on.
    """
    reached, release = threading.Event(), threading.Event()
    written = FolderDestination.write_package

    def held(
        destination: FolderDestination,
        request: ExportRequest,
        locks: Sequence[PackageLock] | None = None,
    ) -> None:
        reached.set()
        assert release.wait(_PATIENCE), "the test never let the write go"
        written(destination, request, locks)

    monkeypatch.setattr(FolderDestination, "write_package", held)
    return reached, release


def _let_go_once_stopping(core: Core, release: threading.Event) -> None:
    """Let the held write go as soon as the core's runner of work apart is closing."""
    for _ in range(int(_PATIENCE / 0.01)):
        if core.apart.stopping:
            break
        threading.Event().wait(0.01)
    release.set()


def _core_to_quit(files: ModuleFiles) -> tuple[CoreThread, TestClient, list[Core]]:
    """Open the core on its own thread, for a with block to close, with a client and the core."""
    history = NoRecordFileRead()
    ports = KernelPorts(history, history, OneFolder(SHARED_FOLDER), FakeClock(), KEY)
    feed = ChangeFeed()
    opened: list[Core] = []

    def open_core() -> Core:
        opened.append(Core.open(files.folder, ports, feed))
        return opened[0]

    thread = CoreThread(open_core)
    return thread, TestClient(create_app(LaunchKey(THE_KEY), thread, feed)), opened


def test_quitting_the_core_during_the_write_leaves_the_package_together_with_its_records(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(keyring, "get_keyring", InMemoryKeyring)
    files = arrange_season_folder(tmp_path / "pacha-data")
    reached, release = _held_write(monkeypatch)
    destination = tmp_path / "destination"
    request = plain_request(destination).model_copy(update={"purpose": ExportPurpose.PUBLICATION})
    thread, client, opened = _core_to_quit(files)
    letting_go = threading.Thread(target=_let_go_once_stopping, args=(opened[0], release))
    try:
        # The end of the block closes the core, which is the quit during the write. A failed
        # assertion closes it too, so a failing test leaves no core open (C18 of D-1066).
        with thread:
            posted = _post_export(client, request)
            assert reached.wait(_PATIENCE), "the export did not reach its write"
            # The coordinator quits while the package is copied. The write ends only after the
            # core began to close, so the test lets it go once the runner of work apart is
            # stopping, which the end of this block starts.
            letting_go.start()
    finally:
        release.set()
        if letting_go.is_alive():
            letting_go.join(_PATIENCE)

    (package,) = destination.iterdir()
    assert posted == 204
    assert (package / "datapackage.json").is_file()
    assert _waiting_records(files) == [(RecordType.PACKAGE, KEY), (RecordType.RELEASE, KEY)]
    assert _kept_rows(files, "SELECT version_number FROM published_package") == [("1.0",)]
    assert _the_task(files).state is TaskState.FINISHED


def _publish(client: TestClient, request: ExportRequest) -> tuple[int, str]:
    answer = client.post(
        "/publication/export_package",
        json={
            "coordinator": str(SEASON_COORDINATOR),
            "request": json.loads(request.model_dump_json()),
        },
        headers=HEADERS,
    )
    return answer.status_code, answer.text


@pytest.mark.parametrize(
    "exchanges",
    ['UPDATE "exchange_log" SET "outcome" = \'unreachable\'', 'DELETE FROM "exchange_log"'],
    ids=["the last one failed", "none yet"],
)
def test_the_core_refuses_a_publication_without_a_completed_exchange(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, exchanges: str
) -> None:
    monkeypatch.setattr(keyring, "get_keyring", InMemoryKeyring)
    files = arrange_season_folder(tmp_path / "pacha-data")
    with closing(open_file(files.path(Module.SYNCHRONISATION))) as own:
        own.execute(exchanges)
        own.commit()
    request = plain_request(tmp_path / "destination").model_copy(
        update={"purpose": ExportPurpose.PUBLICATION}
    )

    with _running_core(files) as client:
        status, answer = _publish(client, request)

    assert status == 503
    assert "CloudStoreUnavailable" in answer
    assert not (tmp_path / "destination").exists()


def test_the_core_refuses_a_second_publication_while_the_first_one_s_records_wait(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(keyring, "get_keyring", InMemoryKeyring)
    files = arrange_season_folder(tmp_path / "pacha-data")
    request = plain_request(tmp_path / "destination").model_copy(
        update={"purpose": ExportPurpose.PUBLICATION}
    )

    with _running_core(files) as client:
        first, _ = _publish(client, request)
        _wait_for(client, lambda item: item.state is TaskState.FINISHED)
        second, answer = _publish(client, request)

    assert (first, second) == (204, 503)
    assert "CloudStoreUnavailable" in answer


def test_the_core_goes_on_with_a_failed_export_and_says_why_it_starts_again(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(keyring, "get_keyring", InMemoryKeyring)
    files = arrange_season_folder(tmp_path / "pacha-data")
    destination = tmp_path / "destination"
    # A file where the folder should be, so the write of the package fails.
    destination.write_bytes(b"")

    with _running_core(files) as client:
        assert _post_export(client, plain_request(destination)) == 204
        task = _wait_for(client, lambda item: item.state is TaskState.FAILED)
        destination.unlink()
        with closing(open_file(files.path(Module.SYNCHRONISATION))) as own:
            own.execute('UPDATE "organisation" SET "includes_people_media" = 1')
            own.commit()
        retried = client.post(
            "/desktop_shell/retry_task",
            json={"member": str(SEASON_COORDINATOR), "task": str(task.task)},
            headers=HEADERS,
        )
        _wait_for(client, lambda item: item.state is TaskState.FINISHED)

    assert retried.status_code == 204
    assert _the_task(files).restart_reason is RestartReason.PEOPLE_MEDIA_CHOICE_CHANGED
    (package,) = destination.iterdir()
    assert (package / "datapackage.json").is_file()
    assert not list((files.folder / STAGING_FOLDER).rglob("*.locked"))


def test_the_core_clears_at_its_opening_what_a_power_cut_left_in_the_staging_folder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(keyring, "get_keyring", InMemoryKeyring)
    files = arrange_season_folder(tmp_path / "pacha-data")
    left = files.folder / STAGING_FOLDER / "a-stopped-export"
    left.mkdir(parents=True)
    (left / "deployments.csv").write_bytes(b"an invented table")

    with _running_core(files):
        # The core's thread runs the opening's starts after the server is up, and the test makes
        # no call, so only the opening can clear the folder.
        waiting = threading.Event()
        for _ in range(int(10 / 0.05)):
            if not left.exists():
                break
            waiting.wait(0.05)
        assert not left.exists()
