"""The columns and tables that a module's code keeps beyond its class diagrams.

The class diagrams give an entity its attributes, and rules.py turns them into columns. A
module's code sometimes needs a column that no diagram names, such as the time that orders a
change against a record (D-371), and the design leaves its form to the code (D-1114). Each
addition below names its table, its columns with a note each, and the decision or the planner's
ruling behind it, so that a reader of the file's schema learns why the column exists. A new
addition is one entry in ``ADDITIONS`` (C13 of D-1066), and the next run of the command raises
the module's version, which replaces its file at the update (S2 of D-1061).
"""

# pylint: disable=too-many-lines  # Each added table is one entry with its notes (C13 of D-1066).

from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Final

from pacha.shared_kernel.files import Module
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


def _required(name: str, sql_type: str, note: str) -> Column:
    return Column(name, sql_type, nullable=False, note=note)


def _flag(name: str, note: str) -> Column:
    return Column(name, "INTEGER", nullable=False, note=note, flag=True)


def _optional(name: str, sql_type: str, note: str) -> Column:
    return Column(name, sql_type, nullable=True, note=note)


_SHELL_TASK_CHANGES: Final = (
    "the planner's ruling of 18 November 2026 under D-1114: the shell's own operations keep "
    "their changes where no replay clears them"
)

# A person's unsaved work never leaves this computer and becomes a record only when she saves it
# (D-1050), so these tables stay out of the subscriber's REBUILT and a replay keeps their rows.
_UNSAVED_WORK: Final = (
    "the planner's ruling of 18 November 2026 under D-1114: a person's unsaved work on this "
    "computer is no record, so no replay clears it (D-1050, UC-02 E2)"
)

_FIELD_VERSIONS: Final = (
    "D-265 and D-580: a change of a field, a value or a number field's setting is a new record "
    "that supersedes the last one, and D-370: the version that arrives first counts"
)

_CATALOGUE_VERSIONS: Final = (
    "D-265 and D-580: a change of the catalogue is a new record that supersedes the last one, "
    "and D-370: the version that arrives first counts"
)

# The Field register's reactions keep the few facts of Media's and Annotation's records that its
# derived columns need, because a reaction reads records and never another module's file (D-1056,
# D-1057). Every row follows from records alone, so a replay rebuilds each of these tables.
_RECORD_ORDER: Final = (
    _required("recorded_at", "TEXT", "DateTime (D-371): its latest record"),
    _required("record", "TEXT", "RecordId: that record, which breaks a tie of times"),
)

_FIELD_REGISTER: Final = (
    Addition(
        "medium_placement",
        "medium's placement (D-863, D-949)",
        (
            _required("record", "TEXT", "RecordId: the CardMedium record that placed it"),
            _required("medium", "TEXT", "MediaId"),
            _optional("sequence", "TEXT", "Optional[SequenceId]: its sequence then"),
            _required("deployment", "TEXT", "DeploymentId: its deployment then"),
            _flag("needs_copy", "bool: its file exists, so a backup must hold it"),
            _required("since", "TEXT", "DateTime (D-371): the record's time"),
        ),
        key=("record",),
        indexes=(("medium",), ("sequence",), ("deployment",)),
    ),
    Addition(
        "sensitive_sighting",
        "sensitive sighting (D-949)",
        (
            _required("sequence", "TEXT", "SequenceId"),
            _required("since", "TEXT", "DateTime (D-371): its first such answer or guess"),
        ),
        key=("sequence",),
    ),
    Addition(
        "medium_copy",
        "verified copy (D-913)",
        (
            _required("id", "TEXT", "the identifier of Media's VerifiedCopy"),
            _required("medium", "TEXT", "MediaId"),
            _required("backup_place", "TEXT", "BackupPlaceId"),
            _flag("counts", "bool: the copy counts as verified"),
            *_RECORD_ORDER,
        ),
        indexes=(("medium",), ("backup_place",)),
    ),
    Addition(
        "lost_backup_place",
        "lost backup place (D-913)",
        (
            _required("backup_place", "TEXT", "BackupPlaceId"),
            _required("lost_at", "TEXT", "DateTime (D-371): its first record as lost"),
        ),
        key=("backup_place",),
    ),
    Addition(
        "card_place",
        "card's period (D-668)",
        (
            _required("card", "TEXT", "CardId"),
            _required("deployment", "TEXT", "DeploymentId"),
            _required("period", "TEXT", "Interval[DateTime]: from the visit that put it in"),
            *_RECORD_ORDER,
        ),
        key=("card",),
        indexes=(("deployment",),),
    ),
    Addition(
        "failed_card",
        "failed card (D-668)",
        (
            _required("card", "TEXT", "CardId"),
            _required("kind", "TEXT", "CardProblem"),
        ),
        key=("card",),
    ),
    Addition(
        "deployment",
        "D-674 and D-711: a restore stands until its undo, which every computer can make",
        (
            _optional(
                "standing_restore",
                "TEXT",
                "JSON: what the undo of the standing restore puts back and removes",
            ),
            _optional(
                "restore_basis",
                "TEXT",
                "SHA-256: what the restore left, which a later record changes",
            ),
        ),
    ),
    Addition(
        "survey",
        "D-580 and D-674, with the planner's ruling of 18 November 2026 under D-1114: a change "
        "names the survey's current record as the record it supersedes, and the undo of a "
        "restore needs what the restore replaced",
        (
            _optional("record", "TEXT", "RecordId: the shared record that last wrote it"),
            _optional("superseded_record", "TEXT", "RecordId: the one that record superseded"),
            _optional("last_restore", "TEXT", "SurveyRestore: what its undo puts back"),
        ),
    ),
    Addition(
        "contributor",
        "D-228 and UC-35 V5: a change of the contributors records the removal of each earlier "
        "one, which a late record for coordinators must not bring back",
        (_optional("removed_at", "TEXT", "Optional[DateTime]: its removal (D-228)"),),
    ),
    Addition(
        "camera",
        "D-580 and D-674, with the planner's ruling of 18 November 2026 under D-1114: a "
        "change names the camera's current record as the record it supersedes, and the "
        "undo of a restore needs what the restore replaced",
        (
            _optional("record", "TEXT", "RecordId: the shared record that last wrote it"),
            _optional("superseded_record", "TEXT", "RecordId: the one that record superseded"),
            _optional("last_restore", "TEXT", "CameraRestore: what its undo puts back"),
        ),
    ),
    *(
        Addition(
            table,
            "D-674 and D-711: the undo of a camera's restore reads, from the identifier of the "
            "record that last wrote each row naming the camera, whether that record was made "
            "since the restore",
            (_optional("record", "TEXT", "RecordId: the shared record that last wrote it"),),
        )
        for table in ("camera_event", "camera_spelling", "deployment")
    ),
)

