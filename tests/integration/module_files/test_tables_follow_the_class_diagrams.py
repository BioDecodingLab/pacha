"""Tests that each module's real file holds the tables that its class diagrams give.

Each module opens its own file through its generated opener, and SQLite then reports the tables
it holds. The expected tables come from tools/module_tables/design.json, the extract of the class
diagrams: one table per entity class, with an ``id`` and one column per attribute, and each link
where the rules of tools/module_tables/rules.py place it (D-1057).
"""

import sqlite3
from contextlib import closing
from pathlib import Path

import peewee
import pytest

from pacha.media.tables import CardRow
from pacha.shared_kernel.bus import CHECKPOINT_TABLE, REACTIONS_TABLE
from pacha.shared_kernel.files import Module, OwnFile, OwnRows, TablesOutcome
from tests.support.module_files import OPENERS, TABLES, ModuleFiles
from tools.module_tables.additions import ADDITIONS, KEPT_FOR_COORDINATORS
from tools.module_tables.design import EXTRACT, LinkKind, ModuleDesign, from_json, snake
from tools.module_tables.rules import column_type

DESIGNS = {design.module: design for design in from_json(EXTRACT.read_text(encoding="utf-8"))}
type Columns = dict[str, tuple[str, bool]]


def _schema(path: Path) -> dict[str, Columns]:
    with closing(sqlite3.connect(path)) as connection:
        names = [
            name
            for (name,) in connection.execute("SELECT name FROM sqlite_schema WHERE type = 'table'")
        ]
        return {
            name: {
                column: (kind, bool(not_null))
                for column, kind, not_null in connection.execute(
                    'SELECT name, type, "notnull" FROM pragma_table_info(?)', (name,)
                )
            }
            for name in names
        }


def _expected_tables(design: ModuleDesign) -> set[str]:
    classes = {snake(entity.name) for entity in design.classes}
    pairs = {
        f"{snake(link.a.class_name)}_{snake(link.b.role)}"
        for link in design.links
        if link.kind is LinkKind.PAIRS
    }
    # Every file also keeps its subscriber's checkpoint (C52 of D-1079) and reactions (C13 of
    # D-1066), and the tables that its code keeps beyond the diagrams, each with its decision in
    # tools/module_tables/additions.py.
    added = {addition.table for addition in ADDITIONS.get(design.module, ())}
    return classes | pairs | added | {CHECKPOINT_TABLE, REACTIONS_TABLE}


@pytest.mark.parametrize("module", list(Module))
def test_a_new_file_holds_one_table_per_entity_class_and_per_table_of_pairs(
    module: Module, module_files: ModuleFiles
) -> None:
    module_files.create(module)

    assert set(_schema(module_files.path(module))) == _expected_tables(DESIGNS[module])


@pytest.mark.parametrize("module", list(Module))
def test_each_attribute_has_a_column_of_its_type(module: Module, module_files: ModuleFiles) -> None:
    module_files.create(module)
    schema = _schema(module_files.path(module))
    # A mandatory column that only coordinators read admits NULL, since a member's computer
    # keeps its row without it (rule 9 of tools/module_tables/rules.py, D-999).
    private = {(kept.table, kept.column) for kept in KEPT_FOR_COORDINATORS.get(module, ())}

    for entity in DESIGNS[module].classes:
        columns = schema[snake(entity.name)]
        assert columns["id"] == ("TEXT", True)
        for attribute in entity.attributes:
            kind, nullable = column_type(attribute.type)
            required = not nullable and (snake(entity.name), attribute.name) not in private
            assert columns[attribute.name] == (kind, required), (entity.name, attribute)


@pytest.mark.parametrize("module", list(Module))
def test_each_link_and_each_kept_identifier_has_its_column(
    module: Module, module_files: ModuleFiles
) -> None:
    module_files.create(module)
    schema = _schema(module_files.path(module))
    design = DESIGNS[module]

    for kept in design.kept:
        assert kept.attribute.name in schema[snake(kept.class_name)], kept
    for link in design.links:
        if link.kind is LinkKind.COLUMN:
            # The column sits at one end and takes the role of the other end.
            at_a = snake(link.b.role) in schema[snake(link.a.class_name)]
            at_b = snake(link.a.role) in schema[snake(link.b.class_name)]
            assert at_a or at_b, link
        elif link.kind is LinkKind.ASSOCIATION_CLASS:
            assert len(schema[snake(link.association_class or "")]) >= 3, link


@pytest.mark.parametrize("module", list(Module))
def test_a_file_opens_in_wal_mode_and_keeps_its_rows_at_its_second_opening(
    module: Module, module_files: ModuleFiles
) -> None:
    opener = OPENERS[module]

    with opener(module_files.folder) as first:
        created = first.outcome
    with opener(module_files.folder) as second:
        current = second.outcome

    with closing(sqlite3.connect(module_files.path(module))) as connection:
        assert connection.execute("PRAGMA journal_mode").fetchone() == ("wal",)
        assert connection.execute("PRAGMA user_version").fetchone() == (TABLES[module].version,)
    assert (created, current) == (TablesOutcome.CREATED, TablesOutcome.CURRENT)
    assert isinstance(
        first, OwnRows if module in {Module.FIELD_REGISTER, Module.MEDIA} else OwnFile
    )


def _mapping(model: type[peewee.Model]) -> tuple[str, list[str]]:
    meta = model._meta  # noqa: SLF001  # pylint: disable=protected-access  # Peewee documents it.
    return meta.table_name, [field.column_name for field in meta.sorted_fields]


@pytest.mark.parametrize("module", [Module.FIELD_REGISTER, Module.MEDIA])
def test_each_row_model_maps_its_table_column_for_column(
    module: Module, module_files: ModuleFiles
) -> None:
    with OPENERS[module](module_files.folder) as own:
        assert isinstance(own, OwnRows)
        mapped = dict(_mapping(model) for model in own.rows)
        # The kernel's subscriber writes its checkpoint and reactions through SQL, so no row model
        # maps them.
        columns = {
            table: [column.name for column in own.database.get_columns(table)]
            for table in own.database.get_tables()
            if table not in {CHECKPOINT_TABLE, REACTIONS_TABLE}
        }

    assert mapped == columns


def test_a_media_row_written_through_peewee_reads_back_through_peewee(
    module_files: ModuleFiles,
) -> None:
    with OPENERS[Module.MEDIA](module_files.folder) as own:
        assert isinstance(own, OwnRows)
        with own.bound():
            CardRow.create(
                id="card-1",
                label="CARD 7",
                period="{}",
                times_confirmed=True,
                awaits_answer=False,
                backed_up=False,
                deployment="deployment-1",
            )
            row = CardRow.get_by_id("card-1")

    assert (row.label, row.times_confirmed, row.memory_card) == ("CARD 7", True, None)
