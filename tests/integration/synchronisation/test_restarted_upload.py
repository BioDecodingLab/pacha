"""Integration test of a restarted upload, through the bus and the Desktop shell's real list.

The test runs Synchronisation and membership's own SQLite file, the shared kernel's bus and the
shell's list of background work over its own SQLite file. An invented card's upload fails after
two of its six photos, its person dismisses the task, and Media's record of her restart arrives
through the bus (UC-50 V4.2, V5; D-936, D-1056).
"""

import uuid
from pathlib import Path
from typing import Final

from pacha.shared_kernel.bus import RecordBus
from pacha.shared_kernel.enumerations import TaskState
from pacha.shared_kernel.identifiers import CardId, PersonId
from pacha.synchronisation.media_upload import UploadTasks
from pacha.synchronisation.subscriber import SynchronisationSubscriber
from pacha.synchronisation.tables import open_own_file
from tests.support.bus import History, Waiting, arrival
from tests.support.desktop_shell import shell_in
from tests.support.media_upload import (
    FakeMediaFiles,
    StoreHashes,
    medium_file,
    restart_of,
    upload_over,
)
from tests.support.synchronisation import FakeCloudStore

PERSON: Final = PersonId(uuid.UUID(int=7))
PHOTOS: Final = 6


def test_a_restart_that_arrives_through_the_bus_finishes_the_upload_and_ends_its_reminder(
    tmp_path: Path,
) -> None:
    media, cloud = FakeMediaFiles(), FakeCloudStore()
    card = CardId(uuid.uuid4())
    for number in range(1, PHOTOS + 1):
        content = f"CAM03_R3 photo {number}".encode()
        media.add(medium_file(card, f"CAM03_R3/DCIM/0516{number:04}.JPG", content), content)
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
        history = History()
        bus = RecordBus(history, Waiting(history))
        bus.subscribe(SynchronisationSubscriber(own).subscriber)
        restart = restart_of(str(task), PERSON)
        history.land(arrival(restart, 1))
        bus.catch_up()

        upload.upload_waiting(PERSON)

        listed = shell.task(task)
        assert listed.state is TaskState.FINISHED
        assert not listed.has_daily_reminder()
        assert (listed.progress.units_done, listed.progress.units_total) == (PHOTOS, PHOTOS)
        # Four writes were left, so the two photos already up went up once.
        assert cloud.writes_allowed == 0
        assert UploadTasks(own).task_of(card) is None