# The run after an import reads Media's records and never Media's file (D-1056, D-1057), so the
# models' file keeps the medium's card, sequence and path from them (D-833). The owed sequences
# are rows of this computer's own acts, which their run marks taken; no replay clears them, so a
# restart starts no second run for them. A withdrawn sequence keeps one row per record that
# withdrew it, so a refused record drops only its own row and a replay rebuilds the rest.
#
# Models and datasets keeps each record of a model, each removal and each deletion of weights as
# a row of its own. A refused record then removes only its own row, and the model's row follows
# from the records that remain, whatever order they came in (D-370, D-853, D-371).
_COUNTED: Final = "bool: its record arrived and counts"
_MODELS: Final = (
    Addition(
        "inference_run",
        "D-1091: the later of two records of one run decides its row",
        _RECORD_ORDER,
    ),
    Addition(
        "run_sequence",
        "sequence sent to a run (D-833)",
        (
            _required("inference_run", "TEXT", "InferenceRunId"),
            _required("sequence", "TEXT", "SequenceId"),
        ),
        key=("inference_run", "sequence"),
        indexes=(("sequence",),),
    ),
    Addition(
        "imported_medium",
        "medium of a card, from its latest CardMedium record (D-833, D-1056)",
        (
            _required("id", "TEXT", "MediaId"),
            _required("card", "TEXT", "CardId"),
            _required("sequence", "TEXT", "SequenceId"),
            _required("store_path", "TEXT", "PurePosixPath: its copy in the local store"),
            *_RECORD_ORDER,
        ),
        indexes=(("sequence",),),
    ),
    Addition(
        "classification_owed",
        "sequence that this computer grouped and the models still owe a run (D-833)",
        (
            _required("sequence", "TEXT", "SequenceId"),
            _required("grouped_by", "TEXT", "PersonId: the author of the Sequence record"),
            _flag("taken", "bool: a run took it, or no job had a model to run"),
        ),
        key=("sequence",),
    ),
    # The shell names each task by an identifier that it makes at the task's start, and no
    # record carries it, since a task lives on one computer (D-1059). The module keeps which task
    # lists each run that it started here, so the result of an import names the task that a
    # coordinator follows and cancels (UC-14 main.4, UC-50). No replay clears these rows.
    Addition(
        "run_task",
        "the task that lists a run on this computer (UC-14 main.4, D-1059)",
        (
            _required("run", "TEXT", "InferenceRunId"),
            _required("task", "TEXT", "TaskId: its task in the list of background work"),
        ),
        key=("run",),
    ),
    Addition(
        "withdrawn_sequence",
        "sequence that a Sequence record withdrew from annotation, which no run is owed (D-302)",
        (
            _required("record", "TEXT", "RecordId: the Sequence record that withdrew it"),
            _required("sequence", "TEXT", "SequenceId"),
        ),
        key=("record",),
        indexes=(("sequence",),),
    ),
    Addition(
        "model_record",
        "D-265 and D-371: a change of mapping supersedes the model's record",
        (
            _required("record", "TEXT", "RecordId: a Model record"),
            _required("model", "TEXT", "ModelId"),
            _required("recorded_at", "TEXT", "DateTime (D-371): the record's time"),
            _required("body", "TEXT", "ModelBody: the record's body"),
        ),
        key=("record",),
        indexes=(("model",),),
    ),
    Addition(
        "model_removal",
        "D-228 and D-370: a deletion of a model is a record of removal, judged on arrival",
        (
            _required("record", "TEXT", "RecordId: the removal's record"),
            _required("model", "TEXT", "ModelId"),
            _required("removed_by", "TEXT", "PersonId"),
            _required("removed_at", "TEXT", "DateTime (D-371)"),
            _flag("counted", _COUNTED),
        ),
        key=("record",),
        indexes=(("model",),),
    ),
    # A dataset version is one record that holds its whole draw, and its handler writes the rows of
    # the version's parts from it (D-265, D-580). The class diagrams give each association class
    # its own columns, so the link to its version and to its other end is the planner's ruling.
    Addition(
        "line_of_versions",
        "D-906: the scope and the line's number among the lines drawn on that scope fix the order",
        (
            _required("scope", "TEXT", "str: the scope's key, which the seed reads (D-906)"),
            _required("number_on_scope", "INTEGER", "int: the line's number on that scope, from 1"),
        ),
        indexes=(("name",), ("scope",)),
    ),
    Addition(
        "dataset_version",
        "D-265: the version's record, which a removal supersedes (D-228)",
        (_required("record", "TEXT", "RecordId: the record that saved the version"),),
    ),
    Addition(
        "begun_version",
        "D-265: the record of a begun version, which an abandon supersedes (D-228)",
        (_required("record", "TEXT", "RecordId: the record that began the version"),),
        indexes=(("author", "parent_version"),),
    ),
    Addition(
        "station_placement",
        "A170: the association class's two ends, the version and the station",
        (
            _required("dataset_version", "TEXT", "A170: DatasetVersionId"),
            _required("station", "TEXT", "A170: StationId"),
        ),
        indexes=(("dataset_version",),),
    ),
    Addition(
        "carried_field",
        "A171: the association class's two ends, the version and the field",
        (
            _required("dataset_version", "TEXT", "A171: DatasetVersionId"),
            _required("field", "TEXT", "A171: ObservationFieldId"),
        ),
        indexes=(("dataset_version",),),
    ),
    Addition(
        "held_medium",
        "A172: the association class's two ends, the version and the medium",
        (
            _required("dataset_version", "TEXT", "A172: DatasetVersionId"),
            _required("medium", "TEXT", "A172: MediaId"),
        ),
        indexes=(("dataset_version",),),
    ),
    Addition(
        "excluded_medium",
        "A246: the association class's two ends, the version and the medium",
        (
            _required("dataset_version", "TEXT", "A246: DatasetVersionId"),
            _required("medium", "TEXT", "A246: MediaId"),
        ),
        indexes=(("dataset_version",),),
    ),
    Addition(
        "category_decision",
        "A251: the association class's two ends, the version and the category",
        (
            _required("dataset_version", "TEXT", "A251: DatasetVersionId"),
            _required("category", "TEXT", "A251: FieldValueId"),
        ),
        indexes=(("dataset_version",),),
    ),
    Addition(
        "begun_removal",
        "D-228: an abandon is a record that supersedes the record of the begun version",
        (
            _required("record", "TEXT", "RecordId: the removal's record"),
            _required("begun", "TEXT", "BegunVersionId"),
        ),
        key=("record",),
        indexes=(("begun",),),
    ),
    Addition(
        "version_removal",
        "D-228 and D-370: a deletion of a version is a record of removal, judged on arrival",
        (
            _required("record", "TEXT", "RecordId: the removal's record"),
            _required("version", "TEXT", "DatasetVersionId"),
            _required("removed_by", "TEXT", "PersonId"),
            _required("removed_at", "TEXT", "DateTime (D-371)"),
            _flag("counted", _COUNTED),
        ),
        key=("record",),
        indexes=(("version",),),
    ),
    Addition(
        "job_setting",
        "task Q-MD9 under D-1114: list_model_uses gives each use the time of its record (D-580), "
        "and the class diagram keeps that time for no other column of a job's setting",
        (
            _optional(
                "current_since",
                "TEXT",
                "DateTime (D-371): when the record that made current_model current was made",
            ),
        ),
    ),
    Addition(
        "training_run",
        "task Q-MD9 under D-1114: list_model_uses gives each use the time of its record (D-580), "
        "and the class diagram keeps that time for no other column of a training run",
        (
            _required(
                "configured_at",
                "TEXT",
                "DateTime (D-371): when the record that configured the run was made",
            ),
        ),
    ),
    Addition(
        "file_deleted_for_good",
        "task Q-MD9 under D-1114: get_model_removal shows the weights' size after the file left, "
        "and the cloud store's listing reads 0 once a record says so (D-895)",
        (
            _required(
                "space_freed",
                "INTEGER",
                "int: the bytes that the file had when its author deleted it",
            ),
        ),
    ),
    Addition(
        "weights_deletion",
        "D-853 and UC-27 E3, E5: a deletion of weights waits for its arrival",
        (
            _required("record", "TEXT", "RecordId: the deletion's record"),
            _required("model", "TEXT", "ModelId"),
            _required("asked_by", "TEXT", "PersonId"),
            _required("asked_at", "TEXT", "DateTime (D-371)"),
            _flag("counted", _COUNTED),
        ),
        key=("record",),
        indexes=(("model",),),
    ),
)

