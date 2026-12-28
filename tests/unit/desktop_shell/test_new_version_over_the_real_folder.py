"""The three operations on the new version over the real folder reader, with fakes behind its ports.

The folder is shared, so any member may drop a record or a package into it. These tests put a
record that another key signed beside the signed one, and they hold a copy on its thread, to show
what the person meets: only what the release key signed, and a call that returns while the copy
runs (UC-10 V5.2, E6.1; D-592, D-1059; C50 of D-1075). Further tests fail a copy, or leave its
task Running with no copy behind it, to show that a retry or the next look runs that same task
again (UC-50 V2.1, V3.1).
"""

import threading
from collections.abc import Iterator
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from pacha.desktop_shell import store
from pacha.desktop_shell.domain import TaskSource
from pacha.desktop_shell.releases import VERSION_DOWNLOAD
from pacha.shared_kernel.enumerations import TaskKind, TaskState
from pacha.shared_kernel.identifiers import StorageAccountId, TaskId
from pacha.shared_kernel.work import HardwareUse
from tests.support.desktop_shell import ShellSetup, shell_in
from tests.support.releases import (
    COPY_SECONDS,
    OTHER_KEY,
    FakeOutbox,
    FakeReleaseFiles,
    InventedReleaseKey,
    let_the_copies_end,
    real_parts,
    release,
)

if TYPE_CHECKING:
    from pacha.desktop_shell.releases import Releases

_ACCOUNT = StorageAccountId("alba.ferrer@example.org")
_FORGER_NOTES = "Notes of the forger."


class _World:
    """The shell over the real folder reader, and the fakes behind it."""

    def __init__(self, shell: ShellSetup, updates: Path) -> None:
        self.files = FakeReleaseFiles()
        self.key = InventedReleaseKey()
        self.updates = updates
        self.shell = shell
        self.parts: Releases = real_parts(self.files, self.key, shell.work, updates, FakeOutbox())
        shell.use_releases(self.parts)

    def downloads(self) -> list[TaskState]:
        """List the states of the downloads of a version, as the person's list shows them now."""
        return [
            task.state
            for task in self.shell.service.list_background_tasks(self.shell.member)
            if task.kind is TaskKind.DOWNLOAD
        ]


@pytest.fixture
def world(tmp_path: Path) -> Iterator[_World]:
    """A shell whose folder of releases holds a signed 1.1 and a 9.0 that another key signed."""
    (tmp_path / "data").mkdir()
    with shell_in(tmp_path / "data") as shell:
        made = _World(shell, tmp_path / "updates")
        made.files.add(
            release("1.1", notes="Shows what changed.", store_needs="1.1", package=bytes(100))
        )
        made.files.add(release("9.0", notes=_FORGER_NOTES, store_needs="9.0", signed_by=OTHER_KEY))
        yield made
        # A copy that the test left running would write into a folder that the test removes.
        made.parts.downloads.close()


# A record that another key signed ------------------------------------------------------------


def test_the_offer_names_the_signed_version_and_its_notes_and_never_the_forged_one(
    world: _World,
) -> None:
    offer = world.shell.service.get_update_offer(world.shell.member)

    assert (offer.is_latest, offer.new_version, offer.release_notes) == (
        False,
        "1.1",
        "Shows what changed.",
    )
    assert offer.version_needed == "1.1"


def test_the_offer_says_the_person_runs_the_latest_when_only_a_forged_record_is_newer(
    world: _World,
) -> None:
    world.files.records.pop(0)

    offer = world.shell.service.get_update_offer(world.shell.member)

    assert (offer.is_latest, offer.new_version, offer.version_needed, offer.release_notes) == (
        True,
        None,
        None,
        None,
    )


def test_the_required_version_is_that_of_the_signed_record(world: _World) -> None:
    world.files.accounts[_ACCOUNT] = list(world.files.records)

    assert world.shell.service.get_required_version(_ACCOUNT) == "1.1"


