"""The DTOs of the catalog: the data that the operations receive and return.

Each DTO is a frozen Pydantic model in strict mode, which checks the data at the local API's
boundary (D-1047). Inside a DTO, a list of the catalog becomes a tuple and a set a frozenset, so a
DTO stays immutable and fits in a set (C8 of D-1066).

tools/skeletons writes this file from the operations catalog.
"""

# pylint: disable=too-many-lines  # The generator writes every item of the design here.

import datetime as dt
from typing import Self

from pydantic import ConfigDict, model_validator

from pacha.shared_kernel import enumerations
from pacha.shared_kernel.enumerations import (
    AcceptanceScope,
    AcceptanceTargetKind,
    AccountKind,
    AdjustmentKind,
    AdmittedAccounts,
    AgreementMark,
    AnalysisInputKind,
    AnalysisInputsChoice,
    AnswerGranularity,
    AnswerKind,
    AnswerOrigin,
    AnswerSource,
    ArrivalClockSource,
    AssignmentKind,
    AssignmentState,
    AuditModel,
    BackupMode,
    BackupPlaceKind,
    BatchKind,
    BatchState,
    BlockReason,
    BoxChangeKind,
    BoxLeftOutReason,
    BoxOrigin,
    CalibratedValue,
    CameraEventKind,
    CameraMetadataField,
    CameraState,
    CardProblem,
    CategoryAction,
    CategoryMark,
    CategoryWarning,
    ChangeKind,
    CheckpointRefusalReason,
    ClientAudience,
    ClientProblem,
    ClosureReason,
    ConfidenceBand,
    ConfigurationProblemKind,
    ConflictFixKind,
    ConnectionFailure,
    ContributorKind,
    ControlPhotoSource,
    CoordinateProblemKind,
    CopyProblem,
    CorrectionGrouping,
    Covariate,
    CrashCause,
    CriterionKind,
    CutKind,
    DateConflictKind,
    DayMark,
    DayOrNight,
    DeletedEntryAction,
    DeletionBlocker,
    DeletionReach,
    DeletionState,
    DeploymentMark,
    DeploymentState,
    DeploymentWarning,
    DestinationProblemKind,
    DestructiveEffect,
    DiscardSuggestion,
    DiskLockState,
    DoubtKind,
    DownloadFault,
    EffortExclusionKind,
    EndCause,
    EpicollectConnectionState,
    ErasedItemKind,
    ErasedMark,
    EvaluationDesign,
    EvaluationLevel,
    EvaluationReviewState,
    EvaluationState,
    EvidenceLevel,
    ExchangeOutcome,
    ExclusionReason,
    ExpertsCheckTrigger,
    ExportLeftOutReason,
    ExportPart,
    ExportProblemKind,
    ExportPurpose,
    F1DropStatus,
    FeasibilityKind,
    FieldKind,
    FieldProgress,
    FieldReaders,
    FieldRefusalReason,
    FieldState,
    FieldStateFilter,
    FileKind,
    FileProblem,
    FileState,
    FilesWithoutTimeChoice,
    FinalityCase,
    Flank,
    FolderKind,
    FolderState,
    FreeSpaceInterruption,
    GroundKind,
    GroupingKind,
    GuidePartName,
    HandBackReason,
    Hardware,
    HeavyTaskKind,
    HistoryEvent,
    HoldingLostReason,
    IndividualAnswerKind,
    IndividualState,
    InferenceRunState,
    InterfaceLanguage,
    ItemWarning,
    KeptReason,
    KitRefusalReason,
    LeftOutKind,
    LeftOutReason,
    LevelOfMeasurement,
    ListedApartReason,
    MapMetric,
    MatchKind,
    MediaContent,
    MediaExclusionReason,
    MediaFileStatus,
    MediaInput,
    MediaKind,
    MediaProblem,
    MergeRefusalReason,
    MissingEvaluationReason,
    ModelKind,
    ModelState,
    ModelUseKind,
    ModelUseRole,
    NoAlphaReason,
    NoProposalsReason,
    NotCountedReason,
    NothingToTrainOnReason,
    NoticeKind,
    NotReadableBecause,
    NotUnseenReason,
    PackageMark,
    PartitionCriterion,
    PendingItemKind,
    PeopleMediaChoice,
    PersonStatus,
    PlaceKind,
    QuestionChange,
    RankingExclusionReason,
    RankingMeasure,
    RateWarningKind,
    ReadBy,
    RecommendationCriterion,
    RecommendedVerdict,
    RefusalReason,
    RefusedActReason,
    RegistrationOutcomeKind,
    ReopenCause,
    RequiredAccount,
    RestartReason,
    RestoreConflictKind,
    RetrainingState,
    RetrievalResult,
    ReviewHolding,
    ReviewReason,
    ReviewStatus,
    RFormat,
    RInputsKind,
    Role,
    RunAct,
    RunDeletionReason,
    RunKind,
    RunPlaceKind,
    SamplingDesign,
    ScheduleFrequency,
    ScopeLevel,
    SecurityAct,
    SequenceMark,
    SequenceState,
    SequenceWhere,
    Severity,
    SpeciesBasis,
    SplitCheck,
    SplitNoteKind,
    SplitPart,
    StageName,
    StopReason,
    StorageKind,
    StorageUnit,
    SuggestionReason,
    SurveyState,
    TargetOutcome,
    TaskAction,
    TaskKind,
    TaskState,
    TaxonRank,
    TestsRan,
    ThreatCategory,
    ThreatList,
    ThresholdMark,
    TimeGrouping,
    TimestampIssueKind,
    TrackKind,
    TrainingAnswer,
    TrainingRunState,
    TrainingSetting,
    UnappliedReason,
    UndoRefusalReason,
    UnfairSplitReason,
    UnreadableReason,
    UntestedMark,
    ValidationFailureReason,
    ValidationMethod,
    ValueStatus,
    VerdictValue,
    ViolationSeverity,
    VisitAction,
    VisitAnswerKind,
    WaitingReason,
    WaitsFor,
    WarningKind,
    WeekMeasure,
    WithheldItem,
)
from pacha.shared_kernel.frozen import FrozenModel
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    BackupPlaceId,
    BatchCode,
    BatchId,
    BoundingBoxId,
    CalibrationId,
    CameraEventId,
    CameraId,
    CardId,
    CharacteristicId,
    ClientId,
    ComputerId,
    ComputerKeyId,
    DatasetVersionId,
    DeploymentGroupId,
    DeploymentId,
    DetectorId,
    EpicollectEntryId,
    EvaluationId,
    FieldOfASequenceId,
    FieldValueId,
    ImportDoubtId,
    IndividualId,
    InferenceRunId,
    MediaId,
    MemoryCardId,
    MergeId,
    MessageId,
    ModelId,
    NoticeId,
    ObservationFieldId,
    ObservationId,
    OrganisationId,
    PersonId,
    PrioritisedSetId,
    PublishedPackageId,
    PurposeId,
    RecordId,
    RetrainingRequestId,
    RuleVersionNumber,
    SequenceId,
    SpeciesGroupId,
    SpeciesId,
    StationId,
    StorageAccountId,
    StoragePlaceId,
    SurveyId,
    TaskId,
    TaxonomicGroupId,
    ThreatCategoryProposalId,
    TrackId,
    TrainingRunId,
    VisitId,
)


class BinnedMedia(FrozenModel):
    """Holds the binned media, a part of the absent media."""

    count: int
    erase_on: dt.date


class AbsentMedia(FrozenModel):
    """Holds the absent media, a part of the dataset version report."""

    awaiting_restore: int
    lost: int
    in_bin: tuple[BinnedMedia, ...]
    erased: int
    retained: int


class CategoryProposal(FrozenModel):
    """Holds the category proposal, a part of the acceptance review."""

    category: FieldValueId
    recommended_threshold: float | None
    precision: float | None
    recall: float | None
    coverage: float | None
    test_tracks: int
    mark: ThresholdMark | None
    automatable: bool


class DecisionNotice(FrozenModel):
    """Holds the decision notice, a part of the acceptance review."""

    expert: PersonId
    since: dt.datetime


class MethodStatement(FrozenModel):
    """Holds the method statement, a part of the effort report."""

    name: str
    plain_words: str


class TargetReading(FrozenModel):
    """Holds the target reading, a part of the acceptance review."""

    target: AcceptanceTargetKind
    outcome: TargetOutcome
    figure: float
    range_low: float
    range_high: float


class RecommendedVerdictReading(FrozenModel):
    """Holds the recommended verdict reading, a part of the evaluation review."""

    verdict: RecommendedVerdict
    targets: frozenset[TargetReading]


class TargetChange(FrozenModel):
    """Holds the target change, a part of the acceptance review."""

    target: AcceptanceTargetKind
    value_when_judged: float
    value_in_force: float


class AcceptanceReview(FrozenModel):
    """Holds the acceptance review that get_acceptance_review returns."""

    model: ModelId
    evaluation: EvaluationId
    categories: tuple[CategoryProposal, ...]
    detection_threshold: float | None
    validation_stations: frozenset[StationId]
    test_stations: frozenset[StationId]
    other_decider: DecisionNotice | None
    targets: frozenset[TargetReading]
    recommended: RecommendedVerdictReading
    targets_changed_since: frozenset[TargetChange]
    minimum_test_tracks: int
    f1_drop_status: F1DropStatus
    f1_drop_compared_with: ModelId | None
    model_put_in_use_since: ModelId | None
    changed_test_tracks: int
    station_spread: float | None
    methods: frozenset[MethodStatement]


class TargetInForce(FrozenModel):
    """Holds the target in force, a part of the acceptance targets."""

    target: AcceptanceTargetKind
    value: float
    replaces: float | None
    default: float


class AcceptanceTargets(FrozenModel):
    """Holds the acceptance targets that get_acceptance_targets returns."""

    version: int
    targets: frozenset[TargetInForce]
    signed_by: PersonId
    signed_at: dt.datetime


class CategoryThreshold(FrozenModel):
    """Holds the category threshold that accept_model receives."""

    category: FieldValueId
    threshold: float | None


class ThresholdFigures(FrozenModel):
    """Holds the threshold figures that get_threshold_figures returns."""

    category: FieldValueId
    threshold: float
    precision: float | None
    recall: float | None
    coverage: float | None


class AcceptedModelSummary(FrozenModel):
    """Holds the accepted model summary that get_accepted_model returns."""

    model: ModelId
    version: str
    state: ModelState
    thresholds: frozenset[CategoryThreshold]
    metrics: frozenset[ThresholdFigures]
    automated_categories: frozenset[str]
    suggestion_categories: frozenset[str]
    accepted_by: PersonId
    accepted_at: dt.datetime


class AcceptedProposals(FrozenModel):
    """Holds the accepted proposals, a part of the label quality."""

    person: PersonId
    model: ModelId
    label_count: int


class AcceptedRank(FrozenModel):
    """Holds the accepted rank of a species group with the group itself, a part of the parameters.

    An item without an identifier forms a group, as a CharacteristicEdit without one adds a
    characteristic. An item gives its group whole, so a species that it leaves out leaves the
    group (UC-37 main.1, D-294).
    """

    species_group: SpeciesGroupId | None
    name: str
    rank: TaxonRank
    species: frozenset[SpeciesId]


class AccessReach(FrozenModel):
    """Holds the access reach that get_access_reach returns."""

    wording: str
    blocked_by_administrator: bool
    client_may_be_full: bool = False


class ActivityLine(FrozenModel):
    """Holds the activity line, a part of the pending work."""

    what: str
    subject: str
    at: dt.datetime


class BinCount(FrozenModel):
    """Holds the bin count, a part of the analysis results."""

    bin: str
    count: int


class OverlapCoefficient(FrozenModel):
    """Holds the overlap coefficient, a part of the activity pattern."""

    value: float
    bootstrap_low: float
    bootstrap_high: float


class ActivityPattern(FrozenModel):
    """Holds the activity pattern that get_activity_pattern returns."""

    species: str
    clock_time_curve: tuple[BinCount, ...]
    sun_time_curve: tuple[BinCount, ...]
    overlap: OverlapCoefficient | None


class AddresseeNotice(FrozenModel):
    """Holds the addressee notice that get_addressee_notice returns."""

    person: str
    reads_after_answering: bool


class AgreeingCombination(FrozenModel):
    """Holds the agreeing combination, a part of the finality requirement."""

    annotators: int
    experts: int
    confidence: float


class BatchBoxScore(FrozenModel):
    """Holds the batch box score, a part of the box agreement."""

    batch: BatchId
    score: float
    animals: int


class BoxLeftOut(FrozenModel):
    """Holds the box left out, a part of the box agreement."""

    reason: BoxLeftOutReason
    animals: int


class BoxAgreement(FrozenModel):
    """Holds the box agreement, a part of the agreement report."""

    box_score: float | None
    no_blind_batch: bool
    blind_batch_scores: tuple[BatchBoxScore, ...]
    mean_overlap: float | None
    reference_overlap: float
    animals_left_out: tuple[BoxLeftOut, ...]
    keep_or_fix_alpha: float | None
    boxes_kept_share: float
    boxes_corrected_share: float
    both_kept_share: float
    both_corrected_share: float
    split_share: float


class ConfusedPair(FrozenModel):
    """Holds the confused pair, a part of the agreement report."""

    field: ObservationFieldId
    value_a: str
    value_b: str
    sequences_explained: int


class DisagreeingSequence(FrozenModel):
    """Holds the disagreeing sequence, a part of the agreement report."""

    sequence: SequenceId
    field: ObservationFieldId
    values: frozenset[str]


class LineChance(FrozenModel):
    """Holds the line chance, a part of the field alpha figure."""

    line: float
    chance_below: float


class PersonShare(FrozenModel):
    """Holds the person share, a part of the field alpha figure."""

    person: PersonId
    share: float


class AgreementScope(FrozenModel):
    """Holds the agreement scope that get_agreement_figures receives."""

    surveys: frozenset[SurveyId]
    deployments: frozenset[DeploymentId]
    batches: frozenset[BatchId]
    people: frozenset[PersonId]
    period_start: dt.date | None
    period_end: dt.date | None


class VersionFigure(FrozenModel):
    """Holds the version figure, a part of the field alpha figure."""

    version_name: str
    scope: AgreementScope
    taxon_rank: TaxonRank | None
    alpha: float


class FieldAlphaFigure(FrozenModel):
    """Holds the field alpha figure, a part of the agreement report.

    The share of not visible answers is filled only for a field whose level of measurement is
    ordinal.
    """

    field: ObservationFieldId
    value: str | None
    level_of_measurement: LevelOfMeasurement
    alpha: float | None
    interval_low: float | None
    interval_high: float | None
    chance_below_lines: tuple[LineChance, ...]
    raw_agreement: float
    mark: AgreementMark | None
    sequences_with_several_answers: int
    sequences_with_one_answer: int
    discarded_answers: int
    review_or_superseded_answers: int
    unknown_share: float
    not_visible_share: float | None
    unknown_share_by_person: tuple[PersonShare, ...]
    no_alpha_reason: NoAlphaReason | None
    latest_version_figure: VersionFigure | None


class TrackAgreement(FrozenModel):
    """Holds the track agreement, a part of the agreement report."""

    alpha: float
    mean_overlap: float


class AgreementReport(FrozenModel):
    """Holds the agreement report that get_agreement_figures returns."""

    fields: tuple[FieldAlphaFigure, ...]
    box_agreement: BoxAgreement
    track_agreement: TrackAgreement | None
    disagreements: tuple[DisagreeingSequence, ...] | None
    confused_pairs: tuple[ConfusedPair, ...] | None
    withheld: frozenset[WithheldItem]


class AllowedDates(FrozenModel):
    """Holds the allowed dates that get_allowed_event_dates returns.

    The earliest last date verified working is filled for a Deployed camera: the later of its
    deployment's start and its last medium with a confirmed time.
    """

    earliest: dt.date
    latest: dt.date
    earliest_last_verified_working: dt.date | None


class AnalysisFile(FrozenModel):
    """Holds the analysis file, a part of the analysis files."""

    kind: FileKind
    content: bytes


class FileStamp(FrozenModel):
    """Holds the file stamp, a part of the analysis files."""

    date: dt.date
    survey: SurveyId | None
    evidence_level: EvidenceLevel
    methods: tuple[str, ...]
    consensus_rule_version: int
    calibration_version: int
    final_fields_read: int


class AnalysisFiles(FrozenModel):
    """Holds the analysis files that get_analysis_files returns."""

    pdf: AnalysisFile
    spreadsheet: AnalysisFile
    stamp: FileStamp


class Period(FrozenModel):
    """Holds the period that get_period_without_work_check receives."""

    start: dt.date
    end: dt.date


class AnalysisFilters(FrozenModel):
    """Holds the analysis filters that get_analysis receives."""

    survey: SurveyId | None
    deployment_groups: frozenset[DeploymentGroupId]
    cameras: frozenset[CameraId]
    period: Period | None
    taxa: frozenset[str]
    observation_types: frozenset[TrackKind]
    evidence_level: EvidenceLevel
    independence_interval: dt.timedelta
    sex: str | None
    life_stage: str | None
    individual: IndividualId | None
    minimum_effort: int
    cards: frozenset[CardId]
    included_deployments: frozenset[DeploymentId]


class AnalysisInputFile(FrozenModel):
    """Holds the analysis input file, a part of the analysis inputs."""

    name: str
    kind: AnalysisInputKind
    evidence_level: EvidenceLevel
    script: str


class ReleaseRecord(FrozenModel):
    """Holds the release record, a part of the analysis inputs."""

    consensus_rule_version: int
    record_files_read: int
    last_cloud_connection: dt.datetime
    signed_by: PersonId


class AnalysisInputs(FrozenModel):
    """Holds the analysis inputs that get_analysis_inputs returns."""

    files: tuple[AnalysisInputFile, ...]
    release_record: ReleaseRecord


class ExportScope(FrozenModel):
    """Holds the export scope that list_scope_species receives."""

    surveys: frozenset[SurveyId]
    deployments: frozenset[DeploymentId]
    period: Period | None


class AnalysisInputsRequest(FrozenModel):
    """Holds the analysis inputs request that export_analysis_inputs receives.

    The species is filled for detection histories and capture histories, and empty for the camtrapR
    record table.
    """

    scope: ExportScope
    evidence_level: EvidenceLevel
    kind: AnalysisInputsChoice
    species: SpeciesId | None
    occasion_length: int
    covariates: frozenset[Covariate]
    exact_places: bool
    password: str | None
    destination: str


class CategoryFigures(FrozenModel):
    """Holds the category figures, a part of the analysis model used."""

    category: str
    precision: float
    recall: float
    automated: bool


class AnalysisModelUsed(FrozenModel):
    """Holds the analysis model used, a part of the model only analysis."""

    model: ModelId
    name: str
    untested: bool
    categories: tuple[CategoryFigures, ...]


class AnalysisWarning(FrozenModel):
    """Holds the analysis warning, a part of the analysis results."""

    kind: WarningKind
    minimum_set: int | None
    found: int | None


class MapPosition(FrozenModel):
    """Holds the map position, a part of the map deployment."""

    latitude: float
    longitude: float
    generalised: bool


class MapDeployment(FrozenModel):
    """Holds the map deployment, a part of the deployment map."""

    deployment: DeploymentId
    station: str
    position: MapPosition
    mark: DeploymentMark


class DeploymentMap(FrozenModel):
    """Holds the deployment map, a part of the analysis results."""

    deployments: tuple[MapDeployment, ...]


class NaiveOccupancy(FrozenModel):
    """Holds the naive occupancy, a part of the analysis results."""

    species: str
    value: float


class SpeciesCount(FrozenModel):
    """Holds the species count, a part of the analysis results."""

    species: str
    count: int


class DetectionRate(FrozenModel):
    """Holds the detection rate, a part of the species rate."""

    per100_trap_nights: float
    bootstrap_low: float
    bootstrap_high: float
    plain_reading: str
    stations_with_effort: int


class SpeciesDetections(FrozenModel):
    """Holds the species detections, a part of the analysis results and of the file state warning.

    The rate is empty in a warning, which counts detections only.
    """

    species: str
    independent_detections: int
    detection_rate: DetectionRate | None


class AnalysisResults(FrozenModel):
    """Holds the analysis results that get_analysis returns."""

    map: DeploymentMap
    detections: tuple[SpeciesDetections, ...]
    species_list: tuple[SpeciesCount, ...]
    detections_by_month: tuple[BinCount, ...]
    detections_by_hour: tuple[BinCount, ...]
    naive_occupancy: tuple[NaiveOccupancy, ...]
    main_finding: str | None
    warnings: tuple[AnalysisWarning, ...]
    methods: tuple[str, ...]
    evidence_level: EvidenceLevel
    independence_interval: dt.timedelta


class Box(FrozenModel):
    """A rectangle relative to a medium, the model's Box: each value lies between 0 and 1."""

    bbox_x: float
    bbox_y: float
    bbox_width: float
    bbox_height: float


class BoxView(FrozenModel):
    """Holds the box view, a part of the track view."""

    medium: MediaId
    instant: dt.timedelta | None
    box: Box
    origin: BoxOrigin
    suggestion: bool


class AnimalPreview(FrozenModel):
    """Holds the animal preview that get_animal_preview returns."""

    track: TrackId
    frames: tuple[BoxView, ...]


class AnimalView(FrozenModel):
    """Holds the animal view, a part of the animal to identify.

    The flank is empty while no counted answer marks it, because nobody knows the flank before a
    person marks it.
    """

    medium: MediaId
    flank: Flank | None
    file_state: FileState


class ReferencePhotoView(FrozenModel):
    """Holds the reference photo view, a part of the individual candidate."""

    medium: MediaId
    flank: Flank
    file_state: FileState


class IndividualCandidate(FrozenModel):
    """Holds one individual candidate, an item of what list_candidate_individuals returns."""

    individual: IndividualId
    code: str
    reference_photos: tuple[ReferencePhotoView, ...]
    characteristics: frozenset[CharacteristicId]
    seen_at_this_station: bool
    last_seen: dt.datetime | None


class AnimalToIdentify(FrozenModel):
    """Holds the animal to identify that get_next_animal_to_identify returns."""

    animal: TrackId
    field: FieldOfASequenceId
    views: tuple[AnimalView, ...]
    candidates: tuple[IndividualCandidate, ...]


class BackupHeld(FrozenModel):
    """Holds one backup held, an item of what list_backups_kept returns."""

    backup: BackupPlaceId
    place: str
    holds: str
    backed_up_on: dt.date


class AnonymisationWarning(FrozenModel):
    """Holds the anonymisation warning that get_anonymisation_warning returns."""

    effects: tuple[DestructiveEffect, ...]
    backups_holding_files: tuple[BackupHeld, ...]


class BoxSummary(FrozenModel):
    """Holds the box summary, a part of the track summary."""

    media: MediaId
    bbox_x: float
    bbox_y: float
    bbox_width: float
    bbox_height: float
    origin: BoxOrigin


class TrackEdit(FrozenModel):
    """Holds the track edit, a part of the answer."""

    track: TrackId | None
    kind: TrackKind
    boxes: tuple[BoxSummary, ...]


class Answer(FrozenModel):
    """Holds the answer that record_answer receives."""

    kind: AnswerKind
    value: str | None
    rank: TaxonRank | None
    count: int | None
    comment: str | None
    tracks: tuple[TrackEdit, ...]


class AnswerChoice(FrozenModel):
    """Holds the answer choice, a part of the visit changes."""

    visit: VisitId
    question: str
    chosen_source: AnswerSource


class AnswerComparison(FrozenModel):
    """Holds one answer comparison, an item of what list_person_answers returns."""

    answer: ObservationId
    sequence_field: FieldOfASequenceId
    answer_value: str
    leading_answer: str | None
    final_value: str | None
    differs: bool


class AnswerCounts(FrozenModel):
    """Holds the answer counts that get_answer_counts returns."""

    answered: int
    flagged: int
    blank: int


class Doubt(FrozenModel):
    """Names why a person doubts an answer: the review reason and her words.

    An escalation leaves the reason empty.
    """

    reason: ReviewReason | None
    text: str | None


class TrackSummary(FrozenModel):
    """Holds the track summary, a part of the sequence under review."""

    track: TrackId
    number: int
    kind: TrackKind
    boxes: tuple[BoxSummary, ...]


class AnswerView(FrozenModel):
    """Holds one answer view, an item of what list_answers_on_field returns."""

    author: str
    author_role: Role
    kind: AnswerKind
    value: str | None
    rank: TaxonRank | None
    count: int | None
    comment: str | None
    tracks: tuple[TrackSummary, ...]
    flagged: bool
    doubt: Doubt | None
    counted_as_vote: bool
    points: int | None
    not_blind: bool


class AnswerMix(FrozenModel):
    """Holds the answer mix, a part of the field outcome."""

    experts_or_specialists: int
    annotators: int


class OptionStanding(FrozenModel):
    """Holds the option standing, a part of the rule standing."""

    value: str
    points: int
    agreeing_people: int


class RuleStanding(FrozenModel):
    """Holds the rule standing, a part of the field outcome."""

    options: tuple[OptionStanding, ...]
    retirement_threshold: int
    agreeing_people: int


