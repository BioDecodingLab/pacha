"""Unit tests of the free room that MediaView reads from the disk of the local store (UC-28 E6).

Models and datasets compares the size of a model's weights with this room before it stores them
(D-1038). The system reports the room; the view only asks for the right folder and gives the
megabytes that this computer's user may still write.
"""

import shutil
from pathlib import Path
from typing import NamedTuple

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.shared_kernel.files import Module
from pacha.shared_kernel.views import BatchView, DeploymentView, MediaView, OwnerFile
from tests.support.module_files import ModuleFiles


class _Usage(NamedTuple):
    """The three figures that ``shutil.disk_usage`` reports, in its order."""

    total: int
    used: int
    free: int


def _view(files: ModuleFiles, store: Path) -> MediaView:
    batches = BatchView(files.owner_file(Module.ANNOTATION))
    deployments = DeploymentView(files.owner_file(Module.FIELD_REGISTER))
    return MediaView(files.owner_file(Module.MEDIA), batches, deployments, local_store=store)


def _report(patch: pytest.MonkeyPatch, free: int) -> list[Path]:
    asked: list[Path] = []

    def usage_of(folder: Path) -> _Usage:
        asked.append(folder)
        return _Usage(total=10**13, used=0, free=free)

    # The figures of a real disk change while other tests write, so a fake gives fixed ones.
    patch.setattr(shutil, "disk_usage", usage_of)
    return asked


@pytest.mark.parametrize(
    ("free", "megabytes"),
    [(0, 0.0), (999_999, 0.999999), (1_000_000, 1.0), (1_500_000, 1.5), (224_000_001, 224.000001)],
    ids=["none", "a byte under a megabyte", "a megabyte", "one and a half", "224 and a byte"],
)
def test_the_free_room_is_the_free_bytes_of_the_disk_in_megabytes_of_a_million_bytes(
    module_files: ModuleFiles, monkeypatch: pytest.MonkeyPatch, free: int, megabytes: float
) -> None:
    store = module_files.folder / "media"
    store.mkdir()
    asked = _report(monkeypatch, free)

    assert _view(module_files, store).free_room() == megabytes
    assert asked == [store]


def test_a_store_folder_that_does_not_exist_yet_reads_the_disk_of_its_nearest_parent(
    module_files: ModuleFiles, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The folder appears with the first import, and a model may come before it (TC-11).
    asked = _report(monkeypatch, 5_000_000)

    room = _view(module_files, module_files.folder / "media").free_room()

    assert (room, asked) == (5.0, [module_files.folder])


def test_the_free_room_of_a_real_folder_lies_within_its_disk(module_files: ModuleFiles) -> None:
    room = _view(module_files, module_files.folder / "media").free_room()

    assert 0.0 <= room <= shutil.disk_usage(module_files.folder).total / 1_000_000


@given(free=st.integers(min_value=0, max_value=10**15))
def test_the_free_room_never_falls_below_zero_and_grows_with_the_disk(free: int) -> None:
    # The views read no file here, so the data folder named below need not hold any.
    folder = Path(__file__).parent
    batches = BatchView(OwnerFile.of(folder, Module.ANNOTATION))
    deployments = DeploymentView(OwnerFile.of(folder, Module.FIELD_REGISTER))
    view = MediaView(OwnerFile.of(folder, Module.MEDIA), batches, deployments, local_store=folder)
    with pytest.MonkeyPatch.context() as patch:
        _report(patch, free)
        smaller = view.free_room()
        _report(patch, free + 1)
        larger = view.free_room()

    assert 0.0 <= smaller < larger
