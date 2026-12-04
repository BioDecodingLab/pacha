"""Write each module's tables.py from its plan, and keep the version of its tables.

A module's tables.py holds its statements, its version and the function by which the module
opens its own file for writing. The Field register and Media map their rows with Peewee
(D-1050, D-1087), so their files add one row model per table. The other modules write through
Python's sqlite3.
"""

import hashlib
import json
import keyword
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Final

import peewee

from pacha.shared_kernel.files import Module
from tools.module_tables.columns import Column
from tools.module_tables.design import HERE, ModuleDesign
from tools.module_tables.rules import INTEGER, REAL, Table, plan, statements
from tools.skeletons.output import formatted

VERSIONS: Final = HERE / "versions.json"
PEEWEE_MODULES: Final = frozenset({Module.FIELD_REGISTER, Module.MEDIA})
TITLES: Final[Mapping[Module, str]] = {
    Module.ANNOTATION: "Annotation",
    Module.SYNCHRONISATION: "Synchronisation and membership",
    Module.MODELS: "Models and datasets",
    Module.FIELD_REGISTER: "the Field register",
    Module.MEDIA: "Media",
    Module.PUBLICATION: "Publication and analysis",
    Module.DESKTOP_SHELL: "the Desktop shell",
}
_LINE: Final = 100
# Each line of a statement becomes one string literal, indented by twelve spaces and followed
# by a comma at most.
_INDENT: Final = 13
# A row model's field may not take the name of a member of Peewee's Model or a Python keyword.
_TAKEN: Final = frozenset(dir(peewee.Model)) | frozenset(keyword.kwlist)
_FIELDS: Final = {INTEGER: "IntegerField", REAL: "FloatField"}


@dataclass(frozen=True)
class Version:
    """The version of one module's tables and the digest of the statements that carry it.

    Attributes:
        number: The version, from 1 on.
        digest: The SHA-256 of the statements, joined by blank lines.
    """

    number: int
    digest: str


def digest_of(texts: Iterable[str]) -> str:
    """Give the digest by which the ledger notices a change of a module's statements.

    Args:
        texts: The module's statements.

    Returns:
        The SHA-256 of the statements joined by blank lines, in hexadecimal.
    """
    return hashlib.sha256("\n\n".join(texts).encode("utf-8")).hexdigest()


def read_versions(path: Path = VERSIONS) -> dict[Module, Version]:
    """Read the ledger of versions.

    Args:
        path: The ledger, versions.json.

    Returns:
        Each module's version; a module that the ledger lacks is absent.
    """
    if not path.exists():
        return {}
    items = json.loads(path.read_text(encoding="utf-8"))
    return {Module(name): Version(item["number"], item["digest"]) for name, item in items.items()}


def write_versions(versions: Mapping[Module, Version], path: Path = VERSIONS) -> None:
    """Write the ledger of versions, in the order of the Module enumeration.

    Args:
        versions: Each module's version.
        path: The ledger, versions.json.
    """
    items = {
        str(module): {"number": versions[module].number, "digest": versions[module].digest}
        for module in Module
        if module in versions
    }
    path.write_text(json.dumps(items, indent=1) + "\n", encoding="utf-8")


def next_version(earlier: Version | None, texts: Iterable[str]) -> Version:
    """Give the version of a module's statements: the earlier one, or one more if they changed.

    Args:
        earlier: The module's version in the ledger, or None for a new module.
        texts: The module's statements now.

    Returns:
        The version that the statements carry.
    """
    digest = digest_of(texts)
    if earlier is None:
        return Version(1, digest)
    if earlier.digest == digest:
        return earlier
    return Version(earlier.number + 1, digest)


def module_file(design: ModuleDesign, version: Version) -> str:
    """Write the text of one module's tables.py, before Ruff formats it.

    Args:
        design: The module's design.
        version: The version that its statements carry.

    Returns:
        The file's text.

    Raises:
        ValueError: When a statement holds a line longer than the repository's 100 characters.
    """
    table_plan = plan(design)
    texts = statements(table_plan)
    for text in texts:
        for line in text.splitlines():
            if len(_literal(line)) + _INDENT > _LINE:
                message = f"a line of the tables of {design.module} is too long: {line}"
                raise ValueError(message)
    peewee_rows = design.module in PEEWEE_MODULES
    parts = [
        _header(design.module, peewee_rows=peewee_rows),
        _tables(design.module, version, texts),
    ]
    if peewee_rows:
        parts.extend(_row_model(table) for table in table_plan.tables)
        names = ", ".join(_row_name(table) for table in table_plan.tables)
        parts.append(f"ROWS: Final[tuple[type[peewee.Model], ...]] = ({names},)")
        parts.append(_PEEWEE_OPENER)
    else:
        parts.append(_SQLITE_OPENER)
    return "\n\n\n".join(parts) + "\n"


def generated_files(
    designs: Iterable[ModuleDesign], versions: Mapping[Module, Version]
) -> list[tuple[Path, str]]:
    """Write every module's tables.py, formatted by Ruff.

    Args:
        designs: The designs of the modules.
        versions: The version of each module's statements.

    Returns:
        Each file's path, relative to the repository's root, and its text.
    """
    files = []
    for design in designs:
        path = Path("src") / "pacha" / str(design.module) / "tables.py"
        files.append((path, formatted(str(path), module_file(design, versions[design.module]))))
    return files