class FieldOutcome(FrozenModel):
    """Holds the field outcome that get_field_outcome returns."""

    field: FieldOfASequenceId
    answer: AnswerView
    state: FieldState
    standing: RuleStanding
    answers_needed: tuple[AnswerMix, ...]
    in_review_queue: bool
    waits_for_another_expert: bool
    was_final_when_answered: bool


class MediaReference(FrozenModel):
    """Holds the media reference that get_media_reference returns."""

    medium: MediaId
    instant: dt.timedelta | None


class MessageView(FrozenModel):
    """Holds the message view that get_last_message returns."""

    message: MessageId | None
    author: str
    author_role: Role | None
    written_at: dt.datetime
    field: str | None
    text: str | None
    text_erased: bool
    reference: MediaReference | None
    addressed_to_me: bool
    waiting_to_be_sent: bool


class ProposalView(FrozenModel):
    """Holds the proposal view, a part of the answered field view."""

    model: ModelId
    value: str
    probability: float
    detection_threshold: float | None
    untested: bool


class AnsweredFieldView(FrozenModel):
    """Holds the answered field view that get_answered_field returns."""

    outcome: FieldOutcome
    proposals: tuple[ProposalView, ...]
    earlier_answers: tuple[AnswerView, ...]
    conversation: tuple[MessageView, ...]
    sequences_left: tuple[SequenceId, ...]


class AnswerLine(FrozenModel):
    """Holds the answer line, a part of the field view."""

    author: PersonId
    value: str
    arrived_at: dt.datetime
    counted: bool
    not_counted_reason: str | None
    not_blind: bool


class AnswerLock(FrozenModel):
    """Holds the answer lock that get_answer_lock returns."""

    locked: bool
    may_add_comment: bool
    may_escalate: bool


class AnswersToMove(FrozenModel):
    """Holds the answers to move that get_answers_to_move returns."""

    answers: int
    to: FieldReaders


class FieldAgreement(FrozenModel):
    """Holds the field agreement, a part of the answer summary."""

    field: ObservationFieldId
    person_match: float
    others_match: float | None
    suggestion: DiscardSuggestion


class AnswerSummary(FrozenModel):
    """Holds the answer summary that get_answer_summary returns."""

    answer_count: int
    fields: tuple[FieldAgreement, ...]


class ArchiveCard(FrozenModel):
    """Holds the archive card, a part of the archive proposal."""

    folder: str
    card_label: str
    first_photo_time: dt.datetime
    file_count: int
    size: int
    visit: VisitId | None
    waiting_reason: WaitingReason | None


class ArchiveSource(FrozenModel):
    """Holds the archive source that get_archive_proposal receives."""

    location: str
    top_folder: str


class FolderMapping(FrozenModel):
    """Holds the folder mapping, a part of the archive confirmation."""

    folder_name: str
    station: StationId


class FolderStation(FrozenModel):
    """Holds the folder station that get_folder_station returns."""

    station: StationId | None
    folder_name: str


class SurveyChoice(FrozenModel):
    """Holds the survey choice, a part of the archive confirmation."""

    deployment: str
    survey: SurveyId | None


class ArchiveConfirmation(FrozenModel):
    """Holds the archive confirmation that import_archive receives."""

    source: ArchiveSource
    confirmed_deployments: frozenset[str]
    survey_choices: tuple[SurveyChoice, ...]
    folder_mappings: tuple[FolderMapping, ...]
    skipped_folders: frozenset[str]


class ArchiveDeploymentProposal(FrozenModel):
    """Holds the archive deployment proposal, a part of the archive proposal."""

    key: str
    deployment: DeploymentId | None
    station: StationId
    survey_name: str | None
    proposed_survey: SurveyId | None
    cards: tuple[ArchiveCard, ...]


class CardVisit(FrozenModel):
    """Holds the card visit that get_card_visit returns."""

    visit: VisitId
    action: VisitAction
    moment: dt.datetime
    camera: CameraId
    deployment: DeploymentId
    deployment_state: DeploymentState
    station: str


class ModelInUse(FrozenModel):
    """Holds the model in use, a part of the classification task."""

    model: ModelId
    name: str
    job: ObservationFieldId
    untested: bool


class ClassificationTask(FrozenModel):
    """Holds the classification task, a part of the card import result."""

    task: TaskId
    models: tuple[ModelInUse, ...]
    sequence_count: int


class FileTimestampIssue(FrozenModel):
    """Holds the file timestamp issue, a part of the card import result."""

    file_name: str
    issue: TimestampIssueKind


class FileView(FrozenModel):
    """Holds one file view, an item of what list_files_outside_period returns."""

    file: str
    file_name: str
    size_bytes: int
    time: dt.datetime | None
    problem: FileProblem | None


class UnreadableVideo(FrozenModel):
    """Holds the unreadable video, a part of the card import result."""

    file_name: str
    reason: UnreadableReason


class CardImportResult(FrozenModel):
    """Holds the card import result that get_card_import_result returns."""

    card: CardId
    visit: CardVisit
    media_recorded: int
    media_copied: int
    sequence_count: int
    deployment_state: DeploymentState
    night_share: float
    unverified_files: tuple[FileView, ...]
    missing_files: tuple[FileView, ...]
    unreadable_videos: tuple[UnreadableVideo, ...]
    files_left_out: tuple[FileView, ...]
    timestamp_issues: tuple[FileTimestampIssue, ...]
    replaced_files: int
    added_files: int
    classification: ClassificationTask
    import_task: TaskId


class WaitingCard(FrozenModel):
    """Holds the waiting card, a part of the archive import result."""

    card_label: str
    reason: WaitingReason


class ArchiveImportResult(FrozenModel):
    """Holds the archive import result that get_archive_import_result returns."""

    imported_cards: tuple[CardImportResult, ...]
    waiting_cards: tuple[WaitingCard, ...]
    discarded_card: str | None
    removed_files: int
    task: TaskId


class ImportEstimate(FrozenModel):
    """Holds the import estimate, a part of the archive proposal."""

    minimum_days: int
    total_size: int
    daily_limit: int


class ArchiveProposal(FrozenModel):
    """Holds the archive proposal that get_archive_proposal returns."""

    registered_deployments: tuple[ArchiveDeploymentProposal, ...]
    new_deployments: tuple[ArchiveDeploymentProposal, ...]
    cards_without_visit: tuple[ArchiveCard, ...]
    unmatched_folders: tuple[str, ...]
    estimate: ImportEstimate


class ArrivalPhotoAnswer(FrozenModel):
    """Holds whether the arrival photo shows the team arriving.

    The answer is a part of the card import request.
    """

    visit: VisitId
    arrival_photo: str
    shows_team_arriving: bool


class ArrivalPhotoQuestion(FrozenModel):
    """Holds the arrival photo question that get_arrival_photo_question returns.

    The question gives three things: the last file that the camera recorded before the visit's
    control photo, named as FileView.file names a file of the card folder; the time that the camera
    wrote on it; and the time typed in the visit.
    """

    visit: VisitId
    arrival_photo: str
    camera_time: dt.datetime
    visit_time: dt.datetime


class ArrivalSummary(FrozenModel):
    """Holds the arrival summary, a part of the calibration preview."""

    expert_confirmed_fields: int
    changed_fields: int
    other_answers: int


class AskableField(FrozenModel):
    """Holds one askable field, an item of what list_askable_fields returns."""

    field: ObservationFieldId
    final_in: int
    refusal: FieldRefusalReason | None


class AssignablePerson(FrozenModel):
    """Holds one assignable person, an item of what list_assignable_people returns."""

    person: PersonId
    roles: frozenset[Role]
    open_load: int
    specialties: frozenset[TaxonomicGroupId]
    access_end: dt.date | None
    time_limit: dt.timedelta | None


class AssignmentEffect(FrozenModel):
    """Holds the assignment effect, a part of the rule effect."""

    assignment: AssignmentId
    batch: BatchCode
    person: str


class AssignmentFilter(FrozenModel):
    """Holds the assignment filter that list_assignments receives."""

    read_by: ReadBy
    batch: BatchId | None
    person: PersonId | None
    state: AssignmentState | None
    period: Period | None


class AssignmentNotice(FrozenModel):
    """Holds the assignment notice that get_assignment_notice returns."""

    assignment: AssignmentId
    kind: NoticeKind
    reason: str | None
    sequences_left: int
    answers_counted: bool


class AssignmentProgress(FrozenModel):
    """Holds the assignment progress, a part of the assignment row."""

    answered: int
    total: int


class AssignmentRow(FrozenModel):
    """Holds one assignment row, an item of what list_assignments returns."""

    # The acts that start from a row, such as the discard of its holder's answers, name the
    # assignment, its holder and its batch by identifier (UC-07 V5, UC-42 V2; D-1114). The
    # batch is None for an escalation whose fields left no review batch, and `batch` is empty.
    assignment: AssignmentId
    holder: PersonId
    batch_id: BatchId | None
    batch: BatchCode
    person: str
    kind: AssignmentKind
    state: AssignmentState
    progress: AssignmentProgress
    issued_by: str
    issued_on: dt.date
    last_answer_on: dt.date | None
    past_notice: bool
    time_left: dt.timedelta | None
    escalated_from: BatchCode | None


class AssignmentSummary(FrozenModel):
    """Holds the assignment summary that get_open_assignment returns.

    The sizes are in bytes.
    """

    assignment: AssignmentId
    batch: BatchId
    code: BatchCode | None
    kind: AssignmentKind | None
    state: AssignmentState
    sequences_left: int | None
    media_size: int | None
    holder: PersonId | None
    sequence_count: int | None


class AttendedRequest(FrozenModel):
    """Holds the attended request, a part of the dataset version report."""

    request: RetrainingRequestId
    reason: str


class AudienceOption(FrozenModel):
    """Holds one audience option, an item of what list_client_audiences returns."""

    audience: ClientAudience
    shows_warning: bool
    people_limit: int | None
    admits: AdmittedAccounts


class AuditFinding(FrozenModel):
    """Holds the audit finding, a part of the calibration preview.

    The field ``preferred_value`` goes beyond the class's design: it gives the value that the
    model prefers, which the saved disagreement names (A131) and the contracts of
    accept_calibration and decline_calibration read as preferredValueOf(a) (Q37, Q9).
    """

    field: FieldOfASequenceId
    sentence: str
    found_by: AuditModel
    confidence: float
    preferred_value: FieldValueId


class AutomationWithdrawalView(FrozenModel):
    """Holds one automation withdrawal view, an item of what list_automation_withdrawals returns."""

    category: str
    withdrawn_by: PersonId
    withdrawn_at: dt.datetime
    reasons: str


class BackgroundTask(FrozenModel):
    """Holds one background task, an item of what list_background_tasks returns."""

    task: TaskId
    kind: TaskKind
    organisation: str | None
    state: TaskState
    units_done: int | None
    units_total: int | None
    time_left: dt.timedelta | None
    speed: float | None
    days_left_at_limit: float | None
    room_on_this_computer: int | None
    result: str | None
    failure: str | None
    kept: str | None
    listed_until: dt.datetime | None
    daily_reminder: bool
    waits_for_other_person: bool
    restart_reason: RestartReason | None
    offered: frozenset[TaskAction]


class BackupPasswordStatus(FrozenModel):
    """Holds the backup password status that get_backup_password_status returns."""

    accepted: bool
    given_on: dt.date | None


class BackupPlaceStatus(FrozenModel):
    """Holds the backup place status that get_backup_place_status returns."""

    place: str
    reachable: bool


class BackupPlaceView(FrozenModel):
    """Holds the backup place view, a part of the backup plan."""

    place: BackupPlaceId
    name: str
    kind: BackupPlaceKind
    keeper: PersonId
    free_space: int | None
    connected: bool
    lost: bool


class DeploymentCopyPlan(FrozenModel):
    """Holds the deployment copy plan, a part of the backup plan."""

    deployment: DeploymentId
    code: str
    file_count: int
    total_size: int


class FileTotals(FrozenModel):
    """Holds the file totals, a part of the backup plan."""

    file_count: int
    total_size: int


class BackupPlan(FrozenModel):
    """Holds the backup plan that get_backup_plan returns."""

    deployments: tuple[DeploymentCopyPlan, ...]
    record_files: FileTotals
    place: BackupPlaceView
    mode: BackupMode


class BackupProgress(FrozenModel):
    """Holds the backup progress that get_backup_progress returns."""

    files_verified: int
    files_missing: int
    cards_that_may_be_erased: frozenset[CardId]


class ErasedHeldItem(FrozenModel):
    """Holds the erased held item, a part of the not yet cleaned place."""

    kind: ErasedItemKind
    label: str


class NotYetCleanedPlace(FrozenModel):
    """Holds the not yet cleaned place, a part of the lost place effect."""

    place: BackupPlaceId
    lost: bool
    still_holds: tuple[ErasedHeldItem, ...]


class BackupRemovals(FrozenModel):
    """Holds the backup removals that get_backup_removals returns."""

    erased_files: tuple[str, ...]
    erased_message_texts: int
    erased_person_files: int
    blanked_record_files: int
    places_not_yet_cleaned: tuple[NotYetCleanedPlace, ...]


class BackupRequest(FrozenModel):
    """Holds the backup request that get_backup_plan receives."""

    deployments: frozenset[DeploymentId]
    cards: frozenset[CardId]
    every_card_not_backed_up: bool
    backup_place: BackupPlaceId
    verify_again: bool
    only_what_the_place_lacks: bool


class DeploymentBackupResult(FrozenModel):
    """Holds the deployment backup result, a part of the backup result."""

    deployment: DeploymentId
    files_verified: int
    backup_place: BackupPlaceId
    verified_on: dt.date
    state: DeploymentState


class TimeRange(FrozenModel):
    """Holds the time range, a part of the restore result."""

    shortest: dt.timedelta
    longest: dt.timedelta


class BackupResult(FrozenModel):
    """Holds the backup result that get_backup_result returns."""

    deployments: tuple[DeploymentBackupResult, ...]
    cards_that_may_be_erased: frozenset[CardId]
    estimated_time: TimeRange | None
    record_files_verified: int
    place_left_not_yet_cleaned_list: bool


class VerifiedCopyView(FrozenModel):
    """Holds the verified copy view, a part of the backup status."""

    place: BackupPlaceId
    place_name: str
    verified_on: dt.date
    files_verified: int


class BackupStatus(FrozenModel):
    """Holds the backup status that get_backup_status returns."""

    deployment: DeploymentId
    copies: tuple[VerifiedCopyView, ...]


class BalanceFigures(FrozenModel):
    """Holds the balance figures, a part of the dataset preview."""

    imbalance: float
    empty_share: float
    people_media_count: int
    people_media_included: bool


class HeightBand(FrozenModel):
    """Holds the height band, a part of the height band metrics."""

    from_metres: int
    to_metres: int


class BandSimilarity(FrozenModel):
    """Holds the band similarity, a part of the species inventory."""

    first: HeightBand
    second: HeightBand
    value: float


class BatchPart(FrozenModel):
    """Holds the batch part, a part of the batch change."""

    sequences: tuple[SequenceId, ...]


class BatchChange(FrozenModel):
    """Holds the batch change that list_batches_after_change receives."""

    kind: ChangeKind
    batches: tuple[BatchId, ...]
    parts: tuple[BatchPart, ...]
    sequences: tuple[SequenceId, ...]
    reason: str | None
    warning_confirmed: bool


class DoubtfulFieldView(FrozenModel):
    """Holds the doubtful field view, a part of the proposed batch."""

    sequence: SequenceId
    field: ObservationFieldId
    reason: ReviewReason


class FieldProgressFigure(FrozenModel):
    """Holds the field progress figure, a part of the batch summary."""

    field: ObservationFieldId
    final: int
    asked: int


class BatchSummary(FrozenModel):
    """Holds one batch summary, an item of what list_created_batches returns."""

    batch: BatchId
    code: BatchCode
    kind: BatchKind
    state: BatchState
    survey: SurveyId
    card_or_station: str | None
    species_group: str | None
    cameras: frozenset[CameraId]
    period: Period
    sequences: int
    doubtful_fields: tuple[DoubtfulFieldView, ...]
    fields: frozenset[ObservationFieldId]
    carries_proposals: bool
    night_share: float
    difficulty: float
    difficulty_reasons: frozenset[str]
    priority: int | None
    progress: tuple[FieldProgressFigure, ...]
    share_complete: float
    answers_still_needed: int
    expected_minutes: dt.timedelta
    holders: frozenset[PersonId]


class BatchChangeResult(FrozenModel):
    """Holds the batch change result that get_batch_change_result returns."""

    batches: tuple[BatchSummary, ...]
    assignments_closed: tuple[AssignmentSummary, ...]
    sequences_freed: int
    answers_discarded: int
    fields_reopened: int
    counted: bool
    earlier_act: str | None


class BatchEffect(FrozenModel):
    """Holds the batch effect, a part of the rule effect."""

    batch: BatchCode
    people_difference: int


class BatchFieldNeed(FrozenModel):
    """Holds one batch field need, an item of what list_batch_field_needs returns."""

    sequence_field: FieldOfASequenceId
    agreeing_answers_needed: int


class EscalationEntry(FrozenModel):
    """Holds the escalation entry, a part of the batch history."""

    assigned_by: str
    holder: str
    escalated_on: dt.date
    progress: AssignmentProgress


class HandBackEntry(FrozenModel):
    """Holds the hand back entry, a part of the batch history."""

    person: str
    handed_back_on: dt.date
    reason: HandBackReason
    note: str | None


class BatchHistory(FrozenModel):
    """Holds one batch history, an item of what list_batch_histories returns."""

    batch: BatchCode
    hand_backs: tuple[HandBackEntry, ...]
    people_replaced: tuple[str, ...]
    escalations: tuple[EscalationEntry, ...]


class BatchHolding(FrozenModel):
    """Holds the batch holding, a part of the sequence view."""

    batch: BatchId
    holds_now: bool


class NamedPerson(FrozenModel):
    """Holds the named person, a part of the batch naming."""

    person: PersonId
    time_limit: dt.timedelta | None


class BatchNaming(FrozenModel):
    """Holds the batch naming that list_room_warnings receives."""

    batch: BatchId
    people: frozenset[NamedPerson]


class BatchNeed(FrozenModel):
    """Holds one batch need, an item of what list_batch_needs returns."""

    batch: BatchId
    answers_needed: int
    more_people_allowed: int


class DurationTerm(FrozenModel):
    """Holds one product of a batch's time estimate, for one kind of sequence (UC-01 main.2).

    The sequences left times the median time are the kind's part of the expected duration
    (D-414).
    """

    sequences: int
    # Empty only while nobody in the organisation has timed a sequence of the kind, so no figure
    # exists to multiply (D-414).
    median_time: dt.timedelta | None
    # Tells the screen to write «tu mediana», since the organisation's median stands in until she
    # has timed 30 sequences of the kind (UC-01 main.2, D-414).
    own_median: bool


class DurationTerms(FrozenModel):
    """Holds the two products of a batch's time estimate, one for each kind of sequence."""

    with_proposals: DurationTerm
    without_proposals: DurationTerm


class BatchOffer(FrozenModel):
    """Holds one batch offer, an item of what list_offered_batches returns."""

    batch: BatchId
    code: BatchCode
    survey: SurveyId
    deployments: frozenset[DeploymentId]
    # An annotator may not call get_deployment, whose detail holds the station's place (QA-0), and
    # a code names a deployment without that place, so the offer carries the codes (D-1114).
    deployment_codes: tuple[str, ...]
    cameras: frozenset[CameraId]
    period: Period
    sequences_left: int
    people_count: int
    carries_proposals: bool
    night_share: float
    difficulty: float
    expected_duration: dt.timedelta
    recommended_by: RecommendationCriterion | None
    # An annotator may not call list_observation_fields, so the offer carries the names of the
    # fields that the batch asks her, in the order of the annotation screen (A92, D-955).
    asked_fields: tuple[str, ...]
    duration_terms: DurationTerms


class BatchOption(FrozenModel):
    """Holds one batch option, a part of the inference options."""

    batch: BatchId
    code: BatchCode
    cards: frozenset[CardId]


class BatchPosition(FrozenModel):
    """Holds the batch position, a part of the sequence under review."""

    position: int
    total: int


class BatchProgress(FrozenModel):
    """Holds the batch progress that get_batch_progress returns."""

    batch: BatchId
    field_progress: tuple[FieldProgress, ...]
    share_complete: float
    holders: frozenset[PersonId]


class BatchSizeRange(FrozenModel):
    """Holds the batch size range that get_batch_size_range returns."""

    min: int
    max: int


class HeldOffBatch(FrozenModel):
    """Holds the held off batch, a part of the batch to distribute."""

    person: PersonId
    note: str


class SilentAssignment(FrozenModel):
    """Holds one silent assignment, an item of what list_silent_assignments returns."""

    assignment: AssignmentId
    batch: BatchId
    person: PersonId
    since: dt.date


class BatchToDistribute(FrozenModel):
    """Holds one batch to distribute, an item of what list_batches_to_distribute returns."""

    batch: BatchId
    kind: BatchKind
    surveys: frozenset[SurveyId]
    deployments: frozenset[DeploymentId]
    cameras: frozenset[CameraId]
    period_start: dt.date
    period_end: dt.date
    sequence_count: int
    asked_fields: frozenset[ObservationFieldId]
    carries_proposals: bool
    priority: int | None
    night_share: float
    difficulty: float
    difficulty_reasons: frozenset[str]
    field_progress: tuple[FieldProgressFigure, ...]
    share_complete: float
    answers_needed: int
    expected_minutes: dt.timedelta
    holders: frozenset[PersonId]
    short_fields: frozenset[FieldOfASequenceId]
    was_handed_back: bool
    silent_assignments: tuple[SilentAssignment, ...]
    open_fields: frozenset[FieldOfASequenceId]
    held_off: HeldOffBatch | None


class BegunVersion(FrozenModel):
    """Holds one begun version, an item of what list_begun_versions returns."""

    author: PersonId
    began_at: dt.datetime
    parent_version: DatasetVersionId
    retraining_request: RetrainingRequestId | None
    version_name: str


class BehaviourShare(FrozenModel):
    """Holds the behaviour share, a part of the behaviour and structure."""

    behaviour: str
    share: float


class LifeStageCount(FrozenModel):
    """Holds the life stage count, a part of the behaviour and structure."""

    life_stage: str
    count: int


class SexRatio(FrozenModel):
    """Holds the sex ratio, a part of the behaviour and structure."""

    males_per_female: float
    interval_low: float
    interval_high: float


class BehaviourAndStructure(FrozenModel):
    """Holds the behaviour and structure that get_behaviour_and_structure returns."""

    behaviour_shares: tuple[BehaviourShare, ...]
    mean_group_size: float
    sex_ratio: SexRatio
    life_stages: tuple[LifeStageCount, ...]


class BehaviourSpanView(FrozenModel):
    """Holds the behaviour span view, a part of the track answer."""

    behaviour: str
    start: dt.timedelta
    end: dt.timedelta


class BestRunsOfRow(FrozenModel):
    """Holds the best runs of row, a part of the field comparison."""

    measure: str
    category: str | None
    runs: frozenset[TrainingRunId]


class MediaSummary(FrozenModel):
    """Holds one media summary, an item of what list_field_missing_media returns."""

    medium: MediaId
    kind: MediaKind
    taken_at: dt.datetime | None
    status: MediaFileStatus | None
    duration: dt.timedelta | None


class OverriddenProposal(FrozenModel):
    """Holds the overridden proposal, a part of the blank under sweep."""

    media: MediaId
    box: BoxSummary
    probability: float


class PlaceSummary(FrozenModel):
    """Holds the place summary, a part of the sequence under review.

    The height band stays empty when the station has no altitude (D-874), as it does in
    SequencePlace and StationPlace.
    """

    station: str
    date: dt.date
    time: dt.time
    height_band: HeightBand | None


class BlankUnderSweep(FrozenModel):
    """Holds the blank under sweep that get_next_blank returns."""

    field: FieldOfASequenceId
    sequence: SequenceId
    media: tuple[MediaSummary, ...]
    place: PlaceSummary
    overridden_proposals: tuple[OverriddenProposal, ...]


class BlockedSequence(FrozenModel):
    """Holds one blocked sequence, an item of what list_sequences_blocking_regroup returns."""

    sequence: SequenceId
    carries_answers: bool
    open_batch: BatchCode | None


class BlockingRun(FrozenModel):
    """Holds one blocking run, an item of what list_blocking_runs returns."""

    run: TrainingRunId | EvaluationId | InferenceRunId
    kind: RunKind
    state: TrainingRunState | EvaluationState | InferenceRunState


class BoxChange(FrozenModel):
    """Holds the box change, a part of the rule effect."""

    observation: ObservationId
    change: BoxChangeKind
    frames: int


class FrameRef(FrozenModel):
    """Holds the frame ref, a part of the box placement."""

    medium: MediaId
    instant: dt.timedelta | None


class TrackStretch(FrozenModel):
    """Holds the track stretch that give_stretch receives."""

    track: TrackId
    first: FrameRef
    last: FrameRef


class BoxDeletion(FrozenModel):
    """Holds the box deletion that delete_boxes receives."""

    reach: DeletionReach
    track: TrackId
    from_frame: FrameRef | None
    stretch: TrackStretch | None


