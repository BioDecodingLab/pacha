"""The size and time of a first exchange through the node's own rclone (UC-10 V2.1, D-596).

The store is a folder of the test behind rclone's remote control, so no test reaches the network
(D-1119).
"""

import datetime as dt
import uuid
from pathlib import Path

from pacha.shared_kernel.dtos import DiskSpace
from pacha.shared_kernel.enumerations import StorageUnit
from pacha.shared_kernel.identifiers import PersonId
from pacha.synchronisation.adapters.clock import MonotonicStopwatch
from pacha.synchronisation.adapters.first_download import FirstDownload, RclonePace
from pacha.synchronisation.adapters.rclone import (
    RcloneControl,
    RcloneStorageProvider,
    RcloneStore,
)
from pacha.synchronisation.folder_paths import WholeFolder

_OLGA = PersonId(uuid.UUID(int=7))
_FILES = {
    "PACHA · Ridge Trust/shared/bundles/2030-01-07-aaaaaaaaaaaaaaaa.zip": 2_000_000,
    "PACHA · Ridge Trust/shared/records/2030-01-07/080000-aaaaaaaaaaaaaaaa-0001.jsonl": 900_000,
    "PACHA · Ridge Trust/third/records/2030-01-15/080000-aaaaaaaaaaaaaaaa-0002.jsonl": 500_000,
}


def test_rclone_lists_the_plan_and_measures_the_file_that_pacha_reads(
    rclone_control: RcloneControl, tmp_path: Path
) -> None:
    for name, length in _FILES.items():
        path = tmp_path / "store" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"x" * length)
    store = RcloneStore(rclone_control, str(tmp_path / "store"))
    pace = RclonePace(rclone_control)
    storage = RcloneStorageProvider(
        store,
        (),
        organisation=WholeFolder("PACHA · Ridge Trust"),
        first_download=FirstDownload(store, pace, MonotonicStopwatch()),
    )

    size = storage.size_to_receive(_OLGA)
    before = pace.seconds_per_byte()
    first_time = storage.time_to_receive(_OLGA)
    measured = rclone_control.call("core/stats", {})
    second_time = storage.time_to_receive(_OLGA)

    # The coordinators' folder does not exist here, as Google Drive shows it to an expert.
    assert size == DiskSpace(amount=2.5, unit=StorageUnit.MEGABYTE)
    assert before is None
    # The first time reads the record file of 500,000 bytes, and the second one reads nothing.
    assert measured["bytes"] == 500_000
    assert rclone_control.call("core/stats", {})["bytes"] == 500_000
    assert dt.timedelta() < first_time < dt.timedelta(minutes=1)
    assert dt.timedelta() < second_time < dt.timedelta(minutes=1)
