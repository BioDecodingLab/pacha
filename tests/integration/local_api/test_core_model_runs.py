"""The composed core keeps one line of inference runs, whose worker it starts and stops (D-1114).

Each test composes the core over files that it arranges first: a founded organisation, the tiny
detector as the current one, and cards whose media are uniform photos. The runs of a power cut
begin in a core whose worker holds its sheets, and a copy of its folder is what the cut leaves:
the files of a core that never closed. The next core runs the real worker over that copy.
"""

import dataclasses
import datetime as dt
import json
import shutil
import threading
import time
import uuid
from collections import defaultdict, deque
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Final

import keyring
import pytest
from fastapi.testclient import TestClient
from pydantic import JsonValue

from pacha.local_api.app import create_app
from pacha.local_api.changes import ChangeFeed
from pacha.local_api.core import (
    NO_STORE_SIGNED_IN,
    Core,
    CoreThread,
    KernelPorts,
    PartsOf,
    SignedInParts,
)
from pacha.local_api.key_in_force import NO_COMPUTER_KEY
from pacha.local_api.launch_key import LaunchKey
from pacha.local_api.model_lines import RUN_JOURNALS_FOLDER
from pacha.local_api.no_record_file_read import NoRecordFileRead
from pacha.media.adapters import MEDIA_STORE_FOLDER
from pacha.models.adapters import WorkerProcess
from pacha.models.local_models import (
    DESCRIPTION_FILE,
    FILLING_FOLDER,
    MODELS_FOLDER,
    StoredDescription,
)
from pacha.models.ports import WorkerJobError
from pacha.models.subscriber import ModelsSubscriber
from pacha.models.tables import open_own_file
from pacha.models.worker_messages import Detected, DetectedBox, JobKind, JobSheet, RunSettings
from pacha.shared_kernel.bus import RecordBus
from pacha.shared_kernel.dtos import Box
from pacha.shared_kernel.enumerations import Role, TaskKind, TaskState
from pacha.shared_kernel.files import Module, OwnFile
from pacha.shared_kernel.identifiers import ComputerKeyId, OrganisationId, PersonId
from pacha.shared_kernel.records import Record, make_record
from pacha.shared_kernel.services import OUTBOX_FILE, OneFolder, RecordOutbox
from pacha.shared_kernel.work import ThreadApart
from pacha.synchronisation.adapters import ADAPTERS
from pacha.synchronisation.adapters.rclone import RcloneStorageProvider
from tests.support.annotation import SHARED_FOLDER
from tests.support.bus import History, Waiting
from tests.support.classification import (
    CATEGORIES,
    DETECTOR,
    ImportedCard,
    add_current_detector,
    card_records,
)
from tests.support.clock import FakeClock
from tests.support.detectors import TINY_INPUT, place_tiny_detector, tiny_detector, uniform_photo
from tests.support.following import box_record, photo_record, tiny_tracker
from tests.support.models import KEY
from tests.support.module_files import ModuleFiles
from tests.support.network_drive import FakeNetworkDrives
from tests.support.role_grants import grant_row
from tests.support.synchronisation import InMemoryKeyring

_LAUNCH: Final = "a-key-made-by-the-window-at-launch-for-the-runs-test"
_HEADERS: Final = {"Authorization": f"Bearer {_LAUNCH}"}
_MEMBER: Final = PersonId(uuid.UUID("0190f2a4-7c3e-7d1a-9b2c-3d4e5f6071d1"))
_ORGANISATION: Final = OrganisationId(uuid.UUID("0190f2a4-7c3e-7d1a-9b2c-3d4e5f6071d2"))
_NEW_KEY: Final = ComputerKeyId("d" * 64)
# A worker on a busy node may take some seconds to start, so each wait allows a minute.
_WAIT: Final = 60.0
# The tiny detector gives every box one of its own scores, so a proposal that holds a box of this
# score took it from the journal of the run that the cut stopped.
_KEPT: Final = DetectedBox(
    box=Box(bbox_x=0.1, bbox_y=0.2, bbox_width=0.3, bbox_height=0.4), category=0, score=0.77
)


