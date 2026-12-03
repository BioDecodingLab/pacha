"""The three operations on the new version: download, offer and required version."""

import datetime as dt
import uuid
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

import pytest

from pacha.desktop_shell.domain import BackgroundTask, Version
from pacha.desktop_shell.errors import ReleaseFolderUnreachableError, UpdateSignatureInvalid
from pacha.desktop_shell.releases import result_of
from pacha.shared_kernel.dtos import UpdateOffer
from pacha.shared_kernel.enumerations import TaskKind, TaskState
from pacha.shared_kernel.identifiers import PersonId, StorageAccountId
from pacha.shared_kernel.work import HardwareUse, Progress
from tests.support.desktop_shell import ShellSetup, shell_in
from tests.support.releases import OTHER_KEY, release

_ACCOUNT = StorageAccountId("alba.ferrer@example.org")
_OTHER_PERSON = PersonId(uuid.UUID("3c8e0a52-61f4-4d9b-8a27-c4b1e9f0d736"))


def _download_tasks(shell: ShellSetup) -> list[TaskState]:
    return [
        task.state
        for task in shell.service.list_background_tasks(shell.member)
        if task.kind is TaskKind.DOWNLOAD
    ]


# download_new_version -------------------------------------------------------------------


def test_a_newer_version_lists_a_running_download_of_the_person_and_hands_it_to_the_folder(
    tmp_path: Path,
) -> None:
    with shell_in(tmp_path) as shell:
        offer = release("1.1").record
        shell.releases.cloud.offer = offer

        shell.service.download_new_version(shell.member)

        (handed,) = shell.releases.cloud.handed
        listed = shell.task(handed.task)
        assert handed.offer == offer
        assert (listed.kind, listed.person, listed.state) == (
            TaskKind.DOWNLOAD,
            shell.member,
            TaskState.RUNNING,
        )


def test_the_download_belongs_to_the_person_who_asked_and_to_nobody_else(tmp_path: Path) -> None:
    with shell_in(tmp_path) as shell:
        shell.releases.cloud.offer = release("1.1").record

        shell.service.download_new_version(shell.member)

        assert _download_tasks(shell) == [TaskState.RUNNING]
        assert shell.service.list_background_tasks(_OTHER_PERSON) == []


def test_no_newer_version_lists_nothing_and_hands_nothing_over(tmp_path: Path) -> None:
    with shell_in(tmp_path) as shell:
        shell.releases.cloud.offer = None
        before = shell.snapshot()

        shell.service.download_new_version(shell.member)

        assert not shell.releases.cloud.handed
        assert shell.snapshot() == before


def test_a_silent_cloud_store_lists_nothing_and_raises_nothing(tmp_path: Path) -> None:
    with shell_in(tmp_path) as shell:
        shell.releases.cloud.unreachable = True
        before = shell.snapshot()

        shell.service.download_new_version(shell.member)

        assert not shell.releases.cloud.handed
        assert shell.snapshot() == before


def test_a_record_that_another_key_signed_is_refused_and_lists_nothing(tmp_path: Path) -> None:
    with shell_in(tmp_path) as shell:
        shell.releases.cloud.offer = release("1.1", signed_by=OTHER_KEY).record
        before = shell.snapshot()

        with pytest.raises(UpdateSignatureInvalid, match=r"version 1\.1"):
            shell.service.download_new_version(shell.member)

        assert not shell.releases.cloud.handed
        assert shell.snapshot() == before


def test_a_record_whose_notes_changed_after_signing_is_refused(tmp_path: Path) -> None:
    with shell_in(tmp_path) as shell:
        made = release("1.1").record
        shell.releases.cloud.offer = replace(made, release_notes="Notes that somebody rewrote.")

        with pytest.raises(UpdateSignatureInvalid):
            shell.service.download_new_version(shell.member)


def test_a_record_with_an_empty_signature_is_refused(tmp_path: Path) -> None:
    with shell_in(tmp_path) as shell:
        made = release("1.1").record
        shell.releases.cloud.offer = replace(made, signature=b"")

        with pytest.raises(UpdateSignatureInvalid):
            shell.service.download_new_version(shell.member)


def test_the_service_checks_the_signature_of_the_offered_record_before_it_downloads(
    tmp_path: Path,
) -> None:
    with shell_in(tmp_path) as shell:
        shell.releases.cloud.offer = release("1.1").record

        shell.service.download_new_version(shell.member)

        # The invented key notes each check it makes; one check, of the offered record, held.
        assert shell.releases.key.checked == [True]


