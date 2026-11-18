"""The rules that shape what the list of background work shows, one test for each rule.

The queries read the shell's own file and change nothing (UC-50). Each test starts its tasks the way
the modules do, through the kernel's way to start a task, and reads them as the window does.
"""

import datetime as dt
import tempfile
import uuid
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.desktop_shell.domain import (
    CANCELLED_RUN_REASON,
    LISTED_FOR,
    NOT_CANCELLABLE,
    OutsideFacts,
)
from pacha.shared_kernel.dtos import BackgroundTask
from pacha.shared_kernel.enumerations import RestartReason, TaskAction, TaskKind, TaskState
from pacha.shared_kernel.identifiers import PersonId, TaskId
from pacha.shared_kernel.work import HardwareUse
from tests.support.desktop_shell import ShellSetup, shell_in

_OTHER = PersonId(uuid.UUID("3c8e0a52-61f4-4d9b-8a27-c4b1e9f0d736"))
_REASON = RestartReason.ANONYMISATION


def _listed(shell: ShellSetup) -> dict[TaskId, BackgroundTask]:
    return {task.task: task for task in shell.service.list_background_tasks(shell.member)}


def test_a_person_sees_her_own_tasks_in_the_order_they_started(tmp_path: Path) -> None:
    with shell_in(tmp_path) as shell:
        first = shell.start(TaskKind.IMPORT).task
        second = shell.start(TaskKind.UPLOAD).task
        third = shell.start(TaskKind.INFERENCE).task

        shown = shell.service.list_background_tasks(shell.member)

        assert [task.task for task in shown] == [first, second, third]


def test_a_person_sees_no_task_that_another_person_started(tmp_path: Path) -> None:
    with shell_in(tmp_path) as shell:
        mine = shell.start(TaskKind.IMPORT).task
        shell.start(TaskKind.IMPORT, person=_OTHER)

        shown = shell.service.list_background_tasks(shell.member)

        assert [task.task for task in shown] == [mine]


def test_a_task_that_waits_behind_another_persons_shows_only_that_it_waits(
    tmp_path: Path,
) -> None:
    with shell_in(tmp_path) as shell:
        shell.start(TaskKind.INFERENCE, hardware=HardwareUse.LONG_RUN, person=_OTHER)
        waiting = shell.start(TaskKind.INFERENCE, hardware=HardwareUse.LONG_RUN).task
        shell.readings.facts[waiting] = OutsideFacts("Invented group", 2.0, 40)

        shown = shell.service.get_background_task(shell.member, waiting)

        assert shown.state is TaskState.QUEUED
        assert shown.waits_for_other_person
        assert (shown.organisation, shown.units_done, shown.units_total) == (None, None, None)
        assert (shown.time_left, shown.speed, shown.days_left_at_limit) == (None, None, None)
        assert shown.offered == {TaskAction.CANCEL}


def test_a_task_that_waits_behind_her_own_shows_its_own_data(tmp_path: Path) -> None:
    with shell_in(tmp_path) as shell:
        shell.start(TaskKind.TRAINING, hardware=HardwareUse.LONG_RUN)
        waiting = shell.start(TaskKind.EVALUATION, hardware=HardwareUse.LONG_RUN).task
        shell.readings.facts[waiting] = OutsideFacts("Invented organisation", None, None)

        shown = shell.service.get_background_task(shell.member, waiting)

        assert shown.state is TaskState.QUEUED
        assert not shown.waits_for_other_person
        assert shown.organisation == "Invented organisation"


def test_a_queued_task_waits_for_another_person_when_one_queued_before_it_is_not_hers(
    tmp_path: Path,
) -> None:
    with shell_in(tmp_path) as shell:
        shell.start(TaskKind.TRAINING, hardware=HardwareUse.LONG_RUN)
        shell.start(TaskKind.EVALUATION, hardware=HardwareUse.LONG_RUN, person=_OTHER)
        behind_both = shell.start(TaskKind.INFERENCE, hardware=HardwareUse.LONG_RUN).task

        assert shell.service.get_background_task(shell.member, behind_both).waits_for_other_person


def test_a_person_cannot_read_a_task_of_another_person(tmp_path: Path) -> None:
    with shell_in(tmp_path) as shell:
        theirs = shell.start(TaskKind.IMPORT, person=_OTHER).task

        with pytest.raises(LookupError, match="no task"):
            shell.service.get_background_task(shell.member, theirs)
        with pytest.raises(LookupError, match="no task"):
            shell.service.get_cancel_warning(shell.member, theirs)


