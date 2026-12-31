"""The removal of erased files goes past a file that stays, and its task says how it ended.

A coordinator's computer erased three invented photos of one card, and the fake store holds their
files until the removal takes them out (UC-10 V7.2). Each test refuses a file, silences the store
or closes the core, and reads what stays, and what the list of background work shows (UC-50 V1.1,
E1; GF14 and GF15 in docs/design/media.md).
"""

from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from pathlib import Path

import pytest

from pacha.desktop_shell.domain import BackgroundTask
from pacha.media import erased_files, file_changes
from pacha.media.erased_files import REMOVAL_WORK, ErasedFiles
from pacha.media.store_check import StoreCheck
from pacha.media.store_ports import StoredFile
from pacha.shared_kernel.enumerations import FileState, FolderKind, TaskKind, TaskState
from pacha.shared_kernel.identifiers import ComputerKeyId, MediaId
from tests.support.backup_places import FakeMediaCloud
from tests.support.media_upload import BusyApart, DeferredApart
from tests.support.restores import GPS_PHOTO, restore_scene_in
from tests.support.store_check import COORDINATORS, SHARED, StoreScene, name_in_store

FIRST, PLAIN = "IMG_0001.JPG", "IMG_0002.JPG"
OTHER_KEY = ComputerKeyId("d" * 64)
PHOTOS = (FIRST, PLAIN, GPS_PHOTO)


@dataclass
class _Store:
    """The fake store behind a provider that refuses some files, as a locked one does.

    Attributes:
        cloud: The store that holds the files.
        refused: The files that the provider does not delete, each as its folder and its name.
        refusal: The error of a refused file: the provider's own, or that of a folder that this
            computer does not reach (D-354).
        fault: What a call raises instead, when this computer's program fails.
        control_fault: What the question whether the store answers raises, when the control
            behind the store is silent too.
        tried: Each file that the removal asked to delete, in order.
        hashed: Each file whose SHA-256 the removal asked for, in order.
    """

    cloud: FakeMediaCloud
    refused: set[tuple[FolderKind, str]] = field(default_factory=set)
    refusal: type[OSError] = ConnectionError
    fault: Exception | None = None
    control_fault: Exception | None = None
    tried: list[tuple[FolderKind, str]] = field(default_factory=list)
    hashed: list[tuple[FolderKind, str]] = field(default_factory=list)

    def reachable(self) -> bool:
        if self.control_fault is not None:
            raise self.control_fault
        return self.cloud.reachable()

    def listing(self, folder: FolderKind) -> list[StoredFile]:
        return self.cloud.listing(folder)

    def sha256_of(self, folder: FolderKind, name: str) -> str | None:
        self.hashed.append((folder, name))
        return self.cloud.sha256_of(folder, name)

    def delete_file(self, folder: FolderKind, name: str) -> None:
        self.tried.append((folder, name))
        if self.fault is not None:
            raise self.fault
        if (folder, name) in self.refused:
            message = "the provider refuses this file"
            raise self.refusal(message)
        self.cloud.delete_file(folder, name)


@dataclass
class _ClosingApart(BusyApart):
    """Closes the core once it ran some steps, as a person who quits PACHA meanwhile does.

    Attributes:
        steps_left: How many steps the core still runs. Each medium whose files leave takes two:
            the read of where they lie, and the note that they are gone.
    """

    steps_left: int = 0

    def __post_init__(self) -> None:
        super().__init__()

    def hand_back(self, step: Callable[[], None]) -> None:
        super().hand_back(step)
        self.steps_left -= 1
        self.closing = self.steps_left <= 0


@pytest.fixture
def scene(tmp_path: Path) -> Iterator[StoreScene]:
    """Open the computer of a coordinator whose card lies in the store."""
    with restore_scene_in(tmp_path) as made:
        opened = StoreScene.over(made.world)
        opened.upload()
        opened.record_whole()
        yield opened


def _erase(scene: StoreScene, *names: str, reason: str | None = "asked for") -> _Store:
    for name in names:
        scene.erase(name, files_leave=False, reason=reason)
    return _Store(scene.world.cloud)


def _remove(scene: StoreScene, store: _Store, apart: BusyApart | None = None) -> bool:
    removal = ErasedFiles(scene.world.own, scene.world.ports)
    return removal.start(apart or BusyApart(), lambda: store)


def _staying(scene: StoreScene) -> set[MediaId]:
    return {medium for medium, _ in scene.world.cloud.restored}


def _removals(scene: StoreScene) -> list[BackgroundTask]:
    kinds = {TaskKind.FILE_ERASURE, TaskKind.RECYCLE_BIN_EMPTYING}
    return [task for task in scene.world.tasks() if task.kind in kinds]


