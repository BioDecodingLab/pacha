"""The key of the data folder over the starts of a core, and the files that lose it (D-880).

Each test plays a computer: a data folder on the disk and a fake of the secure store. A start of
the core is one ``data_folder_unlocked`` block.
"""

import shutil
from contextlib import closing
from pathlib import Path
from typing import Final

import pytest

from pacha.local_api import data_folder_lock
from pacha.local_api.data_folder_lock import (
    IDENTITY_FILE,
    SET_ASIDE_FOLDER,
    data_folder_unlocked,
    kept_key,
)
from pacha.local_api.synchronisation_parts import OUTGOING_FOLDER
from pacha.shared_kernel.own_lock import (
    DataFolderId,
    FileKey,
    WrongKeyError,
    open_file,
    read_locked,
    save_locked,
)
from pacha.synchronisation.ports import SecretStoreError
from tests.support.secret_stores import FakeComputerKeyStore

REGISTER: Final = "register.sqlite3"
WAITING: Final = Path(OUTGOING_FOLDER) / "0001.jsonl"
A_RECORD: Final = b'{"text":"an invented record"}'


class RefusingStore(FakeComputerKeyStore):
    """A secure store that does not answer, as one that is locked."""

    def keep_folder_key(self, folder: DataFolderId, key: FileKey) -> None:
        """Refuse to keep a key.

        Raises:
            SecretStoreError: Always.
        """
        del folder, key
        message = "the secure store is locked"
        raise SecretStoreError(message)

    def folder_key_of(self, folder: DataFolderId) -> FileKey | None:
        """Refuse to give a key.

        Raises:
            SecretStoreError: Always.
        """
        del folder
        message = "the secure store is locked"
        raise SecretStoreError(message)


class FullStore(FakeComputerKeyStore):
    """A secure store that answers that it holds no key and refuses to keep a new one."""

    def keep_folder_key(self, folder: DataFolderId, key: FileKey) -> None:
        """Refuse to keep a key.

        Raises:
            SecretStoreError: Always.
        """
        del folder, key
        message = "the secure store is full"
        raise SecretStoreError(message)


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    data = tmp_path / "pacha-data"
    data.mkdir()
    return data


@pytest.fixture
def store() -> FakeComputerKeyStore:
    return FakeComputerKeyStore()


def _use(folder: Path, store: FakeComputerKeyStore) -> bool:
    """Start the core, write one row and one waiting file, stop, and tell whether it lost a key."""
    with data_folder_unlocked(folder, store) as lock:
        with closing(open_file(folder / REGISTER)) as connection:
            connection.execute("PRAGMA journal_mode = wal")
            connection.execute("CREATE TABLE IF NOT EXISTS station (place TEXT)")
            connection.execute("INSERT INTO station VALUES ('El Mirador')")
            connection.commit()
        (folder / OUTGOING_FOLDER).mkdir(exist_ok=True)
        save_locked(folder / WAITING, A_RECORD)
        return lock.loss_untold


def _rows_at_the_next_start(folder: Path, store: FakeComputerKeyStore) -> int:
    with (
        data_folder_unlocked(folder, store) as lock,
        closing(open_file(folder / REGISTER)) as connection,
    ):
        assert not lock.loss_untold
        assert read_locked(folder / WAITING) == A_RECORD
        ((rows,),) = connection.execute("SELECT count(*) FROM station").fetchall()
        return int(rows)


def _everything_in(folder: Path) -> dict[str, bytes]:
    return {
        str(path.relative_to(folder)): path.read_bytes()
        for path in folder.rglob("*")
        if path.is_file()
    }


def test_the_first_start_makes_a_key_that_only_the_store_holds(
    folder: Path, store: FakeComputerKeyStore
) -> None:
    lost = _use(folder, store)

    ((identifier, key),) = store.folder_keys.items()
    assert not lost
    assert str(identifier) in (folder / IDENTITY_FILE).read_text(encoding="utf-8")
    for content in _everything_in(folder).values():
        assert key.secret not in content
        assert key.secret.hex().encode() not in content
    # After the core stopped, its key opens no file any more.
    with pytest.raises(WrongKeyError):
        open_file(folder / REGISTER)


