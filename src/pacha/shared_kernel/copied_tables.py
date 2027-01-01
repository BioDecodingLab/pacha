"""The tables that an analysis reads, copied from the locked files into DuckDB's memory.

Publication and analysis runs its scripts over DuckDB (D-1050), and DuckDB cannot read a file
under PACHA's own lock (D-880). A session therefore copies the tables that a query names, before
the query runs. The copy stays in memory, so no table reaches the disk in the clear.

Media, observations and answers grow with every season, to five million observations and more
(QA-6), so a copy of a whole table would one day fill the memory, however few deployments an
export holds. A ``ScopedQuery`` therefore names its large tables, and the session copies only the
rows that the query's list of identifiers reaches. An export of every survey reaches almost every
row, so the session also cuts a long list into parts and holds the rows of one part at a time.
"""

import json
import re
import sqlite3
from collections.abc import Callable, Iterator, Mapping, Sequence
from collections.abc import Set as AbstractSet
from contextlib import ExitStack, closing, contextmanager
from dataclasses import dataclass, field, replace
from itertools import batched
from pathlib import Path
from typing import TYPE_CHECKING, Final

import duckdb
import numpy as np

from pacha.shared_kernel.files import Module, quoted
from pacha.shared_kernel.own_lock import open_file

if TYPE_CHECKING:
    from numpy.typing import NDArray

    type _Numbers = NDArray[np.int64 | np.float64]
    type _Column = _Numbers | NDArray[np.object_]

_ROWS_AT_ONCE: Final = 50_000
"""The rows that one step holds as Python values, about 100 MB of the widest table's."""

_IDENTIFIERS_AT_ONCE: Final = 20_000
"""The identifiers whose rows the memory holds at once, unless a table names a number of its own.

In the invented seasons of ADR-0045, a sequence reaches eight observations, and parts of 20,000
sequences were read under a limit of 200 MB. A sequence may therefore hold about ten times as many
before a part fills the limit below. Parts of 50,000 read five seasons in 660 s in place of 742 s,
which is not worth the room that they take.
"""

# The session reads no file and loads no extension, so a statement reaches the copied tables and
# nothing else on the computer (C17 of D-1066). It also names no folder for temporary files: a
# query that outgrows the memory fails, where DuckDB would write its rows to the disk in the clear
# (D-880).
#
# DuckDB would take 80% of the computer's memory by itself, 6.4 GB of the 8 GB of the reference
# laptop. PACHA must fit those 8 GB with its window, its models worker and the operating system
# beside the analysis (D-1055, TC-4), so each session takes a quarter. A long list goes in parts,
# so an export of every season stays under the limit as an export of one deployment does.
_IN_MEMORY: Final[dict[str, str | bool | int | float | list[str]]] = {
    "enable_external_access": False,
    "temp_directory": "",
    "memory_limit": "2GiB",
}


def _numbers(kind: type[np.int64 | np.float64]) -> Callable[[Sequence[object]], "_Numbers"]:
    """Make the reader of a column of numbers, whose missing values a mask names."""

    def read(values: Sequence[object]) -> "_Numbers":
        missing = [value is None for value in values]
        column: _Numbers = np.ma.array(
            [0 if value is None else value for value in values], mask=missing, dtype=kind
        )
        return column

    return read


def _objects(values: Sequence[object]) -> "NDArray[np.object_]":
    """Read a column of texts or bytes, in which None stays a missing value."""
    column: NDArray[np.object_] = np.array(values, dtype=object)
    return column


# DuckDB's type for each type of a STRICT table, and the reader of such a column. DuckDB guesses
# the type of plain Python numbers from a sample and refuses a later number that is larger, so
# the columns of numbers carry their type.
_COLUMNS: Final[Mapping[str, tuple[str, Callable[[Sequence[object]], "_Column"]]]] = {
    "INTEGER": ("BIGINT", _numbers(np.int64)),
    "REAL": ("DOUBLE", _numbers(np.float64)),
    "TEXT": ("VARCHAR", _objects),
    "BLOB": ("BLOB", _objects),
}


