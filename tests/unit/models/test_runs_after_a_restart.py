"""Unit tests of the runs that the last launch left, and of a retry in the list of work.

The line of runs lives in memory, so the first look of each launch reads the module's file for
the runs of this computer that nothing finished (UC-33 E10, D-1022). The list of background work
tells no module of a retry, so the look after the person's call finds it (UC-50 V2). Each test
cuts the power with ``ModelsWorld.restart``, which keeps the files and loses the memory.
"""

import dataclasses
import json
import uuid
from collections.abc import Callable
from pathlib import Path

import pytest

from pacha.local_api.no_trusted_time import NoTrustedTime
from pacha.models.classification import CardClassifications
from pacha.models.run_bodies import InferenceRunBody
from pacha.models.run_tasks import FILES_UNUSABLE, RUN_ENDED, RUN_NOT_FOUND, RUN_NOT_RECORDED
from pacha.models.worker_messages import JobKind, JobOutcome, MediumUnread
from pacha.shared_kernel.enumerations import InferenceRunState, StopReason, TaskState
from pacha.shared_kernel.identifiers import ComputerKeyId, InferenceRunId
from pacha.synchronisation.ports import TimeSourceError
from tests.support.classification import card_records
from tests.support.inference import request_over, runs
from tests.support.models import COORDINATOR, KEY, PRACTITIONER, ModelsWorld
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
    start_runs,
    state,
    task_of,
)

_OTHER_KEY = ComputerKeyId("c" * 64)


def _lose_the_files(world: ModelsWorld) -> None:
    world.line_files.absent.add(current_model(world))


def _damage_the_files(world: ModelsWorld) -> None:
    world.line_files.damaged.add(current_model(world))


def _remove_the_detector(world: ModelsWorld) -> None:
    """Drop the detector's row, as the deletion of a model does on every computer."""
    detector = current_model(world)
    with world.own.transaction() as connection:
        connection.execute("DELETE FROM model WHERE id = ?", (str(detector),))


_THE_DETECTOR_CANNOT_RUN = pytest.mark.parametrize(
    "break_the_detector",
    [_lose_the_files, _damage_the_files, _remove_the_detector],
    ids=["missing", "damaged", "removed"],
)


def _retry_in_the_list(world: ModelsWorld, run: InferenceRunId) -> None:
    """Press «Reintentar» on the run's task, then look for owed work, as after each call."""
    press_retry(world, run)
    world.runs.start_owed()


def test_the_first_look_interrupts_the_working_run_and_starts_the_one_that_waited_longest(
    tmp_path: Path,
) -> None:
    with ModelsWorld.open(tmp_path) as world:
        working, *waiting = start_runs(world, [1, 1], [1], [1], [1])
        detect(world, world.worker.submitted[0], 1)

        cut_and_open(world)

        assert [state(world, run) for run in (working, *waiting)] == [
            "Interrupted",
            "Running",
            "Queued",
            "Queued",
        ]
        assert reason(world, working) == StopReason.CRASH_OR_SHUTDOWN.value
        assert [task_of(world, run).state for run in (working, *waiting)] == [
            TaskState.INTERRUPTED,
            TaskState.RUNNING,
            TaskState.QUEUED,
            TaskState.QUEUED,
        ]
        assert len(world.tasks()) == 4
        assert journal_of(world, working).exists()
        for _ in waiting:
            end(world, world.worker.submitted[-1])
        order = [sheet.subject for sheet in world.worker.submitted]
        assert order == [str(run) for run in (working, *waiting)]


