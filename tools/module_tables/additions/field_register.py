"""The columns and tables that the Field register's code keeps beyond its class diagrams.

Entries follow the sorted order of their tables' names, and a second addition of one table
follows the first, since its columns follow the first's.
"""

from typing import Final

from tools.module_tables.additions.shared import (
    RECORD_ORDER,
    Addition,
    KeptForCoordinators,
    flag,
    optional,
    required,
)


def _restore_undo(table: str) -> Addition:
    """Give a table that names a camera the record that last wrote each of its rows."""
    return Addition(
        table,
        "D-674 and D-711: the undo of a camera's restore reads, from the identifier of the "
        "record that last wrote each row naming the camera, whether that record was made "
        "since the restore",
        (optional("record", "TEXT", "RecordId: the shared record that last wrote it"),),
    )


# The Field register's reactions keep the few facts of Media's and Annotation's records that its
# derived columns need, because a reaction reads records and never another module's file (D-1056,
# D-1057). Thirteen tables hold them: card_place, failed_card, known_species, lost_backup_place,
# medium_copy, medium_placement, model_mapping, rule_version, sensitive_sighting, species_guess,
# species_mark, species_naming and species_version. Every row of these follows from records alone,
# so a replay rebuilds each of them.
ADDITIONS: Final[tuple[Addition, ...]] = (
    Addition(
        "camera",
        "D-580 and D-674, with the planner's ruling of 18 November 2026 under D-1114: a "
        "change names the camera's current record as the record it supersedes, and the "
        "undo of a restore needs what the restore replaced",
        (
            optional("record", "TEXT", "RecordId: the shared record that last wrote it"),
            optional("superseded_record", "TEXT", "RecordId: the one that record superseded"),
            optional("last_restore", "TEXT", "CameraRestore: what its undo puts back"),
        ),
    ),
    _restore_undo("camera_event"),
    _restore_undo("camera_spelling"),
    Addition(
        "card_place",
        "card's period (D-668)",
        (
            required("card", "TEXT", "CardId"),
            required("deployment", "TEXT", "DeploymentId"),
            required("period", "TEXT", "Interval[DateTime]: from the visit that put it in"),
            *RECORD_ORDER,
        ),
        key=("card",),
        indexes=(("deployment",),),
    ),
    Addition(
        "contributor",
        "D-228 and UC-35 V5: a change of the contributors records the removal of each earlier "
        "one, which a late record for coordinators must not bring back",
        (optional("removed_at", "TEXT", "Optional[DateTime]: its removal (D-228)"),),
    ),
    Addition(
        "deployment",
        "D-674 and D-711: a restore stands until its undo, which every computer can make",
        (
            optional(
                "standing_restore",
                "TEXT",
                "JSON: what the undo of the standing restore puts back and removes",
            ),
            optional(
                "restore_basis",
                "TEXT",
                "SHA-256: what the restore left, which a later record changes",
            ),
        ),
    ),
    _restore_undo("deployment"),
    Addition(
        "epicollect_entry",
        "D-647 and D-1114: a later import compares Epicollect's typed times under the offset "
        "that placed the imported ones, which no computer can derive after the visit moves",
        (
            optional(
                "imported_utc_offset",
                "INTEGER",
                "Optional[Duration]: the offset that placed the imported times",
            ),
        ),
    ),
    Addition(
        "failed_card",
        "failed card (D-668)",
        (
            required("card", "TEXT", "CardId"),
            required("kind", "TEXT", "CardProblem"),
        ),
        key=("card",),
    ),
    # The register keeps the species that an answer names and drops its other values, since another
    # field may be restricted and its values stay with its readers (D-360, D-955). This table tells
    # a species from any other value, and the species field from any other field, since a value of
    # that field can reach the register before the species' own record (UC-10 E11).
    Addition(
        "known_species",
        "species of the list (D-949)",
        (
            required("species", "TEXT", "FieldValueId: the species, a value of its field"),
            required("field", "TEXT", "ObservationFieldId: the species field"),
            optional("arrived_at", "TEXT", "Optional[DateTime]: when its own record arrived"),
        ),
        key=("species",),
        indexes=(("field",),),
    ),
    Addition(
        "lost_backup_place",
        "lost backup place (D-913)",
        (
            required("backup_place", "TEXT", "BackupPlaceId"),
            required("lost_at", "TEXT", "DateTime (D-371): its first record as lost"),
        ),
        key=("backup_place",),
    ),
    Addition(
        "medium_copy",
        "verified copy (D-913)",
        (
            required("id", "TEXT", "the identifier of Media's VerifiedCopy"),
            required("medium", "TEXT", "MediaId"),
            required("backup_place", "TEXT", "BackupPlaceId"),
            flag("counts", "bool: the copy counts as verified"),
            *RECORD_ORDER,
        ),
        indexes=(("medium",), ("backup_place",)),
    ),
    Addition(
        "medium_placement",
        "medium's placement (D-863, D-949)",
        (
            required("record", "TEXT", "RecordId: the CardMedium record that placed it"),
            required("medium", "TEXT", "MediaId"),
            optional("sequence", "TEXT", "Optional[SequenceId]: its sequence then"),
            required("deployment", "TEXT", "DeploymentId: its deployment then"),
            flag("needs_copy", "bool: its file exists, so a backup must hold it"),
            required("since", "TEXT", "DateTime (D-371): the record's time"),
        ),
        key=("record",),
        indexes=(("medium",), ("sequence",), ("deployment",)),
    ),
    # A mapping of a model names the guesses that its categories made before it, so the register
    # keeps each value that each Model record gave each category (UC-28 V4.2).
    Addition(
        "model_mapping",
        "value of a model's category (D-949)",
        (
            required("record", "TEXT", "RecordId: the Model record that gives it"),
            required("model", "TEXT", "ModelId"),
            required("category", "TEXT", "the category, as the model names it"),
            required("value", "TEXT", "FieldValueId: the value it maps to"),
            required("since", "TEXT", "DateTime (D-371): the record's time"),
            optional("arrived_at", "TEXT", "Optional[DateTime]: NULL while the record waits"),
        ),
        key=("record", "category"),
        indexes=(("model", "category"), ("value",)),
    ),
    Addition(
        "rule_version",
        "counted version of the rule (D-698)",
        (
            required("record", "TEXT", "RecordId: the version's record"),
            required("replaces", "INTEGER", "RuleVersionNumber: the version that it replaces"),
            required("arrived_at", "TEXT", "DateTime: when it arrived and began to rule"),
        ),
        key=("record",),
    ),
    Addition(
        "sensitive_sighting",
        "guess flagged sensitive (D-949)",
        (
            required("sequence", "TEXT", "SequenceId"),
            required("since", "TEXT", "DateTime (D-371): its first such guess"),
        ),
        key=("sequence",),
    ),
    Addition(
        "species_guess",
        "guess of a model's category (D-949)",
        (
            required("model", "TEXT", "ModelId"),
            required("category", "TEXT", "the category, as the model names it"),
            required("sequence", "TEXT", "SequenceId"),
            required("since", "TEXT", "DateTime (D-371): its first such guess"),
        ),
        key=("model", "category", "sequence"),
    ),
    Addition(
        "species_mark",
        "period of a sensitive species (D-949)",
        (
            required("record", "TEXT", "RecordId: the record that marks it"),
            required("species", "TEXT", "FieldValueId"),
            required("starts", "TEXT", "DateTime: that record's arrival"),
            optional("ends", "TEXT", "Optional[DateTime]: the next version's arrival"),
        ),
        key=("record", "species"),
        indexes=(("species",),),
    ),
    Addition(
        "species_naming",
        "species of a sequence (D-949)",
        (
            required("species", "TEXT", "FieldValueId: the species named"),
            required("sequence", "TEXT", "SequenceId"),
            required("mapping", "TEXT", "the Model record and category that give it, or empty"),
            required("named_at", "TEXT", "DateTime (D-371): its answer or guess, for its photos"),
            required("held_from", "TEXT", "DateTime: from when it names the species"),
            optional("held_until", "TEXT", "Optional[DateTime]: when another mapping arrived"),
            optional("protects_from", "TEXT", "Optional[DateTime]: NULL while it protects nothing"),
        ),
        key=("species", "sequence", "mapping"),
        indexes=(("sequence",), ("protects_from",)),
    ),
    Addition(
        "species_version",
        "later version of a species (D-370)",
        (
            required("record", "TEXT", "RecordId: the version's record"),
            required("species", "TEXT", "FieldValueId: the species that it changes"),
            required("supersedes", "TEXT", "RecordId: the version that it replaces"),
            required("replaced_by", "TEXT", "JSON: every species that replaced it so far"),
            optional("merged_into", "TEXT", "Optional[FieldValueId]: the one that a merge adds"),
            required("arrived_at", "TEXT", "DateTime: when it arrived"),
        ),
        key=("record",),
        indexes=(("species",), ("merged_into",)),
    ),
    Addition(
        "survey",
        "D-580 and D-674, with the planner's ruling of 18 November 2026 under D-1114: a change "
        "names the survey's current record as the record it supersedes, and the undo of a "
        "restore needs what the restore replaced",
        (
            optional("record", "TEXT", "RecordId: the shared record that last wrote it"),
            optional("superseded_record", "TEXT", "RecordId: the one that record superseded"),
            optional("last_restore", "TEXT", "SurveyRestore: what its undo puts back"),
        ),
    ),
    # Her own computer shows the whole of a waiting record, and the arrival of a record that a
    # person who is no coordinator signed gives the design alone. This table tells the register
    # whether the wait gave more, so that only then the subscriber replays.
    Addition(
        "survey_beyond_design",
        "change beyond a design (D-606)",
        (required("record", "TEXT", "RecordId: the survey's record that waits"),),
        key=("record",),
    ),
    Addition(
        "visit",
        "D-371 and D-1114: who confirmed the visit's last change and when, from the author and "
        "time of that record (UC-13 V14 step 5)",
        (
            optional("changed_by", "TEXT", "Optional[PersonId]: who confirmed the last change"),
            optional("changed_at", "TEXT", "Optional[DateTime]: when she confirmed it"),
        ),
    ),
)


# Members know a habitat by its number alone, and only the coordinators' folder maps the number
# to its name (D-999).
KEPT_FOR_COORDINATORS: Final[tuple[KeptForCoordinators, ...]] = (
    KeptForCoordinators("habitat", "name", "D-999"),
)