@dataclass(frozen=True, slots=True)
class ScopedTable:
    """A large table, of which a query needs only the rows that its list of identifiers reaches.

    Attributes:
        module: The module that owns the table.
        name: The table, such as ``answer``.
        column: The column that holds an identifier of the list, such as ``sequence``.
        column_of: The table that keeps the column, when it is another table of the module whose
            row has the same ``id``: the sequence of an answer stands in its row of
            ``observation``. None when the table keeps the column itself.
        at_once: How many identifiers of a list the session takes at once; it holds the rows of no
            others in memory. A column whose identifiers each reach many rows needs a small
            number: one deployment reaches thousands of media, and one sequence about ten
            observations.
    """

    module: Module
    name: str
    column: str
    column_of: str | None = None
    # The size of a part changes no row of the answer, so it does not tell two tables apart.
    at_once: int = field(default=_IDENTIFIERS_AT_ONCE, compare=False)

    @property
    def keeper(self) -> "ScopedTable":
        """The table that keeps the column: this one, or the one that ``column_of`` names."""
        if self.column_of is None:
            return self
        return replace(self, name=self.column_of, column_of=None)


@dataclass(frozen=True, slots=True)
class ScopedQuery:
    """A query on what a list of identifiers reaches, such as the media of a few deployments.

    Attributes:
        text: The query. ``$listed`` stands for the list. The query filters by the list itself,
            so its answer stays right when the session holds more rows than the list reaches.
            Each row of the answer must come from one identifier alone, because the session may
            run the query once for each part of the list: a count over the whole list would give
            one count for each part.
        tables: The tables of the query that grow with every season. The session copies any other
            table whole, such as the species or the cameras.
    """

    text: str
    tables: tuple[ScopedTable, ...]

    def __post_init__(self) -> None:
        """Refuse a query that wants the rows of one table by two columns.

        The session holds one copy of each table, so the rows by one column would replace those
        by the other, and the query would miss rows without a word.

        Raises:
            ValueError: When two of the tables, or the tables that keep their columns, are one
                table with two columns.
        """
        wanted = {table for named in self.tables for table in (named, named.keeper)}
        if len({(table.module, table.name) for table in wanted}) < len(wanted):
            message = "a scoped query takes the rows of each table by one column"
            raise ValueError(message)


@dataclass(frozen=True, slots=True)
class _Reached:
    """The rows of a scoped table that one part of a list of identifiers reaches."""

    table: ScopedTable
    part: tuple[str, ...]