def _shown(scene: StoreScene) -> list[tuple[TaskKind, TaskState, int, int | None]]:
    return [
        (task.kind, task.state, task.progress.units_done, task.progress.units_total)
        for task in _removals(scene)
    ]


def _refused_once(scene: StoreScene, refusal: type[OSError] = ConnectionError) -> _Store:
    """Erase the three photos, and let the store refuse the plain one at the first removal."""
    store = _erase(scene, *PHOTOS)
    store.refusal = refusal
    store.refused.add((SHARED, name_in_store(scene, PLAIN)))
    assert _remove(scene, store)
    return store


@pytest.mark.parametrize("refusal", [ConnectionError, PermissionError])
def test_a_file_that_the_store_refuses_holds_no_other_file_back(
    scene: StoreScene, refusal: type[OSError]
) -> None:
    store = _refused_once(scene, refusal)

    assert _staying(scene) == {scene.medium(PLAIN)}
    assert _shown(scene) == [(TaskKind.FILE_ERASURE, TaskState.FAILED, 2, 3)]
    failure = scene.world.failure_of(_removals(scene)[0])
    assert failure == (
        "1 file stays in the cloud store until a later exchange removes it:"
        " IMG_0002.JPG of CAM03_R4"
    )
    store.tried.clear()
    store.refused.clear()

    # The next exchange goes on under the same task, with the refused file alone.
    assert _remove(scene, store)
    assert store.tried == [(SHARED, name_in_store(scene, PLAIN))]
    assert _shown(scene) == [(TaskKind.FILE_ERASURE, TaskState.FINISHED, 3, 3)]
    assert not _staying(scene)
    assert not _remove(scene, store), "nothing is left to remove"


@pytest.mark.parametrize("refused", [SHARED, COORDINATORS])
def test_a_copy_that_the_store_refuses_holds_the_photos_other_copy_back_in_no_folder(
    scene: StoreScene, refused: FolderKind
) -> None:
    # The original in the coordinators' folder holds the exact position (D-861).
    store = _erase(scene, GPS_PHOTO)
    store.refused.add((refused, name_in_store(scene, GPS_PHOTO)))

    _remove(scene, store)

    medium = scene.medium(GPS_PHOTO)
    kept = {folder for held, folder in scene.world.cloud.restored if held == medium}
    assert kept == {refused}
    assert _shown(scene) == [(TaskKind.FILE_ERASURE, TaskState.FAILED, 0, 1)]


def test_a_returned_file_that_the_store_refuses_to_delete_holds_no_other_one_back(
    scene: StoreScene,
) -> None:
    for name in (FIRST, PLAIN):
        scene.erase(name)
        scene.put_back(name)
    store = _Store(scene.world.cloud, refused={(SHARED, name_in_store(scene, FIRST))})

    report = StoreCheck(
        scene.world.own, scene.world.ports, store, scene.in_store, scene.notices
    ).run()

    assert report is not None
    assert [finding.medium for finding in report.removed] == [scene.medium(PLAIN)]
    assert {scene.medium(FIRST), scene.medium(GPS_PHOTO)} == _staying(scene)


def test_a_file_erased_meanwhile_joins_the_task_that_still_has_one_to_remove(
    scene: StoreScene,
) -> None:
    store = _erase(scene, FIRST, PLAIN)
    store.refused.add((SHARED, name_in_store(scene, PLAIN)))
    _remove(scene, store)
    _erase(scene, GPS_PHOTO)
    store.refused.clear()

    _remove(scene, store)

    assert _shown(scene) == [(TaskKind.FILE_ERASURE, TaskState.FINISHED, 3, 3)]


def test_an_erasure_after_a_finished_removal_gets_a_task_of_its_own(scene: StoreScene) -> None:
    _remove(scene, _erase(scene, FIRST))

    _remove(scene, _erase(scene, PLAIN))

    assert _shown(scene) == [(TaskKind.FILE_ERASURE, TaskState.FINISHED, 1, 1)] * 2


@pytest.mark.parametrize(
    "control_fault", [None, RuntimeError("the control is silent")], ids=["store", "control"]
)
def test_a_store_that_falls_silent_is_asked_for_one_file_only(
    scene: StoreScene, monkeypatch: pytest.MonkeyPatch, control_fault: Exception | None
) -> None:
    # A silent store may leave thousands of files, so the task names a few and counts the rest.
    monkeypatch.setattr(erased_files, "_NAMED_FILES", 2)
    store = _erase(scene, *PHOTOS)
    scene.world.cloud.answers = False
    store.control_fault = control_fault

    _remove(scene, store)

    assert len(store.tried) == 1
    assert _shown(scene) == [(TaskKind.FILE_ERASURE, TaskState.FAILED, 0, 3)]
    failure = scene.world.failure_of(_removals(scene)[0])
    assert failure.startswith(
        "3 files stay in the cloud store until a later exchange removes them: "
    )
    assert failure.endswith(", 1 more")


