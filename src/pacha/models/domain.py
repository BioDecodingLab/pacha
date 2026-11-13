"""The domain classes of Models and datasets: its entities, values and other classes.

Each class keeps the attributes and the method signatures of the class diagram. A value is a frozen
data class (C8 of D-1066), and a kind of a general class inherits from it, since it can replace the
general class everywhere (C11 of D-1066). A method's body raises NotImplementedError until the task
that needs it fills it (D-1114).
"""

# pylint: disable=duplicate-code  # Every skeleton has the same body until its task fills it.
# pylint: disable=too-many-lines  # The generator writes every item of the design here.

import datetime as dt
from dataclasses import dataclass
from pathlib import Path
from typing import Self

from pacha.shared_kernel.dtos import (
    AcceptanceReview,
    AcceptedModelSummary,
    AnswerView,
    AutomationWithdrawalView,
    Box,
    CardModelResult,
    CategoryMapping,
    CheckpointRefusal,
    ComparisonSetting,
    ContinuationProposal,
    CorrectionSummary,
    CurrentModelSummary,
    DatasetRequest,
    DatasetSplit,
    DatasetVersionReport,
    DatasetVersionSummary,
    DetectionSetting,
    EvaluationDetail,
    EvaluationOfVersion,
    EvaluationOutOfMemory,
    EvaluationOverview,
    EvaluationReview,
    EvaluationRow,
    EvaluationStatus,
    EvaluationSummary,
    ExperimentSeries,
    ExportedFolder,
    InferenceRunRow,
    InferenceRunSummary,
    InterruptedRunView,
    JobKit,
    ModelDecisionView,
    ModelOffer,
    ModelRow,
    ModelStateNotice,
    ModelSummary,
    OutOfMemoryProposal,
    PrecisionAlert,
    RecomputedProposal,
    RepeatedCrash,
    RescoredEvaluation,
    RetrainingRequestSummary,
    RetrainingScopeChoice,
    ReviewedEvaluation,
    ReviewedEvaluationLine,
    RunCategoryFigure,
    RunDeletionRefusal,
    RunFigures,
    RunOfVersion,
    RunSplit,
    ScopeEntry,
    SeenStation,
    SeriesRunPlan,
    TargetInForce,
    ThresholdFigures,
    TrainingProgress,
    TrainingRunCheck,
    TrainingRunConfiguration,
    TrainingRunReport,
    TrainingRunSummary,
    WeightsDeletionPreview,
)
from pacha.shared_kernel.enumerations import (
    AcceptanceTargetKind,
    CategoryAction,
    DeclaredPart,
    EvaluationLevel,
    EvaluationState,
    EvidenceLevel,
    InferenceRunState,
    MediaExclusionReason,
    MissingEvaluationReason,
    ModelState,
    ModelUseRole,
    RecommendedVerdict,
    RetrainingState,
    TargetOutcome,
    TaxonRank,
    TrainingRunState,
    VerdictValue,
)
from pacha.shared_kernel.identifiers import (
    AcceptanceTargetId,
    BatchId,
    BoundingBoxId,
    CardId,
    ComputerKeyId,
    DatasetVersionId,
    DeploymentId,
    DetectorId,
    EvaluationId,
    FieldOfASequenceId,
    FieldValueId,
    MediaId,
    ModelId,
    ObservationFieldId,
    ObservationId,
    OrganisationId,
    PersonId,
    RetrainingRequestId,
    SequenceId,
    SpeciesId,
    StationId,
    SurveyId,
    TrackId,
    TrainingRunId,
)
from pacha.shared_kernel.values import Estimate, Fingerprint, Interval
from pacha.shared_kernel.views import OrganisationSettings, RemovalRecord, StationView


@dataclass(frozen=True, slots=True)
class BoxResult:
    """The class diagrams name this type without its fields.

    Models uses it. The task that first needs its fields gives them.
    """


@dataclass(frozen=True, slots=True)
class JobKind:
    """The class diagrams name this type without its fields.

    JobSheet uses it. The task that first needs its fields gives them.
    """


@dataclass(frozen=True, slots=True)
class Run:
    """The class diagrams name this type without its fields.

    Model uses it. The task that first needs its fields gives them.
    """


@dataclass(frozen=True, slots=True)
class RunSettings:
    """The class diagrams name this type without its fields.

    DatasetVersion, JobSheet and Models use it. The task that first needs its fields gives them.
    """


@dataclass(frozen=True, slots=True)
class VersionSettings:
    """The class diagrams name this type without its fields.

    DatasetVersion and LineOfVersions use it. The task that first needs its fields gives them.
    """


@dataclass(frozen=True, slots=True)
class WeightsDeletionRecord:
    """The class diagrams name this type without its fields.

    Models uses it. The task that first needs its fields gives them.
    """