def test_a_missing_task_is_a_lookup_error(tmp_path: Path) -> None:
    with shell_in(tmp_path) as shell, pytest.raises(LookupError, match="no task"):
        shell.service.get_background_task(shell.member, TaskId(uuid.uuid4()))


def test_a_running_task_shows_its_progress_speed_and_time_left(tmp_path: Path) -> None:
    with shell_in(tmp_path) as shell:
        progress = shell.start(TaskKind.IMPORT, units=120)
        shell.later(10)
        progress.advance(30)

        shown = shell.service.get_background_task(shell.member, progress.task)

        assert (shown.units_done, shown.units_total) == (30, 120)
        assert shown.time_left == dt.timedelta(minutes=30)
        assert shown.speed == pytest.approx(30 / 600)
        assert shown.offered == {TaskAction.CANCEL}
        assert shown.listed_until is None


def test_the_facts_of_the_module_that_runs_a_task_reach_the_window(tmp_path: Path) -> None:
    with shell_in(tmp_path) as shell:
        upload = shell.start(TaskKind.UPLOAD).task
        shell.readings.facts[upload] = OutsideFacts("Invented organisation", 5.3, 55_000_000)

        shown = shell.service.get_background_task(shell.member, upload)

        assert shown.organisation == "Invented organisation"
        assert shown.days_left_at_limit == 5.3
        assert shown.room_on_this_computer == 55_000_000


def test_a_finished_task_keeps_its_result_and_is_listed_for_seven_days(tmp_path: Path) -> None:
    with shell_in(tmp_path) as shell:
        progress = shell.start(TaskKind.IMPORT, units=6)
        progress.advance(6)
        shell.later()
        progress.finish("6 photos")
        finished_at = shell.clock.now()

        shown = shell.service.get_background_task(shell.member, progress.task)

        assert shown.state is TaskState.FINISHED
        assert shown.result == "6 photos"
        assert shown.listed_until == finished_at + LISTED_FOR
        assert shown.offered == frozenset()


def test_a_failed_task_keeps_its_reason_and_stays_until_she_retries_or_dismisses_it(
    tmp_path: Path,
) -> None:
    with shell_in(tmp_path) as shell:
        progress = shell.start(TaskKind.DOWNLOAD, units=120)
        progress.advance(40)
        progress.fail("the connection dropped")

        shown = shell.service.get_background_task(shell.member, progress.task)

        assert shown.state is TaskState.FAILED
        assert (shown.failure, shown.units_done) == ("the connection dropped", 40)
        assert shown.listed_until is None
        assert shown.offered == {TaskAction.RETRY, TaskAction.DISMISS}


def test_a_cancelled_task_is_listed_for_seven_days_with_the_units_it_kept(tmp_path: Path) -> None:
    with shell_in(tmp_path) as shell:
        task = shell.start(TaskKind.ARCHIVE_IMPORT, units=40)
        task.advance(30)
        shell.service.cancel_task(shell.member, task.task)
        shell.later()
        task.stopped()
        cancelled_at = shell.clock.now()

        shown = shell.service.get_background_task(shell.member, task.task)

        assert shown.state is TaskState.CANCELLED
        assert shown.kept == "30"
        assert shown.listed_until == cancelled_at + LISTED_FOR
        assert shown.offered == frozenset()


def test_a_task_that_is_stopping_already_shows_what_it_keeps(tmp_path: Path) -> None:
    with shell_in(tmp_path) as shell:
        task = shell.start(TaskKind.EXPORT, units=8)
        task.advance(3)
        shell.service.cancel_task(shell.member, task.task)

        shown = shell.service.get_background_task(shell.member, task.task)

        assert (shown.state, shown.kept) == (TaskState.STOPPING, "3")
        assert shown.offered == frozenset()


def test_a_cancelled_upload_stays_listed_with_a_daily_reminder_and_may_start_again(
    tmp_path: Path,
) -> None:
    with shell_in(tmp_path) as shell:
        upload = shell.start(TaskKind.UPLOAD, units=6)
        upload.advance(2)
        shell.service.cancel_task(shell.member, upload.task)
        shell.later()
        upload.stopped()

        shown = shell.service.get_background_task(shell.member, upload.task)

        assert shown.state is TaskState.CANCELLED
        assert (shown.listed_until, shown.daily_reminder) == (None, True)
        assert shown.offered == {TaskAction.START_AGAIN}


