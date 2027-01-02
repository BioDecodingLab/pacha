"""Freeing space notes what it removed and kept, and the queries read it back (UC-41).

Each test arranges a small deployment whose files lie on this computer, are backed up and whole in
the fake cloud store, then frees it through the real service. The result and the task in the list
of background work come from the notes that the run keeps in Media's own file (QF1 to QF3, QF5 and
QF6 in docs/design/media.md). A freeing and its preview ask about their files a number of times
that does not grow with the files (QF7).
"""

import dataclasses
import functools
from collections.abc import Callable, Collection, Iterator, Mapping
from pathlib import Path

import peewee
import pytest

from pacha.desktop_shell.domain import BackgroundTask
from pacha.local_api.media_stores import SignedInMediaCloud
from pacha.media import freeing_rows
from pacha.media.adapters import recorded_paths
from pacha.media.service import MediaService
from pacha.media.tables import VerifiedCopyRow
from pacha.shared_kernel.dtos import FreeSpaceResult, SharedFolder
from pacha.shared_kernel.enumerations import (
    FolderKind,
    FreeSpaceInterruption,
    KeptReason,
    TaskKind,
    TaskState,
)
from pacha.shared_kernel.identifiers import BatchCode, ComputerKeyId, MediaId, TaskId
from pacha.synchronisation.exchange_sources import FolderList
from pacha.synchronisation.ports import CloudStoreError
from tests.support.freeing_season import FreedSeason, arrange_season_to_free
from tests.support.media_world import KEY
from tests.support.restores import RestoreScene, restore_scene_in

_FILES = 6
_SIZE = 100
_GPS = 2
_BATCH = BatchCode("RIO03-0625-a71f")
_FEW, _MANY = 3, 30


class PowerCut(BaseException):
    """The computer goes off in the middle of a removal, so no handler of the core runs."""


@pytest.fixture(name="season")
def fixture_season(tmp_path: Path) -> Iterator[tuple[RestoreScene, FreedSeason]]:
    """Give a backed-up deployment of six files, two with GPS, whole in the cloud store."""
    with restore_scene_in(tmp_path) as scene:
        scene.back_up()
        yield (
            scene,
            arrange_season_to_free(
                scene, label="RIO03_R1", files=_FILES, size=_SIZE, with_gps=_GPS
            ),
        )


def _free(scene: RestoreScene, *seasons: FreedSeason) -> None:
    world = scene.world
    world.service.free_space(
        world.coordinator, ComputerKeyId(KEY), {season.deployment for season in seasons}
    )


def _free_until_the_power_goes(
    scene: RestoreScene, *seasons: FreedSeason, removals: int, after_removal: bool
) -> None:
    """Free the seasons, and let the power go off at the file after ``removals`` removals.

    The power goes off before the next removal, or, with ``after_removal``, right after the last
    one and before its note. PACHA then opens again and lists the interrupted task (UC-50 V3.1).
    """
    world = scene.world
    original = world.store.remove_file
    removed: list[MediaId] = []

    def remove(medium: MediaId) -> None:
        if not after_removal and len(removed) == removals:
            raise PowerCut
        original(medium)
        removed.append(medium)
        if after_removal and len(removed) == removals:
            raise PowerCut

    world.store.remove_file = remove  # type: ignore[method-assign]  # The power goes off.
    with pytest.raises(PowerCut):
        _free(scene, *seasons)
    world.store.remove_file = original  # type: ignore[method-assign]  # The power is back.
    world.shell.service.recover_background_work(world.coordinator)
    world.service = MediaService(world.own, world.ports)


def _result(scene: RestoreScene) -> FreeSpaceResult:
    world = scene.world
    return world.service.get_free_space_result(world.coordinator, ComputerKeyId(KEY))


def _tasks(scene: RestoreScene) -> list[BackgroundTask]:
    return [task for task in scene.world.tasks() if task.kind is TaskKind.COPY_REMOVAL]


def _names(scene: RestoreScene, season: FreedSeason, media: list[MediaId]) -> list[str]:
    rows = {row.id: row.file_name for row in scene.world.card_media()}
    return sorted(rows[str(medium)] for medium in media if medium in season.media)


def test_no_freeing_gives_a_result_of_zeros(
    season: tuple[RestoreScene, FreedSeason],
) -> None:
    scene, _ = season

    assert _result(scene) == FreeSpaceResult(
        removed_files=0, files_still_here=0, space_freed=0, kept_files=(), interrupted_by=None
    )


