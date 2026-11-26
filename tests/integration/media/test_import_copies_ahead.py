"""The import copies a card through the real store, several files ahead, and loses no rule of D-584.

The local store copies the next files of a card on threads of their own while the import records
the file before them (QA-6). These tests import invented photos from a real card folder into a
real store folder and check the rules that the copy must keep: a copy whose bytes differ from the
reading never takes its name, every file recorded as available has its copy on disk, and a card
that stops or is cancelled leaves no copy that no medium names (UC-14 main.4, E3.1, V15.2; QA-4).
"""

import dataclasses
import datetime as dt
import re
from collections.abc import Iterable, Iterator, Sequence
from contextlib import AbstractContextManager
from pathlib import Path, PurePosixPath
from types import TracebackType
from typing import Self, cast

import pytest

from pacha.media.adapters import CardFolder, LocalMediaStore
from pacha.media.card_files import CardFile
from pacha.media.ports import CardCopier
from pacha.media.service import MediaService
from pacha.media.tables import CardMediumRow, MediaRow
from pacha.shared_kernel.enumerations import FileState, TaskKind, TaskState
from pacha.shared_kernel.identifiers import MediaId
from tests.support.media_world import FIRST_PHOTO, MediaWorld, jpeg

FILES = 8

type _PathsAndStates = Iterable[tuple[str, str]]
"""Each medium's path in the store and the state of its file, as Peewee gives them."""

CHANGED = "DCIM/100MEDIA/IMG_0002.JPG"
PULLED = "DCIM/100MEDIA/IMG_0003.JPG"


def _card(root: Path) -> Path:
    """Write a card of photos taken 10 seconds apart, each with bytes of its own."""
    photos = root / "CAM03_R4" / "DCIM" / "100MEDIA"
    photos.mkdir(parents=True)
    for number in range(FILES):
        taken = FIRST_PHOTO + dt.timedelta(seconds=10 * number)
        photos.joinpath(f"IMG_{number:04d}.JPG").write_bytes(jpeg(taken))
    return root / "CAM03_R4"


class _ChangedAfterReading(CardFolder):
    """A card folder on which one file changes after the import read it, or leaves the card."""

    def __init__(
        self, card: Path, *, changed: str | None = None, pulled: str | None = None
    ) -> None:
        super().__init__()
        self._card, self._changed, self._pulled = card, changed, pulled

    def files(self, card_folder: str) -> list[CardFile]:
        found = super().files(card_folder)
        if self._changed is not None:
            path = self._card.joinpath(*PurePosixPath(self._changed).parts)
            path.write_bytes(path.read_bytes() + b"changed")
        if self._pulled is not None:
            self._card.joinpath(*PurePosixPath(self._pulled).parts).unlink()
        return found


class _CancelledAfter(LocalMediaStore):
    """A local store whose import is cancelled once the import received a number of copies."""

    def __init__(self, world: MediaWorld, root: Path, copies: int) -> None:
        super().__init__(root, lambda medium: _path(world, medium))
        self._world, self._copies = world, copies

    def copier(self, card_folder: str) -> AbstractContextManager[CardCopier]:
        return _Cancelling(super().copier(card_folder), self._world, self._copies)


class _Cancelling:
    """Wraps the store's copier and cancels the import's task on the import's own thread."""

    def __init__(
        self, inner: AbstractContextManager[CardCopier], world: MediaWorld, copies: int
    ) -> None:
        self._inner, self._world, self._left = inner, world, copies
        self._copier: CardCopier | None = None

    def __enter__(self) -> Self:
        self._copier = self._inner.__enter__()
        return self

    def __exit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        trace: TracebackType | None,
    ) -> None:
        self._inner.__exit__(kind, error, trace)

    def copy(self, file: CardFile, then: Sequence[CardFile]) -> bool:
        assert self._copier is not None
        copied = self._copier.copy(file, then)
        self._left -= 1
        if self._left == 0:
            [running] = [t for t in self._world.tasks() if t.state is TaskState.RUNNING]
            self._world.shell.service.cancel_task(self._world.coordinator, running.task)
        return copied


def _path(world: MediaWorld, medium: MediaId) -> PurePosixPath | None:
    with world.own.bound():
        row = CardMediumRow.get_or_none(CardMediumRow.id == str(medium))
    return None if row is None else PurePosixPath(str(row.store_path))


@pytest.fixture
def world(tmp_path: Path) -> Iterator[MediaWorld]:
    with MediaWorld.open(tmp_path / "world") as opened:
        yield opened


def _import(world: MediaWorld, card: Path, source: CardFolder, store: LocalMediaStore) -> None:
    ports = dataclasses.replace(world.ports, source=source, store=store)
    MediaService(world.own, ports).import_card(world.coordinator, world.confirmation(str(card)))


def _stored(root: Path) -> set[str]:
    """Give the path of every file in the store, hidden ones included."""
    return {path.relative_to(root).as_posix() for path in root.rglob("*") if path.is_file()}


