"""The tables of the SQLite file that only the Field register writes (D-1057).

The file holds one table per entity class of the module's class diagrams, a column per
attribute, and each link as the diagrams' notes say; the rules are those of
tools/module_tables/rules.py. tools/module_tables writes this file from the class
diagrams, so a change goes into the design, and the command runs again.

The Field register maps its rows with Peewee (D-1050, D-1087), so each table has a row model.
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
    module=Module.FIELD_REGISTER,
    statements=(
        (
            'CREATE TABLE "camera" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the Camera\n'
            '  "identifier" TEXT NOT NULL, -- str\n'
            '  "serial_number" TEXT, -- Optional[str]\n'
            '  "comment" TEXT, -- Optional[str]\n'
            '  "state" TEXT NOT NULL, -- CameraState\n'
            '  "deleted_at" TEXT, -- Optional[DateTime]\n'
            '  "organisation" TEXT NOT NULL, -- OrganisationId\n'
            '  "camera_make" TEXT, -- A37: CameraMake\n'
            '  "camera_model" TEXT, -- A38: CameraModel\n'
            '  "owner" TEXT, -- A40: Owner\n'
            '  "record" TEXT, -- RecordId: the shared record that last wrote it\n'
            '  "superseded_record" TEXT, -- RecordId: the one that record superseded\n'
            '  "last_restore" TEXT -- CameraRestore: what its undo puts back\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "camera_event" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the CameraEvent\n'
            '  "kind" TEXT NOT NULL, -- CameraEventKind\n'
            '  "date" TEXT NOT NULL, -- date\n'
            '  "last_verified_working" TEXT, -- Optional[date]\n'
            '  "reason" TEXT, -- Optional[str]\n'
            '  "visit" TEXT, -- A252: Visit\n'
            '  "camera" TEXT NOT NULL, -- A35: Camera\n'
            '  "corrected" TEXT, -- A36: CameraEvent\n'
            '  "record" TEXT -- RecordId: the shared record that last wrote it\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "camera_make" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the CameraMake\n'
            '  "name" TEXT NOT NULL, -- str\n'
            '  "organisation" TEXT NOT NULL -- OrganisationId\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "camera_model" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the CameraModel\n'
            '  "name" TEXT NOT NULL, -- str\n'
            '  "camera_make" TEXT NOT NULL -- A39: CameraMake\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "camera_spelling" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the CameraSpelling\n'
            '  "text" TEXT NOT NULL, -- str\n'
            '  "camera" TEXT NOT NULL, -- A41: Camera\n'
            '  "record" TEXT -- RecordId: the shared record that last wrote it\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "carcass" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the Carcass\n'
            '  "supplied" INTEGER NOT NULL\n'
            '    CHECK ("supplied" IN (0, 1)), -- bool\n'
            '  "animal" TEXT, -- Optional[str]\n'
            '  "weight" REAL, -- Optional[float]\n'
            '  "state" TEXT, -- Optional[str]\n'
            '  "visit" TEXT NOT NULL -- A48: Visit\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "card_place" (\n'
            '  "card" TEXT NOT NULL PRIMARY KEY, -- CardId\n'
            '  "deployment" TEXT NOT NULL, -- DeploymentId\n'
            '  "period" TEXT NOT NULL, -- Interval[DateTime]: from the visit that put it in\n'
            '  "recorded_at" TEXT NOT NULL, -- DateTime (D-371): its latest record\n'
            '  "record" TEXT NOT NULL -- RecordId: that record, which breaks a tie of times\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "contributor" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the Contributor\n'
            '  "name" TEXT, -- Optional[str]\n'
            '  "role" TEXT NOT NULL, -- str\n'
            '  "kind" TEXT NOT NULL, -- ContributorKind\n'
            '  "member" TEXT, -- Optional[PersonId]\n'
            '  "survey" TEXT NOT NULL, -- A52: Survey\n'
            '  "removed_at" TEXT -- Optional[DateTime]: its removal (D-228)\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "control_photo" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the ControlPhoto\n'
            '  "camera_time" TEXT, -- Optional[DateTime]\n'
            '  "real_time" TEXT, -- Optional[DateTime]\n'
            '  "clock_offset" INTEGER, -- Optional[Duration]\n'
            '  "source" TEXT NOT NULL, -- ControlPhotoSource\n'
            '  "medium" TEXT, -- Optional[MediaId]\n'
            '  "visit" TEXT NOT NULL -- A49: Visit\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "deployment" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the Deployment\n'
            '  "code" TEXT NOT NULL, -- str\n'
            '  "period" TEXT NOT NULL, -- Interval[DateTime]\n'
            '  "utc_offset" INTEGER NOT NULL, -- Duration\n'
            '  "camera_delay" INTEGER, -- Optional[Duration]\n'
            '  "capture_setting" TEXT, -- Optional[str]\n'
            '  "camera_height" REAL, -- Optional[float]\n'
            '  "camera_tilt" REAL, -- Optional[float]\n'
            '  "camera_heading" REAL, -- Optional[float]\n'
            '  "detection_distance" REAL, -- Optional[float]\n'
            '  "angle_of_view_degrees" REAL, -- Optional[float]\n'
            '  "marked_area_square_metres" REAL, -- Optional[float]\n'
            '  "setup_by" TEXT, -- Optional[str]\n'
            '  "no_media_reason" TEXT, -- Optional[str]\n'
            '  "state" TEXT NOT NULL, -- DeploymentState\n'
            '  "end_cause" TEXT, -- Optional[EndCause]\n'
            '  "trap_nights" INTEGER NOT NULL, -- int\n'
            '  "covered_trap_nights" INTEGER NOT NULL, -- int\n'
            '  "feature_type" TEXT, -- Optional[FeatureType]\n'
            '  "bait_use" INTEGER NOT NULL\n'
            '    CHECK ("bait_use" IN (0, 1)), -- bool\n'
            '  "timestamp_issues" INTEGER NOT NULL\n'
            '    CHECK ("timestamp_issues" IN (0, 1)), -- bool\n'
            '  "deleted_at" TEXT, -- Optional[DateTime]\n'
            '  "camera" TEXT NOT NULL, -- A1: Camera\n'
            '  "starting_visit" TEXT, -- A191: Visit\n'
            '  "ending_event" TEXT, -- A253: CameraEvent\n'
            '  "station" TEXT NOT NULL, -- A31: Station\n'
            '  "previous" TEXT, -- A34: Deployment\n'
            "  -- JSON: what the undo of the standing restore puts back and removes\n"
            '  "standing_restore" TEXT,\n'
            "  -- SHA-256: what the restore left, which a later record changes\n"
            '  "restore_basis" TEXT,\n'
            '  "record" TEXT -- RecordId: the shared record that last wrote it\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "epicollect_connection" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the EpicollectConnection\n'
            '  "project_name" TEXT NOT NULL, -- str\n'
            '  "state" TEXT NOT NULL, -- ConnectionState\n'
            '  "organisation" TEXT NOT NULL -- OrganisationId\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "epicollect_entry" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the EpicollectEntry\n'
            '  "identifier" TEXT NOT NULL, -- str\n'
            '  "created_at" TEXT NOT NULL, -- DateTime\n'
            '  "uploaded_at" TEXT NOT NULL, -- DateTime\n'
            '  "imported_at" TEXT NOT NULL, -- DateTime\n'
            '  "no_longer_in_epicollect" INTEGER NOT NULL\n'
            '    CHECK ("no_longer_in_epicollect" IN (0, 1)), -- bool\n'
            '  "station_name" TEXT NOT NULL, -- str\n'
            '  "gps_reading" TEXT, -- Optional[Position]\n'
            '  "altitude_metres" REAL, -- Optional[float]\n'
            '  "imported_by" TEXT NOT NULL, -- PersonId\n'
            '  "imported_moment" TEXT, -- Optional[DateTime]\n'
            '  "imported_action" TEXT, -- Optional[VisitAction]\n'
            '  "imported_camera_on" INTEGER\n'
            '    CHECK ("imported_camera_on" IN (0, 1)), -- Optional[bool]\n'
            '  "imported_clock_found_wrong" INTEGER\n'
            '    CHECK ("imported_clock_found_wrong" IN (0, 1)), -- Optional[bool]\n'
            '  "imported_camera_time_before_correction" TEXT, -- Optional[DateTime]\n'
            '  "imported_camera" TEXT, -- Optional[str]\n'
            '  "visit" TEXT NOT NULL, -- A192: Visit\n'
            "  -- Optional[Duration]: the offset that placed the imported times\n"
            '  "imported_utc_offset" INTEGER\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "failed_card" (\n'
            '  "card" TEXT NOT NULL PRIMARY KEY, -- CardId\n'
            '  "kind" TEXT NOT NULL -- CardProblem\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "habitat" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the Habitat\n'
            '  "number" INTEGER NOT NULL, -- int\n'
            '  "name" TEXT, -- str, kept for coordinators (D-999)\n'
            '  "organisation" TEXT NOT NULL -- OrganisationId\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "kept_answer" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the KeptAnswer\n'
            '  "question" TEXT NOT NULL, -- str\n'
            '  "text" TEXT, -- Optional[str]\n'
            '  "recording" TEXT, -- Optional[Fingerprint]\n'
            '  "file_state" TEXT NOT NULL, -- FileState\n'
            '  "file_state_since" TEXT, -- Optional[DateTime]\n'
            '  "visit" TEXT NOT NULL -- A51: Visit\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "known_species" (\n'
            "  -- FieldValueId: the species, a value of its field\n"
            '  "species" TEXT NOT NULL PRIMARY KEY,\n'
            '  "field" TEXT NOT NULL, -- ObservationFieldId: the species field\n'
            '  "arrived_at" TEXT -- Optional[DateTime]: when its own record arrived\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "locality" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the Locality\n'
            '  "number" INTEGER NOT NULL, -- int\n'
            '  "name" TEXT NOT NULL, -- str\n'
            '  "organisation" TEXT NOT NULL -- OrganisationId\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "lost_backup_place" (\n'
            '  "backup_place" TEXT NOT NULL PRIMARY KEY, -- BackupPlaceId\n'
            '  "lost_at" TEXT NOT NULL -- DateTime (D-371): its first record as lost\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "mapped_question" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the MappedQuestion\n'
            '  "question" TEXT NOT NULL, -- str\n'
            '  "meaning" TEXT NOT NULL, -- QuestionMeaning\n'
            '  "organisation" TEXT NOT NULL -- OrganisationId\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "medium_copy" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of Media\'s VerifiedCopy\n'
            '  "medium" TEXT NOT NULL, -- MediaId\n'
            '  "backup_place" TEXT NOT NULL, -- BackupPlaceId\n'
            '  "counts" INTEGER NOT NULL\n'
            '    CHECK ("counts" IN (0, 1)), -- bool: the copy counts as verified\n'
            '  "recorded_at" TEXT NOT NULL, -- DateTime (D-371): its latest record\n'
            '  "record" TEXT NOT NULL -- RecordId: that record, which breaks a tie of times\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "medium_placement" (\n'
            "  -- RecordId: the CardMedium record that placed it\n"
            '  "record" TEXT NOT NULL PRIMARY KEY,\n'
            '  "medium" TEXT NOT NULL, -- MediaId\n'
            '  "sequence" TEXT, -- Optional[SequenceId]: its sequence then\n'
            '  "deployment" TEXT NOT NULL, -- DeploymentId: its deployment then\n'
            "  -- bool: its file exists, so a backup must hold it\n"
            '  "needs_copy" INTEGER NOT NULL\n'
            '    CHECK ("needs_copy" IN (0, 1)),\n'
            '  "since" TEXT NOT NULL -- DateTime (D-371): the record\'s time\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "memory_card" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the MemoryCard\n'
            '  "identifier" TEXT NOT NULL, -- str\n'
            '  "organisation" TEXT NOT NULL -- OrganisationId\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "model_mapping" (\n'
            '  "record" TEXT NOT NULL, -- RecordId: the Model record that gives it\n'
            '  "model" TEXT NOT NULL, -- ModelId\n'
            '  "category" TEXT NOT NULL, -- the category, as the model names it\n'
            '  "value" TEXT NOT NULL, -- FieldValueId: the value it maps to\n'
            '  "since" TEXT NOT NULL, -- DateTime (D-371): the record\'s time\n'
            '  "arrived_at" TEXT, -- Optional[DateTime]: NULL while the record waits\n'
            '  PRIMARY KEY ("record", "category")\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "owner" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the Owner\n'
            '  "name" TEXT NOT NULL, -- str\n'
            '  "code" TEXT NOT NULL, -- str\n'
            '  "organisation" TEXT NOT NULL -- OrganisationId\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "period_without_work" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the PeriodWithoutWork\n'
            '  "period" TEXT NOT NULL, -- Interval[DateTime]\n'
            '  "origin" TEXT NOT NULL, -- PeriodOrigin\n'
            '  "reason" TEXT, -- Optional[str]\n'
            '  "nights" INTEGER NOT NULL, -- int\n'
            '  "deployment" TEXT NOT NULL, -- A45: Deployment\n'
            '  "found_at" TEXT -- A46: Visit\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "purpose" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the Purpose\n'
            '  "name" TEXT NOT NULL, -- str\n'
            '  "organisation" TEXT NOT NULL -- OrganisationId\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "purpose_visits" (\n'
            '  "purpose" TEXT NOT NULL, -- A47: Purpose\n'
            '  "visit" TEXT NOT NULL, -- A47: Visit\n'
            '  PRIMARY KEY ("purpose", "visit")\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "rule_version" (\n'
            '  "record" TEXT NOT NULL PRIMARY KEY, -- RecordId: the version\'s record\n'
            "  -- RuleVersionNumber: the version that it replaces\n"
            '  "replaces" INTEGER NOT NULL,\n'
            '  "arrived_at" TEXT NOT NULL -- DateTime: when it arrived and began to rule\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "sensitive_sighting" (\n'
            '  "sequence" TEXT NOT NULL PRIMARY KEY, -- SequenceId\n'
            '  "since" TEXT NOT NULL -- DateTime (D-371): its first such guess\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "species_guess" (\n'
            '  "model" TEXT NOT NULL, -- ModelId\n'
            '  "category" TEXT NOT NULL, -- the category, as the model names it\n'
            '  "sequence" TEXT NOT NULL, -- SequenceId\n'
            '  "since" TEXT NOT NULL, -- DateTime (D-371): its first such guess\n'
            '  PRIMARY KEY ("model", "category", "sequence")\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "species_mark" (\n'
            '  "record" TEXT NOT NULL, -- RecordId: the record that marks it\n'
            '  "species" TEXT NOT NULL, -- FieldValueId\n'
            '  "starts" TEXT NOT NULL, -- DateTime: that record\'s arrival\n'
            '  "ends" TEXT, -- Optional[DateTime]: the next version\'s arrival\n'
            '  PRIMARY KEY ("record", "species")\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "species_naming" (\n'
            '  "species" TEXT NOT NULL, -- FieldValueId: the species named\n'
            '  "sequence" TEXT NOT NULL, -- SequenceId\n'
            "  -- the Model record and category that give it, or empty\n"
            '  "mapping" TEXT NOT NULL,\n'
            "  -- DateTime (D-371): its answer or guess, for its photos\n"
            '  "named_at" TEXT NOT NULL,\n'
            '  "held_from" TEXT NOT NULL, -- DateTime: from when it names the species\n'
            '  "held_until" TEXT, -- Optional[DateTime]: when another mapping arrived\n'
            '  "protects_from" TEXT, -- Optional[DateTime]: NULL while it protects nothing\n'
            '  PRIMARY KEY ("species", "sequence", "mapping")\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "species_version" (\n'
            '  "record" TEXT NOT NULL PRIMARY KEY, -- RecordId: the version\'s record\n'
            '  "species" TEXT NOT NULL, -- FieldValueId: the species that it changes\n'
            '  "supersedes" TEXT NOT NULL, -- RecordId: the version that it replaces\n'
            '  "replaced_by" TEXT NOT NULL, -- JSON: every species that replaced it so far\n'
            '  "merged_into" TEXT, -- Optional[FieldValueId]: the one that a merge adds\n'
            '  "arrived_at" TEXT NOT NULL -- DateTime: when it arrived\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "station" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the Station\n'
            '  "code" TEXT NOT NULL, -- str\n'
            '  "location_name" TEXT, -- Optional[str]\n'
            '  "position" TEXT, -- Optional[Position]\n'
            '  "generalised_position" TEXT, -- Optional[Position]\n'
            '  "altitude_metres" REAL, -- Optional[float]\n'
            '  "height_band" TEXT, -- Optional[str]\n'
            '  "distance_to_nearest_road_metres" REAL, -- Optional[float]\n'
            '  "distance_to_nearest_settlement_metres" REAL, -- Optional[float]\n'
            '  "protected_since" TEXT, -- Optional[DateTime]\n'
            '  "random_code" TEXT, -- Optional[str]\n'
            '  "organisation" TEXT NOT NULL, -- OrganisationId\n'
            '  "locality" TEXT, -- A32: Locality\n'
            '  "habitat" TEXT -- A33: Habitat\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "survey" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the Survey\n'
            '  "name" TEXT NOT NULL, -- str\n'
            '  "code" TEXT NOT NULL, -- str\n'
            '  "period" TEXT NOT NULL, -- Interval[date]\n'
            '  "sampling_design" TEXT, -- Optional[SamplingDesign]\n'
            '  "area" TEXT, -- Optional[Extent]\n'
            '  "generalised_area" TEXT, -- Optional[Extent]\n'
            '  "trap_nights" INTEGER NOT NULL, -- int\n'
            '  "deleted_at" TEXT, -- Optional[DateTime]\n'
            '  "organisation" TEXT NOT NULL, -- OrganisationId\n'
            '  "record" TEXT, -- RecordId: the shared record that last wrote it\n'
            '  "superseded_record" TEXT, -- RecordId: the one that record superseded\n'
            '  "last_restore" TEXT -- SurveyRestore: what its undo puts back\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "survey_beyond_design" (\n'
            '  "record" TEXT NOT NULL PRIMARY KEY -- RecordId: the survey\'s record that waits\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "survey_deployments" (\n'
            '  "survey" TEXT NOT NULL, -- A2: Survey\n'
            '  "deployment" TEXT NOT NULL, -- A2: Deployment\n'
            '  PRIMARY KEY ("survey", "deployment")\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "visit" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the Visit\n'
            '  "moment" TEXT NOT NULL, -- DateTime\n'
            '  "action" TEXT NOT NULL, -- VisitAction\n'
            '  "camera_found" INTEGER NOT NULL\n'
            '    CHECK ("camera_found" IN (0, 1)), -- bool\n'
            '  "camera_on" INTEGER\n'
            '    CHECK ("camera_on" IN (0, 1)), -- Optional[bool]\n'
            '  "photo_dates" TEXT, -- Optional[Interval[date]]\n'
            '  "clock_found_wrong" INTEGER\n'
            '    CHECK ("clock_found_wrong" IN (0, 1)), -- Optional[bool]\n'
            '  "camera_time_before_correction" TEXT, -- Optional[DateTime]\n'
            '  "added_by_hand" INTEGER NOT NULL\n'
            '    CHECK ("added_by_hand" IN (0, 1)), -- bool\n'
            '  "clock_disagrees" INTEGER NOT NULL\n'
            '    CHECK ("clock_disagrees" IN (0, 1)), -- bool\n'
            '  "clock_offset_on_arrival" INTEGER, -- Optional[Duration]\n'
            '  "card_taken_out" TEXT, -- Optional[CardId]\n'
            '  "card_put_in" TEXT, -- Optional[CardId]\n'
            '  "deployment" TEXT NOT NULL, -- A42: Deployment\n'
            '  "changed_by" TEXT, -- Optional[PersonId]: who confirmed the last change\n'
            '  "changed_at" TEXT -- Optional[DateTime]: when she confirmed it\n'
            ") STRICT"
        ),
        ('CREATE INDEX "camera_by_camera_make"\n  ON "camera" ("camera_make")'),
        ('CREATE INDEX "camera_by_camera_model"\n  ON "camera" ("camera_model")'),
        ('CREATE INDEX "camera_by_owner"\n  ON "camera" ("owner")'),
        ('CREATE INDEX "camera_event_by_camera"\n  ON "camera_event" ("camera")'),
        ('CREATE INDEX "camera_event_by_corrected"\n  ON "camera_event" ("corrected")'),
        ('CREATE INDEX "camera_event_by_visit"\n  ON "camera_event" ("visit")'),
        ('CREATE INDEX "camera_make_by_name"\n  ON "camera_make" ("name")'),
        ('CREATE INDEX "camera_model_by_camera_make"\n  ON "camera_model" ("camera_make")'),
        ('CREATE INDEX "camera_model_by_name"\n  ON "camera_model" ("name")'),
        ('CREATE INDEX "camera_spelling_by_camera"\n  ON "camera_spelling" ("camera")'),
        ('CREATE INDEX "camera_spelling_by_text"\n  ON "camera_spelling" ("text")'),
        ('CREATE INDEX "carcass_by_visit"\n  ON "carcass" ("visit")'),
        ('CREATE INDEX "card_place_by_deployment"\n  ON "card_place" ("deployment")'),
        ('CREATE INDEX "contributor_by_survey"\n  ON "contributor" ("survey")'),
        ('CREATE INDEX "control_photo_by_visit"\n  ON "control_photo" ("visit")'),
        ('CREATE INDEX "deployment_by_camera"\n  ON "deployment" ("camera")'),
        ('CREATE INDEX "deployment_by_ending_event"\n  ON "deployment" ("ending_event")'),
        ('CREATE INDEX "deployment_by_previous"\n  ON "deployment" ("previous")'),
        ('CREATE INDEX "deployment_by_starting_visit"\n  ON "deployment" ("starting_visit")'),
        ('CREATE INDEX "deployment_by_station"\n  ON "deployment" ("station")'),
        ('CREATE INDEX "epicollect_entry_by_visit"\n  ON "epicollect_entry" ("visit")'),
        ('CREATE INDEX "habitat_by_name"\n  ON "habitat" ("name")'),
        ('CREATE INDEX "kept_answer_by_visit"\n  ON "kept_answer" ("visit")'),
        ('CREATE INDEX "known_species_by_field"\n  ON "known_species" ("field")'),
        ('CREATE INDEX "medium_copy_by_backup_place"\n  ON "medium_copy" ("backup_place")'),
        ('CREATE INDEX "medium_copy_by_medium"\n  ON "medium_copy" ("medium")'),
        ('CREATE INDEX "medium_placement_by_deployment"\n  ON "medium_placement" ("deployment")'),
        ('CREATE INDEX "medium_placement_by_medium"\n  ON "medium_placement" ("medium")'),
        ('CREATE INDEX "medium_placement_by_sequence"\n  ON "medium_placement" ("sequence")'),
        (
            'CREATE INDEX "model_mapping_by_model_category"\n'
            '  ON "model_mapping" ("model", "category")'
        ),
        ('CREATE INDEX "model_mapping_by_value"\n  ON "model_mapping" ("value")'),
        ('CREATE INDEX "owner_by_name"\n  ON "owner" ("name")'),
        (
            'CREATE INDEX "period_without_work_by_deployment"\n'
            '  ON "period_without_work" ("deployment")'
        ),
        ('CREATE INDEX "period_without_work_by_found_at"\n  ON "period_without_work" ("found_at")'),
        ('CREATE INDEX "purpose_by_name"\n  ON "purpose" ("name")'),
        ('CREATE INDEX "purpose_visits_by_visit"\n  ON "purpose_visits" ("visit")'),
        ('CREATE INDEX "species_mark_by_species"\n  ON "species_mark" ("species")'),
        ('CREATE INDEX "species_naming_by_protects_from"\n  ON "species_naming" ("protects_from")'),
        ('CREATE INDEX "species_naming_by_sequence"\n  ON "species_naming" ("sequence")'),
        ('CREATE INDEX "species_version_by_merged_into"\n  ON "species_version" ("merged_into")'),
        ('CREATE INDEX "species_version_by_species"\n  ON "species_version" ("species")'),
        ('CREATE INDEX "station_by_habitat"\n  ON "station" ("habitat")'),
        ('CREATE INDEX "station_by_locality"\n  ON "station" ("locality")'),
        (
            'CREATE INDEX "survey_deployments_by_deployment"\n'
            '  ON "survey_deployments" ("deployment")'
        ),
        ('CREATE INDEX "visit_by_deployment"\n  ON "visit" ("deployment")'),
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


class CameraRow(peewee.Model):
    """One row of the table camera, which keeps one Camera."""

    id = peewee.TextField(primary_key=True)
    identifier = peewee.TextField()
    serial_number = peewee.TextField(null=True)
    comment = peewee.TextField(null=True)
    state = peewee.TextField()
    deleted_at = peewee.TextField(null=True)
    organisation = peewee.TextField()
    camera_make = peewee.TextField(null=True)
    camera_model = peewee.TextField(null=True)
    owner = peewee.TextField(null=True)
    record = peewee.TextField(null=True)
    superseded_record = peewee.TextField(null=True)
    last_restore = peewee.TextField(null=True)

    class Meta:
        """The table that the model maps."""

        table_name = "camera"


class CameraEventRow(peewee.Model):
    """One row of the table camera_event, which keeps one CameraEvent."""

    id = peewee.TextField(primary_key=True)
    kind = peewee.TextField()
    date = peewee.TextField()
    last_verified_working = peewee.TextField(null=True)
    reason = peewee.TextField(null=True)
    visit = peewee.TextField(null=True)
    camera = peewee.TextField()
    corrected = peewee.TextField(null=True)
    record = peewee.TextField(null=True)

    class Meta:
        """The table that the model maps."""

        table_name = "camera_event"


class CameraMakeRow(peewee.Model):
    """One row of the table camera_make, which keeps one CameraMake."""

    id = peewee.TextField(primary_key=True)
    name = peewee.TextField()
    organisation = peewee.TextField()

    class Meta:
        """The table that the model maps."""

        table_name = "camera_make"


class CameraModelRow(peewee.Model):
    """One row of the table camera_model, which keeps one CameraModel."""

    id = peewee.TextField(primary_key=True)
    name = peewee.TextField()
    camera_make = peewee.TextField()

    class Meta:
        """The table that the model maps."""

        table_name = "camera_model"


class CameraSpellingRow(peewee.Model):
    """One row of the table camera_spelling, which keeps one CameraSpelling."""

    id = peewee.TextField(primary_key=True)
    text = peewee.TextField()
    camera = peewee.TextField()
    record = peewee.TextField(null=True)

    class Meta:
        """The table that the model maps."""

        table_name = "camera_spelling"


class CarcassRow(peewee.Model):
    """One row of the table carcass, which keeps one Carcass."""

    id = peewee.TextField(primary_key=True)
    supplied = peewee.BooleanField()
    animal = peewee.TextField(null=True)
    weight = peewee.FloatField(null=True)
    state = peewee.TextField(null=True)
    visit = peewee.TextField()

    class Meta:
        """The table that the model maps."""

        table_name = "carcass"


class CardPlaceRow(peewee.Model):
    """One row of the table card_place, which keeps one card's period (D-668)."""

    card = peewee.TextField(primary_key=True)
    deployment = peewee.TextField()
    period = peewee.TextField()
    recorded_at = peewee.TextField()
    record = peewee.TextField()

    class Meta:
        """The table that the model maps."""

        table_name = "card_place"