def test_a_freeing_removes_every_file_that_passes_and_lists_one_finished_task(
    season: tuple[RestoreScene, FreedSeason],
) -> None:
    scene, freed = season

    _free(scene, freed)

    assert _result(scene) == FreeSpaceResult(
        removed_files=_FILES,
        files_still_here=0,
        space_freed=_FILES * _SIZE,
        kept_files=(),
        interrupted_by=None,
    )
    assert not any(scene.world.store.holds(medium) for medium in freed.media)
    [task] = _tasks(scene)
    assert task.state is TaskState.FINISHED


def test_a_file_that_fails_a_check_stays_with_its_reason_and_the_others_go(
    season: tuple[RestoreScene, FreedSeason],
) -> None:
    scene, freed = season
    world = scene.world
    unbacked, altered, stuck = list(freed.media)[2:5]
    with world.own.transaction():
        # pylint: disable-next=no-value-for-parameter  # Peewee's database_required fills it.
        peewee.ModelDelete(VerifiedCopyRow).where(VerifiedCopyRow.media == str(unbacked)).execute()
    world.cloud.restored[altered, FolderKind.SHARED_FOLDER] = b"altered in the cloud store"
    original = world.store.remove_file

    def refuse(medium: MediaId) -> None:
        if medium == stuck:
            message = "the system refuses to remove the file"
            raise PermissionError(message)
        original(medium)

    world.store.remove_file = refuse  # type: ignore[method-assign]  # The system refuses one file.

    _free(scene, freed)

    result = _result(scene)
    assert (result.removed_files, result.files_still_here, result.space_freed) == (
        _FILES - 3,
        3,
        (_FILES - 3) * _SIZE,
    )
    # The kept files come by name, so a result reads the same on every computer (QR10).
    assert [(kept.file_name, kept.reason) for kept in result.kept_files] == [
        (_names(scene, freed, [unbacked])[0], KeptReason.BACKUP_ON_LOST_PLACE),
        (_names(scene, freed, [altered])[0], KeptReason.CLOUD_COPY_FAILS_FINGERPRINT),
        (_names(scene, freed, [stuck])[0], KeptReason.COULD_NOT_BE_REMOVED),
    ]
    assert result.interrupted_by is None
    assert all(world.store.holds(medium) for medium in (unbacked, altered, stuck))


def test_a_kept_file_stays_kept_in_the_result_when_it_leaves_the_computer_later(
    season: tuple[RestoreScene, FreedSeason],
) -> None:
    scene, freed = season
    world = scene.world
    unbacked = list(freed.media)[2]
    with world.own.transaction():
        # pylint: disable-next=no-value-for-parameter  # Peewee's database_required fills it.
        peewee.ModelDelete(VerifiedCopyRow).where(VerifiedCopyRow.media == str(unbacked)).execute()
    _free(scene, freed)

    world.store.remove_file(unbacked)

    # Only a waiting file counts as removed when the store lacks it; a kept file keeps its reason.
    result = _result(scene)
    assert [(kept.file_name, kept.reason) for kept in result.kept_files] == [
        (_names(scene, freed, [unbacked])[0], KeptReason.BACKUP_ON_LOST_PLACE)
    ]
    assert (result.removed_files, result.files_still_here) == (_FILES - 1, 1)


def test_a_connection_that_drops_keeps_the_files_not_reached_with_that_reason(
    season: tuple[RestoreScene, FreedSeason],
) -> None:
    scene, freed = season
    world = scene.world
    original = world.cloud.hash_of
    asked: list[MediaId] = []

    def hash_of(medium: MediaId, folder: FolderKind) -> str:
        if len(asked) == 4:
            message = "the connection dropped"
            raise ConnectionError(message)
        asked.append(medium)
        return original(medium, folder)

    world.cloud.hash_of = hash_of  # type: ignore[method-assign]  # The connection drops at file 5.

    with pytest.raises(ConnectionError):
        _free(scene, freed)

    result = _result(scene)
    assert (result.removed_files, result.files_still_here) == (4, 2)
    assert {kept.reason for kept in result.kept_files} == {KeptReason.NO_CONNECTION}
    assert len(result.kept_files) == 2
    assert result.interrupted_by is FreeSpaceInterruption.CONNECTION_DROPPED
    [task] = _tasks(scene)
    assert task.state is TaskState.FAILED


