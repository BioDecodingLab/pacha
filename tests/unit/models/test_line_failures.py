"""Unit tests of the line of runs when a save, a read, a subscriber or the worker's program fails.

One long run holds the worker at a time, so a failure that kept its place would stop every run
behind it until PACHA opened again, and PACHA stays in the system tray for days (D-1060). Each
test breaks one step and asks that the runs behind it still start (UC-33 E3, E8), or that a later
look completes the step, so the list and the run's record agree again (UC-50).
"""

import dataclasses
import logging
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest
from sqlcipher3 import dbapi2 as sqlcipher

from pacha.desktop_shell.work import ShellTaskProgress, ShellWork
from pacha.models.errors import InferenceRunNotCancellable
from pacha.models.run_bodies import InferenceRunBody
from pacha.models.run_journal import RunJournals
from pacha.models.run_tasks import RUN_ENDED, WORKER_NOT_STARTED
from pacha.models.worker_messages import Detected, DetectedBox, JobOutcome
from pacha.shared_kernel.dtos import Box
from pacha.shared_kernel.enumerations import StopReason, TaskState
from pacha.shared_kernel.identifiers import ComputerKeyId, InferenceRunId
from pacha.shared_kernel.records import Record
from tests.support.bus import arrival
from tests.support.file_lock import locked
from tests.support.inference import current_detector, runs
from tests.support.models import (
    COORDINATOR,
    KEY,
    PRACTITIONER,
    FakeOutbox,
    FakeStride,
    ModelsWorld,
)
from tests.support.run_line import (
    current_model,
    cut_and_open,
    detect,
    end,
    journal_of,
    press_retry,
    reason,
    run_lines,
    run_records,
    start_over,
    start_runs,
    state,
    task_of,
)

if TYPE_CHECKING:
    from collections.abc import Callable

_OFFICE_KEY = ComputerKeyId("c" * 64)
_ANIMAL = DetectedBox(
    box=Box(bbox_x=0.1, bbox_y=0.1, bbox_width=0.5, bbox_height=0.5), category=0, score=0.9
)


class _Appends:
    """Stands between the line and the world's outbox, and fails where a test asks for it.

    Attributes:
        subscriber_fails: Whether a subscriber fails to take each act that the outbox keeps.
        disk_is_full: Whether the outbox refuses to keep an act.
        refuses: Tells which record the outbox refuses to keep, with the whole act that holds it.
    """

    def __init__(self, outbox: FakeOutbox, monkeypatch: pytest.MonkeyPatch) -> None:
        self.subscriber_fails = False
        self.disk_is_full = False
        self.refuses: Callable[[Record], bool] = lambda _: False
        self._append = outbox.append
        monkeypatch.setattr(outbox, "append", self.append)

    def append(self, *records: Record) -> None:
        """Keep the records of one act, unless the disk is full, then fail as the bus does."""
        if self.disk_is_full or any(self.refuses(record) for record in records):
            message = "database or disk is full"
            raise sqlcipher.OperationalError(message)
        self._append(*records)
        if self.subscriber_fails:
            message = "subscribers failed to handle their records"
            raise ExceptionGroup(message, [sqlcipher.OperationalError("the file is locked")])


def _refuse(*_: object) -> None:
    """Fail as a write or a read of a file that another program locked."""
    message = "database is locked"
    raise sqlcipher.OperationalError(message)


@dataclasses.dataclass
class _Lock:
    """Another program's lock on a file, which refuses one step of its writer while it is held."""

    held: bool = True

    @classmethod
    def on(cls, monkeypatch: pytest.MonkeyPatch, writer: object, step: str) -> "_Lock":
        """Hold a step of a class or a module until the test releases the lock."""
        lock = cls()
        write = getattr(writer, step)

        def attempt(*arguments: Any, **named: Any) -> Any:  # noqa: ANN401  # The step's own types.
            if lock.held:
                _refuse()
            return write(*arguments, **named)

        monkeypatch.setattr(writer, step, attempt)
        return lock


def _states(world: ModelsWorld) -> list[object]:
    """Give the state in each InferenceRun record that this computer made, in order."""
    return [record.body["state"] for record in run_records(world)]


