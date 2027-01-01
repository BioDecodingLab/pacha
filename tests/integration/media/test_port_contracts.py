"""One set of contract tests for SourceFolder and MediaStore, run on each fake and its adapter.

A test of the import trusts a fake only while the fake behaves as the adapter does, so every
test here runs twice: on FakeSourceFolder and FakeMediaStore in memory, and on CardFolder and
LocalMediaStore over the test's own folder (C12 of D-1066). Every card is invented.
"""

import datetime as dt
import errno
import hashlib
import uuid
from collections.abc import Collection, Mapping
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Protocol

import pytest

from pacha.media.adapters import CardFolder, LocalMediaStore
from pacha.media.ports import MediaStore, SourceFolder
from pacha.media.store_paths import store_path
from pacha.shared_kernel.dtos import ArchiveSource
from pacha.shared_kernel.enumerations import CardProblem, MediaKind
from pacha.shared_kernel.identifiers import MediaId
from tests.support.media import FakeMediaStore, FakeSourceFolder, deny_reading
from tests.support.media_samples import clip, exif, photo


class CardWorld(Protocol):
    """A source folder and a media store that a test arranges, on the disk or in memory."""

    source: SourceFolder
    store: MediaStore
    paths: dict[MediaId, PurePosixPath]

    def add_card(self, name: str, files: Mapping[str, bytes]) -> str:
        """Arrange a card folder with its files, and give its path."""

    def change_file(self, card_folder: str, file: str, content: bytes) -> None:
        """Change the bytes of one file of an arranged card folder."""

    def lose_file(self, card_folder: str, file: str) -> None:
        """Take one file off an arranged card folder, as a card pulled out of its reader does."""

    def deny_file(self, card_folder: str, file: str, code: int = errno.EACCES) -> None:
        """Take the bytes of one file away, as a refused read of the disk does."""

    def missing_card(self) -> str:
        """Give the path of a card folder that cannot be read."""


@dataclass
class _DiskWorld:
    """CardFolder and LocalMediaStore over the test's own folder."""

    folder: Path
    monkeypatch: pytest.MonkeyPatch
    paths: dict[MediaId, PurePosixPath] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.source: SourceFolder = CardFolder()
        self.store: MediaStore = LocalMediaStore(self.folder / "store", self._paths_among)

    def _paths_among(self, media: Collection[MediaId]) -> dict[MediaId, PurePosixPath]:
        return {medium: self.paths[medium] for medium in media if medium in self.paths}

    def add_card(self, name: str, files: Mapping[str, bytes]) -> str:
        card = self.folder / "cards" / name
        card.mkdir(parents=True)
        for file, content in files.items():
            path = card.joinpath(*PurePosixPath(file).parts)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)
        return str(card)

    def change_file(self, card_folder: str, file: str, content: bytes) -> None:
        Path(card_folder).joinpath(*PurePosixPath(file).parts).write_bytes(content)

    def lose_file(self, card_folder: str, file: str) -> None:
        Path(card_folder).joinpath(*PurePosixPath(file).parts).unlink()

    def deny_file(self, card_folder: str, file: str, code: int = errno.EACCES) -> None:
        deny_reading(self.monkeypatch, Path(card_folder).joinpath(*PurePosixPath(file).parts), code)

    def missing_card(self) -> str:
        return str(self.folder / "cards" / "MISSING_R1")


@dataclass
class _MemoryWorld:
    """FakeSourceFolder and FakeMediaStore in memory."""

    paths: dict[MediaId, PurePosixPath] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.fake_source = FakeSourceFolder()
        self.source: SourceFolder = self.fake_source
        self.store: MediaStore = FakeMediaStore(self.fake_source, self.paths.get)

    def add_card(self, name: str, files: Mapping[str, bytes]) -> str:
        card_folder = f"/cards/{name}"
        self.fake_source.add_card(card_folder, files)
        return card_folder

    def change_file(self, card_folder: str, file: str, content: bytes) -> None:
        self.fake_source.change_file(card_folder, file, content)

    def lose_file(self, card_folder: str, file: str) -> None:
        self.fake_source.lose_file(card_folder, file)

    def deny_file(self, card_folder: str, file: str, code: int = errno.EACCES) -> None:
        self.fake_source.deny_file(card_folder, file, code)

    def missing_card(self) -> str:
        return "/cards/MISSING_R1"


