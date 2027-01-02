"""Tests that the core starts the real models worker, runs its jobs and stops it (S9 of D-1061).

Each test starts ``python -m pacha_worker`` through WorkerProcess, the adapter of WorkerPort, and
runs the tiny detector that tests/support/detectors.py writes into the test's folder, on invented
photos (C23 of D-1066).
"""

import datetime as dt
import subprocess
import sys
import threading
from collections.abc import Iterator
from pathlib import Path
from typing import Final
from uuid import UUID

import pytest

from pacha.models.adapters import ADAPTERS, PACKED_WORKER, WorkerProcess, worker_command
from pacha.models.ports import WorkerJobError
from pacha.models.worker_messages import (
    FROM_WORKER,
    BoxClassifier,
    Detected,
    Ended,
    FromWorker,
    JobKind,
    JobOutcome,
    JobSheet,
    LearnedField,
    MediumUnread,
    RunSettings,
    Timed,
)
from pacha.shared_kernel.enumerations import StopReason
from pacha.shared_kernel.identifiers import InferenceRunId, ObservationFieldId
from pacha_worker import TELEMETRY_SWITCH
from tests.support.classifiers import tiny_classifier
from tests.support.detectors import TINY_INPUT, tiny_detector, uniform_photo
from tests.support.grey_clips import grey_clip
from tests.support.worker import WorkerResults

# A worker on a busy node may take some seconds to start, so each wait allows a minute.
_WAIT: Final = 60.0
_RUN: Final = InferenceRunId(UUID("01900000-0000-7000-8000-000000000001"))


@pytest.fixture
def results() -> WorkerResults:
    return WorkerResults(_WAIT)


@pytest.fixture
def worker(results: WorkerResults) -> Iterator[WorkerProcess]:
    with WorkerProcess(results) as adapter:
        yield adapter


@pytest.fixture
def photos(tmp_path: Path) -> list[Path]:
    return [uniform_photo(tmp_path / f"grey-{grey}.png", grey) for grey in (255, 128, 0)]


def _sheet(kind: JobKind, subject: str, weights: list[Path], media: list[Path]) -> JobSheet:
    return JobSheet.create(kind, subject, weights, media, RunSettings(input_size=TINY_INPUT))


def _finished(subject: str) -> Ended:
    return Ended(subject=subject, outcome=JobOutcome.FINISHED)


def _printed(message: FromWorker) -> str:
    """Give the Python statement that writes the message as a worker's line."""
    return f"print({FROM_WORKER.dump_json(message).decode()!r}, flush=True)"


def test_the_worker_runs_the_tiny_detector_on_three_invented_photos_then_stops(
    tmp_path: Path, worker: WorkerProcess, results: WorkerResults, photos: list[Path]
) -> None:
    weights = tiny_detector(tmp_path / "tiny.onnx")

    worker.submit(_sheet(JobKind.INFERENCE, str(_RUN), [weights], photos))

    assert results.wait_for_ends(1) == [Ended(subject=str(_RUN), outcome=JobOutcome.FINISHED)]
    detected = [message for message in results.messages if isinstance(message, Detected)]
    assert [message.medium for message in detected] == photos
    scores = [[box.score for box in message.boxes] for message in detected]
    # Each score is a candidate's weight times the photo's brightness: 1, 128/255 and 0. The
    # detector averages 3,072 values in 32-bit floats, which leaves an error of about 1 in 10^5.
    grey = 128 / 255
    assert scores[0] == pytest.approx([0.9, 0.5, 0.3])
    assert scores[1] == pytest.approx([0.9 * grey, 0.5 * grey, 0.3 * grey], rel=1e-5)
    assert scores[2] == []
    assert worker.wait_until_stopped(_WAIT)


def test_the_worker_gives_one_result_for_each_photo_and_clip_and_instants_to_the_clips_boxes(
    tmp_path: Path, worker: WorkerProcess, results: WorkerResults
) -> None:
    weights = tiny_detector(tmp_path / "tiny.onnx")
    first, last = (uniform_photo(tmp_path / f"grey-{grey}.png", grey) for grey in (255, 128))
    clip = grey_clip(tmp_path / "clip.mp4", 25, step=5, first=80)
    # Five frames of a clip of 10 a second make a step of half a second.
    sheet = _sheet(JobKind.INFERENCE, str(_RUN), [weights], [first, clip, last])

    worker.submit(sheet.with_frame_stride(5))
    results.wait_for_ends(1)

    *detected, ended = results.messages
    instants = {
        message.medium: {box.instant for box in message.boxes}
        for message in detected
        if isinstance(message, Detected)
    }
    half = dt.timedelta(milliseconds=500)
    assert instants == {first: {None}, clip: {half * number for number in range(6)}, last: {None}}
    assert (len(detected), ended) == (3, _finished(str(_RUN)))


