"""The modules of the core and the libraries that open a database, as the boundary tests name them.

Each module of the core owns one SQLite file (D-1057). The modules are those to which the
catalog gives operations, read from the list that tools/skeletons writes. The libraries are
the only ways that Python code here opens a database: Peewee maps the active records of the
Field register and Media, and DuckDB serves Publication and analysis (D-1050, D-1087);
SQLAlchemy and APSW open databases too, and no decision admits them.
"""

import ast
import json
from pathlib import Path
from typing import Final

_OPERATIONS: Final = Path(__file__).resolve().parents[3] / "tools" / "skeletons" / "operations.json"

MODULES: Final = frozenset(
    row["module"] for row in json.loads(_OPERATIONS.read_text(encoding="utf-8")).values()
)
DRIVERS: Final = frozenset({"sqlite3", "peewee", "playhouse", "duckdb", "sqlalchemy", "apsw"})


def imported_packages(tree: ast.Module) -> set[str]:
    """Name the top-level package of each absolute import in a file.

    The walk visits the whole tree, so an import inside a function counts as much as one at the
    top of the file, though only a call of that function would run it.

    Args:
        tree: The parsed source of one Python file.

    Returns:
        The first part of each imported name, such as ``sqlite3`` for ``import sqlite3.dbapi2``.
    """
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(alias.name.partition(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            names.add(node.module.partition(".")[0])
    return names
