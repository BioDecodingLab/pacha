"""Tests of each module's own file: its place, its tables' version, its digest and its columns.

Each module writes only its own SQLite file, in WAL mode, and an update rebuilds only the file
whose tables changed (D-1057, S2 of D-1061, QA-4). The digest compares two files by what they
hold, whatever order their rows arrived in.
"""

import dataclasses
import datetime as dt
import enum
import json
import random
import sqlite3
import uuid
from collections.abc import Iterator
from contextlib import closing
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st
from pydantic import BaseModel

from pacha.shared_kernel.files import (
    FILE_SUFFIX,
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

PEOPLE = Tables(
    Module.SYNCHRONISATION,
    1,
    ('CREATE TABLE "person" ("id" TEXT NOT NULL PRIMARY KEY, "name" TEXT) STRICT',),
)
PEOPLE_2 = dataclasses.replace(
    PEOPLE,
    version=2,
    statements=('CREATE TABLE "person" ("id" TEXT NOT NULL PRIMARY KEY, "age" INTEGER) STRICT',),
)
ROW_VALUES = st.one_of(
    st.none(),
    st.integers(min_value=-(2**63), max_value=2**63 - 1),
    st.floats(allow_nan=False),
    st.text(alphabet=st.characters(exclude_categories=["Cs"])),
    st.binary(max_size=8),
)


@pytest.fixture
def connection(tmp_path: Path) -> Iterator[sqlite3.Connection]:
    with closing(sqlite3.connect(tmp_path / f"synchronisation{FILE_SUFFIX}")) as opened:
        yield opened


def _names(connection: sqlite3.Connection) -> list[str]:
    rows = connection.execute("SELECT name FROM sqlite_schema WHERE type = 'table' ORDER BY name")
    return [name for (name,) in rows]


def test_each_module_has_one_file_named_after_its_package(tmp_path: Path) -> None:
    paths = {own_file_path(tmp_path, module) for module in Module}

    assert len(paths) == 7
    assert own_file_path(tmp_path, Module.FIELD_REGISTER) == tmp_path / "field_register.sqlite3"


@pytest.mark.parametrize(("version", "statements"), [(0, ("CREATE TABLE t (a)",)), (1, ())])
def test_tables_without_a_version_of_1_or_without_a_statement_are_refused(
    version: int, statements: tuple[str, ...]
) -> None:
    with pytest.raises(ValueError, match=r"version of 1 or more|at least one statement"):
        Tables(Module.MEDIA, version, statements)


def test_only_a_current_file_needs_no_replay() -> None:
    assert [outcome.needs_replay for outcome in TablesOutcome] == [True, False, True]


def test_a_new_file_gets_its_tables_its_version_and_wal_mode(
    connection: sqlite3.Connection,
) -> None:
    outcome = prepare_own_file(connection, PEOPLE)

    assert outcome is TablesOutcome.CREATED
    assert _names(connection) == ["person"]
    assert connection.execute("PRAGMA user_version").fetchone() == (1,)
    assert connection.execute("PRAGMA journal_mode").fetchone() == ("wal",)
    # FULL is 2: each commit waits for the disk (QA-4, D-577).
    assert connection.execute("PRAGMA synchronous").fetchone() == (2,)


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
    assert connection.execute("PRAGMA user_version").fetchone() == (2,)


def test_a_file_with_tables_but_no_version_is_replaced(connection: sqlite3.Connection) -> None:
    connection.execute("CREATE TABLE stray (a)")
    connection.commit()

    assert prepare_own_file(connection, PEOPLE) is TablesOutcome.REPLACED
    assert _names(connection) == ["person"]


def test_a_failing_statement_leaves_the_earlier_tables(connection: sqlite3.Connection) -> None:
    prepare_own_file(connection, PEOPLE)
    broken = Tables(Module.SYNCHRONISATION, 2, ("CREATE TABLE ok (a)", "CREATE TABLE ("))

    with pytest.raises(sqlite3.OperationalError):
        prepare_own_file(connection, broken)

    assert _names(connection) == ["person"]
    assert connection.execute("PRAGMA user_version").fetchone() == (1,)


def test_a_file_that_cannot_run_in_wal_mode_is_refused() -> None:
    with closing(sqlite3.connect(":memory:")) as memory, pytest.raises(OwnFileError, match="WAL"):
        prepare_own_file(memory, PEOPLE)


def test_an_own_file_closes_at_the_end_of_its_block(tmp_path: Path) -> None:
    with OwnFile.prepare(sqlite3.connect(tmp_path / "x.sqlite3"), PEOPLE) as own:
        assert own.outcome is TablesOutcome.CREATED

    with pytest.raises(sqlite3.ProgrammingError):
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


@given(st.lists(st.tuples(ROW_VALUES, ROW_VALUES), max_size=8), st.randoms(use_true_random=False))
def test_the_digest_ignores_the_order_in_which_rows_arrived(
    rows: list[tuple[object, object]], order: random.Random
) -> None:
    shuffled = list(rows)
    order.shuffle(shuffled)

    with closing(_table_with(rows)) as live, closing(_table_with(shuffled)) as rebuilt:
        assert database_digest(live) == database_digest(rebuilt)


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


@given(st.datetimes(timezones=st.timezones()), st.datetimes(timezones=st.timezones()))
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