class CopiedTables:
    """A DuckDB session over the tables of several modules' files, which it only reads.

    A query names a table by its module, as in ``media.sequence``. All tables of one file show the
    same moment: the session reads each file in one transaction, so a record that the core writes
    meanwhile changes no table of the session.

    That moment is the opening. SQLite fixes what a transaction shows at its first read, and goes
    on showing it while another connection writes, because each module's file keeps a write-ahead
    log (D-577). The constructor makes that first read.
    """

    def __init__(
        self, memory: duckdb.DuckDBPyConnection, files: Mapping[Module, sqlite3.Connection]
    ) -> None:
        """Start a session with no table copied yet.

        Args:
            memory: DuckDB's database in memory, with one database for each module.
            files: The modules' files, opened read-only, each inside a transaction.
        """
        self._memory = memory
        self._files = files
        self._tables = [
            (module, str(name))
            for module, file in files.items()
            for (name,) in file.execute("SELECT name FROM sqlite_schema WHERE type = 'table'")
        ]
        # The rows that each copied table holds; None stands for every row.
        self._held: dict[tuple[Module, str], _Reached | None] = {}

    def close(self) -> None:
        """Close the files and empty the memory; a second call does nothing.

        SQLite cannot empty the write-ahead log of a file while a session shows an earlier moment
        of it, and Windows neither moves nor deletes a file that a connection holds. Close the
        session as soon as its rows are read.
        """
        for file in self._files.values():
            file.close()
        self._memory.close()

    def execute(
        self, statement: str, parameters: Sequence[object] = ()
    ) -> duckdb.DuckDBPyConnection:
        """Run one query, after copying whole each table that it names for the first time.

        A query on a table that grows with every season goes through ``scoped_rows``.

        Args:
            statement: The query, with a ``?`` for each parameter.
            parameters: The query's parameters.

        Returns:
            DuckDB's connection, which gives the rows and the names of their columns.

        Raises:
            ValueError: When the statement is no query. A write would change the copy alone, and
                its author would believe that a module's file changed (D-1057).
        """
        return self._run(statement, list(parameters), {})

    def scoped_rows(
        self, query: ScopedQuery, listed: AbstractSet[str], **others: object
    ) -> list[dict[str, object]]:
        """Run one query on what a list of identifiers reaches, after copying those rows alone.

        A list longer than the ``at_once`` of the query's tables goes in parts, one after the
        other, so the memory that a query takes does not grow with its list.

        Args:
            query: The query, which names its large tables.
            listed: The identifiers, as the files write them. They come as a set, because an
                identifier that stood in two parts would give its rows twice.
            **others: The query's other parameters, by their names after the ``$``.

        Returns:
            The rows of one part after the other, each a mapping from column name to value.

        Raises:
            ValueError: When the text is no query, as ``execute`` raises it.
        """
        at_once = min((table.at_once for table in query.tables), default=_IDENTIFIERS_AT_ONCE)
        rows: list[dict[str, object]] = []
        # One set always gives the same parts, so two queries on it can share a copy.
        for part in batched(sorted(listed), at_once):
            cursor = self._run_on_part(query, part, others)
            names = [column[0] for column in cursor.description]
            rows.extend(dict(zip(names, row, strict=True)) for row in cursor.fetchall())
        return rows

    def _run_on_part(
        self, query: ScopedQuery, part: tuple[str, ...], others: Mapping[str, object]
    ) -> duckdb.DuckDBPyConnection:
        wanted = {(table.module, table.name): _Reached(table, part) for table in query.tables}
        return self._run(query.text, {"listed": part, **others}, wanted)

    def _run(
        self,
        statement: str,
        parameters: list[object] | dict[str, object],
        wanted: Mapping[tuple[Module, str], _Reached],
    ) -> duckdb.DuckDBPyConnection:
        """Run one query once the memory holds the rows that it wants of each table it names."""
        # The session's own connection parses the statement. DuckDB's function of the same name
        # opens a second database for it, without PACHA's limits, and never closes it: about two
        # threads for each processor then stay idle until the core ends.
        if [parsed.type for parsed in self._memory.extract_statements(statement)] != [
            duckdb.StatementType.SELECT
        ]:
            message = "a session over copied tables runs one query at a time and writes nothing"
            raise ValueError(message)
        for module, table in self._tables:
            if re.search(rf'\b{module}\."?{re.escape(table)}\b', statement):
                self._hold(module, table, wanted.get((module, table)))
        return self._memory.execute(statement, parameters)

    def _hold(self, module: Module, table: str, rows: _Reached | None) -> None:
        """Copy the wanted rows of a table, unless the memory holds them already.

        Two queries on one part of a list share a copy. A query on another part replaces the copy,
        so the memory never keeps the rows of a part that is done.
        """
        place = (module, table)
        if place in self._held:
            held = self._held[place]
            if held is None or held == rows:
                return
            self._memory.execute(f"DROP TABLE {quoted(module)}.{quoted(table)}")
            del self._held[place]
        if rows is None:
            self._copy(module, table)
        else:
            self._copy(module, table, *self._picking(rows))
        self._held[place] = rows

    def _picking(self, rows: _Reached) -> tuple[str, tuple[str]]:
        """Write the condition that picks the reached rows in their file, and its parameter.

        SQLite reads the picked rows in the order of the file, because SQLCipher decrypts a page
        again each time that a jump brings it back. The answers of a season of 1,000,000
        observations then took 13 s in place of 19 s.
        """
        table, column, values = rows.table, rows.table.column, rows.part
        if table.column_of is not None:
            column, values = "id", self._ids_of(table.keeper, rows.part)
        # SQLite limits how many parameters a statement takes, so the list goes as one JSON text.
        # The column stands with its table, because SQLite reads an unknown name in double quotes
        # as a text: a misspelt column would then pick no row, without an error.
        place = quoted(table.name)
        condition = (
            f"rowid IN (SELECT rowid FROM {place}"  # noqa: S608  # nosec B608  # Every name is quoted.
            f" WHERE {place}.{quoted(column)} IN (SELECT value FROM json_each(?)))"
        )
        return condition, (json.dumps(values),)

    def _ids_of(self, table: ScopedTable, part: tuple[str, ...]) -> tuple[str, ...]:
        """Give the ``id`` of each row that the part reaches in a table that keeps the column."""
        place = f"{table.module}.{quoted(table.name)}"
        text = (
            f"SELECT id FROM {place}"  # noqa: S608  # nosec B608  # Every name is quoted.
            f" WHERE list_contains($listed::VARCHAR[], {quoted(table.column)})"
        )
        found = self._run_on_part(ScopedQuery(text, (table,)), part, {}).fetchall()
        return tuple(str(identifier) for (identifier,) in found)

    def _copy(
        self, module: Module, table: str, condition: str = "true", parameters: Sequence[str] = ()
    ) -> None:
        """Copy the rows of a module's table that meet a condition, some rows at a time."""
        file = self._files[module]
        columns = [
            (str(name), *_COLUMNS[str(kind)])
            for name, kind in file.execute("SELECT name, type FROM pragma_table_info(?)", (table,))
        ]
        # The names come from the file's own schema and are quoted, so no text from outside PACHA
        # reaches a statement.
        place = f"{quoted(module)}.{quoted(table)}"
        typed = ", ".join(f"{quoted(name)} {kind}" for name, kind, _ in columns)
        self._memory.execute(f"CREATE TABLE {place} ({typed})")
        insert = f"INSERT INTO {place} SELECT * FROM some_rows"  # noqa: S608  # nosec B608  # Every name is quoted.
        names = ", ".join(quoted(name) for name, _, _ in columns)
        select = (
            f"SELECT {names} FROM {quoted(table)}"  # noqa: S608  # nosec B608  # Every name is quoted.
            f" WHERE {condition}"
        )
        rows = file.execute(select, parameters)
        while some := rows.fetchmany(_ROWS_AT_ONCE):
            self._memory.register(
                "some_rows",
                {
                    name: read(values)
                    for (name, _, read), values in zip(
                        columns, zip(*some, strict=True), strict=True
                    )
                },
            )
            self._memory.execute(insert)
            self._memory.unregister("some_rows")