class ContributorRow(peewee.Model):
    """One row of the table contributor, which keeps one Contributor."""

    id = peewee.TextField(primary_key=True)
    name = peewee.TextField(null=True)
    role = peewee.TextField()
    kind = peewee.TextField()
    member = peewee.TextField(null=True)
    survey = peewee.TextField()
    removed_at = peewee.TextField(null=True)

    class Meta:
        """The table that the model maps."""

        table_name = "contributor"


class ControlPhotoRow(peewee.Model):
    """One row of the table control_photo, which keeps one ControlPhoto."""

    id = peewee.TextField(primary_key=True)
    camera_time = peewee.TextField(null=True)
    real_time = peewee.TextField(null=True)
    clock_offset = peewee.IntegerField(null=True)
    source = peewee.TextField()
    medium = peewee.TextField(null=True)
    visit = peewee.TextField()

    class Meta:
        """The table that the model maps."""

        table_name = "control_photo"


class DeploymentRow(peewee.Model):
    """One row of the table deployment, which keeps one Deployment."""

    id = peewee.TextField(primary_key=True)
    code = peewee.TextField()
    period = peewee.TextField()
    utc_offset = peewee.IntegerField()
    camera_delay = peewee.IntegerField(null=True)
    capture_setting = peewee.TextField(null=True)
    camera_height = peewee.FloatField(null=True)
    camera_tilt = peewee.FloatField(null=True)
    camera_heading = peewee.FloatField(null=True)
    detection_distance = peewee.FloatField(null=True)
    angle_of_view_degrees = peewee.FloatField(null=True)
    marked_area_square_metres = peewee.FloatField(null=True)
    setup_by = peewee.TextField(null=True)
    no_media_reason = peewee.TextField(null=True)
    state = peewee.TextField()
    end_cause = peewee.TextField(null=True)
    trap_nights = peewee.IntegerField()
    covered_trap_nights = peewee.IntegerField()
    feature_type = peewee.TextField(null=True)
    bait_use = peewee.BooleanField()
    timestamp_issues = peewee.BooleanField()
    deleted_at = peewee.TextField(null=True)
    camera = peewee.TextField()
    starting_visit = peewee.TextField(null=True)
    ending_event = peewee.TextField(null=True)
    station = peewee.TextField()
    previous = peewee.TextField(null=True)
    standing_restore = peewee.TextField(null=True)
    restore_basis = peewee.TextField(null=True)
    record = peewee.TextField(null=True)

    class Meta:
        """The table that the model maps."""

        table_name = "deployment"