class BoxFigures(FrozenModel):
    """Holds the box figures, a part of the dataset preview."""

    box_sizes: tuple[float, ...]
    crops_per_track: tuple[float, ...]


class BoxPlacement(FrozenModel):
    """Holds the box placement that place_box receives."""

    track: TrackId | None
    frame: FrameRef
    box: Box


class BrokenRule(FrozenModel):
    """Holds one broken rule, an item of what list_broken_consistency_rules returns."""

    rule: str
    part: ObservationFieldId
    severity: Severity


class ImportDoubt(FrozenModel):
    """Holds one import doubt, an item of what list_import_doubts returns.

    Its reason is the sentence that says which visits cannot all be true, or what the deployment
    lacks; its kind keeps the case.
    """

    doubt: ImportDoubtId
    kind: DoubtKind
    reason: str
    proposed_fix: str
    built_deployment: DeploymentId | None
    visit: VisitId | None


class EntryAnswer(FrozenModel):
    """Holds the entry answer, a part of the visit view."""

    question: str
    answer: str
    kept_as_written: bool


class VisitView(FrozenModel):
    """Holds the visit view, a part of the deployment detail."""

    visit: VisitId
    action: VisitAction
    moment: dt.datetime
    camera: CameraId
    camera_on: bool | None
    clock_found_wrong: bool | None
    camera_time_before_correction: dt.datetime | None
    cards_out: frozenset[str]
    cards_in: frozenset[str]
    camera_brought: CameraId | None
    added_by_hand: bool
    no_longer_in_epicollect: bool
    answers: tuple[EntryAnswer, ...]
    changed_by: PersonId | None
    changed_at: dt.datetime | None


class BuiltDeployment(FrozenModel):
    """Holds the built deployment, a part of the import preview."""

    built_deployment: DeploymentId
    camera_label: str
    station_label: str
    start: dt.datetime
    end: dt.datetime | None
    visits: tuple[VisitView, ...]
    doubts: tuple[ImportDoubt, ...]


class CalibrationEntry(FrozenModel):
    """Holds one calibration entry, an item of what list_calibrations returns."""

    calibration: CalibrationId
    saved_by: str
    saved_at: dt.datetime
    counted: bool


class FieldChange(FrozenModel):
    """Holds the field change, a part of the calibration preview."""

    field: FieldOfASequenceId
    sureness: float
    asked: float
    earlier_changes: int


class FieldReliability(FrozenModel):
    """Holds the field reliability, a part of the calibration preview."""

    person: PersonId
    field: ObservationFieldId
    record: float
    reliability: float
    in_use: float
    easy_score: float
    hard_score: float
    at_bound: bool


class GroupReliability(FrozenModel):
    """Holds the group reliability, a part of the calibration preview."""

    person: PersonId
    group: SpeciesGroupId
    record: float
    reliability: float
    in_use: float
    easy_score: float
    hard_score: float
    at_bound: bool


class ModelPrecisionFigure(FrozenModel):
    """Holds the model precision figure, a part of the calibration preview."""

    model: ModelId
    category: str
    precision: float


class PersonWeights(FrozenModel):
    """Holds the person weights, a part of the calibration preview."""

    person: PersonId
    box_weight: float
    span_weight: float


class CalibrationPreview(FrozenModel):
    """Holds the calibration preview that get_calibration_preview returns."""

    calibration: CalibrationId
    replaces: CalibrationId | None
    rule_version: int
    group_reliabilities: tuple[GroupReliability, ...]
    field_reliabilities: tuple[FieldReliability, ...]
    drawing_weights: tuple[PersonWeights, ...]
    model_precisions: tuple[ModelPrecisionFigure, ...]
    flagged_annotators: frozenset[PersonId]
    become_final: tuple[FieldChange, ...]
    stop_being_final: tuple[FieldChange, ...]
    audit: tuple[AuditFinding, ...]
    since_first_computed: ArrivalSummary | None


class CalibrationResult(FrozenModel):
    """Holds the calibration result that get_calibration_result returns."""

    calibration: CalibrationId
    replaces: CalibrationId | None
    rule_version: int
    signed_by: str
    became_final: tuple[FieldChange, ...]
    stopped_being_final: tuple[FieldChange, ...]
    disagreements: tuple[AuditFinding, ...]


class CalibrationSchedule(FrozenModel):
    """Holds the calibration schedule that set_calibration_schedule receives."""

    frequency: ScheduleFrequency
    day: int | None
    hour: dt.time | None


class CameraDetails(FrozenModel):
    """Holds the camera details that create_camera receives."""

    identifier: str
    camera_make: str | None
    camera_model: str | None
    owner: str | None
    serial_number: str | None
    comment: str | None


class CameraEventRecord(FrozenModel):
    """Holds the camera event record that record_camera_event receives."""

    kind: CameraEventKind
    date: dt.date
    last_verified_working: dt.date | None
    reason: str | None


class CameraEventView(FrozenModel):
    """Holds the camera event view, a part of the camera profile.

    The last three fields go beyond the design contract: they give the window the link of
    association A36, «A correction undoes one earlier event», which the core already keeps. An
    event recorded again on an earlier day after an undo sorts before the undone one, so the
    window cannot find the event that stands from the order alone (UC-12 E4, D-622).

    Attributes:
        kind: What happened.
        date: The day it happened.
        reason: The typed reason, for a coordinator only (D-635).
        correcting: Whether the event is a correction.
        event: The event's identifier.
        corrected: The event that a correction undid; None for any other event.
        stands: Whether the event still decides the camera's state: true when it is no
            correction and no correction undid it.
    """

    kind: CameraEventKind
    date: dt.date
    reason: str | None
    correcting: bool
    event: CameraEventId
    corrected: CameraEventId | None
    stands: bool


class CameraGrouping(FrozenModel):
    """Holds the camera grouping, a part of the import preview.

    Attributes:
        camera: The listed camera that the grouping joins; None for a new one.
        proposed_new: Whether the import registers the camera.
        spellings: The texts that the team typed, which the preview shows and counts (D-620).
        labels: The camera as the register reads it by owner and number, which each deployment
            carries, so the window matches her correction to its deployments by these. A listed
            camera registered in another way adds its own identifier, and a new one the
            identifier of each deleted camera of that owner and number.
    """

    camera: CameraId | None
    proposed_new: bool
    spellings: frozenset[str]
    labels: frozenset[str]


class CameraMetadataProposal(FrozenModel):
    """Holds the camera metadata proposal, a part of the card import preview."""

    make: str | None
    model: str | None
    serial_number: str | None


class ClockCorrection(FrozenModel):
    """Holds the clock correction, a part of the camera operation matrix."""

    deployment: DeploymentId
    clock_offset: dt.timedelta


class EffortGap(FrozenModel):
    """Holds the effort gap, a part of the camera operation matrix."""

    deployment: DeploymentId
    kind: LeftOutKind
    since: dt.datetime
    reason: str


class OperationDay(FrozenModel):
    """Holds the operation day, a part of the operation row."""

    day: dt.date
    mark: DayMark | None


class PartialMark(FrozenModel):
    """Holds the partial mark, a part of the operation row."""

    cut_by: CutKind
    nights_outside: int


class OperationRow(FrozenModel):
    """Holds the operation row, a part of the camera operation matrix."""

    deployment: DeploymentId
    days: tuple[OperationDay, ...]
    partial: PartialMark | None
    stands_apart: bool


class TimestampIssue(FrozenModel):
    """Holds the timestamp issue, a part of the camera operation matrix."""

    deployment: DeploymentId
    period: Period


class CameraOperationMatrix(FrozenModel):
    """Holds the camera operation matrix that get_camera_operation_matrix returns."""

    rows: frozenset[OperationRow]
    effort_gaps: frozenset[EffortGap]
    timestamp_issues: frozenset[TimestampIssue]
    clock_corrections: frozenset[ClockCorrection]
    deployments_without_media: frozenset[DeploymentId]


class Position(FrozenModel):
    """A point on Earth in WGS84 decimal degrees, the model's Position."""

    latitude: float
    longitude: float


class StationPlace(FrozenModel):
    """Holds the station place, a part of the deployment summary.

    The generalised position and the height band stay empty when get_camera answers a member
    who is no coordinator, since that member sees the station's code only (D-635), and when the
    station has no position or altitude.
    """

    code: str
    generalised_position: Position | None
    height_band: HeightBand | None
    exact_coordinates: Position | None
    location_name: str | None
    height: float | None
    habitat: str | None


class DeploymentSummary(FrozenModel):
    """Holds one deployment summary, an item of what list_deployments_naming_camera returns."""

    deployment: DeploymentId
    code: str | None
    camera: CameraId | None
    station: StationId
    place: StationPlace | None
    start: dt.datetime
    end: dt.datetime | None
    state: DeploymentState
    trap_nights: int | None


class CameraProfile(FrozenModel):
    """Holds the camera profile that get_camera returns."""

    identifier: str
    camera_make: str | None
    camera_model: str | None
    owner: str | None
    serial_number: str | None
    comment: str | None
    state: CameraState
    events: tuple[CameraEventView, ...]
    deployments: tuple[DeploymentSummary, ...]


class CameraRate(FrozenModel):
    """Holds the camera rate, a part of the human disturbance."""

    camera: CameraId
    per100_trap_nights: float


class CameraRow(FrozenModel):
    """Holds the camera row that create_cameras receives."""

    identifier: str
    camera_make: str | None
    camera_model: str | None
    owner: str | None


class CameraSettings(FrozenModel):
    """Holds the camera settings, a part of the new deployment."""

    camera_delay: dt.timedelta
    capture_setting: str


class CameraStatus(FrozenModel):
    """Holds the camera status that get_camera_status returns."""

    camera: CameraId
    state: CameraState
    station: str | None
    since: dt.date | None


class CameraSummary(FrozenModel):
    """Holds one camera summary, an item of what list_cameras returns."""

    camera: CameraId
    identifier: str
    camera_make: str | None
    camera_model: str | None
    owner: str | None
    state: CameraState
    station: str | None
    deleted: bool


class CancelWarning(FrozenModel):
    """Holds the cancel warning that get_cancel_warning returns."""

    hours_thrown_away: dt.timedelta


class CarcassView(FrozenModel):
    """Holds the carcass view, a part of the deployment detail."""

    supplied: bool
    animal: str | None
    weight: str | None
    state: str | None


class CardGrouping(FrozenModel):
    """Holds the card grouping, a part of the import preview."""

    card_label: str
    proposed_new: bool
    spellings: frozenset[str]


class ControlPhotoTime(FrozenModel):
    """Holds the control photo time that correct_clock receives.

    A str names a file of the card folder, as FileView.file holds it.
    """

    control_photo: MediaId | str
    real_time: dt.datetime | None


class FilePlacement(FrozenModel):
    """Holds the file placement, a part of the card import request."""

    file: str
    deployment: DeploymentId


class CardImportConfirmation(FrozenModel):
    """Holds the card import confirmation that import_card receives."""

    card_folder: str
    visit: VisitId
    grouping_interval: dt.timedelta | None
    time_lapse: bool
    camera_details: CameraMetadataProposal | None
    excluded_files: frozenset[str]
    file_placements: tuple[FilePlacement, ...]
    control_photo_times: tuple[ControlPhotoTime, ...]
    arrival_photo_answers: tuple[ArrivalPhotoAnswer, ...]
    files_without_time: FilesWithoutTimeChoice | None


class ClockErrorOnArrival(FrozenModel):
    """Holds the clock's error on arrival at one visit and where PACHA read it.

    The error is the camera's time minus the real time, and stays empty when PACHA has no evidence
    or still asks about the arrival photo.
    """

    visit: VisitId
    source: ArrivalClockSource
    error: dt.timedelta | None


class IntervalSequenceCount(FrozenModel):
    """Holds the interval sequence count, a part of the card import preview."""

    grouping_interval: dt.timedelta
    sequence_count: int


class MetadataWarning(FrozenModel):
    """Holds the metadata warning, a part of the card import preview."""

    field: CameraMetadataField
    recorded: str | None
    in_photos: str


class TimeSpan(FrozenModel):
    """Holds the time span, a part of the card import preview."""

    first: dt.datetime
    last: dt.datetime


class CardImportPreview(FrozenModel):
    """Holds the card import preview that get_card_import_preview returns."""

    card_label: str
    visit: CardVisit
    other_visit_candidates: tuple[CardVisit, ...]
    file_count: int
    total_size: int
    span: TimeSpan
    carries_gps: bool
    files_outside_period: int
    files_already_imported: int
    clock_errors_on_arrival: tuple[ClockErrorOnArrival, ...]
    grouping_interval: dt.timedelta | None
    sequence_count: int
    suggested_interval: dt.timedelta | None
    interval_chart: tuple[IntervalSequenceCount, ...]
    camera_proposal: CameraMetadataProposal | None
    metadata_warnings: tuple[MetadataWarning, ...]


class CardImportRequest(FrozenModel):
    """Holds the card import request that get_card_import_preview receives."""

    card_folder: str
    grouping_interval: dt.timedelta | None
    time_lapse: bool
    folder_station: StationId | None
    deployment: DeploymentId | None
    excluded_files: frozenset[str]
    file_placements: tuple[FilePlacement, ...]
    control_photo_times: tuple[ControlPhotoTime, ...]
    arrival_photo_answers: tuple[ArrivalPhotoAnswer, ...]


class SequenceLabel(FrozenModel):
    """Holds the sequence label, a part of the card model result."""

    sequence: SequenceId
    scientific_name: str
    model: str
    probability: float
    automated: bool


class CardModelResult(FrozenModel):
    """Holds the card model result that get_card_model_result returns."""

    labelled_sequences: tuple[SequenceLabel, ...]
    listed_apart: tuple[SequenceLabel, ...]
    without_result: tuple[SequenceId, ...]
    detector_found_nothing: tuple[SequenceId, ...]


class CardOption(FrozenModel):
    """Holds one card option, a part of the inference options."""

    card: CardId
    label: str
    deployment: DeploymentId
    period: Period


class CardReadingProblem(FrozenModel):
    """Holds the card reading problem that get_card_reading_problem returns."""

    card_folder: str
    reason: CardProblem


class CarriedFieldView(FrozenModel):
    """Holds the carried field view, a part of the dataset preview."""

    field: ObservationFieldId
    values: frozenset[str]


class RunCategoryFigure(FrozenModel):
    """Holds the run category figure, a part of the category comparison."""

    training_run: TrainingRunId
    precision: float
    recall: float
    f1: float


class CategoryComparison(FrozenModel):
    """Holds the category comparison that get_category_comparison returns."""

    category: str
    run_figures: tuple[RunCategoryFigure, ...]


class YearMonth(FrozenModel):
    """Holds the year month, a part of the recommendation ground."""

    year: int
    month: int


class MonthCorrections(FrozenModel):
    """Holds the month corrections, a part of the category corrections."""

    month: YearMonth
    station_kind: str
    proposals: int
    corrections: int
    correction_rate: float | None
    alert_line_corrections: int | None
    alert_line_rate: float | None
    reaches_line: bool


class CategoryCorrections(FrozenModel):
    """Holds the category corrections, a part of the correction summary."""

    category: FieldValueId
    expected_rate: float | None
    untested_mark: UntestedMark | None
    months: tuple[MonthCorrections, ...]
    corrected_crops: int
    minimum_crops: int


class CategoryRef(FrozenModel):
    """Holds the category ref, a part of the dataset category proposal."""

    field: ObservationFieldId
    value: str


class CategoryCount(FrozenModel):
    """Holds the category count, a part of the dataset version summary."""

    category: CategoryRef
    frames: int | None
    crops: int | None
    tracks: int | None
    sequences: int | None
    deployments: int | None
    stations: int | None
    examples: int | None


class CategoryCrops(FrozenModel):
    """Holds the category crops, a part of the training run check."""

    category: str
    crops: int


class CategoryDecision(FrozenModel):
    """Holds the category decision, a part of the dataset request."""

    category: CategoryRef
    action: CategoryAction
    training_crop_cap: int | None


class CategoryFewData(FrozenModel):
    """Holds the category few data, a part of the evaluation detail."""

    category: FieldValueId
    test_tracks: int
    recall_unseen: float | None


class CategoryLabelCount(FrozenModel):
    """Holds the category label count, a part of the model only analysis."""

    category: str
    count: int


class CategoryMapping(FrozenModel):
    """Holds one category mapping, an item of what list_proposed_category_mappings returns."""

    model_category: str
    mapped_value: FieldValueId


class CategoryMetricFigure(FrozenModel):
    """Holds the category metric figure, a part of the run figures."""

    category: str
    precision: float | None
    recall: float | None
    f1: float | None


class CategoryPerformance(FrozenModel):
    """Holds the category performance, a part of the rate model used."""

    category: str
    precision: float
    recall: float
    automated: bool


class CategoryPreview(FrozenModel):
    """Holds the category preview, a part of the dataset preview."""

    category: CategoryRef
    rank: TaxonRank | None
    frames: int
    crops: int
    tracks: int
    sequences: int
    deployments: int
    stations: int
    night_share: float
    night_media_left_out: int
    warnings: frozenset[CategoryWarning]
    training_tracks: int
    validation_tracks: int
    test_tracks: int
    test_crops: int
    held_back_stations: frozenset[StationId]


class CategoryReading(FrozenModel):
    """Holds the category reading, a part of the evaluation review."""

    category: FieldValueId
    test_tracks: int
    crops: int
    precision: float | None
    recall: float | None
    f1: float | None
    marks: frozenset[CategoryMark]


class CategoryShare(FrozenModel):
    """Holds the category share, a part of the survey drift."""

    category: FieldValueId
    share: float


class ChangedQuestion(FrozenModel):
    """Holds one changed question, an item of what list_changed_questions returns."""

    question: str
    change: QuestionChange


class ChangedSequence(FrozenModel):
    """Holds one changed sequence, an item of what list_changed_sequences returns."""

    sequence: SequenceId
    gained_or_changed_photos: bool
    is_new: bool
    carries_answers: bool
    authors: frozenset[PersonId]


class CharacteristicEdit(FrozenModel):
    """Holds the characteristic edit, a characteristic to add to a species or to correct."""

    species: SpeciesId
    characteristic: CharacteristicId | None
    wording: str


class CharacteristicView(FrozenModel):
    """Holds one characteristic view, an item of what list_characteristics returns."""

    characteristic: CharacteristicId
    wording: str


class ChecklistItem(FrozenModel):
    """Holds the checklist item, a part of the founding summary."""

    step: str
    marked: bool


class CheckpointRefusal(FrozenModel):
    """Holds the checkpoint refusal that get_checkpoint_refusal returns."""

    checkpoint_refusal_reason: CheckpointRefusalReason


class CheckPrecision(FrozenModel):
    """Holds the check precision that get_check_precision returns."""

    sequences: int
    margin: float


class ChoiceNotice(FrozenModel):
    """Holds the choice notice, a part of the model comparison."""

    expert: PersonId
    since: dt.datetime


class ChosenEpochs(FrozenModel):
    """Holds the chosen epochs, a part of the training run check."""

    epochs: int
    from_run: TrainingRunId | None


class ClientCheck(FrozenModel):
    """Holds the client check that get_client_check returns."""

    problems: frozenset[ClientProblem]
    page_to_open: str | None


class ClientGuideStep(FrozenModel):
    """Holds one client guide step, an item of what list_client_guide_steps returns."""

    page: str
    instruction: str
    confirmed_by_founder: bool


class ClientInForce(FrozenModel):
    """Holds the organisation's client in force, which get_storage_client returns."""

    storage: StorageKind
    client_id: ClientId
    audience: ClientAudience | None
    secret_expiry: dt.date | None


class ClockJump(FrozenModel):
    """Holds the clock jump, a part of the clock check."""

    first_time_after_jump: dt.datetime
    file_count: int
    leaves_period: bool


class ControlPhotoOffer(FrozenModel):
    """Holds the control photo offer, a part of the clock check.

    A str names a file of the card folder, as FileView.file holds it, or the identifier of an
    entry's control photo that no card's import has linked yet (MV1 in docs/design/media.md).
    """

    control_photo: MediaId | str
    source: ControlPhotoSource
    visit: VisitId | None
    time_shown: dt.datetime


class ClockCheck(FrozenModel):
    """Holds the clock check that get_clock_check returns."""

    jumps: tuple[ClockJump, ...]
    control_photo_offers: tuple[ControlPhotoOffer, ...]
    clock_errors_on_arrival: tuple[ClockErrorOnArrival, ...]


class ClosingView(FrozenModel):
    """Holds the closing view that get_assignment_closing returns."""

    assignment: AssignmentId
    state: AssignmentState
    closed_at: dt.datetime
    reason: str | None


class CodeProposal(FrozenModel):
    """Holds the code proposal that get_code_proposal returns."""

    taken: str
    held_by: IndividualState
    proposed: str


class CommentPreview(FrozenModel):
    """Holds the comment preview that get_comment_preview returns."""

    text: str
    readers: tuple[Role, ...]


class TrainingRunConfiguration(FrozenModel):
    """Holds the training run configuration that get_training_run_check receives."""

    dataset_version: DatasetVersionId
    learned_fields: frozenset[ObservationFieldId]
    base_model: ModelId | None
    architecture: str | None
    model_size: str | None
    input_size: int
    batch_size: int
    epochs: int
    patience: int
    learning_rate: float
    continues: TrainingRunId | None


class ComparedRun(FrozenModel):
    """Holds the compared run, a part of the run comparison."""

    training_run: TrainingRunId
    configuration: TrainingRunConfiguration
    chosen_epoch: int


class ComparisonSetting(FrozenModel):
    """Holds the comparison setting that get_comparison_setting returns."""

    current_species_model: ModelId
    comparison_model: ModelId | None
    set_by: PersonId
    set_at: dt.datetime


class ConfigurationProblem(FrozenModel):
    """Holds one configuration problem, an item of what list_configuration_problems returns."""

    problem: ConfigurationProblemKind
    setting: TrainingSetting | None


class IntervalMeasure(FrozenModel):
    """Holds the interval measure, a part of the method figures."""

    value: float
    low: float
    high: float


class ConfirmationByKind(FrozenModel):
    """Holds the confirmation by kind, a part of the validation report.

    A share stays empty while experts checked no answer of its kind, since a share of no answers
    has no value (UC-47 V2).
    """

    accepted_proposal: IntervalMeasure | None
    chosen_by_people: IntervalMeasure | None


class ConflictFix(FrozenModel):
    """Holds the conflict fix that restore_camera receives."""

    kind: ConflictFixKind
    new_identifier: str | None


class ConnectedDevice(FrozenModel):
    """Holds the connected device that get_connected_device returns."""

    computer: ComputerId
    name: str
    in_use: bool
    last_synchronised: dt.datetime
    revoked: bool
    revoked_by: str | None
    revoked_at: dt.datetime | None


class ConnectionState(FrozenModel):
    """Holds the connection state that get_connection_state returns."""

    network_answers: bool
    storage_answers: bool


class ParameterChange(FrozenModel):
    """Holds the parameter change, a part of the consensus rule version."""

    parameter: str
    before: float
    after: float


class NumberFieldLimits(FrozenModel):
    """Holds the number field limits, a part of the rule parameters."""

    field: ObservationFieldId
    range_low: float
    range_high: float
    tolerance: float


class RestrictedFieldAgreement(FrozenModel):
    """Holds the restricted field agreement, a part of the rule parameters."""

    field: ObservationFieldId
    agreeing_answers: int


class SpeciesThreat(FrozenModel):
    """Holds the species threat that get_species_threat returns."""

    species: SpeciesId
    iucn: ThreatCategory | None
    national: ThreatCategory | None
    sensitive: bool


class RuleParameters(FrozenModel):
    """Holds the rule parameters that get_rule_preview receives."""

    ordinary_target: float
    sensitive_target: float
    annotator_starting_reliability: float
    expert_starting_reliability: float
    minimum_agreeing_people: int
    animal_answer_weight: float
    blank_answer_weight: float
    blank_minimum_annotators: int
    detector_blank_weight: float
    answers_before_experts: int
    sensitive_species_experts: int
    annotators_beside_one_expert: int
    individual_needs_expert: bool
    count_tolerance_share: float
    number_field_limits: tuple[NumberFieldLimits, ...]
    restricted_field_agreements: tuple[RestrictedFieldAgreement, ...]
    accepted_ranks: tuple[AcceptedRank, ...]
    threat_categories: tuple[SpeciesThreat, ...]
    sensitive_species: frozenset[SpeciesId]
    blank_audit_share: float
    audit_line: float
    random_check_share: float
    box_match_overlap: float
    accepted_proposals: frozenset[ThreatCategoryProposalId]


class ConsensusRuleVersion(FrozenModel):
    """Holds the consensus rule version that get_consensus_rule returns."""

    version: RuleVersionNumber
    parameters: RuleParameters
    signed_by: str
    signed_at: dt.datetime
    replaced: tuple[ParameterChange, ...]


class ConsultScope(FrozenModel):
    """Holds the consult scope that get_sequence_listing receives."""

    surveys: frozenset[SurveyId]
    stations: frozenset[StationId]
    deployments: frozenset[DeploymentId]
    prioritised_set: PrioritisedSetId | None
    period_start: dt.date | None
    period_end: dt.date | None


