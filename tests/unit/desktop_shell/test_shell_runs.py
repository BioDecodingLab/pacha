"""The shell lists the heavy runs of Models and datasets from their records, in its queue.

Each record of a run made on this computer lists or changes one task, at once while it waits and
again when it arrives, and a record that does not count leaves the task as the other records say
(D-1059, D-370; QA-9; UC-50, UC-29, UC-32 and UC-33 as each test cites).
"""

import uuid
from pathlib import Path

from pacha.desktop_shell import store
from pacha.desktop_shell.domain import CANCELLED_RUN_REASON, BackgroundTask, HardwareQueue
from pacha.desktop_shell.runs import PACK_DOWNLOAD, RunParts, task_of_run
from pacha.shared_kernel.enumerations import TaskAction, TaskKind, TaskState
from pacha.shared_kernel.records import Verdict
from pacha.shared_kernel.work import HardwareUse
from tests.support.derived_state import rows_digest
from tests.support.heavy_runs import (
    ELSEWHERE,
    PRACTITIONER,
    PRACTITIONER_TWO,
    RUN,
    RUN_TWO,
    RunShell,
    run_record,
    run_shell,
    withdrawal,
)

_TASK = task_of_run(RUN)

# A third run, for a test that lists three runs at once.
_RUN_THREE = uuid.UUID("0f0f0f0f-0f0f-40f0-80f0-0f0f0f0f0f0f")


def _shown(runs: RunShell, run: uuid.UUID = RUN) -> BackgroundTask | None:
    return store.find_task(runs.shell.own.connection, task_of_run(run))


def _listed(runs: RunShell, run: uuid.UUID = RUN) -> BackgroundTask:
    shown = _shown(runs, run)
    assert shown is not None, f"the list holds no task of run {run}"
    return shown


def test_a_training_run_shows_at_once_while_its_record_waits(tmp_path: Path) -> None:
    with run_shell(tmp_path, installed=True) as runs:
        runs.make(run_record("TrainingRun", "Running", 1, units_total=40))

        shown = _shown(runs)
        assert shown is not None
        assert (shown.kind, shown.state, shown.hardware) == (
            TaskKind.TRAINING,
            TaskState.RUNNING,
            HardwareUse.LONG_RUN,
        )
        assert (shown.person, shown.progress.units_total) == (PRACTITIONER, 40)


def test_a_record_that_waits_then_arrives_leaves_what_its_arrival_alone_leaves(
    tmp_path: Path,
) -> None:
    record = run_record("TrainingRun", "Running", 1, units_total=40)
    with run_shell(tmp_path / "both", installed=True) as both:
        both.make(record)
        both.land(record, 5)
        twice = rows_digest(both.shell.own.connection)
    with run_shell(tmp_path / "arrival", installed=True) as alone:
        alone.land(record, 5)
        once = rows_digest(alone.shell.own.connection)

    assert twice == once


def test_a_record_handed_twice_changes_nothing(tmp_path: Path) -> None:
    record = run_record("Evaluation", "Queued", 1)
    with run_shell(tmp_path, installed=True) as runs:
        runs.land(record, 5)
        before = rows_digest(runs.shell.own.connection)

        runs.bus.hand_on_waiting([record])
        runs.land(record, 5)

        assert rows_digest(runs.shell.own.connection) == before


def test_a_waiting_record_that_does_not_count_on_arrival_leaves_no_task(tmp_path: Path) -> None:
    record = run_record("TrainingRun", "Running", 1)
    with run_shell(tmp_path, installed=True) as runs:
        runs.make(record)
        runs.land(record, 5, Verdict.NOT_COUNTED)

        assert _shown(runs) is None
        assert runs.rows("run_record") == []
        assert runs.rows("progress_record") == []


def test_a_run_whose_waiting_record_is_taken_back_leaves_the_list(tmp_path: Path) -> None:
    record = run_record("TrainingRun", "Running", 1)
    with run_shell(tmp_path, installed=True) as runs:
        runs.make(record)

        runs.take_back(record)

        # No file holds the record, so nothing runs that the list could follow (UC-01 E6, D-370).
        assert _shown(runs) is None
        assert runs.rows("run_record") == []
        assert runs.rows("progress_record") == []


def test_a_run_whose_removal_is_taken_back_returns_to_the_list(tmp_path: Path) -> None:
    removal = withdrawal(2)
    with run_shell(tmp_path, installed=True) as runs:
        runs.land(run_record("TrainingRun", "Queued", 1), 1)
        runs.make(removal)
        while_it_waited = _shown(runs)

        runs.take_back(removal)

        assert while_it_waited is None
        assert _listed(runs).state is TaskState.QUEUED