class EpicollectConnectionRow(peewee.Model):
    """One row of the table epicollect_connection, which keeps one EpicollectConnection."""

    id = peewee.TextField(primary_key=True)
    project_name = peewee.TextField()
    state = peewee.TextField()
    organisation = peewee.TextField()

    class Meta:
        """The table that the model maps."""

        table_name = "epicollect_connection"


class EpicollectEntryRow(peewee.Model):
    """One row of the table epicollect_entry, which keeps one EpicollectEntry."""

    id = peewee.TextField(primary_key=True)
    identifier = peewee.TextField()
    created_at = peewee.TextField()
    uploaded_at = peewee.TextField()
    imported_at = peewee.TextField()
    no_longer_in_epicollect = peewee.BooleanField()
    station_name = peewee.TextField()
    gps_reading = peewee.TextField(null=True)
    altitude_metres = peewee.FloatField(null=True)
    imported_by = peewee.TextField()
    imported_moment = peewee.TextField(null=True)
    imported_action = peewee.TextField(null=True)
    imported_camera_on = peewee.BooleanField(null=True)
    imported_clock_found_wrong = peewee.BooleanField(null=True)
    imported_camera_time_before_correction = peewee.TextField(null=True)
    imported_camera = peewee.TextField(null=True)
    visit = peewee.TextField()
    imported_utc_offset = peewee.IntegerField(null=True)

    class Meta:
        """The table that the model maps."""

        table_name = "epicollect_entry"