def test_the_worker_names_the_detectors_boxes_with_a_classifier(
    tmp_path: Path, worker: WorkerProcess, results: WorkerResults, photos: list[Path]
) -> None:
    species = ObservationFieldId(UUID("01900000-0000-7000-8000-00000000000a"))
    # Every channel of a white photo adds 1 to the second category.
    classifier = tiny_classifier(tmp_path / "species.onnx", [(0.0, 1.0)] * 3, TINY_INPUT)
    sheet = _sheet(
        JobKind.INFERENCE, str(_RUN), [tiny_detector(tmp_path / "tiny.onnx")], photos[:1]
    ).with_classifiers(
        [
            (
                classifier,
                BoxClassifier(TINY_INPUT, (LearnedField(species, ("puma", "tapir")),), (0,)),
            )
        ]
    )

    worker.submit(sheet)

    assert results.wait_for_ends(1) == [_finished(str(_RUN))]
    (detected,) = [message for message in results.messages if isinstance(message, Detected)]
    first, *others = detected.boxes
    assert [box.rankings for box in others] == [()] * len(others)
    (ranking,) = first.rankings
    assert (ranking.classifier, ranking.field) == (0, species)
    assert [each.category for each in ranking.categories] == ["tapir", "puma"]


def test_the_worker_leaves_no_telemetry_store_in_the_users_folders(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, results: WorkerResults, photos: list[Path]
) -> None:
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("XDG_CACHE_HOME", str(home / ".cache"))
    # The test's own process imported the worker's package, which set the switch; the worker
    # must set it again by itself.
    monkeypatch.delenv(TELEMETRY_SWITCH, raising=False)
    weights = tiny_detector(tmp_path / "tiny.onnx")

    with WorkerProcess(results) as adapter:
        adapter.submit(_sheet(JobKind.INFERENCE, "run-1", [weights], photos[:1]))
        results.wait_for_ends(1)
        assert adapter.wait_until_stopped(_WAIT)

    assert not list(home.rglob("*"))


def test_a_timing_through_the_worker_gives_the_minutes_of_1000_media(
    tmp_path: Path, worker: WorkerProcess, photos: list[Path]
) -> None:
    weights = tiny_detector(tmp_path / "tiny.onnx")

    minutes = worker.measure(_sheet(JobKind.TIMING, "model-1", [weights], photos))

    assert minutes > 0.0
    assert worker.wait_until_stopped(_WAIT)


def test_a_failed_timing_raises_with_the_workers_reason(
    worker: WorkerProcess, photos: list[Path]
) -> None:
    with pytest.raises(WorkerJobError, match=r"failed: ValueError: .*one ONNX file"):
        worker.measure(_sheet(JobKind.TIMING, "model-1", [], photos))


def test_measure_refuses_a_sheet_of_another_kind_and_starts_no_worker(
    worker: WorkerProcess, photos: list[Path]
) -> None:
    with pytest.raises(ValueError, match="only a sheet of kind Timing"):
        worker.measure(_sheet(JobKind.INFERENCE, "model-1", [], photos))

    assert not worker.running


def test_a_stopped_long_run_ends_stopped_before_its_last_medium(
    tmp_path: Path, worker: WorkerProcess, results: WorkerResults
) -> None:
    weights = tiny_detector(tmp_path / "tiny.onnx")
    many = [uniform_photo(tmp_path / "white.png", 255)] * 2000

    def stop_at_first_result(message: FromWorker) -> None:
        results(message)
        if isinstance(message, Detected) and len(results.messages) == 1:
            worker.stop(_RUN)

    with WorkerProcess(stop_at_first_result) as stopping:
        worker = stopping
        stopping.submit(_sheet(JobKind.INFERENCE, str(_RUN), [weights], many))

        assert results.wait_for_ends(1) == [Ended(subject=str(_RUN), outcome=JobOutcome.STOPPED)]
    assert len(results.messages) - 1 < len(many)


def test_the_next_job_after_a_stop_starts_the_worker_again(
    tmp_path: Path, worker: WorkerProcess, results: WorkerResults, photos: list[Path]
) -> None:
    weights = tiny_detector(tmp_path / "tiny.onnx")
    worker.submit(_sheet(JobKind.RECOMPUTE, "run-1", [weights], photos[:1]))
    results.wait_for_ends(1)
    assert worker.wait_until_stopped(_WAIT)

    worker.submit(_sheet(JobKind.RECOMPUTE, "run-2", [weights], photos[:1]))

    assert [end.subject for end in results.wait_for_ends(2)] == ["run-1", "run-2"]