def test_a_run_of_another_computer_lists_nothing_here(tmp_path: Path) -> None:
    with run_shell(tmp_path) as runs:
        runs.land(run_record("TrainingRun", "Running", 1, key=ELSEWHERE), 5)

        assert _shown(runs) is None
        assert runs.rows("background_task") == []


def test_a_shell_that_remembers_no_keys_takes_no_run_as_made_here() -> None:
    assert not RunParts().made_here(run_record("TrainingRun", "Running", 1))


def test_each_record_of_a_run_changes_the_one_task_and_keeps_who_started_it(
    tmp_path: Path,
) -> None:
    with run_shell(tmp_path, installed=True) as runs:
        runs.land(run_record("TrainingRun", "Running", 1), 5)
        runs.land(
            run_record(
                "TrainingRun", "Interrupted", 9, author=PRACTITIONER_TWO, stop_reason="driver"
            ),
            12,
        )

        shown = _shown(runs)
        assert shown is not None
        assert (shown.state, shown.failure, shown.person) == (
            TaskState.INTERRUPTED,
            "driver",
            PRACTITIONER,
        )
        assert {TaskAction.RETRY, TaskAction.DISMISS} <= shown.offered()


def test_a_retried_run_queues_behind_the_runs_that_wait(tmp_path: Path) -> None:
    with run_shell(tmp_path, installed=True) as runs:
        runs.land(run_record("TrainingRun", "Running", 1), 2)
        runs.land(run_record("Evaluation", "Running", 3, run=RUN_TWO), 4)
        runs.land(run_record("TrainingRun", "Interrupted", 5), 6)
        runs.land(run_record("TrainingRun", "Queued", 8), 9)
        runs.shell.later(2)
        third = runs.shell.start(TaskKind.INFERENCE, hardware=HardwareUse.LONG_RUN)

        queue = HardwareQueue(store.all_tasks(runs.shell.own.connection))

        assert [task.task for task in queue.order()] == [third.task, _TASK]
        assert queue.is_held()


def test_a_cancelled_training_run_shows_failed_with_its_reason_and_keeps_its_checkpoint(
    tmp_path: Path,
) -> None:
    with run_shell(tmp_path, installed=True) as runs:
        runs.land(run_record("TrainingRun", "Running", 1), 2)
        runs.land(run_record("TrainingRun", "Failed", 3, stop_reason=CANCELLED_RUN_REASON), 4)

        shown = _shown(runs)
        assert shown is not None
        assert shown.is_cancelled_run()
        assert shown.offered() == frozenset()


def test_a_cancelled_evaluation_or_inference_run_shows_cancelled(tmp_path: Path) -> None:
    with run_shell(tmp_path) as runs:
        for minute, (kind, run) in enumerate((("Evaluation", RUN), ("InferenceRun", RUN_TWO))):
            runs.land(run_record(kind, "Running", minute, run=run), 10 + minute)
            runs.land(
                run_record(kind, "Failed", 20 + minute, run=run, stop_reason=CANCELLED_RUN_REASON),
                30 + minute,
            )

        assert [_listed(runs, run).state for run in (RUN, RUN_TWO)] == [
            TaskState.CANCELLED,
            TaskState.CANCELLED,
        ]


def test_a_run_on_an_hpc_or_a_quick_request_takes_no_place_among_the_long_runs(
    tmp_path: Path,
) -> None:
    with run_shell(tmp_path) as runs:
        runs.land(run_record("Evaluation", "Out on an HPC", 1), 2)
        runs.land(run_record("InferenceRun", "Running", 3, run=RUN_TWO, quick=True), 4)
        runs.land(run_record("TrainingRun", "Running", 5, run=_RUN_THREE, on_hpc=True), 6)

        assert [_listed(runs, run).hardware for run in (RUN, RUN_TWO, _RUN_THREE)] == [
            HardwareUse.NONE,
            HardwareUse.QUICK_REQUEST,
            HardwareUse.NONE,
        ]


def test_a_withdrawn_run_leaves_the_queue_and_a_refused_withdrawal_gives_it_back(
    tmp_path: Path,
) -> None:
    removal = withdrawal(3)
    with run_shell(tmp_path, installed=True) as runs:
        runs.land(run_record("TrainingRun", "Queued", 1), 2)
        runs.make(removal)
        gone = _shown(runs)

        runs.land(removal, 4, Verdict.NOT_COUNTED)

        assert gone is None
        shown = _shown(runs)
        assert shown is not None
        assert shown.state is TaskState.QUEUED