class FailedCardRow(peewee.Model):
    """One row of the table failed_card, which keeps one failed card (D-668)."""

    card = peewee.TextField(primary_key=True)
    kind = peewee.TextField()

    class Meta:
        """The table that the model maps."""

        table_name = "failed_card"


class HabitatRow(peewee.Model):
    """One row of the table habitat, which keeps one Habitat."""

    id = peewee.TextField(primary_key=True)
    number = peewee.IntegerField()
    name = peewee.TextField(null=True)
    organisation = peewee.TextField()

    class Meta:
        """The table that the model maps."""

        table_name = "habitat"


class KeptAnswerRow(peewee.Model):
    """One row of the table kept_answer, which keeps one KeptAnswer."""

    id = peewee.TextField(primary_key=True)
    question = peewee.TextField()
    text = peewee.TextField(null=True)
    recording = peewee.TextField(null=True)
    file_state = peewee.TextField()
    file_state_since = peewee.TextField(null=True)
    visit = peewee.TextField()

    class Meta:
        """The table that the model maps."""

        table_name = "kept_answer"


class KnownSpeciesRow(peewee.Model):
    """One row of the table known_species, which keeps one species of the list (D-949)."""

    species = peewee.TextField(primary_key=True)
    field = peewee.TextField()
    arrived_at = peewee.TextField(null=True)

    class Meta:
        """The table that the model maps."""

        table_name = "known_species"


