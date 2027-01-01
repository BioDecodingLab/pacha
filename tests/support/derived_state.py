"""What two computers derive alike from the record files, and what one computer keeps for itself.

QA-4 asks that computers holding the same record files «derive identical states, compared by a
digest of each derived database». A module's file also holds rows that no record gives, such as
the log of this computer's own exchanges. The record files of the coordinators' folder reach the
coordinators' computers alone, because no other member reads that folder (D-354). ``OWN_PARTS``
lists each such part with its reason, so a comparison leaves out what it names and nothing else:
a new table is compared until someone writes here why it differs (D-1047).
"""

import sqlite3
from dataclasses import dataclass
from typing import Final

from pacha.shared_kernel.files import Module, database_digest, quoted
from pacha.shared_kernel.values import Fingerprint
from pacha.shared_kernel.views import OwnerFile
from tests.support.plain_copies import plain_copy


@dataclass(frozen=True, slots=True)
class OwnPart:
    """A table, or some of its columns or rows, that two computers may hold unlike.

    Attributes:
        module: The module whose file holds the table.
        table: The table's name.
        columns: The columns to leave out, or none to leave out whole rows.
        reason: Why the record files do not give this part to every computer.
        rows: The SQL condition of the rows to leave out when no column is named. By default it
            names every row.
    """

    module: Module
    table: str
    columns: tuple[str, ...]
    reason: str
    rows: str = "TRUE"


_SHELL: Final = "the Desktop shell keeps the background work and notices of this computer (D-1059)"
_COORDINATORS_ONLY: Final = "only coordinators' computers read the coordinators' folder (D-354)"

OWN_PARTS: Final = (
    *(
        OwnPart(module, "subscriber_checkpoint", ("arrived",), f"a count: {_COORDINATORS_ONLY}")
        for module in Module
    ),
    *(
        OwnPart(module, "subscriber_waiting", (), "what this computer applied while it waited")
        for module in Module
    ),
    OwnPart(Module.ANNOTATION, "last_batch_size", (), "the size a coordinator typed here (D-498)"),
    OwnPart(
        Module.ANNOTATION,
        "field_state_change",
        (),
        "what each exchange of this computer changed, in the order it received the files (UC-10)",
    ),
    OwnPart(
        Module.SYNCHRONISATION,
        "access_to_withdraw",
        (),
        "the erased contact of a person, which only a coordinator's computer held (D-770)",
    ),
    OwnPart(Module.SYNCHRONISATION, "brought_file", (), "which of its exchanges brought a file"),
    OwnPart(Module.SYNCHRONISATION, "clock_error", (), "the error of this computer's clock"),
    OwnPart(Module.SYNCHRONISATION, "exchange_log", (), "the exchanges this computer ran"),
    OwnPart(
        Module.SYNCHRONISATION,
        "listed_item",
        (),
        _COORDINATORS_ONLY,
        rows="folder = 'coordinators/records'",
    ),
    OwnPart(Module.SYNCHRONISATION, "listing_mark", (), "where this computer's listing starts"),
    OwnPart(Module.SYNCHRONISATION, "unvouched_copy", (), "when this computer first saw the copy"),
    OwnPart(
        Module.SYNCHRONISATION,
        "organisation_folder",
        (),
        "the founder's key that a computer keeps when it signs up (UC-44)",
    ),
    # The next three parts keep this order: a refused act finds its folder through its record, and
    # a record finds its folder through the row of its file.
    OwnPart(
        Module.SYNCHRONISATION,
        "refused_act",
        (),
        _COORDINATORS_ONLY,
        rows="record IN (SELECT identifier FROM record JOIN received_file ON file = fingerprint"
        " WHERE path LIKE 'coordinators/records/%')",
    ),
    OwnPart(
        Module.SYNCHRONISATION,
        "record",
        (),
        _COORDINATORS_ONLY,
        rows="file IN (SELECT fingerprint FROM received_file"
        " WHERE path LIKE 'coordinators/records/%')",
    ),
    OwnPart(Module.SYNCHRONISATION, "received_file", (), "the files this computer downloaded"),
    OwnPart(Module.SYNCHRONISATION, "store_room", (), "this computer's count of the store"),
    OwnPart(Module.SYNCHRONISATION, "store_silence", (), "what this computer's exchange found"),
    OwnPart(Module.SYNCHRONISATION, "uploaded_medium", (), "the media this computer uploaded"),
    OwnPart(Module.SYNCHRONISATION, "failed_upload", (), "the failed checks of its uploads"),
    OwnPart(
        Module.SYNCHRONISATION,
        "person",
        ("full_name", "contact", "names_version", "contact_version"),
        "no record carries them; the person files give each computer what its person may read"
        " (D-770)",
    ),
    OwnPart(
        Module.FIELD_REGISTER,
        "station",
        ("location_name", "position"),
        "only coordinators' computers hold a station's exact place (D-354, QA-0)",
    ),
    OwnPart(
        Module.MODELS,
        "classification_owed",
        (),
        "the sequences this computer still has to classify",
    ),
    OwnPart(Module.MODELS, "fill_owed", (), "the boxes this computer still has to fill"),
    OwnPart(Module.DESKTOP_SHELL, "background_task", (), _SHELL),
    OwnPart(Module.DESKTOP_SHELL, "notice", (), _SHELL),
    OwnPart(Module.DESKTOP_SHELL, "progress_record", (), _SHELL),
    OwnPart(Module.DESKTOP_SHELL, "task_works_on", (), _SHELL),
)
"""Every part of a module's file that the comparison of two computers leaves out, in its order."""


