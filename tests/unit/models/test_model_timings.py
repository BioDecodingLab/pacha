"""The timing of models on this computer: its sample, its records and its task (UC-26 E4).

The contract test checks that each model gets one timing. These tests check what the timing runs
over and what the list of background work says when a timing cannot be made.
"""

import contextlib
import dataclasses
from collections.abc import Callable
from functools import partial
from pathlib import Path, PurePosixPath

import pytest

from pacha.desktop_shell.domain import BackgroundTask
from pacha.models.ports import ModelFilesPort, Outbox, RunnableModel
from pacha.models.records import RECORD_VERSION
from pacha.models.service import Models
from pacha.models.timing_store import TimingStore
from pacha.models.timings import (
    NO_PHOTOS,
    TIMING_SAMPLE_SIZE,
    ModelTimings,
    TimingPorts,
)
from pacha.models.worker_messages import JobKind
from pacha.shared_kernel.enumerations import TaskKind, TaskState
from pacha.shared_kernel.errors import UnknownIdentifierError
from pacha.shared_kernel.identifiers import ModelId
from pacha.shared_kernel.records import Record
from pacha.shared_kernel.work import HardwareUse, ThreadApart
from tests.support.media_upload import InlineApart
from tests.support.models import COORDINATOR, EXPERT, KEY, ModelsWorld


class _ClosingApart(InlineApart):
    """The thread apart of a core that is closing."""

    @property
    def stopping(self) -> bool:
        return True


class _BusyCoreApart(InlineApart):
    """A core whose own thread is busy: a step waits until the thread apart next looks at it.

    As the real core does, it runs a step later than it was handed back, and it goes on after a
    step that fails. A wait that no step ends would hang the test, so the core closes after it.
    """

    def __init__(self, before_the_end: Callable[[], None] = lambda: None) -> None:
        super().__init__()
        self._steps: list[Callable[[], None]] = []
        self._looks = 0
        self._before_the_end = before_the_end

    def run_apart(self, name: str, work: Callable[[ThreadApart], None]) -> bool:
        super().run_apart(name, work)
        # The work waited for each of its reports, so only the end of its task still waits.
        self._before_the_end()
        self._run_waiting()
        return True

    def hand_back(self, step: Callable[[], None]) -> None:
        self._steps.append(step)

    @property
    def stopping(self) -> bool:
        self._looks += 1
        self._run_waiting()
        return self._looks > 50

    def _run_waiting(self) -> None:
        while self._steps:
            with contextlib.suppress(OSError):
                self._steps.pop(0)()


class _HeldApart(InlineApart):
    """A core that has not started the work apart yet, and takes one work of each name."""

    def __init__(self) -> None:
        super().__init__()
        self._held: dict[str, Callable[[ThreadApart], None]] = {}

    def run_apart(self, name: str, work: Callable[[ThreadApart], None]) -> bool:
        if name in self._held:
            return False
        self._held[name] = work
        return True

    def release(self) -> None:
        for work in self._held.values():
            work(self)


class _CancellingApart(InlineApart):
    """A core where the expert cancels before the work apart reaches the first model."""

    def __init__(self, cancel: Callable[[], None]) -> None:
        super().__init__()
        self._cancel = cancel

    def run_apart(self, name: str, work: Callable[[ThreadApart], None]) -> bool:
        self._cancel()
        return super().run_apart(name, work)


class _FailingOnce:
    """An outbox whose first record cannot be saved, as on a full disk."""

    def __init__(self, outbox: Outbox) -> None:
        self._outbox = outbox
        self._failed = False

    def append(self, *records: Record) -> None:
        if not self._failed:
            self._failed = True
            message = "the disk is full"
            raise OSError(message)
        self._outbox.append(*records)


class _DamagedFiles:
    """Model files whose description of one model is damaged."""

    def __init__(self, files: ModelFilesPort, damaged: ModelId) -> None:
        self._files = files
        self._damaged = damaged

    def runnable(self, model: ModelId) -> RunnableModel:
        if model == self._damaged:
            message = "the description of the weights is damaged"
            raise ValueError(message)
        return self._files.runnable(model)


def _model_timings(
    world: ModelsWorld,
    apart: InlineApart,
    *,
    outbox: Outbox | None = None,
    files: ModelFilesPort | None = None,
    going: bool = False,
) -> ModelTimings:
    """Give the world's timings, which run on the given thread apart.

    ``going`` says whether the list of background work shows each earlier timing as going.
    """
    ports = TimingPorts(
        outbox=outbox or world.outbox,
        clock=world.clock,
        key=KEY,
        worker=world.worker,
        model_files=files or world.timing_files,
        media_store=world.store,
        work=world.shell.work,
        is_going=lambda _task: going,
        apart=apart,
    )
    return ModelTimings(world.own, ports)


def _service(
    world: ModelsWorld,
    apart: InlineApart,
    *,
    outbox: Outbox | None = None,
    files: ModelFilesPort | None = None,
) -> Models:
    """Give the world's service with timings that run on the given thread apart."""
    timings = _model_timings(world, apart, outbox=outbox, files=files)
    return Models(world.own, dataclasses.replace(world.ports, timings=timings))