def test_a_cancelled_download_leaves_after_seven_days_with_no_reminder(tmp_path: Path) -> None:
    with shell_in(tmp_path) as shell:
        download = shell.start(TaskKind.DOWNLOAD, units=120)
        download.advance(40)
        shell.service.cancel_task(shell.member, download.task)
        shell.later()
        download.stopped()
        cancelled_at = shell.clock.now()

        shown = shell.service.get_background_task(shell.member, download.task)

        assert (shown.listed_until, shown.daily_reminder) == (cancelled_at + LISTED_FOR, False)
        assert shown.offered == {TaskAction.START_AGAIN}


def test_a_dismissed_upload_keeps_its_reminder(tmp_path: Path) -> None:
    with shell_in(tmp_path) as shell:
        upload = shell.start(TaskKind.UPLOAD, units=6)
        upload.fail("the store refused the photos")
        shell.service.dismiss_task(shell.member, upload.task)

        shown = shell.service.get_background_task(shell.member, upload.task)

        assert shown.state is TaskState.CANCELLED
        assert (shown.listed_until, shown.daily_reminder) == (None, True)


def test_a_cancelled_training_run_shows_its_checkpoint_and_is_listed_for_seven_days(
    tmp_path: Path,
) -> None:
    with shell_in(tmp_path) as shell:
        run = shell.start(TaskKind.TRAINING, units=20, hardware=HardwareUse.LONG_RUN)
        run.advance(6)
        run.fail(CANCELLED_RUN_REASON)
        ended_at = shell.clock.now()

        shown = shell.service.get_background_task(shell.member, run.task)

        assert (shown.state, shown.failure, shown.kept) == (TaskState.FAILED, "cancelada", "6")
        assert shown.listed_until == ended_at + LISTED_FOR
        assert shown.offered == frozenset()


def test_a_training_run_that_failed_for_another_reason_stays_and_may_be_retried(
    tmp_path: Path,
) -> None:
    with shell_in(tmp_path) as shell:
        run = shell.start(TaskKind.TRAINING, units=20, hardware=HardwareUse.LONG_RUN)
        run.fail("the graphics card's driver crashed")

        shown = shell.service.get_background_task(shell.member, run.task)

        assert (shown.kept, shown.listed_until) == (None, None)
        assert shown.offered == {TaskAction.RETRY, TaskAction.DISMISS}


# The five kinds of UC-50 V1.1 are written out here, not read from the constant under test, so a
# kind that leaves NOT_CANCELLABLE fails its case instead of taking the case away: the
# synchronisation (D-576), the emptying of «Papelera» (D-968), «Borrar el archivo» (D-956), the
# erasure of a message (D-957) and the urgent removal of a copy (D-970).
_NEVER_CANCELLED = (
    TaskKind.SYNCHRONISATION,
    TaskKind.RECYCLE_BIN_EMPTYING,
    TaskKind.FILE_ERASURE,
    TaskKind.MESSAGE_ERASURE,
    TaskKind.COPY_REMOVAL,
)


@pytest.mark.parametrize("kind", _NEVER_CANCELLED)
def test_a_synchronisation_and_an_erasure_offer_no_cancel(tmp_path: Path, kind: TaskKind) -> None:
    with shell_in(tmp_path) as shell:
        task = shell.start(kind).task

        assert shell.service.get_background_task(shell.member, task).offered == frozenset()


def test_the_kinds_that_offer_no_cancel_are_the_five_of_the_use_case() -> None:
    assert frozenset(_NEVER_CANCELLED) == NOT_CANCELLABLE


@pytest.mark.parametrize("kind", [kind for kind in TaskKind if kind not in _NEVER_CANCELLED])
def test_every_other_running_task_offers_a_cancel(tmp_path: Path, kind: TaskKind) -> None:
    with shell_in(tmp_path) as shell:
        task = shell.start(kind).task

        assert TaskAction.CANCEL in shell.service.get_background_task(shell.member, task).offered


