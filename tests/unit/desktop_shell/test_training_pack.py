"""The shell downloads the training pack as background work and installs it only when signed.

A run that needs the pack lists its download, and the download checks the pack's signature before
the run may start; a failed download or signature ends the task Failed with its reason, and a later
run starts it again (S5 of D-1061, D-1096; UC-29, UC-32).
"""

from pathlib import Path

from pacha.desktop_shell import store
from pacha.desktop_shell.domain import BackgroundTask
from pacha.desktop_shell.runs import PACK_DOWNLOAD
from pacha.desktop_shell.training_pack import PackFailure, TrainingPackDownload
from pacha.shared_kernel.enumerations import TaskState
from tests.support.heavy_runs import PRACTITIONER_TWO, RUN_TWO, RunShell, run_record, run_shell


def _download(runs: RunShell) -> TaskState | None:
    return TrainingPackDownload(runs.shell.own, runs.shell.work, runs.pack).download()


def _listed(runs: RunShell) -> BackgroundTask:
    found = store.find_task(runs.shell.own.connection, PACK_DOWNLOAD)
    assert found is not None, "the list holds no download of the training pack"
    return found


def test_a_signed_pack_installs_and_its_download_finishes(tmp_path: Path) -> None:
    with run_shell(tmp_path) as runs:
        runs.land(run_record("TrainingRun", "Queued", 1), 2)

        ended = _download(runs)

        assert ended is TaskState.FINISHED
        assert runs.pack.installed
        assert (_listed(runs).state, _listed(runs).progress.units_done) == (TaskState.FINISHED, 3)


def test_a_pack_whose_signature_fails_is_not_installed(tmp_path: Path) -> None:
    with run_shell(tmp_path, signed=False) as runs:
        runs.land(run_record("TrainingRun", "Queued", 1), 2)

        ended = _download(runs)

        assert ended is TaskState.FAILED
        assert not runs.pack.installed
        assert _listed(runs).failure == PackFailure.SIGNATURE_INVALID.value


def test_a_download_that_cannot_reach_the_pack_fails_with_its_reason(tmp_path: Path) -> None:
    with run_shell(tmp_path, unreachable=True) as runs:
        runs.land(run_record("TrainingRun", "Queued", 1), 2)

        ended = _download(runs)

        assert ended is TaskState.FAILED
        assert _listed(runs).failure == PackFailure.NOT_DOWNLOADED.value


def test_a_cancelled_download_stops_at_its_next_unit(tmp_path: Path) -> None:
    with run_shell(tmp_path) as runs:
        runs.land(run_record("TrainingRun", "Queued", 1, author=runs.shell.member), 2)
        runs.shell.service.cancel_task(runs.shell.member, PACK_DOWNLOAD)

        ended = _download(runs)

        assert ended is TaskState.CANCELLED
        assert runs.pack.fetched == []
        assert _listed(runs).state is TaskState.CANCELLED


def test_nothing_downloads_while_no_run_needs_the_pack(tmp_path: Path) -> None:
    with run_shell(tmp_path) as runs:
        assert _download(runs) is None
        assert runs.rows("background_task") == []


def test_a_later_run_starts_a_failed_download_again_and_a_replay_does_not(
    tmp_path: Path,
) -> None:
    with run_shell(tmp_path) as runs:
        runs.pack.breaks_after = 2
        runs.land(run_record("TrainingRun", "Queued", 1), 2)
        runs.shell.later(10)
        _download(runs)
        failed = _listed(runs)

        runs.land(run_record("Evaluation", "Queued", 0, run=RUN_TWO, trains=True), 1)
        after_replay = _listed(runs).state
        runs.land(run_record("TrainingRun", "Queued", 30, run=RUN_TWO, author=PRACTITIONER_TWO), 31)

        download = _listed(runs)
        assert (failed.state, failed.progress.units_done) == (TaskState.FAILED, 2)
        assert after_replay is TaskState.FAILED
        assert (download.state, download.failure, download.person) == (
            TaskState.RUNNING,
            None,
            PRACTITIONER_TWO,
        )
        assert download.progress.units_done == 0


def test_a_later_run_starts_again_a_failed_download_that_the_person_dismissed(
    tmp_path: Path,
) -> None:
    with run_shell(tmp_path, unreachable=True) as runs:
        member = runs.shell.member
        runs.land(run_record("TrainingRun", "Queued", 1, author=member), 2)
        runs.shell.later(10)
        _download(runs)
        runs.shell.later(1)
        runs.shell.service.dismiss_task(member, PACK_DOWNLOAD)
        dismissed = _listed(runs).state
        runs.pack.breaks_after = None

        runs.land(run_record("TrainingRun", "Queued", 30, run=RUN_TWO, author=member), 31)
        ended = _download(runs)

        assert dismissed is TaskState.CANCELLED
        assert ended is TaskState.FINISHED
        assert runs.pack.installed
        assert _listed(runs).state is TaskState.FINISHED


def test_a_later_run_starts_a_cancelled_download_again(tmp_path: Path) -> None:
    with run_shell(tmp_path) as runs:
        member = runs.shell.member
        runs.land(run_record("TrainingRun", "Queued", 1, author=member), 2)
        runs.shell.service.cancel_task(member, PACK_DOWNLOAD)
        cancelled = _download(runs)

        runs.land(run_record("TrainingRun", "Queued", 30, run=RUN_TWO, author=member), 31)
        ended = _download(runs)

        assert cancelled is TaskState.CANCELLED
        assert ended is TaskState.FINISHED
        assert runs.pack.installed
        assert _listed(runs).state is TaskState.FINISHED
