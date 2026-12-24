"""Turn one module's design into the tables, columns and indexes of its SQLite file.

The following rules place every item of the class diagrams, so a new run of the command gives
the same tables from the same diagrams:

1. Each entity class gets one table, named in snake case, whose ``id`` column keeps the
   identifier of each instance. A kind of a general class keeps only its own attributes, and
   its ``id`` equals the ``id`` of its row in the general class's table.
2. Each attribute gets one column of the type that the module docstring of files.py gives, NOT
   NULL unless the attribute is Optional.
3. A link kept as a column goes to the rows at its many end, or else at its optional end; when
   both ends are alike, the second end's rows keep it. The column takes the other end's role as
   its name and holds that end's identifier, and a qualifier adds its columns beside it.
4. A link kept as pairs gets a table of its own with one column per end, and an association
   class keeps both ends in its own table.
5. An identifier of another module's data that a class keeps becomes a column of that class,
   unless an attribute already keeps it.
6. Each column that keeps a link, and each column that a qualifier of the service names, gets an
   index, so that a lookup by the far end reads only the rows it needs.
7. Each file ends with the three tables of the shared kernel's bus: ``subscriber_checkpoint``, in
   which the module's subscriber keeps its checkpoint, as each subscriber class of the diagrams
   says (C52 of D-1079, D-1091); ``subscriber_reactions``, in which it keeps the declaration of
   its reactions (C13 of D-1066); and ``subscriber_waiting``, in which it keeps the lines of the
   waiting records that its handlers applied (D-370).
8. The columns, tables and indexes that a module's code keeps beyond its diagrams come from
   ``ADDITIONS`` of the additions package, one file per module, each with the decision behind
   it, after the diagrams' own. An addition may name a partial index, which holds only the rows
   that its condition selects.
9. A mandatory column that only coordinators read admits NULL, since a computer without the
   coordinators' folder keeps the row without it; ``KEPT_FOR_COORDINATORS`` of the additions
   package names each such column with its decision.

No column declares a foreign key: the records are the truth (D-265), and a read model replays
them in their arrival order, which may name a row before the record that creates it arrives.
"""

from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field, replace
from typing import Final

from pacha.shared_kernel import identifiers
from pacha.shared_kernel.bus import SUBSCRIBER_STATEMENTS
from pacha.shared_kernel.files import quoted
from tools.module_tables.additions import ADDITIONS, KEPT_FOR_COORDINATORS, Addition
from tools.module_tables.columns import Column
from tools.module_tables.design import (
    Attribute,
    End,
    EntityClass,
    Link,
    LinkKind,
    ModuleDesign,
    snake,
)

INTEGER: Final = "INTEGER"
REAL: Final = "REAL"
TEXT: Final = "TEXT"
# A line of a statement stays within 80 characters, so that its literal in tables.py stays within
# the repository's 100.
WIDTH: Final = 80
_OPTIONAL: Final = ("Optional[", "]")
_INTEGER_TYPES: Final = frozenset({"bool", "int", "Integer", "Duration"})


@dataclass(frozen=True)
class Table:
    """One table of a module's file.

    Attributes:
        name: The table's name.
        columns: The table's columns, the key first.
        key: The columns of the primary key.
        source: The class or the association whose rows the table keeps.
    """

    name: str
    columns: tuple[Column, ...]
    key: tuple[str, ...]
    source: str


@dataclass(frozen=True)
class Index:
    """One index of a table.

    Attributes:
        table: The table.
        columns: The indexed columns, in order.
        condition: The condition of the rows that a partial index holds, or None for every row.
    """

    table: str
    columns: tuple[str, ...]
    condition: str | None = None

    @property
    def name(self) -> str:
        """Name the index after its table and columns, such as ``visit_by_deployment``."""
        return f"{self.table}_by_{'_'.join(self.columns)}"


@dataclass(frozen=True)
class Plan:
    """The tables and indexes of one module's file.

    Attributes:
        design: The design that the plan follows.
        tables: The tables, by name.
        indexes: The indexes, by name.
    """

    design: ModuleDesign
    tables: tuple[Table, ...]
    indexes: tuple[Index, ...]


class PlanError(ValueError):
    """The design gives two tables one name, or a link a class that the module lacks."""


def column_type(design_type: str) -> tuple[str, bool]:
    """Give the SQLite type of a design type, and whether the column may hold NULL.

    Args:
        design_type: The type as the class diagram writes it, such as ``Optional[Duration]``.

    Returns:
        The SQLite type and True for an Optional type.
    """
    base, nullable = design_type, False
    if design_type.startswith(_OPTIONAL[0]) and design_type.endswith(_OPTIONAL[1]):
        base, nullable = design_type[len(_OPTIONAL[0]) : -len(_OPTIONAL[1])], True
    if base in _INTEGER_TYPES or _counts(base):
        return INTEGER, nullable
    if base == "float":
        return REAL, nullable
    return TEXT, nullable