def test_a_subscriber_that_fails_at_each_record_stops_no_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    with ModelsWorld.open(tmp_path) as world:
        appends = _Appends(world.outbox, monkeypatch)
        first, second = start_runs(world, [1], [1])
        appends.subscriber_fails = True

        end(world, world.worker.submitted[0])

        assert [state(world, run) for run in (first, second)] == ["Finished", "Running"]
        assert [task_of(world, run).state for run in (first, second)] == [
            TaskState.FINISHED,
            TaskState.RUNNING,
        ]
        assert [sheet.subject for sheet in world.worker.submitted] == [str(first), str(second)]
        assert "did not take the records of a run: OperationalError" in caplog.text


def test_an_end_that_a_full_disk_refuses_is_recorded_at_a_later_look(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with ModelsWorld.open(tmp_path) as world:
        appends = _Appends(world.outbox, monkeypatch)
        first, second = start_runs(world, [1], [1])
        detect(world, world.worker.submitted[0], 1)
        appends.disk_is_full = True

        with pytest.raises(sqlcipher.OperationalError):
            end(world, world.worker.submitted[0])

        # Nothing of the end is lost, and the run that waited keeps its place in the line.
        assert [state(world, run) for run in (first, second)] == ["Running", "Queued"]
        assert [task_of(world, run).state for run in (first, second)] == [
            TaskState.RUNNING,
            TaskState.QUEUED,
        ]
        assert journal_of(world, first).exists()
        # The worker ended the run, so the line's estimates leave it out meanwhile.
        assert [found.run for found in world.runs.standings()] == [second]
        appends.disk_is_full = False
        world.runs.start_owed()
        assert [state(world, run) for run in (first, second)] == ["Finished", "Running"]
        assert task_of(world, first).state is TaskState.FINISHED
        assert not journal_of(world, first).exists()
        assert [sheet.subject for sheet in world.worker.submitted] == [str(first), str(second)]


@pytest.mark.parametrize(
    ("outcome", "report"), [(JobOutcome.FINISHED, "finish"), (JobOutcome.FAILED, "fail")]
)
def test_an_end_that_the_list_refuses_shows_at_a_later_look_and_is_recorded_once(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    outcome: JobOutcome,
    report: str,
) -> None:
    ended = "Finished" if outcome is JobOutcome.FINISHED else "Failed"
    with ModelsWorld.open(tmp_path) as world:
        (run,) = start_runs(world, [1])
        detect(world, world.worker.submitted[0], 1)
        lock = _Lock.on(monkeypatch, ShellTaskProgress, report)
        end(world, world.worker.submitted[0], outcome)
        world.runs.start_owed()
        assert (state(world, run), task_of(world, run).state) == (ended, TaskState.RUNNING)
        # A look follows each call of the window, so the log hears of the refusal once (QA-5).
        assert caplog.text.count("The list did not take the state of a run") == 1

        lock.held = False
        world.runs.start_owed()

        assert task_of(world, run).state is TaskState(ended)
        assert [record.body["state"] for record in run_records(world)] == ["Running", ended]


def test_a_waiting_run_whose_turn_the_list_refuses_works_and_shows_it_at_a_later_look(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with ModelsWorld.open(tmp_path) as world:
        first, second, third = start_runs(world, [1], [1], [1])
        lock = _Lock.on(monkeypatch, ShellWork, "resume")
        end(world, world.worker.submitted[0])
        assert (state(world, second), task_of(world, second).state) == ("Running", TaskState.QUEUED)

        lock.held = False
        world.runs.start_owed()

        assert task_of(world, second).state is TaskState.RUNNING
        assert (state(world, third), task_of(world, third).state) == ("Queued", TaskState.QUEUED)
        assert [sheet.subject for sheet in world.worker.submitted] == [str(first), str(second)]


def test_a_waiting_run_whose_stride_cannot_be_read_goes_out_at_a_later_look(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The stride lies in Synchronisation's file, which another program may lock (UC-33 E8).
    with ModelsWorld.open(tmp_path) as world:
        first, second, third = start_runs(world, [1], [1], [1])
        lock = _Lock.on(monkeypatch, FakeStride, "__call__")
        with pytest.raises(sqlcipher.OperationalError):
            end(world, world.worker.submitted[0])
        assert state(world, second) == "Queued"

        lock.held = False
        world.runs.start_owed()

        assert (state(world, second), state(world, third)) == ("Running", "Queued")
        assert [sheet.subject for sheet in world.worker.submitted] == [str(first), str(second)]


def test_a_start_whose_stride_cannot_be_read_leaves_no_run_behind(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with ModelsWorld.open(tmp_path) as world:
        current_detector(world)
        world.runs.start_owed()
        card = world.import_card([1])
        _Lock.on(monkeypatch, FakeStride, "__call__")

        with pytest.raises(sqlcipher.OperationalError):
            start_over(world, card)

        assert not run_records(world)


def test_a_retry_whose_stride_cannot_be_read_leaves_the_run_for_a_later_retry(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with ModelsWorld.open(tmp_path) as world:
        (run,) = start_runs(world, [1])
        cut_and_open(world)
        lock = _Lock.on(monkeypatch, FakeStride, "__call__")
        with pytest.raises(sqlcipher.OperationalError):
            world.service.retry_inference_run(PRACTITIONER, run)

        lock.held = False
        world.service.retry_inference_run(PRACTITIONER, run)

        assert (state(world, run), len(world.worker.submitted)) == ("Running", 2)


def _retry_after_a_cut(world: ModelsWorld) -> InferenceRunId:
    """Cut the power under one run, open PACHA again and press «Reintentar» in the list."""
    (run,) = start_runs(world, [1])
    cut_and_open(world)
    press_retry(world, run)
    return run


def test_a_retry_in_the_list_whose_record_is_refused_continues_at_a_later_look(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with ModelsWorld.open(tmp_path) as world:
        run = _retry_after_a_cut(world)
        appends = _Appends(world.outbox, monkeypatch)
        appends.disk_is_full = True
        world.runs.start_owed()
        assert state(world, run) == "Interrupted"

        appends.disk_is_full = False
        world.runs.start_owed()

        assert (state(world, run), task_of(world, run).state) == ("Running", TaskState.RUNNING)
        assert [sheet.subject for sheet in world.worker.submitted] == [str(run), str(run)]


def test_a_retry_that_the_list_refuses_to_take_up_works_and_shows_its_end(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The mark of her retry stays while the list refuses, and no look reads it as a new retry.
    with ModelsWorld.open(tmp_path) as world:
        run = _retry_after_a_cut(world)
        lock = _Lock.on(monkeypatch, ShellWork, "resume")
        world.runs.start_owed()
        world.runs.start_owed()
        assert state(world, run) == "Running"

        lock.held = False
        world.runs.start_owed()
        assert (state(world, run), task_of(world, run).state) == ("Running", TaskState.RUNNING)
        end(world, world.worker.submitted[-1])

        assert (state(world, run), task_of(world, run).state) == ("Finished", TaskState.FINISHED)
        assert len(world.worker.submitted) == 2


def test_a_retry_in_the_report_outlives_the_refused_end_of_a_retry_in_the_list(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with ModelsWorld.open(tmp_path) as world:
        run = _retry_after_a_cut(world)
        world.line_files.absent.add(current_model(world))
        lock = _Lock.on(monkeypatch, ShellTaskProgress, "fail")
        world.runs.start_owed()
        world.line_files.absent.clear()

        world.service.retry_inference_run(PRACTITIONER, run)
        lock.held = False
        world.runs.start_owed()

        assert (state(world, run), task_of(world, run).state) == ("Running", TaskState.RUNNING)


def test_a_retry_of_a_run_that_finished_before_the_cut_shows_it_finished(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The cut came before a later look could show the end that the list had refused.
    with ModelsWorld.open(tmp_path) as world:
        (run,) = start_runs(world, [1])
        lock = _Lock.on(monkeypatch, ShellTaskProgress, "finish")
        end(world, world.worker.submitted[0])
        lock.held = False
        cut_and_open(world)

        press_retry(world, run)
        world.runs.start_owed()

        assert task_of(world, run).state is TaskState.FINISHED
        assert [record.body["state"] for record in run_records(world)] == ["Running", "Finished"]


@pytest.mark.parametrize("step", ["start", "resume"])
def test_a_run_that_the_list_refuses_to_show_works_and_is_listed_once_at_a_later_look(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, step: str
) -> None:
    with ModelsWorld.open(tmp_path) as world:
        lock = _Lock.on(monkeypatch, ShellWork, step)
        (run,) = start_runs(world, [1])
        assert state(world, run) == "Running"

        lock.held = False
        world.runs.start_owed()

        (task,) = world.tasks()
        assert (task.task, task.state) == (task_of(world, run).task, TaskState.RUNNING)
        assert task.progress.units_total == 1
        assert [sheet.subject for sheet in world.worker.submitted] == [str(run)]


def test_a_run_that_ends_before_the_list_shows_it_is_listed_with_its_end(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with ModelsWorld.open(tmp_path) as world:
        lock = _Lock.on(monkeypatch, ShellWork, "start")
        (run,) = start_runs(world, [1])
        detect(world, world.worker.submitted[0], 1)
        end(world, world.worker.submitted[0])

        lock.held = False
        world.runs.start_owed()

        assert task_of(world, run).state is TaskState.FINISHED
        assert len(world.tasks()) == 1


def test_a_card_whose_first_record_is_refused_gets_its_run_after_a_restart(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with ModelsWorld.open(tmp_path) as world:
        current_detector(world)
        appends = _Appends(world.outbox, monkeypatch)
        first = world.import_card([1])
        appends.disk_is_full = True
        with pytest.raises(sqlcipher.OperationalError):
            world.runs.start_owed()
        # The list never shows a run that no record tells of.
        assert not world.tasks()

        appends.disk_is_full = False
        world.restart()
        second = world.import_card([1])
        world.runs.start_owed()

        bodies = [InferenceRunBody.model_validate_json(line) for line in run_lines(world)]
        assert {card for body in bodies for card in body.cards} == {first.card, second.card}
        assert len(world.tasks()) == 2


def test_a_card_whose_mark_is_refused_with_the_row_of_its_run_gets_no_second_run(
    tmp_path: Path,
) -> None:
    # The run even ends before the file takes either, so only the line's memory tells of it.
    with ModelsWorld.open(tmp_path) as world:
        current_detector(world)
        world.import_card([1])
        with locked(world.own):
            with pytest.raises(sqlcipher.OperationalError):
                world.runs.start_owed()
            end(world, world.worker.submitted[0])

        world.runs.start_owed()

        assert _states(world) == ["Running", "Finished"]
        assert len(world.worker.submitted) == 1
        assert world.rows("SELECT taken FROM classification_owed") == [(1,)]


def test_a_second_press_of_retry_in_the_report_continues_the_run_once(tmp_path: Path) -> None:
    # The report reads the module's file, whose row still says Interrupted after the first press.
    with ModelsWorld.open(tmp_path) as world:
        (run,) = start_runs(world, [1])
        cut_and_open(world)
        with locked(world.own):
            world.service.retry_inference_run(PRACTITIONER, run)
        assert state(world, run) == "Interrupted"

        world.service.retry_inference_run(PRACTITIONER, run)
        end(world, world.worker.submitted[-1])

        assert _states(world) == ["Running", "Interrupted", "Running", "Finished"]
        assert len(world.worker.submitted) == 2


@pytest.mark.parametrize("outcome", [JobOutcome.FINISHED, JobOutcome.FAILED])
def test_a_run_that_ended_behind_a_lock_is_neither_continued_nor_cancelled(
    tmp_path: Path, outcome: JobOutcome
) -> None:
    # The animal that it found gives the finished run a Proposal record before its own end.
    ended = "Finished" if outcome is JobOutcome.FINISHED else "Failed"
    with ModelsWorld.open(tmp_path) as world:
        (run,) = start_runs(world, [1])
        cut_and_open(world)
        with locked(world.own):
            world.service.retry_inference_run(PRACTITIONER, run)
            detect(world, world.worker.submitted[-1], 1, _ANIMAL)
            end(world, world.worker.submitted[-1], outcome)
        assert state(world, run) == "Interrupted"

        world.service.retry_inference_run(PRACTITIONER, run)
        with pytest.raises(InferenceRunNotCancellable):
            world.service.cancel_inference_run(PRACTITIONER, run)
        world.outbox.bus.catch_up()

        assert _states(world) == ["Running", "Interrupted", "Running", ended]
        assert (state(world, run), len(world.worker.submitted)) == (ended, 2)


def test_a_second_cancel_of_a_run_that_the_worker_still_stops_writes_no_second_end(
    tmp_path: Path,
) -> None:
    with ModelsWorld.open(tmp_path) as world:
        (run,) = start_runs(world, [1])
        with locked(world.own):
            world.service.cancel_inference_run(PRACTITIONER, run)
        assert state(world, run) == "Running"

        with pytest.raises(InferenceRunNotCancellable):
            world.service.cancel_inference_run(PRACTITIONER, run)

        assert _states(world) == ["Running", "Failed"]


def _interrupted_behind_a_lock(world: ModelsWorld) -> InferenceRunId:
    """Cut a run and open PACHA while the file refuses its Interrupted row, which stays Running."""
    (run,) = start_runs(world, [1])
    world.restart()
    with locked(world.own), pytest.raises(sqlcipher.OperationalError):
        world.runs.start_owed()
    world.shell.service.recover_background_work(PRACTITIONER)
    assert state(world, run) == "Running"
    return run


def test_a_run_whose_interruption_the_file_refuses_continues_after_a_retry_in_the_list(
    tmp_path: Path,
) -> None:
    # The list must not tell her that the run ended (UC-33 E3).
    with ModelsWorld.open(tmp_path) as world:
        run = _interrupted_behind_a_lock(world)

        press_retry(world, run)
        world.runs.start_owed()

        assert _states(world) == ["Running", "Interrupted", "Running"]
        first, interrupted, again = run_records(world)
        assert interrupted.superseded_record == first.identifier
        assert again.superseded_record == interrupted.identifier
        assert task_of(world, run).state is TaskState.RUNNING


def test_a_cancel_of_a_run_whose_interruption_the_file_refuses_supersedes_that_record(
    tmp_path: Path,
) -> None:
    # Two records over one earlier record would leave the other computers two latest ones (D-265).
    with ModelsWorld.open(tmp_path) as world:
        run = _interrupted_behind_a_lock(world)

        world.service.cancel_inference_run(PRACTITIONER, run)

        _, interrupted, cancelled = run_records(world)
        assert cancelled.superseded_record == interrupted.identifier
        assert _states(world) == ["Running", "Interrupted", "Failed"]


def test_a_retry_in_the_report_of_a_run_cancelled_behind_a_lock_continues_nothing(
    tmp_path: Path,
) -> None:
    # The report still shows the run Interrupted and offers her the retry (D-570).
    with ModelsWorld.open(tmp_path) as world:
        (run,) = start_runs(world, [1])
        cut_and_open(world)
        with locked(world.own):
            world.service.cancel_inference_run(PRACTITIONER, run)
        assert state(world, run) == "Interrupted"

        world.service.retry_inference_run(PRACTITIONER, run)

        assert _states(world) == ["Running", "Interrupted", "Failed"]
        assert len(world.worker.submitted) == 1


def test_a_retry_in_the_list_follows_the_file_once_it_took_a_later_record_of_the_run(
    tmp_path: Path,
) -> None:
    # The run went on and then failed, so its refused Interrupted record no longer counts.
    with ModelsWorld.open(tmp_path) as world:
        run = _interrupted_behind_a_lock(world)
        press_retry(world, run)
        world.runs.start_owed()
        end(world, world.worker.submitted[-1], JobOutcome.FAILED)

        press_retry(world, run)
        world.runs.start_owed()

        assert _states(world) == ["Running", "Interrupted", "Running", "Failed"]
        assert task_of(world, run).failure == RUN_ENDED


def test_a_retry_in_the_list_leaves_a_run_that_another_computer_cancelled_since(
    tmp_path: Path,
) -> None:
    # The office's cancel reaches the module's file alone, so the refused Interrupted record must
    # not hide it, and a cancelled run writes no proposal (UC-33 V3, D-570).
    with ModelsWorld.open(tmp_path) as world:
        run = _interrupted_behind_a_lock(world)
        world.arrive()
        assert state(world, run) == "Interrupted"
        interruption = run_records(world)[-1]
        ended = {"state": "Failed", "stop_reason": StopReason.CANCELLED.value}
        cancel = world.record(
            "InferenceRun", {**interruption.body, **ended}, key=_OFFICE_KEY
        ).model_copy(update={"superseded_record": interruption.identifier})
        world.history.land(arrival(cancel, len(world.history.arrivals)))
        world.outbox.bus.catch_up()

        press_retry(world, run)
        world.runs.start_owed()

        assert (state(world, run), task_of(world, run).failure) == ("Failed", RUN_ENDED)
        assert _states(world) == ["Running", "Interrupted"]
        assert len(world.worker.submitted) == 1


def test_the_take_up_leaves_a_run_that_this_launch_ended_behind_a_lock(tmp_path: Path) -> None:
    # The take-up waits until this computer's person is known, and a run may end before it.
    with ModelsWorld.open(tmp_path) as world:
        world.signers.clear()
        (run,) = start_runs(world, [1])
        with locked(world.own):
            end(world, world.worker.submitted[0])
        world.signers[KEY] = COORDINATOR

        world.runs.start_owed()

        assert state(world, run) == "Running"
        assert _states(world) == ["Running", "Finished"]


def test_a_result_that_the_journal_refuses_still_counts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with ModelsWorld.open(tmp_path) as world:
        (run,) = start_runs(world, [1, 1])
        sheet = world.worker.submitted[0]
        lock = _Lock.on(monkeypatch, RunJournals, "append")
        with pytest.raises(sqlcipher.OperationalError):
            detect(world, sheet, 1)
        lock.held = False
        world.runs.receive(Detected(subject=sheet.subject, medium=sheet.media_paths[1], boxes=()))
        end(world, sheet)

        sent = run_records(world)[-1].body["sent_sequences"]
        assert run_records(world)[-1].body["covered_sequences"] == sent
        assert task_of(world, run).progress.units_done == 2


def test_each_end_is_recorded_while_another_runs_end_is_always_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with ModelsWorld.open(tmp_path) as world:
        appends = _Appends(world.outbox, monkeypatch)
        first, second = start_runs(world, [1], [1])
        appends.refuses = lambda record: record.body["id"] == str(first)

        end(world, world.worker.submitted[0])
        assert [state(world, run) for run in (first, second)] == ["Running", "Running"]
        assert [sheet.subject for sheet in world.worker.submitted] == [str(first), str(second)]
        end(world, world.worker.submitted[1])

        assert [state(world, run) for run in (first, second)] == ["Running", "Finished"]
        assert task_of(world, second).state is TaskState.FINISHED


def test_a_run_of_the_last_launch_that_no_save_takes_up_holds_no_other_run_back(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with ModelsWorld.open(tmp_path) as world:
        cut, waiting = start_runs(world, [1], [1])
        world.restart()
        appends = _Appends(world.outbox, monkeypatch)
        appends.refuses = lambda record: record.body["id"] == str(cut)
        world.import_card([1])

        world.runs.start_owed()

        (new,) = set(runs(world)) - {cut, waiting}
        assert [state(world, run) for run in (cut, waiting, new)] == [
            "Running",
            "Running",
            "Queued",
        ]
        appends.refuses = lambda _: False
        world.runs.start_owed()
        assert state(world, cut) == "Interrupted"


def test_a_retry_of_a_run_that_is_not_taken_up_yet_waits_for_the_take_up(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with ModelsWorld.open(tmp_path) as world:
        (cut,) = start_runs(world, [1])
        appends = _Appends(world.outbox, monkeypatch)
        appends.disk_is_full = True
        cut_and_open(world)
        press_retry(world, cut)
        world.runs.start_owed()
        assert (state(world, cut), task_of(world, cut).failure) == ("Running", None)

        appends.disk_is_full = False
        world.runs.start_owed()

        states = [record.body["state"] for record in run_records(world)]
        assert states == ["Running", "Interrupted", "Running"]
        assert task_of(world, cut).state is TaskState.RUNNING


def test_a_waiting_run_whose_cancel_a_full_disk_refuses_keeps_its_place(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with ModelsWorld.open(tmp_path) as world:
        appends = _Appends(world.outbox, monkeypatch)
        first, waiting = start_runs(world, [1], [1])
        appends.disk_is_full = True
        with pytest.raises(sqlcipher.OperationalError):
            world.service.cancel_inference_run(PRACTITIONER, waiting)
        assert (state(world, waiting), task_of(world, waiting).state) == (
            "Queued",
            TaskState.QUEUED,
        )

        appends.disk_is_full = False
        end(world, world.worker.submitted[0])

        assert [sheet.subject for sheet in world.worker.submitted] == [str(first), str(waiting)]
        assert state(world, waiting) == "Running"


def test_a_look_that_fails_still_sends_the_run_that_waits(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with ModelsWorld.open(tmp_path) as world:
        appends = _Appends(world.outbox, monkeypatch)
        _, second = start_runs(world, [1], [1])
        appends.disk_is_full = True
        with pytest.raises(sqlcipher.OperationalError):
            end(world, world.worker.submitted[0])
        appends.disk_is_full = False
        monkeypatch.setattr(ShellWork, "retried", _refuse)

        with pytest.raises(sqlcipher.OperationalError):
            world.runs.start_owed()

        assert state(world, second) == "Running"
        assert world.worker.submitted[-1].subject == str(second)


def _end_on_a_full_disk(world: ModelsWorld, monkeypatch: pytest.MonkeyPatch) -> InferenceRunId:
    """Let the one run end while the disk is full, then make room again."""
    appends = _Appends(world.outbox, monkeypatch)
    (run,) = start_runs(world, [1])
    appends.disk_is_full = True
    end(world, world.worker.submitted[0])
    appends.disk_is_full = False
    return run


def test_a_run_whose_end_waits_for_the_disk_holds_no_new_run_back(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with ModelsWorld.open(tmp_path) as world:
        _end_on_a_full_disk(world, monkeypatch)

        new = start_over(world, world.import_card([1]))

        assert state(world, new) == "Running"
        assert world.worker.submitted[-1].subject == str(new)


def test_the_cancel_of_a_run_whose_end_waits_for_the_disk_is_its_only_end(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with ModelsWorld.open(tmp_path) as world:
        run = _end_on_a_full_disk(world, monkeypatch)

        world.service.cancel_inference_run(PRACTITIONER, run)
        world.runs.start_owed()

        assert [record.body["state"] for record in run_records(world)] == ["Running", "Failed"]
        assert reason(world, run) == StopReason.CANCELLED.value
        assert task_of(world, run).state is TaskState.CANCELLED


@pytest.mark.parametrize("refusal", [FileNotFoundError(), PermissionError()], ids=repr)
def test_the_runs_end_with_their_reason_while_the_workers_program_cannot_start(
    tmp_path: Path, caplog: pytest.LogCaptureFixture, refusal: OSError
) -> None:
    # A virus scanner may take or lock the program while PACHA is open (UC-33 E3).
    with ModelsWorld.open(tmp_path) as world:
        caplog.set_level(logging.WARNING)
        first, *waiting = start_runs(world, [1], [1], [1])
        world.worker.refusal = refusal

        end(world, world.worker.submitted[0])

        assert state(world, first) == "Finished"
        assert {(state(world, run), reason(world, run)) for run in waiting} == {
            ("Failed", StopReason.CANNOT_CONTINUE.value)
        }
        assert {(task_of(world, run).state, task_of(world, run).failure) for run in waiting} == {
            (TaskState.FAILED, WORKER_NOT_STARTED)
        }
        assert f"The models worker did not start: {type(refusal).__name__}" in caplog.text


def test_a_run_starts_at_once_after_one_whose_worker_never_started(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        world.worker.refusal = FileNotFoundError()
        (failed,) = start_runs(world, [1])
        world.worker.refusal = None

        started = start_over(world, world.import_card([1]))

        assert (state(world, failed), state(world, started)) == ("Failed", "Running")
        assert [sheet.subject for sheet in world.worker.submitted] == [str(started)]


def test_a_start_without_the_worker_whose_end_is_refused_ends_at_a_later_look(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Her start stands, since its record is out, so it tells her of no error.
    with ModelsWorld.open(tmp_path) as world:
        appends = _Appends(world.outbox, monkeypatch)
        appends.refuses = lambda record: record.superseded_record is not None
        world.worker.refusal = FileNotFoundError()
        (run,) = start_runs(world, [1])
        assert state(world, run) == "Running"

        appends.refuses = lambda _: False
        world.runs.start_owed()

        assert (state(world, run), task_of(world, run).state) == ("Failed", TaskState.FAILED)


def test_a_retry_in_the_list_without_the_workers_program_ends_the_run_with_its_reason(
    tmp_path: Path,
) -> None:
    with ModelsWorld.open(tmp_path) as world:
        (run,) = start_runs(world, [1])
        cut_and_open(world)
        world.worker.refusal = FileNotFoundError()

        press_retry(world, run)
        world.runs.start_owed()

        assert (state(world, run), reason(world, run)) == (
            "Failed",
            StopReason.CANNOT_CONTINUE.value,
        )
        task = task_of(world, run)
        assert (task.state, task.failure) == (TaskState.FAILED, WORKER_NOT_STARTED)