# pylint: disable-next=too-many-public-methods  # The design gives each method.
class Evaluation:
    """One record of how a model does on the organisation's own cameras.

    The record covers the stations it trained on and stations it never saw.
    """

    state: EvaluationState
    level: EvaluationLevel | None
    detection_threshold: float | None
    ran_at: dt.datetime
    stop_reason: str | None
    f1_minimum_test_tracks: int
    recommended_verdict: RecommendedVerdict | None
    unseen_accuracy: float | None
    seen_accuracy: float | None
    core_score: float | None
    ghost_rate: Estimate | None
    calibration_error: Estimate | None
    largest_f1_drop: Estimate | None
    animal_recall_per_sequence: Estimate | None
    labels_changed_today: int
    ran_by: PersonId

    def get_verdict(self) -> "Verdict | None":
        """Basic query: returns stored data and changes nothing.

        Steps that call it: record_verdict 3, delete_evaluation 3, get_evaluation_verdict 2 and
        get_evaluation 3.2.
        """
        raise NotImplementedError

    def version_has_test_stations(self) -> bool:
        """Delegated query: answers from the data this object holds, changing nothing.

        Steps that call it: accept_model 5.
        """
        raise NotImplementedError

    def figures_at(self, category: FieldValueId, threshold: float | None) -> ThresholdFigures:
        """Delegated query: answers from the data this object holds, changing nothing.

        Steps that call it: accept_model 8 and get_threshold_figures 3.
        """
        raise NotImplementedError

    @classmethod
    def create(  # noqa: PLR0913, PLR0917  # pylint: disable=too-many-arguments,too-many-positional-arguments  # The class diagram fixes this method's parameters.
        cls,
        model: ModelId,
        dataset_version: DatasetVersionId,
        ran_by: PersonId,
        ran_at: dt.datetime,
        level: EvaluationLevel | None,
        detection_threshold: float | None,
        state: EvaluationState,
        model_in_use: ModelId | None,
        detector_in_use: DetectorId | None,
    ) -> Self:
        """Creates an object of this class with its mandatory attributes and links.

        Steps that call it: start_evaluation 10.1 and record_hpc_evaluation 6.1.
        """
        raise NotImplementedError

    def get_state(self) -> EvaluationState:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: cancel_evaluation 3.
        """
        raise NotImplementedError

    def cancel(self) -> "Evaluation":
        """Basic command: changes one attribute or one link of this object.

        Steps that call it: cancel_evaluation 4.
        """
        raise NotImplementedError

    def destroy(self) -> RemovalRecord:
        """Destroys this object.

        Steps that call it: delete_evaluation 4.
        """
        raise NotImplementedError

    def fail(self, reason: str) -> "Evaluation":
        """Basic command: changes one attribute or one link of this object.

        Steps that call it: fail_evaluation 3.
        """
        raise NotImplementedError

    def resume(self) -> "Evaluation":
        """Basic command: changes one attribute or one link of this object.

        Steps that call it: retry_evaluation 3.
        """
        raise NotImplementedError

    def review(self) -> EvaluationReview:
        """Delegated step: carries out part of an operation on the data this object holds.

        Steps that call it: get_evaluation_review 3.
        """
        raise NotImplementedError

    def status(self) -> EvaluationStatus:
        """Delegated step: carries out part of an operation on the data this object holds.

        Steps that call it: get_evaluation_status 3.
        """
        raise NotImplementedError

    def rescore(self) -> RescoredEvaluation:
        """Delegated step: carries out part of an operation on the data this object holds.

        Steps that call it: get_rescored_evaluation 3.
        """
        raise NotImplementedError

    def reviewed(self) -> ReviewedEvaluation:
        """Delegated step: carries out part of an operation on the data this object holds.

        Steps that call it: get_reviewed_evaluation 3.
        """
        raise NotImplementedError

    def acceptance_review(self, model: ModelId) -> AcceptanceReview:
        """Delegated step: carries out part of an operation on the data this object holds.

        Steps that call it: get_acceptance_review 3.
        """
        raise NotImplementedError

    def missing_reason(self) -> MissingEvaluationReason:
        """Delegated step: carries out part of an operation on the data this object holds.

        Steps that call it: get_missing_evaluation_notice 3.
        """
        raise NotImplementedError

    def reviewed_line(self) -> ReviewedEvaluationLine:
        """Delegated step: carries out part of an operation on the data this object holds.

        Steps that call it: list_reviewed_evaluations 3.
        """
        raise NotImplementedError

    def summarise(self) -> EvaluationSummary:
        """Delegated step: carries out part of an operation on the data this object holds.

        Steps that call it: get_latest_evaluation 3 and get_evaluation_summary 2.
        """
        raise NotImplementedError

    def job_kit(self) -> JobKit:
        """Delegated step: carries out part of an operation on the data this object holds.

        Steps that call it: get_evaluation_job_kit_offer 3.
        """
        raise NotImplementedError

    def lost_time(self) -> dt.timedelta | None:
        """Delegated step: carries out part of an operation on the data this object holds.

        Steps that call it: get_cancellation_cost 2.
        """
        raise NotImplementedError

    def out_of_memory(self) -> EvaluationOutOfMemory:
        """Delegated step: carries out part of an operation on the data this object holds.

        Steps that call it: get_evaluation_out_of_memory 2.
        """
        raise NotImplementedError

    def overview(self) -> EvaluationOverview:
        """Delegated step: carries out part of an operation on the data this object holds.

        Steps that call it: list_evaluations_of_model 3.
        """
        raise NotImplementedError

    def describe(self) -> EvaluationOfVersion:
        """Delegated step: carries out part of an operation on the data this object holds.

        Steps that call it: get_dataset_version_listing 3.3 and
        list_dataset_versions_no_longer_in_use 3.3.
        """
        raise NotImplementedError

    def row(self, *, is_practitioner: bool, this_computer: ComputerKeyId) -> EvaluationRow:
        """Delegated step: carries out part of an operation on the data this object holds.

        Steps that call it: list_evaluations 4.
        """
        raise NotImplementedError

    def detail(self) -> EvaluationDetail:
        """Delegated step: carries out part of an operation on the data this object holds.

        Steps that call it: get_evaluation 3.
        """
        raise NotImplementedError

    def record_verdict(
        self, value: VerdictValue, reasons: str, reviewed_by: PersonId, reviewed_at: dt.datetime
    ) -> "Verdict":
        """Delegated step: carries out part of an operation on the data this object holds.

        Steps that call it: record_verdict 6.
        """
        raise NotImplementedError


class Prediction:
    """What a model answered on one test item, as an evaluation keeps it.

    The answer is a box on a photo or a crop's categories.

    The kinds of Prediction are BoxPrediction and CropPrediction. Every prediction is one of these
    kinds.
    """

    label_differs_today: bool

    def field_of_a_sequence(self) -> FieldOfASequenceId:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: doubt_model_label 3.
        """
        raise NotImplementedError


# pylint: disable-next=abstract-method  # Its inherited bodies are skeletons.
class BoxPrediction(Prediction):
    """A detector's box on one test photo, with its score, as an evaluation keeps it.

    A test photo of the version with no box prediction is a photo where the detector found nothing.

    A kind of Prediction, which it can replace everywhere (C11 of D-1066).
    """

    box: Box
    score: float
    medium: MediaId


class ModelDecision:
    """An expert's decision on a registered model: its acceptance or its rejection.

    The kinds of ModelDecision are Acceptance and Rejection. Every model decision is one of these
    kinds.
    """

    decided_at: dt.datetime
    decided_by: PersonId

    def summarise(self) -> ModelDecisionView:
        """Delegated step: carries out part of an operation on the data this object holds.

        Steps that call it: get_model_decision 3.
        """
        raise NotImplementedError


# pylint: disable-next=abstract-method  # Its inherited bodies are skeletons.
class Rejection(ModelDecision):
    """An expert's rejection of a model, with her reasons.

    A kind of ModelDecision, which it can replace everywhere (C11 of D-1066).
    """

    reasons: str

    @classmethod
    def create(
        cls, model: ModelId, decided_by: PersonId, decided_at: dt.datetime, reasons: str
    ) -> Self:
        """Creates an object of this class with its mandatory attributes and links.

        Steps that call it: reject_model 5.1.
        """
        raise NotImplementedError


class AutomationWithdrawal:
    """An expert's withdrawal of one category's automation from an accepted model.

    The withdrawal keeps her reasons. Example: the tapir's automation in PACHA-Andes v4, after one
    test track was corrected.
    """

    withdrawn_at: dt.datetime
    reasons: str
    withdrawn_by: PersonId

    @classmethod
    def create(
        cls,
        accepted_category: FieldValueId,
        withdrawn_at: dt.datetime,
        reasons: str,
        withdrawn_by: PersonId,
    ) -> Self:
        """Creates an object of this class with its mandatory attributes and links.

        Steps that call it: withdraw_category_automation 3.1.
        """
        raise NotImplementedError

    def describe(self) -> AutomationWithdrawalView:
        """Delegated step: carries out part of an operation on the data this object holds.

        Steps that call it: list_automation_withdrawals 3.
        """
        raise NotImplementedError


@dataclass(frozen=True, slots=True)
class JobSheet:
    """The list of everything that one job of the models worker needs.

    The sheet names the job's kind, the run or model that the job serves, the weights, the paths of
    the media and the settings. The worker reads the media files and never opens a database (D-1058,
    S6 of D-1061).
    """

    kind: JobKind
    subject: str
    weights: tuple[Path, ...]
    media_paths: tuple[Path, ...]
    settings: RunSettings

    @classmethod
    def create(
        cls,
        kind: JobKind,
        subject: str,
        weights: list[Path],
        media_paths: list[Path],
        settings: RunSettings,
    ) -> Self:
        """Creates an object of this class with its mandatory attributes and links.

        Steps that call it: set_current_model 11, time_models 2, start_training_run 11,
        retry_training_run 7, start_experiment_series 10, start_evaluation 13,
        restart_evaluation_training 6, retry_evaluation 6 and 3 more.
        """
        raise NotImplementedError


