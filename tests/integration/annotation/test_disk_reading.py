"""Integration test of the disk figures that the room check reads from the real system (D-593)."""

import os
from pathlib import Path

from pacha.annotation.adapters import ADAPTERS
from pacha.annotation.domain import ROOM_FLOOR_BYTES, room_check
from pacha.annotation.tables import open_own_file


def test_the_room_check_reads_the_disk_of_the_local_store_folder(tmp_path: Path) -> None:
    with open_own_file(tmp_path) as own:
        disk = ADAPTERS.local_store(tmp_path, own).read_disk()

    checked = room_check(0, disk)

    assert 0 <= checked.free_room <= checked.disk_size
    assert checked.free_above_floor == max(0, checked.free_room - ROOM_FLOOR_BYTES)
    folder = tmp_path.resolve()
    if folder.drive:
        assert checked.disk_name == folder.drive
    else:
        assert os.path.ismount(checked.disk_name)
        assert folder.is_relative_to(checked.disk_name)
