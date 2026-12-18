"""Freeing space on a coordinator's computer, with Media's real file (UC-41 main.3, E1, E6 to E8).

The card's first sequence holds IMG_0001 and IMG_0002, and its second holds IMG_0003 alone, a
photo with GPS (tests/support/restores.py). A file's whole copy lies in the cloud store's shared
folder, or for a photo with GPS in the coordinators' folder (D-881).
"""

from collections.abc import Iterator
from pathlib import Path, PurePosixPath

import pytest

from pacha.media import records
from pacha.shared_kernel.enumerations import FileState, FolderKind
from pacha.shared_kernel.identifiers import ComputerKeyId, DeploymentId, MediaId
from tests.support.media_world import KEY
from tests.support.restores import (
    GPS_PHOTO,
    SECOND_DEPLOYMENT,
    SECOND_PHOTOS,
    RestoreScene,
    restore_scene_in,
)

PLAIN = ("IMG_0001.JPG", "IMG_0002.JPG")
"""The two photos without GPS, which the shared folder holds."""


@pytest.fixture
def scene(tmp_path: Path) -> Iterator[RestoreScene]:
    with restore_scene_in(tmp_path) as made:
        yield made


def _path(scene: RestoreScene, file_name: str) -> PurePosixPath:
    with scene.world.own.bound():
        return PurePosixPath(records.media_named([scene.medium(file_name)])[0].store_path)


def _held(scene: RestoreScene, file_name: str) -> bool:
    return scene.world.store.holds(scene.medium(file_name))


def _whole_in_the_cloud(scene: RestoreScene, *file_names: str) -> None:
    """Put the copy that this computer holds in the folder where the cloud store keeps it."""
    for name in file_names:
        folder = FolderKind.COORDINATORS_FOLDER if name == GPS_PHOTO else FolderKind.SHARED_FOLDER
        scene.world.cloud.restored[scene.medium(name), folder] = scene.world.store.copies[
            _path(scene, name)
        ]


def _free(scene: RestoreScene, *deployments: DeploymentId) -> None:
    scene.world.service.free_space(
        scene.world.coordinator,
        ComputerKeyId(KEY),
        set(deployments or {scene.deployment()}),
    )


def _backed_up_and_whole_in_the_cloud(scene: RestoreScene) -> None:
    scene.back_up()
    _whole_in_the_cloud(scene, *PLAIN, GPS_PHOTO)


def test_every_file_of_a_backed_up_deployment_with_a_whole_cloud_copy_leaves_this_computer(
    scene: RestoreScene,
) -> None:
    _backed_up_and_whole_in_the_cloud(scene)
    before = len(scene.world.outbox.appended)

    _free(scene)

    assert not any(_held(scene, name) for name in (*PLAIN, GPS_PHOTO))
    # Every record stays as it was, so nothing changes for anyone else (UC-41 post, TC-1).
    assert len(scene.world.outbox.appended) == before
    assert scene.row(PLAIN[0]).file_state == FileState.AVAILABLE.value


def test_a_file_without_a_verified_backup_stays(scene: RestoreScene) -> None:
    _whole_in_the_cloud(scene, *PLAIN, GPS_PHOTO)

    _free(scene)

    assert all(_held(scene, name) for name in (*PLAIN, GPS_PHOTO))


def test_a_backup_on_a_place_recorded_lost_leaves_every_file_on_this_computer(
    scene: RestoreScene,
) -> None:
    place = scene.back_up()
    _whole_in_the_cloud(scene, *PLAIN, GPS_PHOTO)
    scene.world.service.record_backup_place_lost(scene.world.coordinator, place)

    _free(scene)

    assert all(_held(scene, name) for name in (*PLAIN, GPS_PHOTO))


def test_a_file_whose_cloud_copy_differs_stays_while_the_others_go(scene: RestoreScene) -> None:
    _backed_up_and_whole_in_the_cloud(scene)
    scene.world.cloud.restored[scene.medium(PLAIN[0]), FolderKind.SHARED_FOLDER] = b"spoiled"

    _free(scene)

    assert _held(scene, PLAIN[0])
    assert not _held(scene, PLAIN[1])
    assert not _held(scene, GPS_PHOTO)


