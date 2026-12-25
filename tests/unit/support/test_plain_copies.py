"""Tests of the reads of locked files, on which every search for a leaked text rests (D-880).

A read that missed a file or a cell would let each of those searches pass for want of the text.
"""

from contextlib import closing
from pathlib import Path

from pacha.shared_kernel.own_lock import open_file, save_locked
from tests.support.plain_copies import contents_in_the_clear, plain_copy


def test_every_kind_of_file_shows_its_text(tmp_path: Path) -> None:
    folder = tmp_path / "data"
    (folder / "outgoing").mkdir(parents=True)
    module, waiting, plain = (
        folder / "media.sqlite3",
        folder / "outgoing" / "a.jsonl",
        folder / "pacha.log",
    )
    with closing(open_file(module)) as connection:
        connection.execute('CREATE TABLE "one table" (name TEXT, body BLOB)')
        connection.execute(
            'INSERT INTO "one table" VALUES (?, ?)', ("Laguna Verde", b"a blob's text")
        )
        connection.commit()
    save_locked(waiting, b"a waiting record")
    plain.write_bytes(b"one line")

    contents = contents_in_the_clear(folder)

    assert contents == {
        module: b"Laguna Verde\na blob's text",
        waiting: b"a waiting record",
        plain: b"one line",
    }


def test_a_plain_copy_keeps_the_rows_the_index_and_the_version(tmp_path: Path) -> None:
    with closing(open_file(tmp_path / "media.sqlite3")) as connection:
        connection.execute("CREATE TABLE card (id TEXT)")
        connection.execute("CREATE INDEX card_by_id ON card (id)")
        connection.execute("INSERT INTO card VALUES ('card-1')")
        connection.execute("PRAGMA user_version = 7")

        with closing(plain_copy(connection)) as copy:
            names = copy.execute("SELECT name FROM sqlite_schema ORDER BY name").fetchall()
            rows = copy.execute("SELECT id FROM card").fetchall()
            version = copy.execute("PRAGMA user_version").fetchall()

    assert names == [("card",), ("card_by_id",)]
    assert rows == [("card-1",)]
    assert version == [(7,)]
