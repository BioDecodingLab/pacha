"""Tests that only the modules open databases, and that the views open them read-only.

Each module keeps its data in a SQLite file that only it writes, and every other module reads
that file through the shared kernel's views, from the file opened read-only (D-1057, D-1038).
The local API only routes calls to the modules, so it opens no database. The runtime guards in
guards.py check the real openings; these tests read the code, so they also cover a view that no
test has run yet. Each rule is first shown to fail on a small invented sample.
"""

import ast
from pathlib import Path
from typing import Final

import pytest

from tests.contracts.architecture.boundaries import DRIVERS, MODULES, imported_packages

CORE: Final = Path(__file__).resolve().parents[3] / "src" / "pacha"
# The views may read with the two drivers whose openings this file can check.
VIEW_DRIVERS: Final = frozenset({"sqlite3", "duckdb"})
OWNERS: Final = MODULES | {"shared_kernel"}
READ_ONLY_URI: Final = "mode=ro"


def drivers_outside_their_owners(package: str, source: str) -> list[str]:
    """Name each database driver that a package of the core imports without owning data.

    Args:
        package: The package of the core that holds the source, such as ``local_api``.
        source: The Python source of one file.

    Returns:
        One problem per driver imported outside the modules and the shared kernel.
    """
    if package in OWNERS:
        return []
    found = sorted(imported_packages(ast.parse(source)) & DRIVERS)
    return [f"pacha.{package} imports {driver}, though it owns no data" for driver in found]