def test_a_version_that_an_earlier_look_downloaded_is_not_downloaded_again(
    tmp_path: Path,
) -> None:
    with shell_in(tmp_path) as shell:
        shell.releases.cloud.offer = release("1.1").record
        shell.service.download_new_version(shell.member)
        (handed,) = shell.releases.cloud.handed
        shell.work.resume(handed.task).finish(result_of(Version(1, 1)))

        shell.service.download_new_version(shell.member)

        assert len(shell.releases.cloud.handed) == 1
        assert _download_tasks(shell) == [TaskState.FINISHED]


def test_a_download_of_an_older_version_does_not_stop_the_download_of_a_newer_one(
    tmp_path: Path,
) -> None:
    with shell_in(tmp_path) as shell:
        shell.releases.cloud.offer = release("1.1").record
        shell.service.download_new_version(shell.member)
        shell.work.resume(shell.releases.cloud.handed[0].task).finish(result_of(Version(1, 1)))
        shell.releases.cloud.offer = release("1.2").record

        shell.service.download_new_version(shell.member)

        first, second = shell.releases.cloud.handed
        assert first.task == second.task
        assert _download_tasks(shell) == [TaskState.RUNNING]


@pytest.mark.parametrize("outcome", ["failed", "cancelled"])
def test_a_download_that_did_not_finish_is_tried_again_at_the_next_look(
    tmp_path: Path, outcome: str
) -> None:
    with shell_in(tmp_path) as shell:
        shell.releases.cloud.offer = release("1.1").record
        shell.service.download_new_version(shell.member)
        progress = shell.work.resume(shell.releases.cloud.handed[0].task)
        if outcome == "failed":
            progress.fail("NotDownloaded")
        else:
            progress.stopped()

        shell.service.download_new_version(shell.member)

        first, second = shell.releases.cloud.handed
        assert first.task == second.task
        assert second.state is TaskState.RUNNING
        assert _download_tasks(shell) == [TaskState.RUNNING]


def test_a_look_after_an_ended_download_hands_the_task_to_the_person_who_looks(
    tmp_path: Path,
) -> None:
    with shell_in(tmp_path) as shell:
        shell.releases.cloud.offer = release("1.1").record
        shell.service.download_new_version(shell.member)
        shell.work.resume(shell.releases.cloud.handed[0].task).fail("NotDownloaded")

        shell.service.download_new_version(_OTHER_PERSON)

        (_, again) = shell.releases.cloud.handed
        listed = shell.task(again.task)
        assert (listed.person, listed.failure) == (_OTHER_PERSON, None)


def test_a_retry_hands_the_failed_download_to_the_folder_again_as_the_same_task(
    tmp_path: Path,
) -> None:
    with shell_in(tmp_path) as shell:
        shell.releases.cloud.offer = release("1.1").record
        shell.service.download_new_version(shell.member)
        (handed,) = shell.releases.cloud.handed
        shell.work.resume(handed.task).fail("NotDownloaded")

        shell.service.retry_task(shell.member, handed.task)

        first, again = shell.releases.cloud.handed
        assert (again.task, again.offer, again.state) == (
            first.task,
            first.offer,
            TaskState.RUNNING,
        )
        assert _download_tasks(shell) == [TaskState.RUNNING]


def test_a_retry_of_a_download_of_photos_hands_nothing_to_the_folder(tmp_path: Path) -> None:
    with shell_in(tmp_path) as shell:
        shell.releases.cloud.offer = release("1.1").record
        shell.service.download_new_version(shell.member)
        photos = shell.start(TaskKind.DOWNLOAD)
        photos.fail("NotDownloaded")

        shell.service.retry_task(shell.member, photos.task)

        assert len(shell.releases.cloud.handed) == 1


def test_a_retry_before_any_look_of_this_start_hands_nothing_to_the_folder(tmp_path: Path) -> None:
    with shell_in(tmp_path) as shell:
        shell.releases.cloud.offer = release("1.1").record
        shell.service.download_new_version(shell.member)
        (handed,) = shell.releases.cloud.handed
        shell.work.resume(handed.task).fail("NotDownloaded")
        shell.use_releases(shell.releases.parts())

        shell.service.retry_task(shell.member, handed.task)
        after_the_retry = len(shell.releases.cloud.handed)
        shell.service.download_new_version(shell.member)

        # The retry waited for the look, which handed the same task to the folder.
        assert after_the_retry == 1
        assert [one.task for one in shell.releases.cloud.handed] == [handed.task, handed.task]