def _states(world: MediaWorld) -> dict[str, FileState]:
    """Give the state of each recorded medium's file, by its path in the store."""
    with world.own.bound():
        rows = (
            CardMediumRow.select(CardMediumRow.store_path, MediaRow.file_state)
            .join(MediaRow, on=MediaRow.id == CardMediumRow.id)
            .tuples()
        )
        # Peewee gives each row as a plain tuple, which its stubs do not say.
        pairs = cast("_PathsAndStates", rows)
        return {path: FileState(state) for path, state in pairs}


def test_a_copy_whose_bytes_differ_never_takes_its_name_and_its_medium_stays_unverified(
    world: MediaWorld, tmp_path: Path
) -> None:
    card, root = _card(tmp_path / "cards"), tmp_path / "store"

    _import(
        world,
        card,
        _ChangedAfterReading(card, changed=CHANGED),
        LocalMediaStore(root, lambda m: _path(world, m)),
    )

    states = _states(world)
    assert states.pop(f"CAM03_R4/{CHANGED}") is FileState.UNVERIFIED
    assert set(states.values()) == {FileState.AVAILABLE}
    # No hidden partial copy stays beside the copies that matched.
    assert _stored(root) == set(states)


def test_a_card_pulled_out_leaves_a_copy_on_disk_for_each_file_recorded_available(
    world: MediaWorld, tmp_path: Path
) -> None:
    # Arrange: the fourth file leaves the card after the read, while the store copies the files
    # after it ahead of the import.
    card, root = _card(tmp_path / "cards"), tmp_path / "store"
    pulled = _ChangedAfterReading(card, pulled=PULLED)

    # Act
    with pytest.raises(FileNotFoundError):
        _import(world, card, pulled, LocalMediaStore(root, lambda m: _path(world, m)))

    # Assert: the first three files are available with their copies, the fourth is recorded
    # unverified, and the copies made ahead of the fourth left the store with no medium.
    states = _states(world)
    assert states.pop(f"CAM03_R4/{PULLED}") is FileState.UNVERIFIED
    assert set(states.values()) == {FileState.AVAILABLE}
    assert len(states) == 3
    assert _stored(root) == set(states)


def test_an_import_resumed_after_a_card_pulled_out_copies_every_file_once(
    world: MediaWorld, tmp_path: Path
) -> None:
    card, root = _card(tmp_path / "cards"), tmp_path / "store"
    kept = card.joinpath(PULLED).read_bytes()
    store = LocalMediaStore(root, lambda m: _path(world, m))
    with pytest.raises(FileNotFoundError):
        _import(world, card, _ChangedAfterReading(card, pulled=PULLED), store)
    card.joinpath(PULLED).write_bytes(kept)

    _import(world, card, CardFolder(), store)

    states = _states(world)
    assert len(states) == FILES
    assert set(states.values()) == {FileState.AVAILABLE}
    assert _stored(root) == set(states)


def test_a_cancelled_import_leaves_no_copy_in_the_store_not_even_those_made_ahead(
    world: MediaWorld, tmp_path: Path
) -> None:
    card, root = _card(tmp_path / "cards"), tmp_path / "store"

    _import(world, card, CardFolder(), _CancelledAfter(world, root, copies=2))

    assert world.card_media() == []
    assert _stored(root) == set()
    [task] = [t for t in world.tasks() if t.kind is TaskKind.IMPORT]
    assert task.state is TaskState.CANCELLED


def test_a_copy_made_ahead_stays_hidden_until_the_import_keeps_it(tmp_path: Path) -> None:
    # Arrange: two files staged, as CopyAhead stages the next files of a card.
    card, root = _card(tmp_path / "cards"), tmp_path / "store"
    store = LocalMediaStore(root, lambda _medium: None)
    first, second = sorted(CardFolder().files(str(card)), key=lambda file: file.file)[:2]
    kept, dropped = store.stage_file(first, str(card)), store.stage_file(second, str(card))
    assert kept is not None
    assert dropped is not None
    hidden = _stored(root)

    # Act: the import keeps the first, and its stop drops the second.
    kept.keep()
    dropped.drop()

    # Assert: before the import's turn, a power cut would have left only hidden copies.
    assert len(hidden) == 2
    assert all(PurePosixPath(path).name.startswith(".") for path in hidden)
    assert _stored(root) == {f"CAM03_R4/{first.file}"}


def test_a_copy_that_cannot_take_its_name_leaves_the_store(tmp_path: Path) -> None:
    card, root = _card(tmp_path / "cards"), tmp_path / "store"
    store = LocalMediaStore(root, lambda _medium: None)
    first = min(CardFolder().files(str(card)), key=lambda file: file.file)
    staged = store.stage_file(first, str(card))
    assert staged is not None
    # A folder in the copy's place makes the rename fail on every system.
    staged.target.mkdir()

    with pytest.raises(OSError, match=re.escape(staged.target.name)):
        staged.keep()

    assert _stored(root) == set()
