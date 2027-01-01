"""PACHA's own lock over real files: who opens them, and what a wrong key says (D-880, QA-0).

Each test makes a data folder with a key of its own, so it never leans on the key that the whole
test session uses.
"""

import sqlite3
from collections.abc import Iterator
from contextlib import closing
from functools import partial
from pathlib import Path
from typing import Final

import pytest
from hypothesis import given
from hypothesis import strategies as st
from sqlcipher3 import dbapi2 as sqlcipher

from pacha.shared_kernel.own_lock import (
    FileKey,
    FolderLockedError,
    WrongKeyError,
    attach_file,
    open_file,
    read_locked,
    save_locked,
    unlocked,
)

PLACE: Final = "Quebrada del Nido Viejo"
"""A text that only the holder of the key may read, invented."""
KEY: Final = FileKey(bytes(range(32)))
OTHER_KEY: Final = FileKey(bytes(range(1, 33)))
WAITING: Final = "0001.jsonl"


@pytest.fixture
def folder(tmp_path: Path) -> Iterator[Path]:
    """Give an unlocked data folder whose SQLite file holds one text."""
    data = tmp_path / "pacha-data"
    data.mkdir()
    with unlocked(data, KEY):
        _fill(data / "register.sqlite3")
        yield data


def _fill(path: Path, place: str = PLACE) -> None:
    with closing(open_file(path)) as connection:
        connection.execute("PRAGMA journal_mode = wal")
        connection.execute("CREATE TABLE station (place TEXT)")
        connection.execute("INSERT INTO station VALUES (?)", (place,))
        connection.commit()


def _places(connection: sqlite3.Connection, table: str = "station") -> list[str]:
    query = f"SELECT place FROM {table}"  # noqa: S608  # The test names the table.
    return [place for (place,) in connection.execute(query)]


def _every_byte(folder: Path) -> bytes:
    return b"".join(path.read_bytes() for path in sorted(folder.iterdir()))


def test_pythons_own_sqlite_refuses_the_file_and_its_bytes_show_no_text(folder: Path) -> None:
    path = folder / "register.sqlite3"

    # The reading connection keeps the log beside the file, so the search covers the log too.
    with closing(open_file(path)) as own:
        own.execute("INSERT INTO station VALUES (?)", (PLACE,))
        own.commit()
        assert {file.suffix for file in folder.iterdir()} >= {".sqlite3", ".sqlite3-wal"}
        on_disk = _every_byte(folder)
    with (
        closing(sqlite3.connect(path)) as plain,
        pytest.raises(sqlite3.DatabaseError, match="not a database"),
    ):
        plain.execute("SELECT * FROM sqlite_schema")

    assert PLACE.encode() not in on_disk
    assert b"CREATE TABLE" not in on_disk


def test_the_folders_key_opens_the_file_for_reading_alone(folder: Path) -> None:
    with closing(open_file(folder / "register.sqlite3", read_only=True)) as connection:
        assert _places(connection) == [PLACE]
        with pytest.raises(sqlcipher.OperationalError, match="readonly"):
            connection.execute("DELETE FROM station")


def test_a_read_only_opening_creates_no_file(folder: Path) -> None:
    missing = folder / "missing.sqlite3"

    with pytest.raises(sqlcipher.OperationalError):
        open_file(missing, read_only=True)

    assert not missing.exists()


def test_a_wrong_key_names_the_file_and_never_a_key(folder: Path) -> None:
    path = folder / "register.sqlite3"

    with unlocked(folder, OTHER_KEY), pytest.raises(WrongKeyError) as refusal:
        open_file(path)

    said = repr(refusal.getrepr(style="long", showlocals=True))
    assert str(path) in str(refusal.value)
    for key in (KEY, OTHER_KEY):
        assert key.secret.hex() not in said
        assert repr(key.secret) not in said


