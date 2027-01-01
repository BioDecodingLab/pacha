"""Unit tests of what the fakes of Media's ports let a test arrange beyond their contract."""

import uuid
from collections.abc import Collection, Mapping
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

    [file] = source.files("/cards/CAM03_R4").files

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


def test_the_fake_storage_problem_waits_for_a_provider_client() -> None:
    source = ArchiveSource(location="/archives", top_folder="Survey 2025")

    with pytest.raises(NotImplementedError, match="storage provider"):
        FakeSourceFolder().storage_problem(source)


def test_the_fake_tree_holds_the_card_folders_under_the_top_folder() -> None:
    source = FakeSourceFolder()
    source.add_card("/archive/Survey 2025/ST03_R1", {"IMG_0001.JPG": b"no photo"})
    source.add_card("/elsewhere/ST04_R1", {"IMG_0001.JPG": b"no photo"})

    tree = source.read_tree(ArchiveSource(location="this computer", top_folder="/archive"))

    assert [(f.name, f.parents, f.size_bytes) for f in tree.folders] == [
        ("ST03_R1", ("Survey 2025",), 8)
    ]


def test_a_lookup_of_many_media_serves_held_among_in_one_question() -> None:
    medium, other = MediaId(uuid.uuid4()), MediaId(uuid.uuid4())
    path = PurePosixPath("CAM03_R4/X.JPG")
    asked: list[Collection[MediaId]] = []

    def paths_among(media: Collection[MediaId]) -> Mapping[MediaId, PurePosixPath]:
        asked.append(media)
        return {medium: path}

    store = FakeMediaStore(FakeSourceFolder(), dict[MediaId, PurePosixPath]().get, paths_among)
    store.copies[path] = b"a file"

    held = store.held_among([medium, other])

    assert held == {medium}
    assert asked == [[medium, other]]
