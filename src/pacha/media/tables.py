"""The tables of the SQLite file that only Media writes (D-1057).

The file holds one table per entity class of the module's class diagrams, a column per
attribute, and each link as the diagrams' notes say; the rules are those of
tools/module_tables/rules.py. tools/module_tables writes this file from the class
diagrams, so a change goes into the design, and the command runs again.

Media maps its rows with Peewee (D-1050, D-1087), so each table has a row model.
"""

# pylint: disable=duplicate-code  # One generator writes the tables of every module.
# pylint: disable=too-many-lines  # The generator writes every table of the module here.

from pathlib import Path
from typing import Final

import peewee

from pacha.shared_kernel.files import (
    OWN_FILE_PRAGMAS,
    LockedDatabase,
    Module,
    OwnFile,
    OwnRows,
    Tables,
    own_file_path,
)
from pacha.shared_kernel.own_lock import open_file

TABLES: Final = Tables(
    module=Module.MEDIA,
    statements=(
        (
            'CREATE TABLE "backup_password" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the BackupPassword\n'
            '  "organisation" TEXT NOT NULL, -- OrganisationId\n'
            '  "protected_password" TEXT NOT NULL, -- ProtectedPassword\n'
            '  "given_on" TEXT NOT NULL -- DateTime\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "backup_place" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the BackupPlace\n'
            '  "name" TEXT NOT NULL, -- str\n'
            '  "kind" TEXT NOT NULL, -- BackupPlaceKind\n'
            '  "lost" INTEGER NOT NULL\n'
            '    CHECK ("lost" IN (0, 1)), -- bool\n'
            '  "last_run_at" TEXT, -- Optional[DateTime]\n'
            '  "keeper" TEXT NOT NULL, -- PersonId\n'
            '  "organisation" TEXT NOT NULL -- OrganisationId\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "backup_run" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the BackupRun\n'
            '  "backup_place" TEXT NOT NULL, -- BackupPlaceId\n'
            '  "given_on" TEXT NOT NULL -- DateTime\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "brought_photo" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY -- the identifier of its Media row\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "card" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the Card\n'
            '  "label" TEXT NOT NULL, -- str\n'
            '  "grouping_interval" INTEGER, -- Optional[Duration]\n'
            '  "imported_at" TEXT, -- Optional[DateTime]\n'
            '  "period" TEXT NOT NULL, -- Interval[DateTime]\n'
            '  "times_confirmed" INTEGER NOT NULL\n'
            '    CHECK ("times_confirmed" IN (0, 1)), -- bool\n'
            '  "awaits_answer" INTEGER NOT NULL\n'
            '    CHECK ("awaits_answer" IN (0, 1)), -- bool\n'
            '  "backed_up" INTEGER NOT NULL\n'
            '    CHECK ("backed_up" IN (0, 1)), -- bool\n'
            '  "deployment" TEXT NOT NULL, -- DeploymentId\n'
            '  "taken_out_at" TEXT, -- Optional[VisitId]\n'
            '  "memory_card" TEXT, -- Optional[MemoryCardId]\n'
            '  "imported_by" TEXT -- Optional[PersonId]\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "card_failure" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the CardFailure\n'
            '  "kind" TEXT NOT NULL, -- CardProblem\n'
            '  "reason" TEXT NOT NULL, -- str\n'
            '  "card" TEXT NOT NULL -- A256: Card\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "card_medium" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of its Media row\n'
            '  "file_name" TEXT NOT NULL, -- str\n'
            '  "capture_method" TEXT NOT NULL, -- CaptureMethod\n'
            '  "camera_timestamp" TEXT NOT NULL, -- DateTime\n'
            '  "timestamp" TEXT NOT NULL, -- DateTime\n'
            '  "time_confirmed" INTEGER NOT NULL\n'
            '    CHECK ("time_confirmed" IN (0, 1)), -- bool\n'
            '  "time_unrecoverable" INTEGER NOT NULL\n'
            '    CHECK ("time_unrecoverable" IN (0, 1)), -- bool\n'
            '  "carries_gps" INTEGER NOT NULL\n'
            '    CHECK ("carries_gps" IN (0, 1)), -- bool\n'
            '  "shared_copy_fingerprint" TEXT, -- Optional[Fingerprint]\n'
            '  "marked_camera_setup" INTEGER NOT NULL\n'
            '    CHECK ("marked_camera_setup" IN (0, 1)), -- bool\n'
            '  "camera_serial_number" TEXT, -- Optional[str]\n'
            '  "duration" INTEGER, -- Optional[Duration]\n'
            '  "reference_distance_metres" REAL, -- Optional[float]\n'
            '  "is_night" INTEGER\n'
            '    CHECK ("is_night" IN (0, 1)), -- Optional[bool]\n'
            '  "analysis_use" TEXT NOT NULL, -- AnalysisUse\n'
            '  "deployment" TEXT NOT NULL, -- DeploymentId\n'
            '  "sequence" TEXT NOT NULL, -- A5: Sequence\n'
            '  "card" TEXT NOT NULL, -- A55: Card\n'
            "  -- PurePosixPath: the path of the copy in the local store\n"
            '  "store_path" TEXT COLLATE NOCASE NOT NULL,\n'
            "  -- Optional[DeploymentId]: the deployment it left at its latest move\n"
            '  "moved_from" TEXT,\n'
            '  "camera_make" TEXT, -- Optional[str]: the make its file names\n'
            '  "camera_model" TEXT -- Optional[str]: the model its file names\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "covered_medium" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- MediaId: the medium the store must hold\n'
            '  "card" TEXT NOT NULL, -- CardId: the card the CardUpload names\n'
            '  "upload" TEXT NOT NULL -- RecordId: the first CardUpload that covers it\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "discarded_import" (\n'
            "  -- CardId: the card that the cancel discarded\n"
            '  "card" TEXT NOT NULL PRIMARY KEY,\n'
            '  "discarded_at" TEXT NOT NULL, -- DateTime (D-371): the cancel\n'
            '  "removed_files" INTEGER NOT NULL -- int: the copies that it removed\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "file_state_change" (\n'
            "  -- RecordId: the CardMedium record of the change\n"
            '  "record" TEXT NOT NULL PRIMARY KEY,\n'
            '  "media" TEXT NOT NULL, -- MediaId: the medium\n'
            '  "file_state" TEXT NOT NULL, -- FileState: the state that the record gives\n'
            '  "file_state_reason" TEXT, -- Optional[str]: the reason that it gives\n'
            '  "file_state_since" TEXT, -- Optional[DateTime]: since when\n'
            "  -- DateTime (D-371): what places it among the others\n"
            '  "changed_at" TEXT NOT NULL,\n'
            '  "act" TEXT, -- Optional[NamedAct]: the act that names itself\n'
            "  -- bool: the record is the recording of an imported file\n"
            '  "is_import" INTEGER NOT NULL\n'
            '    CHECK ("is_import" IN (0, 1)),\n'
            '  "computer" TEXT NOT NULL, -- ComputerKeyId: the key that signed the record\n'
            '  "counts" INTEGER NOT NULL\n'
            '    CHECK ("counts" IN (0, 1)) -- bool: the record arrived and counts (D-370)\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "folder_mapping" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the FolderMapping\n'
            '  "folder_name" TEXT NOT NULL, -- str\n'
            '  "station" TEXT NOT NULL -- StationId\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "folder_name_pattern" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the FolderNamePattern\n'
            '  "organisation" TEXT NOT NULL, -- OrganisationId\n'
            '  "pattern" TEXT NOT NULL -- str\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "freeing_file" (\n'
            "  -- FreeingRunId: the freeing run that took the file in hand\n"
            '  "run" TEXT NOT NULL,\n'
            '  "media" TEXT NOT NULL, -- MediaId: the medium whose local file the run frees\n'
            '  "outcome" TEXT NOT NULL, -- FreedOutcome: waiting, removed or kept\n'
            '  "reason" TEXT, -- Optional[KeptReason]: why a kept file stays\n'
            '  PRIMARY KEY ("run", "media")\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "freeing_run" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- FreeingRunId: one run of free_space\n'
            '  "task" TEXT NOT NULL, -- TaskId: the task of the list that shows the run\n'
            "  -- bool: the run came to its end; a run that did not was cut short\n"
            '  "ended" INTEGER NOT NULL\n'
            '    CHECK ("ended" IN (0, 1)),\n'
            "  -- Optional[FreeSpaceInterruption]: why a run that ended did not finish\n"
            '  "interrupted_by" TEXT\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "gone_medium" (\n'
            '  "media" TEXT NOT NULL PRIMARY KEY, -- MediaId: the medium\n'
            '  "state_before_bin" TEXT NOT NULL, -- FileState: what a restore gives back\n'
            "  -- bool: its sequence is answered without it (D-302)\n"
            '  "left_out" INTEGER NOT NULL\n'
            '    CHECK ("left_out" IN (0, 1))\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "held_sequence" (\n'
            "  -- RecordId: the record that holds the sequence\n"
            '  "id" TEXT NOT NULL PRIMARY KEY,\n'
            '  "sequence" TEXT NOT NULL, -- SequenceId: the sequence held\n'
            '  "hold" TEXT NOT NULL, -- SequenceHold: an answer or a batch\n'
            '  "batch" TEXT -- Optional[BatchId]: the batch that holds it\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "lost_backup_place" (\n'
            '  "record" TEXT NOT NULL PRIMARY KEY, -- RecordId: the record of the loss\n'
            '  "backup_place" TEXT NOT NULL, -- BackupPlaceId: the place lost\n'
            "  -- int: deployments left without a verified copy\n"
            '  "deployments_left" INTEGER NOT NULL\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "media" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the Media\n'
            '  "kind" TEXT NOT NULL, -- MediaKind\n'
            '  "fingerprint" TEXT NOT NULL, -- Fingerprint\n'
            '  "size_bytes" INTEGER NOT NULL, -- int\n'
            '  "imported_at" TEXT NOT NULL, -- DateTime\n'
            '  "file_state" TEXT NOT NULL, -- FileState\n'
            '  "file_state_reason" TEXT, -- Optional[str]\n'
            '  "file_state_since" TEXT, -- Optional[DateTime]\n'
            '  "file_public" INTEGER NOT NULL\n'
            '    CHECK ("file_public" IN (0, 1)), -- bool\n'
            '  "imported_by" TEXT NOT NULL -- PersonId\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "media_shortfall" (\n'
            "  -- PersonId: the person whose computer refused the media\n"
            '  "person" TEXT NOT NULL,\n'
            '  "batch" TEXT NOT NULL, -- BatchId: the batch whose media did not fit\n'
            "  -- int: the sequences that wait for media\n"
            '  "sequences_waiting" INTEGER NOT NULL,\n'
            '  "room_needed" INTEGER NOT NULL, -- int: the bytes that those media need\n'
            "  -- int: the bytes free above the floor\n"
            '  "room_free_above_floor" INTEGER NOT NULL,\n'
            '  "assignment" TEXT NOT NULL, -- RecordId: the record that gave her the batch\n'
            '  "computer" TEXT NOT NULL, -- ComputerKeyId: the computer that reported\n'
            '  PRIMARY KEY ("person", "batch")\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "medium_in_repair" (\n'
            "  -- RecordId: the record that sent the medium to repair\n"
            '  "record" TEXT NOT NULL PRIMARY KEY,\n'
            '  "medium" TEXT NOT NULL, -- MediaId\n'
            "  -- str: its sequence's code, such as ST07_R2-0133\n"
            '  "sequence_code" TEXT NOT NULL\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "photo_transfer" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the PhotoTransfer\n'
            '  "task" TEXT NOT NULL, -- TaskId\n'
            '  "status" TEXT NOT NULL -- TaskStatus\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "removal_task" (\n'
            "  -- TaskKind: RecycleBinEmptying or FileErasure\n"
            '  "kind" TEXT NOT NULL PRIMARY KEY,\n'
            '  "task" TEXT NOT NULL -- TaskId: the task that still has files to remove\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "restore_failure" (\n'
            '  "task" TEXT NOT NULL, -- TaskId: the restore run that failed the file\n'
            '  "media" TEXT NOT NULL, -- MediaId: the medium whose file failed its check\n'
            '  PRIMARY KEY ("task", "media")\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "restore_run" (\n'
            "  -- TaskId: the task of the list that ran the restore\n"
            '  "task" TEXT NOT NULL PRIMARY KEY,\n'
            '  "backup_place" TEXT, -- Optional[BackupPlaceId]: the place named\n'
            '  "deployment" TEXT, -- Optional[DeploymentId]: the deployment named\n'
            "  -- bool: the password opened that part\n"
            '  "coordinators_part_opened" INTEGER NOT NULL\n'
            '    CHECK ("coordinators_part_opened" IN (0, 1))\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "restored_file" (\n'
            '  "task" TEXT NOT NULL, -- TaskId: the restore run that wrote the file\n'
            '  "media" TEXT NOT NULL, -- MediaId: the medium whose file returned\n'
            '  "folder" TEXT NOT NULL, -- FolderKind: the folder it returned to\n'
            '  PRIMARY KEY ("task", "media")\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "row_record" (\n'
            '  "record" TEXT NOT NULL PRIMARY KEY, -- RecordId\n'
            '  "record_type" TEXT, -- Optional[str]: empty until it arrives\n'
            '  "row" TEXT, -- Optional[str]: the row it gave; empty until then\n'
            "  -- bool: a discarded card names it, so it no longer counts\n"
            '  "discarded" INTEGER NOT NULL\n'
            '    CHECK ("discarded" IN (0, 1)),\n'
            "  -- bool: a recording; a grouping's record keeps no medium\n"
            '  "keeps_row" INTEGER NOT NULL\n'
            '    CHECK ("keeps_row" IN (0, 1)),\n'
            '  "sequence" TEXT, -- Optional[SequenceId]: where a grouping places it\n'
            "  -- Optional[DateTime] (D-371): the record's time; empty until it arrives\n"
            '  "recorded_at" TEXT,\n'
            '  "body" TEXT, -- Optional[str]: a waiting placement\'s body, as JSON\n'
            "  -- Optional[ComputerKeyId]: the key that signed it; empty until it arrives\n"
            '  "computer" TEXT\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "sequence" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the Sequence\n'
            '  "captured_at" TEXT NOT NULL, -- DateTime\n'
            '  "withdrawn" INTEGER NOT NULL\n'
            '    CHECK ("withdrawn" IN (0, 1)), -- bool\n'
            '  "incomplete" INTEGER NOT NULL\n'
            '    CHECK ("incomplete" IN (0, 1)), -- bool\n'
            '  "in_repair" INTEGER NOT NULL\n'
            '    CHECK ("in_repair" IN (0, 1)), -- bool\n'
            '  "complete" INTEGER NOT NULL\n'
            '    CHECK ("complete" IN (0, 1)), -- bool\n'
            '  "confidence" REAL, -- Optional[float]\n'
            '  "is_night" INTEGER NOT NULL\n'
            '    CHECK ("is_night" IN (0, 1)), -- bool\n'
            '  "disagrees_with_comparison_model" INTEGER NOT NULL\n'
            '    CHECK ("disagrees_with_comparison_model" IN (0, 1)) -- bool\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "setup_sequence" (\n'
            "  -- SequenceId: a sequence that an answer in force marks as a camera setup\n"
            '  "sequence" TEXT NOT NULL PRIMARY KEY\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "store_finding" (\n'
            "  -- the medium for a mark, or the folder and the name\n"
            '  "id" TEXT NOT NULL PRIMARY KEY,\n'
            '  "problem" TEXT NOT NULL, -- StoreProblem: what the check found\n'
            '  "folder" TEXT NOT NULL, -- FolderKind: the folder that holds or lacks it\n'
            '  "name" TEXT NOT NULL, -- str: the file\'s name in the cloud store\n'
            '  "medium" TEXT, -- Optional[MediaId]: the medium it concerns\n'
            '  "found_at" TEXT NOT NULL, -- DateTime (D-371): the first run that found it\n'
            "  -- DateTime (D-371): the latest run that found it\n"
            '  "last_found_at" TEXT NOT NULL,\n'
            '  "removed" INTEGER NOT NULL\n'
            '    CHECK ("removed" IN (0, 1)), -- bool: the check removed the file\n'
            "  -- bool: a download of this computer set the mark\n"
            '  "by_download" INTEGER NOT NULL\n'
            '    CHECK ("by_download" IN (0, 1)),\n'
            '  "kept_state" TEXT, -- Optional[FileState]: the state before a mark\n'
            '  "kept_reason" TEXT, -- Optional[str]: its reason before the mark\n'
            '  "kept_since" TEXT -- Optional[DateTime]: its time before the mark\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "store_removal" (\n'
            '  "media" TEXT NOT NULL PRIMARY KEY, -- MediaId: the erased medium\n'
            '  "removed_at" TEXT NOT NULL -- DateTime: when this computer knew its files gone\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "taken_batch" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- AssignmentId: the take\'s record\n'
            '  "batch" TEXT NOT NULL, -- BatchId: the batch taken\n'
            '  "holder" TEXT NOT NULL, -- PersonId: the person who took it\n'
            '  "computer" TEXT NOT NULL -- ComputerKeyId: the key that signed the take\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "transfer_restart" (\n'
            "  -- RecordId: the PhotoTransfer record of the restart\n"
            '  "record" TEXT NOT NULL PRIMARY KEY,\n'
            '  "task" TEXT NOT NULL, -- TaskId: the cancelled task that it starts again\n'
            '  "counts" INTEGER NOT NULL\n'
            '    CHECK ("counts" IN (0, 1)), -- bool: the record arrived and counts (D-370)\n'
            "  -- bool: a run went on with the task after this restart\n"
            '  "taken" INTEGER NOT NULL\n'
            '    CHECK ("taken" IN (0, 1))\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "verified_copy" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the VerifiedCopy\n'
            '  "verified_at" TEXT NOT NULL, -- DateTime\n'
            '  "counts_as_verified" INTEGER NOT NULL\n'
            '    CHECK ("counts_as_verified" IN (0, 1)), -- bool\n'
            '  "media" TEXT NOT NULL, -- A64: Media\n'
            '  "backup_place" TEXT NOT NULL -- A64: BackupPlace\n'
            ") STRICT"
        ),
        ('CREATE INDEX "backup_place_by_keeper"\n  ON "backup_place" ("keeper")'),
        ('CREATE INDEX "backup_place_by_last_run_at"\n  ON "backup_place" ("last_run_at")'),
        ('CREATE INDEX "card_by_deployment"\n  ON "card" ("deployment")'),
        ('CREATE INDEX "card_by_label"\n  ON "card" ("label")'),
        ('CREATE INDEX "card_failure_by_card"\n  ON "card_failure" ("card")'),
        ('CREATE INDEX "card_medium_by_card"\n  ON "card_medium" ("card")'),
        ('CREATE INDEX "card_medium_by_deployment"\n  ON "card_medium" ("deployment")'),
        ('CREATE INDEX "card_medium_by_sequence"\n  ON "card_medium" ("sequence")'),
        ('CREATE INDEX "card_medium_by_store_path"\n  ON "card_medium" ("store_path")'),
        ('CREATE INDEX "file_state_change_by_media"\n  ON "file_state_change" ("media")'),
        (
            'CREATE INDEX "media_by_id_file_state"\n'
            '  ON "media" ("id", "file_state")\n'
            "  WHERE \"file_state\" IN ('erased', 'in the recycle bin', 'retained')"
        ),
        ('CREATE INDEX "row_record_by_row"\n  ON "row_record" ("row")'),
        ('CREATE INDEX "verified_copy_by_backup_place"\n  ON "verified_copy" ("backup_place")'),
        ('CREATE INDEX "verified_copy_by_media"\n  ON "verified_copy" ("media")'),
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


class BackupPasswordRow(peewee.Model):
    """One row of the table backup_password, which keeps one BackupPassword."""

    id = peewee.TextField(primary_key=True)
    organisation = peewee.TextField()
    protected_password = peewee.TextField()
    given_on = peewee.TextField()

    class Meta:
        """The table that the model maps."""

        table_name = "backup_password"


class BackupPlaceRow(peewee.Model):
    """One row of the table backup_place, which keeps one BackupPlace."""

    id = peewee.TextField(primary_key=True)
    name = peewee.TextField()
    kind = peewee.TextField()
    lost = peewee.BooleanField()
    last_run_at = peewee.TextField(null=True)
    keeper = peewee.TextField()
    organisation = peewee.TextField()

    class Meta:
        """The table that the model maps."""

        table_name = "backup_place"


class BackupRunRow(peewee.Model):
    """One row of the table backup_run, which keeps one BackupRun."""

    id = peewee.TextField(primary_key=True)
    backup_place = peewee.TextField()
    given_on = peewee.TextField()

    class Meta:
        """The table that the model maps."""

        table_name = "backup_run"


class BroughtPhotoRow(peewee.Model):
    """One row of the table brought_photo, which keeps one BroughtPhoto."""

    id = peewee.TextField(primary_key=True)

    class Meta:
        """The table that the model maps."""

        table_name = "brought_photo"


class CardRow(peewee.Model):
    """One row of the table card, which keeps one Card."""

    id = peewee.TextField(primary_key=True)
    label = peewee.TextField()
    grouping_interval = peewee.IntegerField(null=True)
    imported_at = peewee.TextField(null=True)
    period = peewee.TextField()
    times_confirmed = peewee.BooleanField()
    awaits_answer = peewee.BooleanField()
    backed_up = peewee.BooleanField()
    deployment = peewee.TextField()
    taken_out_at = peewee.TextField(null=True)
    memory_card = peewee.TextField(null=True)
    imported_by = peewee.TextField(null=True)

    class Meta:
        """The table that the model maps."""

        table_name = "card"


class CardFailureRow(peewee.Model):
    """One row of the table card_failure, which keeps one CardFailure."""

    id = peewee.TextField(primary_key=True)
    kind = peewee.TextField()
    reason = peewee.TextField()
    card = peewee.TextField()

    class Meta:
        """The table that the model maps."""

        table_name = "card_failure"


class CardMediumRow(peewee.Model):
    """One row of the table card_medium, which keeps one CardMedium."""

    id = peewee.TextField(primary_key=True)
    file_name = peewee.TextField()
    capture_method = peewee.TextField()
    camera_timestamp = peewee.TextField()
    timestamp = peewee.TextField()
    time_confirmed = peewee.BooleanField()
    time_unrecoverable = peewee.BooleanField()
    carries_gps = peewee.BooleanField()
    shared_copy_fingerprint = peewee.TextField(null=True)
    marked_camera_setup = peewee.BooleanField()
    camera_serial_number = peewee.TextField(null=True)
    duration = peewee.IntegerField(null=True)
    reference_distance_metres = peewee.FloatField(null=True)
    is_night = peewee.BooleanField(null=True)
    analysis_use = peewee.TextField()
    deployment = peewee.TextField()
    sequence = peewee.TextField()
    card = peewee.TextField()
    store_path = peewee.TextField()
    moved_from = peewee.TextField(null=True)
    camera_make = peewee.TextField(null=True)
    camera_model = peewee.TextField(null=True)

    class Meta:
        """The table that the model maps."""

        table_name = "card_medium"


class CoveredMediumRow(peewee.Model):
    """One row of the table covered_medium, which keeps one covered medium (UC-10 E20.1)."""

    id = peewee.TextField(primary_key=True)
    card = peewee.TextField()
    upload = peewee.TextField()

    class Meta:
        """The table that the model maps."""

        table_name = "covered_medium"


class DiscardedImportRow(peewee.Model):
    """One row of the table discarded_import, which keeps one cancelled card (UC-14 V10.2)."""

    card = peewee.TextField(primary_key=True)
    discarded_at = peewee.TextField()
    removed_files = peewee.IntegerField()

    class Meta:
        """The table that the model maps."""

        table_name = "discarded_import"


class FileStateChangeRow(peewee.Model):
    """One row of the table file_state_change, which keeps one change of a file (UC-10 V7)."""

    record = peewee.TextField(primary_key=True)
    media = peewee.TextField()
    file_state = peewee.TextField()
    file_state_reason = peewee.TextField(null=True)
    file_state_since = peewee.TextField(null=True)
    changed_at = peewee.TextField()
    act = peewee.TextField(null=True)
    is_import = peewee.BooleanField()
    computer = peewee.TextField()
    counts = peewee.BooleanField()

    class Meta:
        """The table that the model maps."""

        table_name = "file_state_change"


class FolderMappingRow(peewee.Model):
    """One row of the table folder_mapping, which keeps one FolderMapping."""

    id = peewee.TextField(primary_key=True)
    folder_name = peewee.TextField()
    station = peewee.TextField()

    class Meta:
        """The table that the model maps."""

        table_name = "folder_mapping"


class FolderNamePatternRow(peewee.Model):
    """One row of the table folder_name_pattern, which keeps one FolderNamePattern."""

    id = peewee.TextField(primary_key=True)
    organisation = peewee.TextField()
    pattern = peewee.TextField()

    class Meta:
        """The table that the model maps."""

        table_name = "folder_name_pattern"


class FreeingFileRow(peewee.Model):
    """One row of the table freeing_file, which keeps one file of a freeing (UC-41)."""

    run = peewee.TextField()
    media = peewee.TextField()
    outcome = peewee.TextField()
    reason = peewee.TextField(null=True)

    class Meta:
        """The table that the model maps."""

        table_name = "freeing_file"
        primary_key = peewee.CompositeKey("run", "media")


class FreeingRunRow(peewee.Model):
    """One row of the table freeing_run, which keeps one freeing run (UC-41 main.3)."""

    id = peewee.TextField(primary_key=True)
    task = peewee.TextField()
    ended = peewee.BooleanField()
    interrupted_by = peewee.TextField(null=True)

    class Meta:
        """The table that the model maps."""

        table_name = "freeing_run"


class GoneMediumRow(peewee.Model):
    """One row of the table gone_medium, which keeps one file out of use (UC-10 V7)."""

    media = peewee.TextField(primary_key=True)
    state_before_bin = peewee.TextField()
    left_out = peewee.BooleanField()

    class Meta:
        """The table that the model maps."""

        table_name = "gone_medium"


class HeldSequenceRow(peewee.Model):
    """One row of the table held_sequence, which keeps one hold on a sequence (D-681)."""

    id = peewee.TextField(primary_key=True)
    sequence = peewee.TextField()
    hold = peewee.TextField()
    batch = peewee.TextField(null=True)

    class Meta:
        """The table that the model maps."""

        table_name = "held_sequence"


class LostBackupPlaceRow(peewee.Model):
    """One row of the table lost_backup_place, which keeps one place recorded lost (UC-15 V6.2)."""

    record = peewee.TextField(primary_key=True)
    backup_place = peewee.TextField()
    deployments_left = peewee.IntegerField()

    class Meta:
        """The table that the model maps."""

        table_name = "lost_backup_place"


class MediaRow(peewee.Model):
    """One row of the table media, which keeps one Media."""

    id = peewee.TextField(primary_key=True)
    kind = peewee.TextField()
    fingerprint = peewee.TextField()
    size_bytes = peewee.IntegerField()
    imported_at = peewee.TextField()
    file_state = peewee.TextField()
    file_state_reason = peewee.TextField(null=True)
    file_state_since = peewee.TextField(null=True)
    file_public = peewee.BooleanField()
    imported_by = peewee.TextField()

    class Meta:
        """The table that the model maps."""

        table_name = "media"


class MediaShortfallRow(peewee.Model):
    """One row of the table media_shortfall, which keeps one shortfall report (UC-07 E8.1)."""

    person = peewee.TextField()
    batch = peewee.TextField()
    sequences_waiting = peewee.IntegerField()
    room_needed = peewee.IntegerField()
    room_free_above_floor = peewee.IntegerField()
    assignment = peewee.TextField()
    computer = peewee.TextField()

    class Meta:
        """The table that the model maps."""

        table_name = "media_shortfall"
        primary_key = peewee.CompositeKey("person", "batch")


class MediumInRepairRow(peewee.Model):
    """One row of the table medium_in_repair, which keeps one medium sent to repair (UC-02 E1.2)."""

    record = peewee.TextField(primary_key=True)
    medium = peewee.TextField()
    sequence_code = peewee.TextField()

    class Meta:
        """The table that the model maps."""

        table_name = "medium_in_repair"


class PhotoTransferRow(peewee.Model):
    """One row of the table photo_transfer, which keeps one PhotoTransfer."""

    id = peewee.TextField(primary_key=True)
    task = peewee.TextField()
    status = peewee.TextField()

    class Meta:
        """The table that the model maps."""

        table_name = "photo_transfer"


class RemovalTaskRow(peewee.Model):
    """One row of the table removal_task, which keeps one task of a removal (UC-50 V1.1)."""

    kind = peewee.TextField(primary_key=True)
    task = peewee.TextField()

    class Meta:
        """The table that the model maps."""

        table_name = "removal_task"


class RestoreFailureRow(peewee.Model):
    """One row of the table restore_failure, which keeps one file that a run failed (UC-15 V5.4)."""

    task = peewee.TextField()
    media = peewee.TextField()

    class Meta:
        """The table that the model maps."""

        table_name = "restore_failure"
        primary_key = peewee.CompositeKey("task", "media")


class RestoreRunRow(peewee.Model):
    """One row of the table restore_run, which keeps one restore run (UC-14 V5.2, UC-15 V5.4)."""

    task = peewee.TextField(primary_key=True)
    backup_place = peewee.TextField(null=True)
    deployment = peewee.TextField(null=True)
    coordinators_part_opened = peewee.BooleanField()

    class Meta:
        """The table that the model maps."""

        table_name = "restore_run"


class RestoredFileRow(peewee.Model):
    """One row of the table restored_file, which keeps one file that a run restored (UC-14 V5.2)."""

    task = peewee.TextField()
    media = peewee.TextField()
    folder = peewee.TextField()

    class Meta:
        """The table that the model maps."""

        table_name = "restored_file"
        primary_key = peewee.CompositeKey("task", "media")


class RowRecordRow(peewee.Model):
    """One row of the table row_record, which keeps one record behind a row (UC-14 E16.1)."""

    record = peewee.TextField(primary_key=True)
    record_type = peewee.TextField(null=True)
    row = peewee.TextField(null=True)
    discarded = peewee.BooleanField()
    keeps_row = peewee.BooleanField()
    sequence = peewee.TextField(null=True)
    recorded_at = peewee.TextField(null=True)
    body = peewee.TextField(null=True)
    computer = peewee.TextField(null=True)

    class Meta:
        """The table that the model maps."""

        table_name = "row_record"


class SequenceRow(peewee.Model):
    """One row of the table sequence, which keeps one Sequence."""

    id = peewee.TextField(primary_key=True)
    captured_at = peewee.TextField()
    withdrawn = peewee.BooleanField()
    incomplete = peewee.BooleanField()
    in_repair = peewee.BooleanField()
    complete = peewee.BooleanField()
    confidence = peewee.FloatField(null=True)
    is_night = peewee.BooleanField()
    disagrees_with_comparison_model = peewee.BooleanField()

    class Meta:
        """The table that the model maps."""

        table_name = "sequence"


class SetupSequenceRow(peewee.Model):
    """One row of the table setup_sequence, which keeps one sequence of a camera setup (D-421)."""

    sequence = peewee.TextField(primary_key=True)

    class Meta:
        """The table that the model maps."""

        table_name = "setup_sequence"


class StoreFindingRow(peewee.Model):
    """One row of the table store_finding, which keeps one finding in the store (UC-10 E20, E24)."""

    id = peewee.TextField(primary_key=True)
    problem = peewee.TextField()
    folder = peewee.TextField()
    name = peewee.TextField()
    medium = peewee.TextField(null=True)
    found_at = peewee.TextField()
    last_found_at = peewee.TextField()
    removed = peewee.BooleanField()
    by_download = peewee.BooleanField()
    kept_state = peewee.TextField(null=True)
    kept_reason = peewee.TextField(null=True)
    kept_since = peewee.TextField(null=True)

    class Meta:
        """The table that the model maps."""

        table_name = "store_finding"


class StoreRemovalRow(peewee.Model):
    """One row of the table store_removal, which keeps one file gone from the store (UC-10 V7.2)."""

    media = peewee.TextField(primary_key=True)
    removed_at = peewee.TextField()

    class Meta:
        """The table that the model maps."""

        table_name = "store_removal"


class TakenBatchRow(peewee.Model):
    """One row of the table taken_batch, which keeps one take (UC-01 main.4)."""

    id = peewee.TextField(primary_key=True)
    batch = peewee.TextField()
    holder = peewee.TextField()
    computer = peewee.TextField()

    class Meta:
        """The table that the model maps."""

        table_name = "taken_batch"


class TransferRestartRow(peewee.Model):
    """One row of the table transfer_restart, which keeps one restart of a transfer (UC-50 V5)."""

    record = peewee.TextField(primary_key=True)
    task = peewee.TextField()
    counts = peewee.BooleanField()
    taken = peewee.BooleanField()

    class Meta:
        """The table that the model maps."""

        table_name = "transfer_restart"


class VerifiedCopyRow(peewee.Model):
    """One row of the table verified_copy, which keeps one VerifiedCopy."""

    id = peewee.TextField(primary_key=True)
    verified_at = peewee.TextField()
    counts_as_verified = peewee.BooleanField()
    media = peewee.TextField()
    backup_place = peewee.TextField()

    class Meta:
        """The table that the model maps."""

        table_name = "verified_copy"


ROWS: Final[tuple[type[peewee.Model], ...]] = (
    BackupPasswordRow,
    BackupPlaceRow,
    BackupRunRow,
    BroughtPhotoRow,
    CardRow,
    CardFailureRow,
    CardMediumRow,
    CoveredMediumRow,
    DiscardedImportRow,
    FileStateChangeRow,
    FolderMappingRow,
    FolderNamePatternRow,
    FreeingFileRow,
    FreeingRunRow,
    GoneMediumRow,
    HeldSequenceRow,
    LostBackupPlaceRow,
    MediaRow,
    MediaShortfallRow,
    MediumInRepairRow,
    PhotoTransferRow,
    RemovalTaskRow,
    RestoreFailureRow,
    RestoreRunRow,
    RestoredFileRow,
    RowRecordRow,
    SequenceRow,
    SetupSequenceRow,
    StoreFindingRow,
    StoreRemovalRow,
    TakenBatchRow,
    TransferRestartRow,
    VerifiedCopyRow,
)


def open_own_file(folder: Path) -> OwnRows:
    """Open the module's own file for writing, in WAL mode, with its tables current.

    The tables come first, through a plain connection, so Peewee opens a file whose tables
    already carry their version.

    Args:
        folder: PACHA's data folder, which holds one file per module.

    Returns:
        The file, which a with block closes. Its outcome tells the module's subscriber whether
        to replay the record files (S2 of D-1061).
    """
    path = own_file_path(folder, TABLES.module)
    with OwnFile.prepare(open_file(path), TABLES) as prepared:
        outcome = prepared.outcome
    database = LockedDatabase(str(path), pragmas=dict(OWN_FILE_PRAGMAS))
    database.connect()
    return OwnRows(database, ROWS, outcome)
