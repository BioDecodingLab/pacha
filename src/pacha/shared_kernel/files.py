"""Each module's own SQLite file: its place, its tables, their version and the file's digest.

Each module keeps its data in one SQLite file that only it writes, and every other module reads
that file through the views of views.py, opened read-only (D-1057, D-1038). The file is a read
model: the record files are the truth, and PACHA rebuilds the file from them (D-265). Each
module opens its file itself, in its generated tables.py, so the code that writes a file is
always the code of its owner; this module only prepares the file that the owner opened.

A column keeps one attribute of the class diagram as an integer, a real or a text:

- An integer keeps an int, a bool as 0 or 1, and a duration as whole microseconds.
- A real keeps a float.
- A text keeps a str, an identifier, an enumeration's value, an instant in UTC or a date, each
  in a fixed form, so that the text sorts as its value does.
- A text keeps every other value, such as an interval, a Pydantic model or a set of
  identifiers, as JSON.

to_column writes these forms, and from_column reads the plain ones, an interval and a Pydantic
model back into their types.
"""

import dataclasses
import datetime as dt
import hashlib
import json
import sqlite3
import types
import typing
from collections.abc import Callable, Iterable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, field
from enum import Enum, StrEnum
from pathlib import Path
from types import TracebackType
from typing import Final, Self, cast
from uuid import UUID

import peewee
from pydantic import BaseModel

from pacha.shared_kernel.own_lock import open_file
from pacha.shared_kernel.values import Fingerprint, Interval


class Module(StrEnum):
    """The seven modules of the core, each named as its package and its SQLite file."""

    ANNOTATION = "annotation"
    SYNCHRONISATION = "synchronisation"
    MODELS = "models"
    FIELD_REGISTER = "field_register"
    MEDIA = "media"
    PUBLICATION = "publication"
    DESKTOP_SHELL = "desktop_shell"


FILE_SUFFIX: Final = ".sqlite3"

# WAL mode keeps a committed write safe across a crash and lets the views read while the owner
# writes, and FULL makes each commit wait for the disk, because PACHA shows an act as saved only
# once it is on the disk (QA-4, D-577). Peewee applies the same settings to each connection.
OWN_FILE_PRAGMAS: Final[Mapping[str, str]] = {"journal_mode": "wal", "synchronous": "full"}

type ColumnValue = int | float | str | bytes | None
"""A value as SQLite keeps it in one column."""

# SQLite names its own tables and indexes with this prefix, and no module owns them.
_OWN_OBJECTS: Final = (
    "SELECT type, name, sql FROM sqlite_schema WHERE name NOT LIKE 'sqlite~_%' ESCAPE '~'"
)
_ONE_MICROSECOND: Final = dt.timedelta(microseconds=1)
# SQLite keeps a file's user_version as a signed 32-bit integer, so the version of a module's
# tables stays at or below its largest value.
_LARGEST_VERSION: Final = 2**31 - 1


def own_file_path(folder: Path, module: Module) -> Path:
    """Give the place of a module's own file in PACHA's data folder.

    Args:
        folder: The data folder, which holds one file per module.
        module: The module that owns the file.

    Returns:
        The path, such as ``<folder>/field_register.sqlite3``.
    """
    return folder / f"{module}{FILE_SUFFIX}"


@dataclass(frozen=True, slots=True)
class Tables:
    """The tables of one module's file, as tools/module_tables writes them, and their version.

    The version follows the statements, so no file of the repository keeps a number that two
    changes of one module could both raise. A file whose version differs holds the tables of
    another release of PACHA, and its opening replaces them (S2 of D-1061).

    Attributes:
        module: The module that owns the file.
        statements: The statements that create the tables and their indexes, in order.
    """

    module: Module
    statements: tuple[str, ...]

    def __post_init__(self) -> None:
        """Refuse an empty list of statements.

        Raises:
            ValueError: When no statement creates a table.
        """
        if not self.statements:
            message = f"the tables of {self.module} need at least one statement"
            raise ValueError(message)

    @property
    def version(self) -> int:
        """The version of the tables, which the file keeps in SQLite's ``user_version``.

        The SHA-256 of the statements, joined by blank lines and written in UTF-8, gives its
        first four bytes as an unsigned big-endian number. That number modulo 2,147,483,647,
        plus one, is the version. For example, ``("CREATE TABLE a (x)",)`` gives 1,618,485,540
        and ``("CREATE TABLE a (x, y)",)`` gives 1,627,485,226. The version stays within the
        positive range of ``user_version``, a signed 32-bit integer, and is never 0, which SQLite
        gives a new file. Other statements give the same version once in about two billion.
        """
        digest = hashlib.sha256("\n\n".join(self.statements).encode("utf-8")).digest()
        return int.from_bytes(digest[:4], "big") % _LARGEST_VERSION + 1


