"""Integration tests of what only the adapters do on the disk.

CardFolder leaves out what no camera writes, and LocalMediaStore puts each copy in the folder of
its card. The shared behaviour of each fake and its adapter lives in test_port_contracts.py.
"""

import subprocess
import sys
import uuid
from pathlib import Path, PurePath, PurePosixPath, PureWindowsPath
from typing import Final

import pytest

from pacha.media.adapters import ADAPTERS, CardFolder, LocalMediaStore
from pacha.media.store_paths import store_path
from pacha.shared_kernel.dtos import ArchiveSource
from pacha.shared_kernel.identifiers import MediaId
from tests.support.media_samples import SERIAL_NUMBER, photo

_LEAVING: Final = pytest.mark.parametrize("path", ["../outside/IMG_0001.JPG", "/etc/IMG_0001.JPG"])
"""The paths that leave the local store, one that climbs out and an absolute one."""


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


# Windows' security identifier of every account, which icacls takes after a star.
EVERYONE = "*S-1-1-0"


def _icacls(*arguments: str) -> None:
    subprocess.run(  # noqa: S603  # Windows' own tool, with fixed arguments.
        ["icacls", *arguments],  # noqa: S607  # The tool sits in Windows' own folder.
        check=True,
        capture_output=True,
    )


def _refuse_listing(folder: Path) -> None:
    # Windows keeps no mode bits for a folder, so its case denies the right to list to everyone
    # (D-1119).
    if sys.platform == "win32":
        _icacls(str(folder), "/deny", f"{EVERYONE}:(RD)")
    else:
        folder.chmod(0)


def _allow_listing(folder: Path) -> None:
    if sys.platform == "win32":
        _icacls(str(folder), "/remove:d", EVERYONE)
    else:
        folder.chmod(0o755)


def test_a_card_with_a_folder_that_cannot_be_listed_cannot_be_read(tmp_path: Path) -> None:
    card = _write(tmp_path / "CAM03_R4", {"DCIM/100MEDIA/IMG_0001.JPG": photo("JPEG")})
    locked = card / "DCIM" / "100MEDIA"
    _refuse_listing(locked)
    try:
        with pytest.raises(PermissionError):
            CardFolder().files(str(card))
    finally:
        _allow_listing(locked)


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
    store = LocalMediaStore(tmp_path / "store", lambda _media: {})

    store.copy_file(file, str(card))

    root = tmp_path / "store"
    kept = [path.relative_to(root).as_posix() for path in root.rglob("*") if path.is_file()]
    assert kept == ["CAM03_R4/DCIM/100MEDIA/IMG_0001.JPG"]
    assert store_path(str(card), file) == PurePosixPath("CAM03_R4/DCIM/100MEDIA/IMG_0001.JPG")


def test_a_copy_that_fails_its_check_leaves_no_file(tmp_path: Path) -> None:
    card = _write(tmp_path / "cards" / "CAM03_R4", {"IMG_0001.JPG": photo("JPEG")})
    [file] = CardFolder().files(str(card))
    (card / "IMG_0001.JPG").write_bytes(b"bytes that a faulty card returned")
    store = LocalMediaStore(tmp_path / "store", lambda _media: {})

    store.copy_file(file, str(card))

    assert [path for path in (tmp_path / "store").rglob("*") if path.is_file()] == []


@_LEAVING
def test_a_path_that_leaves_the_store_hides_no_other_file_of_the_store(
    tmp_path: Path, path: str
) -> None:
    # A person's downloads and the erasure ask about every photo at once, so one such path must
    # stop neither (D-769).
    leaving, held = MediaId(uuid.uuid4()), MediaId(uuid.uuid4())
    _write(tmp_path / "outside", {"IMG_0001.JPG": photo("JPEG")})
    _write(tmp_path / "store" / "CAM03_R4", {"IMG_0001.JPG": photo("JPEG")})
    paths = {leaving: PurePosixPath(path), held: PurePosixPath("CAM03_R4/IMG_0001.JPG")}
    store = LocalMediaStore(tmp_path / "store", lambda _media: paths)

    assert store.held_among([leaving, held]) == {held}


@_LEAVING
def test_the_store_neither_writes_reads_nor_removes_a_file_at_a_path_that_leaves_it(
    tmp_path: Path, path: str
) -> None:
    medium, content = MediaId(uuid.uuid4()), photo("JPEG")
    outside = _write(tmp_path / "outside", {"IMG_0001.JPG": content}) / "IMG_0001.JPG"
    store = LocalMediaStore(tmp_path / "store", lambda _media: {medium: PurePosixPath(path)})

    with pytest.raises(ValueError, match="leaves the local store"):
        store.receive_file(medium, b"another photo")
    with pytest.raises(ValueError, match="leaves the local store"):
        store.read(medium)
    with pytest.raises(ValueError, match="leaves the local store"):
        store.remove_file(medium)

    assert outside.read_bytes() == content