def test_a_power_cut_shows_the_count_and_a_retry_goes_on_with_the_same_task(
    season: tuple[RestoreScene, FreedSeason],
) -> None:
    scene, freed = season
    world = scene.world
    original = world.store.remove_file
    removed: list[MediaId] = []

    def cut_at_the_fourth(medium: MediaId) -> None:
        if len(removed) == 3:
            raise PowerCut
        original(medium)
        removed.append(medium)

    world.store.remove_file = cut_at_the_fourth  # type: ignore[method-assign]  # The power goes off.
    with pytest.raises(PowerCut):
        _free(scene, freed)
    world.store.remove_file = original  # type: ignore[method-assign]  # The power is back.

    world.shell.service.recover_background_work(world.coordinator)
    world.service = MediaService(world.own, world.ports)
    cut = _result(scene)
    [task] = _tasks(scene)
    assert task.state is TaskState.INTERRUPTED

    world.shell.service.retry_task(world.coordinator, task.task)
    _free(scene, freed)

    assert cut.interrupted_by is FreeSpaceInterruption.COMPUTER_WENT_OFF
    assert (cut.removed_files, cut.files_still_here, cut.kept_files) == (3, 3, ())
    done = _result(scene)
    assert (done.removed_files, done.files_still_here, done.interrupted_by) == (_FILES, 0, None)
    [again] = _tasks(scene)
    assert (again.task, again.state) == (task.task, TaskState.FINISHED)


def test_a_power_cut_after_a_removal_and_before_its_note_still_counts_the_file_as_removed(
    season: tuple[RestoreScene, FreedSeason],
) -> None:
    scene, freed = season
    world = scene.world
    _free_until_the_power_goes(scene, freed, removals=4, after_removal=True)
    cut = _result(scene)
    [task] = _tasks(scene)

    world.shell.service.retry_task(world.coordinator, task.task)
    _free(scene, freed)

    # The fourth file left the computer before the cut, so the result counts it at once, and the
    # retry counts it as one of the task's six units, not again (UC-41 E6.1).
    assert (cut.removed_files, cut.files_still_here, cut.space_freed) == (4, 2, 4 * _SIZE)
    done = _result(scene)
    assert (done.removed_files, done.files_still_here, done.space_freed) == (
        _FILES,
        0,
        _FILES * _SIZE,
    )
    [again] = _tasks(scene)
    assert (again.progress.units_done, again.progress.units_total) == (_FILES, _FILES)


def test_a_retry_counts_each_file_once_and_takes_in_a_file_that_the_cut_run_never_noted(
    season: tuple[RestoreScene, FreedSeason],
) -> None:
    scene, freed = season
    world = scene.world
    unbacked = next(iter(freed.media))
    with world.own.transaction():
        # pylint: disable-next=no-value-for-parameter  # Peewee's database_required fills it.
        peewee.ModelDelete(VerifiedCopyRow).where(VerifiedCopyRow.media == str(unbacked)).execute()
    _free_until_the_power_goes(scene, freed, removals=3, after_removal=False)
    [task] = _tasks(scene)
    # A second deployment reaches the retry, so the cut run never noted its three files.
    extra = arrange_season_to_free(scene, label="RIO04_R1", files=3, size=_SIZE, with_gps=0)

    world.shell.service.retry_task(world.coordinator, task.task)
    _free(scene, freed, extra)

    # The first file was kept before the cut and fails the same check again. The task counts six
    # files of the run and three new ones, nine units in all (UC-41 E6, E8.2).
    [again] = _tasks(scene)
    assert (again.progress.units_done, again.progress.units_total) == (_FILES + 3, _FILES + 3)
    result = _result(scene)
    assert [(kept.file_name, kept.reason) for kept in result.kept_files] == [
        (_names(scene, freed, [unbacked])[0], KeptReason.BACKUP_ON_LOST_PLACE)
    ]
    assert (result.removed_files, result.files_still_here, result.space_freed) == (
        _FILES + 3 - 1,
        1,
        (_FILES + 3 - 1) * _SIZE,
    )
    assert not any(world.store.holds(medium) for medium in extra.media)