@pytest.fixture(params=["fake", "adapter"])
def world(
    request: pytest.FixtureRequest, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> CardWorld:
    return _MemoryWorld() if request.param == "fake" else _DiskWorld(tmp_path, monkeypatch)


def _timed_clip(time: str) -> bytes:
    """Make an invented clip whose file names the local time at which it started (MR3)."""
    return clip("mp4", "mpeg4", tags={"creation_time": f"{time}.000000Z"})


def _invented_card() -> dict[str, bytes]:
    # Two photos share a name in two folders, as a camera writes them when its counter turns over.
    return {
        "DCIM/101MEDIA/IMG_0001.JPG": photo("JPEG"),
        "DCIM/100MEDIA/IMG_0001.JPG": photo("JPEG", size=(48, 32)),
        "DCIM/100MEDIA/CLIP_0002.AVI": clip("avi", "mpeg4"),
    }


def _medium() -> MediaId:
    return MediaId(uuid.uuid4())


def test_files_lists_each_file_once_by_its_path_in_the_card_folder(world: CardWorld) -> None:
    card = _invented_card()
    card_folder = world.add_card("CAM03_R4", card)

    files = world.source.files(card_folder).files

    assert [file.file for file in files] == sorted(card)
    assert [file.file_name for file in files] == [PurePosixPath(path).name for path in sorted(card)]
    assert [file.size_bytes for file in files] == [len(card[path]) for path in sorted(card)]
    assert [file.fingerprint for file in files] == [
        hashlib.sha256(card[path]).hexdigest() for path in sorted(card)
    ]


def test_files_come_in_the_order_of_their_paths_whatever_order_they_were_written_in(
    world: CardWorld,
) -> None:
    paths = [
        f"DCIM/{folder}MEDIA/IMG_{number:04}.JPG"
        for folder in (100, 101, 102)
        for number in range(12)
    ]
    # Ordered by each path's hash, neither sorted nor reversed, so no disk lists them in order.
    written = sorted(paths, key=lambda path: hashlib.sha256(path.encode()).digest())
    card_folder = world.add_card("CAM03_R4", dict.fromkeys(written, b"invented bytes"))

    files = world.source.files(card_folder).files

    assert [file.file for file in files] == sorted(paths)


def test_files_reads_each_file_with_the_reader_of_its_format(world: CardWorld) -> None:
    card_folder = world.add_card("CAM03_R4", _invented_card())

    kinds = {file.file: file.reading.kind for file in world.source.files(card_folder).files}

    assert kinds == {
        "DCIM/100MEDIA/CLIP_0002.AVI": MediaKind.CLIP,
        "DCIM/100MEDIA/IMG_0001.JPG": MediaKind.STILL,
        "DCIM/101MEDIA/IMG_0001.JPG": MediaKind.STILL,
    }


def test_an_empty_card_folder_has_no_files(world: CardWorld) -> None:
    card_folder = world.add_card("CAM03_R5", {})

    assert world.source.files(card_folder).files == ()


def test_reading_a_card_folder_twice_gives_the_same_files(world: CardWorld) -> None:
    card_folder = world.add_card("CAM03_R4", _invented_card())

    first = world.source.files(card_folder)

    assert world.source.files(card_folder) == first


def test_a_card_folder_that_cannot_be_read_raises_an_os_error(world: CardWorld) -> None:
    with pytest.raises(OSError, match="MISSING_R1"):
        world.source.files(world.missing_card())


def test_a_card_folder_that_cannot_be_read_is_unreadable(world: CardWorld) -> None:
    assert world.source.problem(world.missing_card()) is CardProblem.UNREADABLE


REFUSALS = pytest.mark.parametrize("code", [errno.EACCES, errno.EIO], ids=["denied", "damaged"])
"""A file without read permission and a file on a damaged part of the card (UC-14 main.4)."""


@REFUSALS
def test_a_file_whose_bytes_cannot_be_read_is_listed_apart(world: CardWorld, code: int) -> None:
    card = _invented_card()
    card_folder = world.add_card("CAM03_R4", card)
    for file in ("DCIM/100MEDIA/IMG_0001.JPG", "DCIM/100MEDIA/CLIP_0002.AVI"):
        world.deny_file(card_folder, file, code)

    contents = world.source.files(card_folder)

    assert [file.file for file in contents.files] == ["DCIM/101MEDIA/IMG_0001.JPG"]
    assert [file.file for file in contents.unread] == [
        "DCIM/100MEDIA/CLIP_0002.AVI",
        "DCIM/100MEDIA/IMG_0001.JPG",
    ]
    unread = contents.unread[1]
    assert (unread.file_name, unread.size_bytes) == (
        "IMG_0001.JPG",
        len(card["DCIM/100MEDIA/IMG_0001.JPG"]),
    )


def test_a_card_of_which_no_file_can_be_read_raises_an_os_error(world: CardWorld) -> None:
    card = _invented_card()
    card_folder = world.add_card("CAM03_R4", card)
    for file in card:
        world.deny_file(card_folder, file)

    with pytest.raises(OSError, match="can be read"):
        world.source.files(card_folder)


@REFUSALS
def test_a_card_of_an_archive_takes_the_time_of_its_first_photo_that_reads(
    world: CardWorld, code: int
) -> None:
    card = {
        "DCIM/100MEDIA/CLIP_0000.MP4": _timed_clip("2025-05-01T07:00:00"),
        "DCIM/100MEDIA/IMG_0001.JPG": photo("JPEG", tags=exif(time="2025:05:01 08:00:00")),
        "DCIM/100MEDIA/IMG_0002.JPG": photo("JPEG", tags=exif(time="2025:05:02 09:00:00")),
    }
    card_folder = world.add_card("CAM03_R4", card)
    world.deny_file(card_folder, "DCIM/100MEDIA/IMG_0001.JPG", code)
    archive = ArchiveSource(location="this computer", top_folder=str(Path(card_folder).parent))

    (folder,) = world.source.read_tree(archive).folders

    assert folder.first_photo_time == dt.datetime.fromisoformat("2025-05-02T09:00:00")


@pytest.mark.parametrize(
    ("clips", "expected"),
    [
        ({"MOV_0001.MP4": b"this is no video"}, None),
        (
            {
                "MOV_0001.MP4": b"this is no video",
                "MOV_9.MP4": _timed_clip("2025-05-02T09:00:00"),
                "MOV_10.MP4": _timed_clip("2025-05-03T10:00:00"),
            },
            dt.datetime.fromisoformat("2025-05-02T09:00:00"),
        ),
    ],
    ids=["no clip holds a time", "the first clip with a time"],
)
def test_a_card_of_an_archive_whose_photos_give_no_bytes_takes_the_time_of_a_clip(
    world: CardWorld, clips: Mapping[str, bytes], expected: dt.datetime | None
) -> None:
    card = {"DCIM/100MEDIA/IMG_0001.JPG": photo("JPEG")}
    card |= {f"DCIM/100MEDIA/{name}": content for name, content in clips.items()}
    card_folder = world.add_card("CAM03_R4", card)
    world.deny_file(card_folder, "DCIM/100MEDIA/IMG_0001.JPG")
    archive = ArchiveSource(location="this computer", top_folder=str(Path(card_folder).parent))

    (folder,) = world.source.read_tree(archive).folders

    assert folder.first_photo_time == expected


@pytest.mark.parametrize(
    "card",
    [
        {"DCIM/100MEDIA/MOV_0001.MP4": _timed_clip("2025-05-01T07:00:00")},
        {
            "DCIM/100MEDIA/IMG_0001.JPG": photo("JPEG", tags=exif(time=None)),
            "DCIM/100MEDIA/IMG_0002.JPG": photo("JPEG", tags=exif(time="2025:05:02 09:00:00")),
        },
    ],
    ids=["no photo", "a first photo without a time"],
)
def test_a_card_of_an_archive_takes_no_time_without_one_in_its_first_photo(
    world: CardWorld, card: Mapping[str, bytes]
) -> None:
    card_folder = world.add_card("CAM03_R4", card)
    archive = ArchiveSource(location="this computer", top_folder=str(Path(card_folder).parent))

    (folder,) = world.source.read_tree(archive).folders

    assert folder.first_photo_time is None


def test_a_card_of_an_archive_whose_photos_all_fail_to_read_raises_an_os_error(
    world: CardWorld,
) -> None:
    card = {
        "DCIM/100MEDIA/IMG_0001.JPG": photo("JPEG"),
        "DCIM/100MEDIA/IMG_0002.JPG": photo("JPEG", size=(48, 32)),
    }
    card_folder = world.add_card("CAM03_R4", card)
    for file in card:
        world.deny_file(card_folder, file)
    archive = ArchiveSource(location="this computer", top_folder=str(Path(card_folder).parent))

    with pytest.raises(PermissionError):
        world.source.read_tree(archive)


def test_a_copied_file_is_held_and_reads_back_whole(world: CardWorld) -> None:
    card = _invented_card()
    card_folder = world.add_card("CAM03_R4", card)
    file = world.source.files(card_folder).files[1]
    medium = _medium()
    # Another medium holds the first path of the file, so its record carries a path with a mark.
    path = store_path(card_folder, file).with_name("IMG_0001-9f3a61c0.JPG")
    world.paths[medium] = path

    copied = world.store.copy_file(file, card_folder, path)

    assert copied
    assert world.store.holds(medium)
    assert world.store.read(medium) == card[file.file]


def test_a_file_changed_since_its_reading_fails_its_check_and_stays_out(world: CardWorld) -> None:
    card_folder = world.add_card("CAM03_R4", _invented_card())
    file = world.source.files(card_folder).files[1]
    medium = _medium()
    world.paths[medium] = store_path(card_folder, file)
    world.change_file(card_folder, file.file, b"bytes that a faulty card returned")

    copied = world.store.copy_file(file, card_folder, store_path(card_folder, file))

    assert not copied
    assert not world.store.holds(medium)


def test_a_removed_file_leaves_its_medium_without_a_local_file(world: CardWorld) -> None:
    card_folder = world.add_card("CAM03_R4", _invented_card())
    file = world.source.files(card_folder).files[0]
    medium = _medium()
    world.paths[medium] = store_path(card_folder, file)
    world.store.copy_file(file, card_folder, store_path(card_folder, file))

    world.store.remove_file(medium)

    assert not world.store.holds(medium)
    with pytest.raises(FileNotFoundError):
        world.store.read(medium)


def test_removing_a_medium_without_a_local_file_changes_nothing(world: CardWorld) -> None:
    held, absent, unknown = _medium(), _medium(), _medium()
    card_folder = world.add_card("CAM03_R4", _invented_card())
    file = world.source.files(card_folder).files[0]
    world.paths[held] = store_path(card_folder, file)
    world.paths[absent] = PurePosixPath("CAM03_R4/DCIM/100MEDIA/IMG_9999.JPG")
    world.store.copy_file(file, card_folder, store_path(card_folder, file))

    world.store.remove_file(absent)
    world.store.remove_file(unknown)

    assert world.store.holds(held)


def test_a_medium_without_a_path_is_not_held_and_cannot_be_read(world: CardWorld) -> None:
    medium = _medium()

    assert not world.store.holds(medium)
    with pytest.raises(FileNotFoundError):
        world.store.read(medium)


def test_free_space_counts_bytes(world: CardWorld) -> None:
    free = world.store.free_space()

    assert isinstance(free, int)
    assert free >= 0


def test_a_copy_removed_by_its_path_leaves_the_other_copies(world: CardWorld) -> None:
    card_folder = world.add_card("CAM03_R4", _invented_card())
    files = world.source.files(card_folder).files[:2]
    kept, removed = _medium(), _medium()
    for medium, file in zip((kept, removed), files, strict=True):
        world.paths[medium] = store_path(card_folder, file)
        world.store.copy_file(file, card_folder, world.paths[medium])

    world.store.remove_copy(world.paths[removed])
    world.store.remove_copy(PurePosixPath("CAM03_R4/DCIM/100MEDIA/IMG_9999.JPG"))

    assert world.store.held_among([kept, removed]) == {kept}


def test_copying_a_file_that_left_the_card_raises_an_os_error(world: CardWorld) -> None:
    card_folder = world.add_card("CAM03_R4", _invented_card())
    file = world.source.files(card_folder).files[0]
    world.lose_file(card_folder, file.file)

    with pytest.raises(OSError, match="CLIP_0002"):
        world.store.copy_file(file, card_folder, store_path(card_folder, file))