def test_two_data_folders_get_different_keys(folder: Path, store: FakeComputerKeyStore) -> None:
    beside = folder.with_name("beside")
    beside.mkdir()

    _use(folder, store)
    _use(beside, store)

    first, second = store.folder_keys.values()
    assert first != second


def test_a_later_start_opens_the_files_with_the_same_key(
    folder: Path, store: FakeComputerKeyStore
) -> None:
    _use(folder, store)

    assert _rows_at_the_next_start(folder, store) == 1
    assert len(store.folder_keys) == 1


def test_a_data_folder_that_moves_keeps_its_key(folder: Path, store: FakeComputerKeyStore) -> None:
    _use(folder, store)
    moved = folder.with_name("moved")
    folder.rename(moved)

    assert _rows_at_the_next_start(moved, store) == 1


def test_a_lost_key_sets_every_locked_file_aside_and_starts_empty_ones(
    folder: Path, store: FakeComputerKeyStore, caplog: pytest.LogCaptureFixture
) -> None:
    _use(folder, store)
    (folder / "pacha.log").write_text("a line", encoding="utf-8")
    # The process ended without closing its files, so the log of the last writes stayed.
    (folder / f"{REGISTER}-wal").write_bytes(b"the last writes")
    before = _everything_in(folder)
    store.folder_keys.clear()

    with data_folder_unlocked(folder, store) as lock:
        assert lock.loss_untold
        assert not (folder / REGISTER).exists()
        assert not (folder / OUTGOING_FOLDER).exists()

    kept = folder / SET_ASIDE_FOLDER / "1"
    del before["pacha.log"]
    # The old identifier stays beside its files, so a key that comes back still finds them.
    assert _everything_in(kept) == before
    assert (folder / "pacha.log").read_text(encoding="utf-8") == "a line"
    assert (folder / IDENTITY_FILE).read_bytes() != before[IDENTITY_FILE]
    (key,) = store.folder_keys.values()
    (line,) = [record.getMessage() for record in caplog.records]
    assert str(kept) in line
    assert key.secret.hex() not in caplog.text
    # The next start finds the new key.
    _use(folder, store)
    assert kept_key(folder, store) == key


def test_a_loss_stays_untold_until_the_window_heard_of_it(
    folder: Path, store: FakeComputerKeyStore
) -> None:
    _use(folder, store)
    store.folder_keys.clear()

    # A power cut ends the first start before the window reads the news.
    with data_folder_unlocked(folder, store):
        pass
    with data_folder_unlocked(folder, store) as lock:
        assert lock.loss_untold
        lock.note_told()

    with data_folder_unlocked(folder, store) as lock:
        assert not lock.loss_untold


def test_a_second_loss_leaves_the_files_of_the_first_in_their_place(
    folder: Path, store: FakeComputerKeyStore
) -> None:
    for _ in range(2):
        _use(folder, store)
        store.folder_keys.clear()

    with data_folder_unlocked(folder, store):
        pass

    aside = folder / SET_ASIDE_FOLDER
    assert sorted(path.name for path in aside.iterdir()) == ["1", "2"]
    assert all((place / REGISTER).is_file() for place in aside.iterdir())


def test_a_loss_after_a_person_deleted_an_earlier_folder_takes_a_number_that_is_free(
    folder: Path, store: FakeComputerKeyStore
) -> None:
    aside = folder / SET_ASIDE_FOLDER
    for _ in range(3):
        _use(folder, store)
        store.folder_keys.clear()
        with data_folder_unlocked(folder, store):
            pass
    shutil.rmtree(aside / "1")
    shutil.rmtree(aside / "2")
    # macOS leaves this file in a folder that a person opened.
    (aside / ".DS_Store").touch()
    before = _everything_in(aside)
    _use(folder, store)
    store.folder_keys.clear()

    with data_folder_unlocked(folder, store) as lock:
        assert lock.loss_untold

    assert {path.name for path in aside.iterdir()} == {".DS_Store", "3", "4"}
    assert before.items() <= _everything_in(aside).items()