def _timing_tasks(world: ModelsWorld) -> list[BackgroundTask]:
    return [task for task in world.tasks() if task.person == EXPERT]


def _timings(world: ModelsWorld) -> list[tuple[str, object]]:
    return [
        (str(record.body["model"]), record.body["minutes_per_1000_media"])
        for record in world.outbox.waiting.made
        if record.type == "ModelTiming"
    ]


def _cancel_the_timing(world: ModelsWorld) -> None:
    (task,) = _timing_tasks(world)
    world.shell.service.cancel_task(EXPERT, task.task)


def _two_detectors(world: ModelsWorld) -> tuple[ModelId, ModelId]:
    return world.detector(), world.detector("MegaDetector large", size="MDV6-mit-yolov9-e")


def _photos(world: ModelsWorld) -> list[Path]:
    rows = world.rows("SELECT store_path FROM imported_medium ORDER BY recorded_at, record")
    return [world.store / PurePosixPath(str(path)) for (path,) in rows]


def test_the_sample_holds_the_earliest_photos_that_this_computer_keeps(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        card = world.import_card([TIMING_SAMPLE_SIZE + 3])
        first, second, third, *_ = _photos(world)
        first.unlink()
        with world.own.transaction() as connection:
            connection.execute(
                "UPDATE imported_medium SET store_path = ? WHERE store_path = ?",
                (f"{card.card}/CLIP_0002.MP4", f"{card.card}/{second.name}"),
            )
        (world.store / str(card.card) / "CLIP_0002.MP4").write_bytes(b"invented clip")
        detector = world.detector()
        world.service.time_models(EXPERT, {detector})
        (sheet,) = world.worker.measured
        assert sheet.kind is JobKind.TIMING
        assert sheet.media_paths == tuple(_photos(world)[2 : 2 + TIMING_SAMPLE_SIZE])
        assert sheet.media_paths[0] == third


def test_each_model_gets_a_record_of_its_minutes_and_the_task_finishes(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        world.import_card([2])
        detector, large = _two_detectors(world)
        world.worker.minutes_per_1000_media = 32.0
        world.service.time_models(EXPERT, {detector, large})
        first, second = sorted([detector, large], key=str)
        assert _timings(world) == [(str(first), 32.0), (str(second), 32.0)]
        made = [r for r in world.outbox.waiting.made if r.type == "ModelTiming"]
        assert [(r.author, r.key, r.version) for r in made] == [(EXPERT, KEY, RECORD_VERSION)] * 2
        sheet, runnable = world.worker.measured[0], world.timing_files.runnable(first)
        assert (sheet.weights, sheet.settings) == (runnable.weights, runnable.settings)
        (task,) = _timing_tasks(world)
        assert (task.kind, task.state) == (TaskKind.INFERENCE, TaskState.FINISHED)
        assert task.hardware is HardwareUse.QUICK_REQUEST
        assert (task.progress.units_done, task.progress.units_total) == (2, 2)


def test_a_retried_timing_measures_only_the_models_it_did_not_time(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        world.import_card([2])
        first, last = sorted(_two_detectors(world), key=str)
        world.timing_files.absent.add(last)
        world.worker.minutes_per_1000_media = 32.0
        timings = _model_timings(world, InlineApart())
        timings.time(EXPERT, [first, last])
        (task,) = _timing_tasks(world)
        world.timing_files.absent.discard(last)
        world.worker.minutes_per_1000_media = 47.0

        world.shell.service.retry_task(EXPERT, task.task)
        timings.start_retried()

        # An expert's timing keeps writing its records when it is retried (UC-26 E4).
        assert _timings(world) == [(str(first), 32.0), (str(last), 47.0)]
        store = TimingStore(world.own)
        assert len(world.worker.measured) == 2
        assert (store.speed_of(first), store.speed_of(last)) == (32.0, 47.0)
        (task,) = _timing_tasks(world)
        progress = task.progress
        assert (task.state, progress.units_done, progress.units_total) == (TaskState.FINISHED, 2, 2)
        # A later timing of a model replaces its speed.
        timings.time(EXPERT, [first])
        assert store.speed_of(first) == 47.0


def test_a_timing_that_still_goes_holds_back_only_another_of_its_own_detector(
    tmp_path: Path,
) -> None:
    with ModelsWorld.open(tmp_path) as world:
        world.import_card([2])
        detector, large = _two_detectors(world)
        timings = _model_timings(world, _HeldApart(), going=True)

        for asked in (detector, large, detector, large):
            timings.time_for_plan(EXPERT, asked)

        store = TimingStore(world.own)
        assert [len(store.tasks_that_lack(model)) for model in (detector, large)] == [1, 1]
        assert len(_timing_tasks(world)) == 2


def test_timing_no_model_starts_no_task(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        world.service.time_models(EXPERT, set())
        assert _timing_tasks(world) == []


def test_an_unknown_model_is_refused_before_any_task_starts(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        with pytest.raises(UnknownIdentifierError):
            world.service.time_models(EXPERT, {ModelId(COORDINATOR)})
        assert _timing_tasks(world) == []


def test_without_a_photo_no_timing_is_made_and_the_task_says_why(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        detector = world.detector()
        world.service.time_models(EXPERT, {detector})
        (task,) = _timing_tasks(world)
        assert (task.state, task.failure) == (TaskState.FAILED, NO_PHOTOS)
        assert not world.worker.measured


# A model without weights here never reaches the worker, so it counts no unit of the task.
@pytest.mark.parametrize(
    ("cause", "units_done"), [("weights", 1), ("description", 1), ("worker", 2)]
)
def test_a_model_that_cannot_be_timed_leaves_the_others_timed(
    tmp_path: Path, cause: str, units_done: int
) -> None:
    with ModelsWorld.open(tmp_path) as world:
        world.import_card([2])
        first, last = sorted(_two_detectors(world), key=str)
        files: ModelFilesPort = world.timing_files
        if cause == "weights":
            world.timing_files.absent.add(last)
        elif cause == "description":
            files = _DamagedFiles(world.timing_files, last)
        else:
            world.worker.unmeasurable.add(str(last))
        _service(world, InlineApart(), files=files).time_models(EXPERT, {first, last})
        assert _timings(world) == [(str(first), 1.0)]
        (task,) = _timing_tasks(world)
        assert task.state is TaskState.FAILED
        assert task.failure == "PACHA no pudo medir 1 de 2 modelos en este equipo"
        assert task.progress.units_done == units_done


@pytest.mark.parametrize("outcome", ["timed", "failed", "unsaved"])
@pytest.mark.parametrize("models", [1, 2])
def test_a_cancel_stops_the_timing_before_the_next_model(
    tmp_path: Path, models: int, outcome: str
) -> None:
    with ModelsWorld.open(tmp_path) as world:
        world.import_card([2])
        chosen = set(_two_detectors(world)[:models])
        if outcome == "failed":
            world.worker.unmeasurable.update(str(model) for model in chosen)
        outbox = _FailingOnce(world.outbox) if outcome == "unsaved" else None
        world.worker.during_measure = partial(_cancel_the_timing, world)
        _service(world, _BusyCoreApart(), outbox=outbox).time_models(EXPERT, chosen)
        assert len(world.worker.measured) == 1
        (task,) = _timing_tasks(world)
        assert task.state is TaskState.CANCELLED


@pytest.mark.parametrize("photos", [2, 0])
def test_a_cancel_before_the_first_model_sends_nothing_to_the_worker(
    tmp_path: Path, photos: int
) -> None:
    with ModelsWorld.open(tmp_path) as world:
        if photos:
            world.import_card([photos])
        detector = world.detector()
        apart = _CancellingApart(partial(_cancel_the_timing, world))
        _service(world, apart).time_models(EXPERT, {detector})
        assert not world.worker.measured
        (task,) = _timing_tasks(world)
        assert task.state is TaskState.CANCELLED


def test_a_cancel_after_the_last_report_still_ends_the_task_as_cancelled(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        world.import_card([2])
        detector = world.detector()
        apart = _BusyCoreApart(before_the_end=partial(_cancel_the_timing, world))
        _service(world, apart).time_models(EXPERT, {detector})
        assert len(_timings(world)) == 1
        (task,) = _timing_tasks(world)
        assert task.state is TaskState.CANCELLED


def test_the_photos_are_searched_on_the_thread_apart(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        world.import_card([2])
        detector = world.detector()
        apart = _HeldApart()
        _service(world, apart).time_models(EXPERT, {detector})
        for photo in _photos(world):
            photo.unlink()
        apart.release()
        (task,) = _timing_tasks(world)
        assert (task.state, task.failure) == (TaskState.FAILED, NO_PHOTOS)


def test_a_second_call_while_the_first_runs_is_timed_too(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        world.import_card([2])
        detector, large = _two_detectors(world)
        apart = _HeldApart()
        service = _service(world, apart)
        service.time_models(EXPERT, {detector})
        service.time_models(EXPERT, {large})
        apart.release()
        assert [task.state for task in _timing_tasks(world)] == [TaskState.FINISHED] * 2


def test_a_record_that_the_core_cannot_save_leaves_its_model_untimed(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        world.import_card([2])
        detector, large = _two_detectors(world)
        service = _service(world, _BusyCoreApart(), outbox=_FailingOnce(world.outbox))
        service.time_models(EXPERT, {detector, large})
        assert len(world.worker.measured) == 2
        assert len(_timings(world)) == 1
        (task,) = _timing_tasks(world)
        assert task.state is TaskState.FAILED
        assert task.failure == "PACHA no pudo medir 1 de 2 modelos en este equipo"


def test_a_closing_core_sends_no_timing_to_the_worker(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        world.import_card([2])
        detector = world.detector()
        _service(world, _ClosingApart()).time_models(EXPERT, {detector})
        assert not world.worker.measured