def test_a_retry_tries_again_the_files_that_the_cut_run_kept(
    season: tuple[RestoreScene, FreedSeason],
) -> None:
    scene, freed = season
    world = scene.world
    altered, stuck = list(freed.media)[2:4]
    whole = world.cloud.restored[altered, FolderKind.SHARED_FOLDER]
    world.cloud.restored[altered, FolderKind.SHARED_FOLDER] = b"altered in the cloud store"
    original = world.store.remove_file

    def refuse(medium: MediaId) -> None:
        if medium == stuck:
            message = "another program holds the file"
            raise PermissionError(message)
        original(medium)

    world.store.remove_file = refuse  # type: ignore[method-assign]  # The system refuses one file.
    _free_until_the_power_goes(scene, freed, removals=3, after_removal=False)
    [task] = _tasks(scene)
    world.cloud.restored[altered, FolderKind.SHARED_FOLDER] = whole
    world.store.remove_file = original  # type: ignore[method-assign]  # The program let go.

    world.shell.service.retry_task(world.coordinator, task.task)
    _free(scene, freed)

    # The task counted five units before the cut, two of them the kept files, which the retry
    # takes again without reporting fewer units (UC-41 E8.2).
    assert _result(scene) == FreeSpaceResult(
        removed_files=_FILES,
        files_still_here=0,
        space_freed=_FILES * _SIZE,
        kept_files=(),
        interrupted_by=None,
    )
    [again] = _tasks(scene)
    assert (again.progress.units_done, again.progress.units_total) == (_FILES, _FILES)


def test_a_retry_frees_again_a_removed_file_that_came_back(
    season: tuple[RestoreScene, FreedSeason],
) -> None:
    scene, freed = season
    world = scene.world
    _free_until_the_power_goes(scene, freed, removals=3, after_removal=False)
    [task] = _tasks(scene)
    returned = next(iter(freed.media))
    # A batch that the coordinator takes brings the file of its sequence back (UC-01 main.4).
    world.store.receive_file(returned, b"back from the cloud store")

    world.shell.service.retry_task(world.coordinator, task.task)
    _free(scene, freed)

    assert not world.store.holds(returned)
    result = _result(scene)
    assert (result.removed_files, result.files_still_here) == (_FILES, 0)


def test_a_kept_file_that_left_the_computer_before_a_retry_counts_as_removed(
    season: tuple[RestoreScene, FreedSeason],
) -> None:
    scene, freed = season
    world = scene.world
    unbacked = list(freed.media)[2]
    with world.own.transaction():
        # pylint: disable-next=no-value-for-parameter  # Peewee's database_required fills it.
        peewee.ModelDelete(VerifiedCopyRow).where(VerifiedCopyRow.media == str(unbacked)).execute()
    _free_until_the_power_goes(scene, freed, removals=3, after_removal=False)
    [task] = _tasks(scene)
    world.store.remove_file(unbacked)

    world.shell.service.retry_task(world.coordinator, task.task)
    _free(scene, freed)

    result = _result(scene)
    assert (result.removed_files, result.files_still_here, result.kept_files) == (_FILES, 0, ())


def test_a_retry_after_a_cut_at_the_last_file_shows_every_unit_of_its_task(
    season: tuple[RestoreScene, FreedSeason],
) -> None:
    scene, freed = season
    world = scene.world
    _free_until_the_power_goes(scene, freed, removals=_FILES, after_removal=True)
    [task] = _tasks(scene)

    world.shell.service.retry_task(world.coordinator, task.task)
    _free(scene, freed)

    [again] = _tasks(scene)
    assert (again.state, again.progress.units_done, again.progress.units_total) == (
        TaskState.FINISHED,
        _FILES,
        _FILES,
    )


def test_a_call_that_leaves_out_a_deployment_with_files_here_is_a_new_freeing(
    season: tuple[RestoreScene, FreedSeason],
) -> None:
    scene, freed = season
    world = scene.world
    extra = arrange_season_to_free(scene, label="RIO04_R1", files=2, size=_SIZE, with_gps=0)
    _free_until_the_power_goes(scene, freed, extra, removals=3, after_removal=False)
    [cut] = _tasks(scene)

    _free(scene, extra)

    # The call left out a deployment with files here, so the cut run still waits.
    states = {task.task: task.state for task in _tasks(scene)}
    assert len(states) == 2
    assert states[cut.task] is TaskState.INTERRUPTED

    world.shell.service.retry_task(world.coordinator, cut.task)
    _free(scene, freed)

    # The other deployment has no file left, so the retry need not name it (UC-41 E4.1).
    done = {task.task: task.state for task in _tasks(scene)}
    assert done == dict.fromkeys(states, TaskState.FINISHED)
    result = _result(scene)
    assert (result.removed_files, result.files_still_here) == (_FILES + 2, 0)