class DatasetSplit(FrozenModel):
    """Holds the dataset split, a part of the training run check."""

    held_back: frozenset[StationId]
    validation: frozenset[StationId]
    training: frozenset[StationId]


class TrainingRunCheck(FrozenModel):
    """Holds the training run check that get_training_run_check returns."""

    hardware: Hardware
    epoch_duration: dt.timedelta
    total_duration: dt.timedelta
    gpu_total_duration: dt.timedelta | None
    minimum_crops: int
    category_crops: tuple[CategoryCrops, ...]
    split: DatasetSplit
    has_test_stations: bool
    validation_epochs: ChosenEpochs | None
    seen_stations: frozenset[StationId]
    changed_labels: int
    unchecked_fields: frozenset[ObservationFieldId]
    media_in_bin: tuple[MediaId, ...]


class ContinuationProposal(FrozenModel):
    """Holds the continuation proposal that get_continuation_proposal returns."""

    configuration: TrainingRunConfiguration
    continues: TrainingRunId
    check: TrainingRunCheck
    training_run: TrainingRunId


class WeightsSource(FrozenModel):
    """Holds the weights source, a part of the continued run."""

    run: TrainingRunId
    epoch: int


class ContinuedRun(FrozenModel):
    """Holds the continued run, a part of the training run report."""

    run: TrainingRunId
    checkpoint_epoch: int
    weights_source: WeightsSource | None


class ContributorEntry(FrozenModel):
    """Holds the contributor entry, a part of the survey data."""

    member: PersonId | None
    typed_name: str | None
    typed_kind: ContributorKind | None
    role: str


class ContributorView(FrozenModel):
    """Holds the contributor view, a part of the survey detail.

    A change of the contributors names each account by its person's identifier, so a
    coordinator needs that identifier to keep an account in the new list (UC-35 main-update.1).
    Every other role sees only institutions and members' display names (D-928), so it receives
    no identifier.

    Attributes:
        name: The typed name, or the display name of the member's account.
        kind: Whether the contributor is a person or an institution.
        is_account: Whether the contributor is a member's account.
        role: What the contributor did in the survey.
        member: The member whom the contributor credits; None for a typed name, and for every
            reader who is no coordinator.
    """

    name: str
    kind: ContributorKind
    is_account: bool
    role: str
    member: PersonId | None


class ConversationMessage(FrozenModel):
    """Holds one conversation message, an item of what list_conversation_messages returns."""

    author: PersonId
    role: Role
    sent_at: dt.datetime
    field: ObservationFieldId
    instant: dt.timedelta | None
    text: str | None
    erased: bool
    escalated_from: PersonId | None
    holder: PersonId | None


class HiddenMessageCount(FrozenModel):
    """Holds the hidden message count, a part of the conversation view."""

    field: str
    messages: int


class SequenceHeading(FrozenModel):
    """Holds the sequence heading, a part of the conversation view."""

    station_code: str
    date: dt.date
    time: dt.time
    locality_name: str | None


class ConversationView(FrozenModel):
    """Holds the conversation view that get_conversation returns."""

    sequence: SequenceHeading
    messages: tuple[MessageView, ...]
    hidden_message_counts: tuple[HiddenMessageCount, ...]


class CoordinateProblem(FrozenModel):
    """Holds one coordinate problem, an item of what list_coordinate_problems returns."""

    kind: CoordinateProblemKind
    distance: float | None


class CorrectionGroup(FrozenModel):
    """Holds one correction group, an item of what list_correction_groups returns."""

    grouping: CorrectionGrouping
    survey: SurveyId | None
    deployment: DeploymentId | None
    code: str
    proposals: int
    corrections: int
    correction_rate: float | None


class NewSpeciesCrops(FrozenModel):
    """Holds the new species crops, a part of the correction summary."""

    species: SpeciesId
    crops: int
    minimum_crops: int


class RecommendationGround(FrozenModel):
    """Holds the recommendation ground, a part of the correction summary."""

    kind: GroundKind
    category: FieldValueId | None
    new_species: SpeciesId | None
    month: YearMonth | None
    correction_rate: float | None
    alert_line_rate: float | None


class SurveyDrift(FrozenModel):
    """Holds the survey drift, a part of the correction summary."""

    survey: SurveyId
    confidence_spread: float
    category_shares: tuple[CategoryShare, ...]
    blank_rate: float


class CorrectionSummary(FrozenModel):
    """Holds the correction summary that get_correction_summary returns."""

    model: ModelId
    model_set_at: dt.datetime
    period: Period | None
    sequences_answered: int
    corrections: int
    categories: tuple[CategoryCorrections, ...]
    new_species: tuple[NewSpeciesCrops, ...]
    grounds: tuple[RecommendationGround, ...]
    deployments: tuple[CorrectionGroup, ...]
    new_stations: tuple[str, ...]
    drift: tuple[SurveyDrift, ...]


class CurrentModel(FrozenModel):
    """Holds the current model, a part of the retraining request summary."""

    model: ModelId
    name: str
    set_by: str
    set_at: dt.datetime


class CurrentModelSummary(FrozenModel):
    """Holds the current model summary that get_current_model returns."""

    job: ObservationFieldId
    current: ModelId
    superseded: ModelId | None
    set_by: PersonId
    set_at: dt.datetime


class CurvePoint(FrozenModel):
    """Holds the curve point, a part of the species inventory."""

    stations: int
    species: float


class DatasetCategoryProposal(FrozenModel):
    """Holds one dataset category proposal, an item of what list_category_proposals returns."""

    category: CategoryRef
    training_crops: int
    proposed_action: CategoryAction
    coarser_category: CategoryRef | None
    merged_with: frozenset[CategoryRef]


class DetectorUse(FrozenModel):
    """Holds the detector use, a part of the dataset preview."""

    detector: ModelId
    threshold: float
    sequences_drawn: int


class FailedSplitCheck(FrozenModel):
    """Holds the failed split check, a part of the dataset preview."""

    check: SplitCheck
    station: StationId | None
    test_share: float | None


class FieldAlpha(FrozenModel):
    """Holds the field alpha, a part of the dataset version summary."""

    field: ObservationFieldId
    alpha: float


class LabelQuality(FrozenModel):
    """Holds the label quality, a part of the dataset preview."""

    final_share: float
    expert_share: float
    other_share: float
    agreement: tuple[FieldAlpha, ...]
    unchanged_acceptance_share: float
    accepted_proposals: tuple[AcceptedProposals, ...]


class NearIdenticalGroup(FrozenModel):
    """Holds the near identical group, a part of the dataset preview."""

    stations: frozenset[StationId]
    media: frozenset[MediaId]
    tracks: int


class DatasetStationPlace(FrozenModel):
    """Holds the dataset station place, a part of the split preview."""

    station: StationId
    locality: str
    habitat: str


class StationGroup(FrozenModel):
    """Holds the station group, a part of the split preview."""

    group: int
    stations: frozenset[StationId]


class SplitPreview(FrozenModel):
    """Holds the split preview, a part of the dataset preview."""

    held_back_stations: frozenset[StationId]
    groups: tuple[StationGroup, ...]
    station_places: tuple[DatasetStationPlace, ...]
    checks_passed: frozenset[SplitCheck]
    draws_made: int
    random_order: tuple[StationId, ...]


class UnfairSplitWarning(FrozenModel):
    """Holds the unfair split warning, a part of the dataset preview."""

    reason: UnfairSplitReason
    stations_in_scope: int
    minimum_stations: int


class UnplacedCategory(FrozenModel):
    """Holds the unplaced category, a part of the dataset preview."""

    category: CategoryRef
    stations: frozenset[StationId]


class DatasetPreview(FrozenModel):
    """Holds the dataset preview that get_dataset_preview returns."""

    categories: tuple[CategoryPreview, ...]
    split: SplitPreview
    carried_fields: tuple[CarriedFieldView, ...]
    balance: BalanceFigures
    box_figures: BoxFigures
    detectors: tuple[DetectorUse, ...]
    label_quality: LabelQuality
    unplaced_categories: tuple[UnplacedCategory, ...]
    failed_checks: tuple[FailedSplitCheck, ...]
    fair_split_warning: UnfairSplitWarning | None
    near_identical_groups: tuple[NearIdenticalGroup, ...]
    nothing_to_train_on: NothingToTrainOnReason | None


class DatasetScope(FrozenModel):
    """Holds the dataset scope, a part of the dataset request."""

    surveys: frozenset[SurveyId]
    deployments: frozenset[DeploymentId]
    period: Period | None


class DatasetRequest(FrozenModel):
    """Holds the dataset request that get_dataset_preview receives.

    The evidence level is never models only: a version takes no label from a model alone (I-60,
    UC-08 step 1).
    """

    scope: DatasetScope
    target_fields: frozenset[ObservationFieldId]
    evidence_level: EvidenceLevel
    people_media: PeopleMediaChoice
    parent_version: DatasetVersionId | None
    retraining_request: RetrainingRequestId | None
    decisions: frozenset[CategoryDecision]
    left_out_media: frozenset[MediaId]
    confirmed_without_fair_split: bool


class DetectorUsed(FrozenModel):
    """Holds the detector used, a part of the dataset version report."""

    detector: str
    threshold: float


class EvaluationOfVersion(FrozenModel):
    """Holds the evaluation of version, a part of the dataset version report."""

    evaluation: EvaluationId
    model: str


class MovedMedia(FrozenModel):
    """Holds the moved media, a part of the dataset version report."""

    media: MediaId
    station_then: str
    station_now: str


class ExamplesChange(FrozenModel):
    """Holds the examples change, a part of the parent changes."""

    category: FieldValueId
    in_parent: int
    in_version: int


class NewStationDraw(FrozenModel):
    """Holds the new station draw, a part of the parent changes."""

    station: str
    draw: float
    share: float
    to_test: bool


class ParentChanges(FrozenModel):
    """Holds the parent changes, a part of the dataset version report."""

    categories_added: tuple[FieldValueId, ...]
    categories_removed: tuple[FieldValueId, ...]
    examples: tuple[ExamplesChange, ...]
    kept_stations: tuple[str, ...]
    new_stations: tuple[NewStationDraw, ...]
    answers_used: int


class RunOfVersion(FrozenModel):
    """Holds the run of version, a part of the dataset version report."""

    run: TrainingRunId
    model: str | None
    model_state: ModelState | None


class SplitNote(FrozenModel):
    """Holds the split note, a part of the dataset version report."""

    kind: SplitNoteKind
    category: FieldValueId | None
    station: str | None
    test_share: float | None


class StationPart(FrozenModel):
    """Holds the station part, a part of the dataset version report."""

    station: str
    locality: str | None
    part: SplitPart


class DatasetVersionReport(FrozenModel):
    """One item of what list_dataset_versions_no_longer_in_use returns."""

    version: DatasetVersionId
    name: str
    hash: str
    line: str
    parent: str | None
    replaces_line: str | None
    generated_on: dt.date
    generated_by: str
    generated_by_role: Role
    request: AttendedRequest | None
    scope: DatasetScope
    target_fields: tuple[str, ...]
    other_fields: tuple[str, ...]
    evidence_level: EvidenceLevel
    detector: DetectorUsed
    media_showing_people: int | None
    categories: tuple[CategoryCount, ...]
    stations: tuple[StationPart, ...]
    runs: tuple[RunOfVersion, ...]
    evaluations: tuple[EvaluationOfVersion, ...]
    deletable: bool
    deletion_blockers: tuple[DeletionBlocker, ...]
    labels_changed: int
    media_moved: tuple[MovedMedia, ...]
    restricted_fields: tuple[str, ...]
    blanked_values: int
    split_notes: tuple[SplitNote, ...]
    changes_from_parent: ParentChanges | None
    no_longer_in_use: bool
    absent_media: AbsentMedia | None


class DatasetVersionListing(FrozenModel):
    """Holds the dataset version listing that get_dataset_version_listing returns."""

    versions: tuple[DatasetVersionReport, ...]
    versions_left_out: int


class DatasetVersionMark(FrozenModel):
    """Holds the dataset version mark, a part of the media move result."""

    dataset_version: DatasetVersionId
    evaluations: frozenset[EvaluationId]
    media_now_elsewhere: frozenset[MediaId]


class ExcludedMedium(FrozenModel):
    """Holds the excluded medium, a part of the dataset version summary."""

    media: MediaId
    reason: MediaExclusionReason


class DatasetVersionSummary(FrozenModel):
    """Holds the dataset version summary that get_last_dataset_version returns."""

    version: DatasetVersionId
    line: str
    number: int
    hash: str
    parent_version: DatasetVersionId | None
    author: PersonId
    target_fields: frozenset[ObservationFieldId]
    categories: tuple[CategoryCount, ...]
    split: SplitPreview
    agreement: tuple[FieldAlpha, ...]
    media_excluded: tuple[ExcludedMedium, ...]
    frames_per_second: float
    crops_per_track: int
    detectors: tuple[DetectorUse, ...]
    evidence_level: EvidenceLevel
    no_test_at_new_place: bool


class DateConflict(FrozenModel):
    """Holds one date conflict, an item of what list_date_conflicts returns."""

    kind: DateConflictKind
    conflicting_deployment: DeploymentSummary | None


class DatesToCheck(FrozenModel):
    """Holds the dates to check that list_date_conflicts receives."""

    camera: CameraId
    deployment: DeploymentId | None
    start: dt.datetime | None
    end: dt.datetime | None
    visit_moment: dt.datetime | None


class DeclaredTraining(FrozenModel):
    """Holds the declared training, a part of the model import declaration."""

    training_answer: TrainingAnswer
    dataset_version: DatasetVersionId | None
    stations: frozenset[StationId]


class DefaultLicences(FrozenModel):
    """Holds the default licences that get_default_licences returns."""

    data_licence: str
    media_licence: str


class DeletedCameraOffer(FrozenModel):
    """Holds one deleted camera offer, an item of what list_deleted_cameras returns."""

    camera: CameraSummary
    needs_fix: bool


class DeletedDeploymentOffer(FrozenModel):
    """Holds one deleted deployment offer, an item of what list_deleted_deployments returns."""

    deployment: DeploymentSummary
    needs_fix: bool


class DeletedEntrySuggestion(FrozenModel):
    """One item of what list_visits_deleted_in_epicollect returns."""

    visit: VisitView
    suggestion: DeletedEntryAction
    reason: SuggestionReason
    repeating_visit: VisitId | None
    card_to_move: str | None


class DeletedSurveyItem(FrozenModel):
    """Holds one deleted survey item, an item of what list_deleted_surveys returns."""

    survey: SurveyId
    code: str
    name: str
    deleted_at: dt.datetime
    needs_fix: bool


class DeletionNotice(FrozenModel):
    """Holds the deletion notice that get_deletion_notice returns."""

    deleted_by: PersonId
    deleted_at: dt.datetime


class DetectionGeometry(FrozenModel):
    """Holds the detection geometry, a part of the new deployment.

    An organisation that calibrates its cameras also gives the angle of view in degrees and the area
    marked in front of the camera in square metres (UC-13 V7.1).
    """

    distance: float
    height: float
    tilt: float
    heading: float
    angle_of_view_degrees: float | None
    marked_area_square_metres: float | None


class DeploymentChange(FrozenModel):
    """Holds the deployment change that update_deployment receives."""

    camera: CameraId | None
    station: StationId | None
    start: dt.datetime | None
    end: dt.datetime | None
    retrieval_result: RetrievalResult | None
    utc_offset: dt.timedelta | None
    surveys: frozenset[SurveyId] | None
    camera_settings: CameraSettings | None
    detection_geometry: DetectionGeometry | None
    set_up_by: frozenset[str] | None
    acknowledged_warnings: frozenset[DeploymentWarning]


class OpenBatchHold(FrozenModel):
    """Holds the open batch hold, a part of the deployment deletion warning."""

    batch: BatchCode
    sequence_count: int


class DeploymentDeletionWarning(FrozenModel):
    """Holds the deployment deletion warning that get_deployment_deletion_warning returns."""

    photo_count: int
    video_count: int
    answer_count: int
    open_batch_holds: tuple[OpenBatchHold, ...]


class DeploymentGroupView(FrozenModel):
    """Holds the deployment group view that get_deployment_group returns."""

    deployments: tuple[DeploymentSummary, ...]
    recording_nights: int
    nights_between_not_counted: int


class EffortExclusion(FrozenModel):
    """Holds the effort exclusion, a part of the deployment detail."""

    kind: EffortExclusionKind
    period: Period
    reason: str | None


class SequenceStateCount(FrozenModel):
    """Holds the sequence state count, a part of the deployment detail."""

    state: SequenceState
    count: int


class SurveyEffort(FrozenModel):
    """Holds the survey effort, a part of the deployment detail."""

    survey: SurveyId
    survey_name: str
    trap_nights: int


class DeploymentDetail(FrozenModel):
    """Holds the deployment detail that get_active_deployment returns."""

    deployment: DeploymentId
    code: str
    camera: CameraId
    camera_state: CameraState
    station: StationId
    place: StationPlace
    start: dt.datetime
    end: dt.datetime | None
    end_cause: EndCause | None
    utc_offset: dt.timedelta
    state: DeploymentState
    survey_efforts: tuple[SurveyEffort, ...]
    trap_nights: int
    camera_settings: CameraSettings
    detection_geometry: DetectionGeometry | None
    group: DeploymentGroupView | None
    media_count: int
    sequence_counts: tuple[SequenceStateCount, ...]
    visits: tuple[VisitView, ...]
    effort_exclusions: tuple[EffortExclusion, ...]
    purposes: frozenset[str]
    carcass: CarcassView | None
    set_up_by: frozenset[str] | None
    no_media_reason: str | None


class DeploymentDetections(FrozenModel):
    """Holds the deployment detections, a part of the species rate."""

    deployment: DeploymentId
    detections: int
    trap_nights: int


class EffortFigures(FrozenModel):
    """Holds the effort figures, a part of the effort report."""

    trap_nights: int
    covered_trap_nights: int | None


class DeploymentEffort(FrozenModel):
    """Holds the deployment effort, a part of the effort report."""

    deployment: DeploymentId
    station: StationId
    period: Period
    nights: int
    figures: EffortFigures
    partial: PartialMark | None


class DeploymentFigures(FrozenModel):
    """Holds the deployment figures, a part of the media move result."""

    deployment: DeploymentId
    state: DeploymentState
    media_count: int
    sequence_count: int
    night_share: float


class DeploymentFilter(FrozenModel):
    """Holds the deployment filter that list_deployments receives."""

    survey: SurveyId | None
    camera: CameraId | None
    state: DeploymentState | None
    period: Period | None
    purposes: frozenset[PurposeId]


class DeploymentIssue(FrozenModel):
    """Holds one deployment issue, an item of what list_deployments_with_issues returns."""

    deployment: DeploymentId
    missing_coordinates: bool
    unrecoverable_spans: tuple[Period, ...]


class DeploymentOption(FrozenModel):
    """Holds one deployment option, a part of the inference options."""

    deployment: DeploymentId
    code: str
    station: str
    surveys: frozenset[SurveyId]


class DeploymentSnapshot(FrozenModel):
    """Holds the deployment snapshot, a part of the deployment rebuild."""

    start: dt.datetime
    end: dt.datetime | None
    cards: frozenset[str]
    trap_nights: int


class DeploymentRebuild(FrozenModel):
    """Holds one deployment rebuild, an item of what list_deployment_rebuilds returns."""

    deployment: DeploymentId
    before: DeploymentSnapshot
    after: DeploymentSnapshot
    doubts: tuple[ImportDoubt, ...]


class RestoreFixes(FrozenModel):
    """Holds the restore fixes that restore_deployment receives."""

    ended_at: dt.datetime | None
    retrieval_result: RetrievalResult | None
    new_readable_code: str | None


class DeploymentRestoreConflict(FrozenModel):
    """One item of what list_deployment_restore_conflicts returns."""

    kind: RestoreConflictKind
    camera_status: CameraStatus | None
    conflicting_deployment: DeploymentSummary | None
    proposed_fix: RestoreFixes | None


class DeploymentStatus(FrozenModel):
    """Holds the deployment status that get_deployment_status returns."""

    deployment: DeploymentId
    code: str
    camera: CameraId
    state: DeploymentState
    deleted: bool
    start: dt.datetime
    end: dt.datetime | None


class DeploymentToAdd(FrozenModel):
    """Holds one deployment to add, an item of what list_deployments_to_add returns."""

    deployment: DeploymentId
    code: str
    nights_counted: int


class DeploymentView(FrozenModel):
    """Holds the deployment view, a part of the sequence view.

    The height and the coordinates stay empty while the station has no altitude or no position,
    as at a station whose visit's entry is not yet read (UC-21 E2). SequencePlace and
    StationPlace leave their height band empty in the same way (D-874).
    """

    deployment: DeploymentId
    station: StationId
    camera: CameraId
    locality_name: str
    habitat_name: str
    height: float | None
    coordinates: Position | None


class MeasureResult(FrozenModel):
    """Holds the measure result, a part of the evaluation detail."""

    measure: str
    trained_on: float
    validation: float
    unseen: float | None


class DesignResult(FrozenModel):
    """Holds the design result, a part of the evaluation detail."""

    design: str
    measures: tuple[MeasureResult, ...]


class DesignStatus(FrozenModel):
    """Holds the design status, a part of the evaluation review."""

    design: EvaluationDesign
    ran: bool
    question: str


class DestinationProblem(FrozenModel):
    """Holds the destination problem that get_destination_problem returns."""

    problem: DestinationProblemKind
    needed: int
    free: int


class ListedApartSequence(FrozenModel):
    """Holds the listed apart sequence, a part of the model only details."""

    sequence: SequenceId
    reason: ListedApartReason


class RateModelUsed(FrozenModel):
    """Holds the rate model used, a part of the model only details."""

    model: ModelId
    categories: frozenset[CategoryPerformance]


class ModelOnlyDetails(FrozenModel):
    """Holds the model only details, a part of the detection rate report."""

    models: frozenset[RateModelUsed]
    listed_apart: frozenset[ListedApartSequence]


class NotFoundDeployment(FrozenModel):
    """Holds the not found deployment, a part of the effort report."""

    deployment: DeploymentId
    station: StationId


class RateInterval(FrozenModel):
    """Holds the rate interval, a part of the species rate."""

    lower: DetectionRate
    upper: DetectionRate


class RateWarning(FrozenModel):
    """Holds the rate warning, a part of the species rate."""

    kind: RateWarningKind
    minimum: int
    found: int
    interval_may_be_narrower: bool


class StationDetections(FrozenModel):
    """Holds the station detections, a part of the species rate."""

    station: StationId
    detections: int
    trap_nights: int


class SpeciesRate(FrozenModel):
    """Holds the species rate, a part of the detection rate report."""

    species: str
    detections: int
    trap_nights: int
    rate: DetectionRate
    interval: RateInterval
    plain_words: str
    stations: frozenset[StationDetections]
    deployments: frozenset[DeploymentDetections]
    warnings: frozenset[RateWarning]


class DetectionRateReport(FrozenModel):
    """Holds the detection rate report that get_detection_rate_report returns."""

    survey: SurveyId
    period: Period
    evidence_level: EvidenceLevel
    independence_interval: dt.timedelta
    rates: frozenset[SpeciesRate]
    stations_with_effort: int
    sequences_without_boxes: int
    not_found_deployments: frozenset[NotFoundDeployment]
    methods: frozenset[MethodStatement]
    model_only: ModelOnlyDetails | None


class DetectionSetting(FrozenModel):
    """Holds the detection setting that get_detection_setting returns."""

    detector: DetectorId
    detection_threshold: float | None
    set_by: PersonId
    set_at: dt.datetime


class SpeciesBins(FrozenModel):
    """Holds the species bins, a part of the detections over time."""

    species: str
    counts: tuple[BinCount, ...]


class DetectionsOverTime(FrozenModel):
    """Holds the detections over time that get_detections_over_time returns."""

    grouping: TimeGrouping
    species: tuple[SpeciesBins, ...]


class DetectorMiss(FrozenModel):
    """Holds the detector miss, a part of the detector misses."""

    missed: int
    animal_sequences: int


class DetectorMisses(FrozenModel):
    """Holds the detector misses, a part of the validation report."""

    by_day: DetectorMiss
    at_night: DetectorMiss
    threshold: float


class DiskSpace(FrozenModel):
    """Holds the disk space, a part of the first synchronisation plan."""

    amount: float
    unit: StorageUnit


class DoubtedField(FrozenModel):
    """Holds the doubted field, a part of the sequence view."""

    field: ObservationFieldId
    reason: ReviewReason


class DoubtfulField(FrozenModel):
    """Holds the doubtful field, a part of the sequence under review."""

    field: FieldOfASequenceId
    observation_field: ObservationFieldId
    animal: TrackId | None
    state: FieldState
    reasons: frozenset[ReviewReason]
    flagged_by: str | None
    answers_needed: tuple[AnswerMix, ...]
    held_back: bool | None
    not_blind: bool


class DoubtfulFieldLine(FrozenModel):
    """Holds the doubtful field line, a part of the review queue."""

    sequence_field: FieldOfASequenceId
    reason: ReviewReason
    waiting_for: dt.timedelta
    holding: ReviewHolding
    review_batch: BatchId | None


class DoubtfulFieldNeed(FrozenModel):
    """Holds the doubtful field need, a part of the review batch offer."""

    sequence: SequenceId
    field: ObservationFieldId
    answers_still_needed: int