def test_a_task_waiting_for_the_daily_limit_may_be_cancelled(tmp_path: Path) -> None:
    with shell_in(tmp_path) as shell:
        upload = shell.start(TaskKind.UPLOAD).task
        shell.own.connection.execute(
            "UPDATE background_task SET state = ? WHERE id = ?",
            (TaskState.WAITING_FOR_DAILY_LIMIT.value, str(upload)),
        )

        shown = shell.service.get_background_task(shell.member, upload)

        assert shown.state is TaskState.WAITING_FOR_DAILY_LIMIT
        assert shown.offered == {TaskAction.CANCEL}


def test_a_failed_download_shows_its_reason_and_its_photos_and_continues_after_a_retry(
    tmp_path: Path,
) -> None:
    # UC-50 E1: 40 of 120 photos arrive, the connection drops, and a later retry goes on with
    # the other 80.
    with shell_in(tmp_path) as shell:
        download = shell.start(TaskKind.DOWNLOAD, units=120)
        shell.later(10)
        download.advance(40)
        download.fail("the connection dropped")

        failed = shell.service.get_background_task(shell.member, download.task)
        shell.service.retry_task(shell.member, download.task)
        retried = shell.service.get_background_task(shell.member, download.task)

        assert (failed.state, failed.failure, failed.units_done) == (
            TaskState.FAILED,
            "the connection dropped",
            40,
        )
        assert failed.offered == {TaskAction.RETRY, TaskAction.DISMISS}
        assert (retried.state, retried.units_done, retried.units_total) == (
            TaskState.RUNNING,
            40,
            120,
        )


def test_a_failed_upload_stays_listed_with_the_room_its_photos_take_on_the_computer(
    tmp_path: Path,
) -> None:
    # UC-50 E1: after the third failed fingerprint check the upload stops, and the photo stays.
    with shell_in(tmp_path) as shell:
        upload = shell.start(TaskKind.UPLOAD, units=3)
        shell.readings.facts[upload.task] = OutsideFacts("Invented organisation", None, 4_000_000)
        upload.fail("a photo failed its fingerprint check three times")
        shell.clock.advance(10 * LISTED_FOR)

        shown = _listed(shell)[upload.task]

        assert shown.state is TaskState.FAILED
        assert shown.failure == "a photo failed its fingerprint check three times"
        assert shown.room_on_this_computer == 4_000_000


def test_a_task_that_a_power_cut_interrupted_offers_a_retry_and_a_dismissal(
    tmp_path: Path,
) -> None:
    with shell_in(tmp_path) as shell:
        export = shell.start(TaskKind.EXPORT, units=10)
        export.advance(4)

        # PACHA starts again after the power cut; an export is no network task, so it cannot go
        # on by itself.
        shell.service.recover_background_work(shell.member)
        shown = shell.service.get_background_task(shell.member, export.task)

        assert shown.state is TaskState.INTERRUPTED
        assert shown.offered == {TaskAction.RETRY, TaskAction.DISMISS}


def test_an_interrupted_task_shows_why_a_retry_starts_again(tmp_path: Path) -> None:
    with shell_in(tmp_path) as shell:
        export = shell.start(TaskKind.EXPORT, units=10)
        export.advance(4)
        export.fail("the computer went off")
        shell.readings.events[export.task] = _REASON
        shell.service.retry_task(shell.member, export.task)

        shown = shell.service.get_background_task(shell.member, export.task)

        assert shown.restart_reason is _REASON
        assert (shown.units_done, shown.state) == (0, TaskState.RUNNING)


def test_a_finished_task_leaves_the_list_at_the_end_of_its_seven_days(tmp_path: Path) -> None:
    with shell_in(tmp_path) as shell:
        finished = shell.start(TaskKind.IMPORT, units=1)
        finished.advance(1)
        finished.finish("1 file")

        shell.clock.advance(LISTED_FOR - dt.timedelta(seconds=1))
        before_the_end = set(_listed(shell))
        shell.clock.advance(dt.timedelta(seconds=1))
        at_the_end = set(_listed(shell))

        assert (before_the_end, at_the_end) == ({finished.task}, set())


def test_a_failed_task_never_leaves_the_list_by_itself(tmp_path: Path) -> None:
    with shell_in(tmp_path) as shell:
        failed = shell.start(TaskKind.IMPORT, units=1)
        failed.fail("the card was removed")

        shell.clock.advance(10 * LISTED_FOR)

        assert set(_listed(shell)) == {failed.task}