class _MovingClock(FakeClock):
    """A trusted clock that moves a millisecond at each reading, so no two records share one."""

    def now(self) -> dt.datetime:
        """Move the time on and give it."""
        return self.advance(dt.timedelta(milliseconds=1))


@dataclasses.dataclass
class _Computer:
    """One computer of the member's: its data folder, its trusted time and its key.

    Attributes:
        folder: PACHA's data folder, which holds what the last launch left.
        clock: The trusted time, which goes on over a restart.
        current: The key in force, which a rejoin changes while the core runs (D-580).
    """

    folder: Path
    clock: _MovingClock = dataclasses.field(default_factory=_MovingClock)
    current: ComputerKeyId = KEY

    def key(self) -> ComputerKeyId | None:
        """Give the key that the test set."""
        return self.current

    def compose(self) -> Core:
        """Compose the core over the folder, as PACHA does at its start."""
        history = NoRecordFileRead()
        folders = OneFolder(SHARED_FOLDER)
        ports = KernelPorts(history, history, folders, self.clock, NO_COMPUTER_KEY)
        storage = RcloneStorageProvider(NO_STORE_SIGNED_IN.cloud, (), drives=FakeNetworkDrives())

        def parts_of(own: OwnFile) -> SignedInParts:
            del own  # The test's parts read no file.
            return SignedInParts(ports, NO_STORE_SIGNED_IN, self, storage, ADAPTERS.secret_store())

        signed_in: PartsOf = parts_of
        return Core.compose(self.folder, ChangeFeed(), signed_in)


class _CardMaker:
    """Makes the records of cards on this computer, whose copies lie in Media's store."""

    def __init__(self, computer: _Computer) -> None:
        self.store = computer.folder / MEDIA_STORE_FOLDER
        self._clock = computer.clock

    def record(
        self,
        record_type: str,
        body: dict[str, JsonValue],
        *,
        key: ComputerKeyId = KEY,
        author: PersonId = _MEMBER,
    ) -> Record:
        """Make a record of the member's, or of another person who works on this computer."""
        return make_record(
            self._clock, record_type=record_type, version=1, author=author, key=key, body=body
        )


@pytest.fixture
def computer(module_files: ModuleFiles, monkeypatch: pytest.MonkeyPatch) -> _Computer:
    """Arrange a founded organisation, its member and key, and the current detector."""
    monkeypatch.setattr(keyring, "get_keyring", InMemoryKeyring)
    for role in (Role.COORDINATOR, Role.ML_PRACTITIONER):
        module_files.arrange(Module.SYNCHRONISATION, "role_grant", grant_row(_MEMBER, role))
    module_files.arrange(Module.SYNCHRONISATION, "organisation", {"id": str(_ORGANISATION)})
    for key in (KEY, _NEW_KEY):
        module_files.arrange(
            Module.SYNCHRONISATION, "computer_key", {"person": str(_MEMBER), "computer_key": key}
        )
    module_files.create(Module.MODELS)
    with open_own_file(module_files.folder) as own:
        add_current_detector(own)
    return _Computer(module_files.folder)


def _hand_on(computer: _Computer, records: list[Record]) -> None:
    """Hand the module records of this computer, as the outbox does at each act."""
    with open_own_file(computer.folder) as own:
        history = History()
        bus = RecordBus(history, Waiting(history))
        bus.subscribe(ModelsSubscriber(own).subscriber)
        bus.hand_on_waiting(records)


def _import_cards(computer: _Computer, *cards: list[int]) -> list[ImportedCard]:
    """Hand the module the records of cards that this computer imported, with their copies."""
    maker = _CardMaker(computer)
    imported = [card_records(maker, sizes, key=KEY) for sizes in cards]
    for card in imported:
        for copy in (maker.store / str(card.card)).iterdir():
            uniform_photo(copy, 255)
        _hand_on(computer, card.records)
    return imported