def test_a_closed_worker_takes_no_other_sheet(
    results: WorkerResults, photos: list[Path], tmp_path: Path
) -> None:
    # A timing of several models asks for the next one after PACHA began to close (D-1060).
    weights = [tiny_detector(tmp_path / "tiny.onnx")]
    adapter = WorkerProcess(results)
    adapter.close()

    with pytest.raises(WorkerJobError, match="closed"):
        adapter.submit(_sheet(JobKind.INFERENCE, str(_RUN), weights, photos))
    with pytest.raises(WorkerJobError, match="closed"):
        adapter.measure(_sheet(JobKind.TIMING, str(_RUN), weights, photos))

    assert not results.ends()


@pytest.mark.parametrize("core", ["pacha-core", "pacha-core.exe"])
def test_a_packed_core_starts_the_worker_packed_beside_it(tmp_path: Path, core: str) -> None:
    program = tmp_path / core

    beside = tmp_path / (PACKED_WORKER + program.suffix)
    assert worker_command(str(program), packed=True) == (str(beside),)
    assert worker_command(sys.executable, packed=False) == (sys.executable, "-m", "pacha_worker")


def test_an_installed_core_starts_the_packed_worker_with_no_command_given(
    tmp_path: Path,
    results: WorkerResults,
    photos: list[Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # PyInstaller marks the program of an installation as frozen, and that program runs no module.
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(tmp_path / "pacha-core"))
    asked: list[tuple[str, ...]] = []

    def refuse(command: tuple[str, ...], **_: object) -> None:
        asked.append(command)
        raise FileNotFoundError(command[0])

    monkeypatch.setattr(subprocess, "Popen", refuse)
    adapter = WorkerProcess(results)

    with pytest.raises(FileNotFoundError):
        adapter.submit(
            _sheet(JobKind.INFERENCE, str(_RUN), [tiny_detector(tmp_path / "tiny.onnx")], photos)
        )

    assert asked == [(str(tmp_path / PACKED_WORKER),)]


def test_a_second_sheet_of_a_running_subject_is_refused_and_the_first_job_ends_finished(
    tmp_path: Path, results: WorkerResults
) -> None:
    weights = tiny_detector(tmp_path / "tiny.onnx")
    # The worker writes ahead of the core by at most a full pipe, a few hundred results, so the
    # second sheet reaches it while the first job still runs.
    many = [uniform_photo(tmp_path / "white.png", 255)] * 2000
    sheet = _sheet(JobKind.INFERENCE, str(_RUN), [weights], many)

    def send_again_at_first_result(message: FromWorker) -> None:
        if isinstance(message, Detected) and not results.messages:
            adapter.submit(sheet)
        results(message)

    with WorkerProcess(send_again_at_first_result) as adapter:
        adapter.submit(sheet)

        assert results.wait_for_ends(2) == [
            Ended(
                subject=str(_RUN),
                outcome=JobOutcome.REFUSED,
                reason=f"a job for {_RUN} already waits or runs",
            ),
            _finished(str(_RUN)),
        ]
        assert adapter.wait_until_stopped(_WAIT)
    detected = [message for message in results.messages if isinstance(message, Detected)]
    assert len(detected) == len(many)


def test_a_sheet_that_the_receiver_sends_for_the_subject_that_just_ended_runs(
    tmp_path: Path, results: WorkerResults, photos: list[Path]
) -> None:
    weights = tiny_detector(tmp_path / "tiny.onnx")
    sheet = _sheet(JobKind.RECOMPUTE, "sequence-1", [weights], photos[:1])

    def send_again_at_first_end(message: FromWorker) -> None:
        if isinstance(message, Ended) and not results.ends():
            adapter.submit(sheet)
        results(message)

    with WorkerProcess(send_again_at_first_end) as adapter:
        adapter.submit(sheet)

        ends = results.wait_for_ends(2)
        assert ends == [_finished("sequence-1"), _finished("sequence-1")]
        assert adapter.wait_until_stopped(_WAIT)


def test_a_stop_that_the_receiver_sends_for_the_subject_that_just_ended_reaches_no_worker(
    tmp_path: Path, results: WorkerResults
) -> None:
    read = tmp_path / "read.jsonl"
    # A stand-in worker ends its one job, then keeps every later line it reads in a file.
    ends_and_keeps: Final = "; ".join(
        [
            "import sys",
            "sys.stdin.readline()",
            _printed(_finished(str(_RUN))),
            "open(sys.argv[1], 'w', encoding='utf-8').write(sys.stdin.read())",
        ]
    )

    def stop_at_the_end(message: FromWorker) -> None:
        if isinstance(message, Ended):
            adapter.stop(_RUN)
        results(message)

    command = (sys.executable, "-c", ends_and_keeps, str(read))
    with WorkerProcess(stop_at_the_end, command) as adapter:
        adapter.submit(_sheet(JobKind.INFERENCE, str(_RUN), [], []))

        assert results.wait_for_ends(1) == [_finished(str(_RUN))]
        assert adapter.wait_until_stopped(_WAIT)
    assert read.read_text(encoding="utf-8") == ""


def test_a_second_timing_of_a_model_that_is_timed_is_refused_and_the_first_gives_its_minutes(
    tmp_path: Path, photos: list[Path]
) -> None:
    weights = tiny_detector(tmp_path / "tiny.onnx")
    sheet = _sheet(JobKind.TIMING, "model-1", [weights], photos)
    timed, release = threading.Event(), threading.Event()
    minutes: list[float] = []

    def hold_the_timing(message: FromWorker) -> None:
        # The receiver holds the first timing's result, so that timing still waits for its end
        # when the second timing asks.
        if isinstance(message, Timed):
            timed.set()
            release.wait(_WAIT)

    with WorkerProcess(hold_the_timing) as adapter:
        first = threading.Thread(target=lambda: minutes.append(adapter.measure(sheet)))
        first.start()
        try:
            assert timed.wait(_WAIT)
            with pytest.raises(WorkerJobError, match=r"^refused: a job for model-1 already waits"):
                adapter.measure(sheet)
        finally:
            release.set()
            first.join(_WAIT)

    assert len(minutes) == 1
    assert minutes[0] > 0.0


def test_a_model_is_timed_again_once_its_first_timing_has_ended(results: WorkerResults) -> None:
    # W8 refuses a second timing of a model only while the first runs, so the end of a timing
    # must free its model for the next one. Each start of this stand-in worker gives one timing.
    times_once: Final = "; ".join(
        [
            "import sys",
            "sys.stdin.readline()",
            _printed(Timed(subject="model-1", minutes_per_1000_media=2.5)),
            _printed(_finished("model-1")),
            "sys.stdin.read()",
        ]
    )
    sheet = _sheet(JobKind.TIMING, "model-1", [], [])

    with WorkerProcess(results, (sys.executable, "-c", times_once)) as adapter:
        first = adapter.measure(sheet)
        assert adapter.wait_until_stopped(_WAIT)
        second = adapter.measure(sheet)
        assert adapter.wait_until_stopped(_WAIT)

    assert (first, second) == (2.5, 2.5)


def test_a_timing_of_a_subject_that_a_job_holds_fails_before_it_leaves_the_core(
    results: WorkerResults,
) -> None:
    waits: Final = "import sys; sys.stdin.read()"

    with WorkerProcess(results, command=(sys.executable, "-c", waits)) as adapter:
        adapter.submit(_sheet(JobKind.INFERENCE, "model-1", [], []))

        with pytest.raises(WorkerJobError, match=r"^refused: a job for model-1 already waits"):
            adapter.measure(_sheet(JobKind.TIMING, "model-1", [], []))

    # The stand-in worker stops at the end of its input and owes an end to the first sheet only,
    # since the timing never reached it.
    assert results.ends() == [
        Ended(
            subject="model-1",
            outcome=JobOutcome.FAILED,
            reason="the models worker stopped with exit code 0",
            stop_reason=StopReason.CRASH_OR_SHUTDOWN,
        )
    ]


def test_a_refused_sheet_of_a_timed_model_leaves_the_timing_its_minutes(
    results: WorkerResults,
) -> None:
    unread = MediumUnread(subject="model-1", medium=Path("gone.jpg"), reason="no such file")
    refused = Ended(subject="model-1", outcome=JobOutcome.REFUSED, reason="already runs")
    timed = Timed(subject="model-1", minutes_per_1000_media=2.5)
    # A stand-in worker answers the timing's first medium, then refuses the second sheet while
    # the timing runs, as the real worker does (W3).
    answers_both: Final = "; ".join(
        [
            "import sys",
            "sys.stdin.readline()",
            _printed(unread),
            "sys.stdin.readline()",
            *(_printed(message) for message in (refused, timed, _finished("model-1"))),
            "sys.stdin.read()",
        ]
    )
    sheet = _sheet(JobKind.TIMING, "model-1", [], [])
    minutes: list[float] = []

    def send_a_sheet_of_the_model_at_first_result(message: FromWorker) -> None:
        if isinstance(message, MediumUnread):
            adapter.submit(_sheet(JobKind.INFERENCE, "model-1", [], []))
        results(message)

    command = (sys.executable, "-c", answers_both)
    with WorkerProcess(send_a_sheet_of_the_model_at_first_result, command) as adapter:
        minutes.append(adapter.measure(sheet))

        assert results.wait_for_ends(2) == [refused, _finished("model-1")]
        assert adapter.wait_until_stopped(_WAIT)
    assert minutes == [2.5]


def test_a_worker_that_dies_gives_each_job_it_owed_a_failed_end(results: WorkerResults) -> None:
    dies: Final = "import sys; sys.stdin.readline(); sys.stdin.readline(); sys.exit(3)"
    failed = Ended(
        subject="run-1",
        outcome=JobOutcome.FAILED,
        reason="the models worker stopped with exit code 3",
        stop_reason=StopReason.CRASH_OR_SHUTDOWN,
    )

    with WorkerProcess(results, command=(sys.executable, "-c", dies)) as adapter:
        # Two sheets of one subject are two jobs owed an end, even when the worker would refuse
        # the second.
        adapter.submit(_sheet(JobKind.INFERENCE, "run-1", [], []))
        adapter.submit(_sheet(JobKind.INFERENCE, "run-1", [], []))

        assert results.wait_for_ends(2) == [failed, failed]


def test_a_sheet_that_the_receiver_sends_at_a_failed_end_runs_on_a_new_worker_until_stopped(
    results: WorkerResults,
) -> None:
    stopped = Ended(subject=str(_RUN), outcome=JobOutcome.STOPPED)
    # A stand-in worker dies owing the two sheets of run-1. Started again for the next run, it
    # ends that run as stopped once the stop reaches it. It quits after a minute, so a stop that
    # never comes fails the test instead of leaving close waiting for the worker forever.
    dies_then_stops: Final = "\n".join(
        [
            "import os, sys, threading",
            f"quits = threading.Timer({_WAIT}, os._exit, (4,))",
            "quits.daemon = True",
            "quits.start()",
            "if 'run-1' in sys.stdin.readline():",
            "    sys.stdin.readline()",
            "    sys.exit(3)",
            "if 'stop_job' in sys.stdin.readline():",
            f"    {_printed(stopped)}",
            "sys.stdin.read()",
        ]
    )
    handing: list[threading.Thread] = []

    def send_the_next_sheet_at_the_first_end(message: FromWorker) -> None:
        # The queue sends its next sheet when a run ends, a failed end included (D-1079). The
        # receiver runs on the thread that hands the dead worker's results, so the test keeps it.
        if isinstance(message, Ended) and not results.ends():
            handing.append(threading.current_thread())
            adapter.submit(_sheet(JobKind.INFERENCE, str(_RUN), [], []))
        results(message)

    command = (sys.executable, "-c", dies_then_stops)
    with WorkerProcess(send_the_next_sheet_at_the_first_end, command) as adapter:
        adapter.submit(_sheet(JobKind.INFERENCE, "run-1", [], []))
        adapter.submit(_sheet(JobKind.INFERENCE, "run-1", [], []))
        assert [end.outcome for end in results.wait_for_ends(2)] == [JobOutcome.FAILED] * 2
        # Once that thread ends, the second failed end has passed the check that stops a worker,
        # which must leave the new worker running.
        handing[0].join(_WAIT)
        assert adapter.running

        adapter.stop(_RUN)

        assert results.wait_for_ends(3)[2] == stopped
        assert adapter.wait_until_stopped(_WAIT)


def test_a_worker_that_writes_no_message_is_stopped_and_its_jobs_fail(
    results: WorkerResults,
) -> None:
    babbles: Final = "import sys; sys.stdin.readline(); print('hi', flush=True); sys.stdin.read()"

    with WorkerProcess(results, command=(sys.executable, "-c", babbles)) as adapter:
        adapter.submit(_sheet(JobKind.INFERENCE, "run-1", [], []))

        (end,) = results.wait_for_ends(1)
    assert end.outcome is JobOutcome.FAILED
    assert end.reason is not None
    assert end.reason.startswith("the models worker sent a line that is no message")


def test_a_stop_for_a_job_the_worker_does_not_hold_sends_nothing(worker: WorkerProcess) -> None:
    worker.stop(_RUN)

    assert not worker.running


def test_the_table_of_adapters_names_the_worker_process() -> None:
    assert ADAPTERS.worker is WorkerProcess
