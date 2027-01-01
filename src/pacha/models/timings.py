"""Time how long each model takes for 1,000 media on this computer (time_models).

The comparison of UC-26 shows beside each model the minutes that 1,000 media take here. An expert
asks for the models that have no timing yet (UC-26 E4). The models worker runs each one over a
fixed sample of this computer's photos, and this module writes one ModelTiming record for each,
which the Desktop shell keeps in its measurement log (IFR-10, D-1059).

The plan of an inference run needs the speed of a detector (UC-33 main.2). A plan that finds none
starts one timing of it, which writes no record, since only an expert's act may write one. Every
timing keeps the speed in Models' own file, and a retry in the list of background work starts it
again (UC-50 V2, D-1114).

A detector takes minutes over the sample, so the call starts a background task and returns. A
thread of its own searches this computer's files for the sample and waits for the worker. It hands
each record back to the core's thread, which alone may write (D-1058, D-1059). A timing is a quick
request, so the worker takes it ahead of a long run, which keeps its place (S7 of D-1061).
"""

import logging
import threading
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from functools import partial
from pathlib import Path
from typing import Final

from pacha.models.ports import ModelFilesPort, Outbox, WorkerJobError, WorkerPort
from pacha.models.records import RECORD_VERSION, RecordType
from pacha.models.store import ModelStore
from pacha.models.timing_store import ListedTiming, TimingStore
from pacha.models.worker_messages import JobKind, JobSheet, is_clip
from pacha.shared_kernel.enumerations import TaskKind
from pacha.shared_kernel.files import OwnFile
from pacha.shared_kernel.frozen import FrozenModel
from pacha.shared_kernel.identifiers import ComputerKeyId, ModelId, PersonId, TaskId
from pacha.shared_kernel.paths import joined
from pacha.shared_kernel.records import make_record
from pacha.shared_kernel.services import TrustedClock
from pacha.shared_kernel.work import (
    BackgroundWork,
    HardwareUse,
    TaskProgress,
    ThreadApart,
    WorkApart,
)

_LOG: Final = logging.getLogger(__name__)

TIMING_SAMPLE_SIZE: Final = 64
"""The number of photos that a timing runs over.

The design asks for a fixed set and gives no size (UC-26 E4). Three models at 32, 47 and 61 minutes
per 1,000 media take about 9 minutes over 64 photos, the figure that the use case's scenario shows
the expert (D-1114, reopenable).
"""

_EARLIEST_PATHS: Final = "SELECT store_path FROM imported_medium ORDER BY recorded_at, record"
_REPORT_WAIT_SECONDS: Final = 0.1
"""How long the thread apart waits before it looks again whether PACHA is closing."""

NO_PHOTOS: Final = "Este equipo no tiene fotos con las que medir los modelos"
NOT_ALL_TIMED: Final = "PACHA no pudo medir {untimed} de {total} modelos en este equipo"


class TimingBody(FrozenModel):
    """The body of a «ModelTiming» record, which the Desktop shell's measurement log reads.

    Attributes:
        model: The model that was timed.
        minutes_per_1000_media: The minutes that 1,000 media take on the computer that signs.
    """

    model: ModelId
    minutes_per_1000_media: float


@dataclass(frozen=True, slots=True, kw_only=True)
# pylint: disable-next=too-many-instance-attributes  # One port per outside service of a timing.
class TimingPorts:
    """What a timing needs from outside the module's file.

    Attributes:
        work: The list of background work.
        is_going: Tells whether a task of that list waits or runs.
        apart: The thread of its own that waits for the worker.
        worker: The models worker, which runs the model over the sample (D-1058).
        model_files: The weights and settings of each model on this computer.
        media_store: This computer's folder of media copies, which holds the sample.
        outbox: Where each timing's record goes.
        clock: The trusted clock, which dates each record (D-371).
        key: This computer's key, by its full fingerprint, which signs each record (D-580).
    """

    work: BackgroundWork
    is_going: Callable[[TaskId], bool]
    apart: WorkApart
    worker: WorkerPort
    model_files: ModelFilesPort
    media_store: Path
    outbox: Outbox
    clock: TrustedClock
    key: ComputerKeyId


