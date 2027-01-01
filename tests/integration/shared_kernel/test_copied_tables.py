"""The tables that DuckDB reads, copied from locked files into its memory (D-880, D-1050)."""

import dataclasses
import sqlite3
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from typing import Final

import duckdb
import pytest
from sqlcipher3 import dbapi2 as sqlcipher

from pacha.shared_kernel.copied_tables import (
    CopiedTables,
    ScopedQuery,
    ScopedTable,
    copying_tables,
    open_tables,
)
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.own_lock import open_file
from tests.support.opened_files import OpenedFiles

BEYOND_A_SAMPLE: Final = 60_000
"""More rows than one step of the copy holds, so the test crosses the edge between two steps."""
LARGE: Final = 2**62
"""A whole number that no 32-bit column holds."""
BEYOND_THE_PARAMETERS: Final = 260_000
"""More than the 250,000 parameters that SQLCipher takes in one statement."""
SEQUENCES_OF_A_SEASON: Final = 120_000
"""The sequences of an invented season of 390,000 files and 1,000,000 observations."""

CARD_MEDIA: Final = ScopedTable(Module.MEDIA, "card_medium", "deployment")
MEDIA_FILES: Final = ScopedTable(Module.MEDIA, "media", "deployment", column_of="card_medium")
MEDIA_OF: Final = ScopedQuery(
    "SELECT id FROM media.card_medium WHERE list_contains($listed, deployment) ORDER BY id",
    (CARD_MEDIA,),
)
PUBLIC_FILES_OF: Final = ScopedQuery(
    "SELECT m.id, cm.deployment FROM media.media m JOIN media.card_medium cm ON cm.id = m.id"
    " WHERE m.public = $public AND list_contains($listed, cm.deployment) ORDER BY m.id",
    (CARD_MEDIA, MEDIA_FILES),
)


@pytest.fixture
def media(tmp_path: Path) -> Iterator[sqlite3.Connection]:
    with closing(open_file(tmp_path / "media.sqlite3")) as connection:
        connection.execute("PRAGMA journal_mode = wal")
        connection.execute(
            "CREATE TABLE medium (id INTEGER, size REAL, name TEXT, digest BLOB) STRICT"
        )
        connection.execute("CREATE TABLE card (code TEXT) STRICT")
        connection.execute("CREATE TABLE card_note (text TEXT) STRICT")
        connection.execute("CREATE TABLE media (id TEXT, public INTEGER) STRICT")
        connection.execute("CREATE TABLE card_medium (id TEXT, deployment TEXT) STRICT")
        yield connection


def _fill(connection: sqlite3.Connection, table: str, *rows: tuple[object, ...]) -> None:
    marks = ", ".join("?" * len(rows[0]))
    insert = f"INSERT INTO {table} VALUES ({marks})"  # noqa: S608  # The test names the table.
    connection.executemany(insert, rows)
    connection.commit()


def _files(folder: Path) -> dict[Module, Path]:
    return {Module.MEDIA: folder / "media.sqlite3"}


def test_each_value_arrives_with_its_type(tmp_path: Path, media: sqlite3.Connection) -> None:
    rows = [(1, 0.5, "río", b"\x00\xff"), (None, None, None, None), (-LARGE, -0.25, "", b"")]
    _fill(media, "medium", *rows)

    with copying_tables(_files(tmp_path)) as session:
        copied = session.execute("SELECT * FROM media.medium").fetchall()

    assert copied == rows


def test_a_session_never_makes_a_file_that_is_missing(tmp_path: Path) -> None:
    with pytest.raises(sqlcipher.OperationalError), copying_tables(_files(tmp_path)):
        pass

    assert not list(tmp_path.iterdir())


def test_a_large_number_after_many_small_ones_is_copied(
    tmp_path: Path, media: sqlite3.Connection
) -> None:
    small = [(number, None, None, None) for number in range(BEYOND_A_SAMPLE)]
    # DuckDB guesses the type of untyped numbers from every tenth row of a step. The second step
    # holds 10,001 rows, so that sample takes its last row and misses the one before, where the
    # large number lies.
    _fill(media, "medium", *small[:-1], (LARGE, None, None, None), small[-1])

    with copying_tables(_files(tmp_path)) as session:
        found = session.execute(
            "SELECT count(*), sum(id) - max(id), max(id) FROM media.medium"
        ).fetchall()

    assert found == [(BEYOND_A_SAMPLE + 1, sum(range(BEYOND_A_SAMPLE)), LARGE)]