class DoubtResolution(FrozenModel):
    """Holds the doubt resolution, a part of the import confirmation."""

    doubt: ImportDoubtId
    accepted_fix: bool
    end_date: dt.datetime | None
    camera: CameraId | None


class DownloadOutcome(FrozenModel):
    """Holds the download outcome that get_download_outcome returns."""

    download_fault: DownloadFault
    received: float
    expected: float


class DriveCredentials(FrozenModel):
    """Holds the drive credentials, a part of the sign up request."""

    user_name: str
    password: str


class ViewFlank(FrozenModel):
    """Holds the flank that one view of an animal shows, a part of the individual answer."""

    medium: MediaId
    flank: Flank


class IndividualAnswer(FrozenModel):
    """Holds the individual answer that record_individual_answer receives.

    Each view that she picks needs its flank, because a picked view may become a reference photo;
    an answer written before the flanks existed has none.
    """

    kind: IndividualAnswerKind
    individual: IndividualId | None
    views: frozenset[MediaId]
    # A computer may hold an unsaved answer that an earlier version of PACHA kept without this
    # part, so an answer without it still reads, as one that marks no flank (D-1093).
    flanks: frozenset[ViewFlank] = frozenset()


class EarlierAnswer(FrozenModel):
    """Holds the earlier answer, a part of the individual outcome."""

    author: str
    answer: IndividualAnswer
    comment: str | None


class EffortScope(FrozenModel):
    """Holds the effort scope that get_effort_report receives."""

    survey: SurveyId | None
    deployments: frozenset[DeploymentId]


class StationEffort(FrozenModel):
    """Holds the station effort, a part of the effort report."""

    station: StationId
    figures: EffortFigures


class EffortReport(FrozenModel):
    """Holds the effort report that get_effort_report returns."""

    scope: EffortScope
    period: Period | None
    evidence_level: EvidenceLevel
    deployments: frozenset[DeploymentEffort]
    stations: frozenset[StationEffort]
    total: EffortFigures
    not_found_deployments: frozenset[NotFoundDeployment]
    methods: frozenset[MethodStatement]


class EntryOffer(FrozenModel):
    """Holds one entry offer, an item of what list_unregistered_entries returns."""

    entry: EpicollectEntryId
    action: VisitAction
    moment: dt.datetime
    camera_label: str
    station_label: str
    registered: bool


class EpicollectConnectionView(FrozenModel):
    """Holds the epicollect connection view that get_epicollect_connection returns.

    The project name is empty when no project is connected.
    """

    state: EpicollectConnectionState
    project_name: str | None
    last_read_at: dt.datetime | None
    failure: ConnectionFailure | None


class EpochFigures(FrozenModel):
    """Holds the epoch figures, a part of the training run report."""

    epoch: int
    training_loss: float | None
    validation_loss: float | None
    learning_rate: float
    validation_macro_f1: float | None
    category_metrics: tuple[CategoryMetricFigure, ...]


class ErrorsPer1000(FrozenModel):
    """Holds the errors per1000, a part of the model row."""

    animals_missed: int | None
    false_alarms: int | None
    animals_named_wrongly: int | None


class EscalatedField(FrozenModel):
    """Holds the escalated field, a part of the escalation outcome."""

    field: FieldOfASequenceId
    waits_for: WaitsFor


class EscalationCandidate(FrozenModel):
    """Holds one escalation candidate, an item of what list_escalation_candidates returns."""

    person: PersonId
    display_name: str
    role: Role


class RefusedField(FrozenModel):
    """Holds one refused field, an item of what list_refused_fields returns."""

    field: FieldOfASequenceId
    reason: RefusalReason


class EscalationOutcome(FrozenModel):
    """Holds the escalation outcome that get_escalation_outcome returns."""

    assignment: AssignmentId | None
    holder: str | None
    escalated: tuple[EscalatedField, ...]
    refused: tuple[RefusedField, ...]
    escalated_count: int


class EscalationRecord(FrozenModel):
    """Holds one escalation record, an item of what list_escalation_history returns."""

    assigned_by: str
    holder: str
    escalated_at: dt.datetime
    doubt: Doubt


class EvaluationDeletion(FrozenModel):
    """Holds the evaluation deletion that get_evaluation_deletion returns."""

    evaluation: EvaluationId
    deleted_by: str
    deleted_at: dt.datetime


class ExpertVerdict(FrozenModel):
    """Holds the expert verdict, a part of the evaluation row."""

    verdict: VerdictValue
    expert: str


class EvaluationDetail(FrozenModel):
    """Holds the evaluation detail that get_evaluation returns."""

    evaluation: EvaluationId
    measures: tuple[MeasureResult, ...]
    designs: tuple[DesignResult, ...]
    tests_not_run: tuple[str, ...]
    minimum_test_tracks: int
    categories_few_data: tuple[CategoryFewData, ...]
    recommended_verdict: RecommendedVerdict
    expert_verdict: ExpertVerdict | None


class EvaluationFigure(FrozenModel):
    """Holds the evaluation figure, a part of the training run report."""

    evaluation: EvaluationId
    macro_f1: float
    unseen_stations: frozenset[StationId]


class EvaluationFilter(FrozenModel):
    """Holds the evaluation filter that list_evaluations receives."""

    model: ModelId | None
    dataset_version: DatasetVersionId | None
    period: Period | None
    review_status: ReviewStatus | None


class StationsByPart(FrozenModel):
    """Holds the stations by part, a part of the evaluation summary."""

    unseen: frozenset[StationId]
    apart_held_back: frozenset[StationId]
    validation: frozenset[StationId]
    training: frozenset[StationId]


class EvaluationSummary(FrozenModel):
    """Holds the evaluation summary that get_latest_evaluation returns."""

    evaluation: EvaluationId
    model: ModelId
    dataset_version: DatasetVersionId
    designs: frozenset[EvaluationDesign]
    state: EvaluationState
    stop_reason: StopReason | None
    stations: StationsByPart
    own_models: int
    estimated_duration: dt.timedelta
    model_in_use: ModelId | None
    detector_in_use: DetectorId | None
    offer_for_model_in_use: bool


class JobKit(FrozenModel):
    """Holds the job kit, a part of the job kit offer."""

    script: str
    needs_first_sign_in: bool


class EvaluationJobKitOffer(FrozenModel):
    """Holds the evaluation job kit offer that get_evaluation_job_kit_offer returns."""

    evaluation: EvaluationSummary
    job_kit: JobKit


class LevelEstimate(FrozenModel):
    """Holds the level estimate, a part of the evaluation options."""

    level: EvaluationLevel
    estimated_duration: dt.timedelta
    needs_gpu: bool


class EvaluationOptions(FrozenModel):
    """Holds the evaluation options that get_evaluation_options returns."""

    levels: tuple[LevelEstimate, ...]
    gpu_available: bool
    has_test_stations: bool
    can_be_accepted: bool
    stress_tests_possible: bool


class EvaluationOutOfMemory(FrozenModel):
    """Holds the evaluation out of memory that get_evaluation_out_of_memory returns."""

    evaluation_training: TrainingRunId
    smaller_batch_size: int


class EvaluationOverview(FrozenModel):
    """Holds one evaluation overview, an item of what list_evaluations_of_model returns."""

    evaluation: EvaluationId
    designs: frozenset[EvaluationDesign]
    state: EvaluationState
    verdict: VerdictValue | None


class MeasureFigure(FrozenModel):
    """Holds the measure figure, a part of the measure reading."""

    category: str | None
    value: float
    range_low: float | None
    range_high: float | None


class MeasureReading(FrozenModel):
    """Holds the measure reading, a part of the evaluation review."""

    measure: str
    figures: frozenset[MeasureFigure]
    what_it_measures: str
    how_to_read: str


class MovedMedium(FrozenModel):
    """Holds the moved medium, a part of the evaluation review."""

    media: MediaId
    station_in_version: StationId
    station_now: StationId


class ReviewNotice(FrozenModel):
    """Holds the review notice, a part of the evaluation review."""

    expert: PersonId
    since: dt.datetime


class StationPartLine(FrozenModel):
    """Holds the station part line, a part of the evaluation review."""

    station: StationId
    part: SplitPart
    learned_by: ModelId | None


class EvaluationReview(FrozenModel):
    """Holds the evaluation review that get_evaluation_review returns."""

    evaluation: EvaluationId
    model: ModelId
    dataset_version: DatasetVersionId
    stations: frozenset[StationPartLine]
    designs: frozenset[DesignStatus]
    core_score: float | None
    extended_score: float | None
    moved_media: frozenset[MovedMedium]
    other_reviewer: ReviewNotice | None
    headline_measures: tuple[MeasureReading, ...]
    categories: tuple[CategoryReading, ...]
    changed_test_tracks: int
    recommended: RecommendedVerdictReading
    baseline_model: ModelId | None
    baseline_replaced: bool
    minimum_test_tracks: int
    detection_threshold: float | None


class MainFigure(FrozenModel):
    """Holds the main figure, a part of the evaluation row."""

    measure: str
    value: float


class RunPlace(FrozenModel):
    """Holds the run place, a part of the evaluation row."""

    kind: RunPlaceKind
    member: str | None
    hpc: str | None


class StationFigures(FrozenModel):
    """Holds the station figures, a part of the evaluation row."""

    trained_on: float
    validation: float
    unseen: float | None


class EvaluationRow(FrozenModel):
    """Holds one evaluation row, an item of what list_evaluations returns."""

    evaluation: EvaluationId
    model: str
    dataset_version: str
    date: dt.date
    runs_on: RunPlace
    state: EvaluationState
    progress: float | None
    retry_offered: bool
    tests_ran: TestsRan
    main_figure: MainFigure | None
    figures: StationFigures | None
    core_score: float | None
    extended_score: float | None
    no_test_at_new_place: bool
    recommended_verdict: RecommendedVerdict | None
    expert_verdict: ExpertVerdict | None
    failure: str | None


class EvaluationStatus(FrozenModel):
    """Holds the evaluation status that get_evaluation_status returns."""

    state: EvaluationState
    progress: float | None
    estimated_end: dt.datetime | None
    ran_by: PersonId | None
    failure_reason: str | None


class EvidenceLevelCount(FrozenModel):
    """Holds one evidence level count, an item of what list_sequence_counts_by_level returns."""

    level: EvidenceLevel
    sequences: int


class ExchangeMediaShortfall(FrozenModel):
    """Holds the exchange media shortfall, a part of the exchange report."""

    batch: BatchId
    room_needed: DiskSpace
    room_free: DiskSpace


class FieldNeed(FrozenModel):
    """Holds one field need, an item of what list_field_needs returns."""

    field: ObservationFieldId
    state: FieldState
    answers_still_needed: int


class FieldStateChange(FrozenModel):
    """Holds the field state change, a part of the exchange report."""

    sequence: SequenceId
    observation_field: ObservationFieldId
    state: FieldState
    final_value: str | None
    still_needed: FieldNeed | None


class RecordFileRef(FrozenModel):
    """Holds the record file ref, a part of the exchange report."""

    computer_key: ComputerKeyId
    folder: str
    number: int


class ExchangeReport(FrozenModel):
    """Holds the exchange report that get_exchange_report returns."""

    synchronised_at: dt.datetime
    records_sent: int
    records_received: int
    media_sent: int
    media_received: int
    fields_changed: tuple[FieldStateChange, ...]
    media_waiting: tuple[MediaId, ...]
    records_not_counted: int
    media_not_fitted: tuple[ExchangeMediaShortfall, ...]
    files_missing: tuple[RecordFileRef, ...]


class ExchangeStatus(FrozenModel):
    """Holds the exchange status that get_exchange_status returns."""

    outcome: ExchangeOutcome
    last_exchange_succeeded_at: dt.datetime | None
    records_waiting: int


class ExcludedBatch(FrozenModel):
    """Holds one excluded batch, an item of what list_excluded_batches returns."""

    batch: BatchId
    reason: ExclusionReason
    changed_by: PersonId | None
    since: dt.datetime | None


class ExclusionCount(FrozenModel):
    """Holds one exclusion count, an item of what list_excluded_sequence_counts returns."""

    reason: RankingExclusionReason
    count: int


class ExistingOrganisation(FrozenModel):
    """Holds the existing organisation, a part of the folder check."""

    organisation_name: str
    founder: str


class ExistingRegistration(FrozenModel):
    """Holds the existing registration that get_existing_registration returns."""

    registered_visit: VisitId | None
    registered_by: PersonId | None
    registered_at: dt.datetime | None
    entry_not_registered: EpicollectEntryId | None


class ExistingResult(FrozenModel):
    """Holds one existing result, an item of what list_existing_results returns."""

    sequence: SequenceId
    model: ModelId
    made_at: dt.datetime


class ExperimentSeries(FrozenModel):
    """Holds the experiment series that get_experiment_series_plan receives."""

    dataset_version: DatasetVersionId
    track_shares: tuple[float, ...]
    station_counts: tuple[int, ...]


class SeriesRunPlan(FrozenModel):
    """Holds the series run plan, a part of the experiment series plan."""

    track_share: float | None
    station_count: int | None
    check: TrainingRunCheck


class ExperimentSeriesPlan(FrozenModel):
    """Holds the experiment series plan that get_experiment_series_plan returns."""

    runs: tuple[SeriesRunPlan, ...]
    total_duration: dt.timedelta


class ExpertAgreement(FrozenModel):
    """Holds the expert agreement, a part of the validation report."""

    expert: PersonId
    agreed: int
    compared: int
    agreement: IntervalMeasure


class ExpertsCheckSetting(FrozenModel):
    """Holds the experts check setting that set_experts_check receives."""

    triggers: frozenset[ExpertsCheckTrigger]
    final_sequences_needed: int
    experts: frozenset[PersonId]
    sequences: int


class ExportedFolder(FrozenModel):
    """Holds the exported folder that get_dataset_export returns."""

    folder: str
    parts: frozenset[ExportPart]
    media_left_out: int
    dropped_fields: frozenset[ObservationFieldId]


class ExportedPackage(FrozenModel):
    """Holds one exported package, an item of what list_exported_packages returns."""

    name: str
    design: SamplingDesign
    destination: str
    validated_against: str
    locked: bool


class ExportFile(FrozenModel):
    """Holds the export file, a part of the rinputs."""

    name: str
    format: RFormat
    content: bytes


class LeftOut(FrozenModel):
    """Holds the left out, a part of the export preview."""

    reason: ExportLeftOutReason
    count: int


class PackagePreview(FrozenModel):
    """Holds the package preview, a part of the export preview."""

    design: SamplingDesign
    deployments: int
    media: int
    observations: int
    species: tuple[str, ...]
    individuals: int


class ExportPreview(FrozenModel):
    """Holds the export preview that get_export_preview returns."""

    evidence_level: EvidenceLevel
    packages: tuple[PackagePreview, ...]
    left_out: tuple[LeftOut, ...]
    observation_tags: tuple[ObservationFieldId, ...]
    package_marks: frozenset[PackageMark]


class ExportProblem(FrozenModel):
    """Holds one export problem, an item of what list_export_problems returns."""

    kind: ExportProblemKind
    file: str | None
    field: str | None
    message: str


class ExportRequest(FrozenModel):
    """Holds the export request that get_export_preview receives."""

    scope: ExportScope
    evidence_level: EvidenceLevel
    media_content: MediaContent
    people_files: bool
    exact_places: bool
    password: str | None
    title: str
    data_licence: str
    media_licence: str
    destination: str
    purpose: ExportPurpose
    earlier_package: PublishedPackageId | None
    version: str | None


class FailedFile(FrozenModel):
    """Holds one failed file, an item of what list_failed_files returns."""

    file_name: str
    card: str


class FailedRunView(FrozenModel):
    """Holds the failed run view, a part of the training run report."""

    stop_reason: StopReason
    checkpoint_computer: str | None
    checkpoint_kept_until: dt.datetime | None
    checkpoint_held_by: TrainingRunId | None
    continued_by: TrainingRunId | None
    can_resume_here: bool


class FeasibilityWarning(FrozenModel):
    """Holds the feasibility warning that get_rule_feasibility_warning returns."""

    kind: FeasibilityKind
    fields_waiting_for_expert: int
    fields_waiting_on_coordinators_list: int


class FieldAnswer(FrozenModel):
    """Holds the field answer, a part of the track view."""

    field: ObservationFieldId
    kind: AnswerKind
    value: str | None
    doubt: str | None
    origin: AnswerOrigin
    model: ModelId | None


class ValueAsAsked(FrozenModel):
    """Holds the value as asked, a part of the field as asked."""

    name: str
    definition: str | None


class FieldAsAsked(FrozenModel):
    """Holds the field as asked that get_field_as_asked returns."""

    name: str
    values: tuple[ValueAsAsked, ...]


class FieldChoice(FrozenModel):
    """Holds the field choice, a part of the field status."""

    value: str
    definition: str | None


class RunFigures(FrozenModel):
    """Holds the run figures, a part of the field comparison."""

    training_run: TrainingRunId
    overall_accuracy: float
    macro_f1: float
    category_metrics: tuple[CategoryMetricFigure, ...]


class FieldComparison(FrozenModel):
    """Holds the field comparison, a part of the run comparison."""

    field: ObservationFieldId
    run_figures: tuple[RunFigures, ...]
    best_runs_by_row: tuple[BestRunsOfRow, ...]
    recommended_runs: frozenset[TrainingRunId]
    tied: bool
    ranked_by: RankingMeasure
    left_out_categories: tuple[str, ...]


class FieldDisagreements(FrozenModel):
    """Holds the field disagreements that get_field_disagreements returns."""

    field: ObservationFieldId
    disagreeing_sequences: tuple[DisagreeingSequence, ...]
    confused_pairs: tuple[ConfusedPair, ...]
    hidden_value_lines: tuple[FieldAlphaFigure, ...]


class FieldEffect(FrozenModel):
    """Holds the field effect, a part of the rule effect."""

    sequence: SequenceId
    field: ObservationFieldId
    sureness: float
    asked: float


class FieldHolding(FrozenModel):
    """Holds the field holding that get_field_holding returns."""

    reason: HoldingLostReason
    holder: str | None


class FieldLeavingFinal(FrozenModel):
    """Holds one field leaving final, an item of what list_fields_leaving_final returns."""

    sequence: SequenceId
    field: ObservationFieldId


class OptionPoints(FrozenModel):
    """Holds the option points, a part of the field standing."""

    option: IndividualAnswer
    points: float


class FieldStanding(FrozenModel):
    """Holds the field standing that get_field_standing returns."""

    state: FieldState
    options: tuple[OptionPoints, ...]
    lead: float
    lead_needed: float
    still_needs: FieldNeed | None


class FieldStateLine(FrozenModel):
    """Holds the field state line, a part of the sequence line."""

    field: ObservationFieldId
    state: FieldState


class FieldStatus(FrozenModel):
    """Holds the field status, a part of the sequence to answer.

    Its choices come in the order shown, with the annotator's most recent species first.
    """

    field: ObservationFieldId
    progress: FieldProgress
    choices: tuple[FieldChoice, ...]


class LocalisedText(FrozenModel):
    """Holds the localised text, a part of the observation field draft."""

    language: InterfaceLanguage
    text: str


class FieldValueView(FrozenModel):
    """Holds the field value view, a part of the observation field view."""

    value: FieldValueId
    name: str
    earlier_names: tuple[str, ...]
    name_translations: tuple[LocalisedText, ...]
    definitions: tuple[LocalisedText, ...]
    scientific_name: str | None
    camtrap_term: str | None
    status: ValueStatus
    shown_first: bool
    answers: int
    # True for a species on the list of species identified individually, and false for every
    # other value (D-284).
    identified_individually: bool


class FieldView(FrozenModel):
    """Holds the field view, a part of the sequence view."""

    field: ObservationFieldId
    # The view merges a field's rows, one for each animal. open_field_answers takes those rows,
    # and her screen reads them nowhere else (UC-37 main.2, D-744, D-1018, D-1114).
    fields_of_a_sequence: frozenset[FieldOfASequenceId]
    state: FieldState
    answer_count: int
    answers_agree: bool | None
    answers: tuple[AnswerLine, ...] | None
    reasons: tuple[ReviewReason, ...]
    restricted: bool


class FileAlreadyRecorded(FrozenModel):
    """One item of what list_files_recorded_by_other_import returns."""

    file: str
    imported_by: PersonId
    imported_at: dt.datetime


class FileInOtherDeployment(FrozenModel):
    """One item of what list_files_in_other_deployment returns."""

    file: FileView
    deployment: DeploymentId
    code: str
    survey_name: str | None


class FileToCopy(FrozenModel):
    """Holds one file to copy, an item of what list_files_to_copy_again returns."""

    file: FileView
    problem: CopyProblem


class FileWithoutCopy(FrozenModel):
    """Holds one file without copy, an item of what list_files_without_verified_copy returns."""

    file_name: str
    card: str
    deployment: DeploymentId


class FinalityRequirement(FrozenModel):
    """Holds the finality requirement, a part of the rule preview."""

    case: FinalityCase
    combinations: tuple[AgreeingCombination, ...]
    disagreement: int


class FinalityWarning(FrozenModel):
    """Holds one finality warning, an item of what list_finality_warnings returns."""

    sequence_field: FieldOfASequenceId
    waits_on_coordinators_list: bool


class FirstSynchronisationPlan(FrozenModel):
    """Holds the first synchronisation plan that get_first_synchronisation_plan returns."""

    computer_key: ComputerKeyId
    volume_to_receive: DiskSpace
    time_to_receive: dt.timedelta


class FlaggedDoubt(FrozenModel):
    """Holds one flagged doubt, an item of what list_answered_doubts returns."""

    sequence: SequenceId
    field: str
    station_code: str


class FolderCheck(FrozenModel):
    """Holds the folder check that get_folder_check returns."""

    state: FolderState
    existing: ExistingOrganisation | None


class FormLists(FrozenModel):
    """Holds the form lists that get_form_lists returns.

    Its proposed questions name the answers of a visit that the form does not ask yet.
    """

    cameras: tuple[str, ...]
    stations: tuple[str, ...]
    cards: tuple[str, ...]
    other_card_spellings: tuple[str, ...]
    proposed_questions: tuple[VisitAnswerKind, ...]


class FormQuestion(FrozenModel):
    """Holds one form question, an item of what list_form_questions returns."""

    position: int
    title: str


class FoundingDetails(FrozenModel):
    """Holds the founding details that found_organisation receives."""

    organisation_name: str
    full_name: str
    display_name: str
    contact: str


class FoundingSummary(FrozenModel):
    """Holds the founding summary that get_founding_summary returns."""

    organisation_name: str
    folder_name: str
    first_trusted_key: str
    recovery_code: str
    join_code: str | None
    sharing_lock: str
    disk_lock: DiskLockState
    checklist: tuple[ChecklistItem, ...]


class FreedWeights(FrozenModel):
    """Holds one freed weights, an item of what list_freed_weights returns."""

    model: ModelId
    space_freed: int


class FreeSpaceCheck(FrozenModel):
    """Holds the free space check that get_free_space_check returns."""

    card_size: int
    free_space: int
    minimum_free: int


class FreeSpacePreview(FrozenModel):
    """Holds one free space preview, an item of what list_free_space_previews returns."""

    deployment: DeploymentId
    files_here: int
    size_here: int
    files_without_verified_backup: tuple[str, ...]
    files_without_whole_cloud_copy: tuple[str, ...]
    open_batches_here: tuple[BatchCode, ...]
    dataset_versions: tuple[str, ...]
    runs_reading: tuple[str, ...]


class KeptFile(FrozenModel):
    """Holds the kept file, a part of the free space result."""

    file_name: str
    reason: KeptReason


class FreeSpaceResult(FrozenModel):
    """Holds the free space result that get_free_space_result returns."""

    removed_files: int
    files_still_here: int
    space_freed: int
    kept_files: tuple[KeptFile, ...]
    interrupted_by: FreeSpaceInterruption | None


class GroupingCorrection(FrozenModel):
    """Holds the grouping correction, a part of the import confirmation."""

    kind: GroupingKind
    typed_label: str
    camera: CameraId | None
    station: StationId | None
    memory_card: MemoryCardId | None
    confirmed_as_new: bool
    restore_deleted_camera: bool


class GroupingIntervalCheck(FrozenModel):
    """Holds the grouping interval check that get_grouping_interval_check returns."""

    valid: bool
    minimum_exclusive: dt.timedelta


class GuidePart(FrozenModel):
    """Holds one guide part, an item of what list_guide_parts returns."""

    part: GuidePartName
    line: str
    key: str


class HandBackPreview(FrozenModel):
    """Holds the hand back preview that get_hand_back_preview returns.

    A review assignment uses the open field and the fields set aside.
    """

    answered: int
    open_sequence: SequenceId | None
    set_aside: tuple[SequenceId, ...]
    open_field: FieldOfASequenceId | None
    set_aside_fields: tuple[FieldOfASequenceId, ...]
    outbox_warning: bool
    reasons: tuple[HandBackReason, ...]


class HandBackResult(FrozenModel):
    """Holds the hand back result that get_hand_back_result returns.

    The sizes are in bytes.
    """

    assignment: AssignmentId
    state: AssignmentState
    answers_kept: int
    batch_on_offer: bool
    space_freed: int