class JobSetting:
    """The current model and the comparison model of one job.

    Models and datasets keeps the setting in its own file, and only the species job has a comparison
    model (D-1057, D-306).
    """

    job: ObservationFieldId
    current_model: ModelId | None
    comparison_model: ModelId | None

    def get_current_model(self) -> ModelId | None:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: set_current_model 5, get_correction_summary 2 and list_values_not_named
        3.
        """
        raise NotImplementedError

    def replace_current_model(self, model: ModelId) -> "JobSetting":
        """Basic command: changes one attribute or one link of this object.

        Steps that call it: set_current_model 8.
        """
        raise NotImplementedError

    def get_comparison_model(self) -> ModelId | None:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: set_comparison_model 4.
        """
        raise NotImplementedError

    def add_comparison_model(self, comparison_model: ModelId | None) -> "JobSetting":
        """Basic command: changes one attribute or one link of this object.

        Steps that call it: set_comparison_model 5.
        """
        raise NotImplementedError

    def replace_comparison_model(self, comparison_model: ModelId | None) -> "JobSetting":
        """Basic command: changes one attribute or one link of this object.

        Steps that call it: set_comparison_model 6.
        """
        raise NotImplementedError

    def remove_comparison_model(self) -> "JobSetting":
        """Basic command: changes one attribute or one link of this object.

        Steps that call it: set_comparison_model 7.
        """
        raise NotImplementedError

    def summarise_current_model(self) -> CurrentModelSummary:
        """Delegated query: answers from the data this object holds, changing nothing.

        Steps that call it: get_current_model 3.
        """
        raise NotImplementedError

    def comparison_setting(self) -> ComparisonSetting:
        """Delegated query: answers from the data this object holds, changing nothing.

        Steps that call it: get_comparison_setting 4.
        """
        raise NotImplementedError


class RequestWithdrawal:
    """A practitioner's withdrawal of a retraining request, with her reason."""

    withdrawn_at: dt.datetime
    reason: str
    withdrawn_by: PersonId

    @classmethod
    def create(
        cls,
        withdrawn_at: dt.datetime,
        reason: str,
        withdrawn_by: PersonId,
        request: RetrainingRequestId,
    ) -> Self:
        """Creates an object of this class with its mandatory attributes and links.

        Steps that call it: withdraw_retraining_request 5.1.
        """
        raise NotImplementedError


class ReviewNotice:
    """The notice that an expert is reviewing an evaluation, with the expert and the time.

    Another expert who opens the evaluation reads who reviews and since when, and the notice blocks
    nothing (strike S13, D-488).
    """

    expert: PersonId
    evaluation: EvaluationId
    since: dt.datetime

    @classmethod
    def create(cls, expert: PersonId, evaluation: EvaluationId, since: dt.datetime) -> Self:
        """Creates an object of this class with its mandatory attributes and links.

        Steps that call it: post_review_notice 3.
        """
        raise NotImplementedError

    def destroy(self) -> RemovalRecord:
        """Destroys this object.

        Steps that call it: end_review_notice 3.
        """
        raise NotImplementedError


