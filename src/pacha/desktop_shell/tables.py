"""The tables of the SQLite file that only the Desktop shell writes (D-1057).

The file holds one table per entity class of the module's class diagrams, a column per
attribute, and each link as the diagrams' notes say; the rules are those of
tools/module_tables/rules.py. tools/module_tables writes this file from the class
diagrams, so a change goes into the design, and the command runs again.
"""

# pylint: disable=duplicate-code  # One generator writes the tables of every module.

import sqlite3
from pathlib import Path
from typing import Final

from pacha.shared_kernel.files import Module, OwnFile, Tables, own_file_path

TABLES: Final = Tables(
    module=Module.DESKTOP_SHELL,
    version=2,
    statements=(
        (
            'CREATE TABLE "background_task" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the BackgroundTask\n'
            '  "kind" TEXT NOT NULL, -- TaskKind\n'
            '  "state" TEXT NOT NULL, -- TaskState\n'
            '  "kept" TEXT NOT NULL, -- KeptUnits\n'
            '  "restart_reason" TEXT, -- Optional[str]\n'
            '  "person" TEXT NOT NULL -- PersonId\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "measurement_event" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY -- the identifier of the MeasurementEvent\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "notice" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the Notice\n'
            '  "notice" TEXT NOT NULL, -- NoticeId\n'
            '  "person" TEXT NOT NULL, -- PersonId\n'
            '  "read" INTEGER NOT NULL\n'
            '    CHECK ("read" IN (0, 1)) -- bool\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "progress_record" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY -- the identifier of the ProgressRecord\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "subscriber_checkpoint" (\n'
            '  "subscriber" TEXT NOT NULL PRIMARY KEY, -- the module whose subscriber keeps it\n'
            '  "stamp" TEXT NOT NULL, -- DateTime: the later notary stamp of the file\n'
            '  "record" TEXT NOT NULL, -- RecordId\n'
            '  "arrived" INTEGER NOT NULL -- int: the records arrived up to this key\n'
            ") STRICT"
        ),
    ),
)


def open_own_file(folder: Path) -> OwnFile:
    """Open the module's own file for writing, in WAL mode, with its tables current.

    Args:
        folder: PACHA's data folder, which holds one file per module.

    Returns:
        The file, which a with block closes. Its outcome tells the module's subscriber whether
        to replay the record files (S2 of D-1061).
    """
    connection = sqlite3.connect(own_file_path(folder, TABLES.module))
    return OwnFile.prepare(connection, TABLES)