class TablesOutcome(Enum):
    """What the opening of a module's own file did to its tables."""

    CREATED = "created"
    """The file was new, so the opening created its tables."""

    CURRENT = "current"
    """The file already held the tables of this version, with their rows."""

    REPLACED = "replaced"
    """The file held tables of another version, so the opening dropped them and created the
    tables of this version, empty."""

    @property
    def needs_replay(self) -> bool:
        """Tell whether the module must rebuild its rows from the record files.

        A created or replaced file holds no rows and no checkpoint, so the module's subscriber
        replays every record from the start (S2 of D-1061, C52 of D-1079).
        """
        return self is not TablesOutcome.CURRENT


class OwnFileError(RuntimeError):
    """A module's own file cannot be kept as D-1057 and QA-4 require."""


@dataclass(frozen=True)
class OwnFile:
    """A module's own file, open for writing through a plain connection, with its tables ready.

    The file closes at the end of a with block (C10 of D-1066).

    Attributes:
        connection: The connection that writes the file.
        outcome: What the opening did to the tables.
    """

    connection: sqlite3.Connection
    outcome: TablesOutcome
    _commit_listeners: list[Callable[[], None]] = field(
        default_factory=list, init=False, repr=False, compare=False
    )

    def after_each_commit(self, listener: Callable[[], None]) -> None:
        """Call a listener after each transaction of this file commits.

        The Desktop shell names each list that a transaction wrote, and it must do so after the
        commit, so that the window reads the new rows (D-1059). A transaction that rolls back
        calls no listener.

        Args:
            listener: What runs after each commit, on the thread that wrote the file.
        """
        self._commit_listeners.append(listener)

    @classmethod
    def prepare(cls, connection: sqlite3.Connection, tables: Tables) -> Self:
        """Prepare a file that its owner just opened, and close it if the preparation fails.

        Args:
            connection: The owner's new connection to its file.
            tables: The owner's tables in their current version.

        Returns:
            The file, ready for writing.
        """
        try:
            outcome = prepare_own_file(connection, tables)
        except BaseException:
            connection.close()
            raise
        return cls(connection, outcome)

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        """Write the file in one transaction, which commits when the with block ends.

        An error inside the block rolls back every write of the block, so the rows that a
        record changes and the subscriber's checkpoint move together (C52 of D-1079).

        Yields:
            The connection, inside the transaction.
        """
        # IMMEDIATE takes the write lock at once, so no other writer can slip in between.
        self.connection.execute("BEGIN IMMEDIATE")
        try:
            yield self.connection
        except BaseException:
            self.connection.rollback()
            raise
        self.connection.commit()
        for listener in self._commit_listeners:
            listener()

    def __enter__(self) -> Self:
        """Give the file to the with block.

        Returns:
            The file itself.
        """
        return self

    def __exit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        trace: TracebackType | None,
    ) -> None:
        """Close the connection, whatever ended the block."""
        self.connection.close()


class LockedDatabase(peewee.SqliteDatabase):  # pylint: disable=abstract-method  # SQLite has no sequence.
    """Peewee's handle of a file that opens under PACHA's own lock (D-880).

    Peewee opens its files with Python's ``sqlite3``, which cannot read a locked file, and it
    offers ``_connect`` to a database that opens another way. The handle keeps every other
    promise of ``SqliteDatabase``: one connection for each thread, the pragmas on each of them,
    and Peewee's own error classes.
    """

    def _connect(self) -> sqlite3.Connection:
        """Open the file as ``SqliteDatabase`` does, through the one call that gives the key."""
        # Peewee begins and ends each transaction itself, so the connection opens none.
        connection = open_file(Path(self.database), isolation_level=None)
        try:
            self._add_conn_hooks(connection)  # type: ignore[attr-defined]  # Peewee's stubs leave its hooks out.
        except Exception:
            connection.close()
            raise
        return connection