def test_the_required_version_is_the_running_one_when_only_a_forged_record_names_another(
    world: _World,
) -> None:
    world.files.accounts[_ACCOUNT] = [world.files.records[1]]

    assert world.shell.service.get_required_version(_ACCOUNT) == "1.0"


def test_the_download_takes_the_signed_version_and_never_the_forged_one(world: _World) -> None:
    world.shell.service.download_new_version(world.shell.member)
    let_the_copies_end(world.parts)

    assert world.downloads() == [TaskState.FINISHED]
    assert world.files.copies == ["pacha-1.1.installer"]


def test_a_folder_with_only_a_forged_record_lists_no_download_and_raises_nothing(
    world: _World,
) -> None:
    world.files.records.pop(0)

    world.shell.service.download_new_version(world.shell.member)

    assert world.downloads() == []
    assert not world.files.copies


# A download that runs apart from the core's thread ---------------------------------------------


@pytest.fixture
def held(world: _World) -> threading.Event:
    """Hold the copy of the signed package after its first chunk, until the test lets it go."""
    world.files.hold = threading.Event()
    return world.files.hold


def test_the_call_returns_while_the_copy_still_runs_and_the_task_shows_its_bytes(
    world: _World, held: threading.Event
) -> None:
    world.shell.service.download_new_version(world.shell.member)

    assert world.files.began.wait(COPY_SECONDS)
    world.parts.downloads.deliver()  # The clock's beat, which alone writes a running copy's bytes.
    (task,) = (
        shown
        for shown in world.shell.service.list_background_tasks(world.shell.member)
        if shown.kind is TaskKind.DOWNLOAD
    )
    held.set()
    assert (task.state, task.units_done) == (TaskState.RUNNING, world.files.chunk)


def test_the_offer_counts_the_running_download_and_then_none(
    world: _World, held: threading.Event
) -> None:
    world.shell.service.download_new_version(world.shell.member)
    assert world.files.began.wait(COPY_SECONDS)

    during = world.shell.service.get_update_offer(world.shell.member).background_work_running
    held.set()
    let_the_copies_end(world.parts)
    after = world.shell.service.get_update_offer(world.shell.member).background_work_running

    assert (during, after) == (1, 0)


def test_a_single_task_read_delivers_the_end_of_the_copy(
    world: _World, held: threading.Event
) -> None:
    world.shell.service.download_new_version(world.shell.member)
    assert world.files.began.wait(COPY_SECONDS)
    (listed,) = world.shell.service.list_background_tasks(world.shell.member)
    held.set()
    let_the_copies_end(world.parts)

    shown = world.shell.service.get_background_task(world.shell.member, listed.task)

    assert (shown.state, shown.result) == (TaskState.FINISHED, "PACHA 1.1")


def test_the_person_cancels_the_download_and_the_copy_stops_at_its_next_chunk(
    world: _World, held: threading.Event
) -> None:
    world.shell.service.download_new_version(world.shell.member)
    assert world.files.began.wait(COPY_SECONDS)
    (listed,) = world.shell.service.list_background_tasks(world.shell.member)

    world.shell.service.cancel_task(world.shell.member, listed.task)
    held.set()
    let_the_copies_end(world.parts)

    shown = world.shell.service.get_background_task(world.shell.member, listed.task)
    assert shown.state is TaskState.CANCELLED
    assert world.files.copied_bytes < 100


def test_a_second_look_while_the_copy_runs_lists_no_second_download(
    world: _World, held: threading.Event
) -> None:
    world.shell.service.download_new_version(world.shell.member)
    assert world.files.began.wait(COPY_SECONDS)

    world.shell.service.download_new_version(world.shell.member)
    held.set()
    let_the_copies_end(world.parts)

    assert world.downloads() == [TaskState.FINISHED]
    assert world.files.copies == ["pacha-1.1.installer"]


# A download that the person retries, or that a restart left running ---------------------------


