"""The columns and tables that Models and datasets' code keeps beyond its class diagrams.

Entries follow the sorted order of their tables' names, and a second addition of one table
follows the first, since its columns follow the first's.
"""

from typing import Final

from tools.module_tables.additions.shared import RECORD_ORDER, Addition, flag, optional, required

_COUNTED: Final = "bool: its record arrived and counts"

# The run after an import reads Media's records and never Media's file (D-1056, D-1057), so the
# models' file keeps the medium's card, sequence and path from them (D-833). The owed sequences
# are rows of this computer's own acts, which their run marks taken; no replay clears them, so a
# restart starts no second run for them. The core looks for owed work after every call of the
# window, so the mark «taken» of each table of owed work has an index, and a look that finds
# nothing owed reads no row (D-1114). A withdrawn sequence keeps one row per record that withdrew
# it, so a refused record drops only its own row and a replay rebuilds the rest.
#
# Models and datasets keeps each record of a model, each removal and each deletion of weights as
# a row of its own. A refused record then removes only its own row, and the model's row follows
# from the records that remain, whatever order they came in (D-370, D-853, D-371).
#
# A version holds its answers' identifiers only, so a blanking keeps one row per record and the
# version's count is read from them. A move keeps the medium's deployment and each deployment's
# station, and the marks of the versions follow from those rows. A regrouping's removed sequences
# are kept whichever computer made it, since the computer that holds a run may not be the one that
# regrouped (D-833). A replay rebuilds those rows from their records.
#
# A dataset version is one record that holds its whole draw, and its handler writes the rows of
# the version's parts from it (D-265, D-580). The class diagrams give each association class
# its own columns, so the link to its version and to its other end is the planner's ruling.
ADDITIONS: Final[tuple[Addition, ...]] = (
    # The class diagram draws the link of a category to its acceptance and names no field for its
    # value, yet Annotation asks which categories a current model automated (D-839).
    Addition(
        "accepted_category",
        "A135 and C65: the acceptance that keeps the category, and the value that it is",
        (
            required("acceptance", "TEXT", "A135: Acceptance"),
            required("category", "TEXT", "FieldValueId"),
        ),
        indexes=(("acceptance",),),
    ),
    Addition(
        "accepted_proposal",
        "UC-34: each acceptance of a model's proposals, which the correction summary counts",
        (
            required("answer", "TEXT", "ObservationId: the answer that accepts, its record"),
            required("model", "TEXT", "ModelId: a model whose proposal she accepted"),
            required("sequence", "TEXT", "SequenceId"),
            required("field_of_a_sequence", "TEXT", "FieldOfASequenceId"),
            required("accepted_by", "TEXT", "PersonId"),
            required("accepted_at", "TEXT", "DateTime (D-371)"),
        ),
        key=("answer", "model"),
        indexes=(("model",),),
    ),
    Addition(
        "begun_removal",
        "D-228: an abandon is a record that supersedes the record of the begun version",
        (
            required("record", "TEXT", "RecordId: the removal's record"),
            required("begun", "TEXT", "BegunVersionId"),
        ),
        key=("record",),
        indexes=(("begun",),),
    ),
    Addition(
        "begun_version",
        "D-265: the record of a begun version, which an abandon supersedes (D-228)",
        (required("record", "TEXT", "RecordId: the record that began the version"),),
        indexes=(("author", "parent_version"),),
    ),
    Addition(
        "blanked_answer",
        "D-1007: a record that blanks an answer, whose value no dataset version then holds",
        (
            required("record", "TEXT", "RecordId: the version of the answer that blanks it"),
            required("answer", "TEXT", "ObservationId"),
            flag("counts", "bool: no arrival check or role refused it"),
        ),
        key=("record",),
        indexes=(("answer",),),
    ),
    Addition(
        "carried_field",
        "A171: the association class's two ends, the version and the field",
        (
            required("dataset_version", "TEXT", "A171: DatasetVersionId"),
            required("field", "TEXT", "A171: ObservationFieldId"),
        ),
        indexes=(("dataset_version",),),
    ),
    Addition(
        "category_decision",
        "A251: the association class's two ends, the version and the category",
        (
            required("dataset_version", "TEXT", "A251: DatasetVersionId"),
            required("category", "TEXT", "A251: FieldValueId"),
        ),
        indexes=(("dataset_version",),),
    ),
    Addition(
        "classification_owed",
        "sequence that this computer grouped and the models still owe a run (D-833)",
        (
            required("sequence", "TEXT", "SequenceId"),
            required("grouped_by", "TEXT", "PersonId: the author of the Sequence record"),
            flag("taken", "bool: a run took it, or no job had a model to run"),
        ),
        key=("sequence",),
        indexes=(("taken",),),
    ),
    Addition(
        "dataset_version",
        "D-265: the version's record, which a removal supersedes (D-228)",
        (required("record", "TEXT", "RecordId: the record that saved the version"),),
    ),
    Addition(
        "deployment_station",
        "D-681: the station of each deployment, which tells whether moved media changed station",
        (
            required("record", "TEXT", "RecordId: the Deployment record"),
            required("deployment", "TEXT", "DeploymentId"),
            required("station", "TEXT", "StationId"),
            required("recorded_at", "TEXT", "DateTime (D-371)"),
        ),
        key=("record",),
        indexes=(("deployment",),),
    ),
    Addition(
        "excluded_medium",
        "A246: the association class's two ends, the version and the medium",
        (
            required("dataset_version", "TEXT", "A246: DatasetVersionId"),
            required("medium", "TEXT", "A246: MediaId"),
        ),
        indexes=(("dataset_version",),),
    ),
    Addition(
        "file_deleted_for_good",
        "task Q-MD9 under D-1114: get_model_removal shows the weights' size after the file left, "
        "and the cloud store's listing reads 0 once a record says so (D-895)",
        (
            required(
                "space_freed",
                "INTEGER",
                "int: the bytes that the file had when its author deleted it",
            ),
        ),
    ),
    Addition(
        "fill_owed",
        "UC-02 V1 and V14: the placed box or the stretch whose track the filling model follows; "
        "this computer's own acts, which their job marks taken (D-469)",
        (
            required("id", "TEXT", "the placed box's record, or the StretchRefill record"),
            required("kind", "TEXT", "placement or stretch"),
            required("sequence", "TEXT", "SequenceId"),
            required("track", "TEXT", "TrackId"),
            required("author", "TEXT", "PersonId: the annotator whose boxes the job reads"),
            optional("box", "TEXT", "RecordId: the placed box, for a placement"),
            optional("first_medium", "TEXT", "MediaId of the stretch's first end"),
            optional("first_instant", "INTEGER", "microseconds into the first end's clip"),
            optional("last_medium", "TEXT", "MediaId of the stretch's last end"),
            optional("last_instant", "INTEGER", "microseconds into the last end's clip"),
            flag("taken", "bool: a job of the filling model took the order"),
        ),
        key=("id",),
        indexes=(("taken",),),
    ),
    Addition(
        "held_medium",
        "A172: the association class's two ends, the version and the medium",
        (
            required("dataset_version", "TEXT", "A172: DatasetVersionId"),
            required("medium", "TEXT", "A172: MediaId"),
        ),
        indexes=(("dataset_version",),),
    ),
    Addition(
        "imported_medium",
        "medium of a card, from its latest CardMedium record (D-833, D-1056)",
        (
            required("id", "TEXT", "MediaId"),
            required("card", "TEXT", "CardId"),
            required("sequence", "TEXT", "SequenceId"),
            required("store_path", "TEXT", "PurePosixPath: its copy in the local store"),
            *RECORD_ORDER,
        ),
        # A timing reads every copy's path in the order of the records on the core's thread. The
        # second index gives that order without a sort, which halved the read of a season's
        # 390,000 files (QA-9).
        indexes=(("sequence",), ("recorded_at", "record", "store_path")),
    ),
    Addition(
        "inference_run",
        "D-1091: the later of two records of one run decides its row",
        RECORD_ORDER,
    ),
    # A result made on an offline computer arrives late, so the time of a run's latest record
    # cannot say which of two results came first.
    Addition(
        "inference_run",
        "D-926 and D-1091: the earliest result is the one whose record arrived first",
        (optional("arrived_at", "TEXT", "Optional[DateTime] (D-1091): none while it waits"),),
    ),
    Addition(
        "inference_run",
        "D-1022 and D-1114: a run belongs to the computer whose key signed its first record, and "
        "only that computer takes the run up again after a restart",
        (
            optional(
                "first_key", "TEXT", "Optional[ComputerKeyId]: none until the first record came"
            ),
        ),
    ),
    Addition(
        "job_setting",
        "task Q-MD9 under D-1114: list_model_uses gives each use the time of its record (D-580), "
        "and the class diagram keeps that time for no other column of a job's setting",
        (
            optional(
                "current_since",
                "TEXT",
                "DateTime (D-371): when the record that made current_model current was made",
            ),
        ),
    ),
    Addition(
        "line_of_versions",
        "D-906: the scope and the line's number among the lines drawn on that scope fix the order",
        (
            required("scope", "TEXT", "str: the scope's key, which the seed reads (D-906)"),
            required("number_on_scope", "INTEGER", "int: the line's number on that scope, from 1"),
        ),
        indexes=(("name",), ("scope",)),
    ),
    Addition(
        "model_record",
        "D-265 and D-371: a change of mapping supersedes the model's record",
        (
            required("record", "TEXT", "RecordId: a Model record"),
            required("model", "TEXT", "ModelId"),
            required("recorded_at", "TEXT", "DateTime (D-371): the record's time"),
            required("body", "TEXT", "ModelBody: the record's body"),
        ),
        key=("record",),
        indexes=(("model",),),
    ),
    Addition(
        "model_removal",
        "D-228 and D-370: a deletion of a model is a record of removal, judged on arrival",
        (
            required("record", "TEXT", "RecordId: the removal's record"),
            required("model", "TEXT", "ModelId"),
            required("removed_by", "TEXT", "PersonId"),
            required("removed_at", "TEXT", "DateTime (D-371)"),
            flag("counted", _COUNTED),
        ),
        key=("record",),
        indexes=(("model",),),
    ),
    Addition(
        "model_speed",
        "UC-33 main.2: the minutes this computer measured for 1,000 media of each model",
        (
            required("model", "TEXT", "ModelId"),
            required("minutes_per_1000_media", "REAL", "float: minutes on this computer"),
        ),
        key=("model",),
    ),
    Addition(
        "model_timing",
        "UC-50 V2: the task, the person and the models of each timing, which a retry starts again",
        (
            required("task", "TEXT", "TaskId of the list of background work"),
            required("model", "TEXT", "ModelId"),
            required("person", "TEXT", "PersonId: who asked"),
            flag("writes_record", "bool: an expert asked, so the timing writes a record"),
            flag("timed", "bool: the worker measured the model in this task"),
        ),
        key=("task", "model"),
        indexes=(("model",),),
    ),
    Addition(
        "model_use",
        "D-835 and D-1114: a species model holds a usual result only in a run whose worker ran "
        "it, and earlier runs recorded such a model without running it",
        (
            flag("names_boxes", "bool: the worker ran this classifier on the detector's boxes"),
            optional(
                "read_again",
                "TEXT",
                "the JSON list of the sequences read only for another model, or NULL",
            ),
        ),
    ),
    Addition(
        "moved_medium",
        "D-681: a CardMedium record of a medium that a coordinator moved to another deployment",
        (
            required("record", "TEXT", "RecordId: the CardMedium record"),
            required("medium", "TEXT", "MediaId"),
            required("deployment", "TEXT", "DeploymentId: the deployment that holds it then"),
            required("recorded_at", "TEXT", "DateTime (D-371)"),
        ),
        key=("record",),
        indexes=(("medium",),),
    ),
    Addition(
        "photo_owed",
        "UC-49 main-create.2: the reference photo that this computer's expert gave, which the "
        "detector checks once for a person (D-966)",
        (
            required("record", "TEXT", "RecordId: the reference photo's first record"),
            required("individual", "TEXT", "IndividualId"),
            required("author", "TEXT", "PersonId: the expert who gave the photo"),
            required("medium", "TEXT", "MediaId: the brought photo that Media keeps"),
            required("file", "TEXT", "the file she gave, on this computer"),
            flag("taken", "bool: its check finished, or no detector was current"),
        ),
        key=("record",),
        indexes=(("taken",),),
    ),
    Addition(
        "removed_box",
        "D-228 and D-370: a removal, or a move to another animal, hides a box of the track from "
        "the filling model while its record waits or counts",
        (
            required("record", "TEXT", "RecordId: the removal or the move that hides the box"),
            required("box", "TEXT", "RecordId: the hidden box"),
        ),
        key=("record",),
        indexes=(("box",),),
    ),
    Addition(
        "removed_sequence",
        "D-833: a sequence that any computer's regrouping removed, which restarts the runs over it",
        (
            required("record", "TEXT", "RecordId: the SequenceRemoval record"),
            required("sequence", "TEXT", "SequenceId"),
        ),
        key=("record",),
        indexes=(("sequence",),),
    ),
    Addition(
        "run_sequence",
        "sequence sent to a run (D-833)",
        (
            required("inference_run", "TEXT", "InferenceRunId"),
            required("sequence", "TEXT", "SequenceId"),
        ),
        key=("inference_run", "sequence"),
        indexes=(("sequence",),),
    ),
    # The shell names each task by an identifier that it makes at the task's start, and no
    # record carries it, since a task lives on one computer (D-1059). The module keeps which task
    # lists each run that it started here, so the result of an import names the task that a
    # coordinator follows and cancels (UC-14 main.4, UC-50). No replay clears these rows.
    Addition(
        "run_task",
        "the task that lists a run on this computer (UC-14 main.4, D-1059)",
        (
            required("run", "TEXT", "InferenceRunId"),
            required("task", "TEXT", "TaskId: its task in the list of background work"),
        ),
        key=("run",),
    ),
    Addition(
        "setting_record",
        "D-832 and D-841: the changes of a setting form a chain of superseding records, and the "
        "first change to reach the cloud store stays (UC-26 E2, E6)",
        (
            required("record", "TEXT", "RecordId: the change's record"),
            required("author", "TEXT", "PersonId: who made the change, whom UC-26 E2 names"),
            required("setting", "TEXT", "SettingKind"),
            required("subject", "TEXT", "ObservationFieldId or DetectorId"),
            optional("model", "TEXT", "ModelId: the current or comparison model set"),
            optional("threshold", "REAL", "the detection threshold set"),
            optional("superseded", "TEXT", "RecordId: the change that the author saw"),
            flag("refused", "bool: the arrival check refused the record (D-370)"),
            required("made_at", "TEXT", "DateTime (D-371)"),
            optional("arrived_at", "TEXT", "DateTime: the arrival stamp; NULL while it waits"),
        ),
        key=("record",),
        indexes=(("setting", "subject"),),
    ),
    Addition(
        "station_placement",
        "A170: the association class's two ends, the version and the station",
        (
            required("dataset_version", "TEXT", "A170: DatasetVersionId"),
            required("station", "TEXT", "A170: StationId"),
        ),
        indexes=(("dataset_version",),),
    ),
    Addition(
        "track_box",
        "D-265 and D-1056: each box record of Annotation, mirrored because this module never reads "
        "Annotation's file (D-1057); the filling model starts from the boxes of a track",
        (
            required("record", "TEXT", "RecordId: the box's record"),
            required("sequence", "TEXT", "SequenceId"),
            required("track", "TEXT", "TrackId"),
            required("observation", "TEXT", "ObservationId: the answer that holds the box"),
            required("assignment", "TEXT", "AssignmentId: the assignment that judges the box"),
            required("author", "TEXT", "PersonId: the annotator who made the answer"),
            required("medium", "TEXT", "MediaId: the medium of the box's frame"),
            optional("instant", "INTEGER", "microseconds into a clip; NULL for a photo"),
            required("x", "REAL", "relative left edge"),
            required("y", "REAL", "relative top edge"),
            required("width", "REAL", "relative width"),
            required("height", "REAL", "relative height"),
            required("kind", "TEXT", "BoxKind: placed, detected or filled"),
            optional("score", "REAL", "the model's score; NULL for a box a person placed"),
            required("recorded_at", "TEXT", "DateTime (D-371): when the record was made"),
        ),
        key=("record",),
        indexes=(("track",),),
    ),
    Addition(
        "training_run",
        "task Q-MD9 under D-1114: list_model_uses gives each use the time of its record (D-580), "
        "and the class diagram keeps that time for no other column of a training run",
        (
            required(
                "configured_at",
                "TEXT",
                "DateTime (D-371): when the record that configured the run was made",
            ),
        ),
    ),
    Addition(
        "version_removal",
        "D-228 and D-370: a deletion of a version is a record of removal, judged on arrival",
        (
            required("record", "TEXT", "RecordId: the removal's record"),
            required("version", "TEXT", "DatasetVersionId"),
            required("removed_by", "TEXT", "PersonId"),
            required("removed_at", "TEXT", "DateTime (D-371)"),
            flag("counted", _COUNTED),
        ),
        key=("record",),
        indexes=(("version",),),
    ),
    Addition(
        "weights_deletion",
        "D-853 and UC-27 E3, E5: a deletion of weights waits for its arrival",
        (
            required("record", "TEXT", "RecordId: the deletion's record"),
            required("model", "TEXT", "ModelId"),
            required("asked_by", "TEXT", "PersonId"),
            required("asked_at", "TEXT", "DateTime (D-371)"),
            flag("counted", _COUNTED),
        ),
        key=("record",),
        indexes=(("model",),),
    ),
    Addition(
        "withdrawn_sequence",
        "sequence that a Sequence record withdrew from annotation, which no run is owed (D-302)",
        (
            required("record", "TEXT", "RecordId: the Sequence record that withdrew it"),
            required("sequence", "TEXT", "SequenceId"),
        ),
        key=("record",),
        indexes=(("sequence",),),
    ),
)
