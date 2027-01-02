"""The columns and tables that Media's code keeps beyond its class diagrams.

Entries follow the sorted order of their tables' names, and a second addition of one table
follows the first, since its columns follow the first's.
"""

from typing import Final

from tools.module_tables.additions.shared import Addition, PartialIndex, flag, optional, required

ADDITIONS: Final[tuple[Addition, ...]] = (
    Addition(
        "card_medium",
        "D-584 and TC-11: the store finds a medium's copy again by its path in the card's "
        "folder, which the file name alone cannot give, since two folders of a card may "
        "hold the same name",
        (
            # Windows, macOS and OneDrive take IMG_0042.JPG and img_0042.jpg for one file, so
            # two media never hold paths that differ in the case of their letters alone (MR9).
            required(
                "store_path",
                "TEXT COLLATE NOCASE",
                "PurePosixPath: the path of the copy in the local store",
            ),
            # A card that moves whole keeps no trace of the deployment it left, so each
            # moved medium keeps it for the move's result (UC-14 V3.2, MQ8).
            optional(
                "moved_from",
                "TEXT",
                "Optional[DeploymentId]: the deployment it left at its latest move",
            ),
        ),
        # The removal of erased files asks before each one which media in use have its path. The
        # index gives the answer in about 1 ms over 390,000 media, where a read of the whole table
        # would hold the core's thread for seconds (D-1059; SC25 in docs/design/media.md).
        indexes=(("store_path",),),
    ),
    # The class diagram gives a medium only the camera's serial number, while the Field
    # register proposes a camera's make and model from its last card's photos and warns
    # when they differ, so each medium keeps both names as its file writes them.
    Addition(
        "card_medium",
        "the planner's ruling of 21 November 2026 under D-1114: a medium keeps the make "
        "and the model that its file names (UC-12 V6.1, E7; D-623)",
        (
            optional("camera_make", "TEXT", "Optional[str]: the make its file names"),
            optional("camera_model", "TEXT", "Optional[str]: the model its file names"),
        ),
    ),
    # A CardUpload record says that the media its computer imported of a card lie in the
    # store (UC-10 V3.2), and the check looks for a medium only once such a record covers
    # it (UC-10 E20.1). Each computer derives the rows from the records, in arrival order,
    # so every computer covers the same media (SC14 in docs/design/media.md).
    Addition(
        "covered_medium",
        "covered medium (UC-10 E20.1)",
        (
            required("id", "TEXT", "MediaId: the medium the store must hold"),
            required("card", "TEXT", "CardId: the card the CardUpload names"),
            required("upload", "TEXT", "RecordId: the first CardUpload that covers it"),
        ),
        key=("id",),
    ),
    # Nothing of a cancelled card may reach the cloud store (D-574), so no record can
    # carry the cancel. This computer alone notes the card discarded whole and its removed
    # copies, which the archive's result shows (UC-14 V10.2; MQ12).
    Addition(
        "discarded_import",
        "cancelled card (UC-14 V10.2)",
        (
            required("card", "TEXT", "CardId: the card that the cancel discarded"),
            required("discarded_at", "TEXT", "DateTime (D-371): the cancel"),
            required("removed_files", "INTEGER", "int: the copies that it removed"),
        ),
        key=("card",),
    ),
    # A medium's records reach the computers in any order, and many of them only copy an older
    # state, so the state of its file follows from every change by its time. Each record that
    # changes a state, or that names its act, therefore keeps a row; an import that kept a
    # whole file needs none (GF9 in docs/design/media.md).
    Addition(
        "file_state_change",
        "change of a file (UC-10 V7)",
        (
            required("record", "TEXT", "RecordId: the CardMedium record of the change"),
            required("media", "TEXT", "MediaId: the medium"),
            required("file_state", "TEXT", "FileState: the state that the record gives"),
            optional("file_state_reason", "TEXT", "Optional[str]: the reason that it gives"),
            optional("file_state_since", "TEXT", "Optional[DateTime]: since when"),
            required("changed_at", "TEXT", "DateTime (D-371): what places it among the others"),
            optional("act", "TEXT", "Optional[NamedAct]: the act that names itself"),
            flag("is_import", "bool: the record is the recording of an imported file"),
            required("computer", "TEXT", "ComputerKeyId: the key that signed the record"),
            flag("counts", "bool: the record arrived and counts (D-370)"),
        ),
        key=("record",),
        indexes=(("media",),),
    ),
    # The progress of a freeing is a record kept in the core (UC-41 E6.1, CE-2; D-577), and
    # only Media knows which files it removed, so this computer notes each run and the
    # outcome of each file in its own file. The latest run is the last row written. A run that
    # never ends means the computer went off, and a run that ended on a dropped connection
    # keeps the files it did not reach (QF1 to QF3 in docs/design/media.md).
    Addition(
        "freeing_file",
        "file of a freeing (UC-41)",
        (
            required("run", "TEXT", "FreeingRunId: the freeing run that took the file in hand"),
            required("media", "TEXT", "MediaId: the medium whose local file the run frees"),
            required("outcome", "TEXT", "FreedOutcome: waiting, removed or kept"),
            optional("reason", "TEXT", "Optional[KeptReason]: why a kept file stays"),
        ),
        key=("run", "media"),
    ),
    Addition(
        "freeing_run",
        "freeing run (UC-41 main.3)",
        (
            required("id", "TEXT", "FreeingRunId: one run of free_space"),
            required("task", "TEXT", "TaskId: the task of the list that shows the run"),
            flag("ended", "bool: the run came to its end; a run that did not was cut short"),
            optional(
                "interrupted_by",
                "TEXT",
                "Optional[FreeSpaceInterruption]: why a run that ended did not finish",
            ),
        ),
    ),
    # A restore gives back the state that the file had before «Papelera», and a sequence whose
    # coordinator had it answered without the file is incomplete. Both follow from the changes
    # above, and the reads of a whole sequence need them in one place (GF3 and GF7 in
    # docs/design/media.md).
    Addition(
        "gone_medium",
        "file out of use (UC-10 V7)",
        (
            required("media", "TEXT", "MediaId: the medium"),
            required("state_before_bin", "TEXT", "FileState: what a restore gives back"),
            flag("left_out", "bool: its sequence is answered without it (D-302)"),
        ),
        key=("media",),
    ),
    Addition(
        "held_sequence",
        "hold on a sequence (D-681)",
        (
            required("id", "TEXT", "RecordId: the record that holds the sequence"),
            required("sequence", "TEXT", "SequenceId: the sequence held"),
            required("hold", "TEXT", "SequenceHold: an answer or a batch"),
            optional("batch", "TEXT", "Optional[BatchId]: the batch that holds it"),
        ),
    ),
    # The Desktop shell reads what a loss left without a copy when it handles the record of the
    # loss, which on a computer that catches up comes after Media handled every later record. A
    # backup made since then would hide the deployments, so Media notes them when it handles the
    # loss (docs/design/desktop-shell.md, «Who each notice goes to»).
    Addition(
        "lost_backup_place",
        "place recorded lost (UC-15 V6.2)",
        (
            required("record", "TEXT", "RecordId: the record of the loss"),
            required("backup_place", "TEXT", "BackupPlaceId: the place lost"),
            required(
                "deployments_left", "INTEGER", "int: deployments left without a verified copy"
            ),
        ),
        key=("record",),
    ),
    # Each export and each retry reads on the core's thread the few media whose file a person
    # took out of use, among hundreds of thousands (QA-6, D-956, D-1059).
    Addition(
        "media",
        "D-956 and D-968: a file in the recycle bin, erased or retained leaves no package, so a "
        "retry of a stopped export compares those media",
        (),
        partial_indexes=(
            PartialIndex(
                ("id", "file_state"),
                "\"file_state\" IN ('erased', 'in the recycle bin', 'retained')",
            ),
        ),
    ),
    # A computer that refuses the media of an assignment tells the coordinators with the
    # person, the batch and the figures (UC-07 E8.1). The design names no record for the
    # report, so the arbiter ruled the record MediaShortfall, whose handler writes the row
    # (D-1114). The row keeps the assignment, so a batch taken again reports again, and the
    # computer, which alone may end its report.
    Addition(
        "media_shortfall",
        "shortfall report (UC-07 E8.1)",
        (
            required("person", "TEXT", "PersonId: the person whose computer refused the media"),
            required("batch", "TEXT", "BatchId: the batch whose media did not fit"),
            required("sequences_waiting", "INTEGER", "int: the sequences that wait for media"),
            required("room_needed", "INTEGER", "int: the bytes that those media need"),
            required("room_free_above_floor", "INTEGER", "int: the bytes free above the floor"),
            required("assignment", "TEXT", "RecordId: the record that gave her the batch"),
            required("computer", "TEXT", "ComputerKeyId: the computer that reported"),
        ),
        key=("person", "batch"),
    ),
    # The code of a sequence counts the sequences of its card, so a card's media that arrive
    # later may change it. Media therefore notes the code that a medium's sequence had when the
    # medium went to repair, which the coordinators' notice names.
    Addition(
        "medium_in_repair",
        "medium sent to repair (UC-02 E1.2)",
        (
            required("record", "TEXT", "RecordId: the record that sent the medium to repair"),
            required("medium", "TEXT", "MediaId"),
            required("sequence_code", "TEXT", "str: its sequence's code, such as ST07_R2-0133"),
        ),
        key=("record",),
    ),
    # The removal of erased files goes on under one task until every file left the store, so a
    # file that the store refuses gives one failed task, however many exchanges try it again
    # (UC-50 E1; GF15 in docs/design/media.md). An emptied bin and «Borrar el archivo» are two
    # kinds of task.
    Addition(
        "removal_task",
        "task of a removal (UC-50 V1.1)",
        (
            required("kind", "TEXT", "TaskKind: RecycleBinEmptying or FileErasure"),
            required("task", "TEXT", "TaskId: the task that still has files to remove"),
        ),
        key=("kind",),
    ),
    # The design reads what a restore returned from the backup place, and no port keeps
    # it, while a medium's rows cannot tell a file that a run wrote from one that never
    # left, nor a healthy file whose restore failed its check from one that never ran.
    # This computer alone notes each run's request, the files it restored and verified,
    # and the files that failed their check, so the result shows what the run did and a
    # request that no run served shows nothing (UC-14 V5.2, UC-15 V5.4, E6.3; RQ4 and
    # RQ6 in docs/design/media.md).
    Addition(
        "restore_failure",
        "file that a run failed (UC-15 V5.4)",
        (
            required("task", "TEXT", "TaskId: the restore run that failed the file"),
            required("media", "TEXT", "MediaId: the medium whose file failed its check"),
        ),
        key=("task", "media"),
    ),
    Addition(
        "restore_run",
        "restore run (UC-14 V5.2, UC-15 V5.4)",
        (
            required("task", "TEXT", "TaskId: the task of the list that ran the restore"),
            optional("backup_place", "TEXT", "Optional[BackupPlaceId]: the place named"),
            optional("deployment", "TEXT", "Optional[DeploymentId]: the deployment named"),
            flag("coordinators_part_opened", "bool: the password opened that part"),
        ),
        key=("task",),
    ),
    Addition(
        "restored_file",
        "file that a run restored (UC-14 V5.2)",
        (
            required("task", "TEXT", "TaskId: the restore run that wrote the file"),
            required("media", "TEXT", "MediaId: the medium whose file returned"),
            required("folder", "TEXT", "FolderKind: the folder it returned to"),
        ),
        key=("task", "media"),
    ),
    # Two computers that import one card at once may both record a file, and a cancel
    # withdraws only its own records, so each row keeps the records that gave it: a
    # discarded card drops a row only when no other record keeps it (UC-14 E16.1). The
    # grouping's record of a medium only places it, so it keeps no row (UC-14 V15.2).
    Addition(
        "row_record",
        "record behind a row (UC-14 E16.1)",
        (
            required("record", "TEXT", "RecordId"),
            optional("record_type", "TEXT", "Optional[str]: empty until it arrives"),
            optional("row", "TEXT", "Optional[str]: the row it gave; empty until then"),
            flag("discarded", "bool: a discarded card names it, so it no longer counts"),
            flag("keeps_row", "bool: a recording; a grouping's record keeps no medium"),
            optional("sequence", "TEXT", "Optional[SequenceId]: where a grouping places it"),
            # A backup run's record dates the run, which its row cannot, so the reads
            # tell the place's latest run from the one before it (MB18).
            optional(
                "recorded_at",
                "TEXT",
                "Optional[DateTime] (D-371): the record's time; empty until it arrives",
            ),
            # A placement that arrives before every recording of its medium has no row
            # to write, so it keeps its body until a recording gives the row (MC10).
            optional("body", "TEXT", "Optional[str]: a waiting placement's body, as JSON"),
            # The local store also holds the cards imported here, so the key that signed
            # a medium's recording tells an imported file from one that an assignment
            # brought and removes at its end (UC-01 main.4).
            optional(
                "computer",
                "TEXT",
                "Optional[ComputerKeyId]: the key that signed it; empty until it arrives",
            ),
        ),
        key=("record",),
        indexes=(("row",),),
    ),
    # Annotation alone knows which answers count, so Media keeps the sequences that its view names
    # and offers their photos as control photos (UC-02 V8.2, UC-14 E4.1).
    Addition(
        "setup_sequence",
        "sequence of a camera setup (D-421)",
        (
            required(
                "sequence",
                "TEXT",
                "SequenceId: a sequence that an answer in force marks as a camera setup",
            ),
        ),
        key=("sequence",),
    ),
    # The check of the cloud store marks a medium unverified on the computer that finds it
    # altered or missing, and no record carries the mark (UC-10 E20.2). This computer
    # alone keeps the finding, so a rebuild from the record files leaves it, and the next
    # check ends it once the file matches again. The kept state is the one that the
    # records gave the medium before the mark, and each record of the medium that leaves
    # the mark updates it. Every run that finds the problem, a check or a download, sets
    # last_found_at to its own time, while found_at stays as the first run set it. A
    # record that gives the state a time later than last_found_at ends the mark, and a
    # replay of older records leaves it (SC4 in docs/design/media.md). A download that
    # fits lifts only a mark that a download set, and a download that finds a problem
    # under the check's mark sets only last_found_at (SC9).
    Addition(
        "store_finding",
        "finding in the store (UC-10 E20, E24)",
        (
            required("id", "TEXT", "the medium for a mark, or the folder and the name"),
            required("problem", "TEXT", "StoreProblem: what the check found"),
            required("folder", "TEXT", "FolderKind: the folder that holds or lacks it"),
            required("name", "TEXT", "str: the file's name in the cloud store"),
            optional("medium", "TEXT", "Optional[MediaId]: the medium it concerns"),
            required("found_at", "TEXT", "DateTime (D-371): the first run that found it"),
            required("last_found_at", "TEXT", "DateTime (D-371): the latest run that found it"),
            flag("removed", "bool: the check removed the file"),
            flag("by_download", "bool: a download of this computer set the mark"),
            optional("kept_state", "TEXT", "Optional[FileState]: the state before a mark"),
            optional("kept_reason", "TEXT", "Optional[str]: its reason before the mark"),
            optional("kept_since", "TEXT", "Optional[DateTime]: its time before the mark"),
        ),
        key=("id",),
    ),
    # No record tells that a file left the cloud store. The computer that signed an erasure
    # keeps the removal here, so a removal that a silent store stopped starts again and one
    # that ended never runs twice (D-896; GF5 in docs/design/media.md). Another coordinator's
    # computer notes when its check first found the file gone, since only a file that left can
    # come back (UC-10 E20.1).
    Addition(
        "store_removal",
        "file gone from the store (UC-10 V7.2)",
        (
            required("media", "TEXT", "MediaId: the erased medium"),
            required("removed_at", "TEXT", "DateTime: when this computer knew its files gone"),
        ),
        key=("media",),
    ),
    # Annotation decides whether a take counts and when its assignment ends, but its file
    # keeps no computer, so Media notes the computer that signed each take and brings the
    # media only to the holder's own computer (UC-01 main.4).
    Addition(
        "taken_batch",
        "take (UC-01 main.4)",
        (
            required("id", "TEXT", "AssignmentId: the take's record"),
            required("batch", "TEXT", "BatchId: the batch taken"),
            required("holder", "TEXT", "PersonId: the person who took it"),
            required("computer", "TEXT", "ComputerKeyId: the key that signed the take"),
        ),
        key=("id",),
    ),
    # A person starts a cancelled download again with a record, and she may do so twice
    # before a run goes on with it. This computer therefore notes each restart by its
    # record, and whether a run took it, so neither a record that arrives later nor a
    # replay undoes her second cancel (UC-50 V1.2, V5; C52 of D-1079; MA21 in
    # docs/design/media.md).
    Addition(
        "transfer_restart",
        "restart of a transfer (UC-50 V5)",
        (
            required("record", "TEXT", "RecordId: the PhotoTransfer record of the restart"),
            required("task", "TEXT", "TaskId: the cancelled task that it starts again"),
            flag("counts", "bool: the record arrived and counts (D-370)"),
            flag("taken", "bool: a run went on with the task after this restart"),
        ),
        key=("record",),
    ),
)
