"""Integration tests of what only the adapters do on the disk.

CardFolder leaves out what no camera writes, and LocalMediaStore puts each copy in the folder of
its card. The shared behaviour of each fake and its adapter lives in test_port_contracts.py.
"""

import uuid
from pathlib import Path, PurePosixPath

import pytest

from pacha.media.adapters import ADAPTERS, CardFolder, LocalMediaStore, store_path
from pacha.shared_kernel.dtos import ArchiveSource
from pacha.shared_kernel.identifiers import MediaId
from tests.support.media_samples import photo


def _write(folder: Path, files: dict[str, bytes]) -> Path:
    for file, content in files.items():
        path = folder / file
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
    return folder


def test_hidden_files_and_folders_that_no_camera_writes_stay_out(tmp_path: Path) -> None:
    card = _write(
        tmp_path / "CAM03_R4",
        {
            "DCIM/100MEDIA/IMG_0001.JPG": photo("JPEG"),
            "DCIM/100MEDIA/._IMG_0001.JPG": b"a copy's resource fork",
            ".Trashes/501/IMG_0000.JPG": photo("JPEG"),
        },
    )

    files = CardFolder().files(str(card))

    assert [file.file for file in files] == ["DCIM/100MEDIA/IMG_0001.JPG"]


def test_links_on_a_card_stay_out(tmp_path: Path) -> None:
    outside = _write(tmp_path / "elsewhere", {"IMG_0009.JPG": photo("JPEG")})
    card = _write(tmp_path / "CAM03_R4", {"DCIM/IMG_0001.JPG": photo("JPEG")})
    (card / "DCIM" / "IMG_0009.JPG").symlink_to(outside / "IMG_0009.JPG")
    (card / "OUTSIDE").symlink_to(outside, target_is_directory=True)

    files = CardFolder().files(str(card))

    assert [file.file for file in files] == ["DCIM/IMG_0001.JPG"]


def test_a_card_with_a_folder_that_cannot_be_listed_cannot_be_read(tmp_path: Path) -> None:
    card = _write(tmp_path / "CAM03_R4", {"DCIM/100MEDIA/IMG_0001.JPG": photo("JPEG")})
    locked = card / "DCIM" / "100MEDIA"
    locked.chmod(0)
    try:
        with pytest.raises(PermissionError):
            CardFolder().files(str(card))
    finally:
        locked.chmod(0o755)


def test_a_path_that_names_a_file_is_no_card_folder(tmp_path: Path) -> None:
    not_a_folder = _write(tmp_path, {"IMG_0001.JPG": photo("JPEG")}) / "IMG_0001.JPG"

    with pytest.raises(NotADirectoryError):
        CardFolder().files(str(not_a_folder))


def test_reading_one_file_at_a_time_gives_the_same_files_in_the_same_order(
    tmp_path: Path,
) -> None:
    card = _write(
        tmp_path / "CAM03_R4",
        {f"DCIM/10{index % 3}MEDIA/IMG_{index:04}.JPG": photo("JPEG") for index in range(9)},
    )

    assert CardFolder(workers=1).files(str(card)) == CardFolder(workers=4).files(str(card))


def test_a_copy_lies_in_the_folder_of_its_card_with_no_temporary_file_left(
    tmp_path: Path,
) -> None:
    card = _write(tmp_path / "cards" / "CAM03_R4", {"DCIM/100MEDIA/IMG_0001.JPG": photo("JPEG")})
    [file] = CardFolder().files(str(card))
    store = LocalMediaStore(tmp_path / "store", dict[MediaId, PurePosixPath]().get)

    store.copy_file(file, str(card))

    root = tmp_path / "store"
    kept = [path.relative_to(root).as_posix() for path in root.rglob("*") if path.is_file()]
    assert kept == ["CAM03_R4/DCIM/100MEDIA/IMG_0001.JPG"]
    assert store_path(str(card), file) == PurePosixPath("CAM03_R4/DCIM/100MEDIA/IMG_0001.JPG")


def test_a_copy_that_fails_its_check_leaves_no_file(tmp_path: Path) -> None:
    card = _write(tmp_path / "cards" / "CAM03_R4", {"IMG_0001.JPG": photo("JPEG")})
    [file] = CardFolder().files(str(card))
    (card / "IMG_0001.JPG").write_bytes(b"bytes that a faulty card returned")
    store = LocalMediaStore(tmp_path / "store", dict[MediaId, PurePosixPath]().get)

    store.copy_file(file, str(card))

    assert [path for path in (tmp_path / "store").rglob("*") if path.is_file()] == []


@pytest.mark.parametrize("path", ["../outside/IMG_0001.JPG", "/etc/IMG_0001.JPG"])
def test_the_store_refuses_a_path_that_leaves_it(tmp_path: Path, path: str) -> None:
    medium = MediaId(uuid.uuid4())
    store = LocalMediaStore(tmp_path / "store", {medium: PurePosixPath(path)}.get)

    with pytest.raises(ValueError, match="leaves the local store"):
        store.holds(medium)


def test_the_store_creates_its_folder(tmp_path: Path) -> None:
    LocalMediaStore(tmp_path / "data" / "media", dict[MediaId, PurePosixPath]().get)

    assert (tmp_path / "data" / "media").is_dir()


@pytest.mark.parametrize("method", ["read_tree", "storage_problem"])
def test_the_archive_methods_wait_for_the_archive_import(method: str) -> None:
    source = ArchiveSource(location="/archives", top_folder="Monitoreo 2025")

    with pytest.raises(NotImplementedError, match="archive import"):
        getattr(CardFolder(), method)(source)


def test_the_table_names_the_adapter_of_each_port() -> None:
    assert (ADAPTERS.source_folder, ADAPTERS.media_store) == (CardFolder, LocalMediaStore)