class _Window:
    """The window's calls to a running core, and what the core's files say of the runs."""

    def __init__(self, folder: Path, client: TestClient) -> None:
        self._folder = folder
        self._client = client

    def call(self, address: str, **arguments: str) -> object:
        """Make one call of the member's and give its answer."""
        response = self._client.post(
            address, json={"member": str(_MEMBER), **arguments}, headers=_HEADERS
        )
        assert response.is_success, response.text
        return response.json() if response.content else None

    def tasks(self) -> dict[str, str]:
        """Give the state of each inference task that the list shows, by the task."""
        listed = self.call("/desktop_shell/list_background_tasks")
        assert isinstance(listed, list)
        return {
            task["task"]: task["state"] for task in listed if task["kind"] == TaskKind.INFERENCE
        }

    def wait_until(self, reached: Callable[[], bool]) -> None:
        """Wait for a state that the worker's results bring, and fail after a minute."""
        deadline = time.monotonic() + _WAIT
        while not reached():
            assert time.monotonic() < deadline, f"the runs stand at {_states(self._folder)}"
            time.sleep(0.05)


@contextmanager
def _window_of(computer: _Computer) -> Iterator[_Window]:
    """Run the computer's core on its own thread, as the window finds it."""
    feed = ChangeFeed()
    with (
        CoreThread(computer.compose) as core,
        TestClient(create_app(LaunchKey(_LAUNCH), core, feed)) as client,
    ):
        yield _Window(computer.folder, client)


def _records(folder: Path, record_type: str) -> list[Record]:
    with RecordOutbox(folder / OUTBOX_FILE, OneFolder(SHARED_FOLDER)) as outbox:
        return [r for r in outbox.records_for(SHARED_FOLDER) if r.type == record_type]


def _states(folder: Path) -> dict[str, list[str]]:
    """Give the states that each run went through, by the run, in the order of the runs."""
    states: defaultdict[str, list[str]] = defaultdict(list)
    for record in _records(folder, "InferenceRun"):
        states[str(record.body["id"])].append(str(record.body["state"]))
    return states


def _finished(folder: Path, count: int) -> Callable[[], bool]:
    return lambda: [s[-1] for s in _states(folder).values()].count("Finished") == count


@contextmanager
def _worker_that_holds_its_sheets(monkeypatch: pytest.MonkeyPatch) -> Iterator[deque[JobSheet]]:
    """Let the worker take each sheet and never answer, so the first run works until the cut."""
    sheets: deque[JobSheet] = deque()
    with monkeypatch.context() as patched:
        patched.setattr(WorkerProcess, "submit", lambda _worker, sheet: sheets.append(sheet))
        yield sheets


