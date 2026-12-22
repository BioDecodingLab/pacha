"""What two computers derive alike from the record files, and what one computer keeps for itself.

QA-4 asks that computers holding the same record files «derive identical states, compared by a
digest of each derived database». A module's file also holds rows that no record gives, such as
the log of this computer's own exchanges. ``OWN_PARTS`` lists each of them with its reason, so a
comparison leaves out what it names and nothing else: a new table is compared until someone
writes here why it differs (D-1047).
"""

import sqlite3
from dataclasses import dataclass
from typing import Final

from pacha.shared_kernel.files import Module, database_digest, quoted
from pacha.shared_kernel.values import Fingerprint
from pacha.shared_kernel.views import OwnerFile


@dataclass(frozen=True, slots=True)
class OwnPart:
    """A table, or some of its columns, that each computer fills for itself.

    Attributes:
        module: The module whose file holds the table.
        table: The table's name.
        columns: The columns to leave out, or none to leave out every row of the table.
        reason: Why the record files do not give this part to every computer.
    """

    module: Module
    table: str
    columns: tuple[str, ...]
    reason: str


_SHELL: Final = "the Desktop shell keeps the background work and notices of this computer (D-1059)"

OWN_PARTS: Final = (
    OwnPart(Module.ANNOTATION, "last_batch_size", (), "the size a coordinator typed here (D-498)"),
    OwnPart(Module.SYNCHRONISATION, "clock_error", (), "the error of this computer's clock"),
    OwnPart(Module.SYNCHRONISATION, "exchange_log", (), "the exchanges this computer ran"),
    OwnPart(Module.SYNCHRONISATION, "listing_mark", (), "where this computer's listing starts"),
    OwnPart(
        Module.SYNCHRONISATION,
        "organisation_folder",
        (),
        "the founder's key that a computer keeps when it signs up (UC-44)",
    ),
    OwnPart(Module.SYNCHRONISATION, "received_file", (), "the files this computer downloaded"),
    OwnPart(Module.SYNCHRONISATION, "store_room", (), "this computer's count of the store"),
    OwnPart(Module.SYNCHRONISATION, "uploaded_medium", (), "the media this computer uploaded"),
    OwnPart(
        Module.SYNCHRONISATION,
        "person",
        ("full_name", "contact"),
        "no record carries them; they stay where they were typed (D-770)",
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
"""Every part of a module's file that the comparison of two computers leaves out."""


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
    copy = sqlite3.connect(":memory:")
    try:
        with file.reading() as source:
            source.backup(copy)
        for part in OWN_PARTS:
            if part.module is module:
                _leave_out(copy, part)
        return database_digest(copy)
    finally:
        copy.close()


def _leave_out(copy: sqlite3.Connection, part: OwnPart) -> None:
    """Empty one computer's own part in the copy of a module's file."""
    # The names come from OWN_PARTS above and are quoted, so no outside text reaches a statement.
    table = quoted(part.table)
    if not part.columns:
        copy.execute(f"DELETE FROM {table}")  # noqa: S608  # nosec B608 # Names of this file.
        return
    emptied = ", ".join(f"{quoted(column)} = NULL" for column in part.columns)
    copy.execute(f"UPDATE {table} SET {emptied}")  # noqa: S608  # The names come from OWN_PARTS.