def test_two_statements_show_the_same_moment_of_a_file(
    tmp_path: Path, media: sqlite3.Connection
) -> None:
    _fill(media, "card", ("before",))

    with copying_tables(_files(tmp_path)) as session:
        media_before = session.execute("SELECT count(*) FROM media.medium").fetchall()
        # The core writes to both tables while the script runs.
        _fill(media, "card", ("after",))
        _fill(media, "medium", (1, None, None, None))
        cards = session.execute("SELECT code FROM media.card").fetchall()
        media_after = session.execute("SELECT count(*) FROM media.medium").fetchall()

    assert cards == [("before",)]
    assert media_before == media_after == [(0,)]


def test_a_statement_copies_only_the_tables_that_it_names(
    tmp_path: Path, media: sqlite3.Connection
) -> None:
    _fill(media, "card", ("CAM03",))

    with copying_tables(_files(tmp_path)) as session:
        session.execute('SELECT * FROM media."card_note", (SELECT 1 AS medium)').fetchall()
        copied = session.execute("SELECT table_name FROM duckdb_tables()").fetchall()

    # The name of «card» opens the name of the table that the statement reads.
    assert copied == [("card_note",)]


def _fill_three_deployments(connection: sqlite3.Connection) -> None:
    """Give «east» three media, «west» two and «north» one, each deployment one private file."""
    _fill(connection, "media", *((name, 0) for name in ("e1", "w1", "n1")))
    _fill(connection, "media", *((name, 1) for name in ("w2", "e2", "e3")))
    places = {"e": "east", "w": "west", "n": "north"}
    names = ("w1", "e1", "n1", "e2", "w2", "e3")
    _fill(connection, "card_medium", *((name, places[name[0]]) for name in names))


def _copied_rows(session: CopiedTables) -> dict[str, int]:
    """Count the rows that the memory holds of each copied table."""
    counting = "SELECT table_name, estimated_size FROM duckdb_tables()"
    return dict(session.execute(counting).fetchall())


def test_a_scoped_query_copies_only_the_rows_that_its_list_reaches(
    tmp_path: Path, media: sqlite3.Connection
) -> None:
    _fill_three_deployments(media)

    with copying_tables(_files(tmp_path)) as session:
        found = session.scoped_rows(PUBLIC_FILES_OF, {"west", "north"}, public=1)
        copied = _copied_rows(session)

    assert found == [{"id": "w2", "deployment": "west"}]
    # Two media of «west» and one of «north»; those of «east» stay in their file.
    assert copied == {"card_medium": 3, "media": 3}


def test_a_query_on_another_list_reads_its_own_rows_at_the_moment_of_the_session(
    tmp_path: Path, media: sqlite3.Connection
) -> None:
    _fill_three_deployments(media)

    with copying_tables(_files(tmp_path)) as session:
        west = session.scoped_rows(MEDIA_OF, {"west"})
        _fill(media, "card_medium", ("e4", "east"))
        east = session.scoped_rows(MEDIA_OF, {"east"})
        copied = _copied_rows(session)

    assert [row["id"] for row in west] == ["w1", "w2"]
    assert [row["id"] for row in east] == ["e1", "e2", "e3"]
    # The rows of «west» left the memory when the session was done with their list.
    assert copied == {"card_medium": 3}


@pytest.mark.parametrize(
    "tables",
    [
        (CARD_MEDIA, dataclasses.replace(MEDIA_FILES, at_once=2)),
        (dataclasses.replace(CARD_MEDIA, at_once=2), MEDIA_FILES),
    ],
    ids=["for one table", "for the table that it joins"],
)
def test_a_long_list_goes_in_parts_of_which_the_memory_holds_one(
    tmp_path: Path, media: sqlite3.Connection, tables: tuple[ScopedTable, ...]
) -> None:
    _fill_three_deployments(media)
    query = ScopedQuery(PUBLIC_FILES_OF.text, tables)

    with copying_tables(_files(tmp_path)) as session:
        found = session.scoped_rows(query, {"east", "west", "north"}, public=1)
        copied = _copied_rows(session)

    assert [row["id"] for row in found] == ["e2", "e3", "w2"]
    # The first part held «east» and «north», and the two media of «west» took their place.
    assert copied == {"card_medium": 2, "media": 2}