# pylint: disable-next=too-many-public-methods  # The design gives each method.
class DatasetVersion:
    """A record of exactly which media and observations went into training.

    A run can therefore be repeated. The record never changes, save for a blanked value.
    """

    number: int
    name: str
    saved_at: dt.datetime
    hash: Fingerprint
    seed: int
    evidence_level: EvidenceLevel
    frames_per_second: float
    crops_per_track: int
    test_share: float
    minimum_held_back_stations: int
    people_media_included: bool
    scope_period: Interval[dt.date] | None
    labels_changed_today: int
    blanked_values: int
    no_longer_in_use: bool
    training_crop_cap: int | None
    agreement_rank: TaxonRank | None
    observations: frozenset[ObservationId]
    held_back: frozenset[DeploymentId]
    generated_by: PersonId
    stations: frozenset[StationId]
    fields: frozenset[ObservationFieldId]
    media: frozenset[MediaId]
    surveys: frozenset[SurveyId]
    scope_deployments: frozenset[DeploymentId]
    excluded_media: frozenset[MediaId]
    decided_categories: frozenset[FieldValueId]

    def get_generated_by(self) -> PersonId:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: delete_dataset_version 3.
        """
        raise NotImplementedError

    def is_in_use(self) -> bool:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: delete_dataset_version 5.
        """
        raise NotImplementedError

    def destroy(self) -> RemovalRecord:
        """Destroys this object.

        Steps that call it: delete_dataset_version 6.
        """
        raise NotImplementedError

    def get_settings(self) -> VersionSettings:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: generate_dataset_version 6.
        """
        raise NotImplementedError

    @classmethod
    def create(  # noqa: PLR0913, PLR0917  # pylint: disable=too-many-arguments,too-many-positional-arguments  # The class diagram fixes this method's parameters.
        cls,
        number: int,
        saved_at: dt.datetime,
        draw: "DatasetDraft",
        evidence_level: EvidenceLevel,
        settings: RunSettings,
        scope_period: Interval[dt.date] | None,
        generated_by: PersonId,
        parent: DatasetVersionId | None,
        retraining_request: RetrainingRequestId | None,
    ) -> Self:
        """Creates an object of this class with its mandatory attributes and links.

        Steps that call it: generate_dataset_version 9.3.
        """
        raise NotImplementedError

    def has_test_stations(self) -> bool:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: accept_model 5.1 and get_evaluation_options 2.
        """
        raise NotImplementedError

    def start_training(
        self,
        configuration: TrainingRunConfiguration,
        started_by: PersonId,
        started_at: dt.datetime,
        *,
        base_model_size: str | None = None,
        state: TrainingRunState | None = None,
    ) -> "TrainingRun":
        """Delegated step: carries out part of an operation on the data this object holds.

        Steps that call it: start_training_run 8, queue_training_run 6, record_hpc_training_run 6
        and start_experiment_series 7.
        """
        raise NotImplementedError

    def training_tracks(self, learned_fields: set[ObservationFieldId]) -> set[TrackId]:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: start_training_run 8.1, queue_training_run 6.1, record_hpc_training_run
        6.1 and start_experiment_series 7.1.
        """
        raise NotImplementedError

    def series_runs(self, series: ExperimentSeries) -> list[SeriesRunPlan]:
        """Delegated query: answers from the data this object holds, changing nothing.

        Steps that call it: start_experiment_series 3 and get_experiment_series_plan 2.
        """
        raise NotImplementedError

    def export(self) -> ExportedFolder:
        """Delegated step: carries out part of an operation on the data this object holds.

        Steps that call it: get_dataset_export 3.
        """
        raise NotImplementedError

    def summarise(self) -> DatasetVersionSummary:
        """Delegated step: carries out part of an operation on the data this object holds.

        Steps that call it: get_last_dataset_version 4.
        """
        raise NotImplementedError

    def station_placements(self) -> "set[StationPlacement]":
        """Basic query: returns stored data and changes nothing.

        Steps that call it: get_evaluation_review 3.1.
        """
        raise NotImplementedError

    def stations_in_group(self, group: int) -> set[StationId]:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: get_acceptance_review 3.1.
        """
        raise NotImplementedError

    def check_for(self, configuration: TrainingRunConfiguration) -> TrainingRunCheck:
        """Delegated step: carries out part of an operation on the data this object holds.

        Steps that call it: get_training_run_check 2.
        """
        raise NotImplementedError

    def station_groups(self) -> DatasetSplit:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: get_training_run_check 2.1.
        """
        raise NotImplementedError

    def run_split(self) -> RunSplit:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: get_training_run_report 2.1.
        """
        raise NotImplementedError

    def categories(self) -> set[FieldValueId]:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: list_dataset_version_categories 2 and list_unnamed_categories 2.
        """
        raise NotImplementedError

    def held_back_stations(self) -> set[StationId]:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: list_stations_not_unseen 2.
        """
        raise NotImplementedError

    def report(self) -> DatasetVersionReport:
        """Delegated step: carries out part of an operation on the data this object holds.

        Steps that call it: get_dataset_version_listing 3 and list_dataset_versions_no_longer_in_use
        3.
        """
        raise NotImplementedError

    def get_name_and_test_stations(self) -> tuple[object, ...]:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: list_evaluations 4.2.
        """
        raise NotImplementedError

    def get_test_stations(self) -> "set[StationPlacement]":
        """Basic query: returns stored data and changes nothing.

        Steps that call it: get_evaluation 3.1.
        """
        raise NotImplementedError


# pylint: disable-next=too-many-public-methods  # The design gives each method.
class Model:
    """A detector or a classifier, imported or trained here, that proposes values for its jobs.

    Example: MegaDetector v6 or PACHA-Andes v3.

    The kinds of Model are Classifier and Detector. Every model is one of these kinds.
    """

    name: str
    version: str
    architecture: str | None
    model_size: str | None
    licence: str | None
    public_source: str | None
    local_use_only: bool
    imported_public: bool
    learned_from_own_photos: bool | None
    declared_part: DeclaredPart | None
    weights_retired: bool
    untested: bool
    state: ModelState
    provenance: str | None
    jobs: frozenset[ObservationFieldId]
    mapped_value: dict[str, FieldValueId]
    stations_may_have_seen: frozenset[StationId]
    organisation: OrganisationId

    def get_decision(self) -> ModelDecision | None:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: accept_model 3, reject_model 3, get_accepted_model 2 and
        get_model_decision 2.
        """
        raise NotImplementedError

    def is_usable(self) -> bool:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: set_current_model 3.
        """
        raise NotImplementedError

    def get_state(self) -> ModelState:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: delete_model_weights 3.
        """
        raise NotImplementedError

    def get_blocking_runs(self) -> set[Run]:
        """Delegated query: answers from the data this object holds, changing nothing.

        Steps that call it: delete_model_weights 4 and list_blocking_runs 2.
        """
        raise NotImplementedError

    def get_weights_retired(self) -> bool:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: delete_model_weights 5, start_inference_run 3 and
        record_hpc_inference_run 3.
        """
        raise NotImplementedError

    def retire_weights(self) -> "Model":
        """Basic command: changes one attribute or one link of this object.

        Steps that call it: delete_model_weights 8.
        """
        raise NotImplementedError

    def get_uses(self) -> "list[ModelUse]":
        """Delegated query: answers from the data this object holds, changing nothing.

        Steps that call it: delete_model 3 and list_model_uses 2.
        """
        raise NotImplementedError

    def destroy(self) -> RemovalRecord:
        """Destroys this object.

        Steps that call it: delete_model 4.
        """
        raise NotImplementedError

    def replace_mapped_values(self, mapping: set[CategoryMapping]) -> "Model":
        """Basic command: changes one attribute or one link of this object.

        Steps that call it: update_category_mappings 3.
        """
        raise NotImplementedError

    def get_model_size(self) -> str:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: start_training_run 6, queue_training_run 4 and record_hpc_training_run
        4.
        """
        raise NotImplementedError

    def evaluate(  # noqa: PLR0913, PLR0917  # pylint: disable=too-many-arguments,too-many-positional-arguments  # The class diagram fixes this method's parameters.
        self,
        dataset_version: DatasetVersionId,
        ran_by: PersonId,
        ran_at: dt.datetime,
        level: EvaluationLevel | None,
        state: EvaluationState,
        model_in_use: ModelId | None,
        detector_in_use: DetectorId | None,
    ) -> Evaluation:
        """Delegated step: carries out part of an operation on the data this object holds.

        Steps that call it: start_evaluation 10 and record_hpc_evaluation 6.
        """
        raise NotImplementedError

    def request_retraining(
        self,
        summary: CorrectionSummary,
        scope: RetrainingScopeChoice,
        reasons: str,
        made_by: PersonId,
        made_at: dt.datetime,
    ) -> "RetrainingRequest":
        """Delegated step: carries out part of an operation on the data this object holds.

        Steps that call it: trigger_retraining 5.
        """
        raise NotImplementedError

    def get_version(self) -> str:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: get_weights_deletion_preview 2 and get_accepted_model 3.1.
        """
        raise NotImplementedError

    def get_latest_evaluation(self) -> Evaluation | None:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: get_missing_evaluation_notice 2.
        """
        raise NotImplementedError

    def get_training_run(self) -> "TrainingRun":
        """Basic query: returns stored data and changes nothing.

        Steps that call it: get_training_dataset_version 2.
        """
        raise NotImplementedError

    def get_evaluations(self, version: DatasetVersionId) -> set[Evaluation]:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: list_reviewed_evaluations 2 and list_evaluations_of_model 2.
        """
        raise NotImplementedError

    def as_row(self) -> ModelRow:
        """Delegated step: carries out part of an operation on the data this object holds.

        Steps that call it: get_model_comparison 3.
        """
        raise NotImplementedError

    def summarise(self) -> ModelSummary:
        """Delegated step: carries out part of an operation on the data this object holds.

        Steps that call it: get_model_summary 3.
        """
        raise NotImplementedError

    def state_notice(self) -> ModelStateNotice:
        """Delegated step: carries out part of an operation on the data this object holds.

        Steps that call it: get_model_state_notice 2.
        """
        raise NotImplementedError

    def as_offer(self) -> ModelOffer:
        """Delegated step: carries out part of an operation on the data this object holds.

        Steps that call it: list_comparison_candidates 3.
        """
        raise NotImplementedError

    def mapped_values(self) -> set[FieldValueId]:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: list_retired_values_proposed 2, list_values_not_named 4,
        list_values_not_named 5 and list_unnamed_categories 3.
        """
        raise NotImplementedError

    def preview_deletion(self) -> WeightsDeletionPreview:
        """Delegated step: carries out part of an operation on the data this object holds.

        Steps that call it: get_weights_deletion_preview 3.
        """
        raise NotImplementedError

    def get_mapping(self) -> list[CategoryMapping]:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: list_category_mappings 2.
        """
        raise NotImplementedError

    def seen_stations(self, stations: set[StationView]) -> list[SeenStation]:
        """Delegated step: carries out part of an operation on the data this object holds.

        Steps that call it: list_stations_not_unseen 3.
        """
        raise NotImplementedError

    def accepted_categories(self) -> set[FieldValueId]:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: get_correction_summary 4.1.
        """
        raise NotImplementedError

    def get_name_and_state(self) -> tuple[object, ...]:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: get_dataset_version_listing 3.2.1 and
        list_dataset_versions_no_longer_in_use 3.2.1.
        """
        raise NotImplementedError

    def get_name(self) -> str:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: get_dataset_version_listing 3.3.1,
        list_dataset_versions_no_longer_in_use 3.3.1 and list_evaluations 4.1.
        """
        raise NotImplementedError

    def get_name_and_version(self) -> tuple[object, ...]:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: list_inference_runs 3.1.
        """
        raise NotImplementedError

    def reject(self, decided_by: PersonId, decided_at: dt.datetime, reasons: str) -> Rejection:
        """Delegated step: carries out part of an operation on the data this object holds.

        Steps that call it: reject_model 5.
        """
        raise NotImplementedError

    def summarise_corrections(self, corrections: set[AnswerView]) -> CorrectionSummary:
        """Delegated step: carries out part of an operation on the data this object holds.

        Steps that call it: get_correction_summary 4.
        """
        raise NotImplementedError


# pylint: disable-next=abstract-method  # Its inherited bodies are skeletons.
class Detector(Model):
    """A model that finds animals, people and vehicles in media and draws their boxes.

    Example: MegaDetector v6. The detector's job is «Tipo de observación».

    A kind of Model, which it can replace everywhere (C11 of D-1066).
    """

    detection_threshold: float | None

    def get_detection_threshold(self) -> float | None:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: set_detection_threshold 3, recompute_proposals 4 and
        get_detection_setting 2.
        """
        raise NotImplementedError

    def change_threshold(self, detection_threshold: float | None) -> "Detector":
        """Basic command: changes one attribute or one link of this object.

        Steps that call it: set_detection_threshold 4.
        """
        raise NotImplementedError

    def get_classifiers(self) -> "set[Classifier]":
        """Basic query: returns stored data and changes nothing.

        Steps that call it: delete_model_weights 7 and list_species_models_reading_boxes 2.
        """
        raise NotImplementedError

    @classmethod
    def create(  # noqa: PLR0913, PLR0917  # pylint: disable=too-many-arguments,too-many-positional-arguments  # The class diagram fixes this method's parameters.
        cls,
        name: str,
        version: str,
        model_size: str | None,
        provenance: str | None,
        public_source: str | None,
        licence: str | None,
        *,
        local_use_only: bool,
        learned_from_own_photos: bool | None,
        declared_part: DeclaredPart | None,
        organisation: OrganisationId,
        declared_version: DatasetVersionId | None,
        mapped_value: dict[str, FieldValueId],
    ) -> Self:
        """Creates an object of this class with its mandatory attributes and links.

        Steps that call it: import_external_model 9.
        """
        raise NotImplementedError

    def get_untested(self) -> bool:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: recompute_proposals 3.
        """
        raise NotImplementedError

    def setting(self) -> DetectionSetting:
        """Delegated step: carries out part of an operation on the data this object holds.

        Steps that call it: get_detection_setting 3.
        """
        raise NotImplementedError


# pylint: disable-next=abstract-method  # Its inherited bodies are skeletons.
class CropPrediction(Prediction):
    """A classifier's answer for one test crop.

    The answer holds the crop's five most probable categories, with the people's answer beside them.

    A kind of Prediction, which it can replace everywhere (C11 of D-1066).
    """

    people_answer: FieldValueId | None
    crop: BoundingBoxId


class RetrainingScope:
    """What a retraining request asks the next dataset version to cover.

    The scope is given at the trigger or added later, and holds surveys, deployments, a period and
    target fields.
    """

    added_at: dt.datetime
    period: Interval[dt.date] | None
    reasons: str
    added_by: PersonId
    surveys: frozenset[SurveyId]
    deployments: frozenset[DeploymentId]
    target_fields: frozenset[ObservationFieldId]

    @classmethod
    def create(  # noqa: PLR0913, PLR0917  # pylint: disable=too-many-arguments,too-many-positional-arguments  # The class diagram fixes this method's parameters.
        cls,
        added_at: dt.datetime,
        reasons: str,
        period: Interval[dt.date] | None,
        added_by: PersonId,
        surveys: frozenset[SurveyId],
        deployments: frozenset[DeploymentId],
        target_fields: frozenset[ObservationFieldId],
    ) -> Self:
        """Creates an object of this class with its mandatory attributes and links.

        Steps that call it: trigger_retraining 5.2.1 and add_scope_to_retraining_request 5.1.
        """
        raise NotImplementedError

    def as_entry(self) -> ScopeEntry:
        """Delegated step: carries out part of an operation on the data this object holds.

        Steps that call it: get_latest_retraining_request 3.1 and get_retraining_request 2.1.
        """
        raise NotImplementedError


@dataclass(frozen=True, slots=True)
class ModelTiming:
    """A measurement event that the Desktop shell keeps (IFR-10; D-1059)."""

    model: ModelId
    minutes_per_1000_media: float

    @classmethod
    def create(cls, model: ModelId, minutes_per_1000_media: float) -> Self:
        """Creates an object of this class with its mandatory attributes and links.

        Steps that call it: time_models 4.
        """
        raise NotImplementedError


class CategoryMetric:
    """One row of precision, recall and F1 for one category at one epoch.

    The row is measured on the stations of group 2.
    """

    precision: float
    recall: float
    f1: float


# pylint: disable-next=abstract-method  # Its inherited bodies are skeletons.
class Classifier(Model):
    """A model that names the values of a field on the boxes a detector draws.

    Example: PACHA-Andes v3 for the species.

    A kind of Model, which it can replace everywhere (C11 of D-1066).
    """

    def evaluated_on(self, detector: DetectorId) -> bool:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: set_current_model 7 and list_species_models_not_evaluated_on 3.
        """
        raise NotImplementedError

    @classmethod
    def create(  # noqa: PLR0913, PLR0917  # pylint: disable=too-many-arguments,too-many-positional-arguments  # The class diagram fixes this method's parameters.
        cls,
        reads_detector: DetectorId,
        name: str,
        version: str,
        model_size: str | None,
        provenance: str | None,
        public_source: str | None,
        licence: str | None,
        *,
        local_use_only: bool,
        learned_from_own_photos: bool | None,
        declared_part: DeclaredPart | None,
        organisation: OrganisationId,
        declared_version: DatasetVersionId | None,
        mapped_value: dict[str, FieldValueId],
    ) -> Self:
        """Creates an object of this class with its mandatory attributes and links.

        Steps that call it: import_external_model 10.
        """
        raise NotImplementedError


