"""Tests of the copiers through which the import copies a card's files into the local store."""

import dataclasses
import threading
from pathlib import PurePosixPath

import pytest

from pacha.media.card_files import CardFile
from pacha.media.copies import CopyAhead, OneAtATime
from tests.support.media import card_file_of


@dataclasses.dataclass
class _Store:
    """Records which files a copier copied, named and removed, from any of its threads."""

    failing: set[str] = dataclasses.field(default_factory=set)
    differing: set[str] = dataclasses.field(default_factory=set)
    copied: list[str] = dataclasses.field(default_factory=list)
    removed: list[str] = dataclasses.field(default_factory=list)
    paths: dict[str, PurePosixPath] = dataclasses.field(default_factory=dict)
    staged: dict[str, threading.Event] = dataclasses.field(default_factory=dict)
    lock: threading.Lock = dataclasses.field(default_factory=threading.Lock)

    def stage(self, file: CardFile) -> "_Staged | None":
        if file.file in self.failing:
            raise OSError(5, "the reader came loose")
        with self.lock:
            self.copied.append(file.file)
        self.done(file).set()
        return None if file.file in self.differing else _Staged(self, file.file)

    def copy(self, file: CardFile, path: PurePosixPath) -> bool:
        staged = self.stage(file)
        if staged is not None:
            staged.keep(path)
        return staged is not None

    def done(self, file: CardFile) -> threading.Event:
        """Give the event that a thread sets once the file's hidden copy is written."""
        with self.lock:
            return self.staged.setdefault(file.file, threading.Event())


@dataclasses.dataclass(frozen=True)
class _Staged:
    """A hidden copy of one file, which tells the store when it is named or removed."""

    store: _Store
    file: str

    def keep(self, path: PurePosixPath) -> None:
        with self.store.lock:
            self.store.paths[self.file] = path

    def drop(self) -> None:
        with self.store.lock:
            self.store.removed.append(self.file)


def _path(file: CardFile) -> PurePosixPath:
    """Give the path that the import chose for a file, which the file alone does not tell."""
    return PurePosixPath("CAM03_R4") / file.file


def _files(count: int) -> list[CardFile]:
    return [card_file_of(bytes([n]), f"DCIM/IMG_{n:04d}.JPG") for n in range(count)]


def test_each_file_is_copied_once_when_the_copier_started_it_ahead() -> None:
    store, files = _Store(), _files(5)

    with CopyAhead(store.stage, ahead=2) as copier:
        results = [
            copier.copy(file, _path(file), files[n + 1 : n + 3]) for n, file in enumerate(files)
        ]

    assert results == [True] * 5
    assert sorted(store.copied) == [file.file for file in files]
    assert list(store.paths) == [file.file for file in files]
    assert store.paths == {file.file: _path(file) for file in files}
    assert not store.removed


def test_a_copy_made_ahead_takes_its_name_only_when_the_import_asks_for_its_file() -> None:
    # Arrange: the copier starts files 1 and 2 while the import asks for file 0.
    store, files = _Store(), _files(3)

    with CopyAhead(store.stage, ahead=2) as copier:
        copier.copy(files[0], _path(files[0]), files[1:])
        assert store.done(files[1]).wait(10)
        assert store.done(files[2]).wait(10)

        # Act: the import records file 0, and only then asks for file 1.
        named_before = list(store.paths)
        copier.copy(files[1], _path(files[1]), files[2:])

        # Assert: a power cut before the second ask would have left files 1 and 2 hidden.
        assert named_before == [files[0].file]
        assert list(store.paths) == [files[0].file, files[1].file]


def test_the_copier_starts_no_more_files_than_its_window() -> None:
    store, files = _Store(), _files(6)

    with CopyAhead(store.stage, ahead=2) as copier:
        copier.copy(files[0], _path(files[0]), files[1:])
        started = set(store.copied)
        copier.copy(files[1], _path(files[1]), files[2:4])
        copier.copy(files[2], _path(files[2]), files[3:4])
        copier.copy(files[3], _path(files[3]), ())

    assert started <= {file.file for file in files[:3]}
    assert sorted(store.copied) == [file.file for file in files[:4]]


def test_a_file_started_ahead_and_never_asked_for_leaves_the_store() -> None:
    # Arrange: the copier starts files 1 and 2 ahead, then the import skips file 1, which
    # another computer recorded meanwhile (UC-14 E16.1).
    store, files = _Store(), _files(3)

    with CopyAhead(store.stage, ahead=2) as copier:
        # Act
        copier.copy(files[0], _path(files[0]), files[1:])
        copier.copy(files[2], _path(files[2]), ())

        # Assert: the copy leaves at the import's next file, before the copier closes.
        assert store.removed == [files[1].file]
        assert list(store.paths) == [files[0].file, files[2].file]


def test_closing_the_copier_removes_the_copies_still_ahead_of_the_import() -> None:
    store, files = _Store(), _files(4)

    with CopyAhead(store.stage, ahead=3) as copier:
        copier.copy(files[0], _path(files[0]), files[1:])

    assert sorted(store.removed) == [file.file for file in files[1:]]


def test_a_copy_ahead_that_failed_or_differs_has_nothing_to_remove() -> None:
    store, files = _Store(), _files(3)
    store.failing.add(files[1].file)
    store.differing.add(files[2].file)

    with CopyAhead(store.stage, ahead=2) as copier:
        copier.copy(files[0], _path(files[0]), files[1:])

    assert not store.removed


def test_a_failed_copy_raises_when_the_import_asks_for_its_file() -> None:
    store, files = _Store(), _files(3)
    store.failing.add(files[1].file)

    with CopyAhead(store.stage, ahead=2) as copier:
        assert copier.copy(files[0], _path(files[0]), files[1:])
        with pytest.raises(OSError, match="reader came loose"):
            copier.copy(files[1], _path(files[1]), files[2:])

    assert store.removed == [files[2].file]


def test_a_copy_that_differs_gives_false() -> None:
    store, files = _Store(), _files(2)
    store.differing.add(files[1].file)

    with CopyAhead(store.stage, ahead=1) as copier:
        results = [
            copier.copy(files[0], _path(files[0]), files[1:]),
            copier.copy(files[1], _path(files[1]), ()),
        ]

    assert results == [True, False]
    assert list(store.paths) == [files[0].file]


def test_one_at_a_time_copies_only_the_file_asked_for() -> None:
    store, files = _Store(), _files(3)

    with OneAtATime(store.copy) as copier:
        result = copier.copy(files[0], _path(files[0]), files[1:])

    assert result
    assert store.copied == [files[0].file]
