"""The copies that run apart from the core's thread, and what they deliver to the shell's file."""

import logging
import threading
from pathlib import Path

import pytest

from pacha.desktop_shell import downloads
from pacha.desktop_shell.downloads import Downloads, Ended, Report
from pacha.shared_kernel.enumerations import TaskKind, TaskState
from pacha.shared_kernel.identifiers import TaskId
from tests.support.desktop_shell import ShellSetup, shell_in
from tests.support.releases import COPY_SECONDS

_LOST = "NotDownloaded"


def _wait_for(event: threading.Event) -> None:
    """Fail the test, never hang it, when the thread under test never reaches its point."""
    assert event.wait(COPY_SECONDS), "the copy never reached the point that the test waits for"


class _Copy:
    """A copy that reports what a test says, waits for the test, and then reports and ends."""

    def __init__(
        self,
        *,
        reports: tuple[int, ...] = (),
        later: tuple[int, ...] = (),
        ended: Ended | None = None,
    ) -> None:
        self.reports = reports
        self.later = later
        self.ended = Ended(TaskState.FINISHED, "done") if ended is None else ended
        self.reported = threading.Event()
        self.go_on = threading.Event()
        self.answers: list[bool] = []

    def __call__(self, report: Report) -> Ended:
        self.answers.extend(report(done) for done in self.reports)
        self.reported.set()
        _wait_for(self.go_on)
        self.answers.extend(report(done) for done in self.later)
        return self.ended


def _start(shell: ShellSetup, copying: _Copy, *, units: int = 100) -> tuple[Downloads, TaskId]:
    """List a download task and start its copy; give the copies and the task."""
    progress = shell.start(TaskKind.DOWNLOAD, units=units)
    copies = Downloads()
    copies.start(progress, copying, _LOST)
    return copies, progress.task


def test_a_copy_reports_nothing_to_the_file_until_the_core_thread_delivers(tmp_path: Path) -> None:
    with shell_in(tmp_path) as shell:
        copying = _Copy(reports=(30,))
        copies, task = _start(shell, copying)
        _wait_for(copying.reported)

        before = shell.task(task).progress.units_done
        copies.deliver()
        after = shell.task(task).progress.units_done

        copying.go_on.set()
        assert copies.wait(COPY_SECONDS)
        assert (before, after) == (0, 30)


def test_a_copy_that_reports_a_lower_count_never_lowers_the_count_in_the_file(
    tmp_path: Path,
) -> None:
    with shell_in(tmp_path) as shell:
        copying = _Copy(reports=(40, 25))
        copies, task = _start(shell, copying)
        _wait_for(copying.reported)

        copies.deliver()

        copying.go_on.set()
        assert copies.wait(COPY_SECONDS)
        assert shell.task(task).progress.units_done == 40


@pytest.mark.parametrize(
    ("ended", "state", "result", "failure"),
    [
        (Ended(TaskState.FINISHED, "PACHA 1.1"), TaskState.FINISHED, "PACHA 1.1", None),
        (Ended(TaskState.FAILED, "SignatureInvalid"), TaskState.FAILED, None, "SignatureInvalid"),
        (Ended(TaskState.CANCELLED), TaskState.CANCELLED, None, None),
    ],
)
def test_the_end_of_a_copy_becomes_the_end_of_its_task(
    tmp_path: Path, ended: Ended, state: TaskState, result: str | None, failure: str | None
) -> None:
    with shell_in(tmp_path) as shell:
        copying = _Copy(ended=ended)
        copies, task = _start(shell, copying)
        copying.go_on.set()
        assert copies.wait(COPY_SECONDS)

        copies.deliver()

        listed = shell.task(task)
        assert (listed.state, listed.result, listed.failure) == (state, result, failure)


def test_a_failed_copy_without_a_reason_ends_with_the_failure_that_the_caller_named(
    tmp_path: Path,
) -> None:
    with shell_in(tmp_path) as shell:
        copying = _Copy(ended=Ended(TaskState.FAILED))
        copies, task = _start(shell, copying)
        copying.go_on.set()
        assert copies.wait(COPY_SECONDS)

        copies.deliver()

        assert shell.task(task).failure == _LOST