def test_a_file_that_the_cloud_store_lacks_stays(scene: RestoreScene) -> None:
    scene.back_up()
    _whole_in_the_cloud(scene, PLAIN[0], GPS_PHOTO)

    _free(scene)

    assert _held(scene, PLAIN[1])
    assert not _held(scene, PLAIN[0])


def test_a_file_marked_erased_that_is_still_here_stays_with_no_cloud_copy_to_check(
    scene: RestoreScene,
) -> None:
    # No restore brings back an erased file (D-956), so no copy in the cloud store can vouch for it.
    _backed_up_and_whole_in_the_cloud(scene)
    scene.set_state(PLAIN[0], FileState.ERASED)

    _free(scene)

    assert _held(scene, PLAIN[0])
    assert not _held(scene, PLAIN[1])


def test_a_photo_with_gps_goes_only_when_its_original_lies_in_the_coordinators_folder(
    scene: RestoreScene,
) -> None:
    _backed_up_and_whole_in_the_cloud(scene)
    medium = scene.medium(GPS_PHOTO)
    copy = scene.world.cloud.restored.pop((medium, FolderKind.COORDINATORS_FOLDER))
    scene.world.cloud.restored[medium, FolderKind.SHARED_FOLDER] = copy

    _free(scene)

    assert _held(scene, GPS_PHOTO)
    assert not any(_held(scene, name) for name in PLAIN)


def test_a_deployment_that_nobody_chose_keeps_its_files(scene: RestoreScene) -> None:
    scene.know_second_deployment()
    scene.import_second_card()
    _backed_up_and_whole_in_the_cloud(scene)
    for name in SECOND_PHOTOS:
        _whole_in_the_cloud(scene, name)

    _free(scene)

    assert all(_held(scene, name) for name in SECOND_PHOTOS)
    assert not _held(scene, PLAIN[0])
    _free(scene, SECOND_DEPLOYMENT)
    assert not any(_held(scene, name) for name in SECOND_PHOTOS)


def test_a_connection_that_drops_keeps_the_files_removed_before_and_the_rest(
    scene: RestoreScene, monkeypatch: pytest.MonkeyPatch
) -> None:
    _backed_up_and_whole_in_the_cloud(scene)
    cloud = scene.world.cloud
    answer = cloud.hash_of
    asked: list[MediaId] = []

    def drop_after_the_first(medium: MediaId, folder: FolderKind) -> str:
        if asked:
            message = "the connection dropped"
            raise ConnectionError(message)
        asked.append(medium)
        return answer(medium, folder)

    monkeypatch.setattr(cloud, "hash_of", drop_after_the_first)

    with pytest.raises(ConnectionError):
        _free(scene)

    kept = [_held(scene, name) for name in (*PLAIN, GPS_PHOTO)]
    assert sorted(kept) == [False, True, True]


def test_a_file_that_cannot_be_removed_stays_and_the_others_go(
    scene: RestoreScene, monkeypatch: pytest.MonkeyPatch
) -> None:
    _backed_up_and_whole_in_the_cloud(scene)
    store = scene.world.store
    stuck = scene.medium(PLAIN[0])
    remove = store.remove_file

    def refuse_one(medium: MediaId) -> None:
        if medium == stuck:
            message = "the file is open in another program"
            raise PermissionError(message)
        remove(medium)

    monkeypatch.setattr(store, "remove_file", refuse_one)

    _free(scene)

    assert _held(scene, PLAIN[0])
    assert not _held(scene, PLAIN[1])
    assert not _held(scene, GPS_PHOTO)


def test_freeing_again_checks_nothing_once_the_files_are_gone(
    scene: RestoreScene, monkeypatch: pytest.MonkeyPatch
) -> None:
    _backed_up_and_whole_in_the_cloud(scene)
    _free(scene)
    asked: list[MediaId] = []

    def record_the_question(medium: MediaId, folder: FolderKind) -> str:
        asked.append(medium)
        return str(folder)

    monkeypatch.setattr(scene.world.cloud, "hash_of", record_the_question)

    _free(scene)

    assert not asked
