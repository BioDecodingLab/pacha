"""One column of a table in a module's file, as the rules and the additions give it."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Column:
    """One column of a table.

    Attributes:
        name: The column's name.
        sql_type: INTEGER, REAL or TEXT, and the collation of a text that compares otherwise than
            byte by byte.
        nullable: Whether the column may hold NULL.
        note: What the column keeps, written beside it in the table's statement.
        flag: Whether the column keeps a bool, so that a check admits only 0 and 1.
    """

    name: str
    sql_type: str
    nullable: bool
    note: str
    flag: bool = False