_BATCH_LOCK: Final = (
    "the planner's ruling of 19 November 2026 under D-1114: two acceptances in one millisecond "
    "give batch identifiers that start with the same instant, so a batch names the lock whose "
    "acceptance made it, and list_created_batches finds its batches by that name"
)

# Annotation's reactions to Media's records keep the facts of a medium's file and of a sequence's
# withdrawal that the batches need, because a reaction reads records and never Media's file
# (D-1056, D-1057). Each record of a medium is kept, so that a sequence's repair follows the
# records' times and not the order in which they arrive (D-371, D-694). Nobody answers from
# damaged media (D-301), and a withdrawn sequence leaves its batch (D-302, D-537).
_MEDIA_FACTS: Final = (
    "D-301, D-302 and D-537: a sequence in repair counts among no batch's work until its media "
    "open again, and a withdrawn sequence leaves the batches that hold it"
)

_EXCHANGE: Final = (
    "task S2 under D-1114: the design leaves to the code the files the exchange received and "
    "the arrival of each record (D-583, D-694)"
)

_WEIGHTS: Final = (
    "task S15 under D-1114: S6 of D-1061 keeps a model's weights in the shared folder, and the "
    "design leaves to the code which weights a computer holds and what the cloud store lists"
)

ADDITIONS: Final[Mapping[Module, tuple[Addition, ...]]] = MappingProxyType(
    {
        Module.ANNOTATION: (
            Addition(
                "field_value",
                "the planner's ruling of 18 November 2026 under D-1114: UC-43 shows a field's "
                "values in order, and the agreement on the life stage reads that order (D-793)",
                (_required("position", "INTEGER", "int: its place in its field's list, from 0"),),
            ),
            Addition(
                "field_of_a_sequence_final_values",
                "the planner's ruling of 26 November 2026 under D-1114: the values that each "
                "Final field took (A84) lie beside its state, so a query or another module's view "
                "reads them without running the consensus rule again (D-1046)",
                (
                    _required("field_of_a_sequence", "TEXT", "A84: FieldOfASequence, Final"),
                    _required("field_value", "TEXT", "A84: FieldValue, a value it reached"),
                ),
                key=("field_of_a_sequence", "field_value"),
            ),
            Addition(
                "catalogue_version",
                _CATALOGUE_VERSIONS,
                (
                    _required("id", "TEXT", "RecordId: the record of the version"),
                    _required("entity", "TEXT", "the individual or characteristic it versions"),
                    _required("number", "INTEGER", "int: 1 for the record that creates it"),
                    _optional("supersedes", "TEXT", "Optional[RecordId]: the version replaced"),
                    _required("body", "TEXT", "JSON: the entity as the version gives it"),
                    _optional("arrived_stamp", "TEXT", "Optional[DateTime] (D-1091): its arrival"),
                    _required("counts", "INTEGER", "bool: judged once, when the record arrives"),
                ),
            ),
            Addition(
                "reference_photo_change",
                _CATALOGUE_VERSIONS,
                (
                    _required("id", "TEXT", "RecordId: the photo's record or its removal"),
                    _required("photo", "TEXT", "ReferencePhotoId: the photo it changes"),
                    _required("act", "TEXT", "RecordId: the individual's version of the act"),
                    _required("change", "TEXT", "PhotoChange: added, best or removed"),
                    _required("body", "TEXT", "JSON: the photo as the change leaves it"),
                ),
            ),
            Addition(
                "individual",
                _CATALOGUE_VERSIONS,
                (
                    _required("version", "INTEGER", "int: the number of the version shown"),
                    _required("record", "TEXT", "RecordId: the record of the version shown"),
                ),
            ),
            Addition(
                "characteristic",
                _CATALOGUE_VERSIONS,
                (_required("record", "TEXT", "RecordId: the record of the version shown"),),
            ),
            Addition(
                "reference_photo",
                _CATALOGUE_VERSIONS,
                (_required("record", "TEXT", "RecordId: the photo's last record"),),
            ),
            Addition(
                "annotation_batch",
                "D-265 and D-580: a change of a batch is a new record that supersedes the last "
                "one, so the batch keeps the record of its version in force for the next change",
                (
                    _optional(
                        "record",
                        "TEXT",
                        "Optional[RecordId]: the batch's last version",
                    ),
                ),
            ),
            Addition(
                "annotation_batch_version",
                "D-265, D-371 and D-694: two coordinators may release one batch on two "
                "computers, and a release may lose at its arrival, so the batch keeps every "
                "later version and every computer derives the same version in force from them",
                (
                    _required("id", "TEXT", "RecordId: the record of the version"),
                    _required("batch", "TEXT", "BatchId: the annotation batch it versions"),
                    _required("supersedes", "TEXT", "RecordId: the version it replaced"),
                    _flag("held_off_offer", "bool: the hold off the offer that it gives"),
                    _flag("counts", "bool: 0 once the arrival check refused it"),
                ),
                indexes=(("batch",),),
            ),
            Addition(
                "batch_act",
                "D-370 and D-1091: a coordinator's act on batches writes several records into "
                "one file, which sort at random, so the first record handled judges the act once "
                "and each other record of it reads that verdict, and a later act reads which "
                "acts counted on its batches",
                (
                    _required("id", "TEXT", "ActId: the act that each of its records names"),
                    _flag("counts", "bool: 1 when the act was the earliest on each batch it names"),
                    _required("batches", "TEXT", "JSON list of BatchId: the batches the act names"),
                ),
            ),
            Addition(
                "answer_marking",
                "D-265, D-580 and D-1091: a later version of an answer may mark its time as "
                "estimated, versions arrive in any order and the arrival check may refuse one, so "
                "the answer keeps each version of its author that marks it and every computer "
                "derives the mark from them",
                (
                    _required("id", "TEXT", "RecordId: the record of the version"),
                    _required("answer", "TEXT", "ObservationId: the answer it marks"),
                    _required("author", "TEXT", "PersonId: who wrote the version"),
                    _flag("counts", "bool: 0 once the arrival check refused it"),
                ),
                indexes=(("answer",),),
            ),
            Addition(
                "answer",
                "D-265 and D-580: a later version of an answer holds the whole answer, "
                "its models too, and no class diagram keeps them, so the row keeps the list that "
                "the answer's first record names",
                (
                    _required(
                        "accepted_from", "TEXT", "frozenset[ModelId]: the models she accepted"
                    ),
                ),
            ),
            Addition(
                "batch",
                _BATCH_LOCK,
                (
                    _optional(
                        "partition_lock",
                        "TEXT",
                        "Optional[PartitionLockId]: the lock whose acceptance made the batch",
                    ),
                ),
            ),
            Addition(
                "medium_file_state",
                _MEDIA_FACTS,
                (
                    _required("record", "TEXT", "RecordId: one counted CardMedium record"),
                    _required("medium", "TEXT", "MediaId: the medium that the record gives"),
                    _required("sequence", "TEXT", "SequenceId: its sequence by that record"),
                    _required("file_state", "TEXT", "FileState: its file by that record"),
                    _required("recorded_at", "TEXT", "DateTime (D-371): the record's time"),
                ),
                key=("record",),
                indexes=(("medium",), ("sequence",)),
            ),
            Addition(
                "sequence_repair",
                _MEDIA_FACTS,
                (
                    _required("sequence", "TEXT", "SequenceId"),
                    _flag("in_repair", "bool: a medium of it is unreadable now"),
                    _optional(
                        "returned_at",
                        "TEXT",
                        "Optional[DateTime] (D-371): the record that ended its last repair",
                    ),
                ),
                key=("sequence",),
            ),
            Addition(
                "sequence_withdrawal",
                _MEDIA_FACTS,
                (
                    _required("sequence", "TEXT", "SequenceId"),
                    _required("withdrawn_at", "TEXT", "DateTime (D-371): the record's time"),
                    _required("record", "TEXT", "RecordId: the first record that withdrew it"),
                ),
                key=("sequence",),
            ),
            Addition(
                "unsaved_answer",
                _UNSAVED_WORK,
                (
                    _required("annotator", "TEXT", "PersonId: who set the sequence aside"),
                    _required("sequence", "TEXT", "SequenceId: the sequence set aside"),
                    _required("answer", "TEXT", "JSON: her SequenceAnswer so far"),
                    _required(
                        "place", "INTEGER", "int: the order in which the work was kept, from 1"
                    ),
                ),
                key=("annotator", "sequence"),
            ),
            Addition(
                "unsaved_field_work",
                _UNSAVED_WORK,
                (
                    _required("member", "TEXT", "PersonId: who set the field aside"),
                    _required("field_of_a_sequence", "TEXT", "FieldOfASequenceId"),
                    _required("work", "TEXT", "JSON: her UnsavedWork so far"),
                    _required(
                        "place", "INTEGER", "int: the order in which the work was kept, from 1"
                    ),
                ),
                key=("member", "field_of_a_sequence"),
            ),
            Addition(
                "last_batch_size",
                _UNSAVED_WORK,
                (
                    _required("coordinator", "TEXT", "PersonId"),
                    _required("kind", "TEXT", "BatchKind"),
                    _required("size", "INTEGER", "int: the size of her last accepted request"),
                ),
                key=("coordinator", "kind"),
            ),
            Addition(
                "closed_guide",
                _UNSAVED_WORK,
                (_required("person", "TEXT", "PersonId: who skipped or finished the guide"),),
                key=("person",),
            ),
            Addition(
                "field_version",
                _FIELD_VERSIONS,
                (
                    _required("id", "TEXT", "RecordId: the record of the version"),
                    _required("entity", "TEXT", "the field, value or setting it versions"),
                    _required("record_type", "TEXT", "the record's type: its kind of entity"),
                    _required("number", "INTEGER", "int: 1 for the record that creates it"),
                    _optional("supersedes", "TEXT", "Optional[RecordId]: the version replaced"),
                    _required("body", "TEXT", "JSON: the entity as the version gives it"),
                    _optional("arrived_stamp", "TEXT", "Optional[DateTime] (D-1091): its arrival"),
                    _required("counts", "INTEGER", "bool: judged once, when the record arrives"),
                ),
                indexes=(("entity",),),
            ),
            # The draw of the random check and the blank sweep reads when each field of a
            # sequence last became Final and whether it is Final as blank (D-1085, D-1095).
            Addition(
                "field_of_a_sequence",
                "D-1085 and D-1095: the draw reads the arrival that made a sequence's last field "
                "Final",
                (
                    _optional(
                        "final_stamp", "TEXT", "Optional[DateTime]: when it last became Final"
                    ),
                    _optional("final_record", "TEXT", "Optional[RecordId]: that arrival's record"),
                    Column(
                        "final_blank",
                        "INTEGER",
                        nullable=True,
                        note="Optional[bool]: Final as blank",
                        flag=True,
                    ),
                ),
                indexes=(("sequence",),),
            ),
            # Records of one file share a stamp, so the draw needs a version's record too to
            # tell whether the version had arrived before an answer of the same file (D-1091).
            Addition(
                "consensus_rule",
                "D-1091 and D-1095: the draw reads the version in force at an arrival",
                (_required("arrived_record", "TEXT", "RecordId: the record of its arrival"),),
            ),
            # A drawn field keeps its entry while it stays Final, so a later draw of its sequence
            # compares the field's last Final arrival with the earlier draw's, record included,
            # since records of one file share a stamp (D-731, D-1091).
            Addition(
                "review_queue_entry",
                "D-731 and D-1091: a later draw reads the arrival of an earlier draw's entry",
                (
                    _optional(
                        "entered_queue_record", "TEXT", "Optional[RecordId]: that arrival's record"
                    ),
                ),
            ),
            # The draw leaves out the rows of a track that a counted removal ended, and only from
            # the removal's arrival, so every computer draws the sequence at that arrival
            # (D-1085, D-1091).
            Addition(
                "removal_record",
                "D-1085 and D-1091: the draw reads when a removal ended a drawn track",
                (
                    _optional(
                        "arrived_at",
                        "TEXT",
                        "Optional[DateTime]: when a counted removal of a track arrived",
                    ),
                ),
                indexes=(("removed",),),
            ),
        ),
        Module.SYNCHRONISATION: (
            Addition(
                "founding_record",
                "D-772 and D-1092: the join code carries the fingerprint of the founding record",
                (
                    _optional(
                        "fingerprint",
                        "TEXT",
                        "Optional[Fingerprint]: the SHA-256 of the record's line",
                    ),
                ),
            ),
            Addition(
                "received_file",
                _EXCHANGE,
                (
                    _required("path", "TEXT", "the file's path in the cloud store"),
                    _optional("file_key", "TEXT", "ComputerKeyId: the key its first line names"),
                    _optional("folder", "TEXT", "SharedFolder: the folder its first line names"),
                    _optional("number", "INTEGER", "int: its place in its key's series"),
                    _optional("fingerprint", "TEXT", "Fingerprint: its own, once it passed"),
                    _required("state", "TEXT", "FileState: accepted, rejected or waiting"),
                    _optional("reason", "TEXT", "Optional[str]: why it was rejected or waits"),
                    _optional("arrived_at", "TEXT", "DateTime (D-371): the later stamp"),
                    _required("seen_at", "TEXT", "DateTime (D-371): when this computer saw it"),
                    _optional("content", "TEXT", "Optional[str]: its lines while it waits"),
                ),
                key=("path",),
            ),
            # Annotation's consensus rule reads when a grant's removal arrived, through the
            # people view, so it finds the records that supersede a grant (D-947, D-1091).
            Addition(
                "record",
                _EXCHANGE,
                (
                    _required("arrived_at", "TEXT", "DateTime (D-371): its file's later stamp"),
                    _required("file", "TEXT", "Fingerprint: the file that carried it"),
                    _required("line", "TEXT", "Fingerprint (D-1092): the SHA-256 of its line"),
                ),
                indexes=(("superseded_record",),),
            ),
            # Of two records with one identifier and different content, the copy with the
            # earliest stamp counts; each other copy stays here, out of the record table that the
            # other modules read, and only the shell hears of it (UC-10 E17, D-583).
            Addition(
                "reused_record",
                "the planner's ruling of 2 December 2026 under D-1114: a copy that reuses another "
                "record's identifier stays in the history, marked as a reused identifier, with "
                "no row in refused_act (UC-10 E17, D-583)",
                (
                    _required("line", "TEXT", "Fingerprint (D-1092): the SHA-256 of its line"),
                    _required("identifier", "TEXT", "RecordId: the identifier it reuses"),
                    _required("type", "TEXT", "str"),
                    _required("version", "INTEGER", "int"),
                    _required("author", "TEXT", "PersonId"),
                    _required("key", "TEXT", "ComputerKeyId"),
                    _required("time", "TEXT", "DateTime"),
                    _optional("superseded_record", "TEXT", "Optional[RecordId]"),
                    _required("body", "TEXT", "dict[str, object]"),
                    _required("arrived_at", "TEXT", "DateTime (D-371): its file's later stamp"),
                    _required("file", "TEXT", "Fingerprint: the file that carried it"),
                ),
                key=("line",),
                indexes=(("identifier",),),
            ),
            # A copy that loses the count, or moves to an earlier stamp, leaves a row at its
            # former place. The count of arrivals up to any later checkpoint then grows, so every
            # subscriber past that place replays, as it does for a late record (C52 of D-1079).
            Addition(
                "vacated_place",
                "C52 of D-1079 and D-601: an earlier copy that takes the count, or a copy that "
                "moves to an earlier stamp, makes every subscriber past its former place replay",
                (
                    _required("number", "INTEGER", "int: tells apart two rows of one place"),
                    _required("arrived_at", "TEXT", "DateTime (D-371): the stamp it left"),
                    _required("identifier", "TEXT", "RecordId: the record whose copy left"),
                ),
                key=("number",),
            ),
            Addition(
                "exchange_log",
                _EXCHANGE,
                (
                    _required("computer_key", "TEXT", "ComputerKeyId: this computer's key"),
                    _required("started_at", "TEXT", "DateTime (D-371): its start"),
                    _required("finished_at", "TEXT", "DateTime (D-371): its end"),
                    _required("trigger", "TEXT", "SynchronisationTrigger"),
                    _required("scope", "TEXT", "SynchronisationScope"),
                    _required("sent_files", "INTEGER", "int: record files sent"),
                    _required("sent_records", "INTEGER", "int: records sent"),
                    _required("received_files", "INTEGER", "int: record files received"),
                    _required("received_records", "INTEGER", "int: records received"),
                    _required("outcome", "TEXT", "ExchangeOutcome"),
                    _optional("reason", "TEXT", "Optional[str]: why the exchange stopped"),
                ),
            ),
            # The clock keeps one row, the error that its last check measured, so that PACHA
            # writes an estimated time after a restart without a connection (D-371). No record
            # gives the row, so no replay clears it.
            Addition(
                "clock_error",
                "D-371: PACHA saves the last known error of the computer's clock",
                (
                    _required("id", "INTEGER", "int: always 1, since the file keeps one error"),
                    _required(
                        "error", "INTEGER", "int: microseconds that the computer's clock lags"
                    ),
                    _required("measured_at", "TEXT", "DateTime (D-371): the check's time"),
                ),
            ),
            # Each computer reaches the organisation's folder by a path of its own, so no record
            # carries the path, and no replay clears the row.
            Addition(
                "organisation_folder",
                "the planner's ruling of 20 November 2026 under D-1114: the module's file keeps "
                "the place of the organisation's folder, which the storage adapter reads at every "
                "start (D-361, D-1057)",
                (
                    _required("id", "INTEGER", "int: always 1, since a computer has one folder"),
                    _required("root", "TEXT", "str: the path of «PACHA · name» in the store"),
                ),
            ),
            # The flags of a model's weights follow its records, so a replay rebuilds them.
            Addition(
                "model_weights",
                _WEIGHTS,
                (
                    _required("model", "TEXT", "ModelId"),
                    _flag("registered", "bool: a Model record of it counts"),
                    _flag("retired", "bool: a deletion of its weights counts (D-853)"),
                    _flag("removed", "bool: a removal of the model counts (D-228)"),
                    _flag("gone", "bool: a record says its file left the cloud store (D-895)"),
                ),
                key=("model",),
            ),
            # The listing of the cloud store's weights files comes from no record, so no replay
            # clears it; each move of the weights lists the files again.
            Addition(
                "weights_file",
                _WEIGHTS,
                (
                    _required("path", "TEXT", "str: the file's path in the cloud store"),
                    _required("model", "TEXT", "ModelId"),
                    _required("size", "INTEGER", "int: the file's size in bytes"),
                ),
                key=("path",),
                indexes=(("model",),),
            ),
            # Only the computer that holds a card's files uploads them, so no record carries the
            # upload and no replay clears the row (D-574, D-584).
            Addition(
                "uploaded_medium",
                "D-584: the computer notes each medium whose every copy matched the storage's "
                "hash, so an upload that stopped resumes at the first file not noted",
                (
                    _required("medium", "TEXT", "MediaId: the medium"),
                    _required("checked_at", "TEXT", "DateTime (D-371): the check that matched"),
                ),
                key=("medium",),
            ),
            # Media's record of a card file notes its card, and the upload reads only the noted
            # cards, so a season whose files are all up costs the exchange no read (D-1056, D-379).
            Addition(
                "changed_card",
                "D-1056: the computer notes each card that a record of one of its files named, "
                "until the upload read the card with that record",
                (
                    _required("card", "TEXT", "CardId: the card whose media changed"),
                    _required("record", "TEXT", "RecordId: the latest record that named it"),
                ),
                key=("card",),
            ),
            # The list of background work keeps each task; this row ties a card to its task, so
            # the next run goes on with the same task and a cancelled card waits for its restart
            # (UC-50 V1.2, V5; D-575, D-936).
            Addition(
                "upload_task",
                "D-936: the computer keeps the task of each card whose upload did not finish, so "
                "the card keeps one task and a cancelled card waits for its restart",
                (
                    _required("card", "TEXT", "CardId: the card whose files the task uploads"),
                    _required("task", "TEXT", "TaskId: the card's task in the list (D-1059)"),
                    _required("state", "TEXT", "UploadTaskState: why the upload did not finish"),
                    # The arrival key of the last restart that the card took, so a replay of
                    # that record or of an earlier one restarts nothing (C52 of D-1079, D-1091).
                    _optional(
                        "restart_stamp",
                        "TEXT",
                        "Optional[DateTime] (D-371): the later stamp of its last restart",
                    ),
                    _optional(
                        "restart_record",
                        "TEXT",
                        "Optional[RecordId]: the record of its last restart",
                    ),
                ),
                key=("card",),
            ),
            # Each computer finds the store's state at its own exchanges, so no record gives the
            # row, and no replay clears it.
            Addition(
                "store_room",
                "D-891: the enforcement point reads whether the store takes this computer's writes",
                (
                    _required("id", "INTEGER", "int: always 1, since a computer has one store"),
                    _required("writes", "TEXT", "StoreWrites"),
                    _required("writes_since", "TEXT", "DateTime (D-371): when that state began"),
                    _optional("items", "INTEGER", "Optional[int]: the last count of items"),
                    _optional("counted_at", "TEXT", "Optional[DateTime] (D-371): its time"),
                    _optional("room_low_since", "TEXT", "Optional[DateTime] (D-371): warned"),
                    _optional("items_high_since", "TEXT", "Optional[DateTime] (D-890): told"),
                ),
            ),
        ),
        Module.MODELS: _MODELS,
        Module.FIELD_REGISTER: _FIELD_REGISTER,
        Module.MEDIA: (
            Addition(
                "card_medium",
                "D-584 and TC-11: the store finds a medium's copy again by its path in the card's "
                "folder, which the file name alone cannot give, since two folders of a card may "
                "hold the same name",
                (
                    _required(
                        "store_path",
                        "TEXT",
                        "PurePosixPath: the path of the copy in the local store",
                    ),
                    # A card that moves whole keeps no trace of the deployment it left, so each
                    # moved medium keeps it for the move's result (UC-14 V3.2, MQ8).
                    _optional(
                        "moved_from",
                        "TEXT",
                        "Optional[DeploymentId]: the deployment it left at its latest move",
                    ),
                ),
            ),
            # The class diagram gives a medium only the camera's serial number, while the Field
            # register proposes a camera's make and model from its last card's photos and warns
            # when they differ, so each medium keeps both names as its file writes them.
            Addition(
                "card_medium",
                "the planner's ruling of 21 November 2026 under D-1114: a medium keeps the make "
                "and the model that its file names (UC-12 V6.1, E7; D-623)",
                (
                    _optional("camera_make", "TEXT", "Optional[str]: the make its file names"),
                    _optional("camera_model", "TEXT", "Optional[str]: the model its file names"),
                ),
            ),
            Addition(
                "held_sequence",
                "hold on a sequence (D-681)",
                (
                    _required("id", "TEXT", "RecordId: the record that holds the sequence"),
                    _required("sequence", "TEXT", "SequenceId: the sequence held"),
                    _required("hold", "TEXT", "SequenceHold: an answer or a batch"),
                    _optional("batch", "TEXT", "Optional[BatchId]: the batch that holds it"),
                ),
            ),
            # Two computers that import one card at once may both record a file, and a cancel
            # withdraws only its own records, so each row keeps the records that gave it: a
            # discarded card drops a row only when no other record keeps it (UC-14 E16.1). The
            # grouping's record of a medium only places it, so it keeps no row (UC-14 V15.2).
            Addition(
                "row_record",
                "record behind a row (UC-14 E16.1)",
                (
                    _required("record", "TEXT", "RecordId"),
                    _optional("record_type", "TEXT", "Optional[str]: empty until it arrives"),
                    _optional("row", "TEXT", "Optional[str]: the row it gave; empty until then"),
                    _flag("discarded", "bool: a discarded card names it, so it no longer counts"),
                    _flag("keeps_row", "bool: a recording; a grouping's record keeps no medium"),
                    _optional(
                        "sequence", "TEXT", "Optional[SequenceId]: where a grouping places it"
                    ),
                    # A backup run's record dates the run, which its row cannot, so the reads
                    # tell the place's latest run from the one before it (MB18).
                    _optional(
                        "recorded_at",
                        "TEXT",
                        "Optional[DateTime] (D-371): the record's time; empty until it arrives",
                    ),
                    # A placement that arrives before every recording of its medium has no row
                    # to write, so it keeps its body until a recording gives the row (MC10).
                    _optional("body", "TEXT", "Optional[str]: a waiting placement's body, as JSON"),
                    # The local store also holds the cards imported here, so the key that signed
                    # a medium's recording tells an imported file from one that an assignment
                    # brought and removes at its end (UC-01 main.4).
                    _optional(
                        "computer",
                        "TEXT",
                        "Optional[ComputerKeyId]: the key that signed it; empty until it arrives",
                    ),
                ),
                key=("record",),
                indexes=(("row",),),
            ),
            # Annotation decides whether a take counts and when its assignment ends, but its file
            # keeps no computer, so Media notes the computer that signed each take and brings the
            # media only to the holder's own computer (UC-01 main.4).
            Addition(
                "taken_batch",
                "take (UC-01 main.4)",
                (
                    _required("id", "TEXT", "AssignmentId: the take's record"),
                    _required("batch", "TEXT", "BatchId: the batch taken"),
                    _required("holder", "TEXT", "PersonId: the person who took it"),
                    _required("computer", "TEXT", "ComputerKeyId: the key that signed the take"),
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
                    _required("card", "TEXT", "CardId: the card that the cancel discarded"),
                    _required("discarded_at", "TEXT", "DateTime (D-371): the cancel"),
                    _required("removed_files", "INTEGER", "int: the copies that it removed"),
                ),
                key=("card",),
            ),
            # The design reads what a restore returned from the backup place, and no port keeps
            # it, while a medium's rows cannot tell a file that a run wrote from one that never
            # left, nor a healthy file whose restore failed its check from one that never ran.
            # This computer alone notes each run's request, the files it restored and verified,
            # and the files that failed their check, so the result shows what the run did and a
            # request that no run served shows nothing (UC-14 V5.2, UC-15 V5.4, E6.3; RQ4 and
            # RQ6 in docs/design/media.md).
            Addition(
                "restore_run",
                "restore run (UC-14 V5.2, UC-15 V5.4)",
                (
                    _required("task", "TEXT", "TaskId: the task of the list that ran the restore"),
                    _optional("backup_place", "TEXT", "Optional[BackupPlaceId]: the place named"),
                    _optional("deployment", "TEXT", "Optional[DeploymentId]: the deployment named"),
                    _flag("coordinators_part_opened", "bool: the password opened that part"),
                ),
                key=("task",),
            ),
            Addition(
                "restored_file",
                "file that a run restored (UC-14 V5.2)",
                (
                    _required("task", "TEXT", "TaskId: the restore run that wrote the file"),
                    _required("media", "TEXT", "MediaId: the medium whose file returned"),
                    _required("folder", "TEXT", "FolderKind: the folder it returned to"),
                ),
                key=("task", "media"),
            ),
            Addition(
                "restore_failure",
                "file that a run failed (UC-15 V5.4)",
                (
                    _required("task", "TEXT", "TaskId: the restore run that failed the file"),
                    _required("media", "TEXT", "MediaId: the medium whose file failed its check"),
                ),
                key=("task", "media"),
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
                    _required("id", "TEXT", "the medium for a mark, or the folder and the name"),
                    _required("problem", "TEXT", "StoreProblem: what the check found"),
                    _required("folder", "TEXT", "FolderKind: the folder that holds or lacks it"),
                    _required("name", "TEXT", "str: the file's name in the cloud store"),
                    _optional("medium", "TEXT", "Optional[MediaId]: the medium it concerns"),
                    _required("found_at", "TEXT", "DateTime (D-371): the first run that found it"),
                    _required(
                        "last_found_at", "TEXT", "DateTime (D-371): the latest run that found it"
                    ),
                    _flag("removed", "bool: the check removed the file"),
                    _flag("by_download", "bool: a download of this computer set the mark"),
                    _optional("kept_state", "TEXT", "Optional[FileState]: the state before a mark"),
                    _optional("kept_reason", "TEXT", "Optional[str]: its reason before the mark"),
                    _optional("kept_since", "TEXT", "Optional[DateTime]: its time before the mark"),
                ),
                key=("id",),
            ),
        ),
        Module.DESKTOP_SHELL: (
            Addition(
                "background_task",
                "D-1059, S7 of D-1061 and QA-9",
                (
                    _required("hardware", "TEXT", "HardwareUse: its hold on the hardware"),
                    _required("listed_by", "TEXT", "TaskSource: a record or a start"),
                    _required("started_at", "TEXT", "DateTime (D-371): its start"),
                    _required("changed_at", "TEXT", "DateTime (D-371): its last state"),
                    _optional("result", "TEXT", "Optional[str]: what it produced"),
                    _optional("failure", "TEXT", "Optional[str]: why it failed"),
                ),
            ),
            # The import's result names the task of the card's import, and an archive's import
            # copies each of its cards under one task, so the list keeps what each task works
            # on, one row per card (UC-14 main.4, V9.4). No record gives these rows, so no replay
            # clears them.
            Addition(
                "task_works_on",
                "what a task works on, such as each card that an import copies (UC-14 V9.4)",
                (
                    _required("task", "TEXT", "TaskId: the task"),
                    _required("works_on", "TEXT", "UUID: what it works on, such as a card"),
                ),
                key=("task", "works_on"),
                indexes=(("works_on",),),
            ),
            Addition(
                "progress_record",
                "QA-9: the progress and the time left of each task",
                (
                    _required("units_done", "INTEGER", "int: whole units finished"),
                    _optional("units_total", "INTEGER", "Optional[int]: units to do"),
                    _required("elapsed", "INTEGER", "Duration: the time it worked"),
                    _required("reported_at", "TEXT", "DateTime (D-371): its last report"),
                ),
            ),
            Addition(
                "task_change",
                _SHELL_TASK_CHANGES,
                (
                    _required("task", "TEXT", "TaskId"),
                    _required("state", "TEXT", "TaskState"),
                    _optional("kept", "TEXT", "Optional[KeptUnits]"),
                    _optional("restart_reason", "TEXT", "Optional[RestartReason]"),
                    _required("changed_at", "TEXT", "DateTime (D-371): the change"),
                ),
                key=("task",),
            ),
            Addition(
                "notice",
                "D-1059: the notice as list_notices shows it",
                (
                    _required("kind", "TEXT", "NoticeKind"),
                    _optional("text", "TEXT", "Optional[str]: what the notice names"),
                    _required("raised_at", "TEXT", "DateTime (D-371)"),
                    _optional("record", "TEXT", "Optional[RecordId]: its record"),
                    _optional("field", "TEXT", "Optional[FieldOfASequenceId]: the field it names"),
                    _optional(
                        "assignment", "TEXT", "Optional[AssignmentId]: the assignment it names"
                    ),
                ),
            ),
            Addition(
                "notice_read",
                _SHELL_TASK_CHANGES,
                (
                    _required("notice", "TEXT", "NoticeId"),
                    _required("person", "TEXT", "PersonId"),
                ),
                key=("notice",),
            ),
            Addition(
                "run_record",
                "D-1059 and D-370: each record of a heavy run, from which its listed task follows",
                (
                    _required("record", "TEXT", "RecordId"),
                    _required("run", "TEXT", "the run's identifier in Models and datasets"),
                    _required("task", "TEXT", "TaskId: the task that lists the run"),
                    _required("kind", "TEXT", "TaskKind"),
                    _required("author", "TEXT", "PersonId"),
                    _required("made_at", "TEXT", "DateTime (D-371): the record's time"),
                    _optional("state", "TEXT", "Optional[TaskState]: none for a withdrawal"),
                    _required("hardware", "TEXT", "HardwareUse"),
                    _optional("units_total", "INTEGER", "Optional[int]: units to do"),
                    _optional("failure", "TEXT", "Optional[str]: the run's stop reason"),
                    _required("here", "INTEGER", "bool: made on this computer"),
                ),
                key=("record",),
            ),
            Addition(
                "measurement_event",
                "D-1059 and IFR-10: the timing of a model, read by MeasurementLogView",
                (
                    _required("kind", "TEXT", "the record type that the event comes from"),
                    _required("record", "TEXT", "RecordId"),
                    _optional("model", "TEXT", "Optional[ModelId]: the model timed"),
                    _optional("per_1000_media", "INTEGER", "Optional[Duration]: per 1,000 media"),
                    _required("measured_at", "TEXT", "DateTime (D-371): the record's time"),
                ),
            ),
        ),
    }
)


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


KEPT_FOR_COORDINATORS: Final[Mapping[Module, tuple[KeptForCoordinators, ...]]] = MappingProxyType(
    {
        # Members know a habitat by its number alone, and only the coordinators' folder maps the
        # number to its name (D-999).
        Module.FIELD_REGISTER: (KeptForCoordinators("habitat", "name", "D-999"),),
    }
)