class LocalityRow(peewee.Model):
    """One row of the table locality, which keeps one Locality."""

    id = peewee.TextField(primary_key=True)
    number = peewee.IntegerField()
    name = peewee.TextField()
    organisation = peewee.TextField()

    class Meta:
        """The table that the model maps."""

        table_name = "locality"


class LostBackupPlaceRow(peewee.Model):
    """One row of the table lost_backup_place, which keeps one lost backup place (D-913)."""

    backup_place = peewee.TextField(primary_key=True)
    lost_at = peewee.TextField()

    class Meta:
        """The table that the model maps."""

        table_name = "lost_backup_place"


class MappedQuestionRow(peewee.Model):
    """One row of the table mapped_question, which keeps one MappedQuestion."""

    id = peewee.TextField(primary_key=True)
    question = peewee.TextField()
    meaning = peewee.TextField()
    organisation = peewee.TextField()

    class Meta:
        """The table that the model maps."""

        table_name = "mapped_question"


class MediumCopyRow(peewee.Model):
    """One row of the table medium_copy, which keeps one verified copy (D-913)."""

    id = peewee.TextField(primary_key=True)
    medium = peewee.TextField()
    backup_place = peewee.TextField()
    counts = peewee.BooleanField()
    recorded_at = peewee.TextField()
    record = peewee.TextField()

    class Meta:
        """The table that the model maps."""

        table_name = "medium_copy"