def test_a_task_that_runs_with_no_copy_is_handed_to_the_folder_at_the_next_look(
    tmp_path: Path,
) -> None:
    with shell_in(tmp_path) as shell:
        shell.releases.cloud.offer = release("1.1").record
        shell.service.download_new_version(shell.member)
        (handed,) = shell.releases.cloud.handed
        shell.use_releases(shell.releases.parts())

        shell.service.download_new_version(shell.member)

        assert [one.task for one in shell.releases.cloud.handed] == [handed.task, handed.task]
        assert _download_tasks(shell) == [TaskState.RUNNING]


def test_a_finished_download_of_photos_does_not_count_as_the_download_of_a_version(
    tmp_path: Path,
) -> None:
    with shell_in(tmp_path) as shell:
        shell.start(TaskKind.DOWNLOAD).finish("1.1")
        shell.releases.cloud.offer = release("1.1").record

        shell.service.download_new_version(shell.member)

        assert len(shell.releases.cloud.handed) == 1


# get_update_offer ------------------------------------------------------------------------


def test_no_newer_version_says_that_the_person_runs_the_latest(tmp_path: Path) -> None:
    with shell_in(tmp_path) as shell:
        shell.releases.cloud.offer = None

        offer = shell.service.get_update_offer(shell.member)

        assert offer == UpdateOffer(
            is_latest=True,
            new_version=None,
            version_needed=None,
            release_notes=None,
            records_not_sent=0,
            background_work_running=0,
        )


def test_a_newer_version_shows_its_number_and_what_changed(tmp_path: Path) -> None:
    with shell_in(tmp_path) as shell:
        shell.releases.cloud.offer = release("1.1", notes="Shows what changed.").record

        offer = shell.service.get_update_offer(shell.member)

        assert (offer.is_latest, offer.new_version, offer.release_notes) == (
            False,
            "1.1",
            "Shows what changed.",
        )


@pytest.mark.parametrize(
    ("store_needs", "needed"),
    [("0.9", None), ("1.0", None), ("1.0.1", "1.0.1"), ("1.1", "1.1")],
)
def test_the_offer_names_the_version_the_files_need_only_when_it_is_newer_than_the_running_one(
    tmp_path: Path, store_needs: str, needed: str | None
) -> None:
    with shell_in(tmp_path) as shell:
        shell.releases.cloud.offer = release("1.1", store_needs=store_needs).record

        offer = shell.service.get_update_offer(shell.member)

        assert offer.version_needed == needed


def test_the_offer_counts_the_records_that_wait_in_the_outbox(tmp_path: Path) -> None:
    with shell_in(tmp_path) as shell:
        shell.releases.cloud.offer = release("1.1").record
        shell.releases.outbox.waiting = 3

        assert shell.service.get_update_offer(shell.member).records_not_sent == 3


def test_the_offer_counts_the_tasks_that_run_and_no_other(tmp_path: Path) -> None:
    with shell_in(tmp_path) as shell:
        shell.releases.cloud.offer = release("1.1").record
        shell.start(TaskKind.IMPORT)
        shell.start(TaskKind.BACKUP)
        shell.start(TaskKind.UPLOAD).fail("no connection")
        shell.start(TaskKind.ARCHIVE_IMPORT).finish("5 files")

        assert shell.service.get_update_offer(shell.member).background_work_running == 2


def _a_queued_task(shell: ShellSetup) -> int:
    """List a long run that waits for the hardware; the run that holds it still runs."""
    shell.start(TaskKind.TRAINING, hardware=HardwareUse.LONG_RUN)
    shell.start(TaskKind.INFERENCE, hardware=HardwareUse.LONG_RUN)
    return 1


def _a_stopping_task(shell: ShellSetup) -> int:
    """Cancel a running task, which shows Stopping until it reaches its next safe point."""
    shell.service.cancel_task(shell.member, shell.start(TaskKind.IMPORT).task)
    return 0


def _a_cancelled_task(shell: ShellSetup) -> int:
    """Cancel a running task and let it stop."""
    progress = shell.start(TaskKind.IMPORT)
    shell.service.cancel_task(shell.member, progress.task)
    progress.stopped()
    return 0


def _an_interrupted_task(shell: ShellSetup) -> int:
    """Start again after a power cut, which interrupts a task that no network serves."""
    shell.start(TaskKind.EXPORT)
    shell.service.recover_background_work(shell.member)
    return 0