def test_a_power_cut_after_the_files_moved_still_tells_of_the_loss(
    folder: Path, store: FakeComputerKeyStore, monkeypatch: pytest.MonkeyPatch
) -> None:
    _use(folder, store)
    store.folder_keys.clear()

    def cut(path: Path, content: bytes) -> None:
        del path, content
        message = "the power went"
        raise OSError(message)

    with monkeypatch.context() as patched:
        patched.setattr(data_folder_lock, "save_whole", cut)
        with pytest.raises(OSError, match="the power went"), data_folder_unlocked(folder, store):
            pass

    with data_folder_unlocked(folder, store) as lock:
        assert lock.loss_untold
        assert not (folder / REGISTER).exists()


def test_a_start_that_cannot_move_the_files_finds_the_loss_again(
    folder: Path, store: FakeComputerKeyStore
) -> None:
    _use(folder, store)
    store.folder_keys.clear()
    # A file in the folder's place stops the move, as a disk without room or without rights does.
    in_the_way = folder / SET_ASIDE_FOLDER
    in_the_way.touch()

    with pytest.raises(FileExistsError), data_folder_unlocked(folder, store):
        pass
    in_the_way.unlink()

    with data_folder_unlocked(folder, store) as lock:
        assert lock.loss_untold
        assert not (folder / REGISTER).exists()


def test_a_store_that_keeps_no_new_key_leaves_the_files_in_their_place(
    folder: Path, store: FakeComputerKeyStore
) -> None:
    _use(folder, store)
    before = _everything_in(folder)

    with pytest.raises(SecretStoreError, match="full"), data_folder_unlocked(folder, FullStore()):
        pass

    assert _everything_in(folder) == before


def test_an_identity_that_the_system_refuses_to_read_is_no_lost_key(
    folder: Path, store: FakeComputerKeyStore
) -> None:
    _use(folder, store)
    # No system reads a folder as a file, so a folder in the file's place refuses on each of them.
    (folder / IDENTITY_FILE).rename(folder / "kept.json")
    (folder / IDENTITY_FILE).mkdir()
    before = _everything_in(folder)

    with pytest.raises(OSError, match=IDENTITY_FILE), data_folder_unlocked(folder, store):
        pass

    assert _everything_in(folder) == before
    assert not (folder / SET_ASIDE_FOLDER).exists()
    assert len(store.folder_keys) == 1


@pytest.mark.parametrize("left", ["{damaged", None], ids=["damaged", "missing"])
def test_files_without_their_identity_are_set_aside_too(
    folder: Path, store: FakeComputerKeyStore, left: str | None
) -> None:
    _use(folder, store)
    (folder / IDENTITY_FILE).unlink()
    if left is not None:
        (folder / IDENTITY_FILE).write_text(left, encoding="utf-8")

    with data_folder_unlocked(folder, store) as lock:
        assert lock.loss_untold

    assert (folder / SET_ASIDE_FOLDER / "1" / REGISTER).is_file()


def test_a_copy_of_the_folder_on_another_computer_does_not_open(
    folder: Path, store: FakeComputerKeyStore
) -> None:
    _use(folder, store)
    stolen = folder.with_name("stolen")
    shutil.copytree(folder, stolen)

    with data_folder_unlocked(stolen, FakeComputerKeyStore()) as lock:
        assert lock.loss_untold
        assert not (stolen / REGISTER).exists()

    assert _rows_at_the_next_start(folder, store) == 1


@pytest.mark.parametrize("used", [False, True], ids=["first-start", "later-start"])
def test_a_store_that_does_not_answer_changes_nothing_on_the_disk(
    folder: Path,
    store: FakeComputerKeyStore,
    used: bool,  # noqa: FBT001  # pytest gives each parameter by its name.
) -> None:
    if used:
        _use(folder, store)
    before = _everything_in(folder)

    with (
        pytest.raises(SecretStoreError, match="locked"),
        data_folder_unlocked(folder, RefusingStore(folder_keys=store.folder_keys)),
    ):
        pass

    assert _everything_in(folder) == before
    assert not (folder / SET_ASIDE_FOLDER).exists()


def test_asking_for_the_kept_key_changes_nothing(folder: Path, store: FakeComputerKeyStore) -> None:
    assert kept_key(folder, store) is None
    assert _everything_in(folder) == {}
    assert store.folder_keys == {}