@dataclass(frozen=True, slots=True, kw_only=True)
# pylint: disable-next=too-many-instance-attributes  # What a timing keeps between two threads.
class _Timing:
    """One run of a timing: who asked, its task, what it times and how far it got.

    ``models`` holds the models that this run measures, out of ``total``; a retry leaves out the
    ``done_before`` ones that the task timed already. ``stored_paths`` holds the path of every
    imported medium in the local store, earliest first. Only the core's thread changes the last two
    fields. ``timed`` gains each model whose speed was kept, and ``cancelled`` is set once the list
    of background work answers that the person cancelled.
    """

    person: PersonId
    progress: TaskProgress
    models: tuple[ModelId, ...]
    total: int
    writes_record: bool
    stored_paths: tuple[str, ...]
    done_before: int
    timed: set[ModelId] = field(default_factory=set)
    cancelled: threading.Event = field(default_factory=threading.Event)


class ModelTimings:
    """Serves TimingLine with the models worker, as background work (UC-26 E4.2).

    The plan of an inference run and the retry of a timing reach it too (UC-33 main.2, UC-50 V2).
    """

    def __init__(self, own: OwnFile, ports: TimingPorts) -> None:
        """Keep the module's file and the ports of a timing.

        Args:
            own: The module's own file, open for writing.
            ports: What a timing needs from outside the file.
        """
        self._own = own
        self._store = TimingStore(own)
        self._ports = ports

    def time(self, expert: PersonId, models: Sequence[ModelId]) -> None:
        """Start the timing of each model, and return before the worker answers.

        Args:
            expert: The expert who asks, whose list of background work shows the timing.
            models: The models to time, each one time.

        Raises:
            UnknownIdentifierError: When a model does not exist (P2), before any work starts.
        """
        store = ModelStore(self._own)
        for model in models:
            store.facts(model)
        if not models:
            return
        self._begin(expert, tuple(models), writes_record=True)

    def time_for_plan(self, member: PersonId, detector: ModelId) -> None:
        """Start the timing that a plan of inference runs needs, unless one waits or runs.

        The timing writes no record, since only an expert's ``time_models`` may write one.

        Args:
            member: The person who asked for the plan, whose list of background work shows it.
            detector: The detector that has no speed on this computer.
        """
        if any(self._ports.is_going(task) for task in self._store.tasks_that_lack(detector)):
            return
        self._begin(member, (detector,), writes_record=False)

    def start_retried(self) -> None:
        """Start again each timing that a person retried in the list of background work.

        The task keeps the models that it timed before it failed or was cut, so only the others
        are measured (UC-50 V2).
        """
        for task in self._ports.work.retried(TaskKind.INFERENCE):
            listed = self._store.timing_of(task)
            if listed is not None:
                self._run(self._ports.work.resume(task), listed)

    def _begin(self, person: PersonId, models: tuple[ModelId, ...], *, writes_record: bool) -> None:
        """List a new timing, keep what it times and measure it on a thread of its own."""
        progress = self._ports.work.start(
            TaskKind.INFERENCE, person, len(models), HardwareUse.QUICK_REQUEST
        )
        self._store.begin(progress.task, person, models, writes_record=writes_record)
        self._run(progress, ListedTiming(person, models, frozenset(), writes_record))

    def _run(self, progress: TaskProgress, listed: ListedTiming) -> None:
        # Only this thread may read the module's file, so it reads the paths here. The thread apart
        # looks for the files, since a season's worth of them would hold the core too long (QA-9).
        rows = self._own.connection.execute(_EARLIEST_PATHS)
        timing = _Timing(
            person=listed.person,
            progress=progress,
            models=tuple(model for model in listed.models if model not in listed.timed),
            total=len(listed.models),
            writes_record=listed.writes_record,
            stored_paths=tuple(str(store_path) for (store_path,) in rows),
            done_before=len(listed.timed),
            timed=set(listed.timed),
        )
        # The name holds the task, so each call's work runs beside the others of this computer.
        self._ports.apart.run_apart(f"model timing {progress.task}", partial(self._measure, timing))

    def _sample(self, stored_paths: Sequence[str]) -> list[Path]:
        """Give the photos that every timing on this computer runs over.

        The sample holds the photos of the earliest records, so one timing compares with the next
        (UC-26 E4). A clip holds many frames, so its time would not compare with a photo's.
        """
        sample: list[Path] = []
        for store_path in stored_paths:
            path = joined(self._ports.media_store, store_path)
            if not is_clip(path) and path.is_file():
                sample.append(path)
                if len(sample) == TIMING_SAMPLE_SIZE:
                    break
        return sample

    def _sheets(
        self, models: Sequence[ModelId], sample: list[Path]
    ) -> tuple[tuple[ModelId, JobSheet], ...]:
        """Make the sheet of each model whose weights this computer holds."""
        sheets: list[tuple[ModelId, JobSheet]] = []
        for model in models:
            try:
                runnable = self._ports.model_files.runnable(model)
            except (FileNotFoundError, ValueError) as error:
                # The other models are still timed, and the task counts this one as untimed.
                _LOG.warning("model %s not timed: %s", model, error)
                continue
            sheet = JobSheet.create(
                JobKind.TIMING, str(model), list(runnable.weights), sample, runnable.settings
            )
            sheets.append((model, sheet))
        return tuple(sheets)

    def _measure(self, timing: _Timing, apart: ThreadApart) -> None:
        """Run on the thread apart: find the sample, wait for each timing and hand it back."""
        sample = self._sample(timing.stored_paths)
        if not sample:
            # Without a sample no timing is made (B1 of the contract), so the task says why.
            apart.hand_back(partial(self._end, timing, has_sample=False))
            return
        sheets = self._sheets(timing.models, sample)
        # A cancel may have come while this thread searched, so it asks before the first model.
        _report(apart, partial(self._advance, timing, 0))
        for done, (model, sheet) in enumerate(sheets, start=timing.done_before + 1):
            # The timing stops between two models, since the worker's run in hand cannot be cut.
            if timing.cancelled.is_set() or apart.stopping:
                apart.hand_back(timing.progress.stopped)
                return
            try:
                minutes = self._ports.worker.measure(sheet)
            except WorkerJobError as error:
                _LOG.warning("model %s not timed: %s", model, error)
                # A model that fails is a finished unit too, and its report may carry a cancel.
                _report(apart, partial(self._advance, timing, done))
                continue
            _report(apart, partial(self._keep, timing, model, minutes, done))
        apart.hand_back(partial(self._end, timing, has_sample=True))

    def _keep(self, timing: _Timing, model: ModelId, minutes: float, done: int) -> None:
        """Run on the core's thread: keep one speed and report its model as finished."""
        try:
            if timing.writes_record:
                self._record(timing, model, minutes)
            self._store.keep(timing.progress.task, model, minutes)
            timing.timed.add(model)
        finally:
            # A record that cannot be saved leaves its model untimed. The unit is reported all the
            # same, so a cancel made during this model stops the next one (UC-50 V1).
            self._advance(timing, done)

    def _record(self, timing: _Timing, model: ModelId, minutes: float) -> None:
        body = TimingBody(model=model, minutes_per_1000_media=minutes)
        record = make_record(
            self._ports.clock,
            record_type=RecordType.MODEL_TIMING,
            version=RECORD_VERSION,
            author=timing.person,
            key=self._ports.key,
            body=body.model_dump(mode="json"),
        )
        self._ports.outbox.append(record)

    def _advance(self, timing: _Timing, done: int) -> None:
        """Run on the core's thread: report the finished models and keep the answer.

        A retried task already counts the models that it finished, and a count never falls.
        """
        if not timing.progress.advance(max(done, timing.progress.progress.units_done)):
            timing.cancelled.set()

    def _end(self, timing: _Timing, *, has_sample: bool) -> None:
        """Run on the core's thread: end the task with what the timing gave."""
        # A cancel may have come since the last report, and a failed or finished end would lose
        # it, so the same count is reported once more (UC-50 V1.2).
        self._advance(timing, timing.progress.progress.units_done)
        total = timing.total
        untimed = total - len(timing.timed)
        if timing.cancelled.is_set():
            timing.progress.stopped()
        elif not has_sample:
            timing.progress.fail(NO_PHOTOS)
        elif untimed:
            timing.progress.fail(NOT_ALL_TIMED.format(untimed=untimed, total=total))
        else:
            timing.progress.finish()


def _report(apart: ThreadApart, step: Callable[[], None]) -> None:
    """Hand a step to the core's thread and wait until it ran, so a cancel stops the next model.

    Without the wait, the thread apart would send the next model before the core's thread told it
    of the cancel. A closing core drops the queued steps, so the wait also ends when PACHA closes.
    """
    ran = threading.Event()

    def run() -> None:
        try:
            step()
        finally:
            # A step that fails ends the wait too; the core's thread logs the failure.
            ran.set()

    apart.hand_back(run)
    while not ran.is_set() and not apart.stopping:
        ran.wait(_REPORT_WAIT_SECONDS)
