"""Tests of each module's own file: its place, its tables' version, its digest and its columns.

Each module writes only its own SQLite file, in WAL mode, and an update rebuilds only the file
whose tables changed (D-1057, S2 of D-1061, QA-4). The digest compares two module files by what
they hold, whatever order their rows arrived in, because each column keeps one type.
"""

import dataclasses
import datetime as dt
import enum
import json
import random
import sqlite3
import sys
import uuid
from collections.abc import Iterator, Mapping
from contextlib import closing
from pathlib import Path

import peewee
import pytest
from hypothesis import given
from hypothesis import strategies as st
from pydantic import BaseModel
from sqlcipher3 import dbapi2 as sqlcipher

from pacha.shared_kernel import files
from pacha.shared_kernel.files import (
    FILE_SUFFIX,
    LockedDatabase,
    Module,
    OwnFile,
    OwnFileError,
    Tables,
    TablesOutcome,
    database_digest,
    own_file_path,
    prepare_own_file,
    quoted,
    to_column,
)
from pacha.shared_kernel.own_lock import open_file

PEOPLE = Tables(
    Module.SYNCHRONISATION,
    ('CREATE TABLE "person" ("id" TEXT NOT NULL PRIMARY KEY, "name" TEXT) STRICT',),
)
PEOPLE_2 = dataclasses.replace(
    PEOPLE,
    statements=('CREATE TABLE "person" ("id" TEXT NOT NULL PRIMARY KEY, "age" INTEGER) STRICT',),
)
# Each type of a STRICT column draws the values that the column accepts.
COLUMN_VALUES: Mapping[str, st.SearchStrategy[object]] = {
    "INTEGER": st.integers(min_value=-(2**63), max_value=2**63 - 1),
    "REAL": st.floats(allow_nan=False),
    "TEXT": st.text(alphabet=st.characters(exclude_categories=["Cs"])),
    "BLOB": st.binary(max_size=8),
}
ROW_VALUES = st.one_of(st.none(), *COLUMN_VALUES.values())


@pytest.fixture
def connection(tmp_path: Path) -> Iterator[sqlite3.Connection]:
    with closing(open_file(tmp_path / f"synchronisation{FILE_SUFFIX}")) as opened:
        yield opened


def _names(connection: sqlite3.Connection) -> list[str]:
    rows = connection.execute("SELECT name FROM sqlite_schema WHERE type = 'table' ORDER BY name")
    return [name for (name,) in rows]


def test_each_module_has_one_file_named_after_its_package(tmp_path: Path) -> None:
    paths = {own_file_path(tmp_path, module) for module in Module}

    assert len(paths) == 7
    assert own_file_path(tmp_path, Module.FIELD_REGISTER) == tmp_path / "field_register.sqlite3"


def test_tables_without_a_statement_are_refused() -> None:
    with pytest.raises(ValueError, match="at least one statement"):
        Tables(Module.MEDIA, ())


@given(
    st.sampled_from(Module),
    st.sampled_from(Module),
    st.lists(st.text(alphabet=st.characters(exclude_categories=["Cs"])), min_size=1),
)
def test_equal_statements_give_equal_versions_within_the_range_of_user_version(
    one: Module, other: Module, statements: list[str]
) -> None:
    version = Tables(one, tuple(statements)).version

    assert Tables(other, tuple(statements)).version == version
    assert 1 <= version <= 2_147_483_647


@pytest.mark.parametrize(
    ("statements", "version"),
    [
        (("CREATE TABLE a (x)",), 1_618_485_540),
        (("CREATE TABLE a (x, y)",), 1_627_485_226),
        # Two statements join, in their order, with a blank line before the hash.
        (("CREATE TABLE b (y)", "CREATE TABLE a (x)"), 1_901_753_224),
    ],
)
def test_the_version_comes_from_the_first_four_bytes_of_the_statements_digest(
    statements: tuple[str, ...], version: int
) -> None:
    assert Tables(Module.MEDIA, statements).version == version


def test_only_a_current_file_needs_no_replay() -> None:
    assert [outcome.needs_replay for outcome in TablesOutcome] == [True, False, True]


def test_a_new_file_gets_its_tables_its_version_and_wal_mode(
    connection: sqlite3.Connection,
) -> None:
    outcome = prepare_own_file(connection, PEOPLE)

    assert outcome is TablesOutcome.CREATED
    assert _names(connection) == ["person"]
    assert connection.execute("PRAGMA user_version").fetchone() == (PEOPLE.version,)
    assert connection.execute("PRAGMA journal_mode").fetchone() == ("wal",)
    # FULL is 2: each commit waits for the disk (QA-4, D-577).
    assert connection.execute("PRAGMA synchronous").fetchone() == (2,)