def test_the_store_creates_its_folder(tmp_path: Path) -> None:
    LocalMediaStore(tmp_path / "data" / "media", lambda _media: {})

    assert (tmp_path / "data" / "media").is_dir()


def test_the_storage_problem_waits_for_a_provider_client() -> None:
    source = ArchiveSource(location="/archives", top_folder="Survey 2025")

    with pytest.raises(NotImplementedError, match="storage provider"):
        CardFolder().storage_problem(source)


def test_a_top_folder_that_holds_files_is_one_card(tmp_path: Path) -> None:
    """She may pick a card folder itself: its files sit directly under the top folder."""
    (tmp_path / "ST03_R1").mkdir()
    (tmp_path / "ST03_R1" / "IMG_0001.JPG").write_bytes(photo("JPEG"))
    source = ArchiveSource(location="this computer", top_folder=str(tmp_path / "ST03_R1"))

    (folder,) = CardFolder().read_tree(source).folders

    assert (folder.name, folder.parents, folder.file_count) == ("ST03_R1", (), 1)
    assert folder.first_photo_time is not None
    assert folder.first_photo_serial == SERIAL_NUMBER


@pytest.mark.parametrize("stray", ["season.xlsx", "notes.txt", "desktop.ini"])
def test_a_file_that_no_camera_writes_marks_no_card(tmp_path: Path, stray: str) -> None:
    """A file beside the card folders leaves each card folder a card of its own (UC-14 V9.2)."""
    (tmp_path / "Loc").mkdir()
    (tmp_path / "Loc" / stray).write_bytes(b"the locality's own list")
    for card, file, content in (
        ("ST03_R1", "IMG_0001.JPG", photo("JPEG")),
        ("ST03_R2", "MOV_0001.MP4", b"a clip marks its card by its name"),
    ):
        (tmp_path / "Loc" / card).mkdir()
        (tmp_path / "Loc" / card / file).write_bytes(content)
    source = ArchiveSource(location="this computer", top_folder=str(tmp_path))

    folders = CardFolder().read_tree(source).folders

    assert [(f.name, f.parents, f.file_count) for f in folders] == [
        ("ST03_R1", ("Loc",), 1),
        ("ST03_R2", ("Loc",), 1),
    ]


def test_a_folder_with_a_camera_folder_is_one_card_with_all_below_it(tmp_path: Path) -> None:
    """A DCIM folder marks the card, and the folders inside it belong to that card."""
    for path in (
        "Loc/ST03_R1/DCIM/100MEDIA/IMG_0001.JPG",
        "Loc/ST03_R1/DCIM/101MEDIA/IMG_0002.JPG",
    ):
        (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / path).write_bytes(photo("JPEG"))
    source = ArchiveSource(location="this computer", top_folder=str(tmp_path))

    (folder,) = CardFolder().read_tree(source).folders

    assert (folder.name, folder.parents, folder.file_count) == ("ST03_R1", ("Loc",), 2)


def test_the_table_names_the_adapter_of_each_port() -> None:
    assert (ADAPTERS.source_folder, ADAPTERS.media_store) == (CardFolder, LocalMediaStore)


# The import reads the file on this computer, and each system names the card folder in its own
# form; the node runs Linux, so each case hands store_path that system's pure path class.
@pytest.mark.parametrize(
    ("card_folder", "system_path"),
    [
        pytest.param("E:\\Survey 2026\\CAM03_R4", PureWindowsPath, id="a Windows drive"),
        pytest.param("\\\\files-server\\pacha\\CAM03_R4", PureWindowsPath, id="a Windows share"),
        pytest.param("/Volumes/CARD_A/CAM03_R4", PurePosixPath, id="a macOS volume"),
    ],
)
def test_each_system_s_card_folder_puts_its_file_in_the_card_s_folder_of_the_store(
    tmp_path: Path, card_folder: str, system_path: type[PurePath]
) -> None:
    card = _write(tmp_path / "CAM03_R4", {"DCIM/100MEDIA/IMG_0042.JPG": photo("JPEG")})
    [file] = CardFolder().files(str(card))

    path = store_path(card_folder, file, system_path)

    assert path == PurePosixPath("CAM03_R4/DCIM/100MEDIA/IMG_0042.JPG")


def test_a_windows_drive_root_names_no_card_folder_in_the_store(tmp_path: Path) -> None:
    # TC-11 reads one named folder per card retrieval, so a whole drive names no card.
    card = _write(tmp_path / "CAM03_R4", {"DCIM/100MEDIA/IMG_0042.JPG": photo("JPEG")})
    [file] = CardFolder().files(str(card))

    with pytest.raises(ValueError, match="no name of its own"):
        store_path("E:\\", file, PureWindowsPath)