def derived_digest(file: OwnerFile, module: Module) -> Fingerprint:
    """Digest what the record files give a computer in one module's file (QA-4).

    The digest works on a copy in memory, so the computer's own file never changes.

    Args:
        file: The module's file of one computer.
        module: The module that owns the file, whose own parts the digest leaves out.

    Returns:
        The digest, equal for two computers that derived the same rows.

    Raises:
        sqlite3.OperationalError: When a part of ``OWN_PARTS`` names a table or a column that
            the file lacks, so that a renamed table cannot stay left out in silence.
    """
    with file.reading() as source:
        copy = plain_copy(source)
    try:
        for part in OWN_PARTS:
            if part.module is module:
                _leave_out(copy, part)
        return database_digest(copy)
    finally:
        copy.close()


def rows_digest(connection: sqlite3.Connection) -> Fingerprint:
    """Digest a module's file without the lines of the records that it applied while they waited.

    The subscriber keeps such a line beside the rows of the module (D-370), so a test that asks
    whether a waiting record changed those rows leaves the lines out.

    Args:
        connection: The connection of the module's own file, inside a transaction or not.

    Returns:
        The digest of every other table.
    """
    # SQLite copies no file while its own connection holds a write, so the lines go inside a
    # savepoint and come back with it.
    connection.execute("SAVEPOINT without_lines")
    try:
        connection.execute("DELETE FROM subscriber_waiting")
        return database_digest(connection)
    finally:
        connection.execute("ROLLBACK TO without_lines")
        connection.execute("RELEASE without_lines")


def _leave_out(copy: sqlite3.Connection, part: OwnPart) -> None:
    """Take one part of ``OWN_PARTS`` out of the copy of a module's file."""
    # Names and conditions come from OWN_PARTS above, so no outside text reaches a statement.
    table = quoted(part.table)
    if not part.columns:
        copy.execute(f"DELETE FROM {table} WHERE {part.rows}")  # noqa: S608  # nosec B608 # The texts of OWN_PARTS.
        return
    # Zero fits every column type, and «arrived» refuses NULL.
    alike = ", ".join(f"{quoted(column)} = 0" for column in part.columns)
    copy.execute(f"UPDATE {table} SET {alike}")  # noqa: S608  # The names come from OWN_PARTS.