class MediumPlacementRow(peewee.Model):
    """One row of the table medium_placement, which keeps one medium's placement (D-863, D-949)."""

    record = peewee.TextField(primary_key=True)
    medium = peewee.TextField()
    sequence = peewee.TextField(null=True)
    deployment = peewee.TextField()
    needs_copy = peewee.BooleanField()
    since = peewee.TextField()

    class Meta:
        """The table that the model maps."""

        table_name = "medium_placement"


class MemoryCardRow(peewee.Model):
    """One row of the table memory_card, which keeps one MemoryCard."""

    id = peewee.TextField(primary_key=True)
    identifier = peewee.TextField()
    organisation = peewee.TextField()

    class Meta:
        """The table that the model maps."""

        table_name = "memory_card"


class ModelMappingRow(peewee.Model):
    """One row of the table model_mapping, which keeps one value of a model's category (D-949)."""

    record = peewee.TextField()
    model = peewee.TextField()
    category = peewee.TextField()
    value = peewee.TextField()
    since = peewee.TextField()
    arrived_at = peewee.TextField(null=True)

    class Meta:
        """The table that the model maps."""

        table_name = "model_mapping"
        primary_key = peewee.CompositeKey("record", "category")


class OwnerRow(peewee.Model):
    """One row of the table owner, which keeps one Owner."""

    id = peewee.TextField(primary_key=True)
    name = peewee.TextField()
    code = peewee.TextField()
    organisation = peewee.TextField()

    class Meta:
        """The table that the model maps."""

        table_name = "owner"