@pytest.mark.parametrize(
    ("arrange", "state"),
    [
        (_a_queued_task, TaskState.QUEUED),
        (_a_stopping_task, TaskState.STOPPING),
        (_a_cancelled_task, TaskState.CANCELLED),
        (_an_interrupted_task, TaskState.INTERRUPTED),
    ],
)
def test_a_task_in_any_other_state_than_running_stays_out_of_the_offers_count(
    tmp_path: Path, arrange: Callable[[ShellSetup], int], state: TaskState
) -> None:
    with shell_in(tmp_path) as shell:
        shell.releases.cloud.offer = release("1.1").record
        running = arrange(shell)

        listed = {task.state for task in shell.service.list_background_tasks(shell.member)}
        counted = shell.service.get_update_offer(shell.member).background_work_running

        assert state in listed
        assert counted == running


def test_the_offer_counts_the_running_tasks_of_every_person(tmp_path: Path) -> None:
    with shell_in(tmp_path) as shell:
        shell.releases.cloud.offer = release("1.1").record
        shell.start(TaskKind.IMPORT)
        shell.start(TaskKind.IMPORT, person=_OTHER_PERSON)

        assert shell.service.get_update_offer(shell.member).background_work_running == 2


def test_the_offer_lists_and_changes_nothing(tmp_path: Path) -> None:
    with shell_in(tmp_path) as shell:
        shell.releases.cloud.offer = release("1.1").record
        shell.start(TaskKind.IMPORT)
        before = shell.snapshot()

        shell.service.get_update_offer(shell.member)

        assert shell.snapshot() == before


def test_a_silent_cloud_store_reaches_the_caller_as_its_own_error(tmp_path: Path) -> None:
    with shell_in(tmp_path) as shell:
        shell.releases.cloud.unreachable = True

        with pytest.raises(ReleaseFolderUnreachableError):
            shell.service.get_update_offer(shell.member)


@pytest.mark.parametrize(
    ("running", "needed"), [("1.0", "1.1"), ("1.0.9", "1.1"), ("1.1", None), ("1.1.1", None)]
)
def test_the_offer_compares_the_files_need_with_the_version_that_runs(
    tmp_path: Path, running: str, needed: str | None
) -> None:
    with shell_in(tmp_path, running=Version.parse(running)) as shell:
        shell.releases.cloud.offer = release("1.2", store_needs="1.1").record

        assert shell.service.get_update_offer(shell.member).version_needed == needed


# get_required_version --------------------------------------------------------------------


def test_the_required_version_is_what_the_folder_says_for_the_account(tmp_path: Path) -> None:
    with shell_in(tmp_path) as shell:
        shell.releases.cloud.required = "1.3"

        assert shell.service.get_required_version(_ACCOUNT) == "1.3"
        assert shell.releases.cloud.asked_for == [_ACCOUNT]


def test_the_required_version_lists_and_changes_nothing(tmp_path: Path) -> None:
    with shell_in(tmp_path) as shell:
        before = shell.snapshot()

        shell.service.get_required_version(_ACCOUNT)

        assert shell.snapshot() == before


def test_a_silent_cloud_store_reaches_the_required_version_as_its_own_error(
    tmp_path: Path,
) -> None:
    with shell_in(tmp_path) as shell:
        shell.releases.cloud.unreachable = True

        with pytest.raises(ReleaseFolderUnreachableError):
            shell.service.get_required_version(_ACCOUNT)


# BackgroundTask.create ------------------------------------------------------------------


def test_a_created_task_waits_with_its_own_identifier_and_the_time_it_starts() -> None:
    at = dt.datetime(2030, 1, 7, 10, 0, tzinfo=dt.UTC)
    person = PersonId(uuid.UUID("3c8e0a52-61f4-4d9b-8a27-c4b1e9f0d736"))

    first = BackgroundTask.create(TaskKind.DOWNLOAD, person, at=at)
    second = BackgroundTask.create(TaskKind.DOWNLOAD, person, at=at)

    assert (first.kind, first.person, first.state) == (TaskKind.DOWNLOAD, person, TaskState.QUEUED)
    assert first.task != second.task
    assert (first.started_at, first.changed_at, first.reported_at) == (at, at, at)
    assert first.progress == Progress(0, None, dt.timedelta(0))
    assert first.hardware is HardwareUse.NONE
