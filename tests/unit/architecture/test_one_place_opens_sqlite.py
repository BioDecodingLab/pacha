"""Tests that one function of the shared kernel opens every SQLite file of PACHA (D-880).

A module that called a SQLite driver by itself would write a file that anyone opens without the
key, and no other test would notice before a person copied the file. The rule covers the core and
the models worker, whose code lies in ``src/``. DuckDB would write a file in the clear too, so one
file of the shared kernel alone may import it.
"""

import ast
from collections.abc import Callable, Iterable, Iterator
from pathlib import Path
from typing import Final

import pytest

from tests.contracts.architecture.boundaries import imported_packages

ROOT: Final = Path(__file__).resolve().parents[3]
SOURCES: Final = ROOT / "src"
KERNEL: Final = SOURCES / "pacha" / "shared_kernel"
OPENER: Final = KERNEL / "own_lock.py"
DRIVERS: Final = frozenset({"sqlite3", "sqlcipher3", "_sqlite3", "apsw", "playhouse"})
"""The packages that open a SQLite file. PACHA reads the types of ``sqlite3`` everywhere.

``playhouse`` comes with Peewee, and each of its databases over SQLite opens a file.
"""
OPENING_CLASSES: Final = frozenset({"Connection", "SqliteDatabase"})
"""The classes whose call opens a file: that of ``sqlite3``, and that of the package ``peewee``."""


def openings_in(source: str) -> Iterator[str]:
    """Give each part of a module that opens a SQLite file, or could.

    An alias, a variable or a class derived from an opening class would hide the opening from a
    reader and from this check. The check therefore refuses each of them where it is made.

    Args:
        source: The module's text.

    Yields:
        The code of each import of a driver other than ``sqlite3`` itself, of each import that
        takes ``connect`` or gives ``sqlite3`` or an opening class another name, of each use of
        the ``connect`` of ``sqlite3``, and of each opening class that is named anywhere but in a
        type.
    """
    tree = ast.parse(source)
    types = _nodes_of_types(tree)
    for node in ast.walk(tree):
        match node:
            case ast.Import(names=names):
                opens = any(_opens_by_import(name) for name in names)
            case ast.ImportFrom(module=str() as module, names=names):
                opens = _opens_by_import_from(module.partition(".")[0], names)
            case ast.Attribute(value=ast.Name(id="sqlite3"), attr="connect" | "dbapi2"):
                opens = True
            case ast.Attribute(attr=name) | ast.Name(id=name):
                opens = name in OPENING_CLASSES and node not in types
            case _:
                opens = False
        if opens:
            yield ast.unparse(node)


def _nodes_of_types(tree: ast.Module) -> set[ast.AST]:
    """Give every node of an annotation or a ``type`` statement, where a class opens nothing."""
    types: list[ast.expr | None] = []
    for node in ast.walk(tree):
        match node:
            case ast.arg(annotation=named) | ast.AnnAssign(annotation=named):
                types.append(named)
            case ast.FunctionDef(returns=named) | ast.AsyncFunctionDef(returns=named):
                types.append(named)
            case ast.TypeAlias(value=named):
                types.append(named)
    return {part for named in types if named is not None for part in ast.walk(named)}


def _opens_by_import(name: ast.alias) -> bool:
    if name.name == "sqlite3":
        return name.asname not in {None, "sqlite3"}
    return name.name.partition(".")[0] in DRIVERS


def _opens_by_import_from(package: str, names: list[ast.alias]) -> bool:
    if package in DRIVERS - {"sqlite3"}:
        return True
    if package == "sqlite3" and {name.name for name in names} & {"connect", "dbapi2", "*"}:
        return True
    return any(name.name in OPENING_CLASSES and name.asname is not None for name in names)