def test_a_copy_that_stops_with_an_error_ends_its_task_failed_and_logs_the_error_type(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    def breaks(report: Report) -> Ended:
        report(10)
        message = "the disk refused the file"
        raise OSError(message)

    with shell_in(tmp_path) as shell, caplog.at_level(logging.WARNING, logger=downloads.__name__):
        progress = shell.start(TaskKind.DOWNLOAD, units=100)
        copies = Downloads()
        copies.start(progress, breaks, _LOST)
        assert copies.wait(COPY_SECONDS)

        copies.deliver()

        listed = shell.task(progress.task)
        assert (listed.state, listed.failure) == (TaskState.FAILED, _LOST)
    assert "OSError" in caplog.text
    assert "disk refused" not in caplog.text


def test_a_copy_learns_that_the_person_cancelled_only_when_the_core_thread_delivers(
    tmp_path: Path,
) -> None:
    with shell_in(tmp_path) as shell:
        copying = _Copy(reports=(5,), later=(6,))
        copies, task = _start(shell, copying)
        _wait_for(copying.reported)

        shell.service.cancel_task(shell.member, task)
        copies.deliver()
        copying.go_on.set()

        assert copies.wait(COPY_SECONDS)
        assert copying.answers == [True, False]


def test_a_copy_that_nobody_told_goes_on_although_the_person_cancelled(tmp_path: Path) -> None:
    with shell_in(tmp_path) as shell:
        copying = _Copy(reports=(5,), later=(6,))
        copies, task = _start(shell, copying)
        _wait_for(copying.reported)

        shell.service.cancel_task(shell.member, task)
        copying.go_on.set()

        assert copies.wait(COPY_SECONDS)
        assert copying.answers == [True, True]


def test_a_delivered_end_leaves_the_copies_and_a_running_copy_stays(tmp_path: Path) -> None:
    with shell_in(tmp_path) as shell:
        copying = _Copy()
        copies, task = _start(shell, copying)

        copies.deliver()
        running = copies.serves(task)
        copying.go_on.set()
        assert copies.wait(COPY_SECONDS)
        still_listed = copies.serves(task)
        copies.deliver()

        assert (running, still_listed, copies.serves(task)) == (True, True, False)


def test_a_copy_of_one_task_serves_no_other_task(tmp_path: Path) -> None:
    with shell_in(tmp_path) as shell:
        copying = _Copy()
        copies, _task = _start(shell, copying)

        assert not copies.serves(shell.start(TaskKind.DOWNLOAD).task)

        copying.go_on.set()
        assert copies.wait(COPY_SECONDS)


def test_waiting_for_a_copy_that_still_runs_gives_up_after_the_time(tmp_path: Path) -> None:
    with shell_in(tmp_path) as shell:
        copying = _Copy()
        copies, _task = _start(shell, copying)

        waited = copies.wait(0.01)

        copying.go_on.set()
        assert copies.wait(COPY_SECONDS)
        assert not waited


def test_waiting_asks_every_copy_although_the_first_one_is_late(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    asked: list[str] = []
    wait = downloads.Copy.wait

    def asking(copy: downloads.Copy, seconds: float) -> bool:
        asked.append(str(copy.task))
        return wait(copy, seconds)

    monkeypatch.setattr(downloads.Copy, "wait", asking)
    with shell_in(tmp_path) as shell:
        first, second = _Copy(), _Copy()
        copies = Downloads()
        first_task, second_task = shell.start(TaskKind.DOWNLOAD), shell.start(TaskKind.DOWNLOAD)
        copies.start(first_task, first, _LOST)
        copies.start(second_task, second, _LOST)

        ended = copies.wait(0.01)

        first.go_on.set()
        second.go_on.set()
        assert copies.wait(COPY_SECONDS)
        assert not ended
        assert asked[:2] == [str(first_task.task), str(second_task.task)]


def test_closing_stops_a_running_copy_and_ends_its_task_cancelled(tmp_path: Path) -> None:
    with shell_in(tmp_path) as shell:
        reported = threading.Event()

        def copies_until_told(report: Report) -> Ended:
            done = 0
            while report(done):
                done += 1
                reported.set()
            return Ended(TaskState.CANCELLED)

        progress = shell.start(TaskKind.DOWNLOAD, units=10**12)
        copies = Downloads()
        copies.start(progress, copies_until_told, _LOST)
        _wait_for(reported)

        copies.close()

        assert shell.task(progress.task).state is TaskState.CANCELLED
        assert not copies.serves(progress.task)


def test_closing_does_not_wait_for_ever_for_a_copy_that_ignores_the_stop(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(downloads, "CLOSING_WAIT", 0.01)
    with shell_in(tmp_path) as shell:
        copying = _Copy()
        copies, task = _start(shell, copying)

        copies.close()

        # The copy never saw the stop, so its task still runs, as after a power cut.
        assert shell.task(task).state is TaskState.RUNNING
        copying.go_on.set()
        assert copies.wait(COPY_SECONDS)