class PeriodWithoutWorkRow(peewee.Model):
    """One row of the table period_without_work, which keeps one PeriodWithoutWork."""

    id = peewee.TextField(primary_key=True)
    period = peewee.TextField()
    origin = peewee.TextField()
    reason = peewee.TextField(null=True)
    nights = peewee.IntegerField()
    deployment = peewee.TextField()
    found_at = peewee.TextField(null=True)

    class Meta:
        """The table that the model maps."""

        table_name = "period_without_work"


class PurposeRow(peewee.Model):
    """One row of the table purpose, which keeps one Purpose."""

    id = peewee.TextField(primary_key=True)
    name = peewee.TextField()
    organisation = peewee.TextField()

    class Meta:
        """The table that the model maps."""

        table_name = "purpose"


class PurposeVisitsRow(peewee.Model):
    """One row of the table purpose_visits, which keeps one link of association A47."""

    purpose = peewee.TextField()
    visit = peewee.TextField()

    class Meta:
        """The table that the model maps."""

        table_name = "purpose_visits"
        primary_key = peewee.CompositeKey("purpose", "visit")


class RuleVersionRow(peewee.Model):
    """One row of the table rule_version, which keeps one counted version of the rule (D-698)."""

    record = peewee.TextField(primary_key=True)
    replaces = peewee.IntegerField()
    arrived_at = peewee.TextField()

    class Meta:
        """The table that the model maps."""

        table_name = "rule_version"


class SensitiveSightingRow(peewee.Model):
    """One row of the table sensitive_sighting, which keeps one guess flagged sensitive (D-949)."""

    sequence = peewee.TextField(primary_key=True)
    since = peewee.TextField()

    class Meta:
        """The table that the model maps."""

        table_name = "sensitive_sighting"


class SpeciesGuessRow(peewee.Model):
    """One row of the table species_guess, which keeps one guess of a model's category (D-949)."""

    model = peewee.TextField()
    category = peewee.TextField()
    sequence = peewee.TextField()
    since = peewee.TextField()

    class Meta:
        """The table that the model maps."""

        table_name = "species_guess"
        primary_key = peewee.CompositeKey("model", "category", "sequence")


