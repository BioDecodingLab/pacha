"""Integration tests of a retried and of a restarted upload, over the Desktop shell's real list.

Each test runs Synchronisation and membership's own SQLite file and the shell's list of
background work over its own SQLite file. An invented card's upload fails: its person retries
the task (UC-50 V2), or dismisses it and starts it again. Media's record of the restart arrives
through the shared kernel's bus (UC-50 V4.2, V5; D-936, D-1056).
"""

import uuid
from pathlib import Path
from typing import Final

import pytest

from pacha.shared_kernel.bus import RecordBus
from pacha.shared_kernel.enumerations import FolderKind, TaskState
from pacha.shared_kernel.files import OwnFile
from pacha.shared_kernel.identifiers import CardId, PersonId, TaskId
from pacha.synchronisation.media_upload import UploadedMedia, UploadTasks
from pacha.synchronisation.subscriber import SynchronisationSubscriber
from pacha.synchronisation.tables import open_own_file
from tests.support.bus import History, Waiting, arrival
from tests.support.desktop_shell import shell_in
from tests.support.media_upload import (
    FakeMediaFiles,
    StoreHashes,
    cloud_path,
    medium_file,
    restart_of,
    upload_over,
)
from tests.support.synchronisation import FakeCloudStore

PERSON: Final = PersonId(uuid.UUID(int=7))
PHOTOS: Final = 6


def _card(media: FakeMediaFiles) -> CardId:
    card = CardId(uuid.uuid4())
    for number in range(1, PHOTOS + 1):
        content = f"CAM03_R3 photo {number}".encode()
        media.add(medium_file(card, f"CAM03_R3/DCIM/0516{number:04}.JPG", content), content)
    return card


def _restart(own: OwnFile, task: TaskId) -> None:
    """Hand Media's record of her restart to the module through the bus."""
    history = History()
    bus = RecordBus(history, Waiting(history))
    bus.subscribe(SynchronisationSubscriber(own).subscriber)
    history.land(arrival(restart_of(str(task), PERSON), 1))
    bus.catch_up()


def test_a_restart_that_arrives_through_the_bus_finishes_the_upload_and_ends_its_reminder(
    tmp_path: Path,
) -> None:
    media, cloud = FakeMediaFiles(), FakeCloudStore()
    card = _card(media)
    cloud.writes_allowed = 2
    # Each module keeps its own file in the one data folder (D-1057).
    with open_own_file(tmp_path) as own, shell_in(tmp_path) as shell:
        upload = upload_over(own, media, cloud, StoreHashes(cloud), shell.work)
        upload.upload_waiting(PERSON)
        task = UploadTasks(own).task_of(card)
        assert task is not None
        shell.service.dismiss_task(PERSON, task)
        cloud.writes_allowed = 4
        upload.upload_waiting(PERSON)
        assert shell.task(task).state is TaskState.CANCELLED
        assert shell.task(task).has_daily_reminder()
        _restart(own, task)

        upload.upload_waiting(PERSON)

        listed = shell.task(task)
        assert listed.state is TaskState.FINISHED
        assert not listed.has_daily_reminder()
        assert (listed.progress.units_done, listed.progress.units_total) == (PHOTOS, PHOTOS)
        # Four writes were left, so the two photos already up went up once.
        assert cloud.writes_allowed == 0
        assert UploadTasks(own).task_of(card) is None


@pytest.mark.parametrize("dismissed", [False, True], ids=["retried", "dismissed and restarted"])
def test_a_photo_that_failed_three_times_goes_up_once_her_task_starts_again(
    tmp_path: Path, *, dismissed: bool
) -> None:
    media, cloud = FakeMediaFiles(), FakeCloudStore()
    card = _card(media)
    stopped = media.files[0]
    hashes = StoreHashes(cloud, wrong={cloud_path(FolderKind.SHARED_FOLDER, stopped)})
    with open_own_file(tmp_path) as own, shell_in(tmp_path) as shell:
        upload = upload_over(own, media, cloud, hashes, shell.work)
        upload.upload_waiting(PERSON)
        task = UploadTasks(own).task_of(card)
        assert task is not None
        # The storage is healthy again, but only her act sends the photo again (UC-50 E1.2).
        hashes.wrong.clear()
        upload.upload_waiting(PERSON)
        before = (shell.task(task).state, stopped.medium in UploadedMedia(own).uploaded())
        if dismissed:
            shell.service.dismiss_task(PERSON, task)
            upload.upload_waiting(PERSON)
            _restart(own, task)
        else:
            shell.service.retry_task(PERSON, task)

        upload.upload_waiting(PERSON)

        listed = shell.task(task)
        assert before == (TaskState.FAILED, False)
        assert (listed.state, listed.progress.units_done) == (TaskState.FINISHED, PHOTOS)
        assert UploadedMedia(own).uploaded() == {medium.medium for medium in media.files}