def _counts(name: str) -> bool:
    # An identifier made over int, such as RuleVersionNumber, counts, so it sorts as a number.
    kind = getattr(identifiers, name, None)
    return getattr(kind, "__supertype__", None) is int


def _attribute_column(attribute: Attribute, code: str | None = None) -> Column:
    sql_type, nullable = column_type(attribute.type)
    flag = attribute.type.removeprefix(_OPTIONAL[0]).removesuffix(_OPTIONAL[1]) == "bool"
    note = f"{code}: {attribute.type}" if code else attribute.type
    return Column(attribute.name, sql_type, nullable, note, flag)


@dataclass
class _Draft:
    """The tables of one module while the rules add columns and indexes to them."""

    design: ModuleDesign
    columns: dict[str, dict[str, Column]] = field(default_factory=dict)
    keys: dict[str, tuple[str, ...]] = field(default_factory=dict)
    sources: dict[str, str] = field(default_factory=dict)
    indexes: dict[str, Index] = field(default_factory=dict)

    def table(self, name: str, source: str, key: tuple[str, ...]) -> dict[str, Column]:
        """Start a table, and refuse a second item that would take its name."""
        if name in self.columns:
            message = f"{source} and {self.sources[name]} would both take the table {name}"
            raise PlanError(message)
        self.sources[name] = source
        self.keys[name] = key
        return self.columns.setdefault(name, {})

    def add(self, table: str, column: Column) -> bool:
        """Add a column unless the table has one of that name; tell whether it added it."""
        columns = self.columns[table]
        if column.name in columns:
            return False
        columns[column.name] = column
        return True

    def index(self, table: str, *columns: str, condition: str | None = None) -> None:
        """Add an index, once."""
        index = Index(table, columns, condition)
        self.indexes.setdefault(index.name, index)


def _class_table(draft: _Draft, entity: EntityClass) -> None:
    whose = f"its {entity.general} row" if entity.general else f"the {entity.name}"
    columns = draft.table(snake(entity.name), entity.name, ("id",))
    columns["id"] = Column("id", TEXT, nullable=False, note=f"the identifier of {whose}")
    for attribute in entity.attributes:
        draft.add(snake(entity.name), _attribute_column(attribute))


def _holder(link: Link) -> tuple[End, End]:
    """Give the end whose rows keep the link's column, then the end that the column names."""
    if link.b.many != link.a.many:
        return (link.b, link.a) if link.b.many else (link.a, link.b)
    optional_a = link.a.multiplicity.startswith("0")
    optional_b = link.b.multiplicity.startswith("0")
    return (link.a, link.b) if optional_a and not optional_b else (link.b, link.a)


def _qualifier_columns(qualifier: str | None) -> Iterator[Attribute]:
    for part in (qualifier or "").split(","):
        name, _, design_type = part.partition(":")
        if design_type:
            yield Attribute(snake(name.strip()), design_type.strip())


def _column_link(draft: _Draft, link: Link) -> None:
    holder, named = _holder(link)
    table = snake(holder.class_name)
    column = Column(
        snake(named.role),
        TEXT,
        nullable=named.multiplicity != "1",
        note=f"{link.code}: {named.class_name}",
    )
    draft.add(table, column)
    qualifiers: list[str] = []
    for end in (link.a, link.b):
        for attribute in _qualifier_columns(end.qualifier):
            draft.add(table, _attribute_column(attribute, link.code))
            qualifiers.append(attribute.name)
    draft.index(table, column.name, *qualifiers)


def _end_column(link: Link, end: End) -> Column:
    # A link between two instances of one class names its columns by role, since the class's
    # name would give both columns one name.
    same = link.a.class_name == link.b.class_name
    return Column(
        snake(end.role) if same else snake(end.class_name),
        TEXT,
        nullable=False,
        note=f"{link.code}: {end.class_name}",
    )


def _pairs_link(draft: _Draft, link: Link) -> None:
    first, second = _end_column(link, link.a), _end_column(link, link.b)
    name = f"{snake(link.a.class_name)}_{snake(link.b.role)}"
    columns = draft.table(name, link.code, (first.name, second.name))
    columns.update({first.name: first, second.name: second})
    draft.index(name, second.name)