def _cut_the_power(computer: _Computer, aside: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Run three cards until the first photo of the first run is done, and keep what is on disk.

    The copy goes back in place once the core closed, so the folder holds what a cut leaves.
    """
    place_tiny_detector(computer.folder, DETECTOR, CATEGORIES)
    _import_cards(computer, [1, 1], [1, 1], [1, 1])
    with _worker_that_holds_its_sheets(monkeypatch) as sheets:
        core = computer.compose()
        core.start_at_opening()
        (sheet,) = sheets
        core.lines.receive(
            Detected(subject=sheet.subject, medium=sheet.media_paths[0], boxes=(_KEPT,))
        )
        core.apart.run_waiting()
        shutil.copytree(computer.folder, aside)
        core.close()
    shutil.rmtree(computer.folder)
    aside.rename(computer.folder)


def test_a_card_imported_before_the_weights_gets_its_run_once_they_arrive(
    computer: _Computer,
) -> None:
    _import_cards(computer, [1, 1])
    with _window_of(computer) as window:
        window.tasks()
        window.tasks()
        assert not _states(computer.folder)

        place_tiny_detector(computer.folder, DETECTOR, CATEGORIES)
        window.tasks()
        window.wait_until(_finished(computer.folder, 1))

        assert list(window.tasks().values()) == [TaskState.FINISHED]
    assert list(_states(computer.folder).values()) == [["Running", "Finished"]]
    proposed = {str(record.body["sequence"]) for record in _records(computer.folder, "Proposal")}
    assert len(proposed) == 2


@pytest.mark.parametrize(
    "moment",
    [Core.start_at_opening, Core.start_after_arrival, Core.start_after_call],
    ids=["opening", "arrival", "call"],
)
def test_the_core_looks_for_owed_runs_at_each_of_its_three_moments(
    computer: _Computer, monkeypatch: pytest.MonkeyPatch, moment: Callable[[Core], None]
) -> None:
    place_tiny_detector(computer.folder, DETECTOR, CATEGORIES)
    _import_cards(computer, [1])
    with _worker_that_holds_its_sheets(monkeypatch) as sheets:
        core = computer.compose()

        moment(core)

        core.close()
    (sheet,) = sheets
    assert list(_states(computer.folder)) == [sheet.subject]


def _place_the_filling_model(folder: Path) -> Path:
    """Put an invented filling model where a release lays it, and give its weights file."""
    filling = folder / MODELS_FOLDER / FILLING_FOLDER
    filling.mkdir(parents=True)
    description = StoredDescription(weights="filling.onnx", input_size=TINY_INPUT, categories=())
    (filling / DESCRIPTION_FILE).write_text(description.model_dump_json(), encoding="utf-8")
    return tiny_tracker(filling / "filling.onnx", TINY_INPUT)


def test_each_line_sends_the_worker_the_files_of_this_computers_own_folders(
    computer: _Computer, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    place_tiny_detector(computer.folder, DETECTOR, CATEGORIES)
    tracker = _place_the_filling_model(computer.folder)
    (card,) = _import_cards(computer, [2])
    (sequence,) = card.sequences
    brought = uniform_photo(tmp_path / "reference.png", 255)
    maker = _CardMaker(computer)
    placed = box_record(maker, sequence, card.media[sequence][0])
    _hand_on(computer, [placed, photo_record(maker, file=str(brought))])

    with _worker_that_holds_its_sheets(monkeypatch) as sheets:
        core = computer.compose()
        core.start_at_opening()
        core.close()

    detector = computer.folder / MODELS_FOLDER / str(DETECTOR) / "weights.onnx"
    copies = tuple(sorted((computer.folder / MEDIA_STORE_FOLDER / str(card.card)).iterdir()))
    assert {sheet.kind: (sheet.weights, sheet.media_paths) for sheet in sheets} == {
        JobKind.INFERENCE: ((detector,), copies),
        JobKind.FILL_TRACK: ((tracker,), copies),
        JobKind.CHECK_PHOTO: ((detector,), (brought,)),
    }


def test_the_recovery_of_the_list_leaves_the_run_that_started_first_running(
    computer: _Computer, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The window asks for the recovery after the core opened, when the first run already works.
    _cut_the_power(computer, tmp_path / "after-the-cut", monkeypatch)
    with _worker_that_holds_its_sheets(monkeypatch), _window_of(computer) as window:
        window.call("/desktop_shell/recover_background_work")

        assert sorted(window.tasks().values()) == [
            TaskState.INTERRUPTED,
            TaskState.QUEUED,
            TaskState.RUNNING,
        ]


@pytest.mark.parametrize("place", ["report", "list"])
def test_a_core_opened_after_a_power_cut_takes_the_line_up_and_a_retry_continues(
    computer: _Computer, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, place: str
) -> None:
    _cut_the_power(computer, tmp_path / "after-the-cut", monkeypatch)
    cut, second, third = _states(computer.folder)
    journals = (computer.folder / RUN_JOURNALS_FOLDER).iterdir()
    assert [journal.stem for journal in journals] == [cut]
    with _window_of(computer) as window:
        window.call("/desktop_shell/recover_background_work")
        window.wait_until(_finished(computer.folder, 2))
        states = window.tasks()
        assert sorted(states.values()) == [
            TaskState.FINISHED,
            TaskState.FINISHED,
            TaskState.INTERRUPTED,
        ]
        assert _states(computer.folder) == {
            cut: ["Running", "Interrupted"],
            second: ["Queued", "Running", "Finished"],
            third: ["Queued", "Running", "Finished"],
        }
        # Each run starts once the one before it ended, so the last records tell the line's order.
        last = [str(record.body["id"]) for record in _records(computer.folder, "InferenceRun")][-2:]
        assert last == [third, third]

        (task,) = [task for task, state in states.items() if state == TaskState.INTERRUPTED]
        if place == "report":
            window.call("/models/retry_inference_run", inference_run=cut)
        else:
            window.call("/desktop_shell/retry_task", task=task)
        window.wait_until(_finished(computer.folder, 3))

        assert window.tasks() == {**states, task: TaskState.FINISHED}
    scores = [
        box["score"]
        for record in _records(computer.folder, "Proposal")
        if record.body["inference_run"] == cut
        for box in json.loads(json.dumps(record.body["boxes"]))
    ]
    # One photo's box comes from the journal and the other photo's from the worker.
    assert scores.count(_KEPT.score) == 1
    assert len(scores) > 1


def test_a_new_key_leaves_the_line_its_runs_and_signs_their_next_records(
    computer: _Computer,
) -> None:
    place_tiny_detector(computer.folder, DETECTOR, CATEGORIES)
    _import_cards(computer, [1], [1])
    core = computer.compose()
    try:
        core.start_at_opening()
        computer.current = _NEW_KEY
        core.start_after_arrival()
        deadline = time.monotonic() + _WAIT
        while not _finished(computer.folder, 2)() and time.monotonic() < deadline:
            core.apart.run_waiting()
            time.sleep(0.02)
    finally:
        core.close()

    assert list(_states(computer.folder).values()) == [
        ["Running", "Finished"],
        ["Queued", "Running", "Finished"],
    ]
    signed = [record.key for record in _records(computer.folder, "InferenceRun")]
    assert signed == [KEY, KEY, _NEW_KEY, _NEW_KEY, _NEW_KEY]


def test_a_close_during_a_long_run_ends_the_waiting_timing_and_leaves_the_run_running(
    computer: _Computer, tmp_path: Path
) -> None:
    place_tiny_detector(computer.folder, DETECTOR, CATEGORIES)
    _import_cards(computer, [1])
    photo = uniform_photo(tmp_path / "large.png", 255, (4_000, 3_000))
    weights = [tiny_detector(tmp_path / "tiny.onnx")]
    ended = threading.Event()

    def time_a_model(apart: ThreadApart) -> None:
        del apart  # The timing writes nothing here.
        sheet = JobSheet.create(
            JobKind.TIMING, str(uuid.uuid4()), weights, [photo], RunSettings(input_size=TINY_INPUT)
        )
        with pytest.raises(WorkerJobError):
            core.lines.worker.measure(sheet)
        ended.set()

    core = computer.compose()
    # Ten thousand reads of a photo of 12 megapixels hold the worker for many minutes.
    core.lines.worker.submit(
        JobSheet.create(
            JobKind.INFERENCE,
            str(uuid.uuid4()),
            weights,
            [photo] * 10_000,
            RunSettings(input_size=TINY_INPUT),
        )
    )
    core.start_at_opening()
    core.apart.run_apart("timing", time_a_model)
    started = time.monotonic()

    core.close()

    assert time.monotonic() - started < _WAIT
    assert ended.is_set()
    assert list(_states(computer.folder).values()) == [["Running"]]
