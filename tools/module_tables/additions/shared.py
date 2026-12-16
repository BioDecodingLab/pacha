"""What the additions of every module share: their two classes, the column helpers and two columns.

Each module's file of this package builds its entries with these names, so an entry reads the
same in every file.
"""

from dataclasses import dataclass
from typing import Final

from tools.module_tables.columns import Column


@dataclass(frozen=True)
class Addition:
    """Columns added to one table, which a class diagram gives or which is new.

    Attributes:
        table: The table's name. A table that the diagrams give keeps its columns and gains
            these after them; a new table holds only these.
        source: The decision or ruling behind the addition, which names a new table's rows.
        columns: The added columns, in order.
        key: The primary key of a new table; a table that the diagrams give keeps its ``id``.
        indexes: The indexes that the code's lookups need, each named by its columns in order.
    """

    table: str
    source: str
    columns: tuple[Column, ...]
    key: tuple[str, ...] = ("id",)
    indexes: tuple[tuple[str, ...], ...] = ()


@dataclass(frozen=True)
class KeptForCoordinators:
    """A column that a class diagram makes mandatory, which only coordinators read.

    The record of such a row leaves the column out of the shared folder, and only the
    coordinators' folder carries it (pacha.field_register.records). A computer without that
    folder still keeps the row, so the column takes NULL there.

    Attributes:
        table: The table's name.
        column: The column's name.
        source: The decision that keeps the column for coordinators.
    """

    table: str
    column: str
    source: str


def required(name: str, sql_type: str, note: str) -> Column:
    """Give a column that never holds NULL.

    Args:
        name: The column's name.
        sql_type: INTEGER, REAL or TEXT.
        note: What the column keeps, written beside it in the table's statement.

    Returns:
        The column.
    """
    return Column(name, sql_type, nullable=False, note=note)


def flag(name: str, note: str) -> Column:
    """Give a column that keeps a bool, which a check holds to 0 and 1.

    Args:
        name: The column's name.
        note: What the column keeps, written beside it in the table's statement.

    Returns:
        The column, an INTEGER that never holds NULL.
    """
    return Column(name, "INTEGER", nullable=False, note=note, flag=True)


def optional(name: str, sql_type: str, note: str) -> Column:
    """Give a column that holds NULL while its value is unknown.

    Args:
        name: The column's name.
        sql_type: INTEGER, REAL or TEXT.
        note: What the column keeps, written beside it in the table's statement.

    Returns:
        The column.
    """
    return Column(name, sql_type, nullable=True, note=note)


# A row that its reactions derive keeps the time of its latest record and that record, so a
# later record replaces the row and an earlier one leaves it, whatever order they arrive in
# (D-371). The Field register and Models and datasets both keep rows this way.
RECORD_ORDER: Final = (
    required("recorded_at", "TEXT", "DateTime (D-371): its latest record"),
    required("record", "TEXT", "RecordId: that record, which breaks a tie of times"),
)
