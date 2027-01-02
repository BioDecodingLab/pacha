"""The operations of Annotation, one method of Annotation each.

Each operation keeps the catalog's name and signature, and its docstring states its design contract:
the preconditions, the postconditions and the exceptions, each with the use-case steps and decisions
behind it. A body raises NotImplementedError until the task that builds the operation fills it
(D-1114).
"""

# pylint: disable=duplicate-code  # Every skeleton has the same body until its task fills it.
# pylint: disable=too-many-lines  # The generator writes every item of the design here.

import datetime as dt
import functools
import json
import sqlite3
from collections import Counter, defaultdict
from collections.abc import Collection, Iterable, Mapping, Sequence
from collections.abc import Set as AbstractSet
from dataclasses import dataclass, replace
from types import MappingProxyType
from typing import Final, NamedTuple, Protocol, cast
from uuid import UUID

from pydantic import JsonValue

from pacha.annotation import (
    agreement_report,
    assignment_reports,
    batch_changes,
    box_agreement,
    catalogue_rules,
    domain,
    identifying,
    prioritising,
    reviewing,
    scope_reads,
)
from pacha.annotation.agreement import REFERENCE_OVERLAP
from pacha.annotation.answering import (
    COUNT_COLUMN,
    SPECIES_COLUMN,
    FieldToPlace,
    SequenceStanding,
    answer_counts,
    comment_readers,
    fields_in_order,
    keeps_raised_counts,
    notice_kind,
    raised_counts,
    recent_first,
    returned_during,
    rule_violations,
    sequences_to_answer,
    translations_of,
)
from pacha.annotation.batch_acts import ActId, ActMark, BatchAct
from pacha.annotation.batch_changes import BatchChangeReads
from pacha.annotation.batch_needs import BatchNeeds
from pacha.annotation.batch_parts import parts_of
from pacha.annotation.batch_reads import BatchActReads
from pacha.annotation.batch_records import EXCLUDE_PERSON_ANSWERS, ROLE_REMOVED_REASON
from pacha.annotation.calibration_effect import (
    ArrivalsSince,
    CalibrationEffects,
    StartingValues,
    proposed_calibration,
    reliability_rows,
    saved_findings,
    value_changes,
)
from pacha.annotation.calibration_records import CalibrationReads, CountedCalibration, computed_at
from pacha.annotation.catalogue import CatalogueRows
from pacha.annotation.catalogue_reads import CatalogueReads, PhotoRow
from pacha.annotation.checked_answers import CheckedAnswers, LearnedCalibration
from pacha.annotation.closing_records import REASSIGNED_KEY, ReassignmentMark
from pacha.annotation.consensus.audit_models import PeerGroup
from pacha.annotation.consensus.experts import ExpertsInForce
from pacha.annotation.consensus.field_states import FieldReading, FieldStates
from pacha.annotation.consensus.finality import finality_requirements
from pacha.annotation.consensus.limits import ConsensusLimits
from pacha.annotation.consensus.matching import Rectangle
from pacha.annotation.consensus.named_species import NAMES_ANOTHER_SPECIES
from pacha.annotation.consensus.ranges import describe, dropped_sensitive, range_violations
from pacha.annotation.consensus.taxa import RANKS, shared_group
from pacha.annotation.consensus.validation import margin_of_error
from pacha.annotation.consensus.whole_answers import BLANK_TERM, IS_BLANK
from pacha.annotation.consult_reads import ConsultRows, QueueRow, by_sequence
from pacha.annotation.consult_reads import ProposalRow as ConsultProposalRow
from pacha.annotation.consulting import (
    Listed,
    SequenceDescription,
    doubts_of,
    field_views,
    fields_with_authors,
    history_of,
    holding_of,
    holdings_of,
    listed_from,
    listing_in_order,
    most_restrictive,
    narrowing_of_queue,
    proposal_summaries,
    uncarried_filters,
    why_no_proposals,
)
from pacha.annotation.consulting import (
    matches as matches_filters,
)
from pacha.annotation.conversation_access import (
    ConversationAccess,
    ConversationReader,
    MeetingRowStanding,
    Readability,
    access_to,
)
from pacha.annotation.conversation_reads import ConversationRows, MessageEntry
from pacha.annotation.disagreement_reads import disagreeing_fields, species_taxa
from pacha.annotation.discard_effect import fields_after_discard
from pacha.annotation.distribution import (
    AnswerKey,
    Tally,
    answered_within,
    leading_answer,
    match_tallies,
    readable,
    silent_since,
    suggestion_for,
)
from pacha.annotation.distribution_reads import (
    AssignmentReading,
    DistributionReads,
    FieldRow,
    KeptAnswerTime,
)
from pacha.annotation.domain import (
    ANSWER_FLOOR_BYTES,
    CLOSED_STATES,
    MERGE_INPUT,
    PEOPLE_TERMS,
    READY_DOUBT,
    SET_BY_COORDINATOR,
    AnnotationBatch,
    AnswerPoint,
    AnswerRules,
    Assignment,
    Audit,
    AuditFlags,
    Batch,
    BatchAssignment,
    BatchMembership,
    BatchPeople,
    BehaviourSpan,
    BoundingBox,
    Calibration,
    CalibrationPrepared,
    CalibrationValues,
    Characteristic,
    ConsensusRule,
    EnteringDoubt,
    Escalation,
    ExpertsCheckChoice,
    FieldHolders,
    FieldOfASequence,
    FieldReliability,
    FieldSurroundings,
    FieldValue,
    FilterEvidence,
    GroupReliability,
    HeldField,
    Individual,
    LocalWork,
    Merge,
    Message,
    NamedValues,
    NotPublicMark,
    NotPublicMarkId,
    NumberField,
    NumberFieldSetting,
    ObservationField,
    OpenField,
    OrganisationSettings,
    PartitionLock,
    PrioritisedSet,
    Proposal,
    RemovalRecord,
    ReviewBatch,
    SequenceFacts,
    Species,
    StretchRefill,
    TaxonomicGroup,
    ThreatCategoryProposal,
    Track,
    ValueChange,
    ValueImport,
    adjust_proposal,
    batch_code,
    best_of_each_track,
    count_left_out,
    estimate_difficulty,
    left_out_reason,
    night_share,
    opened_by_a_box,
    passes_answer_filters,
    passes_filters,
    propose_batches,
    propose_review_batches,
    refuse_annotation_choices,
    refuse_filters_the_listing_lacks,
    refuse_unfit_merge,
    refuse_unjudgeable_filters,
    room_above_floor,
    room_check,
    unite_by_sequence,
)
from pacha.annotation.doubt_reads import DoubtKey, DoubtRows, FieldRows, RowInReview
from pacha.annotation.emptied import EmptiedAssignments
from pacha.annotation.errors import (
    AddresseeCannotRead,
    AnotherCalibrationArrived,
    AnswererLostRole,
    AnswerHoldsPersonOrVehicle,
    AnswerLocked,
    AnswersChangedSincePreview,
    AssignmentAlreadyComplete,
    AssignmentNoLongerOpen,
    AssignmentStillOpen,
    BatchNoLongerOnOffer,
    BatchNothingLeftForHolder,
    CharacteristicAlreadyListed,
    ConversationNotReadable,
    FieldChangedMeanwhile,
    FieldNoLongerAsked,
    FieldNoLongerHeld,
    FieldWithoutAnswer,
    FrameAlreadyBoxed,
    HolderMayNotTake,
    IdleDaysBelowOne,
    IndividualChangedMeanwhile,
    IndividualCodeTaken,
    IndividualFieldAlreadyExists,
    IndividualMergedOrDeleted,
    IndividualOnTwoTracks,
    IndividualsCannotMerge,
    IndividualStillCounted,
    LevelLockedByAnotherCoordinator,
    MessageCarriesPrivateData,
    NameAlreadyHeld,
    NobodyCanTakeBatches,
    NoCurrentSpeciesModel,
    NoRoomForAnswers,
    NoRoomForBatchMedia,
    NothingCanEnterBatch,
    NothingToLearn,
    NothingToMeasure,
    NothingToPrioritise,
    ParameterOutsideRange,
    PartitionLockLapsed,
    PersonAlreadyHoldsBatch,
    PersonHasNothingLeftInBatch,
    PersonMayNotHoldBatch,
    PhotoUnreadable,
    ProposalNoLongerPending,
    RecipientCannotReceive,
    ReviewBatchNothingLeft,
    RuleChangedDuringReview,
    RuleChangedMeanwhile,
    SensitiveSpeciesStaysSensitive,
    SequenceNoLongerInBatch,
    SequencesLackResults,
    TooManyPeopleForBatch,
    ValueTableLacksColumn,
)
from pacha.annotation.escalating import (
    EXPERT_ROLES,
    ArrivedProposal,
    answer_place,
    automatically_labelled,
    holding_lost_reason,
    reaches,
)
from pacha.annotation.escalation_reads import EscalationReads
from pacha.annotation.escalation_records import escalated_fields, fields_handed_on, held_fields
from pacha.annotation.field_changes import FieldChange, SpeciesStanding, individual_field_for
from pacha.annotation.field_deletions import refuse_deleting_field, refuse_deleting_value
from pacha.annotation.field_queries import FieldQueryReads
from pacha.annotation.field_reads import FieldReads
from pacha.annotation.field_restrictions import (
    refuse_changing_readers,
    refuse_lifting,
    refuse_restricting,
)
from pacha.annotation.field_rules import (
    GroupKey,
    GroupName,
    dependency_circle,
    holds_name,
    level_for,
    names_of,
    refuse_unfit_draft,
    repeated_value_name,
    wording_of,
)
from pacha.annotation.filter_reads import CurrentProposal, FilterRows
from pacha.annotation.frames import FrameOrder
from pacha.annotation.guide import guide_parts
from pacha.annotation.identifying_reads import IdentifyingReads, IndividualAnswerRow
from pacha.annotation.individual_reads import HELD_BY_MERGES, IndividualReads, KnownIndividual
from pacha.annotation.job_values import job_values
from pacha.annotation.kind_reads import read_answers_on_final_fields
from pacha.annotation.late_answers import holds_uncountable
from pacha.annotation.matched_tracks import name_her_tracks, track_counted_on, track_named_by
from pacha.annotation.merges import individual_kept
from pacha.annotation.notice_changes import last_change
from pacha.annotation.offers import (
    Candidate,
    JudgedAnswer,
    KindScores,
    OfferedBatch,
    OfferTimes,
    TimedSequence,
    UnfinishedAssignment,
    answer_matches,
    duration_terms,
    expected_duration,
    held_here,
    in_recommendation_order,
    is_batch_with_proposals,
    is_night_batch,
    matches,
    offer_times,
    recommend,
    sort_alphabetically,
)
from pacha.annotation.ports import (
    BackupPort,
    BatchLimits,
    ConsultReads,
    FieldUses,
    LocalStore,
    LocalWorkStore,
    LockHeartbeats,
    MediaReads,
    ModelReads,
    Outbox,
    PartitionReads,
    PeopleReads,
    PhotoFiles,
    StationReads,
    TimeLimitReads,
)
from pacha.annotation.private_data import refusal_for
from pacha.annotation.restricted_answers import (
    without_restricted_answers,
    without_restricted_counts,
)
from pacha.annotation.review_reads import ReviewReads
from pacha.annotation.reviewing import AnswerRow, HeldRow, MessageRow, ProposalRow
from pacha.annotation.rule_effect import RuleEffects
from pacha.annotation.rule_reading import values_of
from pacha.annotation.rule_records import RuleReads
from pacha.annotation.sequence_fields import field_counted_on
from pacha.annotation.sequences_left import sequences_to_annotate
from pacha.annotation.shown_boxes import HiddenBoxes, hidden_boxes, reaches_threshold
from pacha.annotation.standing_reads import StandingReads
from pacha.annotation.subscriber import find_field_of_a_sequence
from pacha.annotation.validation_report import ValidationReports
from pacha.annotation.value_replacements import refuse_replacing
from pacha.annotation.value_tables import (
    Part,
    TableRows,
    missing_column,
    read_rows,
    refuse_foreign_values,
    refuse_unfit_field,
    sort_rows,
    threat_categories_of,
    unlisted_groups,
)
from pacha.annotation.versions import holds_wording, normal_wording
from pacha.shared_kernel import dtos
from pacha.shared_kernel.dtos import (
    AddresseeNotice,
    AgreementReport,
    AgreementScope,
    AnalysisFilters,
    AnimalPreview,
    AnimalToIdentify,
    AnimalView,
    AnswerComparison,
    AnswerCounts,
    AnsweredFieldView,
    AnswerLock,
    AnswersToMove,
    AnswerSummary,
    AnswerView,
    AskableField,
    AssignablePerson,
    AssignmentFilter,
    AssignmentNotice,
    AssignmentProgress,
    AssignmentRow,
    AssignmentSummary,
    BatchChange,
    BatchChangeResult,
    BatchFieldNeed,
    BatchHistory,
    BatchNaming,
    BatchNeed,
    BatchOffer,
    BatchProgress,
    BatchSizeRange,
    BatchSummary,
    BatchToDistribute,
    BehaviourSpanView,
    BlankUnderSweep,
    Box,
    BoxAgreement,
    BoxDeletion,
    BoxPlacement,
    BoxView,
    BrokenRule,
    CalibrationEntry,
    CalibrationPreview,
    CalibrationResult,
    CalibrationSchedule,
    CharacteristicView,
    CheckPrecision,
    ChoiceView,
    ClosingView,
    CodeProposal,
    CommentPreview,
    ConfusedPair,
    ConsensusRuleVersion,
    ConsultScope,
    ConversationMessage,
    ConversationView,
    DisagreeingSequence,
    Doubt,
    DoubtfulField,
    DoubtfulFieldLine,
    DoubtfulFieldNeed,
    DoubtfulFieldView,
    EarlierAnswer,
    EscalatedField,
    EscalationCandidate,
    EscalationEntry,
    EscalationOutcome,
    EscalationRecord,
    EvidenceLevelCount,
    ExcludedBatch,
    ExclusionCount,
    ExpertsCheckSetting,
    ExportScope,
    FeasibilityWarning,
    FieldAgreement,
    FieldAlphaFigure,
    FieldAnswer,
    FieldAsAsked,
    FieldChoice,
    FieldDisagreements,
    FieldHolding,
    FieldLeavingFinal,
    FieldNeed,
    FieldOutcome,
    FieldProgressFigure,
    FieldStanding,
    FieldStatus,
    FieldToAnswer,
    FinalityWarning,
    FlaggedDoubt,
    FrameRef,
    GuidePart,
    HandBackEntry,
    HandBackPreview,
    HandBackResult,
    HeldSequence,
    HeldSequences,
    HiddenMessageCount,
    IndividualAnswer,
    IndividualCandidate,
    IndividualCard,
    IndividualChange,
    IndividualDetail,
    IndividualDraft,
    IndividualMerge,
    IndividualOutcome,
    IndividualRemoval,
    IndividualStatus,
    IndividualSummary,
    IndividualUse,
    IndividualView,
    InferenceRequest,
    JobValue,
    KeptMarks,
    LastAnswer,
    LeftOutGroup,
    LockConflict,
    MediaReference,
    MediaView,
    MediumRecord,
    MergeEntry,
    MergeRefusal,
    MessageDraft,
    MessageView,
    NamedPerson,
    NameHolder,
    NumberRange,
    ObservationFieldChange,
    ObservationFieldDraft,
    ObservationFieldListItem,
    ObservationFieldView,
    OfferCounts,
    OpenFieldsNotice,
    OverriddenProposal,
    PartitionFilters,
    PartitionProposal,
    PartitionRequest,
    PartitionScope,
    PeopleAndVehicles,
    PeopleInSequence,
    Period,
    PersonOrVehicleAnswer,
    PhotoUpload,
    PhotoView,
    PlaceSummary,
    PrioritisationScope,
    PrioritisedSetSummary,
    ProposalAcceptance,
    ProposalAdjustment,
    ProposalView,
    ProposedBatch,
    RaisedCount,
    RangeViolation,
    RankingCriterion,
    ReadingBarrier,
    ReadyReply,
    ReferencePhotoView,
    RefusedField,
    RefusedPerson,
    RemovalSummary,
    ReopenedFieldsReminder,
    RestrictionImpact,
    ReturnWarning,
    ReviewAssignmentSummary,
    ReviewBatchOffer,
    ReviewProgress,
    ReviewQueue,
    ReviewReminder,
    RoomCheck,
    RoomWarning,
    RuleChange,
    RuleEffect,
    RuleParameterInfo,
    RuleParameters,
    RulePreview,
    RuleViolation,
    ScopeSpecies,
    SequenceAnswer,
    SequenceFilters,
    SequenceHeading,
    SequenceLine,
    SequenceList,
    SequencePlace,
    SequenceRanking,
    SequenceToAnswer,
    SequenceUnderReview,
    SequenceView,
    SightingMedia,
    SightingMedium,
    SightingView,
    SilentAssignment,
    SpeciesThreat,
    TargetFieldOffer,
    TaxonomicGroupListItem,
    ThreatCategoryProposalView,
    TrackAgreement,
    TrackAnswer,
    TrackEdit,
    TrackProposalView,
    TrackStretch,
    TrackView,
    UnsavedWork,
    ValidationReport,
    ValueChangeResult,
    ValueDraft,
    ValueImportResult,
    ValueTable,
    WaitingSequence,
    WhatToStart,
)
from pacha.shared_kernel.enumerations import (
    AcceptanceScope,
    AnswerDisposition,
    AnswerGranularity,
    AnswerKind,
    AnswerOrigin,
    AnswerPlace,
    AnswerState,
    AssignmentKind,
    AssignmentState,
    BatchDifficulty,
    BatchFilter,
    BatchKind,
    BatchState,
    BoxKind,
    BoxOrigin,
    CalibrationFrequency,
    ChangeKind,
    DeletionReach,
    Direction,
    EvidenceLevel,
    ExclusionReason,
    FieldKind,
    FieldProgress,
    FieldReaders,
    FieldRefusalReason,
    FieldState,
    FileState,
    FinalKind,
    Flank,
    HandBackReason,
    IndividualAnswerKind,
    IndividualState,
    InterfaceLanguage,
    LeftOutReason,
    MembershipEnd,
    NotCountedReason,
    PartitionKind,
    PersonStatus,
    ReadBy,
    RefusalReason,
    ReopenCause,
    ReviewReason,
    Role,
    ScheduleFrequency,
    ScopeLevel,
    SequenceOrder,
    TakeResult,
    TaxonRank,
    ThreatCategory,
    ThreatCategoryProposalState,
    ThreatList,
    TrackKind,
    TrackOrigin,
    WithheldItem,
)
from pacha.shared_kernel.errors import InvalidInputError, UnknownIdentifierError
from pacha.shared_kernel.field_reading import (
    asks_annotators,
    final_value_name,
    joined_no_other,
    may_answer,
    sequences_left_to,
    track_goes_on,
)
from pacha.shared_kernel.files import OwnFile, from_column
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    BatchCode,
    BatchId,
    BoundingBoxId,
    CalibrationId,
    CharacteristicId,
    ComputerKeyId,
    DeploymentId,
    FieldOfASequenceId,
    FieldValueId,
    IndividualId,
    InferenceRunId,
    MediaId,
    MergeId,
    MessageId,
    ModelId,
    ObservationFieldId,
    ObservationId,
    OrganisationId,
    PartitionLockId,
    PersonId,
    PrioritisedSetId,
    RecordId,
    RuleVersionNumber,
    SequenceId,
    SpeciesGroupId,
    SpeciesId,
    SurveyId,
    TaxonomicGroupId,
    ThreatCategoryProposalId,
    TrackId,
)
from pacha.shared_kernel.records import Record, new_record_id, with_random_value
from pacha.shared_kernel.seen_versions import SeenVersions
from pacha.shared_kernel.sequence_states import (
    RowState,
    field_state,
    is_complete,
    rows_by_field,
)
from pacha.shared_kernel.services import TrustedClock
from pacha.shared_kernel.values import Interval, MultilingualText, PersonReading, Schedule
from pacha.shared_kernel.views import HELD_SEQUENCES, identifier_list

# The batch size that the screen offers the first time a coordinator partitions: 100 sequences for
# an annotation batch (UC-06 main.1, D-498) and 30 doubtful fields for a review batch (UC-06 V5.2).
# A read-only view keeps the first two sizes fixed, since a Final name stops only a rebinding
# (Robust Python, Ch. 9).
DEFAULT_BATCH_SIZE: Final[Mapping[BatchKind, int]] = MappingProxyType(
    {BatchKind.ANNOTATION: 100, BatchKind.REVIEW: 30}
)
# The review reminder is due when more than this many doubtful fields wait, or when the oldest
# has waited more than three days (UC-06 V5.1).
REVIEW_REMINDER_FIELDS: Final = 50
REVIEW_REMINDER_AGE: Final = dt.timedelta(days=3)
FIELDS_REOPENED_BY_A_DISCARD: Final = (
    "SELECT DISTINCT f.id, f.sequence, f.field FROM answer a"  # noqa: S608  # nosec B608  # Joins a constant only.
    " JOIN observation o ON o.id = a.id"
    " JOIN field_of_a_sequence f ON f.id = o.field_of_a_sequence"
    " WHERE a.counted = 0 AND a.not_counted_reason = ? AND f.state != ?"
    " AND NOT EXISTS (SELECT 1 FROM review_queue_entry q"
    " WHERE q.field_of_a_sequence = f.id AND q.waiting = 1)"
    f" AND {track_goes_on('f')}"
)
"""The statement of the reopened fields that need an annotation batch (UC-06 V11).

Each one lost an answer to a discard and is not Final. A field that waits for the experts stays out,
since it needs a review batch (UC-06 V5), and so does a field of an animal that a person removed,
since nobody answers it (UC-02 V7.4).

The statement starts at the discarded answers, since they are few and an index holds them apart. A
statement that starts at the fields reads every discarded answer again for each field that is not
Final: 300 answers over 20,000 such fields took more than 20 s, and QA-6 allows 2 s.
"""
# The input whose values break a rule of the answer, as the local API names it to the window.
_ANSWER_INPUT: Final = "answer"
_FIELD_INPUT: Final = "field"
_DRAFT_INPUT: Final = "draft"
# The input of get_reading_barrier that names the person who would read.
_PERSON_INPUT: Final = "person"
# The short replies that a person may start a message from and edit (UC-45 V6). The sources give
# no model element that keeps them, so they are a constant; the first is the Figma's.
_READY_REPLIES: Final = (
    "Necesito ver el video",
    "No se distingue en las fotos",
    "Estoy de acuerdo",
)


def _assignment_of(value: object) -> AssignmentId | None:
    """Read the assignment of an answer, which an expert's correction lacks (I-19)."""
    return None if value is None else AssignmentId(UUID(str(value)))


def _kept_marks(kept: SequenceAnswer | None, raised: tuple[RaisedCount, ...]) -> KeptMarks | None:
    """Picks from her kept work what no track of the sequence holds (UC-02 V11.2 and E2.1).

    The caller passes the raised counts that she may still read, since a restriction of a field
    also hides the counts that show its values (E15.1).
    """
    if kept is None:
        return None
    return KeptMarks(
        comment=kept.comment,
        marked_camera_setup=kept.marked_camera_setup,
        raised_counts=raised,
        time_on_screen=kept.time_on_screen,
    )


def _line_of(listed: Listed) -> SequenceLine:
    """Show a listed sequence as one line of the list (UC-52 main.2)."""
    description = listed.description
    return SequenceLine(
        sequence=description.sequence,
        code=description.code,
        station=description.station,
        camera=description.camera,
        captured_at=description.captured_at,
        media=tuple(medium.medium for medium in description.media),
        best_proposal=listed.best_proposal,
        field_states=listed.field_states,
        open_batch=listed.open_batch,
        doubtful_fields=listed.doubtful_fields,
    )


def _media_records(
    description: SequenceDescription, boxes: dict[MediaId, list[tuple[BoundingBoxId, TrackId]]]
) -> tuple[MediumRecord, ...]:
    """Show the media of a sequence with the boxes of the detector and the people on each."""
    return tuple(
        MediumRecord(
            media=medium.medium,
            file_state=medium.state,
            boxes=tuple(box for box, _ in boxes.get(medium.medium, [])),
            tracks=tuple(dict.fromkeys(track for _, track in boxes.get(medium.medium, []))),
            erase_reason=medium.erase_reason,
        )
        for medium in description.media
    )


# The two answers of one question that UC-02 E12 orders, the older one arriving last.
_ANSWERS_OF_E12: Final = 2
_TRACK_INPUT: Final = "track"
# The input of hand_back_assignment that names who hands the assignment back.
_HOLDER_INPUT: Final = "holder"
_ASSIGNMENT_INPUT: Final = "assignment"
_SIZE_INPUT: Final = "size"
_NOTHING_TO_LEARN: Final = "no expert has confirmed an answer yet, so the values in use stay"
"""What PACHA says when a coordinator calibrates before any confirmed answer (UC-47 E1)."""

_SEQUENCES_INPUT: Final = "sequences"
_RANK_INPUT: Final = "taxon_rank"
_EXPERT_INPUT: Final = "expert"
_FILTER_INPUT: Final = "filter"
# The input of cancel_assignment and discard_assignment_answers that names the fields to discard.
_FIELDS_INPUT: Final = "discarded_fields"
_ROLE_INPUT: Final = "role"
_MEDIUM_INPUT: Final = "medium"
TYPE_FIELD_NAME: Final = "Tipo de observación"
"""The Spanish name of PACHA's fixed field that says whether a track is an animal (D-802)."""
# A restricted field is kept from the annotators: only the coordinators see it, or the coordinators
# let experts and specialists see and answer it too (D-360, D-955).
_RESTRICTED_READERS: Final = frozenset(
    {FieldReaders.COORDINATORS_ONLY, FieldReaders.COORDINATORS_EXPERTS_AND_SPECIALISTS}
)
# A summary shows a batch's difficulty as a share from 0 to 1, and the batch keeps only the class,
# so the share is the middle of the class's third, which difficulty_class maps back to the class.
_DIFFICULTY_OF_CLASS: Final = {
    BatchDifficulty.EASY: 1 / 6,
    BatchDifficulty.MEDIUM: 1 / 2,
    BatchDifficulty.HARD: 5 / 6,
}


# The screen's list of frequencies also names «never», which the stored schedule leaves empty
# (D-712), so each stored frequency has its own name there.
_SCHEDULE_FREQUENCIES: Final = {
    CalibrationFrequency.EVERY_WEEK: ScheduleFrequency.EVERY_WEEK,
    CalibrationFrequency.EVERY_MONTH: ScheduleFrequency.EVERY_MONTH,
}


# An assignment Issued or Being worked holds its batch even before its person opens it, so the
# batch is neither changed nor deleted, and nobody holds it twice (D-518, UC-07 E3). A Complete
# assignment no longer holds the batch, yet its person still fills one place of the batch's
# limit (D-901).
_HOLDS: Final = frozenset({AssignmentState.ISSUED.value, AssignmentState.BEING_WORKED.value})
_FILLS_A_PLACE: Final = _HOLDS | {AssignmentState.COMPLETE.value}


def _time_limit_of(named: NamedPerson, reading: PersonReading) -> dt.timedelta | None:
    # A time limit belongs to a specialist (D-270, D-504), so the assignment of anyone else
    # carries none, whatever the request gave (Q6 of assign_batch).
    return named.time_limit if Role.SPECIALIST in reading.roles_in_force else None


class _OfferedValue(NamedTuple):
    """One current value of a field, as the annotation screen offers it to one annotator."""

    value: str
    name: str
    definition: str | None
    shown_first: bool
    scientific_name: str | None
    rank: TaxonRank | None
    last_answered_at: dt.datetime | None


class _FieldRow(NamedTuple):
    """One row of a field of a sequence, as the partition reads it."""

    state: FieldState
    waiting: bool

    @property
    def is_done(self) -> bool:
        """Tell whether the row needs no more answers from annotators."""
        # A field that is Final, or that waits in the review queue for the experts, needs no more
        # answers from annotators (UC-06 main.2, D-692, D-731).
        return self.state is FieldState.FINAL or self.waiting


@dataclass(frozen=True, slots=True)
class _ScreenField:
    """One field that she is asked, as the annotation screen and the offer read it.

    Attributes:
        field: The field.
        wording: Its name as its author wrote it, with its translations.
        depends_on: Every field that it depends on, in the order of their identifiers (A66).
    """

    field: ObservationFieldId
    wording: MultilingualText
    depends_on: tuple[ObservationFieldId, ...]


@dataclass(frozen=True, slots=True)
class _ConversationRead:
    """A sequence's messages, the person who reads them and what she reads of each field (UC-45)."""

    reader: ConversationReader
    readability: Readability
    messages: list[MessageEntry]


@dataclass(frozen=True)
class _Cut:
    """What the request's scope holds and why each sequence enters or stays out."""

    covered: tuple[SequenceId, ...]
    facts: Mapping[SequenceId, SequenceFacts]
    asked_in: Mapping[SequenceId, frozenset[ObservationFieldId]]
    causes: Mapping[SequenceId, LeftOutReason | None]

    @property
    def entering(self) -> list[SequenceFacts]:
        """The facts of the sequences that enter the new batches, in the scope's order."""
        return [self.facts[s] for s in self.covered if self.causes[s] is None]

    @property
    def left_out(self) -> tuple[LeftOutGroup, ...]:
        """The sequences left out, counted under their causes."""
        groups = count_left_out(self.causes.values())
        if not self.covered:
            return (LeftOutGroup(reason=LeftOutReason.SCOPE_HOLDS_NONE, count=0),)
        return groups


@dataclass(frozen=True)
class _ReviewCut:
    """What a review request's scope holds: the doubtful fields that enter and the rest's causes."""

    entering: tuple[EnteringDoubt, ...]
    facts: Mapping[SequenceId, SequenceFacts]
    left_out: tuple[LeftOutGroup, ...]


def _by_doubt(waiting: Iterable[QueueRow]) -> dict[DoubtKey, list[QueueRow]]:
    """Gather the waiting entries by doubtful field, the longest waiting first in each.

    One field may wait for several reasons and on the rows of several animals, and it counts once
    (UC-06 V5, C103).
    """
    gathered: defaultdict[DoubtKey, list[QueueRow]] = defaultdict(list)
    for entry in waiting:
        gathered[DoubtKey(entry.sequence, entry.field)].append(entry)
    return gathered


@dataclass(frozen=True)
class _Members:
    """The sequences and doubtful fields that a batch holds, with the figures read from them."""

    held: tuple[SequenceId, ...]
    shown: tuple[SequenceId, ...]
    doubtful: tuple[DoubtfulFieldView, ...]
    share_complete: float
    still_needed: int


def _is_final(rows: list[_FieldRow] | None) -> bool:
    return rows is not None and all(row.state is FieldState.FINAL for row in rows)


def _sequences_with_an_animal(detections: Iterable[CurrentProposal]) -> frozenset[SequenceId]:
    """Give the sequences in which one of the detections names an animal."""
    return frozenset(
        each.proposal.sequence
        for each in detections
        if TrackKind.ANIMAL in each.proposal.named.types
    )


def _label_of(facts: list[SequenceFacts]) -> str | None:
    """Name the card that all the sequences came from, else their station, else nothing."""
    cards = {f.card for f in facts}
    stations = {f.station_code for f in facts}
    if len(cards) == 1:
        return next(iter(cards))
    return next(iter(stations)) if len(stations) == 1 else None


def _period_of(facts: list[SequenceFacts]) -> Period:
    if not facts:
        return Period(start=dt.date.min, end=dt.date.min)
    return Period(
        start=min(f.captured_at for f in facts).date(), end=max(f.captured_at for f in facts).date()
    )


def _rectangle_of(stored: str) -> Rectangle:
    """Read a box from the column that keeps it as a JSON list of four numbers."""
    left, top, width, height = json.loads(stored)
    return (float(left), float(top), float(width), float(height))


def _refuse_same_track(track: TrackId, other: TrackId) -> None:
    """Refuse to give a track's boxes to the track itself.

    The screen offers only another track of the sequence, so the same track breaks P5 of
    give_stretch and join_tracks (UC-02 V7.2).

    Raises:
        InvalidInputError: When both name the same track.
    """
    if track == other:
        message = f"track {track} cannot receive its own boxes"
        raise InvalidInputError(_TRACK_INPUT, message)


def _refuse_boxed_frames(
    receiving: Track, annotator: PersonId, given: Collection[BoundingBox]
) -> None:
    """Refuse a give or a join that would leave an animal two of her boxes on one frame.

    An animal has one box on a frame, so PACHA moves nothing and names the frames (UC-02 V7.4,
    D-440). A proposal's box never refuses the act, because no act of hers can remove it.

    Args:
        receiving: The animal that would receive her boxes.
        annotator: The annotator.
        given: Her boxes that the act gives that animal.

    Raises:
        FrameAlreadyBoxed: When the animal already holds her box on one of their frames.
    """
    frames = receiving.frames_held_by(annotator, given)
    if frames:
        raise FrameAlreadyBoxed(frames)


# The reasons that bar a person from every field of an escalation, as X1 of reassign_assignment
# bars her from a batch: she is inactive, lacks both roles, or may not see one of its fields.
_BARRED: Final = frozenset(
    {
        RefusalReason.PERSON_INACTIVE,
        RefusalReason.ROLE_MISSING,
        RefusalReason.FIELD_NOT_VISIBLE,
    }
)


def _fields_for_replacement(
    new_holder: PersonId, refusals: Mapping[FieldOfASequenceId, RefusalReason | None]
) -> frozenset[FieldOfASequenceId]:
    """Give the fields that the person who replaces another on an escalation receives.

    A field that she answered or flagged stays out and returns to the review queue (UC-19 E6).

    Args:
        new_holder: The person named.
        refusals: Each field that still waits for the replaced person, with the reason why the
            person named cannot receive it, or None.

    Returns:
        The fields that she can receive.

    Raises:
        PersonMayNotHoldBatch: When she is inactive, lacks both roles or may not see a field (X1
            of reassign_assignment).
        PersonHasNothingLeftInBatch: When no field is left for her (X3 of reassign_assignment).
    """
    barred = sorted(reason.value for reason in _BARRED.intersection(refusals.values()))
    if barred:
        message = f"person {new_holder} cannot receive the fields of the escalation: {barred}"
        raise PersonMayNotHoldBatch(message)
    receivable = frozenset(field for field, reason in refusals.items() if reason is None)
    if not receivable:
        message = f"the escalation has no field that still waits for person {new_holder}"
        raise PersonHasNothingLeftInBatch(message)
    return receivable


def _refuse_discard_of_escalation(
    escalation: Escalation, discarded_fields: Collection[ObservationFieldId]
) -> None:
    """Refuse a discard of answers on the fields of a batch for an escalation, which has none.

    Args:
        escalation: The escalation.
        discarded_fields: The fields whose answers the coordinator discards.

    Raises:
        InvalidInputError: When she names a field.
    """
    if discarded_fields:
        message = f"assignment {escalation.id} is an escalation, which has no batch of fields"
        raise InvalidInputError(_FIELDS_INPUT, message)


def _refuse_unasked_fields(
    a_assignment: BatchAssignment,
    asked: AbstractSet[ObservationFieldId],
    discarded_fields: Collection[ObservationFieldId],
) -> None:
    """Refuse a discard of fields that the assignment's batch does not ask.

    The screen offers only the fields that the batch asks (UC-07 V1.1, V2.1, V5.1), so a field
    outside them breaks P3 of cancel_assignment and of discard_assignment_answers. One field
    outside the set is enough to refuse. The check stays out of the operations' docstrings for the
    reason that ``_refuse_another_holder`` gives.

    Args:
        a_assignment: The assignment.
        asked: The fields that its batch asks.
        discarded_fields: The fields whose answers the coordinator discards.

    Raises:
        InvalidInputError: When a field is not one that the batch asks.
    """
    unasked = [field for field in discarded_fields if field not in asked]
    if unasked:
        message = (
            f"the batch of assignment {a_assignment.id} does not ask {len(unasked)} of the fields"
            " named"
        )
        raise InvalidInputError(_FIELDS_INPUT, message)


def _refuse_another_holder(a_assignment: BatchAssignment, holder: PersonId) -> None:
    """Refuse a hand-back of an assignment that another person holds.

    A person hands back only her own assignment (QA-5). The screen asks from her own assignment,
    so another holder breaks P3 of hand_back_assignment; the check stays out of the operation's
    docstring for the reason that ``_refuse_answer_of_another_sequence`` gives.

    Args:
        a_assignment: The assignment.
        holder: The person who asks.

    Raises:
        InvalidInputError: When she does not hold the assignment.
    """
    if a_assignment.holder != holder:
        message = f"assignment {a_assignment.id} belongs to another person"
        raise InvalidInputError(_HOLDER_INPUT, message)


def _refuse_contradiction(answer: SequenceAnswer) -> None:
    # A blank says that nothing is there, so it names no animal. A camera setup mark travels on
    # her answers, so a save without any would lose the mark silently (UC-02 main.3, V8.2).
    if answer.blank and answer.track_answers:
        message = "a blank names no track"
        raise InvalidInputError(_ANSWER_INPUT, message)
    if answer.marked_camera_setup and not (answer.blank or answer.track_answers):
        message = "a camera setup mark needs an answer on a track or a blank"
        raise InvalidInputError(_ANSWER_INPUT, message)


def _refuse_answer_of_another_sequence(answer: SequenceAnswer, sequence: SequenceId) -> None:
    """Refuse an answer that names a sequence other than the one she answers.

    The check stays out of the operation's docstring, whose Raises section lists only
    Annotation's own errors. The local API builds each address's refusals from that section, and
    a shared-kernel error there breaks tools.openapi_document.

    Args:
        answer: Her answer.
        sequence: The sequence that the operation names.

    Raises:
        InvalidInputError: When the answer is of another sequence, because the caller broke P4.
    """
    if answer.sequence != sequence:
        message = f"the answer is of sequence {answer.sequence}, not of {sequence}"
        raise InvalidInputError(_ANSWER_INPUT, message)


def _refuse_closed_assignment(a_assignment: BatchAssignment) -> None:
    """Refuse an annotator's act on a batch that is no longer hers to answer.

    A coordinator replaces her or cancels the batch on another computer, or she hands the batch
    back there, while she works (UC-02 E4, E9, E13).

    Args:
        a_assignment: Her assignment.

    Raises:
        AssignmentNoLongerOpen: When the assignment closed or its batch was cancelled.
    """
    if not a_assignment.is_open():
        message = f"assignment {a_assignment.id} was closed, or its batch was cancelled"
        raise AssignmentNoLongerOpen(message)


class _Compared(NamedTuple):
    """One answer of the person, with the field it answers and the leading answer of the others."""

    answer: ObservationId
    field: FieldRow
    hers: AnswerKey
    lead: AnswerKey | None


def _comparisons(listed: list[_Compared], reads: DistributionReads) -> list[AnswerComparison]:
    # The answers that differ from the leading answer come first, then the others, each group in
    # the order of its identifiers, so the coordinator reads the disagreements before the rest
    # (UC-07 V1.1, UC-52 V8, D-549).
    names = reads.value_names(
        value
        for each in listed
        for value in (*each.field.final_values, *each.hers[1], *(each.lead[1] if each.lead else ()))
    )
    return sorted(
        (
            AnswerComparison(
                answer=each.answer,
                sequence_field=each.field.row,
                answer_value=_name_of(each.hers, names),
                leading_answer=None if each.lead is None else _name_of(each.lead, names),
                final_value=_final_name(each.field, names),
                differs=each.lead is not None and each.hers != each.lead,
            )
            for each in listed
        ),
        key=lambda each: (not each.differs, str(each.answer)),
    )


_EXPERT_ROLES: Final = frozenset({Role.EXPERT, Role.SPECIALIST})
"""The roles that an answer of a review batch's expert carries."""


def _refusal_of(
    a_batch: Batch, person: PersonId, reading: PersonReading, *, access_ended: bool
) -> tuple[RefusalReason, ObservationFieldId | None] | None:
    # The checks and their order are those of _refuse_assignment, X1 to X5 of assign_batch, so
    # the list refuses exactly the people whom the command would refuse (UC-07 E2, E3, E6, E7).
    # A missing role reads as an access that ended when a specialist grant ended and the batch
    # takes specialists, the one case where the person did hold the role (UC-07 E2).
    hidden = a_batch.fields_hidden_from(reading.roles_in_force)
    lacking = RefusalReason.ACCESS_ENDED if access_ended else RefusalReason.ROLE_MISSING
    checks = (
        (reading.status is not PersonStatus.ACTIVE, RefusalReason.PERSON_INACTIVE),
        (a_batch.holding_roles().isdisjoint(reading.roles_in_force), lacking),
        (bool(hidden), RefusalReason.FIELD_NOT_VISIBLE),
        (a_batch.is_held_by(person), RefusalReason.ALREADY_HOLDS_BATCH),
        (
            a_batch.has_nothing_left_for(person, reading.roles_in_force),
            RefusalReason.NOTHING_LEFT_TO_ANSWER,
        ),
        (a_batch.would_exceed_people(person), RefusalReason.RULE_NEEDS_NO_MORE_PEOPLE),
    )
    reason = next((why for refused, why in checks if refused), None)
    if reason is None:
        return None
    return reason, min(hidden, key=str) if reason is RefusalReason.FIELD_NOT_VISIBLE else None


def _name_of(answer: AnswerKey, names: Mapping[FieldValueId, str]) -> str:
    # An answer of a list names its values, a number gives itself, and «not visible» or
    # «unknown» name their kind, so a coordinator reads what each person said (UC-07 V1.1).
    kind, values, number = answer
    if kind is not AnswerKind.VALUE:
        return kind.value
    if number is not None:
        return f"{number:g}"
    return ", ".join(names.get(value, str(value)) for value in values)


def _final_name(field: FieldRow, names: Mapping[FieldValueId, str]) -> str | None:
    # A Final field shows its value, its number or the kind of answer that closed it (A84).
    if not field.final:
        return None
    named = [names.get(value, str(value)) for value in field.final_values]
    return final_value_name(field.final_kind, field.final_number, named)


@dataclass(frozen=True)
class _HerAnswer:
    """One answer of hers with what the commands of its ordering read beside it.

    Attributes:
        answer: The answer.
        state: Whether it is Current or Superseded now.
        arrived: Whether its record reached the cloud store.
    """

    answer: domain.Answer
    state: AnswerState
    arrived: bool


class _OwnRecord(Protocol):
    """An entity that is its own record: it names the record's type, identifier and body."""

    @property
    def record_type(self) -> str:
        """The type of the entity's record."""

    @property
    def id(self) -> UUID:
        """The entity's identifier, which is its record's identifier."""

    def body(self) -> dict[str, JsonValue]:
        """Write the entity as its record's body."""


class _Version(Protocol):
    """A version of an entry of the catalogue, which is a record of its own (D-580)."""

    @property
    def record_type(self) -> str:
        """The type of the version's record."""

    @property
    def record(self) -> RecordId:
        """The identifier of the version's record."""

    @property
    def supersedes(self) -> RecordId | None:
        """The record of the version that this one replaces; None for a creation."""

    def body(self) -> dict[str, JsonValue]:
        """Write the version as its record's body."""


@dataclass(frozen=True, slots=True)
class _ChangeAct:
    """What the parts of one change of batches share: who made it, when, and its mark."""

    coordinator: PersonId
    lock: PartitionLockId
    now: dt.datetime
    mark: ActMark


@dataclass(frozen=True, slots=True)
class _AnswerHoldingPeople:
    """The current answer that holds a person or a vehicle on a sequence (UC-11 V5.2).

    Attributes:
        answer: The answer.
        author: The person who gave it.
        given_at: When she gave it.
        value: The name of what it holds: the value she chose, or the kind of track she drew it
            on.
    """

    answer: ObservationId
    author: PersonId
    given_at: dt.datetime
    value: str


# The language of a new characteristic's wording. The window's texts are Spanish (C1 of D-1063),
# and the service reads no person's language yet, so a new wording takes Spanish as its
# original language until the people's views reach the module (task A2-WIRE).
_WORDING_LANGUAGE: Final = InterfaceLanguage.SPANISH


def _judge_doubt(
    request: PartitionRequest,
    entries: list[QueueRow],
    facts: SequenceFacts,
    rows: FieldRows,
    *,
    held: bool,
) -> EnteringDoubt | LeftOutReason:
    """Give the doubtful field that enters, or the first cause that keeps it out (UC-06 V5, E1).

    Args:
        request: The review request.
        entries: The field's waiting entries, the longest waiting first.
        facts: The facts of its sequence.
        rows: What places and lists the doubtful fields of the scope.
        held: Whether an open review batch holds it.
    """
    doubt = DoubtKey(entries[0].sequence, entries[0].field)
    asked = [
        entry
        for entry in entries
        if not request.doubt_reasons or entry.reason in request.doubt_reasons
    ]
    passes = (
        bool(asked)
        and (not request.fields or doubt.field in request.fields)
        and passes_filters(facts, request.period, None)
    )
    cause = _doubt_cause(facts, passes=passes, held=held, listed=doubt in rows.listed)
    if cause is not None:
        return cause
    return EnteringDoubt(
        doubt.sequence,
        doubt.field,
        reason=asked[-1].reason,
        since=entries[0].entered_at,
        group=shared_group(rows.groups_named(doubt.sequence, [entry.row for entry in entries])),
        kept_to_coordinators=doubt.field in rows.kept,
    )


def _doubt_cause(
    facts: SequenceFacts, *, passes: bool, held: bool, listed: bool
) -> LeftOutReason | None:
    # The causes that a sequence can also have come first, in the order of UC-06 E1. The
    # coordinators' list comes last, since only a doubtful field stands on it (D-914, D-941).
    cause = left_out_reason(facts, passes=passes, held=held, needs_answers=True)
    if cause is None and listed:
        return LeftOutReason.ON_COORDINATORS_LIST
    return cause


# pylint: disable-next=too-many-public-methods,too-many-instance-attributes  # The design gives each method, and the module needs each outside part.
class Annotation:
    """Runs the 232 operations of the catalog that Annotation owns.

    Each public method is one operation of the operations catalog, with the catalog's signature and
    the design contract in its docstring; the local API gives each operation an address of its own
    (S1 of D-1061). The private methods are the internal steps that the class diagram gives this
    class, and only this class calls them.
    """

    # pylint: disable-next=too-many-arguments,too-many-locals  # Each outside part is one parameter.
    def __init__(  # noqa: PLR0913  # The module needs these outside parts, and a test plugs in fakes.
        self,
        own: OwnFile,
        *,
        outbox: Outbox,
        clock: TrustedClock,
        key: ComputerKeyId,
        reads: PartitionReads,
        heartbeats: LockHeartbeats,
        work: LocalWorkStore,
        fields_read: SeenVersions[ObservationFieldId, RecordId],
        species_read: SeenVersions[FieldValueId, SpeciesStanding],
        consult: ConsultReads | None = None,
        people: PeopleReads | None = None,
        media: MediaReads | None = None,
        models: ModelReads | None = None,
        store: LocalStore | None = None,
        limits: BatchLimits | None = None,
        time_limits: TimeLimitReads | None = None,
        backups: BackupPort | None = None,
        experts: ExpertsInForce | None = None,
        field_uses: FieldUses | None = None,
        stations: StationReads | None = None,
        photo_files: PhotoFiles | None = None,
    ) -> None:
        """Wire the service to the module's file and to the outside services it uses.

        Each command writes its act as records through the outbox, and the module's subscriber
        turns them into rows of ``own`` when the bus hands them over (D-1056). A service reads
        its own rows through ``own`` and the other modules' data through ``reads``, ``people`` and
        ``media`` (D-1057).

        A part that no adapter serves yet is None. An operation that needs such a part raises
        NotImplementedError, and the one part that may stay None for good is ``limits``, since a
        batch with no known limit refuses no take.

        Args:
            own: The module's own file, open for writing, which this computer's subscriber also
                writes.
            outbox: Where the records of an act go; it writes them to disk, then hands them to
                the bus.
            clock: The trusted time, which no computer's clock replaces (D-371).
            key: This computer's key, by its fingerprint, which every record carries (D-580).
            reads: The reads of the other modules' data.
            heartbeats: The marks that keep a partition lock alive.
            work: This computer's unsaved work.
            fields_read: The record of the field's version that each person last saw, so that
                update_observation_field can tell that someone else saved the field since (UC-43
                E4). The contract gives the operation no argument that carries the version.
            species_read: Whether each species was listed as identified individually, and
                retired, when each person last saw it, so that update_observation_field can tell
                that someone else changed it since (UC-43 E4, D-284).
            consult: The sequences, places and models that Consult sequences reads from the other
                modules.
            people: The standing and roles of a person, read through the people view.
            media: The size of a batch's media, read through the media view.
            models: The current models and their stored results, read through the models view.
            store: The free space of this computer's disk.
            limits: How many people may hold a batch at once.
            time_limits: The days that a specialist's role grant gives her to answer an
                escalation.
            backups: The backups, which a coordinator's erasure of a message's text tells.
            experts: Reads the experts on hand when an answer arrived, with which a read of a
                waiting undoing waives an absent expert, as the subscriber does (D-273).
            field_uses: The other modules' uses of a field, which the warning before a
                restriction (UC-43 E8) and the count of proposals (UC-43 E2) read.
            stations: The stations that a sensitive species would protect, which the preview of a
                rule's effect names (UC-37 main.2).
            photo_files: Opens the photos that an expert gives, which Media's decoder reads, so
                an act with a photo that does not open saves nothing (UC-49 E5, E7).
        """
        self._own = own
        self._outbox = outbox
        self._clock = clock
        self._key = key
        self._reads = reads
        self._heartbeats = heartbeats
        self._work = work
        self._consult = consult
        self._people = people
        self._media = media
        self._models = models
        self._store = store
        self._limits = limits
        self._time_limits = time_limits
        self._backups = backups
        self._experts = experts
        self._field_uses = field_uses
        self._stations = stations
        self._photo_files = photo_files
        self._fields_read = fields_read
        self._species_read = species_read
        self._answer_time = KeptAnswerTime(own.connection)
        # The last list or table that each person gave each field, which the screen reads right
        # after add_field_values. The refused rows exist on the computer that read the table
        # alone, so no record carries them, and the core keeps them in memory (UC-43 V2.2, E1.2).
        self._last_imports: dict[tuple[PersonId, ObservationFieldId], ValueImport] = {}
        # The last split or merge and the last deletions of each person, which the screen reads
        # right after. No record names its author's act as a whole, and the arrival of a
        # deletion drops the rows that named what it removed, so the core keeps both in memory
        # (UC-43 V3.2, main-delete.2).
        self._last_changes: dict[tuple[PersonId, ObservationFieldId], ValueChange] = {}
        self._removals: dict[
            tuple[PersonId, ObservationFieldId, FieldValueId | None], RemovalSummary
        ] = {}

    def _note_field_read(self, member: PersonId, field: ObservationFieldId) -> RecordId:
        """Remember the version of a field that a person sees, and give it.

        The page of a field calls it when a person opens the field, so that her next change
        compares with what she saw (UC-43 E4).

        Args:
            member: The person who reads.
            field: The field she reads.

        Returns:
            The record of the version in force.
        """
        version = self._find_observation_field(field).record
        self._fields_read.note_read(member, field, version)
        return version

    def _note_own_version(
        self, member: PersonId, a_field: ObservationField, version: RecordId
    ) -> None:
        """Remember the version of a field that a person's own act wrote.

        She knows what she wrote, so her next change of the field is no «meanwhile» (UC-43 E4).
        When PACHA takes the act back, her note returns to the version that she last read, or to
        the one that the act replaced when she had read none (UC-01 E6).

        Args:
            member: The person who made the act.
            a_field: The field as the act found it.
            version: The record of the version that the act wrote.
        """
        self._fields_read.note_change(
            member, a_field.id, over=a_field.record, version=version, by=version
        )

    def _record_of(
        self,
        record_type: str,
        body: dict[str, JsonValue],
        author: PersonId,
        made_at: dt.datetime,
        identifier: UUID | None = None,
    ) -> Record:
        # Version 1 is the first version of every type this service writes, and each module keeps
        # an adapter for its old versions (D-1093). An entity that is its own record gives its
        # identifier; any other act gets a new one that starts with the trusted time (D-580).
        return Record(
            identifier=RecordId(new_record_id(made_at) if identifier is None else identifier),
            type=record_type,
            version=1,
            author=author,
            key=self._key,
            time=made_at,
            superseded_record=None,
            body=with_random_value(record_type, body),
        )

    def _version_record(self, entity: _Version, author: PersonId, made_at: dt.datetime) -> Record:
        # A version of the catalogue is a record of its own that supersedes the version it
        # replaces, so the history keeps every earlier version (D-265, D-580). Its type is at
        # version 1, as every type that this service writes (D-1093).
        return Record(
            identifier=entity.record,
            type=entity.record_type,
            version=1,
            author=author,
            key=self._key,
            time=made_at,
            superseded_record=entity.supersedes,
            body=entity.body(),
        )

    def _own_record(self, entity: _OwnRecord, author: PersonId, made_at: dt.datetime) -> Record:
        # The entity is its own record, so the record takes the entity's identifier (D-580).
        return self._record_of(entity.record_type, entity.body(), author, made_at, entity.id)

    def _field_record(
        self, a_field: FieldOfASequence, author: PersonId, made_at: dt.datetime
    ) -> Record:
        # Two people may create one field on two computers, so its identifier derives from what
        # it covers and each record takes an identifier of its own. Two records with one
        # identifier would count once and reach the coordinators as a reused one (UC-10 E17.2,
        # D-583).
        return self._record_of(a_field.record_type, a_field.body(), author, made_at)

    def _annotation_records(
        self,
        annotation: list[ProposedBatch],
        lock: PartitionLockId,
        coordinator: PersonId,
        made_at: dt.datetime,
        released: PrioritisedSetId | None,
    ) -> list[Record]:
        # The ranks are read before the cut's records are appended, since a batch that names the
        # set ends it, and an ended set gives no rank (D-868).
        ranks = prioritising.set_ranks(self._own.connection, released)
        records: list[Record] = []
        for p in annotation:
            identifier, code = self._batch_identity(p, made_at)
            new_batch = AnnotationBatch.create(
                p, identifier=identifier, code=code, lock=lock, cut_from=released
            )
            records.append(self._own_record(new_batch, coordinator, made_at))
            records.extend(
                self._own_record(member, coordinator, made_at)
                for member in new_batch.admit_sequences(p, made_at=made_at, ranks=ranks)
            )
        return records

    def _review_records(
        self,
        review: list[ProposedBatch],
        lock: PartitionLockId,
        coordinator: PersonId,
        made_at: dt.datetime,
    ) -> list[Record]:
        records: list[Record] = []
        for p in review:
            identifier, code = self._batch_identity(p, made_at)
            group = DoubtRows(self._own.connection).group_named(p.species_group)
            new_review = ReviewBatch.create(
                p, identifier=identifier, code=code, lock=lock, cut_by=group
            )
            records.append(self._own_record(new_review, coordinator, made_at))
            for new_held in new_review.hold_fields(p, made_at=made_at):
                self._refuse_unknown_field(new_held.sequence, new_held.field)
                records.append(self._own_record(new_held, coordinator, made_at))
        return records

    def _batch_identity(self, p: ProposedBatch, made_at: dt.datetime) -> tuple[BatchId, BatchCode]:
        # The code reads the survey's code, the day and the end of the identifier (D-348).
        identifier = BatchId(new_record_id(made_at))
        code = batch_code(self._reads.survey_code(p.survey), made_at, identifier)
        return identifier, code

    def _refuse_sequences_already_held(self, annotation: list[ProposedBatch]) -> None:
        named = [sequence for p in annotation for sequence in p.sequences]
        if len(set(named)) != len(named):
            message = "a sequence enters one new batch only, and two proposed batches name one"
            raise ValueError(message)
        # One fixed statement for each sequence keeps the SQL free of text built at run time.
        taken = [
            sequence
            for sequence in named
            if self._own.connection.execute(
                "SELECT 1 FROM batch_membership m JOIN batch b ON b.id = m.batch"
                " WHERE m.held = 1 AND b.state = ? AND m.sequence = ? LIMIT 1",
                (BatchState.OPEN.value, str(sequence)),
            ).fetchone()
            is not None
        ]
        if taken:
            # Only one open annotation batch holds a sequence at a time (UC-06 postcondition);
            # the proposal leaves such sequences out (UC-06 E2), so this one is stale.
            message = f"{len(taken)} sequences are held by an open annotation batch already"
            raise ValueError(message)

    def _refuse_doubts_already_held(self, review: list[ProposedBatch]) -> None:
        # Only one open review batch holds a doubtful field at a time (I-29, D-517). The proposal
        # leaves held fields out, so a batch that names one is stale. A field of the coordinators'
        # list still enters, since a coordinator may name a specialist on its batch (UC-19 V4).
        named = [DoubtKey(each.sequence, each.field) for p in review for each in p.doubtful_fields]
        if len(set(named)) != len(named):
            message = (
                "a doubtful field enters one new batch only, and two proposed batches name one"
            )
            raise ValueError(message)
        taken = {held.doubt for held in DoubtRows(self._own.connection).held()} & set(named)
        if taken:
            message = f"{len(taken)} doubtful fields are held by an open review batch already"
            raise ValueError(message)

    def _refuse_unknown_field(self, sequence: SequenceId, field: ObservationFieldId) -> None:
        if find_field_of_a_sequence(self._own.connection, sequence, field) is None:
            message = f"the field {field} of the sequence {sequence} does not exist (P3)"
            raise ValueError(message)

    def abandon_partition(self, coordinator: PersonId, lock: PartitionLockId) -> None:
        """Drops the partition proposal and releases its lock.

        Use-case steps: UC-06 V4.1.

        Postconditions:
            Q1: Her partition lock ends; no batch is created.

        Effects outside PACHA's files:
            Drops the proposal from her window (UC-06 V4.2).

        Records:
            PartitionLock removal (D-228, D-265).

        Args:
            coordinator: A person with this identifier exists in the organisation (UC-06 V4.1).
            lock: A partition lock with this identifier exists and the coordinator holds it (UC-06
                V4.1).

        Raises:
            ValueError: Another coordinator holds the lock, which breaks P2. A lock that already
                ended leaves nothing to remove, and the call still drops her proposal.
        """
        a_lock = self._lock_if_any(lock)
        if a_lock is not None:
            if not a_lock.is_held_by(coordinator):
                # The caller owns P2: she abandons only a lock that she holds.
                message = f"the lock {lock} is held by another coordinator"
                raise ValueError(message)
            removal = a_lock.release()
            now = self._clock.now()
            self._outbox.append(
                self._record_of(RemovalRecord.record_type, removal.body(), coordinator, now)
            )
        # A lock that lapsed has nothing left to remove, yet her window still drops the proposal:
        # the outcome she asked for, no batch and no lock, holds either way (UC-06 V4.2).
        self._work.drop_proposal(coordinator, lock)

    def accept_calibration(self, coordinator: PersonId, preview: CalibrationPreview) -> None:
        """Creates a calibration from the previewed one, signed by the coordinator.

        Use-case steps: UC-47 main.3.

        Preconditions:
            P3: At least one expert-confirmed field is in the local store (UC-47 pre, UC-47 E1).

        Postconditions:
            Q1: A new calibration exists.
            Q2: The calibration records when the coordinator signed it.
            Q3: If the cloud store stamps the record on arrival (D-370): the calibration takes its
                arrival time, the later of the two notary stamps of its record file or a
                coordinator's witness while no notary answers, from which it applies (D-371, D-908).
            Q4: The calibration names the rule version it was computed under.
            Q5: The calibration names the coordinator who signed it.
            Q6: If a calibration is counted now: the calibration names the calibration it replaces.
            Q7: One reliability per person and species group exists for each row of the preview.
            Q8: The reliability takes the value PACHA learned.
            Q9: The reliability keeps the score on easy fields.
            Q10: The reliability keeps the score on hard fields.
            Q11: If the value was held at a bound (D-708): a value held at a bound of its role's
                range is marked.
            Q12: The reliability belongs to the new calibration.
            Q13: The reliability names the person it describes.
            Q14: The reliability names the species group it concerns.
            Q15: One reliability per person and field exists for each row of the preview.
            Q16: The reliability takes the value PACHA learned.
            Q17: The reliability keeps the score on easy fields.
            Q18: The reliability keeps the score on hard fields.
            Q19: If the value was held at a bound (D-708): a value held at a bound of its role's
                range is marked.
            Q20: The reliability belongs to the new calibration.
            Q21: The reliability names the person it describes.
            Q22: The reliability names the field it concerns.
            Q23: If the preview holds weights: the calibration keeps each person's box weight and
                behaviour-span weight.
            Q24: If the preview holds precisions: one precision exists for each model and category
                of the preview.
            Q25: If the preview holds precisions: the precision takes the share that experts
                confirmed.
            Q26: If the preview holds precisions: the precision belongs to the new calibration.
            Q27: If the preview holds precisions: the precision names the model it measures.
            Q28: If the preview holds precisions: the precision names the category, a value of the
                field.
            Q29: A new audit exists.
            Q30: The audit records when it was made.
            Q31: The audit names the rule version it ran under.
            Q32: If the audit found fields: one disagreement exists for each field the audit sends
                to the experts.
            Q33: If the audit found fields: the disagreement names the audit model that found it.
            Q34: If the audit found fields: the disagreement keeps how sure that model is.
            Q35: If the audit found fields: the disagreement belongs to the audit.
            Q36: If the audit found fields: the disagreement names the field of the sequence it
                doubts.
            Q37: If the audit found fields: the disagreement names the value the audit model
                prefers.
            Q38: If annotators are flagged: the audit names the annotators flagged for agreeing with
                the experts too often.
            Q39: The calibration names the audit that was saved with it.

        Arrival:
            The calibration counts when it is the first of those that replace the same one to reach
            the cloud, and when no newer rule version was stamped before it; otherwise it stays in
            the history marked not counted and its author reviews the values again (UC-47 E2.1,
            E7.1; D-370).

        Records:
            Calibration (D-265, D-580).
            Audit (D-265, D-580).
            AuditFlags (D-265, D-580, D-712).

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-47
                pre).
            preview: The calibration it replaces exists, and every person, species group, field and
                model of the preview exists (UC-47 main.1, UC-47 main.3).

        Raises:
            RuleChangedDuringReview: The rule version in force is not the version the preview was
                computed under (UC-47 E3, D-370).
            AnswersChangedSincePreview: Answers arrived or changed after the preview was computed
                (UC-47 E5).
            AnotherCalibrationArrived: Another coordinator's calibration that replaces the same one
                reached this computer (UC-47 E6, D-370).
        """
        the_organisation = self._need(self._people, "the people view").organisation_of(coordinator)
        a_rule = self._find_rule_in_force(the_organisation)
        learned = self._check_preview(the_organisation, a_rule, preview)
        signed_at = self._clock.now()
        audit = Audit.create(a_rule, signed_at, preview.audit)
        # The record keeps the values she reviewed as they are, so every computer uses them and
        # never computes them again (TC-12). The role averages come from the same checked
        # answers, since the preview shows no average (the planner's ruling under D-1114).
        values = CalibrationValues(
            group_reliabilities=tuple(
                GroupReliability(
                    person=row.person,
                    value=row.reliability,
                    easy_score=row.easy_score,
                    hard_score=row.hard_score,
                    at_bound=row.at_bound,
                    species_group=row.group,
                )
                for row in preview.group_reliabilities
            ),
            field_reliabilities=tuple(
                FieldReliability(
                    person=row.person,
                    value=row.reliability,
                    easy_score=row.easy_score,
                    hard_score=row.hard_score,
                    at_bound=row.at_bound,
                    field=row.field,
                )
                for row in preview.field_reliabilities
            ),
            drawing_weights=preview.drawing_weights,
            model_precisions=preview.model_precisions,
            role_averages=learned.values().role_averages,
        )
        new_calibration = Calibration.create(
            a_rule,
            coordinator,
            signed_at,
            preview.replaces,
            audit,
            values,
            identifier=preview.calibration,
        )
        # The audit, its flags and the calibration form one act, so they commit together; the
        # flags travel apart, because only coordinators' computers receive them (D-960).
        self._outbox.append(
            self._record_of(Audit.record_type, audit.body(), coordinator, signed_at, audit.id),
            self._record_of(
                AuditFlags.record_type,
                audit.flag_annotators(preview.flagged_annotators).body(),
                coordinator,
                signed_at,
            ),
            self._record_of(
                Calibration.record_type, new_calibration.body(), coordinator, signed_at
            ),
        )

    def accept_partition(
        self,
        coordinator: PersonId,
        lock: PartitionLockId,
        batches: list[ProposedBatch],
        batch_size: int,
    ) -> None:
        """Creates the annotation or review batches of the accepted proposal.

        The operation puts their sequences or doubtful fields in them and ends the coordinator's
        lock.

        Use-case steps: UC-06 main.3.

        Postconditions:
            Q1: For each proposed batch p of the accepted proposal that is an annotation batch: a
                new annotation batch exists.
            Q2: For each proposed batch p of the accepted proposal: the batch gets its readable
                code, such as ST25-1002-7f3a.
            Q3: For each proposed batch p of the accepted proposal and for each field it asks: the
                batch asks each field of the proposal.
            Q4: For each proposed batch p of the accepted proposal marked blind: the batch is blind
                when she marked it so (UC-06 V7).
            Q5: For each proposed batch p of the accepted proposal whose difficulty she overrode
                (UC-06 V1.1): the batch keeps the difficulty she set over the estimate.
            Q6: For each proposed batch p of the accepted proposal and for each sequence it holds: a
                new membership exists.
            Q7: For each proposed batch p of the accepted proposal and for each sequence it holds:
                the membership belongs to the new batch.
            Q8: For each proposed batch p of the accepted proposal and for each sequence it holds:
                the membership names its sequence.
            Q9: For each proposed batch p of the accepted proposal and for each sequence it holds:
                the membership starts now.
            Q10: For each proposed batch p of the accepted proposal cut from a prioritised set: a
                batch cut from a prioritised set keeps the rank of each sequence (UC-06 V3.2).
            Q11: For each proposed batch p of the accepted proposal that is a review batch: a new
                review batch exists.
            Q12: For each proposed batch p of the accepted proposal that is a review batch: the
                batch gets its readable code.
            Q13: For each proposed batch p of the accepted proposal that is a review batch, for each
                doubtful field: the review batch holds each doubtful field of the proposal.
            Q14: For each proposed batch p of the accepted proposal that is a review batch, for each
                doubtful field: a held field exists for each doubtful field.
            Q15: For each proposed batch p of the accepted proposal that is a review batch, for each
                doubtful field: the holding starts now.
            Q16: Her lock ends once the batches exist (UC-06 main.4).
            Q17: For each proposed batch p of the accepted proposal that is a review batch and
                names a species group: a review batch cut by species group shows that group
                (A110).

        Arrival:
            If another coordinator's records reached the cloud store first on any of the sequences,
            her batches stay in the history, marked not counted (UC-06 main.4; D-370).

        Records:
            AnnotationBatch (D-265, D-580). One cut from a released set names it, and the first
            such cut ends the set (D-868).
            ReviewBatch (D-265, D-580).
            PartitionLock removal (D-228, D-265).

        Args:
            coordinator: A person with this identifier exists in the organisation (UC-06 pre).
            lock: A partition lock with this identifier exists and the coordinator holds it (UC-06
                main.3).
            batches: Every survey, camera, sequence, doubtful field and field that the proposed
                batches name exists (UC-06 main.3, UC-06 main.2).
            batch_size: The size of the request whose proposal she accepts, in sequences for an
                annotation partition and in doubtful fields for a review partition. The catalog
                gives the operation no such parameter, so the planner's ruling of 19 November
                2026 under D-1114 adds it; ``get_last_batch_size`` offers it the next time (D-498).

        Raises:
            PartitionLockLapsed: Her lock no longer holds when she accepts (UC-06 E6).
            ValueError: The size is under 1, or a proposed batch breaks a rule of its batch: a
                batch of an annotation proposal asks no field, holds no sequence or holds one
                that an open batch holds already; a proposal of a review batch holds no doubtful
                field, names a field that does not exist or one that an open review batch holds,
                or two proposed batches name one (I-29). Nothing is written.
        """
        now = self._clock.now()
        a_lock = self._lock_if_any(lock)
        if (
            a_lock is None
            or not a_lock.is_held_by(coordinator)
            or not a_lock.holds_at(now, self._heartbeats.last_marked(lock))
        ):
            message = f"the lock {lock} no longer holds, so no batch is created"
            raise PartitionLockLapsed(message)
        if batch_size < 1:
            message = f"the size of a request is one or more, not {batch_size}"
            raise ValueError(message)
        annotation = [p for p in batches if p.kind is BatchKind.ANNOTATION]
        review = [p for p in batches if p.kind is BatchKind.REVIEW]
        self._refuse_sequences_already_held(annotation)
        self._refuse_doubts_already_held(review)
        # Every entity is built before any record leaves, so a proposal that breaks a rule of
        # its batch makes no record at all.
        records: list[Record] = []
        released = a_lock.scope.prioritised_set
        records.extend(self._annotation_records(annotation, lock, coordinator, now, released))
        records.extend(self._review_records(review, lock, coordinator, now))
        removal = a_lock.release()
        records.append(self._record_of(removal.record_type, removal.body(), coordinator, now))
        self._outbox.append(*records)
        # Her window offers the size she asked for, not the size of the largest batch: a request
        # of 100 over 60 sequences, or a merge of two batches of 60 into one of 120, still
        # offers 100 next time (D-498; the planner's ruling of 19 November 2026 under D-1114).
        self._work.keep_batch_size(coordinator, a_lock.scope.kind, batch_size)

    def accept_proposals(
        self, annotator: PersonId, sequence: SequenceId, acceptance: ProposalAcceptance
    ) -> None:
        """Records that the annotator accepts the model's proposals for the sequence as her answers.

        Use-case steps: UC-02 V5.3, UC-02 E6.2.

        Preconditions:
            P4: She holds an assignment whose batch holds the sequence (UC-02 pre).

        Postconditions:
            Q1: For each proposal the acceptance takes (UC-02 V5.3): a new answer exists.
            Q2: She is the person who classified.
            Q3: The answer is for the field of the sequence that the proposal was made on.
            Q4: The answer names the assignment it came through (I-19).
            Q5: The answer records when it was made.
            Q6: The answer accepts that proposal; an accepted value is her own answer (UC-02 V5.4).
            Q7: If the proposal names a value of a list field: the answer names the value of the
                proposal (I-64).

        Arrival:
            The answer counts only when its record reaches the cloud store while her assignment is
            open (D-370).

        Records:
            Answer (D-265, D-580).

        Args:
            annotator: A person with this identifier exists in the organisation (UC-02 pre).
            sequence: A sequence with this identifier exists, read through the Media view (UC-02
                V5.3).
            acceptance: Every track, field and model that the acceptance names exists, and each
                proposal it takes was made on its own field of the sequence (UC-02 V5.3, UC-02 E6.2,
                I-64).

        Raises:
            AssignmentNoLongerOpen: Her assignment on the sequence was replaced, cancelled or handed
                back from another computer, or its batch was cancelled, while she worked (UC-02 E4,
                UC-02 E9, UC-02 E13).
        """
        # The checks follow the lanes of fragment F1 in the sequence diagram, and a refusal writes
        # nothing, since the records leave together once every field has its answer.
        a_assignment = self._find_open_assignment_holding(annotator, sequence)
        if a_assignment is None:
            message = f"the assignment of {annotator} on sequence {sequence} is closed"
            raise AssignmentNoLongerOpen(message)
        fields = self._find_fields(sequence)
        if acceptance.track is not None:
            # A screen loaded before the match may still name a track that joined another (UC-37).
            shown = track_counted_on(self._own.connection, acceptance.track)
            acceptance = acceptance.model_copy(update={"track": shown})
        self._refuse_acceptance_naming_nothing(acceptance, fields)
        fields = self._on_her_screen(a_assignment, annotator, sequence, fields)
        made_at = self._clock.now()
        taken = False
        records: list[Record] = []
        # The fields come in a fixed order, so the records of one acceptance leave in the same
        # order on every run.
        for a_field in sorted(fields, key=lambda each: (str(each.track), str(each.field))):
            proposals = a_field.proposals_taken(acceptance)
            if not proposals:
                continue
            taken = True
            her_answer = self._find_her_answer(annotator, a_field.id)
            new_answer = a_assignment.accept(
                annotator, a_field, proposals, her_answer=her_answer, made_at=made_at
            )
            if new_answer is not None:
                records.append(self._own_record(new_answer, annotator, made_at))
        self._refuse_one_value_naming_nothing(acceptance, taken=taken)
        if records:
            self._append_on_her_tracks(annotator, records)

    def add_field_values(
        self, member: PersonId, field: ObservationFieldId, table: ValueTable
    ) -> None:
        """Creates the values of a pasted table in a field of the kind list of values.

        Use-case steps: UC-43 V2.1.

        Preconditions:
            P3: The field takes a list of values: it is a list field or the species field (UC-43
                V2.1, I-15, I-50).
            P4: The field is not one of PACHA's two fixed fields, "Cuántos" and "Tipo de
                observación" (UC-43 main-update.1, UC-43 main-delete.1, D-802, I-15).
            P5: The field is not hidden from her: it is unrestricted, or its mark admits her (UC-43
                main-update.1, UC-43 main-retrieve.2, D-360, D-955).

        Postconditions:
            Q1: If the field is not the species field, and the name is free: no other value or field
                holds it, and no other value holds the scientific name (UC-43 E1.2): one new value
                exists for each row.
            Q2: If the field is the species field, and the name is free: no other value or field
                holds it, and no other value holds the scientific name (UC-43 E1.2): one new species
                exists for each row.
            Q3: The value takes the name of the row, with its translations.
            Q4: If the row gives a definition: the value takes its one-line definition.
            Q5: The value records when it was added, so only later answers vote on it.
            Q6: The value belongs to the field.
            Q7: If the row gives a term: the value names the Camtrap DP term it exports as.
            Q8: If the field is the species field: the species takes its scientific name.
            Q9: If the field is the species field: the species takes the rank of its name.
            Q10: If the field is the species field and the row gives a guild: the species takes the
                feeding guild of its row.
            Q11: If the field is the species field and the row names a group that does not exist: a
                class, an order or a family that no group holds yet becomes a taxonomic group.
            Q12: If a new group: the group takes the name the table writes.
            Q13: If a new group: the group takes its rank.
            Q14: If a new group: the group belongs to the organisation.
            Q15: If the field is the species field and the row names a family: the species joins the
                group of its row.
            Q16: If the row gives a category: a proposal exists for each threat category the row
                gives.
            Q17: If the row gives a category: the proposal names the IUCN list or the national list.
            Q18: If the row gives a category: the proposal gives the category.
            Q19: If the row gives a category: the proposal concerns the new species.
            Q20: If the row gives a category: the proposal names the person who gave the table.

        Arrival:
            A row whose name another value took first stays in the history marked not counted (UC-43
            E1.1; D-370).

        Records:
            FieldValue (D-265, D-580).
            Species (D-265, D-580).
            TaxonomicGroup (D-265, D-580).
            ThreatCategoryProposal (D-265, D-580).

        Args:
            member: A person with this identifier exists and holds the expert or coordinator role
                (UC-43 pre).
            field: An observation field with this identifier exists (UC-43 main-update.1, UC-43
                main-delete.1).
            table: The contract states no precondition on this argument.

        Raises:
            ValueTableLacksColumn: The table has no column for the value's name, or, for the species
                field, none for the scientific name (UC-43 E7).
        """
        a_field = self._find_observation_field(field)
        refuse_unfit_field(kind=a_field.kind, fixed=a_field.fixed)
        the_organisation = self._need(self._people, "the people view").organisation_of(member)
        missing = self._find_missing_column(table, a_field)
        if missing is not None:
            message = f"the table has no column for the {missing.value} (UC-43 E7)"
            raise ValueTableLacksColumn(message)
        # The checks read the rows this computer shows. Another computer may hold a name that this
        # one has not received, so the arrival judges the same rule again, and the value that
        # reached the cloud first counts (UC-43 E1.1, D-370).
        rows = self._find_free_rows(table, a_field)
        now = self._clock.now()
        new_groups, groups = self._plan_groups(rows.free, a_field.kind, the_organisation, now)
        values = a_field.add_values(
            list(rows.free), added_at=now, first_position=len(a_field.values), groups=groups
        )
        # Each row that gives a threat category proposes it for the species that the row made. A
        # table only proposes: a coordinator accepts a category in UC-37 (D-946).
        proposals = [
            value.propose(member, threat_list, category, made_at=now)
            for row, value in zip(rows.free, values, strict=True)
            if isinstance(value, Species)
            for threat_list, category in threat_categories_of(row)
        ]
        records = [
            *(self._own_record(each, member, now) for each in new_groups),
            *(self._version_record(each, member, now) for each in values),
            *(self._own_record(each, member, now) for each in proposals),
        ]
        if records:
            # A table whose every row is refused writes no act, since an empty act would carry no
            # record for the cloud to count (UC-43 E1.2).
            self._outbox.append(*records)
        # The screen shows the names in use as «refused as already in use», so a row that lacks a
        # cell stays apart with its reason (UC-43 V2.2, E1.2).
        self._last_imports[(member, field)] = ValueImport(
            added_values=frozenset(each.id for each in values),
            refused_names=frozenset(each.name for each in rows.in_use),
            incomplete_rows=rows.incomplete,
            proposals=frozenset(each.id for each in proposals),
        )

    def assign_batch(self, coordinator: PersonId, namings: set[BatchNaming]) -> None:
        """Creates an assignment for each person named on a batch.

        Use-case steps: UC-07 main.3, UC-07 V3.3.

        Postconditions:
            Q1: For each person named on each batch (UC-07 main.3): a new batch assignment exists.
            Q2: For each person named on each batch (UC-07 main.3): the batch holds the new
                assignment.
            Q3: For each person named on each batch (UC-07 main.3): the person named works the
                assignment.
            Q4: For each person named on each batch (UC-07 main.3): the coordinator issued it.
            Q5: For each person named on each batch (UC-07 main.3): the assignment records when it
                was issued.
            Q6: For each person named on each batch (UC-07 main.3) and the person is a specialist
                with a time limit (UC-07 V3.1): a specialist's assignment carries her time limit.

        Arrival:
            Each assignment counts when its record reaches the cloud store while the batch is still
            open (D-370); the person named is told when it counts.

        Records:
            BatchAssignment (D-265, D-580).

        Args:
            coordinator: A person with this identifier exists in the organisation (UC-07 pre).
            namings: Every batch and every person that the namings name exists (UC-07 main.3, UC-07
                V3.3).

        Raises:
            PersonMayNotHoldBatch: The person named is inactive, lacks the role the batch needs, her
                access as a specialist ended, or she may not see a field the batch asks (UC-07 E2,
                UC-07 V3.3).
            PersonAlreadyHoldsBatch: The person named already holds the batch (UC-07 E3, UC-07
                V3.3).
            BatchNoLongerOnOffer: A selected batch is Cancelled or Deleted, was changed, or a
                coordinator is changing it (UC-07 E5, UC-06 V2, UC-06 V6, UC-06 V9).
            PersonHasNothingLeftInBatch: The person named has a counted answer on every field still
                open in the batch that her roles let her answer (UC-07 E6, UC-07 V3.3, UC-16 V9).
                A field whose answers she showed is left for another active expert (UC-16 E9).
            TooManyPeopleForBatch: The people named would be more than the consensus rule needs on a
                sequence if everyone agrees (UC-07 E7, UC-07 V3.3).
            LookupError: No batch has the identifier, which breaks P2.
        """
        people = self._need(self._people, "the people view")
        now = self._clock.now()
        active_experts = self._find_active_experts()
        found: dict[BatchId, Batch] = {}
        records: list[Record] = []
        # The namings come as a set, so a fixed order gives the same refusal for the same act.
        # Each person is checked against the batch with the people named before her, and the
        # records leave only once every person passed, so a refusal records nothing (UC-07 E7).
        for n in sorted(namings, key=lambda naming: str(naming.batch)):
            a_batch = found.get(n.batch) or self._batch_to_assign(
                n.batch, active_experts=active_experts
            )
            found[n.batch] = a_batch
            for named in sorted(n.people, key=lambda p: str(p.person)):
                reading = people.get_person(named.person)
                self._refuse_assignment(a_batch, named.person, reading)
                new_assignment = a_batch.assign(
                    named.person,
                    coordinator,
                    _time_limit_of(named, reading),
                    identifier=AssignmentId(new_record_id(now)),
                    issued_at=now,
                )
                a_batch.add_assignment(new_assignment)
                records.append(self._own_record(new_assignment, coordinator, now))
        for record in records:
            self._outbox.append(record)

    def _batch_to_assign(
        self,
        batch: BatchId,
        *,
        apart_from: AssignmentId | None = None,
        active_experts: frozenset[PersonId] = frozenset(),
    ) -> Batch:
        # An unknown batch breaks P2, and the local API answers it as an unknown identifier.
        try:
            return self._find_batch(batch, apart_from=apart_from, active_experts=active_experts)
        except LookupError as unknown:
            raise UnknownIdentifierError(str(unknown)) from unknown

    def _refuse_assignment(
        self,
        a_batch: Batch,
        person: PersonId,
        reading: PersonReading,
        *,
        replacing: bool = False,
        discarded: frozenset[ObservationId] = frozenset(),
    ) -> None:
        # The checks follow the lanes of fragment F2 of the sequence diagram, X1 to X5, and the
        # contract's preconditions stay with the lists that offer the batches and the people
        # (Object-Oriented Analysis and Design for Information Systems, §12.1). A reassignment
        # raises the same four exceptions as a naming does, and none for the offer: the assignment
        # that it replaces is open, so its batch is neither cancelled nor deleted, and an open
        # assignment holds its batch (UC-07 V1.1; D-518).
        if not a_batch.may_be_held_by(reading):
            hidden = sorted(map(str, a_batch.fields_hidden_from(reading.roles_in_force)))
            why = (
                f"she may not see the fields {', '.join(hidden)}"
                if hidden
                else (f"she is inactive or lacks the role that batch {a_batch.code} needs")
            )
            message = f"{person} may not hold batch {a_batch.code}: {why}"
            raise PersonMayNotHoldBatch(message)
        if a_batch.is_held_by(person):
            message = f"{person} already holds batch {a_batch.code}"
            raise PersonAlreadyHoldsBatch(message)
        if not replacing and (self._is_locked(a_batch.id) or a_batch.is_withdrawn()):
            ended = self._why_not_on_offer(a_batch)
            message = f"batch {a_batch.code} is no longer on offer because {ended}"
            raise BatchNoLongerOnOffer(message)
        if a_batch.has_nothing_left_for(person, reading.roles_in_force):
            message = f"batch {a_batch.code} asks no field that {person} could still answer"
            raise PersonHasNothingLeftInBatch(message)
        self._count_places(a_batch, discarded)
        if a_batch.would_exceed_people(person):
            message = (
                f"{person} would be one person too many: batch {a_batch.code} already has the "
                f"{a_batch.people_allowed} people its consensus rule needs"
            )
            raise TooManyPeopleForBatch(message)

    def cancel_assignment(
        self,
        coordinator: PersonId,
        assignment: AssignmentId,
        reason: str,
        discarded_fields: set[ObservationFieldId],
    ) -> None:
        """Cancels the assignment and discards the answers on the named fields.

        An escalation has no batch, so no batch asks a field of it: a discard of fields is refused,
        and the cancellation alone closes it (UC-19 E10.1).

        Use-case steps: UC-07 V2.1.

        Preconditions:
            P4: The assignment is Issued or Being worked (UC-07 V2.1).

        Postconditions:
            Q1: A new cancellation exists.
            Q2: The cancellation closes the assignment.
            Q3: The cancellation records when it closed the assignment.
            Q4: The cancellation carries her reason.
            Q5: If she discards answers of some fields (discarded_fields is not empty): a new
                discard exists.
            Q6: If she discards answers of some fields (discarded_fields is not empty), for each
                such answer: the discard names each answer of the assignment on the fields she
                discards.
            Q7: If she discards answers of some fields (discarded_fields is not empty): the discard
                records when it was made.
            Q8: If she discards answers of some fields (discarded_fields is not empty): the discard
                carries her reason.

        Arrival:
            The cancellation counts when its record reaches the cloud store while the assignment is
            still open (D-370).

        Records:
            Cancellation (D-265, D-580).
            Discard (D-265, D-580).

        Args:
            coordinator: A person with this identifier exists in the organisation (UC-07 pre).
            assignment: An assignment with this identifier exists in Annotation's store (UC-07
                V2.1).
            reason: The contract states no precondition on this argument.
            discarded_fields: Every field named exists and the batch asks it (UC-07 V2.1).

        Raises:
            ValueError: The assignment is not Issued or Being worked, or its batch is cancelled,
                which breaks P4. Nothing is written.
        """
        # An unknown assignment breaks P2 and raises UnknownIdentifierError, and a field that the
        # batch does not ask breaks P3. She names the fields whose answers she discards, and
        # every other answer of the person keeps counting (UC-07 V2.1).
        a_assignment = self._find_assignment_to_close(assignment)
        if isinstance(a_assignment, Escalation):
            _refuse_discard_of_escalation(a_assignment, discarded_fields)
            now = self._clock.now()
            closing = a_assignment.cancel(reason, cancelled_at=now)
            self._outbox.append(self._act_record(closing, coordinator, now, None))
            return
        answers = self._answers_on(a_assignment, discarded_fields) if discarded_fields else None
        now = self._clock.now()
        cancelled = a_assignment.cancel(reason, cancelled_at=now, answers=answers)
        # The two records carry no act mark, since the cancellation counts by the closing rule
        # at its arrival and the discard counts whatever closes the assignment, as a discard of
        # a Complete assignment does (D-370, D-967).
        records = [self._act_record(cancelled.closing, coordinator, now, None)]
        if cancelled.discard is not None:
            records.append(self._act_record(cancelled.discard, coordinator, now, None))
        self._outbox.append(*records)

    def cancel_batch(
        self, coordinator: PersonId, batch: BatchId, reason: str, answers: AnswerDisposition
    ) -> None:
        """Cancels the batch with a reason and either keeps or discards the answers given in it.

        Use-case steps: UC-06 V6.1.

        Preconditions:
            P3: The batch is open, not Cancelled, not Deleted (UC-06 V6.1).

        Postconditions:
            Q1: The batch records its cancel reason; its state Cancelled follows from it.
            Q2: For each assignment of the batch that is Issued or Being worked (UC-06 V6.2): a new
                cancellation exists.
            Q3: For each such assignment: the cancellation closes that assignment.
            Q4: For each such assignment: the cancellation records when it closed the assignment.
            Q5: For each such assignment: the cancellation carries her reason.
            Q6: If she chose to discard the answers (answers = Discard): a new discard exists.
            Q7: If she chose to discard, for each answer given in the batch: the discard names each
                answer given in the batch.
            Q8: If she chose to discard: the discard records when it was made.
            Q9: If she chose to discard: the discard carries her reason.

        Arrival:
            The cancellation is done only when her record is the earliest act on the batch;
            otherwise it stays in the history, marked not counted (UC-06 V6.2; CE-7, D-370).

        Records:
            Batch (D-265, D-580).
            Cancellation (D-265, D-580).
            Discard (D-265, D-580).

        Args:
            coordinator: A person with this identifier exists in the organisation (UC-06 V6.1).
            batch: A batch with this identifier exists in Annotation's store (UC-06 V6.1).
            reason: The contract states no precondition on this argument.
            answers: The contract states no precondition on this argument.

        Raises:
            ValueError: The batch is not open, which breaks P3. Nothing is written.
        """
        a_batch = self._find_batch(batch)
        reads = BatchActReads(self._own.connection)
        now = self._clock.now()
        # Every assignment that is Issued or Being worked closes as cancelled, and a discard names
        # each answer given in the batch, so the batch builds both before any record leaves.
        shown = reads.open_assignments(batch)
        open_assignments = [self._find_assignment(a) for a in shown]
        cancelled = a_batch.cancel(
            reason,
            answers,
            cancelled_at=now,
            open_assignments=open_assignments,
            answers_given=reads.answers_given(batch)
            if answers is AnswerDisposition.DISCARD
            else [],
        )
        # A discard names the answers that the coordinator's file holds, so an answer that
        # reached the cloud store first and that the file lacked is one the coordinator could not
        # name, and the cancellation loses to it (UC-06 V6.2, UC-02 E9).
        discards = answers is AnswerDisposition.DISCARD
        mark = ActMark(
            ActId(new_record_id(now)),
            BatchAct.CANCEL_AND_DISCARD if discards else BatchAct.CANCEL,
            (batch,),
            assignments=tuple(shown),
            answers=tuple(reads.answers_shown(batch)) if discards else (),
            seen=reads.counted_acts((batch,)),
        )
        records = [self._batch_record(a_batch, coordinator, now, mark)]
        records.extend(self._act_record(c, coordinator, now, mark) for c in cancelled.closings)
        if cancelled.discard is not None:
            records.append(self._act_record(cancelled.discard, coordinator, now, mark))
        self._outbox.append(*records)

    def change_batch(
        self, coordinator: PersonId, lock: PartitionLockId, change: BatchChange
    ) -> None:
        """Applies a split, a merge, a move or a take-out to batches.

        The batches are ones that nobody holds and that have no answers.

        Use-case steps: UC-06 V9.3.

        Preconditions:
            P4: Nobody holds a batch of the change and it has no answers; two batches merge only
                when they ask the same fields and are both blind or both not (UC-06 V9.1, UC-06
                V1.1).

        Postconditions:
            Q1: For each part of a split or a merge that is an annotation batch: a new annotation
                batch exists.
            Q2: For each part of a split or a merge: the batch gets its readable code, such as
                ST25-1002-7f3a.
            Q3: For each part of a split or a merge and for each field it asks: the batch asks each
                field of the proposal.
            Q4: For each part of a split or a merge marked blind: the batch is blind when she marked
                it so (UC-06 V7).
            Q5: For each part of a split or a merge whose difficulty she overrode (UC-06 V1.1): the
                batch keeps the difficulty she set over the estimate.
            Q6: For each part of a split or a merge and for each sequence it holds: a new membership
                exists.
            Q7: For each part of a split or a merge and for each sequence it holds: the membership
                belongs to the new batch.
            Q8: For each part of a split or a merge and for each sequence it holds: the membership
                names its sequence.
            Q9: For each part of a split or a merge and for each sequence it holds: the membership
                starts now.
            Q10: For each part of a split or a merge cut from a prioritised set: a batch cut from a
                prioritised set keeps the rank of each sequence (UC-06 V3.2).
            Q11: For each part of a split or a merge that is a review batch: a new review batch
                exists.
            Q12: For each part of a split or a merge that is a review batch: the batch gets its
                readable code.
            Q13: For each part of a split or a merge that is a review batch, for each doubtful
                field: the review batch holds each doubtful field of the proposal.
            Q14: For each part of a split or a merge that is a review batch, for each doubtful
                field: a held field exists for each doubtful field.
            Q15: For each part of a split or a merge that is a review batch, for each doubtful
                field: the holding starts now.
            Q16: If the change is a split or a merge: a split or a merge ends each batch it came
                from, as deleted.
            Q17: If the change is a move or a take-out: a new freeing exists.
            Q18: If the change is a move or a take-out: the freeing records when it was made.
            Q19: If the change is a move or a take-out: the freeing carries her reason.
            Q20: If the change is a move or a take-out, for each such sequence: the freeing ends the
                membership of each sequence moved or taken out.
            Q21: For each part of a split or a merge that is a review batch and whose old batches
                all show one group: a review batch cut by species group shows that group (A110).

        Arrival:
            The change is done only when her record is the earliest act on the batches; otherwise it
            stays in the history, marked not counted (UC-06 V9.4; CE-7, D-370).

        Records:
            AnnotationBatch (D-265, D-580).
            ReviewBatch (D-265, D-580).
            Batch (D-228, D-265, D-580).
            Freeing (D-265, D-580).

        Args:
            coordinator: A person with this identifier exists in the organisation (UC-06 V9.3).
            lock: A partition lock with this identifier exists and the coordinator holds it (UC-06
                V9.3).
            change: Every batch and sequence that the change names exists (UC-06 V9.1, UC-06 V9.3).

        Raises:
            PartitionLockLapsed: The lock no longer holds when the coordinator confirms
                (UC-06 E6, D-904).
            ValueError: A batch of the change is not open, is held or has answers, two batches
                that merge ask other fields or differ in blindness, or the parts do not cover the
                sequences of the batches exactly once, which breaks P4. Nothing is written.
        """
        now = self._clock.now()
        self._refuse_lapsed_lock(coordinator, lock, now)
        reads = BatchActReads(self._own.connection)
        old = [self._find_batch(batch) for batch in change.batches]
        for a_batch in old:
            if (
                a_batch.state is not BatchState.OPEN
                or a_batch.holders
                or reads.has_answers(a_batch.id)
            ):
                message = f"batch {a_batch.id} is held, has answers or is not open (P4, D-518)"
                raise ValueError(message)
        mark = ActMark(
            ActId(new_record_id(now)),
            BatchAct.CHANGE,
            tuple(change.batches),
            seen=reads.counted_acts(change.batches),
        )
        act = _ChangeAct(coordinator, lock, now, mark)
        if change.kind in {ChangeKind.SPLIT, ChangeKind.MERGE}:
            records = self._reshaped_records(act, change, old)
        else:
            records = self._freed_records(act, change, old)
        self._outbox.append(*records)

    def change_field_readers(
        self, coordinator: PersonId, field: ObservationFieldId, readers: FieldReaders
    ) -> None:
        """Changes who reads a restricted field.

        The choice decides whether experts and specialists may see and answer the field. Use-case
        steps: UC-43 V7.3.

        Preconditions:
            P3: The field is restricted, and the new readers are again the coordinators only, or the
                coordinators, experts and specialists (UC-43 V7.1, D-955).

        Postconditions:
            Q1: The field has the readers she chose.

        Arrival:
            The change counts once it arrives; each answer to the field moves to the folder the new
            readers admit (UC-43 V7.4; D-955).

        Records:
            ObservationField (D-265, D-580).

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-43
                pre).
            field: An observation field with this identifier exists (UC-43 main-update.1, UC-43
                main-delete.1).
            readers: The contract states no precondition on this argument.

        A call that comes round the screen is refused as an invalid input when the field is not
        restricted or the new readers are every member, which only a lift gives.
        """
        a_field = self._find_observation_field(field)
        refuse_changing_readers(a_field, readers)
        now = self._clock.now()
        changed = a_field.change_readers(readers, made_at=now)
        self._outbox.append(self._version_record(changed, coordinator, now))
        self._note_own_version(coordinator, a_field, changed.record)

    def clear_proposals(self, annotator: PersonId, sequence: SequenceId) -> None:
        """Removes every track of the sequence from the annotator's work at once.

        The proposals stay recorded.

        Use-case steps: UC-02 V6.1.

        Preconditions:
            P3: She holds an assignment whose batch holds the sequence (UC-02 pre).

        Postconditions:
            Q1: For each track of origin drawn that she created: the tracks that she drew on the
                sequence no longer exist; the detector's tracks and every proposal stay recorded.

        Effects outside PACHA's files:
            Drops the detector's tracks from her unsaved work in the window; they stay recorded
            (UC-02 V6.1, UC-02 V11.2).

        Records:
            Track removal (D-228, D-265).

        Args:
            annotator: A person with this identifier exists in the organisation (UC-02 pre).
            sequence: A sequence with this identifier exists, read through the Media view (UC-02
                V6.1).

        Raises:
            AssignmentNoLongerOpen: Her assignment on the sequence was replaced, cancelled or handed
                back from another computer, or its batch was cancelled, while she worked (UC-02 E4,
                UC-02 E9, UC-02 E13).
        """
        a_assignment = self._find_open_assignment_holding(annotator, sequence)
        if a_assignment is None:
            message = f"the assignment of {annotator} on sequence {sequence} is closed"
            raise AssignmentNoLongerOpen(message)
        made_at = self._clock.now()
        removals: list[RemovalRecord] = []
        # A track that she drew ends with her labels, as the whole-animal reach of delete_boxes
        # ends it (D-440): her answers end first, and an answer's removal ends its boxes and
        # spans with it. The detector's tracks and every proposal stay recorded (D-228).
        for a_track in self._find_tracks_drawn_by(annotator, sequence):
            removals.extend(a_track.remove_answers(annotator))
            removals.append(a_track.remove(through=a_assignment.id))
        if removals:
            self._outbox.append(*self._removal_records(removals, annotator, made_at))
        # Her window keeps the answer she began on the tracks that stay recorded, so it drops
        # them from her unsaved work (UC-02 V6.1, V11.2).
        self._work.drop_tracks(annotator, sequence)

    def close_guide(self, annotator: PersonId) -> None:
        """Records that the annotator skipped or finished the guide.

        The operation list_guide_parts then gives its parts only to a call from the help.

        The annotator skips or finishes the guide, and PACHA never shows it again; she can open it
        from the help. Use-case steps: UC-02 V18.1.

        Postconditions:
            Q1: The guide counts as closed for her, skipped or finished, so it does not show again
                (UC-02 V18.1).

        Effects outside PACHA's files:
            The window keeps that the annotator closed the guide, so list_guide_parts gives its
            parts only to a call from the help (UC-02 V18.1, operations catalog).

        Args:
            annotator: A person with this identifier exists and holds the annotator role (UC-02
                V18.1).
        """
        # The mark is interface data of this computer, which the model leaves out (§8.1), so the
        # local work store keeps it and no record carries it (UC-02 V18.1).
        self._work.mark_guide_closed(annotator)

    def count_media_showing_people(self, coordinator: PersonId, scope: ExportScope) -> int:
        """Counts the media of the scope that show people.

        A medium shows people when an answer or a proposal puts a person's track on it. Media in
        «Papelera» or erased go into no package, so they count none (UC-11 rules; D-956, D-968).
        Use-case steps: UC-11 E2.1.

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-11
                pre).
            scope: Every survey and deployment of the scope exists (UC-11 main.1, UC-11 E2).

        Returns:
            The number of media.
        """
        # The local API lets only a coordinator call it, so the query reads no role (QA-5).
        del coordinator
        media = self._need(self._media, "the media view")
        showing = scope_reads.media_showing_people(
            self._own.connection, media.sequences_in_scope(scope)
        )
        # The sequences of the scope hold more media than the scope: a period cuts a sequence's
        # media apart, so the count asks Media which of the lit media the scope reaches.
        return media.count_in_scope(showing, scope)

    def count_proposals_naming(
        self, member: PersonId, field: ObservationFieldId, value: FieldValueId | None
    ) -> int:
        """Counts the proposals that still name a value or field that the actor retires or deletes.

        The proposals come from the model in use for the field.

        Use-case steps: UC-43 E2.1.

        Args:
            member: A person with this identifier exists and holds the expert or coordinator role
                (UC-43 pre).
            field: An observation field with this identifier exists (UC-43 main-update.1, UC-43
                main-delete.1).
            value: When a value is given, it belongs to the field (UC-43 E2).

        Returns:
            Each field of the result and the data it comes from:
            count: the number of proposals (C113) on a_field that name the value, or that the
                current model of the field made when no value is given (A210).

        Raises:
            shared_kernel.errors.InvalidInputError: The field's mark does not admit her (D-955).
        """
        a_field = self._find_observation_field(field)
        self._refuse_hidden(member, a_field)
        uses = self._need(self._field_uses, "the other modules' uses of a field")
        proposals = FieldQueryReads(self._own.connection).proposals_naming(field, value)
        return sum(count for model, count in proposals.items() if uses.is_current_for(model, field))

    def count_sequences_left(self, holder: PersonId, assignment: AssignmentId) -> int:
        """Counts the sequences of the assignment that the holder has not answered yet.

        Use-case steps: UC-02 main.4.

        Args:
            holder: A person with this identifier exists in the organisation (UC-02 pre).
            assignment: An assignment with this identifier exists in Annotation's store (UC-02
                main.4).
        """
        return len(self._left_for(self._find_assignment(assignment), holder))

    def create_characteristic(self, expert: PersonId, species: SpeciesId, wording: str) -> None:
        """Creates a characteristic of a species with its wording.

        Use-case steps: UC-49 V4.1.

        Postconditions:
            Q1: A new characteristic exists.
            Q2: The characteristic takes her wording, signed by her.
            Q3: The characteristic belongs to the list of the species.

        Records:
            Characteristic (D-265, D-801).

        Args:
            expert: A person with this identifier exists and holds the expert role (UC-49 pre).
            species: A species with this identifier exists on the list of species identified
                individually (UC-49 main-create.1, D-284).
            wording: The contract states no precondition on this argument.

        Raises:
            CharacteristicAlreadyListed: The list of the species already holds a characteristic with
                this wording (UC-49 V4.1).
        """
        text = _tidy_wording(wording)
        if self._lists_wording(species, text):
            raise CharacteristicAlreadyListed
        now = self._clock.now()
        new_characteristic = Characteristic.create(
            species, MultilingualText(text, _WORDING_LANGUAGE, {}), made_at=now
        )
        self._outbox.append(self._version_record(new_characteristic, expert, now))

    def create_individual(self, expert: PersonId, draft: IndividualDraft) -> None:
        """Creates an individual of a species.

        The individual has its code, characteristics, description and photos.

        Use-case steps: UC-49 main-create.1.

        Postconditions:
            Q1: A new individual exists.
            Q2: The individual belongs to its species.
            Q3: The individual takes its code, which is never given again.
            Q5: If she wrote a description: the individual takes the description she wrote.
            Q6: If she chose characteristics: the individual carries the characteristics she chose.
            Q7: One new reference photo exists for each photo she gives.
            Q8: The photo records the flank it shows.
            Q9: The photo records when it entered the catalogue.
            Q10: The individual holds the photo.
            Q11: The photo points to the brought photo that Media keeps without its metadata.

        Arrival:
            A code that another individual took first stays in the history marked not counted (UC-49
            E1.1; D-370).

        Records:
            Individual (D-265, D-580).
            ReferencePhoto (D-265, D-580).

        Args:
            expert: A person with this identifier exists and holds the expert role (UC-49 pre).
            draft: The species of the draft is on the list of species identified individually, and
                its characteristics come from the list kept for that species (UC-49 main-create.1,
                D-284, I-73).

        Raises:
            IndividualCodeTaken: The code is taken by an individual of the catalogue, or by one
                merged or deleted (UC-49 E1, I-16).
            PhotoUnreadable: A photo she gives cannot be read as an image, so nothing is saved
                (UC-49 E5).
        """
        if self._find_individual_by_code(draft.species, draft.code) is not None:
            raise IndividualCodeTaken
        self._refuse_unreadable(draft.photos)
        now = self._clock.now()
        new_individual = Individual.create(
            draft.species,
            draft.code,
            draft.description,
            set(draft.characteristics),
            made_at=now,
        )
        new_photos = new_individual.add_photos(
            draft.photos, added_at=now, act=new_individual.record
        )
        self._outbox.append(
            self._version_record(new_individual, expert, now),
            *(self._version_record(photo, expert, now) for photo in new_photos),
        )

    def create_observation_field(self, member: PersonId, field: ObservationFieldDraft) -> None:
        """Creates an observation field with its name, kind, values and consensus settings.

        Use-case steps: UC-43 main-create.1.

        Preconditions:
            P3: A number field comes with its unit, its range and its tolerance, one answer per
                animal and no list of values; any other kind has no unit (UC-43 main-create.1, I-15,
                D-803, D-804).
            P4: The draft is not a second species field (UC-43 post, I-50).

        Postconditions:
            Q1: If the kind is not number: a new observation field exists.
            Q2: If the kind is number: a new number field exists.
            Q3: The field takes the name she wrote, with its translations.
            Q4: If she wrote a description: the field takes its description.
            Q5: The field records its kind, which never changes.
            Q6: The field records whether it takes one answer per animal or time ranges.
            Q7: If she chose several values per answer: the field takes several values in one
                answer.
            Q8: PACHA sets the level of measurement from the kind.
            Q9: If the kind is number: the number field records its unit.
            Q10: The field belongs to the organisation.
            Q11: If she named fields: the field depends on each field she named.
            Q12: If the kind is number: the rule in force gets the first setting of the number
                field: its range and its tolerance.
            Q13: If the field is not the species field, and the field has values: one new value
                exists for each row.
            Q14: The value takes the name of the row, with its translations.
            Q15: If the row gives a definition: the value takes its one-line definition.
            Q16: The value records when it was added, so only later answers vote on it.
            Q17: The value belongs to the field.
            Q18: If the row gives a term: the value names the Camtrap DP term it exports as.

        Arrival:
            The record counts once it arrives; when another field with the name reached the cloud
            first, hers stays in the history marked not counted and she is told (UC-43 E1.1; D-370).

        Records:
            ObservationField (D-265, D-580).
            NumberFieldSetting (D-265, D-580).
            FieldValue (D-265, D-580).

        Args:
            member: A person with this identifier exists and holds the expert or coordinator role
                (UC-43 pre).
            field: Every field that the draft says the new field depends on exists (UC-43
                main-create.1, D-805).

        Raises:
            NameAlreadyHeld: Another field holds the name in one of its languages, whatever its
                capitals; retired fields count (UC-43 E1, I-72).
            IndividualFieldAlreadyExists: The draft is an individual field, and the organisation
                already has one (I-50).
        """
        refuse_unfit_draft(field)
        the_organisation = self._need(self._people, "the people view").organisation_of(member)
        name = wording_of(field.name, field.original_language, field.name_translations)
        # The checks read the rows this computer shows, its own waiting acts included. Another
        # computer may still hold the name or the individual place, so the arrival judges the
        # same two rules again, and the record that reached the cloud first counts (UC-43 E1.1,
        # I-50, D-370).
        holder = self._find_holder(name, None)
        if holder is not None:
            message = (
                f"the field «{holder.name.original}» holds the name «{field.name}»"
                " in one of its languages"
            )
            raise NameAlreadyHeld(message)
        repeated = repeated_value_name(field.values)
        if repeated is not None:
            message = f"two values of the field hold the name «{repeated}» (I-72)"
            raise NameAlreadyHeld(message)
        if field.kind is FieldKind.INDIVIDUAL and self._find_individual_observation_field():
            message = "the organisation has its individual field already"
            raise IndividualFieldAlreadyExists(message)
        now = self._clock.now()
        new_field = ObservationField.create(
            the_organisation, field, level_for(field.kind), made_at=now
        )
        records = [self._version_record(new_field, member, now)]
        if isinstance(new_field, NumberField) and field.range is not None:
            # The setting is the first of this field in the consensus rule in force. The person who
            # saves the field authors this record beside the field's, and her computer signs both
            # (D-265, D-801). The setting names the rule's version by identifier.
            setting = NumberFieldSetting.create(
                self._rule_in_force_of(the_organisation),
                new_field.id,
                Interval(field.range.lowest, field.range.highest),
                0.0 if field.tolerance is None else field.tolerance,
                made_at=now,
            )
            records.append(self._own_record(setting, member, now))
        records.extend(
            self._version_record(value, member, now)
            for value in new_field.add_values(list(field.values), added_at=now)
        )
        self._outbox.append(*records)

    def decline_calibration(self, coordinator: PersonId, preview: CalibrationPreview) -> None:
        """Declines the computed calibration and saves no calibration.

        The operation saves the signed record of the audit and the record of the flagged annotators.

        The values in use stay in force. Use-case steps: UC-47 V3.1.

        Postconditions:
            Q1: A new audit exists.
            Q2: The audit records when it was made.
            Q3: The audit names the rule version it ran under.
            Q4: If the audit found fields: one disagreement exists for each field the audit sends to
                the experts.
            Q5: If the audit found fields: the disagreement names the audit model that found it.
            Q6: If the audit found fields: the disagreement keeps how sure that model is.
            Q7: If the audit found fields: the disagreement belongs to the audit.
            Q8: If the audit found fields: the disagreement names the field of the sequence it
                doubts.
            Q9: If the audit found fields: the disagreement names the value the audit model prefers.
            Q10: If annotators are flagged: the audit names the annotators flagged for agreeing with
                the experts too often.

        Arrival:
            The audit counts once it arrives; its disagreements then wait in the review queue (UC-47
            V3.2).

        Records:
            Audit (D-265, D-580).
            AuditFlags (D-265, D-580, D-712).

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-47
                pre).
            preview: The calibration it replaces exists, and every person, species group, field and
                model of the preview exists (UC-47 main.1, UC-47 main.3).
        """
        the_organisation = self._need(self._people, "the people view").organisation_of(coordinator)
        a_rule = self._find_rule_in_force(the_organisation)
        made_at = self._clock.now()
        audit = Audit.create(a_rule, made_at, preview.audit)
        # No calibration is saved and the values in use stay, yet the audit's disagreements still
        # reach the review queue and the flags stay with the coordinators (UC-47 V3.2, D-960).
        self._outbox.append(
            self._record_of(Audit.record_type, audit.body(), coordinator, made_at, audit.id),
            self._record_of(
                AuditFlags.record_type,
                audit.flag_annotators(preview.flagged_annotators).body(),
                coordinator,
                made_at,
            ),
        )

    def delete_batch(self, coordinator: PersonId, batch: BatchId) -> None:
        """Deletes a batch that holds no answers and frees its sequences.

        Use-case steps: UC-06 V2.1.

        Preconditions:
            P3: Nobody holds the batch, and it has no answers (UC-06 V2.1, D-518).

        Postconditions:
            Q1: The batch keeps the date it was deleted; its state Deleted follows from it and its
                sequences are free for a new partition (nothing is destroyed in place).

        Arrival:
            The batch shows removed only when no assignment was issued and no answer reached the
            cloud store before her record; otherwise the deletion stays in the history, marked not
            counted (UC-06 V2.2; CE-7, D-370).

        Records:
            Batch (D-228, D-265, D-580).

        Args:
            coordinator: A person with this identifier exists in the organisation (UC-06 V2.1).
            batch: A batch with this identifier exists in Annotation's store (UC-06 V2.1).

        Raises:
            ValueError: The batch is not open, someone holds it or it has answers, which breaks P3.
                Nothing is written.
        """
        a_batch = self._find_batch(batch)
        now = self._clock.now()
        a_batch.delete(now, answered=BatchActReads(self._own.connection).has_answers(batch))
        mark = ActMark(
            ActId(new_record_id(now)),
            BatchAct.DELETE,
            (batch,),
            seen=BatchActReads(self._own.connection).counted_acts((batch,)),
        )
        self._outbox.append(self._batch_record(a_batch, coordinator, now, mark))

    def delete_boxes(
        self, annotator: PersonId, sequence: SequenceId, deletion: BoxDeletion
    ) -> None:
        """Deletes the bounding boxes of a track stretch that the annotator names.

        The deletion reaches one frame, every frame from one on, a stretch, or the whole animal with
        its label. Use-case steps: UC-02 V5.3, UC-02 V14.3.

        Preconditions:
            P3: She holds an assignment on a batch that holds the sequence (UC-02 pre).
            P5: The reach brings what it needs: a frame for one frame or from a frame on, a stretch
                for a stretch (UC-02 V14.3).

        Postconditions:
            Q1: If the reach is OneFrame: her box on that frame ends.
            Q2: If the reach is FromFrameOn: from that frame to the next gap or the end of the
                track: her boxes from that frame to the next gap or the end of the track end.
            Q3: If the reach is Stretch: her boxes of the stretch end.
            Q4: If the reach is WholeAnimal: all her boxes of the animal end.
            Q5: If the reach is WholeAnimal: her answers on the animal end with its boxes, which
                removes its label (UC-02 V14.3).
            Q6: If the reach is WholeAnimal: her behaviour spans on the animal end with her answers,
                since a span cannot outlive the answer it belongs to (A88; Object-Oriented Analysis
                and Design for Information Systems, §12.6.3, pp. 232-233).

        Arrival:
            The record counts only when it arrives while her assignment is open, as her answers do;
            otherwise it stays in the history (UC-02 E4, E9, E13; D-370).

        Records:
            BoundingBox removal (D-265, D-580, D-228).
            Answer removal (D-265, D-580, D-228).
            BehaviourSpan removal (D-265, D-580, D-228).

        Args:
            annotator: A person with this identifier exists and holds the annotator role (UC-02
                pre).
            sequence: A sequence with this identifier exists (UC-02 V14.3).
            deletion: The track it names is a track of the sequence (UC-02 V14.3, UC-02 V5.3).

        Raises:
            AssignmentNoLongerOpen: Her assignment was replaced, cancelled or handed back from
                another computer, or its batch was cancelled, while she worked (UC-02 E4, UC-02 E9,
                UC-02 E13).
            SequenceNoLongerInBatch: A coordinator freed the sequence from the batch while she
                worked (UC-02 E10, UC-06 V8).
        """
        self._working_assignment(annotator, sequence)
        a_track = self._need_track(sequence, deletion.track)
        removals = a_track.delete_boxes(annotator, deletion)
        if deletion.reach is DeletionReach.WHOLE_ANIMAL:
            removals.extend(a_track.remove_answers(annotator))
        made_at = self._clock.now()
        self._outbox.append(
            *(self._record_of(r.record_type, r.body(), annotator, made_at) for r in removals)
        )

    def delete_field_value(
        self, member: PersonId, field: ObservationFieldId, value: FieldValueId
    ) -> None:
        """Deletes a value of a field that no answer uses.

        A call that comes round the screen is refused as an invalid input: the field is one of
        PACHA's two fixed fields, or the value does not belong to the field. Use-case steps:
        UC-43 main-delete.1, UC-43 E2.2.

        Preconditions:
            P4: The field is not one of PACHA's two fixed fields, "Cuántos" and "Tipo de
                observación" (UC-43 main-update.1, UC-43 main-delete.1, D-802, I-15).
            P5: The field is not hidden from her: it is unrestricted, or its mark admits her (UC-43
                main-update.1, UC-43 main-retrieve.2, D-360, D-955).
            P6: When a model in use still proposes what she retires or deletes, she saw the count of
                those proposals and confirmed (UC-43 E2).

        Postconditions:
            Q1: The value is deleted.

        Arrival:
            When an answer that uses the value reached the cloud before her deletion, the deletion
            stays in the history marked not counted and she is told (UC-43 E3.1; D-370).

        Records:
            FieldValue (D-265, D-228).

        Args:
            member: A person with this identifier exists and holds the expert or coordinator role
                (UC-43 pre).
            field: An observation field with this identifier exists (UC-43 main-update.1, UC-43
                main-delete.1).
            value: A value with this identifier belongs to the field (UC-43 main-delete.1).

        Raises:
            FieldOrValueInUse: An answer uses the value (UC-43 E3, D-370).
        """
        a_field = self._find_observation_field(field)
        refuse_deleting_value(a_field, value)
        now = self._clock.now()
        deletion = a_field.remove_value(value, made_at=now)
        self._outbox.append(self._version_record(deletion, member, now))
        named = next(each for each in a_field.values if each.id == value)
        # A value's deletion leaves no batch, which asks the field and never one value.
        self._removals[(member, field, value)] = RemovalSummary(
            removed_field=None,
            removed_value=named.name.original,
            open_batches_left=(),
            sequences_judged_again=0,
        )

    def delete_individual(self, expert: PersonId, individual: IndividualId) -> None:
        """Deletes an individual that no sighting and no answer that still counts names.

        The individual's record, its versions and its code stay.

        Use-case steps: UC-49 main-delete.1.

        Postconditions:
            Q1: The individual is marked deleted; its record, versions and code stay and its code is
                never given again (Object-Oriented Analysis and Design for Information Systems,
                §12.6.3, p. 232).

        Arrival:
            A deletion that a sighting or an answer reached the cloud before stays in the history
            marked not counted (UC-49 E2.1; D-370).

        Records:
            Individual (D-265, D-228).

        Args:
            expert: A person with this identifier exists and holds the expert role (UC-49 pre).
            individual: An individual with this identifier exists in the catalogue (UC-49
                main-delete.1).

        Raises:
            IndividualStillCounted: A sighting, or an answer that still counts, names the individual
                (UC-49 E2, D-286).
            IndividualMergedOrDeleted: Another expert merged the individual into another, or deleted
                it, after she chose it (UC-48 E5, UC-49 E3).
        """
        an_individual = self._find_individual(individual)
        if an_individual.is_counted():
            raise IndividualStillCounted
        if an_individual.get_state() in {IndividualState.MERGED, IndividualState.DELETED}:
            raise IndividualMergedOrDeleted
        now = self._clock.now()
        deleted_individual = an_individual.delete(at=now)
        self._outbox.append(self._version_record(deleted_individual, expert, now))

    def delete_observation_field(self, member: PersonId, field: ObservationFieldId) -> None:
        """Deletes an observation field that no answer uses.

        A call that comes round the screen is refused as an invalid input when the field is one of
        PACHA's two fixed fields. Use-case steps: UC-43 main-delete.1, UC-43 E2.2.

        Preconditions:
            P3: The field is not one of PACHA's two fixed fields, "Cuántos" and "Tipo de
                observación" (UC-43 main-update.1, UC-43 main-delete.1, D-802, I-15).
            P4: The field is not hidden from her: it is unrestricted, or its mark admits her (UC-43
                main-update.1, UC-43 main-retrieve.2, D-360, D-955).
            P5: When a model in use still proposes what she retires or deletes, she saw the count of
                those proposals and confirmed (UC-43 E2).

        Postconditions:
            Q1: The field is deleted, and its links to the open batches that ask it go with it.
            Q2: If the field has values: each value of the field is deleted with it, since a value
                cannot exist without its field.

        Arrival:
            When an answer that uses the field reached the cloud before her deletion, the deletion
            stays in the history marked not counted and she is told (UC-43 E3.1; D-370).

        Records:
            ObservationField (D-265, D-228).

        Args:
            member: A person with this identifier exists and holds the expert or coordinator role
                (UC-43 pre).
            field: An observation field with this identifier exists (UC-43 main-update.1, UC-43
                main-delete.1).

        Raises:
            FieldOrValueInUse: An answer uses the field (UC-43 E3, D-370).
            FieldHasCurrentDependents: Other current fields depend on the field (UC-43 E11).
        """
        a_field = self._find_observation_field(field)
        refuse_deleting_field(a_field, FieldReads(self._own.connection))
        now = self._clock.now()
        # The batches are read before the deletion is written, while they still ask the field.
        batches = FieldQueryReads(self._own.connection).asking_batches(field)
        self._outbox.append(self._version_record(a_field.destroy(made_at=now), member, now))
        self._removals[(member, field, None)] = RemovalSummary(
            removed_field=a_field.name.original,
            removed_value=None,
            open_batches_left=tuple(code for code, _ in batches),
            sequences_judged_again=sum(count for _, count in batches),
        )

    def discard_assignment_answers(
        self,
        coordinator: PersonId,
        assignment: AssignmentId,
        reason: str,
        discarded_fields: set[ObservationFieldId],
    ) -> None:
        """Discards the answers of the assignment on the named fields, with a reason.

        Use-case steps: UC-07 V5.1.

        Preconditions:
            P4: The assignment is Complete (UC-07 V5.1).

        Postconditions:
            Q1: For the fields she discards: a new discard exists.
            Q2: For the fields she discards, for each such answer: the discard names each answer of
                the assignment on the fields she discards.
            Q3: For the fields she discards: the discard records when it was made.
            Q4: For the fields she discards: the discard carries her reason.

        Arrival:
            The discarded answers stay in the history, marked not counted, with her reason; any
            coordinator may count them again (UC-07 V5.2; CE-7).

        Records:
            Discard (D-265, D-580).

        Args:
            coordinator: A person with this identifier exists in the organisation (UC-07 pre).
            assignment: An assignment with this identifier exists in Annotation's store (UC-07
                V5.1).
            reason: The contract states no precondition on this argument.
            discarded_fields: Every field named exists and the batch asks it (UC-07 V5.1).

        Raises:
            ValueError: The assignment is not Complete, which breaks P4. Nothing is written.
        """
        a_assignment = self._find_assignment(assignment)
        if a_assignment.state is not AssignmentState.COMPLETE:
            message = (
                f"assignment {assignment} is {a_assignment.state.value}, and only a Complete "
                "assignment's answers are discarded"
            )
            raise ValueError(message)
        # She keeps every field, so nothing changes and no record is written (UC-07 V5.1).
        if not discarded_fields:
            return
        answers = self._answers_on(a_assignment, discarded_fields)
        now = self._clock.now()
        discard = a_assignment.discard_answers(reason, discarded_at=now, answers=answers)
        self._outbox.append(self._act_record(discard, coordinator, now, None))

    def discard_batch_answers(self, coordinator: PersonId, batch: BatchId, reason: str) -> None:
        """Discards every answer given in the batch, with a reason.

        Use-case steps: UC-06 V10.1.

        Preconditions:
            P3: The batch is Complete (UC-06 V10.1).

        Postconditions:
            Q1: A new discard exists.
            Q2: For each answer given in the batch: the discard names each answer given in the
                batch.
            Q3: The discard records when it was made.
            Q4: The discard carries her reason.

        Arrival:
            The discarded answers stay in the history, marked not counted, with her reason; any
            coordinator may count them later (UC-06 V10.2; CE-7, D-900).

        Records:
            Discard (D-265, D-580).

        Args:
            coordinator: A person with this identifier exists in the organisation (UC-06 V10.1).
            batch: A batch with this identifier exists in Annotation's store (UC-06 V10.1).
            reason: The contract states no precondition on this argument.

        Raises:
            ValueError: The batch is not Complete, which breaks P3. Nothing is written.
        """
        a_batch = self._find_batch(batch)
        if a_batch.state is not BatchState.COMPLETE:
            message = f"batch {batch} is {a_batch.state}, and only a Complete batch is discarded"
            raise ValueError(message)
        now = self._clock.now()
        reads = BatchActReads(self._own.connection)
        discard = a_batch.discard_answers(
            reason, discarded_at=now, answers=reads.answers_given(batch)
        )
        self._outbox.append(self._act_record(discard, coordinator, now, None))

    def doubt_field(
        self, expert: PersonId, field_of_a_sequence: FieldOfASequenceId, doubt: Doubt
    ) -> None:
        """Records the expert's doubt on a field from an analysis.

        The doubt sends the field to the review queue (D-1014).

        Use-case steps: UC-21 V16.1.

        Preconditions:
            P3: She holds the expert role, the field is not yet Final, and the doubt names the
                reason «doubted in an analysis» (UC-21 V16.1, UC-21 V16.2).

        Postconditions:
            Q1: A new queue entry exists.
            Q2: The entry concerns that field.
            Q3: She raised the doubt.
            Q6: If doubt.text is given: a new message keeps her doubt.
            Q7: If doubt.text is given: the message belongs to that field.
            Q8: If doubt.text is given: she wrote it.
            Q9: If doubt.text is given: the message records when it was written.
            Q10: If doubt.text is given: the message records the role she holds.
            Q11: If doubt.text is given: the message keeps her words.

        Arrival:
            No answer changes. The field goes to the other experts, or to the coordinators' list
            «necesita otro experto o un especialista» when she is the only active expert (UC-21
            V16.2; D-941, D-1014).

        Records:
            ReviewQueueEntry (D-265, D-580).
            Message (D-265, D-580).

        Args:
            expert: A person with this identifier exists in the organisation (UC-21 V16.1).
            field_of_a_sequence: A field of a sequence with this identifier exists in Annotation's
                store (UC-21 V16.1).
            doubt: The contract states no precondition on this argument.
        """
        a_field = self._find_field(field_of_a_sequence)
        made_at = self._clock.now()
        entry, doubt_message = a_field.enter_review_queue(expert, doubt, entered_at=made_at)
        records = [self._own_record(entry, expert, made_at)]
        if doubt_message is not None:
            records.append(self._own_record(doubt_message, expert, made_at))
        # The entry and her words travel in one act, so that neither waits alone in the outbox
        # (D-265).
        self._outbox.append(*records)

    def end_batch(self, holder: PersonId, assignment: AssignmentId) -> None:
        """Ends the assignment when the holder closes her batch, which completes it.

        Use-case steps: UC-02 V12.2, UC-16 V6.2.

        Preconditions:
            P3: She holds the assignment, and every sequence of it has an answer or a flag (UC-02
                V12.1, UC-02 V12.2).

        Postconditions:
            Q1: The assignment gains the moment she ended it; its state Complete follows from that
                moment.

        Records:
            BatchAssignment (D-265, D-580).

        Args:
            holder: A person with this identifier exists in the organisation (UC-02 pre).
            assignment: An assignment with this identifier exists in Annotation's store (UC-02
                V12.2).
        """
        # An unknown assignment breaks P2 and raises UnknownIdentifierError, which the local API
        # answers as an unknown identifier. P3 belongs to the caller: the end question shows only
        # when every sequence has an answer or a flag (UC-02 V12.1), so no count runs again here.
        a_assignment = self._find_assignment(assignment)
        made_at = self._clock.now()
        a_assignment.complete(made_at)
        self._outbox.append(self._change_record(a_assignment, holder, made_at))

    def erase_message_text(self, coordinator: PersonId, message: MessageId, reason: str) -> None:
        """Creates the erasure of a message's text, with the coordinator's reason.

        The mark «mensaje eliminado» keeps the message's place.

        Use-case steps: UC-45 V7.1.

        Preconditions:
            P3: She holds the coordinator role, since only a coordinator may erase a message's text,
                her own included (UC-45 post, UC-45 V7.1, D-957).
            P4: The message has no erasure yet (UC-45 V7.1, UC-45 V7.2).

        Postconditions:
            Q1: A new erasure exists.
            Q2: The erasure is of that message; the message keeps its fingerprint (D-953).
            Q3: She signed the erasure.
            Q4: The erasure records when it was made.
            Q5: The erasure keeps her reason.

        Effects outside PACHA's files:
            Drops the text of the message from this computer's store at once; every other computer
            drops it at its next update (UC-45 V7.3; D-957).
            Each backup drops the text at its next run, and PACHA lists the backups not yet cleaned
            of it (UC-45 V7.3; D-956, D-958).

        Records:
            MessageErasure (D-265, D-580, D-957).

        Args:
            coordinator: A person with this identifier exists in the organisation (UC-45 V7.1).
            message: A message with this identifier exists in Annotation's store (UC-45 V7.1).
            reason: The contract states no precondition on this argument; a reason that holds no
                word is refused, since the mark «mensaje eliminado» shows it (UC-45 V7.1).
        """
        # The parts come first, so a core that lacks one refuses before any record is written.
        store = self._need(self._store, "store")
        backups = self._need(self._backups, "backups")
        a_message = self._find_message(message)
        erased_at = self._clock.now()
        erasure = a_message.erase(
            coordinator, reason, erased_at, counted=self._message_counts(message)
        )
        # The record reaches the bus at once, so this computer's rows drop the text with it; the
        # other computers drop it when the record reaches them (UC-45 V7.3, D-957).
        self._outbox.append(self._own_record(erasure, coordinator, erased_at))
        store.drop_text(message)
        backups.note_erased_text(message)

    def escalate_fields(
        self,
        member: PersonId,
        fields_of_a_sequence: set[FieldOfASequenceId],
        doubt: Doubt,
        holder: PersonId | None,
    ) -> None:
        """Escalates the fields with the expert's doubt.

        The fields go to the expert or specialist named as holder, or to nobody, which returns them
        to the review queue or the coordinators' list.

        Use-case steps: UC-16 V13.1, UC-19 main.1, UC-19 V1.1, UC-19 V2.1, UC-19 V4.1, UC-19 E3.2,
        UC-48 V4.1, UC-48 V7.1.

        Preconditions:
            P4: She holds the expert role, because a specialist answers what she receives or gives
                it back but never escalates (UC-19 QA-5, UC-16 V13.1, UC-48 V4).
            P5: When the person named is the one who escalated a field to her, she has seen the
                warning and its history and confirmed (UC-19 E3).

        Postconditions:
            Q1: If holder is named: one new escalation exists over every field handed on, in the
                state Issued.
            Q2: If holder is named: the person named works the escalation.
            Q3: If holder is named: she issued it.
            Q4: If holder is named: the escalation records when it was issued.
            Q5: If holder is named, for each field in receivable: the escalation holds the field.
            Q6: If the person named is a specialist: a specialist's escalation carries the time
                limit her role grant gives for escalations (C21.escalationDays).
            Q7: For each field in receivable: a new message exists in the conversation of each field
                handed on.
            Q8: For each field in receivable: the message belongs to that field.
            Q9: For each field in receivable: she wrote it.
            Q10: For each field in receivable: the message records when it was written.
            Q11: For each field in receivable: the message records the role she holds.
            Q12: If doubt.text is given: the message keeps her doubt in her words.
            Q13: If holder is named: the message is the doubt of this escalation.
            Q14: For each field in receivable that she holds in a review batch: the review batch
                stops holding the field, so it leaves her batch.

        Arrival:
            The escalation counts only when its record reaches the cloud store; it needs the
            connection and never waits in the outbox (UC-19 E9; D-370). A field she names nobody for
            returns to the review queue, or to the coordinators' list while no other active expert
            can answer it (UC-19 V1, V4; D-941).

        Records:
            Escalation (D-265, D-580).
            Message (D-265, D-580).
            HeldField (D-265, D-580).

        Args:
            member: A person with this identifier exists in the organisation (UC-19 pre, UC-16
                V13.1).
            fields_of_a_sequence: Every field named exists in Annotation's store (UC-19 main.1,
                UC-19 V2.1, UC-16 V13.1).
            doubt: The contract states no precondition on this argument.
            holder: When a person is named, she exists in the organisation (UC-19 main.1, UC-19
                V1.1).

        Raises:
            RecipientCannotReceive: A person is named, and she cannot receive any of the fields
                (UC-19 E1, UC-19 E2, UC-19 E6).
            FieldNoLongerHeld: She holds none of the fields (UC-19 E4).
        """
        # The reads follow messages 2 to 4 of the sequence diagram, and each refusal writes
        # nothing. A field that the person named cannot receive stays where it is, and the
        # act hands on only the fields she holds and the person named can receive (UC-19 V2).
        named = {self._field_on_the_animal(each) for each in fields_of_a_sequence}
        receivable = [
            self._as_her_escalation_names_it(member, a_field)
            for a_field in self._fields_to_hand_on(member, named, holder)
        ]
        made_at = self._clock.now()
        records: list[Record] = []
        new_escalation: Escalation | None = None
        if holder is not None:
            new_escalation = self._new_escalation(holder, member, receivable, made_at)
            records.append(self._own_record(new_escalation, member, made_at))
        for a_field in receivable:
            records.append(
                self._own_record(
                    a_field.raise_doubt(member, doubt, new_escalation, written_at=made_at),
                    member,
                    made_at,
                )
            )
            # Only a field that she holds in a review batch leaves that batch (F5 of the sequence
            # diagram). A field that was escalated to her leaves her escalation when the record of
            # the new escalation arrives, since the escalation's state is derived and no record
            # ends it (UC-19 main.2, D-235).
            if a_field.in_review_batch_of(member):
                records.append(
                    self._ended_holding_record(a_field.end_hold(member, made_at), member, made_at)
                )
        # The doubt travels with the escalation, in one act, so that nothing of it waits alone in
        # the outbox (UC-19 E9, D-370).
        self._outbox.append(*records)

    def _fields_to_hand_on(
        self,
        member: PersonId,
        fields_of_a_sequence: set[FieldOfASequenceId],
        holder: PersonId | None,
    ) -> list[FieldOfASequence]:
        """Pick the fields that she holds and that the person named can receive.

        The checks follow the lanes of fragment F2 of the sequence diagram of escalate_fields, and
        each refusal writes nothing.

        Args:
            member: The expert who escalates.
            fields_of_a_sequence: The fields she names.
            holder: The person named, or None when she names nobody.

        Returns:
            The fields to hand on, in the order of their identifiers.

        Raises:
            RecipientCannotReceive: The person named can receive none of the fields, or none of the
                fields that she holds (UC-19 E1, UC-19 E2, UC-19 E6).
            FieldNoLongerHeld: She holds none of the fields (UC-19 E4).
        """
        the_fields = sorted(self._find_fields_by_id(fields_of_a_sequence), key=lambda f: str(f.id))
        refused: set[FieldOfASequenceId] = set()
        if holder is not None:
            reading = self._need(self._people, "the people view").get_person(holder)
            refused = {
                a_field.id
                for a_field in the_fields
                if a_field.refusal_for(holder, reading) is not None
            }
            if len(refused) == len(the_fields):
                message = f"person {holder} cannot receive any of the fields"
                raise RecipientCannotReceive(message)
        mine = [a_field for a_field in the_fields if a_field.held_by(member)]
        if not mine:
            message = f"person {member} holds none of the fields any more"
            raise FieldNoLongerHeld(message)
        receivable = [a_field for a_field in mine if a_field.id not in refused]
        if not receivable:
            # She holds fields, but the person named can receive only the ones she does not hold.
            message = f"person {holder} cannot receive any of the fields that {member} holds"
            raise RecipientCannotReceive(message)
        return receivable

    def _as_her_escalation_names_it(
        self, member: PersonId, a_field: FieldOfASequence
    ) -> FieldOfASequence:
        # What she hands on goes back with the track that was escalated to her when the tracks part
        # (UC-37 main.1). A field that she holds in a review batch alone keeps its own name.
        hers = self._find_escalation_holding(member, a_field.id)
        if hers is None:
            return a_field
        return replace(a_field, id=self._field_named_by_escalation(hers.id, a_field.id))

    def _new_escalation(
        self,
        holder: PersonId,
        member: PersonId,
        receivable: list[FieldOfASequence],
        made_at: dt.datetime,
    ) -> Escalation:
        return Escalation.create(
            holder, member, made_at, set(receivable), self._time_limit_of(holder)
        )

    def _time_limit_of(self, holder: PersonId) -> dt.timedelta | None:
        # A specialist's escalation carries the days that her role grant gives her, and an expert's
        # carries none (D-270).
        days = self._need(self._time_limits, "the time-limit view").get_escalation_days(holder)
        return None if days is None else dt.timedelta(days=days)

    def exclude_person_answers(self, coordinator: PersonId, person: PersonId, role: Role) -> None:
        """Excludes from the consensus rule the answers that the person gave in the role she loses.

        The answers stay in the history.

        Use-case steps: UC-36 V12.3.

        Preconditions:
            P3: The role is expert or specialist, and the person gave at least one counted answer in
                it (UC-36 V12.1, UC-36 V12.2, D-914).

        Postconditions:
            Q1: A new discard exists over the answers she gave in that role.
            Q2: For each answer a of hers: the discard names each answer that the person gave in the
                role.
            Q3: The discard records when the coordinator made it.
            Q4: The discard keeps its reason: the person lost the role (UC-36 V12).

        Arrival:
            The fields that leave Final go back for the answers they still need, by the rule for
            reopened answers; PACHA tells the authors of their answers and the coordinators (UC-36
            V12.4; D-943).

        Records:
            Discard (D-265, D-580).

        Args:
            coordinator: A person with this identifier exists in the organisation (UC-36 V12.3).
            person: A person with this identifier exists in the organisation (UC-36 V12.3).
            role: The contract states no precondition on this argument.

        Raises:
            shared_kernel.errors.InvalidInputError: The role is neither expert nor specialist, or
                the person gave no counted answer in it, which breaks P3. Nothing is written.
        """
        hers = self._find_counted_answers_in_role(person, role)
        if role not in (Role.EXPERT, Role.SPECIALIST) or not hers:
            message = (
                "the person gave no counted answer in the role, or the role is neither expert nor "
                "specialist, so no answer is excluded"
            )
            raise InvalidInputError(_ROLE_INPUT, message)
        made_at = self._clock.now()
        discard = domain.Discard.create(hers, made_at, ROLE_REMOVED_REASON)
        record = self._own_record(discard, coordinator, made_at)
        # The mark names the act, so that the Desktop shell tells this discard from the five that
        # come with a batch or an assignment (UC-36 V12.4). A discard that names an act by this
        # word is no batch act, and the discard handler judges it by its own arrival.
        self._outbox.append(
            record.model_copy(update={"body": {**record.body, "act": EXCLUDE_PERSON_ANSWERS}})
        )

    def fill_stretch(
        self, annotator: PersonId, sequence: SequenceId, stretch: TrackStretch
    ) -> None:
        """Fills the gaps of a track stretch with filled bounding boxes.

        The filling model draws the boxes between the stretch's two ends, in place of the
        annotator's own. Use-case steps: UC-02 V14.3.

        Preconditions:
            P3: She holds an assignment on a batch that holds the sequence (UC-02 pre).
            P5: The track holds a box on each of the two frames that end the stretch (UC-02 V14.3).

        Postconditions:
            Q1: For each of her boxes between the two ends: her boxes strictly between the two ends
                of the stretch end.

        Arrival:
            The record counts only when it arrives while her assignment is open, as her answers do;
            otherwise it stays in the history (UC-02 E4, E9, E13; D-370).

        Records:
            BoundingBox removal (D-265, D-580, D-228).

        Args:
            annotator: A person with this identifier exists and holds the annotator role (UC-02
                pre).
            sequence: A sequence with this identifier exists (UC-02 V14.3).
            stretch: The track it names is a track of the sequence (UC-02 V14.3).

        Raises:
            AssignmentNoLongerOpen: Her assignment was replaced, cancelled or handed back from
                another computer, or its batch was cancelled, while she worked (UC-02 E4, UC-02 E9,
                UC-02 E13).
            SequenceNoLongerInBatch: A coordinator freed the sequence from the batch while she
                worked (UC-02 E10, UC-06 V8).
        """
        self._working_assignment(annotator, sequence)
        a_track = self._need_track(sequence, stretch.track)
        removals = a_track.delete_between(annotator, stretch)
        made_at = self._clock.now()
        # The refill is a record of its own, since a stretch that holds none of her boxes ends no
        # box and still asks Models and datasets to fill it (UC-02 V14.4, D-469).
        refill = StretchRefill(sequence, stretch)
        self._outbox.append(
            *(self._record_of(r.record_type, r.body(), annotator, made_at) for r in removals),
            self._record_of(refill.record_type, refill.body(), annotator, made_at),
        )

    def free_unanswered_sequences(
        self, coordinator: PersonId, batch: BatchId, reason: str, *, warning_confirmed: bool
    ) -> None:
        """Frees the sequences of the batch that nobody has answered yet.

        Use-case steps: UC-06 V8.1.

        Preconditions:
            P3: The batch is open, not Cancelled, not Deleted (UC-06 V8.1).
            P4: She confirmed the warning when someone answered within the days of the notice of a
                silent assignment (UC-06 V8.1).

        Postconditions:
            Q1: A new freeing exists.
            Q2: The freeing records when it was made.
            Q3: The freeing carries her reason.
            Q4: For each membership whose sequence has no answer given in this batch: the freeing
                ends the membership of each sequence that nobody answered.
            Q5: If every membership of the batch is freed (UC-06 V8.2): when nobody answered any
                sequence, the batch is cancelled as in V6.

        Arrival:
            The freeing is done only when her record is the earliest act on the batch; otherwise it
            stays in the history, marked not counted (UC-06 V8.2; CE-7, D-370).

        Records:
            Freeing (D-265, D-580).
            Batch (D-265, D-580).

        Args:
            coordinator: A person with this identifier exists in the organisation (UC-06 V8.1).
            batch: A batch with this identifier exists in Annotation's store (UC-06 V8.1).
            reason: The contract states no precondition on this argument.
            warning_confirmed: The contract states no precondition on this argument.

        Raises:
            ValueError: The batch is not an open annotation batch, every sequence of it has an
                answer, or someone answered within the days of the notice and the coordinator did
                not confirm the warning, which breaks P3 or P4. Nothing is written.
        """
        a_batch, _ = self._find_annotation_batch(batch)
        if self._find_batch(batch).state is not BatchState.OPEN:
            message = f"batch {batch} is not open, and only an open batch frees sequences"
            raise ValueError(message)
        now = self._clock.now()
        reads = BatchActReads(self._own.connection)
        self._refuse_unconfirmed_warning(coordinator, batch, now, confirmed=warning_confirmed)
        # The freeing cancels the batch when it leaves no sequence, and then each assignment that
        # is Issued or Being worked closes as cancelled, so the batch reads them before it frees.
        shown = reads.open_assignments(batch)
        freed = a_batch.free_unanswered(
            reason,
            freed_at=now,
            memberships=reads.memberships(batch),
            answered=reads.answered_sequences(batch),
            open_assignments=[self._find_assignment(a) for a in shown],
        )
        mark = ActMark(
            ActId(new_record_id(now)),
            BatchAct.FREE_AND_CANCEL if freed.cancelled else BatchAct.FREE,
            (batch,),
            tuple(m.sequence for m in freed.freeing.memberships),
            assignments=tuple(shown) if freed.cancelled else (),
            seen=reads.counted_acts((batch,)),
        )
        records = [self._act_record(freed.freeing, coordinator, now, mark)]
        # When nobody answered any sequence, the freeing cancels the batch as V6 does (Q5): it
        # ends the batch and closes each open assignment under the same act (UC-06 V6.2, V8.2).
        if freed.cancelled:
            records.append(self._batch_record(a_batch, coordinator, now, mark))
            records.extend(self._act_record(c, coordinator, now, mark) for c in freed.closings)
        self._outbox.append(*records)

    def get_addressee_notice(
        self, author: PersonId, sequence: SequenceId, field: ObservationFieldId, person: PersonId
    ) -> AddresseeNotice | None:
        """Returns a notice when the addressed person would read the doubt only after she answers.

        Use-case steps: UC-45 V1.1.

        Args:
            author: A person with this identifier exists in the organisation (UC-45 V1.1).
            sequence: A sequence with this identifier exists, read through the Media view (UC-45
                V1.1).
            field: The observation field exists and the sequence has a field of it (UC-45 V1.1).
            person: A person with this identifier exists in the organisation (UC-45 V1.1).

        Returns:
            Each field of the result and the data it comes from:
            person: the person's display name through the people view.
            reads_after_answering: true while an expert or specialist has not answered the field, so
                she reads the message once she has (UC-45 V1.1; D-275, D-934).
        """
        del author  # The local API's enforcement point has identified her (D-190).
        people = self._need(self._people, "the people view")
        a_field = self._find_field_of_the_conversation(sequence, field)
        roles = people.get_person(person).roles_in_force
        asked = Role.EXPERT in roles or Role.SPECIALIST in roles
        if not asked or a_field.answered_by(person):
            return None
        return AddresseeNotice(person=people.display_name_of(person), reads_after_answering=True)

    def get_adjacent_doubtful_field(
        self, member: PersonId, field_of_a_sequence: FieldOfASequenceId, direction: Direction
    ) -> SequenceUnderReview:
        """Returns the doubtful field before or after the given one in the review order.

        Use-case steps: UC-16 V11.1.

        Preconditions:
            P3: A doubtful field exists in the asked direction of her assignment (UC-16 V11.1).

        Args:
            member: A person with this identifier exists in the organisation (UC-16 V11.1).
            field_of_a_sequence: A field of a sequence with this identifier exists in Annotation's
                store (UC-16 V11.1).
            direction: The contract states no precondition on this argument.

        Returns:
            Each field of the result and the data it comes from:
            sequence: n.sequence.id (A81).
            assignment: the assignment that holds the field (A8, A93).
            batch: the batch of that assignment (A7); empty for an escalation.
            media: the sequence's media through the Media view (BC5, D-1038).
            place: the deployment's place, date and time through the Field register view (BC4,
                D-1038).
            fields: each doubtful field of the sequence in her assignment, with the reasons of its
                queue entries (C56.reason); the neighbour leads the list.
            tracks: the sequence's tracks with the detector's class (C37.kind, A58).
            position: the neighbour's place among the doubtful fields of the assignment.
            sequences_left: the sequences of the other doubtful fields of the assignment.
            kept_work: the work that her computer keeps on the neighbour, or empty (UC-16 V5.2,
                E3.1; D-1114).
            recovered: true when her last session ended before she saved that work or set the field
                aside (UC-16 E3.1).
        """
        field_of_a_sequence = self._field_on_the_animal(field_of_a_sequence)
        reads = ReviewReads(self._own.connection)
        reads.field_facts(field_of_a_sequence)
        every = reads.held_rows(member)
        held = next((row for row in every if row.field == field_of_a_sequence), None)
        if held is None:
            message = f"no open assignment of {member} holds field {field_of_a_sequence}"
            raise UnknownIdentifierError(message)
        of_assignment = [row for row in every if row.assignment == held.assignment]
        taken = self._taken(of_assignment)
        found = reviewing.neighbour(of_assignment, field_of_a_sequence, direction, taken)
        if found is None:
            message = f"field {field_of_a_sequence} has no {direction.value.lower()} doubtful field"
            raise UnknownIdentifierError(message)
        return self._under_review(
            member,
            found,
            reviewing.in_batch_order(of_assignment, taken),
            of_assignment,
            self._field_work(of_assignment),
        )

    def get_adjusted_proposal(
        self, coordinator: PersonId, proposal: PartitionProposal, adjustment: ProposalAdjustment
    ) -> PartitionProposal:
        """Returns the proposal after the coordinator moves, merges or splits batches in it.

        Use-case steps: UC-06 V1.1.

        Preconditions:
            P4: Two batches merge, and sequences move between two batches, only when they ask the
                same fields and are both blind or both not (UC-06 V1.1).

        Args:
            coordinator: A person with this identifier exists in the organisation (UC-06 V1.1).
            proposal: Every survey, camera, sequence and field that the proposal names exists (UC-06
                V1.1).
            adjustment: Every batch key and sequence that the adjustment names is in the proposal
                (UC-06 V1.1).

        Returns:
            Each field of the result and the data it comes from:
            batches: the proposed batches the partition cuts from the scope and the request (UC-06
                main.2, V3.2, V5.3).
            sequences_entering: the sequences of the scope that pass the filters and that no open
                batch holds, computed.
            left_out: the groups left out with their cause, as list_left_out_groups gives them
                (UC-06 E1.1).
            model_unproven: Model.untested of the model whose proposals the batches carry.

        Raises:
            ValueError: The adjustment names a batch that the proposal lacks, or a sequence outside
                the batch it leaves; it merges or moves between batches that ask other fields or
                differ in blindness (P4); it would empty a batch, or splits off none or all of one;
                or it sets a difficulty outside 0 to 1 (UC-06 V1.1).
        """
        sequences = [s for p in proposal.batches for s in p.sequences]
        facts = self._reads.facts_of(sequences)
        # A proposal names no set, so the ranks come from a set that a lock of hers holds while
        # she adjusts it (UC-06 main.2, V3.2). Without them a recut batch loses its priority.
        for released in self._sets_locked_by(coordinator):
            if _is_cut_of(proposal, prioritising.set_ranks(self._own.connection, released)):
                facts = self._ranked(facts, released)
        return adjust_proposal(proposal, adjustment, facts)

    def get_agreement_figures(
        self,
        coordinator: PersonId,
        scope: AgreementScope,
        fields: set[ObservationFieldId],
        taxon_rank: TaxonRank | None,
    ) -> AgreementReport:
        """Returns the agreement between observers on the chosen fields, in the scope.

        Use-case steps: UC-09 main.1.

        Preconditions:
            P4: The rank she compares at is a rank the species list holds (UC-09 E2, UC-09 main.1).

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-09
                pre, UC-09 main.1).
            scope: Every survey, deployment, batch and person of the scope exists (UC-09 main.1).
            fields: Every field she chose exists (UC-09 main.1).
            taxon_rank: The contract states no precondition on this argument.

        Returns:
            Each field of the result and the data it comes from:
            fields: one FieldAlphaFigure for each chosen field: alpha, interval, raw agreement and
                the counts of answers left out; computed (operations catalog, UC-09 main.1).
            box_agreement: the box score and its counts from the placed boxes of the blind batches
                in the scope; computed (operations catalog, UC-09 main.1; D-796 to D-800).
            track_agreement: the alpha of whether a track is a real animal or a false detection,
                over the tracks of the scope; computed (operations catalog, UC-09 main.1); empty
                when the detector found no track.
            disagreements: the sequences of the scope where people disagree; empty while withheld
                (UC-09 V3.1; D-744).
            confused_pairs: the pairs of values most often confused; empty while withheld (UC-09
                V3.1; D-744).
            withheld: the items that show what others answered, when she is also an expert (UC-09
                V3.1; D-744).

        Raises:
            NothingToMeasure: No sequence of the scope has answers from more than one person in
                annotation batches on the fields chosen, once each discarded answer is left out
                (UC-09 E1).
            shared_kernel.errors.InvalidInputError: The rank is none that the species list holds,
                which breaks P4; the screen offers only the ranks of list_species_list_ranks
                (UC-09 E2).
        """
        roles = set(
            self._need(self._people, "the people view").get_person(coordinator).roles_in_force
        )
        if taxon_rank is not None and taxon_rank not in self.list_species_list_ranks(coordinator):
            message = "the species list holds no species or taxon of that rank (UC-09 E2)"
            raise InvalidInputError(_RANK_INPUT, message)
        connection = self._own.connection
        sequences = self._reads.sequences_in(scope)
        readings = []
        for each in sorted(fields, key=str):
            self._find_observation_field(each)
            readings.append(agreement_report.read_field(connection, each, sequences))
        if not any(agreement_report.has_pairs(reading) for reading in readings):
            left_out = sum(agreement_report.left_out_of(reading) for reading in readings)
            message = (
                f"no sequence has answers from more than one person; {left_out} answers left out"
            )
            raise NothingToMeasure(message)
        taxa = {reading.field: species_taxa(connection, reading.field) for reading in readings}
        # An expert who is also a coordinator sees no answer of anyone else on a field not yet
        # Final, so the lists that name the answers wait until she shows a field (UC-09 V3, D-744).
        withheld = frozenset(WithheldItem) if Role.EXPERT in roles else frozenset()
        found = [
            agreement_report.disagreements(reading, taxon_rank, taxa[reading.field])
            for reading in readings
        ]
        return AgreementReport(
            fields=tuple(
                figure
                for reading in readings
                for figure in agreement_report.alpha_figures(
                    reading, taxon_rank, taxa[reading.field]
                )
                # The line of a value that every answer or no answer gives tells every sequence's
                # answer, so it waits with the other lists until she shows the field (UC-09 V3.1).
                if WithheldItem.VALUE_LINES not in withheld
                or not (figure.value is not None and figure.no_alpha_reason is not None)
            ),
            box_agreement=self._box_agreement(sequences),
            track_agreement=None,
            disagreements=None if withheld else tuple(each for lists, _ in found for each in lists),
            confused_pairs=None
            if withheld
            else tuple(each for _, pairs in found for each in pairs),
            withheld=withheld,
        )

    def get_animal_preview(
        self, annotator: PersonId, sequence: SequenceId, track: TrackId
    ) -> AnimalPreview:
        """Returns the frames that show one animal track, for her to check before she answers.

        The frames are those where the detector found the animal, each with its boxes. Use-case
        steps: UC-02 V5.1.

        Args:
            annotator: A person with this identifier exists and holds the annotator role (UC-02
                pre).
            sequence: A sequence with this identifier exists (UC-02 V5.1).
            track: The track is a track of the sequence (UC-02 V5.1).

        Returns:
            Each field of the result and the data it comes from:
            track: a_track.id.
            frames: the detected boxes of the track (A59, C11.kind = detected); the preview plays
                only those frames (UC-02 V5.2).
        """
        self._need_track_row(sequence, track)
        # The preview plays the frames where the detector found the animal and no box that a person
        # placed or a model filled, and a box that a removal ended stays out (UC-02 V5.2). A box
        # under the detector's threshold stays out too (UC-26 V3).
        rows = self._own.connection.execute(
            "SELECT medium, instant, box, kind, score FROM bounding_box"
            " WHERE track = ? AND kind = ? AND id NOT IN (SELECT removed FROM removal_record)"
            " AND id NOT IN (SELECT value FROM json_each(?)) ORDER BY instant, rowid",
            (
                str(track),
                BoxKind.DETECTED.value,
                identifier_list(self._hidden_boxes(sequence, annotator).boxes),
            ),
        ).fetchall()
        return AnimalPreview(track=track, frames=tuple(_box_view(row) for row in rows))

    def get_answer_counts(self, annotator: PersonId, assignment: AssignmentId) -> AnswerCounts:
        """Returns how many sequences of the assignment are answered, flagged and blank.

        Use-case steps: UC-02 V12.1.

        Args:
            annotator: A person with this identifier exists in the organisation (UC-02 pre).
            assignment: An assignment with this identifier exists in Annotation's store (UC-02
                V12.1).

        Returns:
            Each field of the result and the data it comes from:
            answered: the sequences of the assignment on which she has an answer, computed.
            flagged: the sequences of the assignment where one of her Current answers is flagged
                (C112.flagged, derived).
            blank: the sequences of the assignment that she answered blank, with no track (UC-02
                main.3).
        """
        return answer_counts(self._standings(self._find_assignment(assignment), annotator))

    def get_answer_holding_person_or_vehicle(
        self, coordinator: PersonId, medium: MediaId
    ) -> PersonOrVehicleAnswer | None:
        """Returns the current answer that stops the lift, if any.

        The answer belongs to the medium's sequence and holds a person or a vehicle.

        Use-case steps: UC-11 V5.2.

        Args:
            coordinator: A person with this identifier exists in the organisation (UC-11 V5.2).
            medium: A medium with this identifier exists, read through the Media view (UC-11 V5.1,
                UC-11 V5.2).

        Returns:
            Each field of the result and the data it comes from:
            author: a.classifiedBy.id (A11).
            sequence: the medium's sequence through the Media view (A5).
            value: the name of the value: a person or a vehicle (A86).
            given_at: a.classificationTimestamp (C10.classificationTimestamp).
        """
        del coordinator  # The local API's enforcement point checks her role (D-190).
        sequence = self._need(self._media, "the media view").sequence_of(medium)
        found = self._find_answer_holding_people(sequence)
        if found is None:
            return None
        return PersonOrVehicleAnswer(
            author=found.author, sequence=sequence, value=found.value, given_at=found.given_at
        )

    def get_answer_lock(
        self, member: PersonId, field_of_a_sequence: FieldOfASequenceId
    ) -> AnswerLock:
        """Returns whether the person's answer on the field is locked.

        The result adds whether she may still comment or escalate.

        Use-case steps: UC-16 V12.1, UC-18 E5.1, UC-48 V6.1.

        Args:
            member: A person with this identifier exists in the organisation (UC-16 V12.1, UC-18
                E5.1, UC-48 V6.1).
            field_of_a_sequence: A field of a sequence with this identifier exists in Annotation's
                store (UC-16 V12.1, UC-18 E5.1, UC-48 V6.1).

        Returns:
            Each field of the result and the data it comes from:
            locked: her answer on the field is locked (C112.locked, derived; D-737), or it came
                through work that ended and no open review work of hers holds the field (UC-18 E5).
            may_add_comment: her answer is locked, because a comment stays allowed on a locked
                answer (C112.locked; D-737).
            may_escalate: the field is not Final and she holds the expert role; a specialist never
                escalates (C51.state; UC-16 V13.1).
        """
        field_of_a_sequence = self._field_on_the_animal(field_of_a_sequence)
        a_field = self._find_field(field_of_a_sequence)
        roles = self._need(self._people, "the people view").get_person(member).roles_in_force
        holding = self._find_assignments_holding_field(member, field_of_a_sequence)
        closed = a_field.has_closed_answer_by(member) and (
            self._open_one_of(holding, field_of_a_sequence) is None
        )
        return reviewing.answer_lock(
            locked=a_field.has_locked_answer_by(member) or closed,
            state=a_field.state,
            roles=roles,
        )

    def get_answer_place(
        self, expert: PersonId, field_of_a_sequence: FieldOfASequenceId
    ) -> AnswerPlace:
        """Returns where the expert's answer on a field that is not Final belongs.

        The answer belongs in a review batch, in Annotate sequence, or with another expert or a
        specialist.

        Use-case steps: UC-18 E1.1.

        Args:
            expert: A person with this identifier exists in the organisation (UC-18 E1.1).
            field_of_a_sequence: A field of a sequence with this identifier exists in Annotation's
                store (UC-18 E1.1).

        Returns:
            Each field of the result and the data it comes from:
            result: the place that follows from the field: a waiting queue entry (C56.waiting) means
                a review batch, C51.needsAnotherExpert means another expert or a specialist,
                otherwise Annotate sequence (UC-18 E1.1; D-343, D-941).
        """
        del expert  # The local API's enforcement point checks that she is an expert (D-190).
        field_of_a_sequence = self._field_on_the_animal(field_of_a_sequence)
        facts = ReviewReads(self._own.connection).field_facts(field_of_a_sequence)
        return answer_place(waiting=facts.waiting, needs_another_expert=facts.needs_another_expert)

    def get_answer_summary(self, coordinator: PersonId, assignment: AssignmentId) -> AnswerSummary:
        """Returns the answers given under the assignment, in figures.

        Use-case steps: UC-07 V1.1, UC-07 V2.1, UC-07 V5.1.

        Args:
            coordinator: A person with this identifier exists in the organisation (UC-07 V1.1).
            assignment: An assignment with this identifier exists in Annotation's store (UC-07
                V1.1).

        Returns:
            Each field of the result and the data it comes from:
            answer_count: the answers given through the assignment, counted (A85).
            fields: per field, how often her answer matches the others' leading answer, how often
                the others match each other, and whether to discard, by a test at 5% (UC-07 V1.1;
                D-967).
        """
        del coordinator  # The enforcement point checks who acts (D-190).
        reads = DistributionReads(self._own.connection)
        row = reads.assignment(assignment)
        mine = reads.standing_answers(row.holder, assignment)
        return AnswerSummary(
            answer_count=len(mine),
            fields=self._agreements(reads, row, [field for _, field in mine]),
        )

    def get_answered_field(
        self, member: PersonId, field_of_a_sequence: FieldOfASequenceId
    ) -> AnsweredFieldView:
        """Returns a field after the person answered it.

        The result holds the outcome, the proposals, the earlier answers and the conversation.

        Use-case steps: UC-16 main.4.

        Preconditions:
            P3: She has saved her own answer on the field, because the earlier answers, the
                proposals and the conversation stay hidden until she answers (UC-16 main.2, UC-16
                main.4).

        Args:
            member: A person with this identifier exists in the organisation (UC-16 pre).
            field_of_a_sequence: A field of a sequence with this identifier exists in Annotation's
                store (UC-16 main.3, UC-16 main.4).

        Returns:
            Each field of the result and the data it comes from:
            outcome: the field outcome that get_field_outcome returns, built the same way
                (C51.state, C51.lead, A104).
            proposals: the proposals of the field, each with its model and probability (C113, A80).
            earlier_answers: the other people's answers on the field with their comments (C112,
                A80).
            conversation: the messages of the field that she may read (C55, A95).
            sequences_left: the sequences left under review after this one (A93, A94).
        """
        field_of_a_sequence = self._field_on_the_animal(field_of_a_sequence)
        reads = ReviewReads(self._own.connection)
        outcome = self._outcome(member, field_of_a_sequence)
        people = self._need(self._people, "the people view")
        facts = reads.field_facts(field_of_a_sequence)
        reading = FieldStates(self._own.connection).reading(field_of_a_sequence)
        earlier = tuple(
            self._answer_view(reads, row, people.display_name_of(row.author), reading)
            for row in reads.answers_on(field_of_a_sequence)
            if row.author != member
        )
        proposals = self._proposal_views(reads.proposals_on(field_of_a_sequence), member)
        conversation = tuple(
            self._message_view(people, member, message)
            for message in reads.messages_on(field_of_a_sequence, member)
        )
        left = reviewing.next_in_order(
            reviewing.left_for_her(
                reads.held_rows(member),
                holds_here=None,
                is_only_expert=reviewing.is_only_expert_among(member, self._find_active_experts()),
            ),
            set_aside=(),
            left_open={},
        )
        return AnsweredFieldView(
            outcome=outcome,
            proposals=proposals,
            earlier_answers=earlier,
            conversation=conversation,
            sequences_left=tuple(
                dict.fromkeys(row.sequence for row in left if row.sequence != facts.sequence)
            ),
        )

    def get_answers_to_move(
        self,
        coordinator: PersonId,  # noqa: ARG002  # pylint: disable=unused-argument  # The catalog fixes the parameters (S1 of D-1061).
        field: ObservationFieldId,
        readers: FieldReaders | None,
    ) -> AnswersToMove:
        """Returns the answers that a change of readers would move.

        The answers move to another folder, and lifting the field's mark moves them as well.
        Use-case steps: UC-43 V7.1.

        Preconditions:
            P3: The field is restricted (UC-43 V7.1).

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-43
                pre).
            field: An observation field with this identifier exists (UC-43 main-update.1, UC-43
                main-delete.1).
            readers: The contract states no precondition on this argument.

        Returns:
            Each field of the result and the data it comes from:
            answers: the answers to the field that the new readers place in another folder (D-955).
            to: the readers given, or every member when she lifts the mark.
        """
        a_field = self._find_observation_field(field)
        new_readers = FieldReaders.EVERY_MEMBER if readers is None else readers
        return AnswersToMove(answers=a_field.count_answers_to_move(new_readers), to=new_readers)

    def get_assignment(self, holder: PersonId, assignment: AssignmentId) -> AssignmentSummary:
        """Returns the assignment with its batch, state and sequences left.

        Use-case steps: UC-02 V12.3, UC-16 V6.3, UC-16 V14.1.

        Args:
            holder: A person with this identifier exists in the organisation (UC-02 pre).
            assignment: An assignment with this identifier exists in Annotation's store (UC-02
                V12.3).

        Returns:
            Each field of the result and the data it comes from:
            assignment: a.id.
            batch: a.batch.id (A7).
            code: a.batch.code (C7.code).
            kind: a.kind (C8.kind, derived).
            state: a.state (C8.state, derived).
            sequences_left: a.batch.countSequencesLeft(holder), computed: the sequences the
                assignment covers that are not complete and that she has not answered.
            media_size: MediaView.totalSize(a.batch), in bytes (BC5 view).
            holder: a.holder.id (A8).
            sequence_count: a.batch.countSequences(), computed: the sequences the assignment covers.

        Raises:
            shared_kernel.errors.UnknownIdentifierError: When Annotation's store holds no batch
                assignment with this identifier, against P2, so the local API answers 404.
        """
        del holder  # The summary names the assignment's own holder (A8).
        return self._summarise_assignment(assignment, self._find_active_experts())

    def get_assignment_closing(self, holder: PersonId, assignment: AssignmentId) -> ClosingView:
        """Returns how the assignment closed: hand-back, reassignment or cancellation.

        Use-case steps: UC-05 E1.1, UC-05 E2.1.

        Preconditions:
            P3: She holds the assignment (UC-05 E1.1).

        Args:
            holder: A person with this identifier exists in the organisation (UC-05 pre).
            assignment: An assignment with this identifier exists in Annotation's store (UC-05
                E2.1).

        Returns:
            Each field of the result and the data it comes from:
            assignment: a.id.
            state: a.state (C8.state, derived).
            closed_at: AssignmentClosing.closedAt (C84.closedAt) of its closing, or C8.completedAt
                for a Complete assignment (UC-05 E1.1).
            reason: the reason of the closing: HandBack.reason, Reassignment.reason or
                Cancellation.reason (C85, C86, C87); empty for a Complete assignment.
        """
        a_assignment = self._find_assignment(assignment)
        _refuse_another_holder(a_assignment, holder)
        closing = assignment_reports.AssignmentReads(self._own.connection).closing_of(assignment)
        # A Complete assignment has no closing row, so its own moment of completion answers; an
        # assignment that still works has neither, and asking how it closed is a mistake of the
        # screen, which asks after the refusal of E1 or E2 (UC-05 E1.1, E2.1).
        closed_at = closing.closed_at if closing is not None else a_assignment.completed_at
        if closed_at is None:
            message = f"assignment {assignment} is {a_assignment.state.value} and has not closed"
            raise InvalidInputError(_ASSIGNMENT_INPUT, message)
        return ClosingView(
            assignment=assignment,
            state=a_assignment.state,
            closed_at=closed_at,
            reason=None if closing is None else closing.reason,
        )

    def get_assignment_notice(
        self, annotator: PersonId, assignment: AssignmentId
    ) -> AssignmentNotice:
        """Returns the notice that tells why the assignment can no longer be worked as before.

        Use-case steps: UC-02 V19.1, UC-02 E4.1, UC-02 E9.1, UC-02 E10.1, UC-02 E13.1, UC-02 E15.1.

        Args:
            annotator: A person with this identifier exists in the organisation (UC-02 pre).
            assignment: An assignment with this identifier exists in Annotation's store (UC-02
                E4.1).

        Returns:
            Each field of the result and the data it comes from:
            assignment: a.id.
            kind: a.noticeKind(): replaced, cancelled, sequences freed, handed back, field
                restricted or complete, from the closing (A201) and the batch (UC-02 E4, E9, E10,
                E13, E15, V19).
            reason: the reason of the closing: Reassignment.reason, Cancellation.reason or
                Freeing.reason (A201, A233).
            sequences_left: a.batch.countSequencesLeft(annotator), computed.
            answers_counted: false when a coordinator discarded her answers (C89, A200), true when
                those that reached the cloud store count (UC-02 E4.1, E9.1).

        Raises:
            shared_kernel.errors.InvalidInputError: The assignment is open and nothing changed
                it, so it has no notice; the screen asks only after a change (UC-02 E4.1).
        """
        a_assignment = self._find_assignment(assignment)
        connection = self._own.connection
        left = len(self._left_for(a_assignment, annotator))
        change = last_change(connection, a_assignment, self._roles_of(annotator))
        kind = notice_kind(
            a_assignment.state,
            batch_cancelled=a_assignment.batch_cancelled,
            changed=None if change is None else change.kind,
            left=left,
        )
        if kind is None:
            problem = "the assignment is open and nothing changed it"
            raise InvalidInputError(_NOTICE_INPUT, problem)
        discarded = connection.execute(
            "SELECT 1 FROM answer WHERE assignment = ? AND not_counted_reason = ?",
            (str(assignment), NotCountedReason.DISCARDED_BY_A_COORDINATOR.value),
        ).fetchone()
        return AssignmentNotice(
            assignment=assignment,
            kind=kind,
            reason=(
                change.reason
                if change is not None and change.kind is kind
                else self._closing_reason(a_assignment)
            ),
            sequences_left=left,
            answers_counted=discarded is None,
        )

    def get_batch_change_result(self, coordinator: PersonId, batch: BatchId) -> BatchChangeResult:
        """Returns what became of the batch and of its sequences after a change.

        Use-case steps: UC-06 V2.2, UC-06 V6.2, UC-06 V8.2, UC-06 V9.4, UC-06 V10.2.

        Args:
            coordinator: A person with this identifier exists in the organisation (UC-06 V6.2).
            batch: A batch with this identifier exists in Annotation's store (UC-06 V6.2).

        Returns:
            Each field of the result and the data it comes from:
            batches: the batches the act created or left, as batch summaries (UC-06 main.4, V9.4).
            assignments_closed: the assignments the act closed as Cancelled, as assignment summaries
                (A201, C87; UC-06 V6.2).
            sequences_freed: the memberships that the act ended, counted (A233).
            answers_discarded: the answers that the act's discard names, counted (A200).
            fields_reopened: the fields that stopped being Final through the act, counted
                (C51.state).
            counted: whether her record is the earliest act on the batches, from the verdict of the
                record (D-370; relation BC2-BC1).
            earlier_act: the act that came first, when hers did not count (UC-06 V2.2, V6.2, V8.2,
                V9.4).
        """
        self._refuse_unknown_batch(batch)
        reads = BatchChangeReads(self._own.connection)
        acts = reads.acts_on(batch)
        # Her act is her latest act on the batch; an act kept without its author is hers too, since
        # one coordinator's screen asks only after her own act (UC-06 V2.2).
        hers = [each for each in acts if each.author in {None, coordinator}]
        mine = hers[-1] if hers else None
        counted = reads.shows_a_change(batch) if mine is None else mine.counts
        # An act that lost changed nothing of hers, so it reports nothing done and names the act
        # that came first (UC-06 V6.2); a change with no judged act reports what its rows show.
        effects = batch_changes.Effects((), 0, 0, 0) if not counted else reads.effects_on(batch)
        made = reads.created_from(batch) if counted and reads.deleted(batch) else []
        return BatchChangeResult(
            batches=tuple(self._summarise_batch(each) for each in made or [batch]),
            # The act freed every doubt of the batches it closed, so none is left for any expert.
            assignments_closed=tuple(
                self._summarise_assignment(each, frozenset()) for each in effects.assignments_closed
            ),
            sequences_freed=effects.sequences_freed,
            answers_discarded=effects.answers_discarded,
            fields_reopened=effects.fields_reopened,
            counted=counted,
            earlier_act=(
                next((each.kind.value for each in acts if each.counts), None)
                if mine is not None and not mine.counts
                else None
            ),
        )

    def get_batch_progress(self, coordinator: PersonId, batch: BatchId) -> BatchProgress:
        """Returns how far each field of the batch has got and who holds it.

        Use-case steps: UC-52 V6.1.

        Args:
            coordinator: A person with this identifier exists in the organisation (UC-52 V6.1).
            batch: A batch with this identifier exists in Annotation's store (UC-52 V6.1).

        Returns:
            Each field of the result and the data it comes from:
            batch: a_batch.id.
            field_progress: for each observation field the batch asks, how many sequences have it
                answered (A7, A80).
            share_complete: the share of the batch answered (derived; UC-52 V6.2).
            holders: the people who hold an open assignment of the batch (A7, A8).
        """
        del coordinator  # The enforcement point checks who acts (D-190).
        self._refuse_unknown_batch(batch)
        is_annotation = (
            self._own.connection.execute(
                "SELECT 1 FROM annotation_batch WHERE id = ?", (str(batch),)
            ).fetchone()
            is not None
        )
        _, members, _ = (
            self._annotation_figures(batch) if is_annotation else self._review_figures((batch,))
        )
        return BatchProgress(
            batch=batch,
            field_progress=ConsultRows(self._own.connection).field_progress(batch),
            share_complete=members.share_complete,
            holders=self._holders_of(batch),
        )

    def get_batch_size_range(self, coordinator: PersonId, scope: PartitionScope) -> BatchSizeRange:
        """Returns the smallest and largest batch sizes that fit the scope.

        Use-case steps: UC-06 E4.1.

        Args:
            coordinator: A person with this identifier exists in the organisation (UC-06 E4.1).
            scope: Every survey, station, deployment, prioritised set and batch that the scope names
                exists (UC-06 E4.1).

        Returns:
            Each field of the result and the data it comes from:
            min: the fixed number 1, the lowest size she may type.
            max: the number of sequences, or of doubtful fields, in the scope, computed.
        """
        del (
            coordinator
        )  # P1: PACHA identifies her before the call, and no read depends on who asks.
        if scope.kind is BatchKind.REVIEW:
            return BatchSizeRange(min=1, max=len(self._waiting_doubts_in(scope)))
        return BatchSizeRange(min=1, max=len(self._reads.sequences_of(scope)))

    def get_batch_to_distribute(self, coordinator: PersonId, batch: BatchId) -> BatchToDistribute:
        """Returns one batch with the people it still needs.

        Use-case steps: UC-07 V9.2.

        Args:
            coordinator: A person with this identifier exists in the organisation (UC-07 V9.2).
            batch: A batch with this identifier exists in Annotation's store (UC-07 V9.2).

        Returns:
            Each field of the result and the data it comes from:
            batch: b.id.
            kind: the kind of b (G1).
            surveys: b.survey.id (A109, derived).
            deployments: the deployments of the batch's sequences, read through the Field register's
                view (D-1038).
            cameras: the cameras of those deployments, read through the Field register's view
                (D-1038).
            period_start: the first day of the batch's sequences, read through the Media view
                (D-1038).
            period_end: the last day of the batch's sequences, read through the Media view (D-1038).
            sequence_count: the number of sequences of the batch, computed.
            asked_fields: the fields the batch asks (A92).
            carries_proposals: computed when the batch is shown; no rule reads it.
            priority: AnnotationBatch.priority (C52.priority, derived).
            night_share: computed when the batch is shown; no rule reads it.
            difficulty: C7.difficultyOverride when set, else C7.computedDifficulty.
            difficulty_reasons: the reasons behind the estimated difficulty (UC-07 main.1).
            field_progress: per asked field, the sequences Final and the sequences asked (A92,
                C51.state).
            share_complete: the batch's complete sequences divided by all its sequences.
            answers_needed: the sum of C51.answersStillNeeded over the fields of the batch.
            expected_minutes: the answers still needed times the median time per answer.
            holders: the holders of the batch's unfinished assignments (A7, A8).
            short_fields: the fields of sequences that have fewer people than the rule needs
                (C51.answersStillNeeded > 0).
            was_handed_back: true when an assignment of the batch closed as a hand-back (A201, C85).
            silent_assignments: the unfinished assignments with no answer for the days of the notice
                (UC-07 V6.1).
            open_fields: the fields that stay open after every holder answered all she can (UC-07
                V8.1).
            held_off: the person and note of the hand-back that held the batch off the offer
                (C52.heldOffOffer, C85.note; UC-07 V9.1).
        """
        self._refuse_unknown_batch(batch)
        return self._to_distribute(
            self._find_batch(batch), self._silent_assignments(coordinator, [batch])
        )

    def get_calibration_preview(
        self, coordinator: PersonId, first_computed_at: dt.datetime | None
    ) -> CalibrationPreview:
        """Returns the calibration that PACHA computed.

        The result holds the reliabilities, the drawing weights and the fields that change.

        PACHA computes the calibration from the fields that experts confirmed; the result adds the
        model precisions and the audit. Use-case steps: UC-47 main.1, UC-47 E2.1, UC-47 E3.1, UC-47
        E5.1, UC-47 E6.1, UC-47 E7.1.

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-47
                pre).
            first_computed_at: The contract states no precondition on this argument.

        Returns:
            Each field of the result and the data it comes from:
            calibration: the identifier made when PACHA computes the preview (UC-47 notes).
            replaces: the calibration now counted (A116).
            rule_version: rule_in_force.number (C12.number).
            group_reliabilities: the learned reliabilities per person and species group (C108, A119
                to A121), each beside its value in use.
            field_reliabilities: the learned reliabilities per person and field (C109, A122).
            drawing_weights: each person's box and span weights (A239, C62).
            model_precisions: each model's precision per category (C63, A126 to A128).
            flagged_annotators: the annotators flagged for agreeing with the experts too often
                (A118).
            become_final: the fields that would become Final under the new values, each with its
                sureness and what the rule asks.
            stop_being_final: the fields that would stop being Final.
            audit: the fields on which an audit model is surer of another value than the audit line
                (C64, I-71).
            since_first_computed: how many expert-confirmed fields and other answers arrived or
                changed after first_computed_at.

        Raises:
            NothingToLearn: No expert has confirmed an answer yet (UC-47 E1).
        """
        organisation = self._need(self._people, "the people view").organisation_of(coordinator)
        rule = self._find_rule_in_force(organisation)
        connection = self._own.connection
        learned = CheckedAnswers(connection).learn(organisation, rule.values)
        if learned.nothing_to_learn:
            raise NothingToLearn(_NOTHING_TO_LEARN)
        reads = CalibrationReads(connection)
        counted = reads.counted(organisation)
        now = self._clock.now()
        # The identifier holds the instant of the computation, from which accept_calibration
        # tells whether an answer arrived while she reviewed (UC-47 E5).
        computed = CalibrationId(new_record_id(now))
        groups, fields = reliability_rows(
            learned,
            self._values_in_use(reads, organisation),
            self._starting_values(rule, learned),
        )
        effects = CalibrationEffects(connection)
        changes = effects.of_proposed(
            organisation, proposed_calibration(computed, learned.values(), now), rule.values
        )
        return CalibrationPreview(
            calibration=computed,
            replaces=None if counted is None else counted[0],
            rule_version=rule.get_number(),
            group_reliabilities=groups,
            field_reliabilities=fields,
            # No task learns the drawing weights from the boxes in force yet, and no handler
            # stores a proposal that would teach a model's precision (docs/design/annotation.md,
            # UC-47).
            drawing_weights=(),
            model_precisions=(),
            flagged_annotators=learned.flagged,
            become_final=changes.becoming_final,
            stop_being_final=changes.leaving_final,
            audit=effects.audited(organisation, rule.values.audit_line),
            since_first_computed=None
            if first_computed_at is None
            else ArrivalsSince(connection).summary(organisation, first_computed_at),
        )

    def get_calibration_result(self, coordinator: PersonId) -> CalibrationResult:
        """Returns the calibration that the coordinator accepted and what it changed.

        The calibration is the one that the consensus rule counts now, and the result adds who
        signed it and the audit's disagreements. Use-case steps: UC-47 main.4.

        Preconditions:
            P2: A calibration is counted (UC-47 main.4).

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-47
                pre).

        Returns:
            Each field of the result and the data it comes from:
            calibration: counted.id.
            replaces: counted.replaced (A116).
            rule_version: the number of the rule version it was computed under (A115, C12.number).
            signed_by: the display name of counted.acceptedBy (A117).
            became_final: the fields that became Final when the calibration began to apply.
            stopped_being_final: the fields that stopped being Final when it began to apply.
            disagreements: the disagreements of the audit saved with it (A237, A129, C64).

        Raises:
            shared_kernel.errors.UnknownIdentifierError: When no calibration counts yet, against
                P2, so the local API answers 404.
        """
        people = self._need(self._people, "the people view")
        organisation = people.organisation_of(coordinator)
        counted = self._find_counted_calibration(organisation)
        connection = self._own.connection
        rule = RuleReads(connection).numbered(organisation, counted.rule_version)
        assert rule is not None  # noqa: S101  # nosec B101  # Its row names a version kept here.
        changes = CalibrationEffects(connection).of_saved(organisation, counted, rule.values)
        return CalibrationResult(
            calibration=counted.identifier,
            replaces=counted.replaced,
            rule_version=counted.rule_version,
            signed_by=people.display_name_of(counted.accepted_by),
            became_final=changes.becoming_final,
            stopped_being_final=changes.leaving_final,
            disagreements=saved_findings(connection, counted.audit),
        )

    def get_calibration_schedule(self, coordinator: PersonId) -> CalibrationSchedule:
        """Returns how often PACHA computes a new calibration.

        Use-case steps: UC-47 V4.2.

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-47
                pre).

        Returns:
            Each field of the result and the data it comes from:
            frequency: the frequency of the schedule (C20.calibrationSchedule), or never when none
                is set (D-712).
            day: the day of the schedule.
            hour: the hour of the schedule.
        """
        organisation = self._need(self._people, "the people view").organisation_of(coordinator)
        schedule = self._find_settings(organisation).calibration_schedule
        if schedule is None:
            return CalibrationSchedule(frequency=ScheduleFrequency.NEVER, day=None, hour=None)
        return CalibrationSchedule(
            frequency=_SCHEDULE_FREQUENCIES[schedule.frequency],
            day=schedule.day,
            hour=dt.time(schedule.hour),
        )

    def get_check_precision(self, coordinator: PersonId, sequences: int) -> CheckPrecision:
        """Returns the precision that an experts' check of the given number of sequences reaches.

        The precision is a margin of error. Use-case steps: UC-47 V6.1.

        Preconditions:
            P2: The number of sequences is at least 1 (UC-47 V6.1).

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-47
                pre).
            sequences: The contract states no precondition on this argument.

        Returns:
            Each field of the result and the data it comes from:
            sequences: the number she gave.
            margin: the margin of error of a share measured on that many sequences.

        Raises:
            shared_kernel.errors.InvalidInputError: When the number of sequences is under 1,
                against P2.
        """
        # The margin depends on the number alone, and the local API checks her role.
        del coordinator
        if sequences < 1:
            problem = "an experts' check needs at least 1 sequence"
            raise InvalidInputError(_SEQUENCES_INPUT, problem)
        return CheckPrecision(sequences=sequences, margin=margin_of_error(sequences))

    def get_code_proposal(self, expert: PersonId, species: SpeciesId, code: str) -> CodeProposal:
        """Returns who holds the typed code.

        The result adds the next code of the species that no individual ever held.

        Use-case steps: UC-49 E1.1.

        Preconditions:
            P3: The code is taken by an individual of the species, a merged one or a deleted one
                (UC-49 E1).

        Args:
            expert: A person with this identifier exists and holds the expert role (UC-49 pre).
            species: A species with this identifier exists on the list of species identified
                individually (UC-49 main-create.1, D-284).
            code: The contract states no precondition on this argument.

        Returns:
            Each field of the result and the data it comes from:
            taken: the code she gave.
            held_by: the state (C46.state) of the individual that holds the code.
            proposed: the next code after the greatest code that any individual of the organisation
                held, deleted and merged ones included (I-16).
        """
        del expert  # The local API's enforcement point checks her role (D-190).
        self._need_listed_species(species)
        holder = self._find_individual_by_code(species, code)
        if holder is None:
            message = f"no individual holds the code {code!r}"
            raise UnknownIdentifierError(message)
        held = CatalogueReads(self._own.connection).codes_held()
        return CodeProposal(
            taken=code, held_by=holder.state, proposed=catalogue_rules.next_code(code, held)
        )

    def get_comment_preview(
        self, annotator: PersonId, sequence: SequenceId, comment: str
    ) -> CommentPreview:
        """Returns how a comment reads and who may see it before the annotator sends it.

        Use-case steps: UC-02 V20.1.

        Args:
            annotator: A person with this identifier exists in the organisation (UC-02 V20.1).
            sequence: A sequence with this identifier exists, read through the Media view (UC-02
                V20.1).
            comment: The contract states no precondition on this argument.

        Returns:
            Each field of the result and the data it comes from:
            text: comment, as she wrote it (C112.comment).
            readers: the roles that read answers of the fields she answers, from
                ObservationField.readers (C41.readers).
        """
        # The sequence's fields live in Annotation's own file, so the query reads them there and
        # needs nothing of the Media view that the diagram names (D-1057).
        roles = frozenset(
            self._need(self._people, "the people view").get_person(annotator).roles_in_force
        )
        readers = [
            FieldReaders(str(row[0]))
            for row in self._own.connection.execute(
                "SELECT DISTINCT COALESCE(o.readers, ?) FROM field_of_a_sequence s"
                " LEFT JOIN observation_field o ON o.id = s.field WHERE s.sequence = ?",
                (FieldReaders.EVERY_MEMBER.value, str(sequence)),
            )
        ]
        return CommentPreview(text=comment, readers=comment_readers(readers, roles))

    def get_consensus_rule(self, coordinator: PersonId) -> ConsensusRuleVersion:
        """Returns the consensus rule version in force.

        The result gives its parameters, who signed it and when, and what it changed from the
        version it replaced.

        Use-case steps: UC-37 main.1, UC-37 main.4, UC-37 E2.1, UC-37 E3.1.

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-37
                pre).

        Returns:
            Each field of the result and the data it comes from:
            version: rule_in_force.number (C12.number).
            parameters: the parameters of rule_in_force, with the settings of its fields, groups and
                species (C12, A114, A207, A208, A238). Each group comes with its name and its
                species (C44, A67).
            signed_by: the display name of rule_in_force.signedBy (A206).
            signed_at: rule_in_force.signedAt (C12.signedAt).
            replaced: each parameter that differs from the version it replaces (A205), with its
                value before and after.
        """
        the_organisation = self._need(self._people, "the people view").organisation_of(coordinator)
        a_rule = self._find_rule_in_force(the_organisation)
        reads = RuleReads(self._own.connection)
        return a_rule.describe(
            self._need(self._people, "the people view").display_name_of(a_rule.signed_by),
            reads.replaced(a_rule),
            reads.sensitive_species(the_organisation),
        )

    def get_conversation(self, member: PersonId, sequence: SequenceId) -> ConversationView:
        """Returns the messages on the sequence that the person may read.

        The result adds how many messages are hidden from her.

        Use-case steps: UC-45 main.1, UC-45 V3.2, UC-45 V8.5.

        Args:
            member: A person with this identifier exists in the organisation (UC-45 pre).
            sequence: A sequence with this identifier exists, read through the Media view (UC-45
                main.1, UC-45 V3.2, UC-45 V8.5).

        Returns:
            Each field of the result and the data it comes from:
            sequence: the station code, date and time of the sequence, and the locality's name for a
                coordinator only, through the Media and Field register views (D-874).
            messages: the messages she may read, oldest first, each as get_message shows it (C55,
                A95).
            hidden_message_counts: for each field she may not read yet, how many messages it holds
                (UC-45 V8.1).

        Raises:
            ConversationNotReadable: She may read no message of the sequence and is no
                coordinator (UC-45 E1). A coordinator learns how many each hidden field holds
                (UC-45 V8.1).
        """
        read = self._read_conversation(member, sequence)
        # A coordinator is never refused, since UC-45 V8.1 asks PACHA to say how many messages each
        # hidden field holds, so that she can choose to show them.
        if not (read.readability.reads_some_field or read.reader.is_coordinator):
            message = (
                f"{member} may not read this conversation: it belongs to experts, specialists and"
                " coordinators, and an expert or a specialist reads the messages about a field only"
                " after answering it"
            )
            raise ConversationNotReadable(message)
        counted = [entry for entry in read.messages if entry.counted]
        shown = [entry for entry in counted if read.readability.shows(entry.field)]
        held = Counter(entry.field for entry in counted)
        # An annotator who only annotates never learns what was said about other fields (D-275).
        hidden = read.readability.hidden_fields if read.reader.is_member_of_the_conversation else []
        return ConversationView(
            sequence=self._heading_of(sequence, with_locality=read.reader.is_coordinator),
            messages=tuple(self._conversation_message(member, entry) for entry in shown),
            hidden_message_counts=tuple(
                HiddenMessageCount(field=str(field), messages=held[field]) for field in hidden
            ),
        )

    def get_counted_calibration(self, coordinator: PersonId) -> CalibrationEntry:
        """Returns the calibration that the consensus rule counts now, with who saved it and when.

        Use-case steps: UC-47 E2.1, UC-47 E6.1.

        Preconditions:
            P2: A calibration is counted (UC-47 E2, UC-47 E6).

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-47
                pre).

        Returns:
            Each field of the result and the data it comes from:
            calibration: counted.id.
            saved_by: the display name of counted.acceptedBy (A117).
            saved_at: counted.arrivedAt (C59.arrivedAt).
            counted: true, since it is the one the rule counts.

        Raises:
            shared_kernel.errors.UnknownIdentifierError: When no calibration counts yet, against
                P2, so the local API answers 404.
        """
        people = self._need(self._people, "the people view")
        counted = self._find_counted_calibration(people.organisation_of(coordinator))
        return CalibrationEntry(
            calibration=counted.identifier,
            saved_by=people.display_name_of(counted.accepted_by),
            saved_at=counted.arrival.stamp,
            counted=True,
        )

    def get_current_answer(
        self, annotator: PersonId, sequence: SequenceId
    ) -> SequenceAnswer | None:
        """Returns the Current answers the annotator gave on the sequence, if any.

        Use-case steps: UC-02 main.4, UC-02 V4.2, UC-02 V6.2, UC-02 V10.1, UC-02 V10.4.

        Preconditions:
            P3: When she answered one field from two computers, the later answer is already Current
                (UC-02 E12, UC-02 E12.1).

        Args:
            annotator: A person with this identifier exists in the organisation (UC-02 pre).
            sequence: A sequence with this identifier exists, read through the Media view (UC-02
                main.4).

        Returns:
            Each field of the result and the data it comes from:
            sequence: the sequence id.
            track_answers: her Current answers grouped by track, each with its field, kind, value,
                doubt and behaviour spans (C112, A80, A86, A88, A102).
            blank: true when she answered the sequence blank, with no track (UC-02 main.3).
            marked_camera_setup: what her newest answer that says something of it says (UC-02
                V8.2, D-421); an answer written before the mark existed says nothing (D-1093).
            raised_counts: the counts she raised above the tracks of their species, from her
                number-field answers (C10.numberValue).
            comment: C112.comment of her answers.
            time_on_screen: C112.timeTaken of her answers.
            second_look_confirmed: false: no object keeps the confirmation of a warning.
        """
        rows = self._own.connection.execute(
            "SELECT a.id, s.track,"  # noqa: S608  # nosec B608  # Joins a constant only.
            " s.field, a.answer_kind, a.comment, a.time_taken,"
            f" a.accepted_proposal, o.number_value, f.camtrap_column, {IS_BLANK},"
            " o.classification_timestamp, a.marked_camera_setup FROM answer a"
            " JOIN observation o ON o.id = a.id"
            " JOIN field_of_a_sequence s ON s.id = o.field_of_a_sequence"
            " LEFT JOIN observation_field f ON f.id = s.field"
            " WHERE a.classified_by = ? AND s.sequence = ? AND a.state = ?"
            f" AND (s.track IS NOT NULL OR {IS_BLANK})"
            " ORDER BY s.track, s.field",
            (str(annotator), str(sequence), AnswerState.CURRENT.value),
        ).fetchall()
        if not rows:
            return None
        # A blank and answers on animals contradict each other, so what she saved last holds, and
        # her blank ended what she said of any animal before it. The judge ends the older answers
        # only once their records arrive (D-241, D-1091).
        blank = bool(max(rows, key=lambda row: str(row[10]))[9])
        newest_blank = max((str(row[10]) for row in rows if row[9]), default="")
        setup = max(((str(row[10]), row[11]) for row in rows if row[11] is not None), default=None)
        rows = [row for row in rows if bool(row[9]) == blank and str(row[10]) >= newest_blank]
        by_track: dict[TrackId, list[FieldAnswer]] = {}
        species_of: dict[TrackId, str] = {}
        counts_of: dict[TrackId, float] = {}
        for row in () if blank else rows:
            track = TrackId(UUID(str(row[1])))
            given = self._field_answers_of(row[:8])
            by_track.setdefault(track, []).extend(given)
            # The species and the count come from the fields that fill those Camtrap DP columns,
            # so a count she raised above the tracks of her species reads back (UC-02 E5).
            if row[8] == SPECIES_COLUMN and given[0].value is not None:
                species_of[track] = given[0].value
            if row[8] == COUNT_COLUMN and row[7] is not None:
                counts_of[track] = float(str(row[7]))
        comments = [str(row[4]) for row in rows if row[4] is not None]
        return SequenceAnswer(
            sequence=sequence,
            track_answers=tuple(
                TrackAnswer(track=track, field_answers=tuple(given), behaviour_spans=())
                for track, given in by_track.items()
            ),
            blank=blank,
            marked_camera_setup=setup is not None and bool(setup[1]),
            raised_counts=raised_counts(species_of, counts_of),
            comment=comments[0] if comments else None,
            time_on_screen=max(
                (dt.timedelta(microseconds=int(row[5])) for row in rows if row[5] is not None),
                default=dt.timedelta(0),
            ),
            second_look_confirmed=False,
        )

    def get_escalation_outcome(
        self, member: PersonId, fields_of_a_sequence: set[FieldOfASequenceId]
    ) -> EscalationOutcome:
        """Returns who holds the escalation of the fields and what each field waits for.

        Use-case steps: UC-16 V13.2, UC-19 main.2, UC-19 V1.2, UC-19 V2.2, UC-19 V4.2.

        Args:
            member: A person with this identifier exists in the organisation (UC-19 main.2, UC-16
                V13.2).
            fields_of_a_sequence: Every field named exists in Annotation's store (UC-19 main.2,
                UC-19 V1.2, UC-19 V2.2, UC-19 V4.2, UC-16 V13.2, UC-19 E8).

        Returns:
            Each field of the result and the data it comes from:
            assignment: the escalation that holds the fields (C83, A25); empty when she named nobody
                (UC-19 V1, V4).
            holder: the holder's display name through the people view (A8); empty when she named
                nobody.
            escalated: each field that left her work, with what it waits for: the holder, the review
                queue or the coordinators' list (C51.needsAnotherExpert, A104).
            refused: each field that stayed with her, with the reason the person named cannot
                receive it (UC-19 V2.2, E6).
            escalated_count: the fields of the escalation she issued, counted; with no named holder,
                the fields that left her work.
        """
        reads = ReviewReads(self._own.connection)
        people = self._need(self._people, "the people view")
        # The screen finds the name of each field by the identifier that it sent, so the outcome
        # keeps that identifier, once for each animal.
        sent = {
            self._field_on_the_animal(each): each for each in sorted(fields_of_a_sequence, key=str)
        }
        the_fields = {sent[each]: self._find_field(each) for each in sent}
        latest = reads.latest_escalation(member, sent)
        holder = None if latest is None else latest[1]
        reading = None if holder is None else people.get_person(holder)
        escalated: list[EscalatedField] = []
        refused: list[RefusedField] = []
        for each, a_field in the_fields.items():
            if not a_field.held_by(member):
                escalated.append(
                    EscalatedField(
                        field=each,
                        waits_for=reviewing.waits_for(
                            held_by_holder=holder is not None and a_field.held_by(holder),
                            needs_another_expert=a_field.needs_another_expert,
                        ),
                    )
                )
            elif holder is not None and reading is not None:
                reason = a_field.refusal_for(holder, reading)
                if reason is not None:
                    refused.append(RefusedField(field=each, reason=reason))
        return EscalationOutcome(
            assignment=None if latest is None else latest[0],
            holder=None if holder is None else people.display_name_of(holder),
            escalated=tuple(escalated),
            refused=tuple(refused),
            escalated_count=len(escalated),
        )

    def get_experts_check_setting(self, coordinator: PersonId) -> ExpertsCheckSetting:
        """Returns when and how many sequences the experts check.

        The setting is the one in force. Use-case steps: UC-47 V6.2.

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-47
                pre).

        Returns:
            Each field of the result and the data it comes from:
            triggers: the triggers saved by set_experts_check (no element of the conceptual model).
            final_sequences_needed: the number of Final sequences saved by set_experts_check (no
                element of the conceptual model).
            experts: the people whom a coordinator chose with set_experts_check; every active
                expert, and no specialist, until a coordinator chooses (UC-47 V6, D-742).
            sequences: the_organisation.expertsCheckSize (C20.expertsCheckSize).
        """
        people = self._need(self._people, "the people view")
        settings = self._find_settings(people.organisation_of(coordinator))
        check = settings.experts_check
        experts = (
            frozenset(each.person for each in people.active_holders(frozenset({Role.EXPERT})))
            if check.experts is None
            else check.experts
        )
        return ExpertsCheckSetting(
            triggers=check.when,
            final_sequences_needed=check.final_needed,
            experts=experts,
            sequences=settings.experts_check_size,
        )

    def get_field_as_asked(
        self, member: PersonId, field: ObservationFieldId, changes: ObservationFieldChange
    ) -> FieldAsAsked:
        """Returns how the field would read to annotators after the changes.

        Nothing is saved. Use-case steps: UC-43 main-update.1.

        Preconditions:
            P4: The field is not hidden from her: it is unrestricted, or its mark admits her (UC-43
                main-update.1, UC-43 main-retrieve.2, D-360, D-955).
            P5: When a model in use still proposes what she retires or deletes, she saw the count of
                those proposals and confirmed (UC-43 E2).

        Args:
            member: A person with this identifier exists and holds the expert or coordinator role
                (UC-43 pre).
            field: An observation field with this identifier exists (UC-43 main-update.1, UC-43
                main-delete.1).
            changes: Every field that the changes make the field depend on exists, and every value
                they retire or rename belongs to the field (UC-43 main-update.1, D-805).

        Returns:
            Each field of the result and the data it comes from:
            name: the name of the field after the changes (C41.name).
            values: the current values after the changes, in the order annotators see them (A65,
                C42.shownFirst), each with its name and definition.

        Raises:
            NameAlreadyHeld: Another field, or another value of the field, holds a new name;
                retired ones count (UC-43 E1, I-72).
            DependencyCircle: The new dependencies make the field depend on itself (UC-43 E9,
                D-805).
            FieldHasCurrentDependents: The changes retire the field while other current fields
                depend on it (UC-43 E11).
            FieldChangedMeanwhile: Someone else changed the field after the version she read (UC-43
                E4).
            shared_kernel.errors.InvalidInputError: The field's mark does not admit her (D-955).
        """
        a_field = self._find_observation_field(field)
        self._refuse_hidden(member, a_field)
        reads = FieldReads(self._own.connection)
        change = FieldChange.of(a_field, changes)
        change.refuse_held_names(reads)
        change.refuse_circle(reads)
        change.refuse_current_dependents(reads)
        self._refuse_changed_meanwhile(member, a_field)
        # The versions are made to be shown and never signed, so nothing is written.
        versions = change.versions(self._clock.now())
        return a_field.as_asked(change.name, versions.values)

    def get_field_disagreements(
        self,
        coordinator: PersonId,
        scope: AgreementScope,
        field: ObservationFieldId,
        taxon_rank: TaxonRank | None,
    ) -> FieldDisagreements:
        """Returns the sequences of the scope where people disagree on the field.

        The result adds the field's pairs of values most often confused and its hidden value lines.

        Use-case steps: UC-09 V3.3.

        Preconditions:
            P4: She confirmed the warning that the answers shown are what others answered (UC-09
                V3.2, D-744).

        Args:
            coordinator: A person with this identifier exists and holds both the coordinator and the
                expert role (UC-09 V3, UC-09 V3.2).
            scope: Every survey, deployment, batch and person of the scope exists (UC-09 main.1,
                UC-09 V3.3).
            field: An observation field with this identifier exists (UC-09 V3.2).
            taxon_rank: The contract states no precondition on this argument.

        Returns:
            Each field of the result and the data it comes from:
            field: field.
            disagreeing_sequences: the sequences of the scope whose current counted answers on the
                field differ (C51, A80, C112); computed (operations catalog, UC-09 main.1).
            confused_pairs: the pairs of values that people confuse most often, with the sequences
                each pair explains; computed (operations catalog, UC-09 main.1).
            hidden_value_lines: the alpha line of each value that every answer or no answer gives
                (UC-09 V2); computed (operations catalog, UC-09 main.1).
        """
        # The screen asks for a coordinator who is also an expert, so she is known (P1, UC-09 V3).
        del coordinator
        self._find_observation_field(field)
        connection = self._own.connection
        reading = agreement_report.read_field(connection, field, self._reads.sequences_in(scope))
        taxa = species_taxa(connection, field)
        listed, pairs = agreement_report.disagreements(reading, taxon_rank, taxa)
        return FieldDisagreements(
            field=field,
            disagreeing_sequences=listed,
            confused_pairs=pairs,
            hidden_value_lines=agreement_report.hidden_value_lines(reading, taxon_rank, taxa),
        )

    def get_field_holding(
        self, member: PersonId, field_of_a_sequence: FieldOfASequenceId
    ) -> FieldHolding:
        """Returns who holds the field now, or why nobody does.

        Use-case steps: UC-19 E4.1.

        Preconditions:
            P3: She no longer holds the field (UC-19 E4.1).

        Args:
            member: A person with this identifier exists in the organisation (UC-19 E4.1).
            field_of_a_sequence: A field of a sequence with this identifier exists in Annotation's
                store (UC-19 E4.1).

        Returns:
            Each field of the result and the data it comes from:
            reason: why she lost it: Replaced, AssignmentCancelled, BatchCancelled, HandedBack,
                FieldBecameFinal, DoubtDiscarded or EscalatedFromAnotherComputer (UC-19 E4.1).
            holder: the display name of the person who holds the field now, through the people view;
                empty when nobody does (A8, A94).
        """
        field_of_a_sequence = self._field_on_the_animal(field_of_a_sequence)
        a_field = self._find_field(field_of_a_sequence)
        people = self._need(self._people, "the people view")
        end = EscalationReads(self._own.connection).holding_end(member, field_of_a_sequence)
        # A review batch's holder comes before the person an escalation went to, and each group
        # keeps the order of the identifiers, so every computer names the same person (UC-19 E4.1).
        holders = a_field.holders
        holding = (
            []
            if holders is None
            else [who for who, _ in holders.review_holds] + sorted(holders.escalated_to, key=str)
        )
        return FieldHolding(
            reason=holding_lost_reason(end),
            holder=people.display_name_of(holding[0]) if holding else None,
        )

    def get_field_outcome(
        self, member: PersonId, field_of_a_sequence: FieldOfASequenceId
    ) -> FieldOutcome:
        """Returns the state of a field after an answer.

        The result gives Open or Final, the standing under the rule and the answers still needed.

        Use-case steps: UC-16 V1.2, UC-16 V2.2, UC-16 V10.2, UC-16 E6.1, UC-18 main.2, UC-18 V3.2,
        UC-18 V5.1, UC-18 V6.1, UC-18 V8.2, UC-18 E2.1.

        Preconditions:
            P3: She has saved her own answer on the field, because the earlier answers, the
                proposals and the conversation stay hidden until she answers (UC-16 V1.2, UC-16
                V2.2, UC-16 V10.2, UC-16 E6.1, UC-18 main.2, UC-18 V3.2, UC-18 V5.1, UC-18 V6.1,
                UC-18 V8.2, UC-18 E2.1).

        Args:
            member: A person with this identifier exists in the organisation (UC-16 pre, UC-18 pre).
            field_of_a_sequence: A field of a sequence with this identifier exists in Annotation's
                store (UC-16 V1.2, UC-16 E6.1, UC-18 main.2).

        Returns:
            Each field of the result and the data it comes from:
            field: a_field.id.
            answer: her answer on the field (C112, A80, A11).
            state: a_field.state (C51.state, derived).
            standing: the standing under the consensus rule, a derived query of the field (C51.lead,
                C51.finalKind).
            answers_needed: the mixes of answers that would make the field Final
                (C51.answersStillNeeded).
            in_review_queue: a queue entry of the field is waiting (C56.waiting, A104).
            waits_for_another_expert: a_field.needsAnotherExpert (C51.needsAnotherExpert, derived).
            was_final_when_answered: the field met the consensus rule with only the answers that
                arrived before hers (C51.state replayed; D-235).

        Raises:
            shared_kernel.errors.InvalidInputError: The field is restricted, and its mark does not
                admit her (UC-18 V5.2, D-955).
        """
        return self._outcome(member, self._field_on_the_animal(field_of_a_sequence))

    def get_field_standing(self, member: PersonId, track: TrackId) -> FieldStanding:
        """Returns the state of the track's individual field.

        Use-case steps: UC-48 E3.1.

        Preconditions:
            P3: She has saved her own answer on the individual field (UC-48 E3.1).

        Args:
            member: A person with this identifier exists in the organisation (UC-48 E3.1).
            track: A track with this identifier exists in Annotation's store and has an individual
                field (UC-48 E3.1).

        Returns:
            Each field of the result and the data it comes from:
            state: a_field.state (C51.state, derived).
            options: the points each individual holds under the consensus rule (C51.lead rule).
            lead: a_field.lead (C51.lead, derived).
            lead_needed: the lead the rule asks for the field to become Final (consensus rule).
            still_needs: the answers the field still needs (C51.answersStillNeeded).

        Raises:
            shared_kernel.errors.UnknownIdentifierError: The track has no individual field or she
                saved no answer on it, which breaks P2 or P3. The same error reports an
                organisation that has no rule yet.
        """
        field, answers = self._her_individual_answers(member, track)
        return self._standing_of(field, answers)

    def get_hand_back_preview(self, holder: PersonId, assignment: AssignmentId) -> HandBackPreview:
        """Returns what the hand-back does to the assignment and to the sequences answered so far.

        Use-case steps: UC-05 main.1, UC-05 V2.1.

        Preconditions:
            P3: She holds the assignment (UC-05 pre).

        Effects outside PACHA's files:
            Reads the sequences and fields she has open or set aside in her window (UC-05 main.1).

        Args:
            holder: A person with this identifier exists in the organisation (UC-05 pre).
            assignment: An assignment with this identifier exists in Annotation's store (UC-05
                main.1).

        Returns:
            Each field of the result and the data it comes from:
            answered: the sequences of the assignment on which she has an answer, computed.
            open_sequence: the sequence she left open, whose work keep_partial_answer kept last;
                local interface state outside the conceptual model.
            set_aside: the sequences she set aside, after any that she left open earlier; local
                interface state.
            open_field: the field she left open in a review assignment, whose work
                keep_partial_work kept last; local interface state.
            set_aside_fields: the fields she set aside in a review assignment, after any that she
                left open earlier; local interface state.
            outbox_warning: true when an answer of hers has no arrival stamp, that is C10.arrivedAt
                is empty.
            reasons: the values of HandBackReason that the assignment may carry; her time ran out
                applies to a specialist only (UC-05 V2, V4).

        Raises:
            AssignmentAlreadyComplete: The assignment is already Complete (UC-05 E1).
            AssignmentNoLongerOpen: Her assignment is Reassigned, Handed back or Cancelled, or its
                batch is Cancelled (UC-05 E2).
        """
        a_assignment = self._find_assignment(assignment)
        _refuse_another_holder(a_assignment, holder)
        # The refusals come in the order of the contract: a Complete assignment first, since her
        # batch may be cancelled too (UC-05 E1, E2).
        if a_assignment.state is AssignmentState.COMPLETE:
            message = f"assignment {assignment} is already Complete"
            raise AssignmentAlreadyComplete(message)
        if not a_assignment.is_open():
            message = (
                f"assignment {assignment} is {a_assignment.state.value}"
                f"{', and its batch is cancelled' if a_assignment.batch_cancelled else ''}"
            )
            raise AssignmentNoLongerOpen(message)
        mine = assignment_reports.AssignmentReads(self._own.connection).answers_of(assignment)
        work = self._work.open_work(assignment)
        # The preview has room for one open sequence and one open field, and the hand-back also
        # loses the work on any that she left open before it, so those come first among the ones
        # set aside.
        left_before = tuple(work.left_open)[1:]
        fields_before = tuple(work.fields_left_open)[1:]
        return HandBackPreview(
            answered=assignment_reports.sequences_answered(
                mine, review=a_assignment.kind is not AssignmentKind.ANNOTATION
            ),
            open_sequence=work.open_sequence,
            set_aside=(*left_before, *work.set_aside),
            open_field=work.open_field,
            set_aside_fields=(*fields_before, *work.set_aside_fields),
            outbox_warning=assignment_reports.waits_in_the_outbox(mine),
            reasons=assignment_reports.offered_reasons(a_assignment.time_limit),
        )

    def get_hand_back_result(self, holder: PersonId, assignment: AssignmentId) -> HandBackResult:
        """Returns the closing of the assignment and the sequences that went back to the batch.

        Use-case steps: UC-05 main.4, UC-05 V5.1.

        Preconditions:
            P3: Her hand-back of the assignment was made on this computer, so the result describes
                it (UC-05 main.4, UC-05 E2).

        Args:
            holder: A person with this identifier exists in the organisation (UC-05 pre).
            assignment: An assignment with this identifier exists in Annotation's store (UC-05
                main.4).

        Returns:
            Each field of the result and the data it comes from:
            assignment: a_assignment.id.
            state: a_assignment.state (C8.state, derived).
            answers_kept: the answers of the assignment that still count, C112.counted.
            batch_on_offer: a_assignment.batch.onOffer (C7.onOffer, derived).
            space_freed: the media of the batch that leave her local store, in bytes; storage data
                outside the conceptual model.
        """
        a_assignment = self._find_assignment(assignment)
        _refuse_another_holder(a_assignment, holder)
        reads = assignment_reports.AssignmentReads(self._own.connection)
        return HandBackResult(
            assignment=assignment,
            state=a_assignment.state,
            answers_kept=sum(1 for each in reads.answers_of(assignment) if each.counted),
            batch_on_offer=reads.batch_on_offer(a_assignment.batch),
            space_freed=self._need(self._media, "the media view").local_size(a_assignment.batch),
        )

    def get_held_sequences(self, coordinator: PersonId, request: PartitionRequest) -> HeldSequences:
        """Returns the sequences that other open batches already hold.

        Use-case steps: UC-06 E2.1.

        Args:
            coordinator: A person with this identifier exists in the organisation (UC-06 E2.1).
            request: Every survey, station, deployment, camera, field and set that the request names
                exists (UC-06 E2.1).

        Returns:
            Each field of the result and the data it comes from:
            count: the number of sequences of the request that an open annotation batch holds and
                that the period and the filters keep, or, for a review request, that carry a
                doubtful field an open review batch holds (UC-06 E2.1, D-517).
            batches: the open batches that hold them, as batch summaries with their progress
                (A231; UC-06 E2.1).

        Raises:
            shared_kernel.errors.InvalidInputError: A review request sets a filter or blindness,
                narrows its scope to some sequences, or names a criterion that cuts no review
                batch; or an annotation request sets a difficulty outside 0 to 1.
        """
        covered = self._covered_by(request)
        if request.scope.kind is BatchKind.REVIEW:
            refuse_annotation_choices(request)
            doubts = [
                held
                for held in DoubtRows(self._own.connection).held()
                if held.doubt.sequence in covered
            ]
            count = len({held.doubt.sequence for held in doubts})
            batches = sorted({held.batch for held in doubts}, key=str)
        else:
            refuse_unjudgeable_filters(request.filters)
            held_by = self._held_by_open_batches(covered)
            asked = request.fields | self._dependencies_of(request.fields)
            # A held sequence that a filter leaves out counts under the filter, the first cause,
            # and not under the open batch that holds it (UC-06 E1).
            passing = self._sequences_that_pass(
                coordinator,
                request,
                self._reads.facts_of(held_by),
                {field: self._field_rows(field) for field in asked},
            )
            count = len(passing)
            batches = sorted({held_by[sequence] for sequence in passing}, key=str)
        return HeldSequences(
            count=count, batches=tuple(self._summarise_batch(batch) for batch in batches)
        )

    def get_individual(self, expert: PersonId, individual: IndividualId) -> IndividualView:
        """Returns one individual of the catalogue as stored.

        The result gives the individual's species, code, characteristics, description, reference
        photos and version.

        Use-case steps: UC-49 main-update.2, UC-49 E3.1.

        Args:
            expert: A person with this identifier exists and holds the expert role (UC-49 pre).
            individual: An individual with this identifier exists in the catalogue (UC-49
                main-update.2).

        Returns:
            Each field of the result and the data it comes from:
            individual: an_individual.id.
            species: an_individual.species.id (A72).
            code: an_individual.code (C46.code).
            characteristics: the identifiers of an_individual.characteristics (A74).
            description: an_individual.description (C46.description).
            photos: each reference photo of an_individual (A75) as a PhotoView, with its file state
                read through the view of Media (D-1038).
            version: the number of the individual's current version in its record history (D-580).
        """
        del expert  # The local API's enforcement point checks her role (D-190).
        return self._individual_view(individual)

    def get_individual_by_code(
        self, expert: PersonId, species: SpeciesId, code: str
    ) -> IndividualView:
        """Returns the individual of a species that carries a code, as get_individual does.

        The screen asks for the individual right after a save.

        Use-case steps: UC-49 main-create.2.

        Preconditions:
            P3: An individual of the species carries this code (UC-49 main-create.2).

        Args:
            expert: A person with this identifier exists and holds the expert role (UC-49 pre).
            species: A species with this identifier exists on the list of species identified
                individually (UC-49 main-create.1, D-284).
            code: The contract states no precondition on this argument.

        Returns:
            Each field of the result and the data it comes from:
            individual: an_individual.id.
            species: an_individual.species.id (A72).
            code: an_individual.code (C46.code).
            characteristics: the identifiers of an_individual.characteristics (A74).
            description: an_individual.description (C46.description).
            photos: each reference photo of an_individual (A75) as a PhotoView, with its file state
                read through the view of Media (D-1038).
            version: the number of the individual's current version in its record history (D-580).
        """
        del expert  # The local API's enforcement point checks her role (D-190).
        self._need_listed_species(species)
        holder = self._find_individual_by_code(species, code)
        if holder is None or holder.species != species:
            message = f"no individual of the species {species} holds the code {code!r}"
            raise UnknownIdentifierError(message)
        # A search for a code that a standing merge absorbed leads to the code kept (UC-49 V1).
        return self._individual_view(individual_kept(self._own.connection, holder.id))

    def get_individual_detail(self, expert: PersonId, individual: IndividualId) -> IndividualDetail:
        """Returns one individual with its sightings and the answers that wait for it.

        The waiting answers name the individual before their field becomes Final, and the result
        adds the flanks that lack a photo the expert can open. Use-case steps: UC-49
        main-retrieve.1, UC-49 V1.2.

        Args:
            expert: A person with this identifier exists and holds the expert role (UC-49 pre).
            individual: An individual with this identifier exists in the catalogue (UC-49
                main-retrieve.1).

        Returns:
            Each field of the result and the data it comes from:
            view: the IndividualView of get_individual.
            sightings: each track of an_individual.sightings (A79) as a SightingView: its station
                code and height band, its time, its media (D-1038).
            sequences_with_pending_answers: the sequences (A80, A81) of the observations that name
                the individual (A87) while the field of the sequence has no Final value (A199).
            flanks_without_photo: the flanks (C48.flank) that no reference photo of the individual
                shows in a file she can open.
        """
        return self._detail_of(expert, individual, self._individual_reads())

    def get_individual_outcome(self, member: PersonId, track: TrackId) -> IndividualOutcome:
        """Returns what the individual answer did: the individual named and the field's state.

        The result adds the earlier answers with their comments. Use-case steps: UC-48 main.4.

        Preconditions:
            P3: She saved an answer on the individual field of the animal (UC-48 main.4).

        Args:
            member: A person with this identifier exists and holds the expert or specialist role
                (UC-48 pre).
            track: A track with this identifier exists (UC-48 main.4).

        Returns:
            Each field of the result and the data it comes from:
            answer: her current answer on the field (C112, A80), as an IndividualAnswer.
            earlier_answers: the answers of the others with their authors and comments, shown only
                because she has answered (UC-48 main.2, V6.2).
            standing: the state of the field under the consensus rule: its options, its lead and
                what it still needs (D-235).

        Raises:
            shared_kernel.errors.UnknownIdentifierError: The track has no individual field or she
                saved no answer on it, which breaks P2 or P3. The same error reports an
                organisation that has no rule yet.
        """
        field, answers = self._her_individual_answers(member, track)
        reads = IdentifyingReads(self._own.connection)
        people = self._need(self._people, "the people view")

        def shown(row: IndividualAnswerRow) -> IndividualAnswer:
            state = None if row.individual is None else reads.state_of(row.individual)
            return identifying.answer_of(row.individual, state, row.views, row.flanks)

        # A waiting answer supersedes nothing until it arrives, so she may hold two current
        # answers for a while, and the screen shows the latest one that she wrote (D-371).
        hers = [row for row in answers if row.author == member][-1]
        return IndividualOutcome(
            answer=shown(hers),
            earlier_answers=tuple(
                EarlierAnswer(
                    author=people.display_name_of(row.author),
                    answer=shown(row),
                    comment=row.comment,
                )
                for row in answers
                if row.author != member
            ),
            standing=self._standing_of(field, answers),
        )

    def get_individual_removal(
        self, expert: PersonId, individual: IndividualId
    ) -> IndividualRemoval:
        """Returns the code of the deleted individual.

        The result says whether a species correction left the individual without sightings.

        Use-case steps: UC-49 main-delete.2.

        Args:
            expert: A person with this identifier exists and holds the expert role (UC-49 pre).
            individual: The individual was deleted: its record shows a deletion date (UC-49
                main-delete.2).

        Returns:
            Each field of the result and the data it comes from:
            code: an_individual.code (C46.code), which stays on the record.
            species_corrected: whether the individual was left with no sighting after someone
                corrected the species of its sequences (UC-49 main-delete.1).
        """
        del expert  # The local API's enforcement point checks her role (D-190).
        reads = CatalogueReads(self._own.connection)
        row = reads.individual(individual)
        # The screen asks after a deletion, so an individual that nobody deleted breaks P2. A
        # deletion is offered only for an individual of the catalogue, which has a code.
        if row is None or not row.deleted or row.code is None:
            message = f"the individual {individual} was not deleted from the catalogue"
            raise UnknownIdentifierError(message)
        return IndividualRemoval(
            code=row.code, species_corrected=reads.species_corrected(individual)
        )

    def get_individual_status(self, member: PersonId, individual: IndividualId) -> IndividualStatus:
        """Returns whether the individual is Proposed, Confirmed, Merged or Deleted.

        A merged individual names the one it was merged into. Use-case steps: UC-48 E5.1.

        Args:
            member: A person with this identifier exists and holds the expert or specialist role
                (UC-48 pre).
            individual: An individual with this identifier exists, in the catalogue, merged or
                deleted (UC-48 E5).

        Returns:
            Each field of the result and the data it comes from:
            individual: an_individual.id.
            state: an_individual.state (C46.state, derived).
            merged_into: the individual kept by the merge in force (A77, A78); empty when it was not
                merged.

        Raises:
            shared_kernel.errors.UnknownIdentifierError: The file holds no such individual, which
                breaks P2.
        """
        del member  # The local API's enforcement point checks her role (D-190).
        found = IdentifyingReads(self._own.connection).status_of(individual)
        if found is None:
            message = f"the individual {individual} is not in the catalogue"
            raise UnknownIdentifierError(message)
        return IndividualStatus(
            individual=individual, state=found.state, merged_into=found.merged_into
        )

    def get_individual_use(self, expert: PersonId, individual: IndividualId) -> IndividualUse:
        """Returns how many sightings and how many answers that still count name the individual.

        Use-case steps: UC-49 E2.1.

        Args:
            expert: A person with this identifier exists and holds the expert role (UC-49 pre).
            individual: An individual with this identifier exists in the catalogue (UC-49
                main-delete.1).

        Returns:
            Each field of the result and the data it comes from:
            sightings: an_individual.sightingCount (C46.sightingCount, derived from A79).
            answers_that_count: the answers (A87) of an_individual that count (C112.counted).
        """
        del expert  # The local API's enforcement point checks her role (D-190).
        self._need_individual_row(individual)
        # The two counts are those that delete_individual refuses on (UC-49 E2), so the screen never
        # offers a deletion that the command would refuse.
        return IndividualUse(
            sightings=len(self._individual_reads().sighting_tracks(individual)),
            answers_that_count=_count(self._own.connection, _COUNTING_ANSWERS, individual),
        )

    def get_last_answer(self, coordinator: PersonId, assignment: AssignmentId) -> LastAnswer:
        """Returns when the holder of the assignment last answered.

        Use-case steps: UC-07 V1.1.

        Args:
            coordinator: A person with this identifier exists in the organisation (UC-07 V1.1).
            assignment: An assignment with this identifier exists in Annotation's store (UC-07
                V1.1).

        Returns:
            Each field of the result and the data it comes from:
            answered_at: a.lastAnswerAt (C8.lastAnswerAt, derived).
            within_notice_days: the last answer compared with the days of the notice the
                organisation set.
        """
        row = DistributionReads(self._own.connection).assignment(assignment)
        people = self._need(self._people, "the people view")
        days = self._find_settings(people.organisation_of(coordinator)).assignment_idle_days
        return LastAnswer(
            answered_at=row.last_answer_at,
            within_notice_days=answered_within(row.last_answer_at, self._clock.now(), days),
        )

    def get_last_batch_size(self, coordinator: PersonId, kind: BatchKind) -> int:
        """Returns the batch size the coordinator used last for batches of the kind.

        The size is the one of her last accepted request (``accept_partition`` keeps it), not the
        size of the largest batch that came out. The size starts at 100 sequences for an annotation
        partition. A review partition counts doubtful fields, and UC-06 V5.2 gives it 30 the first
        time, which governs over the contract's goal text because the scenarios are the acceptance
        tests (D-1047; the planner's ruling of 19 November 2026 under D-1114).

        Use-case steps: UC-06 main.1.

        Preconditions:
            P2: The size she gives next lies between 1 and the size of the scope; this value is only
                the size that the screen offers first (UC-06 main.1, UC-06 E4).
            P3: The scope asked may be locked by another coordinator, and the request may leave
                nothing to batch; the screen then shows the refusals of E1 and E3 (UC-06 E1, UC-06
                E3).

        Args:
            coordinator: A person with this identifier exists in the organisation (UC-06 main.1).
            kind: The contract states no precondition on this argument.
        """
        size = self._work.last_batch_size(coordinator, kind)
        return DEFAULT_BATCH_SIZE[kind] if size is None else size

    def get_last_message(self, author: PersonId, sequence: SequenceId) -> MessageView:
        """Returns the message that the author wrote last on the sequence.

        Use-case steps: UC-45 main.4, UC-45 E2.1.

        Preconditions:
            P3: She wrote at least one message on the sequence (UC-45 main.4).

        Args:
            author: A person with this identifier exists in the organisation (UC-45 main.4, UC-45
                E2.1).
            sequence: A sequence with this identifier exists, read through the Media view (UC-45
                main.4, UC-45 E2.1).

        Returns:
            Each field of the result and the data it comes from:
            message: the last message id.
            author: the author's display name through the people view (A97).
            author_role: C55.authorRole.
            written_at: C55.writtenAt.
            field: the name of the observation field of the message (A95, A82).
            text: C55.text.
            text_erased: C55.erased, derived from A203.
            reference: the medium and moment the message points to (A101, C55.instant).
            addressed_to_me: A98 names the author herself.
            waiting_to_be_sent: true while the message record has no verdict of arrival yet;
                communication state outside the conceptual model.
        """
        # A person who wrote no message here broke P3, which the refusal answers.
        mine = [
            entry
            for entry in ConversationRows(self._own.connection).messages_of(sequence)
            if entry.author == author
        ]
        if not mine:
            message = f"{author} wrote no message on sequence {sequence}"
            raise UnknownIdentifierError(message)
        return self._conversation_message(author, mine[-1])

    def get_late_acts_effect(self, coordinator: PersonId, records: set[RecordId]) -> RuleEffect:
        """Returns which fields would become Final or stop being Final if the late acts counted.

        Shows a coordinator, before she decides on a group of late acts, what the work would gain or
        lose if the group joined it. Use-case steps: UC-05 V4.1, UC-06 V6.1, UC-45 E2.1, UC-48
        E10.2.

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (CE-7).
            records: Each record stands in the list of late acts, so none was refused for a revoked
                key, a false signature or a missing permission (CE-7, UC-10 E18, UC-10 E23).

        Returns:
            Each field of the result and the data it comes from:
            becoming_final: the fields that would become Final (CE-7).
            leaving_final: the fields that would stop being Final (CE-7).
            batches_needing_more: the batches whose fields would then need more people.
            batches_holding_more: the batches that would then hold more people than they need.
            assignments_becoming_complete: the assignments that would become Complete.
            sequences_done_changing: the sequences that would then be done or no longer done, each
                with its batch.
            boxes_changing: the boxes that would change.
            number_fields_leaving_final: the number fields that would stop being Final.
            stations_changing: the stations whose generalised position would change.
        """
        del coordinator  # The role matrix judged her (D-190).
        with self._own.transaction() as connection:
            if holds_uncountable(connection, json.dumps([str(record) for record in records])):
                parameter, message = "records", "each act must stand in the list of late acts"
                raise InvalidInputError(parameter, message)
            stations = self._need(self._stations, "the station view")
            people = self._need(self._people, "the people view")
            effects = RuleEffects(connection, self._experts, people, self._models)
            return effects.effect_of_counting(
                records,
                self._clock.now(),
                people.display_name_of,
                positions_if_named=stations.positions_if_named,
            )

    def get_latest_prioritised_set(self, expert: PersonId) -> PrioritisedSetSummary:
        """Returns the prioritised set that the expert released last.

        Use-case steps: UC-20 main.4.

        Preconditions:
            P2: She has released at least one set (UC-20 main.4).

        Args:
            expert: A person with this identifier exists in the organisation (UC-20 main.4).

        Returns:
            Each field of the result and the data it comes from:
            set: latest.id.
            count: latest.size (C57.size, derived).
            model: the model that ranked the set, through the Models view (A107; BC3).
            released_by: the releasing expert's display name through the people view (A108).
            released_on: the date of latest.releasedAt (C57.releasedAt).
        """
        latest = self._find_latest_set(expert)
        return PrioritisedSetSummary(
            set=PrioritisedSetId(latest.id),
            count=latest.size,
            model=self._need(self._models, "the models view").summary(latest.ranked_by),
            released_by=self._need(self._people, "the people view").display_name_of(
                latest.released_by
            ),
            released_on=latest.released_at.date(),
        )

    def get_latest_rule_change(self, coordinator: PersonId) -> RuleChange:
        """Returns the last change of the consensus rule: its version, who changed it and when.

        Use-case steps: UC-47 E3.1, UC-47 E7.1.

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-47
                pre).

        Returns:
            Each field of the result and the data it comes from:
            rule_version: rule_in_force.number (C12.number).
            changed_by: the display name of rule_in_force.signedBy (A206).
            changed_at: when that coordinator signed the version. The scenarios of UC-47 E3 and E7
                name that minute, and the cloud store stamps the version's arrival later.
        """
        people = self._need(self._people, "the people view")
        rule = self._find_rule_in_force(people.organisation_of(coordinator))
        return RuleChange(
            rule_version=rule.get_number(),
            changed_by=people.display_name_of(rule.signed_by),
            changed_at=rule.signed_at,
        )

    def get_lock_conflict(self, coordinator: PersonId, scope: PartitionScope) -> LockConflict:
        """Returns the partition lock that stands in the way of the scope.

        Use-case steps: UC-06 E3.1, UC-06 E6.2.

        Args:
            coordinator: A person with this identifier exists in the organisation (UC-06 E3.1).
            scope: Every survey, station, deployment, prioritised set and batch that the scope names
                exists (UC-06 E3.1).

        Returns:
            Each field of the result and the data it comes from:
            holder: the coordinator who holds the lock (S12).
            since: when she locked the level (S12).
            asked_for: the scope she asked for (S12).
            asked_fields: the fields her request asks (S12).
            shared_levels: the levels that the two requests share (UC-06 E3.1).

        Raises:
            LookupError: No lock of another coordinator stands in the way of the scope, because
                none exists, each one lapsed or none shares a sequence with it.
        """
        conflicts = self.list_scope_locks(coordinator, scope)
        if not conflicts:
            message = "no lock of another coordinator stands in the way of this scope"
            raise LookupError(message)
        # Of several locks that collide, the one made first holds (D-488).
        return conflicts[0]

    def get_merge_refusal(self, expert: PersonId, merge: IndividualMerge) -> MergeRefusal | None:
        """Returns why PACHA refuses the merge.

        When the two individuals appear together, the result adds the sequence that shows them.

        The reasons are different species, or both individuals on two tracks of one sequence; the
        result is None when the merge may go on. Use-case steps: UC-49 E4.1.

        Args:
            expert: A person with this identifier exists and holds the expert role (UC-49 pre).
            merge: Both individuals exist (UC-49 V1.1, UC-49 E4).

        Returns:
            Each field of the result and the data it comes from:
            reason: the species of the two individuals (A72), then their tracks (A79) in each
                sequence (A58).
            sequence: the sequence where the two appear together on two tracks; empty for different
                species.
        """
        del expert  # The local API's enforcement point checks her role (D-190).
        # The merge itself refuses by the same rule, so this query and merge_individuals agree
        # (D-450).
        individual_reads = self._individual_reads()
        kept = self._find_individual(merge.kept, individual_reads)
        return kept.refusal_with(self._find_individual(merge.absorbed, individual_reads))

    def get_message(self, member: PersonId, message: MessageId) -> MessageView:
        """Returns one message with its author, time and text, or the mark that its text was erased.

        Use-case steps: UC-45 V7.2.

        Preconditions:
            P3: She may read the message (UC-45 V7.2).

        Args:
            member: A person with this identifier exists in the organisation (UC-45 V7.2).
            message: A message with this identifier exists in Annotation's store (UC-45 V7.2).

        Returns:
            Each field of the result and the data it comes from:
            message: a_message.id.
            author: the author's display name through the people view (A97).
            author_role: a_message.authorRole (C55.authorRole).
            written_at: a_message.writtenAt (C55.writtenAt).
            field: the name of the observation field of the message (A95, A82).
            text: a_message.text (C55.text); empty when erased.
            text_erased: a_message.erased (C55.erased, derived from A203).
            reference: the medium and moment the message points to (A101, C55.instant).
            addressed_to_me: a_message.addressedTo.id = member (A98).
            waiting_to_be_sent: true while the message record has no verdict of arrival yet;
                communication state outside the conceptual model.
        """
        entry = ConversationRows(self._own.connection).message(message)
        if entry is None:
            text = f"no message {message} exists"
            raise UnknownIdentifierError(text)
        read = self._read_conversation(member, entry.sequence)
        # Her own words reveal nothing to her, whatever the field's state.
        readable_to_her = entry.author == member or (
            entry.counted and read.readability.shows(entry.field)
        )
        if not (read.reader.roles and readable_to_her):
            text = f"{member} may not read message {message}"
            raise ConversationNotReadable(text)
        return self._conversation_message(member, entry)

    def get_name_holder(
        self, member: PersonId, name: str, field: ObservationFieldId | None
    ) -> NameHolder:
        """Returns the field, value or species that already holds a name.

        The name is one that the actor tried to give. Use-case steps: UC-43 E1.1.

        Preconditions:
            P3: A field or a value of the organisation holds the name (UC-43 E1).

        Args:
            member: A person with this identifier exists and holds the expert or coordinator role
                (UC-43 pre).
            name: The contract states no precondition on this argument.
            field: When a field is given, it exists (UC-43 E1, UC-43 main-update.1).

        Returns:
            Each field of the result and the data it comes from:
            field: the name of the field that holds the name, or of the field of the value that
                holds it (C41.name).
            value: the name of the value that holds it (C42.name); empty when a field holds it.
            retired: whether the holder is retired (C41.retired, C42.retired).

        Raises:
            shared_kernel.errors.InvalidInputError: She works on a field whose mark does not admit
                her (D-955).
            shared_kernel.errors.UnknownIdentifierError: No field, value or species holds the name.
        """
        worked_on = None if field is None else self._find_observation_field(field)
        if worked_on is not None:
            self._refuse_hidden(member, worked_on)
        reads = FieldReads(self._own.connection)
        wording = wording_of(name, InterfaceLanguage.SPANISH, ())
        names = names_of(wording)
        found = self._find_holder(wording, field)
        if found is not None:
            candidates: tuple[ObservationField, ...] = (found,)
        elif worked_on is not None:
            candidates = (worked_on,)
        else:
            # A new field clashes with field names alone, so a value found for it is one that
            # she may see (D-955).
            roles = self._roles_of(member)
            candidates = tuple(
                each for each in reads.all_fields() if may_answer(each.readers, roles)
            )
        for each in candidates:
            scientific = {
                value: taxon.scientific_name for value, taxon in reads.taxa_of(each.id).items()
            }
            holder = each.holder_of(names, worked_on=field, scientific_names=scientific)
            if holder is not None:
                return holder
        message = f"no field, value or species holds the name «{name}»"
        raise UnknownIdentifierError(message)

    def get_next_animal_to_identify(self, member: PersonId) -> AnimalToIdentify | None:
        """Returns the next animal track that waits for an individual answer.

        The track comes with its views and candidates.

        The result is None when no animal waits. Use-case steps: UC-48 main.1, UC-48 V5.1, UC-48
        E7.3, UC-48 E8.3.

        Args:
            member: A person with this identifier exists and holds the expert or specialist role
                (UC-48 pre).

        Returns:
            Each field of the result and the data it comes from:
            animal: t.id.
            field: the individual field of the animal (A83, A82).
            views: the media on which the animal has a box, read from Annotation's own boxes; each
                shows the flank from the latest counted answer that marks it, or none, and its
                file's state through the view of Media (D-1038, D-1114).
            candidates: the catalogue's individuals of the animal's species with their reference
                photos (A72, A75).
        """
        connection = self._own.connection
        every = ReviewReads(connection).held_rows(member)
        animals = IdentifyingReads(connection).animals_waiting(every)
        left = reviewing.left_for_her(
            [row for row in every if row.field in animals],
            holds_here=None,
            is_only_expert=reviewing.is_only_expert_among(member, self._find_active_experts()),
        )
        work = self._field_work(every)
        ordered = reviewing.next_in_order(
            left, set_aside=work.set_aside_fields, left_open=work.fields_left_open
        )
        if not ordered:
            return None
        first = ordered[0]
        track = animals[first.field]
        return AnimalToIdentify(
            animal=track,
            field=first.field,
            views=self._views_of_animal(member, track, first),
            candidates=tuple(self._candidates_of(track, set())),
        )

    def get_next_blank(self, member: PersonId) -> BlankUnderSweep | None:
        """Returns the next blank answer that the sweep asks the expert to check.

        The least certain answers come first.

        Use-case steps: UC-16 V7.1.

        Args:
            member: A person with this identifier exists in the organisation (UC-16 V7.1).

        Returns:
            Each field of the result and the data it comes from:
            field: f.id.
            sequence: f.sequence.id (A81).
            media: the sequence's media through the Media view (BC5, D-1038).
            place: the deployment's place, date and time through the Field register view (BC4,
                D-1038).
            overridden_proposals: the detector's proposals that the answers overrode, the highest
                probability first (C113.classificationProbability; D-735).
        """
        reads = ReviewReads(self._own.connection)
        every = reads.held_rows(member)
        asked = reads.blank_rows(every)
        blanks = [row for row in every if row.field in asked and not row.answered]
        if not blanks:
            return None
        first = min(blanks, key=lambda row: (row.lead, str(row.sequence), str(row.field)))
        boxes = reads.detected_boxes(
            first.sequence, self._hidden_boxes(first.sequence, member).boxes
        )
        return BlankUnderSweep(
            field=first.field,
            sequence=first.sequence,
            media=tuple(self._need(self._media, "the media view").summaries(first.sequence)),
            place=self._place_of(first.sequence),
            overridden_proposals=tuple(
                OverriddenProposal(media=box.media, box=box, probability=score)
                for box, score in boxes
            ),
        )

    def get_next_doubtful_field(
        self, member: PersonId, assignment: AssignmentId | None, *, local_media_only: bool
    ) -> SequenceUnderReview | None:
        """Returns the next doubtful field that waits for the person.

        The field comes with its sequence, its media, the place, the reasons it is doubtful and her
        unsaved work on it, and without any earlier answer, proposal or comment. The field whose
        work she kept with keep_partial_work comes first, so that an interrupted session goes on
        where it stopped, and the fields that she set aside come last (UC-16 E3.1, V5.2).

        Use-case steps: UC-16 main.1, UC-16 V5.2, UC-16 E3.1, UC-16 E1.2, UC-16 E10.2, UC-16 E4.1.

        Args:
            member: A person with this identifier exists in the organisation (UC-16 pre).
            assignment: When an assignment is given, it exists in Annotation's store and the person
                holds it (UC-16 main.1, UC-16 V5.2, UC-16 E1.2, UC-16 E10.2, UC-16 E4.1).
            local_media_only: The contract states no precondition on this argument.

        Returns:
            Each field of the result and the data it comes from:
            sequence: next.sequence.id (A81).
            assignment: the assignment that holds the field (A8, A93, A94).
            batch: the batch of that assignment (A7); empty for a field escalated to her.
            media: the sequence's media with their file states, through the Media view (BC5,
                D-1038).
            place: the deployment's place, date and time, through the Field register view (BC4,
                D-1038).
            fields: each doubtful field of the sequence in her work, with the reasons of its waiting
                queue entries (C56.reason, A105) and who raised a flag; the field that comes next
                leads the list.
            tracks: the sequence's tracks with the detector's class (C37.kind, A58).
            position: the field's place among the doubtful fields of the assignment, such as the 7th
                of 62.
            sequences_left: the sequences of the other fields left for her.
            kept_work: the work that her computer keeps on the field that comes next, or empty
                (UC-16 V5.2, E3.1; D-1114).
            recovered: true when her last session ended before she saved that work or set the field
                aside (UC-16 E3.1).

        Raises:
            AssignmentNoLongerOpen: The assignment passed is closed as Reassigned, Handed back or
                Cancelled (UC-16 E8).
        """
        reads = ReviewReads(self._own.connection)
        if assignment is not None and reads.state_of(assignment) in CLOSED_STATES:
            message = f"assignment {assignment} was closed while {member} worked"
            raise AssignmentNoLongerOpen(message)
        every = reads.held_rows(member, assignment)
        media = self._need(self._media, "the media view")
        left = reviewing.left_for_her(
            every,
            holds_here=media.holds_here if local_media_only else None,
            is_only_expert=reviewing.is_only_expert_among(member, self._find_active_experts()),
        )
        work = self._field_work(every)
        ordered = reviewing.next_in_order(
            left, set_aside=work.set_aside_fields, left_open=work.fields_left_open
        )
        if not ordered:
            return None
        first = ordered[0]
        of_assignment = [row for row in every if row.assignment == first.assignment]
        return self._under_review(member, first, ordered, of_assignment, work)

    def get_next_sequence(
        self, annotator: PersonId, assignment: AssignmentId
    ) -> SequenceToAnswer | None:
        """Returns the next sequence of the assignment that the annotator has to answer.

        The sequence whose partial answer she kept with keep_partial_answer comes first, with her
        kept answers in its tracks, so that an interrupted session goes on where it stopped. The
        result is the first sequence left for her whose media are on this computer, or else the
        first one left, whose missing media the screen shows. It is None once nothing is left.

        Use-case steps: UC-02 main.1, UC-02 V11.1, UC-02 E1.2, UC-02 E2.1, UC-02 E3.1, UC-02 E11.1.

        Args:
            annotator: A person with this identifier exists in the organisation (UC-02 pre).
            assignment: An assignment with this identifier exists in Annotation's store (UC-02
                main.1).

        Returns:
            Each field of the result and the data it comes from:
            sequence: the sequence id.
            media: the media of the sequence, read through the Media view (D-1038).
            tracks: the sequence's tracks with their boxes, her answers and behaviour spans (A58,
                A59, A88).
            deployment: the station code, date, time and height band of the sequence, read through
                the Field register's view (D-1038).
            proposals: the proposals of the sequence by track and field, with probability and models
                (A80, C113).
            fields: the fields the batch asks for, with progress and choices (A92, A65).
            sequences_left: a.batch.countSequencesLeft(annotator), computed.
            blind: C52.blind of the batch (UC-02 V17).
            kept: the comment, camera-setup mark, raised counts and time on screen of the work that
                her computer keeps on the sequence, or None without kept work (UC-02 V11.2, E2.1).
        """
        a_assignment = self._find_assignment(assignment)
        left = self._left_for(a_assignment, annotator)
        if not left:
            return None
        media = self._need(self._media, "the media view")
        # The photos of some sequences may still be on their way, or wait for room on this
        # computer, so a sequence whose photos are here comes first (UC-02 E3, E11).
        first = next((sequence for sequence in left if media.holds_here(sequence)), left[0])
        return self._to_answer(a_assignment, annotator, first, len(left))

    def get_observation_field(
        self, member: PersonId, field: ObservationFieldId
    ) -> ObservationFieldView:
        """Returns one observation field with its values and settings.

        A restricted field gives only its name and the mark «hidden» to a person whom its mark does
        not admit. Use-case steps: UC-43 main-update.4, UC-43 main-retrieve.1, UC-43 V4.2, UC-43
        V5.2, UC-43 E4.1, UC-43 E10.1.

        Args:
            member: A person with this identifier exists and holds the expert or coordinator role
                (UC-43 pre).
            field: An observation field with this identifier exists (UC-43 main-update.1, UC-43
                main-delete.1).

        Returns:
            Each field of the result and the data it comes from:
            field: a_field.id.
            name: a_field.name (C41.name).
            hidden: a_field.readers (C41.readers) and her access: true when the mark does not admit
                her.
            name_translations: the translations of a_field.name.
            description: a_field.description (C41.description); empty when hidden.
            kind: a_field.kind (C41.kind); empty when hidden.
            several_values: a_field.severalValues (C41.severalValues); empty when hidden.
            answer_granularity: a_field.answerGranularity (C41.answerGranularity); empty when
                hidden.
            unit: a_field.unit (C106.unit); empty when hidden or not a number field.
            range: the range of the NumberFieldSetting of the rule in force (A238, C107.range).
            tolerance: the tolerance of the NumberFieldSetting of the rule in force (A238,
                C107.tolerance).
            depends_on: the names of a_field.dependsOn (A66).
            retired: a_field.retired (C41.retired); empty when hidden.
            fixed: a_field.fixed (C41.fixed).
            readers: a_field.readers (C41.readers); empty when hidden.
            values: each value of a_field.values (A65) as a FieldValueView; none when hidden.
        """
        a_field = self._find_observation_field(field)
        return self._describe_field(member, a_field)

    def get_observation_field_by_name(self, member: PersonId, name: str) -> ObservationFieldView:
        """Returns the observation field that carries the name.

        The result takes the form of get_observation_field, and the screen asks for it right after a
        save. Use-case steps: UC-43 main-create.2.

        Preconditions:
            P2: A field of the organisation carries this name in one of its languages (UC-43
                main-create.2).

        Args:
            member: A person with this identifier exists and holds the expert or coordinator role
                (UC-43 pre).
            name: The contract states no precondition on this argument.

        Returns:
            Each field of the result and the data it comes from:
            field: a_field.id.
            name: a_field.name (C41.name).
            hidden: a_field.readers (C41.readers) and her access: true when the mark does not admit
                her.
            name_translations: the translations of a_field.name.
            description: a_field.description (C41.description); empty when hidden.
            kind: a_field.kind (C41.kind); empty when hidden.
            several_values: a_field.severalValues (C41.severalValues); empty when hidden.
            answer_granularity: a_field.answerGranularity (C41.answerGranularity); empty when
                hidden.
            unit: a_field.unit (C106.unit); empty when hidden or not a number field.
            range: the range of the NumberFieldSetting of the rule in force (A238, C107.range).
            tolerance: the tolerance of the NumberFieldSetting of the rule in force (A238,
                C107.tolerance).
            depends_on: the names of a_field.dependsOn (A66).
            retired: a_field.retired (C41.retired); empty when hidden.
            fixed: a_field.fixed (C41.fixed).
            readers: a_field.readers (C41.readers); empty when hidden.
            values: each value of a_field.values (A65) as a FieldValueView; none when hidden.

        Raises:
            shared_kernel.errors.UnknownIdentifierError: No observation field carries the name.
        """
        found = self._find_field_by_name(wording_of(name, InterfaceLanguage.SPANISH, ()))
        if found is None:
            message = f"no observation field carries the name «{name}»"
            raise UnknownIdentifierError(message)
        return self._describe_field(member, found)

    def get_offer_counts(self, annotator: PersonId) -> OfferCounts:
        """Counts the offered batches that match each filter the annotator can pick.

        Use-case steps: UC-01 V3.1.

        Args:
            annotator: A person with this identifier exists in the organisation (UC-01 pre).

        Returns:
            Each field of the result and the data it comes from:
            day: offered batches that are not night batches.
            night: offered batches with more than half of their media taken at night (UC-01 V3.1).
            with_proposals: offered batches with more than half of their sequences carrying
                proposals (UC-01 V3.1).
            without_proposals: offered batches that are not batches with proposals.
        """
        # The counts read no time, so the summaries take none.
        offers = [
            self._summarise_offer(b, annotator, OfferTimes()).offer
            for b in self._find_offered_batches(annotator, BatchKind.ANNOTATION)
        ]
        night = sum(1 for o in offers if is_night_batch(o.night_share))
        proposed = sum(1 for o in offers if o.carries_proposals)
        return OfferCounts(
            day=len(offers) - night,
            night=night,
            with_proposals=proposed,
            without_proposals=len(offers) - proposed,
        )

    def get_open_assignment(
        self, holder: PersonId, kind: AssignmentKind
    ) -> AssignmentSummary | None:
        """Returns the unfinished assignment of the given kind that the person holds, if any.

        Use-case steps: UC-01 main.4, UC-01 V1.4, UC-01 E1.1, UC-01 E9.2.

        Preconditions:
            P2: The kind is annotation or review, so every assignment it selects is a batch
                assignment with a batch (UC-01 main.4, UC-01 V1.4, UC-01 E1.1, UC-01 E9.2, the
                catalog's AssignmentSummary.batch).

        Args:
            holder: A person with this identifier exists in the organisation (UC-01 pre).
            kind: The contract states no precondition on this argument.

        Returns:
            Each field of the result and the data it comes from:
            assignment: a.id.
            batch: a.batch.id (A7).
            code: a.batch.code (C7.code).
            kind: a.kind (C8.kind, derived).
            state: a.state (C8.state, derived).
            sequences_left: a.batch.countSequencesLeft(holder), a derived query.
            media_size: MediaView.totalSize(a.batch), in bytes (BC5 view).
            holder: holder.
            sequence_count: a.batch.countSequences(), a derived query.
        """
        # Her assignment shows only once her take counts, so a take that waits shows none
        # (UC-01 main.4, E9.1; D-370).
        shown = [held for held in self._find_open_assignments(holder, kind) if held.counted]
        if not shown:
            return None
        return self._summarise_assignment(shown[0].assignment, self._find_active_experts())

    def get_partition_proposal(
        self, coordinator: PersonId, lock: PartitionLockId, request: PartitionRequest
    ) -> PartitionProposal:
        """Returns the batches that the partition would create for the scope and the request.

        Use-case steps: UC-06 main.2, UC-06 V3.2, UC-06 V5.3, UC-06 E6.2.

        Preconditions:
            P4: The proposal leaves out the sequences that open annotation batches hold and those
                whose medium is unverified or unreadable (UC-06 E2, UC-06 E5).

        Args:
            coordinator: A person with this identifier exists in the organisation (UC-06 main.2).
            lock: A partition lock with this identifier exists and the coordinator holds it (UC-06
                main.2).
            request: Every survey, station, deployment, camera, field and set that the request names
                exists (UC-06 main.2).

        Returns:
            Each field of the result and the data it comes from:
            batches: the proposed batches the partition cuts from the scope and the request (UC-06
                main.2, V3.2, V5.3).
            sequences_entering: the sequences of the scope that pass the filters and that no open
                batch holds, computed.
            left_out: the groups left out with their cause, as list_left_out_groups gives them
                (UC-06 E1.1).
            model_unproven: Model.untested of the model whose proposals the batches carry.

        Raises:
            ValueError: The batch size is under 1. An annotation request also asks no field, a
                field that does not exist or is retired, a restricted field that experts and
                specialists may see, a field kept to the coordinators together with another, or a
                field that depends, directly or in turn, on a restricted field; or its criterion
                cuts no annotation batches (UC-06 main.1, main.2, D-360, D-955, D-1021).
            shared_kernel.errors.InvalidInputError: A review request sets a filter or blindness,
                narrows its scope to some sequences, or names a criterion that cuts no review batch.
        """
        match self._cut(coordinator, request):
            case _ReviewCut() as review:
                return PartitionProposal(
                    batches=tuple(propose_review_batches(request, review.entering, review.facts)),
                    sequences_entering=len({doubt.sequence for doubt in review.entering}),
                    left_out=review.left_out,
                    # A review batch carries no proposal, so no model is behind it.
                    model_unproven=False,
                )
            case _Cut() as cut:
                batches = propose_batches(request, cut.entering, lock=lock, asked_in=cut.asked_in)
                return PartitionProposal(
                    batches=tuple(batches),
                    sequences_entering=len(cut.entering),
                    left_out=cut.left_out,
                    model_unproven=self._reads.model_untested(request),
                )

    def get_partition_result(
        self, coordinator: PersonId, lock: PartitionLockId
    ) -> BatchChangeResult:
        """Returns what became of the partition.

        The result says whether the coordinator's record counted, or which earlier act came first.

        Use-case steps: UC-06 main.4.

        Args:
            coordinator: A person with this identifier exists in the organisation (UC-06 main.4).
            lock: A partition lock with this identifier exists and the coordinator holds it (UC-06
                main.4).

        Returns:
            Each field of the result and the data it comes from:
            batches: the batches the act created or left, as batch summaries (UC-06 main.4, V9.4).
            assignments_closed: the assignments the act closed as Cancelled, as assignment summaries
                (A201, C87; UC-06 V6.2).
            sequences_freed: the memberships that the act ended, counted (A233).
            answers_discarded: the answers that the act's discard names, counted (A200).
            fields_reopened: the fields that stopped being Final through the act, counted
                (C51.state).
            counted: whether her record is the earliest act on the batches, from the verdict of the
                record (D-370; relation BC2-BC1).
            earlier_act: the act that came first, when hers did not count (UC-06 V2.2, V6.2, V8.2,
                V9.4).
        """
        del (
            coordinator
        )  # P1: PACHA identifies her before the call, and no read depends on who asks.
        batches = tuple(self._summarise_batch(b) for b in self._find_batches_made_under(lock))
        # A partition closes no assignment, frees no sequence and discards no answer. Its batches
        # count when their records arrived as the earliest on their sequences; a batch whose
        # record did not count has no rows, so none shows (UC-06 main.4, D-370).
        return BatchChangeResult(
            batches=batches,
            assignments_closed=(),
            sequences_freed=0,
            answers_discarded=0,
            fields_reopened=0,
            counted=bool(batches),
            earlier_act=None,
        )

    def get_people_and_vehicles(
        self, member: PersonId, field_of_a_sequence: FieldOfASequenceId
    ) -> PeopleAndVehicles:
        """Returns how many people and vehicles the tracks of the field's sequence show.

        The result adds the sequence's media that stay not public.

        Use-case steps: UC-16 V8.2.

        Args:
            member: A person with this identifier exists and holds the expert or the specialist role
                (UC-16 pre, UC-16 V8.2).
            field_of_a_sequence: A field of a sequence with this identifier exists (UC-16 pre, UC-16
                V8.2).

        Returns:
            Each field of the result and the data it comes from:
            people: the tracks of the sequence whose kind is person (A58, C37.kind); computed
                (operations catalog, UC-02 V8.3).
            vehicles: the tracks of the sequence whose kind is vehicle (A58, C37.kind); computed
                (operations catalog, UC-16 V8.2).
            media_not_public: the media of the sequence with a mark not lifted (A60, C38.lifted).
        """
        del member  # The local API's enforcement point checks that she is an expert (D-190, QA-5).
        reads = ReviewReads(self._own.connection)
        sequence = reads.field_facts(field_of_a_sequence).sequence
        media = self._need(self._media, "the media view").summaries(sequence)
        return PeopleAndVehicles(
            people=reads.count_tracks(sequence, TrackKind.PERSON),
            vehicles=reads.count_tracks(sequence, TrackKind.VEHICLE),
            media_not_public=reads.not_public_media(each.medium for each in media),
        )

    def get_people_in_sequence(self, annotator: PersonId, sequence: SequenceId) -> PeopleInSequence:
        """Returns how many people the tracks of the sequence show.

        The result adds the sequence's media that stay not public.

        Use-case steps: UC-02 V8.3.

        Args:
            annotator: A person with this identifier exists and holds the annotator role (UC-02
                pre).
            sequence: A sequence with this identifier exists (UC-02 V8.3).

        Returns:
            Each field of the result and the data it comes from:
            people_count: the tracks of the sequence whose kind is person (A58, C37.kind); computed
                (operations catalog, UC-02 V8.3).
            media_not_public: the media of the sequence with a mark not lifted (A60, C38.lifted).
        """
        del annotator  # The local API's enforcement point checks that she is an annotator (D-190).
        reads = ReviewReads(self._own.connection)
        media = self._need(self._media, "the media view").summaries(sequence)
        return PeopleInSequence(
            people_count=reads.count_tracks(sequence, TrackKind.PERSON),
            media_not_public=reads.not_public_media(each.medium for each in media),
        )

    def get_reading_barrier(
        self, author: PersonId, person: PersonId, sequence: SequenceId, field: ObservationFieldId
    ) -> ReadingBarrier:
        """Returns why the addressed person cannot read the message.

        Use-case steps: UC-45 E3.1.

        Preconditions:
            P5: The person named cannot read the messages about the field (UC-45 E3.1).

        Args:
            author: A person with this identifier exists in the organisation (UC-45 E3.1).
            person: A person with this identifier exists in the organisation (UC-45 E3.1).
            sequence: A sequence with this identifier exists, read through the Media view (UC-45
                E3.1).
            field: The observation field exists and the sequence has a field of it (UC-45 E3.1).

        Returns:
            Each field of the result and the data it comes from:
            person: the person's display name through the people view.
            reason: an ML practitioner never reads; an annotator reads only a flagged field once
                Final; a specialist not escalated to or named; a restricted field not seen; inactive
                or access ended (UC-45 E3.1; D-270, D-504, D-955).
        """
        del author  # The local API's enforcement point has identified her (D-190).
        people = self._need(self._people, "the people view")
        a_field = self._find_field_of_the_conversation(sequence, field)
        barrier = a_field.reading_barrier_for(person, people.get_person(person))
        if barrier is None:
            message = f"{person} may read the messages about the field, so nothing stops her"
            raise InvalidInputError(_PERSON_INPUT, message)
        return ReadingBarrier(person=people.display_name_of(person), reason=barrier)

    def get_removal_summary(
        self, member: PersonId, field: ObservationFieldId, value: FieldValueId | None
    ) -> RemovalSummary:
        """Returns the field or the value that was deleted.

        The result adds the open batches that the field left and how many sequences PACHA judged
        again.

        Use-case steps: UC-43 main-delete.2.

        Args:
            member: A person with this identifier exists and holds the expert or coordinator role
                (UC-43 pre).
            field: The field, or the field of the value, was deleted: a record of its removal exists
                (UC-43 main-delete.2).
            value: When a value is given, a record of its removal exists (UC-43 main-delete.2).

        Returns:
            Each field of the result and the data it comes from:
            removed_field: the name in the removal record of the field (C41.name); empty when only a
                value was removed.
            removed_value: the name in the removal record of the value (C42.name); empty when a
                field was removed.
            open_batches_left: the codes (C7.code) of the open annotation batches that asked the
                field.
            sequences_judged_again: the number of sequences (A6) of those batches.

        Raises:
            shared_kernel.errors.InvalidInputError: The field's mark does not admit her (D-955).
            shared_kernel.errors.UnknownIdentifierError: She deleted no such field or value since
                this core started.
        """
        a_field = FieldReads(self._own.connection).find(field)
        if value is not None and a_field is not None:
            self._refuse_hidden(member, a_field)
        return self._find_removal(member, field, value)

    def get_reopened_fields_reminder(self, coordinator: PersonId) -> ReopenedFieldsReminder | None:
        """Returns the reminder that fields reopened and need a batch.

        Use-case steps: UC-06 V11.1.

        Args:
            coordinator: A person with this identifier exists in the organisation (UC-06 V11.1).

        Returns:
            Each field of the result and the data it comes from:
            fields_waiting: the fields that stopped being Final and sit on sequences that no open
                annotation batch holds, counted.
            surveys: the surveys of those sequences, read through the Field register's view
                (D-1038).
            cards: the cards of those sequences, read through the Media view (D-1038).
            sequences: the sequences of those rows, to which a partition from the reminder
                narrows its scope (UC-06 V11.2).
            fields: the observation fields of those rows, which that partition asks (UC-06
                V11.2).
            cause: why the fields reopened: a discard or a new answer (UC-06 V10.2, V11.1).
        """
        del (
            coordinator
        )  # P1: PACHA identifies her before the call, and no read depends on who asks.
        # A field that the discard sent to the experts waits for a review batch, which the
        # review reminder counts, so it needs no annotation batch here (UC-06 V11.1, V5).
        rows = self._own.connection.execute(
            FIELDS_REOPENED_BY_A_DISCARD,
            (NotCountedReason.DISCARDED_BY_A_COORDINATOR.value, FieldState.FINAL.value),
        ).fetchall()
        sequences = [SequenceId(UUID(r[1])) for r in rows]
        held = self._held_by_open_batches(sequences)
        reopened = [r for r in rows if SequenceId(UUID(r[1])) not in held]
        waiting = [SequenceId(UUID(r[1])) for r in reopened]
        if not waiting:
            return None
        facts = self._reads.facts_of(sorted(set(waiting), key=str)).values()
        return ReopenedFieldsReminder(
            fields_waiting=len(waiting),
            surveys=frozenset(f.survey for f in facts),
            cards=frozenset(f.card_id for f in facts),
            sequences=frozenset(waiting),
            fields=frozenset(ObservationFieldId(UUID(r[2])) for r in reopened),
            # The module keeps no mark of why a field reopened, and a discard is the one cause
            # that leaves a trace in its rows: an answer that a coordinator discarded.
            cause=ReopenCause.ANSWERS_DISCARDED,
        )

    def get_restriction_impact(
        self,
        coordinator: PersonId,  # noqa: ARG002  # pylint: disable=unused-argument  # The catalog fixes the parameters (S1 of D-1061).
        field: ObservationFieldId,
    ) -> RestrictionImpact:
        """Returns what restricting the field would change for readers and for the rule.

        Counts the answers a field already has and lists the dataset versions and the packages that
        carry it. Use-case steps: UC-43 E8.1.

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-43
                pre).
            field: An observation field with this identifier exists (UC-43 main-update.1, UC-43
                main-delete.1).

        Returns:
            Each field of the result and the data it comes from:
            answers: the answers (C112) on the field, through A82 and A80.
            dataset_versions: the names of the dataset versions that carry the field (A171, BC3
                view).
            packages: the names of the packages that carry the field as observation tags (A229, BC6
                view).
        """
        a_field = self._find_observation_field(field)
        uses = self._need(self._field_uses, "the other modules' uses of a field")
        return RestrictionImpact(
            answers=a_field.count_answers(),
            dataset_versions=uses.versions_carrying(field),
            packages=uses.packages_carrying(field),
        )

    def get_return_warning(
        self, coordinator: PersonId, target: CalibrationId | None
    ) -> ReturnWarning:
        """Returns what returning to an earlier calibration would change.

        Names the people whose values would go back if a calibration is restored, and counts the
        fields that would become or stop being Final. Use-case steps: UC-47 V5.1.

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-47
                pre).
            target: When a calibration is named, it exists (UC-47 V5.1).

        Returns:
            Each field of the result and the data it comes from:
            target: the calibration she named; empty for the starting values of the roles.
            changes: each value that would go back: the person, the value now and the value after
                (C60.value, C62).
            fields_becoming_final: the number of fields that would become Final under the earlier
                values.
            fields_stopping_being_final: the number of fields that would stop being Final.

        Raises:
            shared_kernel.errors.UnknownIdentifierError: When no counted calibration of this
                computer has the target's identifier, so the local API answers 404.
        """
        organisation = self._need(self._people, "the people view").organisation_of(coordinator)
        rule = self._find_rule_in_force(organisation)
        connection = self._own.connection
        reads = CalibrationReads(connection)
        values = CalibrationValues() if target is None else reads.values_of(target)
        if values is None:
            message = f"no calibration {target} counted on this computer"
            raise UnknownIdentifierError(message)
        learned = CheckedAnswers(connection).learn(organisation, rule.values)
        now = self._clock.now()
        changes = CalibrationEffects(connection).of_proposed(
            organisation,
            # The return saves a new calibration, so the values arrive under a new identifier.
            proposed_calibration(CalibrationId(new_record_id(now)), values, now),
            rule.values,
        )
        return ReturnWarning(
            target=target,
            changes=value_changes(
                self._values_in_use(reads, organisation),
                values,
                self._starting_values(rule, learned),
            ),
            fields_becoming_final=len(changes.becoming_final),
            fields_stopping_being_final=len(changes.leaving_final),
        )

    def get_review_progress(self, member: PersonId, assignment: AssignmentId) -> ReviewProgress:
        """Returns how many fields of the review assignment are answered and escalated.

        Use-case steps: UC-16 V6.1.

        Preconditions:
            P3: The assignment holds a review batch (UC-16 V6.1).

        Args:
            member: A person with this identifier exists in the organisation (UC-16 V6.1).
            assignment: An assignment with this identifier exists in Annotation's store and the
                person holds it (UC-16 V6.1).

        Returns:
            Each field of the result and the data it comes from:
            assignment: a.id.
            answered: the fields of the batch on which she has an answer (A93, A80, A11).
            escalated: the fields she escalated out of the batch (A93, A94, A25).
        """
        reads = ReviewReads(self._own.connection)
        reads.state_of(assignment)  # Refuses an assignment that the file does not hold (P2).
        answered, escalated = reads.progress_of(assignment, member)
        return ReviewProgress(assignment=assignment, answered=answered, escalated=escalated)

    def get_review_queue(
        self,
        coordinator: PersonId,
        scope: ConsultScope,
        reason: ReviewReason | None,
        field: ObservationFieldId | None,
    ) -> ReviewQueue:
        """Returns the review queue entries of the scope, narrowed by reason and field.

        Use-case steps: UC-52 V2.1.

        Args:
            coordinator: A person with this identifier exists in the organisation (UC-52 V2.1).
            scope: Every survey, station, deployment and prioritised set that the scope names
                exists, read through the Field register view and Annotation's store (UC-52 V2.1).
            reason: The contract states no precondition on this argument.
            field: When a field is given, an observation field with this identifier exists (UC-52
                V2.1).

        Returns:
            Each field of the result and the data it comes from:
            lines: one line per doubtful field: sequence, field, reason, how long it waited, and
                whether an open review batch holds it, or it waits on the coordinators' list (C56,
                A104, A93; D-941).
            nothing_matches: when no line matches, which narrowing leaves out the most and how many
                would match without it (UC-52 E1.1).
        """
        del coordinator  # The enforcement point checks who acts (D-190).
        consult = self._need(self._consult, "the consult reads")
        if field is not None:
            self._find_observation_field(field)
        waiting = ConsultRows(self._own.connection).waiting_queue(consult.sequences_in_scope(scope))
        on_reason = [e for e in waiting if reason is None or e.reason is reason]
        on_field = [e for e in waiting if field is None or e.field == field]
        kept = [e for e in on_reason if field is None or e.field == field]
        now = self._clock.now()
        return ReviewQueue(
            lines=tuple(
                DoubtfulFieldLine(
                    sequence_field=e.row,
                    reason=e.reason,
                    waiting_for=max(now - e.entered_at, dt.timedelta(0)),
                    holding=holding_of(
                        needs_another_expert=e.needs_another_expert,
                        in_open_review_batch=e.review_batch is not None,
                    ),
                    review_batch=e.review_batch,
                )
                for e in kept
            ),
            nothing_matches=None
            if kept
            else narrowing_of_queue(without_reason=len(on_field), without_field=len(on_reason)),
        )

    def get_review_reminder(self, coordinator: PersonId) -> ReviewReminder | None:
        """Returns the reminder that fields wait for a review batch, when it is due.

        Use-case steps: UC-06 V5.1.

        Args:
            coordinator: A person with this identifier exists in the organisation (UC-06 V5.1).

        Returns:
            Each field of the result and the data it comes from:
            fields_waiting: the doubtful fields that wait and that no open review batch holds,
                each counted once (C56.waiting, C103; UC-06 V5.1).
            longest_wait: the age of the oldest entry of those fields, now minus
                C56.enteredQueueAt.
        """
        del (
            coordinator
        )  # P1: PACHA identifies her before the call, and no read depends on who asks.
        held = {each.doubt for each in DoubtRows(self._own.connection).held()}
        waiting = _by_doubt(ConsultRows(self._own.connection).waiting_queue())
        free = [entries[0].entered_at for doubt, entries in waiting.items() if doubt not in held]
        if not free:
            return None
        longest = self._clock.now() - min(free)
        if len(free) > REVIEW_REMINDER_FIELDS or longest > REVIEW_REMINDER_AGE:
            return ReviewReminder(fields_waiting=len(free), longest_wait=longest)
        return None

    def get_room_check(self, annotator: PersonId, batch: BatchId) -> RoomCheck:
        """Tells how much room the batch's media need and how much room this computer has.

        The computer's room counts only what lies above the 2 GB it keeps free.

        Use-case steps: UC-01 E5.1.

        Effects outside PACHA's files:
            Reads the free space of this computer's disk and the floor of 2 GB that PACHA keeps free
            (UC-01 E5.1).

        Args:
            annotator: A person with this identifier exists in the organisation (UC-01 pre).
            batch: A batch with this identifier exists in Annotation's store (UC-01 E5.1).

        Returns:
            Each field of the result and the data it comes from:
            media_size: MediaView.totalSize(a_batch), in bytes (BC5 view).
            free_above_floor: the free disk space of the local store minus its 2 GB floor, in bytes;
                storage data outside the conceptual model.
            disk_name: the disk of the local store's folder: its drive on Windows, its mount point
                on macOS and Linux.
            disk_size: the total bytes of that disk.
            free_room: the free bytes of that disk.

        Raises:
            shared_kernel.errors.UnknownIdentifierError: When Annotation's store holds no batch
                with this identifier, against P2, so the local API answers 404.
        """
        a_batch = self._find_batch(batch)
        return self._check_room(annotator, a_batch.id)

    def get_rule_feasibility_warning(
        self, coordinator: PersonId, parameters: RuleParameters
    ) -> FeasibilityWarning | None:
        """Returns a warning when the parameters make some field impossible to finish.

        Warns, without blocking, when the organisation's active people can no longer meet the rule,
        and counts the fields that would wait. Use-case steps: UC-37 E4.1.

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-37
                pre).
            parameters: Every species, field and threat category proposal that the parameters name
                exists, and so does every species group that they name by its identifier (UC-37
                main.1, UC-37 V2.1). The species groups keep their rules, counted with the groups
                that the parameters leave out: each group has a name, no two groups share a name, no
                species stands in two groups, and a formed group keeps its name (C44, A67, C9 of
                D-1066).

        Returns:
            Each field of the result and the data it comes from:
            kind: whether annotators alone cannot finish fields, or a sensitive species cannot be
                finished (D-697).
            fields_waiting_for_expert: the fields that would wait for an expert.
            fields_waiting_on_coordinators_list: the fields that would wait on the coordinators'
                list «necesita otro experto o un especialista».

        Raises:
            ParameterOutsideRange: A value lies outside its range, which the vote cannot read
                (UC-37 E1, D-700).
            shared_kernel.errors.InvalidInputError: The species groups break a rule of
                SpeciesGroups, such as two groups of one name (C44, A67).
            shared_kernel.errors.UnknownIdentifierError: The parameters name a species group that
                the version in force does not hold, or place a species that the organisation does
                not have.
        """
        the_organisation = self._need(self._people, "the people view").organisation_of(coordinator)
        rule_in_force = self._find_rule_in_force(the_organisation)
        # The warning judges the values as the preview does, so a value outside its range meets
        # the preview's refusal instead of the vote's arithmetic (UC-37 E1).
        violations = self._check_ranges(parameters, rule_in_force)
        if violations:
            raise ParameterOutsideRange(describe(violations))
        self._refuse_unknown_groups(parameters, rule_in_force)
        return self._check_feasibility(parameters, rule_in_force)

    def get_rule_preview(self, coordinator: PersonId, parameters: RuleParameters) -> RulePreview:
        """Returns how many people each kind of field would need to become Final.

        The count holds under the parameters, and the result says what the parameters would change:
        fields, batches, assignments, sequences, boxes and stations.

        Use-case steps: UC-37 main.1, UC-37 V2.1.

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-37
                pre).
            parameters: Every species, field and threat category proposal that the parameters name
                exists, and so does every species group that they name by its identifier (UC-37
                main.1, UC-37 V2.1). The species groups keep their rules, counted with the groups
                that the parameters leave out: each group has a name, no two groups share a name, no
                species stands in two groups, and a formed group keeps its name (C44, A67, C9 of
                D-1066).

        Returns:
            Each field of the result and the data it comes from:
            requirements: for each case of finality, the combinations of agreeing people that make a
                field Final under the parameters (C12).
            effect: the fields that become or leave Final, the batches that need more people or hold
                more, the assignments that become Complete, the sequences that a changed species
                group or accepted rank completes or reopens, each with its batch (D-702), the boxes
                and the stations whose position changes.

        Raises:
            ParameterOutsideRange: A value lies outside the range of its parameter, or outside a
                range that another value sets (UC-37 E1, I-36, D-700).
            SensitiveSpeciesStaysSensitive: A species that the species table lists as vulnerable or
                worse is not among the sensitive species of the parameters (UC-37 E5, I-62, D-696).
            shared_kernel.errors.InvalidInputError: The species groups break a rule of
                SpeciesGroups, such as two groups of one name (C44, A67).
            shared_kernel.errors.UnknownIdentifierError: The parameters name a species group that
                the version in force does not hold, or place a species that the organisation does
                not have.
        """
        the_organisation = self._need(self._people, "the people view").organisation_of(coordinator)
        rule_in_force = self._find_rule_in_force(the_organisation)
        return self._derive_under(parameters, rule_in_force)

    def get_sequence_listing(
        self,
        coordinator: PersonId,
        scope: ConsultScope,
        filters: SequenceFilters,
        order: SequenceOrder,
    ) -> SequenceList:
        """Returns the sequences that match the filters with their counts, in the chosen order.

        Use-case steps: UC-52 main.1, UC-52 V1.3, UC-52 V4.1.

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-52
                pre, UC-52 main.1).
            scope: Every survey, station, deployment and prioritised set of the scope exists (UC-52
                main.1).
            filters: Every card, batch and person that a filter names exists (UC-52 main.1, UC-52
                E1).
            order: The contract states no precondition on this argument.

        Returns:
            Each field of the result and the data it comes from:
            match_count: the sequences that match the scope and the filters; computed (operations
                catalog, UC-52 main.1).
            with_proposals: the matching sequences that carry a proposal (C113, A80).
            in_open_batch: the matching sequences that an open annotation batch holds (C54.held,
                A232); computed (operations catalog, UC-52 main.1).
            with_doubtful_fields: the matching sequences with a doubtful field in the review queue
                (C56, A104); computed (operations catalog, UC-52 main.1).
            current_model_untested: the current model's untested mark (C13.untested, BC3 view;
                D-851).
            lines: one SequenceLine for each matching sequence, in the order asked: code, station,
                camera, time and media from the BC5 view; best proposal, field states, open batch
                and doubtful fields from own store (C51, C54, C56, C113).
            nothing_matches: when nothing matches: the filter that leaves out the most sequences and
                the count without it; computed (operations catalog, UC-52 main.1).
        """
        consult = self._need(self._consult, "the consult reads")
        refuse_unjudgeable_filters(filters.partition_filters)
        refuse_filters_the_listing_lacks(filters.partition_filters)
        if filters.batch is not None:
            self._refuse_unknown_batch(filters.batch)
        if filters.answered_by is not None:
            self._need(self._people, "the people view").get_person(filters.answered_by)
        everything = self._list_sequences(consult.sequences_in_scope(scope), coordinator)
        matching = [listed for listed in everything if matches_filters(filters, listed)]
        return SequenceList(
            match_count=len(matching),
            with_proposals=sum(1 for each in matching if each.best_proposal is not None),
            in_open_batch=sum(1 for each in matching if each.open_batch is not None),
            with_doubtful_fields=sum(1 for each in matching if each.doubtful_fields),
            current_model_untested=consult.current_is_untested(),
            lines=tuple(_line_of(each) for each in listing_in_order(order, matching)),
            nothing_matches=None if matching else most_restrictive(everything, filters),
        )

    def get_sequence_ranking(  # pylint: disable=too-many-locals  # One ranking: models, scope, sets.
        self,
        expert: PersonId,
        scope: PrioritisationScope,
        size: int,
        criterion: RankingCriterion | None,
        *,
        with_proposals_only: bool,
    ) -> SequenceRanking:
        """Returns the ranked unannotated sequences of the scope and the set of the requested size.

        The rank measures how much the current species model would learn from each sequence.

        Use-case steps: UC-20 main.1, UC-20 V1.1, UC-20 E3.2.

        Args:
            expert: A person with this identifier exists in the organisation (UC-20 pre, UC-20
                main.1).
            scope: Every survey, station and deployment that the scope names exists, read through
                the Field register view (UC-20 main.1, UC-20 V1.1).
            size: The size is at least 1 (UC-20 E7).
            criterion: When a criterion names a deployment, that deployment exists (UC-20 V1.1).
            with_proposals_only: The contract states no precondition on this argument.

        Returns:
            Each field of the result and the data it comes from:
            model: the current species model, marked without trial when it is an untested public
                model, through the Models view (BC3, D-851).
            comparison_model: the comparison model when one is set, through the Models view (BC3).
            detection_threshold: the usual detection threshold the expert set for the current
                detector, 0.2 by default (BC3; D-965).
            ranked: the unannotated sequences that PACHA can rank, each with its proposals,
                probability and rank; the Models view gives the scores (BC3), Annotation leaves out
                the answered ones (C51.state).
            proposed_set: the first sequences of the ranking up to the size she asked for.

        Raises:
            NoCurrentSpeciesModel: No species model is current (UC-20 E1, UC-26).
            NothingToPrioritise: The scope holds no unannotated sequence (UC-20 E2).
            SequencesLackResults: Some sequences of the scope have no stored result of the current
                models, and with_proposals_only is false (UC-20 E3).
            shared_kernel.errors.InvalidInputError: The size is under 1, which breaks P3; the
                screen refuses it first (UC-20 E7.1).
        """
        # The expert is identified before the use case starts (P1, UC-20 pre), so the ranking reads
        # nothing of her; the screen shows the same ranking to every expert (UC-20 main.1).
        del expert
        if size < 1:
            message = "a ranking proposes at least one sequence"
            raise InvalidInputError(_SIZE_INPUT, message)
        models = self._need(self._models, "the models view")
        current = models.current_species_model()
        if current is None:
            message = "no species model is current, so nothing ranks the sequences (UC-20 E1)"
            raise NoCurrentSpeciesModel(message)
        unannotated = prioritising.unannotated_among(
            self._own.connection, self._reads.sequences_prioritised(scope)
        )
        if not unannotated:
            message = "the scope holds no unannotated sequence (UC-20 E2)"
            raise NothingToPrioritise(message)
        rankable = self._need(self._media, "the media view").rankable(sorted(unannotated, key=str))
        scored = models.ranking_scores(
            sorted(rankable, key=str), criterion, with_proposals_only=with_proposals_only
        )
        # A sequence that the view leaves out has no stored result of the current models. Asked
        # for every sequence, the ranking refuses and names the counts, and the screen then asks
        # again for the sequences with proposals alone (UC-20 E3.1, E3.2; D-833).
        lacking = rankable - {each.sequence for each in scored}
        if lacking and not with_proposals_only:
            message = f"{len(lacking)} of {len(rankable)} sequences have no stored result"
            raise SequencesLackResults(message)
        ranked = tuple(sorted(scored, key=lambda each: each.rank))
        comparison = models.comparison_model()
        # D-965 makes the threshold a setting of each detector, so the species model carries none
        # and the current detector's threshold is the one that the screen shows.
        threshold = models.usual_detection_threshold()
        return SequenceRanking(
            model=models.summary(current.model),
            comparison_model=None if comparison is None else models.summary(comparison.model),
            detection_threshold=(
                prioritising.DEFAULT_DETECTION_THRESHOLD if threshold is None else threshold
            ),
            ranked=ranked,
            proposed_set=tuple(each.sequence for each in ranked[:size]),
        )

    def get_sequence_view(self, coordinator: PersonId, sequence: SequenceId) -> SequenceView:
        """Returns one sequence with its media, proposals, fields, batches and history.

        Use-case steps: UC-52 main.3, UC-52 V5.1.

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-52
                pre, UC-52 main.3).
            sequence: A sequence with this identifier exists (UC-52 main.3, UC-52 V5.1).

        Returns:
            Each field of the result and the data it comes from:
            sequence: sequence.
            code: the code the Media module keeps for the sequence (BC5 view).
            media: each medium with its file state, the boxes and tracks on it and the reason an
                erased file was erased (C5.fileState, C5.fileStateReason, A14, A59; BC5 view).
            deployment: the deployment of the sequence, with station, camera, locality, habitat,
                height and coordinates (A4; Field register view).
            proposals: the model, value and confidence of each proposal on a field of the sequence
                (C113, A80).
            fields: one FieldView for each field of the sequence: state, answer count, whether the
                answers agree, reasons and whether it is restricted; the answers only when a
                coordinator who is also an expert opens that field (C51, A80, C41.readers; D-744;
                operations catalog, UC-52 main.3).
            batches: each batch that held the sequence and whether it holds it now (C54.held, A232).
            doubtful_fields: each doubtful field of the sequence with its reason (C56, A104).
            history: the events of the sequence: camera, card import, model run, batch entry,
                answers (C110, C18, C54, C10).
            no_proposals_reason: why the current model gave no proposal: the import came before the
                automatic run, the run has not finished, it was cancelled, or a new current model
                waits (A140; computed).
            media_unavailable: whether the media can be fetched from this computer or the cloud
                store; storage state outside the conceptual model (operations catalog, UC-52
                main.3).
            current_model_untested: the current model's untested mark (C13.untested, BC3 view;
                D-851).
        """
        consult = self._need(self._consult, "the consult reads")
        roles = self._need(self._people, "the people view").get_person(coordinator).roles_in_force
        description = consult.describe({sequence})[sequence]
        reads = ConsultRows(self._own.connection)
        fields = reads.fields_of({sequence})
        answers = reads.answers_of({sequence})
        proposals = reads.proposals_of({sequence})
        # The reason for no proposal speaks of what this reader sees, so another person's
        # recompute neither shows nor explains the empty place (UC-02 V16.2, D-835).
        shown = self._proposals_shown_to(coordinator, proposals)
        queue = reads.waiting_queue({sequence})
        memberships = reads.memberships_of({sequence})
        names = reads.value_names(
            {p.value for p in proposals if p.value is not None}
            | {value for answer in answers for value in answer.values}
        )
        views = field_views(
            fields,
            answers,
            queue,
            names,
            reads.readers_of({row.field for row in fields}),
            reader_is_expert=Role.EXPERT in roles,
            still_to_answer=sequence in self._still_to_answer(coordinator, roles),
            coordinator=coordinator,
        )
        return SequenceView(
            sequence=sequence,
            code=description.code,
            media=_media_records(
                description,
                reads.boxes_of(sequence, self._hidden_boxes(sequence, coordinator).boxes),
            ),
            deployment=consult.place_of(description.deployment),
            proposals=tuple(proposal_summaries(shown, names)),
            fields=views,
            batches=holdings_of(memberships),
            doubtful_fields=doubts_of(queue),
            history=history_of(
                description, memberships, answers, proposals, fields_with_authors(views)
            ),
            no_proposals_reason=None
            if shown
            else why_no_proposals(
                consult.runs_over(sequence),
                a_run_follows_an_import=consult.a_run_follows_an_import(),
            ),
            # The module cannot tell whether the cloud store answers, so a sequence counts as
            # unavailable while this computer lacks a file that can still come (UC-52 E3, D-956,
            # D-968).
            media_unavailable=not self._need(self._media, "the media view").holds_here(sequence),
            current_model_untested=consult.current_is_untested(),
        )

    def get_space_freed(self, annotator: PersonId, assignment: AssignmentId) -> int:
        """Returns the disk space, in bytes, that this computer frees when the assignment ends.

        Use-case steps: UC-02 V12.3.

        Args:
            annotator: A person with this identifier exists in the organisation (UC-02 pre).
            assignment: An assignment with this identifier exists in Annotation's store (UC-02
                V12.3).
        """
        del annotator  # The local API lets only the holder ask (D-190).
        a_assignment = self._find_assignment(assignment)
        return self._need(self._media, "the media view").local_size(a_assignment.batch)

    def get_species_threat(self, coordinator: PersonId, species: SpeciesId) -> SpeciesThreat:
        """Returns the threat categories of a species and the proposals about it.

        The categories come from the IUCN list and the national list, and the result says whether
        the species is sensitive. Use-case steps: UC-37 E5.1.

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-37
                pre).
            species: A species with this identifier exists (UC-37 E5).

        Returns:
            Each field of the result and the data it comes from:
            species: the species she asked about.
            iucn: its IUCN category in rule_in_force (C91.iucnCategory).
            national: its national category in rule_in_force (C91.nationalCategory).
            sensitive: a_species.sensitive (C43.sensitive, derived).
        """
        the_organisation = self._need(self._people, "the people view").organisation_of(coordinator)
        rule_in_force = self._find_rule_in_force(the_organisation)
        # The categories belong to the version in force (C91), and the species row keeps the
        # sensitive mark of that version (D-696), so the two give the answer together.
        row = self._own.connection.execute(
            "SELECT sensitive FROM species WHERE id = ?", (str(species),)
        ).fetchone()
        if row is None:
            message = f"the species {species} is not on this computer"
            raise UnknownIdentifierError(message)
        setting = next(
            (each for each in rule_in_force.settings.species if each.species == species), None
        )
        return SpeciesThreat(
            species=species,
            iucn=None if setting is None else setting.iucn,
            national=None if setting is None else setting.national,
            sensitive=bool(row[0]),
        )

    def get_take_result(self, holder: PersonId, batch: BatchId) -> TakeResult:
        """Returns whether the person's take of the batch counted, or why it did not.

        Use-case steps: UC-01 main.4, UC-01 V1.4, UC-01 E9.2.

        Preconditions:
            P3: The person took the batch on this computer, so a take record of hers exists to look
                up (UC-01 main.4, UC-01 E8, UC-01 E9).

        Args:
            holder: A person with this identifier exists in the organisation (UC-01 pre).
            batch: A batch with this identifier exists in Annotation's store (UC-01 main.3, UC-01
                V1.3).

        Raises:
            shared_kernel.errors.UnknownIdentifierError: When Annotation's store holds no batch
                with this identifier, against P2, so the local API answers 404.
        """
        self._refuse_unknown_batch(batch)
        # The author's computer keeps her take as rows at once; the rows take the arrival when the
        # record reaches the cloud store and counts, and they leave when another take filled the
        # last place first (UC-01 main.4, E8, E9; D-370). Step 3 has just written the take, Issued,
        # so only her newest unfinished assignment of the batch answers. An older one that she
        # completed or handed back says nothing of the new take: after a coordinator discards her
        # counts, she may take the batch again (UC-01 main, D-521).
        row = self._own.connection.execute(
            "SELECT b.covered_sequences FROM batch_assignment b JOIN assignment a ON a.id = b.id"
            " WHERE a.holder = ? AND b.batch = ? AND a.state IN (?, ?)"
            " ORDER BY a.issued_at DESC, a.id DESC LIMIT 1",
            (
                str(holder),
                str(batch),
                AssignmentState.ISSUED.value,
                AssignmentState.BEING_WORKED.value,
            ),
        ).fetchone()
        if row is None:
            return TakeResult.ANOTHER_TAKE_CAME_FIRST
        _, arrival = BatchAssignment.read_column(str(row[0]))
        return TakeResult.NEVER_REACHED_CLOUD_STORE if arrival is None else TakeResult.COUNTED

    def get_track_answered_with_individual(
        self, member: PersonId, track: TrackId, individual: IndividualId
    ) -> TrackId | None:
        """Returns the other track of the same sequence where the person named the individual.

        Use-case steps: UC-48 E4.1.

        Args:
            member: A person with this identifier exists in the organisation (UC-48 E4.1).
            track: A track with this identifier exists in Annotation's store (UC-48 E4.1).
            individual: An individual with this identifier exists in Annotation's store (UC-48
                E4.1).

        Returns:
            Each field of the result and the data it comes from:
            result: the identifier of the other track that her own answers give the individual (A83,
                A87); only her own answers are read, since the earlier answers stay hidden (UC-48
                E4.1; D-274).

        Raises:
            shared_kernel.errors.UnknownIdentifierError: The file holds no such track, which breaks
                P2.
        """
        reads = IdentifyingReads(self._own.connection)
        sequence = reads.sequence_of(track)
        if sequence is None:
            message = f"no track {track} exists"
            raise UnknownIdentifierError(message)
        found = reads.answer_naming_on_other_track(
            member, individual, sequence=sequence, track=track
        )
        return None if found is None else found[1]

    def get_validation_report(self, coordinator: PersonId) -> ValidationReport:
        """Returns the validation report on the sequences that experts checked at random.

        The report gives the accuracy of the rule in use, plain majority, MACE and the hierarchical
        Dawid-Skene model, with the experts' own agreement.

        PACHA replays the sequences under each method, and the report adds the detector's misses.
        Use-case steps: UC-47 V2.1.

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-47
                pre).

        Returns:
            Each field of the result and the data it comes from:
            sequences: the number of sequences that experts checked at random (A81, A80).
            below_validation_size: whether that number is below the minimum for a validation.
            methods: the figures of the rule in use, plain majority, MACE and the hierarchical
                Dawid-Skene model.
            months: the accuracy by month.
            expert_agreement: each expert's agreement where experts answered blind.
            confirmation_by_kind: how often experts confirm answers that accepted a proposal and
                answers where people chose the species.
            detector_misses: the sequences with an animal that the detector found nothing in, by day
                and by night.
            strict_rule_fields: the fields that would go to the experts under the strict rule.
        """
        organisation = self._need(self._people, "the people view").organisation_of(coordinator)
        threshold = self._need(self._models, "the models view").usual_detection_threshold()
        return ValidationReports(
            self._own.connection,
            self._need(self._reads, "the partition reads").facts_of,
            prioritising.DEFAULT_DETECTION_THRESHOLD if threshold is None else threshold,
        ).report(organisation)

    def get_value_change_result(
        self, member: PersonId, field: ObservationFieldId
    ) -> ValueChangeResult:
        """Returns the values that replaced others and the answers that moved.

        A split or a merge of values retired the replaced ones. Use-case steps: UC-43 V3.2.

        Preconditions:
            P3: She saved a split or a merge on the field (UC-43 V3.2).

        Args:
            member: A person with this identifier exists and holds the expert or coordinator role
                (UC-43 pre).
            field: An observation field with this identifier exists (UC-43 main-update.1, UC-43
                main-delete.1).

        Returns:
            Each field of the result and the data it comes from:
            old_values: the retired values of the change (A198, C42.retired), each as a
                FieldValueView.
            new_values: the values that replace them (A198), each as a FieldValueView.

        Raises:
            shared_kernel.errors.InvalidInputError: The field's mark does not admit her (D-955).
            shared_kernel.errors.UnknownIdentifierError: She split or merged nothing on the field
                since this core started.
        """
        a_field = self._find_observation_field(field)
        self._refuse_hidden(member, a_field)
        change = self._find_last_change(member, field)
        around = self._surroundings_of(a_field)
        return change.summarise(
            {
                each.id: each.to_view(
                    earlier_names=around.earlier_names.get(each.id, ()),
                    scientific_name=around.scientific_names.get(each.id),
                )
                for each in a_field.values
            }
        )

    def get_value_import_result(
        self, member: PersonId, field: ObservationFieldId
    ) -> ValueImportResult:
        """Returns which table rows became values and which were skipped.

        Shows the values that the last list or table added, those refused as already in use, and the
        threat categories that PACHA proposes to the coordinators. Use-case steps: UC-43 V2.2.

        Preconditions:
            P3: She added a list or a table to the field (UC-43 V2.2).

        Args:
            member: A person with this identifier exists and holds the expert or coordinator role
                (UC-43 pre).
            field: An observation field with this identifier exists (UC-43 main-update.1, UC-43
                main-delete.1).

        Returns:
            Each field of the result and the data it comes from:
            added: the names of the values the import added (C42.name).
            refused: the names of the rows refused because a value or field already holds the name
                (UC-43 E1.2).
            threat_proposals: the threat categories proposed for the species added (C45, A69), with
                the scientific name (C43.scientificName).

        Raises:
            shared_kernel.errors.InvalidInputError: The field's mark does not admit her (D-955).
            shared_kernel.errors.UnknownIdentifierError: She added no list or table to the field
                since this core started.
        """
        a_field = self._find_observation_field(field)
        self._refuse_hidden(member, a_field)
        an_import = self._find_last_import(member, field)
        return an_import.summarise(
            {each.id: each.name.original for each in a_field.values},
            FieldQueryReads(self._own.connection).threat_proposals(an_import.proposals),
        )

    def get_what_to_start(self, member: PersonId) -> WhatToStart:
        """Returns the batches on offer and the one PACHA recommends.

        Use-case steps: UC-51 V4.1.

        Args:
            member: A person with this identifier exists in the organisation (UC-51 V4.1).

        Returns:
            Each field of the result and the data it comes from:
            batches_on_offer: the batches she may take now (C7, onOffer; UC-01 main.2).
            recommended: the batch on offer that holds the best-ranked sequences (UC-51 V4; D-414).
        """
        annotation = self._find_offered_batches(member, BatchKind.ANNOTATION)
        review = self._find_offered_batches(member, BatchKind.REVIEW)
        # A review batch has no priority, so it counts as on offer and is never the one PACHA
        # recommends; the recommendation follows UC-01 for the annotation batches (D-414).
        times = self._sequence_times(member)
        picked = recommend(
            [self._summarise_offer(b, member, times).candidate for b in annotation],
            self._kind_scores(member),
        )
        return WhatToStart(
            batches_on_offer=len(annotation) + len(review),
            recommended=None if picked is None else picked.batch,
        )

    def give_back_field(
        self, specialist: PersonId, field_of_a_sequence: FieldOfASequenceId, reason: str
    ) -> None:
        """Returns a field escalated to the specialist to the review queue, with her reason.

        PACHA counts no vote of hers on the field.

        Use-case steps: UC-19 E8.1.

        Preconditions:
            P3: She holds the specialist role (UC-19 E8.1, UC-19 QA-5).

        Postconditions:
            Q1: A new give-back exists.
            Q2: The give-back returns a field of her escalation.
            Q3: The give-back returns that field.
            Q4: The give-back records when she gave the field back.
            Q5: The give-back keeps her reason, which the expert who escalated reads.

        Arrival:
            The give-back counts only when its record reaches the cloud store; the field returns to
            the review queue at once for the coordinator's next review batch, and the escalation
            closes as Handed back when she gave back every field, otherwise as Complete once no
            field is left (UC-19 E8.2; C8.state).

        Records:
            GiveBack (D-265, D-580).

        Args:
            specialist: A person with this identifier exists in the organisation (UC-19 E8.1).
            field_of_a_sequence: A field of a sequence with this identifier exists in Annotation's
                store (UC-19 E8.1).
            reason: The contract states no precondition on this argument.

        Raises:
            FieldNoLongerHeld: The escalation no longer holds the field for her: it was closed, the
                time limit passed, or the field became Final or stopped being doubtful (UC-19 E5,
                UC-19 E7, UC-19 E10).
        """
        # The reads follow messages 2 and 3 of the sequence diagram. A field that her escalation no
        # longer holds writes nothing (UC-19 E4, X1).
        field_of_a_sequence = self._field_on_the_animal(field_of_a_sequence)
        her_escalation = self._find_escalation_holding(specialist, field_of_a_sequence)
        if her_escalation is None:
            message = f"person {specialist} holds no escalation of field {field_of_a_sequence}"
            raise FieldNoLongerHeld(message)
        made_at = self._clock.now()
        given_back = her_escalation.give_back(field_of_a_sequence, reason, given_back_at=made_at)
        named = self._field_named_by_escalation(her_escalation.id, field_of_a_sequence)
        self._outbox.append(self._own_record(replace(given_back, field=named), specialist, made_at))

    def give_stretch(
        self,
        annotator: PersonId,
        sequence: SequenceId,
        stretch: TrackStretch,
        receiving_track: TrackId | None,
    ) -> None:
        """Moves a stretch of one track to another track, or to a new one when none is named.

        Use-case steps: UC-02 V7.3.

        Preconditions:
            P3: She holds an assignment on a batch that holds the sequence (UC-02 pre).

        Postconditions:
            Q1: If no track is named, so the box or the stretch starts a new animal: a new track
                exists for the new animal.
            Q2: If no track is named, so the box or the stretch starts a new animal: the track
                belongs to the sequence.
            Q3: If no track is named, so the box or the stretch starts a new animal: the track takes
                the next number of the sequence, counted after the link exists (Object-Oriented
                Analysis and Design for Information Systems, §12.6.7, p. 237).
            Q4: If no track is named, so the box or the stretch starts a new animal: the annotator
                made the track.
            Q5: If no track is named, so the box or the stretch starts a new animal: a field of the
                sequence exists for the new track.
            Q6: If no track is named, so the box or the stretch starts a new animal: the field
                belongs to the sequence.
            Q7: If no track is named, so the box or the stretch starts a new animal: the field is
                the «Tipo de observación» field.
            Q8: If no track is named, so the box or the stretch starts a new animal: the field is
                the field of the new track.
            Q9: If she has no current answer on the «Tipo de observación» field of the track yet:
                her answer on the track exists; she gives its value later.
            Q10: If she has no current answer on the «Tipo de observación» field of the track yet:
                she is its author.
            Q11: If she has no current answer on the «Tipo de observación» field of the track yet:
                the answer is on the field of the track.
            Q12: If she has no current answer on the «Tipo de observación» field of the track yet:
                the answer came through her assignment (I-19).
            Q13: If she has no current answer on the «Tipo de observación» field of the track yet:
                the answer records when it was made.
            Q14: For each of her boxes of the stretch: her boxes of the stretch move to her answer
                on the receiving track; they keep their place and their kind (UC-02 V7.4).

        Arrival:
            The record counts only when it arrives while her assignment is open, as her answers do;
            otherwise it stays in the history (UC-02 E4, E9, E13; D-370).

        Records:
            Track (D-265, D-580).
            FieldOfASequence (D-265, D-580).
            Answer (D-265, D-580).
            BoundingBox (D-265, D-580).

        Args:
            annotator: A person with this identifier exists and holds the annotator role (UC-02
                pre).
            sequence: A sequence with this identifier exists (UC-02 V7.3).
            stretch: The track it names is a track of the sequence (UC-02 V7.3).
            receiving_track: A receiving track, if named, is another track of the sequence (UC-02
                V7.3).

        Raises:
            AssignmentNoLongerOpen: Her assignment was replaced, cancelled or handed back from
                another computer, or its batch was cancelled, while she worked (UC-02 E4, UC-02 E9,
                UC-02 E13).
            SequenceNoLongerInBatch: A coordinator freed the sequence from the batch while she
                worked (UC-02 E10, UC-06 V8).
            FrameAlreadyBoxed: The receiving animal already holds her box on a frame of a box
                that the act would move (UC-02 V7.4, D-440).
        """
        a_assignment = self._working_assignment(annotator, sequence)
        type_field = self._find_type_field()
        a_track = self._need_track(sequence, stretch.track)
        made_at = self._clock.now()
        records: list[Record] = []
        receiving: Track | None = None
        if receiving_track is None:
            # A stretch given to no animal makes a new one, which has no label until she chooses
            # one (UC-02 V7.4).
            new_track = Track.create(
                sequence,
                self._count_tracks(sequence) + 1,
                TrackOrigin.DRAWN,
                made_at=made_at,
            )
            a_field = new_track.add_field(sequence, self._answer_rules(type_field))
            records.extend(
                (
                    self._own_record(new_track, annotator, made_at),
                    self._field_record(a_field, annotator, made_at),
                )
            )
        else:
            receiving_track = track_counted_on(self._own.connection, receiving_track)
            _refuse_same_track(a_track.id, receiving_track)
            a_field = self._need_type_field_on(sequence, receiving_track, type_field)
            receiving = self._need_track(sequence, receiving_track)
        her_answer = self._find_her_answer(annotator, a_field.id)
        if her_answer is None:
            her_answer = a_field.open_answer(annotator, a_assignment, made_at=made_at)
            records.append(self._own_record(her_answer, annotator, made_at))
        moved = a_track.move_boxes(annotator, stretch, her_answer, made_at=made_at)
        if receiving is not None:
            _refuse_boxed_frames(receiving, annotator, moved)
        records.extend(self._box_record(box, annotator, made_at) for box in moved)
        if moved:
            # Only a give that moves her boxes can leave the animal without them. She may label
            # an animal that holds none of her boxes (UC-02 main.3), and a stretch of it takes
            # nothing of hers away, so her label stays (UC-02 V7.4, D-440).
            records.extend(
                self._removal_records(
                    self._end_animal_left_without_boxes(annotator, a_assignment, a_track, moved),
                    annotator,
                    made_at,
                )
            )
        self._append_on_her_tracks(annotator, records)

    def hand_back_assignment(
        self, holder: PersonId, assignment: AssignmentId, reason: HandBackReason, note: str | None
    ) -> None:
        """Hands the assignment back for the given reason and closes it.

        Use-case steps: UC-05 main.3.

        Preconditions:
            P3: She holds the assignment (UC-05 pre).
            P4: A hand-back for another reason comes with a note (UC-05 E3, I-53).

        Postconditions:
            Q1: A new hand-back exists.
            Q2: The hand-back closes her assignment.
            Q3: The hand-back records when it closed the assignment.
            Q4: The hand-back carries her reason.
            Q5: If she wrote a note: the hand-back carries her note.

        Arrival:
            The hand-back counts only when its record reaches the cloud store before the assignment
            closes another way; otherwise it stays in the history, not counted (UC-05 E2.1; D-370).

        Records:
            HandBack (D-265, D-580).

        Args:
            holder: A person with this identifier exists in the organisation (UC-05 pre).
            assignment: An assignment with this identifier exists in Annotation's store (UC-05
                main.3).
            reason: The contract states no precondition on this argument.
            note: The contract states no precondition on this argument.

        Raises:
            AssignmentNoLongerOpen: Her assignment is Reassigned, Handed back or Cancelled, or its
                batch is Cancelled (UC-05 E2).
        """
        # An unknown assignment breaks P2 and raises UnknownIdentifierError, which the local API
        # answers as an unknown identifier. The hand-back's constructor refuses another reason
        # without its note (P4).
        a_assignment = self._find_assignment(assignment)
        _refuse_another_holder(a_assignment, holder)
        if not a_assignment.is_open():
            message = (
                f"assignment {assignment} is {a_assignment.state.value}"
                f"{', and its batch is cancelled' if a_assignment.batch_cancelled else ''}"
            )
            raise AssignmentNoLongerOpen(message)
        made_at = self._clock.now()
        closing = a_assignment.hand_back(reason, note, made_at)
        self._outbox.append(
            self._record_of(closing.record_type, closing.body(), holder, made_at, closing.id)
        )

    def hand_back_overdue_assignments(self, now: dt.datetime) -> None:
        """Hands back every assignment whose time limit has passed at the given moment.

        A batch assignment and a specialist's escalation have a time limit (D-270, D-511).

        Use-case steps: UC-05 V4.1, UC-19 E5.1.

        Preconditions:
            P1: The moment given is the trusted clock's time (UC-05 V4.1, D-371).

        Postconditions:
            Q1: For each assignment whose time limit has passed (UC-05 V4.1): a new hand-back
                exists.
            Q2: For each overdue assignment: the hand-back closes that assignment.
            Q3: For each overdue assignment: the hand-back records when it closed the assignment.
            Q4: For each overdue assignment: the hand-back carries the reason that her time ran out.

        Arrival:
            Each hand-back counts when its record reaches the cloud store while the assignment is
            still open (D-370).

        Records:
            HandBack (D-265, D-580, D-511).

        Args:
            now: The contract states no precondition on this argument.
        """
        # The records carry the person whose key signs them on this computer, since the arrival
        # check refuses a record whose author does not hold the key that signed its file (D-580).
        # Until her key's registration arrives, no record of hers could count, so none is written.
        author = self._need(self._people, "the people view").person_of(self._key)
        if author is None:
            return
        closings = [
            a_overdue.hand_back_overdue(now)
            for a_overdue in sorted(self._find_overdue_assignments(now), key=lambda a: str(a.id))
        ]
        if closings:
            self._outbox.append(
                *(
                    self._record_of(closing.record_type, closing.body(), author, now, closing.id)
                    for closing in closings
                )
            )

    def join_tracks(
        self, annotator: PersonId, sequence: SequenceId, first_track: TrackId, second_track: TrackId
    ) -> None:
        """Joins two tracks of the sequence into one animal.

        Use-case steps: UC-02 V7.3.

        Preconditions:
            P3: She holds an assignment on a batch that holds the sequence (UC-02 pre).

        Postconditions:
            Q1: If she has no current answer on the «Tipo de observación» field of the first track
                yet: her answer on the first track exists; she gives its value later.
            Q2: If she has no current answer on the «Tipo de observación» field of the first track
                yet: she is its author.
            Q3: If she has no current answer on the «Tipo de observación» field of the first track
                yet: the answer is on the field of the first track.
            Q4: If she has no current answer on the «Tipo de observación» field of the first track
                yet: the answer came through her assignment (I-19).
            Q5: If she has no current answer on the «Tipo de observación» field of the first track
                yet: the answer records when it was made.
            Q6: For each of her boxes of the second track: her boxes of the second track move to her
                answer on the first track; they keep their place and their kind (UC-02 V7.4).

        Arrival:
            The record counts only when it arrives while her assignment is open, as her answers do;
            otherwise it stays in the history (UC-02 E4, E9, E13; D-370).

        Records:
            Answer (D-265, D-580).
            BoundingBox (D-265, D-580).

        Args:
            annotator: A person with this identifier exists and holds the annotator role (UC-02
                pre).
            sequence: A sequence with this identifier exists (UC-02 V7.3).
            first_track: The track is a track of the sequence (UC-02 V7.3).
            second_track: The track is another track of the sequence (UC-02 V7.3).

        Raises:
            AssignmentNoLongerOpen: Her assignment was replaced, cancelled or handed back from
                another computer, or its batch was cancelled, while she worked (UC-02 E4, UC-02 E9,
                UC-02 E13).
            SequenceNoLongerInBatch: A coordinator freed the sequence from the batch while she
                worked (UC-02 E10, UC-06 V8).
            FrameAlreadyBoxed: Her boxes on the two tracks share a frame (UC-02 V7.4, D-440).
        """
        a_assignment = self._working_assignment(annotator, sequence)
        type_field = self._find_type_field()
        first_track = track_counted_on(self._own.connection, first_track)
        second_track = track_counted_on(self._own.connection, second_track)
        _refuse_same_track(first_track, second_track)
        a_first_field = self._need_type_field_on(sequence, first_track, type_field)
        a_first = self._need_track(sequence, first_track)
        a_second = self._need_track(sequence, second_track)
        _refuse_boxed_frames(a_first, annotator, a_second.boxes_of(annotator))
        made_at = self._clock.now()
        records, passed = self._pass_label(annotator, a_assignment, a_first, a_second, made_at)
        # Her existing answer keeps the boxes, as Q6 says; her label of the second animal, when
        # it passes, holds them only where she has no answer on the first track yet (D-442).
        her_first_answer = self._find_her_answer(annotator, a_first_field.id) or passed.get(
            type_field
        )
        if her_first_answer is None:
            her_first_answer = a_first_field.open_answer(annotator, a_assignment, made_at=made_at)
            records.append(self._own_record(her_first_answer, annotator, made_at))
        moved = a_second.move_boxes(annotator, None, her_first_answer, made_at=made_at)
        records.extend(self._box_record(box, annotator, made_at) for box in moved)
        records.extend(
            self._removal_records(
                self._end_animal_left_without_boxes(annotator, a_assignment, a_second, moved),
                annotator,
                made_at,
            )
        )
        self._append_on_her_tracks(annotator, records)

    def keep_partial_answer(
        self,
        annotator: PersonId,
        assignment: AssignmentId,
        sequence: SequenceId,
        partial_answer: SequenceAnswer,
    ) -> None:
        """Keeps the annotator's unsaved answer on the open sequence, in place of the earlier one.

        The work stays on her computer, so an interruption loses at most her last change. Use-case
        steps: UC-02 E2.1.

        Preconditions:
            P5: She holds the assignment (UC-02 pre).

        Effects outside PACHA's files:
            Keeps her answers so far on this computer, in place of the earlier ones on the sequence,
            without saving them as her answer and without setting the sequence aside (UC-02 E2.1,
            D-577, D-1050).

        Args:
            annotator: A person with this identifier exists in the organisation (UC-02 pre).
            assignment: An assignment with this identifier exists in Annotation's store (UC-02
                E2.1).
            sequence: A sequence with this identifier exists, read through the Media view (UC-02
                E2.1).
            partial_answer: Every track, field and value that the partial answer names exists, and
                every track belongs to the sequence (UC-02 E2.1). Its time_on_screen is the time
                that the sequence was on her screen so far, which excludes an interruption.

        Raises:
            AssignmentNoLongerOpen: Her assignment is Reassigned, Handed back or Cancelled, or its
                batch is Cancelled (UC-02 E4, UC-02 E9, UC-02 E13).
        """
        _refuse_answer_of_another_sequence(partial_answer, sequence)
        _refuse_closed_assignment(self._find_assignment(assignment))
        # An answer becomes a record only when she saves it, so the command writes none, not even
        # the opening of her assignment, which her first save or set-aside records (D-1050).
        self._work.keep_open_answers(annotator, assignment, partial_answer, self._clock.now())

    def keep_partial_work(
        self, member: PersonId, field_of_a_sequence: FieldOfASequenceId, work: UnsavedWork
    ) -> None:
        """Keeps a reviewer's unsaved work on the open field, in place of the earlier work.

        The work stays on her computer, so an interruption loses at most her last change. Use-case
        steps: UC-16 E3.1.

        Preconditions:
            P4: She holds the field through an assignment of hers: a review batch or an escalation
                (UC-16 pre, UC-16 E3.1).

        Effects outside PACHA's files:
            Keeps her boxes and her chosen value on this computer, in place of the earlier work on
            the field, without saving them as her answer and without setting the field aside.
            Nothing leaves the computer (UC-16 E3, D-455, D-577, D-1114).

        Args:
            member: A person with this identifier exists in the organisation (UC-16 pre).
            field_of_a_sequence: A field of a sequence with this identifier exists in Annotation's
                store (UC-16 E3.1).
            work: Every track, box and value that the unsaved work names exists, and every track
                belongs to the field's sequence (UC-16 E3.1).

        Raises:
            AssignmentNoLongerOpen: The review batch or the escalation that held the field for her
                was closed while she worked (UC-16 E8).
        """
        her_open = self._hold_to_work(member, field_of_a_sequence, work)
        # An answer becomes a record only when she saves it, so the command writes none, not even
        # the opening of her assignment, which her first save or set-aside records (D-1050).
        self._work.keep_open_work(
            member,
            field_of_a_sequence,
            work,
            assignment=her_open.id,
            changed_at=self._clock.now(),
        )

    def lift_field_restriction(self, coordinator: PersonId, field: ObservationFieldId) -> None:
        """Lifts the restriction of a field so that every member reads it.

        Use-case steps: UC-43 V7.3.

        Preconditions:
            P3: The field is restricted (UC-43 V7.1).

        Postconditions:
            Q1: The field is readable by every member again.

        Arrival:
            The lift counts once it arrives; the answers move to the shared folder (UC-43 V7.2,
            V7.4; D-955).

        Records:
            ObservationField (D-265, D-580).

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-43
                pre).
            field: An observation field with this identifier exists (UC-43 main-update.1, UC-43
                main-delete.1).

        A call that comes round the screen is refused as an invalid input when the field is not
        restricted.
        """
        a_field = self._find_observation_field(field)
        refuse_lifting(a_field)
        now = self._clock.now()
        lifted = a_field.change_readers(FieldReaders.EVERY_MEMBER, made_at=now)
        self._outbox.append(self._version_record(lifted, coordinator, now))
        self._note_own_version(coordinator, a_field, lifted.record)

    def lift_not_public_mark(self, coordinator: PersonId, medium: MediaId) -> None:
        """Lifts the mark not public from a medium that shows no person or vehicle.

        Exports may then publish the medium.

        Use-case steps: UC-11 V5.1.

        Preconditions:
            P3: The medium holds at least one mark that is not lifted (UC-11 V5.1).

        Postconditions:
            Q1: For each mark of the medium that is not lifted: each mark of the medium that is not
                lifted names the coordinator who lifted it, as a record signed by her (UC-11 V5.2;
                D-966).

        Arrival:
            The lift counts once it arrives, signed by her; a later answer or proposal that holds a
            person or a vehicle sets the mark again (UC-11 V5.2).

        Records:
            NotPublicMark (D-265, D-580, D-966).

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-11
                V5.1, UC-11 pre).
            medium: A medium with this identifier exists (UC-11 V5.1).

        Raises:
            AnswerHoldsPersonOrVehicle: A current answer for the medium's sequence holds a person or
                a vehicle; PACHA names that answer and lifts nothing (UC-11 V5.2).
            shared_kernel.errors.InvalidInputError: The medium holds no mark that is not lifted,
                which breaks P3. Nothing is written.
        """
        sequence = self._need(self._media, "the media view").sequence_of(medium)
        marks = sorted(self._find_unlifted_marks(medium), key=lambda mark: str(mark.id))
        if not marks:
            message = "the medium holds no mark that is not lifted, so nothing is lifted"
            raise InvalidInputError(_MEDIUM_INPUT, message)
        self._refuse_while_an_answer_holds_people(sequence)
        made_at = self._clock.now()
        # Each lift is a new record that supersedes the record of the mark it lifts, so that the
        # history keeps every mark as it was set (D-265, D-580).
        self._outbox.append(
            *(self._lift_record(mark.lift(coordinator), coordinator, made_at) for mark in marks)
        )

    def list_answered_doubts(self, annotator: PersonId) -> list[FlaggedDoubt]:
        """Lists the annotator's flagged answers that now carry a reply.

        Use-case steps: UC-45 V3.1.

        Preconditions:
            P2: She has flagged at least one answer; a flag whose field became Final with no reply
                is listed by list_unreplied_final_doubts instead (UC-45 V3.1, UC-45 E5).

        Args:
            annotator: A person with this identifier exists in the organisation (UC-45 V3.1).

        Returns:
            Each field of the result and the data it comes from:
            sequence: a.fieldOfASequence.sequence.id (A80, A81).
            field: the name of the flagged observation field (A82).
            station_code: the station code of the sequence's deployment, through the Field register
                view (BC4, D-1038).
        """
        return self._flagged_doubts(annotator, replied=True)

    def list_answered_sequences(
        self, member: PersonId, request: InferenceRequest
    ) -> list[SequenceId]:
        """Lists the sequences of the request that people already answered.

        Use-case steps: UC-33 E6.1.

        Args:
            member: A person with this identifier exists in the organisation (UC-33 E6.1).
            request: Every card, deployment, survey and batch of the request scope exists, and a
                named model exists (UC-33 E6.1).

        Returns:
            Each field of the result and the data it comes from:
            result: the sequences of the request scope that carry at least one answer (C10, A80,
                A81).
        """
        self._need(self._people, "the people view").get_person(member)
        consult = self._need(self._consult, "the consult reads")
        covered = consult.sequences_of_request(request.scope)
        answered = ConsultRows(self._own.connection).answered_among(covered)
        return sorted(answered, key=str)

    def list_answers_on_field(
        self, expert: PersonId, field_of_a_sequence: FieldOfASequenceId
    ) -> list[AnswerView]:
        """Lists the answers given on the field, each with its author and standing.

        Use-case steps: UC-18 main.2.

        Preconditions:
            P3: She has saved her own answer on the field, because the earlier answers, the
                proposals and the conversation stay hidden until she answers (UC-18 main.2).

        Args:
            expert: A person with this identifier exists in the organisation (UC-18 main.2).
            field_of_a_sequence: A field of a sequence with this identifier exists in Annotation's
                store (UC-18 main.2).

        Returns:
            Each field of the result and the data it comes from:
            author: the author's display name (A11, through the people view).
            author_role: a.authorRole (C112.authorRole).
            kind: a.answerKind (C112.answerKind).
            value: the name of the value she chose (A86).
            rank: the taxon rank of the value (C42, A86).
            count: a.numberValue (C10.numberValue).
            comment: a.comment (C112.comment).
            tracks: the tracks and boxes of her answer (C11, A13).
            flagged: a.flagged (C112.flagged, derived).
            doubt: the doubt message of a flagged answer (C55, A102).
            counted_as_vote: a.counted, and a flagged unknown is no vote (C112.counted; UC-16 post).
            points: the points the answer adds under the rule, from the author's reliability
                (C51.lead rule).
            not_blind: a.notBlind (C112.notBlind, derived).
        """
        del expert  # The screen asks only after she saved her own answer, which P3 leaves to it.
        field_of_a_sequence = self._field_on_the_animal(field_of_a_sequence)
        reads = ReviewReads(self._own.connection)
        people = self._need(self._people, "the people view")
        reading = FieldStates(self._own.connection).reading(field_of_a_sequence)
        return [
            self._answer_view(reads, row, people.display_name_of(row.author), reading)
            for row in reads.answers_on(field_of_a_sequence)
        ]

    def list_askable_fields(
        self, coordinator: PersonId, scope: PartitionScope
    ) -> list[AskableField]:
        """Lists the observation fields for the scope.

        Each field comes with the number of sequences where it is Final and, when it cannot be
        asked, the reason.

        Use-case steps: UC-06 main.1.

        Args:
            coordinator: A person with this identifier exists in the organisation (UC-06 main.1).
            scope: Every survey, station, deployment, prioritised set and batch that the scope names
                exists (UC-06 main.1).

        Returns:
            Each field of the result and the data it comes from:
            field: f.id.
            final_in: the sequences of the scope where the field is Final, C51.state counted
                (derived).
            refusal: why the field cannot be asked: retired, restricted or a dependency not met,
                from ObservationField (C41.retired, C41.readers; A66). A field kept to the
                coordinators and a field that the coordinators share with experts and specialists
                are both restricted; the first may still go alone into a batch of its own (D-1021).
                A field that depends, directly or in turn, on a restricted field is restricted
                too, because its answer could tell what the restricted field hides (UC-43 E12,
                QA-0; the planner's ruling of 19 November 2026 under D-1114).

        Raises:
            NothingCanEnterBatch: No sequence or doubtful field of the request can enter a batch
                (UC-06 E1).
        """
        del (
            coordinator
        )  # P1: PACHA identifies her before the call, and no read depends on who asks.
        covered = sorted(self._reads.sequences_of(scope), key=str)
        self._refuse_when_nothing_enters(scope, covered)
        rows = self._own.connection.execute(
            "SELECT id, readers FROM observation_field WHERE retired = 0 ORDER BY id"
        ).fetchall()
        restricted = self._restricted_fields()
        askable: list[AskableField] = []
        for identifier, readers in rows:
            field = ObservationFieldId(UUID(identifier))
            tables = self._field_rows(field)
            final_in = sum(1 for s in covered if _is_final(tables.get(s)))
            refusal = None
            if covered and final_in == len(covered):
                refusal = FieldRefusalReason.FINAL_EVERYWHERE
            elif FieldReaders(readers) in _RESTRICTED_READERS or not (
                self._dependencies_of(frozenset({field})).isdisjoint(restricted)
            ):
                refusal = FieldRefusalReason.RESTRICTED
            askable.append(AskableField(field=field, final_in=final_in, refusal=refusal))
        return askable

    def list_assignable_people(
        self, coordinator: PersonId, batches: set[BatchId]
    ) -> list[AssignablePerson]:
        """Lists the people who can take the batches, with their open load.

        Use-case steps: UC-07 main.1, UC-07 V3.1.

        Args:
            coordinator: A person with this identifier exists in the organisation (UC-07 pre).
            batches: Every batch named exists in Annotation's store (UC-07 main.1, UC-07 V3.1).

        Returns:
            Each field of the result and the data it comes from:
            person: p.id.
            roles: the roles in force of the person, read through the BC2 view (D-1038).
            open_load: the assignments of the person that are not Complete, counted (A8).
            specialties: the taxonomic groups of her specialties (A68; BC2 view).
            access_end: the end of the specialist's role grant, RoleGrant.validity.
            time_limit: the specialist's time limit from the grant (UC-07 V3.1; BC2 view).

        Raises:
            NobodyCanTakeBatches: No active person holds any role that the selected batches need
                (UC-07 E1).
        """
        del coordinator  # The enforcement point checks who acts (D-190).
        for identifier in batches:
            self._refuse_unknown_batch(identifier)
        wanted = {self._find_batch(identifier).holding_roles() for identifier in batches}
        loads = DistributionReads(self._own.connection).open_loads()
        active = self._need(self._people, "the people view").get_active_people()
        # X1 of the contract raises only when every needed role lacks an active holder. A person
        # may lack one of two needed roles, so a selection of an annotation batch and a review
        # batch with both kinds of people active reads a list with nobody on it, not an error.
        needed: frozenset[Role] = frozenset().union(*wanted)
        if all(needed.isdisjoint(each.roles_in_force) for each in active):
            message = "nobody active holds a role that the selected batches need"
            raise NobodyCanTakeBatches(message)
        return [
            AssignablePerson(
                person=each.person,
                roles=each.roles_in_force,
                open_load=loads.get(each.person, 0),
                specialties=each.specialties,
                access_end=each.access_end,
                time_limit=each.time_limit,
            )
            for each in active
            if all(not roles.isdisjoint(each.roles_in_force) for roles in wanted)
        ]

    def list_assignments(
        self,
        coordinator: PersonId,
        filter: AssignmentFilter,  # noqa: A002  # pylint: disable=redefined-builtin  # The catalog fixes this operation's parameters (S1 of D-1061).
    ) -> list[AssignmentRow]:
        """Lists the assignments that match the filter, read by batch or by person.

        Use-case steps: UC-42 main.1.

        Args:
            coordinator: A person with this identifier exists in the organisation (UC-42 main.1).
            filter: When the filter names a batch or a person, each exists (UC-42 main.1).

        Returns:
            Each field of the result and the data it comes from:
            assignment: the assignment's identifier.
            holder: the holder's identifier (A8).
            batch_id: the identifier of the batch that batch names by its code (A7).
            batch: the batch code (C7.code, A7).
            person: the holder's display name through the people view (A8).
            kind: a.kind (C8.kind, derived).
            state: a.state (C8.state, derived).
            progress: sequences answered over sequences covered for an annotation batch, doubtful
                fields answered over held for a review batch (UC-42 main.2).
            issued_by: the issuer's display name through the people view (A25).
            issued_on: the date of a.issuedAt (C8.issuedAt).
            last_answer_on: the date of a.lastAnswerAt (C8.lastAnswerAt, derived).
            past_notice: no answer for the notice days, 14 by default (UC-42 main.2; D-519).
            time_left: a specialist's days left of her time limit (C8.timeLimit; D-270).
            escalated_from: the review batch that an escalation left (A94, A93).
        """
        reads = assignment_reports.AssignmentReads(self._own.connection)
        self._refuse_unknown_filter(coordinator, filter)
        now = self._clock.now()
        idle = reads.idle_days()
        lines = [
            line
            for line in reads.lines(filter.person, filter.state)
            if (filter.batch is None or line.batch == filter.batch)
            and (
                filter.period is None
                or filter.period.start <= line.reached_at.date() <= filter.period.end
            )
        ]
        # The contract sorts by the holder's identifier when read by person and by the batch's code
        # when read by batch; the issue order breaks a tie, and so does the holder (UC-42 main.1).
        coded = assignment_reports.in_report_order(
            [(line, reads.code_of(line.batch) if line.batch is not None else "") for line in lines],
            by_person=filter.read_by is ReadBy.PERSON,
        )
        people = self._need(self._people, "the people view")
        rows = []
        for line, code in coded:
            answered, total = reads.progress(line)
            rows.append(
                AssignmentRow(
                    assignment=line.assignment,
                    holder=line.holder,
                    batch_id=line.batch,
                    batch=BatchCode(code),
                    person=people.display_name_of(line.holder),
                    kind=line.kind,
                    state=line.state,
                    progress=AssignmentProgress(answered=answered, total=total),
                    issued_by=people.display_name_of(line.issued_by),
                    issued_on=line.issued_at.date(),
                    last_answer_on=None
                    if line.last_answer_at is None
                    else line.last_answer_at.date(),
                    past_notice=assignment_reports.is_past_notice(line, now, idle),
                    time_left=assignment_reports.time_left(line, now),
                    escalated_from=(
                        BatchCode(code) if line.kind is AssignmentKind.ESCALATION and code else None
                    ),
                )
            )
        return rows

    def list_batch_field_needs(self, coordinator: PersonId, batch: BatchId) -> list[BatchFieldNeed]:
        """Lists the fields of the batch with the agreeing answers each still needs.

        Use-case steps: UC-07 V3.1.

        Args:
            coordinator: A person with this identifier exists in the organisation (UC-07 V3.1).
            batch: A batch with this identifier exists in Annotation's store (UC-07 V3.1).

        Returns:
            Each field of the result and the data it comes from:
            sequence_field: g.id, a field of a sequence held by the review batch (A93).
            agreeing_answers_needed: g.answersStillNeeded (C51.answersStillNeeded, derived), and 1
                for a Final field that waits for an expert (UC-16 V14, D-731).

        Raises:
            ReviewBatchNothingLeft: No doubtful field of the review batch asks an expert for an
                answer. Each is Final and waits for none (UC-07 E4, D-731), or its doubt left with
                an answer that a coordinator discarded (UC-06 V5).
            ValueError: The batch is no review batch that holds a doubtful field, which breaks P2.
        """
        del coordinator  # The enforcement point checks who acts (D-190).
        self._refuse_unknown_batch(batch)
        if not BatchActReads(self._own.connection).held_doubts(batch):
            message = f"batch {batch} is no review batch that holds a doubtful field"
            raise ValueError(message)
        rows = DoubtRows(self._own.connection).held_by(batch)
        if not any(row.asks_an_expert for row in rows):
            message = f"review batch {batch} holds nothing left to review"
            raise ReviewBatchNothingLeft(message)
        return [
            BatchFieldNeed(sequence_field=row.identifier, agreeing_answers_needed=row.answers_asked)
            for row in rows
        ]

    def list_batch_histories(
        self,
        coordinator: PersonId,
        filter: AssignmentFilter,  # noqa: A002  # pylint: disable=redefined-builtin  # The catalog fixes this operation's parameters (S1 of D-1061).
    ) -> list[BatchHistory]:
        """Lists the batches that match the filter, with the history of their assignments.

        Use-case steps: UC-42 main.1.

        Args:
            coordinator: A person with this identifier exists in the organisation (UC-42 main.1).
            filter: When the filter names a batch or a person, each exists (UC-42 main.1).

        Returns:
            Each field of the result and the data it comes from:
            batch: b.code (C7.code).
            hand_backs: every hand-back of the batch with its reason and note, whatever state or
                period she asked for (A7, A201; UC-42 main.2).
            people_replaced: the people replaced on the batch, by display name (A7, A202).
            escalations: the escalations of fields of the batch with who issued each to whom,
                the expert who escalated or the coordinator who replaced a person (A94, A93).
        """
        reads = assignment_reports.AssignmentReads(self._own.connection)
        self._refuse_unknown_filter(coordinator, filter)
        people = self._need(self._people, "the people view")

        def named(person: PersonId) -> str:
            return people.display_name_of(person)

        escalations = [
            line for line in reads.lines(None, None) if line.kind is AssignmentKind.ESCALATION
        ]
        histories = []
        # A batch shows when some assignment of it fits the person and the state, but its history
        # lists every hand-back, whatever state or period she asked for (UC-42 main.2).
        for batch, code in reads.shown_batches(
            filter.batch,
            filter.person,
            filter.state,
        ):
            histories.append(
                BatchHistory(
                    batch=BatchCode(code),
                    hand_backs=tuple(
                        HandBackEntry(
                            person=named(each.holder),
                            handed_back_on=each.handed_back_at.date(),
                            reason=each.reason,
                            note=each.note,
                        )
                        for each in reads.hand_backs_of(batch)
                    ),
                    people_replaced=tuple(named(holder) for holder in reads.replaced_on(batch)),
                    escalations=tuple(
                        EscalationEntry(
                            assigned_by=named(line.issued_by),
                            holder=named(line.holder),
                            escalated_on=line.issued_at.date(),
                            progress=AssignmentProgress(answered=progress[0], total=progress[1]),
                        )
                        for line in escalations
                        if line.batch == batch
                        for progress in [reads.progress(line)]
                    ),
                )
            )
        return histories

    def list_batch_needs(self, coordinator: PersonId, batches: set[BatchId]) -> list[BatchNeed]:
        """Lists how many people each batch still needs.

        Use-case steps: UC-07 main.1.

        Args:
            coordinator: A person with this identifier exists in the organisation (UC-07 pre).
            batches: Every batch named exists in Annotation's store (UC-07 main.1).

        Returns:
            Each field of the result and the data it comes from:
            batch: b.id.
            answers_needed: the sum of C51.answersStillNeeded over the fields of the batch.
            more_people_allowed: the people that the neediest field allows at default weights minus
                the people who already hold the batch.
        """
        del coordinator  # The enforcement point checks who acts (D-190).
        found = []
        needs = BatchNeeds(self._own.connection)
        places = ConsensusLimits(self._own, self._experts)
        for identifier in sorted(batches, key=str):
            a_batch = self._find_batch(identifier)
            if a_batch.state is not BatchState.OPEN:
                continue
            # The offer and the arrival of a take count with the same limit (UC-01 E2, D-370). An
            # organisation with no rule yet judges nothing, so its batches need nobody.
            allowed = places.people_allowed(identifier, a_batch.people) or 0
            found.append(
                BatchNeed(
                    batch=identifier,
                    answers_needed=sum(need.still_needed for need in needs.of(a_batch, exact=True)),
                    more_people_allowed=max(0, allowed - len(a_batch.people)),
                )
            )
        return found

    def list_batches_after_change(
        self, coordinator: PersonId, change: BatchChange
    ) -> list[BatchSummary]:
        """Returns the batches as they would look after the change.

        Use-case steps: UC-06 V9.1.

        Preconditions:
            P3: Nobody holds a batch of the change and it has no answers (UC-06 V9.1).

        Args:
            coordinator: A person with this identifier exists in the organisation (UC-06 V9.1).
            change: Every batch and sequence that the change names exists (UC-06 V9.1).

        Returns:
            Each field of the result and the data it comes from:
            batch: b.id.
            code: b.code (C7.code).
            kind: the kind of b: annotation for AnnotationBatch, review for ReviewBatch (G1).
            state: b.state (C7.state, derived).
            survey: b.survey.id (A109, derived).
            card_or_station: the card or the station that the sequences come from, computed.
            species_group: b.cutBy.name for a review batch cut by species group (A110, C44.name).
            cameras: the cameras of the batch's sequences, read through the Field register's view
                (D-1038).
            period: the period of the batch's sequences, read through the Media view (D-1038).
            sequences: the number of sequences the batch holds (A231, A93).
            doubtful_fields: for a review batch, its held fields with their sequence, field and
                reason (A93, C56.reason).
            fields: the fields the batch asks (A92).
            carries_proposals: b.carriesProposals(), computed when the batch is shown (UC-06
                main.4).
            night_share: b.nightShare(), computed when the batch is shown (UC-06 main.4).
            difficulty: b.difficultyOverride when set, else b.computedDifficulty (C7).
            difficulty_reasons: the reasons behind the estimated difficulty (UC-06 main.4).
            priority: AnnotationBatch.priority (C52.priority, derived), the best rank among the
                batch's sequences (UC-06 V3.2).
            progress: per field of the batch, the sequences Final and the sequences asked (A92,
                C51.state).
            share_complete: the share of the batch's sequences that are complete, computed from
                C51.state (UC-06 main.4).
            answers_still_needed: the sum of C51.answersStillNeeded over the batch's fields
                (derived; UC-06 main.4).
            expected_minutes: the expected minutes to finish, from the people's median times,
                computed (UC-06 main.4).
            holders: the holders of the batch's unfinished assignments (A7, A8; UC-06 main.4).

        Raises:
            ValueError: A batch of the change is not open, is held or has answers, the parts do not
                cover the sequences of the batches exactly once, a move or a take-out would empty a
                batch, or two review batches that merge ask other fields (P3, D-513).
        """
        del coordinator
        reads = BatchActReads(self._own.connection)
        old = [self._find_batch(each) for each in change.batches]
        for a_batch in old:
            if (
                a_batch.state is not BatchState.OPEN
                or a_batch.holders
                or reads.has_answers(a_batch.id)
            ):
                message = f"batch {a_batch.id} is held, has answers or is not open (P3, D-518)"
                raise ValueError(message)
        # A split, a merge or a move reshapes what the batches hold, so each result takes its
        # priority from the ranks of the sequences that they hold now (UC-06 V9.2, D-533).
        ranks = self._ranks_of(old)
        if change.kind in {ChangeKind.SPLIT, ChangeKind.MERGE}:
            # The new batches get their identifiers and codes only when the change is confirmed, so
            # the preview shows provisional ones, made by the rule that makes the real ones (D-348).
            now = self._clock.now()
            groups = self._checked_parts(change, old)
            name, _ = self._shared_group_of(old)
            return [
                self._projected_summary(
                    change.batches, group, ranks, self._new_identity(old[0], now)
                ).model_copy(update={"species_group": name})
                for group in groups
            ]
        moved = set(self._freed_sequences(change, old))
        stays = {each.id: sorted(each.held_sequences, key=str) for each in old}
        shown = [(old[0].id, [each for each in stays[old[0].id] if each not in moved])]
        if change.kind is ChangeKind.MOVE:
            shown.append((old[1].id, [*stays[old[1].id], *sorted(moved, key=str)]))
        return [self._projected_summary([each], held, ranks) for each, held in shown]

    def list_batches_to_distribute(self, coordinator: PersonId) -> list[BatchToDistribute]:
        """Lists the batches that wait for people.

        Use-case steps: UC-07 main.1.

        Args:
            coordinator: A person with this identifier exists in the organisation (UC-07 pre).

        Returns:
            Each field of the result and the data it comes from:
            batch: b.id.
            kind: the kind of b (G1).
            surveys: b.survey.id (A109, derived).
            deployments: the deployments of the batch's sequences, read through the Field register's
                view (D-1038).
            cameras: the cameras of those deployments, read through the Field register's view
                (D-1038).
            period_start: the first day of the batch's sequences, read through the Media view
                (D-1038).
            period_end: the last day of the batch's sequences, read through the Media view (D-1038).
            sequence_count: the number of sequences of the batch, computed.
            asked_fields: the fields the batch asks (A92).
            carries_proposals: computed when the batch is shown; no rule reads it.
            priority: AnnotationBatch.priority (C52.priority, derived).
            night_share: computed when the batch is shown; no rule reads it.
            difficulty: C7.difficultyOverride when set, else C7.computedDifficulty.
            difficulty_reasons: the reasons behind the estimated difficulty (UC-07 main.1).
            field_progress: per asked field, the sequences Final and the sequences asked (A92,
                C51.state).
            share_complete: the batch's complete sequences divided by all its sequences.
            answers_needed: the sum of C51.answersStillNeeded over the fields of the batch.
            expected_minutes: the answers still needed times the median time per answer.
            holders: the holders of the batch's unfinished assignments (A7, A8).
            short_fields: the fields of sequences that have fewer people than the rule needs
                (C51.answersStillNeeded > 0).
            was_handed_back: true when an assignment of the batch closed as a hand-back (A201, C85).
            silent_assignments: the unfinished assignments with no answer for the days of the notice
                (UC-07 V6.1).
            open_fields: the fields that stay open after every holder answered all she can (UC-07
                V8.1).
            held_off: the person and note of the hand-back that held the batch off the offer
                (C52.heldOffOffer, C85.note; UC-07 V9.1).
        """
        # One reading serves every batch: each silent assignment goes to the batch it belongs to.
        silent: dict[BatchId, list[SilentAssignment]] = defaultdict(list)
        for each in self._silent_assignments(coordinator, None):
            silent[each.batch].append(each)
        found = []
        for identifier in self._open_batch_ids():
            a_batch = self._find_batch(identifier)
            # A batch with no field left to answer waits for nobody. A review batch leaves the list
            # once none of its fields asks an expert (UC-07 E4, D-731).
            if a_batch.open_fields:
                found.append(self._to_distribute(a_batch, silent[identifier]))
        return found

    def list_batches_with_open_fields(self, coordinator: PersonId) -> list[OpenFieldsNotice]:
        """Lists the annotation batches whose holders have all answered all they can.

        An answer in each such batch still needs more people, and each batch comes with its open
        fields.

        Use-case steps: UC-07 V8.1.

        Args:
            coordinator: A person with this identifier exists in the organisation (UC-07 V8.1).

        Returns:
            Each field of the result and the data it comes from:
            batch: b.id.
            open_fields: the fields of sequences that stay open (C51.state, C51.answersStillNeeded).
            people: the people who hold the batch (A7, A8).
        """
        del coordinator  # The enforcement point checks who acts (D-190).
        found = []
        for identifier in self._open_batch_ids():
            notice = self._open_fields_notice(self._find_batch(identifier))
            if notice is not None:
                found.append(notice)
        return found

    def list_broken_consistency_rules(
        self, member: PersonId, field_of_a_sequence: FieldOfASequenceId, answer: dtos.Answer
    ) -> list[BrokenRule]:
        """Lists the consistency rules that the answer would break.

        Each rule comes with the part of the answer that breaks it and its severity.

        Use-case steps: UC-16 E5.1, UC-18 E3.1.

        Args:
            member: A person with this identifier exists in the organisation (UC-16 E5.1, UC-18
                E3.1).
            field_of_a_sequence: A field of a sequence with this identifier exists in Annotation's
                store (UC-16 E5.1, UC-18 E3.1).
            answer: Every track, box, value and rank that the answer names exists, and every named
                track belongs to the field's sequence (UC-16 E5.1, UC-18 E3.1).

        Returns:
            Each field of the result and the data it comes from:
            rule: the name of the broken consistency rule, such as an animal with a count of zero
                (UC-16 E5.1).
            part: the observation field of the answer that breaks it (C43).
            severity: Error blocks the save; Warning asks for a second look (D-305).
        """
        del member  # The local API's enforcement point checks the person who acts (D-190).
        reads = ReviewReads(self._own.connection)
        facts = reads.field_facts(field_of_a_sequence)
        animals = reads.count_tracks(facts.sequence, TrackKind.ANIMAL)
        return reviewing.broken_rules(answer, part=facts.observation_field, animals=animals)

    def list_calibrations(self, coordinator: PersonId) -> list[CalibrationEntry]:
        """Lists the calibrations of the organisation, newest first.

        Each calibration comes with who saved it and whether it counts. Use-case steps: UC-47 V5.1.

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-47
                pre).

        Returns:
            Each field of the result and the data it comes from:
            calibration: c.id.
            saved_by: the display name of c.acceptedBy (A117).
            saved_at: c.arrivedAt (C59.arrivedAt).
            counted: whether the rule counts it, derived from the arrival order.
        """
        people = self._need(self._people, "the people view")
        organisation = people.organisation_of(coordinator)
        return [
            CalibrationEntry(
                calibration=each.identifier,
                saved_by=people.display_name_of(each.accepted_by),
                saved_at=each.arrival.stamp,
                counted=each.counted,
            )
            for each in CalibrationReads(self._own.connection).history(organisation)
        ]

    def list_candidate_individuals(
        self, member: PersonId, track: TrackId, characteristics: set[CharacteristicId]
    ) -> list[IndividualCandidate]:
        """Lists the individuals of the track's species that carry the chosen characteristics.

        Individuals seen at the animal's station come first, then the most recently seen. Use-case
        steps: UC-48 main.2.

        Args:
            member: A person with this identifier exists and holds the expert or specialist role
                (UC-48 pre).
            track: A track with this identifier exists (UC-48 main.2).
            characteristics: Every characteristic she narrows by comes from the list of the species
                (UC-48 main.2).

        Returns:
            Each field of the result and the data it comes from:
            individual: i.id.
            code: i.code (C46.code).
            reference_photos: the reference photos of i (A75) with their flank and file state
                (D-1038).
            characteristics: the identifiers of i.characteristics (A74).
            seen_at_this_station: whether a sighting of i (A79) lies at the station of the animal.
            last_seen: i.lastSeen (C46.lastSeen, derived).

        Raises:
            shared_kernel.errors.UnknownIdentifierError: The file holds no such track, which breaks
                P2.
        """
        del member  # The local API's enforcement point checks her role (D-190).
        return self._candidates_of(track, characteristics)

    def list_characteristics(
        self, expert: PersonId, species: SpeciesId
    ) -> list[CharacteristicView]:
        """Lists the characteristics that tell individuals of the species apart.

        Each characteristic comes with its wording. Use-case steps: UC-49 main-create.1, UC-49
        main-update.1, UC-49 V4.2.

        Args:
            expert: A person with this identifier exists and holds the expert role (UC-49 pre).
            species: A species with this identifier exists on the list of species identified
                individually (UC-49 main-create.1, D-284).

        Returns:
            Each field of the result and the data it comes from:
            characteristic: c.id.
            wording: c.wording (C47.wording).
        """
        del expert  # The local API's enforcement point checks her role (D-190).
        self._need_listed_species(species)
        return [
            CharacteristicView(characteristic=characteristic, wording=wording)
            for characteristic, wording in CatalogueReads(self._own.connection).characteristics_of(
                species
            )
        ]

    def list_conversation_messages(
        self, coordinator: PersonId, field_of_a_sequence: FieldOfASequenceId
    ) -> list[ConversationMessage]:
        """Lists the messages on a field with their authors and times.

        Use-case steps: UC-52 V7.1.

        Preconditions:
            P3: She may read the messages about the field. A coordinator who is also an expert reads
                a field not yet Final only after she showed it. A sequence she still has to answer
                in a batch she holds stays hidden until she answered it or showed it (UC-52 V7.2,
                UC-45 main.1, D-744, D-1018).

        Args:
            coordinator: A person with this identifier exists in the organisation (UC-52 V7.1).
            field_of_a_sequence: A field of a sequence with this identifier exists in Annotation's
                store (UC-52 V7.1).

        Returns:
            Each field of the result and the data it comes from:
            author: m.author.id (A97).
            role: m.authorRole (C55.authorRole).
            sent_at: m.writtenAt (C55.writtenAt).
            field: a_field.field.id (A82).
            instant: m.instant (C55.instant).
            text: m.text (C55.text); empty when erased.
            erased: m.erased (C55.erased, derived from A203).
            escalated_from: the person who escalated, for a doubt of an escalation (A103, A25).
            holder: the person who holds that escalation (A103, A8).
        """
        field_of_a_sequence = self._field_on_the_animal(field_of_a_sequence)
        roles = self._need(self._people, "the people view").get_person(coordinator).roles_in_force
        reads = DistributionReads(self._own.connection)
        found = reads.field_rows([field_of_a_sequence])
        if field_of_a_sequence not in found:
            message = f"no field of a sequence {field_of_a_sequence} exists"
            raise UnknownIdentifierError(message)
        row = found[field_of_a_sequence]
        # A flag names one field of one animal (D-749), so the conversation she opened and its
        # readability belong to this row alone: a Final row of another animal opens nothing here
        # (UC-52 V7.2, D-744).
        if not readable(
            own=False,
            final=row.final,
            shown_by_her=coordinator in row.shown_by,
            is_expert=Role.EXPERT in roles,
            still_to_answer=row.sequence in self._still_to_answer(coordinator, roles),
        ):
            message = f"{coordinator} may not read the messages of {field_of_a_sequence} yet"
            raise ConversationNotReadable(message)
        return ConsultRows(self._own.connection).messages_of(field_of_a_sequence)

    def list_created_batches(
        self, coordinator: PersonId, lock: PartitionLockId
    ) -> list[BatchSummary]:
        """Lists the batches that the partition created.

        Use-case steps: UC-06 main.4.

        Args:
            coordinator: A person with this identifier exists in the organisation (UC-06 main.4).
            lock: A partition lock with this identifier exists and the coordinator holds it (UC-06
                main.4).

        Returns:
            Each field of the result and the data it comes from:
            batch: b.id.
            code: b.code (C7.code).
            kind: the kind of b: annotation for AnnotationBatch, review for ReviewBatch (G1).
            state: b.state (C7.state, derived).
            survey: b.survey.id (A109, derived).
            card_or_station: the card or the station that the sequences come from, computed.
            species_group: b.cutBy.name for a review batch cut by species group (A110, C44.name).
            cameras: the cameras of the batch's sequences, read through the Field register's view
                (D-1038).
            period: the period of the batch's sequences, read through the Media view (D-1038).
            sequences: the number of sequences the batch holds (A231, A93).
            doubtful_fields: for a review batch, its held fields with their sequence, field and
                reason (A93, C56.reason).
            fields: the fields the batch asks (A92).
            carries_proposals: b.carriesProposals(), computed when the batch is shown (UC-06
                main.4).
            night_share: b.nightShare(), computed when the batch is shown (UC-06 main.4).
            difficulty: b.difficultyOverride when set, else b.computedDifficulty (C7).
            difficulty_reasons: the reasons behind the estimated difficulty (UC-06 main.4).
            priority: AnnotationBatch.priority (C52.priority, derived), the best rank among the
                batch's sequences (UC-06 V3.2).
            progress: per field of the batch, the sequences Final and the sequences asked (A92,
                C51.state).
            share_complete: the share of the batch's sequences that are complete, computed from
                C51.state (UC-06 main.4).
            answers_still_needed: the sum of C51.answersStillNeeded over the batch's fields
                (derived; UC-06 main.4).
            expected_minutes: the expected minutes to finish, from the people's median times,
                computed (UC-06 main.4).
            holders: the holders of the batch's unfinished assignments (A7, A8; UC-06 main.4).
        """
        del (
            coordinator
        )  # P1: PACHA identifies her before the call, and no read depends on who asks.
        return [self._summarise_batch(batch) for batch in self._find_batches_made_under(lock)]

    def list_dependency_circle(
        self,
        member: PersonId,  # noqa: ARG002  # pylint: disable=unused-argument  # The catalog fixes the parameters (S1 of D-1061).
        field: ObservationFieldId,
        depends_on: set[ObservationFieldId],
    ) -> list[str]:
        """Lists the names of the fields that would form a circle with the new dependency.

        Use-case steps: UC-43 E9.1.

        Args:
            member: A person with this identifier exists and holds the expert or coordinator role
                (UC-43 pre).
            field: An observation field with this identifier exists (UC-43 main-update.1, UC-43
                main-delete.1).
            depends_on: Every field the change depends on exists (UC-43 E9, UC-43 main-update.1,
                D-805).

        Returns:
            Each field of the result and the data it comes from:
            names: the names (C41.name) of the fields on the chain from the field back to itself
                through A66.
        """
        self._find_observation_field(field)
        reads = FieldReads(self._own.connection)
        circle = dependency_circle(field, depends_on, reads.dependencies())
        if circle is None:
            return []
        return [self._find_observation_field(each).name.original for each in circle]

    def list_dependent_fields(
        self,
        member: PersonId,  # noqa: ARG002  # pylint: disable=unused-argument  # The catalog fixes the parameters (S1 of D-1061).
        field: ObservationFieldId,
    ) -> list[str]:
        """Lists the names of the fields that depend on the field.

        Only current fields count. Use-case steps: UC-43 E11.1, UC-43 E12.1.

        Args:
            member: A person with this identifier exists and holds the expert or coordinator role
                (UC-43 pre).
            field: An observation field with this identifier exists (UC-43 main-update.1, UC-43
                main-delete.1).

        Returns:
            Each field of the result and the data it comes from:
            names: the names (C41.name) of the fields that are not retired and depend on the field
                (A66).
        """
        self._find_observation_field(field)
        dependents = FieldReads(self._own.connection).current_dependents(field)
        return sorted((each.name.original for each in dependents), key=normal_wording)

    def list_escalation_candidates(
        self, member: PersonId, fields_of_a_sequence: set[FieldOfASequenceId]
    ) -> list[EscalationCandidate]:
        """Lists the specialists and experts who may take the escalation of the fields.

        A candidate is active, may see the fields, and has neither answered nor flagged them; an
        empty list means that nobody can take them. Use-case steps: UC-19 E1.1, UC-19 E2.1.

        Preconditions:
            P3: She holds each field in her review batch or by escalation to her, and no field is
                Final (UC-19 pre).

        Args:
            member: A person with this identifier exists and holds the expert role (UC-19 pre).
            fields_of_a_sequence: Every field of a sequence with these identifiers exists (UC-19
                pre, UC-19 E1.1).

        Returns:
            Each field of the result and the data it comes from:
            person: p.id.
            display_name: p.displayName (C9.displayName, BC2 view).
            role: the expert or specialist role in force that makes her a candidate (C21.role, BC2
                view); one row for each such role.
        """
        named = {self._field_on_the_animal(each) for each in fields_of_a_sequence}
        fields = sorted(self._find_fields_by_id(named), key=lambda f: str(f.id))
        people = self._need(self._people, "the people view")
        readings: dict[PersonId, PersonReading] = {}
        candidates: list[EscalationCandidate] = []
        for each in people.active_holders(EXPERT_ROLES):
            if each.person == member:
                continue
            if each.person not in readings:
                readings[each.person] = people.get_person(each.person)
            reading = readings[each.person]
            # A person is a candidate when she may take every field, so one refusal leaves her out
            # (UC-19 E1.1).
            if all(a_field.refusal_for(each.person, reading) is None for a_field in fields):
                candidates.append(
                    EscalationCandidate(
                        person=each.person, display_name=each.display_name, role=each.role
                    )
                )
        return candidates

    def list_escalation_history(
        self, member: PersonId, field_of_a_sequence: FieldOfASequenceId
    ) -> list[EscalationRecord]:
        """Lists the earlier escalations of the field with who raised and who held each.

        Use-case steps: UC-19 E3.1.

        Args:
            member: A person with this identifier exists in the organisation (UC-19 E3.1).
            field_of_a_sequence: A field of a sequence with this identifier exists in Annotation's
                store (UC-19 E3.1).

        Returns:
            Each field of the result and the data it comes from:
            assigned_by: the display name of the expert who escalated, or of the coordinator who
                replaced the person named (A25, through the people view).
            holder: the display name of the person who held it (A8).
            escalated_at: e.issuedAt (C8.issuedAt).
            doubt: her doubt: the message that carries A103 for this field (C55.text); the reason
                stays empty for an escalation.
        """
        del member  # The local API's enforcement point checks her role (D-190).
        # The read gives no fact that this query needs. It only refuses a field that the file
        # lacks, so that the local API answers 404 as it does for every query on a field (P2).
        ReviewReads(self._own.connection).field_facts(field_of_a_sequence)
        people = self._need(self._people, "the people view")
        return [
            EscalationRecord(
                assigned_by=people.display_name_of(row.assigned_by),
                holder=people.display_name_of(row.holder),
                escalated_at=row.issued_at,
                doubt=Doubt(reason=None, text=row.doubt),
            )
            for row in EscalationReads(self._own.connection).history(field_of_a_sequence)
        ]

    def list_excluded_batches(
        self, coordinator: PersonId, batches: set[BatchId]
    ) -> list[ExcludedBatch]:
        """Lists the batches that cannot be assigned, each with the reason.

        Use-case steps: UC-07 main.3, UC-07 V3.1.

        Args:
            coordinator: A person with this identifier exists in the organisation (UC-07 main.3).
            batches: Every batch named exists in Annotation's store (UC-07 main.3, UC-07 V3.1).

        Returns:
            Each field of the result and the data it comes from:
            batch: x.id.
            reason: the reason: nothing left to review, deleted, cancelled, changed, or being
                changed (UC-07 E4, E5).
            changed_by: the coordinator who deleted, cancelled or changed the batch, from its record
                (D-265).
            since: when she did it, from the stamp of that record (D-580).
        """
        del coordinator  # The enforcement point checks who acts (D-190).
        found = []
        for identifier in sorted(batches, key=str):
            a_batch = self._find_batch(identifier)
            lock = self._lock_over(identifier)
            # The file keeps no author of a deletion or a cancellation, so only a lock names the
            # coordinator who is changing the batch and since when (D-265).
            if a_batch.state is BatchState.DELETED:
                excluded = ExcludedBatch(
                    batch=identifier,
                    reason=ExclusionReason.BATCH_DELETED,
                    changed_by=None,
                    since=a_batch.deleted_at,
                )
            elif a_batch.state is BatchState.CANCELLED:
                excluded = ExcludedBatch(
                    batch=identifier,
                    reason=ExclusionReason.BATCH_CANCELLED,
                    changed_by=None,
                    since=None,
                )
            elif lock is not None:
                excluded = ExcludedBatch(
                    batch=identifier,
                    reason=ExclusionReason.BATCH_BEING_CHANGED,
                    changed_by=lock.holder,
                    since=lock.made_at,
                )
            elif a_batch.kind is BatchKind.REVIEW and not a_batch.open_fields:
                excluded = ExcludedBatch(
                    batch=identifier,
                    reason=ExclusionReason.NOTHING_LEFT_TO_REVIEW,
                    changed_by=None,
                    since=None,
                )
            else:
                continue
            found.append(excluded)
        return found

    def list_excluded_sequence_counts(
        self, expert: PersonId, scope: PrioritisationScope
    ) -> list[ExclusionCount]:
        """Counts the sequences left out of the ranking for each reason.

        Use-case steps: UC-20 E6.1.

        Args:
            expert: A person with this identifier exists in the organisation (UC-20 E6.1).
            scope: Every survey, station and deployment that the scope names exists, read through
                the Field register view (UC-20 E6.1).

        Returns:
            Each field of the result and the data it comes from:
            reason: the reason: medium unverified or unreadable, withdrawn from annotation, every
                medium in the bin, every medium erased or every medium retained (UC-20 E6.1; D-956,
                D-968).
            count: the sequences of the scope left out for that reason, from the file states that
                the Media module owns (BC5).
        """
        # The expert is identified before the use case starts (P1, UC-20 pre) and reads the counts
        # that every expert reads.
        del expert
        # Media owns the file states that leave a sequence out, so it counts for each reason; the
        # screen shows only the reasons that left something out (UC-20 E6.1).
        counts = self._need(self._media, "the media view").excluded_sequences(
            sorted(self._reads.sequences_prioritised(scope), key=str)
        )
        return [each for each in counts if each.count > 0]

    def list_field_needs(self, annotator: PersonId, sequence: SequenceId) -> list[FieldNeed]:
        """Lists the fields of the sequence with their state and the answers each still needs.

        Use-case steps: UC-02 V10.4.

        Args:
            annotator: A person with this identifier exists in the organisation (UC-02 pre).
            sequence: A sequence with this identifier exists, read through the Media view (UC-02
                V10.4).

        Returns:
            Each field of the result and the data it comes from:
            field: g.field.id (A82).
            state: g.state (C51.state, derived).
            answers_still_needed: g.answersStillNeeded (C51.answersStillNeeded, derived).
        """
        del annotator  # Every member sees what a field needs, never how others answered (D-943).
        rows: dict[ObservationFieldId, list[tuple[FieldState, int]]] = {}
        for field, state, needed in self._own.connection.execute(
            "SELECT f.field, f.state, f.answers_still_needed"  # noqa: S608  # nosec B608  # Fixed text, no value.
            " FROM field_of_a_sequence f WHERE f.sequence = ?"
            f" AND {joined_no_other('f')} ORDER BY f.rowid",
            (str(sequence),),
        ):
            found = rows.setdefault(ObservationFieldId(UUID(str(field))), [])
            found.append((FieldState(str(state)), int(needed)))
        # A field answered per animal has one row for each track, so the field shows the state
        # over its rows and the most answers that one of its rows still needs (D-269).
        return [
            FieldNeed(
                field=field,
                state=field_state([state for state, _ in found]),
                answers_still_needed=max(needed for _, needed in found),
            )
            for field, found in rows.items()
        ]

    def list_fields_leaving_final(
        self, coordinator: PersonId, person: PersonId, role: Role
    ) -> list[FieldLeavingFinal]:
        """Lists the fields that would stop being Final if the person's answers were discarded.

        The answers are those she gave in the role.

        Use-case steps: UC-36 V12.1.

        Preconditions:
            P3: The role is expert or specialist (UC-36 V12.1, D-914).

        Args:
            coordinator: A person with this identifier exists in the organisation (UC-36 V12.1).
            person: A person with this identifier exists in the organisation (UC-36 V12.1).
            role: The contract states no precondition on this argument.

        Returns:
            Each field of the result and the data it comes from:
            sequence: f.sequence.id (A81).
            field: f.field.id (A82).
        """
        del coordinator  # The local API's enforcement point checks her role (D-190).
        answers = self._find_counted_answers_in_role(person, role)
        connection = self._own.connection
        rows = connection.execute(
            "SELECT DISTINCT s.id, s.sequence, s.field FROM observation o"
            " JOIN field_of_a_sequence s ON s.id = o.field_of_a_sequence"
            " WHERE o.id IN (SELECT value FROM json_each(?)) AND s.state = ?"
            " ORDER BY s.sequence, s.field, s.id",
            (json.dumps(sorted(str(each) for each in answers)), FieldState.FINAL.value),
        ).fetchall()
        states = FieldStates(connection)
        leaving: dict[tuple[str, str], FieldLeavingFinal] = {}
        for row, sequence, observation_field in rows:
            # The rule judges the answers that remain under the rule in force now, so a field
            # that other answers keep Final stays out of the list (UC-36 V12.1, D-914).
            if states.final_without(FieldOfASequenceId(UUID(str(row))), answers) is False:
                leaving.setdefault(
                    (str(sequence), str(observation_field)),
                    FieldLeavingFinal(
                        sequence=SequenceId(UUID(str(sequence))),
                        field=ObservationFieldId(UUID(str(observation_field))),
                    ),
                )
        return list(leaving.values())

    def list_fields_to_answer(
        self, annotator: PersonId, assignment: AssignmentId
    ) -> list[FieldToAnswer]:
        """Lists the fields that the annotator answers in the assignment.

        Each field comes with its name, its kind and its choices.

        Use-case steps: UC-02 main.1, UC-02 V10.1.

        Args:
            annotator: A person with this identifier exists in the organisation (UC-02 pre).
            assignment: An assignment with this identifier exists in Annotation's store (UC-02
                main.1).

        Returns:
            Each field of the result and the data it comes from:
            field: f.id; each field follows the fields of asked that it depends on (A66, D-805), and
                the others follow by name.
            name: f.name as its author wrote it (C41.name; D-806, D-807).
            name_translations: the translations of f.name, at most one per language (C41.name;
                D-807).
            kind: f.kind (C41.kind).
            several_values: f.severalValues (C41.severalValues); true for the behaviour (D-688).
            answer_granularity: f.answerGranularity (C41.answerGranularity; D-804).
            unit: f.unit (C106.unit); None unless f is a number field.
            range: the range of the NumberFieldSetting of rule for f (A238, C107.range); None unless
                f is a number field.
            depends_on: the ids of f.dependsOn (A66, D-805).
            choices: each value of f.values that is not retired (A65, C42.retired), in the order of
                get_next_sequence, with its name and definition beside their translations (C42,
                D-808), the scientific name and rank of a species (C43) and the time of her latest
                answer that names it.
        """
        a_assignment = self._find_assignment(assignment)
        roles = self._need(self._people, "the people view").get_person(annotator).roles_in_force
        return [
            self._field_to_answer(annotator, placed)
            for placed in self._fields_in_screen_order(a_assignment.asked_fields, frozenset(roles))
        ]

    def list_finality_warnings(
        self, coordinator: PersonId, naming: BatchNaming
    ) -> list[FinalityWarning]:
        """Lists the fields that a named person would answer after they became Final.

        Use-case steps: UC-07 V3.1.

        Args:
            coordinator: A person with this identifier exists in the organisation (UC-07 V3.1).
            naming: The batch and every person that the naming names exist (UC-07 V3.1).

        Returns:
            Each field of the result and the data it comes from:
            sequence_field: g.id, a field of the review batch that is Final.
            waits_on_coordinators_list: g.needsAnotherExpert (C51.needsAnotherExpert, derived).
        """
        del coordinator  # The enforcement point checks who acts (D-190).
        self._refuse_unknown_batch(naming.batch)
        people = self._need(self._people, "the people view")
        for named in naming.people:
            people.get_person(named.person)
        return [
            FinalityWarning(
                sequence_field=row.identifier, waits_on_coordinators_list=row.needs_another_expert
            )
            for row in DoubtRows(self._own.connection).held_by(naming.batch)
            if row.is_final
        ]

    def list_guide_parts(
        self, annotator: PersonId, assignment: AssignmentId, *, from_help: bool
    ) -> list[GuidePart]:
        """Lists the parts of the annotation guide that apply to the assignment.

        Once the annotator closed the guide, only a request from the help gives its parts. Use-case
        steps: UC-02 V18.1.

        Args:
            annotator: A person with this identifier exists and holds the annotator role (UC-02
                V18.1).
            assignment: An assignment with this identifier exists and the annotator holds it (UC-02
                V18.1, UC-02 pre).
            from_help: Whether she asks for the guide from the help, where she can open it again at
                any time (UC-02 V18.1).

        Returns:
            Each field of the result and the data it comes from:
            part: the guide part, one of the five screens; interface data (operations catalog, UC-02
                V18.1).
            line: the one line that points at the part; interface data (operations catalog, UC-02
                V18.1).
            key: the keyboard shortcut of the part; interface data (operations catalog, UC-02
                V18.1).
        """
        # The guide opens by itself only before her first sequence, so a closed guide gives no part
        # unless she asks for it from the help (UC-02 V18.1, D-1114).
        if not from_help and self._need(self._work, "the unsaved work").guide_closed(annotator):
            return []
        a_assignment = self._find_assignment(assignment)
        # The guide leaves out the models' proposals where a blind batch hides them (UC-02 V17.1).
        row = self._own.connection.execute(
            "SELECT blind FROM annotation_batch WHERE id = ?", (str(a_assignment.batch),)
        ).fetchone()
        return guide_parts(blind=row is not None and bool(row[0]))

    def list_held_sequences(
        self, expert: PersonId, sequences: set[SequenceId]
    ) -> list[HeldSequence]:
        """Lists the sequences that a batch or another set already holds.

        Use-case steps: UC-20 E4.1.

        Args:
            expert: A person with this identifier exists in the organisation (UC-20 E4.1).
            sequences: Every sequence named exists, read through the Media view (UC-20 E4.1).

        Returns:
            Each field of the result and the data it comes from:
            sequence: s.
            held_by: the open annotation batch that holds it (A6, C52.state).
            in_set: the released set not yet cut that holds it (A106; D-493).
        """
        # The expert is identified before the use case starts (P1, UC-20 pre) and sees what every
        # expert sees (UC-20 E4.1).
        del expert
        return self._find_holders(sequences)

    def list_individual_sightings(
        self, member: PersonId, individual: IndividualId
    ) -> list[SightingMedia]:
        """Lists the media of the earlier sightings of an individual.

        Each medium comes with when it was seen and the state of its file.

        Use-case steps: UC-02 V15.1, UC-48 main.2.

        Args:
            member: A person with this identifier exists and holds the annotator, expert, specialist
                role (UC-48 pre).
            individual: An individual with this identifier exists in the catalogue (UC-48 main.2,
                UC-02 V15.1).

        Returns:
            Each field of the result and the data it comes from:
            medium: the identifier of a medium of a sequence of a sighting (A79, A58).
            seen_at: the time of the medium, read through the view of Media (D-1038).
            file_state: the state of its file, read through the view of Media.
        """
        del member  # The local API's enforcement point checks her role (D-190).
        self._need_individual_row(individual)
        media = self._need(self._media, "the media view")
        sightings: list[SightingMedia] = []
        for sequence in self._individual_reads().sightings_of(individual):
            sightings.extend(
                SightingMedia(
                    medium=each.medium,
                    seen_at=each.taken_at,
                    file_state=_file_state(each.state),
                )
                for each in media.get_media(sequence)
            )
        return sightings

    def list_individuals(
        self, expert: PersonId, species: SpeciesId, characteristics: set[CharacteristicId]
    ) -> list[IndividualSummary]:
        """Lists the individuals of the species that carry the characteristics.

        Each individual comes with its code, best photo and number of sightings. Use-case steps:
        UC-49 main-retrieve.1, UC-49 main-update.1, UC-49 main-delete.1.

        Args:
            expert: A person with this identifier exists and holds the expert role (UC-49 pre).
            species: A species with this identifier exists on the list of species identified
                individually (UC-49 main-create.1, D-284).
            characteristics: Every characteristic she narrows by comes from the list of the species
                (UC-49 main-retrieve.1).

        Returns:
            Each field of the result and the data it comes from:
            individual: i.id.
            code: i.code (C46.code).
            characteristics: the identifiers of i.characteristics (A74).
            best_photo: the photo of i.referencePhotos (A75) marked best, or the newest (C48.best,
                C48.addedAt).
            sightings: i.sightingCount (C46.sightingCount, derived from A79).
        """
        del expert  # The local API's enforcement point checks her role (D-190).
        self._need_listed_species(species)
        reads = CatalogueReads(self._own.connection)
        listed_for_species = {found for found, _ in reads.characteristics_of(species)}
        if not characteristics <= listed_for_species:
            message = f"a characteristic to narrow by is not on the list of the species {species}"
            raise UnknownIdentifierError(message)
        individual_reads = self._individual_reads()
        summaries: list[IndividualSummary] = []
        for individual in reads.listed(species):
            row = reads.individual(individual)
            if row is None or row.code is None or not characteristics <= row.characteristics:
                continue
            photos = reads.photos(individual)
            summaries.append(
                IndividualSummary(
                    individual=individual,
                    code=row.code,
                    characteristics=row.characteristics,
                    best_photo=self._photo_views(photos[:1])[0] if photos else None,
                    sightings=len(individual_reads.sighting_tracks(individual)),
                )
            )
        return summaries

    def list_issued_assignments(
        self, coordinator: PersonId, batches: set[BatchId]
    ) -> list[AssignmentSummary]:
        """Lists the assignments that now exist on the batches.

        Use-case steps: UC-07 main.4, UC-07 V3.4.

        Args:
            coordinator: A person with this identifier exists in the organisation (UC-07 pre).
            batches: Every batch named exists in Annotation's store (UC-07 main.4, UC-07 V3.4, UC-07
                E8).

        Returns:
            Each field of the result and the data it comes from:
            assignment: a.id.
            batch: a.batch.id (A7).
            code: a.batch.code (C7.code).
            kind: a.kind (C8.kind, derived).
            state: a.state (C8.state, derived).
            sequences_left: a.batch.countSequencesLeft(holder), computed: the sequences the
                assignment covers that are not complete and that she has not answered.
            media_size: MediaView.totalSize(a.batch), in bytes (BC5 view).
            holder: a.holder.id (A8).
            sequence_count: a.batch.countSequences(), computed: the sequences the assignment covers.
        """
        del coordinator  # The enforcement point checks who acts (D-190).
        for identifier in batches:
            self._refuse_unknown_batch(identifier)
        issued = [
            row
            for row in DistributionReads(self._own.connection).of_batches(batches)
            if row.state is AssignmentState.ISSUED
        ]
        active_experts = self._find_active_experts()
        return [self._summarise_assignment(row.assignment, active_experts) for row in issued]

    def list_job_values(self, ml_practitioner: PersonId, job: ObservationFieldId) -> list[JobValue]:
        """Lists the values of the job's field, which a model's categories map to.

        Current and retired values both come, so that a model's category mapped to a retired value
        still shows that value's name. A restricted field that does not admit the ML practitioner
        gives no value (D-955). A field that Annotation's file does not hold raises the kernel's
        UnknownIdentifierError, which the local API answers with 404. Before the query runs, the
        role matrix refuses a person whom the people view does not hold with 403 ActOutsideRole,
        since she holds no role. Called directly, the query raises UnknownIdentifierError for her.
        Use-case steps: UC-28 main.1, UC-28 E5.2, UC-28 V4.1.

        Args:
            ml_practitioner: A person with this identifier exists and holds the ML practitioner role
                (UC-28 pre).
            job: An observation field with this identifier exists (UC-28 main.1).

        Returns:
            Each field of the result and the data it comes from:
            value: v.id; values come by name, compared without case and accents, and the name with
                its accents breaks a tie, as list_fields_to_answer orders fields.
            name: v.name as its author wrote it (C42.name; D-806, D-807).
            name_translations: the translations of v.name, at most one per language (C42.name;
                D-807, D-808).
            scientific_name: v.scientificName of a species (C43.scientificName); None for another
                value.
            rank: v.rank of a species (C43.rank); None for another value.
            status: Retired when v.retired (C42.retired), otherwise Current.
        """
        roles = (
            self._need(self._people, "the people view").get_person(ml_practitioner).roles_in_force
        )
        a_field = self._find_observation_field(job)
        # get_observation_field hides a restricted field from a person whom its readers do not
        # admit, and this query lists no value of that field to her either (D-955).
        if not may_answer(a_field.readers, roles):
            return []
        return job_values(a_field.values, FieldReads(self._own.connection).taxa_of(job))

    def list_known_individuals(
        self, annotator: PersonId, sequence: SequenceId, track: TrackId
    ) -> list[IndividualCard]:
        """Lists the known individuals of the track's species that the annotator can pick from.

        Individuals seen at this station come first, then the most recently seen. Use-case steps:
        UC-02 V15.1.

        Preconditions:
            P4: Her current answer on the species field of the track names a species identified
                individually (UC-02 V15, UC-02 V15.1, C43.identifiedIndividually).

        Args:
            annotator: A person with this identifier exists and holds the annotator role (UC-02
                V15.1).
            sequence: A sequence with this identifier exists (UC-02 V15.1).
            track: The track is a track of the sequence (UC-02 V15.1).

        Returns:
            Each field of the result and the data it comes from:
            individual: i.id.
            code: i.code (C46.code).
            characteristics: the identifier and wording of i.characteristics (A74, C47.wording).
            reference_photos: the medium, flank and file state of i.referencePhotos (A75, A76,
                C48.flank; file state from the BC5 view).
            last_seen: i.lastSeen (C46.lastSeen, derived from A79).
            seen_at_station: i.seenAt(the_station): a sighting of the individual has the station of
                her sequence; computed (operations catalog, UC-02 V15.1).
        """
        reads = self._individual_reads()
        species = reads.species_answered(annotator, track)
        # A species that the organisation does not tell apart has no individual to pick (UC-02
        # V15, P4); the screen then offers no pick.
        if species is None or not reads.identified_individually(species):
            return []
        return [
            IndividualCard(
                individual=each.known.individual,
                code=each.known.code or "",
                characteristics=tuple(
                    CharacteristicView(characteristic=identifier, wording=wording)
                    for identifier, wording in each.known.characteristics
                ),
                reference_photos=self._reference_photos_of(each.known),
                last_seen=dt.date.min if each.last_seen is None else each.last_seen.date(),
                seen_at_station=each.seen_at_station,
            )
            for each in self._sighted(species, sequence)
        ]

    def list_left_out_groups(
        self, coordinator: PersonId, request: PartitionRequest
    ) -> list[LeftOutGroup]:
        """Lists the groups of sequences that the partition leaves out, each with its cause.

        Use-case steps: UC-06 E1.1.

        Args:
            coordinator: A person with this identifier exists in the organisation (UC-06 E1.1).
            request: Every survey, station, deployment, camera, field and set that the request names
                exists (UC-06 E1.1).

        Returns:
            Each field of the result and the data it comes from:
            reason: the cause: no sequence in the scope, filters, held by an open batch, medium
                unverified or unreadable, every medium in the recycle bin or erased, withdrawn, or
                every field Final (UC-06 E1.1).
            count: the number of sequences or doubtful fields left out for that cause.

        Raises:
            ValueError: The batch size is under 1, or an annotation request asks a field that it
                may not ask, as get_partition_proposal lists.
            shared_kernel.errors.InvalidInputError: A review request holds a choice that
                get_partition_proposal refuses.
        """
        return list(self._cut(coordinator, request).left_out)

    def list_merged_individuals(self, expert: PersonId, merge: MergeId) -> list[IndividualDetail]:
        """Lists the individuals that a merge combined.

        Shows both individuals of an undone merge as they were before it, with their sightings,
        photos, characteristics and descriptions. Use-case steps: UC-49 V5.2.

        Preconditions:
            P3: The merge was undone (UC-49 V5.2).

        Args:
            expert: A person with this identifier exists and holds the expert role (UC-49 pre).
            merge: A merge with this identifier exists (UC-49 V5.2).

        Returns:
            Each field of the result and the data it comes from:
            view: the IndividualView of each individual of the merge, read as it stood before the
                merge (A77, A78).
            sightings: the sightings of each individual before the merge (A79).
            sequences_with_pending_answers: the sequences whose answers name the individual before
                its field is Final.
            flanks_without_photo: the flanks that no reference photo shows before the merge.
        """
        merged = CatalogueReads(self._own.connection).undone_merge(merge)
        if merged is None:
            message = f"the merge {merge} was not undone"
            raise UnknownIdentifierError(message)
        # The undoing gives each individual back the photos, characteristics and description that
        # it had, so each reads now as it stood before the merge. A sighting that became Final on
        # the code kept since the merge stays with it (D-1015).
        # One reader serves both details, so the query judges a waiting undoing once (QA-6).
        individual_reads = self._individual_reads()
        return [
            self._detail_of(expert, individual, individual_reads)
            for individual in (merged.kept, merged.absorbed)
        ]

    def list_merges(self, expert: PersonId, individual: IndividualId) -> list[MergeEntry]:
        """Lists the merges in which the individual took part.

        Only merges in force count. Use-case steps: UC-49 V5.1.

        Args:
            expert: A person with this identifier exists and holds the expert role (UC-49 pre).
            individual: An individual with this identifier exists in the catalogue (UC-49 V5.1).

        Returns:
            Each field of the result and the data it comes from:
            merge: m.id.
            kept: the code of m.kept (A77, C46.code).
            absorbed: the code of m.absorbed (A78, C46.code).
            made_by: the author in the envelope of the merge record (D-580).
            made_at: m.mergedAt (C49.mergedAt).
        """
        del expert  # The local API's enforcement point checks her role (D-190).
        self._need_individual_row(individual)
        people = self._need(self._people, "the people view")
        return [
            MergeEntry(
                merge=found.merge,
                kept=found.kept,
                absorbed=found.absorbed,
                made_by=people.display_name_of(found.author),
                made_at=found.merged_at,
            )
            for found in CatalogueReads(self._own.connection).merges_in_force(individual)
        ]

    def list_observation_fields(self, member: PersonId) -> list[ObservationFieldListItem]:
        """Lists the organisation's observation fields with their numbers of values.

        The numbers count current and retired values; a restricted field shows as hidden to a person
        whom its mark does not admit.

        Use-case steps: UC-43 main-list.1.

        Args:
            member: A person with this identifier exists and holds the expert or coordinator role
                (UC-43 pre).

        Returns:
            Each field of the result and the data it comes from:
            field: f.id.
            name: f.name (C41.name).
            hidden: f.readers (C41.readers) and her access.
            current_values: the values of f (A65) that are not retired (C42.retired).
            retired_values: the values of f (A65) that are retired (C42.retired).
        """
        roles = self._roles_of(member)
        listed = sorted(
            self._find_observation_fields(),
            key=lambda each: (normal_wording(each.name.original), str(each.id)),
        )
        return [each.summarise(hidden=not may_answer(each.readers, roles)) for each in listed]

    def list_taxonomic_groups(self, member: PersonId) -> list[TaxonomicGroupListItem]:
        """Lists the classes, orders and families from which people take their specialties.

        Each group of the organisation's species list comes once: the classes first, then the
        orders, then the families, and by name within a rank. The list is empty until the
        organisation gives its species table (UC-43 V2).

        Use-case steps: UC-36 main-create.1, UC-36 main-update.1, UC-36 V2.1, UC-36 V6.1.

        Args:
            member: A person with this identifier exists and holds the expert, specialist or
                coordinator role (UC-36 pre, D-768).

        Returns:
            Each field of the result and the data it comes from:
            group: g.id; of two groups with one rank and one name, the one with the first identifier
                (D-768).
            name: g.name (C80.name), in the order of the names within a rank.
            rank: g.rank (C80.rank): the classes first, then the orders, then the families.
        """
        the_organisation = self._need(self._people, "the people view").organisation_of(member)
        groups = FieldReads(self._own.connection).taxonomic_groups(the_organisation).values()
        # RANKS runs from the finest rank to the coarsest, and a coordinator reads the widest first.
        listed = sorted(
            groups, key=lambda each: (-RANKS.index(each.rank), normal_wording(each.name))
        )
        return [each.summarise() for each in listed]

    def list_offered_batches(
        self,
        annotator: PersonId,
        filter: BatchFilter,  # noqa: A002  # pylint: disable=redefined-builtin  # The catalog fixes this operation's parameters (S1 of D-1061).
    ) -> list[BatchOffer]:
        """Lists the batches that hold sequences the annotator can still answer.

        The filter, when she gives one, narrows the list. The list comes in the order of the
        recommendation, the recommended batch first: by priority, then by the kind she answers
        best, then by the shorter expected duration, then by code (UC-01 main.2, D-414, D-1114).

        Use-case steps: UC-01 main.1, UC-01 V3.1.

        Args:
            annotator: A person with this identifier exists in the organisation (UC-01 pre).
            filter: The contract states no precondition on this argument.

        Returns:
            Each field of the result and the data it comes from:
            batch: b.id.
            code: b.code (C7.code).
            survey: b.survey.id (A109, derived).
            deployments: the deployments that the batch's sequences come from, read through the
                Field register's view (D-1038).
            deployment_codes: the code of each of those deployments, in alphabetical order, read
                through the Field register's view (D-1038, D-1114).
            cameras: the cameras of those deployments, read through the Field register's view
                (D-1038).
            period: the period that the batch's sequences cover, read through the Media view
                (D-1038).
            sequences_left: b.countSequencesLeft(annotator), computed: the sequences not complete
                that she has not answered.
            people_count: b.countPeople(), computed sequence by sequence from the assignments and
                the answers.
            carries_proposals: b.carriesProposals(), computed when the batch is shown; no rule reads
                it.
            night_share: b.nightShare(), computed when the batch is shown; no rule reads it.
            difficulty: b.difficulty(): C7.difficultyOverride when set, else C7.computedDifficulty
                (derived).
            expected_duration: her sequences left, with and without proposals, times her median time
                for each kind, or the organisation's median before 30 answers.
            recommended_by: the criterion, among the three of UC-01 main.2, by which PACHA
                recommends this batch; empty for the others (UC-01 V3.2).
            asked_fields: the name of each field of b.askedFields whose readers include one of her
                roles, in the order of list_fields_to_answer (A92, D-955).
            duration_terms: for each kind, her sequences left, the median time that multiplies them
                and whether it is hers; expected_duration is the sum of the two products (D-414).

        Raises:
            AssignmentStillOpen: The person holds an unfinished assignment of this kind, Issued or
                Being worked (UC-01 E1, UC-01 E1.1).
        """
        self._refuse_open_assignment(annotator, AssignmentKind.ANNOTATION)
        times = self._sequence_times(annotator)
        shown = {
            offered.candidate.batch: offered
            for offered in (
                self._summarise_offer(b, annotator, times)
                for b in self._find_offered_batches(annotator, BatchKind.ANNOTATION)
            )
            if matches(
                filter,
                night=offered.candidate.night,
                with_proposals=offered.offer.carries_proposals,
            )
        }
        scores = self._kind_scores(annotator)
        candidates = [offered.candidate for offered in shown.values()]
        picked = recommend(candidates, scores)
        if picked is None:
            return []
        return [
            shown[each.batch].offer.model_copy(update={"recommended_by": picked.criterion})
            if each.batch == picked.batch
            else shown[each.batch].offer
            for each in in_recommendation_order(candidates, scores)
        ]

    def list_offered_review_batches(
        self, expert: PersonId, *, local_media_only: bool
    ) -> list[ReviewBatchOffer]:
        """Lists the review batches with doubtful fields that the expert may still answer.

        The expert's roles may answer the fields, and she has not answered them yet; the list keeps
        only the batches whose media this computer holds when asked.

        Use-case steps: UC-01 V1.1.

        Args:
            expert: A person with this identifier exists in the organisation (UC-01 V1.1).
            local_media_only: True keeps only the batches that have media and whose every
                medium lies in this computer's local store; the contract states no precondition
                on this argument.

        Returns:
            Each field of the result and the data it comes from:
            batch: b.id.
            code: b.code (C7.code).
            survey: b.survey.id (A109, derived).
            period: the period of the batch's sequences, read through the Media view (D-1038).
            doubtful_fields: the fields of the batch that the expert has not answered, each with its
                sequence, its field and FieldOfASequence.answersStillNeeded (A93,
                C51.answersStillNeeded). A Final field that waits for an expert needs one answer
                (UC-16 V14, D-731).
            holders: the holders of the batch's unfinished assignments (A7, A8).
            assignment: the unfinished assignment of the batch, when someone holds it (A7).
            fields_left: b.countFieldsLeft(expert), computed: the doubtful fields that she has not
                answered and that are not Final or wait for an expert while Final (D-731). A field
                whose answers she showed counts only while no other expert is active (UC-16 E9).

        Raises:
            AssignmentStillOpen: The person holds an unfinished assignment of this kind, Issued or
                Being worked (UC-01 E1, UC-01 E1.1).
        """
        self._refuse_open_assignment(expert, AssignmentKind.REVIEW)
        reading = self._need(self._people, "the people view").get_person(expert)
        roles = set(reading.roles_in_force)
        found = self._find_offered_batches(expert, BatchKind.REVIEW)
        if local_media_only:
            # The class diagram gives the media view no heldHere, so the contract's helper
            # compares the two sizes that the view gives, the form D-1120 gives such names. The
            # filter runs on the batches that the offer's other rules kept, so the refusal above
            # and the order below stand.
            media = self._need(self._media, "the media view")
            found = [b for b in found if held_here(media.total_size(b.id), media.local_size(b.id))]
        offers = [self._review_offer(b, expert, roles) for b in found]
        # The batches that nobody holds come first, then the codes in order (UC-01 V1.2, D-503).
        return sorted(offers, key=lambda o: (bool(o.holders), str(o.code)))

    def list_open_assignments(self, member: PersonId, holder: PersonId) -> list[AssignmentSummary]:
        """Lists the unfinished assignments that the holder has.

        These assignments are the ones that the holder can still work.

        Use-case steps: UC-02 E3.2, UC-36 E3.1, UC-16 E4.2.

        Preconditions:
            P3: The member is the holder, or a coordinator who asks about the holder (UC-02 E3.2,
                UC-16 E4.2, UC-36 E3.1).

        Args:
            member: A person with this identifier exists in the organisation (UC-02 E3.2).
            holder: A person with this identifier exists in the organisation (UC-36 E3.1).

        Returns:
            Each field of the result and the data it comes from:
            assignment: a.id.
            batch: a.batch.id (A7).
            code: a.batch.code (C7.code).
            kind: a.kind (C8.kind, derived).
            state: a.state (C8.state, derived).
            sequences_left: a.batch.countSequencesLeft(holder), computed: the sequences the
                assignment covers that are not complete and that she has not answered.
            media_size: MediaView.totalSize(a.batch), in bytes (BC5 view).
            holder: a.holder.id (A8).
            sequence_count: a.batch.countSequences(), computed: the sequences the assignment covers.

        Raises:
            shared_kernel.errors.UnknownIdentifierError: When the people view holds no person
                with the holder's identifier, against P2, so the local API answers 404.
        """
        del member  # The caller owns P3: she is the holder, or a coordinator who asks about her.
        # A holder whom the organisation lacks holds no rows, so the list would come back empty;
        # the people view refuses her identifier instead. The member acts, so the enforcement
        # point admits her by her roles in force (D-190).
        self._need(self._people, "the people view").get_person(holder)
        active_experts = self._find_active_experts()
        # A take that waits for its arrival is no assignment she can work yet (UC-01 main.4).
        return [
            self._summarise_assignment(held.assignment, active_experts)
            for held in self._find_open_assignments(holder, None)
            if held.counted
        ]

    def list_people_who_may_read(
        self, author: PersonId, sequence: SequenceId, field: ObservationFieldId
    ) -> list[str]:
        """Lists the display names of the active people who may read a message on the field.

        The person who writes may name only these people.

        Use-case steps: UC-45 V9.2.

        Args:
            author: A person with this identifier exists and holds a role that writes messages
                (UC-45 V9.2, UC-45 pre).
            sequence: A sequence with this identifier exists (UC-45 V9.2).
            field: An observation field with this identifier exists (UC-45 V9.2).
        """
        del author  # The local API's enforcement point has identified her (D-190).
        people = self._need(self._people, "the people view")
        a_field = self._find_field_of_the_conversation(sequence, field)
        # The barrier is the one that write_message refuses an addressee by, so the list offers
        # exactly the people whom she can name (UC-45 V9.2, E3).
        return sorted(
            people.display_name_of(active.person)
            for active in people.get_active_people()
            if a_field.reading_barrier_for(
                active.person,
                PersonReading(status=PersonStatus.ACTIVE, roles_in_force=active.roles_in_force),
            )
            is None
        )

    def list_person_answers(
        self, coordinator: PersonId, person: PersonId, assignment: AssignmentId | None
    ) -> list[AnswerComparison]:
        """Lists a person's answers beside the answers of the others on the same fields.

        The answers that differ come first.

        Use-case steps: UC-07 V1.1, UC-07 V2.1, UC-07 V5.1, UC-52 V8.1.

        Args:
            coordinator: A person with this identifier exists in the organisation (UC-52 V8.1, UC-07
                V1.1).
            person: A person with this identifier exists in the organisation (UC-52 V8.1, UC-07
                V1.1, UC-07 V2.1, UC-07 V5.1).
            assignment: When an assignment is given, it exists in Annotation's store and the person
                holds it (UC-52 V8.1, UC-07 V1.1).

        Returns:
            Each field of the result and the data it comes from:
            answer: a.id.
            sequence_field: a.fieldOfASequence.id (A80).
            answer_value: the name of the value she gave (A86).
            leading_answer: the field's leading answer among the others' (C51.lead).
            final_value: the field's Final value when it is Final (A84).
            differs: her answer differs from the leading answer.
        """
        people = self._need(self._people, "the people view")
        people.get_person(person)
        roles = people.get_person(coordinator).roles_in_force
        reads = DistributionReads(self._own.connection)
        if assignment is not None and reads.assignment(assignment).holder != person:
            message = f"{person} does not hold assignment {assignment}"
            raise ValueError(message)
        mine = reads.standing_answers(person, assignment)
        rows = reads.field_rows(field for _, field in mine)
        votes = reads.votes(rows)
        still_to_answer = self._still_to_answer(coordinator, roles)
        listed = [
            _Compared(
                answer,
                rows[field],
                next(vote.key for vote in votes[field] if vote.answer == answer),
                leading_answer(vote.key for vote in votes[field] if vote.person != person),
            )
            for answer, field in mine
            if readable(
                own=coordinator == person,
                final=rows[field].final,
                shown_by_her=coordinator in rows[field].shown_by,
                is_expert=Role.EXPERT in roles,
                still_to_answer=rows[field].sequence in still_to_answer,
            )
        ]
        return _comparisons(listed, reads)

    def list_range_violations(
        self, coordinator: PersonId, parameters: RuleParameters
    ) -> list[RangeViolation]:
        """Lists the parameters that lie outside their allowed range.

        Each parameter comes with its range and the other parameter that the range depends on.
        Use-case steps: UC-37 E1.1.

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-37
                pre).
            parameters: Every species, field and threat category proposal that the parameters name
                exists, and so does every species group that they name by its identifier (UC-37
                main.1, UC-37 V2.1).

        Returns:
            Each field of the result and the data it comes from:
            parameter: the name of the parameter whose value lies outside its range (C12, I-36).
            range: the range it should lie in, given the other values.
            dependent_on: the other parameter that sets the range; empty when the range is fixed.
        """
        the_organisation = self._need(self._people, "the people view").organisation_of(coordinator)
        return self._check_ranges(parameters, self._find_rule_in_force(the_organisation))

    def list_ready_replies(self, author: PersonId) -> list[ReadyReply]:
        """Lists the ready-made replies that the author may send.

        Use-case steps: UC-45 V6.1.

        Args:
            author: A person with this identifier exists in the organisation (UC-45 V6.1).

        Returns:
            Each field of the result and the data it comes from:
            text: the short reply, such as «I need to see the clip» (UC-45 V6.1); the sources give
                no model element that keeps the list, so ReadyReplies is a design constant.
        """
        del author  # The replies are the same for everybody who writes (UC-45 V6).
        return self._ready_replies()

    def list_refused_fields(
        self, member: PersonId, fields_of_a_sequence: set[FieldOfASequenceId], holder: PersonId
    ) -> list[RefusedField]:
        """Lists the fields that the person named cannot receive, each with the reason.

        Use-case steps: UC-19 E6.1.

        Args:
            member: A person with this identifier exists in the organisation (UC-19 E6.1).
            fields_of_a_sequence: Every field named exists in Annotation's store (UC-19 E6.1).
            holder: A person with this identifier exists in the organisation (UC-19 E6.1).

        Returns:
            Each field of the result and the data it comes from:
            field: f.id.
            reason: why the person cannot receive it: inactive, role missing, access ended, field
                not visible, already holds the batch, nothing left to answer, the rule needs no more
                people, already answered or already flagged (UC-19 E1, E6).
        """
        del member  # The local API's enforcement point checks that she is an expert (D-190).
        # The window finds a field's name by the identifier that it sent, and takes a field that the
        # list leaves out as one that she can receive. Each identifier therefore gets a refusal of
        # its own, also when two of them name tracks that a match made one animal (UC-19 E6.1).
        reading = self._need(self._people, "the people view").get_person(holder)
        refusals = {
            sent: self._find_field(self._field_on_the_animal(sent)).refusal_for(holder, reading)
            for sent in sorted(fields_of_a_sequence, key=str)
        }
        return [
            RefusedField(field=sent, reason=reason)
            for sent, reason in refusals.items()
            if reason is not None
        ]

    def list_refused_people(
        self,
        coordinator: PersonId,
        namings: set[BatchNaming],
        replaced_assignment: AssignmentId | None,
    ) -> list[RefusedPerson]:
        """Lists the named people that the rules refuse, each with the reason.

        Use-case steps: UC-07 main.3, UC-07 V1.1, UC-07 V3.3.

        Args:
            coordinator: A person with this identifier exists in the organisation (UC-07 pre).
            namings: Every batch and every person that the namings name exists (UC-07 main.3, UC-07
                V1.1, UC-07 V3.3).
            replaced_assignment: The replaced assignment, when one is given, exists (UC-07 V1.1).

        Returns:
            Each field of the result and the data it comes from:
            person: the person named.
            batch: the batch she is named on.
            reason: one of the refusals of UC-07 E2, E3, E6 and E7: inactive, role missing, access
                ended, field not visible, already holds the batch, nothing left to answer, the rule
                needs no more people.
            restricted_field: the restricted field that she may not see, when that is the reason
                (C41.readers; D-955).
        """
        people = self._need(self._people, "the people view")
        active_experts = self._find_active_experts()
        now = self._clock.now()
        found: dict[BatchId, Batch] = {}
        refused = []
        for naming in sorted(namings, key=lambda each: str(each.batch)):
            # The checks and their order are those of assign_batch, which places each person who
            # passes on the batch in memory, so the people named after her meet her place
            # (UC-07 E7).
            a_batch = found.get(naming.batch) or self._batch_to_assign(
                naming.batch, apart_from=replaced_assignment, active_experts=active_experts
            )
            found[naming.batch] = a_batch
            for named in sorted(naming.people, key=lambda each: str(each.person)):
                self._count_places(a_batch)
                refusal = _refusal_of(
                    a_batch,
                    named.person,
                    people.get_person(named.person),
                    access_ended=Role.SPECIALIST in a_batch.holding_roles()
                    and people.has_lost_specialist_access(named.person),
                )
                if refusal is None:
                    a_batch.add_assignment(
                        a_batch.assign(
                            named.person,
                            coordinator,
                            None,
                            identifier=AssignmentId(new_record_id(now)),
                            issued_at=now,
                        )
                    )
                    continue
                refused.append(
                    RefusedPerson(
                        person=named.person,
                        batch=naming.batch,
                        reason=refusal[0],
                        restricted_field=refusal[1],
                    )
                )
        return refused

    def list_review_assignments(self, specialist: PersonId) -> list[ReviewAssignmentSummary]:
        """Lists the review and escalation assignments that the specialist holds.

        Use-case steps: UC-16 V9.1.

        Preconditions:
            P2: The person holds the specialist role (UC-16 V9).

        Args:
            specialist: A person with this identifier exists in the organisation (UC-16 V9.1).

        Returns:
            Each field of the result and the data it comes from:
            assignment: a.id.
            batch: the batch of a review assignment (A7); empty for an escalation.
            field: the field of an escalation (A94); empty for a review batch.
            time_limit: the date her time limit ends (C8.issuedAt plus C8.timeLimit).
            assigned_by: the display name of the person who issued it (A25, through the people
                view).
        """
        reads = ReviewReads(self._own.connection)
        people = self._need(self._people, "the people view")
        return [
            ReviewAssignmentSummary(
                assignment=each,
                batch=batch,
                field=field,
                time_limit=reviewing.deadline_of(issued, limit),
                assigned_by=people.display_name_of(issuer),
            )
            for each, issuer, issued, limit in reads.review_assignments(specialist)
            for batch, field in [reads.review_summary(each)]
        ]

    def list_room_warnings(
        self, coordinator: PersonId, namings: set[BatchNaming]
    ) -> list[RoomWarning]:
        """Lists the people whose computers lack room for the batches named for them.

        Use-case steps: UC-07 main.3.

        Args:
            coordinator: A person with this identifier exists in the organisation (UC-07 main.3).
            namings: Every batch and every person that the namings name exists (UC-07 main.3).

        Returns:
            Each field of the result and the data it comes from:
            person: the person named.
            batch: the batch she is named on.
            media_size: MediaView.totalSize(batch), in bytes (BC5 view).
            free_room: the free disk space of her computer; storage data outside the conceptual
                model.
            room_above_floor: her free room minus the 2 GB floor; storage data outside the
                conceptual model.
        """
        del coordinator  # The enforcement point checks who acts (D-190).
        people = self._need(self._people, "the people view")
        media = self._need(self._media, "the media view")
        store = self._need(self._store, "the local store")
        # The disk that PACHA can read is this computer's own, so a person named who works on
        # another computer shows no warning here; her own computer refuses the media that do not
        # fit and tells the coordinators (UC-07 E8, D-593).
        here = people.person_of(self._key)
        free = store.free_bytes()
        warnings = []
        for naming in sorted(namings, key=lambda each: str(each.batch)):
            self._refuse_unknown_batch(naming.batch)
            size = media.total_size(naming.batch)
            for named in sorted(naming.people, key=lambda each: str(each.person)):
                people.get_person(named.person)
                above_floor = room_above_floor(free)
                if named.person == here and above_floor < size:
                    warnings.append(
                        RoomWarning(
                            person=named.person,
                            batch=naming.batch,
                            media_size=size,
                            free_room=free,
                            room_above_floor=above_floor,
                        )
                    )
        return warnings

    def list_rule_parameters(self, coordinator: PersonId) -> list[RuleParameterInfo]:
        """Lists the parameters of the consensus rule with their values, ranges and effects.

        Each parameter also comes with its default and its definition. Use-case steps: UC-37 main.1.

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-37
                pre).

        Returns:
            Each field of the result and the data it comes from:
            parameter: the name of the parameter (C12).
            value: its value in rule_in_force.
            default: its initial value in the model (C12).
            definition: its definition in the dictionary.
            effect: what it does to the vote.
            range: its range, which can depend on another value (I-36).
        """
        the_organisation = self._need(self._people, "the people view").organisation_of(coordinator)
        return self._find_rule_in_force(the_organisation).describe_parameters()

    def list_rule_violations(
        self, annotator: PersonId, sequence: SequenceId, answer: SequenceAnswer
    ) -> list[RuleViolation]:
        """Lists the consistency rules that the answer breaks.

        Each rule comes with the part of the answer that breaks it and whether it blocks the save.

        Use-case steps: UC-02 main.3.

        Args:
            annotator: A person with this identifier exists in the organisation (UC-02 pre).
            sequence: A sequence with this identifier exists, read through the Media view (UC-02
                main.3).
            answer: Every track, field and value that the answer names exists, and every track
                belongs to the sequence (UC-02 main.3, UC-02 E5.1).

        Returns:
            Each field of the result and the data it comes from:
            rule: the consistency rule broken, such as an individual without a species (UC-02 E5).
            track: the track of the answer that breaks it, when one does.
            field: the field of the answer that breaks it, when one does.
            severity: Error blocks the save; Warning asks for a second look (UC-02 E5.1).
        """
        roles = self._need(self._people, "the people view").get_person(annotator).roles_in_force
        connection = self._own.connection
        # The fields she owes are those that the sequence's batches ask of her roles, the same
        # rule that refuses the save with FieldWithoutAnswer (UC-02 E8).
        asked = connection.execute(
            "SELECT DISTINCT f.observation_field, COALESCE(o.readers, ?), o.camtrap_column"
            " FROM batch_membership m"
            " JOIN annotation_batch_asked_fields f ON f.annotation_batch = m.batch"
            " LEFT JOIN observation_field o ON o.id = f.observation_field"
            " WHERE m.sequence = ? AND m.held = 1 AND m.freed_because IS NULL",
            (FieldReaders.EVERY_MEMBER.value, str(sequence)),
        ).fetchall()
        owed = {
            ObservationFieldId(UUID(str(row[0])))
            for row in asked
            if may_answer(FieldReaders(str(row[1])), frozenset(roles))
        }
        # A count is measured against the tracks she answers as its species, so the rule needs
        # the fields that fill the Camtrap DP columns of the species and the count (UC-02 main.3).
        counts = {ObservationFieldId(UUID(str(row[0]))) for row in asked if row[2] == COUNT_COLUMN}
        species = {
            ObservationFieldId(UUID(str(row[0]))) for row in asked if row[2] == SPECIES_COLUMN
        }
        return rule_violations(answer, owed, counts, species)

    def list_scope_locks(self, coordinator: PersonId, scope: PartitionScope) -> list[LockConflict]:
        """Lists the levels of the scope that other coordinators have locked.

        Each level comes with its coordinator and the time the lock began.

        Use-case steps: UC-06 main.1.

        Preconditions:
            P3: She has not yet asked for the proposal, so the locks read now are those of other
                coordinators (UC-06 main.1, UC-06 E3).

        Args:
            coordinator: A person with this identifier exists in the organisation (UC-06 main.1).
            scope: Every survey, station, deployment, prioritised set and batch that the scope names
                exists (UC-06 main.1).

        Returns:
            Each field of the result and the data it comes from:
            holder: the coordinator who holds the lock (S12).
            since: when she locked the level (S12).
            asked_for: the scope she asked for (S12).
            asked_fields: the fields her request asks (S12).
            shared_levels: the levels that the two requests share (UC-06 E3.1).
        """
        covered = self._reads.sequences_of(scope)
        blocking = self._find_blocking_locks(coordinator, scope, sequences=covered)
        # A lock that came first holds, so the lists start with it (D-488).
        ordered = sorted(blocking, key=lambda lock: (lock.made_at, str(lock.id)))
        return [
            lock.summarise_conflict(scope, self._shared_levels(lock, covered)) for lock in ordered
        ]

    def list_scope_species(self, coordinator: PersonId, scope: ExportScope) -> list[ScopeSpecies]:
        """Lists the species that the export scope holds, with their sensitive mark.

        The organisation's list decides which species carry the mark. A species counts once a
        species field of a sequence of the scope is Final on it (UC-11 V1.1).

        Use-case steps: UC-11 V1.1.

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-11
                pre).
            scope: Every survey and deployment of the scope exists (UC-11 V1.1, UC-11 main.1).

        Returns:
            Each field of the result and the data it comes from:
            scientific_name: v.scientificName (C43.scientificName).
            sensitive: v.sensitive (C43.sensitive, derived from the rule version in force).
        """
        # The local API lets only a coordinator call it, so the query reads no role (QA-5).
        del coordinator
        media = self._need(self._media, "the media view")
        return scope_reads.species_in(self._own.connection, media.sequences_in_scope(scope))

    def list_sequence_counts_by_level(
        self, expert: PersonId, filters: AnalysisFilters
    ) -> set[EvidenceLevelCount]:
        """Counts the scope's sequences for each evidence level.

        Use-case steps: UC-21 E1.1.

        Preconditions:
            P3: The independence interval is more than 0 minutes (UC-21 E3).

        Args:
            expert: A person with this identifier exists in the organisation (UC-21 E1.1).
            filters: Every survey, deployment group, camera, card, individual and deployment that
                the filters name exists (UC-21 E1.1).

        Returns:
            Each field of the result and the data it comes from:
            level: each evidence level of the analysis.
            sequences: the sequences of the scope that the level would analyse: at the first levels,
                those with a Final or expert-reviewed field (C51.state); at the model level, those
                with a model label the current model automated (UC-21 E1.1; D-917).
        """
        del expert  # The local API's enforcement point checks that she is an expert (D-190).
        # The scope takes the survey, the deployments and the period of the filters. The cameras,
        # the cards and the deployment groups need reads of Media and the Field register that no
        # view gives yet, so they narrow nothing here. A track names its individual in
        # Annotation's own file, so that filter could narrow the scope; the planner decides when
        # (D-1114).
        period = filters.period
        sequences = self._reads.sequences_in(
            AgreementScope(
                surveys=frozenset() if filters.survey is None else frozenset({filters.survey}),
                deployments=filters.included_deployments,
                batches=frozenset(),
                people=frozenset(),
                period_start=None if period is None else period.start,
                period_end=None if period is None else period.end,
            )
        )
        reading = EscalationReads(self._own.connection)
        evidence = reading.evidence_of(sequences).values()
        counts = {
            EvidenceLevelCount(
                level=level, sequences=sum(1 for each in evidence if reaches(level, each))
            )
            for level in EvidenceLevel
            if level is not EvidenceLevel.MODELS_ONLY
        }
        labelled = self._labelled_by_models(reading.arrived_proposals(sequences))
        return counts | {
            EvidenceLevelCount(level=EvidenceLevel.MODELS_ONLY, sequences=len(labelled))
        }

    def _labelled_by_models(self, proposals: list[ArrivedProposal]) -> frozenset[SequenceId]:
        """Pick the sequences that the level of models alone would analyse (UC-21 E1.1)."""
        models = self._need(self._models, "the models view")
        runs = models.run_settings({each.run for each in proposals})
        # A recompute shows to its annotator alone, and a run that did not finish covers nothing,
        # so neither gives a label (D-835, D-570).
        return automatically_labelled(
            (each for each in proposals if each.run in runs and runs[each.run].counts_for_everyone),
            models.automated_categories(),
            models.comparison_automated_categories(),
        )

    def list_sequences_answered_in_assignment(
        self, annotator: PersonId, assignment: AssignmentId
    ) -> list[SequenceId]:
        """Lists the sequences the annotator answered through her assignment, the latest first.

        Use-case steps: UC-02 V10.1.

        Args:
            annotator: A person with this identifier exists in the organisation (UC-02 pre).
            assignment: An assignment with this identifier exists in Annotation's store (UC-02
                V10.1).
        """
        del annotator  # The answers of an assignment are its holder's (I-19).
        a_assignment = self._find_assignment(assignment)
        rows = self._own.connection.execute(
            "SELECT s.sequence, MAX(o.classification_timestamp) AS latest FROM answer a"
            " JOIN observation o ON o.id = a.id"
            " JOIN field_of_a_sequence s ON s.id = o.field_of_a_sequence"
            " WHERE a.assignment = ? GROUP BY s.sequence ORDER BY latest DESC, s.sequence",
            (str(a_assignment.id),),
        )
        return [SequenceId(UUID(str(row[0]))) for row in rows]

    def list_silent_assignments(self, coordinator: PersonId) -> list[SilentAssignment]:
        """Lists the assignments whose holders have not answered for the idle days.

        Use-case steps: UC-07 V6.1.

        Args:
            coordinator: A person with this identifier exists in the organisation (UC-07 V6.1).

        Returns:
            Each field of the result and the data it comes from:
            assignment: a.id.
            batch: a.batch.id (A7).
            person: a.holder.id (A8).
            since: the day of her last answer through the assignment, C8.lastAnswerAt, or the day it
                was issued, C8.issuedAt, when she has none (UC-07 V6.1).
        """
        return self._silent_assignments(coordinator, None)

    def list_species_list_ranks(self, coordinator: PersonId) -> list[TaxonRank]:
        """Lists the taxon ranks that the species list holds.

        The person then compares species answers at one of these ranks.

        Use-case steps: UC-09 E2.1.

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-09
                E2.1, UC-09 pre).
        """
        # The coordinator is identified before the use case starts (P1, UC-09 pre), and the species
        # list is the organisation's, so every coordinator reads the same ranks.
        del coordinator
        held = {
            TaxonRank(str(row[0]))
            for row in self._own.connection.execute("SELECT DISTINCT rank FROM species")
        }
        return [rank for rank in TaxonRank if rank in held]

    def list_target_fields(self, ml_practitioner: PersonId) -> list[TargetFieldOffer]:
        """Lists the observation fields that a retraining may target.

        The targets are the fields that are not restricted. PACHA offers only these fields (UC-34
        main.3, D-553).

        Use-case steps: UC-28 main.1, UC-34 main.2.

        Args:
            ml_practitioner: A person with this identifier exists and holds the ML practitioner role
                (UC-34 pre).

        Returns:
            Each field of the result and the data it comes from:
            field: f.id.
            name: f.name (C41.name).
        """
        raise NotImplementedError

    def list_threat_category_proposals(
        self, coordinator: PersonId
    ) -> list[ThreatCategoryProposalView]:
        """Lists the threat category proposals that the coordinator has not answered.

        Experts made the proposals.

        The proposals come from the species table. Use-case steps: UC-37 main.1, UC-37 V3.2.

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-37
                pre).

        Returns:
            Each field of the result and the data it comes from:
            proposal: p.id.
            species: p.species.id (A69).
            threat_list: p.threatList (C45.threatList).
            category: p.category (C45.category).
            proposed_by: the display name of p.proposedBy (A70).
            proposed_at: the time in the envelope of the proposal's record (D-580).
        """
        people = self._need(self._people, "the people view")
        pending = self._find_pending_proposals(people.organisation_of(coordinator))
        return [
            a_proposal.to_view(people.display_name_of(a_proposal.proposed_by))
            for a_proposal in sorted(pending, key=lambda each: each.id)
        ]

    def list_tracks(self, annotator: PersonId, sequence: SequenceId) -> list[TrackView]:
        """Lists the tracks of the sequence with their boxes and the annotator's answers.

        Use-case steps: UC-02 V1.3, UC-02 V1.5, UC-02 V5.4, UC-02 V7.2, UC-02 V7.4, UC-02 V8.1,
        UC-02 V13.2, UC-02 V14.2, UC-02 V14.4, UC-02 V15.3.

        Args:
            annotator: A person with this identifier exists and holds the annotator role (UC-02
                pre).
            sequence: A sequence with this identifier exists (UC-02 V1.3).

        Returns:
            Each field of the result and the data it comes from:
            track: t.id.
            observation_type: t.kind (C37.kind, derived).
            best_view: t.bestView(), the medium where the boxes of the track show the animal best;
                computed (operations catalog, UC-02 main.1).
            boxes: the boxes of the track that she sees: her own, and the proposal's unless the
                batch is blind (C11, A13, A59; UC-02 V17.1); a box not saved shows as a suggestion
                (UC-02 V1.3).
            field_answers: her current answers on the fields of the track (A83, A80, A11; C112).
            behaviour_spans: the behaviour spans of her answers on the track (A88, C50).
            individual: the code of the individual her answer names (A87, C46.code).
            following_progress: the progress of the background following of the animal; screen state
                that nothing keeps (operations catalog, UC-02 main.1), empty when none runs.

            The answers, the spans and the individual leave out each field restricted from her
            roles (UC-02 E15.1, UC-43 V5.2, D-955).
        """
        answer = self.get_current_answer(annotator, sequence)
        given = {} if answer is None else {each.track: each for each in answer.track_answers}
        media = tuple(self._need(self._media, "the media view").get_media(sequence))
        tracks = self._track_views(
            sequence,
            given,
            media,
            hidden=self._hidden_boxes(sequence, annotator),
            viewer=annotator,
            blind=self._blind_for(annotator, sequence),
        )
        # The window replaces the tracks of the open sequence with these, so a value of a field
        # restricted from her stays out here too (UC-02 E15.1).
        return list(
            without_restricted_answers(self._own.connection, tracks, self._roles_of(annotator))
        )

    def list_uncarried_filters(
        self,
        coordinator: PersonId,
        scope: ConsultScope,
        filters: SequenceFilters,
        partition_kind: PartitionKind,
    ) -> list[str]:
        """Lists the filters that a partition of the given kind would not carry over.

        Use-case steps: UC-52 V3.1.

        Args:
            coordinator: A person with this identifier exists in the organisation (UC-52 V3.1).
            scope: Every survey, station, deployment and prioritised set that the scope names
                exists, read through the Field register view and Annotation's store (UC-52 V3.1).
            filters: When the filters name a card, a batch or a person who answered, each exists
                (UC-52 V3.1).
            partition_kind: The contract states no precondition on this argument.

        Returns:
            Each field of the result and the data it comes from:
            result: the names of her filters that Partition sequences into batches cannot carry,
                such as a code, a card or who answered (UC-52 V3.2).
        """
        # The rule reads neither: a partition carries the scope itself (UC-52 V3.2).
        del coordinator, scope
        return uncarried_filters(filters, partition_kind)

    def list_unreplied_final_doubts(self, annotator: PersonId) -> list[FlaggedDoubt]:
        """Lists the annotator's flagged answers on fields that became Final before a reply came.

        Use-case steps: UC-45 E5.1.

        Args:
            annotator: A person with this identifier exists in the organisation (UC-45 E5.1).

        Returns:
            Each field of the result and the data it comes from:
            sequence: a.fieldOfASequence.sequence.id (A80, A81).
            field: the name of the flagged observation field (A82).
            station_code: the station code of the sequence's deployment, through the Field register
                view (BC4, D-1038).
        """
        return self._flagged_doubts(annotator, replied=False)

    def list_waiting_sequences(
        self, coordinator: PersonId, batch: BatchId
    ) -> list[WaitingSequence]:
        """Lists the sequences of the batch that wait for an annotator.

        Use-case steps: UC-06 main.4, UC-07 main.1.

        Args:
            coordinator: A person with this identifier exists in the organisation (UC-06 main.4).
            batch: A batch with this identifier exists in Annotation's store (UC-06 main.4).

        Returns:
            Each field of the result and the data it comes from:
            sequence: s.id.
            waiting_fields: the fields of the sequence that the batch asks and that are not Final
                (A92, C51.state).
        """
        del (
            coordinator
        )  # P1: PACHA identifies her before the call, and no read depends on who asks.
        members = self._own.connection.execute(
            "SELECT sequence FROM batch_membership WHERE batch = ? AND held = 1 ORDER BY sequence",
            (str(batch),),
        ).fetchall()
        asked = [
            ObservationFieldId(UUID(r[0]))
            for r in self._own.connection.execute(
                "SELECT observation_field FROM annotation_batch_asked_fields"
                " WHERE annotation_batch = ? ORDER BY observation_field",
                (str(batch),),
            )
        ]
        tables = {field: self._field_rows(field) for field in asked}
        waiting: list[WaitingSequence] = []
        for (identifier,) in members:
            sequence = SequenceId(UUID(identifier))
            # A field that waits in the review queue is no longer asked of the annotators (D-692).
            needed = frozenset(
                field
                for field in asked
                if not (
                    sequence in tables[field] and all(r.is_done for r in tables[field][sequence])
                )
            )
            if needed:
                waiting.append(WaitingSequence(sequence=sequence, waiting_fields=needed))
        return waiting

    def lock_partition(
        self, coordinator: PersonId, lock: PartitionLockId, scope: PartitionScope
    ) -> None:
        """Locks the scope against a second partition while the coordinator works on it.

        Use-case steps: UC-06 V9.1, UC-06 V11.2, UC-06 E3.2, UC-06 E6.2, UC-06 main.2, UC-06 V3.2,
        UC-06 V5.3.

        Preconditions:
            P4: No annotation request touches the scope's sequences before the lock: the request is
                annotation or review, and the two never block each other (UC-06 main.2, UC-06 E2,
                UC-06 E5).

        Postconditions:
            Q1: The new lock of the scope names her as its holder.

        Arrival:
            Two coordinators that lock one level together are judged on arrival: the earlier record
            holds the lock (UC-06 main.2; D-535, D-370).

        Records:
            PartitionLock (D-265, D-580, D-535).

        Args:
            coordinator: A person with this identifier exists in the organisation (UC-06 pre).
            lock: The lock identifier is fresh, or it is the coordinator's own lock being made again
                (UC-06 main.2, UC-06 E6.2).
            scope: Every survey, station, deployment, prioritised set and batch that the scope names
                exists (UC-06 main.1).

        Raises:
            LevelLockedByAnotherCoordinator: Another coordinator holds a lock on a level that the
                scope shares (UC-06 E3, UC-06 E6.2).
            ValueError: The lock identifier names the lock of another coordinator or of another
                scope, which breaks P2.
        """
        now = self._clock.now()
        sequences = self._reads.sequences_of(scope)
        blocking = self._find_blocking_locks(coordinator, scope, sequences=sequences)
        if blocking:
            message = "another coordinator holds a lock on sequences that this level shares"
            raise LevelLockedByAnotherCoordinator(message)
        existing = self._lock_if_any(lock)
        if existing is None:
            new_lock = PartitionLock.create(
                lock, coordinator, scope, sequences=sequences, made_at=now
            )
            self._outbox.append(self._own_record(new_lock, coordinator, now))
        elif existing.holder != coordinator or existing.scope != scope:
            # The caller owns P2: an identifier names one lock of one coordinator and one scope.
            message = f"the lock identifier {lock} names another lock"
            raise ValueError(message)
        # Her computer marks the lock alive from now on; a lock of hers that lapsed and that she
        # makes again lives again (UC-06 E6.2, D-904).
        self._heartbeats.mark_alive(lock, now)

    def mark_time_estimated(
        self, annotator: PersonId, sequence: SequenceId, field: ObservationFieldId
    ) -> None:
        """Marks as estimated the time at which an answer written offline was written.

        Use-case steps: UC-02 E12.2.

        Preconditions:
            P4: She has a Current answer of her own on that field of the sequence that she wrote
                offline (UC-02 E12.2).

        Postconditions:
            Q1: The answer marks its time as estimated.

        Records:
            Answer (D-265, D-580).

        Args:
            annotator: A person with this identifier exists in the organisation (UC-02 E12.2).
            sequence: A sequence with this identifier exists, read through the Media view (UC-02
                E12.2).
            field: An observation field with this identifier exists in the organisation (UC-02
                E12.2).
        """
        written_offline = self._find_answer_of(annotator, sequence, field)
        made_at = self._clock.now()
        # A mark is a new version that supersedes the answer's first record and holds the whole
        # answer; the first record keeps its false mark in the history (D-265, D-580). An answer
        # already marked gets no second version.
        records = [
            self._answer_version(answer.mark_time_estimated(), annotator, made_at)
            for answer in written_offline
            if not answer.time_estimated
        ]
        if records:
            self._outbox.append(*records)

    def mark_values_shown_first(
        self, member: PersonId, field: ObservationFieldId, values: set[FieldValueId]
    ) -> None:
        """Marks the values that the field shows first to annotators.

        Use-case steps: UC-43 V4.1.

        Preconditions:
            P4: The field is not hidden from her: it is unrestricted, or its mark admits her (UC-43
                main-update.1, UC-43 main-retrieve.2, D-360, D-955).

        Postconditions:
            Q1: The marked values are the ones annotators see first, and no other value of the field
                is.

        Records:
            FieldValue (D-265, D-580).

        Args:
            member: A person with this identifier exists and holds the expert or coordinator role
                (UC-43 pre).
            field: An observation field with this identifier exists (UC-43 main-update.1, UC-43
                main-delete.1).
            values: Every marked value belongs to the field (UC-43 V4.1).
        """
        a_field = self._find_observation_field(field)
        refuse_foreign_values(values, [each.id for each in a_field.values])
        now = self._clock.now()
        versions = a_field.mark_shown_first(values, made_at=now)
        if versions:
            # A value that has the mark it should have writes nothing, so a call that changes no
            # mark writes no act (UC-43 V4).
            self._outbox.append(*(self._version_record(each, member, now) for each in versions))

    def merge_individuals(self, expert: PersonId, merge: IndividualMerge) -> None:
        """Creates a merge of two individuals: the one kept and the one it absorbs.

        An expert found that both describe one animal. Use-case steps: UC-49 V1.1.

        Preconditions:
            P3: The two are different individuals, and the characteristics she keeps come from the
                two (UC-49 V1.1, I-17).

        Postconditions:
            Q1: A new merge exists.
            Q2: The merge records when it was made.
            Q3: The merge names the individual whose code stays.
            Q4: The merge names the individual that joins it.
            Q5: If the absorbed individual has photos: every reference photo of the absorbed
                individual moves to the code kept.
            Q6: The code kept carries the characteristics she named.
            Q7: If she named a description: the code kept takes the description she named.

        Arrival:
            The merge counts once it arrives; the sightings and the answers that named the absorbed
            individual then count for the code kept, and the consensus rule judges again each
            individual field not yet Final (UC-49 V1.1, V1.2; D-286).

        Records:
            Merge (D-265, D-580).
            ReferencePhoto (D-265, D-580).
            Individual (D-265, D-580).

        Args:
            expert: A person with this identifier exists and holds the expert role (UC-49 pre).
            merge: Both individuals exist (UC-49 V1.1).

        Raises:
            IndividualsCannotMerge: The two are of different species, or they appear together on two
                tracks of one sequence (UC-49 E4, I-17, D-450).
            IndividualMergedOrDeleted: Another expert merged or deleted one of the two individuals
                after she chose them (UC-48 E5, UC-49 E3).
        """
        kept = self._find_individual(merge.kept)
        absorbed = self._find_individual(merge.absorbed)
        refuse_unfit_merge(merge, kept, absorbed)
        # The guards read what the file holds now, since another computer may have changed the
        # two individuals after she chose them (X1, X2; s12.1, pp. 218-219).
        if kept.refusal_with(absorbed) is not None:
            raise IndividualsCannotMerge
        if {kept.get_state(), absorbed.get_state()} & {
            IndividualState.MERGED,
            IndividualState.DELETED,
        }:
            raise IndividualMergedOrDeleted
        now = self._clock.now()
        new_merge = kept.merge_with(absorbed, made_at=now)
        # A description that she left empty keeps the one the individual has (Q7).
        revised = kept.revise(set(merge.characteristics), merge.description or None, made_at=now)
        moved = absorbed.move_photos_to(revised, merge=new_merge, made_at=now)
        self._outbox.append(
            self._version_record(new_merge, expert, now),
            *(self._version_record(photo, expert, now) for photo in moved),
            self._version_record(revised, expert, now),
        )

    def merge_values(
        self,
        member: PersonId,
        field: ObservationFieldId,
        replaced_values: set[FieldValueId],
        new_value: ValueDraft,
    ) -> None:
        """Replaces several values by one, and keeps the old ones as replaced.

        A call that comes round the screen is refused as an invalid input when the field is fixed or
        takes no values, a merged value does not belong to the field, she merges no value, or the
        new value lacks its name, or its scientific name for the species field. Use-case steps:
        UC-43 V3.1.

        Preconditions:
            P4: The field takes a list of values, is not fixed and is not hidden from her (UC-43
                V3.1, D-802).

        Postconditions:
            Q1: If the field is not the species field, and the name is free: one new value exists
                for each row.
            Q2: If the field is the species field, and the name is free: one new species exists for
                each row.
            Q3: The value takes the name of the row, with its translations.
            Q4: If the row gives a definition: the value takes its one-line definition.
            Q5: The value records when it was added, so only later answers vote on it.
            Q6: The value belongs to the field.
            Q7: If the row gives a term: the value names the Camtrap DP term it exports as.
            Q8: If the field is the species field: the species takes its scientific name.
            Q9: If the field is the species field: the species takes the rank of its name.
            Q10: If the field is the species field and the row gives a guild: the species takes the
                feeding guild of its row.
            Q11: Each merged value is retired; the answers under it stay as they were given.
            Q12: Each merged value names the value that replaces it.
            Q13: If the field is the species field: each new species takes the threat categories and
                the sensitive mark of the value it replaces, until a coordinator changes them in
                UC-37.

        Records:
            FieldValue (D-265, D-580).
            Species (D-265, D-580).
            SpeciesConsensusSetting (D-265, D-580).

        Args:
            member: A person with this identifier exists and holds the expert or coordinator role
                (UC-43 pre).
            field: An observation field with this identifier exists (UC-43 main-update.1, UC-43
                main-delete.1).
            replaced_values: Every value she merges belongs to the field (UC-43 V3.1).
            new_value: The contract states no precondition on this argument.

        Raises:
            NameAlreadyHeld: Another field, or another value of the field that she does not merge,
                holds the name of the new value; retired ones count (UC-43 E1, I-72).
        """
        self._replace_values(member, field, replaced_values, [new_value], exempt=replaced_values)

    def open_field_answers(
        self, coordinator: PersonId, fields_of_a_sequence: set[FieldOfASequenceId]
    ) -> None:
        """Creates a shown field for each field whose answers the coordinator opens on purpose.

        Use-case steps: UC-07 V1.1, UC-07 V2.1, UC-07 V5.1, UC-47 main.1, UC-52 main.3, UC-52
        main.4a, UC-52 V8.2a, UC-52 V5.1.

        Preconditions:
            P3: She has seen the warning that each field then leaves her review work, and confirmed
                (UC-52 main.3, UC-52 post, D-744).

        Postconditions:
            Q1: For each field f of todo: a new shown field exists for each field she opens.
            Q2: For each field f of todo: the coordinator showed the answers of that field on
                purpose.
            Q3: For each field f of todo: the shown field records the moment.

        Arrival:
            A field she opened that is already Final keeps her answers; PACHA records each Final
            field she opens, and the derived random check leaves it out of her reviews (UC-52 post;
            D-782, D-1085).

        Records:
            ShownField (D-265, D-580).

        Args:
            coordinator: A person with this identifier exists in the organisation (UC-52 main.3,
                UC-07 V1.1, UC-47 main.1).
            fields_of_a_sequence: Every field named exists in Annotation's store (UC-52 main.3,
                UC-52 V5.1, UC-07 V1.1, UC-07 V2.1, UC-07 V5.1, UC-47 main.1).

        Raises:
            shared_kernel.errors.UnknownIdentifierError: A field named does not exist, against
                P2, so the local API answers 404; nothing is written.
        """
        # The fields are read first, so one unknown identifier breaks P2 and refuses the whole act
        # before any record is written.
        todo = self._not_yet_shown(coordinator, self._find_fields_by_id(fields_of_a_sequence))
        self._show(coordinator, todo, closes_answers=False)

    def open_field_disagreements(
        self,
        coordinator: PersonId,
        scope: AgreementScope,
        field: ObservationFieldId,
        taxon_rank: TaxonRank | None,
    ) -> None:
        """Creates a shown field on each sequence of the scope where people disagree.

        The shown fields are for the observation field, and the coordinator confirms the warning
        first.

        Use-case steps: UC-09 V3.2.

        Preconditions:
            P4: She has seen the warning that the field then leaves her review work on those
                sequences, and confirmed (UC-09 V3.2, UC-09 V3.3, D-744).

        Postconditions:
            Q1: For each field f of disagreeing: a new shown field exists for each field she opens.
            Q2: For each field f of disagreeing: the coordinator showed the answers of that field on
                purpose.
            Q3: For each field f of disagreeing: the shown field records the moment.

        Arrival:
            When she is the only active expert, each field also joins the coordinators' list
            «necesita otro experto o un especialista» (UC-09 V3.3; D-941).

        Records:
            ShownField (D-265, D-580).

        Args:
            coordinator: A person with this identifier exists in the organisation (UC-09 V3.2).
            scope: Every survey, deployment, batch and person that the scope names exists (UC-09
                V3.2).
            field: An observation field with this identifier exists (UC-09 V3.2).
            taxon_rank: The contract states no precondition on this argument.
        """
        sequences = sorted(self._reads.sequences_in(scope), key=str)
        disagreeing = self._find_disagreeing_fields(sequences, field, taxon_rank, coordinator)
        self._show(coordinator, disagreeing, closes_answers=False)

    def open_field_messages(
        self, coordinator: PersonId, sequence: SequenceId, field: ObservationFieldId
    ) -> None:
        """Records that the coordinator chose to read the messages about a field not yet Final.

        The choice takes the field out of her review work.

        Use-case steps: UC-45 V8.4.

        Preconditions:
            P4: The field is not yet Final and she has not shown it before, because the messages
                about a Final field are visible without this act (UC-45 V8.1, UC-45 V8.2).
            P5: She has seen the warning that the field then leaves her review work and confirmed
                (UC-45 V8.3, UC-45 V8.4, D-744).

        Postconditions:
            Q1: A new shown field exists.
            Q2: The coordinator showed the answers of that field on purpose.
            Q3: The shown field records the moment.

        Records:
            ShownField (D-265, D-580).

        Args:
            coordinator: A person with this identifier exists in the organisation (UC-45 V8.4).
            sequence: A sequence with this identifier exists, read through the Media view (UC-45
                V8.4).
            field: The observation field exists and the sequence has a field of it (UC-45 V8.2,
                UC-45 V8.4).
        """
        a_field = self._find_field_of_the_conversation(sequence, field)
        a_field.refuse_unless_hidden_from(coordinator)
        shown_at = self._clock.now()
        shown = a_field.open_for(coordinator, shown_at)
        self._outbox.append(self._own_record(shown, coordinator, shown_at))

    def open_reply(self, annotator: PersonId, sequence: SequenceId) -> None:
        """Records when the annotator opened the reply to her doubt.

        The operation closes her answers on that sequence.

        Use-case steps: UC-45 V3.2.

        Preconditions:
            P3: She has a flagged answer on the sequence whose field is Final and carries a reply
                (UC-45 V3.1, UC-45 V3.2).

        Postconditions:
            Q1: For each answer a in flagged: the answer records when she opened the reply, so her
                answers on the sequence close.

        Arrival:
            An answer of hers that is stamped after the opening is not counted (UC-45 V3.3; D-717,
            CE-7).

        Records:
            Answer (D-265, D-580).

        Args:
            annotator: A person with this identifier exists in the organisation (UC-45 V3.2).
            sequence: A sequence with this identifier exists, read through the Media view (UC-45
                V3.2).
        """
        # A call that breaks P3 finds no such answer and writes nothing: an answer that no reply
        # waits for closes nothing, since a field that became Final without a reply leaves her
        # answers open (UC-45 E5).
        opened_at = self._clock.now()
        records = [
            self._answer_version(answer.open_reply(opened_at), annotator, opened_at)
            for answer in self._find_unopened_replies(annotator, sequence)
        ]
        if records:
            self._outbox.append(*records)

    def open_sequence_answers(self, coordinator: PersonId, sequence: SequenceId) -> None:
        """Records that the coordinator showed on purpose the answers on a sequence.

        The coordinator still had to answer the sequence in a batch she holds; her answers on that
        sequence close, and others answer it.

        Use-case steps: UC-07 V1.1, UC-07 V2.1, UC-07 V5.1, UC-52 main.4a, UC-52 V8.2a.

        Preconditions:
            P3: She has seen the warning that her answers on the sequence then close and others
                answer it, and confirmed (UC-52 post, D-1018).

        Postconditions:
            Q1: For each field f of todo: a new shown field exists for each field she opens.
            Q2: For each field f of todo: the coordinator showed the answers of that field on
                purpose.
            Q3: For each field f of todo: the shown field records the moment.

        Arrival:
            Her answers on the sequence close once the shown fields exist, since an answer locks
            when she shows the answers of its sequence (UC-52 post; C112.locked, D-1018).

        Records:
            ShownField (D-265, D-580).

        Args:
            coordinator: A person with this identifier exists in the organisation (UC-52 main.4a,
                UC-07 V1.1).
            sequence: A sequence with this identifier exists, read through the Media view (UC-52
                main.4a, UC-07 V1.1, UC-07 V2.1, UC-07 V5.1, UC-52 V8.2a).
        """
        todo = self._not_yet_shown(coordinator, self._find_fields(sequence))
        self._show(coordinator, todo, closes_answers=True)

    def place_box(self, annotator: PersonId, sequence: SequenceId, placement: BoxPlacement) -> None:
        """Creates a placed bounding box on a frame of the sequence.

        The box belongs to a track or to a new animal.

        The annotator draws, moves or confirms the box. Use-case steps: UC-02 V1.2, UC-02 V1.4,
        UC-02 V9.2, UC-02 V14.1, UC-02 V17.2.

        Preconditions:
            P3: She holds an assignment on a batch that holds the sequence (UC-02 pre).

        Postconditions:
            Q1: If no track is named, so the box or the stretch starts a new animal: a new track
                exists for the new animal.
            Q2: If no track is named, so the box or the stretch starts a new animal: the track
                belongs to the sequence.
            Q3: If no track is named, so the box or the stretch starts a new animal: the track takes
                the next number of the sequence, counted after the link exists (Object-Oriented
                Analysis and Design for Information Systems, §12.6.7, p. 237).
            Q4: If no track is named, so the box or the stretch starts a new animal: the annotator
                made the track.
            Q5: If no track is named, so the box or the stretch starts a new animal: a field of the
                sequence exists for the new track.
            Q6: If no track is named, so the box or the stretch starts a new animal: the field
                belongs to the sequence.
            Q7: If no track is named, so the box or the stretch starts a new animal: the field is
                the «Tipo de observación» field.
            Q8: If no track is named, so the box or the stretch starts a new animal: the field is
                the field of the new track.
            Q9: If she has no current answer on the «Tipo de observación» field of the track yet:
                her answer on the track exists; she gives its value later.
            Q10: If she has no current answer on the «Tipo de observación» field of the track yet:
                she is its author.
            Q11: If she has no current answer on the «Tipo de observación» field of the track yet:
                the answer is on the field of the track.
            Q12: If she has no current answer on the «Tipo de observación» field of the track yet:
                the answer came through her assignment (I-19).
            Q13: If she has no current answer on the «Tipo de observación» field of the track yet:
                the answer records when it was made.
            Q14: A new bounding box exists.
            Q15: The box belongs to her answer on the track (I-12).
            Q16: The box lies on the medium of its frame.
            Q17: The box keeps the rectangle she drew.
            Q18: The box records that a person placed it (D-469).
            Q19: If the frame is on a clip: a box on a clip keeps how far into the clip its frame
                lies.

        Arrival:
            The record counts only when it arrives while her assignment is open, as her answers do;
            otherwise it stays in the history (UC-02 E4, E9, E13; D-370).

        Records:
            Track (D-265, D-580).
            FieldOfASequence (D-265, D-580).
            Answer (D-265, D-580).
            BoundingBox (D-265, D-580, D-469).

        Args:
            annotator: A person with this identifier exists and holds the annotator role (UC-02
                pre).
            sequence: A sequence with this identifier exists (UC-02 V1.2).
            placement: The track it names, if any, is a track of the sequence (UC-02 V1.2, UC-02
                V14.1). The frame lies on a medium of the sequence (UC-02 V1.2, I-12).

        Raises:
            AssignmentNoLongerOpen: Her assignment was replaced, cancelled or handed back from
                another computer, or its batch was cancelled, while she worked (UC-02 E4, UC-02 E9,
                UC-02 E13).
            SequenceNoLongerInBatch: A coordinator freed the sequence from the batch while she
                worked (UC-02 E10, UC-06 V8).
        """
        a_assignment = self._working_assignment(annotator, sequence)
        type_field = self._find_type_field()
        made_at = self._clock.now()
        records: list[Record] = []
        if placement.track is None:
            # A box with no track starts a new animal, whose track and field come first, since
            # her answer and its box name them (fragment NP of the sequence diagram).
            new_track = Track.create(
                sequence,
                self._count_tracks(sequence) + 1,
                TrackOrigin.DRAWN,
                made_at=made_at,
            )
            a_field = new_track.add_field(sequence, self._answer_rules(type_field))
            records.extend(
                (
                    self._own_record(new_track, annotator, made_at),
                    self._field_record(a_field, annotator, made_at),
                )
            )
        else:
            a_field = self._need_type_field_on(sequence, placement.track, type_field)
        opened, new_box = a_field.place_box(
            annotator,
            a_assignment,
            placement,
            her_answer=self._find_her_answer(annotator, a_field.id),
            made_at=made_at,
        )
        self._check_frame(sequence, new_box)
        if opened is not None:
            records.append(self._own_record(opened, annotator, made_at))
        records.append(self._box_record(new_box, annotator, made_at))
        self._append_on_her_tracks(annotator, records)

    def prepare_calibration(self, organisation: OrganisationId) -> None:
        """Tells every coordinator, at the scheduled time, that a calibration awaits.

        The Clock sets off the notice, and the operation saves no values.

        Use-case steps: UC-47 V1.1.

        Preconditions:
            P2: The organisation has a calibration schedule, so its Clock is on (UC-47 V1.1, D-712).

        Postconditions:
            Q1: Every coordinator is told that a calibration awaits, with no values. The Desktop
                shell keeps the notice, which the conceptual model leaves out (Object-Oriented
                Analysis and Design for Information Systems, §12.6.11, p. 240).

        Records:
            CalibrationPrepared (D-265, D-580, D-712).

        Args:
            organisation: An organisation with this identifier exists (UC-47 V1.1).
        """
        # The Clock saves no values: the coordinator who opens the calibration has it computed
        # afresh on her computer, so the notice carries only who is told (UC-47 V1.2, D-712).
        people = self._need(self._people, "the people view")
        coordinators = {
            person.person
            for person in people.get_active_people()
            if Role.COORDINATOR in person.roles_in_force
        }
        # The Clock runs on the computer of the first coordinator to synchronise, so the record
        # names the coordinator whose key signs it here: the arrival check refuses a record whose
        # author does not hold the key that signed its file (D-580). Until that key's holder is a
        # coordinator in force, no record of hers could tell anyone, so none is written.
        author = people.person_of(self._key)
        if author is None or author not in coordinators:
            return
        made_at = self._clock.now()
        prepared = CalibrationPrepared.create(organisation, coordinators, made_at=made_at)
        self._outbox.append(
            self._record_of(
                CalibrationPrepared.record_type, prepared.body(), author, made_at, prepared.id
            )
        )

    def reassign_assignment(
        self,
        coordinator: PersonId,
        assignment: AssignmentId,
        new_holder: PersonId,
        reason: str,
        discarded_fields: set[ObservationFieldId],
    ) -> None:
        """Closes the assignment as Reassigned and issues a new one to the person named.

        The new assignment covers the same batch, and the operation discards the replaced person's
        answers on the named fields.

        An escalation has no batch. Its new assignment is an escalation of the fields that still
        wait for the replaced person and that the person named has neither answered nor flagged,
        and one record holds it with the reassignment (UC-19 E6, E7, E10.1, D-544). X2 and X4
        count a batch's places and do not apply, and a discard of fields is refused.

        Use-case steps: UC-07 V1.1.

        Preconditions:
            P5: The assignment is Issued or Being worked (UC-07 V1.1).

        Postconditions:
            Q1: A new reassignment exists.
            Q2: The reassignment closes her assignment.
            Q3: The reassignment records when it closed the assignment.
            Q4: The reassignment carries her reason.
            Q5: For the new assignment: a new batch assignment exists.
            Q6: For the new assignment: the batch holds the new assignment.
            Q7: For the new assignment: the person named works the assignment.
            Q8: For the new assignment: the coordinator issued it.
            Q9: For the new assignment: the assignment records when it was issued.
            Q10: The reassignment names the new assignment that replaces hers.
            Q11: If she discards answers of some fields (discarded_fields is not empty): a new
                discard exists.
            Q12: If she discards answers of some fields (discarded_fields is not empty), for each
                such answer: the discard names each answer of the assignment on the fields she
                discards.
            Q13: If she discards answers of some fields (discarded_fields is not empty): the discard
                records when it was made.
            Q14: If she discards answers of some fields (discarded_fields is not empty): the discard
                carries her reason.

        Arrival:
            The new assignment and the discard count when their records reach the cloud store while
            the old assignment is still open (D-370).

        Records:
            Reassignment (D-265, D-580, D-544).
            BatchAssignment (D-265, D-580).
            Discard (D-265, D-580).

        Args:
            coordinator: A person with this identifier exists in the organisation (UC-07 pre).
            assignment: An assignment with this identifier exists in Annotation's store (UC-07
                V1.1).
            new_holder: A person with this identifier exists in the organisation (UC-07 V1.1).
            reason: The contract states no precondition on this argument.
            discarded_fields: Every field named exists and the batch asks it (UC-07 V1.1).

        Raises:
            PersonMayNotHoldBatch: The person named is inactive, lacks the role the batch needs, her
                access as a specialist ended, or she may not see a field the batch asks (UC-07 E2,
                UC-07 V1.1).
            PersonAlreadyHoldsBatch: The person named already holds the batch (UC-07 E3, UC-07
                V1.1).
            PersonHasNothingLeftInBatch: The person named has a counted answer on every field still
                open in the batch that her roles let her answer (UC-07 E6, UC-07 V1.1, UC-16 V9).
                A field whose answers she showed is left for another active expert (UC-16 E9).
            TooManyPeopleForBatch: The people named would be more than the consensus rule needs on a
                sequence if everyone agrees (UC-07 E7, UC-07 V1.1).
            ValueError: The assignment is not Issued or Being worked, or its batch is cancelled,
                which breaks P5. Nothing is written.
        """
        a_assignment = self._find_assignment_to_close(assignment)
        # A closed assignment breaks P5 and is refused before any other check, and a field that
        # the batch does not ask breaks P4. She names the fields whose answers she discards, and
        # every other answer of the replaced person keeps counting (UC-07 V1.1).
        a_assignment.refuse_unless_open()
        if isinstance(a_assignment, Escalation):
            _refuse_discard_of_escalation(a_assignment, discarded_fields)
            self._reassign_escalation(a_assignment, coordinator, new_holder, reason)
            return
        answers = self._answers_on(a_assignment, discarded_fields) if discarded_fields else None
        reading = self._need(self._people, "the people view").get_person(new_holder)
        # The replaced person gives her place in the batch's limit to the person named, unless
        # another assignment of hers still fills one (UC-07 E7, D-545).
        a_batch = self._batch_to_assign(a_assignment.batch, apart_from=a_assignment.id)
        # The same act discards those answers, so the person named and her place are judged on the
        # batch as the act leaves it (UC-07 V1.1, V1.2).
        discarded = frozenset(answers or ())
        self._leave_out(a_batch, discarded, self._find_active_experts())
        self._refuse_assignment(a_batch, new_holder, reading, replacing=True, discarded=discarded)
        now = self._clock.now()
        reassigned = a_assignment.reassign(
            a_batch,
            new_holder,
            coordinator,
            reason,
            reassigned_at=now,
            identifier=AssignmentId(new_record_id(now)),
            answers=answers,
        )
        # The new assignment and the discard carry the mark of the reassignment. The new
        # assignment counts only with the act's closing, and the discard stops when another
        # closing arrived first (D-370). The new assignment's mark names the discarded answers too,
        # so every computer counts her place without them, as this command did (D-1091).
        mark = ReassignmentMark(reassigned.closing.id, a_assignment.id)
        records = [
            self._own_record(reassigned.closing, coordinator, now),
            self._marked_record(
                reassigned.assignment, coordinator, now, replace(mark, discarded=discarded)
            ),
        ]
        if reassigned.discard is not None:
            records.append(self._marked_record(reassigned.discard, coordinator, now, mark))
        self._outbox.append(*records)

    def _reassign_escalation(
        self, escalation: Escalation, coordinator: PersonId, new_holder: PersonId, reason: str
    ) -> None:
        # X1 and X3 read the escalation's fields in place of the batch's: those that still wait for
        # the replaced person, by the rule that completes an escalation, so that a field whose
        # doubt has ended stays out (UC-19 E7). Each one is judged as for a new escalation (E6).
        reading = self._need(self._people, "the people view").get_person(new_holder)
        waiting = EmptiedAssignments(self._own.connection).waiting_fields(
            escalation.id, escalation.holder
        )
        refusals = {
            field: self._find_field(field).refusal_for(new_holder, reading) for field in waiting
        }
        receivable = _fields_for_replacement(new_holder, refusals)
        now = self._clock.now()
        replacement = escalation.reassign(
            new_holder,
            coordinator,
            reason,
            fields=frozenset(
                self._field_named_by_escalation(escalation.id, field) for field in receivable
            ),
            time_limit=self._time_limit_of(new_holder),
            reassigned_at=now,
        )
        closing = replacement.closing
        self._outbox.append(
            self._record_of(
                closing.record_type, replacement.body(), coordinator, now, identifier=closing.id
            )
        )

    def record_answer(
        self, member: PersonId, field_of_a_sequence: FieldOfASequenceId, answer: dtos.Answer
    ) -> None:
        """Creates the person's answer on one field of a sequence and makes it the Current one.

        The answer comes from an expert or a specialist and counts at that person's weight beside
        the other Current answers. Use-case steps: UC-16 main.3, UC-16 V1.1, UC-16 V2.1, UC-16 V3.1,
        UC-16 V4.2, UC-16 V7.3, UC-16 V8.1, UC-16 V9.2, UC-16 V10.1, UC-16 E9.3, UC-16 E6.1, UC-18
        main.1, UC-18 V2.1, UC-18 V3.1, UC-18 V4.1, UC-18 V7.1, UC-18 V8.1.

        Preconditions:
            P4: The field is Final, or it waits in the review queue, or she holds it in a review
                batch or by escalation (UC-18 E1, UC-16 E6, UC-16 pre).
            P5: The answer breaks no consistency rule at error level; a rule at warning level only
                asks for a second look (UC-16 E5, UC-18 E3, D-305).

        Postconditions:
            Q1: A new answer exists.
            Q2: She is the person who classified.
            Q3: The answer is for that field of the sequence, for that animal when the field is
                answered per animal.
            Q4: The answer records when it was made.
            Q5: If answer.kind is not value: the answer is not visible or unknown, not a value.
            Q6: If answer.kind is value and the field is a list field: the answer names the value
                she chose, at the rank she named.
            Q7: If the field is a number field and answer.kind is value: a number field answer gives
                its number, such as a count of 2.
            Q8: If answer.comment is given: the answer keeps her comment.
            Q9: For each box of answer.tracks (UC-16 V1.1): a new box exists for each box she fixed
                or drew.
            Q10: For each such box: the box belongs to her answer; the annotators' boxes stay as
                they were (D-241).
            Q11: For each such box: the box lies on one medium, kept as an identifier of the Media
                module.
            Q12: For each such box: the box keeps its rectangle.
            Q13: For each such box: the box says whether she placed it or filled it.
            Q14: If the answer names a person or a vehicle track (UC-16 V8.2, UC-18 V7): a new
                not-public mark exists for each medium that holds a person or a vehicle.
            Q15: For each such medium: the mark is on that medium.
            Q16: For each such medium: her answer set the mark, and it overrides a coordinator's
                earlier lift (D-966).
            Q17: If she holds the field through an open assignment: the answer names the assignment
                it came through; only a correction of a Final field comes through none (I-19).
            Q18: If her_open.openedAt is empty: the assignment records when she first worked it.

        Arrival:
            The answer counts only when its record reaches the cloud store while she still holds the
            role and the assignment is open (UC-16 E7, E8; D-370). An answer written offline waits
            in her outbox. When it arrives for a Final field, PACHA counts the field again and
            reopens it when the rule is no longer met (UC-16 E6, UC-18 main.2). The reopened field
            goes to the other experts, or to the coordinators' list while she is the only active
            expert (UC-18 E2; D-941, D-943).

        Records:
            Answer (D-265, D-580).
            BoundingBox (D-265, D-580).
            NotPublicMark (D-265, D-580, D-966).
            Assignment (D-265, D-580).

        Args:
            member: A person with this identifier exists in the organisation (UC-16 pre, UC-18 pre).
            field_of_a_sequence: A field of a sequence with this identifier exists in Annotation's
                store (UC-16 main.1, UC-16 main.3, UC-18 main.1).
            answer: Every track, box, value and rank that the answer names exists, and every named
                track belongs to the field's sequence (UC-16 main.3, UC-16 V1.1, UC-18 main.1).

        Raises:
            AnswererLostRole: The person holds neither the expert nor the specialist role, or holds
                only the specialist role and the field is Final, or her access ended (UC-16 E7,
                UC-18 E6, UC-36, UC-16 V9).
            AssignmentNoLongerOpen: The review assignment that held the field was closed as
                Reassigned, Handed back or Cancelled, and no other open assignment of hers holds it
                (UC-16 E8, UC-07 V1, UC-07 V2, UC-05 V4, UC-19 E5).
            AnswerLocked: She already answered this field and saw the earlier answers, or she holds
                it through no assignment and answered it before (UC-18 E5, UC-16 V12, D-338).
            shared_kernel.errors.InvalidInputError: The field is restricted, and its mark does not
                admit her (UC-18 V5.2, D-955). Or she holds the field through no assignment, and
                she is no expert or the field is neither Final nor waiting in the review queue
                (I-19). Or her take of the review batch that holds it has not arrived (UC-01 E9).
        """
        # The reads follow messages 2 to 7 of the sequence diagram, and the checks follow the lanes
        # of its fragment F1. Each refusal writes nothing. A broken P2 raises UnknownIdentifierError
        # for a field that the file lacks, and a broken P3 raises InvalidInputError or
        # UnknownIdentifierError for a part of the answer that names nothing; the local API answers
        # both as refusals. P5 stays with the screen, which asks list_broken_consistency_rules
        # before it saves, as the screen of an annotator asks list_rule_violations.
        field_of_a_sequence = self._field_on_the_animal(field_of_a_sequence)
        reading = self._need(self._people, "the people view").get_person(member)
        a_field = self._find_field(field_of_a_sequence)
        if not a_field.can_be_answered_by(reading):
            message = f"person {member} may no longer answer field {field_of_a_sequence}"
            raise AnswererLostRole(message)
        self._refuse_unseen(a_field, reading.roles_in_force)
        holding = self._find_assignments_holding_field(member, field_of_a_sequence)
        her_open = self._open_one_of(holding, field_of_a_sequence)
        if her_open is None:
            self._refuse_closed_work(reading, a_field, holding)
        # A person answers a field once, so a correction never follows an answer of her own. She
        # changes an annotator's answer in its assignment while that runs (UC-18 E5, D-338).
        if a_field.has_locked_answer_by(member) or (
            her_open is None and a_field.answered_by(member)
        ):
            message = f"person {member} already answered field {field_of_a_sequence}"
            raise AnswerLocked(message)
        # A field that her review batch holds while no assignment of hers does comes through a take
        # that waits. The batch takes no answer of hers before that take counts, and a correction
        # would come round this rule (UC-01 main.4, E9.1).
        if her_open is None and (
            a_field.in_review_batch_of(member) or not self._takes_a_correction(reading, a_field)
        ):
            message = f"field {a_field.id} takes no answer from a person who does not hold it"
            raise InvalidInputError(_ANSWER_INPUT, message)
        self._refuse_parts_that_name_nothing(a_field, answer)
        made_at = self._clock.now()
        new_answer = a_field.save_answer(member, answer, her_open, made_at=made_at)
        records = [self._own_record(new_answer, member, made_at)]
        for edit in answer.tracks:
            for placed in edit.boxes:
                box = new_answer.draw_box(
                    placed.media,
                    Box(
                        bbox_x=placed.bbox_x,
                        bbox_y=placed.bbox_y,
                        bbox_width=placed.bbox_width,
                        bbox_height=placed.bbox_height,
                    ),
                    _KIND_OF_ORIGIN[placed.origin],
                    made_at=made_at,
                )
                records.append(self._box_record(box, member, made_at))
        records.extend(
            self._own_record(new_answer.mark_not_public(medium), member, made_at)
            for medium in self._media_of_people(a_field, new_answer, answer)
        )
        if her_open is not None and her_open.opened_at is None:
            her_open.open(made_at)
            records.append(self._change_record(her_open, member, made_at))
        self._append_on_her_tracks(member, records, creates_fields=False)
        # Her saved answer takes the place of the work kept before it. The work goes only once
        # the records are on disk, so an interruption between the two loses nothing (UC-16 E3).
        self._work.drop_work(member, field_of_a_sequence)

    def _refuse_closed_work(
        self,
        reading: PersonReading,
        a_field: FieldOfASequence,
        holding: set[BatchAssignment | Escalation],
    ) -> None:
        # An assignment that was reassigned, handed back or cancelled refuses her answer (X3), and
        # so does an escalation whose field she gave back (UC-19 E8). An expert who escalated the
        # field on holds it no more, and she may still correct it.
        closed = any(not each.is_open() for each in holding)
        if closed or (holding and not self._takes_a_correction(reading, a_field)):
            message = f"the assignment through which she held field {a_field.id} closed"
            raise AssignmentNoLongerOpen(message)

    def _takes_a_correction(self, reading: PersonReading, a_field: FieldOfASequence) -> bool:
        # An answer through no assignment is an expert's correction of a Final field (I-19). The
        # field may have reopened since she opened it, and it then waits in the review queue, so
        # that wait admits her answer too (P4, UC-18 V1, D-235).
        if Role.EXPERT not in reading.roles_in_force:
            return False
        waits = ReviewReads(self._own.connection).field_facts(a_field.id).waiting
        return a_field.state is FieldState.FINAL or waits

    def record_individual_answer(
        self, member: PersonId, track: TrackId, answer: IndividualAnswer
    ) -> None:
        """Creates the person's answer that names an individual for the animal track.

        Use-case steps: UC-48 main.3, UC-48 V1.1, UC-48 V2.1, UC-48 V3.1.

        Preconditions:
            P4: The animal's species is on the list of species identified individually and its
                species field is Final (UC-48 pre, D-284).
            P5: She holds the animal in a review batch, or it was escalated to her by name (UC-48
                pre).
            P6: The kind of the answer fits its parts: a catalogue individual names one, a new
                individual picks views, and not identifiable names none (UC-48 main.3, UC-48 V1.1,
                UC-48 V2.1, UC-48 V3.1).
            P7: Each view that she picks has its flank, and no view has two (UC-48 main.2, UC-48
                V1.2, D-1114).

        Postconditions:
            Q1: A new answer exists.
            Q2: The answer records when she gave it.
            Q3: The answer names her as its author.
            Q4: The answer belongs to the individual field of the animal.
            Q5: The answer names the assignment it came through.
            Q6: If the answer is not identifiable: a not identifiable answer is an unknown, which
                for an expert is a vote.
            Q7: If the answer proposes a new individual: a new individual exists, proposed and with
                no code yet.
            Q8: If the answer proposes a new individual: the proposed individual belongs to the
                species of the animal.
            Q9: If the answer names an individual: the answer names the individual of the catalogue,
                or the one it proposes.
            Q10: If she picked views: the answer picks the views that show the marks best.
            Q11: If she marked the flank of a view: the answer keeps the flank that she marked on
                each view.

        Arrival:
            The answer counts once it arrives, judged against the state at that moment: it counts
            only while the species field is Final, and a specialist's answer counts only inside her
            time limit (UC-48 post, E3.1, E9.1, E10.2; D-370).

        Records:
            Answer (D-265, D-580).
            Individual (D-265, D-580).

        Args:
            member: A person with this identifier exists and holds the expert or specialist role
                (UC-48 pre).
            track: A track with this identifier exists (UC-48 main.3).
            answer: The individual she names exists, and every view that she picks or marks is a
                medium of the animal's sequence (UC-48 main.3, UC-48 V1.1, I-66).

        Raises:
            IndividualOnTwoTracks: The individual already names another track of the sequence in her
                own current answers (UC-48 E4, I-52).
            IndividualMergedOrDeleted: The individual she chose is merged into another, or deleted
                (UC-48 E5, D-1015).
        """
        individual_field = self._find_field_of_track(track, FieldKind.INDIVIDUAL)
        self._refuse_foreign_views(answer, individual_field)
        her_assignment = self._need_assignment_for(member, individual_field)
        now = self._clock.now()
        records: list[Record] = []
        named: IndividualId | None = None
        if answer.individual is not None:
            named = answer.individual
            if self._find_individual(named).get_state() in {
                IndividualState.MERGED,
                IndividualState.DELETED,
            }:
                raise IndividualMergedOrDeleted
            if self._find_answer_on_other_track(member, named, individual_field) is not None:
                raise IndividualOnTwoTracks
        elif answer.kind is IndividualAnswerKind.NEW_INDIVIDUAL:
            # The proposed individual belongs to the animal's species, which its field settled
            # on (Q8), and has no code until the rule makes the field Final on it (I-68).
            proposed = Individual.create(
                self._find_species_to_identify(track), None, None, set(), made_at=now
            )
            named = proposed.id
            records.append(self._version_record(proposed, member, now))
        new_answer = individual_field.add_answer(member, answer, her_assignment, named, made_at=now)
        records.append(self._own_record(new_answer, member, now))
        self._append_on_her_tracks(member, records, creates_fields=False)
        # The animal's work that she kept goes only once the answer is on disk, as record_answer
        # drops it (UC-48 V5.2).
        self._work.drop_work(member, individual_field.id)

    def record_sequence_answers(
        self,
        annotator: PersonId,
        assignment: AssignmentId,
        sequence: SequenceId,
        answer: SequenceAnswer,
    ) -> None:
        """Records the annotator's answers to the fields of one sequence, track by track.

        The answers count under her assignment.

        Use-case steps: UC-02 main.3, UC-02 V1.6, UC-02 V2.1, UC-02 V3.1, UC-02 V4.1, UC-02 V5.5,
        UC-02 V6.1, UC-02 V7.1, UC-02 V8.2, UC-02 V10.3, UC-02 V13.1, UC-02 V15.2, UC-02 V17.2,
        UC-02 V20.3.

        Preconditions:
            P5: She holds the assignment (UC-02 pre).
            P6: The answer breaks no consistency rule at error level, and she confirmed each rule at
                warning level after a second look (UC-02 E5, D-305).
            P7: The kind of each answer on an individual fits its parts: a catalogue individual
                names one, a new individual picks views, and not identifiable names none. Each view
                that she picks has its flank, and no view has two (UC-02 V15.2, D-1114).
            P8: Each track whose individual she answers carries her answer on its species, and the
                individual belongs to that species (UC-02 E5.1, UC-02 V15.1, D-1114).

        Postconditions:
            Q1: For each field she answered on each track (UC-02 main.3): a new answer exists.
            Q2: She is the person who classified.
            Q3: The answer is for that field of the sequence, for that track when the field is
                answered per animal.
            Q4: The answer names the assignment it came through (I-19).
            Q5: The answer records when it was made.
            Q6: If the field answer is not visible or unknown: the answer is not visible or unknown,
                not a value.
            Q7: If the field answer names a value of a list field: the answer names the value she
                chose, one value, or several where the field allows them.
            Q8: If the field is a number field: a number field answer gives its number.
            Q9: If she wrote a comment (UC-02 V20): the answer keeps her comment.
            Q10: The answer records how long the sequence was on her screen.
            Q11: If the field answer is flagged (UC-02 V4): a new message holds her doubt.
            Q12: If the field answer is flagged: the doubt flags the answer.
            Q13: If the field answer is flagged: the message concerns that field of the sequence.
            Q14: If the field answer is flagged: she wrote the doubt.
            Q15: If the field answer is flagged: the message records when it was written.
            Q16: If the field answer is flagged: the message records the role she writes in.
            Q17: If the field answer is flagged: the message keeps her doubt in her own words, or
                the ready text I don't know.
            Q18: For each stretch of a track she marked with a behaviour (UC-02 V13): a new
                behaviour span exists.
            Q19: For each stretch she marked: the span belongs to the answer that names the
                behaviour.
            Q20: For each stretch she marked: the span marks that behaviour value.
            Q21: For each stretch she marked: the span records its start and end along the sequence.
            Q22: If the answer holds a person or a vehicle (UC-02 V8.3): a new not-public mark
                exists.
            Q23: If the answer holds a person or a vehicle: the mark is on a medium that shows the
                person or vehicle.
            Q24: If the answer holds a person or a vehicle: the answer that holds the person or
                vehicle set the mark.
            Q25: If a_assignment.openedAt is empty: the assignment records when she first worked it.
            Q26: If she answers the individual of a track (UC-02 V15.2): her answer on the
                individual belongs to the individual field of the animal.
            Q27: If she answers the individual of a track (UC-02 V15.2): her answer on the
                individual names the assignment it came through (I-19).
            Q28: If she answers that the individual of a track is not identifiable: a not
                identifiable answer is an unknown, and it is a vote (UC-02 V15.2).
            Q29: If she proposes a new individual for a track: a new individual exists, proposed and
                with no code yet.
            Q30: If she proposes a new individual for a track: the proposed individual belongs to
                the species that she answers on the same track.
            Q31: If she names an individual of the catalogue or a new one: her answer names the
                individual of the catalogue, or the one it proposes.
            Q32: If she picked views of the animal: her answer picks the views that show the marks
                best, and keeps the flank that she marked on each view.

        Arrival:
            The answer counts only when its record reaches the cloud store while her assignment is
            open (UC-02 E4.1; D-370); an answer written offline waits in her outbox.

        Records:
            FieldOfASequence, for each field that her first answer creates (D-1114).
            Answer (D-265, D-580).
            Individual (D-265, D-580).
            Message (D-265, D-580).
            BehaviourSpan (D-265, D-580).
            NotPublicMark (D-265, D-580, D-966).
            BatchAssignment (D-265, D-580).

        Args:
            annotator: A person with this identifier exists in the organisation (UC-02 pre).
            assignment: An assignment with this identifier exists in Annotation's store (UC-02 pre).
            sequence: A sequence with this identifier exists, read through the Media view (UC-02
                main.1).
            answer: Every track, field, value, model and individual that the answer names exists,
                and every track and every view that she picks or marks belong to the sequence (UC-02
                main.3, UC-02 V1.6, UC-02 V15.2, I-66).

        Raises:
            AssignmentNoLongerOpen: Her assignment is Reassigned, Handed back or Cancelled, or its
                batch is Cancelled (UC-02 E4, UC-02 E9, UC-02 E13, UC-07 V1, UC-07 V2, UC-06 V6,
                UC-05).
            SequenceNoLongerInBatch: A coordinator freed the sequence from the batch (UC-02 E10,
                UC-06 V8).
            FieldNoLongerAsked: The answer names a field, or the individual of a track, that the
                batch no longer asks or that her roles may no longer answer (UC-02 E15, UC-02 V15.2,
                UC-43 V5).
            FieldWithoutAnswer: A field that the batch asks for has neither a value, nor not
                visible, nor a flag, for a track she answers; her answer on the individual counts
                for the individual field (UC-02 E8, UC-02 V15.2).
            IndividualOnTwoTracks: The answer gives the individual to two tracks of the sequence, or
                a current answer of hers that this save does not replace already gives it to another
                track (UC-02 V15.3, UC-02 V10.3, UC-48 E4, I-52).
            IndividualMergedOrDeleted: An individual she chose is merged into another, or deleted
                (UC-48 E5, D-1015).
            NotImplementedError: A track names an individual, which waits for its task (D-1114).
            NoRoomForAnswers: The computer has less than 500 MB free (UC-10 E7, D-593).
        """
        # A broken P2 or P4 raises UnknownIdentifierError for an assignment, a field of the
        # sequence or a value that does not exist, and InvalidInputError for an answer of another
        # sequence or one that mixes what a field takes; the local API answers both as refusals.
        _refuse_answer_of_another_sequence(answer, sequence)
        _refuse_contradiction(answer)
        # The checks follow the lanes of fragment F1 in the sequence diagram, and each refusal
        # writes nothing. The room comes last, because it belongs to the computer and the
        # contract's own exceptions say more to her (D-593).
        a_assignment = self._find_assignment(assignment)
        _refuse_closed_assignment(a_assignment)
        if not a_assignment.holds_sequence(sequence):
            message = f"a coordinator freed sequence {sequence} from the batch"
            raise SequenceNoLongerInBatch(message)
        reading = self._need(self._people, "the people view").get_person(annotator)
        roles = frozenset(reading.roles_in_force)
        if not a_assignment.asks_every_field_of(answer, roles):
            message = "the answer names a field that the batch no longer asks of her"
            raise FieldNoLongerAsked(message)
        self._refuse_individuals_not_built(answer)
        if a_assignment.leaves_asked_field_blank(answer, roles):
            message = "a track she answers lacks an answer to a field that the batch asks"
            raise FieldWithoutAnswer(message)
        self._refuse_lost_raise(answer)
        self._refuse_answers_without_room()
        made_at = self._clock.now()
        records: list[Record] = []
        if answer.blank:
            records.extend(self._blank_records(annotator, a_assignment, answer, made_at))
        for track_answer in answer.track_answers:
            records.extend(
                self._track_records(annotator, a_assignment, answer, track_answer, made_at)
            )
        if a_assignment.opened_at is None:
            a_assignment.open(made_at)
            records.append(self._change_record(a_assignment, annotator, made_at))
        self._append_on_her_tracks(annotator, records)
        # Her saved answer takes the place of the work kept before it. The work goes only once
        # the records are on disk, so an interruption between the two loses nothing (UC-02 E2).
        self._work.drop_answers(annotator, sequence)

    def reject_threat_category_proposal(
        self, coordinator: PersonId, threat_category_proposal: ThreatCategoryProposalId, reason: str
    ) -> None:
        """Rejects a threat category proposal, with the reason.

        An expert made the proposal in the species table. Use-case steps: UC-37 V3.1.

        Postconditions:
            Q1: The proposal keeps her reason; it is Rejected from now on.

        Arrival:
            The rejection counts once it arrives, signed by her (UC-37 V3.2).

        Records:
            ThreatCategoryProposal (D-265, D-580).

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-37
                pre).
            threat_category_proposal: A threat category proposal with this identifier exists (UC-37
                V3.1).
            reason: The contract states no precondition on this argument.

        Raises:
            ProposalNoLongerPending: A rule version took the proposal in, or another coordinator
                rejected it, after the list showed it (UC-37 E2, I-75).
        """
        a_proposal = self._find_threat_category_proposal(threat_category_proposal)
        if a_proposal.get_state() is not ThreatCategoryProposalState.PENDING:
            message = f"the proposal {threat_category_proposal} is {a_proposal.state.value} already"
            raise ProposalNoLongerPending(message)
        made_at = self._clock.now()
        rejected_proposal = a_proposal.reject(reason)
        # The rejection is a later record of the proposal's type that supersedes the proposal's
        # own record, so the history keeps the proposal as the expert gave it (D-265, D-580).
        # The rejection counts only once it arrives first (UC-37 V3.2, D-370).
        self._outbox.append(
            Record(
                identifier=RecordId(new_record_id(made_at)),
                type=rejected_proposal.record_type,
                version=1,
                author=coordinator,
                key=self._key,
                time=made_at,
                superseded_record=RecordId(rejected_proposal.id),
                body=rejected_proposal.body(),
            )
        )

    def release_batch(self, coordinator: PersonId, batch: BatchId) -> None:
        """Puts a batch back on the offer after it was held off.

        The hold followed a hand-back for a media problem. Use-case steps: UC-07 V9.1.

        Preconditions:
            P3: The batch is an annotation batch held off the offer (UC-07 V9.1).

        Postconditions:
            Q1: The batch is no longer held off the offer.

        Records:
            AnnotationBatch (D-265, D-580).

        Args:
            coordinator: A person with this identifier exists in the organisation (UC-07 pre).
            batch: A batch with this identifier exists in Annotation's store (UC-07 V9.1).

        Raises:
            LookupError: No annotation batch has the identifier, which breaks P2 or P3.
        """
        a_batch, last = self._find_annotation_batch(batch)
        released = a_batch.release()
        now = self._clock.now()
        # The release is a new version of the batch, which supersedes the batch's last record
        # and keeps every earlier one in the history (D-265, D-580).
        self._outbox.append(
            Record(
                identifier=RecordId(new_record_id(now)),
                type=AnnotationBatch.record_type,
                version=1,
                author=coordinator,
                key=self._key,
                time=now,
                superseded_record=last,
                body=released.version_body(),
            )
        )

    def release_prioritised_set(
        self, expert: PersonId, sequences: list[SequenceId], ranked_by: ModelId
    ) -> None:
        """Creates a prioritised set of the chosen sequences, in rank order.

        The set names the model that ranked the sequences.

        Use-case steps: UC-20 main.3.

        Preconditions:
            P4: Every sequence she kept that an open annotation batch or another uncut set holds was
                shown to her by list_held_sequences, and she kept it knowingly (UC-20 E4).

        Postconditions:
            Q1: A new prioritised set exists.
            Q2: For each s of sequences, in list order: the set holds each sequence, in the order
                released, so the last one released has the last rank.
            Q3: The set keeps the model that ranked it; a newer current model does not change it
                (D-868).
            Q4: She released it.
            Q5: The set records the moment of its release.

        Records:
            PrioritisedSet (D-265, D-580).

        Args:
            expert: A person with this identifier exists in the organisation (UC-20 main.3).
            sequences: Every sequence named exists, read through the Media view, and the list holds
                at least one (UC-20 main.3, UC-20 E8).
            ranked_by: A model with this identifier exists, read through the Models view (UC-20
                main.3).

        Raises:
            shared_kernel.errors.InvalidInputError: The list holds no sequence or names one twice,
                which breaks P2 (UC-20 E8). Nothing is written.
        """
        made_at = self._clock.now()
        new_set = PrioritisedSet.create(sequences, ranked_by, expert, made_at)
        self._outbox.append(self._own_record(new_set, expert, made_at))

    def restrict_observation_field(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # The catalog fixes this operation's parameters (S1 of D-1061).
        self,
        coordinator: PersonId,
        field: ObservationFieldId,
        readers: FieldReaders,
        agreeing_answers: int,
        *,
        blank_answers: bool,
        warning_confirmed: bool,
    ) -> None:
        """Restricts who reads a field and how many agreeing answers it needs.

        The coordinator may also blank the field's earlier answers. Use-case steps: UC-43 V5.1,
        UC-43 E8.2.

        Preconditions:
            P3: The field is not fixed and is not yet restricted (UC-43 V5.1, D-802, I-15).
            P4: The readers are the coordinators only, or the coordinators, experts and specialists
                (UC-43 V5.1, D-955).
            P5: The number of agreeing answers lies from 1 to 10 (UC-43 V5.1, I-70).

        Postconditions:
            Q1: The field is restricted to the readers she chose.
            Q2: The rule in force asks the restricted field the number of agreeing answers she
                chose.
            Q3: If she chose to blank the answers: each answer to the field is blanked: its
                fingerprint stays and its text leaves the shared folder.

        Arrival:
            The mark counts once it arrives; each answer to the field from the mark on goes to the
            folder the readers admit (UC-43 V5.2; D-955).

        Records:
            ObservationField (D-265, D-580).
            FieldConsensusSetting (D-265, D-580).
            Answer (D-265, D-580).

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-43
                pre).
            field: An observation field with this identifier exists (UC-43 main-update.1, UC-43
                main-delete.1).
            readers: The contract states no precondition on this argument.
            agreeing_answers: The contract states no precondition on this argument.
            blank_answers: The contract states no precondition on this argument.
            warning_confirmed: The contract states no precondition on this argument.

        Raises:
            RestrictionWarningNotConfirmed: The field already has answers and she has not confirmed
                the warning (UC-43 E8, D-953).
            DependentFieldsNotRestricted: Other current fields depend on the field and are not
                restricted with the same readers (UC-43 E12, QA-0).
        """
        a_field = self._find_observation_field(field)
        reads = FieldReads(self._own.connection)
        refuse_restricting(
            a_field, readers, agreeing_answers, warning_confirmed=warning_confirmed, reads=reads
        )
        a_rule = self._find_rule_in_force(
            self._need(self._people, "the people view").organisation_of(coordinator)
        )
        now = self._clock.now()
        restricted = a_field.change_readers(readers, made_at=now)
        # The setting belongs to the version that restricts, so it counts only while that version
        # does (D-370); the blanked answers are those that the shared folder still shows in full.
        setting = a_rule.restrict_field(
            restricted, agreeing_answers, restriction=restricted.record, made_at=now
        )
        blankings = (
            restricted.blank_answers(reads.answers_of(field), made_at=now) if blank_answers else []
        )
        self._outbox.append(
            self._version_record(restricted, coordinator, now),
            self._own_record(setting, coordinator, now),
            *(self._version_record(each, coordinator, now) for each in blankings),
        )
        self._note_own_version(coordinator, a_field, restricted.record)

    def return_to_calibration(self, coordinator: PersonId, target: CalibrationId | None) -> None:
        """Creates a new calibration from earlier or starting values.

        The values come from the target calibration, or from the starting values of the roles when
        no target is given.

        Use-case steps: UC-47 V5.3.

        Preconditions:
            P3: She saw the warning that names the people whose values go back, and confirmed (UC-47
                V5.2, UC-47 V5.3).

        Postconditions:
            Q1: A new calibration exists.
            Q2: The calibration records when the coordinator signed it.
            Q3: If the cloud store stamps the record on arrival (D-370): the calibration takes its
                arrival time, the later of the two notary stamps of its record file or a
                coordinator's witness while no notary answers, from which it applies (D-371, D-908).
            Q4: The calibration names the rule version it was computed under.
            Q5: The calibration names the coordinator who signed it.
            Q6: If a calibration is counted now: the calibration names the calibration it replaces.
            Q7: One reliability per person and species group exists for each row of the preview.
            Q8: The reliability takes the value PACHA learned.
            Q9: The reliability keeps the score on easy fields.
            Q10: The reliability keeps the score on hard fields.
            Q11: If the value was held at a bound (D-708): a value held at a bound of its role's
                range is marked.
            Q12: The reliability belongs to the new calibration.
            Q13: The reliability names the person it describes.
            Q14: The reliability names the species group it concerns.
            Q15: One reliability per person and field exists for each row of the preview.
            Q16: The reliability takes the value PACHA learned.
            Q17: The reliability keeps the score on easy fields.
            Q18: The reliability keeps the score on hard fields.
            Q19: If the value was held at a bound (D-708): a value held at a bound of its role's
                range is marked.
            Q20: The reliability belongs to the new calibration.
            Q21: The reliability names the person it describes.
            Q22: The reliability names the field it concerns.
            Q23: If the preview holds weights: the calibration keeps each person's box weight and
                behaviour-span weight.
            Q24: If the preview holds precisions: one precision exists for each model and category
                of the preview.
            Q25: If the preview holds precisions: the precision takes the share that experts
                confirmed.
            Q26: If the preview holds precisions: the precision belongs to the new calibration.
            Q27: If the preview holds precisions: the precision names the model it measures.
            Q28: If the preview holds precisions: the precision names the category, a value of the
                field.

        Arrival:
            The new calibration counts when it is the first to reach the cloud among those that
            replace the same one; the earlier record stays in the history (UC-47 V5.3, main.4;
            D-370).

        Records:
            Calibration (D-265, D-580).

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-47
                pre).
            target: When a calibration is named, it exists (UC-47 V5.1).
        """
        the_organisation = self._need(self._people, "the people view").organisation_of(coordinator)
        a_rule = self._find_rule_in_force(the_organisation)
        reads = CalibrationReads(self._own.connection)
        counted = reads.counted(the_organisation)
        values = CalibrationValues() if target is None else reads.values_of(target)
        if values is None:
            # The caller owns P2: she picks the calibration from the list of saved ones.
            message = f"no calibration {target} is saved on this computer"
            raise ValueError(message)
        signed_at = self._clock.now()
        # A return copies the values into a new record, so the earlier calibration stays in the
        # history unchanged (TC-15, D-711). It carries no audit (UC-47 V5.3).
        new_calibration = Calibration.create(
            a_rule,
            coordinator,
            signed_at,
            None if counted is None else counted[0],
            None,
            values,
        )
        self._outbox.append(
            self._record_of(Calibration.record_type, new_calibration.body(), coordinator, signed_at)
        )

    def set_aside_field(
        self, member: PersonId, field_of_a_sequence: FieldOfASequenceId, work: UnsavedWork
    ) -> None:
        """Puts a field aside for later and keeps the work done on it.

        Use-case steps: UC-16 V5.1, UC-48 V5.1.

        Preconditions:
            P4: She holds the field through an assignment of hers: a review batch or an escalation
                (UC-16 pre, UC-16 V5.1).

        Postconditions:
            Q1: If her_hold.openedAt is empty: the assignment records when she first worked it.

        Effects outside PACHA's files:
            Keeps her boxes and her chosen value on this computer without saving them as her answer;
            the field returns at the end of her review batch, as she left it, still blind (UC-16
            V5.2).

        Records:
            Assignment (D-265, D-580).

        Args:
            member: A person with this identifier exists in the organisation (UC-16 pre, UC-48 pre).
            field_of_a_sequence: A field of a sequence with this identifier exists in Annotation's
                store (UC-16 V5.1, UC-48 V5.1).
            work: Every track, box and value that the unsaved work names exists, and every track
                belongs to the field's sequence (UC-16 V5.1).

        Raises:
            AssignmentNoLongerOpen: The review batch or the escalation that held the field for her
                was closed while she worked (UC-16 E8).
        """
        her_open = self._hold_to_work(member, field_of_a_sequence, work)
        if her_open.opened_at is None:
            made_at = self._clock.now()
            her_open.open(made_at)
            self._outbox.append(self._change_record(her_open, member, made_at))
        # Her boxes and her chosen value stay on this computer only, so the field comes back at
        # the end of her review batch as she left it, still blind, and nothing of it counts as an
        # answer (UC-16 V5.2).
        self._work.keep_work(member, field_of_a_sequence, work)

    def set_aside_sequence(
        self,
        annotator: PersonId,
        assignment: AssignmentId,
        sequence: SequenceId,
        partial_answer: SequenceAnswer,
    ) -> None:
        """Puts the sequence aside for later and keeps the answers the annotator gave so far.

        Use-case steps: UC-02 V11.1, UC-02 E7.2.

        Preconditions:
            P5: She holds the assignment (UC-02 pre).

        Postconditions:
            Q1: If a_assignment.openedAt is empty: the assignment records when she first worked it.

        Effects outside PACHA's files:
            Keeps her boxes and answers on this computer without saving them as her answer; the
            sequence returns at the end of the batch (UC-02 V11.2).

        Records:
            BatchAssignment (D-265, D-580).

        Args:
            annotator: A person with this identifier exists in the organisation (UC-02 pre).
            assignment: An assignment with this identifier exists in Annotation's store (UC-02
                V11.1).
            sequence: A sequence with this identifier exists, read through the Media view (UC-02
                V11.1).
            partial_answer: Every track, field and value that the partial answer names exists, and
                every track belongs to the sequence (UC-02 V11.1, UC-02 E7.2).

        Raises:
            AssignmentNoLongerOpen: Her assignment is Reassigned, Handed back or Cancelled, or its
                batch is Cancelled (UC-02 E4, UC-02 E9, UC-02 E13).
        """
        a_assignment = self._find_assignment(assignment)
        _refuse_closed_assignment(a_assignment)
        if a_assignment.opened_at is None:
            made_at = self._clock.now()
            a_assignment.open(made_at)
            self._outbox.append(self._change_record(a_assignment, annotator, made_at))
        # Her partial work stays on this computer only, so the sequence comes back at the end of
        # the batch as she left it, and nothing of it counts as an answer (UC-02 V11.2).
        self._work.keep_answers(annotator, sequence, partial_answer)

    def set_assignment_idle_days(self, coordinator: PersonId, assignment_idle_days: int) -> None:
        """Sets the days an assignment may stay silent before the coordinator is told.

        The setting holds for the whole organisation. Use-case steps: UC-07 V7.1.

        Postconditions:
            Q1: The organisation keeps the new days of the notice, for every coordinator (UC-07
                V7.1).

        Arrival:
            The setting counts once it arrives, signed by her as every setting of the organisation
            is (UC-07 V7.2).

        Records:
            OrganisationSettings (D-265, D-580, UC-07 V7.2).

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-07
                V7.1, UC-07 pre).
            assignment_idle_days: The contract states no precondition on this argument.

        Raises:
            IdleDaysBelowOne: The days are not a whole number of at least 1 (UC-07 E9).
        """
        people = self._need(self._people, "the people view")
        the_organisation = people.organisation_of(coordinator)
        a_settings = self._find_settings(the_organisation)
        # The local API's strict input already refuses a fraction, so the service refuses what
        # an integer still allows, and nothing is recorded (UC-07 E9.1).
        if assignment_idle_days < 1:
            message = (
                f"the days of the notice must be a whole number of at least 1, "
                f"not {assignment_idle_days}"
            )
            raise IdleDaysBelowOne(message)
        revised = a_settings.change_assignment_idle_days(assignment_idle_days)
        self._outbox.append(self._settings_record(coordinator, revised))

    def set_calibration_schedule(
        self, coordinator: PersonId, schedule: CalibrationSchedule
    ) -> None:
        """Sets how often PACHA computes a new calibration.

        A coordinator sets when the Clock calibrates: never, every week or every month, with the day
        and the hour. Use-case steps: UC-47 V4.1.

        Preconditions:
            P2: The schedule gives the day and the hour unless it says never (UC-47 V4.1, D-712).

        Postconditions:
            Q1: The organisation keeps the schedule; it keeps none when the Clock is off.

        Arrival:
            The setting counts once it arrives, signed by her (UC-47 V4.2).

        Records:
            OrganisationSettings (D-265, D-580, UC-47 V4.2).

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-47
                pre).
            schedule: The contract states no precondition on this argument.

        Raises:
            ValueError: When a schedule other than never lacks its day or its hour, or sets a
                day or an hour outside its range; the screen offers only whole days and hours.
        """
        people = self._need(self._people, "the people view")
        a_settings = self._find_settings(people.organisation_of(coordinator))
        # «Never» turns the Clock off, so the organisation keeps no schedule (Q1, D-712).
        kept = None if schedule.frequency is ScheduleFrequency.NEVER else schedule
        revised = a_settings.change_calibration_schedule(kept)
        self._outbox.append(self._settings_record(coordinator, revised))

    def set_experts_check(self, coordinator: PersonId, setting: ExpertsCheckSetting) -> None:
        """Sets when and how many sequences the experts check.

        The experts answer those sequences together and blind. Use-case steps: UC-47 V6.1.

        Preconditions:
            P3: The setting names at least three experts when the organisation has three or more
                (UC-47 V6.1).

        Postconditions:
            Q1: The organisation keeps how many sequences the experts answer together.

        Arrival:
            The setting counts once it arrives, signed by her (UC-47 V6.2).

        Records:
            OrganisationSettings (D-265, D-580, UC-47 V6.2).

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-47
                pre).
            setting: Every expert or specialist of the setting exists (UC-47 V6.1).

        Raises:
            ValueError: When the setting asks for no sequence or waits for no Final sequence.
        """
        # P2 and P3 hold by the screen, which offers the active experts and specialists and keeps
        # three chosen (UC-47 V6.1). A chosen person who leaves takes no part in the next check,
        # which reads the experts on hand at its start (pacha.annotation.experts_check).
        people = self._need(self._people, "the people view")
        a_settings = self._find_settings(people.organisation_of(coordinator))
        revised = a_settings.change_experts_check(setting, self._clock.now())
        self._outbox.append(self._settings_record(coordinator, revised))

    def split_value(
        self,
        member: PersonId,
        field: ObservationFieldId,
        replaced_value: FieldValueId,
        new_values: list[ValueDraft],
    ) -> None:
        """Replaces one value by several, and keeps the old one as replaced.

        An example is a species that taxonomy splits. A call that comes round the screen is refused
        as an invalid input when the field is fixed or takes no values, the value does not belong to
        the field, she gives no new value, or a new value lacks its name, or its scientific name for
        the species field. Use-case steps: UC-43 V3.1.

        Preconditions:
            P4: The field takes a list of values, is not fixed and is not hidden from her (UC-43
                V3.1, D-802).

        Postconditions:
            Q1: If the field is not the species field, and the name is free: one new value exists
                for each row.
            Q2: If the field is the species field, and the name is free: one new species exists for
                each row.
            Q3: The value takes the name of the row, with its translations.
            Q4: If the row gives a definition: the value takes its one-line definition.
            Q5: The value records when it was added, so only later answers vote on it.
            Q6: The value belongs to the field.
            Q7: If the row gives a term: the value names the Camtrap DP term it exports as.
            Q8: If the field is the species field: the species takes its scientific name.
            Q9: If the field is the species field: the species takes the rank of its name.
            Q10: If the field is the species field and the row gives a guild: the species takes the
                feeding guild of its row.
            Q11: The old value is retired; the answers under it stay as they were given.
            Q12: The old value names the values that replace it.
            Q13: If the field is the species field: each new species takes the threat categories and
                the sensitive mark of the value it replaces, until a coordinator changes them in
                UC-37.

        Records:
            FieldValue (D-265, D-580).
            Species (D-265, D-580).
            SpeciesConsensusSetting (D-265, D-580).

        Args:
            member: A person with this identifier exists and holds the expert or coordinator role
                (UC-43 pre).
            field: An observation field with this identifier exists (UC-43 main-update.1, UC-43
                main-delete.1).
            replaced_value: A value with this identifier belongs to the field (UC-43 V3.1).
            new_values: The contract states no precondition on this argument.

        Raises:
            NameAlreadyHeld: Another field, or another value of the field, holds the name of a new
                value; retired ones count (UC-43 E1, I-72).
        """
        self._replace_values(member, field, {replaced_value}, new_values, exempt=frozenset())

    def supersede_earlier_answer(
        self, annotator: PersonId, sequence: SequenceId, field: ObservationFieldId
    ) -> None:
        """Makes the later of two answers on a field Current and the earlier one Superseded.

        The order in which they arrived plays no part.

        Use-case steps: UC-02 E12.1.

        Preconditions:
            P4: She has two answers on that field of the sequence (UC-02 E12.1). A save writes one
                answer for each animal, so the field holds two answers on the row of each animal
                that she answered twice, and each of those animals gets its own version.

        Postconditions:
            Q1: The answer written first is Superseded by the later one; the state follows from the
                later answer, and the record stays in the history.

        Records:
            Answer (D-265, D-580).

        Args:
            annotator: A person with this identifier exists in the organisation (UC-02 E12.1).
            sequence: A sequence with this identifier exists, read through the Media view (UC-02
                E12.1).
            field: An observation field with this identifier exists in the organisation (UC-02
                E12.1).
        """
        pairs = self._find_answers_written_twice(annotator, sequence, field)
        made_at = self._clock.now()
        # The state follows from the later answer (D-241), which the rule derives again at every
        # arrival, so each version only names the later answer in the history (D-235, D-265).
        self._outbox.append(
            *(
                self._answer_version(earlier.supersede(later), annotator, made_at)
                for earlier, later in pairs
            )
        )

    def take_batch(self, holder: PersonId, batch: BatchId) -> None:
        """Creates the assignment of the batch for the person who takes it.

        The batch is on offer, and the person issues the assignment to herself.

        Use-case steps: UC-01 main.3, UC-01 V1.3.

        Preconditions:
            P3: The person holds no unfinished assignment of the batch's kind; an annotation batch
                and a review batch count apart (UC-01 E1).

        Postconditions:
            Q1: A new batch assignment exists.
            Q2: The batch holds the new assignment.
            Q3: The person works the assignment.
            Q4: The person also issued it, to herself.
            Q5: The assignment records when it was issued.

        Arrival:
            The take counts only when its record is among the first that the batch's limit allows;
            get_take_result reports Counted, AnotherTakeCameFirst or NeverReachedCloudStore, and the
            assignment shows only after that (UC-01 main.4, E9; D-370).

        Records:
            BatchAssignment (D-265, D-580).

        Args:
            holder: A person with this identifier exists in the organisation (UC-01 pre).
            batch: A batch with this identifier exists in Annotation's store (UC-01 main.1, UC-01
                V1.1).

        Raises:
            BatchNothingLeftForHolder: The batch is not on offer, or it holds no sequence or
                doubtful field that the person has not answered and that her roles may answer (UC-01
                E2). A field whose answers she showed is left for another active expert (UC-16 E9).
            HolderMayNotTake: The person is inactive, or holds no role in force that the batch needs
                (UC-01 E4, UC-36).
            NoRoomForBatchMedia: The batch's media do not fit in the room free above the 2 GB the
                store keeps free (UC-01 E5).
            BatchNoLongerOnOffer: The batch is Cancelled or Deleted, a split or a merge ended it, or
                a partition lock covers it (UC-01 E7, UC-06 V2, UC-06 V6, UC-06 V9).
            LookupError: No batch has the identifier, which breaks P2.
        """
        # The checks follow the lanes of fragment F1 in the sequence diagram: the person, then
        # the batch's state, then the work left in it, then the disk. The list that offers the
        # batches owns P3 (UC-01 E1.1), since an operation does not test the preconditions of its
        # contract (Object-Oriented Analysis and Design for Information Systems, §12.1).
        reading = self._need(self._people, "the people view").get_person(holder)
        a_batch = self._find_batch(batch, active_experts=self._find_active_experts())
        if (
            reading.status is PersonStatus.INACTIVE
            or a_batch.needed_role() not in reading.roles_in_force
        ):
            message = f"{holder} is inactive or lacks the {a_batch.needed_role()} role"
            raise HolderMayNotTake(message)
        ended = self._why_not_on_offer(a_batch)
        if ended is not None:
            message = f"batch {a_batch.code} is no longer on offer because {ended}"
            raise BatchNoLongerOnOffer(message)
        if not a_batch.can_be_taken_by(holder, set(reading.roles_in_force)):
            message = f"batch {a_batch.code} has no field left that {holder} may answer"
            raise BatchNothingLeftForHolder(message)
        self._refuse_full_batch(holder, a_batch)
        room = self._check_room(holder, batch)
        if room.media_size > room.free_above_floor:
            message = (
                f"the media of batch {a_batch.code} need {room.media_size} bytes and "
                f"{room.free_above_floor} bytes are free above the floor"
            )
            raise NoRoomForBatchMedia(message)
        now = self._clock.now()
        new_assignment = a_batch.take(
            holder, identifier=AssignmentId(new_record_id(now)), issued_at=now
        )
        a_batch.add_assignment(new_assignment)
        self._outbox.append(self._own_record(new_assignment, holder, now))

    def undo_merge(self, expert: PersonId, merge: MergeId) -> None:
        """Undoes a merge and brings the absorbed individual back.

        The merge was made by mistake. Use-case steps: UC-49 V5.1.

        Preconditions:
            P3: The merge is not undone yet (UC-49 V5.1, D-1015).

        Postconditions:
            Q1: The merge records when it was undone; it stays in the history.
            Q2: If the merge moved photos: the photos that the merge moved go back to the individual
                that held them.
            Q3: The individual kept carries the characteristics it had before the merge.
            Q4: The individual absorbed carries the characteristics it had before the merge.
            Q5: The individual kept takes the description it had before the merge.
            Q6: The individual absorbed takes the description it had before the merge.

        Arrival:
            Every answer then counts again for the code it names, and the consensus rule judges
            again each individual field that the merge judged again (UC-49 V5.2, V5.3; D-1015).

        Records:
            Merge (D-265, D-580).
            ReferencePhoto (D-265, D-580).
            Individual (D-265, D-580).

        Args:
            expert: A person with this identifier exists and holds the expert role (UC-49 pre).
            merge: A merge with this identifier exists (UC-49 V5.1).
        """
        a_merge = self._find_merge(merge)
        if a_merge.undone_at is not None:
            # The caller owns P3: list_merges offers only the merges still in force, so a merge
            # that was undone is an invalid input, which the local API answers with 422.
            message = f"the merge {merge} was undone already"
            raise InvalidInputError(MERGE_INPUT, message)
        now = self._clock.now()
        restored = a_merge.restore_individuals(
            self._find_individual(a_merge.kept),
            self._find_individual(a_merge.absorbed),
            shown=_photos_named(self._own.connection, a_merge.moved),
            made_at=now,
        )
        self._outbox.append(
            self._version_record(a_merge.undo(at=now), expert, now),
            *(self._version_record(photo, expert, now) for photo in restored.photos),
            self._version_record(restored.kept, expert, now),
            self._version_record(restored.absorbed, expert, now),
        )

    def update_characteristic(
        self, expert: PersonId, characteristic: CharacteristicId, wording: str
    ) -> None:
        """Changes the wording of a characteristic.

        Every individual that carries the characteristic shows the new wording. Use-case steps:
        UC-49 V4.1.

        Postconditions:
            Q1: The characteristic takes the corrected wording; the history keeps the earlier one.

        Records:
            Characteristic (D-265, D-801).

        Args:
            expert: A person with this identifier exists and holds the expert role (UC-49 pre).
            characteristic: A characteristic with this identifier exists (UC-49 V4.1).
            wording: The contract states no precondition on this argument.

        Raises:
            CharacteristicAlreadyListed: The list of the species already holds another
                characteristic with this wording (UC-49 V4.1).
        """
        a_characteristic = self._find_characteristic(characteristic)
        corrected = MultilingualText(
            _tidy_wording(wording), a_characteristic.wording.original_language, {}
        )
        if self._find_listed_wording(characteristic, corrected) is not None:
            raise CharacteristicAlreadyListed
        now = self._clock.now()
        reworded_characteristic = a_characteristic.reword(corrected, made_at=now)
        self._outbox.append(self._version_record(reworded_characteristic, expert, now))

    def update_consensus_rule(
        self, coordinator: PersonId, replaces: RuleVersionNumber, parameters: RuleParameters
    ) -> None:
        """Creates a new version of the consensus rule that replaces the given one.

        Use-case steps: UC-37 main.3.

        Postconditions:
            Q1: A new version of the consensus rule exists.
            Q2: The version records when the coordinator signed it.
            Q3: If the cloud store stamps the record on arrival (D-370): the version takes its
                arrival time, the later of the two notary stamps of its record file or a
                coordinator's witness while no notary answers, from which it is in force (D-371,
                D-908).
            Q4: The version carries the confidence an ordinary field needs to become Final.
            Q5: The version carries the confidence a sensitive species needs.
            Q6: The version carries the reliability an annotator starts with.
            Q7: The version carries the reliability an expert or a specialist starts with.
            Q8: The version carries the people who must agree.
            Q9: The version carries the weight of an animal answer.
            Q10: The version carries the weight of a blank answer.
            Q11: The version carries the annotators who must answer blank.
            Q12: The version carries the detector's vote on a blank.
            Q13: The version carries the answers after which a field goes to the experts.
            Q14: The version carries the experts a sensitive species needs.
            Q15: The version carries the annotators beside one expert.
            Q16: The version carries whether the individual field needs an expert.
            Q17: The version carries the share within which counts agree.
            Q18: The version carries the share of Final blanks drawn for the audit.
            Q19: The version carries the line the audit models must pass.
            Q20: The version carries the share of Final sequences drawn for the random check.
            Q21: The version carries the overlap at which boxes match.
            Q22: The version belongs to the organisation.
            Q23: The version names the coordinator who signed it.
            Q24: The version names the version it replaces.
            Q25: If the rule has number fields: the version gives each number field its range and
                its tolerance.
            Q26: If the rule has restricted fields: the version gives each restricted field the
                agreeing answers it needs.
            Q27: The version gives each species group its accepted rank.
            Q28: If the rule has species settings: the version gives each species its threat
                categories and its sensitive mark.
            Q29: If she accepted proposals: the version takes in each threat category proposal that
                the coordinator accepted.
            Q30: If the parameters form a group: each group that the parameters give without an
                identifier exists as a species group.
            Q31: If the parameters form a group: the group takes the name that the coordinator gave
                it.
            Q32: If the parameters form a group: the group belongs to the organisation.
            Q33: Each group that the parameters give holds the species that they give it, and no
                other; a species leaves the group that held it before.

        Arrival:
            The version is in force from its arrival time (D-371, D-908); when another change over
            the same version reached the cloud first, hers stays in the history marked not counted
            and she makes it again over the version in force (UC-37 E3.1; D-370).

        Records:
            ConsensusRule (D-265, D-580).

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-37
                pre).
            replaces: The version of the rule that the new one replaces exists (UC-37 main.3).
            parameters: Every species, field and threat category proposal that the parameters name
                exists, and so does every species group that they name by its identifier (UC-37
                main.1, UC-37 V2.1). The species groups keep their rules, counted with the groups
                that the parameters leave out: each group has a name, no two groups share a name, no
                species stands in two groups, and a formed group keeps its name (C44, A67, C9 of
                D-1066).

        Raises:
            ParameterOutsideRange: A value lies outside the range of its parameter, or outside a
                range that another value sets (UC-37 E1, I-36, D-700).
            RuleChangedMeanwhile: Another coordinator changed the rule after the version she read
                (UC-37 E2, D-370).
            SensitiveSpeciesStaysSensitive: A species that the species table lists as vulnerable or
                worse is not among the sensitive species of the parameters (UC-37 E5, I-62, D-696).
            shared_kernel.errors.InvalidInputError: The species groups break a rule of
                SpeciesGroups, such as two groups of one name (C44, A67). The command reads them
                over the version that it replaces.
            shared_kernel.errors.UnknownIdentifierError: The parameters name a species group that
                the version in force does not hold, or place a species that the organisation does
                not have.
        """
        the_organisation = self._need(self._people, "the people view").organisation_of(coordinator)
        a_rule = self._find_rule_in_force(the_organisation)
        violations = self._check_ranges(parameters, a_rule)
        if violations:
            raise ParameterOutsideRange(describe(violations))
        if a_rule.get_number() != replaces:
            message = (
                f"version {a_rule.number} of the rule is in force, and her change replaces"
                f" version {replaces}"
            )
            raise RuleChangedMeanwhile(message)
        dropped = self._find_dropped_sensitive(parameters, a_rule)
        if dropped:
            raise _stays_sensitive(dropped)
        self._refuse_unknown_groups(parameters, a_rule)
        signed_at = self._clock.now()
        new_rule = ConsensusRule.create(
            the_organisation, coordinator, signed_at, a_rule, parameters
        )
        # The record supersedes no record: version 1 has none, since the founding record carries
        # it (D-1098), so the body names the replaced version by number. Synchronisation sends
        # the type at once as an urgent act and waits for the store's stamp (UC-37 main.4).
        self._outbox.append(self._own_record(new_rule, coordinator, signed_at))

    def update_individual(self, expert: PersonId, change: IndividualChange) -> None:
        """Changes an individual's photos, characteristics or description.

        Use-case steps: UC-49 main-update.1.

        Postconditions:
            Q1: One new reference photo exists for each photo she gives.
            Q2: The photo records the flank it shows.
            Q3: The photo records when it entered the catalogue.
            Q4: The individual holds the photo.
            Q5: The photo points to the brought photo that Media keeps without its metadata.
            Q6: If she replaced photos: each photo she replaces leaves the catalogue; its earlier
                versions stay in the history.
            Q7: If she marked a best photo: the photo she marked is the best one; no other photo of
                the individual is.
            Q8: If she changed the characteristics: the individual carries the characteristics she
                chose now.
            Q9: If she corrected the description: the individual takes the corrected description;
                the earlier one stays in the history.

        Arrival:
            A change that another expert's change of the same version overtook stays in the history
            marked not counted (UC-49 E3.1; D-370).

        Records:
            ReferencePhoto (D-265, D-580).
            Individual (D-265, D-580).

        Args:
            expert: A person with this identifier exists and holds the expert role (UC-49 pre).
            change: The individual exists and is in the catalogue; every photo she replaces or marks
                best belongs to it; every characteristic comes from the list of its species (UC-49
                main-update.1, I-73).

        Raises:
            IndividualChangedMeanwhile: Someone else changed the individual after the version she
                read (UC-49 E3, D-370).
            PhotoUnreadable: A photo she gives cannot be read as an image, so nothing is saved
                (UC-49 E7).
        """
        an_individual = self._find_individual(change.individual)
        if an_individual.has_changed_since(change.based_on_version):
            raise IndividualChangedMeanwhile
        self._refuse_unreadable(change.photos)
        now = self._clock.now()
        revised_individual = an_individual.revise(
            None if change.characteristics is None else set(change.characteristics),
            change.description,
            made_at=now,
        )
        act = revised_individual.record
        new_photos = an_individual.add_photos(change.photos, added_at=now, act=act)
        removals = an_individual.remove_photos(change.replaced, act=act)
        marked = (
            []
            if change.best is None
            else an_individual.mark_best_photo(
                change.best, made_at=now, act=act, leaving=change.replaced
            )
        )
        # The records of the act commit together, so the photos never show without the version
        # that they belong to (D-577).
        self._outbox.append(
            *(self._version_record(photo, expert, now) for photo in new_photos),
            *(
                self._record_of(RemovalRecord.record_type, removal.body(), expert, now)
                for removal in removals
            ),
            *(self._version_record(photo, expert, now) for photo in marked),
            self._version_record(revised_individual, expert, now),
        )

    def update_observation_field(
        self, member: PersonId, field: ObservationFieldId, changes: ObservationFieldChange
    ) -> None:
        """Changes an observation field.

        The change adds values, changes texts, sets dependencies or retires the field.

        Single values may retire as well. On the species field it also moves species onto the
        list of species identified individually, or off it, and the first species listed creates
        the individual field (D-284). Use-case steps: UC-43 main-update.3.

        Preconditions:
            P4: The changes do not rename or retire a fixed field (UC-43 main-update.1, D-802,
                I-15).
            P5: The field is not hidden from her: it is unrestricted, or its mark admits her (UC-43
                main-update.1, UC-43 main-retrieve.2, D-360, D-955).
            P6: When a model in use still proposes what she retires or deletes, she saw the count of
                those proposals and confirmed (UC-43 E2).
            A species that joins or leaves the list is a value of the species field, one that
            joins is current, and none does both (D-284); else InvalidInputError.

        Postconditions:
            Q1: If the field is a list field and the name is free: one new value exists for each
                value she added.
            Q2: If the field is the species field and the name is free: one new species exists for
                each value she added to the species field.
            Q3: The value takes its name.
            Q4: The value records when it was added, so only later answers vote on it.
            Q5: The value belongs to the field.
            Q6: If the field is the species field: the species takes its scientific name.
            Q7: If the field is the species field: the species takes the rank of its name.
            Q8: If she changed the name of the field: the name she wrote in a language replaces the
                earlier one, which the history keeps.
            Q9: If she changed the description of the field: the description she wrote in a language
                replaces the earlier one.
            Q10: If she renamed a value: the name she wrote for a value replaces the earlier one;
                answers follow the current name.
            Q11: If she changed the definition of a value: the one-line definition she wrote for a
                value replaces the earlier one.
            Q12: If she retired values: each value she retired is no longer offered.
            Q13: If she retired the field: the field is retired and no open batch asks it any more.
            Q14: If she changed the dependencies: the field depends on the fields she chose now.

        Arrival:
            The change counts only when no other change of the same version reached the cloud first;
            otherwise it stays in the history marked not counted and she makes it again (UC-43
            E10.1, E4.1; D-370).

        Records:
            FieldValue (D-265, D-580).
            Species (D-265, D-580).
            ObservationField (D-265, D-580).

        Args:
            member: A person with this identifier exists and holds the expert or coordinator role
                (UC-43 pre).
            field: An observation field with this identifier exists (UC-43 main-update.1, UC-43
                main-delete.1).
            changes: Every field that the changes make the field depend on exists, and every value
                they retire or rename belongs to the field (UC-43 main-update.1, D-805).

        Raises:
            NameAlreadyHeld: Another field, or another value of the field, holds a new name in one
                of its languages, whatever its capitals; retired ones count. Another species holds
                a new scientific name. The message names the holder (UC-43 E1, I-72).
            DependencyCircle: The new dependencies make the field depend on itself through the
                fields it depends on (UC-43 E9, I-14, D-805).
            FieldHasCurrentDependents: The changes retire the field while other current fields
                depend on it (UC-43 E11).
            FieldChangedMeanwhile: Someone else changed the field after the version she read,
                moved a species that she moves onto the list or off it, or retired a species that
                she adds to it (UC-43 E4, D-698, D-284).
        """
        a_field = self._find_observation_field(field)
        # Before FieldChange.of, which refuses a retired species as an unfit input: a species
        # that someone retired after she read it is a change made meanwhile (UC-43 E4).
        self._refuse_species_changed_meanwhile(member, a_field, changes)
        reads = FieldReads(self._own.connection)
        change = FieldChange.of(a_field, changes)
        # The checks read the rows this computer shows. Another computer may hold a name, a
        # dependency or a version that this one has not received. At arrival only the last is
        # judged: of two changes that replace one version, the first to arrive counts (UC-43 E10,
        # D-370). Task A15-VALUES (#736) adds the arrival rule for value names (UC-43 E1.1).
        change.refuse_held_names(reads)
        change.refuse_circle(reads)
        change.refuse_current_dependents(reads)
        self._refuse_changed_meanwhile(member, a_field)
        now = self._clock.now()
        versions = change.versions(now)
        made = list(versions.in_record_order())
        # The first species listed brings the individual field, which the act checks before it
        # writes anything, so a refusal leaves no half of the act (D-284, UC-43 E1).
        individual = self._individual_field_to_make(change, a_field, now)
        if individual is not None:
            made.append(individual)
        records = [self._version_record(each, member, now) for each in made]
        if records:
            # A change that leaves every part as it is writes no act, since an empty act would
            # carry no record for the cloud to count (UC-43 main-update.3).
            self._outbox.append(*records)
        self._note_own_version(member, a_field, versions.field_record(a_field.record))
        self._note_own_species(member, a_field, versions.values)

    def write_message(self, author: PersonId, draft: MessageDraft) -> None:
        """Creates a message on a field of a sequence, as a doubt, a reply or a comment.

        The message is signed and dated.

        Use-case steps: UC-45 main.3, UC-45 V1.1, UC-45 V9.1.

        Preconditions:
            P3: A reply takes the field of the message it answers (UC-45 main.3).
            P4: A cited medium belongs to the sequence, and a cited moment lies within the clip
                (UC-45 V5.1, UC-45 E4).

        Postconditions:
            Q1: A new message exists.
            Q2: The message concerns that field.
            Q3: She signed it.
            Q4: The message records when it was written.
            Q5: The message records the role she writes in.
            Q6: The message keeps her words.
            Q7: If draft.addressed_to is given: the message is for that person.
            Q8: If draft.reply_to is given: the message answers that message.
            Q9: If draft.reference is given: the message points to that medium, kept as an
                identifier of the Media module.
            Q10: If draft.reference names a moment of a clip: the message points to that moment of a
                clip.

        Arrival:
            The message waits in her outbox while the connection is down; one that arrives after her
            right to write it ended stays in the history, marked not counted with its reason, and
            out of the conversation until a coordinator counts it (UC-45 E2; D-370).

        Records:
            Message (D-265, D-580).

        Args:
            author: A person with this identifier exists in the organisation (UC-45 pre, UC-45
                main.3).
            draft: The sequence, the observation field, the person named, the message answered and
                the medium cited all exist, and the sequence has a field of that observation field
                (UC-45 main.3, UC-45 V1.1, UC-45 V9.1).

        Raises:
            AddresseeCannotRead: The person named cannot read the messages about the field (UC-45
                E3, UC-45 V9.2).
            MessageCarriesPrivateData: The text holds a pair of coordinates, a phone number or an
                e-mail address (UC-45 E6, D-1011). The refusal names the kind found.
        """
        people = self._need(self._people, "people")
        a_field = self._find_field_of_the_conversation(draft.sequence, draft.field, draft.reply_to)
        reading = people.get_person(author)
        self._refuse_foreign_medium(draft)
        if draft.addressed_to is not None:
            barrier = a_field.reading_barrier_for(
                draft.addressed_to, people.get_person(draft.addressed_to)
            )
            if barrier is not None:
                message = f"person {draft.addressed_to} cannot read the messages: {barrier.value}"
                raise AddresseeCannotRead(message)
        refusal = refusal_for(draft.text)
        if refusal is not None:
            raise MessageCarriesPrivateData(refusal)
        written = a_field.write(author, draft, reading, self._clock.now())
        if draft.reply_to is not None:
            # The reply names the field that the message it answers names, so the two stay together
            # when the tracks of one animal part (UC-37, UC-52 V7).
            named = self._field_named_by(draft.reply_to)
            written = replace(written, field_of_a_sequence=named)
        self._outbox.append(self._own_record(written, author, written.written_at))

    def _need[T](self, part: T | None, name: str) -> T:
        # A part with no adapter yet is None; an operation that needs it says which one lacks, so
        # the start-up wiring that predates the part keeps working (C12 of D-1066).
        if part is None:
            message = f"no adapter serves {name} yet"
            raise NotImplementedError(message)
        return part

    def _find_batch(
        self,
        batch: BatchId,
        *,
        apart_from: AssignmentId | None = None,
        active_experts: frozenset[PersonId] = frozenset(),
    ) -> Batch:
        """Read a batch as the module's file holds it, with what a take reads of it.

        The batch comes back as the shared part of its two kinds: its state, its offer, the
        sequences it holds, the fields still to answer with who answered each, and its
        assignments. A take reads nothing else of it (UC-01 main.3).

        Steps that call it: take_batch 3, assign_batch 2, cancel_batch 2, delete_batch 2,
        discard_batch_answers 2, free_unanswered_sequences 2, release_batch 2, get_room_check 2 and
        5 more.

        Args:
            batch: The batch's identifier.
            apart_from: An assignment whose person gives up her place in the batch's limit, which
                the reassignment of that assignment frees. Another assignment of hers that fills a
                place still counts her.
            active_experts: The active experts, among whom the only one still answers the fields
                that she showed as a coordinator (UC-16 E9). An operation that asks what is left for
                a person gives them; without them, a field that somebody showed is left to others.

        Returns:
            The batch.

        Raises:
            UnknownIdentifierError: When no batch has the identifier, because the caller broke
                P2; the local API answers 404.
        """
        connection = self._own.connection
        row = connection.execute(
            "SELECT code, survey, computed_difficulty, state, on_offer, coordinators_only,"
            " cancel_reason, deleted_at, difficulty_override, completed_at FROM batch WHERE id = ?",
            (str(batch),),
        ).fetchone()
        if row is None:
            message = f"no batch {batch} exists"
            raise UnknownIdentifierError(message)
        is_review = (
            connection.execute("SELECT 1 FROM review_batch WHERE id = ?", (str(batch),)).fetchone()
            is not None
        )
        found = Batch(
            batch,
            BatchCode(str(row[0])),
            None if row[1] is None else SurveyId(UUID(str(row[1]))),
            BatchDifficulty(str(row[2])),
            kind=BatchKind.REVIEW if is_review else BatchKind.ANNOTATION,
        )
        held_off = connection.execute(
            "SELECT held_off_offer FROM annotation_batch WHERE id = ?", (str(batch),)
        ).fetchone()
        found.state = BatchState(str(row[3]))
        # A batch held off the offer after a hand-back for a media problem is never offered,
        # whatever its own flag says (UC-01 main.2).
        found.on_offer = bool(row[4]) and not (held_off is not None and bool(held_off[0]))
        found.coordinators_only = bool(row[5])
        found.cancel_reason = None if row[6] is None else str(row[6])
        found.deleted_at = None if row[7] is None else dt.datetime.fromisoformat(str(row[7]))
        found.difficulty_override = None if row[8] is None else BatchDifficulty(str(row[8]))
        found.completed_at = None if row[9] is None else dt.datetime.fromisoformat(str(row[9]))
        found.held_sequences = self._held_sequences(batch)
        found.open_fields = (
            self._open_doubts(batch, active_experts)
            if is_review
            else self._open_fields(batch, found.held_sequences)
        )
        self._place_people(found, apart_from)
        return found

    def _place_people(self, found: Batch, apart_from: AssignmentId | None) -> None:
        # The batch gets its assignments, those who hold it and those who fill a place of its
        # limit, the person whose place a reassignment frees left out.
        placed: list[tuple[PersonId, bool]] = []
        for identifier, holder, state, column in self._own.connection.execute(
            "SELECT a.id, a.holder, a.state, b.covered_sequences FROM assignment a"
            " JOIN batch_assignment b ON b.id = a.id WHERE b.batch = ?",
            (str(found.id),),
        ):
            held = AssignmentId(UUID(str(identifier)))
            found.assignments.add(held)
            person = PersonId(UUID(str(holder)))
            if state in _HOLDS:
                found.holders.add(person)
            if state in _FILLS_A_PLACE and held != apart_from:
                # The limit counts the answers that arrived, so she counts as a holder until her
                # completion arrives too, as when the arrival of a take counts her (D-370).
                placed.append((person, BatchAssignment.completion_arrived(str(column))))
        found.people = BatchPeople.of(placed)

    def _find_annotation_batch(self, batch: BatchId) -> tuple[AnnotationBatch, RecordId]:
        # The batch comes back with what its next version's record carries, and with the
        # record that version supersedes: its last version, or its first record (D-265).
        connection = self._own.connection
        row = connection.execute(
            "SELECT b.code, b.survey, b.computed_difficulty, b.partition_lock, a.blind,"
            " a.held_off_offer, a.record FROM batch b JOIN annotation_batch a ON a.id = b.id"
            " WHERE b.id = ?",
            (str(batch),),
        ).fetchone()
        if row is None:
            message = f"no annotation batch {batch} exists"
            raise UnknownIdentifierError(message)
        asked = frozenset(
            ObservationFieldId(UUID(str(field[0])))
            for field in connection.execute(
                "SELECT observation_field FROM annotation_batch_asked_fields"
                " WHERE annotation_batch = ?",
                (str(batch),),
            )
        )
        found = AnnotationBatch(
            batch,
            BatchCode(str(row[0])),
            None if row[1] is None else SurveyId(UUID(str(row[1]))),
            BatchDifficulty(str(row[2])),
            blind=bool(row[4]),
            asked_fields=asked,
            lock=PartitionLockId(UUID(str(row[3]))),
        )
        found.held_off_offer = bool(row[5])
        last = RecordId(UUID(str(batch if row[6] is None else row[6])))
        return found, last

    def _held_sequences(self, batch: BatchId) -> frozenset[SequenceId]:
        # An annotation batch holds sequences by membership and a review batch holds doubtful
        # fields, so the sequences of a review batch are those of its held fields. One of the two
        # selects finds nothing for each kind (UC-06 V5, D-503). Media's view reads the same
        # statement through BatchView, so a take and its media size agree on the sequences.
        rows = self._own.connection.execute(HELD_SEQUENCES, (str(batch), str(batch))).fetchall()
        return frozenset(SequenceId(UUID(str(held[0]))) for held in rows)

    def _find_active_experts(self) -> frozenset[PersonId]:
        # A field whose answers an expert showed as a coordinator goes to another active expert, or
        # back to her while the organisation has none (UC-16 E9, D-782). Each reading opens the
        # file of Synchronisation and membership, so an operation reads it once for all its batches.
        holders = self._need(self._people, "the people view").active_holders(
            frozenset({Role.EXPERT})
        )
        return frozenset(each.person for each in holders)

    def _open_doubts(
        self,
        batch: BatchId,
        active_experts: frozenset[PersonId],
        discarded: frozenset[ObservationId] = frozenset(),
    ) -> tuple[OpenField, ...]:
        # A doubtful field of a review batch has work left while a row that held_by gives asks an
        # expert, a Final row that the draw or the audit named included (UC-16 V14, D-731). An
        # animal that nobody doubted therefore leaves no work, and the batch leaves the experts'
        # offer once no doubted animal waits for one (UC-16 V4, UC-01 E2). A sequence in repair has
        # no work left until its media open again, because nobody answers from damaged media
        # (D-301, UC-02 E1.2). The answers that an act discards count as given by nobody, and the
        # rule judges their rows with the experts on hand (UC-07 V1.2, D-273). The Final rows of a
        # field are work apart from its other rows, since no specialist answers them (UC-16 V9). A
        # field that the only active expert showed stays work of hers, marked not blind (UC-16 E9).
        reads = DoubtRows(self._own.connection)
        without = FieldStates(self._own.connection, self._experts).without(discarded)
        left = [row for row in reads.held_by(batch, without) if row.asks_an_expert]
        pairs = self._own.connection.execute(
            "SELECT DISTINCT s.sequence, s.field, COALESCE(o.readers, ?)"
            " FROM field_of_a_sequence s LEFT JOIN observation_field o ON o.id = s.field"
            " WHERE s.id IN (SELECT value FROM json_each(?))"
            " AND NOT EXISTS (SELECT 1 FROM sequence_repair r"
            "  WHERE r.sequence = s.sequence AND r.in_repair = 1)",
            (
                FieldReaders.EVERY_MEMBER.value,
                json.dumps([str(row.identifier) for row in left]),
            ),
        ).fetchall()
        readers_of = {
            DoubtKey(SequenceId(UUID(str(s))), ObservationFieldId(UUID(str(f)))): FieldReaders(
                str(readers)
            )
            for s, f, readers in pairs
        }
        return tuple(
            OpenField(
                doubt.sequence,
                doubt.field,
                readers_of[doubt],
                work.answered_by,
                work.escalated_by,
                frozenset(
                    each
                    for each in work.shown_by
                    if not reviewing.is_only_expert_among(each, active_experts)
                ),
                is_final,
            )
            for is_final in (False, True)
            for doubt, work in reads.work_on([r for r in left if r.is_final is is_final]).items()
            if doubt in readers_of
        )

    def _leave_out(
        self,
        a_batch: Batch,
        discarded: frozenset[ObservationId],
        active_experts: frozenset[PersonId],
    ) -> None:
        """Show a batch as the discard of some of its answers leaves it.

        The person named finds open each field that only those answers made Final, and Final each
        field that only they kept open, such as by a flag. A sequence that the batch freed as
        complete comes back with an open field, so the new assignment covers it too (UC-07 V1.1,
        UC-43 Update step 4).

        Called by reassign_assignment, before the checks of steps 4 to 7.

        Args:
            a_batch: The batch, whose open fields and held sequences change in memory only.
            discarded: The answers that the act discards.
            active_experts: The active experts, as for ``_find_batch``.
        """
        if a_batch.kind is BatchKind.REVIEW:
            a_batch.open_fields = self._open_doubts(a_batch.id, active_experts, discarded)
            return
        judged = fields_after_discard(self._own.connection, self._experts, a_batch.id, discarded)
        touched = {(each.sequence, each.field) for each in judged}
        opened = tuple(
            OpenField(
                each.sequence,
                each.field,
                each.readers,
                self._answered_by(str(each.sequence), str(each.field)),
            )
            for each in judged
            if each.is_open
        )
        a_batch.open_fields = opened + tuple(
            each for each in a_batch.open_fields if (each.sequence, each.field) not in touched
        )
        a_batch.held_sequences |= {each.sequence for each in opened}

    def _open_fields(self, batch: BatchId, held: Collection[SequenceId]) -> tuple[OpenField, ...]:
        return tuple(
            OpenField(sequence, field, readers, self._answered_by(str(sequence), str(field)))
            for (sequence, field), readers in self._find_work_left(batch, held).items()
        )

    def _find_work_left(
        self, batch: BatchId, held: Collection[SequenceId]
    ) -> dict[tuple[SequenceId, ObservationFieldId], FieldReaders]:
        """Find the fields that an annotation batch still asks of the sequences that it holds.

        ``asks_annotators`` of the kernel decides which field still has work. A field that an
        expert's answer took out of Final has none, since it waits for the other experts (D-943).
        The reads that hide a Final value from a person who has not answered yet use the same
        condition, but they count that field (D-1018).

        Args:
            batch: The batch, which gives the fields that it asks.
            held: The sequences that it holds, or would hold after a change (UC-06 V9.1).

        Returns:
            The readers of each such field, by its sequence and its observation field.
        """
        pairs = self._own.connection.execute(
            "SELECT m.value, f.observation_field,"  # noqa: S608  # nosec B608  # Fixed text, no value.
            " COALESCE(o.readers, ?) FROM json_each(?) m"
            " JOIN annotation_batch_asked_fields f ON f.annotation_batch = ?"
            " LEFT JOIN observation_field o ON o.id = f.observation_field"
            f" WHERE {asks_annotators('m.value', 'f.observation_field', counts_reopened=False)}",
            (
                FieldReaders.EVERY_MEMBER.value,
                json.dumps(sorted(str(sequence) for sequence in held)),
                str(batch),
            ),
        ).fetchall()
        return {
            (SequenceId(UUID(str(sequence))), ObservationFieldId(UUID(str(field)))): FieldReaders(
                str(readers)
            )
            for sequence, field, readers in pairs
        }

    def _answered_by(self, sequence: str, field: str) -> frozenset[PersonId]:
        # A discarded answer counts as no answer, and a superseded one is replaced by a newer
        # answer of the same person (D-521, D-419), as the kernel's sequences_left_to reads them.
        rows = self._own.connection.execute(
            "SELECT DISTINCT a.classified_by FROM answer a"
            " JOIN observation o ON o.id = a.id"
            " JOIN field_of_a_sequence s ON s.id = o.field_of_a_sequence"
            " WHERE s.sequence = ? AND s.field = ? AND a.state = ?"
            " AND a.id NOT IN (SELECT answer FROM discard_discarded_answers)",
            (sequence, field, AnswerState.CURRENT.value),
        ).fetchall()
        return frozenset(PersonId(UUID(str(held[0]))) for held in rows)

    def _is_locked(self, batch: BatchId) -> bool:
        """Tell whether a coordinator's partition lock covers the batch now.

        A lock covers a batch of its own kind that holds one of the sequences the lock keeps. A
        lock that lapsed, or whose removal waits, covers nothing (D-904).

        Steps that call it: take_batch 4 and assign_batch 6.

        Args:
            batch: The batch's identifier.

        Returns:
            True when a lock that holds covers the batch.
        """
        return self._lock_over(batch) is not None

    def _lock_over(self, batch: BatchId) -> PartitionLock | None:
        """Find the partition lock that covers the batch now, with the coordinator who holds it.

        Steps that call it: list_excluded_batches 3 and, through _is_locked, take_batch 4.

        Args:
            batch: The batch's identifier.

        Returns:
            The lock, or None when no lock that holds covers the batch.
        """
        connection = self._own.connection
        is_review = connection.execute(
            "SELECT 1 FROM review_batch WHERE id = ?", (str(batch),)
        ).fetchone()
        kind = BatchKind.ANNOTATION if is_review is None else BatchKind.REVIEW
        held = self._held_sequences(batch)
        now = self._clock.now()
        rows = connection.execute(
            "SELECT id, holder, scope FROM partition_lock"
            " WHERE id NOT IN (SELECT removed FROM removal_record) ORDER BY id"
        ).fetchall()
        return next(
            (
                lock
                for lock in (PartitionLock.from_row(*map(str, row)) for row in rows)
                if lock.scope.kind is kind
                and not lock.sequences.isdisjoint(held)
                and lock.holds_at(now, self._heartbeats.last_marked(lock.id))
            ),
            None,
        )

    def _why_not_on_offer(self, a_batch: Batch) -> str | None:
        # The three causes of UC-01 E7 each say what a coordinator did, so the person reads which.
        if a_batch.state is BatchState.CANCELLED:
            return "a coordinator cancelled it"
        if a_batch.state is BatchState.DELETED:
            return "a coordinator deleted it"
        if self._is_locked(a_batch.id):
            return "a coordinator is changing it"
        return None

    def _check_room(self, holder: PersonId, batch: BatchId) -> RoomCheck:
        """Compare the size of the batch's media with the room this computer has above its floor.

        The room belongs to this computer, whoever takes the batch, so the person does not change
        the answer (D-593).

        Steps that call it: take_batch 6.

        Args:
            holder: The person who asks; the answer does not depend on her.
            batch: The batch's identifier.

        Returns:
            The media size and the free room above the 2 GB the store keeps free, in bytes, with
            the local store's disk.
        """
        del holder  # The disk is the computer's own, so the person changes nothing.
        media = self._need(self._media, "the media view")
        store = self._need(self._store, "the local store")
        return room_check(media.total_size(batch), store.read_disk())

    def _refuse_full_batch(self, holder: PersonId, a_batch: Batch) -> None:
        # The batch may have as many people as its consensus rule needs; a take that would add
        # another is refused here, and the arrival of another computer's take is judged when its
        # record arrives (UC-01 E2, E8; D-901).
        self._count_places(a_batch)
        if a_batch.would_exceed_people(holder):
            message = (
                f"batch {a_batch.code} has the {a_batch.people_allowed} people its consensus rule"
                " needs"
            )
            raise BatchNothingLeftForHolder(message)

    def _count_places(
        self, a_batch: Batch, discarded: frozenset[ObservationId] = frozenset()
    ) -> None:
        # Each person named earlier in the act will answer what she has not answered, so the
        # places are counted again for the person after her (UC-07 E7, D-545). A batch with no
        # known limit has room for anyone, so no take or offer leaves it out.
        if self._limits is not None:
            a_batch.people_allowed = self._limits.people_allowed(
                a_batch.id, a_batch.people, discarded
            )

    def _find_offered_batches(self, person: PersonId, kind: BatchKind) -> list[Batch]:
        """Find the batches of one kind that the offer shows the person, in the order of codes.

        A batch is on offer while it is open, no partition lock covers it and it has fewer
        people than its consensus rule needs. The person sees it when her roles may take it and
        it holds work that she can still do (UC-01 main.2, V1.2; D-901, D-955). An inactive
        person sees none (UC-36).

        Steps that call it: list_offered_batches 2, get_offer_counts 2 and
        list_offered_review_batches 2.

        Args:
            person: The person who asks.
            kind: Annotation batches or review batches.

        Returns:
            The batches, as take_batch reads them.
        """
        reading = self._need(self._people, "the people view").get_person(person)
        if reading.status is PersonStatus.INACTIVE:
            return []
        roles = set(reading.roles_in_force)
        rows = self._own.connection.execute(
            "SELECT b.id, r.id IS NOT NULL FROM batch b LEFT JOIN review_batch r ON r.id = b.id"
            " WHERE b.state = ? AND b.on_offer = 1 ORDER BY b.code, b.id",
            (BatchState.OPEN.value,),
        ).fetchall()
        wanted = kind is BatchKind.REVIEW
        active_experts = self._find_active_experts() if wanted else frozenset()
        found: list[Batch] = []
        for identifier, is_review in rows:
            if bool(is_review) is not wanted:
                continue
            a_batch = self._find_batch(
                BatchId(UUID(str(identifier))), active_experts=active_experts
            )
            if not a_batch.is_offered_to(person, roles) or self._is_locked(a_batch.id):
                continue
            self._count_places(a_batch)
            if not a_batch.would_exceed_people(person):
                found.append(a_batch)
        return found

    def _refuse_open_assignment(self, person: PersonId, kind: AssignmentKind) -> None:
        # A take that still waits for its arrival may yet count, so it keeps her from taking a
        # second batch of its kind; the two kinds count apart (UC-01 E1, D-370). The module cannot
        # tell a take whose record never reached the cloud store from one that waits, so both
        # refuse her list until the second read of the store settles it (UC-01 E9.3).
        still_open = self._find_open_assignments(person, kind)
        if still_open:
            code = self._code_of(still_open[0].batch)
            message = f"{person} still holds the unfinished {kind.value} batch {code}"
            raise AssignmentStillOpen(message)

    def _find_open_assignments(
        self, holder: PersonId, kind: AssignmentKind | None
    ) -> list[UnfinishedAssignment]:
        """Find the holder's batch assignments that are Issued or Being worked, oldest first.

        A take whose record still waits comes back too, marked not counted, because it may yet
        count (D-370).

        Steps that call it: get_open_assignment 2 and list_open_assignments 2.

        Args:
            holder: The person who holds them.
            kind: The kind to keep, or None for both kinds.

        Returns:
            The assignments.
        """
        rows = self._own.connection.execute(
            "SELECT a.id, b.batch, a.kind, b.covered_sequences FROM assignment a"
            " JOIN batch_assignment b ON b.id = a.id"
            " WHERE a.holder = ? AND a.state IN (?, ?) ORDER BY a.issued_at, a.id",
            (str(holder), AssignmentState.ISSUED.value, AssignmentState.BEING_WORKED.value),
        ).fetchall()
        return [
            UnfinishedAssignment(
                assignment=AssignmentId(UUID(str(held))),
                batch=BatchId(UUID(str(batch))),
                holder=holder,
                counted=BatchAssignment.read_column(str(column))[1] is not None,
            )
            for held, batch, found, column in rows
            if kind is None or found == kind.value
        ]

    def _code_of(self, batch: BatchId) -> BatchCode:
        (code,) = self._own.connection.execute(
            "SELECT code FROM batch WHERE id = ?", (str(batch),)
        ).fetchone()
        return BatchCode(str(code))

    def _refuse_unknown_batch(self, batch: BatchId) -> None:
        # A query that reads only the rows that point at a batch would answer for a batch that
        # does not exist as for one with no rows, so it refuses the identifier first (P2).
        found = self._own.connection.execute("SELECT 1 FROM batch WHERE id = ?", (str(batch),))
        if found.fetchone() is None:
            message = f"no batch {batch} exists"
            raise UnknownIdentifierError(message)

    def _refuse_unknown_filter(self, coordinator: PersonId, filter_: AssignmentFilter) -> None:
        # The screen picks them from its lists, so one that the file or the people view does not
        # know breaks P2, which the local API answers as unknown (UC-42 main.1).
        del coordinator
        if filter_.batch is not None:
            self._refuse_unknown_batch(filter_.batch)
        if filter_.person is not None:
            self._need(self._people, "the people view").get_person(filter_.person)

    def _agreements(
        self, reads: DistributionReads, row: AssignmentReading, fields: list[FieldOfASequenceId]
    ) -> tuple[FieldAgreement, ...]:
        """Compare a person's answers with the others' on each field that she answered.

        An expert's answers in a review batch are judged against the other experts who answered
        the same fields, never against the annotators' leading answer (UC-07 V1.1).

        Steps that call it: get_answer_summary 3.

        Args:
            reads: The reads of the module's file.
            row: The assignment under review.
            fields: The fields of the sequences that she answered.

        Returns:
            The agreement of each observation field, in the order of their identifiers.
        """
        rows = reads.field_rows(fields)
        votes = reads.votes(rows)
        review = row.kind is AssignmentKind.REVIEW
        sums: dict[ObservationFieldId, list[int]] = {}
        for identifier, each in rows.items():
            counted = {
                vote.person: vote.key
                for vote in votes.get(identifier, ())
                if not review or vote.person == row.holder or vote.role in _EXPERT_ROLES
            }
            tally = sums.setdefault(each.field, [0, 0, 0, 0])
            for index, count in enumerate(match_tallies(counted, row.holder)):
                tally[index] += count
        return tuple(
            FieldAgreement(
                field=field,
                person_match=0.0 if tally[1] == 0 else tally[0] / tally[1],
                others_match=None if tally[3] == 0 else tally[2] / tally[3],
                suggestion=suggestion_for(Tally(*tally[:2]), Tally(*tally[2:])),
            )
            for field, tally in sorted(sums.items(), key=lambda item: str(item[0]))
        )

    def _silent_assignments(
        self, coordinator: PersonId, batches: Collection[BatchId] | None
    ) -> list[SilentAssignment]:
        """List the assignments that have had no answer for the days of the notice, oldest first.

        Steps that call it: list_silent_assignments 2 and list_batches_to_distribute 3.

        Args:
            coordinator: The coordinator, whose organisation sets the days of the notice.
            batches: The batches to keep, or None for every batch.

        Returns:
            The silent assignments, ordered by the day they went silent.
        """
        people = self._need(self._people, "the people view")
        days = self._find_settings(people.organisation_of(coordinator)).assignment_idle_days
        now = self._clock.now()
        silent = []
        for row in DistributionReads(self._own.connection).unfinished(batches):
            since = silent_since(row.last_answer_at, row.issued_at, now, days)
            if since is not None:
                silent.append(
                    SilentAssignment(
                        assignment=row.assignment, batch=row.batch, person=row.holder, since=since
                    )
                )
        return sorted(silent, key=lambda each: (each.since, str(each.assignment)))

    def _open_batch_ids(self) -> list[BatchId]:
        """List the open batches, annotation and review, in the order of their codes.

        Steps that call it: list_batches_to_distribute 2 and list_batches_with_open_fields 2.

        Returns:
            The batches' identifiers.
        """
        rows = self._own.connection.execute(
            "SELECT id FROM batch WHERE state = ? ORDER BY code, id", (BatchState.OPEN.value,)
        ).fetchall()
        return [BatchId(UUID(str(identifier))) for (identifier,) in rows]

    def _open_fields_notice(self, a_batch: Batch) -> OpenFieldsNotice | None:
        """Find the fields that stay open after every person of an annotation batch answered.

        Each person who holds the batch must have answered everything left that her assignment
        covers, and a field with a row of its own must still need answers (UC-07 V8.1). A person
        who completed her assignment answered all she can.

        Steps that call it: list_batches_with_open_fields 3 and list_batches_to_distribute 3.

        Args:
            a_batch: The batch.

        Returns:
            The open fields and the people of the batch, or None when someone has work left, the
            batch is no open annotation batch or no field stays open.
        """
        if a_batch.kind is BatchKind.REVIEW or a_batch.state is not BatchState.OPEN:
            return None
        people = self._need(self._people, "the people view")
        placed = [
            row
            for row in DistributionReads(self._own.connection).of_batches([a_batch.id])
            if row.state.value in _FILLS_A_PLACE
        ]
        for row in placed:
            if row.state.value not in _HOLDS:
                continue
            roles = people.get_person(row.holder).roles_in_force
            left = {f.sequence for f in a_batch.open_fields if f.waits_for(row.holder, roles)}
            if left & row.covered:
                return None
        needs = BatchNeeds(self._own.connection).of(a_batch)
        open_rows = frozenset(each.row for each in needs if each.row and each.still_needed > 0)
        if not placed or not open_rows:
            return None
        return OpenFieldsNotice(
            batch=a_batch.id, open_fields=open_rows, people=frozenset(row.holder for row in placed)
        )

    def _to_distribute(
        self, a_batch: Batch, silent: Sequence[SilentAssignment]
    ) -> BatchToDistribute:
        """Describe a batch for the list of batches to distribute (UC-07 main.1, V6, V8, V9).

        Steps that call it: list_batches_to_distribute 3 and get_batch_to_distribute 3.

        Args:
            a_batch: The batch.
            silent: The silent assignments of the batch, oldest first.

        Returns:
            The batch with its needs and its marks.
        """
        summary = self._summarise_batch(a_batch.id)
        reads = DistributionReads(self._own.connection)
        needs = BatchNeeds(self._own.connection).of(a_batch)
        facts = self._reads.facts_of(a_batch.held_sequences)
        notice = self._open_fields_notice(a_batch)
        return BatchToDistribute(
            batch=a_batch.id,
            kind=a_batch.kind,
            surveys=frozenset({summary.survey, *(each.survey for each in facts.values())}),
            deployments=frozenset(each.deployment for each in facts.values()),
            cameras=summary.cameras,
            period_start=summary.period.start,
            period_end=summary.period.end,
            sequence_count=summary.sequences,
            asked_fields=summary.fields,
            carries_proposals=summary.carries_proposals,
            priority=summary.priority,
            night_share=summary.night_share,
            difficulty=summary.difficulty,
            difficulty_reasons=summary.difficulty_reasons,
            field_progress=summary.progress,
            share_complete=summary.share_complete,
            # The page of the batches shows the same two figures, so one count gives them to both.
            answers_needed=summary.answers_still_needed,
            expected_minutes=summary.expected_minutes,
            holders=summary.holders,
            short_fields=frozenset(
                each.row for each in needs if each.row is not None and each.still_needed > 0
            ),
            was_handed_back=reads.was_handed_back(a_batch.id),
            silent_assignments=tuple(silent),
            open_fields=frozenset() if notice is None else notice.open_fields,
            held_off=None if a_batch.kind is BatchKind.REVIEW else reads.held_off(a_batch.id),
        )

    def _list_sequences(
        self, sequences: frozenset[SequenceId], coordinator: PersonId
    ) -> list[Listed]:
        """Gather, for each sequence of a scope, what the filters and the order of a listing read.

        Steps that call it: get_sequence_listing 2 to 8.

        Args:
            sequences: The sequences of the scope.
            coordinator: Who reads the listing.

        Returns:
            The sequences in no fixed order, each with its facts; the listing orders them.
        """
        consult = self._need(self._consult, "the consult reads")
        reads = ConsultRows(self._own.connection)
        described = consult.describe(sequences)
        proposals = reads.proposals_of(sequences)
        names = reads.value_names({p.value for p in proposals if p.value is not None})
        fields = by_sequence(reads.fields_of(sequences))
        answers = by_sequence(reads.answers_of(sequences))
        memberships = by_sequence(reads.memberships_of(sequences))
        queue = by_sequence(reads.waiting_queue(sequences))
        withheld = self._runs_withheld_from(coordinator, {each.run for each in proposals})
        proposed = by_sequence([each for each in proposals if each.run not in withheld])
        identified = reads.identified(sequences)
        return [
            listed_from(
                described[sequence],
                fields=fields.get(sequence, []),
                proposals=proposal_summaries(proposed.get(sequence, []), names),
                memberships=memberships.get(sequence, []),
                queue=queue.get(sequence, []),
                answers=answers.get(sequence, []),
                identified=sequence in identified,
            )
            for sequence in sequences
        ]

    def _still_to_answer(
        self, coordinator: PersonId, roles: "frozenset[Role] | set[Role]"
    ) -> frozenset[SequenceId]:
        """Find the sequences that a coordinator still has to answer in the batches she holds.

        Her own work on them stays independent, so she reads no one's answer on them until she
        has answered or shows the answers on purpose (UC-52 step 4, D-1018).

        Steps that call it: list_person_answers 3.

        Args:
            coordinator: The coordinator.
            roles: The roles she holds now.

        Returns:
            The sequences of her unfinished annotation assignments with a field waiting for her.
        """
        statement, parameters = sequences_left_to(coordinator, roles)
        rows = self._own.connection.execute(statement, parameters)
        return frozenset(SequenceId(UUID(str(sequence))) for (sequence,) in rows)

    def _summarise_assignment(
        self, assignment: AssignmentId, active_experts: frozenset[PersonId]
    ) -> AssignmentSummary:
        """Read an assignment with its batch, the sequences left to its holder and their media.

        The sequences left are those the assignment covers that still wait for her. For an
        annotation batch they follow the rule of her canvas and her home
        (``sequences_to_annotate``). Those two count every sequence that the batch holds now, so
        they show more when the batch holds one that the assignment does not cover. A sequence
        whose species went to the experts as «Especie sensible» counts in all three, although a
        take skips it (UC-02 main.1, D-944). For a review batch they are the sequences with a
        doubtful field that waits for her, by the roles she holds now (UC-01 main.4, D-521, D-955).

        Steps that call it: get_open_assignment 3, get_assignment 3 and list_open_assignments 3.

        Args:
            assignment: The assignment.
            active_experts: The active experts, as for ``_find_batch``.

        Returns:
            Its summary.

        Raises:
            UnknownIdentifierError: When no batch assignment has the identifier, because the
                caller broke a precondition; the local API answers 404.
        """
        held = DistributionReads(self._own.connection).assignment(assignment)
        a_batch = self._find_batch(held.batch, active_experts=active_experts)
        return AssignmentSummary(
            assignment=assignment,
            batch=a_batch.id,
            code=a_batch.code,
            kind=held.kind,
            state=held.state,
            sequences_left=len(self._waiting_for_holder(held, a_batch) & held.covered),
            media_size=self._need(self._media, "the media view").total_size(a_batch.id),
            holder=held.holder,
            sequence_count=len(held.covered),
        )

    def _waiting_for_holder(self, held: AssignmentReading, a_batch: Batch) -> frozenset[SequenceId]:
        if a_batch.kind is BatchKind.ANNOTATION:
            return sequences_to_annotate(self._own.connection, held)
        holder = self._need(self._people, "the people view").get_person(held.holder)
        return frozenset(
            field.sequence
            for field in a_batch.open_fields
            if field.waits_for(held.holder, holder.roles_in_force)
        )

    def _summarise_offer(
        self, a_batch: Batch, annotator: PersonId, times: OfferTimes
    ) -> OfferedBatch:
        """Describe an offered annotation batch for the person, and what the recommendation reads.

        Steps that call it: list_offered_batches 3 and get_offer_counts 3.

        Args:
            a_batch: The offered batch.
            annotator: The person who asks.
            times: Her times and the organisation's.

        Returns:
            The offer and its candidate for the recommendation.
        """
        roles = set(
            self._need(self._people, "the people view").get_person(annotator).roles_in_force
        )
        facts = self._reads.facts_of(a_batch.held_sequences)
        blind, priority = self._own.connection.execute(
            "SELECT blind, priority FROM annotation_batch WHERE id = ?", (str(a_batch.id),)
        ).fetchone()
        # A blind batch hides the proposals, so none of its sequences carries one for her.
        proposed = {s for s, f in facts.items() if f.confidence is not None and not blind}
        left = {f.sequence for f in a_batch.open_fields if f.waits_for(annotator, roles)}
        night = night_share(facts.values())
        terms = duration_terms(len(left & proposed), len(left - proposed), times)
        listed = [*facts.values()]
        offer = BatchOffer(
            batch=a_batch.id,
            code=a_batch.code,
            survey=a_batch.survey if a_batch.survey is not None else listed[0].survey,
            deployments=frozenset(f.deployment for f in listed),
            deployment_codes=self._deployment_codes(f.deployment for f in listed),
            cameras=frozenset(f.camera for f in listed),
            period=_period_of(listed),
            sequences_left=len(left),
            people_count=self._fewest_people(a_batch),
            carries_proposals=is_batch_with_proposals(len(proposed) / max(len(facts), 1)),
            night_share=night,
            difficulty=_DIFFICULTY_OF_CLASS[
                a_batch.difficulty_override or a_batch.computed_difficulty
            ],
            expected_duration=expected_duration(terms),
            recommended_by=None,
            asked_fields=self._asked_names(a_batch.id, frozenset(roles)),
            duration_terms=terms,
        )
        candidate = Candidate(
            a_batch.id,
            a_batch.code,
            None if priority is None else int(priority),
            is_night_batch(night),
            offer.expected_duration,
        )
        return OfferedBatch(offer, candidate)

    def _asked_names(self, batch: BatchId, roles: frozenset[Role]) -> tuple[str, ...]:
        """Name the fields that the batch asks her, in the order of the annotation screen.

        A field that a coordinator restricted from her roles stays out (D-955).

        Steps that call it: list_offered_batches 3 and get_offer_counts 3.
        """
        asked = self._asked_readers(batch)
        # The record of a field may arrive after the record of the batch that asks it, so a field
        # without a row is left unnamed, and one such field never fails the whole list
        # (C52 of D-1079).
        held = {
            ObservationFieldId(UUID(str(found[0])))
            for found in self._own.connection.execute(
                "SELECT id FROM observation_field WHERE id IN (SELECT value FROM json_each(?))",
                (identifier_list(asked),),
            )
        }
        placed = self._fields_in_screen_order(
            {field: readers for field, readers in asked.items() if field in held}, roles
        )
        return tuple(each.wording.original for each in placed)

    def _deployment_codes(self, deployments: Iterable[DeploymentId]) -> tuple[str, ...]:
        """Read the code of each deployment once and put the codes in alphabetical order.

        Each sequence of the batch names its deployment, so the same deployment comes up once for
        each of its sequences, and the offer names it once (UC-01 main.2). Two deployments may
        share a code, since a coordinator may delete a deployment that keeps its media and a new
        one then takes its code (UC-13 E3, D-390), so the offer lists a shared code twice, once for
        each deployment it names.

        Args:
            deployments: The deployment of each sequence of the batch.

        Returns:
            The code of each distinct deployment, in alphabetical order.
        """
        return sort_alphabetically(self._reads.deployment_code(d) for d in set(deployments))

    def _fewest_people(self, a_batch: Batch) -> int:
        # PACHA counts the people sequence by sequence, since the batch stays on offer while one
        # of its sequences has fewer people than the rule needs: the holders of its assignments
        # that cover the sequence, and those who answered it, so that a person who handed the
        # batch back counts only on the sequences she answered (UC-01 main.2, UC-05).
        rows = self._own.connection.execute(
            "SELECT a.holder, b.covered_sequences FROM assignment a"
            " JOIN batch_assignment b ON b.id = a.id WHERE b.batch = ? AND a.state IN (?, ?, ?)",
            (
                str(a_batch.id),
                AssignmentState.ISSUED.value,
                AssignmentState.BEING_WORKED.value,
                AssignmentState.COMPLETE.value,
            ),
        ).fetchall()
        holding = [
            (str(holder), BatchAssignment.read_column(str(column))[0]) for holder, column in rows
        ]
        open_sequences = {f.sequence for f in a_batch.open_fields}
        counts = [
            len(
                {holder for holder, covered in holding if sequence in covered}
                | {
                    str(p)
                    for f in a_batch.open_fields
                    if f.sequence == sequence
                    for p in f.answered_by
                }
            )
            for sequence in open_sequences
        ]
        return min(counts, default=0)

    def _sequence_times(self, person: PersonId) -> OfferTimes:
        """Read how long answered sequences took the person and the whole organisation.

        A sequence's time is the longest time on screen among one person's standing answers on
        it, since the answers given together on a sequence share its time on her screen (UC-02,
        D-414). A sequence carries a proposal when the model ran on it (D-500).

        Steps that call it: list_offered_batches 3.

        Args:
            person: The person who asks.

        Returns:
            Her times and the organisation's.
        """
        rows = self._own.connection.execute(
            "SELECT a.classified_by, o.sequence, MAX(a.time_taken) FROM answer a"
            " JOIN observation o ON o.id = a.id"
            " WHERE a.state = ? AND a.time_taken IS NOT NULL"
            " AND a.id NOT IN (SELECT answer FROM discard_discarded_answers)"
            " GROUP BY a.classified_by, o.sequence",
            (AnswerState.CURRENT.value,),
        ).fetchall()
        facts = self._reads.facts_of({SequenceId(UUID(str(sequence))) for _, sequence, _ in rows})
        timed = [
            TimedSequence(
                author=PersonId(UUID(str(author))),
                with_proposal=facts[SequenceId(UUID(str(sequence)))].confidence is not None,
                taken=dt.timedelta(microseconds=int(taken)),
            )
            for author, sequence, taken in rows
        ]
        return offer_times(timed, person)

    def _kind_scores(self, person: PersonId) -> KindScores:
        """Score how well the person answers day and night sequences (UC-01 main.2, D-414).

        A sequence counts as a night sequence by the rule of a night batch over its own media:
        more than half of the media with a known time were taken at night (UC-01 V3.1).

        Steps that call it: list_offered_batches 3 and get_what_to_start 3.

        Args:
            person: The person who asks.

        Returns:
            Her share of matching answers on Final fields of each kind, with the counts.
        """
        answers = read_answers_on_final_fields(self._own.connection, person)
        facts = self._reads.facts_of({a.sequence for a in answers})
        return KindScores.of(
            JudgedAnswer(
                night=is_night_batch(night_share([facts[a.sequence]])),
                matched=answer_matches(a.given, a.outcome),
            )
            for a in answers
        )

    def _review_offer(self, a_batch: Batch, expert: PersonId, roles: set[Role]) -> ReviewBatchOffer:
        """Describe an offered review batch for the expert (UC-01 V1.2).

        Steps that call it: list_offered_review_batches 3.

        Args:
            a_batch: The offered review batch.
            expert: The expert who asks.
            roles: Her roles now.

        Returns:
            The offer.
        """
        # A field answered per animal holds one row per track, and DoubtfulFieldNeed names no
        # track, so the pair shows the answers that its most demanding row still asks. The design
        # leaves this open, and the planner may reopen it (D-1114).
        needs: defaultdict[DoubtKey, int] = defaultdict(int)
        for row in DoubtRows(self._own.connection).held_by(a_batch.id):
            needs[row.doubt] = max(needs[row.doubt], row.answers_asked)
        mine = sorted(
            {(f.sequence, f.field) for f in a_batch.open_fields if f.waits_for(expert, roles)},
            key=str,
        )
        # A take that waits for its arrival names no holder yet, as its own holder's list shows
        # no assignment (UC-01 main.4, V1.2).
        holding = [held for held in self._find_holding_assignments(a_batch.id) if held.counted]
        listed = [*self._reads.facts_of(a_batch.held_sequences).values()]
        return ReviewBatchOffer(
            batch=a_batch.id,
            code=a_batch.code,
            survey=a_batch.survey if a_batch.survey is not None or not listed else listed[0].survey,
            period=_period_of(listed) if listed else None,
            doubtful_fields=tuple(
                DoubtfulFieldNeed(sequence=s, field=f, answers_still_needed=needs[DoubtKey(s, f)])
                for s, f in mine
            ),
            holders=frozenset(held.holder for held in holding),
            assignment=holding[0].assignment if holding else None,
            fields_left=len(mine),
        )

    def _find_holding_assignments(self, batch: BatchId) -> list[UnfinishedAssignment]:
        # The holders of a batch's unfinished assignments, oldest first (A7, A8).
        rows = self._own.connection.execute(
            "SELECT a.holder, a.id, b.covered_sequences FROM batch_assignment b"
            " JOIN assignment a ON a.id = b.id"
            " WHERE b.batch = ? AND a.state IN (?, ?) ORDER BY a.issued_at, a.id",
            (str(batch), AssignmentState.ISSUED.value, AssignmentState.BEING_WORKED.value),
        ).fetchall()
        return [
            UnfinishedAssignment(
                assignment=AssignmentId(UUID(str(held))),
                batch=batch,
                holder=PersonId(UUID(str(holder))),
                counted=BatchAssignment.read_column(str(column))[1] is not None,
            )
            for holder, held, column in rows
        ]

    def _standings(
        self, a_assignment: BatchAssignment, annotator: PersonId
    ) -> list[SequenceStanding]:
        """Read what each sequence that the batch holds now means to the annotator (UC-02 main.1).

        An answer counts as hers while it is Current and no coordinator discarded it (D-521).
        """
        held = sorted(a_assignment.still_held, key=str)
        facts = self._reads.facts_of(held)
        reads = StandingReads(self._own.connection, annotator, a_assignment.asked_fields)
        return [
            SequenceStanding(
                sequence,
                facts[sequence].confidence,
                facts[sequence].captured_at,
                own,
                returned_at=returned_during(own.last_returned_at, a_assignment.issued_at),
            )
            for sequence in held
            for own in [reads.of(sequence)]
        ]

    def _left_for(
        self, a_assignment: BatchAssignment, annotator: PersonId
    ) -> tuple[SequenceId, ...]:
        """Give the sequences left for the holder, the next first (UC-02 main.1, V11.2, E2.1)."""
        work = self._need(self._work, "the unsaved work").open_work(a_assignment.id)
        return sequences_to_answer(
            self._standings(a_assignment, annotator),
            set_aside=work.set_aside,
            left_open=work.left_open,
        )

    def _to_answer(
        self, a_assignment: BatchAssignment, annotator: PersonId, sequence: SequenceId, left: int
    ) -> SequenceToAnswer:
        """Build what the screen shows of the next sequence (UC-02 main.2).

        Her tracks carry the work she kept on the sequence, as she left it, or else her Current
        answers (UC-02 V11.2, E2.1, V10.2).
        """
        work = self._need(self._work, "the unsaved work").open_work(a_assignment.id)
        given = self._her_track_answers(work, annotator, sequence)
        media = tuple(self._need(self._media, "the media view").get_media(sequence))
        fact = self._reads.facts_of([sequence])[sequence]
        roles = self._roles_of(annotator)
        (blind,) = self._own.connection.execute(
            "SELECT blind FROM annotation_batch WHERE id = ?", (str(a_assignment.batch),)
        ).fetchone()
        # A blind batch measures what people see without a model, so she gets her own boxes and
        # tracks and no proposal (UC-02 V17.1, UC-06 V7, D-796).
        tracks = self._track_views(
            sequence,
            given,
            media,
            hidden=self._hidden_boxes(sequence, annotator),
            viewer=annotator if blind else None,
            blind=bool(blind),
            unsaved=sequence in work.answers,
        )
        shown = {each.track for each in tracks}
        kept = work.answers.get(sequence)
        raised = () if kept is None else kept.raised_counts
        return SequenceToAnswer(
            sequence=sequence,
            media=media,
            tracks=without_restricted_answers(self._own.connection, tracks, roles),
            deployment=SequencePlace(
                station_code=fact.station_code,
                date=fact.captured_at.date(),
                time=fact.captured_at.time(),
                height_band=self._reads.height_band_of(fact.deployment),
            ),
            proposals=()
            if blind
            else tuple(
                each for each in self._proposals_of(sequence, annotator) if each.track in shown
            ),
            fields=self._field_statuses(a_assignment, annotator, sequence, roles, given),
            sequences_left=left,
            blind=bool(blind),
            kept=_kept_marks(kept, without_restricted_counts(self._own.connection, raised, roles)),
        )

    def _her_track_answers(
        self, work: LocalWork, annotator: PersonId, sequence: SequenceId
    ) -> dict[TrackId, TrackAnswer]:
        """Give the answers that her screen shows on each animal (UC-02 V11.2, E2.1, V10.2).

        The unsaved work that she kept on the sequence comes first, as she left it, and her
        Current answers otherwise.
        """
        answer = work.answers.get(sequence) or self.get_current_answer(annotator, sequence)
        if answer is None:
            return {}
        # Work that she kept before a match may name a track that counts on another now.
        connection = self._own.connection
        return {track_counted_on(connection, t.track): t for t in answer.track_answers}

    def _track_views(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # Each argument chooses what a track shows.
        self,
        sequence: SequenceId,
        given: Mapping[TrackId, TrackAnswer],
        media: tuple[MediaView, ...],
        *,
        hidden: HiddenBoxes,
        viewer: PersonId | None = None,
        blind: bool = False,
        unsaved: bool = False,
    ) -> tuple[TrackView, ...]:
        """Give each track of the sequence with its boxes and her answers on it (A58, A59, A88).

        A track that a give or a join ended keeps its row for its number (I-11), and the screen
        leaves it out, since PACHA removes an animal left without boxes (UC-02 V7.4). Without a
        viewer, a track shows every box it holds. With one, it shows the boxes of her answers and
        the models' proposals, which ``blind`` hides, and the code of the individual that her
        answer names (UC-02 V17.1, V15.3). The caller sets ``blind`` from the batch that gives
        her the sequence. ``hidden`` names the boxes that stay out and the animals that lose every
        box that way, which show only with an answer of hers (UC-26 V3). Blindness has no part in
        which animals ``hidden`` empties. A blind batch also leaves out each track on which she
        sees no box and gave no answer, since a model or another person found that animal (UC-02
        V17.1, V15.3). Her unsaved work keeps the behaviour spans as she left them, whether she set
        the sequence aside (UC-02 V11.2) or left it open (E2.1).
        """
        views: list[TrackView] = []
        for track_id, kind in self._own.connection.execute(
            "SELECT id, kind FROM track WHERE sequence = ?"
            " AND id NOT IN (SELECT removed FROM removal_record) ORDER BY number, id",
            (str(sequence),),
        ).fetchall():
            track = TrackId(UUID(str(track_id)))
            boxes = (
                self._own.connection.execute(
                    _BOXES_OF_A_TRACK, (str(track_id), identifier_list(hidden.boxes))
                )
                if viewer is None
                else self._own.connection.execute(
                    _BOXES_SEEN_BY,
                    (str(track_id), str(viewer), int(blind), identifier_list(hidden.boxes)),
                )
            ).fetchall()
            mine = given.get(track)
            if mine is None and (track in hidden.emptied or (blind and not boxes)):
                continue
            # The best view is the medium of the box the detector was surest of; a track whose
            # boxes carry no score shows its first box, as the person placed it (UC-02 main.2).
            best = max(
                boxes, key=lambda row: -1.0 if row[4] is None else float(row[4]), default=None
            )
            views.append(
                TrackView(
                    track=track,
                    observation_type=TrackKind(str(kind)),
                    best_view=MediaId(UUID(str(best[0]))) if best else media[0].medium,
                    boxes=tuple(_box_view(row) for row in boxes),
                    field_answers=() if mine is None else mine.field_answers,
                    # A recorded answer comes with no span, so a viewer's spans are read from
                    # their records. Her unsaved work shows as she left it, whether she set the
                    # sequence aside (UC-02 V11.2) or left it open (E2.1).
                    behaviour_spans=(() if mine is None else mine.behaviour_spans)
                    if viewer is None or unsaved
                    else self._spans_of_hers(viewer, sequence, track),
                    individual=None if viewer is None else self._named_by(viewer, track),
                    following_progress=None,
                )
            )
        return tuple(views)

    def _proposal_views(
        self, rows: list[ProposalRow], member: PersonId
    ) -> tuple[ProposalView, ...]:
        """Show the models' proposals on a row to one person.

        Each proposal carries its model's «sin probar» mark and the detector's threshold at the
        start of the run that made it, 0.2 when no expert had set one (D-851, D-965). Another
        person's recompute stays out (UC-16 main.4, D-835).
        """
        models = self._need(self._models, "the models view")
        runs = models.run_settings({row.run for row in rows})
        views: list[ProposalView] = []
        for row in rows:
            run = runs.get(row.run)
            if run is not None and not run.shows_to(member):
                continue
            threshold = None if run is None else run.detection_threshold
            views.append(
                ProposalView(
                    model=row.model,
                    value=row.value,
                    probability=row.probability,
                    detection_threshold=(
                        prioritising.DEFAULT_DETECTION_THRESHOLD if threshold is None else threshold
                    ),
                    untested=models.is_untested(row.model),
                )
            )
        return tuple(views)

    def _hidden_boxes(self, sequence: SequenceId, viewer: PersonId) -> HiddenBoxes:
        """Pick the models' boxes that a person's screen leaves out (UC-26 V3, D-835)."""
        return hidden_boxes(self._own.connection, self._models, sequence, viewer)

    def _runs_withheld_from(
        self, person: PersonId, runs: Iterable[InferenceRunId]
    ) -> frozenset[InferenceRunId]:
        """Pick the runs that are another person's recompute (UC-02 V16.2, D-835).

        Their proposals reach neither this person's screens nor this person's acceptance.
        """
        asked = set(runs)
        if not asked:
            return frozenset()
        found = self._need(self._models, "the models view").run_settings(asked)
        return frozenset(run for run, settings in found.items() if not settings.shows_to(person))

    def _proposals_shown_to(
        self, person: PersonId, proposals: Sequence[ConsultProposalRow]
    ) -> list[ConsultProposalRow]:
        """Keep the proposals that are not from another person's recompute (D-835)."""
        withheld = self._runs_withheld_from(person, {each.run for each in proposals})
        return [each for each in proposals if each.run not in withheld]

    def _spans_of_hers(
        self, annotator: PersonId, sequence: SequenceId, track: TrackId
    ) -> tuple[BehaviourSpanView, ...]:
        """Give the behaviour spans of her current answers on the track, the earliest first.

        A span keeps its instants, and the screen reads offsets from the sequence's first moment,
        which the facts of the sequence give, as the record of the span does (UC-02 V13.2).
        """
        rows = self._own.connection.execute(
            "SELECT s.value, s.span FROM behaviour_span s JOIN answer a ON a.id = s.observation"
            " JOIN observation o ON o.id = a.id"
            " JOIN field_of_a_sequence f ON f.id = o.field_of_a_sequence"
            " WHERE a.classified_by = ? AND f.track = ? AND a.state = ?"
            " AND a.id NOT IN (SELECT removed FROM removal_record)"
            " ORDER BY json_extract(s.span, '$.start'), s.id",
            (str(annotator), str(track), AnswerState.CURRENT.value),
        ).fetchall()
        if not rows:
            return ()
        start = self._reads.facts_of([sequence])[sequence].captured_at
        spans = [(value, _holding_period(str(span))) for value, span in rows]
        return tuple(
            BehaviourSpanView(
                behaviour=str(value), start=span.start - start, end=(span.end or span.start) - start
            )
            for value, span in spans
        )

    def _named_by(self, annotator: PersonId, track: TrackId) -> str | None:
        """Give the code of the individual that her current answer names on the track (A87).

        A coordinator may restrict the individual's field, and a person whom the restriction
        leaves out reads no individual, although her saved answer names one (UC-02 E15.1, D-955).
        """
        row = self._own.connection.execute(
            "SELECT i.code, d.readers FROM answer a JOIN observation o ON o.id = a.id"
            " JOIN field_of_a_sequence s ON s.id = o.field_of_a_sequence"
            " JOIN observation_field d ON d.id = s.field"
            " JOIN individual i ON i.id = o.named_individual"
            " WHERE a.classified_by = ? AND s.track = ? AND a.state = ?"
            " ORDER BY o.classification_timestamp DESC, a.id DESC LIMIT 1",
            (str(annotator), str(track), AnswerState.CURRENT.value),
        ).fetchone()
        if row is None or row[0] is None:
            return None
        admitted = may_answer(FieldReaders(str(row[1])), self._roles_of(annotator))
        return str(row[0]) if admitted else None

    def _blind_for(self, annotator: PersonId, sequence: SequenceId) -> bool:
        """Tell whether the batch that gives her the sequence hides the models' proposals.

        A person with no assignment on it reads no proposal that a blind batch would hide, so the
        sequence is not blind for her (UC-02 V17.1).
        """
        assignment = self._assignment_of_hers_on(annotator, sequence)
        if assignment is None:
            return False
        row = self._own.connection.execute(
            "SELECT ab.blind FROM annotation_batch ab JOIN batch_assignment b ON b.batch = ab.id"
            " WHERE b.id = ?",
            (str(assignment),),
        ).fetchone()
        return row is not None and bool(row[0])

    def _proposals_of(
        self, sequence: SequenceId, viewer: PersonId
    ) -> tuple[TrackProposalView, ...]:
        """Give the models' proposals of the sequence by track and field, the surest first (A80).

        Another person's recompute stays out (UC-02 V16.2, D-835).
        """
        rows = self._own.connection.execute(
            "SELECT s.track, s.field, v.field_value, p.classification_probability, p.proposed_by,"
            " p.inference_run FROM proposal p JOIN observation o ON o.id = p.id"
            " JOIN field_of_a_sequence s ON s.id = o.field_of_a_sequence"
            " JOIN observation_values v ON v.observation = o.id"
            " WHERE s.sequence = ? AND s.track IS NOT NULL"
            " ORDER BY p.classification_probability DESC, v.field_value",
            (str(sequence),),
        ).fetchall()
        withheld = self._runs_withheld_from(
            viewer, {InferenceRunId(UUID(str(row[5]))) for row in rows}
        )
        return tuple(
            TrackProposalView(
                track=TrackId(UUID(str(row[0]))),
                field=ObservationFieldId(UUID(str(row[1]))),
                value=str(row[2]),
                probability=float(row[3]),
                models=frozenset({ModelId(UUID(str(row[4])))}),
            )
            for row in rows
            if InferenceRunId(UUID(str(row[5]))) not in withheld
        )

    def _answerable_fields(
        self, asked: Mapping[ObservationFieldId, FieldReaders], roles: frozenset[Role]
    ) -> list[ObservationFieldId]:
        """Pick the fields that a batch asks of her roles, in the order of their identifiers.

        A field that a coordinator restricted from her roles stays out (UC-02 E15, D-955).
        get_next_sequence, list_fields_to_answer and list_offered_batches all pick through this
        method, so the three queries never disagree on which fields she answers (A92).
        """
        return [field for field in sorted(asked, key=str) if may_answer(asked[field], roles)]

    def _fields_in_screen_order(
        self, asked: Mapping[ObservationFieldId, FieldReaders], roles: frozenset[Role]
    ) -> list[_ScreenField]:
        """Read the fields she is asked, in the order of the annotation screen (A66, D-805).

        list_fields_to_answer and list_offered_batches both order through this method, so the
        offer names the fields as the annotation screen will show them.

        Raises:
            UnknownIdentifierError: When the file holds no such field, though the batch asks it.
        """
        named = {
            field: self._screen_field(field) for field in self._answerable_fields(asked, roles)
        }
        placed = fields_in_order(
            FieldToPlace(each.field, each.wording.original, frozenset(each.depends_on))
            for each in named.values()
        )
        return [named[field] for field in placed]

    def _screen_field(self, field: ObservationFieldId) -> _ScreenField:
        connection = self._own.connection
        row = connection.execute(
            "SELECT name FROM observation_field WHERE id = ?", (str(field),)
        ).fetchone()
        if row is None:
            message = f"no observation field {field} exists, though its batch asks it"
            raise UnknownIdentifierError(message)
        depends_on = tuple(
            ObservationFieldId(UUID(str(found[0])))
            for found in connection.execute(
                "SELECT depends_on FROM observation_field_dependents WHERE dependents = ?"
                " ORDER BY depends_on",
                (str(field),),
            )
        )
        return _ScreenField(field, _wording_of(row[0]), depends_on)

    def _offered_values(
        self, annotator: PersonId, field: ObservationFieldId
    ) -> tuple[_OfferedValue, ...]:
        """Give the current values of a field in the order the screen offers them (A65).

        A retired value stays out. The values that a coordinator shows first come first, then the
        others in the order of their list, and the values that she chose lately move ahead of
        them, the latest first. get_next_sequence and list_fields_to_answer both read the values
        through this method, so the two queries never order a field's choices differently.
        """
        connection = self._own.connection
        rows = {
            str(row[0]): row
            for row in connection.execute(
                "SELECT v.id, v.name, v.definition, v.shown_first, s.scientific_name, s.rank"
                " FROM field_value v LEFT JOIN species s ON s.id = v.id"
                " WHERE v.field = ? AND v.retired = 0"
                " ORDER BY v.shown_first DESC, v.position, v.id",
                (str(field),),
            )
        }
        recent = {
            str(row[0]): dt.datetime.fromisoformat(str(row[1]))
            for row in connection.execute(
                "SELECT v.field_value, MAX(o.classification_timestamp) FROM answer a"
                " JOIN observation o ON o.id = a.id"
                " JOIN observation_values v ON v.observation = o.id"
                " JOIN field_of_a_sequence s ON s.id = o.field_of_a_sequence"
                " WHERE a.classified_by = ? AND s.field = ? GROUP BY v.field_value",
                (str(annotator), str(field)),
            )
        }
        offered: list[_OfferedValue] = []
        for value in recent_first(rows, recent):
            _, name, definition, shown_first, scientific_name, rank = rows[value]
            offered.append(
                _OfferedValue(
                    value=value,
                    name=str(name),
                    definition=None if definition is None else str(definition),
                    shown_first=bool(shown_first),
                    scientific_name=None if scientific_name is None else str(scientific_name),
                    rank=None if rank is None else TaxonRank(str(rank)),
                    last_answered_at=recent.get(value),
                )
            )
        return tuple(offered)

    def _field_statuses(  # pylint: disable=too-many-arguments  # The screen's parts.
        self,
        a_assignment: BatchAssignment,
        annotator: PersonId,
        sequence: SequenceId,
        roles: frozenset[Role],
        given: Mapping[TrackId, TrackAnswer],
    ) -> tuple[FieldStatus, ...]:
        """Give each field the batch asks of her roles, with its progress and choices (A92, A65)."""
        connection = self._own.connection
        answered = {g.field for t in given.values() for g in t.field_answers}
        statuses: list[FieldStatus] = []
        for field in self._answerable_fields(a_assignment.asked_fields, roles):
            # The rows of an ended track wait for no answer, so they leave the field's progress
            # as they leave her standings (UC-02 V7.4).
            states = [
                FieldState(str(row[0]))
                for row in connection.execute(
                    "SELECT state FROM field_of_a_sequence WHERE sequence = ? AND field = ?"
                    " AND NOT EXISTS (SELECT 1 FROM removal_record r"
                    "  WHERE r.removed = field_of_a_sequence.track)",
                    (str(sequence), str(field)),
                )
            ]
            if field_state(states) is FieldState.FINAL:
                progress = FieldProgress.DONE
            else:
                progress = FieldProgress.ANSWERED if field in answered else FieldProgress.MISSING
            choices = tuple(
                FieldChoice(value=offered.value, definition=offered.definition)
                for offered in self._offered_values(annotator, field)
            )
            statuses.append(FieldStatus(field=field, progress=progress, choices=choices))
        return tuple(statuses)

    def _field_to_answer(self, annotator: PersonId, placed: _ScreenField) -> FieldToAnswer:
        """Build what the annotation screen names of one field she answers (UC-02 main.1, V10.1)."""
        field, name = placed.field, placed.wording
        row = self._own.connection.execute(
            "SELECT f.kind, f.several_values, f.answer_granularity, n.unit"
            " FROM observation_field f LEFT JOIN number_field n ON n.id = f.id WHERE f.id = ?",
            (str(field),),
        ).fetchone()
        kind = FieldKind(str(row[0]))
        is_number = kind is FieldKind.NUMBER
        return FieldToAnswer(
            field=field,
            name=name.original,
            name_translations=translations_of(name),
            kind=kind,
            several_values=bool(row[1]),
            answer_granularity=AnswerGranularity(str(row[2])),
            unit=str(row[3]) if is_number and row[3] is not None else None,
            range=self._range_in_force(field) if is_number else None,
            depends_on=placed.depends_on,
            choices=tuple(
                _choice_view(offered) for offered in self._offered_values(annotator, field)
            ),
        )

    def _range_in_force(self, field: ObservationFieldId) -> NumberRange | None:
        """Give the range that the rule in force sets a number field, or None when it sets none.

        The organisation's rule in force is the version that names it as ruled (A204, A238). The
        first version of a new organisation sets no range for its count, so None is a real case.

        Raises:
            ValueError: When the stored range has no upper limit, which the screen cannot show.
        """
        row = self._own.connection.execute(
            "SELECT s.range FROM number_field_setting s JOIN consensus_rule r"
            " ON r.id = s.consensus_rule"
            " WHERE s.number_field = ? AND r.organisation_ruled IS NOT NULL",
            (str(field),),
        ).fetchone()
        if row is None:
            return None
        span = cast("Interval[float]", from_column(Interval[float], row[0]))
        if span.end is None:
            message = f"the range of the number field {field} has no upper limit"
            raise ValueError(message)
        return NumberRange(lowest=span.start, highest=span.end)

    def _field_answers_of(self, row: tuple[object, ...]) -> list[FieldAnswer]:
        """Give one saved answer as the screen's field answers: one per value it names (C112).

        The row holds the answer, its track, field, kind, comment, time, accepted mark and number.
        """
        connection = self._own.connection
        answer_id, _, field, kind, _, _, accepted, number = row
        kind_of = AnswerKind(str(kind))
        # The screen shows one model, the first by identifier, although her record may name several
        # (UC-02 V5.4).
        (named,) = connection.execute(
            "SELECT accepted_from FROM answer WHERE id = ?", (str(answer_id),)
        ).fetchone()
        model = min(_models_of(named), key=str, default=None)
        origin = AnswerOrigin.ACCEPTED_PROPOSAL if accepted else AnswerOrigin.CHOSEN_BY_ANNOTATOR
        doubt = connection.execute(
            "SELECT text FROM message WHERE flagged_answer = ?", (str(answer_id),)
        ).fetchone()
        if number is not None:
            texts: list[str | None] = [f"{float(str(number)):g}"]
        elif kind_of is AnswerKind.VALUE:
            texts = [
                str(value[0])
                for value in connection.execute(
                    "SELECT field_value FROM observation_values WHERE observation = ?"
                    " ORDER BY field_value",
                    (str(answer_id),),
                )
            ]
        else:
            texts = [None]
        return [
            FieldAnswer(
                field=ObservationFieldId(UUID(str(field))),
                kind=kind_of,
                value=text,
                doubt=None if doubt is None or doubt[0] is None else str(doubt[0]),
                origin=origin,
                model=model,
            )
            for text in texts
        ]

    def _closing_reason(self, a_assignment: BatchAssignment) -> str | None:
        """Give the reason of the cancellation or of the closing of the assignment (A201)."""
        connection = self._own.connection
        if a_assignment.batch_cancelled:
            row = connection.execute(
                "SELECT cancel_reason FROM batch WHERE id = ?", (str(a_assignment.batch),)
            ).fetchone()
        else:
            row = connection.execute(
                "SELECT COALESCE(r.reason, c.reason, h.reason) FROM assignment_closing x"
                " LEFT JOIN reassignment r ON r.id = x.id LEFT JOIN cancellation c ON c.id = x.id"
                " LEFT JOIN hand_back h ON h.id = x.id WHERE x.assignment = ?"
                " ORDER BY x.closed_at DESC",
                (str(a_assignment.id),),
            ).fetchone()
        return None if row is None or row[0] is None else str(row[0])

    def _answers_on(
        self, a_assignment: BatchAssignment, discarded_fields: set[ObservationFieldId]
    ) -> list[ObservationId]:
        """Read the answers of the assignment on the fields that a coordinator discards.

        The helper serves the discard of one assignment's answers wherever a command makes one,
        so the cancellation, the reassignment and the discard of a Complete assignment name the
        same answers (D-967).

        Steps that call it: reassign_assignment 8.4, cancel_assignment 3.3 and
        discard_assignment_answers 3.2.

        Args:
            a_assignment: The assignment, of an annotation batch or a review batch.
            discarded_fields: The fields whose answers she discards.

        Returns:
            The identifiers of the answers that count on those fields.

        Raises:
            InvalidInputError: When a field is not one that the batch asks (P3).
        """
        reads = BatchActReads(self._own.connection)
        asked = reads.asked_fields(a_assignment.batch)
        _refuse_unasked_fields(a_assignment, asked, discarded_fields)
        return reads.answers_on_fields(a_assignment.id, discarded_fields)

    def _find_assignment(self, assignment: AssignmentId) -> BatchAssignment:
        """Read a batch assignment with what its holder's acts read of its batch.

        The assignment comes back with its state, the moments it was opened and completed, the
        sequences that its batch still holds, the fields the batch asks with their readers, and
        whether a coordinator cancelled the batch.

        Steps that call it: record_sequence_answers 2, set_aside_sequence 2, end_batch 2,
        hand_back_assignment 2, reassign_assignment 2 and cancel_assignment 2 through
        ``_find_assignment_to_close``, discard_assignment_answers 2, get_assignment 2 and 12 more.

        Args:
            assignment: The assignment's identifier.

        Returns:
            The assignment.

        Raises:
            UnknownIdentifierError: When the file holds no batch assignment of that identifier,
                because the caller broke P2.
        """
        connection = self._own.connection
        row = connection.execute(
            "SELECT a.holder, a.assigned_by, a.issued_at, a.kind, a.time_limit, a.opened_at,"
            " a.completed_at, a.state, b.batch, b.covered_sequences FROM assignment a"
            " JOIN batch_assignment b ON b.id = a.id WHERE a.id = ?",
            (str(assignment),),
        ).fetchone()
        if row is None:
            message = f"no batch assignment {assignment} exists"
            raise UnknownIdentifierError(message)
        batch = BatchId(UUID(str(row[8])))
        covered, arrival = BatchAssignment.read_column(str(row[9]))
        found = BatchAssignment(
            assignment,
            PersonId(UUID(str(row[0]))),
            PersonId(UUID(str(row[1]))),
            dt.datetime.fromisoformat(str(row[2])),
            kind=AssignmentKind(str(row[3])),
            batch=batch,
            covered_sequences=covered,
            time_limit=None if row[4] is None else dt.timedelta(microseconds=int(row[4])),
            arrival=arrival,
        )
        found.opened_at = None if row[5] is None else dt.datetime.fromisoformat(str(row[5]))
        found.completed_at = None if row[6] is None else dt.datetime.fromisoformat(str(row[6]))
        found.state = AssignmentState(str(row[7]))
        found.still_held = BatchActReads(connection).held_sequences(batch)
        found.asked_fields = self._asked_readers(batch)
        state = connection.execute("SELECT state FROM batch WHERE id = ?", (str(batch),)).fetchone()
        found.batch_cancelled = state is not None and state[0] == BatchState.CANCELLED.value
        return found

    def _asked_readers(self, batch: BatchId) -> Mapping[ObservationFieldId, FieldReaders]:
        """Read the fields that a batch asks, each with who may read and answer it (A92, D-955).

        Steps that call it: _find_assignment and list_offered_batches 3.
        """
        return MappingProxyType(
            {
                ObservationFieldId(UUID(str(asked))): FieldReaders(str(readers))
                for asked, readers in self._own.connection.execute(
                    "SELECT f.observation_field, COALESCE(o.readers, ?)"
                    " FROM annotation_batch_asked_fields f"
                    " LEFT JOIN observation_field o ON o.id = f.observation_field"
                    " WHERE f.annotation_batch = ?",
                    (FieldReaders.EVERY_MEMBER.value, str(batch)),
                )
            }
        )

    def _find_field_of(
        self, sequence: SequenceId, field: ObservationFieldId, track: TrackId | None = None
    ) -> FieldOfASequence:
        """Read one field of a sequence, for one track, with the rules of its observation field.

        The method takes the track as well, since a field answered per animal has one row for each
        track, and the contract picks the row of the answer's track (definition a_field).

        Steps that call it: record_sequence_answers 7, write_message 2, open_field_messages 2,
        get_reading_barrier 2 and get_addressee_notice 2.

        Args:
            sequence: The sequence.
            field: The observation field.
            track: The track, or None for a field of the whole sequence.

        Returns:
            The field of the sequence.

        Raises:
            UnknownIdentifierError: When the file holds no such field of the sequence, because the
                caller broke P4.
        """
        connection = self._own.connection
        row = connection.execute(
            "SELECT s.id, s.state, s.final_kind, s.final_number, s.lead, s.answers_still_needed,"
            " s.needs_another_expert, s.final_under_waiver, s.names_sensitive_species,"
            " s.disputed_blank, s.shown_by FROM field_of_a_sequence s"
            " WHERE s.sequence = ? AND s.field = ? AND s.track IS ?",
            (str(sequence), str(field), None if track is None else str(track)),
        ).fetchone()
        if row is None:
            message = f"sequence {sequence} has no field {field} for track {track}"
            raise UnknownIdentifierError(message)
        rules = self._answer_rules(field)
        return FieldOfASequence(
            id=FieldOfASequenceId(UUID(str(row[0]))),
            state=FieldState(str(row[1])),
            final_kind=None if row[2] is None else FinalKind(str(row[2])),
            final_number=None if row[3] is None else float(row[3]),
            lead=float(row[4]),
            answers_still_needed=int(row[5]),
            needs_another_expert=bool(row[6]),
            final_under_waiver=bool(row[7]),
            names_sensitive_species=bool(row[8]),
            disputed_blank=bool(row[9]),
            sequence=sequence,
            shown_by=frozenset(PersonId(UUID(str(text))) for text in json.loads(str(row[10]))),
            field=field,
            track=track,
            kind=rules.kind,
            several_values=rules.several_values,
            values=rules.values,
            people_values=rules.people_values,
        )

    def _track_records(  # pylint: disable=too-many-arguments  # One track's act needs each part.
        self,
        annotator: PersonId,
        a_assignment: BatchAssignment,
        answer: SequenceAnswer,
        track_answer: TrackAnswer,
        made_at: dt.datetime,
    ) -> list[Record]:
        """Make the records of her answers on one track: answers, spans, marks and doubts.

        The loop follows fragments F2 to F5 of the sequence diagram. Each field takes one answer,
        which names every value she chose for it (UC-02 main.3). The first answer to a field of
        the track creates that field, so the records of new fields come before her answers
        (D-1114).
        """
        track_answer = track_answer.model_copy(
            update={"track": track_counted_on(self._own.connection, track_answer.track)}
        )
        given_by_field: dict[ObservationFieldId, list[FieldAnswer]] = {}
        for given in track_answer.field_answers:
            given_by_field.setdefault(given.field, []).append(given)
        created: list[Record] = []
        records: list[Record] = []
        answers: list[domain.Answer] = []
        for field, field_answers in given_by_field.items():
            a_field = self._find_created_field(answer.sequence, field, track_answer.track)
            if a_field is None:
                a_field = self._need_track(answer.sequence, track_answer.track).add_field(
                    answer.sequence, self._answer_rules(field)
                )
                created.append(self._field_record(a_field, annotator, made_at))
            new_answer = a_assignment.answer_field(
                annotator,
                a_field,
                tuple(field_answers),
                classification_timestamp=made_at,
                comment=answer.comment,
                time_taken=answer.time_on_screen,
            ).of_camera_setup(marked=answer.marked_camera_setup)
            answers.append(new_answer)
            records.extend(
                self._answer_records(
                    new_answer,
                    a_field,
                    next((g.doubt for g in field_answers if g.doubt is not None), None),
                    track_answer.track,
                )
            )
        records.extend(
            self._own_record(span, annotator, made_at)
            for span in self._spans_of(answer.sequence, track_answer, answers)
        )
        return [*created, *records]

    def _blank_records(
        self,
        annotator: PersonId,
        a_assignment: BatchAssignment,
        answer: SequenceAnswer,
        made_at: dt.datetime,
    ) -> list[Record]:
        """Make the record of a blank, which is one answer on the whole sequence.

        A blank is the value of the fixed field «Tipo de observación» whose Camtrap DP term is
        «blank», and it names no track. The field is PACHA's own, so the batch need not ask it
        (UC-02 main.3, D-1114).
        """
        field = self._find_type_field()
        (value,) = self._own.connection.execute(
            "SELECT id FROM field_value WHERE field = ? AND camtrap_term = ?",
            (str(field), BLANK_TERM),
        ).fetchone()
        created: list[Record] = []
        a_field = self._find_created_field(answer.sequence, field, None)
        if a_field is None:
            a_field = FieldOfASequence.create(None, answer.sequence, self._answer_rules(field))
            created.append(self._field_record(a_field, annotator, made_at))
        blank = a_assignment.answer_field(
            annotator,
            a_field,
            (
                FieldAnswer(
                    field=field,
                    kind=AnswerKind.VALUE,
                    value=str(value),
                    doubt=None,
                    origin=AnswerOrigin.CHOSEN_BY_ANNOTATOR,
                    model=None,
                ),
            ),
            classification_timestamp=made_at,
            comment=answer.comment,
            time_taken=answer.time_on_screen,
        ).of_camera_setup(marked=answer.marked_camera_setup)
        return [*created, self._own_record(blank, annotator, made_at)]

    def _find_created_field(
        self, sequence: SequenceId, field: ObservationFieldId, track: TrackId | None
    ) -> FieldOfASequence | None:
        """Read the field that an earlier act created for a track or for the whole sequence.

        A refused record creates no field, because it stays in the history without effect
        (D-370). From a refusal until another record of the field or an answer to it counts, each
        answer therefore creates the field again, even while such a record waits. All these
        records name one identifier, so the file keeps one row.

        Args:
            sequence: The sequence.
            field: The observation field.
            track: The track, or None for the whole sequence.

        Returns:
            The field, or None while it has no row, or while one of its records was refused and
            neither another record of it nor an answer to it counts yet.
        """
        created = self._own.connection.execute(
            "SELECT 1 FROM field_of_a_sequence WHERE sequence = ? AND field = ? AND track IS ?"
            " AND (refused = 0 OR arrived_at IS NOT NULL)",
            (str(sequence), str(field), None if track is None else str(track)),
        ).fetchone()
        return None if created is None else self._find_field_of(sequence, field, track)

    def _answer_rules(self, field: ObservationFieldId) -> AnswerRules:
        """Read what an observation field lets an answer hold.

        Args:
            field: The observation field.

        Returns:
            Its kind, whether it takes several values, and the values of its list.

        Raises:
            UnknownIdentifierError: When the file holds no such observation field.
        """
        connection = self._own.connection
        row = connection.execute(
            "SELECT kind, several_values FROM observation_field WHERE id = ?", (str(field),)
        ).fetchone()
        if row is None:
            message = f"no observation field {field} exists"
            raise UnknownIdentifierError(message)
        terms = {
            FieldValueId(UUID(str(value))): term
            for value, term in connection.execute(
                "SELECT id, camtrap_term FROM field_value WHERE field = ?", (str(field),)
            )
        }
        return AnswerRules(
            field=field,
            kind=FieldKind(str(row[0])),
            several_values=bool(row[1]),
            values=frozenset(terms),
            # An answer that names a person or a vehicle keeps its media out of the published
            # packages (D-966).
            people_values=frozenset(value for value, term in terms.items() if term in PEOPLE_TERMS),
        )

    def _answer_records(
        self,
        new_answer: domain.Answer,
        a_field: FieldOfASequence,
        doubt: str | None,
        track: TrackId,
    ) -> list[Record]:
        """Make the records of one answer: the answer, its not-public marks and its doubt.

        The two optional parts follow fragments F4 and F5 of the sequence diagram. The doubt is
        her words for a flag, or None for the ready text.
        """
        annotator, made_at = new_answer.classified_by, new_answer.classification_timestamp
        records = [self._own_record(new_answer, annotator, made_at)]
        if new_answer.holds_people:
            # Every medium that shows the track's person or vehicle leaves the published
            # packages, so each one gets its mark (D-966, UC-02 V8.3).
            records.extend(
                self._own_record(new_answer.mark_not_public(medium), annotator, made_at)
                for medium in self._media_of_track(track)
            )
        if new_answer.answer_kind is AnswerKind.UNKNOWN:
            new_doubt = a_field.write_doubt(annotator, doubt, new_answer)
            records.append(self._own_record(new_doubt, annotator, made_at))
        return records

    def _spans_of(
        self, sequence: SequenceId, track_answer: TrackAnswer, answers: list[domain.Answer]
    ) -> list[BehaviourSpan]:
        """Make the behaviour spans of one track, each on the answer that names its behaviour.

        A span travels as offsets from the sequence's start, and its record keeps the instants,
        so the sequence's first moment comes from the facts of the sequence (UC-02 V13.1).
        """
        if not track_answer.behaviour_spans:
            return []
        start = self._reads.facts_of([sequence])[sequence].captured_at
        spans: list[BehaviourSpan] = []
        for view in track_answer.behaviour_spans:
            try:
                behaviour = FieldValueId(UUID(view.behaviour))
            except ValueError as broken:
                message = "a span names a behaviour that is no value identifier"
                raise InvalidInputError(_ANSWER_INPUT, message) from broken
            naming = [a for a in answers if behaviour in a.values]
            if not naming or view.end < view.start:
                message = (
                    f"no answer of the track names behaviour {behaviour}, or its span ends early"
                )
                raise InvalidInputError(_ANSWER_INPUT, message)
            stretch = Interval(start + view.start, start + view.end)
            spans.append(naming[0].mark_behaviour(behaviour, stretch))
        return spans

    def _media_of_track(self, track: TrackId) -> list[MediaId]:
        # A track shows its animal, person or vehicle on the media of its boxes (A59). A box
        # that a waiting move or removal hides no longer shows it, so its medium stays public
        # (UC-02 V8.3; D-966).
        rows = self._own.connection.execute(
            "SELECT DISTINCT medium FROM bounding_box WHERE track = ?"
            " AND id NOT IN (SELECT removed FROM removal_record) ORDER BY medium",
            (str(track),),
        ).fetchall()
        return [MediaId(UUID(str(row[0]))) for row in rows]

    def _refuse_parts_that_name_nothing(
        self, a_field: FieldOfASequence, answer: dtos.Answer
    ) -> None:
        # P3 of record_answer: every track, box and rank that the answer names exists. The value
        # is read when the answer is made, which refuses a value that the field does not list.
        self._refuse_unknown_parts(a_field.sequence, answer.tracks)
        for edit in answer.tracks:
            if edit.track is not None and (
                track_counted_on(self._own.connection, edit.track) != a_field.track
            ):
                # A box of her answer lies on her answer's track, so another animal's box belongs
                # to her answer on that animal (UC-16 V1.1). A screen that opened before a match
                # names the joined track, which shows the same animal (UC-37 main.1).
                message = f"a box of track {edit.track} cannot belong to an answer on another track"
                raise InvalidInputError(_ANSWER_INPUT, message)
            for placed in edit.boxes:
                if placed.origin not in _KIND_OF_ORIGIN:
                    message = "a detector's box is no box that she fixed or drew"
                    raise InvalidInputError(_ANSWER_INPUT, message)
        if answer.rank is None or answer.kind is not AnswerKind.VALUE:
            return
        named = self._own.connection.execute(
            "SELECT rank FROM species WHERE id = ?", (answer.value,)
        ).fetchone()
        if named is None or str(named[0]) != answer.rank.value:
            message = f"the value {answer.value} is not a value of the rank {answer.rank.value}"
            raise InvalidInputError(_ANSWER_INPUT, message)

    def _refuse_unknown_parts(self, sequence: SequenceId, edits: tuple[TrackEdit, ...]) -> None:
        # The tracks and the boxes that unsaved work or an answer names belong to the sequence of
        # the field (P3 of record_answer, set_aside_field and keep_partial_work).
        known = {
            str(row[0])
            for row in self._own.connection.execute(
                "SELECT id FROM track WHERE sequence = ?", (str(sequence),)
            )
        }
        order = self._frame_order(sequence)
        for edit in edits:
            if edit.track is not None and str(edit.track) not in known:
                message = f"track {edit.track} is no track of sequence {sequence}"
                raise UnknownIdentifierError(message)
            for placed in edit.boxes:
                order.key(FrameRef(medium=placed.media, instant=None))

    def _media_of_people(
        self, a_field: FieldOfASequence, new_answer: domain.Answer, answer: dtos.Answer
    ) -> list[MediaId]:
        # Every medium that shows a person or a vehicle leaves the published packages. Her answer
        # shows one when she names a value of a person on the field's track, or when she draws a
        # box of a person or a vehicle (UC-16 V8.2, D-966).
        shown = {
            placed.media
            for edit in answer.tracks
            if edit.kind in (TrackKind.PERSON, TrackKind.VEHICLE)
            for placed in edit.boxes
        }
        if new_answer.holds_people and a_field.track is not None:
            shown.update(self._media_of_track(a_field.track))
        return sorted(shown, key=str)

    def _ended_holding_record(
        self, ended: HeldField, author: PersonId, made_at: dt.datetime
    ) -> Record:
        # The end of a holding is a new version that supersedes the holding's record, so the
        # history keeps the whole holding and its end (D-265, D-580).
        return Record(
            identifier=ended.id,
            type=HeldField.record_type,
            version=1,
            author=author,
            key=self._key,
            time=made_at,
            superseded_record=ended.supersedes,
            body=ended.body(),
        )

    def _not_yet_shown(
        self, coordinator: PersonId, fields: Collection[FieldOfASequence]
    ) -> list[FieldOfASequence]:
        # The contracts define todo as the fields whose shownBy (A91) leaves the coordinator out,
        # so a field that she opened before gets no second shown field: it would add no fact.
        return [each for each in fields if not each.was_shown_by(coordinator)]

    def _show(
        self, coordinator: PersonId, todo: Collection[FieldOfASequence], *, closes_answers: bool
    ) -> None:
        # Each field of todo gets one shown field, and the act writes them in one call, so a
        # computer never holds half of it. One time, read once, dates all of them (D-371). The
        # order of the records follows the fields' identifiers, so one act gives one file.
        if not todo:
            return
        shown_at = self._clock.now()
        shown = [
            each.open_for(coordinator, shown_at, closes_answers=closes_answers)
            for each in sorted(todo, key=lambda each: str(each.id))
        ]
        self._outbox.append(*(self._own_record(each, coordinator, shown_at) for each in shown))

    def _change_record(
        self, a_assignment: BatchAssignment | Escalation, author: PersonId, made_at: dt.datetime
    ) -> Record:
        # A change of an assignment is a new record that supersedes the take or the escalation, so
        # that record stays as it was, and the history keeps both (D-265, D-580).
        return Record(
            identifier=RecordId(new_record_id(made_at)),
            type=a_assignment.change_record_type,
            version=1,
            author=author,
            key=self._key,
            time=made_at,
            superseded_record=RecordId(a_assignment.id),
            body=a_assignment.change_body(),
        )

    def _refuse_individuals_not_built(self, answer: SequenceAnswer) -> None:
        # No code writes an answer on an individual from her batch yet (UC-02 V15.2, D-1114), and
        # a save without it would lose her answer silently. The refusal comes before the check of
        # the fields left blank, because that check reads her field answers alone and would tell
        # her that the individual she named is missing.
        if any(given.individual is not None for given in answer.track_answers):
            message = "an answer on an individual waits for the task that records it"
            raise NotImplementedError(message)

    def _refuse_lost_raise(self, answer: SequenceAnswer) -> None:
        # The record keeps a raised count as the count of each animal of its species, so a raise
        # that the animals do not repeat would be lost without a word (UC-02 E5, D-1114).
        if not answer.raised_counts:
            return
        columns = {
            ObservationFieldId(UUID(str(field))): str(column)
            for field, column in self._own.connection.execute(
                "SELECT id, camtrap_column FROM observation_field WHERE camtrap_column IN (?, ?)",
                (SPECIES_COLUMN, COUNT_COLUMN),
            )
        }
        if not keeps_raised_counts(answer, columns):
            message = "a raised count must stand as the count of every animal of its species"
            raise InvalidInputError(_ANSWER_INPUT, message)

    def _refuse_answers_without_room(self) -> None:
        # Below 500 MB free, PACHA refuses new answers, labels and comments until room is freed,
        # so the store never fills while she works (UC-10 E7, D-593).
        free = self._need(self._store, "the local store").free_bytes()
        if free < ANSWER_FLOOR_BYTES:
            message = f"{free} bytes are free, under the {ANSWER_FLOOR_BYTES} that answers need"
            raise NoRoomForAnswers(message)

    def _find_open_assignment_holding(
        self, annotator: PersonId, sequence: SequenceId
    ) -> BatchAssignment | None:
        """Read her assignment on a batch that holds the sequence, if it is still open.

        Steps that call it: accept_proposals 2 and clear_proposals 2.

        Args:
            annotator: The annotator.
            sequence: The sequence.

        Returns:
            Her assignment while it is Issued or Being worked and its batch is not cancelled, or
            None where it was replaced, cancelled or handed back (UC-02 E4, E9, E13).

        Raises:
            UnknownIdentifierError: When she holds no assignment on a batch that holds the
                sequence, because the caller broke P4 of accept_proposals or P3 of clear_proposals.
        """
        found = self._find_assignment_in(annotator, sequence)
        return found if found.is_open() else None

    def _on_her_screen(
        self,
        a_assignment: BatchAssignment,
        annotator: PersonId,
        sequence: SequenceId,
        fields: set[FieldOfASequence],
    ) -> set[FieldOfASequence]:
        """Give the fields with the proposals that her screen shows (UC-02 V5.3).

        She accepts only what she sees. An animal that the detector's threshold takes off her
        screen and another person's recompute stay without her answer (UC-26 V3, D-835).
        """
        emptied = self._hidden_boxes(sequence, annotator).emptied
        work = self._need(self._work, "the unsaved work").open_work(a_assignment.id)
        left_out = emptied - self._her_track_answers(work, annotator, sequence).keys()
        withheld = self._runs_withheld_from(
            annotator, (p.inference_run for each in fields for p in each.proposals)
        )
        return {
            replace(
                each,
                proposals=tuple(p for p in each.proposals if p.inference_run not in withheld),
            )
            for each in fields
            if each.track not in left_out
        }

    def _find_fields(self, sequence: SequenceId) -> set[FieldOfASequence]:
        """Read every field of the sequence, each with the proposals that models made on it.

        A field of a track that a removal ended stays out, as every read of a track leaves it out.

        Steps that call it: accept_proposals 3, open_sequence_answers 2, list_field_needs 2,
        list_refused_fields 2, get_sequence_listing 5 and get_sequence_view 4.

        Args:
            sequence: The sequence.

        Returns:
            Its fields of a sequence, one for each track and observation field.
        """
        rows = self._own.connection.execute(
            "SELECT field, track FROM field_of_a_sequence WHERE sequence = ?"
            " AND (track IS NULL OR track NOT IN (SELECT removed FROM removal_record))",
            (str(sequence),),
        ).fetchall()
        found: set[FieldOfASequence] = set()
        for field, track in rows:
            a_field = self._find_field_of(
                sequence,
                ObservationFieldId(UUID(str(field))),
                None if track is None else TrackId(UUID(str(track))),
            )
            found.add(replace(a_field, proposals=self._find_proposals_on(a_field.id)))
        return found

    def _find_proposals_on(self, field_of_a_sequence: FieldOfASequenceId) -> tuple[Proposal, ...]:
        """Read the proposals that models made on one field of a sequence, the surest first.

        Args:
            field_of_a_sequence: The field of the sequence, for its track.

        Returns:
            The proposals, in the order of their probability and then of their identifiers.
        """
        connection = self._own.connection
        rows = connection.execute(
            "SELECT p.id, o.sequence, f.field, f.track, o.number_value,"
            " p.classification_probability, p.model_category, p.proposed_by, p.inference_run"
            " FROM proposal p JOIN observation o ON o.id = p.id"
            " JOIN field_of_a_sequence f ON f.id = o.field_of_a_sequence"
            " WHERE o.field_of_a_sequence = ?"
            " ORDER BY p.classification_probability DESC, p.id",
            (str(field_of_a_sequence),),
        ).fetchall()
        return tuple(
            Proposal(
                id=ObservationId(UUID(str(row[0]))),
                sequence=SequenceId(UUID(str(row[1]))),
                field_of_a_sequence=field_of_a_sequence,
                field=ObservationFieldId(UUID(str(row[2]))),
                track=None if row[3] is None else TrackId(UUID(str(row[3]))),
                values=frozenset(
                    FieldValueId(UUID(str(value[0])))
                    for value in connection.execute(
                        "SELECT field_value FROM observation_values WHERE observation = ?",
                        (str(row[0]),),
                    )
                ),
                number_value=None if row[4] is None else float(row[4]),
                classification_probability=None if row[5] is None else float(row[5]),
                model_category=None if row[6] is None else str(row[6]),
                proposed_by=ModelId(UUID(str(row[7]))),
                inference_run=InferenceRunId(UUID(str(row[8]))),
            )
            for row in rows
        )

    def _refuse_acceptance_naming_nothing(
        self, acceptance: ProposalAcceptance, fields: set[FieldOfASequence]
    ) -> None:
        """Refuse an acceptance that names a track, a field or a model that the sequence lacks.

        Args:
            acceptance: What she accepts.
            fields: The fields of the sequence, with their proposals.

        Raises:
            UnknownIdentifierError: When the acceptance names a track or a field that no field of
                the sequence has, or a model that made no proposal on it, because the caller broke
                P3 (UC-02 V5.3, I-64).
        """
        models = {p.proposed_by for each in fields for p in each.proposals}
        unknown = (
            (
                acceptance.track is not None
                and all(each.track != acceptance.track for each in fields)
            )
            or (
                acceptance.field is not None
                and all(each.field != acceptance.field for each in fields)
            )
            or (acceptance.model is not None and acceptance.model not in models)
        )
        if unknown:
            message = "the acceptance names a track, a field or a model that the sequence lacks"
            raise UnknownIdentifierError(message)

    def _refuse_one_value_naming_nothing(
        self, acceptance: ProposalAcceptance, *, taken: bool
    ) -> None:
        """Refuse an acceptance of one value that no proposal of the sequence names.

        Args:
            acceptance: What she accepts.
            taken: Whether any field of the sequence had a proposal that the acceptance takes.

        Raises:
            UnknownIdentifierError: When one value took nothing, because the caller broke P3: the
                screen offers only the proposals that exist (UC-02 V5.3, I-64). A wider scope that
                takes nothing writes nothing and is no refusal.
        """
        if acceptance.scope is AcceptanceScope.ONE_VALUE and not taken:
            message = "no proposal of the sequence names the value of the acceptance"
            raise UnknownIdentifierError(message)

    def _find_tracks_drawn_by(self, annotator: PersonId, sequence: SequenceId) -> list[Track]:
        """Read the tracks of the sequence that she drew and that no removal ended.

        The track's row keeps no author, so a drawn track counts as hers when she holds a box on
        it and no other person's box lies on it, as an animal that she left empty ends too (UC-02
        V7.4).

        Steps that call it: clear_proposals 3.

        Args:
            annotator: The annotator.
            sequence: The sequence.

        Returns:
            Her drawn tracks with their boxes, answers and spans, in the order of their numbers.
            A list, since a track holds mappings and no hash.
        """
        # A track of hers may count on the track of another person, and it ends all the same: the
        # boxes that lie on it by their own records decide whose it is (UC-37).
        rows = self._own.connection.execute(
            "SELECT id FROM track WHERE sequence = ? AND origin = ? AND id NOT IN"
            " (SELECT removed FROM removal_record WHERE counts_on IS NULL) ORDER BY number",
            (str(sequence), TrackOrigin.DRAWN.value),
        ).fetchall()
        found: list[Track] = []
        for (identifier,) in rows:
            drawn = TrackId(UUID(str(identifier)))
            a_track = self._find_track_of(sequence, drawn)
            on_it = {
                BoundingBoxId(UUID(str(box)))
                for (box,) in self._own.connection.execute(
                    "SELECT id FROM bounding_box WHERE COALESCE(drawn_track, track) = ?",
                    (str(drawn),),
                )
            }
            if a_track is None:
                continue
            authors = {box.author for box in a_track.boxes if box.id in on_it}
            if authors == {annotator}:
                found.append(replace(a_track, id=drawn))
        return found

    def _read_her_answers(
        self, annotator: PersonId, sequence: SequenceId, field: ObservationFieldId
    ) -> list[_HerAnswer]:
        """Read every answer of hers on one field of a sequence, whatever its state.

        Args:
            annotator: The annotator.
            sequence: The sequence.
            field: The observation field.

        Returns:
            Her answers in the order they were written, each with its state and whether its
            record has arrived. An answer that a removal ended stays out.
        """
        connection = self._own.connection
        rows = connection.execute(
            "SELECT a.id, f.id, f.track, a.assignment, o.classification_timestamp, a.answer_kind,"
            " o.number_value, a.comment, a.time_taken, a.time_estimated, a.state, o.arrived_at,"
            " a.accepted_from, a.marked_camera_setup FROM answer a"
            " JOIN observation o ON o.id = a.id"
            " JOIN field_of_a_sequence f ON f.id = o.field_of_a_sequence"
            " WHERE a.classified_by = ? AND f.sequence = ? AND f.field = ?"
            " AND a.id NOT IN (SELECT removed FROM removal_record)"
            " ORDER BY o.classification_timestamp, a.id",
            (str(annotator), str(sequence), str(field)),
        ).fetchall()
        read: list[_HerAnswer] = []
        for row in rows:
            identifier = str(row[0])
            values = connection.execute(
                "SELECT field_value FROM observation_values WHERE observation = ?", (identifier,)
            ).fetchall()
            linked = connection.execute(
                "SELECT proposal FROM answer_accepted_proposals WHERE answer = ?", (identifier,)
            ).fetchall()
            answer = domain.Answer(
                id=ObservationId(UUID(identifier)),
                sequence=sequence,
                field_of_a_sequence=FieldOfASequenceId(UUID(str(row[1]))),
                field=field,
                track=None if row[2] is None else TrackId(UUID(str(row[2]))),
                classified_by=annotator,
                assignment=_assignment_of(row[3]),
                classification_timestamp=dt.datetime.fromisoformat(str(row[4])),
                answer_kind=AnswerKind(str(row[5])),
                values=frozenset(FieldValueId(UUID(str(value[0]))) for value in values),
                number_value=None if row[6] is None else float(row[6]),
                comment=None if row[7] is None else str(row[7]),
                time_taken=None if row[8] is None else dt.timedelta(microseconds=int(row[8])),
                accepted_from=_models_of(row[12]),
                holds_people=False,
                accepted_proposals=frozenset(ObservationId(UUID(str(p[0]))) for p in linked),
                time_estimated=bool(row[9]),
                marked_camera_setup=None if row[13] is None else bool(row[13]),
            )
            read.append(_HerAnswer(answer, AnswerState(str(row[10])), row[11] is not None))
        return read

    def _find_answer_of(
        self, annotator: PersonId, sequence: SequenceId, field: ObservationFieldId
    ) -> list[domain.Answer]:
        """Read her Current answers on the field that she wrote offline and that have not arrived.

        The contract picks one such answer. A save writes one answer for each track, and the call
        names no track, so every answer of hers that waits on the field gets its mark.

        Steps that call it: mark_time_estimated 2.

        Args:
            annotator: The annotator.
            sequence: The sequence.
            field: The observation field.

        Returns:
            Her Current answers on the field whose records wait to arrive.

        Raises:
            InvalidInputError: When she has none, because the caller broke P4: an answer written
                offline waits in her outbox until its record arrives (UC-02 E12.2).
        """
        waiting = [
            each.answer
            for each in self._read_her_answers(annotator, sequence, field)
            if each.state is AnswerState.CURRENT and not each.arrived
        ]
        if not waiting:
            message = (
                f"{annotator} has no Current answer on field {field} that still waits to arrive"
            )
            raise InvalidInputError(_FIELD_INPUT, message)
        return waiting

    def _find_answers_written_twice(
        self, annotator: PersonId, sequence: SequenceId, field: ObservationFieldId
    ) -> list[tuple[domain.Answer, domain.Answer]]:
        """Read the two answers that she wrote on each row of the field that she answered twice.

        A field answered per animal has one row for each track, and a save writes one answer for
        each, so the two answers of E12 are the ones on the same row. A row with one answer has
        nothing to supersede, and answers on two rows are two animals, not one question answered
        twice.

        Steps that call it: supersede_earlier_answer 2.

        Args:
            annotator: The annotator.
            sequence: The sequence.
            field: The observation field.

        Returns:
            The earlier and the later answer of each row that holds two, in the order of the rows'
            identifiers.

        Raises:
            InvalidInputError: When no row holds two answers, or a row holds more than two, because
                the caller broke P4: E12 starts when she answered one field twice (UC-02 E12.1).
        """
        by_row: dict[FieldOfASequenceId, set[domain.Answer]] = {}
        for each in self._read_her_answers(annotator, sequence, field):
            by_row.setdefault(each.answer.field_of_a_sequence, set()).add(each.answer)
        answered_more_than_once = {
            row: answers for row, answers in by_row.items() if len(answers) > 1
        }
        if not answered_more_than_once:
            message = f"she has no row of field {field} with the two answers of E12"
            raise InvalidInputError(_FIELD_INPUT, message)
        return [
            self._earlier_and_later(answers)
            for _, answers in sorted(answered_more_than_once.items(), key=lambda row: str(row[0]))
        ]

    def _earlier_and_later(
        self, answers: set[domain.Answer]
    ) -> tuple[domain.Answer, domain.Answer]:
        """Order the two answers of one row by the time each was written (definition earlier).

        Two answers with one time order by their identifiers, which start with the trusted time
        of their record (D-580).

        Steps that call it: supersede_earlier_answer 3.

        Args:
            answers: Her answers on one row of the field.

        Returns:
            The answer written first and the answer written second.

        Raises:
            InvalidInputError: When they are not two, because the caller broke P4: E12 starts
                when she answered one field twice (UC-02 E12.1).
        """
        if len(answers) != _ANSWERS_OF_E12:
            message = (
                f"she has {len(answers)} answers on one animal of the field, not the two of E12"
            )
            raise InvalidInputError(_FIELD_INPUT, message)
        earlier, later = sorted(
            answers, key=lambda each: (each.classification_timestamp, str(each.id))
        )
        return earlier, later

    def _answer_version(
        self, answer: domain.Answer, author: PersonId, made_at: dt.datetime
    ) -> Record:
        # A later version of an answer is a record of type Answer that supersedes the answer's
        # first record, whose identifier is the answer's, and holds the whole answer, so the
        # history keeps both (D-265, D-580). Each version supersedes the first record, since no
        # attribute that a version changes depends on an earlier version.
        return Record(
            identifier=RecordId(new_record_id(made_at)),
            type=answer.record_type,
            version=1,
            author=author,
            key=self._key,
            time=made_at,
            superseded_record=RecordId(answer.id),
            body=answer.version_body(),
        )

    def _find_overdue_assignments(self, now: dt.datetime) -> set[BatchAssignment | Escalation]:
        """Find the assignments that still work and whose time limit has passed.

        Steps that call it: hand_back_overdue_assignments 2.

        Args:
            now: The trusted time (D-371).

        Returns:
            The overdue batch assignments and escalations, each as
            ``_find_assignment_to_close`` reads it.
        """
        rows = self._own.connection.execute(
            "SELECT a.id FROM assignment a LEFT JOIN batch_assignment b ON b.id = a.id"
            " WHERE a.time_limit IS NOT NULL AND a.state IN (?, ?)"
            " AND (b.id IS NOT NULL OR a.kind = ?)",
            (
                AssignmentState.ISSUED.value,
                AssignmentState.BEING_WORKED.value,
                AssignmentKind.ESCALATION.value,
            ),
        ).fetchall()
        found = (self._find_assignment_to_close(AssignmentId(UUID(str(row[0])))) for row in rows)
        return {a_assignment for a_assignment in found if a_assignment.is_overdue(now)}

    def _find_assignment_to_close(self, assignment: AssignmentId) -> BatchAssignment | Escalation:
        """Read an assignment that PACHA may close: a batch assignment or an escalation.

        An escalation is the one assignment without a batch, so its row of ``escalation`` tells the
        two apart (D-174).

        Steps that call it: cancel_assignment 2, reassign_assignment 2 and
        hand_back_overdue_assignments 2.

        Args:
            assignment: The assignment's identifier.

        Returns:
            The assignment.

        Raises:
            UnknownIdentifierError: When the file holds no assignment of that identifier that a
                command closes, because the caller broke P2.
        """
        escalated = self._own.connection.execute(
            "SELECT 1 FROM escalation WHERE id = ?", (str(assignment),)
        ).fetchone()
        if escalated is None:
            return self._find_assignment(assignment)
        return self._find_escalation(assignment)

    def _find_blocking_locks(
        self,
        coordinator: PersonId,
        scope: PartitionScope,
        *,
        sequences: frozenset[SequenceId] | None = None,
    ) -> set[PartitionLock]:
        """Find the locks of other coordinators that keep this scope's request out.

        A lock whose holder's computer stopped answering for 10 minutes blocks nobody (D-904).

        Steps that call it: lock_partition 2 and list_scope_locks 2.

        Args:
            coordinator: The coordinator who asks; her own locks never block her.
            scope: The level she asks for.
            sequences: The sequences of that level when the caller read them already.

        Returns:
            The locks that hold now, of the same kind, on a level that shares a sequence.
        """
        covered = self._reads.sequences_of(scope) if sequences is None else sequences
        now = self._clock.now()
        # A removal that still waits ends its author's lock at once, yet the lock's row stays
        # until the removal arrives (RemovalHandler), so the read leaves out the ended locks.
        rows = self._own.connection.execute(
            "SELECT id, holder, scope FROM partition_lock WHERE holder != ?"
            " AND id NOT IN (SELECT removed FROM removal_record)",
            (str(coordinator),),
        ).fetchall()
        locks = [PartitionLock.from_row(*map(str, row)) for row in rows]
        return {
            held
            for held in locks
            if held.blocks(coordinator, scope.kind, covered)
            and held.holds_at(now, self._heartbeats.last_marked(held.id))
        }

    def _shared_levels(
        self, lock: PartitionLock, covered: frozenset[SequenceId]
    ) -> tuple[PartitionScope, ...]:
        """Name the levels of a lock in the way that share a sequence with the request.

        A released set is one level, and a second lock on it can outlast the cut that ends it
        (D-868). No read gives an ended set's sequences, so the lock's own say what it shares
        (D-535).
        """
        if lock.scope.level is ScopeLevel.PRIORITISED_SET:
            return lock.levels()
        return tuple(
            level
            for level in lock.levels()
            if not self._reads.sequences_of(level).isdisjoint(covered)
        )

    def _find_lock(self, lock: PartitionLockId) -> PartitionLock:
        """Find a lock by its identifier.

        Steps that call it: abandon_partition 2 and accept_partition 2.

        Args:
            lock: The lock's identifier.

        Returns:
            The lock, whether or not it still holds; ``holds_at`` tells that.

        Raises:
            LookupError: When no lock has the identifier, because it never existed or its holder
                ended it.
        """
        found = self._lock_if_any(lock)
        if found is None:
            message = f"no partition lock {lock} exists"
            raise LookupError(message)
        return found

    def _lock_if_any(self, lock: PartitionLockId) -> PartitionLock | None:
        # An ended lock reads as absent, whether its removal arrived or still waits.
        row = self._own.connection.execute(
            "SELECT id, holder, scope FROM partition_lock WHERE id = ?"
            " AND id NOT IN (SELECT removed FROM removal_record)",
            (str(lock),),
        ).fetchone()
        return None if row is None else PartitionLock.from_row(*map(str, row))

    def _sets_locked_by(self, coordinator: PersonId) -> list[PrioritisedSetId]:
        """List the released sets whose level one of her locks holds now.

        A lock lapses ten minutes after its last mark and keeps its row (D-904), so the read asks
        each lock whether it still holds.
        """
        now = self._clock.now()
        rows = self._own.connection.execute(
            "SELECT id, holder, scope FROM partition_lock WHERE holder = ?"
            " AND id NOT IN (SELECT removed FROM removal_record)",
            (str(coordinator),),
        ).fetchall()
        locks = (PartitionLock.from_row(*map(str, row)) for row in rows)
        return [
            released
            for a_lock in locks
            if (released := a_lock.scope.prioritised_set) is not None
            and a_lock.holds_at(now, self._heartbeats.last_marked(a_lock.id))
        ]

    def _ranked(
        self,
        facts: Mapping[SequenceId, SequenceFacts],
        released: PrioritisedSetId | None,
    ) -> Mapping[SequenceId, SequenceFacts]:
        """Give each sequence of a released set its rank, which Media's facts lack (D-533)."""
        ranks = prioritising.set_ranks(self._own.connection, released)
        return {
            sequence: replace(fact, rank=ranks.get(sequence, fact.rank))
            for sequence, fact in facts.items()
        }

    def _held_by_open_batches(self, sequences: Collection[SequenceId]) -> dict[SequenceId, BatchId]:
        """Find which of the sequences an open annotation batch holds, and which batch."""
        rows = self._own.connection.execute(
            "SELECT m.sequence, m.batch FROM batch_membership m JOIN batch b ON b.id = m.batch"
            " JOIN annotation_batch a ON a.id = b.id WHERE m.held = 1 AND b.state = ?",
            (BatchState.OPEN.value,),
        ).fetchall()
        wanted = {str(sequence) for sequence in sequences}
        return {SequenceId(UUID(s)): BatchId(UUID(b)) for s, b in rows if s in wanted}

    def _field_rows(self, field: ObservationFieldId) -> dict[SequenceId, list[_FieldRow]]:
        """Read the rows of one field, by sequence; a sequence with no row was never answered.

        The rows of a track that joined another stay out, since its answers count on the rows of
        the track that stays.
        """
        rows = self._own.connection.execute(
            "SELECT f.sequence, f.state,"  # noqa: S608  # nosec B608  # Fixed text, no value.
            " EXISTS (SELECT 1 FROM review_queue_entry q"
            " WHERE q.field_of_a_sequence = f.id AND q.waiting = 1)"
            f" FROM field_of_a_sequence f WHERE f.field = ? AND {joined_no_other('f')}",
            (str(field),),
        ).fetchall()
        found: dict[SequenceId, list[_FieldRow]] = {}
        for sequence, state, waiting in rows:
            found.setdefault(SequenceId(UUID(sequence)), []).append(
                _FieldRow(FieldState(state), bool(waiting))
            )
        return found

    def _checked_fields(
        self, fields: frozenset[ObservationFieldId]
    ) -> frozenset[ObservationFieldId]:
        """Check the fields that a request asks, and give them back.

        Raises:
            ValueError: When no field is asked, a field does not exist or is retired, a field that
                the coordinators share with experts and specialists is asked, a field kept to the
                coordinators comes with another field, since it goes only into a batch of its own,
                or another field depends, directly or in turn, on a restricted field (UC-06
                main.1, UC-43 E12, D-360, D-499, D-502, D-955, D-1021).
        """
        if not fields:
            message = "a partition asks at least one observation field (D-499)"
            raise ValueError(message)
        readers: dict[ObservationFieldId, FieldReaders] = {}
        for field in sorted(fields, key=str):
            row = self._own.connection.execute(
                "SELECT retired, readers FROM observation_field WHERE id = ?", (str(field),)
            ).fetchone()
            if row is None or row[0]:
                message = f"the field {field} does not exist or is retired, so no batch asks it"
                raise ValueError(message)
            readers[field] = FieldReaders(row[1])
        kinds = set(readers.values())
        if FieldReaders.COORDINATORS_EXPERTS_AND_SPECIALISTS in kinds:
            # A new annotation batch never asks a restricted field. The one exception is a field
            # kept to the coordinators, which only they answer in a batch of their own, so a field
            # that experts and specialists may also answer has no such place (UC-06 main.1).
            message = "an annotation batch never asks a field that experts may see (D-360, D-955)"
            raise ValueError(message)
        if FieldReaders.COORDINATORS_ONLY in kinds and len(kinds) > 1:
            message = "a field kept to the coordinators goes only into a batch of its own (D-1021)"
            raise ValueError(message)
        restricted = self._restricted_fields()
        for field, kind in readers.items():
            # An open field that depends on a restricted one would show in its answer what the
            # restricted field hides (UC-43 E12, QA-0). A field kept to the coordinators is
            # exempt, since only coordinators take its batch, and the batch still brings the
            # restricted fields it depends on (D-1021).
            if kind is not FieldReaders.COORDINATORS_ONLY and not (
                self._dependencies_of(frozenset({field})).isdisjoint(restricted)
            ):
                message = f"the field {field} depends on a restricted field, so no batch asks it"
                raise ValueError(message)
        return fields

    def _restricted_fields(self) -> frozenset[ObservationFieldId]:
        """Find the fields that are restricted, of either kind, retired or not (D-360, D-955)."""
        rows = self._own.connection.execute(
            "SELECT id, readers FROM observation_field ORDER BY id"
        ).fetchall()
        return frozenset(
            ObservationFieldId(UUID(identifier))
            for identifier, readers in rows
            if FieldReaders(readers) in _RESTRICTED_READERS
        )

    def _dependencies_of(
        self, fields: frozenset[ObservationFieldId]
    ) -> frozenset[ObservationFieldId]:
        """Find the fields that these fields depend on, and those that those depend on in turn."""
        rows = self._own.connection.execute(
            "SELECT depends_on, dependents FROM observation_field_dependents"
        ).fetchall()
        depends_on: dict[str, set[str]] = {}
        for earlier, later in rows:
            # The row links a field («depends_on») to a field that depends on it («dependents»).
            depends_on.setdefault(later, set()).add(earlier)
        found: set[str] = set()
        pending = [str(field) for field in fields]
        while pending:
            for earlier in depends_on.get(pending.pop(), set()) - found:
                found.add(earlier)
                pending.append(earlier)
        return frozenset(ObservationFieldId(UUID(f)) for f in found) - fields

    @staticmethod
    def _refuse_small_size(batch_size: int) -> None:
        if batch_size < 1:
            # A size above the scope's only gives one batch, and get_batch_size_range tells the
            # window the range that fits, so the alert of UC-06 E4 is the window's (D-508).
            message = "the batch size is a whole number of one or more"
            raise ValueError(message)

    def _cut_review(self, request: PartitionRequest) -> _ReviewCut:
        """Classify every waiting doubtful field of a review request's scope (UC-06 V5, E1).

        Each field counts once, under the first cause that keeps it out: the coordinator's
        period, reasons or fields, an open review batch, its sequence's media or withdrawal, or
        the coordinators' list (D-343, D-517, D-914).

        Raises:
            InvalidInputError: The request holds a choice that no review partition takes.
            ValueError: The batch size is under 1.
        """
        refuse_annotation_choices(request)
        self._refuse_small_size(request.batch_size)
        covered = self._reads.sequences_of(request.scope)
        waiting = _by_doubt(ConsultRows(self._own.connection).waiting_queue(covered))
        if not waiting:
            none = LeftOutGroup(reason=LeftOutReason.SCOPE_HOLDS_NONE, count=0)
            return _ReviewCut((), {}, (none,))
        sequences = sorted({doubt.sequence for doubt in waiting}, key=str)
        facts = self._reads.facts_of(sequences)
        reading = DoubtRows(self._own.connection)
        held = {each.doubt for each in reading.held()}
        rows = reading.rows_of(sequences)
        judged = [
            _judge_doubt(request, entries, facts[doubt.sequence], rows, held=doubt in held)
            for doubt, entries in waiting.items()
        ]
        return _ReviewCut(
            tuple(each for each in judged if isinstance(each, EnteringDoubt)),
            facts,
            count_left_out(each for each in judged if isinstance(each, LeftOutReason)),
        )

    def _cut(self, coordinator: PersonId, request: PartitionRequest) -> _Cut | _ReviewCut:
        """Classify what the request's scope holds, as the proposal and its reasons need.

        A review request cuts doubtful fields, and an annotation request cuts sequences.

        Raises:
            ValueError: A field that an annotation request may not ask, or a size under 1.
        """
        if request.scope.kind is BatchKind.REVIEW:
            return self._cut_review(request)
        refuse_unjudgeable_filters(request.filters)
        covered = sorted(self._covered_by(request), key=str)
        self._refuse_small_size(request.batch_size)
        marked = self._checked_fields(request.fields)
        facts = self._ranked(self._reads.facts_of(covered), request.scope.prioritised_set)
        held = self._held_by_open_batches(covered)
        dependencies = self._dependencies_of(marked)
        # A sequence is done for a field when the field has rows there and each is Final or waits
        # for the experts, so the batch does not ask it again (UC-06 main.2, D-692, D-731).
        rows_of = {field: self._field_rows(field) for field in marked | dependencies}
        todo = {
            field: {s for s in covered if not (s in rows and all(r.is_done for r in rows[s]))}
            for field, rows in rows_of.items()
        }
        asked_in: dict[SequenceId, frozenset[ObservationFieldId]] = {}
        for sequence in covered:
            needed = {f for f in marked if sequence in todo[f]}
            asked_in[sequence] = (
                frozenset(needed | {d for d in dependencies if sequence in todo[d]})
                if needed
                else frozenset()
            )
        passing = self._sequences_that_pass(coordinator, request, facts, rows_of)
        causes = {
            s: left_out_reason(
                facts[s],
                passes=s in passing,
                held=s in held,
                needs_answers=bool(asked_in[s]),
            )
            for s in covered
        }
        return _Cut(tuple(covered), facts, asked_in, causes)

    def _covered_by(self, request: PartitionRequest) -> frozenset[SequenceId]:
        """Give the sequences of the request's scope, narrowed when the request names some.

        The shortcut of the reopened-fields reminder partitions the deployments of those
        sequences, narrowed to them (UC-06 V11.2, D-986).
        """
        covered = self._reads.sequences_of(request.scope)
        return covered if request.narrowed_to is None else covered & request.narrowed_to

    def _sequences_that_pass(
        self,
        coordinator: PersonId,
        request: PartitionRequest,
        facts: Mapping[SequenceId, SequenceFacts],
        asked: Mapping[ObservationFieldId, Mapping[SequenceId, list[_FieldRow]]],
    ) -> frozenset[SequenceId]:
        """Find the sequences that the period and every filter of the request keep.

        Args:
            coordinator: Who asks, since another person's recompute stays out (D-835).
            request: The annotation request.
            facts: The sequences to judge, with what other modules know of them.
            asked: The rows of each asked field and of each field it brings, by sequence.

        Returns:
            The sequences that pass.
        """
        filters = request.filters
        evidence = self._evidence_of(coordinator, filters, facts.keys(), asked)
        return frozenset(
            sequence
            for sequence, each in facts.items()
            if passes_filters(each, request.period, filters)
            and passes_answer_filters(filters, evidence[sequence])
        )

    def _evidence_of(
        self,
        coordinator: PersonId,
        filters: PartitionFilters | None,
        sequences: Collection[SequenceId],
        asked: Mapping[ObservationFieldId, Mapping[SequenceId, list[_FieldRow]]],
    ) -> dict[SequenceId, FilterEvidence]:
        """Gather what the answers, the current models and the asked fields say of sequences.

        The species and observation types are read only when a filter names one.
        """
        final: dict[SequenceId, NamedValues] = {}
        proposed: dict[SequenceId, NamedValues] = {}
        if filters is not None and (filters.species, filters.observation_type) != (None, None):
            reading = FilterRows(self._own.connection)
            fields = reading.species_fields() | reading.type_fields()
            final = reading.final_names(fields, sequences)
            proposed = self._proposed_names(coordinator, reading, fields, sequences)
        return {
            sequence: FilterEvidence(
                final=final.get(sequence, NamedValues()),
                proposed=proposed.get(sequence, NamedValues()),
                has_final_asked_field=any(_is_final(rows.get(sequence)) for rows in asked.values()),
            )
            for sequence in sequences
        }

    def _proposed_names(
        self,
        coordinator: PersonId,
        reading: FilterRows,
        fields: frozenset[ObservationFieldId],
        sequences: Collection[SequenceId],
    ) -> dict[SequenceId, NamedValues]:
        """Give what the best proposals of the fields' current models name in each sequence."""
        found = reading.current_proposals(self._reads.current_models(fields), sequences)
        withheld = self._runs_withheld_from(coordinator, {each.run for each in found})
        shown = self._of_animals_on_her_screen(
            coordinator,
            [each for each in found if each.run not in withheld],
            reading.type_fields(),
        )
        best = best_of_each_track(each.proposal for each in shown)
        return unite_by_sequence((each.sequence, each.named) for each in best)

    def _of_animals_on_her_screen(
        self,
        coordinator: PersonId,
        found: Sequence[CurrentProposal],
        type_fields: frozenset[ObservationFieldId],
    ) -> list[CurrentProposal]:
        """Keep the proposals of what the detector's threshold leaves on her screen.

        The detector stores boxes with scores far below its threshold, so a stored proposal
        does not show that it found something, and a filter that counted it would keep blank
        sequences (UC-26 V3, D-965). A track leaves with its boxes, as on her screens. A
        proposal of the observation type without a track is judged by its own probability. The
        sequence's species proposals without a track leave when an animal of the sequence is
        hidden and none without a track stays shown.
        """
        emptied = {
            sequence: self._hidden_boxes(sequence, coordinator).emptied
            for sequence in {
                each.proposal.sequence for each in found if each.proposal.track is not None
            }
        }
        loose = [
            each
            for each in found
            if each.proposal.track is None and each.proposal.field in type_fields
        ]
        hidden = self._detections_under_threshold(loose)
        # An animal that stays shown, such as one of her own recompute, keeps the species of its
        # sequence, since the recompute is there to show what the usual run hid (UC-02 V16).
        without_animal = _sequences_with_an_animal(hidden) - _sequences_with_an_animal(
            each for each in loose if each not in hidden
        )
        kept = []
        for each in found:
            proposal = each.proposal
            if proposal.track is not None:
                if proposal.track not in emptied[proposal.sequence]:
                    kept.append(each)
            elif each not in hidden and (
                proposal.field in type_fields or proposal.sequence not in without_animal
            ):
                kept.append(each)
        return kept

    def _detections_under_threshold(
        self, detections: Sequence[CurrentProposal]
    ) -> frozenset[CurrentProposal]:
        """Pick the detections without a track whose probability is under the threshold in force."""
        if not detections:
            return frozenset()
        models = self._need(self._models, "the models view")
        runs = models.run_settings({each.run for each in detections})
        # Each read opens the file of Models and datasets, so each threshold is read once.
        threshold_at = functools.cache(models.detection_threshold_at)
        # A set, since the caller asks of every detection whether it is hidden, and a season has
        # too many detections to search a list for each one.
        return frozenset(
            each
            for each in detections
            if not reaches_threshold(
                each.proposal.probability,
                runs.get(each.run),
                functools.partial(threshold_at, each.model, None),
            )
        )

    def _waiting_doubts_in(self, scope: PartitionScope) -> dict[DoubtKey, list[QueueRow]]:
        """Gather the waiting entries of the scope's sequences by doubtful field."""
        covered = self._reads.sequences_of(scope)
        return _by_doubt(ConsultRows(self._own.connection).waiting_queue(covered))

    def _summarise_batch(  # pylint: disable=too-many-locals  # One read of a batch's figures.
        self,
        batch: BatchId,
        *,
        held: Collection[SequenceId] | None = None,
        joined: Sequence[BatchId] = (),
    ) -> BatchSummary:
        """Read a batch with its progress, as the screens show it (UC-06 main.4).

        Args:
            batch: The batch.
            held: The sequences the batch would hold, to show it as a change would leave it
                (UC-06 V9.1); None reads the sequences it holds now.
            joined: The batches that would merge into this one, whose doubtful fields a review
                batch shows beside its own.

        Raises:
            LookupError: When no batch has the identifier.
        """
        row = self._own.connection.execute(
            "SELECT code, state, survey, difficulty_override, computed_difficulty"
            " FROM batch WHERE id = ?",
            (str(batch),),
        ).fetchone()
        if row is None:
            message = f"no batch {batch} exists"
            raise LookupError(message)
        code, state, survey, override, computed = row
        annotation = self._own.connection.execute(
            "SELECT blind, priority FROM annotation_batch WHERE id = ?", (str(batch),)
        ).fetchone()
        if annotation is not None:
            fields, members, progress = self._annotation_figures(batch, held)
        else:
            fields, members, progress = self._review_figures((batch, *joined), held)
        facts = [*self._reads.facts_of(members.shown).values()]
        reasons = (
            frozenset({SET_BY_COORDINATOR})
            if override is not None
            else (estimate_difficulty(facts)[1] if facts else frozenset())
        )
        return BatchSummary(
            batch=batch,
            code=BatchCode(code),
            kind=BatchKind.ANNOTATION if annotation is not None else BatchKind.REVIEW,
            state=BatchState(state),
            survey=SurveyId(UUID(survey)) if survey is not None else facts[0].survey,
            card_or_station=_label_of(facts),
            species_group=DoubtRows(self._own.connection).group_of(batch)[0],
            cameras=frozenset(f.camera for f in facts),
            period=_period_of(facts),
            sequences=len(members.held),
            doubtful_fields=members.doubtful,
            fields=fields,
            # A blind batch hides the proposals, and a review batch shows answers, not proposals.
            carries_proposals=annotation is not None
            and not annotation[0]
            and any(f.confidence is not None for f in facts),
            night_share=night_share(facts),
            difficulty=_DIFFICULTY_OF_CLASS[BatchDifficulty(override or computed)],
            difficulty_reasons=reasons,
            priority=annotation[1] if annotation is not None else None,
            progress=progress,
            share_complete=members.share_complete,
            answers_still_needed=members.still_needed,
            expected_minutes=members.still_needed * self._answer_time.current(),
            holders=self._holders_of(batch),
        )

    def _holders_of(self, batch: BatchId) -> frozenset[PersonId]:
        """Find the people whose unfinished assignments hold the batch."""
        rows = self._own.connection.execute(
            "SELECT a.holder FROM batch_assignment b JOIN assignment a ON a.id = b.id"
            " WHERE b.batch = ? AND a.state IN (?, ?)",
            (str(batch), AssignmentState.ISSUED.value, AssignmentState.BEING_WORKED.value),
        ).fetchall()
        return frozenset(PersonId(UUID(row[0])) for row in rows)

    def _annotation_figures(
        self, batch: BatchId, held: Collection[SequenceId] | None = None
    ) -> tuple[frozenset[ObservationFieldId], _Members, tuple[FieldProgressFigure, ...]]:
        rows = self._own.connection.execute(
            "SELECT sequence, held, freed_because FROM batch_membership WHERE batch = ?",
            (str(batch),),
        ).fetchall()
        if held is not None:
            # A change that nobody holds and that has no answers leaves every sequence it names
            # held and free of an ending (UC-06 V9.1).
            rows = [(str(each), 1, None) for each in held]
        held = [SequenceId(UUID(r[0])) for r in rows if r[1]]
        # A membership ends when its sequence becomes complete, so the sequences that count in the
        # batch's progress are the ones it still holds and the ones it freed as complete. A
        # sequence that a coordinator moved out or withdrew no longer belongs to the batch's work
        # (UC-06 main.4, MembershipEnd).
        counted = [
            SequenceId(UUID(r[0])) for r in rows if r[1] or r[2] == MembershipEnd.COMPLETE.value
        ]
        everyone = [SequenceId(UUID(r[0])) for r in rows]
        asked = frozenset(
            ObservationFieldId(UUID(r[0]))
            for r in self._own.connection.execute(
                "SELECT observation_field FROM annotation_batch_asked_fields"
                " WHERE annotation_batch = ?",
                (str(batch),),
            )
        )
        # A batch that counts nothing (each sequence moved out) still shows the days it covered.
        shown = counted or everyone
        tables = {field: self._field_rows(field) for field in sorted(asked, key=str)}
        progress = tuple(
            FieldProgressFigure(
                field=field,
                final=sum(1 for s in counted if _is_final(tables[field].get(s))),
                asked=len(counted),
            )
            for field in sorted(asked, key=str)
        )
        # A field that nobody answered has no row and still needs answers, so the count reads the
        # work left of the sequences that the batch holds, never the stored rows alone (UC-07
        # step 2). A sequence that the batch freed as complete needs no more answers.
        needs = BatchNeeds(self._own.connection).of_fields(self._find_work_left(batch, held))
        members = _Members(
            tuple(held),
            tuple(shown),
            (),
            self._count_complete(asked, counted) / len(counted) if counted else 0.0,
            sum(each.still_needed for each in needs),
        )
        return asked, members, progress

    def _count_complete(
        self, asked: frozenset[ObservationFieldId], counted: Collection[SequenceId]
    ) -> int:
        """Count the sequences of an annotation batch that ask nobody more (UC-06 main.4).

        The rows of a track that joined another stay out, as they do of the progress of each field.
        The count reads the fields that the batch does not ask too, since the observation type
        decides whether a sequence is Final as blank (D-277).
        """
        rows = self._own.connection.execute(
            "SELECT f.sequence, f.field,"  # noqa: S608  # nosec B608  # Fixed text, no value.
            " f.state, f.final_blank FROM field_of_a_sequence f"
            " WHERE f.sequence IN (SELECT value FROM json_each(?))"
            f" AND {joined_no_other('f')}",
            (identifier_list(counted),),
        )
        states: defaultdict[str, list[tuple[ObservationFieldId, RowState]]] = defaultdict(list)
        for sequence, field, state, blank in rows:
            states[str(sequence)].append(
                (
                    ObservationFieldId(UUID(str(field))),
                    RowState(FieldState(str(state)), final_blank=bool(blank)),
                )
            )
        return sum(1 for each in counted if is_complete(asked, rows_by_field(states[str(each)])))

    def _review_figures(
        self, batches: Sequence[BatchId], held: Collection[SequenceId] | None = None
    ) -> tuple[frozenset[ObservationFieldId], _Members, tuple[FieldProgressFigure, ...]]:
        # The doubt may lie on another animal's row than the held one, so the reason comes from
        # every row of the doubtful field (C103). The state and the need come from the rows that
        # held_by gives, so an animal that needs no expert adds nothing to them (UC-16 V4). A Final
        # field that waits for an expert counts as Final in the progress, and the one answer that it
        # asks counts among those still needed (UC-16 V14, D-731).
        held_doubts = self._own.connection.execute(
            # The batch of an experts' check holds each field for the check itself, whatever entry
            # an earlier doubt left on the field (UC-47 V6).
            "SELECT DISTINCT f.sequence, f.field,"
            " CASE WHEN r.is_experts_check = 1 THEN ? ELSE COALESCE(("
            " SELECT q.reason FROM field_of_a_sequence o"
            " JOIN review_queue_entry q ON q.field_of_a_sequence = o.id"
            # The doubt of a model's label waits for no review batch, so it gives the batch no
            # reason (UC-21 V16.2, D-943).
            " WHERE o.sequence = f.sequence AND o.field = f.field"
            " AND q.model_label IS NULL"
            " ORDER BY q.entered_queue_at DESC, q.id DESC LIMIT 1), ?) END FROM held_field h"
            " JOIN review_batch r ON r.id = h.review_batch"
            " JOIN field_of_a_sequence f ON f.id = h.field_of_a_sequence"
            " WHERE h.review_batch IN (SELECT value FROM json_each(?)) AND h.held = 1"
            " ORDER BY f.sequence, f.field",
            (
                ReviewReason.RANDOM_CHECK.value,
                ReviewReason.FLAG.value,
                json.dumps([str(batch) for batch in batches]),
            ),
        ).fetchall()
        doubtful = tuple(
            DoubtfulFieldView(
                sequence=SequenceId(UUID(str(sequence))),
                field=ObservationFieldId(UUID(str(field))),
                reason=ReviewReason(str(reason)),
            )
            for sequence, field, reason in held_doubts
            if held is None or SequenceId(UUID(str(sequence))) in held
        )
        held_by = DoubtRows(self._own.connection).held_by
        rows = [row for batch in batches for row in held_by(batch)]
        not_final = {row.doubt for row in rows if not row.is_final}
        asked = self._count_answers_asked(rows)
        shown = [DoubtKey(d.sequence, d.field) for d in doubtful]
        fields = frozenset(d.field for d in shown)
        progress = tuple(
            FieldProgressFigure(
                field=field,
                final=sum(1 for d in shown if d.field == field and d not in not_final),
                asked=sum(1 for d in shown if d.field == field),
            )
            for field in sorted(fields, key=str)
        )
        sequences = tuple(dict.fromkeys(d.sequence for d in shown))
        members = _Members(
            sequences,
            sequences,
            doubtful,
            sum(d not in not_final for d in shown) / len(shown) if shown else 0.0,
            sum(asked[d] for d in shown),
        )
        return fields, members, progress

    def _count_answers_asked(self, rows: Iterable[RowInReview]) -> Counter[DoubtKey]:
        # Nobody answers from damaged media, so a doubtful field of a sequence in repair asks for
        # no answer until its media open again (D-301, UC-02 E1.2).
        in_repair = {
            SequenceId(UUID(str(sequence)))
            for (sequence,) in self._own.connection.execute(
                "SELECT sequence FROM sequence_repair WHERE in_repair = 1"
            )
        }
        asked: Counter[DoubtKey] = Counter()
        for row in rows:
            if row.doubt.sequence not in in_repair:
                asked[row.doubt] += row.answers_asked
        return asked

    def _refuse_when_nothing_enters(self, scope: PartitionScope, covered: list[SequenceId]) -> None:
        """Raise NothingCanEnterBatch when no sequence, or no doubtful field, of the scope enters.

        Raises:
            NothingCanEnterBatch: The scope holds none, or each one is held by an open batch,
                fails on its media, is withdrawn or, for a doubtful field, is on the
                coordinators' list (UC-06 E1).
        """
        if scope.kind is BatchKind.REVIEW:
            if not self._any_doubt_can_enter(scope):
                message = "no doubtful field of the scope can enter a review batch"
                raise NothingCanEnterBatch(message)
            return
        facts = self._reads.facts_of(covered)
        held = self._held_by_open_batches(covered)
        if all(
            left_out_reason(facts[s], passes=True, held=s in held, needs_answers=True) is not None
            for s in covered
        ):
            message = "no sequence of the scope can enter a batch"
            raise NothingCanEnterBatch(message)

    def _any_doubt_can_enter(self, scope: PartitionScope) -> bool:
        # The coordinator has chosen no filter yet, so every waiting field passes, and only the
        # other causes of UC-06 E1 keep one out.
        waiting = self._waiting_doubts_in(scope)
        sequences = sorted({doubt.sequence for doubt in waiting}, key=str)
        facts = self._reads.facts_of(sequences)
        reading = DoubtRows(self._own.connection)
        held = {each.doubt for each in reading.held()}
        listed = reading.rows_of(sequences).listed
        return any(
            _doubt_cause(
                facts[doubt.sequence], passes=True, held=doubt in held, listed=doubt in listed
            )
            is None
            for doubt in waiting
        )

    def _batch_record(
        self, a_batch: Batch, author: PersonId, made_at: dt.datetime, mark: ActMark
    ) -> Record:
        # The record that ends a batch comes under the type of the batch's kind and supersedes
        # its last record, so that Synchronisation sends a cancellation at once (UC-10 V1,
        # D-372). It keeps the reason or the date that ends the batch, and the act's mark, which
        # every handler of the act reads to judge its arrival (D-370, D-1091). Its state is
        # derived and never written (D-235).
        ended = a_batch.deleted_at
        body: dict[str, JsonValue] = {
            "batch": str(a_batch.id),
            "cancel_reason": a_batch.cancel_reason,
            "deleted_at": None
            if ended is None
            else ended.astimezone(dt.UTC).isoformat(timespec="microseconds"),
            "act": mark.body(),
        }
        if a_batch.kind is BatchKind.ANNOTATION:
            record_type = AnnotationBatch.record_type
            last = self._find_annotation_batch(a_batch.id)[1]
        else:
            record_type = ReviewBatch.record_type
            last = RecordId(a_batch.id)
        return Record(
            identifier=RecordId(new_record_id(made_at)),
            type=record_type,
            version=1,
            author=author,
            key=self._key,
            time=made_at,
            superseded_record=last,
            body=body,
        )

    def _act_record(
        self, entity: _OwnRecord, author: PersonId, made_at: dt.datetime, mark: ActMark | None
    ) -> Record:
        record = self._own_record(entity, author, made_at)
        if mark is None:
            return record
        return record.model_copy(update={"body": {**record.body, "act": mark.body()}})

    def _marked_record(
        self, entity: _OwnRecord, author: PersonId, made_at: dt.datetime, mark: ReassignmentMark
    ) -> Record:
        record = self._own_record(entity, author, made_at)
        return record.model_copy(update={"body": {**record.body, REASSIGNED_KEY: mark.body()}})

    def _refuse_lapsed_lock(
        self, coordinator: PersonId, lock: PartitionLockId, now: dt.datetime
    ) -> None:
        # The lock holds while its holder's computer answers, and lapses 10 minutes after it
        # stops (D-904). A change under a lapsed lock could meet another coordinator's act.
        a_lock = self._lock_if_any(lock)
        if (
            a_lock is None
            or not a_lock.is_held_by(coordinator)
            or not a_lock.holds_at(now, self._heartbeats.last_marked(lock))
        ):
            message = f"the lock {lock} no longer holds, so no batch changes"
            raise PartitionLockLapsed(message)

    def _refuse_unconfirmed_warning(
        self, coordinator: PersonId, batch: BatchId, now: dt.datetime, *, confirmed: bool
    ) -> None:
        # Someone who answered within the days of the notice of a silent assignment may be at
        # work, so the screen warns the coordinator first and the coordinator confirms (UC-06
        # V8.1, UC-07 V6).
        if confirmed:
            return
        people = self._need(self._people, "the people view")
        days = self._find_settings(people.organisation_of(coordinator)).assignment_idle_days
        since = now - dt.timedelta(days=days)
        if BatchActReads(self._own.connection).answered_since(batch, since):
            message = f"someone answered in batch {batch} within {days} days; confirm the warning"
            raise ValueError(message)

    def _new_identity(self, a_batch: Batch, made_at: dt.datetime) -> tuple[BatchId, BatchCode]:
        # A new batch takes its code from the survey, the day and the end of its identifier, as
        # every batch does (D-348).
        if a_batch.survey is None:
            message = f"batch {a_batch.id} has no survey, so its parts get no code"
            raise ValueError(message)
        identifier = BatchId(new_record_id(made_at))
        return identifier, batch_code(self._reads.survey_code(a_batch.survey), made_at, identifier)

    def _record_in_act(self, entity: _OwnRecord, act: _ChangeAct) -> Record:
        return self._act_record(entity, act.coordinator, act.now, act.mark)

    def _reshaped_records(
        self, act: _ChangeAct, change: BatchChange, old: list[Batch]
    ) -> list[Record]:
        # A split or a merge ends the batches it came from, as deleted, and makes new batches
        # with new codes, so that no record changes (UC-06 V9.4, IFR-5, D-517).
        groups = self._checked_parts(change, old)
        if old[0].kind is BatchKind.ANNOTATION:
            records = self._annotation_parts(act, old, groups)
        else:
            reads = BatchActReads(self._own.connection)
            doubts = [doubt for a_batch in old for doubt in reads.held_doubts(a_batch.id)]
            records = [r for group in groups for r in self._review_part(act, old, group, doubts)]
        for a_batch in old:
            a_batch.delete(act.now, answered=False)
            records.append(self._batch_record(a_batch, act.coordinator, act.now, act.mark))
        return records

    def _checked_parts(self, change: BatchChange, old: list[Batch]) -> list[tuple[SequenceId, ...]]:
        # Review batches merge only when the doubts that they hold ask the same fields (D-513), so
        # a field kept to coordinators stays in a batch of its own (D-1021). The preview reads this
        # rule too, so the coordinator confirms no merge of review batches that the act refuses.
        groups = parts_of(change, old)
        if old[0].kind is BatchKind.REVIEW:
            reads = BatchActReads(self._own.connection)
            asked = {frozenset(field for _, field in reads.held_doubts(each.id)) for each in old}
            if len(asked) > 1:
                message = "batches change together only if they ask the same fields (D-513)"
                raise ValueError(message)
        return groups

    def _shared_group_of(self, old: list[Batch]) -> tuple[str | None, SpeciesGroupId | None]:
        # A new batch shows a group only while every batch that it comes from shows that group
        # (UC-06 V1.1, A110).
        rows = DoubtRows(self._own.connection)
        names, groups = zip(*(rows.group_of(a_batch.id) for a_batch in old), strict=True)
        return shared_group(names), shared_group(groups)

    def _annotation_parts(
        self, act: _ChangeAct, old: list[Batch], groups: list[tuple[SequenceId, ...]]
    ) -> list[Record]:
        reference = self._refuse_unlike_batches(old)
        ranks = self._ranks_of(old)
        records: list[Record] = []
        for group in groups:
            identifier, code = self._new_identity(old[0], act.now)
            new = AnnotationBatch(
                identifier,
                code,
                old[0].survey,
                old[0].computed_difficulty,
                blind=reference.blind,
                asked_fields=reference.asked_fields,
                lock=act.lock,
            )
            records.append(self._record_in_act(new, act))
            admitted = new.admit(group, made_at=act.now, label=f"the part {code}", ranks=ranks)
            records.extend(self._record_in_act(m, act) for m in admitted)
        return records

    def _refuse_unlike_batches(self, old: list[Batch]) -> AnnotationBatch:
        # Two batches merge only when they ask the same fields and are both blind or both not,
        # and sequences move under the same condition (D-513).
        reference, _ = self._find_annotation_batch(old[0].id)
        for a_batch in old[1:]:
            other, _ = self._find_annotation_batch(a_batch.id)
            if (other.asked_fields, other.blind) != (reference.asked_fields, reference.blind):
                message = "batches change together only if they ask the same fields (D-513)"
                raise ValueError(message)
        return reference

    def _ranks_of(self, old: list[Batch]) -> dict[SequenceId, int]:
        # A batch cut from a prioritised set keeps the rank of each sequence (UC-06 V3.2).
        reads = BatchActReads(self._own.connection)
        return {
            m.sequence: m.rank
            for a_batch in old
            for m in reads.memberships(a_batch.id)
            if m.held and m.rank is not None
        }

    def _review_part(
        self,
        act: _ChangeAct,
        old: list[Batch],
        group: tuple[SequenceId, ...],
        doubts: list[tuple[SequenceId, ObservationFieldId]],
    ) -> list[Record]:
        identifier, code = self._new_identity(old[0], act.now)
        name, cut_by = self._shared_group_of(old)
        new = ReviewBatch(
            identifier,
            code,
            old[0].survey,
            old[0].computed_difficulty,
            species_group=name,
            cut_by=cut_by,
            lock=act.lock,
        )
        held = new.hold(
            tuple(doubt for doubt in doubts if doubt[0] in set(group)),
            made_at=act.now,
            label=f"the part {code}",
        )
        return [self._record_in_act(new, act), *(self._record_in_act(h, act) for h in held)]

    @staticmethod
    def _freed_sequences(change: BatchChange, old: list[Batch]) -> tuple[SequenceId, ...]:
        # A move names two batches and a take-out one (UC-06 V9.3). The reason is no part of the
        # check, since the preview that shows the change comes before she gives it (UC-06 V9.1).
        if len(old) != (2 if change.kind is ChangeKind.MOVE else 1):
            message = "a move names two batches and a take-out one, and both carry a reason"
            raise ValueError(message)
        sequences = tuple(dict.fromkeys(change.sequences))
        # A move never leaves a batch empty, and a batch that would be emptied is deleted instead.
        if len(sequences) >= len(old[0].held_sequences):
            message = f"the change would leave batch {old[0].id} empty; delete the batch instead"
            raise ValueError(message)
        return sequences

    def _projected_summary(
        self,
        sources: Sequence[BatchId],
        held: Collection[SequenceId],
        ranks: Mapping[SequenceId, int],
        identity: tuple[BatchId, BatchCode] | None = None,
    ) -> BatchSummary:
        """Read a batch as a change would leave it, with the sequences it would hold.

        Args:
            sources: The batches that the result comes from. The first gives the survey, the kind
                and the blindness that the result keeps, and a review batch reads the doubtful
                fields of them all.
            held: The sequences the result would hold.
            ranks: The rank of each sequence of the changed batches that a set ranked (D-533).
            identity: The identifier and code of a batch that does not exist yet, or None for the
                first source itself, whose code a move or a take-out keeps (UC-06 V9).

        Returns:
            The summary, with no holder and no answer, since the change needs neither (P3).
        """
        priority = min((ranks[each] for each in held if each in ranks), default=None)
        summary = self._summarise_batch(sources[0], held=held, joined=sources[1:]).model_copy(
            update={"priority": priority}
        )
        if identity is None:
            return summary
        return summary.model_copy(
            update={
                "batch": identity[0],
                "code": identity[1],
                "state": BatchState.OPEN,
                "holders": frozenset(),
            }
        )

    def _freed_records(
        self, act: _ChangeAct, change: BatchChange, old: list[Batch]
    ) -> list[Record]:
        # A move or a take-out keeps the codes of the batches it touches, and the history records
        # which sequences moved or left, when and why, as for a freeing (UC-06 V9.4, V8).
        move = change.kind is ChangeKind.MOVE
        if change.reason is None:
            message = "a move and a take-out carry a reason"
            raise ValueError(message)
        sequences = self._freed_sequences(change, old)
        source, _ = self._find_annotation_batch(old[0].id)
        memberships = BatchActReads(self._own.connection).memberships(source.id)
        freeing = source.free(sequences, change.reason, freed_at=act.now, memberships=memberships)
        records = [self._record_in_act(freeing, act)]
        if move:
            target, _ = self._find_annotation_batch(old[1].id)
            if (target.asked_fields, target.blind) != (source.asked_fields, source.blind):
                message = "sequences move only between batches that ask the same fields (D-513)"
                raise ValueError(message)
            ranks = {m.sequence: m.rank for m in memberships if m.rank is not None}
            label = f"the move into {target.id}"
            admitted = target.admit(sequences, made_at=act.now, label=label, ranks=ranks)
            records.extend(self._record_in_act(m, act) for m in admitted)
        return records

    def _find_batches(self, batch_ids: set[BatchId]) -> set[Batch]:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: change_batch 2 and list_excluded_batches 2.
        """
        raise NotImplementedError

    def _taken(self, rows: Iterable[HeldRow]) -> dict[SequenceId, dt.datetime]:
        """Give when each row's sequence was taken, which fixes the order of a review batch."""
        facts = self._reads.facts_of({row.sequence for row in rows})
        return {sequence: fact.captured_at for sequence, fact in facts.items()}

    def _place_of(self, sequence: SequenceId) -> PlaceSummary:
        """Give where and when a sequence was taken, as the review screen shows it (UC-16 main.2).

        The station, the date, the time and the 500 m band of its height are all that an expert
        sees of the place (QA-0, D-874). A station with no recorded altitude has no band, so the
        screen shows no height rather than a false one.
        """
        fact = self._reads.facts_of([sequence])[sequence]
        return PlaceSummary(
            station=fact.station_code,
            date=fact.captured_at.date(),
            time=fact.captured_at.time(),
            height_band=self._reads.height_band_of(fact.deployment),
        )

    def _under_review(
        self,
        member: PersonId,
        first: HeldRow,
        pool: list[HeldRow],
        of_assignment: list[HeldRow],
        work: LocalWork,
    ) -> SequenceUnderReview:
        """Build what the review screen shows of one doubtful field, blind (UC-16 main.2).

        Nothing of the earlier answers, the proposals, the flag's doubt or the conversation
        enters the result: the field shows only who flagged it and why it waits (D-735, D-749).

        Args:
            member: The expert or specialist to whom the screen shows the field.
            first: The field to show.
            pool: The doubtful fields that make up «fields» and «sequences_left».
            of_assignment: Every field of the assignment that holds the first one, for its place.
            work: Her unsaved work, whose part on the first field the screen shows again.
        """
        reads = ReviewReads(self._own.connection)
        people = self._need(self._people, "the people view")
        states = FieldStates(self._own.connection)
        # The screen opens the first field of the list, and the kept work is the work on that
        # field, so the field that comes next leads whatever its lead is (UC-16 E3.1, V5.2).
        beside = reviewing.next_in_order(
            (
                each
                for each in pool
                if each.sequence == first.sequence and each.field != first.field
            ),
            set_aside=(),
            left_open={},
        )
        shown: list[DoubtfulField] = []
        for row in (first, *beside):
            facts = reads.field_facts(row.field)
            flagger = reads.flagger_of(row.field)
            reading = states.reading(row.field)
            shown.append(
                DoubtfulField(
                    field=row.field,
                    observation_field=facts.observation_field,
                    animal=facts.track,
                    state=facts.state,
                    reasons=reads.reasons_of(row.field, member),
                    flagged_by=None if flagger is None else people.display_name_of(flagger),
                    answers_needed=()
                    if reading is None
                    else reviewing.answer_mixes(reading.judgement.mixes),
                    held_back=None,
                    not_blind=row.shown,
                )
            )
        return SequenceUnderReview(
            sequence=first.sequence,
            assignment=first.assignment,
            batch=first.batch,
            media=tuple(self._need(self._media, "the media view").summaries(first.sequence)),
            place=self._place_of(first.sequence),
            fields=tuple(shown),
            tracks=reads.tracks_of(
                first.sequence,
                self._hidden_boxes(first.sequence, member),
                {field.animal for field in shown if field.animal is not None},
            ),
            position=reviewing.position_of(of_assignment, first.field, self._taken(of_assignment)),
            sequences_left=tuple(
                dict.fromkeys(row.sequence for row in pool if row.sequence != first.sequence)
            ),
            kept_work=work.fields.get(first.field),
            recovered=first.field in work.fields_left_open,
        )

    def _outcome(self, member: PersonId, field: FieldOfASequenceId) -> FieldOutcome:
        """Build how a field stands after her answer: her answer, the vote and what it still needs.

        Raises:
            InvalidInputError: When the field is restricted, and its mark does not admit her.
            UnknownIdentifierError: When the file holds no such field, or she has no answer on it,
                because the caller broke P2 or P3.
        """
        self._refuse_unseen(self._find_field(field), self._roles_of(member))
        reads = ReviewReads(self._own.connection)
        facts = reads.field_facts(field)
        people = self._need(self._people, "the people view")
        hers = next((row for row in reads.answers_on(field) if row.author == member), None)
        states = FieldStates(self._own.connection)
        waits = hers is not None and states.waits_as_correction(hers.answer)
        reading = states.reading(field, waiting=hers.answer if hers is not None and waits else None)
        if hers is None or reading is None:
            message = f"{member} has no answer on field {field}, or the rule in force is not known"
            raise UnknownIdentifierError(message)
        final_before = FieldStates(self._own.connection).final_before(field, hers.answer)
        return FieldOutcome(
            field=field,
            answer=self._answer_view(reads, hers, people.display_name_of(member), reading),
            state=reading.judgement.state if waits else facts.state,
            standing=reviewing.rule_standing(reading),
            answers_needed=reviewing.answer_mixes(reading.judgement.mixes),
            in_review_queue=not waits and facts.waiting,
            waits_for_another_expert=not waits and facts.needs_another_expert,
            was_final_when_answered=bool(final_before),
        )

    @staticmethod
    def _answer_view(
        reads: ReviewReads,
        row: AnswerRow,
        author: str,
        reading: FieldReading | None,
    ) -> AnswerView:
        """Give one answer as the screen shows it once she has answered (UC-16 main.4)."""
        doubt = reads.doubt_text_of(row.answer) if row.flagged else None
        if reading is not None and row.answer in reading.left_open:
            # She named a coarser rank than PACHA asks and flagged nothing. PACHA sent the finer
            # ranks to the experts by itself with the ready doubt, which no record holds (UC-02 V3).
            doubt = READY_DOUBT
        return reviewing.answer_view(
            row,
            author=author,
            tracks=reads.tracks_answered(row.answer),
            doubt_text=doubt,
            points=None if reading is None else reading.votes.get(row.answer),
            count=None if row.number is None else int(row.number),
            rank=reads.rank_of(row.values),
        )

    def _read_conversation(self, member: PersonId, sequence: SequenceId) -> _ConversationRead:
        """Read a sequence's messages with what the member reads of each of its fields."""
        reading = self._need(self._people, "the people view").get_person(member)
        roles = reading.roles_in_force if reading.status is PersonStatus.ACTIVE else set()
        reader = ConversationReader(person=member, roles=frozenset(roles))
        rows = ConversationRows(self._own.connection)
        messages = rows.messages_of(sequence)
        still_to_answer = reader.is_coordinator and sequence in self._still_to_answer(
            member, reader.roles
        )
        by_field: dict[ObservationFieldId, ConversationAccess] = {}
        for field in rows.fields_of(sequence):
            # The row that open_field_messages acts on, with the holders of every row, since a
            # message about a field names no animal.
            meeting_row = self._find_field_of_the_conversation(sequence, field)
            standing = MeetingRowStanding(
                final=meeting_row.state is FieldState.FINAL,
                shown_by_her=meeting_row.was_shown_by(member),
                still_to_answer=still_to_answer,
            )
            by_field[field] = access_to(reader, meeting_row.conversation_holders(), standing)
        replied = frozenset(entry.field for entry in messages if entry.counted and entry.is_reply)
        return _ConversationRead(reader, Readability(by_field, replied), messages)

    def _conversation_message(self, member: PersonId, entry: MessageEntry) -> MessageView:
        """Give one message as the conversation's screen shows it to a member (UC-45)."""
        people = self._need(self._people, "the people view")
        return MessageView(
            message=entry.message,
            author=people.display_name_of(entry.author),
            author_role=entry.role,
            written_at=entry.written_at,
            field=entry.field_name,
            text=entry.text,
            text_erased=entry.erased,
            reference=entry.reference,
            addressed_to_me=entry.addressed_to == member,
            waiting_to_be_sent=entry.waiting,
        )

    def _heading_of(self, sequence: SequenceId, *, with_locality: bool) -> SequenceHeading:
        """Give a sequence's station code, date and time, and the locality to a coordinator.

        Only a coordinator reads the locality's name (D-874).
        """
        consult = self._need(self._consult, "the reads of Consult sequences")
        described = consult.describe([sequence])[sequence]
        locality = consult.place_of(described.deployment).locality_name if with_locality else None
        return SequenceHeading(
            station_code=self._reads.station_code_of(described.deployment),
            date=described.captured_at.date(),
            time=described.captured_at.time(),
            locality_name=locality or None,
        )

    def _flagged_doubts(self, annotator: PersonId, *, replied: bool) -> list[FlaggedDoubt]:
        """List the Final fields she flagged: those with a reply, or those with none (UC-45 V3, E5).

        A field that she may no longer read is left out, since PACHA would refuse to open it
        (D-955).
        """
        reading = self._need(self._people, "the people view").get_person(annotator)
        found = [
            flagged
            for flagged in ConversationRows(self._own.connection).flagged_final_fields(annotator)
            if flagged.replied is replied and may_answer(flagged.readers, reading.roles_in_force)
        ]
        if not found:
            return []
        consult = self._need(self._consult, "the reads of Consult sequences")
        described = consult.describe({flagged.sequence for flagged in found})
        doubts = [
            FlaggedDoubt(
                sequence=flagged.sequence,
                # A field whose record has not arrived has no name yet (D-1091).
                field=flagged.field_name or "",
                station_code=self._reads.station_code_of(described[flagged.sequence].deployment),
            )
            for flagged in found
        ]
        return sorted(doubts, key=lambda each: (each.station_code, str(each.sequence), each.field))

    @staticmethod
    def _message_view(people: PeopleReads, member: PersonId, row: MessageRow) -> MessageView:
        """Give one message of the conversation as the screen shows it (UC-45, UC-16 main.4)."""
        return MessageView(
            message=row.message,
            author=people.display_name_of(row.author),
            author_role=row.role,
            written_at=row.written_at,
            field=None,
            text=None if row.erased else row.text,
            text_erased=row.erased,
            reference=None
            if row.points_to is None
            else MediaReference(medium=row.points_to, instant=row.instant),
            addressed_to_me=row.addressed_to == member,
            waiting_to_be_sent=False,
        )

    def _find_field(
        self, field_of_a_sequence: FieldOfASequenceId, *, every_row: bool = False
    ) -> FieldOfASequence:
        """Read one field of a sequence by its identifier, with who holds, answered or locked it.

        Steps that call it: record_answer 3, doubt_field 2, get_answered_field 2, get_field_outcome
        2, get_adjacent_doubtful_field 2, get_answer_lock 2, list_broken_consistency_rules 2,
        get_answer_place 2 and 5 more.

        Args:
            field_of_a_sequence: The field's identifier.
            every_row: Whether the people who answered, flagged or hold the field are those of
                every row of its observation field in the sequence, as a conversation reads them,
                and not of this row alone.

        Returns:
            The field, which carries the readers of its observation field and the people who
            answered, flagged, locked or hold it.

        Raises:
            UnknownIdentifierError: When the file holds no such field, because the caller broke P2.
        """
        row = self._own.connection.execute(
            "SELECT sequence, field, track FROM field_of_a_sequence WHERE id = ?",
            (str(field_of_a_sequence),),
        ).fetchone()
        if row is None:
            message = f"no field of a sequence {field_of_a_sequence} exists"
            raise UnknownIdentifierError(message)
        found = self._find_field_of(
            SequenceId(UUID(str(row[0]))),
            ObservationFieldId(UUID(str(row[1]))),
            None if row[2] is None else TrackId(UUID(str(row[2]))),
        )
        return self._with_holders(found, every_row=every_row)

    def _with_holders(self, a_field: FieldOfASequence, *, every_row: bool) -> FieldOfASequence:
        # The acts of an expert read who answered the field, who holds it and who may read it, so
        # the service fills those parts when it reads the field for such an act (UC-16, UC-19).
        # A conversation is about the observation field of a sequence whatever the row of an
        # animal, so it counts the answers and the escalations of every row of the field (UC-45).
        connection = self._own.connection
        rows = [(str(a_field.id), a_field.state)]
        if every_row:
            rows = [
                (str(each[0]), FieldState(str(each[1])))
                for each in connection.execute(
                    "SELECT id, state FROM field_of_a_sequence WHERE sequence = ? AND field = ?"
                    " ORDER BY id",
                    (str(a_field.sequence), str(a_field.field)),
                )
            ]
        working = (AssignmentState.ISSUED.value, AssignmentState.BEING_WORKED.value)
        readers = connection.execute(
            "SELECT readers FROM observation_field WHERE id = ?", (str(a_field.field),)
        ).fetchone()
        # An answer that a coordinator discarded counts as no answer (D-521).
        answers = [
            (*each, state is FieldState.FINAL)
            for row, state in rows
            for each in connection.execute(
                "SELECT a.classified_by, a.flagged, a.locked, m.id IS NOT NULL FROM answer a"
                " JOIN observation o ON o.id = a.id"
                " LEFT JOIN assignment m ON m.id = a.assignment AND m.state IN (?, ?)"
                " WHERE o.field_of_a_sequence = ?"
                " AND a.id NOT IN (SELECT answer FROM discard_discarded_answers)",
                (*working, row),
            )
        ]
        # A doubt names a sequence and a field, and the review batch's holding names one row of
        # that field, so the holding covers every row of it, one for each animal (UC-16 V4). A
        # cancelled batch holds nothing, although its assignments close with their own records
        # (UC-19 E4).
        holds = connection.execute(
            "SELECT a.holder, h.id, h.period, h.review_batch FROM held_field h"
            " JOIN batch_assignment b ON b.batch = h.review_batch"
            " JOIN batch bt ON bt.id = b.batch"
            " JOIN assignment a ON a.id = b.id"
            " WHERE h.field_of_a_sequence IN (SELECT id FROM field_of_a_sequence"
            " WHERE sequence = ? AND field = ?) AND h.held = 1 AND a.state IN (?, ?)"
            " AND bt.state <> ? ORDER BY a.holder",
            (str(a_field.sequence), str(a_field.field), *working, BatchState.CANCELLED.value),
        ).fetchall()
        # An escalation holds a field until its holder escalates the field on (UC-19 main.2).
        escalated = [each for row, _ in rows for each in held_fields(connection, field=row)]

        def person(text: object) -> PersonId:
            return PersonId(UUID(str(text)))

        # The consensus rule judges each row of an animal on its own, so a person who flagged the
        # row of one animal reads the messages only once every row she flagged is Final, which is
        # also when open_reply opens her answer (UC-45 V3, D-717).
        flaggers = frozenset(person(each[0]) for each in answers if each[1])
        flagged_an_open_row = frozenset(
            person(each[0]) for each in answers if each[1] and not each[4]
        )

        return replace(
            a_field,
            holders=FieldHolders(
                readers=FieldReaders.EVERY_MEMBER
                if readers is None
                else FieldReaders(str(readers[0])),
                answerers=frozenset(person(each[0]) for each in answers),
                flaggers=flaggers,
                final_flaggers=flaggers - flagged_an_open_row,
                locked_by=frozenset(person(each[0]) for each in answers if each[2]),
                closed_answerers=frozenset(person(each[0]) for each in answers if not each[3]),
                review_holds=tuple(
                    (
                        person(who),
                        HeldField(
                            RecordId(UUID(str(first))),
                            BatchId(UUID(str(batch))),
                            a_field.sequence,
                            a_field.field,
                            _holding_period(str(period)),
                        ),
                    )
                    for who, first, period, batch in holds
                ),
                escalated_to=frozenset(
                    person(holder) for _, _, holder, state in escalated if state in working
                ),
            ),
        )

    def _field_on_the_animal(self, shown: FieldOfASequenceId) -> FieldOfASequenceId:
        """Give the field that holds the animal which a screen shows by another field.

        A screen that a person loaded before a match may still name the field of a track that
        joined another. The answers, the messages and the holdings of the animal lie on the field
        of the track that stays. Each operation on one field therefore asks here first, and it
        gives the same result from both screens (UC-37, UC-16 main.4).

        Args:
            shown: The field that the screen names.

        Returns:
            The field on which the animal counts, or the same field when its track joined no other.
        """
        counted_on, _ = field_counted_on(self._own.connection, shown)
        return counted_on

    def _find_assignments_holding_field(
        self, member: PersonId, field_of_a_sequence: FieldOfASequenceId
    ) -> set[BatchAssignment | Escalation]:
        """Read her assignments that hold the field, closed ones too.

        An assignment holds a field when its review batch holds a doubt on that sequence and
        field now, or when it is an escalation of that field. A closed assignment still names the
        field, which tells her act that her hold closed (UC-16 E8). A take whose record has not
        arrived holds nothing yet.

        Steps that call it: record_answer 5 and set_aside_field 2; and keep_partial_work, whose
        contract has no sequence diagram.

        Args:
            member: The expert or specialist.
            field_of_a_sequence: The field.

        Returns:
            Her review assignments and escalations that hold the field, in any state.
        """
        # PACHA may still take back a take whose record has not arrived, and an answer given
        # through such a take would never count (UC-01 E9). So she gives none through it.
        rows = self._own.connection.execute(
            "SELECT a.id, a.kind FROM assignment a WHERE a.holder = ? AND ("
            " EXISTS (SELECT 1 FROM batch_assignment b JOIN held_field h"
            "  ON h.review_batch = b.batch JOIN field_of_a_sequence held"
            "  ON held.id = h.field_of_a_sequence JOIN field_of_a_sequence asked"
            "  ON asked.sequence = held.sequence AND asked.field = held.field"
            "  WHERE b.id = a.id AND h.held = 1 AND asked.id = ?"
            "  AND json_extract(b.covered_sequences, '$.arrival') IS NOT NULL)"
            " OR EXISTS (SELECT 1 FROM escalation_escalated_fields e"
            "  WHERE e.escalation = a.id AND e.field_of_a_sequence = ?))",
            (str(member), str(field_of_a_sequence), str(field_of_a_sequence)),
        ).fetchall()
        found: set[BatchAssignment | Escalation] = set()
        for identifier, kind in rows:
            assignment = AssignmentId(UUID(str(identifier)))
            if AssignmentKind(str(kind)) is AssignmentKind.ESCALATION:
                found.add(self._find_escalation(assignment))
            else:
                found.add(self._find_assignment(assignment))
        return found

    def _find_escalation(self, assignment: AssignmentId) -> Escalation:
        """Read an escalation with the fields it was issued over and the ones handed on.

        Steps that call it: record_answer 5 and set_aside_field 2, through
        ``_find_assignments_holding_field``, and the three commands that close an assignment,
        through ``_find_assignment_to_close``.

        Args:
            assignment: The escalation's identifier.

        Returns:
            The escalation, with its state, the moments it was opened and completed, and the
            fields that its holder escalated on.

        Raises:
            UnknownIdentifierError: When the file holds no escalation of that identifier.
        """
        connection = self._own.connection
        row = connection.execute(
            "SELECT a.holder, a.assigned_by, a.issued_at, a.time_limit, a.opened_at,"
            " a.completed_at, a.state FROM assignment a JOIN escalation e ON e.id = a.id"
            " WHERE a.id = ?",
            (str(assignment),),
        ).fetchone()
        if row is None:
            message = f"no escalation {assignment} exists"
            raise UnknownIdentifierError(message)
        found = Escalation(
            assignment,
            PersonId(UUID(str(row[0]))),
            PersonId(UUID(str(row[1]))),
            dt.datetime.fromisoformat(str(row[2])),
            escalated_fields=frozenset(
                FieldOfASequenceId(UUID(each))
                for each in escalated_fields(connection, str(assignment))
            ),
            handed_on=frozenset(
                FieldOfASequenceId(UUID(each))
                for each in fields_handed_on(connection, str(assignment))
            ),
            time_limit=None if row[3] is None else dt.timedelta(microseconds=int(row[3])),
        )
        found.opened_at = None if row[4] is None else dt.datetime.fromisoformat(str(row[4]))
        found.completed_at = None if row[5] is None else dt.datetime.fromisoformat(str(row[5]))
        found.state = AssignmentState(str(row[6]))
        return found

    def _open_one_of(
        self,
        assignments: set[BatchAssignment | Escalation],
        field_of_a_sequence: FieldOfASequenceId,
    ) -> BatchAssignment | Escalation | None:
        """Pick the assignment through which she works the field, the earliest one still open.

        An assignment is open until a closing ends it: Complete still counts, since an answer that
        arrives after it counts too (UC-19 E7), as ``Assignment.is_open`` decides. An escalation
        whose holder escalated the field on is no longer a way to work it (UC-19 main.2).

        Steps that call it: record_answer 7 and set_aside_field 3; and keep_partial_work, whose
        contract has no sequence diagram.

        Args:
            assignments: Her assignments that hold the field.
            field_of_a_sequence: The field she works.

        Returns:
            The earliest that is not closed, or None when each one closed or handed the field on.
        """
        working = sorted(
            (
                each
                for each in assignments
                if each.is_open()
                and (not isinstance(each, Escalation) or each.holds(field_of_a_sequence))
            ),
            key=lambda each: (each.issued_at, str(each.id)),
        )
        return working[0] if working else None

    def _find_fields_by_id(
        self, fields_of_a_sequence: set[FieldOfASequenceId]
    ) -> set[FieldOfASequence]:
        """Read each field of a sequence that the identifiers name.

        Steps that call it: escalate_fields 2, open_field_answers 2 and list_escalation_candidates
        2.

        Args:
            fields_of_a_sequence: The identifiers.

        Returns:
            The fields, each with who holds, answered or locked it.

        Raises:
            UnknownIdentifierError: When the file lacks one of them, because the caller broke P2.
        """
        return {self._find_field(identifier) for identifier in fields_of_a_sequence}

    def _find_escalation_holding(
        self, specialist: PersonId, field_of_a_sequence: FieldOfASequenceId
    ) -> Escalation | None:
        """Read her escalation that is Issued or Being worked and still holds the field.

        Steps that call it: give_back_field 2.

        Args:
            specialist: The holder of the escalation.
            field_of_a_sequence: The field.

        Returns:
            The earliest such escalation, or None when none of hers holds the field any more,
            because it closed, she escalated the field on, or she gave it back.
        """
        rows = self._own.connection.execute(
            "SELECT a.id FROM assignment a JOIN escalation_escalated_fields e"
            " ON e.escalation = a.id WHERE a.holder = ? AND e.field_of_a_sequence = ?"
            " AND a.state IN (?, ?) ORDER BY a.issued_at, a.id",
            (
                str(specialist),
                str(field_of_a_sequence),
                AssignmentState.ISSUED.value,
                AssignmentState.BEING_WORKED.value,
            ),
        ).fetchall()
        for (identifier,) in rows:
            found = self._find_escalation(AssignmentId(UUID(str(identifier))))
            if found.holds(field_of_a_sequence):
                return found
        return None

    def _field_named_by_escalation(
        self, escalation: AssignmentId, held: FieldOfASequenceId
    ) -> FieldOfASequenceId:
        """Give the field that the record of an escalation names for one that it holds.

        After a match, an escalation holds the field of the track that stays, while its record may
        name the field of the joined track. An act that follows from the escalation names the same
        field as its record, so both go back together when the tracks part (UC-37 main.1).

        Args:
            escalation: The escalation.
            held: A field that it holds.

        Returns:
            The field that its record names, which is the same field when no match moved it.
        """
        (named,) = self._own.connection.execute(
            "SELECT COALESCE(named_field, field_of_a_sequence) FROM escalation_escalated_fields"
            " WHERE escalation = ? AND field_of_a_sequence = ?",
            (str(escalation), str(held)),
        ).fetchone()
        return FieldOfASequenceId(UUID(str(named)))

    def _message_counts(self, message: MessageId) -> bool:
        """Tell whether the arrival check lets a message count, as far as this computer knows.

        A message that arrived after its author's right to write it ended stays out of the
        conversation (UC-45 E2.1, D-370), and its erasure must keep it out.
        """
        (counted,) = self._own.connection.execute(
            "SELECT counted FROM message WHERE id = ?", (str(message),)
        ).fetchone()
        return bool(counted)

    def _find_message(self, message: MessageId) -> Message:
        """Read a message as the module's file holds it, an erased one without its text.

        Steps that call it: erase_message_text 2.

        Args:
            message: The message.

        Returns:
            The message.

        Raises:
            UnknownIdentifierError: When the file holds no such message, because the caller broke
                P2.
        """
        row = self._own.connection.execute(
            "SELECT m.text, m.written_at, m.author_role, m.instant, m.erased, m.sequence,"
            " m.author, m.addressed_to, m.points_to, m.field_of_a_sequence, m.flagged_answer,"
            " m.replies_to, m.escalation, f.field FROM message m"
            " LEFT JOIN field_of_a_sequence f ON f.id = m.field_of_a_sequence WHERE m.id = ?",
            (str(message),),
        ).fetchone()
        if row is None:
            text = f"no message {message} exists"
            raise UnknownIdentifierError(text)
        return Message(
            id=message,
            text=None if row[0] is None else str(row[0]),
            written_at=dt.datetime.fromisoformat(str(row[1])),
            author_role=Role(str(row[2])),
            instant=None if row[3] is None else dt.timedelta(microseconds=int(row[3])),
            erased=bool(row[4]),
            sequence=SequenceId(UUID(str(row[5]))),
            author=PersonId(UUID(str(row[6]))),
            addressed_to=None if row[7] is None else PersonId(UUID(str(row[7]))),
            points_to=None if row[8] is None else MediaId(UUID(str(row[8]))),
            field_of_a_sequence=FieldOfASequenceId(UUID(str(row[9]))),
            field=None if row[13] is None else ObservationFieldId(UUID(str(row[13]))),
            flagged_answer=None if row[10] is None else ObservationId(UUID(str(row[10]))),
            replies_to=None if row[11] is None else MessageId(UUID(str(row[11]))),
            escalation=None if row[12] is None else AssignmentId(UUID(str(row[12]))),
        )

    def _field_named_by(self, message: MessageId) -> FieldOfASequenceId:
        """Read the field that the record of a message names, whichever field it counts on now.

        Args:
            message: The message, which ``_find_message`` found before.

        Returns:
            The field.
        """
        ((named,),) = self._own.connection.execute(
            "SELECT COALESCE(named_field, field_of_a_sequence) FROM message WHERE id = ?",
            (str(message),),
        ).fetchall()
        return FieldOfASequenceId(UUID(str(named)))

    def _find_field_of_the_conversation(
        self, sequence: SequenceId, field: ObservationFieldId, reply_to: MessageId | None = None
    ) -> FieldOfASequence:
        """Read the row of the field that a message, or a coordinator's choice, concerns.

        The conversation names an observation field, and a field answered per animal has one row
        for each track, so the contract's «any row» needs a rule. A reply takes the row of the
        message it answers (I-33). Any other message takes the row that arrived first, so the
        messages and the choices about one field meet at one row: a row with a later stamp never
        takes its place (UC-52 V7). Of the rows with one stamp, the row of the whole sequence comes
        first, then the lowest identifier. A row that waits serves only while none arrived. The row
        of a track that joined another never serves, since its answers count elsewhere (D-1114). The
        field comes with the people who hold or answered it on every row, since the conversation
        is about the observation field and no one animal.

        Steps that call it: write_message 2, open_field_messages 2 and the queries that name a
        field of a conversation, so that get_conversation judges a field by this same row.

        Args:
            sequence: The sequence.
            field: The observation field.
            reply_to: The message that a reply answers, or None.

        Returns:
            The field of the sequence.

        Raises:
            InvalidInputError: When the message answered concerns another field or another
                sequence, because the caller broke P3.
            UnknownIdentifierError: When the sequence has no field of it, because the caller
                broke P2.
        """
        if reply_to is not None:
            row = self._find_field(self._find_message(reply_to).field_of_a_sequence, every_row=True)
            if row.sequence != sequence or row.field != field:
                text = (
                    f"a reply takes the field of message {reply_to}, which belongs to another"
                    " sequence or another observation field"
                )
                raise InvalidInputError(_DRAFT_INPUT, text)
            return row
        found = self._own.connection.execute(
            "SELECT f.id FROM field_of_a_sequence f"  # noqa: S608  # nosec B608  # Fixed text, no value.
            f" WHERE f.sequence = ? AND f.field = ? AND {joined_no_other('f')}"
            " ORDER BY f.arrived_at IS NULL, f.arrived_at, f.track IS NOT NULL, f.id LIMIT 1",
            (str(sequence), str(field)),
        ).fetchone()
        if found is None:
            text = f"sequence {sequence} has no field {field}"
            raise UnknownIdentifierError(text)
        return self._find_field(FieldOfASequenceId(UUID(str(found[0]))), every_row=True)

    def _refuse_foreign_medium(self, draft: MessageDraft) -> None:
        """Refuse a message that cites a medium that the sequence does not hold.

        The design also asks that a cited moment lie within the clip, and no view of Media gives a
        clip's length yet, so the check keeps to the medium; the screen reads the moment's
        limits from the list of the sequence's media (UC-45 E4.1). The check stands in for P4 of
        write_message, which the internal sequence diagram does not draw.

        Args:
            draft: The message that she wrote.

        Raises:
            InvalidInputError: When the cited medium is no medium of the sequence, because the
                caller broke P4.
        """
        if draft.reference is None:
            return
        held = self._need(self._media, "media").media_order(draft.sequence)
        if draft.reference.medium not in held:
            text = f"medium {draft.reference.medium} is no medium of sequence {draft.sequence}"
            raise InvalidInputError(_DRAFT_INPUT, text)

    def _find_unopened_replies(
        self, annotator: PersonId, sequence: SequenceId
    ) -> list[domain.Answer]:
        """Read her flagged answers on the sequence whose reply she has not opened.

        An answer qualifies when it is Current and no coordinator discarded it, its field is Final
        and the observation field holds a message in the sequence, on any row of it, that is no
        flag's doubt and no escalation's and that counts (UC-45 V3.1, E2, E5). Every other row
        that she flagged on the observation field must be Final too, which is when she may read
        the reply (D-717). A field that became Final without a reply qualifies nothing.

        Steps that call it: open_reply 2.

        Args:
            annotator: The annotator.
            sequence: The sequence.

        Returns:
            Those answers, the earliest written first.
        """
        # The query repeats her person, the sequence and the removals, which _read_her_answers
        # applies too. The copies change no result: they narrow the fields that _read_her_answers
        # reads to those where she has an answer to open. A field answered per animal has one row
        # for each animal, and a message that answers no one meets only one of them, so the query
        # looks for the message on every row of the field (UC-45 V3.1). She opens the reply only
        # when every row she flagged is Final, as the reading barrier asks (D-717).
        rows = self._own.connection.execute(
            "SELECT a.id, f.field FROM answer a JOIN observation o ON o.id = a.id"
            " JOIN field_of_a_sequence f ON f.id = o.field_of_a_sequence"
            " WHERE a.classified_by = ? AND o.sequence = ? AND a.flagged = 1"
            " AND a.reply_opened_at IS NULL AND a.state = ? AND f.state = ?"
            " AND a.id NOT IN (SELECT removed FROM removal_record)"
            " AND a.id NOT IN (SELECT answer FROM discard_discarded_answers)"
            " AND NOT EXISTS (SELECT 1 FROM answer other JOIN observation o2 ON o2.id = other.id"
            " JOIN field_of_a_sequence f2 ON f2.id = o2.field_of_a_sequence"
            " WHERE other.classified_by = a.classified_by AND other.flagged = 1"
            " AND f2.sequence = f.sequence AND f2.field = f.field AND f2.state <> ?"
            " AND other.id NOT IN (SELECT answer FROM discard_discarded_answers))"
            " AND EXISTS (SELECT 1 FROM message m JOIN field_of_a_sequence about"
            " ON about.id = m.field_of_a_sequence"
            " WHERE about.sequence = f.sequence AND about.field = f.field"
            " AND m.flagged_answer IS NULL AND m.escalation IS NULL AND m.counted = 1)",
            (
                str(annotator),
                str(sequence),
                AnswerState.CURRENT.value,
                FieldState.FINAL.value,
                FieldState.FINAL.value,
            ),
        ).fetchall()
        wanted = {str(row[0]): ObservationFieldId(UUID(str(row[1]))) for row in rows}
        found = [
            each.answer
            for field in set(wanted.values())
            for each in self._read_her_answers(annotator, sequence, field)
            if str(each.answer.id) in wanted
        ]
        return sorted(found, key=lambda each: (each.classification_timestamp, str(each.id)))

    def _find_disagreeing_fields(
        self,
        scope_sequences: list[SequenceId],
        field: ObservationFieldId,
        taxon_rank: TaxonRank | None,
        coordinator: PersonId,
    ) -> set[FieldOfASequence]:
        """Find the fields of one observation field where people disagree and she has not shown.

        Two people disagree when the current answers of annotation batches that count differ on
        the field, at the asked rank for a species (UC-09 V3.3).

        Steps that call it: open_field_disagreements 3.

        Args:
            scope_sequences: The sequences of the scope.
            field: The observation field.
            taxon_rank: The rank at which two species answers agree; None means the species.
            coordinator: The coordinator who asks.

        Returns:
            The fields of a sequence, one for each sequence and animal.
        """
        found = disagreeing_fields(
            self._own.connection, scope_sequences, field, taxon_rank, coordinator
        )
        return self._find_fields_by_id(set(found))

    def _find_counted_answers_in_role(
        self, person: PersonId, role: Role
    ) -> frozenset[ObservationId]:
        """Read the answers that the person gave in the role and that still count.

        Steps that call it: exclude_person_answers 2. A discard names its answers by identifier
        and reads nothing else of them, so this reads no more than the identifiers, where
        ``_find_answers_in_role`` gives whole answers to the queries that need them.

        Args:
            person: The person who gave the answers.
            role: The role she gave them in, which each answer keeps as its author's role.

        Returns:
            The identifiers of her counted answers in that role, deleted ones left out.
        """
        rows = self._own.connection.execute(
            "SELECT a.id FROM answer a WHERE a.classified_by = ? AND a.author_role = ?"
            " AND a.counted = 1 AND a.id NOT IN (SELECT removed FROM removal_record)",
            (str(person), role.value),
        ).fetchall()
        return frozenset(ObservationId(UUID(str(row[0]))) for row in rows)

    def _refuse_while_an_answer_holds_people(self, sequence: SequenceId) -> None:
        # A current answer that holds a person or a vehicle keeps the mark, so a coordinator lifts
        # it only after that answer changed (UC-11 V5.2, X1).
        found = self._find_answer_holding_people(sequence)
        if found is not None:
            message = f"answer {found.answer} still holds a person or a vehicle, so the mark stays"
            raise AnswerHoldsPersonOrVehicle(message)

    def _find_answer_holding_people(self, sequence: SequenceId) -> _AnswerHoldingPeople | None:
        """Read the current answer that holds a person or a vehicle on the sequence, if any.

        An answer holds one when it names a value of a person or a vehicle, when it drew a box on a
        drawn track of one, or when it set a mark: a box of a person that record_answer places
        leaves its track an animal, and its mark is the trace that it shows a person (UC-16 V8.2).
        A track that the detector found holds nothing by itself, since a lift exists to override a
        program's proposal (D-966).

        Args:
            sequence: The sequence.

        Returns:
            The answer, its author, the time she gave it and the name of what it holds, or None
            when no answer holds one.
        """
        found = self._own.connection.execute(
            "SELECT a.id, a.classified_by, o.classification_timestamp,"
            " COALESCE((SELECT json_extract(w.name, '$.original') FROM observation_values v"
            "  JOIN field_value w ON w.id = v.field_value WHERE v.observation = a.id"
            "  AND w.camtrap_term IN (SELECT value FROM json_each(?1)) ORDER BY w.id LIMIT 1),"
            "  (SELECT t.kind FROM bounding_box b JOIN track t ON t.id = b.track"
            "   WHERE b.observation = a.id AND t.kind IN (SELECT value FROM json_each(?4))"
            "   ORDER BY b.id LIMIT 1), ?5)"
            " FROM answer a JOIN observation o ON o.id = a.id"
            " WHERE o.sequence = ?2 AND a.state = ?3 AND a.id NOT IN"
            " (SELECT removed FROM removal_record) AND ("
            # A value of a person or a vehicle.
            " EXISTS (SELECT 1 FROM observation_values v JOIN field_value w"
            " ON w.id = v.field_value"
            " WHERE v.observation = a.id AND w.camtrap_term IN (SELECT value FROM json_each(?1)))"
            # A box that the answer drew on a track of a person or a vehicle.
            " OR EXISTS (SELECT 1 FROM bounding_box b JOIN track t ON t.id = b.track"
            " WHERE b.observation = a.id AND b.id NOT IN (SELECT removed FROM removal_record)"
            " AND t.origin = ?6 AND t.kind IN (SELECT value FROM json_each(?4)))"
            # A mark that the answer set, which is how its box of a person leaves a trace.
            " OR EXISTS (SELECT 1 FROM not_public_mark m WHERE m.set_by = a.id))"
            " ORDER BY a.id LIMIT 1",
            (
                json.dumps(sorted(PEOPLE_TERMS)),
                str(sequence),
                AnswerState.CURRENT.value,
                json.dumps(sorted((TrackKind.PERSON.value, TrackKind.VEHICLE.value))),
                TrackKind.PERSON.value,
                TrackOrigin.DRAWN.value,
            ),
        ).fetchone()
        if found is None:
            return None
        return _AnswerHoldingPeople(
            answer=ObservationId(UUID(str(found[0]))),
            author=PersonId(UUID(str(found[1]))),
            given_at=dt.datetime.fromisoformat(str(found[2])),
            value=str(found[3]),
        )

    def _need_track_row(self, sequence: SequenceId, track: TrackId) -> None:
        # The screen offers only the tracks of the sequence, so a missing one breaks P3.
        found = self._own.connection.execute(
            "SELECT 1 FROM track WHERE id = ? AND sequence = ?"
            " AND id NOT IN (SELECT removed FROM removal_record)",
            (str(track), str(sequence)),
        ).fetchone()
        if found is None:
            message = f"track {track} is no track of sequence {sequence}"
            raise UnknownIdentifierError(message)

    def _need_individual_row(self, individual: IndividualId) -> None:
        # The screen offers only the individuals of the catalogue, so a missing one breaks P2.
        found = self._own.connection.execute(
            "SELECT 1 FROM individual WHERE id = ?", (str(individual),)
        ).fetchone()
        if found is None:
            message = f"the individual {individual} is not in the catalogue"
            raise UnknownIdentifierError(message)

    def _need_listed_species(self, species: SpeciesId) -> None:
        # The catalogue's screens offer only the species that the organisation tells apart
        # (D-284), so any other species breaks their precondition.
        if not self._individual_reads().identified_individually(species):
            message = f"the species {species} is not identified individually"
            raise UnknownIdentifierError(message)

    def _individual_view(self, individual: IndividualId) -> IndividualView:
        reads = CatalogueReads(self._own.connection)
        row = reads.individual(individual)
        # A proposal with no code is not yet in the catalogue (UC-48 V1).
        if row is None or row.code is None:
            message = f"the individual {individual} is not in the catalogue"
            raise UnknownIdentifierError(message)
        return IndividualView(
            individual=individual,
            species=row.species,
            code=row.code,
            characteristics=row.characteristics,
            description=row.description,
            photos=self._photo_views(reads.photos(individual)),
            version=row.version,
        )

    def _photo_views(self, photos: Sequence[PhotoRow]) -> tuple[PhotoView, ...]:
        # Media keeps the state of each file, which this module reads through its view (D-1038).
        # The mark «not public» is Annotation's own (D-352).
        media = self._need(self._media, "the media view")
        marked = ReviewReads(self._own.connection).not_public_media(p.medium for p in photos)
        return tuple(
            PhotoView(
                medium=photo.medium,
                flank=photo.flank,
                best=photo.best,
                file_public=photo.medium not in marked,
                file_state=media.file_state(photo.medium),
                erase_reason=media.erase_reason(photo.medium),
            )
            for photo in photos
        )

    def _individual_reads(self) -> IndividualReads:
        # A new reader for each query or act, with the experts that the subscriber reads (D-273).
        return IndividualReads(self._own.connection, self._experts)

    def _detail_of(
        self, expert: PersonId, individual: IndividualId, individual_reads: IndividualReads
    ) -> IndividualDetail:
        view = self._individual_view(individual)
        roles = self._need(self._people, "the people view").get_person(expert).roles_in_force
        return IndividualDetail(
            view=view,
            sightings=self._sighting_views(individual_reads.sighting_tracks(individual)),
            sequences_with_pending_answers=individual_reads.pending_sequences(individual),
            flanks_without_photo=catalogue_rules.flanks_without_photo(
                ((photo.flank, photo.file_state) for photo in view.photos),
                coordinator=Role.COORDINATOR in roles,
            ),
        )

    def _sighting_views(
        self, tracks: Sequence[tuple[TrackId, SequenceId]]
    ) -> tuple[SightingView, ...]:
        # A sighting shows its place as the station's code and its height band, never as
        # coordinates, a locality's name or a habitat (UC-49 main-retrieve.2, D-874).
        if not tracks:
            return ()
        media = self._need(self._media, "the media view")
        consult = self._need(self._consult, "the reads of Consult sequences")
        described = consult.describe({sequence for _, sequence in tracks})
        sightings: list[SightingView] = []
        for track, sequence in tracks:
            found = described[sequence]
            # A medium that shows no status is whole and lies in this computer's store, so the
            # screen names every other one while the cloud store is out of reach (UC-49 E6).
            here = {each.medium for each in media.summaries(sequence) if each.status is None}
            sightings.append(
                SightingView(
                    track=track,
                    station=self._reads.station_code_of(found.deployment),
                    height_band=self._reads.height_band_of(found.deployment),
                    seen_at=found.captured_at,
                    media=tuple(
                        SightingMedium(
                            medium=each.medium,
                            file_state=each.state,
                            erase_reason=each.erase_reason
                            if each.state is FileState.ERASED
                            else None,
                            on_this_computer=each.medium in here,
                        )
                        for each in found.media
                    ),
                )
            )
        return tuple(sorted(sightings, key=lambda s: (s.seen_at, str(s.track))))

    def _file_state_of(self, medium: MediaId) -> FileState:
        # Media keeps the state of each file, which this module reads through its view (D-1038).
        # A reference photo brought from outside lies in no sequence (UC-49 main-create.2).
        return self._need(self._media, "the media view").file_state(medium)

    def _lift_record(
        self, lifted: NotPublicMark, coordinator: PersonId, made_at: dt.datetime
    ) -> Record:
        # The lift is a new record of the mark's type that supersedes the record that set the
        # mark, which stays as it was in the history (D-265, D-580, D-966).
        return Record(
            identifier=RecordId(new_record_id(made_at)),
            type=lifted.record_type,
            version=1,
            author=coordinator,
            key=self._key,
            time=made_at,
            superseded_record=RecordId(lifted.id),
            body=lifted.body(),
        )

    def _find_current_answers(
        self, annotator: PersonId, sequence: SequenceId
    ) -> set[domain.Answer]:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: get_current_answer 2.
        """
        raise NotImplementedError

    def _check_rules(self, sequence: SequenceId, answer: SequenceAnswer) -> list[RuleViolation]:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: list_rule_violations 2.
        """
        raise NotImplementedError

    def _plan_partition(self, request: PartitionRequest) -> PartitionProposal:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: get_partition_proposal 2.
        """
        raise NotImplementedError

    def _adjust_proposal(
        self, proposal: PartitionProposal, adjustment: ProposalAdjustment
    ) -> PartitionProposal:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: get_adjusted_proposal 2.
        """
        raise NotImplementedError

    def _count_scope_fields(self, scope: PartitionScope) -> int:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: get_batch_size_range 3.
        """
        raise NotImplementedError

    def _find_held_memberships(self, request: PartitionRequest) -> set[BatchMembership]:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: get_held_sequences 2.
        """
        raise NotImplementedError

    def _find_last_partition_size(self, coordinator: PersonId, kind: BatchKind) -> int:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: get_last_batch_size 2.
        """
        raise NotImplementedError

    def _find_blocking_lock(self, coordinator: PersonId, scope: PartitionScope) -> PartitionLock:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: get_lock_conflict 2.
        """
        raise NotImplementedError

    def _group_left_out(self, request: PartitionRequest) -> list[LeftOutGroup]:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: list_left_out_groups 2.
        """
        raise NotImplementedError

    def _find_batches_made_under(self, lock: PartitionLockId) -> list[BatchId]:
        """Find the batches that the acceptance under a lock made.

        A batch row names the lock whose acceptance made it, so two acceptances in the same
        millisecond list only their own batches (the planner's ruling of 19 November 2026
        under D-1114). A batch whose record did not count has no row, so none shows (D-370).

        Called by list_created_batches, and by get_partition_result for the batches of its lock in
        place of _find_act_result, so that no second reading of a lock's batches exists.

        Args:
            lock: The lock that the acceptance ended.

        Returns:
            The identifiers of the batches, in the order of their codes.
        """
        rows = self._own.connection.execute(
            "SELECT id FROM batch WHERE partition_lock = ? ORDER BY code, id", (str(lock),)
        ).fetchall()
        return [BatchId(UUID(row[0])) for row in rows]

    def _preview_change(self, change: BatchChange) -> list[Batch]:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: list_batches_after_change 2.
        """
        raise NotImplementedError

    def _find_act_result(self, coordinator: PersonId, batch: BatchId) -> BatchChangeResult:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: get_batch_change_result 2 and get_partition_result 2.
        """
        raise NotImplementedError

    def _find_reopened_fields(self) -> set[FieldOfASequence]:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: get_reopened_fields_reminder 2.
        """
        raise NotImplementedError

    def _find_batches_waiting_for_people(self) -> set[Batch]:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: list_batches_to_distribute 2.
        """
        raise NotImplementedError

    def _find_open_batches(self) -> set[Batch]:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: list_batch_needs 2.
        """
        raise NotImplementedError

    def _count_open_load(self, person: PersonId) -> int:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: list_assignable_people 3.
        """
        raise NotImplementedError

    def _check_namings(self, namings: set[BatchNaming]) -> list[RefusedPerson]:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: list_refused_people 2.
        """
        raise NotImplementedError

    def _find_assignments_of(self, batches: set[BatchId]) -> set[BatchAssignment]:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: list_issued_assignments 2.
        """
        raise NotImplementedError

    def _find_silent_assignments(self, notice_days: int) -> set[BatchAssignment]:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: list_silent_assignments 2.
        """
        raise NotImplementedError

    def _find_batches_with_open_fields(self) -> set[AnnotationBatch]:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: list_batches_with_open_fields 2.
        """
        raise NotImplementedError

    def _find_held_assignments(
        self, member: PersonId, assignment: AssignmentId | None
    ) -> set[Assignment]:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: get_next_doubtful_field 2 and get_next_blank 2.
        """
        raise NotImplementedError

    def _find_latest_escalation(
        self, member: PersonId, fields_of_a_sequence: set[FieldOfASequenceId]
    ) -> Escalation | None:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: get_escalation_outcome 2.
        """
        raise NotImplementedError

    def _find_unannotated_sequences(self, scope: PrioritisationScope) -> set[SequenceId]:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: get_sequence_ranking 3.
        """
        raise NotImplementedError

    def _find_holders(self, sequences: set[SequenceId]) -> list[HeldSequence]:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: list_held_sequences 2.
        """
        return prioritising.held_among(self._own.connection, sorted(sequences, key=str))

    def _find_latest_set(self, expert: PersonId) -> PrioritisedSet:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: get_latest_prioritised_set 2.
        """
        latest = prioritising.latest_set(self._own.connection, expert)
        if latest is None:
            message = "she has released no set that waits to be cut"
            raise InvalidInputError(_EXPERT_INPUT, message)
        return latest

    def _ready_replies(self) -> list[ReadyReply]:
        """Give the short replies that a person may start from and edit (UC-45 V6).

        Steps that call it: list_ready_replies 2.
        """
        return [ReadyReply(text=text) for text in _READY_REPLIES]

    def _find_answers_of_sequence(self, sequence: SequenceId) -> set[domain.Answer]:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: get_answer_holding_person_or_vehicle 3.
        """
        raise NotImplementedError

    def _find_answers_of(
        self, person: PersonId, assignment: AssignmentId | None
    ) -> set[domain.Answer]:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: list_person_answers 2.
        """
        raise NotImplementedError

    def _find_individual_field(self, track: TrackId) -> FieldOfASequence:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: get_field_standing 2.
        """
        raise NotImplementedError

    def _find_answers_naming_individual(
        self, member: PersonId, individual: IndividualId
    ) -> set[domain.Answer]:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: get_track_answered_with_individual 2.
        """
        raise NotImplementedError

    def _find_matching_assignments(
        self,
        filter: AssignmentFilter,  # noqa: A002  # pylint: disable=redefined-builtin  # The class diagram fixes this method's parameters.
    ) -> set[Assignment]:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: list_assignments 2.
        """
        raise NotImplementedError

    def _find_matching_batches(
        self,
        filter: AssignmentFilter,  # noqa: A002  # pylint: disable=redefined-builtin  # The class diagram fixes this method's parameters.
    ) -> set[Batch]:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: list_batch_histories 2.
        """
        raise NotImplementedError

    def _find_observation_fields(self) -> tuple[ObservationField, ...]:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: list_askable_fields 2 and list_observation_fields 2.
        """
        return FieldReads(self._own.connection).all_fields()

    def _find_holder(
        self, name: MultilingualText, field: ObservationFieldId | None
    ) -> ObservationField | None:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: create_observation_field 3, update_observation_field 3 and
        get_name_holder 2.
        """
        # The name counts in any of its languages and whatever its capitals, and a retired field
        # keeps its row, so it holds its name too (UC-43 E1, I-72, D-806).
        return FieldReads(self._own.connection).find_holder(name, field)

    def _find_individual_observation_field(self) -> ObservationField | None:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: create_observation_field 4.
        """
        return FieldReads(self._own.connection).find_individual()

    def _rule_in_force_of(self, organisation: OrganisationId) -> RecordId:
        # The setting of a new number field names the version in force by its identifier, since
        # NumberFieldSetting's record carries only that link to its rule (A238).
        return self._find_rule_in_force(organisation).id

    def _check_preview(
        self, organisation: OrganisationId, rule: ConsensusRule, preview: CalibrationPreview
    ) -> LearnedCalibration:
        # The checks of accept_calibration, in its contract's order: the rule, the answers, the
        # other calibration (X1 to X3).
        if rule.get_number() != preview.rule_version:
            message = (
                f"version {rule.number} of the rule is in force, and the calibration was computed"
                f" under version {preview.rule_version}"
            )
            raise RuleChangedDuringReview(message)
        connection = self._own.connection
        learned = CheckedAnswers(connection).learn(organisation, rule.values)
        reads = CalibrationReads(connection)
        arrived = reads.answers_since(organisation, computed_at(preview.calibration))
        if arrived:
            message = f"{arrived} answers arrived since the values were computed"
            raise AnswersChangedSincePreview(message)
        if not _same_figures(learned, preview):
            message = "the checked answers on this computer now give other values than the preview"
            raise AnswersChangedSincePreview(message)
        counted = reads.counted(organisation)
        if (None if counted is None else counted[0]) != preview.replaces:
            message = f"calibration {counted} counts now, and hers replaces {preview.replaces}"
            raise AnotherCalibrationArrived(message)
        return learned

    def _find_rule_in_force(self, organisation: OrganisationId) -> ConsensusRule:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: create_observation_field 6, split_value 6, merge_values 6,
        restrict_observation_field 6, accept_calibration 2, decline_calibration 2,
        return_to_calibration 2, update_consensus_rule 3 and 8 more.

        Args:
            organisation: The organisation whose rule is read.

        Returns:
            The version in force on this computer, with every setting it gives.

        Raises:
            UnknownIdentifierError: The file holds no rule of the organisation, since its
                founding record has not reached this computer (D-1098).
        """
        rule = RuleReads(self._own.connection).in_force(organisation)
        if rule is None:
            message = f"the organisation {organisation} has no consensus rule in force"
            raise UnknownIdentifierError(message)
        return rule

    def _find_missing_column(self, table: ValueTable, field: ObservationField) -> Part | None:
        """Find the part that no heading of the table names, reading nothing but the table.

        Steps that call it: add_field_values 4.

        Args:
            table: The table that the screen read from the file.
            field: The field that takes the values.

        Returns:
            The part that no heading of the table names, or None when the table has what the
            field's kind needs (UC-43 E7).
        """
        return missing_column(table, field.kind)

    def _find_free_rows(self, table: ValueTable, field: ObservationField) -> TableRows:
        """Sort the rows of the table into those the field takes and those it refuses.

        The sort reads the names that this computer's rows show. The diagram's query returns the
        free rows. It returns the refused rows with them, since the screen names each one that
        PACHA refused (UC-43 E1.2).

        Steps that call it: add_field_values 5.

        Args:
            table: The table that the screen read from the file.
            field: The field that takes the values.

        Returns:
            The rows that the field takes and the rows that it refuses, each in the table's order.
        """
        reads = FieldReads(self._own.connection)
        return sort_rows(
            read_rows(table),
            kind=field.kind,
            value_names=[each.name for each in field.values],
            field_names=reads.field_names(excluding=field.id),
            species=reads.species_names() if field.kind is FieldKind.SPECIES else (),
        )

    def _find_unlisted_groups(
        self, rows: Iterable[ValueDraft], organisation: OrganisationId
    ) -> list[GroupName]:
        """Find the classes, orders and families that the rows name and the species list lacks.

        The diagram's query is ``find_unlisted_families``. The groups of D-768 are the class, the
        order and the family, so it covers the three ranks.

        Steps that call it: add_field_values 6.

        Args:
            rows: The values to add.
            organisation: The organisation whose species list is read.

        Returns:
            Each class, order and family that the rows name and the list lacks, once.
        """
        return unlisted_groups(rows, FieldReads(self._own.connection).listed_groups(organisation))

    def _plan_groups(
        self,
        rows: Iterable[ValueDraft],
        kind: FieldKind,
        organisation: OrganisationId,
        made_at: dt.datetime,
    ) -> tuple[list[TaxonomicGroup], dict[GroupKey, TaxonomicGroupId]]:
        """Plan the groups that a table of the species field adds and the groups its species join.

        Only the species list has groups: a list field's table that has a column of families
        writes no group (Q11 of add_field_values, UC-43 V2, D-768).

        Args:
            rows: The values to add.
            kind: The kind of the field that takes them.
            organisation: The organisation whose species list is read.
            made_at: The trusted time of the act, which starts each new group's identifier (D-580).

        Returns:
            The new groups, and the identifier of each group that a species may join, the groups
            that the list holds and the new ones, each by its rank and its compared name.
        """
        if kind is not FieldKind.SPECIES:
            return [], {}
        new = [
            TaxonomicGroup.create(group.name, group.rank, organisation, made_at=made_at)
            for group in self._find_unlisted_groups(rows, organisation)
        ]
        held = FieldReads(self._own.connection).listed_groups(organisation)
        return new, {
            **held,
            **{(group.rank, normal_wording(group.name)): group.id for group in new},
        }

    def _replace_values(
        self,
        member: PersonId,
        field: ObservationFieldId,
        replaced: set[FieldValueId],
        drafts: list[ValueDraft],
        *,
        exempt: Collection[FieldValueId],
    ) -> None:
        """Retire the values of a merge or a split and add the values that replace them.

        The two acts differ only in which names the new values may take, so one sequence serves
        both: the new values, the retirements that name them and, for the species field, the
        settings that the new species take from what they replace (UC-43 V3).

        Args:
            member: The expert or coordinator who merges or splits.
            field: The field that holds the values.
            replaced: The values to retire.
            drafts: The new values.
            exempt: The values whose names the new values may take; those that a merge joins.
        """
        a_field = self._find_observation_field(field)
        reads = FieldReads(self._own.connection)
        refuse_replacing(a_field, replaced, drafts, exempt=exempt, reads=reads)
        the_organisation = self._need(self._people, "the people view").organisation_of(member)
        now = self._clock.now()
        # Only the groups that the species list holds are joined: a merge or a split writes no
        # group, as the sequence diagrams show (UC-43 V3, D-768).
        is_species = a_field.kind is FieldKind.SPECIES
        values = a_field.add_values(
            drafts,
            added_at=now,
            first_position=len(a_field.values),
            groups=reads.listed_groups(the_organisation) if is_species else {},
        )
        records = [
            *(self._version_record(each, member, now) for each in values),
            *(
                self._version_record(each, member, now)
                for each in a_field.retire_values(replaced, values, made_at=now)
            ),
        ]
        if is_species:
            a_rule = self._find_rule_in_force(the_organisation)
            records.extend(
                self._own_record(each, member, now)
                for each in a_rule.add_species_settings(values, replaced, made_at=now)
            )
        self._outbox.append(*records)
        self._last_changes[(member, field)] = ValueChange(
            replaced_values=frozenset(replaced),
            replacing_values=frozenset(each.id for each in values),
        )

    def _find_held_names(self, names: set[str], field: ObservationFieldId) -> set[str]:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: split_value 3 and merge_values 3.
        """
        raise NotImplementedError

    def _find_species(self, species: SpeciesId) -> Species:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: create_individual 2, create_characteristic 2, record_individual_answer
        10, get_species_threat 2 and list_species_list_ranks 2.
        """
        raise NotImplementedError

    def _refuse_unreadable(self, photos: tuple[PhotoUpload, ...]) -> None:
        # The check precedes the first record of the act, because a record once written cannot
        # be taken back, so a photo that does not open saves nothing (UC-49 E5, E7).
        if not photos:
            return
        if self._photo_files is None:
            message = "no adapter opens the photo files"
            raise NotImplementedError(message)
        for upload in photos:
            if not self._photo_files.opens_as_image(upload.file):
                raise PhotoUnreadable(upload.file)

    def _find_individual_by_code(self, species: SpeciesId, code: str) -> Individual | None:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: create_individual 3, get_individual_by_code 2 and get_code_proposal 2.
        """
        # Two individuals of one organisation never share a code, in any species, so the class
        # diagram's species does not narrow the search (I-16, X1 of create_individual). Every
        # row keeps its code, a merged or a deleted individual's too (UC-49 E1).
        del species
        row = self._own.connection.execute(
            "SELECT id FROM individual WHERE code = ?", (code,)
        ).fetchone()
        return None if row is None else self._find_individual(IndividualId(UUID(str(row[0]))))

    def _find_individual(
        self, individual: IndividualId, individual_reads: IndividualReads | None = None
    ) -> Individual:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: update_individual 2, delete_individual 2, merge_individuals 2,
        merge_individuals 3, record_individual_answer 3, get_individual 2, get_individual_detail 2,
        get_individual_removal 2 and 5 more. A query that finds two individuals passes one reader
        to both calls, so it judges a waiting undoing once (QA-6).
        """
        connection = self._own.connection
        row = connection.execute(
            "SELECT species, code, description, deleted_at, state, version, record"
            " FROM individual WHERE id = ?",
            (str(individual),),
        ).fetchone()
        if row is None:
            # The caller owns P2: she chose an individual of the catalogue, so the local API
            # answers a missing one with 404.
            message = f"the individual {individual} is not in the catalogue"
            raise UnknownIdentifierError(message)
        species, code, description, deleted_at, state, version, record = row
        sighted = (individual_reads or self._individual_reads()).sighting_tracks(individual)
        an_individual = Individual(
            id=individual,
            species=SpeciesId(UUID(str(species))),
            code=None if code is None else str(code),
            description=None if description is None else str(description),
            characteristics=frozenset(
                CharacteristicId(UUID(str(found[0])))
                for found in connection.execute(
                    "SELECT characteristic FROM individual_characteristics WHERE individual = ?",
                    (str(individual),),
                )
            ),
            deleted_at=None if deleted_at is None else dt.datetime.fromisoformat(str(deleted_at)),
            state=IndividualState.MERGED
            if CatalogueRows(connection).is_absorbed(individual)
            else IndividualState(str(state)),
            # The tracks that its detail lists, so the count and the list always agree.
            sighting_count=len(sighted),
            counting_answers=_count(connection, _COUNTING_ANSWERS, individual),
            version=int(version),
            record=RecordId(UUID(str(record))),
            appearances=_appearances_of(connection, individual, sighted),
        )
        return replace(an_individual, photos=_photos_of(connection, an_individual))

    def _find_merge(self, merge: MergeId) -> Merge:
        """Read the merge as the version that counts shows it, a merge that waits included.

        Steps that call it: undo_merge 2 and list_merged_individuals 2.

        Args:
            merge: The merge's identifier.

        Returns:
            The merge, with how each individual was before it and the photos it moved.

        Raises:
            UnknownIdentifierError: When the file holds no such merge, because the caller broke P2.
        """
        chain = CatalogueRows(self._own.connection).chain(merge)
        if not chain:
            message = f"no merge {merge} exists"
            raise UnknownIdentifierError(message)
        head, body = chain[-1]
        return Merge.read(body, record=head.record, supersedes=head.supersedes)

    def _find_characteristic(self, characteristic: CharacteristicId) -> Characteristic:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: update_characteristic 2.
        """
        row = self._own.connection.execute(
            "SELECT species, wording, record FROM characteristic WHERE id = ?",
            (str(characteristic),),
        ).fetchone()
        if row is None:
            # The caller owns P2: she corrects a characteristic of the list, so the local API
            # answers a missing one with 404.
            message = f"the characteristic {characteristic} is not on any list"
            raise UnknownIdentifierError(message)
        return _characteristic_of(self._own.connection, characteristic, row)

    def _find_listed_wording(
        self, characteristic: CharacteristicId, wording: MultilingualText
    ) -> Characteristic | None:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: update_characteristic 3.
        """
        a_characteristic = self._find_characteristic(characteristic)
        for other in self._listed(a_characteristic.species):
            if other.id != characteristic and holds_wording(other.wording, wording.original):
                return other
        return None

    def _lists_wording(self, species: SpeciesId, wording: str) -> bool:
        # The list of a species holds a wording once, whatever its case or spacing (UC-49 V4.2).
        return any(holds_wording(listed.wording, wording) for listed in self._listed(species))

    def _listed(self, species: SpeciesId) -> list[Characteristic]:
        rows = self._own.connection.execute(
            "SELECT id, species, wording, record FROM characteristic WHERE species = ?",
            (str(species),),
        ).fetchall()
        return [
            _characteristic_of(
                self._own.connection, CharacteristicId(UUID(str(row[0]))), tuple(row[1:])
            )
            for row in rows
        ]

    def _answers_changed_since(self, since: dt.datetime) -> bool:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: accept_calibration 4.
        """
        raise NotImplementedError

    def _find_counted_calibration(self, organisation: OrganisationId) -> CountedCalibration:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: get_calibration_result 2 and get_counted_calibration 2.

        Args:
            organisation: The organisation whose rule the calibration calibrates.

        Returns:
            The calibration that no other replaced.

        Raises:
            UnknownIdentifierError: No calibration counts yet, so the roles' starting values
                rule, and the screen offers neither query (P2).
        """
        counted = CalibrationReads(self._own.connection).counted_in_full(organisation)
        if counted is None:
            message = "no calibration counts yet, so the starting values of the roles rule"
            raise UnknownIdentifierError(message)
        return counted

    @staticmethod
    def _values_in_use(reads: CalibrationReads, organisation: OrganisationId) -> CalibrationValues:
        # While no calibration counts, no value is learned, so each role's starting value rules.
        counted = reads.counted(organisation)
        values = None if counted is None else reads.values_of(counted[0])
        return CalibrationValues() if values is None else values

    def _starting_values(self, rule: ConsensusRule, learned: LearnedCalibration) -> StartingValues:
        # The vote weighs each answer by the role that it kept, so a person's answers tell her
        # group first (D-914). A calibration may name an expert who has no answer on this computer,
        # and then the role that she holds tells it.
        people = self._need(self._people, "the people view")
        holders = (each.person for each in people.active_holders(EXPERT_ROLES))
        return StartingValues(
            annotator=rule.values.annotator_starting_reliability,
            expert=rule.values.expert_starting_reliability,
            peers={**dict.fromkeys(holders, PeerGroup.EXPERTS), **learned.peers},
        )

    def _find_settings(self, organisation: OrganisationId) -> OrganisationSettings:
        """Read the settings of an organisation in force, or its starting settings.

        A version counts once its record arrives, so an organisation whose coordinators changed
        nothing yet, or whose change still waits, has its starting settings (UC-07 V7.2).

        Steps that call it: set_calibration_schedule 3, set_experts_check 3,
        set_assignment_idle_days 3, get_calibration_schedule 3 and get_experts_check_setting 3.

        Args:
            organisation: The organisation, read through the people view.

        Returns:
            The settings.
        """
        row = self._own.connection.execute(
            "SELECT id, assignment_idle_days, reminder_field_count, reminder_wait_days,"
            " national_threat_list, experts_check_size, calibration_clock_on, has_active_expert,"
            " calibration_schedule, experts_check FROM organisation_settings"
            " WHERE organisation = ?",
            (str(organisation),),
        ).fetchone()
        if row is None:
            return OrganisationSettings.starting(organisation)
        schedule = None if row[8] is None else json.loads(str(row[8]))
        return OrganisationSettings(
            organisation,
            assignment_idle_days=int(row[1]),
            reminder_field_count=int(row[2]),
            reminder_wait_days=int(row[3]),
            national_threat_list=None if row[4] is None else str(row[4]),
            experts_check_size=int(row[5]),
            experts_check=ExpertsCheckChoice.from_body(json.loads(str(row[9]))),
            calibration_clock_on=bool(row[6]),
            has_active_expert=bool(row[7]),
            calibration_schedule=None
            if schedule is None
            else Schedule(
                CalibrationFrequency(schedule["frequency"]), schedule["day"], schedule["hour"]
            ),
            record=RecordId(UUID(str(row[0]))),
        )

    def _settings_record(self, coordinator: PersonId, revised: OrganisationSettings) -> Record:
        """Write the record of a change of the settings, signed by the coordinator.

        A change of the settings is a new record that carries every setting and supersedes the
        version in force. The starting settings have no record, so the first change supersedes
        none (D-265, D-580).

        Args:
            coordinator: The coordinator who changed a setting.
            revised: The settings after her change, naming the record of the version they revise.

        Returns:
            The record, which counts once it arrives (UC-07 V7.2, UC-47 V4.2, V6.2).
        """
        now = self._clock.now()
        return Record(
            identifier=RecordId(new_record_id(now)),
            type=OrganisationSettings.record_type,
            version=1,
            author=coordinator,
            key=self._key,
            time=now,
            superseded_record=revised.record,
            body=revised.body(),
        )

    def _check_ranges(
        self, parameters: RuleParameters, rule_in_force: ConsensusRule
    ) -> list[RangeViolation]:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: update_consensus_rule 4 and list_range_violations 3.

        Args:
            parameters: The values she is setting.
            rule_in_force: The version in force, whose values set a dependent range while the
                value it depends on lies outside its own range (UC-37 E1, E2.1).

        Returns:
            Each value outside its range, empty when every value lies inside.
        """
        return range_violations(parameters, rule_in_force.values)

    def _refuse_unknown_groups(
        self, parameters: RuleParameters, rule_in_force: ConsensusRule
    ) -> None:
        """Refuse a species group or a species in a group that the organisation does not have.

        The version in force holds every group that a counted version formed, since each version
        passes on those that it leaves out. A species that the version places counts as known
        although its value has not arrived on this computer, so she may sign what the rule page
        shows her (C52 of D-1079).

        The sequence diagrams give this check no step of its own: update_consensus_rule runs it
        between steps 6 and 7, get_rule_preview inside step 3 and get_rule_feasibility_warning
        before step 3.

        Args:
            parameters: The values she is setting.
            rule_in_force: The version in force.

        Raises:
            UnknownIdentifierError: The parameters name such a group or place such a species.
        """
        held = rule_in_force.settings.groups.held
        groups = {each.group.id for each in held}
        for each in parameters.accepted_ranks:
            if each.species_group is not None and each.species_group not in groups:
                message = f"the version in force holds no species group {each.species_group}"
                raise UnknownIdentifierError(message)
        placed = {species for each in parameters.accepted_ranks for species in each.species}
        known = RuleReads(self._own.connection).species_of(rule_in_force.organisation)
        missing = placed - known - rule_in_force.settings.groups.group_of.keys()
        if missing:
            message = f"the organisation has no species {min(missing, key=str)}"
            raise UnknownIdentifierError(message)

    def _find_dropped_sensitive(
        self, parameters: RuleParameters, rule_in_force: ConsensusRule
    ) -> set[SpeciesId]:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: update_consensus_rule 6.

        Args:
            parameters: The values she is setting, with the categories she entered.
            rule_in_force: The version in force, whose species settings are the species table.

        Returns:
            The species listed as Vulnerable or worse that she leaves out of the sensitive species.
        """
        return dropped_sensitive(parameters, rule_in_force.settings.species)

    def _find_threat_category_proposal(
        self, proposal: ThreatCategoryProposalId
    ) -> ThreatCategoryProposal:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: reject_threat_category_proposal 2.

        Args:
            proposal: The proposal she chose from the list.

        Returns:
            The proposal with the state that the arrived records give it on this computer, and
            her own rejection that waits (pacha.annotation.proposal_states).

        Raises:
            UnknownIdentifierError: No proposal of that identifier shows on this computer.
        """
        row = self._own.connection.execute(
            "SELECT species, threat_list, category, state, rejection_reason, proposed_by"
            " FROM threat_category_proposal WHERE id = ?",
            (str(proposal),),
        ).fetchone()
        if row is None:
            # The caller owns P2: she chose the proposal from the list, so the local API answers a
            # missing one with 404.
            message = f"the threat category proposal {proposal} is not on this computer"
            raise UnknownIdentifierError(message)
        species, threat_list, category, state, rejection_reason, proposed_by = row
        return ThreatCategoryProposal(
            id=proposal,
            species=SpeciesId(UUID(str(species))),
            threat_list=ThreatList(str(threat_list)),
            category=ThreatCategory(str(category)),
            state=ThreatCategoryProposalState(str(state)),
            rejection_reason=None if rejection_reason is None else str(rejection_reason),
            proposed_by=PersonId(UUID(str(proposed_by))),
        )

    def _find_track(self, track: TrackId) -> Track:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: list_candidate_individuals 2, get_individual_outcome 2 and
        get_animal_preview 2.
        """
        raise NotImplementedError

    def _sighted(self, species: SpeciesId, sequence: SequenceId) -> list[identifying.Sighted]:
        """Give the confirmed individuals of a species in the order that an expert compares them.

        The individuals seen at the station of the sequence come first, then the most recently
        seen (D-450). Steps that call it: list_known_individuals 4 and
        list_candidate_individuals 4.

        Args:
            species: The species of the animal.
            sequence: The animal's sequence, whose station decides the first group.

        Returns:
            The individuals with their last sighting and whether it lies at that station.
        """
        known = self._individual_reads().confirmed_of(species)
        seen = {each for one in known for each in one.sightings} | {sequence}
        facts = self._reads.facts_of(sorted(seen, key=str))
        station = facts[sequence].station
        return identifying.in_order_of_sighting(
            identifying.Sighted(
                known=one,
                last_seen=max((facts[each].captured_at for each in one.sightings), default=None),
                seen_at_station=any(facts[each].station == station for each in one.sightings),
            )
            for one in known
        )

    def _reference_photos_of(self, known: KnownIndividual) -> tuple[ReferencePhotoView, ...]:
        # A photo shows its file state as Media keeps it, so a photo in «Papelera» or erased shows
        # a mark in its place and the file is never fetched (UC-48 E8, D-956, D-968).
        return tuple(
            ReferencePhotoView(medium=medium, flank=flank, file_state=self._file_state_of(medium))
            for medium, flank in known.photos
        )

    def _candidates_of(
        self, track: TrackId, characteristics: AbstractSet[CharacteristicId]
    ) -> list[IndividualCandidate]:
        """List the individuals that an expert compares an animal with (UC-48 main.2).

        An animal whose species field is not Final on a species that the organisation tells
        apart has no candidate, since the rule asks for its individual only after the species is
        Final (D-286).

        Steps that call it: get_next_animal_to_identify 3 and list_candidate_individuals 4.

        Args:
            track: The animal's track.
            characteristics: The characteristics that each individual must carry; none keeps all.

        Returns:
            The candidates, those seen at the animal's station first and the most recent first.

        Raises:
            shared_kernel.errors.UnknownIdentifierError: The file holds no such track.
        """
        reads = IdentifyingReads(self._own.connection)
        sequence = reads.sequence_of(track)
        if sequence is None:
            message = f"no track {track} exists"
            raise UnknownIdentifierError(message)
        species = reads.species_of(track)
        if species is None:
            return []
        return [
            IndividualCandidate(
                individual=each.known.individual,
                code=each.known.code or "",
                reference_photos=self._reference_photos_of(each.known),
                characteristics=frozenset(
                    identifier for identifier, _ in each.known.characteristics
                ),
                seen_at_this_station=each.seen_at_station,
                last_seen=each.last_seen,
            )
            for each in self._sighted(species, sequence)
            if identifying.carries_every(each.known, characteristics)
        ]

    def _her_individual_answers(
        self, member: PersonId, track: TrackId
    ) -> tuple[FieldOfASequenceId, list[IndividualAnswerRow]]:
        """Read the answers on an animal's individual field, once she has answered it.

        The earlier answers and the vote stay hidden until she answers (UC-48 main.2, D-274), so a
        person with no answer of her own gets none of them.

        Steps that call it: get_individual_outcome 2 and get_field_standing 2.

        Args:
            member: The expert or specialist.
            track: The animal's track.

        Returns:
            The field's row and its current answers, the earliest first.

        Raises:
            shared_kernel.errors.UnknownIdentifierError: The track has no individual field or she
                has no answer on it, which breaks P2 or P3.
        """
        reads = IdentifyingReads(self._own.connection)
        field = reads.field_of_track(track, FieldKind.INDIVIDUAL)
        if field is None:
            message = f"track {track} has no individual field"
            raise UnknownIdentifierError(message)
        answers = reads.answers_on(field)
        if not any(row.author == member for row in answers):
            message = f"{member} has no answer on the individual field {field}"
            raise UnknownIdentifierError(message)
        return field, answers

    def _standing_of(
        self, field: FieldOfASequenceId, answers: list[IndividualAnswerRow]
    ) -> FieldStanding:
        """Give how the vote of an individual field stands under the rule in force (D-235).

        Steps that call it: get_individual_outcome 3 and get_field_standing 3.

        Args:
            field: The field's row.
            answers: The current answers on it, which name the views of each proposal.

        Returns:
            The state, the points of each option, the lead and what the field still needs.

        Raises:
            shared_kernel.errors.UnknownIdentifierError: The organisation has no rule yet, so no
                vote can be read.
        """
        connection = self._own.connection
        reading = FieldStates(connection).reading(field)
        if reading is None:
            message = f"the rule in force for field {field} is not known"
            raise UnknownIdentifierError(message)
        views: dict[IndividualId, frozenset[MediaId]] = {}
        for row in answers:
            if row.individual is not None:
                views[row.individual] = views.get(row.individual, frozenset()) | set(row.views)
        reads = IdentifyingReads(connection)
        return identifying.standing_of(
            reading,
            observation_field=ReviewReads(connection).field_facts(field).observation_field,
            answer_for=lambda option: identifying.option_answer(option, reads.state_of, views),
        )

    def _field_work(self, rows: Iterable[HeldRow]) -> LocalWork:
        # A field that she left open comes first and one that she set aside comes last, each with
        # her work on it (UC-16 E3.1, V5.2, UC-48 V5.1). This computer keeps the work of each
        # assignment apart, and the screen may ask over all of them.
        store = self._need(self._work, "the unsaved work")
        return LocalWork.joined(
            store.open_work(held) for held in sorted({row.assignment for row in rows}, key=str)
        )

    def _hold_to_work(
        self, member: PersonId, field_of_a_sequence: FieldOfASequenceId, work: UnsavedWork
    ) -> BatchAssignment | Escalation:
        """Read the open assignment through which she works a field, for the work that she keeps.

        Steps that call it: set_aside_field 1 to 4; and keep_partial_work, whose contract has no
        sequence diagram.

        Args:
            member: The expert or specialist.
            field_of_a_sequence: The field she works.
            work: Her unsaved work, whose tracks and boxes must exist (P3).

        Returns:
            Her earliest open assignment that holds the field.

        Raises:
            AssignmentNoLongerOpen: The review batch or the escalation that held the field for her
                was closed while she worked (UC-16 E8).
            UnknownIdentifierError: The field, or a part that the work names, does not exist.
        """
        # The work itself keeps the field that her screen names, so it goes back with that field
        # when the tracks part (pacha.annotation.local_work).
        field_of_a_sequence = self._field_on_the_animal(field_of_a_sequence)
        self._refuse_unknown_parts(self._find_field(field_of_a_sequence).sequence, work.tracks)
        her_open = self._open_one_of(
            self._find_assignments_holding_field(member, field_of_a_sequence), field_of_a_sequence
        )
        if her_open is None:
            message = f"no open assignment of {member} holds field {field_of_a_sequence}"
            raise AssignmentNoLongerOpen(message)
        return her_open

    def _views_of_animal(
        self, member: PersonId, track: TrackId, row: HeldRow
    ) -> tuple[AnimalView, ...]:
        """Give the views of an animal: the media on which it has a box, first taken first.

        Annotation reads the boxes and the flanks from its own file, since Media knows no tracks.
        Media gives the camera's order and the state of each file (D-1038, D-1114). A view shows
        the flank alone, so neither the answer that marks it nor its author reaches the screen
        before she answers (UC-48 main.2).

        Steps that call it: get_next_animal_to_identify 3.

        Args:
            member: The expert or specialist who looks at the animal.
            track: The animal's track.
            row: The row of its individual field.

        Returns:
            Its views, each with the flank that the latest counted answer marks, or none.
        """
        connection = self._own.connection
        media = self._need(self._media, "the media view")
        tracks = ReviewReads(connection).tracks_of(
            row.sequence, self._hidden_boxes(row.sequence, member), {track}
        )
        boxed = {box.media for each in tracks if each.track == track for box in each.boxes}
        flanks = IdentifyingReads(connection).latest_flanks(row.field)
        return tuple(
            AnimalView(medium=medium, flank=flanks.get(medium), file_state=media.file_state(medium))
            for medium in media.media_order(row.sequence)
            if medium in boxed
        )

    def _find_answer_on_other_track(
        self, member: PersonId, individual: IndividualId, field: FieldOfASequence
    ) -> ObservationId | None:
        """Find her own current answer that names the individual on another track of the sequence.

        One individual cannot be on two tracks of a sequence. A merge sends an answer that names
        the absorbed code to the code kept, so two codes that a standing merge joins are one
        individual here (UC-48 E4, I-52, D-1015). Her earlier answers stay hidden from others, so
        only her own answers are read (D-274).

        The class diagram returns her answer and takes the track. This reads only its identifier,
        and takes the individual field of the track, which holds the sequence and the track.

        Steps that call it: record_individual_answer 5.

        Args:
            member: The expert or specialist who answers.
            individual: The individual that she names now.
            field: The individual field of the track she answers.

        Returns:
            The identifier of the answer, or None when no answer of hers names it on another track.
        """
        found = IdentifyingReads(self._own.connection).answer_naming_on_other_track(
            member, individual, sequence=field.sequence, track=field.track
        )
        return None if found is None else found[0]

    def _find_field_of_track(self, track: TrackId, kind: FieldKind) -> FieldOfASequence:
        """Read the field of a track that answers an observation field of one kind.

        Steps that call it: record_individual_answer 6 and record_individual_answer 7.

        Args:
            track: The track.
            kind: The kind of observation field, such as the individual.

        Returns:
            The field of the sequence, with who holds it and who answered it.

        Raises:
            UnknownIdentifierError: When the track has no such field, because the caller broke P2.
        """
        shown = track_counted_on(self._own.connection, track)
        found = IdentifyingReads(self._own.connection).field_of_track(shown, kind)
        if found is None:
            message = f"track {track} has no field of kind {kind.value}"
            raise UnknownIdentifierError(message)
        return self._find_field(found)

    def _find_species_to_identify(self, track: TrackId) -> SpeciesId:
        """Read the species that the animal's species field became Final on, if it counts.

        Steps that call it: record_individual_answer 9 and 10.

        Args:
            track: The track whose species field is Final.

        Returns:
            The species, which the organisation identifies individually (D-284).

        Raises:
            InvalidInputError: When the species field is not Final, or its species is not on the
                list of species identified individually, which breaks P4.
        """
        species = IdentifyingReads(self._own.connection).species_of(track)
        if species is None:
            message = f"the species of track {track} is not Final on a species of individuals"
            raise InvalidInputError(_TRACK_INPUT, message)
        return species

    def _find_assignment_for(
        self, member: PersonId, field: FieldOfASequence
    ) -> AssignmentId | None:
        """Find the assignment through which she works the field, the earliest one still open.

        Steps that call it: record_individual_answer 8.

        Args:
            member: The expert or specialist.
            field: The individual field of the animal.

        Returns:
            The assignment's identifier, or None when she holds the field through no open one.
        """
        holding = self._find_assignments_holding_field(member, field.id)
        her_open = self._open_one_of(holding, field.id)
        return None if her_open is None else her_open.id

    def _need_assignment_for(self, member: PersonId, field: FieldOfASequence) -> AssignmentId:
        """Find the assignment through which she works the field, or refuse the call.

        Steps that call it: record_individual_answer 8.

        Args:
            member: The expert or specialist.
            field: The individual field of the animal.

        Returns:
            The assignment's identifier.

        Raises:
            UnknownIdentifierError: When she holds the field through no open assignment, because
                the animal reaches her through a review batch or an escalation and the caller
                broke P5 (UC-48 pre).
        """
        found = self._find_assignment_for(member, field)
        if found is None:
            message = f"{member} holds no assignment on the individual field {field.id}"
            raise UnknownIdentifierError(message)
        return found

    def _refuse_foreign_views(self, answer: IndividualAnswer, field: FieldOfASequence) -> None:
        """Refuse an answer that picks or marks a view which is no medium of the animal's sequence.

        Steps that call it: record_individual_answer 3.

        Args:
            answer: The answer she gives.
            field: The individual field of the animal.

        Raises:
            InvalidInputError: When a view is none of the sequence's media, which breaks P3. The
                screen offers only the animal's own views.
        """
        named = answer.views | {mark.medium for mark in answer.flanks}
        if not named:
            return
        media = self._need(self._media, "the media view").media_order(field.sequence)
        if not named <= set(media):
            message = f"a view she picked or marked is no medium of sequence {field.sequence}"
            raise InvalidInputError(_ANSWER_INPUT, message)

    def _find_assignment_in(self, annotator: PersonId, sequence: SequenceId) -> BatchAssignment:
        """Read her batch assignment on a batch that holds the sequence (definition a_assignment).

        Raises:
            UnknownIdentifierError: When she holds none, because the caller broke P3.

        Steps that call it: place_box 2, delete_boxes 2, fill_stretch 2, give_stretch 2 and
        join_tracks 2.
        """
        found = self._assignment_of_hers_on(annotator, sequence)
        if found is None:
            message = f"{annotator} holds no assignment on a batch that holds sequence {sequence}"
            raise UnknownIdentifierError(message)
        return self._find_assignment(found)

    def _assignment_of_hers_on(
        self, annotator: PersonId, sequence: SequenceId
    ) -> AssignmentId | None:
        """Read the identifier of her assignment on a batch that holds the sequence, if she has one.

        She may hold several, such as one she handed back and a later take. An Issued or Being
        worked assignment comes first, because she changes no answer of a Complete one (UC-02
        V10). A coordinator may also take the sequence out of a plain batch, cut it into a blind
        one and give her both (UC-06 V9.1, V7, UC-01 E1). The batch that holds the sequence
        therefore comes next, then one that freed it as complete, and then the latest. Every read
        of her assignment on a sequence takes this order, so that two reads never name different
        assignments.
        """
        row = self._own.connection.execute(
            "SELECT a.id FROM assignment a JOIN batch_assignment b ON b.id = a.id"
            " JOIN batch_membership m ON m.batch = b.batch"
            " WHERE a.holder = ? AND m.sequence = ?"
            " ORDER BY a.state IN (?, ?) DESC, m.held DESC, m.freed_because IS ? DESC,"
            " a.issued_at DESC LIMIT 1",
            (
                str(annotator),
                str(sequence),
                AssignmentState.ISSUED.value,
                AssignmentState.BEING_WORKED.value,
                MembershipEnd.COMPLETE.value,
            ),
        ).fetchone()
        return None if row is None else AssignmentId(UUID(str(row[0])))

    def _find_type_field(self) -> ObservationFieldId:
        """Find the identifier of the fixed field «Tipo de observación».

        The method gives the identifier, since the class diagram's ObservationField keeps none and
        the box commands need only the field's row.

        Steps that call it: place_box 5, give_stretch 5 and join_tracks 5.
        """
        # «Tipo de observación» is PACHA's fixed field, found by its Spanish name as the
        # contract's definition reads it (D-802).
        row = self._own.connection.execute(
            "SELECT id FROM observation_field"
            " WHERE fixed = 1 AND json_extract(name, '$.original') = ?",
            (TYPE_FIELD_NAME,),
        ).fetchone()
        if row is None:
            message = f"the module's file holds no fixed field «{TYPE_FIELD_NAME}»"
            raise UnknownIdentifierError(message)
        return ObservationFieldId(UUID(str(row[0])))

    def _find_track_of(self, sequence: SequenceId, track: TrackId) -> Track | None:
        """Read a track of the sequence with its boxes, current answers and spans.

        The track comes back with the camera's order of the sequence's media, which orders its
        frames, and with the boxes of current answers only.

        Steps that call it: place_box 6, delete_boxes 5, fill_stretch 5, give_stretch 6,
        give_stretch 7, join_tracks 6 and join_tracks 7.
        """
        connection = self._own.connection
        # A screen loaded before the match may still name a track that joined another animal's
        # track, whose boxes and answers count there (UC-37).
        track = track_counted_on(connection, track)
        # A drawn track that she emptied ends through its removal's row, and its own row stays
        # to keep its number (I-11), so every read of a track leaves that row out.
        row = connection.execute(
            "SELECT number, kind, origin FROM track WHERE id = ? AND sequence = ?"
            " AND id NOT IN (SELECT removed FROM removal_record)",
            (str(track), str(sequence)),
        ).fetchone()
        if row is None:
            return None
        # A removal that waits hides what it removes from its author at once (D-370), so every
        # read of her work leaves out what removal_record names.
        answers = {
            ObservationId(UUID(str(answer))): PersonId(UUID(str(author)))
            for answer, author in connection.execute(
                "SELECT a.id, a.classified_by FROM answer a JOIN observation o ON o.id = a.id"
                " JOIN field_of_a_sequence f ON f.id = o.field_of_a_sequence"
                " WHERE f.track = ? AND a.state = ? AND a.id NOT IN (SELECT removed FROM"
                " removal_record)",
                (str(track), AnswerState.CURRENT.value),
            )
        }
        spans = {
            RecordId(UUID(str(span))): ObservationId(UUID(str(answer)))
            for span, answer in connection.execute(
                "SELECT id, observation FROM behaviour_span"
                " WHERE observation IN (SELECT value FROM json_each(?))"
                " AND id NOT IN (SELECT removed FROM removal_record)",
                (json.dumps(sorted(str(answer) for answer in answers)),),
            )
        }
        return Track(
            id=track,
            number=int(row[0]),
            kind=TrackKind(str(row[1])),
            origin=TrackOrigin(str(row[2])),
            sequence=sequence,
            order=self._frame_order(sequence),
            boxes=self._boxes_of_track(track, sequence, answers),
            answers=MappingProxyType(answers),
            spans=MappingProxyType(spans),
        )

    def _find_field_on(self, track: TrackId, field: ObservationFieldId) -> FieldOfASequence | None:
        """Read the field of a track's sequence that covers the track for one observation field.

        The method takes the field's identifier, as _find_type_field gives it.

        Steps that call it: place_box 7, give_stretch 8 and join_tracks 8.
        """
        track = track_counted_on(self._own.connection, track)
        row = self._own.connection.execute(
            "SELECT sequence FROM track WHERE id = ?"
            " AND id NOT IN (SELECT removed FROM removal_record)",
            (str(track),),
        ).fetchone()
        if row is None:
            return None
        try:
            return self._find_field_of(SequenceId(UUID(str(row[0]))), field, track)
        except UnknownIdentifierError:
            return None

    def _working_assignment(self, annotator: PersonId, sequence: SequenceId) -> BatchAssignment:
        """Find her assignment on the sequence and refuse an act that it no longer allows.

        The checks follow the lanes of fragment F1 in the sequence diagrams of the five box
        commands, and each refusal writes nothing.

        Args:
            annotator: The annotator.
            sequence: The sequence she works on.

        Returns:
            Her open assignment on a batch that still holds the sequence.

        Raises:
            AssignmentNoLongerOpen: Her assignment was replaced, cancelled or handed back, or its
                batch was cancelled (UC-02 E4, UC-02 E9, UC-02 E13).
            SequenceNoLongerInBatch: A coordinator freed the sequence from the batch (UC-02 E10).
        """
        a_assignment = self._find_assignment_in(annotator, sequence)
        _refuse_closed_assignment(a_assignment)
        if not a_assignment.holds_sequence(sequence):
            message = f"a coordinator freed sequence {sequence} from the batch"
            raise SequenceNoLongerInBatch(message)
        return a_assignment

    def _count_tracks(self, sequence: SequenceId) -> int:
        # The new track's number counts the tracks with it (place_box 8, give_stretch 9). An
        # ended track keeps its row, so the count includes it and no number returns (I-11).
        row = self._own.connection.execute(
            "SELECT COUNT(*) FROM track WHERE sequence = ?", (str(sequence),)
        ).fetchone()
        return int(row[0])

    def _need_track(self, sequence: SequenceId, track: TrackId) -> Track:
        # The screen offers only the tracks of the sequence, so a missing one breaks P4.
        found = self._find_track_of(sequence, track)
        if found is None:
            message = f"track {track} is no track of sequence {sequence}"
            raise UnknownIdentifierError(message)
        return found

    def _need_type_field_on(
        self, sequence: SequenceId, track: TrackId, field: ObservationFieldId
    ) -> FieldOfASequence:
        # A named track of the sequence carries its «Tipo de observación» field (definition
        # a_field), so a missing row breaks P4.
        found = self._find_field_on(track, field)
        if found is None or found.sequence != sequence:
            message = f"track {track} of sequence {sequence} has no field {field}"
            raise UnknownIdentifierError(message)
        return found

    def _find_her_answer(
        self, annotator: PersonId, field_of_a_sequence: FieldOfASequenceId
    ) -> domain.Answer | None:
        """Read her current answer on one field of the sequence, which holds her boxes there.

        Args:
            annotator: The annotator.
            field_of_a_sequence: The field of the sequence, for its track.

        Returns:
            Her latest current answer, or None when she has none (definition her_answer).
        """
        connection = self._own.connection
        row = connection.execute(
            "SELECT a.id, o.sequence, f.field, f.track, a.assignment, o.classification_timestamp,"
            " a.answer_kind, o.number_value, a.comment, a.time_taken, a.accepted_from FROM answer a"
            " JOIN observation o ON o.id = a.id JOIN field_of_a_sequence f"
            " ON f.id = o.field_of_a_sequence"
            " WHERE o.field_of_a_sequence = ? AND a.classified_by = ? AND a.state = ?"
            " AND a.id NOT IN (SELECT removed FROM removal_record)"
            " ORDER BY o.classification_timestamp DESC, a.id DESC LIMIT 1",
            (str(field_of_a_sequence), str(annotator), AnswerState.CURRENT.value),
        ).fetchone()
        if row is None:
            return None
        values = connection.execute(
            "SELECT field_value FROM observation_values WHERE observation = ?", (str(row[0]),)
        ).fetchall()
        accepted = connection.execute(
            "SELECT proposal FROM answer_accepted_proposals WHERE answer = ?", (str(row[0]),)
        ).fetchall()
        return domain.Answer(
            id=ObservationId(UUID(str(row[0]))),
            sequence=SequenceId(UUID(str(row[1]))),
            field_of_a_sequence=field_of_a_sequence,
            field=ObservationFieldId(UUID(str(row[2]))),
            track=None if row[3] is None else TrackId(UUID(str(row[3]))),
            classified_by=annotator,
            assignment=_assignment_of(row[4]),
            classification_timestamp=dt.datetime.fromisoformat(str(row[5])),
            answer_kind=AnswerKind(str(row[6])),
            values=frozenset(FieldValueId(UUID(str(value[0]))) for value in values),
            number_value=None if row[7] is None else float(row[7]),
            comment=None if row[8] is None else str(row[8]),
            time_taken=None if row[9] is None else dt.timedelta(microseconds=int(row[9])),
            accepted_from=_models_of(row[10]),
            holds_people=False,
            accepted_proposals=frozenset(ObservationId(UUID(str(each[0]))) for each in accepted),
        )

    def _frame_order(self, sequence: SequenceId) -> FrameOrder:
        # Media owns the camera's order of a sequence's media, read through its view (D-1057).
        return FrameOrder(self._need(self._media, "the media view").media_order(sequence))

    def _check_frame(self, sequence: SequenceId, box: BoundingBox) -> None:
        # FrameOrder.key raises InvalidInputError for a frame on no medium of the sequence, the
        # broken P5 that the local API answers as a refusal (I-12).
        self._frame_order(sequence).key(box.frame)

    def _boxes_of_track(
        self, track: TrackId, sequence: SequenceId, answers: Mapping[ObservationId, PersonId]
    ) -> tuple[BoundingBox, ...]:
        # Only the boxes of current answers belong to a person; a proposal's boxes stay out,
        # since the box commands change only the boxes of the annotator who acts.
        rows = self._own.connection.execute(
            "SELECT b.id, b.box, b.kind, b.score, b.instant, b.medium, b.observation, a.assignment"
            " FROM bounding_box b JOIN answer a ON a.id = b.observation WHERE b.track = ?"
            " AND b.id NOT IN (SELECT removed FROM removal_record) ORDER BY b.id",
            (str(track),),
        ).fetchall()
        boxes: list[BoundingBox] = []
        for row in rows:
            author = answers.get(ObservationId(UUID(str(row[6]))))
            if author is None:
                continue
            x, y, width, height = (float(number) for number in json.loads(str(row[1])))
            boxes.append(
                BoundingBox(
                    id=BoundingBoxId(UUID(str(row[0]))),
                    box=Box(bbox_x=x, bbox_y=y, bbox_width=width, bbox_height=height),
                    kind=BoxKind(str(row[2])),
                    score=None if row[3] is None else float(row[3]),
                    instant=None if row[4] is None else dt.timedelta(microseconds=int(row[4])),
                    medium=MediaId(UUID(str(row[5]))),
                    observation=ObservationId(UUID(str(row[6]))),
                    track=track,
                    sequence=sequence,
                    author=author,
                    assignment=_assignment_of(row[7]),
                )
            )
        return tuple(boxes)

    def _box_record(self, box: BoundingBox, author: PersonId, made_at: dt.datetime) -> Record:
        # A moved box is a new version that supersedes the one it replaces, so the history
        # keeps both, and the record's identifier is the version's (D-265, D-580).
        return Record(
            identifier=RecordId(box.id),
            type=box.record_type,
            version=1,
            author=author,
            key=self._key,
            time=made_at,
            superseded_record=None if box.supersedes is None else RecordId(box.supersedes),
            body=box.body(),
        )

    def _append_on_her_tracks(
        self, author: PersonId, records: Sequence[Record], *, creates_fields: bool = True
    ) -> None:
        """Append the records of an act, which name the tracks that her own records started.

        Her screen shows one track for each animal, and that track may be another person's
        (UC-37, pacha.annotation.matched_tracks).

        Args:
            author: The person who acts.
            records: The records of her act, with the tracks that her screen shows.
            creates_fields: Whether the contract lets the act write the record of a field.
        """

        def make_field_record(
            sequence: SequenceId, field: ObservationFieldId, track: TrackId
        ) -> Record:
            body: dict[str, JsonValue] = {
                "sequence": str(sequence),
                "field": str(field),
                "track": str(track),
            }
            made_at = records[0].time
            return self._record_of(FieldOfASequence.record_type, body, author, made_at)

        self._outbox.append(
            *name_her_tracks(
                self._own.connection,
                author,
                records,
                make_field_record if creates_fields else None,
            )
        )

    def _removal_records(
        self, removals: list[RemovalRecord], author: PersonId, made_at: dt.datetime
    ) -> list[Record]:
        # Each removal is a record of its own, which names what it removes (D-228, D-265).
        return [self._record_of(r.record_type, r.body(), author, made_at) for r in removals]

    def _end_animal_left_without_boxes(
        self,
        annotator: PersonId,
        a_assignment: BatchAssignment,
        a_track: Track,
        moved: list[BoundingBox],
    ) -> list[RemovalRecord]:
        """End her work on an animal that a give or a join leaves without her boxes.

        She names no animal without a box (UC-02 main.6), so her answers and their behaviour
        spans end, as the whole-animal reach of delete_boxes ends them (D-440). A give calls it
        only when it moves a box of hers, while a join always ends her answers on the second
        animal, whose label passes to the first or yields to it (D-442). A drawn track
        that then holds no box at all ends too, while a detector's track stays recorded. The
        track's row keeps no author, so PACHA counts a drawn track whose last boxes were hers
        as hers.

        Args:
            annotator: The annotator.
            a_assignment: Her assignment, which judges the track's removal at its arrival.
            a_track: The animal that gave its boxes.
            moved: The new versions of the boxes that the act moves.

        Returns:
            The removals, or none when a box of hers stays on the animal.
        """
        if a_track.keeps_boxes_of(annotator, moved):
            return []
        removals = a_track.remove_answers(annotator)
        # Other people's boxes may count on this animal from tracks of their own (UC-37). The act
        # ends the track that she started, and theirs stays an animal.
        named = track_named_by(self._own.connection, annotator, a_track.id)
        track, origin = (a_track.id, a_track.origin) if named is None else named
        if origin is TrackOrigin.DRAWN and self._count_boxes_drawn_on(track) == len(moved):
            removals.append(replace(a_track, id=track).remove(through=a_assignment.id))
        return removals

    def _count_boxes_drawn_on(self, track: TrackId) -> int:
        # Every box counts here, a proposal's or another person's too, since a track that still
        # holds any box stays (Q1 of clear_proposals).
        row = self._own.connection.execute(
            "SELECT COUNT(*) FROM bounding_box WHERE COALESCE(drawn_track, track) = ?"
            " AND id NOT IN (SELECT removed FROM removal_record)",
            (str(track),),
        ).fetchone()
        return int(row[0])

    def _pass_label(
        self,
        annotator: PersonId,
        a_assignment: BatchAssignment,
        a_first: Track,
        a_second: Track,
        made_at: dt.datetime,
    ) -> tuple[list[Record], dict[ObservationFieldId, domain.Answer]]:
        """Record her answers of the second animal on the first, when she gave the first none.

        Of two animals she joins, the first keeps her label, or takes the other's when it has
        none (UC-02 V7.4, D-442). The empty answer that her first box opens counts as no answer.
        A field of the first track that does not exist yet starts with the answer that it takes.

        Args:
            annotator: The annotator.
            a_assignment: The assignment that the new answers come through (I-19).
            a_first: The animal that stays.
            a_second: The animal that joins it.
            made_at: The trusted time of the act.

        Returns:
            The records of the new answers, and the new answer on each observation field.
        """
        first_answers = self._find_her_answers_on(annotator, a_first.id).values()
        if not all(opened_by_a_box(answer) for answer in first_answers):
            return [], {}
        records: list[Record] = []
        passed: dict[ObservationFieldId, domain.Answer] = {}
        for field, answer in self._find_her_answers_on(annotator, a_second.id).items():
            if opened_by_a_box(answer):
                continue
            a_field = self._find_created_field(a_first.sequence, field, a_first.id)
            if a_field is None:
                a_field = a_first.add_field(a_first.sequence, self._answer_rules(field))
                records.append(self._field_record(a_field, annotator, made_at))
            new_answer = a_field.take_answer(answer, a_assignment, made_at=made_at)
            doubt = self._doubt_of(answer)
            records.extend(self._answer_records(new_answer, a_field, doubt, a_first.id))
            records.extend(
                self._own_record(new_answer.mark_behaviour(value, span), annotator, made_at)
                for value, span in self._spans_on(answer)
            )
            passed[field] = new_answer
        return records, passed

    def _find_her_answers_on(
        self, annotator: PersonId, track: TrackId
    ) -> dict[ObservationFieldId, domain.Answer]:
        """Read her latest current answer on each field of a track, which a join may pass on.

        Args:
            annotator: The annotator.
            track: The track.

        Returns:
            Her latest answer on each observation field of the track.
        """
        connection = self._own.connection
        rows = connection.execute(
            "SELECT a.id, o.sequence, o.field_of_a_sequence, f.field, a.assignment,"
            " o.classification_timestamp, a.answer_kind, o.number_value, a.comment, a.time_taken,"
            " a.accepted_from FROM answer a JOIN observation o ON o.id = a.id"
            " JOIN field_of_a_sequence f ON f.id = o.field_of_a_sequence"
            " WHERE f.track = ? AND a.classified_by = ? AND a.state = ?"
            " AND a.id NOT IN (SELECT removed FROM removal_record)"
            " ORDER BY o.classification_timestamp, a.id",
            (str(track), str(annotator), AnswerState.CURRENT.value),
        ).fetchall()
        latest: dict[ObservationFieldId, domain.Answer] = {}
        for row in rows:
            answer = str(row[0])
            values = frozenset(
                FieldValueId(UUID(str(value[0])))
                for value in connection.execute(
                    "SELECT field_value FROM observation_values WHERE observation = ?", (answer,)
                )
            )
            people = connection.execute(
                "SELECT 1 FROM observation_values v JOIN field_value w ON w.id = v.field_value"
                " WHERE v.observation = ? AND w.camtrap_term IN (SELECT value FROM json_each(?))",
                (answer, json.dumps(sorted(PEOPLE_TERMS))),
            ).fetchone()
            field = ObservationFieldId(UUID(str(row[3])))
            latest[field] = domain.Answer(
                id=ObservationId(UUID(answer)),
                sequence=SequenceId(UUID(str(row[1]))),
                field_of_a_sequence=FieldOfASequenceId(UUID(str(row[2]))),
                field=field,
                track=track,
                classified_by=annotator,
                assignment=_assignment_of(row[4]),
                classification_timestamp=dt.datetime.fromisoformat(str(row[5])),
                answer_kind=AnswerKind(str(row[6])),
                values=values,
                number_value=None if row[7] is None else float(row[7]),
                comment=None if row[8] is None else str(row[8]),
                time_taken=None if row[9] is None else dt.timedelta(microseconds=int(row[9])),
                accepted_from=_models_of(row[10]),
                holds_people=people is not None,
            )
        return latest

    def _doubt_of(self, answer: domain.Answer) -> str | None:
        # A flag's doubt is the message that flags the answer (UC-02 V4.2); the first one is
        # her own words, and a later message is a reply.
        row = self._own.connection.execute(
            "SELECT text FROM message WHERE flagged_answer = ? ORDER BY written_at, id LIMIT 1",
            (str(answer.id),),
        ).fetchone()
        return None if row is None or row[0] is None else str(row[0])

    def _spans_on(self, answer: domain.Answer) -> list[tuple[FieldValueId, Interval[dt.datetime]]]:
        # The span column keeps the stretch's two instants in UTC (D-371).
        spans: list[tuple[FieldValueId, Interval[dt.datetime]]] = []
        for value, written in self._own.connection.execute(
            "SELECT value, span FROM behaviour_span WHERE observation = ?"
            " AND id NOT IN (SELECT removed FROM removal_record) ORDER BY id",
            (str(answer.id),),
        ):
            span = json.loads(str(written))
            end = None if span["end"] is None else dt.datetime.fromisoformat(str(span["end"]))
            start = dt.datetime.fromisoformat(str(span["start"]))
            spans.append((FieldValueId(UUID(str(value))), Interval(start, end)))
        return spans

    def _find_tracks(self, sequence: SequenceId) -> set[Track]:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: place_box 8, give_stretch 9, lift_not_public_mark 3, list_tracks 2,
        get_people_in_sequence 2, get_people_and_vehicles 4 and get_sequence_view 3.
        """
        raise NotImplementedError

    def _find_unlifted_marks(self, medium: MediaId) -> set[NotPublicMark]:
        """Read each mark of the medium that no coordinator lifted.

        Steps that call it: lift_not_public_mark 5, get_people_in_sequence 5 and
        get_people_and_vehicles 7.

        Args:
            medium: The medium.

        Returns:
            Its marks that are not lifted; a mark that no answer set names no answer.
        """
        rows = self._own.connection.execute(
            "SELECT id, set_by FROM not_public_mark WHERE medium = ? AND lifted = 0", (str(medium),)
        ).fetchall()
        return {
            NotPublicMark(
                id=NotPublicMarkId(UUID(str(identifier))),
                lifted=False,
                medium=medium,
                lifted_by=None,
                set_by=None if set_by is None else ObservationId(UUID(str(set_by))),
            )
            for identifier, set_by in rows
        }

    def _find_field_by_name(self, name: MultilingualText) -> ObservationField | None:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: get_observation_field_by_name 2.
        """
        return FieldReads(self._own.connection).find_holder(name, None)

    def _find_last_import(self, member: PersonId, field: ObservationFieldId) -> ValueImport:
        """Give the last table that a person gave a field, from the service's memory.

        Steps that call it: get_value_import_result 2.

        The refused rows exist on the computer that read the table alone, so no record carries
        them, and the core keeps the import in memory, as it keeps the version she read. A restart
        of the core before the screen's read loses it (UC-43 V2.2, E1.2).

        Args:
            member: The person who gave the list or the table.
            field: The field that took it.

        Returns:
            The values added, the names refused as already in use, the incomplete rows and the
            proposals made.

        Raises:
            UnknownIdentifierError: She added no list or table to the field since this core
                started, which breaks P3 of get_value_import_result.
        """
        found = self._last_imports.get((member, field))
        if found is None:
            message = f"she added no list or table to the field {field} since the core started"
            raise UnknownIdentifierError(message)
        return found

    def _next_code(self, species: SpeciesId) -> str:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: get_code_proposal 3.
        """
        raise NotImplementedError

    def _find_characteristics(self, species: SpeciesId) -> set[Characteristic]:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: list_characteristics 2.
        """
        raise NotImplementedError

    def _find_individuals(
        self, species: SpeciesId, characteristics: set[CharacteristicId]
    ) -> set[Individual]:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: list_individuals 2 and list_known_individuals 3.
        """
        raise NotImplementedError

    def _find_pending_proposals(self, organisation: OrganisationId) -> set[ThreatCategoryProposal]:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: list_threat_category_proposals 2.

        Args:
            organisation: The organisation, whose species field lists the proposals' species.

        Returns:
            The proposals that no coordinator accepted or rejected on this computer. Her own
            rejection that waits already shows (D-577), so its proposal leaves the list at once.
        """
        rows = self._own.connection.execute(
            "SELECT p.id FROM threat_category_proposal p JOIN field_value v ON v.id = p.species"
            " JOIN observation_field o ON o.id = v.field WHERE o.organisation = ? AND p.state = ?",
            (str(organisation), ThreatCategoryProposalState.PENDING.value),
        )
        return {
            self._find_threat_category_proposal(ThreatCategoryProposalId(UUID(str(row[0]))))
            for row in rows.fetchall()
        }

    def _derive_under(
        self, parameters: RuleParameters, rule_in_force: ConsensusRule
    ) -> RulePreview:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: get_rule_preview 3.

        Args:
            parameters: The values she is setting.
            rule_in_force: The version in force, whose values set a dependent range while the
                value it depends on lies outside its own range, and whose species settings are
                the species table (UC-37 E1, E5).

        Returns:
            What each case of finality asks under the values, and what they would change.

        Raises:
            ParameterOutsideRange: A value lies outside its range (UC-37 E1, D-700).
            SensitiveSpeciesStaysSensitive: The parameters leave out of the sensitive species a
                species listed as Vulnerable or worse (UC-37 E5, D-696).
            InvalidInputError: The species groups break a rule of SpeciesGroups.
            UnknownIdentifierError: A species group, or a species in one, is not the organisation's.
        """
        violations = self._check_ranges(parameters, rule_in_force)
        if violations:
            raise ParameterOutsideRange(describe(violations))
        dropped = self._find_dropped_sensitive(parameters, rule_in_force)
        if dropped:
            raise _stays_sensitive(dropped)
        self._refuse_unknown_groups(parameters, rule_in_force)
        effects = RuleEffects(self._own.connection, None, models=self._models)
        return RulePreview(
            requirements=finality_requirements(values_of(parameters)),
            effect=effects.effect(
                rule_in_force.organisation,
                parameters,
                self._clock.now(),
                self._need(self._people, "the people view").display_name_of,
                positions_under=self._need(self._stations, "the station view").positions_under,
            ),
        )

    def _check_feasibility(
        self, parameters: RuleParameters, rule_in_force: ConsensusRule
    ) -> FeasibilityWarning | None:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: get_rule_feasibility_warning 3.

        Args:
            parameters: The values she is setting.
            rule_in_force: The version in force, which names the organisation.

        Returns:
            The warning when the active people could no longer meet the values; None otherwise.
        """
        active = self._need(self._people, "the people view").get_active_people()
        effects = RuleEffects(self._own.connection, None)
        return effects.warning(rule_in_force.organisation, parameters, self._clock.now(), active)

    def _find_animals_waiting(self, member: PersonId) -> list[Track]:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: get_next_animal_to_identify 2.
        """
        raise NotImplementedError

    def _find_individuals_of(
        self, species: SpeciesId, characteristics: set[CharacteristicId]
    ) -> set[Individual]:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: list_candidate_individuals 3.
        """
        raise NotImplementedError

    def _find_tracks_of(self, sequences: set[SequenceId]) -> set[Track]:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: count_media_showing_people 3.
        """
        raise NotImplementedError

    def _find_species_fields(self, sequences: set[SequenceId]) -> set[FieldOfASequence]:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: list_scope_species 3.
        """
        raise NotImplementedError

    def _find_fields_for_retraining(self) -> set[ObservationField]:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: list_target_fields 2.
        """
        raise NotImplementedError

    def _find_fields_in_scope(
        self, sequences: set[SequenceId], scope: ExportScope, fields: set[ObservationFieldId]
    ) -> set[FieldOfASequence]:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: get_agreement_figures 3 and get_field_disagreements 3.
        """
        raise NotImplementedError

    def _alpha_figure(
        self, field: ObservationFieldId, points: list[AnswerPoint]
    ) -> FieldAlphaFigure:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: get_agreement_figures 5.
        """
        raise NotImplementedError

    def _box_agreement(self, sequences: AbstractSet[SequenceId]) -> BoxAgreement:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: get_agreement_figures 6.

        Args:
            sequences: The sequences of the scope.

        Returns:
            The box agreement, with no score and no share, and whether the scope has a blind batch.
        """
        # The scope holds a blind batch when a batch that hides every proposal holds one of its
        # sequences (UC-06 V7). The score reads the boxes that people placed in those batches and
        # nothing else (UC-09 main.2, D-797, D-798). The keep-or-fix alpha and the shares of boxes
        # kept and corrected compare the detector's boxes that two people saw, and no merged
        # operation stores which box was the detector's when a person confirmed it, so they stay
        # empty until the task that records a confirmation builds them (D-799).
        connection = self._own.connection
        blind = {
            BatchId(UUID(str(row[0])))
            for row in connection.execute(
                "SELECT DISTINCT a.id FROM annotation_batch a JOIN batch_membership m"
                " ON m.batch = a.id WHERE a.blind = 1"
                " AND m.sequence IN (SELECT value FROM json_each(?))",
                (identifier_list(sequences),),
            )
        }
        figures = box_agreement.figures_of(
            [
                box_agreement.PlacedBox(
                    batch=BatchId(UUID(str(batch))),
                    sequence=SequenceId(UUID(str(sequence))),
                    person=PersonId(UUID(str(person))),
                    track=TrackId(UUID(str(track))),
                    medium=MediaId(UUID(str(medium))),
                    rectangle=_rectangle_of(str(box)),
                )
                for batch, sequence, person, track, medium, box in connection.execute(
                    "SELECT g.batch, o.sequence, a.classified_by, b.track, b.medium, b.box"
                    " FROM bounding_box b JOIN observation o ON o.id = b.observation"
                    " JOIN answer a ON a.id = b.observation"
                    " JOIN batch_assignment g ON g.id = a.assignment"
                    " WHERE b.kind = ? AND a.counted = 1 AND a.state = ?"
                    " AND g.batch IN (SELECT value FROM json_each(?))"
                    " AND o.sequence IN (SELECT value FROM json_each(?))"
                    " AND a.id NOT IN (SELECT answer FROM discard_discarded_answers)"
                    " AND b.id NOT IN (SELECT removed FROM removal_record)"
                    " AND b.track NOT IN (SELECT removed FROM removal_record)"
                    " ORDER BY b.id",
                    (
                        BoxKind.PLACED.value,
                        AnswerState.CURRENT.value,
                        identifier_list(blind),
                        identifier_list(sequences),
                    ),
                )
            ]
        )
        return BoxAgreement(
            box_score=figures.score,
            no_blind_batch=not blind,
            blind_batch_scores=figures.batches,
            mean_overlap=figures.mean_overlap,
            reference_overlap=REFERENCE_OVERLAP,
            animals_left_out=figures.left_out,
            keep_or_fix_alpha=None,
            boxes_kept_share=0.0,
            boxes_corrected_share=0.0,
            both_kept_share=0.0,
            both_corrected_share=0.0,
            split_share=0.0,
        )

    def _track_agreement(self, sequences: set[SequenceId]) -> TrackAgreement:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: get_agreement_figures 7.
        """
        raise NotImplementedError

    def _disagreements(self, field: ObservationFieldId) -> list[DisagreeingSequence]:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: get_agreement_figures 8.
        """
        raise NotImplementedError

    def _confused_pairs(self, disagreements: list[DisagreeingSequence]) -> list[ConfusedPair]:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: get_field_disagreements 5.
        """
        raise NotImplementedError

    def _roles_of(self, member: PersonId) -> frozenset[Role]:
        """Give the roles that a person holds now, which decide the restricted fields she sees."""
        return self._need(self._people, "the people view").get_person(member).roles_in_force

    def _refuse_hidden(self, member: PersonId, a_field: ObservationField) -> None:
        """Refuse to show the values of a restricted field to a person its mark does not admit.

        The screen shows such a field as hidden, so only a call that comes round it arrives here
        (UC-43 pre, D-955).

        Raises:
            InvalidInputError: The field's mark does not admit her.
        """
        if not may_answer(a_field.readers, self._roles_of(member)):
            message = "the field is restricted, and its mark does not admit this person"
            raise InvalidInputError(_FIELD_INPUT, message)

    @staticmethod
    def _refuse_unseen(a_field: FieldOfASequence, roles: Iterable[Role]) -> None:
        """Refuse an act on a field of a sequence to a person whom its mark does not admit.

        The screen offers her no such field, so only a call that comes round it arrives here
        (UC-18 V5.2, UC-43 V5.2, D-955).

        Raises:
            InvalidInputError: The field's mark does not admit her.
        """
        if not a_field.admits(frozenset(roles)):
            message = f"field {a_field.id} is restricted, and its mark does not admit this person"
            raise InvalidInputError(_FIELD_INPUT, message)

    def _refuse_changed_meanwhile(self, member: PersonId, a_field: ObservationField) -> None:
        """Refuse a change over a field that someone saved after she read it (UC-43 E4).

        Raises:
            FieldChangedMeanwhile: The version in force is not the one she read.
        """
        read = self._fields_read.last_seen(member, a_field.id)
        if read is not None and a_field.has_changed_since(read):
            message = f"the field «{a_field.name.original}» changed after the version she read"
            raise FieldChangedMeanwhile(message)

    def _surroundings_of(self, a_field: ObservationField) -> FieldSurroundings:
        """Read what a field's page shows that the field itself does not hold."""
        reads = FieldReads(self._own.connection)
        queries = FieldQueryReads(self._own.connection)
        number = isinstance(a_field, NumberField)
        return FieldSurroundings(
            depends_on=tuple(
                found.name.original
                for each in a_field.depends_on
                if (found := reads.find(each)) is not None
            ),
            number_range=self._range_in_force(a_field.id) if number else None,
            tolerance=queries.tolerance_in_force(a_field.id) if number else None,
            earlier_names=queries.earlier_names(a_field.values),
            scientific_names={
                value: taxon.scientific_name for value, taxon in reads.taxa_of(a_field.id).items()
            },
        )

    def _refuse_species_changed_meanwhile(
        self, member: PersonId, a_field: ObservationField, changes: ObservationFieldChange
    ) -> None:
        """Refuse a change of a species that someone else changed after she read it (UC-43 E4).

        A value's version moves no version of its field, so ``_refuse_changed_meanwhile`` does
        not see it. Only the species that her change names are compared: the list that each is on
        or off (D-284), and the retirement of one that would join the list.

        Raises:
            FieldChangedMeanwhile: Someone else moved a species onto the list, or off it, after
                she last read it, or retired a species that she adds to it.
        """
        joining = changes.species_joining_list
        named = joining | changes.species_leaving_list
        for species in a_field.values:
            seen = self._species_read.last_seen(member, species.id)
            if seen is None or species.id not in named:
                continue
            moved = seen.listed != species.identified_individually
            retired_since = species.id in joining and species.retired and not seen.retired
            if moved or retired_since:
                message = (
                    f"someone else changed the species «{species.name.original}» after she read"
                    " the list of species identified individually"
                )
                raise FieldChangedMeanwhile(message)

    def _note_own_species(
        self, member: PersonId, a_field: ObservationField, made: Sequence[FieldValue]
    ) -> None:
        """Remember what a person's own act wrote on each species, as ``_note_own_version`` does."""
        before = {each.id: SpeciesStanding.of(each) for each in a_field.values}
        for value in made:
            after = SpeciesStanding.of(value)
            if value.id in before and after != before[value.id]:
                self._species_read.note_change(
                    member, value.id, over=before[value.id], version=after, by=value.record
                )

    def _individual_field_to_make(
        self, change: FieldChange, a_field: ObservationField, made_at: dt.datetime
    ) -> ObservationField | None:
        """Make the individual field when the act lists a species and the organisation has none.

        Invariant I-50 says that the field exists only where it identifies individuals, so no
        founding makes it. The arrival of its record judges the same rules again (D-370).

        Args:
            change: The change that she saves.
            a_field: The species field, which the new field depends on.
            made_at: The trusted time of the act.

        Returns:
            The field's first version, or None when the act makes none.

        Raises:
            NameAlreadyHeld: Another field holds the individual field's name in one of its
                languages (UC-43 E1, I-72).
        """
        if not change.lists_a_species() or self._find_individual_observation_field() is not None:
            return None
        individual = individual_field_for(a_field, made_at=made_at)
        # The same act may rename the species field, whose new name no stored row holds yet.
        holder = self._find_holder(individual.name, a_field.id)
        held_by = None if holder is None else holder.name
        if held_by is None and holds_name(change.name, names_of(individual.name)):
            held_by = change.name
        if held_by is not None:
            message = (
                f"the field «{held_by.original}» holds the name «{individual.name.original}»"
                " of the individual field in one of its languages; rename it first"
            )
            raise NameAlreadyHeld(message)
        return individual

    def _describe_field(self, member: PersonId, a_field: ObservationField) -> ObservationFieldView:
        """Give a field's page to a person and remember the version that she saw (UC-43 E4)."""
        self._note_field_read(member, a_field.id)
        hid = not may_answer(a_field.readers, self._roles_of(member))
        if not hid and a_field.kind is FieldKind.SPECIES:
            for species in a_field.values:
                self._species_read.note_read(member, species.id, SpeciesStanding.of(species))
        return a_field.describe(hid=hid, around=self._surroundings_of(a_field))

    def _find_removal(
        self, member: PersonId, field: ObservationFieldId, value: FieldValueId | None
    ) -> RemovalSummary:
        """Give what her last deletion of a field or value removed.

        Steps that call it: get_removal_summary 2.

        Raises:
            UnknownIdentifierError: She deleted no such field or value since this core started,
                which breaks P2 or P3 of get_removal_summary.
        """
        found = self._removals.get((member, field, value))
        if found is None:
            message = f"no record of a removal from the field {field} is at hand"
            raise UnknownIdentifierError(message)
        return found

    def _find_last_change(self, member: PersonId, field: ObservationFieldId) -> ValueChange:
        """Give the last split or merge that a person saved on a field.

        Steps that call it: get_value_change_result 2.

        Raises:
            UnknownIdentifierError: She split or merged nothing on the field since this core
                started, which breaks P3 of get_value_change_result.
        """
        found = self._last_changes.get((member, field))
        if found is None:
            message = f"no split or merge of the field {field} is at hand"
            raise UnknownIdentifierError(message)
        return found

    def _find_observation_field(self, field: ObservationFieldId) -> ObservationField:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: add_field_values 3, update_observation_field 2, delete_observation_field
        2, delete_field_value 2, split_value 2, merge_values 2, mark_values_shown_first 2,
        restrict_observation_field 2 and 9 more.
        """
        found = FieldReads(self._own.connection).find(field)
        if found is None:
            # The caller owns P2: she chose a field of the organisation, so the local API
            # answers a missing one with 404.
            message = f"the observation field {field} does not exist"
            raise UnknownIdentifierError(message)
        return found


_BOXES_OF_A_TRACK: Final = (
    "SELECT medium, instant, box, kind, score FROM bounding_box WHERE track = ?1"
    " AND id NOT IN (SELECT value FROM json_each(?2)) ORDER BY instant, rowid"
)
# A box that a removal ended stays out, and a blind batch hides the proposals' boxes, which belong
# to no answer (UC-02 V17.1, V7.4).
_BOXES_SEEN_BY: Final = (
    "SELECT medium, instant, box, kind, score FROM bounding_box WHERE track = ?1"
    " AND (observation IN (SELECT id FROM answer WHERE classified_by = ?2)"
    "  OR (NOT ?3 AND observation IN (SELECT id FROM proposal)))"
    " AND id NOT IN (SELECT removed FROM removal_record)"
    " AND id NOT IN (SELECT value FROM json_each(?4)) ORDER BY instant, rowid"
)
# An individual holds the answers that name it, and those of each individual that a standing
# merge absorbed into it, however many merges deep (UC-49 V1, D-1015).
_COUNTING_ANSWERS: Final = (
    HELD_BY_MERGES  # noqa: S608  # nosec B608  # The joined parts are module constants.
    + " SELECT COUNT(*)"  # noqa: S608  # nosec B608  # The joined parts are module constants.
    " FROM observation o JOIN answer a ON a.id = o.id"
    " WHERE o.named_individual IN (SELECT id FROM held) AND a.counted = 1"
    f" AND NOT {NAMES_ANOTHER_SPECIES}"
)
# The animals that the counting answers name the individual on. Nobody is asked the fields of a
# track that a join or a give ended, so its answers make no appearance (UC-02 V7.4).
_ANSWERED_APPEARANCES: Final = (
    HELD_BY_MERGES  # noqa: S608  # nosec B608  # The joined parts are module constants.
    + " SELECT o.sequence, f.track"  # noqa: S608  # nosec B608  # The joined parts are constants.
    " FROM observation o JOIN answer a ON a.id = o.id"
    " JOIN field_of_a_sequence f ON f.id = o.field_of_a_sequence"
    " WHERE o.named_individual IN (SELECT id FROM held) AND a.counted = 1"
    f" AND NOT {NAMES_ANOTHER_SPECIES}"
    " AND f.track NOT IN (SELECT removed FROM removal_record)"
)


def _count(connection: sqlite3.Connection, statement: str, individual: IndividualId) -> int:
    row = connection.execute(statement, (str(individual),)).fetchone()
    return int(row[0])


def _appearances_of(
    connection: sqlite3.Connection,
    individual: IndividualId,
    sighted: Iterable[tuple[TrackId, SequenceId]],
) -> frozenset[domain.Appearance]:
    # An animal is seen with an individual as its sighting or as the subject of a counting answer.
    return frozenset(
        domain.Appearance(sequence=sequence, track=track) for track, sequence in sighted
    ) | frozenset(
        domain.Appearance(
            sequence=SequenceId(UUID(str(sequence))),
            track=None if track is None else TrackId(UUID(str(track))),
        )
        for sequence, track in connection.execute(_ANSWERED_APPEARANCES, (str(individual),))
    )


def _photos_of(
    connection: sqlite3.Connection, individual: Individual
) -> tuple[domain.ReferencePhoto, ...]:
    rows = connection.execute(
        "SELECT id, flank, best, added_at, medium, record FROM reference_photo"
        " WHERE individual = ? ORDER BY added_at, id",
        (str(individual.id),),
    ).fetchall()
    return tuple(
        domain.ReferencePhoto(
            id=domain.ReferencePhotoId(UUID(str(photo))),
            individual=individual.id,
            flank=Flank(str(flank)),
            best=bool(best),
            added_at=dt.datetime.fromisoformat(str(added_at)),
            medium=MediaId(UUID(str(medium))),
            record=RecordId(UUID(str(record))),
            act=individual.record,
        )
        for photo, flank, best, added_at, medium, record in rows
    )


def _photos_named(
    connection: sqlite3.Connection, photos: Iterable[domain.ReferencePhotoId]
) -> tuple[domain.ReferencePhoto, ...]:
    # A photo shows under one individual at a time, and a later merge may have sent it on, so the
    # photos that a merge moved are read by identifier, wherever they show now, in the order of
    # the merge's own list of them. Each carries the act and the individual of its last record,
    # which the next version replaces (D-580).
    found = [
        domain.ReferencePhoto(
            id=domain.ReferencePhotoId(UUID(str(photo))),
            individual=IndividualId(UUID(str(individual))),
            flank=Flank(str(flank)),
            best=bool(best),
            added_at=dt.datetime.fromisoformat(str(added_at)),
            medium=MediaId(UUID(str(medium))),
            record=RecordId(UUID(str(record))),
            act=RecordId(UUID(str(act))),
        )
        for each in sorted(photos, key=str)
        for photo, flank, best, added_at, medium, individual, record, act in connection.execute(
            "SELECT p.id, p.flank, p.best, p.added_at, p.medium, p.individual, p.record, c.act"
            " FROM reference_photo p JOIN reference_photo_change c ON c.id = p.record"
            " WHERE p.id = ?",
            (str(each),),
        )
    ]
    return tuple(found)


def _characteristic_of(
    connection: sqlite3.Connection, characteristic: CharacteristicId, row: tuple[object, ...]
) -> Characteristic:
    species, wording, record = row
    number = connection.execute(
        "SELECT number FROM catalogue_version WHERE id = ?", (str(record),)
    ).fetchone()
    return Characteristic(
        id=characteristic,
        species=SpeciesId(UUID(str(species))),
        wording=domain.wording_from_json(json.loads(str(wording))),
        version=1 if number is None else int(number[0]),
        record=RecordId(UUID(str(record))),
        supersedes=None,
    )


def _wording_of(column: object) -> MultilingualText:
    # A name or a definition is a wording in Annotation's file, as the founding subscriber writes
    # it and as UC-43 will write a change (D-806, D-807).
    return domain.wording_from_json(json.loads(str(column)))


def _models_of(column: object) -> frozenset[ModelId]:
    # An answer's row keeps the models of its accepted values as a JSON list, which a version
    # or a new acceptance copies, since the answer's record names them and no other row does
    # (UC-02 V5.4, D-265).
    return frozenset(ModelId(UUID(str(text))) for text in json.loads(str(column)))


def _choice_view(offered: _OfferedValue) -> ChoiceView:
    # The original stands as its author wrote it, with each translation beside it (D-806 to D-808).
    name = _wording_of(offered.name)
    definition = None if offered.definition is None else _wording_of(offered.definition)
    return ChoiceView(
        value=offered.value,
        name=name.original,
        name_translations=translations_of(name),
        definition=None if definition is None else definition.original,
        definition_translations=() if definition is None else translations_of(definition),
        scientific_name=offered.scientific_name,
        rank=offered.rank,
        shown_first=offered.shown_first,
        last_answered_at=offered.last_answered_at,
    )


def _tidy_wording(wording: str) -> str:
    # A wording keeps one space between its words, so the list never holds two copies that
    # differ only in their spacing (UC-49 V4.2).
    text = " ".join(wording.split())
    if not text:
        message = "a characteristic needs a wording"
        raise ValueError(message)
    return text


_NOTICE_INPUT: Final = "assignment"
"""The input that names an assignment without a notice (get_assignment_notice)."""

# A box's kind in the file says who made it, and the screen shows the same three origins
# (UC-02 V1.5): the detector's box, the person's own and the box that PACHA filled between two.
_BOX_ORIGINS: Final = MappingProxyType(
    {
        BoxKind.DETECTED.value: BoxOrigin.PROPOSED_BY_DETECTOR,
        BoxKind.PLACED.value: BoxOrigin.PLACED_BY_PERSON,
        BoxKind.FILLED.value: BoxOrigin.FILLED_BY_PACHA,
    }
)


# The origin that the window names for a box that she fixed or drew gives the kind that the file
# keeps. The detector's own box is no box of hers, so it has no entry (UC-16 V1.1).
_KIND_OF_ORIGIN: Final = MappingProxyType(
    {BoxOrigin.PLACED_BY_PERSON: BoxKind.PLACED, BoxOrigin.FILLED_BY_PACHA: BoxKind.FILLED}
)


def _is_cut_of(proposal: PartitionProposal, ranks: Mapping[SequenceId, int]) -> bool:
    """Tell whether each batch holds the priority that a cut of the ranked set gives it (D-533).

    A proposal names no set. A station's batch has no priority, so the ranks of a set that she
    locks beside the station never reach it.
    """
    return all(
        batch.priority == min((ranks[s] for s in batch.sequences if s in ranks), default=None)
        for batch in proposal.batches
    )


def _holding_period(column: str) -> Interval[dt.datetime]:
    """Read a period of instants from the text that a column keeps.

    Args:
        column: The JSON text of ``interval_to_json``, which the column of a held field keeps.

    Returns:
        The period, open while its end is null.
    """
    kept = json.loads(column)
    end = kept["end"]
    return Interval(
        dt.datetime.fromisoformat(kept["start"]),
        None if end is None else dt.datetime.fromisoformat(end),
    )


def _file_state(state: FileState | None) -> FileState:
    """Give the state of a medium's file, which is available while no record says otherwise.

    Media writes the state of a file when it changes, so a medium that never changed has none
    (UC-02 V15.1).
    """
    return FileState.AVAILABLE if state is None else state


def _box_view(row: tuple[object, ...]) -> BoxView:
    """Give one row of the table «bounding_box» as the screen shows the box.

    The row holds the medium, the instant in microseconds, the box as a JSON list, the kind and
    the score.
    """
    medium, instant, box, kind, _ = row
    x, y, width, height = (float(part) for part in json.loads(str(box)))
    return BoxView(
        medium=MediaId(UUID(str(medium))),
        instant=None if instant is None else dt.timedelta(microseconds=int(str(instant))),
        box=Box(bbox_x=x, bbox_y=y, bbox_width=width, bbox_height=height),
        origin=_BOX_ORIGINS.get(str(kind), BoxOrigin.PLACED_BY_PERSON),
        suggestion=False,
    )


def _same_figures(learned: LearnedCalibration, preview: CalibrationPreview) -> bool:
    # The preview's figures must be those that the checked answers on this computer teach now;
    # a figure that moved means answers arrived or changed while she reviewed (UC-47 E5).
    values = learned.values()
    now = {
        (str(row.person), str(row.species_group), *_figures(row))
        for row in values.group_reliabilities
    } | {(str(row.person), str(row.field), *_figures(row)) for row in values.field_reliabilities}
    shown = {
        (str(row.person), str(row.group), *_shown(row)) for row in preview.group_reliabilities
    } | {(str(row.person), str(row.field), *_shown(row)) for row in preview.field_reliabilities}
    return now == shown


def _figures(row: GroupReliability | FieldReliability) -> tuple[object, ...]:
    # Nine decimals stand far beyond what the screen shows and far below the rounding of a sum.
    return (_rounded(row.value), _rounded(row.easy_score), _rounded(row.hard_score), row.at_bound)


def _shown(row: dtos.GroupReliability | dtos.FieldReliability) -> tuple[object, ...]:
    return (
        _rounded(row.reliability),
        _rounded(row.easy_score),
        _rounded(row.hard_score),
        row.at_bound,
    )


def _rounded(value: float | None) -> float | None:
    return None if value is None else round(value, 9)


def _stays_sensitive(dropped: Iterable[SpeciesId]) -> SensitiveSpeciesStaysSensitive:
    # The command and the preview refuse a dropped listed species with one message (UC-37 E5).
    listed = ", ".join(sorted(str(each) for each in dropped))
    message = f"the species {listed} are listed as Vulnerable or worse and stay sensitive"
    return SensitiveSpeciesStaysSensitive(message)