def _let_the_first_copy_fail(world: _World) -> TaskId:
    """Let the copy of the signed package lose the connection after 16 bytes; give its task."""
    world.files.stops_after = 16
    world.shell.service.download_new_version(world.shell.member)
    let_the_copies_end(world.parts)
    (failed,) = (
        shown
        for shown in world.shell.service.list_background_tasks(world.shell.member)
        if shown.kind is TaskKind.DOWNLOAD
    )
    assert (failed.state, failed.failure) == (TaskState.FAILED, "NotDownloaded")
    world.files.stops_after = None
    return failed.task


def _left_running_by_a_power_cut(world: _World) -> TaskId:
    """List the download as an earlier start left it: Running, with no copy behind it."""
    with world.shell.own.transaction() as connection:
        store.list_task(
            connection,
            VERSION_DOWNLOAD,
            TaskKind.DOWNLOAD,
            world.shell.member,
            state=TaskState.RUNNING,
            hardware=HardwareUse.NONE,
            source=TaskSource.START,
            at=world.shell.clock.now(),
            units_total=None,
        )
    world.shell.service.recover_background_work(world.shell.member)
    return VERSION_DOWNLOAD


def test_a_failed_download_that_the_person_retries_ends_finished_with_no_second_task(
    world: _World,
) -> None:
    failed = _let_the_first_copy_fail(world)

    world.shell.service.retry_task(world.shell.member, failed)
    let_the_copies_end(world.parts)

    shown = world.shell.service.get_background_task(world.shell.member, failed)
    assert (shown.state, shown.result, shown.failure) == (TaskState.FINISHED, "PACHA 1.1", None)
    assert world.downloads() == [TaskState.FINISHED]
    assert world.shell.service.get_update_offer(world.shell.member).background_work_running == 0


def test_the_next_look_after_a_retried_download_lists_no_second_task_and_copies_nothing_more(
    world: _World,
) -> None:
    failed = _let_the_first_copy_fail(world)
    world.shell.service.retry_task(world.shell.member, failed)
    let_the_copies_end(world.parts)
    copies = list(world.files.copies)

    world.shell.service.download_new_version(world.shell.member)
    let_the_copies_end(world.parts)

    assert world.downloads() == [TaskState.FINISHED]
    assert world.files.copies == copies


def test_a_cancel_after_the_retry_stops_the_new_copy_and_ends_the_task_cancelled(
    world: _World,
) -> None:
    failed = _let_the_first_copy_fail(world)
    world.files.began.clear()
    world.files.hold = threading.Event()
    world.shell.service.retry_task(world.shell.member, failed)
    assert world.files.began.wait(COPY_SECONDS)

    world.shell.service.cancel_task(world.shell.member, failed)
    world.files.hold.set()
    let_the_copies_end(world.parts)

    shown = world.shell.service.get_background_task(world.shell.member, failed)
    assert shown.state is TaskState.CANCELLED
    assert world.downloads() == [TaskState.CANCELLED]
    assert world.shell.service.get_update_offer(world.shell.member).background_work_running == 0


def test_a_look_after_a_failed_download_runs_the_same_task_again_from_its_first_byte(
    world: _World,
) -> None:
    failed = _let_the_first_copy_fail(world)
    world.files.began.clear()
    world.files.hold = threading.Event()

    world.shell.service.download_new_version(world.shell.member)
    assert world.files.began.wait(COPY_SECONDS)
    world.parts.downloads.deliver()  # The clock's beat, which alone writes a running copy's bytes.
    running = world.shell.service.get_background_task(world.shell.member, failed)
    world.files.hold.set()
    let_the_copies_end(world.parts)

    # The failed copy had reached 16 bytes; a count that fell back to one chunk shows that the
    # task started again from its first unit.
    assert (running.state, running.failure, running.units_done) == (
        TaskState.RUNNING,
        None,
        world.files.chunk,
    )
    assert world.downloads() == [TaskState.FINISHED]