def test_a_season_of_sequences_goes_in_parts_unless_the_table_says_otherwise(
    tmp_path: Path, media: sqlite3.Connection
) -> None:
    _fill(media, "card_medium", ("first", "0"), ("last", "9"))
    a_season = {f"5-{number}" for number in range(SEQUENCES_OF_A_SEASON)}

    with copying_tables(_files(tmp_path)) as session:
        found = session.scoped_rows(MEDIA_OF, {"0", *a_season, "9"})
        copied = _copied_rows(session)

    assert [row["id"] for row in found] == ["first", "last"]
    assert copied == {"card_medium": 1}


def test_a_list_may_hold_more_identifiers_than_a_statement_takes_parameters(
    tmp_path: Path, media: sqlite3.Connection
) -> None:
    _fill(media, "card_medium", ("e1", "east"))
    more = {str(number) for number in range(BEYOND_THE_PARAMETERS)}
    at_once = ScopedQuery(
        MEDIA_OF.text, (dataclasses.replace(CARD_MEDIA, at_once=BEYOND_THE_PARAMETERS + 1),)
    )

    with copying_tables(_files(tmp_path)) as session:
        found = session.scoped_rows(at_once, {"east", *more})

    assert found == [{"id": "e1"}]


def test_a_misspelt_column_stops_the_query(tmp_path: Path, media: sqlite3.Connection) -> None:
    _fill_three_deployments(media)
    misspelt = ScopedQuery(MEDIA_OF.text, (dataclasses.replace(CARD_MEDIA, column="deploymant"),))

    with (
        copying_tables(_files(tmp_path)) as session,
        pytest.raises(sqlcipher.OperationalError, match="no such column"),
    ):
        session.scoped_rows(misspelt, {"east"})


def test_two_queries_on_one_list_share_a_copy(tmp_path: Path, media: sqlite3.Connection) -> None:
    _fill_three_deployments(media)
    copy_of_card_media = "SELECT table_oid FROM duckdb_tables() WHERE table_name = 'card_medium'"

    with copying_tables(_files(tmp_path)) as session:
        session.scoped_rows(MEDIA_OF, {"east"})
        first = session.execute(copy_of_card_media).fetchall()
        session.scoped_rows(PUBLIC_FILES_OF, {"east"}, public=1)
        second = session.execute(copy_of_card_media).fetchall()

    assert second == first


def test_a_table_is_whole_for_a_query_without_a_list(
    tmp_path: Path, media: sqlite3.Connection
) -> None:
    _fill_three_deployments(media)
    counting = "SELECT count(*) FROM media.card_medium"

    with copying_tables(_files(tmp_path)) as session:
        session.scoped_rows(MEDIA_OF, {"west"})
        counted = session.execute(counting).fetchall()
        west = session.scoped_rows(PUBLIC_FILES_OF, {"west"}, public=1)
        copied = _copied_rows(session)

    assert counted == [(6,)]
    # The whole table serves the next list too, which still picks its own rows of the other table.
    assert west == [{"id": "w2", "deployment": "west"}]
    assert copied == {"card_medium": 6, "media": 2}


@pytest.mark.parametrize(
    "tables",
    [
        (CARD_MEDIA, ScopedTable(Module.MEDIA, "card_medium", "id")),
        (MEDIA_FILES, ScopedTable(Module.MEDIA, "media", "id")),
        (MEDIA_FILES, ScopedTable(Module.MEDIA, "card_medium", "id")),
    ],
    ids=["by two columns", "by its own and through another", "by its own and for another"],
)
def test_a_query_takes_the_rows_of_one_table_by_one_column(tables: tuple[ScopedTable, ...]) -> None:
    with pytest.raises(ValueError, match="by one column"):
        ScopedQuery("SELECT 1", tables)


@pytest.mark.parametrize(
    "statement",
    [
        "DELETE FROM media.card",
        "INSERT INTO media.card VALUES ('x')",
        "SELECT 1; DROP TABLE media.card",
        "ATTACH 'elsewhere.duckdb'",
        "",
    ],
)
def test_a_session_refuses_what_is_no_single_query(
    tmp_path: Path, media: sqlite3.Connection, statement: str
) -> None:
    _fill(media, "card", ("CAM03",))

    with (
        copying_tables(_files(tmp_path)) as session,
        pytest.raises(ValueError, match="one query at a time"),
    ):
        session.execute(statement)