@dataclass(frozen=True)
class OwnRows:
    """A module's own file, open for writing through Peewee, with its tables ready.

    The Field register and Media map their rows with Peewee (D-1050, D-1087). Their row models
    write this file only inside ``bound()``, so that two files of one module, such as a live file
    and a rebuilt one, never share a binding. The file closes at the end of a with block.

    Attributes:
        database: Peewee's handle of the file.
        rows: The module's row models, one per table.
        outcome: What the opening did to the tables.
    """

    database: peewee.SqliteDatabase
    rows: tuple[type[peewee.Model], ...]
    outcome: TablesOutcome

    @contextmanager
    def bound(self) -> Iterator[None]:
        """Bind the row models to this file for the length of a with block.

        Yields:
            Nothing; at the end of the block, the models return to their earlier binding.
        """
        with self.database.bind_ctx(self.rows):
            yield

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        """Write the file in one transaction, with the row models bound to it.

        Peewee commits when the with block ends and rolls back every write of the block on an
        error, so the rows that a record changes and the subscriber's checkpoint move together
        (C52 of D-1079). A row model's own ``atomic`` block inside it becomes a savepoint.

        Yields:
            Peewee's connection to the file, inside the transaction.
        """
        with self.bound(), self.database.atomic("IMMEDIATE"):
            # Peewee's stubs leave connection() untyped, so the cast names what it returns.
            connect = cast("Callable[[], sqlite3.Connection]", self.database.connection)
            yield connect()

    def __enter__(self) -> Self:
        """Give the file to the with block.

        Returns:
            The file itself.
        """
        return self

    def __exit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        trace: TracebackType | None,
    ) -> None:
        """Close the database, whatever ended the block."""
        self.database.close()


def prepare_own_file(connection: sqlite3.Connection, tables: Tables) -> TablesOutcome:
    """Keep a module's file in WAL mode and bring its tables to their current version.

    A file whose tables carry another version, or no version, loses its tables and gets the
    current ones, empty, in one transaction. The module's subscriber then rebuilds the rows from
    the record files, so an update of PACHA rebuilds only the files whose tables changed (S2 of
    D-1061).

    Args:
        connection: The owner's connection to its file.
        tables: The owner's tables in their current version.

    Returns:
        What the preparation did to the tables.

    Raises:
        OwnFileError: When SQLite cannot keep the file in WAL mode, as for a file in memory.
        Exception: The error of a statement that fails; the file then keeps its earlier tables.
    """
    for name, value in OWN_FILE_PRAGMAS.items():
        connection.execute(f"PRAGMA {name} = {value}")
    mode = connection.execute("PRAGMA journal_mode").fetchone()[0]
    if mode != OWN_FILE_PRAGMAS["journal_mode"]:
        message = f"the file of {tables.module} runs in journal mode {mode}, not WAL (QA-4)"
        raise OwnFileError(message)
    # IMMEDIATE takes the write lock at once, so a second opening waits for this one to finish.
    connection.execute("BEGIN IMMEDIATE")
    try:
        outcome = _bring_tables(connection, tables)
    except Exception:
        connection.rollback()
        raise
    connection.commit()
    return outcome


def _bring_tables(connection: sqlite3.Connection, tables: Tables) -> TablesOutcome:
    version = connection.execute("PRAGMA user_version").fetchone()[0]
    objects = [(kind, name) for kind, name, _ in connection.execute(_OWN_OBJECTS)]
    if objects and version == tables.version:
        return TablesOutcome.CURRENT
    outcome = TablesOutcome.CREATED if not objects and version == 0 else TablesOutcome.REPLACED
    # A view or a trigger depends on its tables, so it goes first; indexes go with their tables.
    for kind, name in sorted(objects, key=lambda item: item[0] == "table"):
        if kind in {"view", "trigger", "table"}:
            connection.execute(f"DROP {kind.upper()} IF EXISTS {quoted(name)}")
    for statement in tables.statements:
        connection.execute(statement)
    # PRAGMA takes no parameter, and the version is an int that Tables computes.
    connection.execute(f"PRAGMA user_version = {int(tables.version)}")
    return outcome