def test_the_person_of_this_computers_key_signs_the_interruption_once(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        (run,) = start_runs(world, [1])
        world.restart()
        before = len(run_records(world))

        world.runs.start_owed()
        world.runs.start_owed()
        world.restart()
        world.runs.start_owed()

        (interruption,) = run_records(world)[before:]
        assert (interruption.author, interruption.key) == (COORDINATOR, KEY)
        assert interruption.superseded_record == run_records(world)[before - 1].identifier
        assert state(world, run) == "Interrupted"


def test_a_run_of_another_computer_goes_on_there(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        (run,) = start_runs(world, [1])
        world.restart()
        body = InferenceRunBody.model_validate_json(run_lines(world)[-1])
        elsewhere = body.model_copy(update={"id": InferenceRunId(PRACTITIONER)})
        world.outbox.append(
            world.record("InferenceRun", json.loads(elsewhere.model_dump_json()), key=_OTHER_KEY)
        )

        world.runs.start_owed()

        assert (state(world, run), state(world, elsewhere.id)) == ("Interrupted", "Running")


@pytest.mark.parametrize("late", [False, True], ids=["in-order", "first-record-late"])
def test_a_run_belongs_to_the_computer_of_its_first_record(tmp_path: Path, *, late: bool) -> None:
    # A person may cancel a run from another computer, whose key then signs a later record.
    with ModelsWorld.open(tmp_path) as world:
        start_runs(world, [1])
        run = str(uuid.uuid4())
        body = {**run_records(world)[-1].body, "id": run}
        first = world.record("InferenceRun", body)
        later = world.record("InferenceRun", body, key=_OTHER_KEY).model_copy(
            update={"superseded_record": first.identifier}
        )

        for record in (later, first) if late else (first, later):
            world.outbox.append(record)

        assert world.rows("SELECT first_key FROM inference_run WHERE id = ?", run) == [(KEY,)]


def test_the_runs_wait_for_a_later_look_until_this_computers_person_is_known(
    tmp_path: Path,
) -> None:
    # The record that registers a computer may arrive after PACHA opened (D-580).
    with ModelsWorld.open(tmp_path) as world:
        (left,) = start_runs(world, [1])
        world.restart()
        world.signers.clear()

        world.runs.start_owed()
        assert state(world, left) == "Running"
        world.service.start_inference_run(PRACTITIONER, request_over(world.import_card([1])))
        started = InferenceRunBody.model_validate_json(run_lines(world)[-1]).id
        world.signers[KEY] = COORDINATOR
        world.runs.start_owed()

        assert (state(world, left), state(world, started)) == ("Interrupted", "Running")


def test_a_waiting_run_cancelled_before_the_cut_ends_without_a_sheet(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        _, waiting = start_runs(world, [1], [1])
        world.shell.service.cancel_task(PRACTITIONER, task_of(world, waiting).task)

        cut_and_open(world)

        assert (state(world, waiting), reason(world, waiting)) == (
            "Failed",
            StopReason.CANCELLED.value,
        )
        assert task_of(world, waiting).state is TaskState.CANCELLED
        assert len(world.worker.submitted) == 1


@_THE_DETECTOR_CANNOT_RUN
def test_a_waiting_run_whose_detector_cannot_run_ends_with_its_reason(
    tmp_path: Path, break_the_detector: Callable[[ModelsWorld], None]
) -> None:
    with ModelsWorld.open(tmp_path) as world:
        _, waiting = start_runs(world, [1], [1])
        break_the_detector(world)

        cut_and_open(world)

        assert (state(world, waiting), reason(world, waiting)) == (
            "Failed",
            StopReason.CANNOT_CONTINUE.value,
        )
        task = task_of(world, waiting)
        assert (task.state, task.failure) == (TaskState.FAILED, FILES_UNUSABLE)


def test_the_runs_of_the_last_launch_go_before_a_card_imported_since(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        cut, waiting = start_runs(world, [1], [1])
        world.restart()
        world.outbox.append(*card_records(world, [1]).records)

        world.runs.start_owed()

        (new,) = set(runs(world)) - {cut, waiting}
        assert (state(world, waiting), state(world, new)) == ("Running", "Queued")


def test_the_run_of_a_card_imported_since_the_cut_shows_running_beside_the_cut_one(
    tmp_path: Path,
) -> None:
    # The list still shows the cut run Running, since the window asks for the recovery later.
    with ModelsWorld.open(tmp_path) as world:
        (cut,) = start_runs(world, [1])
        world.restart()
        world.import_card([1])

        world.runs.start_owed()

        (new,) = set(runs(world)) - {cut}
        assert task_of(world, cut).state is TaskState.RUNNING
        assert (state(world, new), task_of(world, new).state) == ("Running", TaskState.RUNNING)


def test_a_retry_in_the_list_continues_the_run_from_its_journal(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        (run,) = start_runs(world, [1, 1, 1])
        first = world.worker.submitted[0]
        detect(world, first, 2)
        cut_and_open(world)
        listed = task_of(world, run)

        _retry_in_the_list(world, run)

        resumed = world.worker.submitted[-1]
        assert (resumed.kind, resumed.media_paths) == (JobKind.RESUME, first.media_paths[2:])
        assert state(world, run) == "Running"
        assert run_records(world)[-1].author == COORDINATOR
        (task,) = world.tasks()
        assert (task.task, task.state) == (listed.task, TaskState.RUNNING)
        assert (task.progress.units_done, task.progress.units_total) == (2, 3)


def test_a_retry_in_the_list_waits_queued_behind_the_run_at_work(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        interrupted, waited, last = start_runs(world, [1], [1], [1])
        cut_and_open(world)
        world.shell.later()

        _retry_in_the_list(world, interrupted)

        line = (waited, last, interrupted)
        assert [state(world, run) for run in line] == ["Running", "Queued", "Queued"]
        assert [task_of(world, run).state for run in line] == [
            TaskState.RUNNING,
            TaskState.QUEUED,
            TaskState.QUEUED,
        ]
        assert InferenceRunBody.model_validate_json(run_lines(world)[-1]).started_at is None
        started = {task.task: task.started_at for task in world.tasks()}
        assert started[task_of(world, last).task] < started[task_of(world, interrupted).task]


def test_a_retry_in_the_list_of_a_run_that_failed_says_that_it_ended(tmp_path: Path) -> None:
    # A job that fails after its start cannot continue, so a person starts a new run (UC-33 E3).
    with ModelsWorld.open(tmp_path) as world:
        (run,) = start_runs(world, [1])
        end(world, world.worker.submitted[0], JobOutcome.FAILED)
        records = len(run_records(world))

        _retry_in_the_list(world, run)

        task = task_of(world, run)
        assert (task.state, task.failure) == (TaskState.FAILED, RUN_ENDED)
        assert len(run_records(world)) == records
        assert len(world.worker.submitted) == 1


@_THE_DETECTOR_CANNOT_RUN
def test_a_retry_in_the_list_of_a_run_whose_detector_cannot_run_leaves_it_interrupted(
    tmp_path: Path, break_the_detector: Callable[[ModelsWorld], None]
) -> None:
    with ModelsWorld.open(tmp_path) as world:
        (run,) = start_runs(world, [1])
        cut_and_open(world)
        break_the_detector(world)

        _retry_in_the_list(world, run)

        task = task_of(world, run)
        assert (task.state, task.failure) == (TaskState.FAILED, FILES_UNUSABLE)
        assert state(world, run) == "Interrupted"


def test_a_second_retry_in_the_list_continues_the_run_once_the_files_are_back(
    tmp_path: Path,
) -> None:
    with ModelsWorld.open(tmp_path) as world:
        (run,) = start_runs(world, [1])
        cut_and_open(world)
        _lose_the_files(world)
        _retry_in_the_list(world, run)
        world.line_files.absent.clear()

        _retry_in_the_list(world, run)

        assert state(world, run) == "Running"
        assert task_of(world, run).state is TaskState.RUNNING


def test_a_retried_task_whose_run_an_update_lost_sends_the_person_to_the_report(
    tmp_path: Path,
) -> None:
    # An update that replaces the module's file loses run_task, which no record carries, while
    # the replayed records bring the run back (S2 of D-1061).
    with ModelsWorld.open(tmp_path) as world:
        (run,) = start_runs(world, [1])
        cut_and_open(world)
        (task,) = world.tasks()
        with world.own.transaction() as connection:
            connection.execute("DELETE FROM run_task")

        world.shell.service.retry_task(PRACTITIONER, task.task)
        world.runs.start_owed()

        (task,) = world.tasks()
        assert (task.state, task.failure) == (TaskState.FAILED, RUN_NOT_FOUND)
        assert state(world, run) == "Interrupted"


def test_a_retried_task_whose_run_has_no_record_fails_and_keeps_no_card_from_its_run(
    tmp_path: Path,
) -> None:
    # The module's own subscriber may not have taken the run's records before the retry.
    with ModelsWorld.open(tmp_path) as world:
        (run,) = start_runs(world, [1])
        cut_and_open(world)
        with world.own.transaction() as connection:
            connection.execute("DELETE FROM inference_run")
        card = world.import_card([1])

        _retry_in_the_list(world, run)

        task = task_of(world, run)
        assert (task.state, task.failure) == (TaskState.FAILED, RUN_NOT_RECORDED)
        assert InferenceRunBody.model_validate_json(run_lines(world)[-1]).cards == (card.card,)


def test_a_retry_that_the_first_look_finds_waits_behind_the_runs_of_the_last_launch(
    tmp_path: Path,
) -> None:
    # The power fails again between the person's retry and the look that would answer it.
    with ModelsWorld.open(tmp_path) as world:
        retried, cut, waiting = start_runs(world, [1], [1], [1])
        cut_and_open(world)
        press_retry(world, retried)
        world.restart()

        world.runs.start_owed()

        assert [state(world, run) for run in (cut, waiting, retried)] == [
            "Interrupted",
            "Running",
            "Queued",
        ]


def test_a_retry_waits_for_the_person_of_this_computer(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        (run,) = start_runs(world, [1])
        cut_and_open(world)
        world.signers.clear()

        _retry_in_the_list(world, run)
        assert state(world, run) == "Interrupted"
        world.signers[KEY] = COORDINATOR
        world.runs.start_owed()

        assert state(world, run) == "Running"


def test_a_time_that_nobody_states_lists_no_task(tmp_path: Path) -> None:
    # No run would end the task of a start whose record the clock refused to date (D-371).
    with ModelsWorld.open(tmp_path) as world:
        (run,) = start_runs(world, [1])
        cut_and_open(world)
        before = [(task.task, task.state) for task in world.tasks()]
        world.outbox.append(*card_records(world, [1]).records)
        line = CardClassifications(
            world.own, dataclasses.replace(world.line_ports, clock=NoTrustedTime())
        )

        with pytest.raises(TimeSourceError):
            line.retry(run, PRACTITIONER)
        with pytest.raises(TimeSourceError):
            line.start_owed()

        assert [(task.task, task.state) for task in world.tasks()] == before


def test_a_retry_in_the_report_after_a_dismissal_lists_a_new_task(tmp_path: Path) -> None:
    # A dismissal in the list discards the task whole (UC-50 V4.2), and the run stays Interrupted.
    with ModelsWorld.open(tmp_path) as world:
        (run,) = start_runs(world, [1])
        cut_and_open(world)
        dismissed = task_of(world, run).task
        world.shell.service.dismiss_task(PRACTITIONER, dismissed)

        world.service.retry_inference_run(PRACTITIONER, run)

        task = task_of(world, run)
        assert task.task != dismissed
        assert (task.state, state(world, run)) == (TaskState.RUNNING, "Running")


def _replace_the_shells_file(world: ModelsWorld) -> None:
    """Lose the listed tasks, as an update that changes the shell's tables does (S2 of D-1061)."""
    with world.shell.own.transaction() as connection:
        for table in ("task_change", "progress_record", "background_task"):
            connection.execute(f"DELETE FROM {table}")  # noqa: S608  # The names stand above.


def test_a_retry_lists_a_new_task_once_an_update_lost_the_first(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        (run,) = start_runs(world, [1, 1, 1])
        detect(world, world.worker.submitted[0], 2)
        cut_and_open(world)
        _replace_the_shells_file(world)

        world.service.retry_inference_run(PRACTITIONER, run)

        task = task_of(world, run)
        assert task.state is TaskState.RUNNING
        # The journal gives back the two media that the worker finished before the cut.
        assert (task.progress.units_done, task.progress.units_total) == (2, 3)


def test_a_waiting_run_is_listed_queued_after_an_update_lost_its_task(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        _, working, waiting = start_runs(world, [1], [1], [1])
        _replace_the_shells_file(world)

        cut_and_open(world)

        assert {task.task: task.state for task in world.tasks()} == {
            task_of(world, working).task: TaskState.RUNNING,
            task_of(world, waiting).task: TaskState.QUEUED,
        }


def test_the_cancel_of_an_interrupted_run_ends_its_task_and_deletes_its_journal(
    tmp_path: Path,
) -> None:
    with ModelsWorld.open(tmp_path) as world:
        (run,) = start_runs(world, [1, 1])
        detect(world, world.worker.submitted[0], 1)
        cut_and_open(world)

        world.service.cancel_inference_run(PRACTITIONER, run)

        assert (state(world, run), reason(world, run)) == ("Failed", StopReason.CANCELLED.value)
        assert task_of(world, run).state is TaskState.CANCELLED
        assert not journal_of(world, run).exists()


def test_a_retried_run_cancelled_in_the_list_while_it_waits_deletes_its_journal(
    tmp_path: Path,
) -> None:
    with ModelsWorld.open(tmp_path) as world:
        cut, working = start_runs(world, [1, 1], [1])
        detect(world, world.worker.submitted[0], 1)
        cut_and_open(world)
        _retry_in_the_list(world, cut)
        world.shell.service.cancel_task(PRACTITIONER, task_of(world, cut).task)

        end(world, world.worker.submitted[-1])

        assert [state(world, run) for run in (cut, working)] == ["Failed", "Finished"]
        assert not journal_of(world, cut).exists()


def test_a_retried_run_keeps_its_count_of_unread_media(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        (run,) = start_runs(world, [1, 1])
        sheet = world.worker.submitted[0]
        world.runs.receive(
            MediumUnread(
                subject=sheet.subject, medium=sheet.media_paths[0], reason="the file is damaged"
            )
        )
        world.runs.deliver()
        cut_and_open(world)

        world.service.retry_inference_run(PRACTITIONER, run)
        cut_and_open(world)

        bodies = [InferenceRunBody.model_validate_json(line) for line in run_lines(world)]
        assert [(body.state.value, body.media_not_read) for body in bodies] == [
            ("Running", 0),
            ("Interrupted", 0),
            ("Running", 1),
            ("Interrupted", 1),
        ]


def test_each_record_of_a_run_supersedes_the_one_before_it(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        retried, waited = start_runs(world, [1], [1])
        cut_and_open(world)
        world.service.retry_inference_run(PRACTITIONER, retried)
        end(world, world.worker.submitted[-1])
        end(world, world.worker.submitted[-1])

        for run, states in (
            (retried, ["Running", "Interrupted", "Queued", "Running", "Finished"]),
            (waited, ["Queued", "Running", "Finished"]),
        ):
            records = [record for record in run_records(world) if record.body["id"] == str(run)]
            assert [record.body["state"] for record in records] == states
            assert [record.superseded_record for record in records] == [
                None,
                *(record.identifier for record in records[:-1]),
            ]


def test_an_interrupted_run_is_cancelled_after_an_update_lost_its_task(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    with ModelsWorld.open(tmp_path) as world:
        (run,) = start_runs(world, [1])
        cut_and_open(world)
        _replace_the_shells_file(world)

        world.service.cancel_inference_run(PRACTITIONER, run)

        assert (state(world, run), reason(world, run)) == ("Failed", StopReason.CANCELLED.value)
        assert not world.tasks()
        # The list refused nothing, so no later look tries the end of the lost task again.
        assert not caplog.records


def test_a_retry_over_fewer_media_never_takes_back_the_units_done(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        (run,) = start_runs(world, [1, 1, 1])
        first = world.worker.submitted[0]
        detect(world, first, 2)
        cut_and_open(world)
        for path in first.media_paths[:2]:
            path.unlink()

        world.service.retry_inference_run(PRACTITIONER, run)

        progress = task_of(world, run).progress
        assert (progress.units_done, progress.units_total) == (2, 2)
        detect(world, world.worker.submitted[-1], 1)
        end(world, world.worker.submitted[-1])
        assert task_of(world, run).state is TaskState.FINISHED
        assert state(world, run) == InferenceRunState.FINISHED.value