def test_a_session_reads_no_file_of_the_computer(tmp_path: Path, media: sqlite3.Connection) -> None:
    del media
    (tmp_path / "beside.csv").write_text("a,b\n1,2\n", encoding="utf-8")

    with (
        copying_tables(_files(tmp_path)) as session,
        pytest.raises(duckdb.PermissionException),
    ):
        _read_beside(session, tmp_path / "beside.csv")


def _read_beside(session: CopiedTables, path: Path) -> None:
    query = f"SELECT * FROM read_csv('{path.as_posix()}')"  # noqa: S608  # The test names the path.
    session.execute(query).fetchall()


def test_a_session_ends_with_its_block(
    tmp_path: Path, media: sqlite3.Connection, monkeypatch: pytest.MonkeyPatch
) -> None:
    _fill(media, "card", ("CAM03",))
    opened = OpenedFiles(monkeypatch)

    with copying_tables(_files(tmp_path)) as session:
        session.execute("SELECT code FROM media.card").fetchall()

    # The copied table left the memory, and the file is closed.
    with pytest.raises(duckdb.ConnectionException):
        session.execute("SELECT code FROM media.card")
    assert (len(opened.connections), opened.still_open()) == (1, 0)


def test_an_opening_that_misses_one_file_leaves_no_other_open(
    tmp_path: Path, media: sqlite3.Connection, monkeypatch: pytest.MonkeyPatch
) -> None:
    del media
    opened = OpenedFiles(monkeypatch)
    files = {**_files(tmp_path), Module.ANNOTATION: tmp_path / "annotation.sqlite3"}

    with pytest.raises(sqlcipher.OperationalError):
        open_tables(files)

    assert (len(opened.connections), opened.still_open()) == (1, 0)


def test_another_thread_reads_the_moment_at_which_the_session_opened(
    tmp_path: Path, media: sqlite3.Connection
) -> None:
    _fill(media, "card", ("before",))

    # The core's thread opens the session and goes on writing; the export's thread reads it.
    with closing(open_tables(_files(tmp_path), check_same_thread=False)) as session:
        _fill(media, "card", ("after",))
        with ThreadPoolExecutor(max_workers=1) as apart:
            cards = apart.submit(_codes, session).result()

    assert cards == [("before",)]


def test_a_session_that_nobody_hands_over_refuses_another_thread(
    tmp_path: Path, media: sqlite3.Connection
) -> None:
    _fill(media, "card", ("CAM03",))

    with (
        copying_tables(_files(tmp_path)) as session,
        ThreadPoolExecutor(max_workers=1) as apart,
        pytest.raises(sqlcipher.ProgrammingError, match="same thread"),
    ):
        apart.submit(_codes, session).result()


def _codes(session: CopiedTables) -> list[tuple[object, ...]]:
    return session.execute("SELECT code FROM media.card").fetchall()


def test_a_session_runs_under_a_memory_limit(tmp_path: Path, media: sqlite3.Connection) -> None:
    del media

    with copying_tables(_files(tmp_path)) as session:
        limit = session.execute("SELECT current_setting('memory_limit')").fetchall()

    # A quarter of the 8 GB of the reference laptop (TC-4, D-1055), whatever this computer has.
    assert limit == [("2.0 GiB",)]


def test_a_session_whose_memory_is_full_writes_no_row_to_the_disk(
    tmp_path: Path, media: sqlite3.Connection, monkeypatch: pytest.MonkeyPatch
) -> None:
    _fill(media, "card", ("CAM03",))
    working_folder = tmp_path / "working"
    working_folder.mkdir()
    # DuckDB would put its temporary files in the folder where the core runs.
    monkeypatch.chdir(working_folder)
    connect = duckdb.connect
    monkeypatch.setattr(
        duckdb,
        "connect",
        lambda place, config: connect(place, config={**config, "memory_limit": "60MB"}),
    )
    sorts_more_than_the_memory = (
        "SELECT count(*) FROM (SELECT md5(code || row) AS sorted"
        " FROM media.card, range(3_000_000) AS many (row) ORDER BY sorted)"
    )

    with copying_tables(_files(tmp_path)) as session:
        with pytest.raises(duckdb.OutOfMemoryException):
            session.execute(sorts_more_than_the_memory).fetchall()

        assert not list(working_folder.iterdir())