def test_the_hours_that_cancelling_an_evaluation_throws_away_are_those_of_its_finished_runs(
    tmp_path: Path,
) -> None:
    with shell_in(tmp_path) as shell:
        evaluation = shell.start(TaskKind.EVALUATION, units=10, hardware=HardwareUse.LONG_RUN)
        shell.later(6 * 60)
        evaluation.advance(6)
        shell.readings.finished_runs[evaluation.task] = dt.timedelta(hours=6)

        warning = shell.service.get_cancel_warning(shell.member, evaluation.task)

        assert warning is not None
        assert warning.hours_thrown_away == dt.timedelta(hours=6)


def test_a_report_inside_a_run_adds_none_of_that_run_to_the_warning(tmp_path: Path) -> None:
    with shell_in(tmp_path) as shell:
        evaluation = shell.start(TaskKind.EVALUATION, units=10, hardware=HardwareUse.LONG_RUN)
        shell.later(6 * 60)
        evaluation.advance(6)
        shell.readings.finished_runs[evaluation.task] = dt.timedelta(hours=6)
        # One hour into run 7 the module reports again, and the task's working time is 7 hours.
        shell.later(60)
        evaluation.advance(6)

        warning = shell.service.get_cancel_warning(shell.member, evaluation.task)

        assert warning is not None
        assert warning.hours_thrown_away == dt.timedelta(hours=6)


def test_the_warning_of_evaluation_15_names_the_time_of_its_first_run_alone(
    tmp_path: Path,
) -> None:
    # UC-32 V2: eight hours in, while the evaluation trains the second of its seven models, the
    # warning says about 5 h 55 min, the time of the first run.
    with shell_in(tmp_path) as shell:
        evaluation = shell.start(TaskKind.EVALUATION, units=7, hardware=HardwareUse.LONG_RUN)
        shell.later(8 * 60)
        evaluation.advance(1)
        shell.readings.finished_runs[evaluation.task] = dt.timedelta(hours=5, minutes=55)

        warning = shell.service.get_cancel_warning(shell.member, evaluation.task)

        assert warning is not None
        assert warning.hours_thrown_away == dt.timedelta(hours=5, minutes=55)


def test_no_warning_comes_while_an_evaluation_has_finished_no_run(tmp_path: Path) -> None:
    # UC-32 V1: twenty minutes into the scoring of design A, with no run finished.
    with shell_in(tmp_path) as shell:
        evaluation = shell.start(TaskKind.EVALUATION, units=10, hardware=HardwareUse.LONG_RUN)
        shell.later(20)
        evaluation.advance(0)

        assert shell.service.get_cancel_warning(shell.member, evaluation.task) is None


def test_the_units_of_an_evaluation_need_not_be_runs(tmp_path: Path) -> None:
    # UC-50 V3.1: an evaluation continues from the last photo scored, so 40 of 120 units done
    # mean 40 photos, and no run has finished.
    with shell_in(tmp_path) as shell:
        evaluation = shell.start(TaskKind.EVALUATION, units=120, hardware=HardwareUse.LONG_RUN)
        shell.later(90)
        evaluation.advance(40)

        assert shell.service.get_cancel_warning(shell.member, evaluation.task) is None


@pytest.mark.parametrize("kind", [kind for kind in TaskKind if kind != TaskKind.EVALUATION])
def test_no_other_task_throws_finished_work_away(tmp_path: Path, kind: TaskKind) -> None:
    with shell_in(tmp_path) as shell:
        task = shell.start(kind, units=10)
        shell.later(120)
        task.advance(5)
        shell.readings.finished_runs[task.task] = dt.timedelta(hours=2)

        assert shell.service.get_cancel_warning(shell.member, task.task) is None


@given(
    kinds=st.lists(st.sampled_from(TaskKind), max_size=6),
    others=st.lists(st.sampled_from(TaskKind), max_size=6),
)
def test_a_list_holds_exactly_the_tasks_of_the_person_and_changes_nothing(
    kinds: list[TaskKind], others: list[TaskKind]
) -> None:
    # Hypothesis reuses a function-scoped fixture across its examples, so each example makes
    # its own folder.
    with tempfile.TemporaryDirectory() as folder, shell_in(Path(folder)) as shell:
        mine = {shell.start(kind).task for kind in kinds}
        for kind in others:
            shell.start(kind, person=_OTHER)
        before = shell.snapshot()

        shown = {task.task for task in shell.service.list_background_tasks(shell.member)}

        assert shown == mine
        assert shell.snapshot() == before
