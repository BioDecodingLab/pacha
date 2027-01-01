"""The tables of the SQLite file that only the Desktop shell writes (D-1057).

The file holds one table per entity class of the module's class diagrams, a column per
attribute, and each link as the diagrams' notes say; the rules are those of
tools/module_tables/rules.py. tools/module_tables writes this file from the class
diagrams, so a change goes into the design, and the command runs again.
"""

# pylint: disable=duplicate-code  # One generator writes the tables of every module.
# pylint: disable=too-many-lines  # The generator writes every table of the module here.

from pathlib import Path
from typing import Final

from pacha.shared_kernel.files import Module, OwnFile, Tables, own_file_path
from pacha.shared_kernel.own_lock import open_file

TABLES: Final = Tables(
    module=Module.DESKTOP_SHELL,
    statements=(
        (
            'CREATE TABLE "background_task" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the BackgroundTask\n'
            '  "kind" TEXT NOT NULL, -- TaskKind\n'
            '  "state" TEXT NOT NULL, -- TaskState\n'
            '  "kept" TEXT NOT NULL, -- KeptUnits\n'
            '  "restart_reason" TEXT, -- Optional[str]\n'
            '  "person" TEXT NOT NULL, -- PersonId\n'
            '  "hardware" TEXT NOT NULL, -- HardwareUse: its hold on the hardware\n'
            '  "listed_by" TEXT NOT NULL, -- TaskSource: a record or a start\n'
            '  "started_at" TEXT NOT NULL, -- DateTime (D-371): its start\n'
            '  "changed_at" TEXT NOT NULL, -- DateTime (D-371): its last state\n'
            '  "result" TEXT, -- Optional[str]: what it produced\n'
            '  "failure" TEXT -- Optional[str]: why it failed\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "measurement_event" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the MeasurementEvent\n'
            '  "kind" TEXT NOT NULL, -- the record type that the event comes from\n'
            '  "record" TEXT NOT NULL, -- RecordId\n'
            '  "model" TEXT, -- Optional[ModelId]: the model timed\n'
            '  "per_1000_media" INTEGER, -- Optional[Duration]: per 1,000 media\n'
            '  "computer" TEXT, -- Optional[ComputerKeyId]: the computer that timed\n'
            '  "measured_at" TEXT NOT NULL -- DateTime (D-371): the record\'s time\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "notice" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the Notice\n'
            '  "notice" TEXT NOT NULL, -- NoticeId\n'
            '  "person" TEXT NOT NULL, -- PersonId\n'
            '  "read" INTEGER NOT NULL\n'
            '    CHECK ("read" IN (0, 1)), -- bool\n'
            '  "kind" TEXT NOT NULL, -- NoticeKind\n'
            '  "text" TEXT, -- Optional[str]: what the notice names\n'
            '  "raised_at" TEXT NOT NULL, -- DateTime (D-371)\n'
            '  "record" TEXT, -- Optional[RecordId]: its record\n'
            '  "field" TEXT, -- Optional[FieldOfASequenceId]: the field it names\n'
            '  "assignment" TEXT -- Optional[AssignmentId]: the assignment it names\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "notice_read" (\n'
            '  "notice" TEXT NOT NULL PRIMARY KEY, -- NoticeId\n'
            '  "person" TEXT NOT NULL -- PersonId\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "progress_record" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the ProgressRecord\n'
            '  "units_done" INTEGER NOT NULL, -- int: whole units finished\n'
            '  "units_total" INTEGER, -- Optional[int]: units to do\n'
            '  "elapsed" INTEGER NOT NULL, -- Duration: the time it worked\n'
            '  "reported_at" TEXT NOT NULL -- DateTime (D-371): its last report\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "role_start" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- RecordId: the grant\'s record\n'
            '  "person" TEXT NOT NULL, -- PersonId\n'
            '  "role" TEXT NOT NULL, -- Role\n'
            '  "started_at" TEXT NOT NULL -- DateTime (D-371): the grant\'s first instant\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "run_record" (\n'
            '  "record" TEXT NOT NULL PRIMARY KEY, -- RecordId\n'
            '  "run" TEXT NOT NULL, -- the run\'s identifier in Models and datasets\n'
            '  "task" TEXT NOT NULL, -- TaskId: the task that lists the run\n'
            '  "kind" TEXT NOT NULL, -- TaskKind\n'
            '  "author" TEXT NOT NULL, -- PersonId\n'
            '  "made_at" TEXT NOT NULL, -- DateTime (D-371): the record\'s time\n'
            '  "state" TEXT, -- Optional[TaskState]: none for a withdrawal\n'
            '  "hardware" TEXT NOT NULL, -- HardwareUse\n'
            '  "units_total" INTEGER, -- Optional[int]: units to do\n'
            '  "failure" TEXT, -- Optional[str]: the run\'s stop reason\n'
            '  "here" INTEGER NOT NULL -- bool: made on this computer\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "task_change" (\n'
            '  "task" TEXT NOT NULL PRIMARY KEY, -- TaskId\n'
            '  "state" TEXT NOT NULL, -- TaskState\n'
            '  "kept" TEXT, -- Optional[KeptUnits]\n'
            '  "restart_reason" TEXT, -- Optional[RestartReason]\n'
            '  "changed_at" TEXT NOT NULL -- DateTime (D-371): the change\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "task_works_on" (\n'
            '  "task" TEXT NOT NULL, -- TaskId: the task\n'
            '  "works_on" TEXT NOT NULL, -- UUID: what it works on, such as a card\n'
            '  PRIMARY KEY ("task", "works_on")\n'
            ") STRICT"
        ),
        ('CREATE INDEX "task_change_by_state"\n  ON "task_change" ("state")'),
        ('CREATE INDEX "task_works_on_by_works_on"\n  ON "task_works_on" ("works_on")'),
        (
            'CREATE TABLE "subscriber_checkpoint" (\n'
            '  "subscriber" TEXT NOT NULL PRIMARY KEY, -- the module whose subscriber keeps it\n'
            '  "stamp" TEXT NOT NULL, -- DateTime: the later notary stamp of the file\n'
            '  "record" TEXT NOT NULL, -- RecordId\n'
            '  "arrived" INTEGER NOT NULL -- int: the records arrived up to this key\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "subscriber_reactions" (\n'
            '  "subscriber" TEXT NOT NULL PRIMARY KEY, -- the module whose subscriber keeps it\n'
            '  "declaration" TEXT NOT NULL -- JSON: the handler of each type, and REBUILT\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "subscriber_waiting" (\n'
            "  -- Fingerprint: the line of a waiting record that a handler applied\n"
            '  "line" TEXT NOT NULL PRIMARY KEY\n'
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
    return OwnFile.prepare(open_file(own_file_path(folder, TABLES.module)), TABLES)
