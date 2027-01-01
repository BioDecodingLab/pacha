"""The tables of the SQLite file that only Annotation writes (D-1057).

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
    module=Module.ANNOTATION,
    statements=(
        (
            'CREATE TABLE "annotation_batch" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of its Batch row\n'
            '  "blind" INTEGER NOT NULL\n'
            '    CHECK ("blind" IN (0, 1)), -- bool\n'
            '  "held_off_offer" INTEGER NOT NULL\n'
            '    CHECK ("held_off_offer" IN (0, 1)), -- bool\n'
            '  "priority" INTEGER, -- Optional[int]\n'
            '  "sequences" TEXT NOT NULL, -- set[SequenceId]\n'
            '  "record" TEXT, -- Optional[RecordId]: the batch\'s last version\n'
            "  -- frozenset[ObservationFieldId]: the fields the batch's first record asks\n"
            '  "recorded_fields" TEXT NOT NULL,\n'
            "  -- bool: its first record arrived; false while it waits\n"
            '  "arrived" INTEGER NOT NULL\n'
            '    CHECK ("arrived" IN (0, 1)),\n'
            "  -- Optional[PrioritisedSetId]: the released set it was cut from\n"
            '  "cut_from" TEXT\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "annotation_batch_asked_fields" (\n'
            '  "annotation_batch" TEXT NOT NULL, -- A92: AnnotationBatch\n'
            '  "observation_field" TEXT NOT NULL, -- A92: ObservationField\n'
            '  PRIMARY KEY ("annotation_batch", "observation_field")\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "annotation_batch_version" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- RecordId: the record of the version\n'
            '  "batch" TEXT NOT NULL, -- BatchId: the annotation batch it versions\n'
            '  "supersedes" TEXT NOT NULL, -- RecordId: the version it replaced\n'
            "  -- bool: the hold off the offer that it gives\n"
            '  "held_off_offer" INTEGER NOT NULL\n'
            '    CHECK ("held_off_offer" IN (0, 1)),\n'
            '  "counts" INTEGER NOT NULL\n'
            '    CHECK ("counts" IN (0, 1)) -- bool: 0 once the arrival check refused it\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "answer" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of its Observation row\n'
            '  "answer_kind" TEXT NOT NULL, -- AnswerKind\n'
            '  "flagged" INTEGER NOT NULL\n'
            '    CHECK ("flagged" IN (0, 1)), -- bool\n'
            '  "comment" TEXT, -- Optional[str]\n'
            '  "time_taken" INTEGER, -- Optional[Duration]\n'
            '  "time_estimated" INTEGER NOT NULL\n'
            '    CHECK ("time_estimated" IN (0, 1)), -- bool\n'
            '  "author_role" TEXT, -- Optional[Role]\n'
            '  "not_counted_reason" TEXT, -- Optional[NotCountedReason]\n'
            '  "counted_later_at" TEXT, -- Optional[DateTime]\n'
            '  "counted" INTEGER NOT NULL\n'
            '    CHECK ("counted" IN (0, 1)), -- bool\n'
            '  "accepted_proposal" INTEGER NOT NULL\n'
            '    CHECK ("accepted_proposal" IN (0, 1)), -- bool\n'
            '  "reply_opened_at" TEXT, -- Optional[DateTime]\n'
            '  "locked" INTEGER NOT NULL\n'
            '    CHECK ("locked" IN (0, 1)), -- bool\n'
            '  "not_blind" INTEGER NOT NULL\n'
            '    CHECK ("not_blind" IN (0, 1)), -- bool\n'
            '  "blanked" INTEGER NOT NULL\n'
            '    CHECK ("blanked" IN (0, 1)), -- bool\n'
            '  "state" TEXT NOT NULL, -- AnswerState\n'
            '  "classified_by" TEXT NOT NULL, -- PersonId\n'
            '  "picked_views" TEXT NOT NULL, -- frozenset[MediaId]\n'
            '  "assignment" TEXT, -- A85: Assignment\n'
            '  "accepted_from" TEXT NOT NULL, -- frozenset[ModelId]: the models she accepted\n'
            "  -- Optional[bool]: whether the arrival check refused its record\n"
            '  "refused_on_arrival" INTEGER,\n'
            "  -- Optional[bool]: 1 while the species stops the answer; none before it was judged\n"
            '  "stopped_by_species" INTEGER\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "answer_accepted_proposals" (\n'
            '  "answer" TEXT NOT NULL, -- A90: Answer\n'
            '  "proposal" TEXT NOT NULL, -- A90: Proposal\n'
            '  PRIMARY KEY ("answer", "proposal")\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "answer_blanking" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- RecordId: the record of the version\n'
            '  "answer" TEXT NOT NULL, -- ObservationId: the answer it blanks\n'
            '  "author" TEXT NOT NULL, -- PersonId: who wrote the version\n'
            '  "counts" INTEGER NOT NULL\n'
            '    CHECK ("counts" IN (0, 1)) -- bool: 0 once the arrival check refused it\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "answer_marking" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- RecordId: the record of the version\n'
            '  "answer" TEXT NOT NULL, -- ObservationId: the answer it marks\n'
            '  "author" TEXT NOT NULL, -- PersonId: who wrote the version\n'
            '  "counts" INTEGER NOT NULL\n'
            '    CHECK ("counts" IN (0, 1)) -- bool: 0 once the arrival check refused it\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "answer_reply_opening" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- RecordId: the record of the version\n'
            '  "answer" TEXT NOT NULL, -- ObservationId: the flagged answer it opens\n'
            '  "author" TEXT NOT NULL, -- PersonId: who wrote the version\n'
            '  "opened_at" TEXT NOT NULL, -- DateTime (D-371): when she opened the reply\n'
            "  -- Optional[DateTime]: the arrival stamp; none while it waits\n"
            '  "arrived_at" TEXT,\n'
            '  "counts" INTEGER NOT NULL\n'
            '    CHECK ("counts" IN (0, 1)) -- bool: 0 once the arrival check refused it\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "answer_view_flank" (\n'
            '  "answer" TEXT NOT NULL, -- ObservationId: the answer that marks the view\n'
            '  "medium" TEXT NOT NULL, -- MediaId: the view\n'
            '  "flank" TEXT NOT NULL, -- Flank: the flank that the view shows\n'
            '  PRIMARY KEY ("answer", "medium")\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "arrived_take" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- AssignmentId: the take, counted or refused\n'
            '  "holder" TEXT NOT NULL, -- PersonId\n'
            '  "kind" TEXT NOT NULL, -- AssignmentKind: the work of its batch\n'
            "  -- bool: the holder held a role for that work at the take's arrival or earlier\n"
            '  "qualified" INTEGER NOT NULL\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "assignment" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the Assignment\n'
            '  "issued_at" TEXT NOT NULL, -- DateTime\n'
            '  "opened_at" TEXT, -- Optional[DateTime]\n'
            '  "time_limit" INTEGER, -- Optional[Duration]\n'
            '  "kind" TEXT NOT NULL, -- AssignmentKind\n'
            '  "last_answer_at" TEXT, -- Optional[DateTime]\n'
            '  "completed_at" TEXT, -- Optional[DateTime]\n'
            '  "state" TEXT NOT NULL, -- AssignmentState\n'
            '  "holder" TEXT NOT NULL, -- PersonId\n'
            '  "assigned_by" TEXT NOT NULL -- PersonId\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "assignment_closing" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the AssignmentClosing\n'
            '  "closed_at" TEXT NOT NULL, -- DateTime\n'
            '  "assignment" TEXT NOT NULL, -- A201: Assignment\n'
            "  -- Optional[JSON]: the escalated fields that still waited; none for a batch\n"
            '  "fields_left" TEXT\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "audit" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the Audit\n'
            '  "made_at" TEXT NOT NULL, -- DateTime\n'
            '  "flagged_annotators" TEXT NOT NULL, -- frozenset[PersonId]\n'
            '  "ran_under" TEXT NOT NULL -- A236: ConsensusRule\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "audit_disagreement" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the AuditDisagreement\n'
            '  "found_by" TEXT NOT NULL, -- AuditModel\n'
            '  "confidence" REAL NOT NULL, -- float\n'
            '  "audit" TEXT NOT NULL, -- A129: Audit\n'
            '  "field_of_a_sequence" TEXT NOT NULL, -- A130: FieldOfASequence\n'
            '  "preferred_value" TEXT NOT NULL, -- A131: FieldValue\n'
            '  "named_field" TEXT -- Optional[FieldOfASequenceId]: its record\'s, once matched\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "batch" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the Batch\n'
            '  "code" TEXT NOT NULL, -- BatchCode\n'
            '  "cancel_reason" TEXT, -- Optional[str]\n'
            '  "deleted_at" TEXT, -- Optional[DateTime]\n'
            '  "difficulty_override" TEXT, -- Optional[BatchDifficulty]\n'
            '  "computed_difficulty" TEXT NOT NULL, -- BatchDifficulty\n'
            '  "completed_at" TEXT, -- Optional[DateTime]\n'
            '  "state" TEXT NOT NULL, -- BatchState\n'
            '  "on_offer" INTEGER NOT NULL\n'
            '    CHECK ("on_offer" IN (0, 1)), -- bool\n'
            '  "coordinators_only" INTEGER NOT NULL\n'
            '    CHECK ("coordinators_only" IN (0, 1)), -- bool\n'
            '  "survey" TEXT, -- Optional[SurveyId]\n'
            "  -- Optional[PartitionLockId]: the lock whose acceptance made the batch\n"
            '  "partition_lock" TEXT\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "batch_act" (\n'
            "  -- ActId: the act that each of its records names\n"
            '  "id" TEXT NOT NULL PRIMARY KEY,\n'
            "  -- bool: 1 when the act was the earliest on each batch it names\n"
            '  "counts" INTEGER NOT NULL\n'
            '    CHECK ("counts" IN (0, 1)),\n'
            '  "batches" TEXT NOT NULL, -- JSON list of BatchId: the batches the act names\n'
            '  "author" TEXT, -- Optional[PersonId]: the coordinator who wrote the act\n'
            "  -- JSON: the act's mark, which get_batch_change_result reads\n"
            '  "mark" TEXT NOT NULL\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "batch_assignment" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of its Assignment row\n'
            '  "covered_sequences" TEXT NOT NULL, -- set[SequenceId]\n'
            '  "batch" TEXT NOT NULL -- A7: Batch\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "batch_membership" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the BatchMembership\n'
            '  "rank" INTEGER, -- Optional[int]\n'
            '  "period" TEXT NOT NULL, -- Interval[DateTime]\n'
            '  "held" INTEGER NOT NULL\n'
            '    CHECK ("held" IN (0, 1)), -- bool\n'
            '  "freed_because" TEXT, -- Optional[MembershipEnd]\n'
            '  "sequence" TEXT NOT NULL, -- SequenceId\n'
            '  "batch" TEXT NOT NULL, -- A231: AnnotationBatch\n'
            '  "freeing" TEXT, -- A233: Freeing\n'
            "  -- bool: its record arrived; false while it waits\n"
            '  "arrived" INTEGER NOT NULL\n'
            '    CHECK ("arrived" IN (0, 1))\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "behaviour_span" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the BehaviourSpan\n'
            '  "span" TEXT NOT NULL, -- Interval[DateTime]\n'
            '  "observation" TEXT NOT NULL, -- A88: Observation\n'
            '  "value" TEXT NOT NULL, -- A89: FieldValue\n'
            '  "arrived_at" TEXT -- Optional[DateTime] (D-371): none while it waits\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "bounding_box" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the BoundingBox\n'
            '  "box" TEXT NOT NULL, -- Box\n'
            '  "kind" TEXT NOT NULL, -- BoxKind\n'
            '  "score" REAL, -- Optional[float]\n'
            '  "instant" INTEGER, -- Optional[Duration]\n'
            '  "medium" TEXT NOT NULL, -- MediaId\n'
            '  "observation" TEXT NOT NULL, -- A13: Observation\n'
            '  "track" TEXT NOT NULL, -- A59: Track\n'
            '  "drawn_track" TEXT, -- Optional[TrackId]: its record\'s, once matched\n'
            '  "arrived_at" TEXT -- Optional[DateTime] (D-371): none while it waits\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "box_in_force" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- UUID: derived from the track and the frame\n'
            '  "sequence" TEXT NOT NULL, -- SequenceId: the animal\'s sequence\n'
            "  -- TrackId: the track on which the animal's answers count\n"
            '  "track" TEXT NOT NULL,\n'
            '  "medium" TEXT NOT NULL, -- MediaId: the photo or the clip\n'
            '  "instant" INTEGER, -- Optional[Duration]: microseconds into the clip\n'
            '  "box" TEXT NOT NULL -- Box\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "calibration" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the Calibration\n'
            '  "signed_at" TEXT NOT NULL, -- DateTime\n'
            '  "arrived_at" TEXT NOT NULL, -- DateTime\n'
            '  "number" INTEGER NOT NULL, -- int\n'
            '  "accepted_by" TEXT NOT NULL, -- PersonId\n'
            '  "weighed_people" TEXT NOT NULL, -- frozenset[PersonId]\n'
            '  "computed_under" TEXT NOT NULL, -- A115: ConsensusRule\n'
            '  "replaced" TEXT, -- A116: Calibration\n'
            '  "audit" TEXT, -- A237: Audit\n'
            '  "arrived_record" TEXT NOT NULL -- RecordId: the record whose arrival it took\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "calibration_prepared" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the CalibrationPrepared\n'
            '  "organisation" TEXT NOT NULL, -- OrganisationId\n'
            '  "coordinators" TEXT NOT NULL -- frozenset[PersonId]\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "cancellation" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of its AssignmentClosing row\n'
            '  "reason" TEXT NOT NULL -- str\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "catalogue_version" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- RecordId: the record of the version\n'
            '  "entity" TEXT NOT NULL, -- the individual or characteristic it versions\n'
            '  "number" INTEGER NOT NULL, -- int: 1 for the record that creates it\n'
            '  "supersedes" TEXT, -- Optional[RecordId]: the version replaced\n'
            '  "body" TEXT NOT NULL, -- JSON: the entity as the version gives it\n'
            '  "arrived_stamp" TEXT, -- Optional[DateTime] (D-1091): its arrival\n'
            '  "counts" INTEGER NOT NULL, -- bool: judged once, when the record arrives\n'
            '  "author" TEXT NOT NULL -- PersonId: who wrote the record (D-580)\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "characteristic" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the Characteristic\n'
            '  "wording" TEXT NOT NULL, -- MultilingualText\n'
            '  "species" TEXT NOT NULL, -- A73: Species\n'
            '  "record" TEXT NOT NULL -- RecordId: the record of the version shown\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "closed_guide" (\n'
            "  -- PersonId: who skipped or finished the guide\n"
            '  "person" TEXT NOT NULL PRIMARY KEY\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "consensus_rule" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the ConsensusRule\n'
            '  "number" INTEGER NOT NULL, -- int\n'
            '  "signed_at" TEXT NOT NULL, -- DateTime\n'
            '  "arrived_at" TEXT NOT NULL, -- DateTime\n'
            '  "in_force" TEXT NOT NULL, -- Interval[DateTime]\n'
            '  "ordinary_target" REAL NOT NULL, -- float\n'
            '  "sensitive_target" REAL NOT NULL, -- float\n'
            '  "annotator_starting_reliability" REAL NOT NULL, -- float\n'
            '  "expert_starting_reliability" REAL NOT NULL, -- float\n'
            '  "minimum_agreeing_people" INTEGER NOT NULL, -- int\n'
            '  "animal_answer_weight" REAL NOT NULL, -- float\n'
            '  "blank_answer_weight" REAL NOT NULL, -- float\n'
            '  "blank_minimum_annotators" INTEGER NOT NULL, -- int\n'
            '  "detector_blank_weight" REAL NOT NULL, -- float\n'
            '  "answers_before_experts" INTEGER NOT NULL, -- int\n'
            '  "sensitive_species_experts" INTEGER NOT NULL, -- int\n'
            '  "annotators_beside_one_expert" INTEGER NOT NULL, -- int\n'
            '  "individual_needs_expert" INTEGER NOT NULL\n'
            '    CHECK ("individual_needs_expert" IN (0, 1)), -- bool\n'
            '  "count_tolerance_share" REAL NOT NULL, -- float\n'
            '  "blank_audit_share" REAL NOT NULL, -- float\n'
            '  "random_check_share" REAL NOT NULL, -- float\n'
            '  "audit_line" REAL NOT NULL, -- float\n'
            '  "box_match_overlap" REAL NOT NULL, -- float\n'
            '  "organisation" TEXT NOT NULL, -- OrganisationId\n'
            '  "organisation_ruled" TEXT, -- Optional[OrganisationId]\n'
            '  "signed_by" TEXT NOT NULL, -- PersonId\n'
            '  "replaces" TEXT, -- A205: ConsensusRule\n'
            '  "arrived_record" TEXT NOT NULL -- RecordId: the record of its arrival\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "discard" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the Discard\n'
            '  "discarded_at" TEXT NOT NULL, -- DateTime\n'
            '  "reason" TEXT NOT NULL, -- str\n'
            '  "arrived_stamp" TEXT NOT NULL -- DateTime (D-1091): its arrival\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "discard_discarded_answers" (\n'
            '  "discard" TEXT NOT NULL, -- A200: Discard\n'
            '  "answer" TEXT NOT NULL, -- A200: Answer\n'
            '  PRIMARY KEY ("discard", "answer")\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "drawing_weight" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the DrawingWeight\n'
            '  "box_miss" REAL NOT NULL, -- float\n'
            '  "box_weight" REAL NOT NULL, -- float\n'
            '  "span_weight" REAL NOT NULL, -- float\n'
            '  "calibration" TEXT NOT NULL, -- CalibrationId: the calibration that weighs her\n'
            '  "person" TEXT NOT NULL -- PersonId: the weighed person\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "escalation" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of its Assignment row\n'
            "  -- bool: its record arrived and counted; false while it waits\n"
            '  "arrived" INTEGER NOT NULL\n'
            '    CHECK ("arrived" IN (0, 1)),\n'
            "  -- Optional[RecordId]: the record that left it nothing to answer (UC-19 E7)\n"
            '  "settled_by" TEXT\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "escalation_escalated_fields" (\n'
            '  "escalation" TEXT NOT NULL, -- A94: Escalation\n'
            '  "field_of_a_sequence" TEXT NOT NULL, -- A94: FieldOfASequence\n'
            "  -- Optional[FieldOfASequenceId]: its record's, once matched\n"
            '  "named_field" TEXT,\n'
            '  PRIMARY KEY ("escalation", "field_of_a_sequence")\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "experts_check" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the check, the same on every computer\n'
            '  "organisation" TEXT NOT NULL, -- OrganisationId\n'
            "  -- bool: it draws from the organisation, not from its surveys alone\n"
            '  "whole" INTEGER NOT NULL\n'
            '    CHECK ("whole" IN (0, 1)),\n'
            "  -- JSON list of SurveyId: the campaigns that it served\n"
            '  "surveys" TEXT NOT NULL,\n'
            '  "started_at" TEXT NOT NULL, -- DateTime (D-371): the arrival that started it\n'
            "  -- RecordId: the last record that set the check\n"
            '  "started_record" TEXT NOT NULL,\n'
            '  "experts" TEXT NOT NULL, -- JSON list of PersonId: the experts taking part\n'
            '  "sequences" TEXT NOT NULL -- JSON list of SequenceId: the sequences drawn\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "experts_check_waiting" (\n'
            "  -- OrganisationId: its next check waits\n"
            '  "organisation" TEXT NOT NULL PRIMARY KEY\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "field_consensus_setting" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the FieldConsensusSetting\n'
            '  "agreeing_answers" INTEGER NOT NULL, -- int\n'
            '  "consensus_rule" TEXT NOT NULL, -- A114: ConsensusRule\n'
            '  "observation_field" TEXT NOT NULL -- A114: ObservationField\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "field_of_a_sequence" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the FieldOfASequence\n'
            '  "state" TEXT NOT NULL, -- FieldState\n'
            '  "final_kind" TEXT, -- Optional[FinalKind]\n'
            '  "final_number" REAL, -- Optional[float]\n'
            '  "lead" REAL NOT NULL, -- float\n'
            '  "answers_still_needed" INTEGER NOT NULL, -- int\n'
            '  "needs_another_expert" INTEGER NOT NULL\n'
            '    CHECK ("needs_another_expert" IN (0, 1)), -- bool\n'
            '  "final_under_waiver" INTEGER NOT NULL\n'
            '    CHECK ("final_under_waiver" IN (0, 1)), -- bool\n'
            '  "names_sensitive_species" INTEGER NOT NULL\n'
            '    CHECK ("names_sensitive_species" IN (0, 1)), -- bool\n'
            '  "disputed_blank" INTEGER NOT NULL\n'
            '    CHECK ("disputed_blank" IN (0, 1)), -- bool\n'
            '  "sequence" TEXT NOT NULL, -- SequenceId\n'
            '  "shown_by" TEXT NOT NULL, -- frozenset[PersonId]\n'
            '  "field" TEXT NOT NULL, -- A82: ObservationField\n'
            '  "track" TEXT, -- A83: Track\n'
            '  "final_stamp" TEXT, -- Optional[DateTime]: when it last became Final\n'
            '  "final_record" TEXT, -- Optional[RecordId]: that arrival\'s record\n'
            '  "final_blank" INTEGER\n'
            '    CHECK ("final_blank" IN (0, 1)), -- Optional[bool]: Final as blank\n'
            '  "number_ahead" REAL, -- Optional[float]: its number ahead, not Final\n'
            "  -- Optional[bool]: an expert's answer took it out of Final\n"
            '  "reopened_by_expert" INTEGER\n'
            '    CHECK ("reopened_by_expert" IN (0, 1)),\n'
            '  "arrived_at" TEXT, -- Optional[DateTime] (D-371): none while it waits\n'
            "  -- bool: a record of it was refused, or a match made it or its arrival\n"
            '  "refused" INTEGER NOT NULL\n'
            '    CHECK ("refused" IN (0, 1)),\n'
            '  "arrived_by_match" INTEGER, -- Optional[bool]: a match gave its arrival\n'
            '  "made_here" INTEGER -- Optional[bool]: a match made it here alone\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "field_of_a_sequence_final_ranks" (\n'
            '  "field_of_a_sequence" TEXT NOT NULL, -- FieldOfASequenceId: a species field\n'
            '  "rank" TEXT NOT NULL, -- TaxonRank: a rank that is Final\n'
            '  "taxon" TEXT NOT NULL, -- Taxon (consensus.taxa): the taxon agreed at the rank\n'
            '  "field_value" TEXT, -- Optional[FieldValueId]: the list\'s value of it\n'
            '  PRIMARY KEY ("field_of_a_sequence", "rank")\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "field_of_a_sequence_final_values" (\n'
            '  "field_of_a_sequence" TEXT NOT NULL, -- A84: FieldOfASequence, Final\n'
            '  "field_value" TEXT NOT NULL, -- A84: FieldValue, a value it reached\n'
            '  PRIMARY KEY ("field_of_a_sequence", "field_value")\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "field_of_a_sequence_values_ahead" (\n'
            '  "field_of_a_sequence" TEXT NOT NULL, -- FieldOfASequenceId: not Final\n'
            '  "field_value" TEXT NOT NULL, -- FieldValueId: a value its vote puts ahead\n'
            '  PRIMARY KEY ("field_of_a_sequence", "field_value")\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "field_reliability" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of its Reliability row\n'
            '  "field" TEXT NOT NULL -- A122: ObservationField\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "field_state_change" (\n'
            '  "sequence" TEXT NOT NULL, -- SequenceId\n'
            "  -- ObservationFieldId: over every animal of the sequence\n"
            '  "field" TEXT NOT NULL,\n'
            '  "exchange" TEXT NOT NULL, -- the exchange whose records changed it\n'
            '  "started_at" TEXT NOT NULL, -- DateTime (D-371): when that exchange began\n'
            '  "state_before" TEXT NOT NULL, -- FieldState: before the exchange\n'
            '  "state_after" TEXT NOT NULL, -- FieldState: after its last record so far\n'
            '  "arrived_at" TEXT NOT NULL, -- DateTime (D-1091): the arrival of that record\n'
            '  "record" TEXT NOT NULL, -- RecordId: that record, which breaks a tie of stamps\n'
            '  PRIMARY KEY ("sequence", "field", "exchange")\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "field_value" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the FieldValue\n'
            '  "name" TEXT NOT NULL, -- MultilingualText\n'
            '  "definition" TEXT, -- Optional[MultilingualText]\n'
            '  "shown_first" INTEGER NOT NULL\n'
            '    CHECK ("shown_first" IN (0, 1)), -- bool\n'
            '  "camtrap_term" TEXT, -- Optional[str]\n'
            '  "added_at" TEXT NOT NULL, -- DateTime\n'
            '  "retired" INTEGER NOT NULL\n'
            '    CHECK ("retired" IN (0, 1)), -- bool\n'
            '  "field" TEXT NOT NULL, -- A65: ObservationField\n'
            '  "position" INTEGER NOT NULL -- int: its place in its field\'s list, from 0\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "field_value_replacing_values" (\n'
            '  "replaced_values" TEXT NOT NULL, -- A198: FieldValue\n'
            '  "replacing_values" TEXT NOT NULL, -- A198: FieldValue\n'
            '  PRIMARY KEY ("replaced_values", "replacing_values")\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "field_version" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- RecordId: the record of the version\n'
            '  "entity" TEXT NOT NULL, -- the field, value or setting it versions\n'
            '  "record_type" TEXT NOT NULL, -- the record\'s type: its kind of entity\n'
            '  "number" INTEGER NOT NULL, -- int: 1 for the record that creates it\n'
            '  "supersedes" TEXT, -- Optional[RecordId]: the version replaced\n'
            '  "author" TEXT NOT NULL, -- PersonId: who signed the version (D-932)\n'
            '  "body" TEXT NOT NULL, -- JSON: the entity as the version gives it\n'
            '  "arrived_stamp" TEXT, -- Optional[DateTime] (D-1091): its arrival\n'
            '  "counts" INTEGER NOT NULL -- bool: judged once, when the record arrives\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "final_sequence" (\n'
            '  "sequence" TEXT NOT NULL PRIMARY KEY, -- SequenceId: its fields are all Final\n'
            '  "organisation" TEXT NOT NULL -- OrganisationId\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "final_sequence_surveys" (\n'
            "  -- SurveyId: an annotation batch of it held the sequence\n"
            '  "survey" TEXT NOT NULL,\n'
            '  "sequence" TEXT NOT NULL, -- SequenceId: its fields are all Final\n'
            '  PRIMARY KEY ("survey", "sequence")\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "freeing" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the Freeing\n'
            '  "freed_at" TEXT NOT NULL, -- DateTime\n'
            '  "reason" TEXT NOT NULL, -- str\n'
            '  "arrived_stamp" TEXT NOT NULL -- DateTime (D-1091): its arrival\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "give_back" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the GiveBack\n'
            '  "given_back_at" TEXT NOT NULL, -- DateTime\n'
            '  "reason" TEXT NOT NULL, -- str\n'
            '  "escalation" TEXT NOT NULL, -- A234: Escalation\n'
            '  "field" TEXT NOT NULL, -- A235: FieldOfASequence\n'
            '  "named_field" TEXT -- Optional[FieldOfASequenceId]: its record\'s, once matched\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "group_consensus_setting" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the GroupConsensusSetting\n'
            '  "accepted_rank" TEXT NOT NULL, -- TaxonRank\n'
            '  "consensus_rule" TEXT NOT NULL, -- A207: ConsensusRule\n'
            '  "species_group" TEXT NOT NULL -- A207: SpeciesGroup\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "group_reliability" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of its Reliability row\n'
            '  "species_group" TEXT NOT NULL -- A121: SpeciesGroup\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "hand_back" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of its AssignmentClosing row\n'
            '  "reason" TEXT NOT NULL, -- HandBackReason\n'
            '  "note" TEXT -- Optional[str]\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "held_field" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the HeldField\n'
            '  "period" TEXT NOT NULL, -- Interval[DateTime]\n'
            '  "held" INTEGER NOT NULL\n'
            '    CHECK ("held" IN (0, 1)), -- bool\n'
            '  "review_batch" TEXT NOT NULL, -- A93: ReviewBatch\n'
            '  "field_of_a_sequence" TEXT NOT NULL, -- A93: FieldOfASequence\n'
            '  "passed_by" TEXT, -- Optional[PersonId]: who passed the field on\n'
            '  "named_field" TEXT -- Optional[FieldOfASequenceId]: its record\'s, once matched\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "individual" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the Individual\n'
            '  "code" TEXT, -- Optional[str]\n'
            '  "description" TEXT, -- Optional[str]\n'
            '  "confirmed" INTEGER NOT NULL\n'
            '    CHECK ("confirmed" IN (0, 1)), -- bool\n'
            '  "deleted_at" TEXT, -- Optional[DateTime]\n'
            '  "state" TEXT NOT NULL, -- IndividualState\n'
            '  "last_seen" TEXT, -- Optional[DateTime]\n'
            '  "sighting_count" INTEGER NOT NULL, -- int\n'
            '  "species" TEXT NOT NULL, -- A72: Species\n'
            '  "version" INTEGER NOT NULL, -- int: the number of the version shown\n'
            '  "record" TEXT NOT NULL -- RecordId: the record of the version shown\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "individual_characteristics" (\n'
            '  "individual" TEXT NOT NULL, -- A74: Individual\n'
            '  "characteristic" TEXT NOT NULL, -- A74: Characteristic\n'
            '  PRIMARY KEY ("individual", "characteristic")\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "last_batch_size" (\n'
            '  "coordinator" TEXT NOT NULL, -- PersonId\n'
            '  "kind" TEXT NOT NULL, -- BatchKind\n'
            '  "size" INTEGER NOT NULL, -- int: the size of her last accepted request\n'
            '  PRIMARY KEY ("coordinator", "kind")\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "late_answer_decision" (\n'
            '  "record" TEXT NOT NULL, -- RecordId: the decision to count\n'
            '  "answer" TEXT NOT NULL, -- ObservationId: an answer that it names\n'
            '  PRIMARY KEY ("record", "answer")\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "medium_file_state" (\n'
            '  "record" TEXT NOT NULL PRIMARY KEY, -- RecordId: one counted CardMedium record\n'
            '  "medium" TEXT NOT NULL, -- MediaId: the medium that the record gives\n'
            '  "sequence" TEXT NOT NULL, -- SequenceId: its sequence by that record\n'
            '  "file_state" TEXT NOT NULL, -- FileState: its file by that record\n'
            '  "recorded_at" TEXT NOT NULL, -- DateTime (D-371): the record\'s time\n'
            '  "changed_at" TEXT, -- Optional[DateTime] (D-371): what places the change\n'
            '  "act" TEXT, -- Optional[NamedAct]: the act that names itself\n'
            '  "is_import" INTEGER NOT NULL\n'
            '    CHECK ("is_import" IN (0, 1)) -- bool: an import brought the file\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "merge" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the Merge\n'
            '  "merged_at" TEXT NOT NULL, -- DateTime\n'
            '  "undone_at" TEXT, -- Optional[DateTime]\n'
            '  "kept" TEXT NOT NULL, -- A77: Individual\n'
            '  "absorbed" TEXT NOT NULL -- A78: Individual\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "message" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the Message\n'
            '  "text" TEXT, -- Optional[str]\n'
            '  "written_at" TEXT NOT NULL, -- DateTime\n'
            '  "author_role" TEXT NOT NULL, -- Role\n'
            '  "instant" INTEGER, -- Optional[Duration]\n'
            '  "erased" INTEGER NOT NULL\n'
            '    CHECK ("erased" IN (0, 1)), -- bool\n'
            '  "sequence" TEXT NOT NULL, -- SequenceId\n'
            '  "author" TEXT NOT NULL, -- PersonId\n'
            '  "addressed_to" TEXT, -- Optional[PersonId]\n'
            '  "points_to" TEXT, -- Optional[MediaId]\n'
            '  "replies_to" TEXT, -- A100: Message\n'
            '  "flagged_answer" TEXT, -- A102: Answer\n'
            '  "escalation" TEXT, -- A103: Escalation\n'
            '  "field_of_a_sequence" TEXT NOT NULL, -- A95: FieldOfASequence\n'
            '  "counted" INTEGER NOT NULL\n'
            '    CHECK ("counted" IN (0, 1)), -- bool: 0 once the arrival check refused it\n'
            '  "arrived" INTEGER, -- Optional[bool]: 1 once its record arrived\n'
            '  "named_field" TEXT -- Optional[FieldOfASequenceId]: its record\'s, once matched\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "message_erasure" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the MessageErasure\n'
            '  "erased_at" TEXT NOT NULL, -- DateTime\n'
            '  "reason" TEXT NOT NULL, -- str\n'
            '  "erased_by" TEXT NOT NULL, -- PersonId\n'
            '  "message" TEXT NOT NULL -- A203: Message\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "model_precision" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the ModelPrecision\n'
            '  "precision" REAL NOT NULL, -- float\n'
            '  "model" TEXT NOT NULL, -- ModelId\n'
            '  "calibration" TEXT NOT NULL, -- A126: Calibration\n'
            '  "value" TEXT NOT NULL -- A128: FieldValue\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "not_public_mark" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the NotPublicMark\n'
            '  "lifted" INTEGER NOT NULL\n'
            '    CHECK ("lifted" IN (0, 1)), -- bool\n'
            '  "medium" TEXT NOT NULL, -- MediaId\n'
            '  "lifted_by" TEXT, -- Optional[PersonId]\n'
            '  "set_by" TEXT -- A61: Observation\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "number_field" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of its ObservationField row\n'
            '  "unit" TEXT NOT NULL -- str\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "number_field_setting" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the NumberFieldSetting\n'
            '  "range" TEXT NOT NULL, -- Interval[float]\n'
            '  "tolerance" REAL NOT NULL, -- float\n'
            '  "consensus_rule" TEXT NOT NULL, -- A238: ConsensusRule\n'
            '  "number_field" TEXT NOT NULL -- A238: NumberField\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "observation" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the Observation\n'
            '  "classification_method" TEXT NOT NULL, -- ClassificationMethod\n'
            '  "classification_timestamp" TEXT NOT NULL, -- DateTime\n'
            '  "arrived_at" TEXT, -- Optional[DateTime]\n'
            '  "number_value" REAL, -- Optional[float]\n'
            '  "sequence" TEXT NOT NULL, -- SequenceId\n'
            '  "field_of_a_sequence" TEXT NOT NULL, -- A80: FieldOfASequence\n'
            '  "named_individual" TEXT, -- A87: Individual\n'
            '  "named_field" TEXT -- Optional[FieldOfASequenceId]: its record\'s, once matched\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "observation_field" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the ObservationField\n'
            '  "name" TEXT NOT NULL, -- MultilingualText\n'
            '  "description" TEXT, -- Optional[MultilingualText]\n'
            '  "kind" TEXT NOT NULL, -- FieldKind\n'
            '  "several_values" INTEGER NOT NULL\n'
            '    CHECK ("several_values" IN (0, 1)), -- bool\n'
            '  "answer_granularity" TEXT NOT NULL, -- AnswerGranularity\n'
            '  "level_of_measurement" TEXT NOT NULL, -- LevelOfMeasurement\n'
            '  "fixed" INTEGER NOT NULL\n'
            '    CHECK ("fixed" IN (0, 1)), -- bool\n'
            '  "retired" INTEGER NOT NULL\n'
            '    CHECK ("retired" IN (0, 1)), -- bool\n'
            '  "readers" TEXT NOT NULL, -- FieldReaders\n'
            '  "model_on" INTEGER NOT NULL\n'
            '    CHECK ("model_on" IN (0, 1)), -- bool\n'
            '  "camtrap_column" TEXT, -- Optional[str]\n'
            '  "has_standard_column" INTEGER NOT NULL\n'
            '    CHECK ("has_standard_column" IN (0, 1)), -- bool\n'
            '  "models" TEXT NOT NULL, -- set[ModelId]\n'
            '  "organisation" TEXT NOT NULL -- OrganisationId\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "observation_field_dependents" (\n'
            '  "depends_on" TEXT NOT NULL, -- A66: ObservationField\n'
            '  "dependents" TEXT NOT NULL, -- A66: ObservationField\n'
            '  PRIMARY KEY ("depends_on", "dependents")\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "observation_values" (\n'
            '  "observation" TEXT NOT NULL, -- A86: Observation\n'
            '  "field_value" TEXT NOT NULL, -- A86: FieldValue\n'
            '  PRIMARY KEY ("observation", "field_value")\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "organisation_settings" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the OrganisationSettings\n'
            '  "organisation" TEXT NOT NULL, -- OrganisationId\n'
            '  "assignment_idle_days" INTEGER NOT NULL, -- int\n'
            '  "reminder_field_count" INTEGER NOT NULL, -- int\n'
            '  "reminder_wait_days" INTEGER NOT NULL, -- int\n'
            '  "national_threat_list" TEXT, -- Optional[str]\n'
            '  "experts_check_size" INTEGER NOT NULL, -- int\n'
            '  "calibration_clock_on" INTEGER NOT NULL\n'
            '    CHECK ("calibration_clock_on" IN (0, 1)), -- bool\n'
            '  "has_active_expert" INTEGER NOT NULL\n'
            '    CHECK ("has_active_expert" IN (0, 1)), -- bool\n'
            '  "calibration_schedule" TEXT, -- Optional[Schedule]\n'
            '  "experts_check" TEXT NOT NULL, -- JSON: when the check runs and who takes part\n'
            '  "check_arrived_at" TEXT, -- Optional[DateTime]: when that check arrived\n'
            '  "check_arrived_record" TEXT -- Optional[RecordId]: the record that set it\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "partition_lock" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the PartitionLock\n'
            '  "holder" TEXT NOT NULL, -- PersonId\n'
            '  "scope" TEXT NOT NULL -- PartitionScope\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "prioritised_set" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the PrioritisedSet\n'
            '  "released_at" TEXT NOT NULL, -- DateTime\n'
            '  "size" INTEGER NOT NULL, -- int\n'
            '  "sequences" TEXT NOT NULL, -- set[SequenceId]\n'
            '  "ranked_by" TEXT NOT NULL, -- ModelId\n'
            '  "released_by" TEXT NOT NULL -- PersonId\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "proposal" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of its Observation row\n'
            '  "classification_probability" REAL, -- Optional[float]\n'
            '  "model_category" TEXT, -- Optional[str]\n'
            '  "proposed_by" TEXT NOT NULL, -- ModelId\n'
            '  "inference_run" TEXT NOT NULL -- InferenceRunId\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "reassignment" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of its AssignmentClosing row\n'
            '  "reason" TEXT NOT NULL, -- str\n'
            '  "replacement" TEXT NOT NULL -- A202: Assignment\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "reference_photo" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the ReferencePhoto\n'
            '  "flank" TEXT NOT NULL, -- Flank\n'
            '  "best" INTEGER NOT NULL\n'
            '    CHECK ("best" IN (0, 1)), -- bool\n'
            '  "added_at" TEXT NOT NULL, -- DateTime\n'
            '  "medium" TEXT NOT NULL, -- MediaId\n'
            '  "individual" TEXT NOT NULL, -- A75: Individual\n'
            '  "record" TEXT NOT NULL -- RecordId: the photo\'s last record\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "reference_photo_change" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- RecordId: the photo\'s record or its removal\n'
            '  "photo" TEXT NOT NULL, -- ReferencePhotoId: the photo it changes\n'
            '  "act" TEXT NOT NULL, -- RecordId: the individual\'s version of the act\n'
            '  "change" TEXT NOT NULL, -- PhotoChange: added, best or removed\n'
            '  "body" TEXT NOT NULL -- JSON: the photo as the change leaves it\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "reliability" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the Reliability\n'
            '  "value" REAL NOT NULL, -- float\n'
            '  "easy_score" REAL, -- Optional[float]\n'
            '  "hard_score" REAL, -- Optional[float]\n'
            '  "at_bound" INTEGER NOT NULL\n'
            '    CHECK ("at_bound" IN (0, 1)), -- bool\n'
            '  "person" TEXT NOT NULL, -- PersonId\n'
            '  "calibration" TEXT NOT NULL -- A119: Calibration\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "removal_record" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the RemovalRecord\n'
            '  "removed" TEXT NOT NULL, -- RecordId\n'
            "  -- Optional[DateTime]: when a counted removal of a track arrived\n"
            '  "arrived_at" TEXT,\n'
            '  "counts_on" TEXT -- Optional[TrackId]: where a matched track counts\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "reopened_field" (\n'
            "  -- RecordId: the record that took the field out of Final\n"
            '  "record" TEXT NOT NULL,\n'
            '  "field_of_a_sequence" TEXT NOT NULL, -- FieldOfASequenceId\n'
            "  -- JSON: each PersonId whose answer still counts after the record\n"
            '  "authors" TEXT NOT NULL,\n'
            '  PRIMARY KEY ("record", "field_of_a_sequence")\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "review_batch" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of its Batch row\n'
            '  "is_experts_check" INTEGER NOT NULL\n'
            '    CHECK ("is_experts_check" IN (0, 1)), -- bool\n'
            '  "cut_by" TEXT, -- A110: SpeciesGroup\n'
            '  "checked_by" TEXT -- Optional[PersonId]: the expert of an experts\' check\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "review_queue_entry" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the ReviewQueueEntry\n'
            '  "reason" TEXT NOT NULL, -- ReviewReason\n'
            '  "entered_queue_at" TEXT NOT NULL, -- DateTime\n'
            '  "waiting" INTEGER NOT NULL\n'
            '    CHECK ("waiting" IN (0, 1)), -- bool\n'
            '  "raised_by" TEXT, -- Optional[PersonId]\n'
            '  "field_of_a_sequence" TEXT NOT NULL, -- A104: FieldOfASequence\n'
            '  "entered_queue_record" TEXT, -- Optional[RecordId]: that arrival\'s record\n'
            '  "first_drawn_at" TEXT, -- Optional[DateTime]: when a draw first took it\n'
            '  "first_drawn_record" TEXT, -- Optional[RecordId]: that arrival\'s record\n'
            '  "model_label" TEXT, -- Optional[PredictionId]: the label an expert doubted\n'
            '  "named_field" TEXT -- Optional[FieldOfASequenceId]: its record\'s, once matched\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "role_average" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the RoleAverage\n'
            '  "average" REAL NOT NULL, -- float\n'
            '  "easy_average" REAL NOT NULL, -- float\n'
            '  "hard_average" REAL NOT NULL, -- float\n'
            '  "pull_strength" REAL NOT NULL, -- float\n'
            '  "box_miss" REAL, -- Optional[float]\n'
            '  "span_weight" REAL, -- Optional[float]\n'
            '  "calibration" TEXT NOT NULL, -- A123: Calibration\n'
            '  "role" TEXT NOT NULL -- A123: Role\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "sequence_repair" (\n'
            '  "sequence" TEXT NOT NULL PRIMARY KEY, -- SequenceId\n'
            '  "in_repair" INTEGER NOT NULL\n'
            '    CHECK ("in_repair" IN (0, 1)), -- bool: it waits for a medium now\n'
            "  -- Optional[DateTime] (D-371): the record that ended its last repair\n"
            '  "returned_at" TEXT\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "sequence_withdrawal" (\n'
            '  "sequence" TEXT NOT NULL PRIMARY KEY, -- SequenceId\n'
            '  "withdrawn_at" TEXT NOT NULL, -- DateTime (D-371): the record\'s time\n'
            '  "record" TEXT NOT NULL -- RecordId: the first record that withdrew it\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "shown_field" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the ShownField\n'
            '  "shown_at" TEXT NOT NULL, -- DateTime\n'
            "  -- A91: FieldOfASequence, whose answers she showed\n"
            '  "field_of_a_sequence" TEXT NOT NULL,\n'
            '  "person" TEXT NOT NULL, -- A91: PersonId, the coordinator who showed them\n'
            '  "sequence" TEXT NOT NULL, -- SequenceId: the field\'s sequence\n'
            "  -- bool: she showed the whole sequence, so her answers close\n"
            '  "closes_answers" INTEGER NOT NULL\n'
            '    CHECK ("closes_answers" IN (0, 1)),\n'
            '  "arrived_at" TEXT, -- Optional[DateTime] (D-371): none while it waits\n'
            '  "named_field" TEXT -- Optional[FieldOfASequenceId]: its record\'s, once matched\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "span_in_force" (\n'
            "  -- UUID: derived from the track, the behaviour and the span\n"
            '  "id" TEXT NOT NULL PRIMARY KEY,\n'
            '  "sequence" TEXT NOT NULL, -- SequenceId: the animal\'s sequence\n'
            "  -- TrackId: the track on which the animal's answers count\n"
            '  "track" TEXT NOT NULL,\n'
            '  "value" TEXT NOT NULL, -- FieldValueId: the behaviour\n'
            '  "span" TEXT NOT NULL -- Interval[DateTime]\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "species" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of its FieldValue row\n'
            '  "scientific_name" TEXT NOT NULL, -- str\n'
            '  "rank" TEXT NOT NULL, -- TaxonRank\n'
            '  "feeding_guild" TEXT, -- Optional[str]\n'
            '  "sensitive" INTEGER NOT NULL\n'
            '    CHECK ("sensitive" IN (0, 1)), -- bool\n'
            '  "identified_individually" INTEGER NOT NULL\n'
            '    CHECK ("identified_individually" IN (0, 1)), -- bool\n'
            '  "taxonomic_group" TEXT, -- A196: TaxonomicGroup\n'
            '  "group" TEXT -- A67: SpeciesGroup\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "species_consensus_setting" (\n'
            "  -- the identifier of the SpeciesConsensusSetting\n"
            '  "id" TEXT NOT NULL PRIMARY KEY,\n'
            '  "iucn_category" TEXT, -- Optional[ThreatCategory]\n'
            '  "national_category" TEXT, -- Optional[ThreatCategory]\n'
            '  "sensitive" INTEGER NOT NULL\n'
            '    CHECK ("sensitive" IN (0, 1)), -- bool\n'
            '  "consensus_rule" TEXT NOT NULL, -- A208: ConsensusRule\n'
            '  "species" TEXT NOT NULL -- A208: Species\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "species_group" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the SpeciesGroup\n'
            '  "name" TEXT NOT NULL, -- str\n'
            '  "organisation" TEXT NOT NULL -- OrganisationId\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "species_in_group" (\n'
            '  "consensus_rule" TEXT NOT NULL, -- A207: ConsensusRule, the version\n'
            '  "species" TEXT NOT NULL, -- A67: Species, in one group of the version at most\n'
            '  "species_group" TEXT NOT NULL, -- A67: SpeciesGroup\n'
            '  PRIMARY KEY ("consensus_rule", "species")\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "species_taxonomic_group" (\n'
            '  "species" TEXT NOT NULL, -- A196: Species, a value of the species list\n'
            '  "rank" TEXT NOT NULL, -- TaxonRank: family, order or class\n'
            '  "taxonomic_group" TEXT NOT NULL, -- A196: TaxonomicGroup of that rank\n'
            '  PRIMARY KEY ("species", "rank")\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "stopped_individual_answer" (\n'
            "  -- RecordId: the record that changed the animal's species\n"
            '  "record" TEXT NOT NULL,\n'
            "  -- FieldOfASequenceId: the individual field\n"
            '  "field_of_a_sequence" TEXT NOT NULL,\n'
            "  -- bool: 0 when the species became Final as another species\n"
            '  "species_open" INTEGER NOT NULL\n'
            '    CHECK ("species_open" IN (0, 1)),\n'
            "  -- JSON: each PersonId whose current answer it stopped\n"
            '  "authors" TEXT NOT NULL,\n'
            '  PRIMARY KEY ("record", "field_of_a_sequence")\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "taxonomic_group" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the TaxonomicGroup\n'
            '  "name" TEXT NOT NULL, -- str\n'
            '  "rank" TEXT NOT NULL, -- TaxonRank\n'
            '  "organisation" TEXT NOT NULL -- OrganisationId\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "threat_category_proposal" (\n'
            "  -- the identifier of the ThreatCategoryProposal\n"
            '  "id" TEXT NOT NULL PRIMARY KEY,\n'
            '  "threat_list" TEXT NOT NULL, -- ThreatList\n'
            '  "category" TEXT NOT NULL, -- ThreatCategory\n'
            '  "state" TEXT NOT NULL, -- ThreatCategoryProposalState\n'
            '  "rejection_reason" TEXT, -- Optional[str]\n'
            '  "proposed_by" TEXT NOT NULL, -- PersonId\n'
            '  "accepted_in" TEXT, -- A209: ConsensusRule\n'
            '  "species" TEXT NOT NULL -- A69: Species\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "track" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the Track\n'
            '  "number" INTEGER NOT NULL, -- int\n'
            '  "kind" TEXT NOT NULL, -- TrackKind\n'
            '  "origin" TEXT NOT NULL, -- TrackOrigin\n'
            '  "sequence" TEXT NOT NULL, -- SequenceId\n'
            '  "individual" TEXT, -- A79: Individual\n'
            '  "arrived_at" TEXT -- Optional[DateTime] (D-371): none while it waits\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "uncounted_calibration" (\n'
            "  -- CalibrationId: the calibration that does not count\n"
            '  "id" TEXT NOT NULL PRIMARY KEY,\n'
            "  -- OrganisationId: the organisation it calibrates\n"
            '  "organisation" TEXT NOT NULL,\n'
            '  "accepted_by" TEXT NOT NULL, -- PersonId: the coordinator who signed it\n'
            '  "arrived_at" TEXT NOT NULL, -- DateTime (D-371): its arrival stamp\n'
            '  "arrived_record" TEXT NOT NULL -- RecordId: the record whose arrival it took\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "unsaved_answer" (\n'
            '  "annotator" TEXT NOT NULL, -- PersonId: whose work it is\n'
            '  "sequence" TEXT NOT NULL, -- SequenceId: the sequence set aside or left open\n'
            '  "answer" TEXT NOT NULL, -- JSON: her SequenceAnswer so far\n'
            '  "place" INTEGER NOT NULL, -- int: the order in which the work was kept, from 1\n'
            "  -- AssignmentId: where she left it open; none once she set it aside\n"
            '  "left_open_in" TEXT,\n'
            "  -- DateTime: her last change while it was open; none once she set it aside\n"
            '  "left_open_at" TEXT,\n'
            '  PRIMARY KEY ("annotator", "sequence")\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "unsaved_field_work" (\n'
            '  "member" TEXT NOT NULL, -- PersonId: whose work it is\n'
            "  -- FieldOfASequenceId: the field set aside or left open\n"
            '  "field_of_a_sequence" TEXT NOT NULL,\n'
            '  "work" TEXT NOT NULL, -- JSON: her UnsavedWork so far\n'
            '  "place" INTEGER NOT NULL, -- int: the order in which the work was kept, from 1\n'
            "  -- AssignmentId: where she left it open; none once she set it aside\n"
            '  "left_open_in" TEXT,\n'
            "  -- DateTime: her last change while it was open; none once she set it aside\n"
            '  "left_open_at" TEXT,\n'
            '  PRIMARY KEY ("member", "field_of_a_sequence")\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "value_change" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the ValueChange\n'
            '  "replaced_values" TEXT NOT NULL, -- frozenset[FieldValueId]\n'
            '  "replacing_values" TEXT NOT NULL -- frozenset[FieldValueId]\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "value_import" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the ValueImport\n'
            '  "added_values" TEXT NOT NULL, -- frozenset[FieldValueId]\n'
            '  "refused_names" TEXT NOT NULL, -- frozenset[str]\n'
            '  "proposals" TEXT NOT NULL -- frozenset[ThreatCategoryProposalId]\n'
            ") STRICT"
        ),
        (
            'CREATE INDEX "annotation_batch_asked_fields_by_observation_field"\n'
            '  ON "annotation_batch_asked_fields" ("observation_field")'
        ),
        (
            'CREATE INDEX "annotation_batch_version_by_batch"\n'
            '  ON "annotation_batch_version" ("batch")'
        ),
        (
            'CREATE INDEX "answer_accepted_proposals_by_proposal"\n'
            '  ON "answer_accepted_proposals" ("proposal")'
        ),
        ('CREATE INDEX "answer_blanking_by_answer"\n  ON "answer_blanking" ("answer")'),
        ('CREATE INDEX "answer_by_assignment"\n  ON "answer" ("assignment")'),
        ('CREATE INDEX "answer_by_id"\n  ON "answer" ("id")\n  WHERE "blanked" = 1'),
        (
            'CREATE INDEX "answer_by_not_counted_reason"\n'
            '  ON "answer" ("not_counted_reason")\n'
            '  WHERE "counted" = 0'
        ),
        ('CREATE INDEX "answer_marking_by_answer"\n  ON "answer_marking" ("answer")'),
        ('CREATE INDEX "answer_reply_opening_by_answer"\n  ON "answer_reply_opening" ("answer")'),
        ('CREATE INDEX "answer_reply_opening_by_author"\n  ON "answer_reply_opening" ("author")'),
        ('CREATE INDEX "assignment_by_holder"\n  ON "assignment" ("holder")'),
        (
            'CREATE INDEX "assignment_closing_by_assignment"\n'
            '  ON "assignment_closing" ("assignment")'
        ),
        ('CREATE INDEX "audit_by_ran_under"\n  ON "audit" ("ran_under")'),
        ('CREATE INDEX "audit_disagreement_by_audit"\n  ON "audit_disagreement" ("audit")'),
        (
            'CREATE INDEX "audit_disagreement_by_field_of_a_sequence"\n'
            '  ON "audit_disagreement" ("field_of_a_sequence")'
        ),
        (
            'CREATE INDEX "audit_disagreement_by_named_field"\n'
            '  ON "audit_disagreement" ("named_field")'
        ),
        (
            'CREATE INDEX "audit_disagreement_by_preferred_value"\n'
            '  ON "audit_disagreement" ("preferred_value")'
        ),
        ('CREATE INDEX "batch_assignment_by_batch"\n  ON "batch_assignment" ("batch")'),
        ('CREATE INDEX "batch_membership_by_batch"\n  ON "batch_membership" ("batch")'),
        ('CREATE INDEX "batch_membership_by_freeing"\n  ON "batch_membership" ("freeing")'),
        ('CREATE INDEX "batch_membership_by_sequence"\n  ON "batch_membership" ("sequence")'),
        ('CREATE INDEX "behaviour_span_by_observation"\n  ON "behaviour_span" ("observation")'),
        ('CREATE INDEX "behaviour_span_by_value"\n  ON "behaviour_span" ("value")'),
        ('CREATE INDEX "bounding_box_by_drawn_track"\n  ON "bounding_box" ("drawn_track")'),
        ('CREATE INDEX "bounding_box_by_observation"\n  ON "bounding_box" ("observation")'),
        ('CREATE INDEX "bounding_box_by_track"\n  ON "bounding_box" ("track")'),
        ('CREATE INDEX "box_in_force_by_sequence"\n  ON "box_in_force" ("sequence")'),
        ('CREATE INDEX "calibration_by_audit"\n  ON "calibration" ("audit")'),
        ('CREATE INDEX "calibration_by_computed_under"\n  ON "calibration" ("computed_under")'),
        ('CREATE INDEX "calibration_by_replaced"\n  ON "calibration" ("replaced")'),
        ('CREATE INDEX "characteristic_by_species"\n  ON "characteristic" ("species")'),
        ('CREATE INDEX "consensus_rule_by_replaces"\n  ON "consensus_rule" ("replaces")'),
        (
            'CREATE INDEX "discard_discarded_answers_by_answer"\n'
            '  ON "discard_discarded_answers" ("answer")'
        ),
        ('CREATE INDEX "drawing_weight_by_calibration"\n  ON "drawing_weight" ("calibration")'),
        ('CREATE INDEX "escalation_by_settled_by"\n  ON "escalation" ("settled_by")'),
        (
            'CREATE INDEX "escalation_escalated_fields_by_field_of_a_sequence"\n'
            '  ON "escalation_escalated_fields" ("field_of_a_sequence")'
        ),
        (
            'CREATE INDEX "escalation_escalated_fields_by_named_field"\n'
            '  ON "escalation_escalated_fields" ("named_field")'
        ),
        ('CREATE INDEX "experts_check_by_organisation"\n  ON "experts_check" ("organisation")'),
        (
            'CREATE INDEX "field_consensus_setting_by_consensus_rule"\n'
            '  ON "field_consensus_setting" ("consensus_rule")'
        ),
        (
            'CREATE INDEX "field_consensus_setting_by_observation_field"\n'
            '  ON "field_consensus_setting" ("observation_field")'
        ),
        ('CREATE INDEX "field_of_a_sequence_by_field"\n  ON "field_of_a_sequence" ("field")'),
        ('CREATE INDEX "field_of_a_sequence_by_sequence"\n  ON "field_of_a_sequence" ("sequence")'),
        ('CREATE INDEX "field_of_a_sequence_by_track"\n  ON "field_of_a_sequence" ("track")'),
        ('CREATE INDEX "field_reliability_by_field"\n  ON "field_reliability" ("field")'),
        ('CREATE INDEX "field_state_change_by_exchange"\n  ON "field_state_change" ("exchange")'),
        ('CREATE INDEX "field_value_by_field"\n  ON "field_value" ("field")'),
        (
            'CREATE INDEX "field_value_replacing_values_by_replacing_values"\n'
            '  ON "field_value_replacing_values" ("replacing_values")'
        ),
        ('CREATE INDEX "field_version_by_entity"\n  ON "field_version" ("entity")'),
        ('CREATE INDEX "final_sequence_by_organisation"\n  ON "final_sequence" ("organisation")'),
        (
            'CREATE INDEX "final_sequence_surveys_by_sequence"\n'
            '  ON "final_sequence_surveys" ("sequence")'
        ),
        ('CREATE INDEX "give_back_by_escalation"\n  ON "give_back" ("escalation")'),
        ('CREATE INDEX "give_back_by_field"\n  ON "give_back" ("field")'),
        ('CREATE INDEX "give_back_by_named_field"\n  ON "give_back" ("named_field")'),
        (
            'CREATE INDEX "group_consensus_setting_by_consensus_rule"\n'
            '  ON "group_consensus_setting" ("consensus_rule")'
        ),
        (
            'CREATE INDEX "group_consensus_setting_by_species_group"\n'
            '  ON "group_consensus_setting" ("species_group")'
        ),
        (
            'CREATE INDEX "group_reliability_by_species_group"\n'
            '  ON "group_reliability" ("species_group")'
        ),
        (
            'CREATE INDEX "held_field_by_field_of_a_sequence"\n'
            '  ON "held_field" ("field_of_a_sequence")'
        ),
        ('CREATE INDEX "held_field_by_named_field"\n  ON "held_field" ("named_field")'),
        ('CREATE INDEX "held_field_by_review_batch"\n  ON "held_field" ("review_batch")'),
        ('CREATE INDEX "individual_by_species"\n  ON "individual" ("species")'),
        (
            'CREATE INDEX "individual_characteristics_by_characteristic"\n'
            '  ON "individual_characteristics" ("characteristic")'
        ),
        ('CREATE INDEX "medium_file_state_by_medium"\n  ON "medium_file_state" ("medium")'),
        ('CREATE INDEX "medium_file_state_by_sequence"\n  ON "medium_file_state" ("sequence")'),
        ('CREATE INDEX "merge_by_absorbed"\n  ON "merge" ("absorbed")'),
        ('CREATE INDEX "merge_by_kept"\n  ON "merge" ("kept")'),
        ('CREATE INDEX "message_by_escalation"\n  ON "message" ("escalation")'),
        ('CREATE INDEX "message_by_field_of_a_sequence"\n  ON "message" ("field_of_a_sequence")'),
        ('CREATE INDEX "message_by_flagged_answer"\n  ON "message" ("flagged_answer")'),
        ('CREATE INDEX "message_by_named_field"\n  ON "message" ("named_field")'),
        ('CREATE INDEX "message_by_replies_to"\n  ON "message" ("replies_to")'),
        ('CREATE INDEX "message_erasure_by_message"\n  ON "message_erasure" ("message")'),
        ('CREATE INDEX "model_precision_by_calibration"\n  ON "model_precision" ("calibration")'),
        ('CREATE INDEX "model_precision_by_value"\n  ON "model_precision" ("value")'),
        ('CREATE INDEX "not_public_mark_by_set_by"\n  ON "not_public_mark" ("set_by")'),
        (
            'CREATE INDEX "number_field_setting_by_consensus_rule"\n'
            '  ON "number_field_setting" ("consensus_rule")'
        ),
        (
            'CREATE INDEX "number_field_setting_by_number_field"\n'
            '  ON "number_field_setting" ("number_field")'
        ),
        (
            'CREATE INDEX "observation_by_field_of_a_sequence"\n'
            '  ON "observation" ("field_of_a_sequence")'
        ),
        ('CREATE INDEX "observation_by_named_field"\n  ON "observation" ("named_field")'),
        ('CREATE INDEX "observation_by_named_individual"\n  ON "observation" ("named_individual")'),
        ('CREATE INDEX "observation_by_sequence"\n  ON "observation" ("sequence")'),
        (
            'CREATE INDEX "observation_field_dependents_by_dependents"\n'
            '  ON "observation_field_dependents" ("dependents")'
        ),
        (
            'CREATE INDEX "observation_values_by_field_value"\n'
            '  ON "observation_values" ("field_value")'
        ),
        ('CREATE INDEX "reassignment_by_replacement"\n  ON "reassignment" ("replacement")'),
        ('CREATE INDEX "reference_photo_by_individual"\n  ON "reference_photo" ("individual")'),
        ('CREATE INDEX "reliability_by_calibration"\n  ON "reliability" ("calibration")'),
        ('CREATE INDEX "removal_record_by_counts_on"\n  ON "removal_record" ("counts_on")'),
        ('CREATE INDEX "removal_record_by_removed"\n  ON "removal_record" ("removed")'),
        ('CREATE INDEX "review_batch_by_cut_by"\n  ON "review_batch" ("cut_by")'),
        (
            'CREATE INDEX "review_queue_entry_by_field_of_a_sequence"\n'
            '  ON "review_queue_entry" ("field_of_a_sequence")'
        ),
        (
            'CREATE INDEX "review_queue_entry_by_named_field"\n'
            '  ON "review_queue_entry" ("named_field")'
        ),
        (
            'CREATE INDEX "role_average_by_calibration_role"\n'
            '  ON "role_average" ("calibration", "role")'
        ),
        (
            'CREATE INDEX "shown_field_by_field_of_a_sequence"\n'
            '  ON "shown_field" ("field_of_a_sequence")'
        ),
        ('CREATE INDEX "shown_field_by_named_field"\n  ON "shown_field" ("named_field")'),
        (
            'CREATE INDEX "shown_field_by_sequence_person"\n'
            '  ON "shown_field" ("sequence", "person")'
        ),
        ('CREATE INDEX "span_in_force_by_sequence"\n  ON "span_in_force" ("sequence")'),
        ('CREATE INDEX "species_by_group"\n  ON "species" ("group")'),
        ('CREATE INDEX "species_by_taxonomic_group"\n  ON "species" ("taxonomic_group")'),
        (
            'CREATE INDEX "species_consensus_setting_by_consensus_rule"\n'
            '  ON "species_consensus_setting" ("consensus_rule")'
        ),
        (
            'CREATE INDEX "species_consensus_setting_by_species"\n'
            '  ON "species_consensus_setting" ("species")'
        ),
        (
            'CREATE INDEX "threat_category_proposal_by_accepted_in"\n'
            '  ON "threat_category_proposal" ("accepted_in")'
        ),
        (
            'CREATE INDEX "threat_category_proposal_by_species"\n'
            '  ON "threat_category_proposal" ("species")'
        ),
        ('CREATE INDEX "track_by_individual"\n  ON "track" ("individual")'),
        ('CREATE INDEX "track_by_sequence"\n  ON "track" ("sequence")'),
        (
            'CREATE INDEX "uncounted_calibration_by_organisation"\n'
            '  ON "uncounted_calibration" ("organisation")'
        ),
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