def test_a_retry_names_only_the_deployment_that_still_has_files_here(
    season: tuple[RestoreScene, FreedSeason],
) -> None:
    scene, freed = season
    world = scene.world
    extra = arrange_season_to_free(scene, label="RIO04_R1", files=2, size=_SIZE, with_gps=0)
    # free_space takes the deployments in the order of their identifiers, so the cut falls after
    # the whole first deployment and one file of the second.
    first, second = sorted((freed, extra), key=lambda season: str(season.deployment))
    _free_until_the_power_goes(
        scene, first, second, removals=len(first.media) + 1, after_removal=False
    )
    [cut] = _tasks(scene)

    world.shell.service.retry_task(world.coordinator, cut.task)
    _free(scene, second)

    # The first deployment has no file left, so the screen no longer offers it (UC-41 E4.1, E6.2).
    [again] = _tasks(scene)
    assert (again.task, again.state) == (cut.task, TaskState.FINISHED)
    assert (again.progress.units_done, again.progress.units_total) == (_FILES + 2, _FILES + 2)
    result = _result(scene)
    assert (result.removed_files, result.files_still_here) == (_FILES + 2, 0)


def test_a_freeing_of_another_deployment_leaves_alone_a_cut_run_with_no_file_here(
    season: tuple[RestoreScene, FreedSeason],
) -> None:
    scene, freed = season
    _free_until_the_power_goes(scene, freed, removals=_FILES, after_removal=True)
    [cut] = _tasks(scene)
    extra = arrange_season_to_free(scene, label="RIO04_R1", files=2, size=_SIZE, with_gps=0)

    _free(scene, extra)

    states = {task.task: task.state for task in _tasks(scene)}
    assert len(states) == 2
    assert states[cut.task] is TaskState.INTERRUPTED
    assert _result(scene).removed_files == 2


def test_a_call_that_can_take_up_two_cut_runs_takes_the_latest(
    season: tuple[RestoreScene, FreedSeason],
) -> None:
    scene, freed = season
    extra = arrange_season_to_free(scene, label="RIO04_R1", files=2, size=_SIZE, with_gps=0)
    _free_until_the_power_goes(scene, freed, removals=3, after_removal=False)
    [older] = _tasks(scene)
    _free_until_the_power_goes(scene, extra, removals=1, after_removal=False)
    [newer] = [task for task in _tasks(scene) if task.task != older.task]

    _free(scene, freed, extra)

    # The result showed the latest run as cut, so that run is the one that goes on (UC-41 E6.1).
    states = {task.task: task.state for task in _tasks(scene)}
    assert states == {older.task: TaskState.INTERRUPTED, newer.task: TaskState.FINISHED}


def test_a_freeing_after_a_dismissed_one_lists_a_task_of_its_own(
    season: tuple[RestoreScene, FreedSeason],
) -> None:
    scene, freed = season
    world = scene.world
    _free_until_the_power_goes(scene, freed, removals=3, after_removal=False)
    [cut] = _tasks(scene)
    world.shell.service.dismiss_task(world.coordinator, cut.task)

    _free(scene, freed)

    # The dismissed task keeps its three units, and the new one counts the files left (UC-50 V4.2).
    tasks = {
        task.task: (task.state, task.progress.units_done, task.progress.units_total)
        for task in _tasks(scene)
    }
    assert tasks.pop(cut.task) == (TaskState.CANCELLED, 3, _FILES)
    assert list(tasks.values()) == [(TaskState.FINISHED, 3, 3)]
    assert _result(scene).removed_files == 3


def _dismiss(scene: RestoreScene, task: TaskId) -> None:
    scene.world.shell.service.dismiss_task(scene.world.coordinator, task)


def _drop_from_the_list(scene: RestoreScene, task: TaskId) -> None:
    with scene.world.shell.own.transaction() as connection:
        connection.execute("DELETE FROM background_task WHERE id = ?", (str(task),))


@pytest.mark.parametrize("give_up", [_dismiss, _drop_from_the_list])
def test_a_retry_finds_its_run_behind_a_newer_one_with_no_task_to_go_on_with(
    season: tuple[RestoreScene, FreedSeason], give_up: Callable[[RestoreScene, TaskId], None]
) -> None:
    scene, freed = season
    world = scene.world
    extra = arrange_season_to_free(scene, label="RIO04_R1", files=2, size=_SIZE, with_gps=0)
    _free_until_the_power_goes(scene, freed, extra, removals=1, after_removal=False)
    [older] = _tasks(scene)
    _free_until_the_power_goes(scene, extra, removals=0, after_removal=False)
    [newer] = [task for task in _tasks(scene) if task.task != older.task]
    give_up(scene, newer.task)

    world.shell.service.retry_task(world.coordinator, older.task)
    _free(scene, freed, extra)

    states = {task.task: task.state for task in _tasks(scene)}
    assert states[older.task] is TaskState.FINISHED
    assert set(states) <= {older.task, newer.task}