def test_peewee_gives_its_settings_to_a_locked_file(tmp_path: Path) -> None:
    # OFF differs from SQLite's own default, so only a setting that Peewee passed on gives 0.
    database = LockedDatabase(str(tmp_path / "media.sqlite3"), pragmas={"synchronous": "off"})

    with closing(database):
        database.connect()

        rows = database.execute_sql("PRAGMA synchronous")  # type: ignore[no-untyped-call]  # Peewee gives it no types.
        assert rows.fetchone() == (0,)


def test_a_locked_file_whose_settings_fail_is_closed_again(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    connection = open_file(tmp_path / "media.sqlite3")
    monkeypatch.setattr(files, "open_file", lambda _path, **_settings: connection)
    database = LockedDatabase(str(tmp_path / "media.sqlite3"), pragmas={"synchronous": "("})

    with pytest.raises(peewee.OperationalError):
        database.connect()

    # Windows neither moves nor deletes a file that a connection still holds.
    with pytest.raises(sqlcipher.ProgrammingError, match="closed"):
        connection.execute("SELECT 1")


def test_a_file_at_the_current_version_keeps_its_rows(connection: sqlite3.Connection) -> None:
    prepare_own_file(connection, PEOPLE)
    connection.execute("INSERT INTO person VALUES ('p1', 'a volunteer')")
    connection.commit()

    outcome = prepare_own_file(connection, PEOPLE)

    assert outcome is TablesOutcome.CURRENT
    assert connection.execute("SELECT * FROM person").fetchall() == [("p1", "a volunteer")]


def test_a_file_at_another_version_gets_the_new_tables_empty(
    connection: sqlite3.Connection,
) -> None:
    prepare_own_file(connection, PEOPLE)
    connection.execute("CREATE VIEW named AS SELECT name FROM person")
    connection.execute("INSERT INTO person VALUES ('p1', 'a volunteer')")
    connection.commit()

    outcome = prepare_own_file(connection, PEOPLE_2)

    assert outcome is TablesOutcome.REPLACED
    assert _names(connection) == ["person"]
    assert connection.execute("SELECT * FROM person").fetchall() == []
    assert [row[1] for row in connection.execute("PRAGMA table_info(person)")] == ["id", "age"]
    assert connection.execute("PRAGMA user_version").fetchone() == (PEOPLE_2.version,)


def test_a_file_with_tables_but_no_version_is_replaced(connection: sqlite3.Connection) -> None:
    connection.execute("CREATE TABLE stray (a)")
    connection.commit()

    assert prepare_own_file(connection, PEOPLE) is TablesOutcome.REPLACED
    assert _names(connection) == ["person"]


def test_a_failing_statement_leaves_the_earlier_tables(connection: sqlite3.Connection) -> None:
    prepare_own_file(connection, PEOPLE)
    broken = Tables(Module.SYNCHRONISATION, ("CREATE TABLE ok (a)", "CREATE TABLE ("))

    with pytest.raises(sqlcipher.OperationalError):
        prepare_own_file(connection, broken)

    assert _names(connection) == ["person"]
    assert connection.execute("PRAGMA user_version").fetchone() == (PEOPLE.version,)


def test_a_file_that_cannot_run_in_wal_mode_is_refused() -> None:
    with closing(sqlite3.connect(":memory:")) as memory, pytest.raises(OwnFileError, match="WAL"):
        prepare_own_file(memory, PEOPLE)


def test_an_own_file_closes_at_the_end_of_its_block(tmp_path: Path) -> None:
    with OwnFile.prepare(open_file(tmp_path / "x.sqlite3"), PEOPLE) as own:
        assert own.outcome is TablesOutcome.CREATED

    with pytest.raises(sqlcipher.ProgrammingError):
        own.connection.execute("SELECT 1")


def test_an_own_file_that_fails_its_preparation_is_closed() -> None:
    memory = sqlite3.connect(":memory:")

    with pytest.raises(OwnFileError):
        OwnFile.prepare(memory, PEOPLE)

    with pytest.raises(sqlite3.ProgrammingError):
        memory.execute("SELECT 1")


@given(st.text(alphabet=st.characters(exclude_categories=["Cs"], exclude_characters="\x00")))
def test_any_quoted_name_names_one_column(name: str) -> None:
    with closing(sqlite3.connect(":memory:")) as memory:
        memory.execute(f"CREATE TABLE t ({quoted(name)} TEXT)")

        assert [row[1] for row in memory.execute("PRAGMA table_info(t)")] == [name]


def _table_with(rows: list[tuple[object, object]]) -> sqlite3.Connection:
    memory = sqlite3.connect(":memory:")
    memory.execute("CREATE TABLE t (a, b)")
    memory.executemany("INSERT INTO t VALUES (?, ?)", rows)
    return memory


def _strict_table_with(
    types: tuple[str, str], rows: list[tuple[object, object]]
) -> sqlite3.Connection:
    memory = sqlite3.connect(":memory:")
    # The types come from COLUMN_VALUES, so no text from outside the test reaches the statement.
    memory.execute(f"CREATE TABLE t (a {types[0]}, b {types[1]}) STRICT")
    memory.executemany("INSERT INTO t VALUES (?, ?)", rows)
    return memory


@st.composite
def _strict_rows(draw: st.DrawFn) -> tuple[tuple[str, str], list[tuple[object, object]]]:
    # The digest promises one result only when each column keeps one type, as in the STRICT
    # tables of every module file: a column without a type holds the integer 0 and the real
    # 0.0, which SQLite ranks as equal and leaves in their arrival order.
    kinds = st.sampled_from(list(COLUMN_VALUES))
    types = draw(st.tuples(kinds, kinds))
    row = st.tuples(st.none() | COLUMN_VALUES[types[0]], st.none() | COLUMN_VALUES[types[1]])
    return types, draw(st.lists(row, max_size=8))


@given(_strict_rows(), st.randoms(use_true_random=False))
def test_the_digest_ignores_the_order_in_which_rows_arrived(
    table: tuple[tuple[str, str], list[tuple[object, object]]], order: random.Random
) -> None:
    types, rows = table
    shuffled = list(rows)
    order.shuffle(shuffled)

    with (
        closing(_strict_table_with(types, rows)) as live,
        closing(_strict_table_with(types, shuffled)) as rebuilt,
    ):
        assert database_digest(live) == database_digest(rebuilt)


def test_a_real_column_gives_one_digest_for_zero_and_negative_zero() -> None:
    # SQLite ranks 0.0 and -0.0 as equal, while the digest writes each real with its sign, so
    # the digest holds only because a REAL column stores -0.0 as 0.0.
    rows: list[tuple[object, object]] = [(0.0, None), (-0.0, None)]

    with (
        closing(_strict_table_with(("REAL", "REAL"), rows)) as first,
        closing(_strict_table_with(("REAL", "REAL"), rows[::-1])) as second,
    ):
        assert database_digest(first) == database_digest(second)


@given(st.lists(st.tuples(ROW_VALUES, ROW_VALUES), min_size=1, max_size=8), st.data())
def test_the_digest_changes_when_one_value_changes(
    rows: list[tuple[object, object]], data: st.DataObject
) -> None:
    place = data.draw(st.integers(min_value=0, max_value=len(rows) - 1))
    other = data.draw(ROW_VALUES.filter(lambda value: value != rows[place][1]))
    changed = [*rows[:place], (rows[place][0], other), *rows[place + 1 :]]

    with closing(_table_with(rows)) as first, closing(_table_with(changed)) as second:
        assert database_digest(first) != database_digest(second)


@pytest.mark.parametrize(
    ("first", "second"),
    [
        ([(1, None)], [("1", None)]),
        ([(1.0, None)], [(1, None)]),
        ([(b"a", None)], [("a", None)]),
    ],
)
def test_the_digest_tells_apart_values_of_two_types(
    first: list[tuple[object, object]], second: list[tuple[object, object]]
) -> None:
    with closing(_table_with(first)) as one, closing(_table_with(second)) as two:
        assert database_digest(one) != database_digest(two)


def test_the_digest_covers_the_version_and_the_tables(connection: sqlite3.Connection) -> None:
    prepare_own_file(connection, PEOPLE)
    before = database_digest(connection)

    connection.execute("PRAGMA user_version = 9")
    after_version = database_digest(connection)
    connection.execute('CREATE INDEX "person_by_name" ON "person" ("name")')

    assert len({before, after_version, database_digest(connection)}) == 3


class _Colour(enum.StrEnum):
    GREEN = "green"


class _Count(enum.IntEnum):
    TWO = 2


@dataclasses.dataclass(frozen=True)
class _Span:
    start: dt.date
    end: dt.date


class _Box(BaseModel):
    x: float
    label: _Colour


UTC_NOON = dt.datetime(2026, 11, 17, 12, 0, tzinfo=dt.UTC)
# The years stay inside those PACHA meets, because an instant near year 1 or 9999 overflows
# when its offset moves it to UTC, a case no record of PACHA holds.
INSTANTS = st.datetimes(
    min_value=dt.datetime(1970, 1, 1),  # noqa: DTZ001  # Hypothesis takes bounds without a zone.
    max_value=dt.datetime(2200, 12, 31),  # noqa: DTZ001  # Hypothesis takes bounds without a zone.
    timezones=st.timezones(),
)


@pytest.mark.parametrize(
    ("value", "column"),
    [
        (None, None),
        (True, 1),
        (False, 0),
        (7, 7),
        (0.5, 0.5),
        ("CAM 205", "CAM 205"),
        (b"\x00", b"\x00"),
        (_Colour.GREEN, "green"),
        (_Count.TWO, 2),
        (uuid.UUID("018f0000-0000-7000-8000-00000000000a"), "018f0000-0000-7000-8000-00000000000a"),
        (UTC_NOON, "2026-11-17T12:00:00.000000+00:00"),
        (
            dt.datetime(2026, 11, 17, 7, 0, tzinfo=dt.timezone(dt.timedelta(hours=-5))),
            "2026-11-17T12:00:00.000000+00:00",
        ),
        (dt.date(2026, 11, 17), "2026-11-17"),
        (dt.timedelta(minutes=-5), -300_000_000),
    ],
)
def test_a_value_without_inner_values_keeps_its_column_form(value: object, column: object) -> None:
    assert to_column(value) == column


def test_a_value_with_inner_values_becomes_json() -> None:
    value = {
        "people": frozenset({uuid.UUID(int=2), uuid.UUID(int=1)}),
        "span": _Span(dt.date(2026, 1, 1), dt.date(2026, 2, 1)),
        "box": _Box(x=0.25, label=_Colour.GREEN),
        "steps": (dt.timedelta(seconds=1),),
    }

    assert json.loads(str(to_column(value))) == {
        "box": {"label": "green", "x": 0.25},
        "people": [str(uuid.UUID(int=1)), str(uuid.UUID(int=2))],
        "span": {"end": "2026-02-01", "start": "2026-01-01"},
        "steps": [1_000_000],
    }


def test_an_instant_without_a_time_zone_is_refused() -> None:
    with pytest.raises(ValueError, match="no time zone"):
        to_column(dt.datetime(2026, 11, 17, 12, 0))  # noqa: DTZ001  # The test needs a bare time.


@given(INSTANTS, INSTANTS)
def test_instants_sort_as_their_texts_do(first: dt.datetime, second: dt.datetime) -> None:
    texts = str(to_column(first)), str(to_column(second))

    assert (first < second) == (texts[0] < texts[1])


@given(st.timedeltas())
def test_a_duration_keeps_every_microsecond(duration: dt.timedelta) -> None:
    assert dt.timedelta(microseconds=int(str(to_column(duration)))) == duration


@given(st.frozensets(st.uuids()), st.frozensets(st.uuids()))
def test_two_sets_give_one_text_exactly_when_they_are_equal(
    first: frozenset[uuid.UUID], second: frozenset[uuid.UUID]
) -> None:
    assert (to_column(first) == to_column(second)) == (first == second)


def test_a_set_gives_one_text_whatever_order_its_items_arrived_in() -> None:
    # Python hashes an integer modulo sys.hash_info.modulus, and a UUID hashes as its integer, so
    # these two items share a hash and a set iterates them in the order they arrived.
    early, late = uuid.UUID(int=1), uuid.UUID(int=sys.hash_info.modulus + 1)
    forward, backward = frozenset([early, late]), frozenset([late, early])
    assert list(forward) != list(backward)

    assert to_column(forward) == to_column(backward) == f'["{early}","{late}"]'


@given(st.lists(st.uuids(), min_size=2, unique=True))
def test_a_set_of_identifiers_gives_one_text_in_any_arrival_order(members: list[uuid.UUID]) -> None:
    assert to_column(frozenset(members)) == to_column(frozenset(reversed(members)))


def _write_on_a_full_disk(own: OwnFile) -> None:
    with own.transaction() as connection:
        connection.execute("INSERT INTO note VALUES ('undone')")
        message = "the disk filled"
        raise RuntimeError(message)


def test_a_commit_listener_runs_after_each_commit_and_never_after_a_rollback(
    tmp_path: Path,
) -> None:
    path = tmp_path / "shell.sqlite"
    with OwnFile.prepare(sqlite3.connect(path), PEOPLE) as own:
        with own.transaction() as connection:
            connection.execute("CREATE TABLE note (text TEXT)")
        seen: list[int] = []

        def count() -> None:
            # A second connection sees only what was committed.
            with closing(sqlite3.connect(path)) as other:
                seen.append(other.execute("SELECT count(*) FROM note").fetchone()[0])

        own.after_each_commit(count)

        with own.transaction() as connection:
            connection.execute("INSERT INTO note VALUES ('kept')")
        with pytest.raises(RuntimeError):
            _write_on_a_full_disk(own)

    assert seen == [1]