class SpeciesMarkRow(peewee.Model):
    """One row of the table species_mark, which keeps one period of a sensitive species (D-949)."""

    record = peewee.TextField()
    species = peewee.TextField()
    starts = peewee.TextField()
    ends = peewee.TextField(null=True)

    class Meta:
        """The table that the model maps."""

        table_name = "species_mark"
        primary_key = peewee.CompositeKey("record", "species")


class SpeciesNamingRow(peewee.Model):
    """One row of the table species_naming, which keeps one species of a sequence (D-949)."""

    species = peewee.TextField()
    sequence = peewee.TextField()
    mapping = peewee.TextField()
    named_at = peewee.TextField()
    held_from = peewee.TextField()
    held_until = peewee.TextField(null=True)
    protects_from = peewee.TextField(null=True)

    class Meta:
        """The table that the model maps."""

        table_name = "species_naming"
        primary_key = peewee.CompositeKey("species", "sequence", "mapping")


class SpeciesVersionRow(peewee.Model):
    """One row of the table species_version, which keeps one later version of a species (D-370)."""

    record = peewee.TextField(primary_key=True)
    species = peewee.TextField()
    supersedes = peewee.TextField()
    replaced_by = peewee.TextField()
    merged_into = peewee.TextField(null=True)
    arrived_at = peewee.TextField()

    class Meta:
        """The table that the model maps."""

        table_name = "species_version"


class StationRow(peewee.Model):
    """One row of the table station, which keeps one Station."""

    id = peewee.TextField(primary_key=True)
    code = peewee.TextField()
    location_name = peewee.TextField(null=True)
    position = peewee.TextField(null=True)
    generalised_position = peewee.TextField(null=True)
    altitude_metres = peewee.FloatField(null=True)
    height_band = peewee.TextField(null=True)
    distance_to_nearest_road_metres = peewee.FloatField(null=True)
    distance_to_nearest_settlement_metres = peewee.FloatField(null=True)
    protected_since = peewee.TextField(null=True)
    random_code = peewee.TextField(null=True)
    organisation = peewee.TextField()
    locality = peewee.TextField(null=True)
    habitat = peewee.TextField(null=True)

    class Meta:
        """The table that the model maps."""

        table_name = "station"


class SurveyRow(peewee.Model):
    """One row of the table survey, which keeps one Survey."""

    id = peewee.TextField(primary_key=True)
    name = peewee.TextField()
    code = peewee.TextField()
    period = peewee.TextField()
    sampling_design = peewee.TextField(null=True)
    area = peewee.TextField(null=True)
    generalised_area = peewee.TextField(null=True)
    trap_nights = peewee.IntegerField()
    deleted_at = peewee.TextField(null=True)
    organisation = peewee.TextField()
    record = peewee.TextField(null=True)
    superseded_record = peewee.TextField(null=True)
    last_restore = peewee.TextField(null=True)

    class Meta:
        """The table that the model maps."""

        table_name = "survey"


class SurveyBeyondDesignRow(peewee.Model):
    """One row of the table survey_beyond_design, which keeps one change beyond a design (D-606)."""

    record = peewee.TextField(primary_key=True)

    class Meta:
        """The table that the model maps."""

        table_name = "survey_beyond_design"


class SurveyDeploymentsRow(peewee.Model):
    """One row of the table survey_deployments, which keeps one link of association A2."""

    survey = peewee.TextField()
    deployment = peewee.TextField()

    class Meta:
        """The table that the model maps."""

        table_name = "survey_deployments"
        primary_key = peewee.CompositeKey("survey", "deployment")


class VisitRow(peewee.Model):
    """One row of the table visit, which keeps one Visit."""

    id = peewee.TextField(primary_key=True)
    moment = peewee.TextField()
    action = peewee.TextField()
    camera_found = peewee.BooleanField()
    camera_on = peewee.BooleanField(null=True)
    photo_dates = peewee.TextField(null=True)
    clock_found_wrong = peewee.BooleanField(null=True)
    camera_time_before_correction = peewee.TextField(null=True)
    added_by_hand = peewee.BooleanField()
    clock_disagrees = peewee.BooleanField()
    clock_offset_on_arrival = peewee.IntegerField(null=True)
    card_taken_out = peewee.TextField(null=True)
    card_put_in = peewee.TextField(null=True)
    deployment = peewee.TextField()
    changed_by = peewee.TextField(null=True)
    changed_at = peewee.TextField(null=True)

    class Meta:
        """The table that the model maps."""

        table_name = "visit"


ROWS: Final[tuple[type[peewee.Model], ...]] = (
    CameraRow,
    CameraEventRow,
    CameraMakeRow,
    CameraModelRow,
    CameraSpellingRow,
    CarcassRow,
    CardPlaceRow,
    ContributorRow,
    ControlPhotoRow,
    DeploymentRow,
    EpicollectConnectionRow,
    EpicollectEntryRow,
    FailedCardRow,
    HabitatRow,
    KeptAnswerRow,
    KnownSpeciesRow,
    LocalityRow,
    LostBackupPlaceRow,
    MappedQuestionRow,
    MediumCopyRow,
    MediumPlacementRow,
    MemoryCardRow,
    ModelMappingRow,
    OwnerRow,
    PeriodWithoutWorkRow,
    PurposeRow,
    PurposeVisitsRow,
    RuleVersionRow,
    SensitiveSightingRow,
    SpeciesGuessRow,
    SpeciesMarkRow,
    SpeciesNamingRow,
    SpeciesVersionRow,
    StationRow,
    SurveyRow,
    SurveyBeyondDesignRow,
    SurveyDeploymentsRow,
    VisitRow,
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