def test_a_configured_run_or_a_body_without_its_keys_lists_nothing(tmp_path: Path) -> None:
    broken = run_record("TrainingRun", "Running", 2, units_total="forty")
    with run_shell(tmp_path) as runs:
        runs.land(run_record("TrainingRun", "Configured", 1), 2)
        runs.land(broken, 3)
        runs.land(run_record("TrainingRun", "Dreaming", 4), 5)

        assert runs.rows("background_task") == []


def test_the_epochs_and_the_report_time_of_models_survive_a_replay_after_a_late_record(
    tmp_path: Path,
) -> None:
    run = run_record("TrainingRun", "Running", 1, units_total=40)
    with run_shell(tmp_path, installed=True) as runs:
        runs.land(run, 10)
        progress = runs.shell.work.resume(_TASK)
        runs.shell.later(5)
        progress.advance(12)
        reported = _listed(runs).reported_at

        runs.land(run_record("InferenceRun", "Finished", 0, run=RUN_TWO, key=ELSEWHERE), 3)

        shown = _listed(runs)
        assert reported > run.time
        assert (shown.state, shown.progress.units_done) == (TaskState.RUNNING, 12)
        assert shown.reported_at == reported
        assert shown.progress.time_left is not None


def test_a_person_s_dismissal_still_shows_until_a_later_record_ends_the_run(
    tmp_path: Path,
) -> None:
    with run_shell(tmp_path, installed=True) as runs:
        member = runs.shell.member
        runs.land(run_record("TrainingRun", "Interrupted", 1, author=member), 2)
        runs.shell.later(3)
        runs.shell.service.dismiss_task(member, _TASK)
        dismissed = _listed(runs).state

        runs.land(
            run_record(
                "TrainingRun", "Failed", 10, author=member, stop_reason=CANCELLED_RUN_REASON
            ),
            11,
        )

        assert dismissed is TaskState.CANCELLED
        assert _listed(runs).is_cancelled_run()


def test_a_run_that_needs_the_pack_lists_its_download_once(tmp_path: Path) -> None:
    with run_shell(tmp_path) as runs:
        runs.make(run_record("TrainingRun", "Queued", 1))
        runs.land(run_record("Evaluation", "Queued", 2, run=RUN_TWO, trains=True), 3)

        download = store.find_task(runs.shell.own.connection, PACK_DOWNLOAD)
        assert download is not None
        assert (download.kind, download.state, download.person) == (
            TaskKind.DOWNLOAD,
            TaskState.RUNNING,
            PRACTITIONER,
        )
        assert len(runs.rows("background_task")) == 3


def test_no_download_lists_when_the_pack_is_installed_or_the_run_needs_none(
    tmp_path: Path,
) -> None:
    with run_shell(tmp_path / "installed", installed=True) as installed:
        installed.land(run_record("TrainingRun", "Running", 1), 2)
        assert store.find_task(installed.shell.own.connection, PACK_DOWNLOAD) is None
    with run_shell(tmp_path / "none") as runs:
        runs.land(run_record("InferenceRun", "Running", 1), 2)
        runs.land(run_record("Evaluation", "Running", 3, run=RUN_TWO), 4)
        runs.land(run_record("TrainingRun", "Running", 5, run=RUN_TWO, on_hpc=True), 6)
        runs.land(run_record("TrainingRun", "Finished", 7, key=ELSEWHERE), 8)
        runs.land(run_record("Evaluation", "Out on an HPC", 9, run=_RUN_THREE, trains=True), 10)
        assert _listed(runs, _RUN_THREE).hardware is HardwareUse.NONE
        assert store.find_task(runs.shell.own.connection, PACK_DOWNLOAD) is None


def test_a_running_download_serves_a_later_run_and_keeps_its_progress(tmp_path: Path) -> None:
    with run_shell(tmp_path) as runs:
        runs.land(run_record("TrainingRun", "Queued", 1), 2)
        runs.shell.work.resume(PACK_DOWNLOAD).advance(2)
        before = store.find_task(runs.shell.own.connection, PACK_DOWNLOAD)

        runs.land(
            run_record(
                "Evaluation", "Queued", 30, run=RUN_TWO, author=PRACTITIONER_TWO, trains=True
            ),
            31,
        )

        after = store.find_task(runs.shell.own.connection, PACK_DOWNLOAD)
        assert before is not None
        assert after is not None
        assert (after.state, after.progress.units_done) == (TaskState.RUNNING, 2)
        assert (after.started_at, after.person) == (before.started_at, PRACTITIONER)