def _header(module: Module, *, peewee_rows: bool) -> str:
    title = TITLES[module]
    owner = title[0].upper() + title[1:]
    lines = [
        f'"""The tables of the SQLite file that only {title} writes (D-1057).',
        "",
        "The file holds one table per entity class of the module's class diagrams, a column per",
        "attribute, and each link as the diagrams' notes say; the rules are those of",
        "tools/module_tables/rules.py. tools/module_tables writes this file from the class",
        "diagrams, so a change goes into the design, and the command runs again.",
    ]
    if peewee_rows:
        lines += [
            "",
            f"{owner} maps its rows with Peewee (D-1050, D-1087), so each table has a row model.",
        ]
    lines += [
        '"""',
        "",
        "# pylint: disable=duplicate-code  # One generator writes the tables of every module.",
        "# pylint: disable=too-many-lines  # One statement per table, column and index, so a",
        "# module with many tables is long.",
        "",
        "import sqlite3",
        "from pathlib import Path",
        "from typing import Final",
        "",
    ]
    if peewee_rows:
        lines += ["import peewee", ""]
        kernel = "OWN_FILE_PRAGMAS, Module, OwnFile, OwnRows, Tables, own_file_path"
    else:
        kernel = "Module, OwnFile, Tables, own_file_path"
    lines.append(f"from pacha.shared_kernel.files import {kernel}")
    return "\n".join(lines)


def _literal(line: str) -> str:
    return repr(line)


def _statement(text: str) -> str:
    # Each line of the statement is a literal of its own, so the statement reads as SQLite will
    # keep it in the file's schema, line by line.
    lines = text.splitlines()
    literals = [_literal(f"{line}\n") for line in lines[:-1]] + [_literal(lines[-1])]
    inner = "\n".join(f"            {literal}" for literal in literals)
    return f"        (\n{inner}\n        ),"


def _tables(module: Module, version: Version, texts: Iterable[str]) -> str:
    written = "\n".join(_statement(text) for text in texts)
    return (
        "TABLES: Final = Tables(\n"
        f"    module=Module.{module.name},\n"
        f"    version={version.number},\n"
        f"    statements=(\n{written}\n    ),\n)"
    )


def _row_name(table: Table) -> str:
    return "".join(part.capitalize() for part in table.name.split("_")) + "Row"


def _field(column: Column, table: Table) -> str:
    kind = "BooleanField" if column.flag else _FIELDS.get(column.sql_type, "TextField")
    settings = []
    if table.key == (column.name,):
        settings.append("primary_key=True")
    if column.nullable:
        settings.append("null=True")
    name = column.name
    if name in _TAKEN:
        settings.append(f'column_name="{name}"')
        name = f"{name}_value"
    return f"    {name} = peewee.{kind}({', '.join(settings)})"


def _kept_by_row(table: Table) -> str:
    # A table of linked pairs takes its association's code as its source, such as A2; a table
    # that the code adds names its rows in its source, whatever its key.
    if len(table.key) > 1 and re.fullmatch(r"A\d+", table.source):
        return f"one link of association {table.source}"
    return f"one {table.source}"


def _row_model(table: Table) -> str:
    lines = [
        f"class {_row_name(table)}(peewee.Model):",
        f'    """One row of the table {table.name}, which keeps {_kept_by_row(table)}."""',
        "",
        *(_field(column, table) for column in table.columns),
        "",
        "    class Meta:",
        '        """The table that the model maps."""',
        "",
        f'        table_name = "{table.name}"',
    ]
    if len(table.key) > 1:
        keys = ", ".join(f'"{name}"' for name in table.key)
        lines.append(f"        primary_key = peewee.CompositeKey({keys})")
    return "\n".join(lines)


_SQLITE_OPENER: Final = '''def open_own_file(folder: Path) -> OwnFile:
    """Open the module's own file for writing, in WAL mode, with its tables current.

    Args:
        folder: PACHA's data folder, which holds one file per module.

    Returns:
        The file, which a with block closes. Its outcome tells the module's subscriber whether
        to replay the record files (S2 of D-1061).
    """
    connection = sqlite3.connect(own_file_path(folder, TABLES.module))
    return OwnFile.prepare(connection, TABLES)'''

_PEEWEE_OPENER: Final = '''def open_own_file(folder: Path) -> OwnRows:
    """Open the module's own file for writing, in WAL mode, with its tables current.

    The tables come first, through Python's sqlite3, so Peewee opens a file whose tables
    already carry their version.

    Args:
        folder: PACHA's data folder, which holds one file per module.

    Returns:
        The file, which a with block closes. Its outcome tells the module's subscriber whether
        to replay the record files (S2 of D-1061).
    """
    path = own_file_path(folder, TABLES.module)
    with OwnFile.prepare(sqlite3.connect(path), TABLES) as prepared:
        outcome = prepared.outcome
    database = peewee.SqliteDatabase(str(path), pragmas=dict(OWN_FILE_PRAGMAS))
    database.connect()
    return OwnRows(database, ROWS, outcome)'''