@dataclass(frozen=True, slots=True)
class ReviewQueueEntryRecord:
    """The record that sends a field of a sequence to the review queue.

    Models and datasets writes the record when an expert doubts a label that only a model gave, and
    Annotation owns the record's type (D-265, D-580).
    """

    field_of_a_sequence: FieldOfASequenceId
    raised_by: PersonId

    @classmethod
    def create(cls, field_of_a_sequence: FieldOfASequenceId, raised_by: PersonId) -> Self:
        """Creates an object of this class with its mandatory attributes and links.

        Steps that call it: doubt_model_label 4.
        """
        raise NotImplementedError


class ChoiceNotice:
    """The notice that an expert is choosing the model of a job, with the expert and the time.

    Another expert who opens the same job reads who chooses and since when, and the notice blocks
    nothing (strike S13, D-488).
    """

    expert: PersonId
    job: ObservationFieldId
    since: dt.datetime

    @classmethod
    def create(cls, expert: PersonId, job: ObservationFieldId, since: dt.datetime) -> Self:
        """Creates an object of this class with its mandatory attributes and links.

        Steps that call it: post_choice_notice 3.
        """
        raise NotImplementedError


class RetrainingRequest:
    """What the ML practitioner records in Trigger retraining.

    The signed record names who asked, when, the summary it rests on and the scope.
    """

    made_at: dt.datetime
    summary_period: Interval[dt.datetime]
    summary: str
    state: RetrainingState
    made_by: PersonId

    @classmethod
    def create(
        cls,
        made_at: dt.datetime,
        summary_period: Interval[dt.datetime],
        made_by: PersonId,
        concerns: ModelId,
    ) -> Self:
        """Creates an object of this class with its mandatory attributes and links.

        Steps that call it: trigger_retraining 5.1.
        """
        raise NotImplementedError

    def make_scope(
        self, scope: RetrainingScopeChoice, reasons: str, added_by: PersonId, added_at: dt.datetime
    ) -> RetrainingScope:
        """Delegated step: carries out part of an operation on the data this object holds.

        Steps that call it: trigger_retraining 5.2 and add_scope_to_retraining_request 5.
        """
        raise NotImplementedError

    def add_scope(self, new_scope: RetrainingScope) -> None:
        """Basic command: changes one attribute or one link of this object.

        Steps that call it: trigger_retraining 5.2.2 and add_scope_to_retraining_request 5.2.
        """
        raise NotImplementedError

    def get_state(self) -> RetrainingState:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: add_scope_to_retraining_request 3 and withdraw_retraining_request 3.
        """
        raise NotImplementedError

    def summarise(self) -> RetrainingRequestSummary:
        """Delegated step: carries out part of an operation on the data this object holds.

        Steps that call it: get_latest_retraining_request 3, get_retraining_request 2 and
        list_pending_retraining_requests 3.
        """
        raise NotImplementedError

    def withdraw(
        self, reason: str, withdrawn_by: PersonId, withdrawn_at: dt.datetime
    ) -> RequestWithdrawal:
        """Delegated step: carries out part of an operation on the data this object holds.

        Steps that call it: withdraw_retraining_request 5.
        """
        raise NotImplementedError


class CategoryDecision:
    """What the actor decided for one category of a target field in one dataset version.

    The category was merged into its coarser rank, dropped, or kept with the larger categories
    capped.
    """

    action: CategoryAction

    @classmethod
    def create(cls, category: FieldValueId, action: CategoryAction) -> Self:
        """Creates an object of this class with its mandatory attributes and links.

        Steps that call it: generate_dataset_version 9.3.5.
        """
        raise NotImplementedError


class Verdict:
    """The expert's judgement on an evaluation, recorded in Review the evaluation.

    The first to reach the cloud stays.
    """

    value: VerdictValue
    reasons: str
    reviewed_at: dt.datetime
    reviewed_by: PersonId

    @classmethod
    def create(
        cls,
        value: VerdictValue,
        reasons: str,
        reviewed_at: dt.datetime,
        evaluation: EvaluationId,
        reviewed_by: PersonId,
    ) -> Self:
        """Creates an object of this class with its mandatory attributes and links.

        Steps that call it: record_verdict 6.1.
        """
        raise NotImplementedError

    def get_value(self) -> VerdictValue:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: get_reviewed_evaluation 3.1 and list_evaluations 4.3.
        """
        raise NotImplementedError