def test_a_download_that_a_power_cut_left_running_runs_again_at_the_next_look(
    world: _World,
) -> None:
    left = _left_running_by_a_power_cut(world)
    before = world.shell.service.get_update_offer(world.shell.member).background_work_running

    world.shell.service.download_new_version(world.shell.member)
    let_the_copies_end(world.parts)

    shown = world.shell.service.get_background_task(world.shell.member, left)
    assert (before, shown.state, shown.result) == (1, TaskState.FINISHED, "PACHA 1.1")
    assert world.downloads() == [TaskState.FINISHED]
    assert world.shell.service.get_update_offer(world.shell.member).background_work_running == 0


def test_a_cancel_that_a_power_cut_left_unfinished_ends_the_task_cancelled_at_the_next_look(
    world: _World,
) -> None:
    left = _left_running_by_a_power_cut(world)
    world.shell.service.cancel_task(world.shell.member, left)

    world.shell.service.download_new_version(world.shell.member)

    shown = world.shell.service.get_background_task(world.shell.member, left)
    assert shown.state is TaskState.CANCELLED
    assert world.files.copies == []
    assert world.shell.service.get_update_offer(world.shell.member).background_work_running == 0


def test_a_retry_before_the_first_look_of_a_start_waits_for_that_look(world: _World) -> None:
    failed = _let_the_first_copy_fail(world)
    restarted = real_parts(world.files, world.key, world.shell.work, world.updates, FakeOutbox())
    world.shell.use_releases(restarted)

    world.shell.service.retry_task(world.shell.member, failed)
    copies_at_the_retry = list(world.files.copies)
    world.shell.service.download_new_version(world.shell.member)
    let_the_copies_end(restarted)

    shown = world.shell.service.get_background_task(world.shell.member, failed)
    assert copies_at_the_retry == ["pacha-1.1.installer"]
    assert world.files.copies == ["pacha-1.1.installer"] * 2
    assert (shown.state, world.downloads()) == (TaskState.FINISHED, [TaskState.FINISHED])
    restarted.downloads.close()


def test_a_retry_of_another_task_starts_no_copy_of_a_version(world: _World) -> None:
    _let_the_first_copy_fail(world)
    photos = world.shell.start(TaskKind.DOWNLOAD)
    photos.fail("NotDownloaded")
    copies = list(world.files.copies)

    world.shell.service.retry_task(world.shell.member, photos.task)

    assert world.files.copies == copies


def test_a_look_for_a_newer_version_waits_while_the_copy_of_the_older_one_runs(
    world: _World, held: threading.Event
) -> None:
    world.shell.service.download_new_version(world.shell.member)
    assert world.files.began.wait(COPY_SECONDS)
    world.files.add(release("1.2", package=bytes(100)))

    world.shell.service.download_new_version(world.shell.member)
    held.set()
    let_the_copies_end(world.parts)

    assert world.files.copies == ["pacha-1.1.installer"]
    assert world.downloads() == [TaskState.FINISHED]


def test_a_newer_version_after_a_finished_download_runs_the_same_task_for_that_version(
    world: _World,
) -> None:
    world.shell.service.download_new_version(world.shell.member)
    let_the_copies_end(world.parts)
    world.files.add(release("1.2", package=bytes(100)))
    world.files.began.clear()
    world.files.hold = threading.Event()

    world.shell.service.download_new_version(world.shell.member)
    assert world.files.began.wait(COPY_SECONDS)
    (running,) = world.shell.service.list_background_tasks(world.shell.member)
    world.files.hold.set()
    let_the_copies_end(world.parts)

    (shown,) = world.shell.service.list_background_tasks(world.shell.member)
    assert world.files.copies == ["pacha-1.1.installer", "pacha-1.2.installer"]
    # The task of the finished 1.1 shows no result while it brings 1.2.
    assert (running.task, running.state, running.result) == (
        VERSION_DOWNLOAD,
        TaskState.RUNNING,
        None,
    )
    assert (shown.task, shown.state, shown.result) == (
        VERSION_DOWNLOAD,
        TaskState.FINISHED,
        "PACHA 1.2",
    )