def sqlite3_errors_in(source: str) -> Iterator[str]:
    """Give each error class of Python's ``sqlite3`` that a module names.

    ``open_file`` hands out SQLCipher's connection under the type of ``sqlite3``, and its errors are
    SQLCipher's own classes. An ``except sqlite3.Error`` around it would pass mypy and catch
    nothing.

    Args:
        source: The module's text.

    Yields:
        The code of each mention or import of such a class.
    """
    for node in ast.walk(ast.parse(source)):
        match node:
            case ast.Attribute(value=ast.Name(id="sqlite3"), attr=name) if name.endswith("Error"):
                yield ast.unparse(node)
            case ast.ImportFrom(module="sqlite3", names=names) if any(
                name.name.endswith("Error") for name in names
            ):
                yield ast.unparse(node)


def _found_in(paths: Iterable[Path], find: Callable[[str], Iterator[str]]) -> list[str]:
    return [
        f"{path.relative_to(SOURCES).as_posix()}: {part}"
        for path in paths
        for part in find(path.read_text(encoding="utf-8"))
    ]


def test_only_the_shared_kernels_lock_opens_a_sqlite_file() -> None:
    found = _found_in((path for path in SOURCES.rglob("*.py") if path != OPENER), openings_in)

    # LockedDatabase derives from Peewee's class and opens its file through the lock.
    assert found == ["pacha/shared_kernel/files.py: peewee.SqliteDatabase"]
    # The lock itself opens a file, so a rule that finds nothing anywhere would fail here.
    assert _found_in([OPENER], openings_in)


@pytest.mark.parametrize(
    "opening",
    [
        "sqlite3.connect('a')",
        "opened = sqlite3.connect",
        "sqlite3.Connection('a')",
        "opened = Connection('a')",
        "opener = sqlite3.Connection",
        "from sqlite3 import connect",
        "from sqlite3 import dbapi2 as driver",
        "from sqlite3 import Connection as Opener",
        "import sqlite3 as db",
        "import sqlite3.dbapi2",
        "import sqlcipher3",
        "from sqlcipher3 import dbapi2",
        "from playhouse.pool import PooledSqliteDatabase",
        "database = peewee.SqliteDatabase('a')",
        "database = SqliteDatabase(None)",
        "from peewee import SqliteDatabase as Db",
        "class Handle(peewee.SqliteDatabase): ...",
    ],
)
def test_each_way_to_open_a_sqlite_file_is_found(opening: str) -> None:
    assert len(list(openings_in(f"import sqlite3\n{opening}\n"))) == 1


@pytest.mark.parametrize(
    "innocent",
    [
        "def read(connection: sqlite3.Connection) -> None: ...",
        "def opened() -> Iterator[sqlite3.Connection]: ...",
        "kept: dict[str, sqlite3.Connection] = {}",
        "type Reader = Callable[[sqlite3.Connection], None]",
        "from sqlite3 import Connection, Row",
        "from peewee import SqliteDatabase",
        "socket.connect('a')",
    ],
)
def test_what_opens_no_file_is_left_alone(innocent: str) -> None:
    assert not list(openings_in(f"import sqlite3\n{innocent}\n"))


def test_no_code_waits_for_an_error_of_pythons_own_sqlite() -> None:
    assert _found_in(SOURCES.rglob("*.py"), sqlite3_errors_in) == []


@pytest.mark.parametrize(
    "clause",
    [
        "try: ...\nexcept sqlite3.Error: ...",
        "with suppress(sqlite3.OperationalError): ...",
        "from sqlite3 import IntegrityError, Row",
    ],
)
def test_each_mention_of_an_error_of_pythons_own_sqlite_is_found(clause: str) -> None:
    assert len(list(sqlite3_errors_in(f"import sqlite3\n{clause}\n"))) == 1


def test_only_the_copied_tables_import_duckdb() -> None:
    importing = [
        path
        for path in SOURCES.rglob("*.py")
        if "duckdb" in imported_packages(ast.parse(path.read_text(encoding="utf-8")))
    ]

    assert importing == [KERNEL / "copied_tables.py"]