class HardwareHolder(FrozenModel):
    """Holds the hardware holder that get_hardware_holder returns."""

    task_kind: HeavyTaskKind
    task: TrainingRunId | EvaluationId | InferenceRunId
    ends_about: dt.datetime | None


class HardwareNeed(FrozenModel):
    """Holds the hardware need that get_hardware_need returns."""

    hardware: Hardware
    slowdown: float


class HeightBandMetrics(FrozenModel):
    """Holds one height band metrics, an item of what list_height_band_metrics returns."""

    band: HeightBand
    richness: int
    detection_rate: float
    naive_occupancy: float
    deployments: tuple[DeploymentId, ...]


class HeldSequence(FrozenModel):
    """Holds one held sequence, an item of what list_held_sequences returns."""

    sequence: SequenceId
    held_by: BatchId | None
    in_set: PrioritisedSetId | None


class HeldSequences(FrozenModel):
    """Holds the held sequences that get_held_sequences returns."""

    count: int
    batches: tuple[BatchSummary, ...]


class HillNumber(FrozenModel):
    """Holds the hill number, a part of the species inventory."""

    order: int
    value: float


class HistoryEntry(FrozenModel):
    """Holds the history entry, a part of the sequence view."""

    event: HistoryEvent
    at: dt.datetime
    batch: BatchId | None
    person: PersonId | None
    not_counted_reason: str | None


class SpeciesOverlap(FrozenModel):
    """Holds the species overlap, a part of the human disturbance."""

    species: str
    overlap: float


class HumanDisturbance(FrozenModel):
    """Holds the human disturbance that get_human_disturbance returns."""

    people_rate: tuple[CameraRate, ...]
    vehicle_rate: tuple[CameraRate, ...]
    overlap_with_species: tuple[SpeciesOverlap, ...]


class ImportRequest(FrozenModel):
    """Holds the import request that get_import_preview receives."""

    register_file: str | None
    period: Period | None
    utc_offset: dt.timedelta
    surveys: frozenset[SurveyId]


class ImportConfirmation(FrozenModel):
    """Holds the import confirmation that confirm_import receives."""

    request: ImportRequest
    grouping_corrections: tuple[GroupingCorrection, ...]
    confirmed_deployments: frozenset[DeploymentId]
    doubt_resolutions: tuple[DoubtResolution, ...]


class ImportedCard(FrozenModel):
    """Holds one imported card, an item of what list_imports returns."""

    card: CardId
    deployment: DeploymentId
    period_start: dt.date
    period_end: dt.date
    imported_by: PersonId
    imported_at: dt.datetime
    computer: str
    sequences: int
    media_unverified: int
    model_run: InferenceRunState | None


class StationGrouping(FrozenModel):
    """Holds the station grouping, a part of the import preview.

    Attributes:
        station: The listed station that the grouping joins; None for a new one.
        proposed_new: Whether the grouping stands at no listed station.
        spellings: The station names that the team typed, which the preview shows and counts.
        labels: The names typed where a new deployment starts without a far-station doubt, which
            alone her correction of the grouping sends (UC-13 V9.3). A grouping without one
            offers no choice.
        doubt: The doubt of a deployment whose reading lies far from its typed station.
    """

    station: StationId | None
    proposed_new: bool
    spellings: frozenset[str]
    labels: frozenset[str]
    doubt: ImportDoubt | None


class ImportPreview(FrozenModel):
    """Holds the import preview that get_import_preview returns."""

    deployments: tuple[BuiltDeployment, ...]
    cameras: tuple[CameraGrouping, ...]
    stations: tuple[StationGrouping, ...]
    cards: tuple[CardGrouping, ...]


class IndividualCard(FrozenModel):
    """Holds one individual card, an item of what list_known_individuals returns."""

    individual: IndividualId
    code: str
    characteristics: tuple[CharacteristicView, ...]
    reference_photos: tuple[ReferencePhotoView, ...]
    last_seen: dt.date
    seen_at_station: bool


class PhotoUpload(FrozenModel):
    """Holds the photo upload, a part of the individual draft."""

    file: str
    flank: Flank


class IndividualChange(FrozenModel):
    """Holds the individual change that update_individual receives."""

    individual: IndividualId
    based_on_version: int
    photos: tuple[PhotoUpload, ...]
    replaced: frozenset[MediaId]
    best: MediaId | None
    characteristics: frozenset[CharacteristicId] | None
    description: str | None


class PhotoView(FrozenModel):
    """Holds the photo view, a part of the individual view."""

    medium: MediaId
    flank: Flank
    best: bool
    file_public: bool
    file_state: FileState
    erase_reason: str | None


class IndividualView(FrozenModel):
    """Holds the individual view that get_individual_by_code returns."""

    individual: IndividualId
    species: SpeciesId
    code: str
    characteristics: frozenset[CharacteristicId]
    description: str
    photos: tuple[PhotoView, ...]
    version: int


class SightingMedium(FrozenModel):
    """Holds the sighting medium, a part of the sighting view."""

    medium: MediaId
    file_state: FileState
    erase_reason: str | None
    on_this_computer: bool


class SightingView(FrozenModel):
    """Holds the sighting view, a part of the individual detail."""

    track: TrackId
    station: str
    height_band: HeightBand | None
    seen_at: dt.datetime
    media: tuple[SightingMedium, ...]


class IndividualDetail(FrozenModel):
    """Holds the individual detail that get_individual_detail returns."""

    view: IndividualView
    sightings: tuple[SightingView, ...]
    sequences_with_pending_answers: int
    flanks_without_photo: frozenset[Flank]


class IndividualDraft(FrozenModel):
    """Holds the individual draft that create_individual receives."""

    species: SpeciesId
    code: str
    characteristics: frozenset[CharacteristicId]
    description: str
    photos: tuple[PhotoUpload, ...]


class Resighting(FrozenModel):
    """Holds the resighting, a part of the individual history."""

    survey: SurveyId
    detections: int


class TimelineEntry(FrozenModel):
    """Holds the timeline entry, a part of the individual history."""

    at: dt.datetime
    camera: CameraId


class IndividualHistory(FrozenModel):
    """Holds one individual history, an item of what list_individual_histories returns."""

    individual: str
    detections: int
    cameras: tuple[CameraId, ...]
    resightings: tuple[Resighting, ...]
    timeline: tuple[TimelineEntry, ...]
    largest_distance_km: float | None


class IndividualMerge(FrozenModel):
    """Holds the individual merge that merge_individuals receives."""

    kept: IndividualId
    absorbed: IndividualId
    characteristics: frozenset[CharacteristicId]
    description: str


class IndividualOutcome(FrozenModel):
    """Holds the individual outcome that get_individual_outcome returns."""

    answer: IndividualAnswer
    earlier_answers: tuple[EarlierAnswer, ...]
    standing: FieldStanding


class IndividualRemoval(FrozenModel):
    """Holds the individual removal that get_individual_removal returns."""

    code: str
    species_corrected: bool


class IndividualStatus(FrozenModel):
    """Holds the individual status that get_individual_status returns."""

    individual: IndividualId
    state: IndividualState
    merged_into: IndividualId | None


class IndividualSummary(FrozenModel):
    """Holds one individual summary, an item of what list_individuals returns."""

    individual: IndividualId
    code: str
    characteristics: frozenset[CharacteristicId]
    best_photo: PhotoView | None
    sightings: int


class IndividualUse(FrozenModel):
    """Holds the individual use that get_individual_use returns."""

    sightings: int
    answers_that_count: int


class InferenceScope(FrozenModel):
    """Holds the inference scope, a part of the inference request."""

    cards: frozenset[CardId]
    deployments: frozenset[DeploymentId]
    survey: SurveyId | None
    batches: frozenset[BatchId]


class InferenceRunSummary(FrozenModel):
    """Holds one inference run summary, an item of what list_active_inference_runs returns.

    ``started_by`` is None for the run that PACHA starts after an import (D-856).
    """

    inference_run: InferenceRunId
    state: InferenceRunState
    covers: InferenceScope
    models: tuple[ModelId, ...]
    estimated_end: dt.datetime | None
    stop_reason: StopReason | None
    started_by: PersonId | None
    computer: str | None
    queued_behind: TrainingRunId | EvaluationId | InferenceRunId | None
    waiting_for_room: bool


class InferenceJobKitOffer(FrozenModel):
    """Holds the inference job kit offer that get_inference_job_kit_offer returns."""

    inference_run: InferenceRunSummary
    job_kit: JobKit


class RegisteredModelRow(FrozenModel):
    """Holds one registered model, an item of what list_registered_models returns."""

    model: ModelId
    model_name: str
    model_version: str
    model_size: str | None
    model_kind: ModelKind
    jobs: frozenset[ObservationFieldId]
    state: ModelState
    public_source: str | None
    trained_here: bool
    dataset_version_name: str | None
    weights_retired: bool
    untested: bool
    local_use_only: bool


class JobOption(FrozenModel):
    """Holds one job option, a part of the inference options."""

    job: ObservationFieldId
    name: str
    current_model: ModelId | None
    comparison_model: ModelId | None


class InferenceOptions(FrozenModel):
    """Holds the inference options that get_inference_options returns."""

    cards: tuple[CardOption, ...]
    deployments: tuple[DeploymentOption, ...]
    batches: tuple[BatchOption, ...]
    models: tuple[RegisteredModelRow, ...]
    jobs: tuple[JobOption, ...]


class LeftOutMedium(FrozenModel):
    """Holds the left out medium, a part of the planned run."""

    medium: MediaId
    sequence: SequenceId
    reason: LeftOutReason


class PlannedModel(FrozenModel):
    """Holds the planned model, a part of the planned run."""

    model: ModelId
    role: ModelUseRole


class PlannedRun(FrozenModel):
    """Holds the planned run, a part of the inference plan."""

    models: tuple[PlannedModel, ...]
    sequences_chosen: int
    sequences_to_classify: int
    media_to_classify: int
    left_out_media: tuple[LeftOutMedium, ...]
    frame_stride: int | None
    estimated_time: dt.timedelta
    queued_behind: TrainingRunId | EvaluationId | InferenceRunId | None


class InferencePlan(FrozenModel):
    """Holds the inference plan that get_inference_plan returns."""

    runs: tuple[PlannedRun, ...]
    hardware: Hardware
    total_estimated_time: dt.timedelta
    time_limit: dt.timedelta
    over_time_limit: bool
    can_make_kit: bool


class InferenceRequest(FrozenModel):
    """Holds the inference request that get_inference_plan receives."""

    scope: InferenceScope
    named_model: ModelId | None


class RunModelUsed(FrozenModel):
    """Holds the run model used, a part of the inference run row."""

    job: ObservationFieldId
    role: ModelUseRole
    model_name: str
    model_version: str
    untested_when_run: bool
    detection_threshold: float | None


class RunProgress(FrozenModel):
    """Holds the run progress, a part of the inference run row."""

    sequences_done: int
    sequences_to_run: int
    estimated_end: dt.datetime | None


class InferenceRunRow(FrozenModel):
    """Holds one inference run row, an item of what list_inference_runs returns."""

    inference_run: InferenceRunId
    name: str
    covers: InferenceScope
    started_by: str | None
    models: tuple[RunModelUsed, ...]
    made_on: dt.date
    duration: dt.timedelta | None
    progress: RunProgress | None
    sequences_with_proposals: int
    sequences_not_used: int
    media_not_read: int
    state: InferenceRunState
    failure_reason: str | None
    retry_offered: bool
    ran_on: str | None


class TrainingRunSummary(FrozenModel):
    """Holds the training run summary that get_latest_training_run returns."""

    training_run: TrainingRunId
    dataset_version: DatasetVersionId
    state: TrainingRunState
    started_by: PersonId
    hardware: Hardware | None
    computer: str | None
    queued_behind: TrainingRunId | EvaluationId | InferenceRunId | None
    stop_reason: StopReason | None
    checkpoint_epoch: int | None
    checkpoint_kept_until: dt.datetime | None


class OutOfMemoryProposal(FrozenModel):
    """Holds the out of memory proposal that get_out_of_memory_proposal returns."""

    training_run: TrainingRunSummary
    smaller_batch_size: int
    configuration: TrainingRunConfiguration


class RepeatedCrash(FrozenModel):
    """Holds the repeated crash that get_repeated_crash returns."""

    crashes: int
    likely_causes: tuple[CrashCause, ...]


class InterruptedRunView(FrozenModel):
    """Holds the interrupted run view that get_interrupted_run_view returns."""

    computer: str
    stop_reason: StopReason
    checkpoint_epoch: int | None
    offered_acts: frozenset[RunAct]
    repeated_crash: RepeatedCrash | None
    out_of_memory_proposal: OutOfMemoryProposal | None


class JobKitOffer(FrozenModel):
    """Holds the job kit offer that get_job_kit_offer returns."""

    check: TrainingRunCheck
    training_run: TrainingRunSummary
    job_kit: JobKit


class JobValue(FrozenModel):
    """Holds one value of a job's field, an item of what list_job_values returns."""

    value: FieldValueId
    name: str
    name_translations: tuple[LocalisedText, ...]
    scientific_name: str | None
    rank: TaxonRank | None
    status: ValueStatus


class KitRefusal(FrozenModel):
    """Holds the kit refusal that get_job_kit_refusal returns."""

    reason: KitRefusalReason
    licence: str | None


class LastAnswer(FrozenModel):
    """Holds the last answer that get_last_answer returns."""

    answered_at: dt.datetime | None
    within_notice_days: bool


class LateAct(FrozenModel):
    """Holds one late act, an item of a group of late acts."""

    record: RecordId
    record_type: str
    sequence: SequenceId | None
    field: ObservationFieldId | None
    arrived_at: dt.datetime


class LateActsSummary(FrozenModel):
    """Holds one group of late acts, an item of what list_late_acts returns."""

    author: PersonId
    author_name: str
    batch: BatchCode | None
    reason: NotCountedReason
    left: bool
    acts: tuple[LateAct, ...]


class LearnedFields(FrozenModel):
    """Holds one learned fields, an item of what list_learned_fields returns."""

    training_run: TrainingRunId
    fields: frozenset[ObservationFieldId]


class LeftOutGroup(FrozenModel):
    """Holds one left out group, an item of what list_left_out_groups returns."""

    reason: LeftOutReason
    count: int


class LevelDetectionCount(FrozenModel):
    """Holds one level detection count, an item of what list_detection_counts_by_level returns."""

    level: EvidenceLevel
    detections: int


class PartitionScope(FrozenModel):
    """Holds the partition scope that lock_partition receives."""

    kind: BatchKind
    level: ScopeLevel
    survey: SurveyId | None
    stations: frozenset[StationId]
    deployments: frozenset[DeploymentId]
    prioritised_set: PrioritisedSetId | None
    batches: frozenset[BatchId]


class LockConflict(FrozenModel):
    """Holds the lock conflict that get_lock_conflict returns."""

    holder: PersonId
    since: dt.datetime
    asked_for: PartitionScope
    asked_fields: frozenset[ObservationFieldId]
    shared_levels: tuple[PartitionScope, ...]


class LostMediumView(FrozenModel):
    """Holds the lost medium view that get_lost_medium returns."""

    medium: MediaId
    lost: bool
    lost_reason: str | None
    record_kept: bool
    sequence_mark: SequenceMark


class LostPlaceEffect(FrozenModel):
    """Holds the lost place effect that get_lost_place_effect returns."""

    deployments_back_to_ingested: tuple[str, ...]
    cards_no_longer_backed_up: frozenset[CardId]
    not_yet_cleaned: NotYetCleanedPlace | None


class MakeModelMismatch(FrozenModel):
    """Holds the make model mismatch that get_make_model_mismatch returns."""

    camera: CameraId
    recorded_make: str | None
    recorded_model: str | None
    recorded_serial_number: str | None
    photos_make: str | None
    photos_model: str | None
    photos_serial_number: str | None
    card: str


class MakeModelProposal(FrozenModel):
    """Holds the make model proposal that get_make_model_proposal returns."""

    camera: CameraId
    camera_make: str | None
    camera_model: str | None
    serial_number: str | None
    card: str


class MediaFile(FrozenModel):
    """Holds the media file that get_medium returns.

    The local API writes the content as URL-safe base64, the form of RFC 4648, section 5. JSON
    has no type for bytes, and Pydantic writes bytes as UTF-8 text by default, which fails on
    the first byte of a JPEG, 0xFF. The window decodes the text and shows the photo or the clip
    from it (D-1049, ADR-0013).
    """

    model_config = ConfigDict(
        strict=True,
        frozen=True,
        extra="forbid",
        ser_json_bytes="base64",
        val_json_bytes="base64",
    )

    medium: MediaId
    kind: MediaKind | None
    content: bytes | None
    opens: bool


class MediaMoveResult(FrozenModel):
    """Holds the media move result that get_media_move_result returns."""

    moved_media: int
    source: DeploymentFigures
    target: DeploymentFigures
    card_moved_to: VisitId | None
    target_station_protected: bool
    marked_dataset_versions: tuple[DatasetVersionMark, ...]


class MediaMoveWarning(FrozenModel):
    """Holds the media move warning that get_media_move_warning returns."""

    sequences_with_answers: int
    sequences_in_open_batches: int


class MediaSelection(FrozenModel):
    """Names the media of one act by exactly one of a set of media, one card or one deployment.

    A coordinator sends a file, a card or a deployment's media to the recycle bin in one act
    (UC-10 V7.1). The constructor refuses a selection that names two of the three or none, so no
    operation has to guess which one she meant (C9 of D-1066). The operation itself refuses an
    empty set, because only its module knows which media exist.
    """

    media: frozenset[MediaId] | None
    card: CardId | None
    deployment: DeploymentId | None

    @model_validator(mode="after")
    def _names_exactly_one(self) -> Self:
        """Refuse a selection that names more than one of its three parts, or none.

        Raises:
            ValueError: When the selection breaks that rule.
        """
        if sum(part is not None for part in (self.media, self.card, self.deployment)) != 1:
            message = "a selection names a set of media, one card or one deployment, and only one"
            raise ValueError(message)
        return self


class DeploymentNights(FrozenModel):
    """Holds the nights that one deployment would lose, a part of the file state warning."""

    deployment: DeploymentId
    nights: int


class FileStateWarning(FrozenModel):
    """Holds the file state warning that get_file_state_warning returns.

    Its three parts are empty when the files would come back, and when nothing would stop counting.
    """

    nights: tuple[DeploymentNights, ...]
    detections: tuple[SpeciesDetections, ...]
    versions: frozenset[DatasetVersionId]


class MediaShortfall(FrozenModel):
    """Holds one media shortfall, an item of what list_media_shortfalls returns.

    The sizes are in bytes.
    """

    person: PersonId
    batch: BatchId
    sequences_waiting: int
    room_needed: int
    room_free_above_floor: int


class MediaTimeBounds(FrozenModel):
    """Holds the media time bounds that get_media_time_bounds returns."""

    first_medium_time: dt.datetime | None
    last_confirmed_medium_time: dt.datetime | None
    card: str | None


class MediaView(FrozenModel):
    """Holds the media view, a part of the sequence to answer."""

    medium: MediaId
    kind: MediaKind
    taken_at: dt.datetime
    state: FileState | None


class MediaWait(FrozenModel):
    """Holds the media wait that get_media_wait returns.

    The sizes are in bytes.
    """

    sequences_waiting: int
    room_needed: int
    free_above_floor: int


class MediumRecord(FrozenModel):
    """Holds the medium record, a part of the sequence view."""

    media: MediaId
    file_state: FileState
    boxes: tuple[BoundingBoxId, ...]
    tracks: tuple[TrackId, ...]
    erase_reason: str | None


class MergeEntry(FrozenModel):
    """Holds one merge entry, an item of what list_merges returns."""

    merge: MergeId
    kept: str
    absorbed: str
    made_by: str
    made_at: dt.datetime


class MergeRefusal(FrozenModel):
    """Holds the merge refusal that get_merge_refusal returns."""

    reason: MergeRefusalReason
    sequence: SequenceId | None


class MessageDraft(FrozenModel):
    """Holds the message draft that write_message receives."""

    sequence: SequenceId
    field: ObservationFieldId
    text: str
    addressed_to: PersonId | None
    reply_to: MessageId | None
    reference: MediaReference | None


class SpeciesRecall(FrozenModel):
    """Holds the species recall, a part of the method figures."""

    species: str
    recall: IntervalMeasure


class MethodFigures(FrozenModel):
    """Holds the method figures, a part of the validation report.

    ``confidence_fit`` is the share right among the fields that the method declares at least 95%
    sure. The figure stays empty when the method declares no field that sure (UC-47 V2).
    """

    method: ValidationMethod
    accuracy: IntervalMeasure
    recall_per_species: tuple[SpeciesRecall, ...]
    missed_animals: int
    answers_per_final_field: int
    confidence_fit: float | None


class MetricDeployment(FrozenModel):
    """Holds the metric deployment, a part of the metric map."""

    deployment: DeploymentId
    station: str
    value: float | None
    below_minimum_effort: bool
    descriptive: bool


class MetricMap(FrozenModel):
    """Holds the metric map that get_map_by_metric returns."""

    metric: MapMetric
    deployments: tuple[MetricDeployment, ...]


class MissingEvaluationNotice(FrozenModel):
    """Holds the missing evaluation notice that get_missing_evaluation_notice returns."""

    reason: MissingEvaluationReason
    evaluation: EvaluationId | None
    state: EvaluationState | None


class ModelRow(FrozenModel):
    """Holds the model row, a part of the model comparison."""

    model: ModelId
    model_size: str
    state: ModelState
    is_current: bool
    minutes_per1000_media: dt.timedelta | None
    minutes_to_time: dt.timedelta
    errors: ErrorsPer1000 | None
    evaluation_measures: tuple[MeasureReading, ...]
    untested: bool
    test_result: str | None
    detection_threshold: float | None


class TradeOff(FrozenModel):
    """Holds the trade off, a part of the model comparison."""

    better_model: ModelId
    errors_less_per1000: int
    extra_minutes_per1000: dt.timedelta


class ModelComparison(FrozenModel):
    """Holds the model comparison that get_model_comparison returns."""

    job: ObservationFieldId
    models: tuple[ModelRow, ...]
    other_chooser: ChoiceNotice | None
    suggestion: TradeOff | None


class ModelDecisionView(FrozenModel):
    """Holds the model decision view that get_model_decision returns."""

    model: ModelId
    state: ModelState
    decided_by: PersonId
    decided_at: dt.datetime
    reasons: str | None
    weights_may_be_deleted: bool


class ModelToImport(FrozenModel):
    """Holds the model to import that list_proposed_category_mappings receives.

    Each public model that list_public_models returns takes this form too.
    """

    public_source: str | None
    weights_file: str | None
    model_name: str
    model_version: str
    model_size: str


class ModelImportDeclaration(FrozenModel):
    """Holds the model import declaration that import_external_model receives."""

    model_to_import: ModelToImport
    provenance: str
    licence: str
    job: ObservationFieldId
    model_kind: ModelKind
    detector: DetectorId | None
    mapping: frozenset[CategoryMapping]
    declared_training: DeclaredTraining
    accepted_warnings: frozenset[enumerations.ImportWarning]


class ModelOffer(FrozenModel):
    """Holds one model offer, an item of what list_comparison_candidates returns."""

    model: ModelId
    model_size: str


class ModelOnlyAnalysis(FrozenModel):
    """Holds the model only analysis that get_model_only_analysis returns."""

    label: str
    models_used: tuple[AnalysisModelUsed, ...]
    counted_sequences: int
    disagreements: tuple[SequenceId, ...]
    sequences_without_result: int
    not_automated_labels: tuple[CategoryLabelCount, ...]
    untested_labels: tuple[CategoryLabelCount, ...]


class ModelRemoval(FrozenModel):
    """Holds the model removal that get_model_removal returns."""

    model_name: str
    model_version: str
    model_size: str
    weights_size: float


class ModelStateNotice(FrozenModel):
    """Holds the model state notice that get_model_state_notice returns."""

    model: ModelId
    state: ModelState
    weights_deleted: bool
    imported_public: bool


class ModelSummary(FrozenModel):
    """Holds the model summary that get_model_summary returns."""

    model: ModelId
    model_name: str
    model_version: str
    model_size: str
    state: ModelState
    registered_on: dt.date
    provenance: str
    licence: str
    local_use_only: bool
    mapping: tuple[CategoryMapping, ...]
    declared_training: DeclaredTraining
    training_can_start: bool
    detection_threshold: float | None


class ModelTiming(FrozenModel):
    """Holds one model timing, an item of what list_model_timings returns."""

    model: ModelId
    minutes_per1000_media: dt.timedelta


class ModelUseView(FrozenModel):
    """Holds one model use view, an item of what list_model_uses returns."""

    use_kind: ModelUseKind
    since: dt.datetime
    other_model: ModelId | None
    training_run: TrainingRunId | None
    job: ObservationFieldId | None


class MonthlyAccuracy(FrozenModel):
    """Holds the monthly accuracy, a part of the validation report."""

    month: dt.date
    method: ValidationMethod
    accuracy: IntervalMeasure


class NamedView(FrozenModel):
    """Holds the named view that get_view returns."""

    name: str
    filters: AnalysisFilters
    kept_on_this_computer: bool