# pylint: disable-next=too-many-public-methods  # The design gives each method.
class TrainingRun:
    """One attempt to train a model on a dataset version with one configuration.

    The configuration includes the model size and the input size.
    """

    state: TrainingRunState
    stop_reason: str | None
    max_epochs: int
    patience: int
    architecture: str | None
    learning_rate: float
    model_size: str
    input_size: int
    batch_size: int
    seed: int
    track_draw_rule: str
    no_validation: bool
    checkpoint_kept_until: dt.datetime | None
    consecutive_crashes: int
    period: Interval[dt.datetime] | None
    compute_time: dt.timedelta | None
    started_by: PersonId
    learned_fields: frozenset[ObservationFieldId]
    training_tracks: frozenset[TrackId]

    @classmethod
    def create(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # The class diagram fixes this method's parameters.
        cls,
        configuration: TrainingRunConfiguration,
        started_by: PersonId,
        *,
        training_tracks: frozenset[TrackId] = frozenset(),
        state: TrainingRunState,
        period: Interval[dt.datetime] | None = None,
        batch_size: int,
        continued_from: TrainingRunId,
    ) -> Self:
        """Creates an object of this class with its mandatory attributes and links.

        Steps that call it: start_training_run 8.2, queue_training_run 6.2, record_hpc_training_run
        6.2, configure_training_run_from_checkpoint 4.1 and start_experiment_series 7.2.
        """
        raise NotImplementedError

    def checkpoint_readable(self) -> bool:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: configure_training_run_from_checkpoint 3 and retry_training_run 3.
        """
        raise NotImplementedError

    def continue_with(self, started_by: PersonId, batch_size: int | None) -> "TrainingRun":
        """Delegated step: carries out part of an operation on the data this object holds.

        Steps that call it: configure_training_run_from_checkpoint 4.
        """
        raise NotImplementedError

    def resume(self) -> "TrainingRun":
        """Basic command: changes one attribute or one link of this object.

        Steps that call it: retry_training_run 4.
        """
        raise NotImplementedError

    def get_state(self) -> TrainingRunState:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: cancel_training_run 3, withdraw_training_run 3, delete_training_run 3
        and list_unfinished_runs 2.
        """
        raise NotImplementedError

    def has_checkpoint_here(self) -> bool:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: cancel_training_run 5.
        """
        raise NotImplementedError

    def cancel(self, cancelled_at: dt.datetime, *, holds_checkpoint: bool) -> "TrainingRun":
        """Basic command: changes one attribute or one link of this object.

        Steps that call it: cancel_training_run 6.
        """
        raise NotImplementedError

    def destroy(self) -> RemovalRecord:
        """Destroys this object.

        Steps that call it: withdraw_training_run 4 and delete_training_run 5.
        """
        raise NotImplementedError

    def get_continuations(self) -> "set[TrainingRun]":
        """Basic query: returns stored data and changes nothing.

        Steps that call it: delete_training_run 4.
        """
        raise NotImplementedError

    def restart_with(self, batch_size: int | None) -> "TrainingRun":
        """Basic command: changes one attribute or one link of this object.

        Steps that call it: restart_evaluation_training 3.
        """
        raise NotImplementedError

    def get_dataset_version(self) -> DatasetVersionId:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: list_runs_by_dataset_version 2 and get_training_dataset_version 3.
        """
        raise NotImplementedError

    def continuation(self) -> ContinuationProposal:
        """Delegated step: carries out part of an operation on the data this object holds.

        Steps that call it: get_continuation_proposal 2.
        """
        raise NotImplementedError

    def checkpoint_refusal(self) -> CheckpointRefusal:
        """Delegated step: carries out part of an operation on the data this object holds.

        Steps that call it: get_checkpoint_refusal 2.
        """
        raise NotImplementedError

    def job_kit(self) -> JobKit:
        """Delegated step: carries out part of an operation on the data this object holds.

        Steps that call it: get_job_kit_offer 3.
        """
        raise NotImplementedError

    def summarise(self) -> TrainingRunSummary:
        """Delegated step: carries out part of an operation on the data this object holds.

        Steps that call it: get_latest_training_run 3, get_training_run 2 and list_training_runs 3.
        """
        raise NotImplementedError

    def out_of_memory_proposal(self) -> OutOfMemoryProposal:
        """Delegated step: carries out part of an operation on the data this object holds.

        Steps that call it: get_out_of_memory_proposal 2.
        """
        raise NotImplementedError

    def repeated_crash(self) -> RepeatedCrash:
        """Delegated step: carries out part of an operation on the data this object holds.

        Steps that call it: get_repeated_crash 2.
        """
        raise NotImplementedError

    def deletion_refusal(self) -> RunDeletionRefusal:
        """Delegated step: carries out part of an operation on the data this object holds.

        Steps that call it: get_training_run_deletion_refusal 2.
        """
        raise NotImplementedError

    def report(self) -> TrainingRunReport:
        """Delegated step: carries out part of an operation on the data this object holds.

        Steps that call it: get_training_run_report 2.
        """
        raise NotImplementedError

    def progress(self) -> TrainingProgress:
        """Delegated step: carries out part of an operation on the data this object holds.

        Steps that call it: get_training_progress 2.
        """
        raise NotImplementedError

    def interrupted_view(self) -> InterruptedRunView:
        """Delegated step: carries out part of an operation on the data this object holds.

        Steps that call it: get_interrupted_run_view 2.
        """
        raise NotImplementedError

    def comparison_figures(self) -> RunFigures:
        """Delegated step: carries out part of an operation on the data this object holds.

        Steps that call it: get_run_comparison 2.
        """
        raise NotImplementedError

    def category_figures(self, category: FieldValueId) -> RunCategoryFigure:
        """Delegated step: carries out part of an operation on the data this object holds.

        Steps that call it: get_category_comparison 2.
        """
        raise NotImplementedError

    def get_learned_fields(self) -> set[ObservationFieldId]:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: list_learned_fields 2.
        """
        raise NotImplementedError

    def get_no_validation(self) -> bool:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: list_runs_without_validation 2.
        """
        raise NotImplementedError

    def get_compute_time(self) -> dt.timedelta | None:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: get_cancellation_cost 2.1.
        """
        raise NotImplementedError

    def describe(self) -> RunOfVersion:
        """Delegated step: carries out part of an operation on the data this object holds.

        Steps that call it: get_dataset_version_listing 3.2 and
        list_dataset_versions_no_longer_in_use 3.2.
        """
        raise NotImplementedError


class BegunVersion:
    """The record of a dataset version that a person began and has not saved yet.

    The record keeps the author, the start time, the version extended and the retraining request, if
    any. Another computer reads the record and warns before a second version extends the same
    version for the same request (UC-08 E8; strike S13).
    """

    author: PersonId
    began_at: dt.datetime
    parent_version: DatasetVersionId | None
    retraining_request: RetrainingRequestId | None
    version_name: str | None

    @classmethod
    def create(
        cls,
        author: PersonId,
        began_at: dt.datetime,
        parent_version: DatasetVersionId | None,
        retraining_request: RetrainingRequestId | None,
    ) -> Self:
        """Creates an object of this class with its mandatory attributes and links.

        Steps that call it: begin_dataset_version 3.
        """
        raise NotImplementedError

    def destroy(self) -> RemovalRecord:
        """Destroys this object.

        Steps that call it: abandon_dataset_version 3.
        """
        raise NotImplementedError

    def describe(self) -> "BegunVersion":
        """Delegated step: carries out part of an operation on the data this object holds.

        Steps that call it: list_begun_versions 3.
        """
        raise NotImplementedError


class InferenceRun:
    """One run of one model per job over a selection or a card just imported.

    The models are those in use or a model that the actor names in their place; a person selects
    what the run covers unless it covers a card just imported. The run keeps its date and outcome.
    """

    state: InferenceRunState
    period: Interval[dt.datetime] | None
    stop_reason: str | None
    uses_usual_settings: bool
    uses_brighter_copy: bool
    media_not_read: int
    batch: BatchId | None
    deployments: frozenset[DeploymentId]
    survey: SurveyId | None
    cards: frozenset[CardId]
    covered_sequences: frozenset[SequenceId]
    started_by: PersonId | None

    @classmethod
    def create(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # The class diagram fixes this method's parameters.
        cls,
        started_by: PersonId | None,
        *,
        uses_usual_settings: bool,
        uses_brighter_copy: bool,
        batch: BatchId | None = None,
        cards: frozenset[CardId] = frozenset(),
        deployments: frozenset[DeploymentId] = frozenset(),
        survey: SurveyId | None = None,
        state: InferenceRunState,
    ) -> Self:
        """Creates an object of this class with its mandatory attributes and links.

        Steps that call it: recompute_proposals 6, start_inference_run 5 and
        record_hpc_inference_run 4.
        """
        raise NotImplementedError

    def get_state(self) -> InferenceRunState:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: cancel_inference_run 3.
        """
        raise NotImplementedError

    def cancel(self, cancelled_at: dt.datetime) -> "InferenceRun":
        """Basic command: changes one attribute or one link of this object.

        Steps that call it: cancel_inference_run 5.
        """
        raise NotImplementedError

    def resume(self) -> "InferenceRun":
        """Basic command: changes one attribute or one link of this object.

        Steps that call it: retry_inference_run 3.
        """
        raise NotImplementedError

    def describe_proposals(self) -> set[RecomputedProposal]:
        """Delegated step: carries out part of an operation on the data this object holds.

        Steps that call it: list_recomputed_proposals 3.
        """
        raise NotImplementedError

    def get_detection_threshold(self) -> float:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: list_recomputed_proposals 3.1.
        """
        raise NotImplementedError

    def describe_card_result(self) -> CardModelResult:
        """Delegated step: carries out part of an operation on the data this object holds.

        Steps that call it: get_card_model_result 3.
        """
        raise NotImplementedError

    def job_kit(self) -> JobKit:
        """Delegated step: carries out part of an operation on the data this object holds.

        Steps that call it: get_inference_job_kit_offer 3.
        """
        raise NotImplementedError

    def summarise(self) -> InferenceRunSummary | None:
        """Delegated step: carries out part of an operation on the data this object holds.

        Steps that call it: get_inference_run 2 and list_active_inference_runs 3.
        """
        raise NotImplementedError

    def row(self, this_computer: ComputerKeyId) -> InferenceRunRow:
        """Delegated step: carries out part of an operation on the data this object holds.

        Steps that call it: list_inference_runs 3.
        """
        raise NotImplementedError


class ExcludedMedium:
    """One medium a dataset version left out, with the reason."""

    reason: MediaExclusionReason

    @classmethod
    def create(cls, medium: MediaId, reason: MediaExclusionReason) -> Self:
        """Creates an object of this class with its mandatory attributes and links.

        Steps that call it: generate_dataset_version 9.3.4.
        """
        raise NotImplementedError


class LineOfVersions:
    """The dataset versions that extend one another from a first version.

    The versions keep the first version's test stations. Example: andes-2026-v1 and andes-2026-v2.
    """

    name: str
    organisation: OrganisationId

    @classmethod
    def create(cls, name: str, organisation: OrganisationId) -> Self:
        """Creates an object of this class with its mandatory attributes and links.

        Steps that call it: generate_dataset_version 8.
        """
        raise NotImplementedError

    def save_version(
        self,
        request: DatasetRequest,
        draw: "DatasetDraft",
        organisation_settings: OrganisationSettings,
        parent_settings: VersionSettings | None,
        member: PersonId,
    ) -> DatasetVersion:
        """Delegated step: carries out part of an operation on the data this object holds.

        Steps that call it: generate_dataset_version 9.
        """
        raise NotImplementedError

    def next_number(self) -> int:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: generate_dataset_version 9.2.
        """
        raise NotImplementedError

    def add_version(self, new_version: DatasetVersion) -> None:
        """Basic command: changes one attribute or one link of this object.

        Steps that call it: generate_dataset_version 9.4.
        """
        raise NotImplementedError

    def get_last_version(self) -> DatasetVersion:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: get_last_dataset_version 3.
        """
        raise NotImplementedError

    def get_name(self) -> str:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: get_dataset_version_listing 3.1 and
        list_dataset_versions_no_longer_in_use 3.1.
        """
        raise NotImplementedError