def test_a_file_that_does_not_open_is_closed_again(
    folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    connection = sqlcipher.connect(folder / "register.sqlite3")
    monkeypatch.setattr(sqlcipher, "connect", lambda *_place, **_settings: connection)

    with unlocked(folder, OTHER_KEY), pytest.raises(WrongKeyError):
        open_file(folder / "register.sqlite3")

    # Windows neither moves nor deletes a file that a connection still holds.
    with pytest.raises(sqlcipher.ProgrammingError, match="closed"):
        connection.execute("SELECT 1")


def test_a_file_that_another_connection_holds_is_not_taken_for_a_damaged_one(
    folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = folder / "held.sqlite3"
    with closing(open_file(path)) as holder:
        holder.execute("BEGIN EXCLUSIVE")
        # SQLite waits five seconds for a held file by itself, and the test waits for none.
        monkeypatch.setattr(sqlcipher, "connect", partial(sqlcipher.connect, timeout=0))

        with pytest.raises(sqlcipher.OperationalError, match="database is locked"):
            open_file(path)


def test_a_connection_keeps_its_temporary_tables_in_memory(folder: Path) -> None:
    with closing(open_file(folder / "register.sqlite3")) as connection:
        (chosen,) = connection.execute("PRAGMA temp_store").fetchone()
        options = {option for (option,) in connection.execute("PRAGMA compile_options")}

    # 2 stands for the memory. A build with TEMP_STORE=0 would write to the disk all the same.
    assert chosen == 2
    assert "TEMP_STORE=0" not in options


def test_two_new_statements_that_alternate_after_many_others_are_prepared_once(
    folder: Path,
) -> None:
    # The exchange runs about 140 statements on one connection, and this test runs more.
    many = 300
    add = "INSERT INTO station VALUES (?)"
    find = "SELECT 1 FROM station WHERE place = ?"
    prepared: list[int] = []

    def note(action: int, *_names: str | None) -> int:
        # SQLite asks the authoriser once for each INSERT or SELECT that it prepares.
        if action in {sqlite3.SQLITE_INSERT, sqlite3.SQLITE_SELECT}:
            prepared.append(action)
        return sqlite3.SQLITE_OK

    with closing(open_file(folder / "register.sqlite3")) as connection:
        for number in range(many):
            connection.execute(f"SELECT {number}").fetchall()
        connection.set_authorizer(note)

        for place in ("first", "second", "third"):
            connection.execute(add, (place,))
            connection.execute(find, (place,)).fetchall()

    assert prepared == [sqlite3.SQLITE_INSERT, sqlite3.SQLITE_SELECT]


def test_a_plain_file_does_not_open_as_a_locked_one(folder: Path) -> None:
    path = folder / "plain.sqlite3"
    with closing(sqlite3.connect(path)) as plain:
        plain.execute("CREATE TABLE station (place TEXT)")

    with pytest.raises(WrongKeyError, match=r"plain\.sqlite3"):
        open_file(path)


def test_a_file_outside_every_unlocked_folder_does_not_open() -> None:
    # The tests unlock every temporary folder, and the repository may lie in one of them. The root
    # of the disk lies in none, and a read-only opening makes no file there.
    outside = Path(Path(__file__).anchor) / "missing.sqlite3"

    with pytest.raises(FolderLockedError, match=r"missing\.sqlite3"):
        open_file(outside, read_only=True)


def test_the_end_of_the_block_takes_the_key_back(folder: Path) -> None:
    path = folder / "register.sqlite3"

    with unlocked(folder, OTHER_KEY), pytest.raises(WrongKeyError):
        open_file(path)

    with closing(open_file(path)) as connection:
        assert _places(connection) == [PLACE]


def test_one_of_two_cores_that_stops_leaves_the_other_its_key(folder: Path) -> None:
    path = folder / "register.sqlite3"
    first, second = unlocked(folder, KEY), unlocked(folder, KEY)
    with second:
        with first:
            pass

        with closing(open_file(path)) as connection:
            assert _places(connection) == [PLACE]


def test_a_folder_unlocked_by_a_relative_path_opens_by_its_full_one(
    folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(folder.parent)

    with (
        unlocked(Path(folder.name), OTHER_KEY),
        pytest.raises(WrongKeyError, match=r"register\.sqlite3"),
    ):
        open_file(folder / "register.sqlite3")


def test_a_file_opens_by_a_relative_path_too(folder: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(folder)

    with closing(open_file(Path("register.sqlite3"))) as connection:
        assert _places(connection) == [PLACE]


def test_a_folder_inside_the_data_folder_opens_with_its_own_key(folder: Path) -> None:
    inside = folder / "restored"
    inside.mkdir()

    with unlocked(inside, OTHER_KEY):
        _fill(inside / "register.sqlite3", "El Mirador")

        with closing(open_file(inside / "register.sqlite3")) as connection:
            assert _places(connection) == ["El Mirador"]
        with closing(open_file(folder / "register.sqlite3")) as connection:
            assert _places(connection) == [PLACE]


def test_an_attached_file_opens_after_its_neighbour_is_built_again(folder: Path) -> None:
    beside, held = folder / "register.sqlite3", folder / "held.sqlite3"
    with closing(open_file(beside)) as connection:
        attach_file(connection, held, "held")
        connection.execute("CREATE TABLE held.file (place TEXT)")
        connection.execute("INSERT INTO held.file VALUES ('held')")
        connection.commit()
    beside.unlink()
    _fill(beside)

    with closing(open_file(beside)) as connection:
        attach_file(connection, held, "held")

        assert _places(connection, "held.file") == ["held"]


def test_an_attached_file_under_another_key_is_named(folder: Path) -> None:
    inside = folder / "restored"
    inside.mkdir()
    with unlocked(inside, OTHER_KEY):
        _fill(inside / "held.sqlite3")

    with (
        closing(open_file(folder / "register.sqlite3")) as connection,
        pytest.raises(WrongKeyError, match=r"held\.sqlite3"),
    ):
        attach_file(connection, inside / "held.sqlite3", "held")


@pytest.mark.parametrize("length", [0, 31, 33])
def test_a_key_of_another_length_is_refused(length: int) -> None:
    with pytest.raises(ValueError, match=f"32 bytes, not {length}"):
        FileKey(bytes(length))


def test_two_new_keys_differ() -> None:
    assert FileKey.random() != FileKey.random()


def test_a_key_shows_no_byte_of_itself() -> None:
    assert repr(KEY) == str(KEY) == "FileKey()"


@given(content=st.binary())
def test_a_waiting_file_comes_back_whole_and_never_lies_in_the_clear(
    tmp_path_factory: pytest.TempPathFactory, content: bytes
) -> None:
    folder = tmp_path_factory.mktemp("waiting")

    with unlocked(folder, KEY):
        save_locked(folder / WAITING, content)
        locked = (folder / WAITING).read_bytes()

        assert read_locked(folder / WAITING) == content
        # A text of four bytes or more would lie in random bytes by chance once in 2^32 places.
        assert len(content) < len(b"text") or content not in locked


@given(content=st.binary(max_size=64), data=st.data())
def test_a_waiting_file_with_one_changed_byte_is_refused_by_its_name(
    tmp_path_factory: pytest.TempPathFactory, content: bytes, data: st.DataObject
) -> None:
    folder = tmp_path_factory.mktemp("waiting")

    with unlocked(folder, KEY):
        save_locked(folder / WAITING, content)
        locked = bytearray((folder / WAITING).read_bytes())
        place = data.draw(st.integers(min_value=0, max_value=len(locked) - 1))
        locked[place] ^= data.draw(st.integers(min_value=1, max_value=255))
        (folder / WAITING).write_bytes(locked)

        with pytest.raises(WrongKeyError, match=WAITING):
            read_locked(folder / WAITING)


def test_a_waiting_file_under_another_key_is_named(folder: Path) -> None:
    save_locked(folder / WAITING, b"a record")

    with unlocked(folder, OTHER_KEY), pytest.raises(WrongKeyError, match=WAITING):
        read_locked(folder / WAITING)


@pytest.mark.parametrize("left", [0, 5, 20])
def test_a_waiting_file_that_was_cut_is_refused(folder: Path, left: int) -> None:
    save_locked(folder / WAITING, b"a record")
    (folder / WAITING).write_bytes((folder / WAITING).read_bytes()[:left])

    with pytest.raises(WrongKeyError, match=WAITING):
        read_locked(folder / WAITING)


def test_the_same_text_never_gives_the_same_bytes_twice(folder: Path) -> None:
    # AES-GCM loses its protection when two texts share the key and the number.
    save_locked(folder / WAITING, b"a record")
    first = (folder / WAITING).read_bytes()

    save_locked(folder / WAITING, b"a record")

    assert (folder / WAITING).read_bytes() != first