def test_a_retry_that_the_connection_cuts_keeps_every_file_it_did_not_reach(
    season: tuple[RestoreScene, FreedSeason],
) -> None:
    scene, freed = season
    world = scene.world
    _free_until_the_power_goes(scene, freed, removals=3, after_removal=False)
    [task] = _tasks(scene)
    world.store.receive_file(next(iter(freed.media)), b"back from the cloud store")

    def offline(medium: MediaId, folder: FolderKind) -> str:
        del medium, folder
        message = "this computer has no connection"
        raise ConnectionError(message)

    world.cloud.hash_of = offline  # type: ignore[method-assign]  # The connection is missing.
    world.shell.service.retry_task(world.coordinator, task.task)

    with pytest.raises(ConnectionError):
        _free(scene, freed)

    # The file that came back lies here again, so it counts as kept and no longer as removed.
    result = _result(scene)
    assert (result.removed_files, result.files_still_here) == (2, 4)
    assert [kept.reason for kept in result.kept_files] == [KeptReason.NO_CONNECTION] * 4


def test_a_retry_finds_its_run_behind_another_that_a_power_cut_also_stopped(
    season: tuple[RestoreScene, FreedSeason],
) -> None:
    scene, freed = season
    world = scene.world
    extra = arrange_season_to_free(scene, label="RIO04_R1", files=2, size=_SIZE, with_gps=0)
    _free_until_the_power_goes(scene, freed, removals=3, after_removal=False)
    [first] = _tasks(scene)
    _free_until_the_power_goes(scene, extra, removals=1, after_removal=False)

    world.shell.service.retry_task(world.coordinator, first.task)
    _free(scene, freed)

    states = {task.task: task.state for task in _tasks(scene)}
    assert len(states) == 2
    assert states[first.task] is TaskState.FINISHED


def test_the_preview_counts_what_would_go_and_what_holds_a_deployment_back(
    season: tuple[RestoreScene, FreedSeason],
) -> None:
    scene, freed = season
    world = scene.world
    unbacked = list(freed.media)[1:3]
    altered = list(freed.media)[3:5]
    with world.own.transaction():
        # pylint: disable-next=no-value-for-parameter  # Peewee's database_required fills it.
        peewee.ModelDelete(VerifiedCopyRow).where(
            VerifiedCopyRow.media.in_([str(m) for m in unbacked])
        ).execute()
    for medium in altered:
        world.cloud.restored[medium, FolderKind.SHARED_FOLDER] = b"altered in the cloud store"
    world.store.remove_file(list(freed.media)[5])
    world.queries.batches_here = (_BATCH,)
    world.queries.versions = ("sierra-2026-v1",)
    world.queries.runs = ("MegaDetector v6 large",)

    [preview] = world.service.list_free_space_previews(
        world.coordinator, ComputerKeyId(KEY), {freed.deployment}
    )

    assert (preview.deployment, preview.files_here, preview.size_here) == (
        freed.deployment,
        _FILES - 1,
        (_FILES - 1) * _SIZE,
    )
    # Each list comes by file name, so two coordinators read the same list (QR10).
    assert preview.files_without_verified_backup == tuple(_names(scene, freed, unbacked))
    assert preview.files_without_whole_cloud_copy == tuple(_names(scene, freed, altered))
    assert (preview.open_batches_here, preview.dataset_versions, preview.runs_reading) == (
        (_BATCH,),
        ("sierra-2026-v1",),
        ("MegaDetector v6 large",),
    )
    held = frozenset(medium for medium in freed.media if world.store.holds(medium))
    assert world.queries.asked["batches"] == (held, world.coordinator)
    assert world.queries.asked["versions"] == held
    assert world.queries.asked["runs"] == (held, ComputerKeyId(KEY))


def test_the_previews_come_in_the_order_of_the_deployments_identifiers(
    season: tuple[RestoreScene, FreedSeason],
) -> None:
    scene, freed = season
    world = scene.world
    other = arrange_season_to_free(scene, label="RIO04_R1", files=2, size=_SIZE, with_gps=0)

    previews = world.service.list_free_space_previews(
        world.coordinator, ComputerKeyId(KEY), {freed.deployment, other.deployment}
    )

    # A result in one order on every computer lets two coordinators compare their screens (QR10).
    assert [(preview.deployment, preview.files_here) for preview in previews] == sorted(
        [(freed.deployment, _FILES), (other.deployment, 2)], key=lambda pair: str(pair[0])
    )