def quoted(name: str) -> str:
    """Write a name of a table or a column as SQLite reads it, whatever words it holds.

    Args:
        name: The name, such as ``group`` or ``key``, which SQLite also uses as words.

    Returns:
        The name between double quotes, each inner quote doubled.
    """
    escaped = name.replace('"', '""')
    return f'"{escaped}"'


def database_digest(connection: sqlite3.Connection) -> Fingerprint:
    """Give the SHA-256 digest of what a module's file holds, independent of how it was written.

    The digest covers the version of the tables, the statement of each table and index, and
    every row, read in the order of its values. Two module files with the same rows therefore
    have the same digest, whatever order the rows arrived in and wherever SQLite placed them, so
    a test compares a rebuilt file with the live one, or the files of two computers (QA-4).

    The promise holds when each column keeps one type, as in the STRICT tables of every module
    file. A column without a type can hold the integer 0 and the real 0.0, which SQLite ranks
    as equal and leaves in their arrival order, so two files with the same rows could differ.

    Args:
        connection: A connection to the file, read-only or not.

    Returns:
        The digest, as 64 hexadecimal characters.
    """
    digest = hashlib.sha256()

    def feed(*parts: object) -> None:
        digest.update(json.dumps(parts, separators=(",", ":")).encode("ascii") + b"\n")

    feed("version", connection.execute("PRAGMA user_version").fetchone()[0])
    schema = sorted(connection.execute(_OWN_OBJECTS))
    for kind, name, sql in schema:
        feed("schema", kind, name, sql)
    for kind, name, _ in schema:
        if kind == "table":
            _feed_rows(connection, name, feed)
    return Fingerprint(digest.hexdigest())


def _feed_rows(connection: sqlite3.Connection, table: str, feed: Callable[..., None]) -> None:
    width = len(connection.execute("SELECT name FROM pragma_table_info(?)", (table,)).fetchall())
    by = ", ".join(str(position) for position in range(1, width + 1))
    # The table's name comes from the file's own schema and is quoted, so no text from outside
    # PACHA reaches the statement.
    name = quoted(table)
    sql = f"SELECT * FROM {name} ORDER BY {by}"  # noqa: S608  # nosec B608 # Schema names only.
    for row in connection.execute(sql):
        feed("row", table, [_tagged(value) for value in row])


def _tagged(value: ColumnValue) -> list[object]:
    # Each value carries its SQLite type, so the text "1" and the integer 1 differ, and a real
    # is written exactly, in hexadecimal.
    if value is None:
        return ["null"]
    if isinstance(value, bytes):
        return ["blob", value.hex()]
    if isinstance(value, float):
        return ["real", value.hex()]
    if isinstance(value, int):
        return ["integer", value]
    return ["text", value]


