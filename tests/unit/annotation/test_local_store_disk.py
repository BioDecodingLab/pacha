"""Unit tests of the adapter that reads the free room of the local store's disk.

A take compares the size of a batch's media with that room above the 2 GB the disk keeps free
(UC-01 E5, D-593). The system reports the room; the adapter only asks it for the right folder
and gives the bytes that this computer's user may still write.
"""

import shutil
from pathlib import Path
from typing import NamedTuple

import pytest

from pacha.annotation.adapters import LocalStoreDisk


class _Usage(NamedTuple):
    """The three figures that ``shutil.disk_usage`` reports, in its order."""

    total: int
    used: int
    free: int


def test_the_free_room_is_the_free_figure_that_the_system_reports_for_the_folder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    asked: list[Path] = []

    def usage_of(folder: Path) -> _Usage:
        asked.append(folder)
        return _Usage(total=9_000, used=7_000, free=1_500)

    # The figures of a real disk change while other tests write, so a fake gives fixed ones.
    monkeypatch.setattr(shutil, "disk_usage", usage_of)

    free = LocalStoreDisk(tmp_path).free_bytes()

    assert (free, asked) == (1_500, [tmp_path])


def test_the_free_room_of_a_real_folder_lies_within_its_disk(tmp_path: Path) -> None:
    free = LocalStoreDisk(tmp_path).free_bytes()

    assert 0 <= free <= shutil.disk_usage(tmp_path).total


def test_a_folder_that_no_longer_exists_has_no_room_to_read(tmp_path: Path) -> None:
    gone = tmp_path / "removed store"

    with pytest.raises(FileNotFoundError):
        LocalStoreDisk(gone).free_bytes()