class NameHolder(FrozenModel):
    """Holds the name holder that get_name_holder returns."""

    field: str
    value: str | None
    retired: bool


class NetworkDriveLogin(FrozenModel):
    """Holds the network drive login, a part of the storage access."""

    user_name: str
    password: str


class NewBackupPlace(FrozenModel):
    """Holds the new backup place that create_backup_place receives."""

    name: str
    kind: BackupPlaceKind
    location: str
    keeper: PersonId


class NewStation(FrozenModel):
    """Holds the new station, a part of the new deployment."""

    code: str
    location_name: str
    coordinates: Position


class NewDeployment(FrozenModel):
    """Holds the new deployment that create_deployment receives."""

    camera: CameraId
    station: StationId | None
    new_station: NewStation | None
    start: dt.datetime
    utc_offset: dt.timedelta
    surveys: frozenset[SurveyId]
    set_up_by: frozenset[str]
    camera_settings: CameraSettings
    detection_geometry: DetectionGeometry | None
    acknowledged_warnings: frozenset[DeploymentWarning]


class NewVisit(FrozenModel):
    """Holds the new visit that add_visit_by_hand receives.

    The station and the new station are filled only for a relocation.
    """

    action: VisitAction
    moment: dt.datetime
    camera_on: bool
    clock_found_wrong: bool | None
    camera_time_before_correction: dt.datetime | None
    card_out: CardId | None
    card_in: CardId | None
    camera_brought: CameraId | None
    station: StationId | None
    new_station: NewStation | None


class NextThing(FrozenModel):
    """Holds the next thing, a part of the role work."""

    kind: PendingItemKind
    subject: str
    remaining: int | None
    estimated_time: dt.timedelta | None


class NothingMatches(FrozenModel):
    """Holds the nothing matches, a part of the sequence list."""

    filter_leaving_out_most: str
    matches_without_it: int


class Notice(FrozenModel):
    """Holds one notice, an item of what list_notices returns."""

    kind: NoticeKind
    reason: ClosureReason | None
    assignment: AssignmentId | None
    field: FieldOfASequenceId | None
    notice: NoticeId | None
    text: str | None
    read: bool
    raised_at: dt.datetime | None


class NumberRange(FrozenModel):
    """Holds the number range, a part of the observation field draft."""

    lowest: float
    highest: float


class ChoiceView(FrozenModel):
    """Holds one value that an annotator may choose, a part of the field to answer."""

    value: str
    name: str
    name_translations: tuple[LocalisedText, ...]
    definition: str | None
    definition_translations: tuple[LocalisedText, ...]
    scientific_name: str | None
    rank: TaxonRank | None
    shown_first: bool
    last_answered_at: dt.datetime | None


class FieldToAnswer(FrozenModel):
    """Holds one field that an annotator answers, which list_fields_to_answer returns."""

    field: ObservationFieldId
    name: str
    name_translations: tuple[LocalisedText, ...]
    kind: FieldKind
    several_values: bool
    answer_granularity: AnswerGranularity
    unit: str | None
    range: NumberRange | None
    depends_on: tuple[ObservationFieldId, ...]
    choices: tuple[ChoiceView, ...]


class TextChange(FrozenModel):
    """Holds the text change, a part of the observation field change."""

    value: FieldValueId | None
    purpose: str
    language: InterfaceLanguage
    text: str


class ValueDraft(FrozenModel):
    """Holds the value draft that split_value receives."""

    name: str
    original_language: InterfaceLanguage
    name_translations: tuple[LocalisedText, ...]
    definitions: tuple[LocalisedText, ...]
    camtrap_term: str | None
    scientific_name: str | None
    taxon_class: str | None
    taxon_order: str | None
    taxon_family: str | None
    iucn_category: ThreatCategory | None
    national_category: ThreatCategory | None
    feeding_guild: str | None


class ObservationFieldChange(FrozenModel):
    """Holds the observation field change that get_field_as_asked receives."""

    added_values: tuple[ValueDraft, ...]
    text_changes: tuple[TextChange, ...]
    depends_on: frozenset[ObservationFieldId] | None
    retired_values: frozenset[FieldValueId]
    field_retired: bool
    # The species that join or leave the organisation's list of species identified individually
    # (D-284). Both stay empty unless she names a species, so a change that names none is the
    # change it was before the list had an act (D-1114).
    species_joining_list: frozenset[FieldValueId] = frozenset()
    species_leaving_list: frozenset[FieldValueId] = frozenset()


class ObservationFieldDraft(FrozenModel):
    """Holds the observation field draft that create_observation_field receives."""

    name: str
    original_language: InterfaceLanguage
    name_translations: tuple[LocalisedText, ...]
    description: str
    kind: FieldKind
    values: tuple[ValueDraft, ...]
    values_per_answer: bool | None
    answer_granularity: AnswerGranularity
    unit: str | None
    range: NumberRange | None
    tolerance: float | None
    depends_on: frozenset[ObservationFieldId]


class ObservationFieldListItem(FrozenModel):
    """Holds one observation field list item, an item of what list_observation_fields returns."""

    field: ObservationFieldId
    name: str
    hidden: bool
    current_values: int | None
    retired_values: int | None


class ObservationFieldView(FrozenModel):
    """Holds the observation field view that get_observation_field_by_name returns."""

    field: ObservationFieldId
    name: str
    hidden: bool
    name_translations: tuple[LocalisedText, ...]
    description: str | None
    kind: FieldKind | None
    several_values: bool | None
    answer_granularity: AnswerGranularity | None
    unit: str | None
    range: NumberRange | None
    tolerance: float | None
    depends_on: tuple[str, ...]
    retired: bool | None
    fixed: bool
    readers: FieldReaders | None
    values: tuple[FieldValueView, ...]


class OfferCounts(FrozenModel):
    """Holds the offer counts that get_offer_counts returns."""

    day: int
    night: int
    with_proposals: int
    without_proposals: int


class UnappliedFilter(FrozenModel):
    """Holds the unapplied filter, a part of the opened view."""

    filter: str
    reason: UnappliedReason


class OpenedView(FrozenModel):
    """Holds the opened view that get_opened_view returns."""

    filters: AnalysisFilters
    not_applied: tuple[UnappliedFilter, ...]


class OpenFieldsNotice(FrozenModel):
    """Holds one open fields notice, an item of what list_batches_with_open_fields returns."""

    batch: BatchId
    open_fields: frozenset[FieldOfASequenceId]
    people: frozenset[PersonId]


class OrganisationFound(FrozenModel):
    """Holds one organisation found, an item of what list_organisations_found returns."""

    organisation: OrganisationId
    name: str
    shared_by: str


class OutboxSummary(FrozenModel):
    """Holds the outbox summary that get_outbox_summary returns."""

    answers_waiting: int
    offline_for: dt.timedelta
    reminder_due: bool


class PartitionFilters(FrozenModel):
    """Holds the partition filters, a part of the partition request."""

    camera: CameraId | None
    species: str | None
    observation_type: TrackKind | None
    species_basis: SpeciesBasis | None
    field_state: FieldStateFilter | None
    day_or_night: DayOrNight | None
    difficulty: float | None
    confidence_band: ConfidenceBand | None
    individually_identified: bool | None


class ProposedBatch(FrozenModel):
    """Holds the proposed batch that accept_partition receives."""

    key: str
    kind: BatchKind
    survey: SurveyId
    card_or_station: str | None
    species_group: str | None
    cameras: frozenset[CameraId]
    period: Period
    sequences: tuple[SequenceId, ...]
    doubtful_fields: tuple[DoubtfulFieldView, ...]
    fields: frozenset[ObservationFieldId]
    carries_proposals: bool
    night_share: float
    difficulty: float
    difficulty_reasons: frozenset[str]
    blind: bool
    priority: int | None


class PartitionProposal(FrozenModel):
    """Holds the partition proposal that get_partition_proposal returns."""

    batches: tuple[ProposedBatch, ...]
    sequences_entering: int
    left_out: tuple[LeftOutGroup, ...]
    model_unproven: bool


class PartitionRequest(FrozenModel):
    """Holds the partition request that get_partition_proposal receives."""

    scope: PartitionScope
    period: Period | None
    filters: PartitionFilters | None
    criterion: PartitionCriterion
    fields: frozenset[ObservationFieldId]
    doubt_reasons: frozenset[ReviewReason]
    batch_size: int
    blind: bool
    # The sequences that the shortcut of the reopened-fields reminder narrows the scope to; None
    # takes the whole scope (UC-06 V11.2).
    narrowed_to: frozenset[SequenceId] | None = None


class PendingItem(FrozenModel):
    """Holds the pending item, a part of the role work."""

    kind: PendingItemKind
    count: int
    waited_days: int | None
    time_limit: dt.datetime | None
    subject: str | None
    warning: ItemWarning | None


class RoleWork(FrozenModel):
    """Holds the role work, a part of the pending work."""

    role: Role
    next_thing: NextThing | None
    items: tuple[PendingItem, ...]


class WeekFigure(FrozenModel):
    """Holds the week figure, a part of the pending work."""

    measure: WeekMeasure
    count: int


class PendingWork(FrozenModel):
    """Holds the pending work that get_pending_work returns."""

    roles: tuple[RoleWork, ...]
    week_figures: tuple[WeekFigure, ...]
    recent_activity: tuple[ActivityLine, ...]
    notices: tuple[Notice, ...]


class PeopleAndVehicles(FrozenModel):
    """Holds the people and vehicles that get_people_and_vehicles returns."""

    people: int
    vehicles: int
    media_not_public: tuple[MediaId, ...]


class PeopleInSequence(FrozenModel):
    """Holds the people in sequence that get_people_in_sequence returns."""

    people_count: int
    media_not_public: tuple[MediaId, ...]


class PersonListItem(FrozenModel):
    """Holds the person list item that get_person_by_full_name returns."""

    person: PersonId
    full_name: str
    roles: frozenset[Role]
    status: PersonStatus
    open_load: int


class PeopleListing(FrozenModel):
    """Holds the people listing that get_people_listing returns."""

    people: tuple[PersonListItem, ...]
    coordinators_folder_holders: int
    only_active_coordinator: bool


class PeriodCheck(FrozenModel):
    """Holds the period check that get_period_without_work_check returns."""

    outside_deployment: bool
    overlapping_deployment: DeploymentSummary | None
    photo_count: int
    video_count: int
    nights_left_out: int


class RoleGrantData(FrozenModel):
    """Holds the role grant data, a part of the person changes."""

    role: Role
    ends_on: dt.date | None
    specialty: frozenset[TaxonomicGroupId]
    escalation_days: int | None
    review_batch_days: int | None


class PersonChanges(FrozenModel):
    """Holds the person changes that update_person receives."""

    roles_to_grant: tuple[RoleGrantData, ...]
    roles_to_remove: frozenset[Role]
    specialty: frozenset[TaxonomicGroupId] | None
    status: PersonStatus | None


class PersonData(FrozenModel):
    """Holds the person data that create_person receives."""

    full_name: str
    contact: str
    roles: frozenset[Role]
    specialty: frozenset[TaxonomicGroupId]


class RoleHeld(FrozenModel):
    """Holds the role held, a part of the person detail."""

    role: Role
    granted_by: str
    granted_at: dt.datetime
    ends_on: dt.date | None
    escalation_days: int | None
    review_batch_days: int | None


class PersonDetail(FrozenModel):
    """Holds the person detail that get_person returns."""

    person: PersonId
    full_name: str
    contact: str | None
    display_name: str | None
    roles: tuple[RoleHeld, ...]
    status: PersonStatus
    specialty: frozenset[TaxonomicGroupId]
    assignments: tuple[AssignmentSummary, ...]
    devices: tuple[ConnectedDevice, ...]
    imported: int
    started: int
    accepted: int
    shared_folders: frozenset[FolderKind]


class PersonInvitation(FrozenModel):
    """Holds the person invitation that get_person_invitation returns."""

    person: PersonId
    full_name: str
    roles: frozenset[Role]
    status: PersonStatus
    shared_folders: frozenset[FolderKind]
    join_code: str | None


class PersonOrVehicleAnswer(FrozenModel):
    """Holds the person or vehicle answer that get_answer_holding_person_or_vehicle returns."""

    author: PersonId
    sequence: SequenceId
    value: str
    given_at: dt.datetime


class PersonRemoval(FrozenModel):
    """Holds the person removal that get_person_removal returns."""

    person: PersonId
    withdrawn_folders: frozenset[FolderKind]
    backups_not_cleaned: tuple[BackupHeld, ...]


class PlaceAdvice(FrozenModel):
    """Holds the place advice that get_place_advice returns."""

    kind: PlaceKind
    warnings: tuple[str, ...]


class PrecisionAlert(FrozenModel):
    """Holds one precision alert, an item of what list_precision_alerts returns."""

    model: ModelId
    category: FieldValueId
    low_end_before: float
    low_end_after: float


class PreparationStage(FrozenModel):
    """Holds the preparation stage, a part of the preparation progress."""

    stage: StageName
    usual_duration: dt.timedelta
    done: bool


class PreparationProgress(FrozenModel):
    """Holds the preparation progress that get_preparation_progress returns."""

    stages: tuple[PreparationStage, ...]
    stages_left: int


class PrioritisationScope(FrozenModel):
    """Holds the prioritisation scope that get_sequence_ranking receives."""

    survey: SurveyId | None
    stations: frozenset[StationId]
    deployments: frozenset[DeploymentId]
    period: Period | None


class RankingModelSummary(FrozenModel):
    """Holds the ranking model summary, a part of the sequence ranking."""

    model: ModelId
    name: str
    untested: bool


class PrioritisedSetSummary(FrozenModel):
    """Holds the prioritised set summary that get_latest_prioritised_set returns."""

    set: PrioritisedSetId
    count: int
    model: RankingModelSummary
    released_by: str
    released_on: dt.date


class ProposalAcceptance(FrozenModel):
    """Holds the proposal acceptance that accept_proposals receives."""

    scope: AcceptanceScope
    track: TrackId | None
    field: ObservationFieldId | None
    value: str | None
    model: ModelId | None


class ProposalAdjustment(FrozenModel):
    """Holds the proposal adjustment that get_adjusted_proposal receives."""

    kind: AdjustmentKind
    batches: tuple[str, ...]
    sequences: tuple[SequenceId, ...]
    difficulty: float | None
    warning_confirmed: bool


class ProposalSummary(FrozenModel):
    """Holds the proposal summary, a part of the sequence view."""

    model: ModelId
    value: str
    confidence: float


class ProposedPreviousDeployment(FrozenModel):
    """Holds the proposed previous deployment that get_proposed_previous_deployment returns."""

    new_deployment: DeploymentId
    proposed: DeploymentSummary | None
    station_deployments: tuple[DeploymentSummary, ...]


class QuestionMatch(FrozenModel):
    """Holds the question match that save_form_mapping receives."""

    question: str
    meaning: VisitAnswerKind


class QueuePosition(FrozenModel):
    """Holds the queue position that get_queue_position returns."""

    computer: str
    holder: HardwareHolder
    runs_ahead: tuple[TrainingRunId, ...]
    should_start_about: dt.datetime | None


class RaisedCount(FrozenModel):
    """Holds the raised count, a part of the sequence answer."""

    species: str
    count: int


class RangeViolation(FrozenModel):
    """Holds one range violation, an item of what list_range_violations returns."""

    parameter: str
    range: str
    dependent_on: str | None


class RankedSequence(FrozenModel):
    """Holds the ranked sequence, a part of the sequence ranking."""

    sequence: SequenceId
    rank: int
    confidence: float
    disagrees_with_comparison_model: bool
    proposals: tuple[ProposalView, ...]


class RankingCriterion(FrozenModel):
    """Holds the ranking criterion that get_sequence_ranking receives."""

    kind: CriterionKind
    species: str | None
    deployment: DeploymentId | None


class RateRequest(FrozenModel):
    """Holds the rate request that get_detection_rate_report receives."""

    survey: SurveyId
    period: Period | None
    evidence_level: EvidenceLevel
    independence_interval: dt.timedelta


class ReadingBarrier(FrozenModel):
    """Holds the reading barrier that get_reading_barrier returns."""

    person: str
    reason: NotReadableBecause


class ReadyReply(FrozenModel):
    """Holds one ready reply, an item of what list_ready_replies returns."""

    text: str


class TrackProposalView(FrozenModel):
    """Holds the track proposal view, a part of the sequence to answer."""

    track: TrackId
    field: ObservationFieldId
    value: str
    probability: float
    models: frozenset[ModelId]


class RecomputedProposal(FrozenModel):
    """Holds one recomputed proposal, an item of what list_recomputed_proposals returns."""

    proposal: TrackProposalView
    detection_threshold: float
    input: MediaInput


class RecomputeSettings(FrozenModel):
    """Holds the recompute settings that recompute_proposals receives."""

    detection_threshold: float | None
    brighter_copy: bool


class RefusedAct(FrozenModel):
    """Holds one refused act, an item of what list_refused_acts returns."""

    record_file: RecordFileRef
    record: RecordId | None
    author: PersonId
    computer_key: ComputerKeyId
    reason: RefusedActReason
    arrived_at: dt.datetime


class RefusedPerson(FrozenModel):
    """Holds one refused person, an item of what list_refused_people returns."""

    person: PersonId
    batch: BatchId
    reason: RefusalReason
    restricted_field: ObservationFieldId | None


class RegisteredEntry(FrozenModel):
    """Holds one registered entry, an item of what list_registered_entries returns."""

    entry: EpicollectEntryId
    registered_by: PersonId
    registered_at: dt.datetime


class RegisterErasurePreview(FrozenModel):
    """Holds the register erasure preview that get_register_erasure_preview returns."""

    visits: int
    typed_notes: int
    recordings: int


class RegistrationOutcome(FrozenModel):
    """Holds one registration outcome, an item of what list_registration_outcomes returns."""

    identifier: str
    outcome: RegistrationOutcomeKind
    holder: CameraSummary | None


class RemovalSummary(FrozenModel):
    """Holds the removal summary that get_removal_summary returns."""

    removed_field: str | None
    removed_value: str | None
    open_batches_left: tuple[BatchCode, ...]
    sequences_judged_again: int


class ReopenedFieldsReminder(FrozenModel):
    """Holds the reopened fields reminder that get_reopened_fields_reminder returns."""

    fields_waiting: int
    surveys: frozenset[SurveyId]
    cards: frozenset[CardId]
    # The sequences and observation fields that reopened, which the reminder's shortcut partitions
    # and asks (UC-06 V11.2).
    sequences: frozenset[SequenceId]
    fields: frozenset[ObservationFieldId]
    cause: ReopenCause


class ReopenOffer(FrozenModel):
    """Holds the reopen offer that get_reopen_offer returns."""

    replaced_deployment: DeploymentSummary | None
    offer_available: bool
    replaced_camera_status: CameraStatus | None


class RescoredEvaluation(FrozenModel):
    """Holds the rescored evaluation that get_rescored_evaluation returns."""

    evaluation: EvaluationId
    changed_test_tracks: int
    original_categories: tuple[CategoryReading, ...]
    rescored_categories: tuple[CategoryReading, ...]
    original_recommended: RecommendedVerdictReading
    rescored_recommended: RecommendedVerdictReading


class RestoreConflict(FrozenModel):
    """Holds one restore conflict, an item of what list_camera_restore_conflicts returns."""

    conflict: RestoreConflictKind
    proposed_fix: ConflictFix | None


class RestoredFile(FrozenModel):
    """Holds the restored file, a part of the restore result."""

    file_name: str
    folder: str
    in_recycle_bin: bool


class RestoreFix(FrozenModel):
    """Holds the restore fix that restore_survey receives."""

    kind: RestoreConflictKind
    survey_name: str | None


class RestoreOutcome(FrozenModel):
    """Holds the restore outcome that get_restore_outcome returns."""

    deployment: DeploymentDetail
    undo_available: bool
    undo_changes: tuple[str, ...]
    undo_blocked_by: tuple[BlockReason, ...]


class RestorePasswordCheck(FrozenModel):
    """Holds the restore password check that get_restore_password_check returns."""

    opens_coordinators_part: bool
    password_given_on: dt.date


class RestorePlan(FrozenModel):
    """Holds the restore plan that get_restore_plan returns."""

    deployments: tuple[DeploymentCopyPlan, ...]
    record_files: FileTotals
    free_space: int
    password_given_on: dt.date


class RestoreRequest(FrozenModel):
    """Holds the restore request that restore_from_backup receives.

    A request with deployment = None restores everything into a new, empty folder of the cloud
    store.
    """

    backup: BackupPlaceId | None
    deployment: DeploymentId | None


class SkippedFile(FrozenModel):
    """Holds the skipped file, a part of the restore result."""

    file_name: str
    erased_mark: ErasedMark


class RestoreResult(FrozenModel):
    """Holds the restore result that get_restore_result returns."""

    restored: tuple[RestoredFile, ...]
    skipped_erased: tuple[SkippedFile, ...]
    failed: tuple[FailedFile, ...]
    coordinators_part_restored: bool
    estimated_time: TimeRange | None


class RestoreUndoPreview(FrozenModel):
    """Holds the restore undo preview that get_restore_undo_preview returns."""

    changes: tuple[str, ...]
    blocked_by: str | None


class RestrictionImpact(FrozenModel):
    """Holds the restriction impact that get_restriction_impact returns."""

    answers: int
    dataset_versions: tuple[str, ...]
    packages: tuple[str, ...]


class ResultChangePreview(FrozenModel):
    """Holds the result change preview that get_result_change_preview returns."""

    event: CameraEventId
    new_result: RetrievalResult
    new_state: CameraState
    nights_leaving_effort: int | None
    nights_returning_to_effort: int | None


class RetrainingScopeChoice(FrozenModel):
    """Holds the retraining scope choice that trigger_retraining receives."""

    surveys: frozenset[SurveyId]
    deployments: frozenset[DeploymentId]
    period: Period | None
    target_fields: frozenset[ObservationFieldId]


class ScopeEntry(FrozenModel):
    """Holds the scope entry, a part of the retraining request summary."""

    scope: RetrainingScopeChoice
    added_by: str
    added_at: dt.datetime
    reasons: str


class Withdrawal(FrozenModel):
    """Holds the withdrawal, a part of the retraining request summary."""

    withdrawn_by: str
    withdrawn_at: dt.datetime
    reason: str


class RetrainingRequestSummary(FrozenModel):
    """Holds the retraining request summary that get_latest_retraining_request returns."""

    request: RetrainingRequestId
    state: RetrainingState
    made_by: PersonId
    made_at: dt.datetime
    addressed_to: frozenset[Role]
    summary_model: ModelId
    model_change: CurrentModel | None
    scopes: tuple[ScopeEntry, ...]
    withdrawal: Withdrawal | None


class ValueChange(FrozenModel):
    """Holds the value change, a part of the return warning.

    The fields ``group`` and ``field`` go beyond the class's design. A person has one reliability
    for each species group and for each other field, so the warning names which one goes back
    («Lorena Castillo would go back to 0.80 on birds», UC-47 V5.1). Both are empty for a weight.
    """

    person: PersonId
    value: CalibratedValue
    now: float
    after: float
    group: SpeciesGroupId | None = None
    field: ObservationFieldId | None = None


class ReturnWarning(FrozenModel):
    """Holds the return warning that get_return_warning returns."""

    target: CalibrationId | None
    changes: tuple[ValueChange, ...]
    fields_becoming_final: int
    fields_stopping_being_final: int


class ReviewAssignmentSummary(FrozenModel):
    """Holds one review assignment summary, an item of what list_review_assignments returns."""

    assignment: AssignmentId
    batch: BatchId | None
    field: FieldOfASequenceId | None
    time_limit: dt.date | None
    assigned_by: str | None


class ReviewBatchOffer(FrozenModel):
    """Holds one review batch offer, an item of what list_offered_review_batches returns."""

    batch: BatchId
    code: BatchCode | None
    survey: SurveyId | None
    period: Period | None
    doubtful_fields: tuple[DoubtfulFieldNeed, ...]
    holders: frozenset[PersonId]
    assignment: AssignmentId | None
    fields_left: int | None


class ReviewedEvaluation(FrozenModel):
    """Holds the reviewed evaluation that get_reviewed_evaluation returns."""

    evaluation: EvaluationId
    state: EvaluationReviewState
    verdict: VerdictValue
    reasons: str
    reviewed_by: PersonId
    reviewed_at: dt.datetime


class ReviewedEvaluationLine(FrozenModel):
    """Holds one reviewed evaluation line, an item of what list_reviewed_evaluations returns."""

    evaluation: EvaluationId
    dataset_version: DatasetVersionId
    verdict: VerdictValue
    recommended: RecommendedVerdict
    test_stations: frozenset[StationId]


class ReviewProgress(FrozenModel):
    """Holds the review progress that get_review_progress returns."""

    assignment: AssignmentId
    answered: int
    escalated: int


class ReviewQueue(FrozenModel):
    """Holds the review queue that get_review_queue returns."""

    lines: tuple[DoubtfulFieldLine, ...]
    nothing_matches: NothingMatches | None


class ReviewReminder(FrozenModel):
    """Holds the review reminder that get_review_reminder returns."""

    fields_waiting: int
    longest_wait: dt.timedelta