@dataclass(frozen=True, slots=True)
class DatasetDraft:
    """The draw that the preview of a new dataset version showed (UC-08 main.4).

    The draft holds the seed and the answers, stations, media and carried fields that the draw
    chose.
    """

    seed: int
    answers: frozenset[ObservationId]
    stations: frozenset[StationId]
    media: frozenset[MediaId]
    carried_fields: frozenset[ObservationFieldId]


class CarriedField:
    """One observation field a dataset version carries, as a target it checks or riding along."""

    is_target: bool
    agreement: float | None

    @classmethod
    def create(cls, field: ObservationFieldId, *, is_target: bool) -> Self:
        """Creates an object of this class with its mandatory attributes and links.

        Steps that call it: generate_dataset_version 9.3.1.
        """
        raise NotImplementedError


class DecisionNotice:
    """The notice that an expert is deciding on a model, with the expert and the time.

    Another expert who opens the model reads who decides and since when, and the notice blocks
    nothing (strike S13, D-488).
    """

    expert: PersonId
    model: ModelId
    since: dt.datetime

    @classmethod
    def create(cls, expert: PersonId, model: ModelId, since: dt.datetime) -> Self:
        """Creates an object of this class with its mandatory attributes and links.

        Steps that call it: post_decision_notice 3.
        """
        raise NotImplementedError

    def destroy(self) -> RemovalRecord:
        """Destroys this object.

        Steps that call it: end_decision_notice 3.
        """
        raise NotImplementedError