def test_a_card_of_more_photos_than_one_read_names_leaves_the_store_and_the_computer(
    scene: StoreScene, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(erased_files, "_PATHS_PER_READ", 2)

    _remove(scene, _erase(scene, *PHOTOS))

    assert not _staying(scene)
    assert not scene.world.ports.store.held_among({scene.medium(name) for name in PHOTOS})
    assert _shown(scene) == [(TaskKind.FILE_ERASURE, TaskState.FINISHED, 3, 3)]


def test_a_path_that_no_photo_in_use_has_costs_the_store_no_call_for_a_sha_256(
    scene: StoreScene,
) -> None:
    # A provider without SHA-256 gives each file back whole to answer such a call.
    store = _erase(scene, *PHOTOS)

    _remove(scene, store)

    assert (store.hashed, _staying(scene)) == ([], set())


def test_the_emptied_bin_and_an_erased_file_show_as_two_tasks(scene: StoreScene) -> None:
    # Only the end of the days in «Papelera» gives no reason (GF4 in docs/design/media.md).
    _erase(scene, FIRST, PLAIN, reason=None)
    store = _erase(scene, GPS_PHOTO)

    _remove(scene, store)

    assert sorted(_shown(scene), key=lambda shown: shown[0].value) == [
        (TaskKind.FILE_ERASURE, TaskState.FINISHED, 1, 1),
        (TaskKind.RECYCLE_BIN_EMPTYING, TaskState.FINISHED, 2, 2),
    ]
    assert not _staying(scene)


def test_a_fault_of_this_computer_fails_the_task_and_keeps_the_files_owed(
    scene: StoreScene,
) -> None:
    store = _erase(scene, PLAIN)
    store.fault = RuntimeError("a fault of the program")

    _remove(scene, store)

    assert _shown(scene) == [(TaskKind.FILE_ERASURE, TaskState.FAILED, 0, 1)]
    store.fault = None
    assert _remove(scene, store)
    assert scene.medium(PLAIN) not in _staying(scene)


def test_a_core_that_closes_midway_goes_on_with_the_same_task(
    scene: StoreScene, caplog: pytest.LogCaptureFixture
) -> None:
    store = _erase(scene, *PHOTOS)

    _remove(scene, store, _ClosingApart(steps_left=2))

    assert len(_staying(scene)) == 2
    assert not caplog.records, "a person who quits PACHA meets no fault"
    assert _shown(scene)[0][2:] == (1, 3)
    _remove(scene, store)
    assert _shown(scene) == [(TaskKind.FILE_ERASURE, TaskState.FINISHED, 3, 3)]


def test_a_core_that_closes_after_the_last_file_finishes_the_task_at_the_next_start(
    scene: StoreScene,
) -> None:
    store = _erase(scene, PLAIN)
    _remove(scene, store, _ClosingApart(steps_left=2))
    assert _removals(scene)[0].state is not TaskState.FINISHED

    started = _remove(scene, store)

    assert not started
    assert _shown(scene) == [(TaskKind.FILE_ERASURE, TaskState.FINISHED, 1, 1)]
    # The finished task is over, so the next erasure shows under a task of its own.
    _remove(scene, _erase(scene, FIRST))
    assert _shown(scene) == [(TaskKind.FILE_ERASURE, TaskState.FINISHED, 1, 1)] * 2


def test_a_task_that_an_update_took_from_the_list_holds_no_later_removal_back(
    scene: StoreScene,
) -> None:
    # The core closed after the last file, and the update then emptied the list of work.
    store = _erase(scene, PLAIN)
    _remove(scene, store, _ClosingApart(steps_left=2))
    with scene.world.shell.own.transaction() as connection:
        connection.execute("DELETE FROM background_task")

    started = _remove(scene, store)

    assert not started
    assert _remove(scene, _erase(scene, FIRST))
    assert scene.medium(FIRST) not in _staying(scene)


def test_a_dismissed_task_leaves_the_files_owed_and_gives_way_to_a_new_one(
    scene: StoreScene,
) -> None:
    store = _refused_once(scene)
    (failed,) = _removals(scene)
    scene.world.shell.service.dismiss_task(scene.world.coordinator, failed.task)
    store.refused.clear()

    _remove(scene, store)

    assert (TaskKind.FILE_ERASURE, TaskState.FINISHED, 1, 1) in _shown(scene)
    assert not _staying(scene)


def test_a_dismissed_task_gives_way_to_one_new_task_however_often_the_store_refuses(
    scene: StoreScene,
) -> None:
    store = _refused_once(scene)
    (failed,) = _removals(scene)
    scene.world.shell.service.dismiss_task(scene.world.coordinator, failed.task)
    dismissed = len(_removals(scene))

    for _ in range(3):
        _remove(scene, store)

    assert len(_removals(scene)) == dismissed + 1


def test_a_list_of_work_that_an_update_emptied_gets_a_new_task(scene: StoreScene) -> None:
    store = _refused_once(scene)
    with scene.world.shell.own.transaction() as connection:
        connection.execute("DELETE FROM background_task")
    store.refused.clear()

    _remove(scene, store)

    assert _shown(scene) == [(TaskKind.FILE_ERASURE, TaskState.FINISHED, 1, 1)]


def test_a_removal_that_still_runs_keeps_its_tasks_to_itself(scene: StoreScene) -> None:
    store, apart = _erase(scene, PLAIN), BusyApart()
    apart.busy.add(REMOVAL_WORK)

    started = _remove(scene, store, apart)

    assert (started, _shown(scene), store.tried) == (False, [], [])


@pytest.mark.parametrize("registered", [True, False], ids=["no sign-in", "no person"])
def test_a_computer_that_cannot_reach_the_store_still_drops_its_own_copies(
    scene: StoreScene, *, registered: bool
) -> None:
    store = _erase(scene, PLAIN)
    if not registered:
        scene.forget_computer()

    def listing_now() -> _Store:
        if not registered:
            return store
        message = "nobody signed in to the cloud store"
        raise ConnectionError(message)

    started = ErasedFiles(scene.world.own, scene.world.ports).start(BusyApart(), listing_now)

    assert (started, store.tried, _shown(scene)) == (False, [], [])
    assert not scene.world.ports.store.held_among({scene.medium(PLAIN)})


def test_a_copy_that_the_system_refuses_to_delete_holds_no_other_copy_back(
    scene: StoreScene, monkeypatch: pytest.MonkeyPatch
) -> None:
    # A photo that another program has open stays on Windows until that program closes it.
    _erase(scene, *PHOTOS)
    local = scene.world.store
    remove_file, opened = local.remove_file, scene.medium(PLAIN)

    def refuse_the_open_one(medium: MediaId) -> None:
        if medium == opened:
            message = "another program has the file open"
            raise PermissionError(message)
        remove_file(medium)

    monkeypatch.setattr(local, "remove_file", refuse_the_open_one)

    dropped = ErasedFiles(scene.world.own, scene.world.ports).drop_local_copies()

    assert dropped == 2
    assert local.held_among({scene.medium(name) for name in PHOTOS}) == {opened}


def test_a_repair_that_names_a_file_erased_deletes_it_nowhere(scene: StoreScene) -> None:
    # Any member may sign a repair, so an altered program could claim the erasure of a photo in
    # use (QA-5, D-190).
    scene.claim_erased_in_a_repair(PLAIN)
    store = _Store(scene.world.cloud)

    started = _remove(scene, store)

    assert (started, store.tried) == (False, [])
    assert scene.world.ports.store.held_among({scene.medium(PLAIN)})
    assert (scene.medium(PLAIN), SHARED) in scene.world.cloud.restored
    assert scene.state(PLAIN) is FileState.AVAILABLE


@pytest.mark.parametrize("signer", [None, OTHER_KEY], ids=["this computer", "another computer"])
def test_the_files_that_a_signers_computer_still_removes_are_no_return(
    scene: StoreScene, signer: ComputerKeyId | None
) -> None:
    # A card of 3,000 photos leaves the store one call at a time, and the check runs meanwhile on
    # every coordinator's computer (UC-10 V7.2).
    scene.erase(PLAIN, by_another=signer, files_leave=False)
    scene.erase(GPS_PHOTO, by_another=signer)

    reports = [scene.run(), scene.run()]

    assert [report is not None and report.removed for report in reports] == [(), ()]
    assert (scene.medium(PLAIN), SHARED) in scene.world.cloud.restored
    assert (scene.world.cloud.deleted, scene.findings(), scene.notices.told) == ([], [], [])


def test_a_file_that_leaves_while_the_store_is_listed_is_no_return(scene: StoreScene) -> None:
    # The removal of this computer ends after the listing saw the file, and before the core's
    # thread judges the listing.
    scene.erase(PLAIN, files_leave=False)
    apart = DeferredApart()
    assert scene.check.start(apart)
    with scene.world.own.transaction():
        file_changes.note_gone_from_store([scene.medium(PLAIN)], scene.world.shell.clock.now())

    apart.run_waiting()

    assert (scene.world.cloud.deleted, scene.findings()) == ([], [])


def test_an_erasure_that_still_waits_for_its_arrival_check_makes_no_file_a_return(
    scene: StoreScene,
) -> None:
    # The arrival check may refuse the act, so nothing of the medium is deleted yet (D-190).
    scene.erase(PLAIN, arrives=False)
    scene.run()
    scene.put_back(PLAIN)

    scene.run()

    assert (scene.world.cloud.deleted, scene.findings()) == ([], [])