def test_the_preview_checks_a_photo_with_gps_against_its_original_in_the_coordinators_folder(
    season: tuple[RestoreScene, FreedSeason],
) -> None:
    scene, freed = season
    world = scene.world
    original = world.cloud.hash_of
    checked: list[tuple[MediaId, FolderKind]] = []

    def hash_of(medium: MediaId, folder: FolderKind) -> str:
        checked.append((medium, folder))
        return original(medium, folder)

    world.cloud.hash_of = hash_of  # type: ignore[method-assign]  # The scene keeps what it asks.

    world.service.list_free_space_previews(
        world.coordinator, ComputerKeyId(KEY), {freed.deployment}
    )

    assert sorted(checked, key=str) == sorted(freed.media.items(), key=str)
    gps = list(freed.media)[:_GPS]
    assert {folder for medium, folder in checked if medium in gps} == {
        FolderKind.COORDINATORS_FOLDER
    }


def test_the_preview_of_a_computer_without_a_connection_is_refused(
    season: tuple[RestoreScene, FreedSeason],
) -> None:
    scene, freed = season
    world = scene.world

    def offline(medium: MediaId, folder: FolderKind) -> str:
        del medium, folder
        message = "this computer has no connection"
        raise ConnectionError(message)

    world.cloud.hash_of = offline  # type: ignore[method-assign]  # The connection is missing.

    with pytest.raises(ConnectionError):
        world.service.list_free_space_previews(
            world.coordinator, ComputerKeyId(KEY), {freed.deployment}
        )

    # The refusal changed nothing: every file stays here.
    assert all(world.store.holds(medium) for medium in freed.media)


def test_a_freeing_after_a_finished_one_lists_a_task_of_its_own(
    season: tuple[RestoreScene, FreedSeason],
) -> None:
    scene, freed = season
    _free(scene, freed)

    _free(scene, freed)

    assert [task.state for task in _tasks(scene)] == [TaskState.FINISHED, TaskState.FINISHED]
    # The second run found no file on this computer, so its result counts none (UC-41 E4).
    assert _result(scene).removed_files == 0


@dataclasses.dataclass(frozen=True)
class _Questions:
    """What one operation asked about its files.

    Attributes:
        lookups: The calls of held_among. The store's holds calls it too, so a question for
            each file counts once for each file.
        copy_reads: The statements that read the table of verified copies.
    """

    lookups: int
    copy_reads: int


@pytest.fixture(name="few_and_many")
def fixture_few_and_many(tmp_path: Path) -> Iterator[tuple[RestoreScene, list[FreedSeason]]]:
    """Give a deployment of 3 files and one of 30, each backed up and whole in the cloud store."""
    with restore_scene_in(tmp_path) as scene:
        scene.back_up()
        yield (
            scene,
            [
                arrange_season_to_free(scene, label=label, files=files, size=_SIZE, with_gps=0)
                for label, files in (("RIO05_R1", _FEW), ("RIO07_R1", _MANY))
            ],
        )


def _questions_of(
    scene: RestoreScene, monkeypatch: pytest.MonkeyPatch, operation: Callable[[], object]
) -> _Questions:
    """Count what an operation asks the store and Media's file about the files."""
    store = scene.world.store
    held_among = store.held_among
    lookups: list[Collection[MediaId]] = []
    statements: list[str] = []

    def counted(media: Collection[MediaId]) -> frozenset[MediaId]:
        lookups.append(media)
        return held_among(media)

    with scene.world.own.transaction() as connection:
        connection.set_trace_callback(statements.append)
    statements.clear()
    with monkeypatch.context() as patch:
        patch.setattr(store, "held_among", counted)
        operation()
    connection.set_trace_callback(None)
    return _Questions(len(lookups), sum('"verified_copy"' in each for each in statements))


def test_a_freeing_asks_once_about_its_files_however_many_they_are(
    few_and_many: tuple[RestoreScene, list[FreedSeason]], monkeypatch: pytest.MonkeyPatch
) -> None:
    scene, seasons = few_and_many

    asked = [
        _questions_of(scene, monkeypatch, functools.partial(_free, scene, season))
        for season in seasons
    ]

    assert asked == [_Questions(lookups=1, copy_reads=1)] * 2


def test_a_freeing_that_takes_up_a_cut_run_asks_as_often_for_30_files_as_for_3(
    few_and_many: tuple[RestoreScene, list[FreedSeason]], monkeypatch: pytest.MonkeyPatch
) -> None:
    scene, seasons = few_and_many
    asked: list[_Questions] = []
    for season in seasons:
        _free_until_the_power_goes(scene, season, removals=1, after_removal=False)
        [cut] = [task for task in _tasks(scene) if task.state is TaskState.INTERRUPTED]
        scene.world.shell.service.retry_task(scene.world.coordinator, cut.task)

        asked.append(_questions_of(scene, monkeypatch, functools.partial(_free, scene, season)))

    # The call asks about its files, about the cut run's files elsewhere and about its noted files.
    assert asked == [_Questions(lookups=3, copy_reads=1)] * 2


