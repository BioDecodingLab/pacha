"""Unit tests of the adapter that reads the free room of the local store's disk.

A take compares the size of a batch's media with that room above the 2 GB the disk keeps free
(UC-01 E5, D-593). The system reports the room; the adapter only asks it for the right folder
and gives the bytes that this computer's user may still write.
"""

import os
import shutil
import sys
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import NamedTuple

import pytest

from pacha.annotation.adapters import LocalStoreDisk, disk_name_of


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


def test_a_reading_gives_the_total_and_the_free_bytes_of_the_folders_disk(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # A real disk's total and free figures change and cannot be told apart, so a fake gives
    # fixed ones.
    monkeypatch.setattr(shutil, "disk_usage", lambda _: _Usage(total=9_000, used=7_000, free=1_500))

    disk = LocalStoreDisk(tmp_path).read_disk()

    assert (disk.size, disk.free) == (9_000, 1_500)


def test_a_folder_given_by_a_relative_path_still_names_its_disk(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)

    name = LocalStoreDisk(Path()).read_disk().name

    assert name == LocalStoreDisk(tmp_path).read_disk().name


def test_the_free_room_of_a_real_folder_lies_within_its_disk(tmp_path: Path) -> None:
    free = LocalStoreDisk(tmp_path).free_bytes()

    assert 0 <= free <= shutil.disk_usage(tmp_path).total


def test_a_folder_that_no_longer_exists_has_no_room_to_read(tmp_path: Path) -> None:
    gone = tmp_path / "removed store"

    with pytest.raises(FileNotFoundError):
        LocalStoreDisk(gone).free_bytes()


def test_a_windows_folder_names_its_disk_by_its_drive() -> None:
    folder = PureWindowsPath("C:/Users/example/store")

    name = disk_name_of(folder, lambda _: False)

    assert name == "C:"


@pytest.mark.parametrize(
    ("mounts", "expected"),
    [
        ({"/", "/data/pacha/store"}, "/data/pacha/store"),
        ({"/", "/data"}, "/data"),
        ({"/"}, "/"),
        (set[str](), "/"),
    ],
)
def test_a_posix_folder_names_its_disk_by_the_nearest_mount_point(
    mounts: set[str], expected: str
) -> None:
    folder = PurePosixPath("/data/pacha/store")

    name = disk_name_of(folder, lambda each: str(each) in mounts)

    assert name == expected


@pytest.mark.skipif(sys.platform == "win32", reason="Windows names a disk by its drive")
def test_a_folder_reached_through_a_link_names_the_disk_that_the_link_points_at(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    target = tmp_path.resolve() / "other disk"
    target.mkdir()
    link = tmp_path / "store"
    link.symlink_to(target)
    # A test cannot mount a disk, so a fake says which folder is a mount point.
    monkeypatch.setattr(os.path, "ismount", lambda folder: str(folder) == str(target))

    name = LocalStoreDisk(link).read_disk().name

    assert name == str(target)
