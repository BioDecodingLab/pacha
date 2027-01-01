"""The tables of the SQLite file that only Models and datasets writes (D-1057).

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
    module=Module.MODELS,
    statements=(
        (
            'CREATE TABLE "acceptance" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of its ModelDecision row\n'
            '  "accepted_categories" TEXT NOT NULL, -- frozenset[FieldValueId]\n'
            '  "rests_on" TEXT NOT NULL -- A214: Evaluation\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "acceptance_target" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the AcceptanceTarget\n'
            '  "kind" TEXT NOT NULL, -- AcceptanceTargetKind\n'
            '  "line" REAL NOT NULL, -- float\n'
            '  "signed_at" TEXT NOT NULL, -- DateTime\n'
            '  "version" INTEGER NOT NULL, -- int\n'
            '  "signed_by" TEXT NOT NULL, -- PersonId\n'
            '  "species" TEXT, -- Optional[SpeciesId]\n'
            '  "organisation" TEXT NOT NULL, -- OrganisationId\n'
            '  "replaces" TEXT -- A222: AcceptanceTarget\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "acceptance_targets_in_force" (\n'
            '  "acceptance" TEXT NOT NULL, -- A215: Acceptance\n'
            '  "acceptance_target" TEXT NOT NULL, -- A215: AcceptanceTarget\n'
            '  PRIMARY KEY ("acceptance", "acceptance_target")\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "accepted_category" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the AcceptedCategory\n'
            '  "threshold" REAL, -- Optional[float]\n'
            '  "recommended_threshold" REAL, -- Optional[float]\n'
            '  "threshold_unchecked" INTEGER NOT NULL\n'
            '    CHECK ("threshold_unchecked" IN (0, 1)), -- bool\n'
            '  "precision" TEXT, -- Optional[Estimate]\n'
            '  "test_tracks" INTEGER NOT NULL, -- int\n'
            '  "automated" INTEGER NOT NULL\n'
            '    CHECK ("automated" IN (0, 1)), -- bool\n'
            '  "expected_rate" REAL, -- Optional[float]\n'
            '  "acceptance" TEXT NOT NULL, -- A135: Acceptance\n'
            '  "category" TEXT NOT NULL -- FieldValueId\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "accepted_proposal" (\n'
            '  "answer" TEXT NOT NULL, -- ObservationId: the answer that accepts, its record\n'
            '  "model" TEXT NOT NULL, -- ModelId: a model whose proposal she accepted\n'
            '  "sequence" TEXT NOT NULL, -- SequenceId\n'
            '  "field_of_a_sequence" TEXT NOT NULL, -- FieldOfASequenceId\n'
            '  "accepted_by" TEXT NOT NULL, -- PersonId\n'
            '  "accepted_at" TEXT NOT NULL, -- DateTime (D-371)\n'
            '  PRIMARY KEY ("answer", "model")\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "automation_withdrawal" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the AutomationWithdrawal\n'
            '  "withdrawn_at" TEXT NOT NULL, -- DateTime\n'
            '  "reasons" TEXT NOT NULL, -- str\n'
            '  "withdrawn_by" TEXT NOT NULL, -- PersonId\n'
            '  "accepted_category" TEXT NOT NULL -- A217: AcceptedCategory\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "begun_removal" (\n'
            '  "record" TEXT NOT NULL PRIMARY KEY, -- RecordId: the removal\'s record\n'
            '  "begun" TEXT NOT NULL -- BegunVersionId\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "begun_version" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the BegunVersion\n'
            '  "author" TEXT NOT NULL, -- PersonId\n'
            '  "began_at" TEXT NOT NULL, -- DateTime\n'
            '  "parent_version" TEXT, -- Optional[DatasetVersionId]\n'
            '  "retraining_request" TEXT, -- Optional[RetrainingRequestId]\n'
            '  "version_name" TEXT, -- Optional[str]\n'
            '  "record" TEXT NOT NULL -- RecordId: the record that began the version\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "blanked_answer" (\n'
            "  -- RecordId: the version of the answer that blanks it\n"
            '  "record" TEXT NOT NULL PRIMARY KEY,\n'
            '  "answer" TEXT NOT NULL, -- ObservationId\n'
            '  "counts" INTEGER NOT NULL\n'
            '    CHECK ("counts" IN (0, 1)) -- bool: no arrival check or role refused it\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "box_prediction" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of its Prediction row\n'
            '  "box" TEXT NOT NULL, -- Box\n'
            '  "score" REAL NOT NULL, -- float\n'
            '  "medium" TEXT NOT NULL -- MediaId\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "carried_field" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the CarriedField\n'
            '  "is_target" INTEGER NOT NULL\n'
            '    CHECK ("is_target" IN (0, 1)), -- bool\n'
            '  "agreement" REAL, -- Optional[float]\n'
            '  "dataset_version" TEXT NOT NULL, -- A171: DatasetVersionId\n'
            '  "field" TEXT NOT NULL -- A171: ObservationFieldId\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "category_decision" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the CategoryDecision\n'
            '  "action" TEXT NOT NULL, -- CategoryAction\n'
            '  "dataset_version" TEXT NOT NULL, -- A251: DatasetVersionId\n'
            '  "category" TEXT NOT NULL -- A251: FieldValueId\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "category_metric" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the CategoryMetric\n'
            '  "precision" REAL NOT NULL, -- float\n'
            '  "recall" REAL NOT NULL, -- float\n'
            '  "f1" REAL NOT NULL -- float\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "choice_notice" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the ChoiceNotice\n'
            '  "expert" TEXT NOT NULL, -- PersonId\n'
            '  "job" TEXT NOT NULL, -- ObservationFieldId\n'
            '  "since" TEXT NOT NULL -- DateTime\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "classification_owed" (\n'
            '  "sequence" TEXT NOT NULL PRIMARY KEY, -- SequenceId\n'
            '  "grouped_by" TEXT NOT NULL, -- PersonId: the author of the Sequence record\n'
            "  -- bool: a run took it, or no job had a model to run\n"
            '  "taken" INTEGER NOT NULL\n'
            '    CHECK ("taken" IN (0, 1))\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "classifier" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of its Model row\n'
            '  "reads_detector" TEXT NOT NULL -- A133: Detector\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "crop_prediction" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of its Prediction row\n'
            '  "people_answer" TEXT, -- Optional[FieldValueId]\n'
            '  "crop" TEXT NOT NULL -- BoundingBoxId\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "dataset_version" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the DatasetVersion\n'
            '  "number" INTEGER NOT NULL, -- int\n'
            '  "name" TEXT NOT NULL, -- str\n'
            '  "saved_at" TEXT NOT NULL, -- DateTime\n'
            '  "hash" TEXT NOT NULL, -- Fingerprint\n'
            '  "seed" INTEGER NOT NULL, -- int\n'
            '  "evidence_level" TEXT NOT NULL, -- EvidenceLevel\n'
            '  "frames_per_second" REAL NOT NULL, -- float\n'
            '  "crops_per_track" INTEGER NOT NULL, -- int\n'
            '  "test_share" REAL NOT NULL, -- float\n'
            '  "minimum_held_back_stations" INTEGER NOT NULL, -- int\n'
            '  "people_media_included" INTEGER NOT NULL\n'
            '    CHECK ("people_media_included" IN (0, 1)), -- bool\n'
            '  "scope_period" TEXT, -- Optional[Interval[Date]]\n'
            '  "labels_changed_today" INTEGER NOT NULL, -- int\n'
            '  "blanked_values" INTEGER NOT NULL, -- int\n'
            '  "has_test_stations" INTEGER NOT NULL\n'
            '    CHECK ("has_test_stations" IN (0, 1)), -- bool\n'
            '  "no_longer_in_use" INTEGER NOT NULL\n'
            '    CHECK ("no_longer_in_use" IN (0, 1)), -- bool\n'
            '  "training_crop_cap" INTEGER, -- Optional[int]\n'
            '  "agreement_rank" TEXT, -- Optional[TaxonRank]\n'
            '  "observations" TEXT NOT NULL, -- frozenset[ObservationId]\n'
            '  "held_back" TEXT NOT NULL, -- frozenset[DeploymentId]\n'
            '  "generated_by" TEXT NOT NULL, -- PersonId\n'
            '  "stations" TEXT NOT NULL, -- frozenset[StationId]\n'
            '  "fields" TEXT NOT NULL, -- frozenset[ObservationFieldId]\n'
            '  "media" TEXT NOT NULL, -- frozenset[MediaId]\n'
            '  "surveys" TEXT NOT NULL, -- frozenset[SurveyId]\n'
            '  "scope_deployments" TEXT NOT NULL, -- frozenset[DeploymentId]\n'
            '  "excluded_media" TEXT NOT NULL, -- frozenset[MediaId]\n'
            '  "decided_categories" TEXT NOT NULL, -- frozenset[FieldValueId]\n'
            '  "line" TEXT NOT NULL, -- A167: LineOfVersions\n'
            '  "parent" TEXT, -- A168: DatasetVersion\n'
            '  "retraining_request" TEXT, -- A174: RetrainingRequest\n'
            '  "record" TEXT NOT NULL -- RecordId: the record that saved the version\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "decision_notice" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the DecisionNotice\n'
            '  "expert" TEXT NOT NULL, -- PersonId\n'
            '  "model" TEXT NOT NULL, -- ModelId\n'
            '  "since" TEXT NOT NULL -- DateTime\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "deployment_station" (\n'
            '  "record" TEXT NOT NULL PRIMARY KEY, -- RecordId: the Deployment record\n'
            '  "deployment" TEXT NOT NULL, -- DeploymentId\n'
            '  "station" TEXT NOT NULL, -- StationId\n'
            '  "recorded_at" TEXT NOT NULL -- DateTime (D-371)\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "detector" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of its Model row\n'
            '  "detection_threshold" REAL -- Optional[float]\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "detector_use" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the DetectorUse\n'
            '  "detection_threshold" REAL NOT NULL, -- float\n'
            '  "sequences_drawn" INTEGER NOT NULL, -- int\n'
            '  "dataset_version" TEXT NOT NULL, -- A240: DatasetVersion\n'
            '  "detector" TEXT NOT NULL -- A241: Detector\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "epoch" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the Epoch\n'
            '  "number" INTEGER NOT NULL, -- int\n'
            '  "training_loss" REAL NOT NULL, -- float\n'
            '  "validation_loss" REAL, -- Optional[float]\n'
            '  "learning_rate" REAL NOT NULL, -- float\n'
            '  "measured_fields" TEXT NOT NULL, -- frozenset[ObservationFieldId]\n'
            '  "categories" TEXT NOT NULL, -- frozenset[FieldValueId]\n'
            '  "training_run" TEXT NOT NULL -- A155: TrainingRun\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "evaluation" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the Evaluation\n'
            '  "state" TEXT NOT NULL, -- EvaluationState\n'
            '  "level" TEXT, -- Optional[EvaluationLevel]\n'
            '  "detection_threshold" REAL, -- Optional[float]\n'
            '  "ran_at" TEXT NOT NULL, -- DateTime\n'
            '  "stop_reason" TEXT, -- Optional[str]\n'
            '  "f1_minimum_test_tracks" INTEGER NOT NULL, -- int\n'
            '  "recommended_verdict" TEXT, -- Optional[RecommendedVerdict]\n'
            '  "unseen_accuracy" REAL, -- Optional[float]\n'
            '  "seen_accuracy" REAL, -- Optional[float]\n'
            '  "core_score" REAL, -- Optional[float]\n'
            '  "ghost_rate" TEXT, -- Optional[Estimate]\n'
            '  "calibration_error" TEXT, -- Optional[Estimate]\n'
            '  "largest_f1_drop" TEXT, -- Optional[Estimate]\n'
            '  "animal_recall_per_sequence" TEXT, -- Optional[Estimate]\n'
            '  "labels_changed_today" INTEGER NOT NULL, -- int\n'
            '  "ran_by" TEXT NOT NULL, -- PersonId\n'
            '  "model_in_use" TEXT, -- A142: Model\n'
            '  "dataset_version" TEXT NOT NULL, -- A143: DatasetVersion\n'
            '  "model" TEXT NOT NULL, -- A19: Model\n'
            '  "detector_in_use" TEXT -- A244: Detector\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "excluded_medium" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the ExcludedMedium\n'
            '  "reason" TEXT NOT NULL, -- MediaExclusionReason\n'
            '  "dataset_version" TEXT NOT NULL, -- A246: DatasetVersionId\n'
            '  "medium" TEXT NOT NULL -- A246: MediaId\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "field_metric" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the FieldMetric\n'
            '  "validation_accuracy" REAL NOT NULL, -- float\n'
            '  "macro_f1" REAL -- Optional[float]\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "file_deleted_for_good" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the FileDeletedForGood\n'
            '  "model" TEXT NOT NULL, -- ModelId\n'
            '  "deleted_by" TEXT NOT NULL, -- PersonId\n'
            '  "deleted_at" TEXT NOT NULL, -- DateTime\n'
            "  -- int: the bytes that the file had when its author deleted it\n"
            '  "space_freed" INTEGER NOT NULL\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "fill_owed" (\n'
            "  -- the placed box's record, or the StretchRefill record\n"
            '  "id" TEXT NOT NULL PRIMARY KEY,\n'
            '  "kind" TEXT NOT NULL, -- placement or stretch\n'
            '  "sequence" TEXT NOT NULL, -- SequenceId\n'
            '  "track" TEXT NOT NULL, -- TrackId\n'
            '  "author" TEXT NOT NULL, -- PersonId: the annotator whose boxes the job reads\n'
            '  "box" TEXT, -- RecordId: the placed box, for a placement\n'
            '  "first_medium" TEXT, -- MediaId of the stretch\'s first end\n'
            '  "first_instant" INTEGER, -- microseconds into the first end\'s clip\n'
            '  "last_medium" TEXT, -- MediaId of the stretch\'s last end\n'
            '  "last_instant" INTEGER, -- microseconds into the last end\'s clip\n'
            '  "taken" INTEGER NOT NULL\n'
            '    CHECK ("taken" IN (0, 1)) -- bool: a job of the filling model took the order\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "held_medium" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the HeldMedium\n'
            '  "station_when_saved" TEXT NOT NULL, -- StationId\n'
            '  "survey_when_saved" TEXT, -- Optional[SurveyId]\n'
            '  "dataset_version" TEXT NOT NULL, -- A172: DatasetVersionId\n'
            '  "medium" TEXT NOT NULL -- A172: MediaId\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "imported_medium" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- MediaId\n'
            '  "card" TEXT NOT NULL, -- CardId\n'
            '  "sequence" TEXT NOT NULL, -- SequenceId\n'
            '  "store_path" TEXT NOT NULL, -- PurePosixPath: its copy in the local store\n'
            '  "recorded_at" TEXT NOT NULL, -- DateTime (D-371): its latest record\n'
            '  "record" TEXT NOT NULL -- RecordId: that record, which breaks a tie of times\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "inference_run" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the InferenceRun\n'
            '  "state" TEXT NOT NULL, -- InferenceRunState\n'
            '  "period" TEXT, -- Optional[Interval[DateTime]]\n'
            '  "stop_reason" TEXT, -- Optional[str]\n'
            '  "uses_usual_settings" INTEGER NOT NULL\n'
            '    CHECK ("uses_usual_settings" IN (0, 1)), -- bool\n'
            '  "uses_brighter_copy" INTEGER NOT NULL\n'
            '    CHECK ("uses_brighter_copy" IN (0, 1)), -- bool\n'
            '  "media_not_read" INTEGER NOT NULL, -- int\n'
            '  "batch" TEXT, -- Optional[BatchId]\n'
            '  "deployments" TEXT NOT NULL, -- frozenset[DeploymentId]\n'
            '  "survey" TEXT, -- Optional[SurveyId]\n'
            '  "cards" TEXT NOT NULL, -- frozenset[CardId]\n'
            '  "covered_sequences" TEXT NOT NULL, -- frozenset[SequenceId]\n'
            '  "started_by" TEXT, -- Optional[PersonId]\n'
            '  "recorded_at" TEXT NOT NULL, -- DateTime (D-371): its latest record\n'
            '  "record" TEXT NOT NULL, -- RecordId: that record, which breaks a tie of times\n'
            '  "arrived_at" TEXT, -- Optional[DateTime] (D-1091): none while it waits\n'
            '  "first_key" TEXT -- Optional[ComputerKeyId]: none until the first record came\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "job_setting" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the JobSetting\n'
            '  "job" TEXT NOT NULL, -- ObservationFieldId\n'
            '  "current_model" TEXT, -- Optional[ModelId]\n'
            '  "comparison_model" TEXT, -- Optional[ModelId]\n'
            "  -- DateTime (D-371): when the record that made current_model current was made\n"
            '  "current_since" TEXT\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "judged_target" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the JudgedTarget\n'
            '  "outcome" TEXT, -- Optional[TargetOutcome]\n'
            '  "evaluation" TEXT NOT NULL, -- A151: Evaluation\n'
            '  "acceptance_target" TEXT NOT NULL -- A151: AcceptanceTarget\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "line_of_versions" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the LineOfVersions\n'
            '  "name" TEXT NOT NULL, -- str\n'
            '  "organisation" TEXT NOT NULL, -- OrganisationId\n'
            '  "scope" TEXT NOT NULL, -- str: the scope\'s key, which the seed reads (D-906)\n'
            "  -- int: the line's number on that scope, from 1\n"
            '  "number_on_scope" INTEGER NOT NULL\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "model" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the Model\n'
            '  "name" TEXT NOT NULL, -- str\n'
            '  "version" TEXT NOT NULL, -- str\n'
            '  "architecture" TEXT, -- Optional[str]\n'
            '  "model_size" TEXT, -- Optional[str]\n'
            '  "licence" TEXT, -- Optional[str]\n'
            '  "public_source" TEXT, -- Optional[str]\n'
            '  "local_use_only" INTEGER NOT NULL\n'
            '    CHECK ("local_use_only" IN (0, 1)), -- bool\n'
            '  "imported_public" INTEGER NOT NULL\n'
            '    CHECK ("imported_public" IN (0, 1)), -- bool\n'
            '  "learned_from_own_photos" INTEGER\n'
            '    CHECK ("learned_from_own_photos" IN (0, 1)), -- Optional[bool]\n'
            '  "declared_part" TEXT, -- Optional[DeclaredPart]\n'
            '  "weights_retired" INTEGER NOT NULL\n'
            '    CHECK ("weights_retired" IN (0, 1)), -- bool\n'
            '  "untested" INTEGER NOT NULL\n'
            '    CHECK ("untested" IN (0, 1)), -- bool\n'
            '  "state" TEXT NOT NULL, -- ModelState\n'
            '  "provenance" TEXT, -- Optional[str]\n'
            '  "jobs" TEXT NOT NULL, -- frozenset[ObservationFieldId]\n'
            '  "mapped_value" TEXT NOT NULL, -- dict[str, FieldValueId]\n'
            '  "stations_may_have_seen" TEXT NOT NULL, -- frozenset[StationId]\n'
            '  "organisation" TEXT NOT NULL, -- OrganisationId\n'
            '  "declared_version" TEXT -- A136: DatasetVersion\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "model_decision" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the ModelDecision\n'
            '  "decided_at" TEXT NOT NULL, -- DateTime\n'
            '  "decided_by" TEXT NOT NULL, -- PersonId\n'
            '  "model" TEXT NOT NULL -- A213: Model\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "model_record" (\n'
            '  "record" TEXT NOT NULL PRIMARY KEY, -- RecordId: a Model record\n'
            '  "model" TEXT NOT NULL, -- ModelId\n'
            '  "recorded_at" TEXT NOT NULL, -- DateTime (D-371): the record\'s time\n'
            '  "body" TEXT NOT NULL -- ModelBody: the record\'s body\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "model_removal" (\n'
            '  "record" TEXT NOT NULL PRIMARY KEY, -- RecordId: the removal\'s record\n'
            '  "model" TEXT NOT NULL, -- ModelId\n'
            '  "removed_by" TEXT NOT NULL, -- PersonId\n'
            '  "removed_at" TEXT NOT NULL, -- DateTime (D-371)\n'
            '  "counted" INTEGER NOT NULL\n'
            '    CHECK ("counted" IN (0, 1)) -- bool: its record arrived and counts\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "model_speed" (\n'
            '  "model" TEXT NOT NULL PRIMARY KEY, -- ModelId\n'
            '  "minutes_per_1000_media" REAL NOT NULL -- float: minutes on this computer\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "model_timing" (\n'
            '  "task" TEXT NOT NULL, -- TaskId of the list of background work\n'
            '  "model" TEXT NOT NULL, -- ModelId\n'
            '  "person" TEXT NOT NULL, -- PersonId: who asked\n'
            "  -- bool: an expert asked, so the timing writes a record\n"
            '  "writes_record" INTEGER NOT NULL\n'
            '    CHECK ("writes_record" IN (0, 1)),\n'
            "  -- bool: the worker measured the model in this task\n"
            '  "timed" INTEGER NOT NULL\n'
            '    CHECK ("timed" IN (0, 1)),\n'
            '  PRIMARY KEY ("task", "model")\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "model_use" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the ModelUse\n'
            '  "role" TEXT NOT NULL, -- ModelUseRole\n'
            '  "untested_when_run" INTEGER NOT NULL\n'
            '    CHECK ("untested_when_run" IN (0, 1)), -- bool\n'
            '  "detection_threshold" REAL, -- Optional[float]\n'
            '  "inference_run" TEXT NOT NULL, -- A18: InferenceRun\n'
            '  "model" TEXT NOT NULL, -- A18: Model\n'
            "  -- bool: the worker ran this classifier on the detector's boxes\n"
            '  "names_boxes" INTEGER NOT NULL\n'
            '    CHECK ("names_boxes" IN (0, 1)),\n'
            "  -- the JSON list of the sequences read only for another model, or NULL\n"
            '  "read_again" TEXT\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "moved_medium" (\n'
            '  "record" TEXT NOT NULL PRIMARY KEY, -- RecordId: the CardMedium record\n'
            '  "medium" TEXT NOT NULL, -- MediaId\n'
            '  "deployment" TEXT NOT NULL, -- DeploymentId: the deployment that holds it then\n'
            '  "recorded_at" TEXT NOT NULL -- DateTime (D-371)\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "photo_owed" (\n'
            "  -- RecordId: the reference photo's first record\n"
            '  "record" TEXT NOT NULL PRIMARY KEY,\n'
            '  "individual" TEXT NOT NULL, -- IndividualId\n'
            '  "author" TEXT NOT NULL, -- PersonId: the expert who gave the photo\n'
            '  "medium" TEXT NOT NULL, -- MediaId: the brought photo that Media keeps\n'
            '  "file" TEXT NOT NULL, -- the file she gave, on this computer\n'
            "  -- bool: its check finished, or no detector was current\n"
            '  "taken" INTEGER NOT NULL\n'
            '    CHECK ("taken" IN (0, 1))\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "predicted_category" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the PredictedCategory\n'
            '  "model_category" TEXT NOT NULL, -- str\n'
            '  "probability" REAL NOT NULL, -- float\n'
            '  "mapped_value" TEXT NOT NULL, -- FieldValueId\n'
            '  "prediction" TEXT NOT NULL -- A242: CropPrediction\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "prediction" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the Prediction\n'
            '  "label_differs_today" INTEGER NOT NULL\n'
            '    CHECK ("label_differs_today" IN (0, 1)), -- bool\n'
            '  "evaluation" TEXT NOT NULL -- A147: Evaluation\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "rejection" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of its ModelDecision row\n'
            '  "reasons" TEXT NOT NULL -- str\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "removed_box" (\n'
            "  -- RecordId: the removal or the move that hides the box\n"
            '  "record" TEXT NOT NULL PRIMARY KEY,\n'
            '  "box" TEXT NOT NULL -- RecordId: the hidden box\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "removed_sequence" (\n'
            '  "record" TEXT NOT NULL PRIMARY KEY, -- RecordId: the SequenceRemoval record\n'
            '  "sequence" TEXT NOT NULL -- SequenceId\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "request_withdrawal" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the RequestWithdrawal\n'
            '  "withdrawn_at" TEXT NOT NULL, -- DateTime\n'
            '  "reason" TEXT NOT NULL, -- str\n'
            '  "withdrawn_by" TEXT NOT NULL, -- PersonId\n'
            '  "request" TEXT NOT NULL -- A225: RetrainingRequest\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "retraining_request" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the RetrainingRequest\n'
            '  "made_at" TEXT NOT NULL, -- DateTime\n'
            '  "summary_period" TEXT NOT NULL, -- Interval[DateTime]\n'
            '  "summary" TEXT NOT NULL, -- str\n'
            '  "state" TEXT NOT NULL, -- RetrainingState\n'
            '  "made_by" TEXT NOT NULL, -- PersonId\n'
            '  "concerns" TEXT NOT NULL -- A161: Model\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "retraining_scope" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the RetrainingScope\n'
            '  "added_at" TEXT NOT NULL, -- DateTime\n'
            '  "period" TEXT, -- Optional[Interval[Date]]\n'
            '  "reasons" TEXT NOT NULL, -- str\n'
            '  "added_by" TEXT NOT NULL, -- PersonId\n'
            '  "surveys" TEXT NOT NULL, -- frozenset[SurveyId]\n'
            '  "deployments" TEXT NOT NULL, -- frozenset[DeploymentId]\n'
            '  "target_fields" TEXT NOT NULL, -- frozenset[ObservationFieldId]\n'
            '  "request" TEXT NOT NULL -- A162: RetrainingRequest\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "review_notice" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the ReviewNotice\n'
            '  "expert" TEXT NOT NULL, -- PersonId\n'
            '  "evaluation" TEXT NOT NULL, -- EvaluationId\n'
            '  "since" TEXT NOT NULL -- DateTime\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "run_sequence" (\n'
            '  "inference_run" TEXT NOT NULL, -- InferenceRunId\n'
            '  "sequence" TEXT NOT NULL, -- SequenceId\n'
            '  PRIMARY KEY ("inference_run", "sequence")\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "run_task" (\n'
            '  "run" TEXT NOT NULL PRIMARY KEY, -- InferenceRunId\n'
            '  "task" TEXT NOT NULL -- TaskId: its task in the list of background work\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "setting_record" (\n'
            '  "record" TEXT NOT NULL PRIMARY KEY, -- RecordId: the change\'s record\n'
            '  "author" TEXT NOT NULL, -- PersonId: who made the change, whom UC-26 E2 names\n'
            '  "setting" TEXT NOT NULL, -- SettingKind\n'
            '  "subject" TEXT NOT NULL, -- ObservationFieldId or DetectorId\n'
            '  "model" TEXT, -- ModelId: the current or comparison model set\n'
            '  "threshold" REAL, -- the detection threshold set\n'
            '  "superseded" TEXT, -- RecordId: the change that the author saw\n'
            "  -- bool: the arrival check refused the record (D-370)\n"
            '  "refused" INTEGER NOT NULL\n'
            '    CHECK ("refused" IN (0, 1)),\n'
            '  "made_at" TEXT NOT NULL, -- DateTime (D-371)\n'
            '  "arrived_at" TEXT -- DateTime: the arrival stamp; NULL while it waits\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "station_placement" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the StationPlacement\n'
            '  "group" INTEGER NOT NULL, -- int\n'
            '  "draw_order" INTEGER NOT NULL, -- int\n'
            '  "draw" REAL, -- Optional[float]\n'
            '  "follows" TEXT, -- A227: StationPlacement\n'
            '  "dataset_version" TEXT NOT NULL, -- A170: DatasetVersionId\n'
            '  "station" TEXT NOT NULL -- A170: StationId\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "track_box" (\n'
            '  "record" TEXT NOT NULL PRIMARY KEY, -- RecordId: the box\'s record\n'
            '  "sequence" TEXT NOT NULL, -- SequenceId\n'
            '  "track" TEXT NOT NULL, -- TrackId\n'
            '  "observation" TEXT NOT NULL, -- ObservationId: the answer that holds the box\n'
            "  -- AssignmentId: the assignment that judges the box\n"
            '  "assignment" TEXT NOT NULL,\n'
            '  "author" TEXT NOT NULL, -- PersonId: the annotator who made the answer\n'
            '  "medium" TEXT NOT NULL, -- MediaId: the medium of the box\'s frame\n'
            '  "instant" INTEGER, -- microseconds into a clip; NULL for a photo\n'
            '  "x" REAL NOT NULL, -- relative left edge\n'
            '  "y" REAL NOT NULL, -- relative top edge\n'
            '  "width" REAL NOT NULL, -- relative width\n'
            '  "height" REAL NOT NULL, -- relative height\n'
            '  "kind" TEXT NOT NULL, -- BoxKind: placed, detected or filled\n'
            '  "score" REAL, -- the model\'s score; NULL for a box a person placed\n'
            '  "recorded_at" TEXT NOT NULL -- DateTime (D-371): when the record was made\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "training_run" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the TrainingRun\n'
            '  "state" TEXT NOT NULL, -- TrainingRunState\n'
            '  "stop_reason" TEXT, -- Optional[str]\n'
            '  "max_epochs" INTEGER NOT NULL, -- int\n'
            '  "patience" INTEGER NOT NULL, -- int\n'
            '  "architecture" TEXT, -- Optional[str]\n'
            '  "learning_rate" REAL NOT NULL, -- float\n'
            '  "model_size" TEXT NOT NULL, -- str\n'
            '  "input_size" INTEGER NOT NULL, -- int\n'
            '  "batch_size" INTEGER NOT NULL, -- int\n'
            '  "seed" INTEGER NOT NULL, -- int\n'
            '  "track_draw_rule" TEXT NOT NULL, -- str\n'
            '  "no_validation" INTEGER NOT NULL\n'
            '    CHECK ("no_validation" IN (0, 1)), -- bool\n'
            '  "checkpoint_kept_until" TEXT, -- Optional[DateTime]\n'
            '  "consecutive_crashes" INTEGER NOT NULL, -- int\n'
            '  "period" TEXT, -- Optional[Interval[DateTime]]\n'
            '  "compute_time" INTEGER, -- Optional[Duration]\n'
            '  "started_by" TEXT NOT NULL, -- PersonId\n'
            '  "learned_fields" TEXT NOT NULL, -- frozenset[ObservationFieldId]\n'
            '  "training_tracks" TEXT NOT NULL, -- frozenset[TrackId]\n'
            '  "serves_evaluation" TEXT, -- A152: Evaluation\n'
            '  "base_model" TEXT, -- A153: Model\n'
            '  "continued_from" TEXT, -- A154: TrainingRun\n'
            '  "model" TEXT, -- A20: Model\n'
            '  "dataset_version" TEXT NOT NULL, -- A21: DatasetVersion\n'
            "  -- DateTime (D-371): when the record that configured the run was made\n"
            '  "configured_at" TEXT NOT NULL\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "verdict" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the Verdict\n'
            '  "value" TEXT NOT NULL, -- VerdictValue\n'
            '  "reasons" TEXT NOT NULL, -- str\n'
            '  "reviewed_at" TEXT NOT NULL, -- DateTime\n'
            '  "reviewed_by" TEXT NOT NULL, -- PersonId\n'
            '  "evaluation" TEXT NOT NULL -- A145: Evaluation\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "version_removal" (\n'
            '  "record" TEXT NOT NULL PRIMARY KEY, -- RecordId: the removal\'s record\n'
            '  "version" TEXT NOT NULL, -- DatasetVersionId\n'
            '  "removed_by" TEXT NOT NULL, -- PersonId\n'
            '  "removed_at" TEXT NOT NULL, -- DateTime (D-371)\n'
            '  "counted" INTEGER NOT NULL\n'
            '    CHECK ("counted" IN (0, 1)) -- bool: its record arrived and counts\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "weights_deletion" (\n'
            '  "record" TEXT NOT NULL PRIMARY KEY, -- RecordId: the deletion\'s record\n'
            '  "model" TEXT NOT NULL, -- ModelId\n'
            '  "asked_by" TEXT NOT NULL, -- PersonId\n'
            '  "asked_at" TEXT NOT NULL, -- DateTime (D-371)\n'
            '  "counted" INTEGER NOT NULL\n'
            '    CHECK ("counted" IN (0, 1)) -- bool: its record arrived and counts\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "withdrawn_sequence" (\n'
            "  -- RecordId: the Sequence record that withdrew it\n"
            '  "record" TEXT NOT NULL PRIMARY KEY,\n'
            '  "sequence" TEXT NOT NULL -- SequenceId\n'
            ") STRICT"
        ),
        ('CREATE INDEX "acceptance_by_rests_on"\n  ON "acceptance" ("rests_on")'),
        ('CREATE INDEX "acceptance_target_by_replaces"\n  ON "acceptance_target" ("replaces")'),
        (
            'CREATE INDEX "acceptance_targets_in_force_by_acceptance_target"\n'
            '  ON "acceptance_targets_in_force" ("acceptance_target")'
        ),
        ('CREATE INDEX "accepted_category_by_acceptance"\n  ON "accepted_category" ("acceptance")'),
        ('CREATE INDEX "accepted_proposal_by_model"\n  ON "accepted_proposal" ("model")'),
        (
            'CREATE INDEX "automation_withdrawal_by_accepted_category"\n'
            '  ON "automation_withdrawal" ("accepted_category")'
        ),
        ('CREATE INDEX "begun_removal_by_begun"\n  ON "begun_removal" ("begun")'),
        (
            'CREATE INDEX "begun_version_by_author_parent_version"\n'
            '  ON "begun_version" ("author", "parent_version")'
        ),
        ('CREATE INDEX "blanked_answer_by_answer"\n  ON "blanked_answer" ("answer")'),
        (
            'CREATE INDEX "carried_field_by_dataset_version"\n'
            '  ON "carried_field" ("dataset_version")'
        ),
        (
            'CREATE INDEX "category_decision_by_dataset_version"\n'
            '  ON "category_decision" ("dataset_version")'
        ),
        ('CREATE INDEX "classification_owed_by_taken"\n  ON "classification_owed" ("taken")'),
        ('CREATE INDEX "classifier_by_reads_detector"\n  ON "classifier" ("reads_detector")'),
        (
            'CREATE INDEX "dataset_version_by_line_number"\n'
            '  ON "dataset_version" ("line", "number")'
        ),
        ('CREATE INDEX "dataset_version_by_parent"\n  ON "dataset_version" ("parent")'),
        (
            'CREATE INDEX "dataset_version_by_retraining_request"\n'
            '  ON "dataset_version" ("retraining_request")'
        ),
        ('CREATE INDEX "decision_notice_by_model"\n  ON "decision_notice" ("model")'),
        (
            'CREATE INDEX "deployment_station_by_deployment"\n'
            '  ON "deployment_station" ("deployment")'
        ),
        ('CREATE INDEX "detector_use_by_dataset_version"\n  ON "detector_use" ("dataset_version")'),
        ('CREATE INDEX "detector_use_by_detector"\n  ON "detector_use" ("detector")'),
        ('CREATE INDEX "epoch_by_training_run"\n  ON "epoch" ("training_run")'),
        ('CREATE INDEX "evaluation_by_dataset_version"\n  ON "evaluation" ("dataset_version")'),
        ('CREATE INDEX "evaluation_by_detector_in_use"\n  ON "evaluation" ("detector_in_use")'),
        ('CREATE INDEX "evaluation_by_model"\n  ON "evaluation" ("model")'),
        ('CREATE INDEX "evaluation_by_model_in_use"\n  ON "evaluation" ("model_in_use")'),
        (
            'CREATE INDEX "excluded_medium_by_dataset_version"\n'
            '  ON "excluded_medium" ("dataset_version")'
        ),
        ('CREATE INDEX "fill_owed_by_taken"\n  ON "fill_owed" ("taken")'),
        ('CREATE INDEX "held_medium_by_dataset_version"\n  ON "held_medium" ("dataset_version")'),
        (
            'CREATE INDEX "imported_medium_by_recorded_at_record_store_path"\n'
            '  ON "imported_medium" ("recorded_at", "record", "store_path")'
        ),
        ('CREATE INDEX "imported_medium_by_sequence"\n  ON "imported_medium" ("sequence")'),
        (
            'CREATE INDEX "judged_target_by_acceptance_target"\n'
            '  ON "judged_target" ("acceptance_target")'
        ),
        ('CREATE INDEX "judged_target_by_evaluation"\n  ON "judged_target" ("evaluation")'),
        ('CREATE INDEX "line_of_versions_by_name"\n  ON "line_of_versions" ("name")'),
        ('CREATE INDEX "line_of_versions_by_scope"\n  ON "line_of_versions" ("scope")'),
        ('CREATE INDEX "model_by_declared_version"\n  ON "model" ("declared_version")'),
        ('CREATE INDEX "model_decision_by_model"\n  ON "model_decision" ("model")'),
        ('CREATE INDEX "model_record_by_model"\n  ON "model_record" ("model")'),
        ('CREATE INDEX "model_removal_by_model"\n  ON "model_removal" ("model")'),
        ('CREATE INDEX "model_timing_by_model"\n  ON "model_timing" ("model")'),
        ('CREATE INDEX "model_use_by_inference_run"\n  ON "model_use" ("inference_run")'),
        ('CREATE INDEX "model_use_by_model"\n  ON "model_use" ("model")'),
        ('CREATE INDEX "moved_medium_by_medium"\n  ON "moved_medium" ("medium")'),
        ('CREATE INDEX "photo_owed_by_taken"\n  ON "photo_owed" ("taken")'),
        (
            'CREATE INDEX "predicted_category_by_prediction"\n'
            '  ON "predicted_category" ("prediction")'
        ),
        ('CREATE INDEX "prediction_by_evaluation"\n  ON "prediction" ("evaluation")'),
        ('CREATE INDEX "removed_box_by_box"\n  ON "removed_box" ("box")'),
        ('CREATE INDEX "removed_sequence_by_sequence"\n  ON "removed_sequence" ("sequence")'),
        ('CREATE INDEX "request_withdrawal_by_request"\n  ON "request_withdrawal" ("request")'),
        ('CREATE INDEX "retraining_request_by_concerns"\n  ON "retraining_request" ("concerns")'),
        ('CREATE INDEX "retraining_scope_by_request"\n  ON "retraining_scope" ("request")'),
        ('CREATE INDEX "review_notice_by_evaluation"\n  ON "review_notice" ("evaluation")'),
        ('CREATE INDEX "run_sequence_by_sequence"\n  ON "run_sequence" ("sequence")'),
        (
            'CREATE INDEX "setting_record_by_setting_subject"\n'
            '  ON "setting_record" ("setting", "subject")'
        ),
        (
            'CREATE INDEX "station_placement_by_dataset_version"\n'
            '  ON "station_placement" ("dataset_version")'
        ),
        ('CREATE INDEX "station_placement_by_follows"\n  ON "station_placement" ("follows")'),
        ('CREATE INDEX "track_box_by_track"\n  ON "track_box" ("track")'),
        ('CREATE INDEX "training_run_by_base_model"\n  ON "training_run" ("base_model")'),
        ('CREATE INDEX "training_run_by_continued_from"\n  ON "training_run" ("continued_from")'),
        ('CREATE INDEX "training_run_by_dataset_version"\n  ON "training_run" ("dataset_version")'),
        ('CREATE INDEX "training_run_by_model"\n  ON "training_run" ("model")'),
        (
            'CREATE INDEX "training_run_by_serves_evaluation"\n'
            '  ON "training_run" ("serves_evaluation")'
        ),
        ('CREATE INDEX "verdict_by_evaluation"\n  ON "verdict" ("evaluation")'),
        ('CREATE INDEX "version_removal_by_version"\n  ON "version_removal" ("version")'),
        ('CREATE INDEX "weights_deletion_by_model"\n  ON "weights_deletion" ("model")'),
        ('CREATE INDEX "withdrawn_sequence_by_sequence"\n  ON "withdrawn_sequence" ("sequence")'),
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
