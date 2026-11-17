"""Unit tests of what the fakes of Media's ports let a test arrange beyond their contract."""

import uuid
from pathlib import PurePosixPath

import pytest

from pacha.shared_kernel.dtos import ArchiveSource
from pacha.shared_kernel.enumerations import CardProblem
from pacha.shared_kernel.identifiers import MediaId
from tests.support.media import FILE_SYSTEM_TIME, FREE_SPACE, FakeMediaStore, FakeSourceFolder
from tests.support.media_samples import photo


def test_a_test_may_arrange_a_lost_card() -> None:
    source = FakeSourceFolder()
    source.problems["/cards/CAM21_R2"] = CardProblem.LOST

    assert source.problem("/cards/CAM21_R2") is CardProblem.LOST


def test_every_fake_file_has_the_same_file_system_time() -> None:
    source = FakeSourceFolder()
    source.add_card("/cards/CAM03_R4", {"IMG_0001.JPG": photo("JPEG")})

    [file] = source.files("/cards/CAM03_R4")

    assert file.file_system_time == FILE_SYSTEM_TIME


def test_a_test_may_set_the_free_space_of_the_fake_store() -> None:
    store = FakeMediaStore(FakeSourceFolder(), dict[MediaId, PurePosixPath]().get)
    assert store.free_space() == FREE_SPACE

    store.free_bytes = 2 * 1024**3

    assert store.free_space() == 2 * 1024**3


def test_a_medium_whose_path_holds_no_copy_cannot_be_read() -> None:
    medium = MediaId(uuid.uuid4())
    store = FakeMediaStore(FakeSourceFolder(), {medium: PurePosixPath("CAM03_R4/X.JPG")}.get)

    with pytest.raises(FileNotFoundError):
        store.read(medium)


@pytest.mark.parametrize("method", ["read_tree", "storage_problem"])
def test_the_fake_archive_methods_wait_for_the_archive_import(method: str) -> None:
    source = ArchiveSource(location="/archives", top_folder="Monitoreo 2025")

    with pytest.raises(NotImplementedError, match="archive import"):
        getattr(FakeSourceFolder(), method)(source)