class Epoch:
    """One pass of the training loop over the whole training set.

    The pass keeps its losses and validation figures.
    """

    number: int
    training_loss: float
    validation_loss: float | None
    learning_rate: float
    measured_fields: frozenset[ObservationFieldId]
    categories: frozenset[FieldValueId]

    def category_metric(self, category: FieldValueId) -> CategoryMetric:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: get_category_comparison 2.1.
        """
        raise NotImplementedError


class JudgedTarget:
    """One version of an acceptance target as one evaluation was judged on it, with the outcome."""

    outcome: TargetOutcome | None


class AcceptedCategory:
    """What an acceptance records for one category its model can predict.

    The record holds the threshold, the precision at the test stations and whether the category is
    automated.
    """

    threshold: float | None
    recommended_threshold: float | None
    threshold_unchecked: bool
    precision: Estimate | None
    test_tracks: int
    automated: bool
    expected_rate: float | None

    @classmethod
    def create(
        cls, category: FieldValueId, threshold: float | None, figures: ThresholdFigures
    ) -> Self:
        """Creates an object of this class with its mandatory attributes and links.

        Steps that call it: accept_model 9.1.
        """
        raise NotImplementedError


class FileDeletedForGood:
    """The record that a retired weights file is gone (D-895; D-265)."""

    model: ModelId
    deleted_by: PersonId
    deleted_at: dt.datetime

    @classmethod
    def create(cls, model: ModelId, deleted_by: PersonId, deleted_at: dt.datetime) -> Self:
        """Creates an object of this class with its mandatory attributes and links.

        Steps that call it: delete_retired_weight_files 6.
        """
        raise NotImplementedError


class ModelUse:
    """One model as one inference run used it.

    The record says whether the model was current for its job, named in its place or the comparison
    model, whether it was untested, and at what threshold.
    """

    role: ModelUseRole
    untested_when_run: bool
    detection_threshold: float | None

    @classmethod
    def create(
        cls,
        model: ModelId,
        role: ModelUseRole,
        *,
        untested_when_run: bool,
        detection_threshold: float | None,
    ) -> Self:
        """Creates an object of this class with its mandatory attributes and links.

        Steps that call it: recompute_proposals 6.1, start_inference_run 5.1 and
        record_hpc_inference_run 4.1.
        """
        raise NotImplementedError


class HeldMedium:
    """One medium as a dataset version holds it.

    The version keeps the station that the medium stood at when the version was saved.
    """

    station_when_saved: StationId
    survey_when_saved: SurveyId | None

    @classmethod
    def create(cls, medium: MediaId, station_when_saved: StationId) -> Self:
        """Creates an object of this class with its mandatory attributes and links.

        Steps that call it: generate_dataset_version 9.3.3.
        """
        raise NotImplementedError


class AcceptanceTarget:
    """One version of one acceptance target.

    The target is the line that an evaluation is held to at the unseen stations. Example: version 2
    of the calibration error, 0.08, which replaced 0.05.
    """

    kind: AcceptanceTargetKind
    line: float
    signed_at: dt.datetime
    version: int
    signed_by: PersonId
    species: SpeciesId | None
    organisation: OrganisationId

    @classmethod
    def create(  # noqa: PLR0913, PLR0917  # pylint: disable=too-many-arguments,too-many-positional-arguments  # The class diagram fixes this method's parameters.
        cls,
        kind: AcceptanceTargetKind,
        line: float,
        signed_at: dt.datetime,
        organisation: OrganisationId,
        signed_by: PersonId,
        species: SpeciesId | None,
        replaces: AcceptanceTargetId | None,
    ) -> Self:
        """Creates an object of this class with its mandatory attributes and links.

        Steps that call it: set_acceptance_targets 6 and set_species_minimums 6.
        """
        raise NotImplementedError

    def describe(self) -> TargetInForce:
        """Delegated step: carries out part of an operation on the data this object holds.

        Steps that call it: get_acceptance_targets 3 and list_species_minimums 3.
        """
        raise NotImplementedError


class FieldMetric:
    """The validation figures of one learned field at one epoch.

    The figures are measured on the stations of group 2.
    """

    validation_accuracy: float
    macro_f1: float | None


# pylint: disable-next=abstract-method  # Its inherited bodies are skeletons.
class Acceptance(ModelDecision):
    """An expert's acceptance of a model on one evaluation.

    The acceptance keeps each category's threshold and the targets in force.

    A kind of ModelDecision whose method summarise takes another signature; point O9 of
    docs/code-layout.md gives the decision (C11 of D-1066).
    """

    accepted_categories: frozenset[FieldValueId]

    @classmethod
    def create(
        cls,
        model: ModelId,
        decided_by: PersonId,
        rests_on: EvaluationId,
        targets_in_force: set[AcceptanceTarget],
        decided_at: dt.datetime,
    ) -> Self:
        """Creates an object of this class with its mandatory attributes and links.

        Steps that call it: accept_model 9.
        """
        raise NotImplementedError

    def withdraw_automation(
        self,
        category: FieldValueId,
        reasons: str,
        withdrawn_by: PersonId,
        withdrawn_at: dt.datetime,
    ) -> AutomationWithdrawal:
        """Delegated step: carries out part of an operation on the data this object holds.

        Steps that call it: withdraw_category_automation 3.
        """
        raise NotImplementedError

    def summarise(  # type: ignore[override]  # The class diagram gives this kind its own signature.
        self,
    ) -> AcceptedModelSummary:
        """Delegated step: carries out part of an operation on the data this object holds.

        Steps that call it: get_accepted_model 3.
        """
        raise NotImplementedError

    def precision_alerts(self) -> set[PrecisionAlert]:
        """Delegated step: carries out part of an operation on the data this object holds.

        Steps that call it: list_precision_alerts 3.
        """
        raise NotImplementedError


class StationPlacement:
    """Where one dataset version puts one station.

    The placement gives the station's group and its place in the version's random order.
    """

    group: int
    draw_order: int
    draw: float | None

    @classmethod
    def create(cls, station: StationId, group: int, draw_order: int) -> Self:
        """Creates an object of this class with its mandatory attributes and links.

        Steps that call it: generate_dataset_version 9.3.2.
        """
        raise NotImplementedError


class DetectorUse:
    """One detector at one detection threshold as it drew boxes of one dataset version.

    Example: MegaDetector v6 at 0.2 over 4,120 sequences.
    """

    detection_threshold: float
    sequences_drawn: int

    @classmethod
    def create(cls, detector: DetectorId, detection_threshold: float, sequences_drawn: int) -> Self:
        """Creates an object of this class with its mandatory attributes and links.

        Steps that call it: generate_dataset_version 9.3.6.
        """
        raise NotImplementedError


class PredictedCategory:
    """One of the five most probable categories of a crop prediction.

    The entry holds the model's own category, the value it mapped to and its probability.
    """

    model_category: str
    probability: float
    mapped_value: FieldValueId