def _association_class_link(draft: _Draft, link: Link) -> None:
    table = snake(link.association_class or "")
    if table not in draft.columns:
        message = f"{link.code} names the association class {link.association_class}, unknown"
        raise PlanError(message)
    for column in (_end_column(link, link.a), _end_column(link, link.b)):
        draft.add(table, column)
        draft.index(table, column.name)


def _add(draft: _Draft, addition: Addition) -> None:
    if addition.table not in draft.columns:
        draft.table(addition.table, addition.source, addition.key)
    for column in addition.columns:
        if not draft.add(addition.table, column):
            message = f"{addition.source} adds {column.name}, which {addition.table} already has"
            raise PlanError(message)
    for columns in addition.indexes:
        draft.index(addition.table, *columns)
    for partial in addition.partial_indexes:
        draft.index(addition.table, *partial.columns, condition=partial.condition)


def plan(design: ModuleDesign) -> Plan:
    """Apply the rules of the module docstring to one module's design.

    Args:
        design: The module's design.

    Returns:
        The tables and indexes of the module's file, sorted by name.

    Raises:
        PlanError: When two items would take one table name, or an association class is unknown.
    """
    draft = _Draft(design)
    for entity in design.classes:
        _class_table(draft, entity)
    for kept in design.kept:
        draft.add(snake(kept.class_name), _attribute_column(kept.attribute, kept.code))
    placing = {
        LinkKind.COLUMN: _column_link,
        LinkKind.PAIRS: _pairs_link,
        LinkKind.ASSOCIATION_CLASS: _association_class_link,
    }
    for link in design.links:
        placing[link.kind](draft, link)
    for addition in ADDITIONS.get(design.module, ()):
        _add(draft, addition)
    for private in KEPT_FOR_COORDINATORS.get(design.module, ()):
        # A rule's test may plan a few classes of the module, so a table it leaves out is skipped.
        column = draft.columns.get(private.table, {}).get(private.column)
        if column is not None:
            note = f"{column.note}, kept for coordinators ({private.source})"
            draft.columns[private.table][private.column] = replace(column, nullable=True, note=note)
    for lookup in design.lookups:
        table = snake(lookup.class_name)
        for name in lookup.names:
            if name in draft.columns.get(table, {}) and name != "id":
                draft.index(table, name)
    tables = tuple(
        Table(name, tuple(columns.values()), draft.keys[name], draft.sources[name])
        for name, columns in sorted(draft.columns.items())
    )
    return Plan(design, tables, tuple(index for _, index in sorted(draft.indexes.items())))


def statements(table_plan: Plan) -> tuple[str, ...]:
    """Write the statements that create the planned tables and indexes.

    Args:
        table_plan: The plan of one module.

    Returns:
        One CREATE TABLE per table, each a STRICT table, then one CREATE INDEX per index, then
        the tables of the subscriber.
    """
    indexes = tuple(map(_create_index, table_plan.indexes))
    tables = tuple(_create_table(table) for table in table_plan.tables)
    return (*tables, *indexes, *SUBSCRIBER_STATEMENTS)


def _create_index(index: Index) -> str:
    rows = "" if index.condition is None else f"\n  WHERE {index.condition}"
    head = f"CREATE INDEX {quoted(index.name)}"
    return f"{head}\n  ON {quoted(index.table)} ({_names(index.columns)}){rows}"


def _names(columns: Iterable[str]) -> str:
    return ", ".join(quoted(column) for column in columns)


def _definition(column: Column, *, alone_key: bool) -> list[str]:
    text = f"{quoted(column.name)} {column.sql_type}"
    if not column.nullable:
        text += " NOT NULL"
    if alone_key:
        text += " PRIMARY KEY"
    lines = [f"  {text}"]
    if column.flag:
        lines.append(f"    CHECK ({quoted(column.name)} IN (0, 1))")
    return lines


def _create_table(table: Table) -> str:
    # Each definition carries its note as an SQL comment, so that a reader of the file's schema
    # sees what each column keeps. A note that would make its line too long goes on the line
    # above the definition.
    alone = len(table.key) == 1
    columns = [
        (_definition(column, alone_key=alone and column.name in table.key), f"-- {column.note}")
        for column in table.columns
    ]
    if not alone:
        columns.append(([f"  PRIMARY KEY ({_names(table.key)})"], ""))
    body: list[str] = []
    for place, (lines, note) in enumerate(columns):
        lines[-1] += "," if place < len(columns) - 1 else ""
        if note and len(lines[-1]) + len(note) + 1 > WIDTH:
            body.append(f"  {note}")
        elif note:
            lines[-1] += f" {note}"
        body.extend(lines)
    return "\n".join([f"CREATE TABLE {quoted(table.name)} (", *body, ") STRICT"])