def test_the_result_of_a_cut_run_asks_once_about_its_waiting_files(
    few_and_many: tuple[RestoreScene, list[FreedSeason]], monkeypatch: pytest.MonkeyPatch
) -> None:
    scene, seasons = few_and_many
    asked: list[_Questions] = []
    for season in seasons:
        _free_until_the_power_goes(scene, season, removals=1, after_removal=False)

        asked.append(_questions_of(scene, monkeypatch, functools.partial(_result, scene)))

    assert asked == [_Questions(lookups=1, copy_reads=0)] * 2


def test_the_previews_ask_once_for_each_deployment(
    few_and_many: tuple[RestoreScene, list[FreedSeason]], monkeypatch: pytest.MonkeyPatch
) -> None:
    scene, seasons = few_and_many
    world = scene.world
    preview = functools.partial(
        world.service.list_free_space_previews, world.coordinator, ComputerKeyId(KEY)
    )

    asked = [
        _questions_of(scene, monkeypatch, functools.partial(preview, {season.deployment}))
        for season in seasons
    ]
    both = _questions_of(
        scene, monkeypatch, functools.partial(preview, {season.deployment for season in seasons})
    )

    assert asked == [_Questions(lookups=1, copy_reads=1)] * 2
    assert both == _Questions(lookups=2, copy_reads=2)


def test_a_retry_counts_every_file_that_left_when_they_fill_more_than_one_update(
    season: tuple[RestoreScene, FreedSeason], monkeypatch: pytest.MonkeyPatch
) -> None:
    scene, freed = season
    world = scene.world
    monkeypatch.setattr(freeing_rows, "_CHUNK", 2)
    refused: list[MediaId] = []

    def refuse_five_and_go_off(medium: MediaId) -> None:
        if len(refused) == _FILES - 1:
            raise PowerCut
        refused.append(medium)
        raise PermissionError(medium)

    with monkeypatch.context() as patch:
        patch.setattr(world.store, "remove_file", refuse_five_and_go_off)
        with pytest.raises(PowerCut):
            _free(scene, freed)
    # The five files that the run noted as kept leave the computer while PACHA is closed.
    for medium in refused:
        world.store.remove_file(medium)
    world.shell.service.recover_background_work(world.coordinator)
    world.service = MediaService(world.own, world.ports)
    [task] = _tasks(scene)
    world.shell.service.retry_task(world.coordinator, task.task)

    _free(scene, freed)

    done = _result(scene)
    assert (done.removed_files, done.files_still_here, done.kept_files) == (_FILES, 0, ())


class _SilentAtHashes:
    """rclone over a store that lists each file, then fails while it gives the file's hash."""

    address = "http://127.0.0.1:9/"

    def rclone_name(self, path: str) -> tuple["_SilentAtHashes", str]:
        """Give itself and an invented name of a folder."""
        return self, f"invented-drive:{path}"

    def call(self, command: str, params: Mapping[str, object]) -> dict[str, object]:
        """Find every file, and fail at every other command."""
        if command == "operations/stat":
            return {"item": dict(params)}
        message = "the invented store does not give the hash"
        raise CloudStoreError(message)

    def upload(self, fs: str, folder: str, name: str, content: bytes) -> None:
        """Take no file, since a preview writes none."""
        raise NotImplementedError

    def download(self, fs: str, path: str) -> bytes:
        """Give no file, since this store gives hashes or nothing."""
        raise NotImplementedError


def test_a_preview_raises_the_503_error_when_the_store_fails_while_it_gives_a_hash(
    season: tuple[RestoreScene, FreedSeason],
) -> None:
    scene, freed = season
    world = scene.world
    folders = FolderList(
        tuple(SharedFolder(folder=name, shared_by="") for name in ("shared", "coordinators"))
    )
    cloud = SignedInMediaCloud(_SilentAtHashes(), folders, recorded_paths(world.own))
    service = MediaService(world.own, dataclasses.replace(world.ports, cloud=cloud))

    # The local API answers a CloudStoreError with 503 (UC-41 E7).
    with pytest.raises(CloudStoreError):
        service.list_free_space_previews(world.coordinator, ComputerKeyId(KEY), {freed.deployment})