def open_tables(files: Mapping[Module, Path], *, check_same_thread: bool = True) -> CopiedTables:
    """Open a session over several modules' files, which the caller closes.

    ``copying_tables`` closes its session by itself, so prefer it wherever one with block can hold
    the opening and every read.

    Args:
        files: The path of each module's file, which must exist.
        check_same_thread: Whether only the opening thread may use the session, as in
            ``sqlite3.connect``. Pass False to hand the session to another thread; the two
            threads must never use it at the same time.

    Returns:
        The session, which shows the files as they stand now.
    """
    with ExitStack() as opening:
        memory = opening.enter_context(closing(duckdb.connect(":memory:", config=_IN_MEMORY)))
        connections: dict[Module, sqlite3.Connection] = {}
        for module, path in files.items():
            memory.execute(f"ATTACH ':memory:' AS {quoted(module)}")
            file = opening.enter_context(
                closing(open_file(path, read_only=True, check_same_thread=check_same_thread))
            )
            file.execute("BEGIN")
            connections[module] = file
        session = CopiedTables(memory, connections)
        # An opening that failed before this line closed what it had opened.
        opening.pop_all()
    return session


@contextmanager
def copying_tables(files: Mapping[Module, Path]) -> Iterator[CopiedTables]:
    """Open a session over several modules' files for the length of a with block.

    Args:
        files: The path of each module's file, which must exist.

    Yields:
        The session. Its tables leave the memory when the block ends.
    """
    with closing(open_tables(files)) as session:
        yield session