def _literal_text(node: ast.expr) -> str | None:
    """Join the literal parts of a string expression, or give None when it has none."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr):
        return "".join(_literal_text(part) or "{}" for part in node.values)
    if isinstance(node, ast.FormattedValue):
        return None
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        return f"{_literal_text(node.left) or ''}{_literal_text(node.right) or ''}" or None
    return None


def _is_true(call: ast.Call, keyword: str) -> bool:
    return any(
        item.arg == keyword and isinstance(item.value, ast.Constant) and item.value.value is True
        for item in call.keywords
    )


def _driver_of(node: ast.expr) -> str | None:
    """Name the driver at the start of a dotted name, such as sqlite3 in ``sqlite3.dbapi2``."""
    while isinstance(node, ast.Attribute):
        node = node.value
    return node.id if isinstance(node, ast.Name) and node.id in DRIVERS else None


def _connect_calls(tree: ast.Module) -> list[tuple[str, ast.Call]]:
    """Find each call of a driver's ``connect``, written with its module's name."""
    calls: list[tuple[str, ast.Call]] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
            continue
        driver = _driver_of(node.func.value)
        if node.func.attr == "connect" and driver is not None:
            calls.append((driver, node))
    return calls


def _other_names(tree: ast.Module) -> list[str]:
    """Name each way the source reaches a view driver other than by its own dotted name.

    An alias such as ``import sqlite3 as lite``, the driver held in a variable, or ``connect``
    held in a variable would each hide an opening from the check of its URI.
    """
    called = {id(call.func) for _, call in _connect_calls(tree)}
    dotted = {id(node.value) for node in ast.walk(tree) if isinstance(node, ast.Attribute)}
    problems: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            problems.extend(
                f"line {node.lineno}: the views import {alias.name} as {alias.asname}; import "
                "it under its own name, so that each opening can be read"
                for alias in node.names
                if alias.name.partition(".")[0] in VIEW_DRIVERS
                and alias.asname not in {None, alias.name}
            )
        elif isinstance(node, ast.Name) and node.id in VIEW_DRIVERS and id(node) not in dotted:
            problems.append(
                f"line {node.lineno}: the views use {node.id} as a value; reach its parts "
                "through its name, so that each opening can be read",
            )
        elif isinstance(node, ast.Attribute) and node.attr == "connect" and id(node) not in called:
            driver = _driver_of(node.value)
            if driver in VIEW_DRIVERS:
                problems.append(
                    f"line {node.lineno}: the views use {driver}.connect without calling it; "
                    "call it where the file opens, so that each opening can be read",
                )
    return problems


def view_openings_that_could_write(source: str) -> list[str]:
    """Name each opening in the views' source that could write the file it opens.

    A view opens SQLite with ``sqlite3.connect("file:…?mode=ro", uri=True)``, the URI written
    where the call is, and DuckDB with ``duckdb.connect(…, read_only=True)``. A view imports no
    other driver, and reaches ``connect`` only by its dotted name, never through an alias or a
    variable, so that every opening shows in a call that this check reads.

    Args:
        source: The Python source of one file of the views.

    Returns:
        One problem per import or call that breaks the rule, with its line.
    """
    tree = ast.parse(source)
    problems = [
        f"the views import {driver}; they read only through sqlite3 or duckdb"
        for driver in sorted(imported_packages(tree) & (DRIVERS - VIEW_DRIVERS))
    ]
    problems.extend(
        f"line {node.lineno}: the views import connect from {node.module}; call it through "
        "its module, so that each opening can be read"
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom)
        and (node.module or "").partition(".")[0] in VIEW_DRIVERS
    )
    problems.extend(_other_names(tree))
    for driver, call in _connect_calls(tree):
        if driver == "duckdb" and not _is_true(call, "read_only"):
            problems.append(f"line {call.lineno}: duckdb.connect without read_only=True")
        if driver == "sqlite3":
            uri = _literal_text(call.args[0]) if call.args else None
            if not _is_true(call, "uri") or uri is None or READ_ONLY_URI not in uri:
                problems.append(
                    f"line {call.lineno}: sqlite3.connect without a literal "
                    f"«{READ_ONLY_URI}» URI and uri=True",
                )
    return problems


def _files() -> list[object]:
    return [
        pytest.param(path.relative_to(CORE).parts[0], path, id=str(path.relative_to(CORE)))
        for path in sorted(CORE.rglob("*.py"))
        if len(path.relative_to(CORE).parts) > 1
    ]


def _view_files() -> list[Path]:
    kernel = CORE / "shared_kernel"
    return sorted(
        path
        for path in kernel.rglob("*.py")
        if path.stem == "views" or "views" in path.relative_to(kernel).parts[:-1]
    )


def test_a_driver_imported_by_the_local_api_is_named() -> None:
    source = "import sqlite3\nfrom duckdb import connect\nimport json\n"

    assert drivers_outside_their_owners("local_api", source) == [
        "pacha.local_api imports duckdb, though it owns no data",
        "pacha.local_api imports sqlite3, though it owns no data",
    ]
    assert drivers_outside_their_owners("media", source) == []


@pytest.mark.parametrize(
    "call",
    [
        'sqlite3.connect(f"file:{path}?mode=ro", uri=True)',
        'sqlite3.connect("file:" + str(path) + "?mode=ro", uri=True)',
        'sqlite3.connect(f"file:{path}?immutable=1&mode=ro", uri=True)',
        "duckdb.connect(str(path), read_only=True)",
    ],
)
def test_a_read_only_opening_in_the_views_passes(call: str) -> None:
    assert view_openings_that_could_write(f"import duckdb\nimport sqlite3\n{call}\n") == []


@pytest.mark.parametrize(
    ("call", "problem"),
    [
        ("sqlite3.connect(path)", "line 3: sqlite3.connect without a literal «mode=ro»"),
        ('sqlite3.connect(f"file:{path}?mode=ro")', "line 3: sqlite3.connect without"),
        ("sqlite3.connect(read_only_uri, uri=True)", "line 3: sqlite3.connect without"),
        ('sqlite3.connect(f"file:{path}?mode=rw", uri=True)', "line 3: sqlite3.connect without"),
        ("duckdb.connect(str(path))", "line 3: duckdb.connect without read_only=True"),
        ("duckdb.connect(str(path), read_only=False)", "line 3: duckdb.connect without"),
        ("sqlite3.dbapi2.connect(path)", "line 3: sqlite3.connect without a literal «mode=ro»"),
    ],
)
def test_an_opening_in_the_views_that_could_write_is_named(call: str, problem: str) -> None:
    problems = view_openings_that_could_write(f"import duckdb\nimport sqlite3\n{call}\n")

    assert len(problems) == 1
    assert problems[0].startswith(problem)


def test_another_driver_or_a_bare_connect_in_the_views_is_named() -> None:
    source = "import peewee\nfrom sqlite3 import connect\nconnect(path)\n"

    assert view_openings_that_could_write(source) == [
        "the views import peewee; they read only through sqlite3 or duckdb",
        (
            "line 2: the views import connect from sqlite3; call it through its module, so that "
            "each opening can be read"
        ),
    ]


@pytest.mark.parametrize(
    ("source", "problem"),
    [
        (
            'import sqlite3 as lite\nlite.connect(f"file:{path}?mode=ro", uri=True)\n',
            "line 1: the views import sqlite3 as lite; import it under its own name",
        ),
        (
            "import duckdb as db\ndb.connect(str(path), read_only=True)\n",
            "line 1: the views import duckdb as db; import it under its own name",
        ),
        (
            "import sqlite3\nopen_db = sqlite3.connect\nopen_db(path)\n",
            "line 2: the views use sqlite3.connect without calling it; call it where the file",
        ),
        (
            "import sqlite3\ndriver = sqlite3\ndriver.connect(path)\n",
            "line 2: the views use sqlite3 as a value; reach its parts through its name",
        ),
        (
            "from sqlite3.dbapi2 import connect\nconnect(path)\n",
            "line 1: the views import connect from sqlite3.dbapi2; call it through its module",
        ),
    ],
)
def test_a_driver_or_its_connect_under_another_name_in_the_views_is_named(
    source: str, problem: str
) -> None:
    problems = view_openings_that_could_write(source)

    assert len(problems) == 1
    assert problems[0].startswith(problem)


def test_a_driver_reached_through_its_own_name_passes() -> None:
    source = (
        "import sqlite3.dbapi2\n"
        "row_type: type[sqlite3.Row]\n"
        'sqlite3.dbapi2.connect(f"file:{path}?mode=ro", uri=True)\n'
    )

    assert view_openings_that_could_write(source) == []


def test_the_views_live_where_the_rule_reads_them() -> None:
    assert CORE / "shared_kernel" / "views.py" in _view_files()


@pytest.mark.parametrize(("package", "path"), _files())
def test_only_the_modules_and_the_kernel_import_a_database_driver(package: str, path: Path) -> None:
    assert drivers_outside_their_owners(package, path.read_text(encoding="utf-8")) == []


@pytest.mark.parametrize("path", _view_files(), ids=lambda path: path.name)
def test_every_view_opens_its_module_file_read_only(path: Path) -> None:
    assert view_openings_that_could_write(path.read_text(encoding="utf-8")) == []