class RInputs(FrozenModel):
    """Holds the rinputs that get_r_inputs returns."""

    files: tuple[ExportFile, ...]
    r_script: str


class RInputsRequest(FrozenModel):
    """Holds the rinputs request that get_r_inputs receives."""

    kind: RInputsKind
    occasion_length_days: int
    covariates: frozenset[Covariate]


class UseCaseAllowance(FrozenModel):
    """Holds the use case allowance, a part of the role permissions."""

    use_case: str
    part: str | None


class RolePermissions(FrozenModel):
    """Holds one role permissions, an item of what list_role_permissions returns."""

    role: Role
    use_cases: tuple[UseCaseAllowance, ...]
    folders: frozenset[FolderKind]


class RoomCheck(FrozenModel):
    """Holds the room check that get_room_check returns.

    The sizes are in bytes. The last three describe the disk that holds the local store, so that
    the take screen can name it (D-593).
    """

    media_size: int
    free_above_floor: int
    disk_name: str
    disk_size: int
    free_room: int


class RoomForRun(FrozenModel):
    """Holds the room for run that get_room_for_run returns."""

    media_needed: float
    room_free: float
    parts_needed: int


class RoomWarning(FrozenModel):
    """Holds one room warning, an item of what list_room_warnings returns.

    The sizes are in bytes.
    """

    person: PersonId
    batch: BatchId
    media_size: int
    free_room: int
    room_above_floor: int


class RuleChange(FrozenModel):
    """Holds the rule change that get_latest_rule_change returns."""

    rule_version: int
    changed_by: str
    changed_at: dt.datetime


class SequenceDoneChange(FrozenModel):
    """Holds the sequence done change, a part of the rule effect."""

    sequence: SequenceId
    becomes_done: bool
    batch: BatchCode


class StationPositionChange(FrozenModel):
    """Holds the station position change, a part of the rule effect."""

    station: str
    from_km: int
    to_km: int


class RuleEffect(FrozenModel):
    """Holds the rule effect, a part of the rule preview."""

    becoming_final: tuple[FieldEffect, ...]
    leaving_final: tuple[FieldEffect, ...]
    batches_needing_more: tuple[BatchEffect, ...]
    batches_holding_more: tuple[BatchEffect, ...]
    assignments_becoming_complete: tuple[AssignmentEffect, ...]
    sequences_done_changing: tuple[SequenceDoneChange, ...]
    boxes_changing: tuple[BoxChange, ...]
    number_fields_leaving_final: tuple[FieldEffect, ...]
    stations_changing: tuple[StationPositionChange, ...]


class RuleParameterInfo(FrozenModel):
    """Holds one rule parameter info, an item of what list_rule_parameters returns."""

    parameter: str
    value: float
    default: float
    definition: str
    effect: str
    range: str


class RulePreview(FrozenModel):
    """Holds the rule preview that get_rule_preview returns."""

    requirements: tuple[FinalityRequirement, ...]
    effect: RuleEffect


class RuleViolation(FrozenModel):
    """Holds one rule violation, an item of what list_rule_violations returns."""

    rule: str
    track: TrackId | None
    field: ObservationFieldId | None
    severity: ViolationSeverity


class RunComparison(FrozenModel):
    """Holds the run comparison that get_run_comparison returns."""

    runs: tuple[ComparedRun, ...]
    field_blocks: tuple[FieldComparison, ...]


class RunCoverage(FrozenModel):
    """Holds the run coverage that list_inference_runs receives."""

    card: CardId | None
    deployments: frozenset[DeploymentId]
    survey: SurveyId | None
    batches: frozenset[BatchId]


class RunDeletionRefusal(FrozenModel):
    """Holds the run deletion refusal that get_training_run_deletion_refusal returns."""

    deletion_reason: RunDeletionReason
    other_run: TrainingRunId | None


class RunsOfVersion(FrozenModel):
    """Holds one runs of version, an item of what list_runs_by_dataset_version returns."""

    dataset_version: DatasetVersionId
    runs: frozenset[TrainingRunId]


class RunSplit(FrozenModel):
    """Holds the run split, a part of the training run report."""

    training: frozenset[StationId]
    validation: frozenset[StationId]
    held_back: frozenset[StationId]
    not_unseen: frozenset[StationId]


class SameNameFiles(FrozenModel):
    """Holds one same name files, an item of what list_same_name_files returns."""

    file_name: str
    files: tuple[FileView, ...]


class ScopeComparison(FrozenModel):
    """Holds the scope comparison that get_scope_comparison returns."""

    first: AnalysisResults
    second: AnalysisResults


class ScopeSpecies(FrozenModel):
    """Holds one scope species, an item of what list_scope_species returns."""

    scientific_name: str
    sensitive: bool


class SearchMatch(FrozenModel):
    """Holds one search match, an item of what list_matches returns."""

    kind: MatchKind
    name: str
    item: SequenceId | BatchId | CameraId | DeploymentId | SurveyId | PersonId


class SecurityActRecord(FrozenModel):
    """Holds the security act record that get_latest_security_act returns."""

    act: SecurityAct
    made_by: str
    counts_from: dt.datetime


class SeenStation(FrozenModel):
    """Holds one seen station, an item of what list_stations_not_unseen returns."""

    station: StationId
    reason: NotUnseenReason
    model: ModelId | None


class TrackAnswer(FrozenModel):
    """Holds the track answer, a part of the sequence answer."""

    track: TrackId
    field_answers: tuple[FieldAnswer, ...]
    behaviour_spans: tuple[BehaviourSpanView, ...]
    # An earlier version of PACHA kept unsaved answers without this part on her computer, so an
    # answer without it still reads, as one that names no individual (UC-02 E2, D-1093).
    individual: IndividualAnswer | None = None


class SequenceAnswer(FrozenModel):
    """Holds the sequence answer that record_sequence_answers receives."""

    sequence: SequenceId
    track_answers: tuple[TrackAnswer, ...]
    blank: bool
    marked_camera_setup: bool
    raised_counts: tuple[RaisedCount, ...]
    comment: str | None
    time_on_screen: dt.timedelta
    second_look_confirmed: bool


class SequenceFilters(FrozenModel):
    """Holds the sequence filters that get_sequence_listing receives."""

    partition_filters: PartitionFilters
    card: CardId | None
    batch: BatchId | None
    code: str | None
    where: SequenceWhere | None
    answered_by: PersonId | None


class SequenceLine(FrozenModel):
    """Holds the sequence line, a part of the sequence list."""

    sequence: SequenceId
    code: str
    station: StationId
    camera: CameraId
    captured_at: dt.datetime
    media: tuple[MediaId, ...]
    best_proposal: ProposalSummary | None
    field_states: tuple[FieldStateLine, ...]
    open_batch: BatchId | None
    doubtful_fields: frozenset[ObservationFieldId]


class SequenceList(FrozenModel):
    """Holds the sequence list that get_sequence_listing returns."""

    match_count: int
    with_proposals: int
    in_open_batch: int
    with_doubtful_fields: int
    current_model_untested: bool
    lines: tuple[SequenceLine, ...]
    nothing_matches: NothingMatches | None


class SequencePlace(FrozenModel):
    """Holds the sequence place, a part of the sequence to answer."""

    station_code: str
    date: dt.date
    time: dt.time
    height_band: HeightBand | None


class SequenceRanking(FrozenModel):
    """Holds the sequence ranking that get_sequence_ranking returns."""

    model: RankingModelSummary
    comparison_model: RankingModelSummary | None
    detection_threshold: float
    ranked: tuple[RankedSequence, ...]
    proposed_set: tuple[SequenceId, ...]


class SequenceSummary(FrozenModel):
    """Holds one sequence summary, an item of what list_card_sequences returns."""

    sequence: SequenceId
    media_count: int
    start: dt.datetime
    end: dt.datetime


class SequencesWithoutResult(FrozenModel):
    """Holds the sequences without result that get_sequences_without_result returns."""

    count: int
    deployments: frozenset[DeploymentId]
    cards: frozenset[CardId]
    batches: frozenset[BatchId]


class TrackView(FrozenModel):
    """Holds one track view, an item of what list_tracks returns."""

    track: TrackId
    observation_type: TrackKind
    best_view: MediaId
    boxes: tuple[BoxView, ...]
    field_answers: tuple[FieldAnswer, ...]
    behaviour_spans: tuple[BehaviourSpanView, ...]
    individual: str | None
    following_progress: float | None


class KeptMarks(FrozenModel):
    """Holds what her kept work carries besides her answers on the tracks.

    Her tracks show the kept answers, but no track holds these four values. Without them, a
    sequence that comes back would lose her comment and start its screen time again (UC-02 V11
    and E2).
    """

    comment: str | None
    marked_camera_setup: bool
    raised_counts: tuple[RaisedCount, ...]
    time_on_screen: dt.timedelta


class SequenceToAnswer(FrozenModel):
    """Holds the sequence to answer that get_next_sequence returns."""

    sequence: SequenceId
    media: tuple[MediaView, ...]
    tracks: tuple[TrackView, ...]
    deployment: SequencePlace
    proposals: tuple[TrackProposalView, ...]
    fields: tuple[FieldStatus, ...]
    sequences_left: int
    blind: bool
    # None while she has kept no work on the sequence, which is the case of a sequence that she
    # has not opened before.
    kept: KeptMarks | None = None


class UnsavedWork(FrozenModel):
    """Holds the unsaved work that set_aside_field and keep_partial_work receive.

    Its track answers are filled in UC-02 E1.2 and empty in UC-16.
    """

    tracks: tuple[TrackEdit, ...]
    track_answers: tuple[TrackAnswer, ...]
    chosen_value: str | None


class SequenceUnderReview(FrozenModel):
    """Holds the sequence under review that get_next_doubtful_field returns.

    The kept work is what her computer keeps of the first field in fields, and recovered says that
    her last session ended before she saved it or set it aside.
    """

    sequence: SequenceId
    assignment: AssignmentId
    batch: BatchId | None
    media: tuple[MediaSummary, ...]
    place: PlaceSummary
    fields: tuple[DoubtfulField, ...]
    tracks: tuple[TrackSummary, ...]
    position: BatchPosition
    sequences_left: tuple[SequenceId, ...]
    kept_work: UnsavedWork | None
    recovered: bool


class SequenceView(FrozenModel):
    """Holds the sequence view that get_sequence_view returns."""

    sequence: SequenceId
    code: str
    media: tuple[MediumRecord, ...]
    deployment: DeploymentView
    proposals: tuple[ProposalSummary, ...]
    fields: tuple[FieldView, ...]
    batches: tuple[BatchHolding, ...]
    doubtful_fields: tuple[DoubtedField, ...]
    history: tuple[HistoryEntry, ...]
    no_proposals_reason: NoProposalsReason | None
    media_unavailable: bool
    current_model_untested: bool


class SharedDeployment(FrozenModel):
    """Holds the shared deployment, a part of the survey deletion warning."""

    deployment: DeploymentId
    code: str
    other_survey: str
    nights: int


class SharedFolder(FrozenModel):
    """Holds one shared folder, an item of what list_folders_failing_check returns."""

    folder: str
    shared_by: str


class SightingMedia(FrozenModel):
    """Holds one sighting media, an item of what list_individual_sightings returns."""

    medium: MediaId
    seen_at: dt.datetime
    file_state: FileState


class SignUpPrefill(FrozenModel):
    """Holds the sign up prefill that get_sign_up_prefill returns."""

    suggested_full_name: str | None
    recorded_by_coordinator: bool
    commitment_text: str


class SignUpRequest(FrozenModel):
    """Holds the sign up request that sign_up receives."""

    organisation: OrganisationId
    full_name: str
    display_name: str
    language: InterfaceLanguage
    commitment_accepted: bool
    credentials: DriveCredentials | None


class SignUpResult(FrozenModel):
    """Holds the sign up result that get_sign_up_result returns."""

    organisation: str
    roles: frozenset[Role]
    account: StorageAccountId | None
    computer_key: ComputerKeyId


class SignedInPerson(FrozenModel):
    """Holds the person who uses PACHA on this computer, which get_signed_in_person returns."""

    organisation: OrganisationId
    organisation_name: str
    person: PersonId
    display_name: str
    roles: frozenset[Role]
    this_computer: ComputerKeyId


class SpeciesInventory(FrozenModel):
    """Holds the species inventory that get_species_inventory returns."""

    species_list: tuple[SpeciesCount, ...]
    observed_richness: int
    accumulation_curve: tuple[CurvePoint, ...]
    chao2: float
    sample_coverage: float
    hill_numbers: tuple[HillNumber, ...]
    similarities: tuple[BandSimilarity, ...]


class SpeciesMinimum(FrozenModel):
    """Holds the species minimum that set_species_minimums receives."""

    species: SpeciesId
    minimum: int


class SpeciesMinimumInForce(FrozenModel):
    """Holds one species minimum in force, an item of what list_species_minimums returns."""

    species: SpeciesId
    minimum: int
    replaces: int | None
    signed_by: PersonId
    signed_at: dt.datetime
    default: int


class StopMessage(FrozenModel):
    """Holds the stop message, a part of the training run report."""

    stopped_at: int
    best_epoch: int
    count_started_at: int | None
    epochs_without_improvement: int
    trained_all_epochs: bool


class StorageClient(FrozenModel):
    """Holds the storage client that get_client_check receives."""

    client_id: ClientId
    secret: str | None
    secret_expiry: dt.date | None
    audience: ClientAudience | None
    published_confirmed: bool


class StorageAccess(FrozenModel):
    """Holds the storage access that list_storage_places receives."""

    storage: StorageKind
    client: StorageClient | None
    account: StorageAccountId | None
    login: NetworkDriveLogin | None


class StorageFacts(FrozenModel):
    """Holds the storage facts that get_storage_facts returns."""

    storage: StorageKind
    account_kind: AccountKind | None
    needs_client: bool
    needs_join_code: bool
    keeps_own_login: bool
    quota: int | None
    people_limit: int | None
    item_limit: int | None
    files_per_season: int | None
    alert_share: float | None
    required_account: RequiredAccount | None


class StoragePlace(FrozenModel):
    """Holds one storage place, an item of what list_storage_places returns."""

    place: StoragePlaceId
    name: str
    kind: PlaceKind


class StorageSetup(FrozenModel):
    """Holds the storage setup, what the founder gives at step 1 of Found the organisation."""

    account_kind: AccountKind
    access: StorageAccess
    place: StoragePlaceId


class SurveyArea(FrozenModel):
    """Holds the survey area, a part of the survey detail."""

    positions: tuple[Position, ...]
    precision: float


class SurveyChanges(FrozenModel):
    """Holds the survey changes that update_survey receives."""

    name: str | None
    period: Period | None
    design: SamplingDesign | None
    contributors: tuple[ContributorEntry, ...] | None
    deployments_to_add: frozenset[DeploymentId]
    deployments_to_remove: frozenset[DeploymentId]


class SurveyData(FrozenModel):
    """Holds the survey data that create_survey receives."""

    name: str
    period: Period
    design: SamplingDesign
    contributors: tuple[ContributorEntry, ...]


class SurveyDeletionWarning(FrozenModel):
    """Holds the survey deletion warning that get_survey_deletion_warning returns."""

    deployments: int
    counted_elsewhere: tuple[SharedDeployment, ...]


class SurveyDeployment(FrozenModel):
    """Holds the survey deployment, a part of the survey detail."""

    deployment: DeploymentId
    code: str
    state: DeploymentState
    nights_counted: int


class SurveyDetail(FrozenModel):
    """Holds the survey detail that get_survey_by_name returns."""

    survey: SurveyId
    code: str
    name: str
    period: Period
    design: SamplingDesign
    state: SurveyState
    area: SurveyArea | None
    contributors: tuple[ContributorView, ...]
    deployments: tuple[SurveyDeployment, ...] | None
    trap_nights: int
    species: tuple[str, ...]


class SurveyListItem(FrozenModel):
    """Holds one survey list item, an item of what list_surveys returns."""

    survey: SurveyId
    code: str
    name: str
    period: Period
    deployments_count: int


class SurveyPeriod(FrozenModel):
    """Holds the survey period, a part of the survey period check."""

    survey: SurveyId
    survey_name: str
    period: Period


class SurveyPeriodCheck(FrozenModel):
    """Holds the survey period check that get_survey_period_check returns."""

    survey_periods: tuple[SurveyPeriod, ...]
    nights_outside_all_surveys: int


class SurveyRestoreConflict(FrozenModel):
    """Holds one survey restore conflict, an item of what list_survey_restore_conflicts returns."""

    kind: RestoreConflictKind
    proposed_name: str | None
    resolvable: bool


class SurveyRestoreUndoPreview(FrozenModel):
    """Holds the survey restore undo preview that get_survey_restore_undo_preview returns."""

    changes: tuple[str, ...]
    blocked_by: str | None


class SynchronisationState(FrozenModel):
    """Holds the synchronisation state that get_last_synchronisation returns."""

    last_synchronised_at: dt.datetime
    figures_may_be_out_of_date: bool


class TargetFieldOffer(FrozenModel):
    """Holds one target field offer, an item of what list_target_fields returns."""

    field: ObservationFieldId
    name: str


class TargetSetting(FrozenModel):
    """Holds the target setting that set_acceptance_targets receives."""

    target: AcceptanceTargetKind
    value: float


class TaxonomicGroupListItem(FrozenModel):
    """One class, order or family of the species list, which list_taxonomic_groups returns."""

    group: TaxonomicGroupId
    name: str
    rank: TaxonRank


class ThreatCategoryProposalView(FrozenModel):
    """One item of what list_threat_category_proposals returns."""

    proposal: ThreatCategoryProposalId
    species: SpeciesId
    threat_list: ThreatList
    category: ThreatCategory
    proposed_by: str
    proposed_at: dt.datetime


class ThreatProposal(FrozenModel):
    """Holds the threat proposal, a part of the value import result."""

    scientific_name: str
    iucn_category: ThreatCategory | None
    national_category: ThreatCategory | None


class ThresholdPreview(FrozenModel):
    """Holds the threshold preview that get_threshold_preview returns."""

    detector: DetectorId
    detection_threshold: float
    moving_to_detection: int
    moving_to_nothing_found: int
    sequences_with_stored_result: int | None


class TimeCorrectionResult(FrozenModel):
    """Holds the time correction result that get_time_correction_result returns."""

    media_redated: int
    night_share: float
    card_visit: CardVisit
    visit_changed: bool
    files_outside_period: int


class TimestampIssueDeployment(FrozenModel):
    """One item of what list_timestamp_issue_deployments returns."""

    deployment: DeploymentId
    unrecoverable_spans: frozenset[Period]


class TrainingProgress(FrozenModel):
    """Holds the training progress that get_training_progress returns."""

    computer: str
    epoch_reached: int | None
    epochs_planned: int
    validation_macro_f1: float | None
    estimated_end: dt.datetime | None
    record_written_at: dt.datetime | None
    no_news_since: dt.datetime | None


class TrainingRoom(FrozenModel):
    """Holds the training room that get_training_room returns."""

    media_size: float
    checkpoint_size: float
    free_room: float


class TrainingRunReport(FrozenModel):
    """Holds the training run report that get_training_run_report returns."""

    training_run: TrainingRunId
    configuration: TrainingRunConfiguration
    state: TrainingRunState
    duration: dt.timedelta
    split: RunSplit
    epochs: tuple[EpochFigures, ...]
    best_epoch: int | None
    stop_message: StopMessage | None
    model: ModelId | None
    compute_time: dt.timedelta | None
    latest_evaluation: EvaluationFigure | None
    chosen_epochs: ChosenEpochs | None
    computer: str | None
    continues: ContinuedRun | None
    failure: FailedRunView | None


class TrainingSeriesCheck(FrozenModel):
    """Holds the training series check that get_training_series_check returns."""

    checks: tuple[TrainingRunCheck, ...]
    total_duration: dt.timedelta


class TrapNightsChange(FrozenModel):
    """Holds the trap nights change that get_trap_nights_change returns."""

    before: int
    after: int


class UndoPreview(FrozenModel):
    """Holds the undo preview that get_undo_preview returns."""

    event: CameraEventId
    event_kind: CameraEventKind
    returns_to_state: CameraState
    reopens_deployment: bool
    nights_returned_to_effort: int | None
    newer_deployment: DeploymentSummary | None
    offers_result_change: bool


class UndoRefusal(FrozenModel):
    """Holds the undo refusal that get_undo_refusal returns."""

    reason: UndoRefusalReason
    later_deployment: DeploymentSummary
    ended_deployment: DeploymentSummary | None
    offers_result_change: bool


class UnfinishedRun(FrozenModel):
    """Holds one unfinished run, an item of what list_unfinished_runs returns."""

    training_run: TrainingRunId
    state: TrainingRunState


class UnreadableMedium(FrozenModel):
    """Holds one unreadable medium, an item of what list_unreadable_media returns."""

    medium: MediaId
    problem: MediaProblem


class UnsentMedia(FrozenModel):
    """Holds one unsent media, an item of what list_unsent_media returns."""

    card: str
    media_count: int


class UnverifiedSequence(FrozenModel):
    """Holds one unverified sequence, an item of what list_unverified_sequences returns."""

    sequence: SequenceId
    medium: MediaId
    problem: MediaProblem


class UpdateOffer(FrozenModel):
    """Holds the update offer that get_update_offer returns.

    The version needed is filled when the cloud store holds record files of a newer version.
    """

    is_latest: bool
    new_version: str | None
    version_needed: str | None
    release_notes: str | None
    records_not_sent: int
    background_work_running: int


class ValidationFailure(FrozenModel):
    """Holds one validation failure, an item of what list_validation_failures returns."""

    reason: ValidationFailureReason
    model_category: str | None


class ValidationReport(FrozenModel):
    """Holds the validation report that get_validation_report returns."""

    sequences: int
    below_validation_size: bool
    methods: tuple[MethodFigures, ...]
    months: tuple[MonthlyAccuracy, ...]
    expert_agreement: tuple[ExpertAgreement, ...]
    confirmation_by_kind: ConfirmationByKind
    detector_misses: DetectorMisses
    strict_rule_fields: int


class ValueChangeResult(FrozenModel):
    """Holds the value change result that get_value_change_result returns."""

    old_values: tuple[FieldValueView, ...]
    new_values: tuple[FieldValueView, ...]


class ValueImportResult(FrozenModel):
    """Holds the value import result that get_value_import_result returns."""

    added: tuple[str, ...]
    refused: tuple[str, ...]
    threat_proposals: tuple[ThreatProposal, ...]


class ValueRow(FrozenModel):
    """Holds the value row, a part of the value table."""

    cells: tuple[str, ...]


class ValueTable(FrozenModel):
    """Holds the value table that add_field_values receives."""

    column_names: tuple[str, ...]
    rows: tuple[ValueRow, ...]


class VerdictRecord(FrozenModel):
    """Holds the verdict record that get_evaluation_verdict returns."""

    verdict: VerdictValue
    reviewed_by: PersonId
    reviewed_at: dt.datetime


class VerifiedCopyStatus(FrozenModel):
    """Holds the verified copy status that get_verified_copy_status returns."""

    medium: MediaId
    available: bool


class VisitAnswerChange(FrozenModel):
    """Holds one visit answer change, an item of what list_visit_answer_changes returns."""

    visit: VisitId
    question: str
    held_answer: str
    epicollect_answer: str | None
    coordinator_answer: str | None


class VisitCorrection(FrozenModel):
    """Holds the visit correction, a part of the visit changes."""

    visit: VisitId
    moment: dt.datetime | None
    action: VisitAction | None
    camera_on: bool | None
    clock_found_wrong: bool | None
    camera_time_before_correction: dt.datetime | None
    camera: CameraId | None


class VisitDeletion(FrozenModel):
    """Holds the visit deletion, a part of the visit changes."""

    visit: VisitId
    delete: bool
    move_card_to: VisitId | None


class VisitChanges(FrozenModel):
    """Holds the visit changes that list_deployment_rebuilds receives."""

    answer_choices: tuple[AnswerChoice, ...]
    visit_deletions: tuple[VisitDeletion, ...]
    doubt_resolutions: tuple[DoubtResolution, ...]
    visit_corrections: tuple[VisitCorrection, ...] = ()


class WaitingSequence(FrozenModel):
    """Holds one waiting sequence, an item of what list_waiting_sequences returns."""

    sequence: SequenceId
    waiting_fields: frozenset[ObservationFieldId]


class WeightsDeletion(FrozenModel):
    """Holds the weights deletion that get_weights_deletion returns."""

    model: ModelId
    state: DeletionState | None
    asked_by: PersonId | None
    asked_at: dt.datetime | None
    space_freed: int | None
    refusal_reason: str | None
    deleted_at: dt.datetime | None
    deleted_by: PersonId | None


class WeightsDeletionPreview(FrozenModel):
    """Holds the weights deletion preview that get_weights_deletion_preview returns."""

    model: ModelId
    version: str
    weights_size: int
    thresholds: frozenset[CategoryThreshold]
    metrics: frozenset[ThresholdFigures]


class WeightsRoom(FrozenModel):
    """Holds the weights room that get_weights_room returns."""

    weights_size: float
    free_room: float


class WhatToStart(FrozenModel):
    """Holds the what to start that get_what_to_start returns."""

    batches_on_offer: int
    recommended: BatchId | None