def to_column(value: object) -> ColumnValue:
    """Write a value of the class diagram in the form that its column keeps.

    Args:
        value: The value, such as a PersonId, an instant, a duration or a set of identifiers.

    Returns:
        The value as SQLite keeps it; the module docstring lists the forms.

    Raises:
        ValueError: When an instant carries no time zone, since PACHA keeps every instant in
            UTC and a bare clock time could be any of them.
    """
    simple, form = _simple(value)
    if simple:
        return form
    return json.dumps(_plain(value), sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _simple(value: object) -> tuple[bool, ColumnValue]:
    """Give the column form of a value that holds no inner values, after True; else False."""
    # A bool is an int and a StrEnum is a str, so both come before the plain types.
    form: ColumnValue
    if isinstance(value, bool):
        form = int(value)
    elif isinstance(value, Enum):
        form = to_column(value.value)
    elif value is None or isinstance(value, int | float | str | bytes):
        form = value
    elif isinstance(value, UUID):
        form = str(value)
    elif isinstance(value, dt.datetime):
        if value.utcoffset() is None:
            message = f"the instant {value} carries no time zone"
            raise ValueError(message)
        form = value.astimezone(dt.UTC).isoformat(timespec="microseconds")
    elif isinstance(value, dt.date):
        form = value.isoformat()
    elif isinstance(value, dt.timedelta):
        form = value // _ONE_MICROSECOND
    else:
        return False, None
    return True, form


def _plain(value: object) -> object:
    """Turn a value into the plain lists, maps and scalars that JSON writes."""
    simple, form = _simple(value)
    if simple:
        return form
    plain: object = value
    if isinstance(value, BaseModel):
        plain = _plain(value.model_dump())
    elif dataclasses.is_dataclass(value) and not isinstance(value, type):
        plain = {item.name: _plain(getattr(value, item.name)) for item in dataclasses.fields(value)}
    elif isinstance(value, Mapping):
        plain = {str(to_column(key)): _plain(item) for key, item in value.items()}
    elif isinstance(value, frozenset | set):
        plain = sorted((_plain(item) for item in value), key=_json_text)
    elif isinstance(value, Iterable):
        plain = [_plain(item) for item in value]
    return plain


def _json_text(value: object) -> str:
    # A set has no order, so its items are written in the order of their JSON texts.
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


# Each reader turns one plain value, as a column or a JSON text keeps it, into its type.
_PLAIN_READERS: Final[Mapping[object, Callable[[ColumnValue], object]]] = {
    UUID: lambda text: UUID(str(text)),
    dt.datetime: lambda text: dt.datetime.fromisoformat(str(text)),
    dt.date: lambda text: dt.date.fromisoformat(str(text)),
    dt.timedelta: lambda number: dt.timedelta(microseconds=int(str(number))),
    bool: bool,
    int: lambda number: int(str(number)),
    float: lambda number: float(str(number)),
    str: str,
}


def from_column(hint: object, value: ColumnValue) -> object:
    """Read a column's value back into the type of its attribute: the inverse of to_column.

    The views read another module's columns with it, so the frozen copy that a view returns
    holds the owner's values in their own types (D-1038). The Field register reads its own rows
    with it too, so the register and the views read a column by one rule. The reader knows the
    plain forms of the module docstring and the JSON forms of an interval and of a Pydantic model.

    Args:
        hint: The attribute's type, such as ``dt.timedelta | None`` or ``Interval[dt.date]``.
        value: The column's value.

    Returns:
        The value in that type, or None for an empty column.

    Raises:
        TypeError: When the type is a union of two types beside None, or has a form that no
            reader here knows.
        pydantic.ValidationError: When the text of a model's column does not fit the model.
    """
    if value is None:
        return None
    arguments = typing.get_args(hint)
    if typing.get_origin(hint) in {typing.Union, types.UnionType}:
        kept = [argument for argument in arguments if argument is not types.NoneType]
        if len(kept) != 1:
            message = f"a column keeps one type beside None, not {hint!r}"
            raise TypeError(message)
        return from_column(kept[0], value)
    if isinstance(hint, typing.NewType):
        return from_column(hint.__supertype__, value)
    if typing.get_origin(hint) is Interval:
        plain = json.loads(str(value))
        start, end = (_from_plain(arguments[0], plain[key]) for key in ("start", "end"))
        return Interval(start, end)
    if isinstance(hint, type) and issubclass(hint, BaseModel):
        # to_column writes a model as the JSON of its fields, and the model's own strict
        # validation reads that text back with each instant and identifier in its type, as a
        # view's frozen copy needs (D-1038). The branch reads a whole column, since no column
        # keeps a model inside another JSON text, such as an interval's end.
        return hint.model_validate_json(str(value))
    return _from_plain(hint, value)


def _from_plain(hint: object, value: ColumnValue) -> object:
    """Read one plain value into its type; an open interval's end is None."""
    if value is None:
        return None
    reader = _PLAIN_READERS.get(hint)
    if reader is not None:
        return reader(value)
    if isinstance(hint, type) and issubclass(hint, Enum):
        return hint(value)
    message = f"no column form keeps a value of type {hint!r}"
    raise TypeError(message)
