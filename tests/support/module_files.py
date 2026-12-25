"""Arrange rows in any module's own file, so that a test reads another module's data early.

A task tests its reads of another module through the views before that module's commands exist
to write the rows. The helper first opens the file through the owner's own opener, so the file
gets its tables and the guards of tests/contracts/architecture record the owner as its writer,
as in PACHA (D-1057). It then writes the rows with Python's sqlite3, from the test's own code.
"""

import datetime as dt
import uuid
from collections.abc import Callable, Mapping
from contextlib import AbstractContextManager, closing
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from pacha.annotation import tables as annotation
from pacha.desktop_shell import tables as desktop_shell
from pacha.field_register import tables as field_register
from pacha.media import tables as media
from pacha.models import tables as models
from pacha.publication import tables as publication
from pacha.shared_kernel.enumerations import Role, RoleGrantState
from pacha.shared_kernel.files import (
    ColumnValue,
    Module,
    OwnFile,
    OwnRows,
    Tables,
    own_file_path,
    quoted,
    to_column,
)
from pacha.shared_kernel.identifiers import PersonId
from pacha.shared_kernel.own_lock import open_file
from pacha.shared_kernel.values import Interval
from pacha.shared_kernel.views import OwnerFile
from pacha.synchronisation import tables as synchronisation

type Opener = Callable[[Path], AbstractContextManager[OwnFile] | AbstractContextManager[OwnRows]]

OPENERS: Final[Mapping[Module, Opener]] = {
    Module.ANNOTATION: annotation.open_own_file,
    Module.SYNCHRONISATION: synchronisation.open_own_file,
    Module.MODELS: models.open_own_file,
    Module.FIELD_REGISTER: field_register.open_own_file,
    Module.MEDIA: media.open_own_file,
    Module.PUBLICATION: publication.open_own_file,
    Module.DESKTOP_SHELL: desktop_shell.open_own_file,
}
TABLES: Final[Mapping[Module, Tables]] = {
    Module.ANNOTATION: annotation.TABLES,
    Module.SYNCHRONISATION: synchronisation.TABLES,
    Module.MODELS: models.TABLES,
    Module.FIELD_REGISTER: field_register.TABLES,
    Module.MEDIA: media.TABLES,
    Module.PUBLICATION: publication.TABLES,
    Module.DESKTOP_SHELL: desktop_shell.TABLES,
}
# A column that the test leaves out takes a value of its type, so a test names only the columns
# that its read looks at.
_NEUTRAL: Final[Mapping[str, ColumnValue]] = {"INTEGER": 0, "REAL": 0.0, "TEXT": ""}


@dataclass(frozen=True)
class ModuleFiles:
    """The files of every module in one test's own data folder.

    Attributes:
        folder: The test's data folder.
    """

    folder: Path

    def path(self, module: Module) -> Path:
        """Give the path of a module's file in the test's folder.

        Args:
            module: The module that owns the file.

        Returns:
            The path, whether or not the file exists yet.
        """
        return own_file_path(self.folder, module)

    def create(self, module: Module) -> None:
        """Create a module's file with its tables, through the module's own opener.

        Args:
            module: The module that owns the file.
        """
        with OPENERS[module](self.folder):
            pass

    def arrange(self, module: Module, table: str, *rows: Mapping[str, object]) -> list[str]:
        """Write rows into one table of a module's file, as its commands would.

        Args:
            module: The module that owns the file.
            table: The table, such as ``card_medium``.
            *rows: One mapping per row, from column to value; files.to_column writes each value.
                A row without ``id`` takes a new UUID, and every other column that the row
                leaves out and that admits no NULL takes 0, 0.0 or an empty text.

        Returns:
            The ``id`` of each row, in order; a table without that column gives empty texts.
        """
        self.create(module)
        identifiers: list[str] = []
        with closing(open_file(self.path(module))) as connection:
            columns = connection.execute(
                'SELECT name, type, "notnull" FROM pragma_table_info(?)', (table,)
            ).fetchall()
            for row in rows:
                values = _complete(row, columns)
                names = ", ".join(quoted(name) for name in values)
                places = ", ".join("?" for _ in values)
                # The table and the columns come from the file's own schema, quoted, and the
                # values travel as parameters.
                head = f"INSERT INTO {quoted(table)} ({names})"
                statement = f"{head} VALUES ({places})"
                connection.execute(statement, tuple(values.values()))
                identifiers.append(str(values.get("id", "")))
            connection.commit()
        return identifiers

    def remove(self, module: Module, table: str, identifier: str) -> None:
        """Take one row out of a module's file, as the deletion of its thing does.

        Args:
            module: The module that owns the file.
            table: The table.
            identifier: The row's ``id``.
        """
        with closing(open_file(self.path(module))) as connection:
            statement = f"DELETE FROM {quoted(table)} WHERE id = ?"  # noqa: S608  # The test names it.
            connection.execute(statement, (identifier,))
            connection.commit()

    def arrange_coordinator(
        self, organisation: str, coordinator: PersonId, clock_start: dt.datetime
    ) -> None:
        """Give the data folder an invented organisation whose coordinator holds her role.

        The grant carries its validity as put_role_grant writes it: open, and begun a year
        before the fake clock's start. A role ends at its validity's end (D-278), so a people
        view that judges the role by its validity still finds it in force.

        Args:
            organisation: The organisation's identifier.
            coordinator: The person who holds the role.
            clock_start: The fake clock's start.
        """
        self.arrange(Module.SYNCHRONISATION, "organisation", {"id": organisation})
        grant = {
            "person": str(coordinator),
            "role": Role.COORDINATOR,
            "validity": Interval(clock_start - dt.timedelta(days=365), None),
            "state": RoleGrantState.GRANTED,
        }
        self.arrange(Module.SYNCHRONISATION, "role_grant", grant)

    def owner_file(self, module: Module) -> OwnerFile:
        """Give the read-only file that a module's views read.

        Args:
            module: The module that owns the file.

        Returns:
            The file, as the views open it.
        """
        return OwnerFile.of(self.folder, module)


def _complete(
    row: Mapping[str, object], columns: list[tuple[str, str, int]]
) -> dict[str, ColumnValue]:
    values = {name: to_column(value) for name, value in row.items()}
    for name, sql_type, not_null in columns:
        if name == "id" and name not in values:
            values[name] = str(uuid.uuid4())
        elif not_null and name not in values:
            values[name] = _NEUTRAL[sql_type]
    return values
