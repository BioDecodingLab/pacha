"""The operations of Models and datasets, one method of Models each.

Each operation keeps the catalog's name and signature, and its docstring states its design contract:
the preconditions, the postconditions and the exceptions, each with the use-case steps and decisions
behind it. A body raises NotImplementedError until the task that builds the operation fills it
(D-1114).
"""

# pylint: disable=duplicate-code  # Every skeleton has the same body until its task fills it.
# pylint: disable=too-many-lines  # The generator writes every item of the design here.

import dataclasses
import datetime as dt
import uuid
from collections.abc import Callable, Iterable
from typing import Final

from pydantic import JsonValue

from pacha.models.comparison import (
    count_moves,
    may_be_compared,
    may_do_the_job,
    model_row,
    suggested_trade_off,
    threshold_in_force,
)
from pacha.models.comparison_reads import ComparisonReads
from pacha.models.datasets import (
    BegunVersionId,
    DatasetDraft,
    LineId,
    draft_of,
    draw_split,
    extend_split,
    next_number,
    scope_key,
    seed_of,
)
from pacha.models.domain import (
    Acceptance,
    AcceptanceTarget,
    AutomationWithdrawal,
    BoxResult,
    DatasetVersion,
    DecisionNotice,
    Detector,
    Evaluation,
    FileDeletedForGood,
    InferenceRun,
    JobSetting,
    JobSheet,
    LineOfVersions,
    Model,
    Prediction,
    RetrainingRequest,
    ReviewNotice,
    TrainingRun,
    WeightsDeletionRecord,
)
from pacha.models.errors import (
    CategoryUnmapped,
    ComparisonSettingChanged,
    CurrentModelChanged,
    DatasetVersionInUse,
    DatasetVersionNotYours,
    DetectionThresholdChanged,
    DetectorBoxesInUse,
    DetectorBoxesNeverEvaluated,
    EvidenceLevelModelsOnly,
    InferenceRunNotCancellable,
    LineNameTaken,
    ModelAlreadyRegistered,
    ModelInUse,
    ModelNotRunnable,
    ModelNotUsable,
    ModelStateKeepsWeights,
    ModelWeightsDeleted,
    ModelWeightsInUse,
    NoRoomForModelWeights,
    ThresholdOutOfRange,
    WeightsAlreadyDeleted,
)
from pacha.models.job_settings import (
    ChoiceNoticeBody,
    ComparisonModelBody,
    CurrentModelBody,
    ThresholdBody,
)
from pacha.models.ports import ModelsPorts
from pacha.models.previews import category_figures, preview_of, propose_fixes
from pacha.models.records import (
    RECORD_VERSION,
    FileGoneBody,
    ModelNamed,
    RecordType,
    new_model_body,
)
from pacha.models.result_reads import ResultReads
from pacha.models.results import card_result, lacking_usual_result
from pacha.models.rules import (
    declared_training,
    default_detection_threshold,
    distinct_categories,
    licence_restrictions,
    listing_order,
    mapping_lines,
    megabytes,
    public_order,
    unmapped_categories,
    validation_failures,
)
from pacha.models.run_models import planned_models
from pacha.models.run_options import RunOptions
from pacha.models.run_plans import RunPlans
from pacha.models.run_ports import ScopedSequences
from pacha.models.run_reads import RunReads
from pacha.models.run_reports import RunReports
from pacha.models.runs import (
    ENDED_RUN_STATES,
    JobChoice,
    OrderedModel,
    RunOrder,
    run_detector,
    sequences_to_classify,
)
from pacha.models.setting_rows import SettingReads
from pacha.models.setting_rules import slot_change
from pacha.models.store import ModelFacts, ModelStore
from pacha.models.version_reads import VersionReads
from pacha.models.version_records import (
    BegunBody,
    BegunNamed,
    LineBody,
    VersionNamed,
    VersionPlan,
    new_version_body,
)
from pacha.models.version_reports import VersionReports
from pacha.models.version_store import StoredVersion, VersionStore
from pacha.models.worker_messages import LOWEST_KEPT_SCORE
from pacha.shared_kernel import dtos
from pacha.shared_kernel.dtos import (
    AcceptanceReview,
    AcceptanceTargets,
    AcceptedModelSummary,
    AutomationWithdrawalView,
    BlockingRun,
    CardModelResult,
    CategoryComparison,
    CategoryMapping,
    CategoryThreshold,
    CheckpointRefusal,
    ComparisonSetting,
    ConfigurationProblem,
    ContinuationProposal,
    CorrectionGroup,
    CorrectionSummary,
    CurrentModelSummary,
    DatasetCategoryProposal,
    DatasetPreview,
    DatasetRequest,
    DatasetVersionListing,
    DatasetVersionReport,
    DatasetVersionSummary,
    DeletionNotice,
    DetectionSetting,
    Doubt,
    DownloadOutcome,
    EvaluationDeletion,
    EvaluationDetail,
    EvaluationFilter,
    EvaluationJobKitOffer,
    EvaluationOptions,
    EvaluationOutOfMemory,
    EvaluationOverview,
    EvaluationReview,
    EvaluationRow,
    EvaluationStatus,
    EvaluationSummary,
    ExistingResult,
    ExperimentSeries,
    ExperimentSeriesPlan,
    ExportedFolder,
    FreedWeights,
    HardwareHolder,
    HardwareNeed,
    InferenceJobKitOffer,
    InferenceOptions,
    InferencePlan,
    InferenceRequest,
    InferenceRunRow,
    InferenceRunSummary,
    InterruptedRunView,
    JobKitOffer,
    KitRefusal,
    LearnedFields,
    MissingEvaluationNotice,
    ModelComparison,
    ModelDecisionView,
    ModelImportDeclaration,
    ModelOffer,
    ModelRemoval,
    ModelStateNotice,
    ModelSummary,
    ModelTiming,
    ModelToImport,
    ModelUseView,
    OutOfMemoryProposal,
    Period,
    PlannedRun,
    PrecisionAlert,
    PrioritisationScope,
    QueuePosition,
    RecomputedProposal,
    RecomputeSettings,
    RegisteredModelRow,
    RepeatedCrash,
    RescoredEvaluation,
    RetrainingRequestSummary,
    RetrainingScopeChoice,
    ReviewedEvaluation,
    ReviewedEvaluationLine,
    RoomForRun,
    RunComparison,
    RunCoverage,
    RunDeletionRefusal,
    RunsOfVersion,
    SeenStation,
    SequencesWithoutResult,
    SpeciesMinimum,
    SpeciesMinimumInForce,
    TargetSetting,
    ThresholdFigures,
    ThresholdPreview,
    TrainingProgress,
    TrainingRoom,
    TrainingRunCheck,
    TrainingRunConfiguration,
    TrainingRunReport,
    TrainingRunSummary,
    TrainingSeriesCheck,
    UnfinishedRun,
    ValidationFailure,
    VerdictRecord,
    WeightsDeletion,
    WeightsDeletionPreview,
    WeightsRoom,
)
from pacha.shared_kernel.enumerations import (
    CorrectionGrouping,
    EvaluationLevel,
    EvaluationWarning,
    EvidenceLevel,
    ExportPart,
    InferenceRunState,
    LicenceRestriction,
    ModelKind,
    ModelState,
    ModelUseRole,
    Role,
    TrainingRunState,
    VerdictValue,
)
from pacha.shared_kernel.errors import InvalidInputError, UnknownIdentifierError
from pacha.shared_kernel.files import OwnFile
from pacha.shared_kernel.identifiers import (
    CardId,
    ComputerKeyId,
    DatasetVersionId,
    DetectorId,
    EvaluationId,
    FieldValueId,
    InferenceRunId,
    ModelId,
    ObservationFieldId,
    PersonId,
    PredictionId,
    RecordId,
    RetrainingRequestId,
    SequenceId,
    SurveyId,
    TrainingRunId,
)
from pacha.shared_kernel.records import Record, make_record
from pacha.shared_kernel.setting_chains import SettingKind
from pacha.shared_kernel.values import CorrectionRow, Interval, QueuedTask
from pacha.shared_kernel.views import RemovalRecord

# The input of generate_dataset_version that a version drawn afresh must give (P4, UC-08 main.5).
_LINE_NAME_INPUT: Final = "line_name"

# The folder of the computer's exports where each version's files go, named by the version's hash so
# that a renumbering on arrival never moves them (UC-08 V5.1, D-629).
EXPORT_FOLDER: Final = "dataset-versions"

# The end of the name of the folder that holds a version's copy meant for publication. The copy
# lacks files that the version's own export keeps, so the two never share a folder (UC-08 V5.2).
PUBLICATION_SUFFIX: Final = "-publication"

# Only a Rejected or Superseded model gives up its weights; one in use keeps its file, an untested
# public model in use included (UC-27 E1, D-851, I-78).
_STATES_KEEPING_WEIGHTS: Final = frozenset(
    {ModelState.REGISTERED, ModelState.ACCEPTED, ModelState.CURRENT}
)


def _is_kept_score(threshold: float) -> bool:
    """Tell whether a stored result holds boxes down to a threshold; false for a NaN."""
    return LOWEST_KEPT_SCORE <= threshold <= 1


def _require_kept_score(threshold: float) -> None:
    """Refuse a threshold below the lowest score that a stored result keeps, or above 1 (P3).

    No stored result holds a box below that score, so such a threshold would show nothing more
    (UC-26 E7).
    """
    if not _is_kept_score(threshold):
        argument, problem = "detection_threshold", f"a threshold lies in {LOWEST_KEPT_SCORE} to 1"
        raise InvalidInputError(argument, problem)


def _usable(facts: ModelFacts) -> bool:
    """Tell whether a model's state lets an expert put it in use (UC-26 E1, D-851).

    A current model is one that another job uses, so it passed this check before.
    """
    if facts.weights_retired:
        return False
    if facts.state in (ModelState.ACCEPTED, ModelState.SUPERSEDED, ModelState.CURRENT):
        return True
    return facts.state is ModelState.REGISTERED and facts.imported_public and facts.untested


def _out_of_range(threshold: float) -> str:
    """Say why the preview refuses a threshold that no stored result can show (UC-26 E7)."""
    if threshold < LOWEST_KEPT_SCORE:
        return (
            f"the stored results keep boxes only down to {LOWEST_KEPT_SCORE}, so a lower "
            "threshold could be neither previewed nor shown"
        )
    return f"a threshold lies from {LOWEST_KEPT_SCORE} to 1"


def _every_sequence(sequences: list[SequenceId]) -> list[SequenceId]:
    """Keep every sequence, since a plan also counts media that may still arrive (UC-33 E5)."""
    return sequences


# pylint: disable-next=too-many-public-methods,too-many-instance-attributes  # The design gives each method, and each group of reads is one attribute.
class Models:
    """Runs the 158 operations of the catalog that Models and datasets owns.

    Each public method is one operation of the operations catalog, with the catalog's signature and
    the design contract in its docstring; the local API gives each operation an address of its own
    (S1 of D-1061). The private methods are the internal steps that the class diagram gives this
    class, and only this class calls them.
    """

    def __init__(self, own: OwnFile, ports: ModelsPorts) -> None:
        """Wire the service to the module's own file and to what it needs outside the file.

        Args:
            own: The module's own file. The service only reads it; the subscriber writes each
                row from its record (D-1050, D-1056).
            ports: The outbox, the clock, this computer's key, the model source, the cloud store
                and the other modules' reads.
        """
        self._store = ModelStore(own)
        self._versions = VersionStore(own)
        self._reads = VersionReads(own)
        self._results = ResultReads(own)
        self._reports = VersionReports(self._reads, self._versions, ports.versions)
        runs = RunReads(own)
        self._run_reports = RunReports(runs, ports.run_views, ports.scopes, ports.job_kits)
        self._run_plans = RunPlans(runs, ports.plan_views, ports.scopes, ports.room)
        self._run_options = RunOptions(ports.option_views)
        self._settings = SettingReads(own)
        self._comparisons = ComparisonReads(own)
        self._shown = ports.shown
        self._ports = ports

    def _record(
        self,
        author: PersonId,
        record_type: RecordType,
        body: dict[str, JsonValue],
        superseded: RecordId | None = None,
    ) -> Record:
        """Make one record of an act, dated by the trusted clock and signed by this computer."""
        return make_record(
            self._ports.clock,
            record_type=record_type,
            version=RECORD_VERSION,
            author=author,
            key=self._ports.key,
            body=body,
            superseded_record=superseded,
        )

    def _remove_file_if_retired(self, member: PersonId, model: ModelId) -> None:
        """Delete a retired weights file for good, when this account may, and record it.

        The weights count as retired only once the act's record arrives and passes the check,
        so a command whose record still waits removes nothing here. The first PACHA whose
        account may delete the file removes it later, through delete_retired_weight_files (D-853,
        D-895, D-1023). The record keeps the file's size in its space_freed, read before the file
        goes, because the listing reads 0 once a record says the file left and the removal's
        screen still shows the size (UC-28 V1.2).
        """
        files = self._ports.cloud_files
        if not self._store.weights_retired(model) or not files.may_delete(member):
            return
        if not files.file_exists(model):
            return
        size = files.file_size(model)
        self._ports.cloud.remove_file(model)
        body = FileGoneBody(id=uuid.uuid4(), model=model, space_freed=size).model_dump(mode="json")
        self._ports.outbox.append(self._record(member, RecordType.FILE_DELETED_FOR_GOOD, body))

    def _listed_models(self) -> list[RegisteredModelRow]:
        """List every model in the one order that all its readers share (D-818).

        ``list_registered_models`` stays closed to a coordinator, who still picks a model for a
        run (UC-33 pre), so ``get_inference_options`` reads the same rows here.
        """
        return sorted(self._store.listing(), key=listing_order)

    def _require_job(self, job: ObservationFieldId) -> None:
        """Refuse a field that the organisation does not hold (P2 of the queries on a job).

        Raises:
            UnknownIdentifierError: When no field has this identifier, so the local API answers 404.
        """
        if not self._ports.values.has_job(job):
            message = f"no field {job}"
            raise UnknownIdentifierError(message)

    def _choice_in_use(self, job: ObservationFieldId) -> JobChoice:
        """Give what the experts chose for a job, in which a removed model counts as no choice.

        A choice and the removal of its model can come from two computers, in either order (D-228).
        """
        choices = self._store.job_choices()
        return next((each for each in choices if each.job == job), JobChoice(job, None, None))

    def _show_settings(self, expert: PersonId, job: ObservationFieldId) -> None:
        """Keep what the expert sees on opening the choice of a job (UC-26 main.1)."""
        choice = self._settings.choice_of(job)
        self._shown.note_read(expert, (SettingKind.CURRENT_MODEL, job), choice.current)
        self._shown.note_read(expert, (SettingKind.COMPARISON_MODEL, job), choice.comparison)
        for detector, threshold in self._settings.detector_thresholds().items():
            self._shown.note_read(expert, (SettingKind.DETECTION_THRESHOLD, detector), threshold)

    def _require_evaluated_boxes(self, job: ObservationFieldId, detector: ModelId) -> None:
        """Refuse a new detector whose boxes the current species model was never evaluated on.

        With no detector in use, no boxes have fed the species model yet, so the first detector
        is never refused. Without that case, a public species model could not stay current while
        the organisation chooses its first detector (UC-26 E5, D-920).
        """
        species = self._ports.values.species_field()
        current = self._settings.choice_of(species).current
        if job == species or current is None or self._store.current_detector() is None:
            return
        if not self._store.facts(current).detector and not self._settings.evaluated_on(
            current, detector
        ):
            message = f"the species model {current} has no evaluation on the boxes of {detector}"
            raise DetectorBoxesNeverEvaluated(message)

    def _require_job_of(self, facts: ModelFacts, job: ObservationFieldId) -> None:
        """Refuse a model that does not do the job, which the screen never lists (P4, UC-26)."""
        if job not in facts.jobs:
            argument, problem = "model", "this model does not do the job"
            raise InvalidInputError(argument, problem)

    def _require_comparable(
        self, facts: ModelFacts, species: ObservationFieldId, current: ModelId | None
    ) -> None:
        """Refuse a model that the screen does not offer to compare (P2, UC-26 V2.3).

        The screen lists the accepted models of the species job beside the current one. A model
        that is current for another job is refused too, since an imported public model becomes
        current without an acceptance (D-851).
        """
        if not may_be_compared(facts, species, current):
            problem = "only an accepted species model that is not current can be compared"
            argument = "comparison_model"
            raise InvalidInputError(argument, problem)

    def _require_threshold(self, detector: ModelFacts) -> None:
        """Refuse a detector that has neither a typed threshold nor a default (UC-26, D-965).

        The window asks the expert to type one before it calls, so the refusal answers only a
        call that broke that precondition.
        """
        default = default_detection_threshold(detector.name, detector.version, detector.model_size)
        if detector.detection_threshold is None and default is None:
            argument, problem = "model", "type this detector's threshold before it becomes current"
            raise InvalidInputError(argument, problem)

    def _require_detector(self, detector: DetectorId) -> None:
        """Refuse a model that is no registered detector (P2 of UC-28 E1.1 and of UC-26 V3.3).

        Raises:
            UnknownIdentifierError: When no registered model with this identifier is a detector.
        """
        if self._store.model(ModelId(detector)).kind is not ModelKind.DETECTOR:
            message = f"model {detector} is no detector"
            raise UnknownIdentifierError(message)

    def _closest_values(
        self, model_to_import: ModelToImport, job: ObservationFieldId
    ) -> list[tuple[str, FieldValueId | None]]:
        """Pair each category of a model to import with the value of the job that its name matches.

        Each category appears once, in the order that the source names them, so the proposal and
        the list of unmatched categories read the same source once and agree (UC-28 main.1, E5.1).
        """
        self._require_job(job)
        values = self._ports.values
        categories = distinct_categories(self._ports.source.categories_of(model_to_import))
        return [(category, values.closest_to(category, job)) for category in categories]

    def _planned_runs(
        self,
        request: InferenceRequest,
        models: tuple[OrderedModel, ...],
        readable: Callable[[list[SequenceId]], Iterable[SequenceId]],
    ) -> list[tuple[ScopedSequences, tuple[OrderedModel, ...]]]:
        """Plan one run for each part of the scope that holds a sequence to classify.

        Each model of the run gets the sequences of the part that lack its own usual result and
        that ``readable`` keeps, so a detector that already covered a sequence never runs on it
        again (D-835, UC-33 E4.1, E7, E9). A part where no model has such a sequence gets no run.

        Args:
            request: What the person chose.
            models: The models of the run.
            readable: Gives the sequences a run may take. A start keeps those whose media this
                computer holds, and the plan keeps all of them, since missing media may still
                arrive (UC-33 E5).

        Returns:
            Each part with the models of its run, each holding its own sequences.
        """
        detector = run_detector((use.model, use.role) for use in models if use.detector)
        parts = self._ports.scopes.sequences_in(request.scope)
        # Only the results of the scope's own sequences are read, because the window waits and a
        # project may hold millions of others (QA-6).
        scoped = {sequence for part in parts for sequence in part.sequences}
        usual = {
            use.model: self._store.usual_results_among(use.model, detector, scoped)
            for use in models
        }
        planned: list[tuple[ScopedSequences, tuple[OrderedModel, ...]]] = []
        for part in parts:
            lacking = {
                use.model: sequences_to_classify(part.sequences, usual[use.model]) for use in models
            }
            # One look at the media of every sequence that some model lacks, since a part may
            # hold a survey of 100,000 sequences.
            wanted = list(dict.fromkeys(sequence for each in lacking.values() for sequence in each))
            kept = set(readable(wanted))
            given = tuple(
                dataclasses.replace(
                    use,
                    sequences=tuple(
                        sequence for sequence in lacking[use.model] if sequence in kept
                    ),
                )
                for use in models
            )
            if any(use.sequences for use in given):
                planned.append((part, given))
        return planned

    def abandon_dataset_version(
        self,
        member: PersonId,
        parent: DatasetVersionId | None,
        retraining_request: RetrainingRequestId | None,
    ) -> None:
        """Abandons the dataset version that was begun and not yet saved.

        Use-case steps: UC-08 V3.1.

        Postconditions:
            Q1: If a begun version of this person, parent and request exists: the record of the
                begun version is removed.

        Arrival:
            The removal is a record that supersedes the record of the begun version (D-228).

        Records:
            BegunVersion removal (D-265, D-580, D-228).

        Args:
            member: A person with this identifier exists (UC-08 pre).
            parent: A dataset version with this identifier exists, when one is given (UC-08 V3.1,
                UC-08 V4.1).
            retraining_request: A retraining request with this identifier exists, when one is given
                (UC-08 V3.1, UC-08 V4.1).
        """
        begun = self._versions.latest_begun(member, parent, retraining_request)
        if begun is None:
            return
        body = BegunNamed(begun=begun.id).model_dump(mode="json")
        removal = self._record(member, RecordType.BEGUN_VERSION_REMOVAL, body, begun.record)
        self._ports.outbox.append(removal)

    def accept_model(
        self,
        expert: PersonId,
        model: ModelId,
        evaluation: EvaluationId,
        thresholds: set[CategoryThreshold],
    ) -> None:
        """Creates the acceptance of the model on the evaluation.

        The acceptance holds the threshold that the expert kept or moved for each category.

        Use-case steps: UC-25 main.3, UC-25 V2.1, UC-25 V8.1.

        Preconditions:
            P5: The model is Registered, or an imported public model in use and marked untested
                (UC-25 pre, UC-25 V8, D-851).
            P6: No threshold is given for a detector, which keeps one detection threshold set at
                UC-26 (UC-25 main.3, D-965).

        Postconditions:
            Q1: A new acceptance exists.
            Q2: The acceptance records when it was made.
            Q3: The acceptance names its model.
            Q4: The acceptance names the expert who made it.
            Q5: The acceptance rests on the evaluation.
            Q6: The acceptance records the acceptance targets in force.
            Q7: The acceptance keeps, for each category, its threshold, the recommended one, whether
                it was checked, its precision and its test tracks.

        Arrival:
            The first decision on the model to reach the cloud store stays; hers stays only in the
            history, marked not counted (UC-25 E3.1; D-370).

        Records:
            Acceptance (D-265, D-580).

        Args:
            expert: A person with this identifier exists and holds the expert role (UC-25 pre).
            model: A model with this identifier exists (UC-25 main.3, UC-25 V2.1, UC-25 V8.1).
            evaluation: An evaluation of this model with this identifier exists, and an expert
                reviewed it as worth accepting (UC-25 main.1, I-76).
            thresholds: Each category named is a category the model can predict (UC-25 main.3).

        Raises:
            ModelAlreadyDecided: Another expert's decision on the model reached the cloud store
                first (UC-25 E3, D-841, D-370).
            VersionHasNoTestStations: The dataset version of the evaluation holds back no station
                (UC-25 E4, D-659, I-45).
        """
        raise NotImplementedError

    def add_scope_to_retraining_request(
        self,
        ml_practitioner: PersonId,
        retraining_request: RetrainingRequestId,
        scope: RetrainingScopeChoice,
        reasons: str,
    ) -> None:
        """Adds a retraining scope to a pending request, with its reasons.

        Use-case steps: UC-34 E2.2.

        Postconditions:
            Q1: A new scope exists.
            Q2: The scope records when it was added.
            Q3: The scope keeps her reasons.
            Q4: If the scope names a period: the scope keeps the period she gave.
            Q5: The request holds the scope.
            Q6: The scope names the person who added it.
            Q7: If the scope names surveys: the scope names its surveys.
            Q8: If the scope names deployments: the scope names its deployments.
            Q9: The scope names the target fields the new dataset should cover.

        Arrival:
            The pending request carries the wider scope, each addition with its date, author and
            reasons (UC-34 E2.3, E2.4; D-845).

        Records:
            RetrainingScope (D-265, D-580, D-845).

        Args:
            ml_practitioner: A person with this identifier exists and holds the ML practitioner role
                (UC-34 pre).
            retraining_request: A retraining request with this identifier exists (UC-34 E2.2).
            scope: Every survey, deployment and target field of the scope exists (UC-34 E2.2).
            reasons: The contract states no precondition on this argument.

        Raises:
            RetrainingRequestNotPending: The request is no longer pending (UC-34 E2, the catalog's
                add_scope_to_retraining_request).
        """
        raise NotImplementedError

    def begin_dataset_version(
        self,
        member: PersonId,
        parent: DatasetVersionId,
        retraining_request: RetrainingRequestId | None,
    ) -> None:
        """Begins an extension of a dataset version, for a retraining request when one is given.

        PACHA records the begun version, so that another computer can warn its user. Use-case steps:
        UC-08 V4.1, UC-08 E8.1a.

        Postconditions:
            Q1: A record of the begun version exists, with its author, time, parent and request.

        Arrival:
            The record shows on other computers only after the shared folder carries it; a second
            begun version for the same parent and request is allowed, and the later arrival is
            renumbered (UC-08 E8.2).

        Records:
            BegunVersion (D-265, D-580, D-906).

        Args:
            member: A person with this identifier exists (UC-08 pre).
            parent: A dataset version with this identifier exists (UC-08 V4.1).
            retraining_request: A retraining request with this identifier exists, when one is given
                (UC-08 V4.1).
        """
        self._versions.version(parent)
        body = BegunBody(
            id=BegunVersionId(uuid.uuid4()),
            author=member,
            began_at=self._ports.clock.now(),
            parent_version=parent,
            retraining_request=retraining_request,
        ).model_dump(mode="json")
        self._ports.outbox.append(self._record(member, RecordType.BEGUN_VERSION, body))

    def cancel_evaluation(self, ml_practitioner: PersonId, evaluation: EvaluationId) -> None:
        """Cancels an evaluation that is queued, running, interrupted or out on an HPC.

        The cancellation follows the warning of the hours lost.

        Use-case steps: UC-32 V2.2.

        Postconditions:
            Q1: The evaluation is Failed.
            Q2: The reason is cancelada.

        Effects outside PACHA's files:
            The core stops the models worker when this evaluation holds the hardware, and the queue
            starts the next queued task (UC-32 V2.2, D-1058, D-1059).

        Arrival:
            Cancelling throws away the hours of finished runs; she confirms the warning of
            get_cancellation_cost first (UC-32 V2.2).

        Records:
            Evaluation state change (D-265, D-580, D-573).

        Args:
            ml_practitioner: A person with this identifier exists and holds the ML practitioner role
                (UC-32 pre).
            evaluation: An evaluation with this identifier exists (UC-32 V2.2).

        Raises:
            EvaluationNotCancellable: The evaluation is Finished or Failed (UC-32 V2, the catalog's
                cancel_evaluation).
        """
        raise NotImplementedError

    def cancel_inference_run(self, member: PersonId, inference_run: InferenceRunId) -> None:
        """Cancels an inference run that is queued, running, interrupted or out on an HPC.

        The run is Failed with the reason cancelada and writes no proposals.

        Use-case steps: UC-33 V3.1, UC-33 V7.1.

        Postconditions:
            Q1: The run is Failed.
            Q2: The reason is cancelada.
            Q3: If the run had started: the run's period ends now.

        Effects outside PACHA's files:
            The core stops the models worker when this run holds the hardware, and the queue starts
            the next queued task (UC-33 V3.1, D-1058, D-1059).

        Arrival:
            A cancelled run writes nothing, and PACHA refuses the results that arrive later for a
            run sent to an HPC (UC-33 V7.2).

        Records:
            InferenceRun state change (D-265, D-580).

        Args:
            member: A person with this identifier exists and holds the ML practitioner or the
                coordinator role (UC-33 pre).
            inference_run: An inference run with this identifier exists (UC-33 V3.1, UC-33 V7.1).

        Raises:
            InferenceRunNotCancellable: The run is Finished or Failed (UC-33 V3, the catalog's
                cancel_inference_run).
        """
        # A run that finishes or fails while she decides has nothing left to cancel (UC-33 V3).
        if self._store.run_state(inference_run) in ENDED_RUN_STATES:
            raise InferenceRunNotCancellable
        self._ports.runs.cancel(inference_run, member)

    def cancel_training_run(self, ml_practitioner: PersonId, training_run: TrainingRunId) -> None:
        """Cancels a training run that is queued, running, interrupted or out on an HPC.

        Use-case steps: UC-29 V3.1, UC-29 V8.1, UC-29 E19.2, UC-29 E20.2, UC-29 E22.2.

        Postconditions:
            Q1: The run is Failed.
            Q2: The reason is cancelada, marked cancelled.
            Q3: If this computer holds a checkpoint of the run: the checkpoint stays seven days.
            Q4: If the run had started: the run's period ends now.

        Effects outside PACHA's files:
            The core stops the models worker when this run holds the hardware, and the queue starts
            the next queued task (UC-29 V3.1, D-1058, D-1059).

        Arrival:
            A run out on an HPC that is cancelled keeps no checkpoint on this computer, and PACHA
            refuses a model that arrives for it later (UC-29 E22.3; D-573).

        Records:
            TrainingRun state change (D-265, D-580, D-573).

        Args:
            ml_practitioner: A person with this identifier exists and holds the ML practitioner role
                (UC-29 pre).
            training_run: A training run with this identifier exists (UC-29 V3.1, UC-29 V8.1, UC-29
                E19.2, UC-29 E20.2, UC-29 E22.2).

        Raises:
            TrainingRunNotCancellable: The run is Configured, Finished or Failed (UC-29 V3.1, the
                catalog's cancel_training_run).
        """
        raise NotImplementedError

    def configure_training_run_from_checkpoint(
        self, ml_practitioner: PersonId, continued_from: TrainingRunId, batch_size: int | None
    ) -> None:
        """Configures a new run that continues from the checkpoint of an earlier run.

        The earlier run is Interrupted, or was cancelled within the last seven days.

        Use-case steps: UC-29 V4.1, UC-29 E19.2, UC-29 E20.2.

        Preconditions:
            P3: The run is Interrupted, or was cancelled within the last seven days (UC-29 V4.1,
                UC-29 V8.2).

        Postconditions:
            Q1: A new training run exists, configured from the checkpoint.
            Q2: The run keeps the settings of the run it continues.
            Q3: The run keeps its learning rate.
            Q4: The run keeps its model size.
            Q5: The run keeps its input size.
            Q6: The run keeps its batch size, or takes the smaller one she accepted.
            Q7: The run keeps the seed of the run it continues.
            Q8: The run keeps the rule that draws its training tracks.
            Q9: If old.patience <> 10: the run keeps its patience.
            Q10: If the run continued has an architecture (I-77): a run from scratch keeps its
                architecture.
            Q11: The run trains on the same dataset version.
            Q12: The run names the person who configured it.
            Q13: The run learns the same fields.
            Q14: The run trains on the same tracks.
            Q15: If the run continued has a base model (I-77): the run keeps the base model of the
                run it continues.
            Q16: The run names the run it continues.

        Arrival:
            A configured run starts only when she starts it at step 3 of the main flow (UC-29 V4.3).

        Records:
            TrainingRun (D-265, D-580).

        Args:
            ml_practitioner: A person with this identifier exists and holds the ML practitioner role
                (UC-29 pre).
            continued_from: A training run with this identifier exists (UC-29 V4.1, UC-29 E19.2,
                UC-29 E20.2).
            batch_size: The contract states no precondition on this argument.

        Raises:
            CheckpointUnreadable: The run left no checkpoint this computer can read (UC-29 E18,
                D-816).
        """
        raise NotImplementedError

    def count_failed_inference_runs(
        self,
        member: PersonId,
        covered: RunCoverage | None,
        model: ModelId | None,
        period: Period | None,
    ) -> int:
        """Counts the Failed inference runs that match the coverage, model and period.

        The list hides these runs by default.

        Use-case steps: UC-40 E2.1.

        Args:
            member: A person with this identifier exists and holds the ML practitioner or the
                coordinator role (UC-40 pre).
            covered: The card, deployments, survey and batches of the coverage, when given, exist
                (UC-40 E2.1).
            model: A model, when given, exists (UC-40 E2.1).
            period: The contract states no precondition on this argument.

        Returns:
            Each field of the result and the data it comes from:
            count: the number of runs with C18.state Failed that match the coverage, model and
                period (UC-40 E2.1).
        """
        del member  # The enforcement point admits only the roles of UC-40 (D-190).
        return self._run_reports.failed_count(covered, model, period)

    def delete_dataset_version(self, member: PersonId, dataset_version: DatasetVersionId) -> None:
        """Deletes a dataset version that no training run, evaluation or package uses.

        The version was generated wrongly, and its author or a coordinator deletes it. Use-case
        steps: UC-08 V1.1.

        Postconditions:
            Q1: The dataset version is removed.

        Arrival:
            The removal is a record of removal that supersedes the version's record; nothing is
            deleted in place (D-228; TC-10).

        Records:
            DatasetVersion removal (D-265, D-580, D-228).

        Args:
            member: A person with this identifier exists (UC-08 V1.1).
            dataset_version: A dataset version with this identifier exists (UC-08 V1.1).

        Raises:
            DatasetVersionNotYours: The person is neither the version's author nor a coordinator
                (UC-08 V1.1).
            DatasetVersionInUse: A training run names the version, an evaluation rests on it, a
                model's declared training names it, or another version extends it (UC-08 V1.1,
                D-216, D-527, D-922).
        """
        stored = self._versions.version(dataset_version)
        if (
            stored.generated_by != member
            and Role.COORDINATOR not in self._ports.people.roles_in_force(member)
        ):
            message = "only the author of a version or a coordinator deletes it"
            raise DatasetVersionNotYours(message)
        uses = self._versions.uses_of(dataset_version)
        if uses:
            message = f"the version is in use: {', '.join(sorted(set(uses)))}"
            raise DatasetVersionInUse(message)
        body = VersionNamed(version=dataset_version).model_dump(mode="json")
        removal = self._record(member, RecordType.DATASET_VERSION_REMOVAL, body, stored.record)
        self._ports.outbox.append(removal)

    def delete_evaluation(self, ml_practitioner: PersonId, evaluation: EvaluationId) -> None:
        """Deletes an evaluation that carries no verdict.

        The evaluation was started by mistake. Use-case steps: UC-32 V1.1.

        Preconditions:
            P3: The evaluation is not queued, running, interrupted or out on an HPC; she cancelled
                it first (UC-32 V1.1, UC-32 V2).

        Postconditions:
            Q1: The evaluation is removed.

        Arrival:
            The removal is a record of removal; nothing is deleted in place (D-228; TC-10). A
            reviewed evaluation is never deleted (UC-32 E11.1; D-216).

        Records:
            Evaluation removal (D-265, D-580, D-228).

        Args:
            ml_practitioner: A person with this identifier exists and holds the ML practitioner role
                (UC-32 pre).
            evaluation: An evaluation with this identifier exists (UC-32 V1.1).

        Raises:
            EvaluationReviewed: An expert reviewed the evaluation meanwhile (UC-32 E11, D-216).
        """
        raise NotImplementedError

    def delete_model(self, ml_practitioner: PersonId, model: ModelId) -> None:
        """Deletes a registered model that no run, evaluation or decision uses.

        The model was imported by mistake.

        Use-case steps: UC-28 V1.1, UC-29 V2.1.

        Postconditions:
            Q1: The model is removed.

        Effects outside PACHA's files:
            Once the cloud store accepts the deletion, the core removes the model's weights file,
            and other computers remove their copies at their next synchronisation (UC-28 V1.2,
            D-853).

        Arrival:
            The cloud store may refuse the deletion on arrival when another computer used the model
            meanwhile; then nothing is removed (UC-28 E10; D-853; D-370).

        Records:
            Model removal (D-265, D-580, D-228).

        Args:
            ml_practitioner: A person with this identifier exists and holds the ML practitioner role
                (UC-28 pre).
            model: A model with this identifier exists (UC-28 V1.1, UC-29 V2.1).

        Raises:
            ModelInUse: An evaluation, a run, an acceptance, the model's place as the current model
                of a job, a registered classifier that reads its boxes or a configured training run
                uses the model (UC-28 E9, UC-28 E10, UC-29 V2.1).
        """
        uses = self._store.uses_of(model)
        if uses:
            message = f"the model is in use: {', '.join(sorted(set(uses)))}"
            raise ModelInUse(message)
        latest, _ = self._store.latest_record(model)
        body = ModelNamed(model=model).model_dump(mode="json")
        record = self._record(ml_practitioner, RecordType.MODEL_REMOVAL, body, latest)
        self._ports.outbox.append(record)
        self._remove_file_if_retired(ml_practitioner, model)

    def delete_model_weights(self, member: PersonId, model: ModelId) -> None:
        """Deletes the weights of a model and retires them.

        The weights become retired once the cloud store accepts the deletion, and the model's record
        stays. Use-case steps: UC-27 main.3.

        Postconditions:
            Q1: The model's weights are retired; no run can use them.

        Effects outside PACHA's files:
            After the cloud store accepts, the first PACHA whose account may delete the file removes
            it for good; every other computer removes its copy at its next synchronisation (UC-27
            post, D-853, D-895, D-1023).

        Arrival:
            The weights are retired only once the cloud store accepts the deletion and the
            deletion's own file and every file before it carry stamps or a witness; the cloud store
            may refuse on arrival (UC-27 E4, E5; D-853; D-370).

        Records:
            WeightsDeletion (D-265, D-580, D-853).

        Args:
            member: A person with this identifier exists and holds the expert or the ML practitioner
                role (UC-27 pre).
            model: A model with this identifier exists (UC-27 main.3).

        Raises:
            ModelStateKeepsWeights: The model is Registered, Accepted or Current (UC-27 E1, D-851,
                I-78).
            ModelWeightsInUse: An inference run, an evaluation or a training run of the model is
                running, queued, interrupted or out on an HPC, or a configured training run takes it
                as its base (UC-27 E2).
            WeightsAlreadyDeleted: The model's weights are already retired, or a deletion of them
                waits for stamps or a witness (UC-27 E3, UC-27 E5).
            DetectorBoxesInUse: The model is a detector, and a current or accepted species model
                reads its boxes (UC-27 E6).
        """
        found = self._store.model(model)
        if found.state in _STATES_KEEPING_WEIGHTS:
            message = f"a {found.state} model keeps its weights; only Rejected or Superseded do not"
            raise ModelStateKeepsWeights(message)
        runs = self._store.blocking_runs(model)
        if runs:
            message = f"a run needs the weights: {', '.join(sorted(set(runs)))}"
            raise ModelWeightsInUse(message)
        if found.weights_retired or self._store.deletion_waiting(model):
            message = "the weights are deleted, or a deletion of them waits for its stamps"
            raise WeightsAlreadyDeleted(message)
        readers = self._store.readers_in_use(model) if found.kind is ModelKind.DETECTOR else []
        if readers:
            named = ", ".join(map(str, readers))
            message = f"species models in use read the boxes of this detector: {named}"
            raise DetectorBoxesInUse(message)
        body = ModelNamed(model=model).model_dump(mode="json")
        self._ports.outbox.append(self._record(member, RecordType.WEIGHTS_DELETION, body))
        self._remove_file_if_retired(member, model)

    def delete_retired_weight_files(self, member: PersonId) -> None:
        """Deletes for good the files of retired weights from the cloud store.

        The deletion covers every such file that the person's storage account may delete.

        PACHA shows the space freed. Use-case steps: UC-27 V2.1.

        Preconditions:
            P2: The person's storage account may delete files in the cloud store (UC-27 V2.1).

        Postconditions:
            Q1: A record exists for each retired weights file that the cloud store no longer holds.

        Effects outside PACHA's files:
            The core removes the weights file from the cloud store through rclone and deletes the
            local copy (UC-27 V2.1, D-895, D-1023).

        Arrival:
            A PACHA whose account may not delete the file does nothing (UC-27 V2.2).

        Records:
            FileDeletedForGood (D-265, D-580, D-895).

        Args:
            member: A person with this identifier exists (UC-27 V2).
        """
        for model in self._store.retired_weights():
            self._remove_file_if_retired(member, model)

    def delete_training_run(self, ml_practitioner: PersonId, training_run: TrainingRunId) -> None:
        """Deletes a training run and its checkpoint.

        Only a Failed run that produced no model is deleted. Use-case steps: UC-29 V1.1.

        Postconditions:
            Q1: The training run is removed.

        Arrival:
            The removal is a record of removal; nothing is deleted in place (D-228; TC-10). A
            Finished run is never deleted (UC-29 E15.1).

        Records:
            TrainingRun removal (D-265, D-580, D-228).

        Args:
            ml_practitioner: A person with this identifier exists and holds the ML practitioner role
                (UC-29 pre).
            training_run: A training run with this identifier exists (UC-29 V1.1).

        Raises:
            TrainingRunNotDeletable: The run is not Failed, a later run continued from its
                checkpoint, or a configured or queued run is to continue from it (UC-29 E15).
        """
        raise NotImplementedError

    def doubt_model_label(self, expert: PersonId, label: PredictionId, doubt: Doubt) -> None:
        """Creates a doubt about a label that only a model gave.

        The doubt comes from the models-only evidence level and sends the label to the annotators'
        check; no answer changes. Use-case steps: UC-21 V16.1.

        Postconditions:
            Q1: A queue entry exists for the doubted label.
            Q4: The entry names the field of the sequence the label belongs to.
            Q5: The entry names the expert who doubted.

        Arrival:
            The doubt is an act judged on arrival like every other (D-370).

        Records:
            ReviewQueueEntry (D-265, D-580).

        Args:
            expert: A person with this identifier exists and holds the expert role (UC-21 pre).
            label: A model label with this identifier exists (UC-21 V16.1).
            doubt: The contract states no precondition on this argument.
        """
        raise NotImplementedError

    def end_decision_notice(self, expert: PersonId, model: ModelId) -> None:
        """Ends the decision notice of the model.

        The notice ends when the expert leaves without accepting or rejecting the model. Use-case
        steps: UC-25 V4.1.

        Postconditions:
            Q1: If a notice of this expert on this model exists: the decision notice of the expert
                on the model ends.

        Arrival:
            The end is a record that supersedes the notice (D-228).

        Records:
            DecisionNotice removal (D-265, D-580, D-228).

        Args:
            expert: A person with this identifier exists and holds the expert role (UC-25 pre).
            model: A model with this identifier exists (UC-25 V4.1).
        """
        raise NotImplementedError

    def end_review_notice(self, expert: PersonId, evaluation: EvaluationId) -> None:
        """Ends the review notice of the evaluation.

        The notice ends when the expert leaves without a verdict. Use-case steps: UC-24 V1.1.

        Postconditions:
            Q1: If a notice of this expert on this evaluation exists: the review notice of the
                expert on the evaluation ends.

        Arrival:
            The end is a record that supersedes the notice (D-228).

        Records:
            ReviewNotice removal (D-265, D-580, D-228).

        Args:
            expert: A person with this identifier exists and holds the expert role (UC-24 pre).
            evaluation: An evaluation with this identifier exists (UC-24 V1.1).
        """
        raise NotImplementedError

    def fail_evaluation(self, ml_practitioner: PersonId, evaluation: EvaluationId) -> None:
        """Ends an evaluation as Failed.

        One of its trainings ran out of the graphics card's memory.

        Use-case steps: UC-32 E13.2.

        Preconditions:
            P3: A training of the evaluation stopped for lack of graphics memory (UC-32 E13.1, UC-32
                E13.2).

        Postconditions:
            Q1: The evaluation is Failed.
            Q2: The reason is the graphics card's memory.

        Arrival:
            The failure is an act judged on arrival like every other (D-370).

        Records:
            Evaluation state change (D-265, D-580).

        Args:
            ml_practitioner: A person with this identifier exists and holds the ML practitioner role
                (UC-32 pre).
            evaluation: An evaluation with this identifier exists (UC-32 E13.2).
        """
        raise NotImplementedError

    def generate_dataset_version(
        self, member: PersonId, request: DatasetRequest, line_name: str | None
    ) -> None:
        """Creates a dataset version from the request.

        A version drawn afresh starts a new line with the given name; a version that extends another
        joins its parent's line.

        The person confirms the categories and the split before PACHA records the version. Use-case
        steps: UC-08 main.4.

        Preconditions:
            P3: The request asks for the people's answers at a level that is not models only (UC-08
                E1, I-60).
            P4: A version drawn afresh comes with a line name (UC-08 main.4, D-643).

        Postconditions:
            Q1: If the version is drawn afresh (D-643): a new line exists.
            Q2: If the version is drawn afresh: the line takes the name she gave.
            Q3: If the version is drawn afresh: the line belongs to the organisation.
            Q4: A new dataset version exists.
            Q5: The line holds the version.
            Q6: The version takes the next number of its line, counting from v1.
            Q7: The version records when it was saved.
            Q8: The version takes the hash of its manifest, which identifies it.
            Q9: The version keeps the seed of the random order its test stations were drawn in.
            Q10: The version keeps the evidence level of the request.
            Q11: The version takes the organisation's frames per second, or its parent's.
            Q12: The version takes the organisation's crops per track, or its parent's.
            Q13: The version takes the organisation's test share, or its parent's.
            Q14: The version keeps the fewest stations its split had to hold back.
            Q15: The version records whether it includes the media that show people.
            Q16: If the scope names a period: the version keeps the period she gave as scope.
            Q17: If a decision caps training crops: the version keeps the cap she put on the larger
                categories.
            Q18: The version names its author.
            Q19: If the version extends an older one: the version names the version it extends.
            Q20: If the version follows a retraining request: the version follows the retraining
                request.
            Q21: The version holds the answers of people that its scope and evidence level select.
            Q22: The version carries each target field as a target and each other field as riding
                along.
            Q23: The version places each station of its scope in a group of the split and in the
                random order.
            Q24: The version holds each medium with the station it stood at when saved.
            Q25: If media were left out: the version lists each medium it left out with the reason.
            Q26: If decisions were given: the version records what she decided for each category.
            Q27: One detector use exists for each detector that drew boxes of the version.
            Q28: Each detector use keeps its threshold.
            Q29: Each detector use keeps how many sequences the detector drew.
            Q30: The version holds each detector use.
            Q31: Each detector use names its detector.

        Arrival:
            When two versions of one line reach the cloud store with the same parent, the first to
            arrive keeps its number and the later one is renumbered (UC-08 E8.2; D-370).

        Records:
            LineOfVersions (D-265, D-580, D-643).
            DatasetVersion (D-265, D-580).

        Args:
            member: A person with this identifier exists (UC-08 pre).
            request: Every survey, deployment, target field, parent version, retraining request and
                left-out medium that the request names exists (UC-08 main.1, UC-08 V4.1).
            line_name: The contract states no precondition on this argument.

        Raises:
            LineNameTaken: A version drawn afresh names a line that already exists in the
                organisation (C75, Object-Oriented Analysis and Design for Information Systems,
                §12.7.1).
            EvidenceLevelModelsOnly: The request asks for the evidence level models only (I-60,
                D-115, D-529).
        """
        if request.evidence_level is EvidenceLevel.MODELS_ONLY:
            message = "a dataset trains only on people's answers, so models only is no level"
            raise EvidenceLevelModelsOnly(message)
        line_id, name, new_line, held = self._line_for(request, line_name)
        draft = self._draw_split(request)
        settings = self._ports.datasets.settings()
        if held is not None:
            settings = dataclasses.replace(
                settings,
                frames_per_second=held.frames_per_second,
                crops_per_track=held.crops_per_track,
                test_share=held.test_share,
            )
        plan = VersionPlan(
            id=DatasetVersionId(uuid.uuid4()),
            line=line_id,
            line_name=name,
            number=next_number(self._versions.numbers_of(line_id)),
            saved_at=self._ports.clock.now(),
            settings=settings,
            generated_by=member,
        )
        records = [
            self._record(
                member, RecordType.DATASET_VERSION, new_version_body(request, draft, plan).as_json()
            )
        ]
        if new_line is not None:
            records.insert(
                0,
                self._record(member, RecordType.LINE_OF_VERSIONS, new_line.model_dump(mode="json")),
            )
        self._ports.outbox.append(*records)

    def get_acceptance_review(
        self, expert: PersonId, model: ModelId, evaluation: EvaluationId
    ) -> AcceptanceReview:
        """Returns what the expert needs to accept the model.

        The result gives the categories, targets, stations and the recommended verdict.

        Use-case steps: UC-25 main.1, UC-25 V3.2, UC-25 V8.1.

        Args:
            expert: A person with this identifier exists and holds the expert role (UC-25 pre).
            model: A model with this identifier exists (UC-25 main.1, UC-25 V3.2, UC-25 V8.1).
            evaluation: An evaluation of this model with this identifier exists (UC-25 main.1, UC-25
                V3.2).

        Returns:
            Each field of the result and the data it comes from:
            model: the parameter model.
            evaluation: the parameter evaluation.
            categories: per category: the threshold group 2 gives, and precision, recall and
                coverage at group 1 (D-837; A147, C99).
            detection_threshold: the detector's detectionThreshold (C92), empty for a classifier.
            validation_stations: A170 placements of group 2 (C76.group).
            test_stations: A170 placements of group 1 (C76.group).
            other_decider: the decision notice of another expert (strike S13; D-488).
            targets: the judged targets of the evaluation (A151, C74.outcome).
            recommended: e.recommendedVerdict (C17) with its targets.
            targets_changed_since: targets whose version in force differs from the version judged
                (C70.version, A151).
            minimum_test_tracks: e.f1MinimumTestTracks (C17, derived).
            f1_drop_status: derived from e.largestF1Drop (C17) and the model in use of A142.
            f1_drop_compared_with: e.modelInUse.id (A142).
            model_put_in_use_since: the model in use that the F1 drop was compared with (A142).
            changed_test_tracks: e.labelsChangedToday (C17, derived).
            station_spread: the largest share of test tracks that one station holds, from the
                predictions (A147).
            methods: fixed statements of the methods behind each figure.

        Raises:
            NoEvaluationWorthAccepting: The model has no reviewed evaluation that is worth accepting
                (UC-25 E1).
            VersionHasNoTestStations: The model was trained on a dataset version that holds back no
                station (UC-25 E4, D-659, I-45).
        """
        raise NotImplementedError

    def get_acceptance_targets(self, coordinator: PersonId) -> AcceptanceTargets:
        """Returns the acceptance targets in force.

        The result gives their version, signer and the values they replace.

        Use-case steps: UC-25 V5.2, UC-25 V5.1.

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role (UC-25
                V5.1).

        Returns:
            Each field of the result and the data it comes from:
            version: the highest C70.version of the targets in force (derived).
            targets: each target in force: kind, line (C70.line), the line it replaces (A222) and
                its default.
            signed_by: the signer of the targets in force (A223).
            signed_at: the latest C70.signedAt of the targets in force.
        """
        raise NotImplementedError

    def get_accepted_model(self, expert: PersonId, model: ModelId) -> AcceptedModelSummary:
        """Returns the accepted model with its thresholds and automated categories.

        The result adds the model's version and metrics.

        Use-case steps: UC-25 main.4, UC-25 V8.2.

        Preconditions:
            P3: The model carries an acceptance; E5 starts from the same acceptance when a label at
                the test stations changes (UC-25 main.4, UC-25 E5).

        Args:
            expert: A person with this identifier exists and holds the expert role (UC-25 pre).
            model: A model with this identifier exists (UC-25 main.4, UC-25 V8.2).

        Returns:
            Each field of the result and the data it comes from:
            model: the parameter model.
            version: m.version (C13.version).
            state: m.state (C13.state, derived).
            thresholds: AcceptedCategory.threshold of each A135 category (C65.threshold).
            metrics: precision (C65.precision), recall and coverage of each category.
            automated_categories: the categories whose C65.automated is true.
            suggestion_categories: the categories whose C65.automated is false.
            accepted_by: a.decidedBy.id (A250).
            accepted_at: a.decidedAt (C94.decidedAt).
        """
        raise NotImplementedError

    def get_cancellation_cost(
        self, ml_practitioner: PersonId, evaluation: EvaluationId
    ) -> dt.timedelta | None:
        """Returns the running time that cancelling the evaluation would lose.

        The time counts only when the evaluation has finished any run.

        Use-case steps: UC-32 V2.1.

        Args:
            ml_practitioner: A person with this identifier exists and holds the ML practitioner role
                (UC-32 pre).
            evaluation: An evaluation with this identifier exists (UC-32 V2.1).

        Returns:
            Each field of the result and the data it comes from:
            value: the sum of the compute time of the evaluation's finished own runs (A152,
                C14.computeTime), empty when none finished.
        """
        raise NotImplementedError

    def get_card_model_result(self, member: PersonId, card: CardId) -> CardModelResult:
        """Returns the models' proposals for the sequences of a card that nobody will annotate.

        The proposals exist once an inference run covered the card.

        Use-case steps: UC-14 V13.1.

        Args:
            member: A person with this identifier exists (UC-14 V13.1).
            card: A card with this identifier exists (UC-14 V13.1).

        Returns:
            Each field of the result and the data it comes from:
            labelled_sequences: proposals of the runs over the card that the model automates, with
                scientific name, model and probability (A17, A15, C65.automated).
            listed_apart: proposals of the runs that the model does not automate (C65.automated).
            without_result: sequences of the card that no run covered (A140).
            detector_found_nothing: covered sequences in which the detector drew no box (A17).
        """
        del member  # The local API offers the screen to a coordinator or a practitioner (D-190).
        own = frozenset(self._ports.sequences.of_card(card))
        runs = self._results.runs_over(card)
        # A run covers every card that it was started over (A139), so only the sequences of this
        # card count here, and those of the run's other cards stay in their own result.
        covered = frozenset().union(*(sequences & own for _, sequences in runs))
        return card_result(
            own,
            covered,
            self._ports.sequences.proposals_of([run for run, _ in runs], covered),
        )

    def get_category_comparison(
        self, ml_practitioner: PersonId, training_runs: set[TrainingRunId], category: FieldValueId
    ) -> CategoryComparison:
        """Returns how the selected runs score on one category.

        Use-case steps: UC-31 V1.1.

        Args:
            ml_practitioner: A person with this identifier exists and holds the ML practitioner role
                (UC-31 pre).
            training_runs: Every training run named exists (UC-31 V1.1).
            category: A category value with this identifier exists (UC-31 V1.1).

        Returns:
            Each field of the result and the data it comes from:
            category: the name of the category value (BC1 view).
            run_figures: for each run, precision, recall and F1 of the category at its best epoch
                (A156, C15; A249).

        Raises:
            RunsNotFinished: A selected run is not Finished (UC-31 E1, UC-31 V1.2).
            RunsOnDifferentVersions: The selected runs trained on different dataset versions (UC-31
                E2, UC-31 V1.2).
            RunsShareNoField: A selected run did not learn the field of the category (UC-31 E3,
                UC-31 V1.2).
            RunsWithoutValidation: The runs' dataset version holds back no station (UC-31 E4, UC-31
                V1.2).
        """
        raise NotImplementedError

    def get_checkpoint_refusal(
        self, ml_practitioner: PersonId, training_run: TrainingRunId
    ) -> CheckpointRefusal:
        """Returns why the run cannot continue from its checkpoint.

        The run was cancelled more than seven days ago or trained on another computer or HPC, or the
        checkpoint is damaged.

        Use-case steps: UC-29 E18.1.

        Args:
            ml_practitioner: A person with this identifier exists and holds the ML practitioner role
                (UC-29 pre).
            training_run: A training run with this identifier exists (UC-29 E18.1).

        Returns:
            Each field of the result and the data it comes from:
            checkpoint_refusal_reason: CancelledMoreThanSevenDaysAgo when r.checkpointKeptUntil has
                passed (C14), TrainedOnAnotherComputerOrHpc from the run's computer (BC7 view),
                CheckpointDamaged when the file fails its check (D-816).
        """
        raise NotImplementedError

    def get_comparison_setting(self, expert: PersonId) -> ComparisonSetting:
        """Returns the species model and the comparison model now in use.

        The local API answers 404 while no species model is current, and when no expert ever set or
        removed a comparison model, since the result names who did.

        Use-case steps: UC-26 V2.4, UC-26 E6.1.

        Args:
            expert: A person with this identifier exists and holds the expert role (UC-26 pre).

        Returns:
            Each field of the result and the data it comes from:
            current_species_model: species.currentModel.id (A210).
            comparison_model: species.comparisonModel.id (A211), empty when none is set.
            set_by: the author of the choice that left the slot as it is (envelope, D-580): the
                one that set or removed the comparison model, or the one that emptied the slot by
                making a model current (UC-26 V2.5). After a counted removal of the comparison
                model (D-228), the slot is empty and this stays the expert who filled it.
            set_at: when that choice was made (envelope, D-580).
        """
        del expert  # The local API offers the screen to an expert only (D-190).
        species = self._ports.values.species_field()
        choice = self._choice_in_use(species)
        comparison = self._settings.comparison_changes(species)
        if choice.current is None or not comparison:
            message = "no comparison model was set beside a current species model"
            raise UnknownIdentifierError(message)
        change = slot_change(self._settings.current_changes(species), comparison)
        return ComparisonSetting(
            current_species_model=choice.current,
            comparison_model=choice.comparison,
            set_by=self._settings.author_of(change.record),
            set_at=change.made_at,
        )

    def get_continuation_proposal(
        self, ml_practitioner: PersonId, continued_from: TrainingRunId
    ) -> ContinuationProposal:
        """Returns the configuration that continues an earlier run, with the changes PACHA proposes.

        The earlier run is Interrupted, or was cancelled within the last seven days.

        Use-case steps: UC-29 V4.2.

        Args:
            ml_practitioner: A person with this identifier exists and holds the ML practitioner role
                (UC-29 pre).
            continued_from: A training run with this identifier exists (UC-29 V4.2, UC-29 E1).

        Returns:
            Each field of the result and the data it comes from:
            configuration: the settings of the run it continues (C14) with the changes PACHA
                proposes, such as a smaller batch after an out-of-memory stop (UC-29 E20.1).
            continues: the parameter continued_from (A154).
            check: the check of the proposed configuration, as get_training_run_check builds it.
            training_run: the run that the proposal continues.
        """
        raise NotImplementedError

    def get_correction_summary(
        self, ml_practitioner: PersonId, job: ObservationFieldId, period: Period | None
    ) -> CorrectionSummary:
        """Returns the corrections people made to the current model's proposals.

        The corrections are those since the model was set, or those in the period. The result gives
        counts, the correction rate per category and month, new species, grounds for a retrain and
        drift.

        Use-case steps: UC-34 main.1.

        Preconditions:
            P3: When nobody answered with the model's proposals in the period asked, the summary
                shows no correction rate and still lists each species the model does not know with
                its crops (UC-34 main.1, UC-34 E1, D-844).

        Args:
            ml_practitioner: A person with this identifier exists and holds the ML practitioner role
                (UC-34 pre).
            job: A job, an observation field, with this identifier exists (UC-34 main.1).
            period: The contract states no precondition on this argument.

        Returns:
            Each field of the result and the data it comes from:
            model: the job's current model (A210).
            model_set_at: when the record that made it current was made (envelope, D-580).
            period: the parameter period.
            sequences_answered: sequences answered with the model's proposals since it was set or in
                the period (BC1 views; A17, A15).
            corrections: answers that differ from the proposal (BC1 views).
            categories: per accepted category: expected rate (C65.expectedRate), untested mark
                (C13.untested, C65.thresholdUnchecked), monthly correction rates against the alert
                line, corrected crops and the minimum.
            new_species: species the model does not know (A134) with their crops against the
                organisation's minimum (BC2 view).
            grounds: the categories that reach the alert line and the new species that reach the
                minimum of crops (D-844).
            deployments: corrections per deployment (BC4 view).
            new_stations: stations the model never saw (A212, BC4 view).
            drift: per survey: confidence spread, category shares and blank rate (BC1 views).
        """
        raise NotImplementedError

    def get_current_model(self, member: PersonId, job: ObservationFieldId) -> CurrentModelSummary:
        """Returns the model that is current for the job, who set it and when.

        The result adds the model that the current one superseded.

        Use-case steps: UC-26 main.6, UC-26 E2.1, UC-34 E3.1.

        Args:
            member: A person with this identifier exists (UC-26 pre).
            job: A job, an observation field, with this identifier exists (UC-26 main.6, UC-26 E2.1,
                UC-34 E3.1).

        Returns:
            Each field of the result and the data it comes from:
            job: the parameter job.
            current: f.currentModel.id (A210).
            superseded: the model of the record that A210 replaced.
            set_by: the signer of the record that set A210 (envelope, D-580).
            set_at: when that record was made (envelope, D-580).
        """
        del member  # Any identified member may read the model in use (D-190).
        self._require_job(job)
        changes = self._settings.current_changes(job)
        # The job's row follows from these changes and reads a removed model as none (D-228), so
        # a job with a model in use has a change.
        if self._choice_in_use(job).current is None:
            message = f"no model is current for {job}"
            raise UnknownIdentifierError(message)
        latest = changes[-1]
        return CurrentModelSummary(
            job=job,
            current=latest.value,
            # The change before the latest one names the model that the latest one replaced.
            superseded=changes[-2].value if len(changes) > 1 else None,
            set_by=self._settings.author_of(latest.record),
            set_at=latest.made_at,
        )

    def get_dataset_export(
        self, member: PersonId, dataset_version: DatasetVersionId, *, for_publication: bool
    ) -> ExportedFolder:
        """Returns the folder that holds the exported files of the dataset version.

        The copy meant for publication has a folder of its own, which drops the file of every medium
        that shows people or carries the mark «no público» and keeps its row, marked.

        Use-case steps: UC-08 V5.1, UC-08 V5.2.

        Args:
            member: A person with this identifier exists (UC-08 pre).
            dataset_version: A dataset version with this identifier exists (UC-08 V5.1).
            for_publication: Whether she asks for the copy meant for publication and not for the
                version's own export (UC-08 V5.2).

        Returns:
            Each field of the result and the data it comes from:
            folder: the folder the version's files are written to (C16.hash names the version); a
                copy meant for publication has a second folder beside it (UC-08 V5.2).
            parts: the parts written: annotations, detector view, crops, results, metadata,
                datasheet, statistics, checksums, manifest, split (UC-08 V5.2).
            media_left_out: count of A246 excludedMedia of the version.
            dropped_fields: the fields of A171 left out of the export (D-1007 blanked values).
        """
        del member  # The local API offers the screen to a coordinator or a practitioner (D-190).
        version = self._reads.version(dataset_version)
        held = self._ports.versions.held_media(self._reads.held(version.id))
        erased_or_retained = 0 if held.absent is None else held.absent.erased + held.absent.retained
        suffix = PUBLICATION_SUFFIX if for_publication else ""
        return ExportedFolder(
            folder=f"{EXPORT_FOLDER}/{version.hash}{suffix}",
            parts=frozenset(ExportPart),
            media_left_out=len(version.excluded_media) + erased_or_retained,
            dropped_fields=self._ports.versions.restricted_among(version.fields, version.saved_at),
        )

    def get_dataset_preview(self, member: PersonId, request: DatasetRequest) -> DatasetPreview:
        """Returns what a dataset version would hold for the request.

        The result gives counts, categories and warnings.

        The split and the checks are part of the result too. Use-case steps: UC-08 main.1, UC-08
        V2.2, UC-08 V4.1, UC-08 E2.2, UC-08 E3.2, UC-08 E5.2, UC-08 E7.2.

        Preconditions:
            P3: The request asks for a level that is not models only; the preview answers every
                other case, nothing to train on, a category at no held-back station, too few
                stations, near-identical media and a split that fails, in its result (UC-08 E1,
                UC-08 E2, UC-08 E3, UC-08 E5, UC-08 E7, I-60).

        Args:
            member: A person with this identifier exists (UC-08 pre).
            request: Every survey, deployment, target field, parent version, retraining request and
                left-out medium that the request names exists (UC-08 main.1, UC-08 V4.1).

        Returns:
            Each field of the result and the data it comes from:
            categories: draw.categories: frames, crops, tracks, sequences, deployments, stations and
                test figures per category of each target field (A23, A171, A170).
            split: draw: held-back stations, five groups (C76.group), station places, checks passed,
                draws made, random order (C76.drawOrder).
            carried_fields: draw.carriedFields: each carried field with its values (A171, C77).
            balance: draw: imbalance, empty share and people media of the scope
                (C16.peopleMediaIncluded).
            box_figures: draw: box sizes and crops per track (C16.cropsPerTrack).
            detectors: draw.detectors (C114: detector, detectionThreshold, sequencesDrawn).
            label_quality: draw: shares of Final, expert and other answers, agreement
                (C77.agreement) and accepted proposals.
            unplaced_categories: draw: categories recorded at no held-back station (UC-08 E2, E7).
            failed_checks: draw: split checks that failed (UC-08 E7).
            fair_split_warning: draw: present when the scope has too few stations or one station
                holds every sequence (UC-08 E3; C16.hasTestStations).
            near_identical_groups: draw: groups of near-identical media (UC-08 E5).
            nothing_to_train_on: draw: present when no sequence has a person's answer or none meets
                the evidence level (UC-08 E1).

        Raises:
            EvidenceLevelModelsOnly: The request asks for the evidence level models only (I-60,
                D-115, D-529).
        """
        if request.evidence_level is EvidenceLevel.MODELS_ONLY:
            message = "a dataset trains only on people's answers, so models only is no level"
            raise EvidenceLevelModelsOnly(message)
        draft = self._checked_draw(request)
        return preview_of(
            draft,
            self._ports.datasets.settings(),
            self._ports.versions.places_of(draft.stations, member),
            extends=request.parent_version is not None,
        )

    def get_dataset_version_listing(
        self,
        member: PersonId,
        survey: SurveyId | None,
        period: Period | None,
        target_field: ObservationFieldId | None,
    ) -> DatasetVersionListing:
        """Returns the dataset versions in use that match the survey, period and target field.

        The newest version comes first, and the result counts the matching versions left out because
        they are no longer in use.

        Use-case steps: UC-38 main.1.

        Args:
            member: A person with this identifier exists and holds the ML practitioner or the
                coordinator role (UC-38 pre).
            survey: A survey, when given, exists (UC-38 main.1).
            period: The contract states no precondition on this argument.
            target_field: A target field, an observation field, when given, exists (UC-38 main.1).

        Returns:
            Each field of the result and the data it comes from:
            versions: the report of each matching version that is in use (C16.noLongerInUse is
                false), newest first by v.savedAt (C16.savedAt), built as
                list_dataset_versions_no_longer_in_use builds it.
            versions_left_out: the count of matching versions whose C16.noLongerInUse is true (UC-38
                main.2, V3.1; D-561).
        """
        matching = self._reports.matching(survey, period, target_field)
        in_use = [found for found in matching if not self._reads.no_longer_in_use(found)]
        return DatasetVersionListing(
            versions=tuple(self._reports.report(found, member) for found in in_use),
            versions_left_out=len(matching) - len(in_use),
        )

    def get_deletion_notice(self, expert: PersonId, evaluation: EvaluationId) -> DeletionNotice:
        """Returns who deleted the evaluation and when, read from the record of its removal.

        Use-case steps: UC-24 E4.1.

        Preconditions:
            P3: The evaluation was deleted (UC-24 E4.1, D-228).

        Args:
            expert: A person with this identifier exists and holds the expert role (UC-24 pre).
            evaluation: An evaluation with this identifier exists (UC-24 E4.1).

        Returns:
            Each field of the result and the data it comes from:
            deleted_by: the signer of the record of removal (envelope, D-580).
            deleted_at: when the record of removal was made (envelope, D-580).
        """
        raise NotImplementedError

    def get_detection_setting(self, expert: PersonId, detector: DetectorId) -> DetectionSetting:
        """Returns the detection threshold of a detector, who set it and when.

        Use-case steps: UC-26 E6.1.

        Args:
            expert: A person with this identifier exists and holds the expert role (UC-26 pre).
            detector: A detector with this identifier exists (UC-26 E6.1).

        Returns:
            Each field of the result and the data it comes from:
            detector: the parameter detector.
            detection_threshold: d.detectionThreshold (C92.detectionThreshold).
            set_by: the signer of the record that set the threshold (envelope, D-580).
            set_at: when that record was made (envelope, D-580).
        """
        del expert  # The local API offers the screen to an expert only (D-190).
        self._require_detector(detector)
        changes = self._settings.threshold_changes(detector)
        if not changes:
            # A default threshold was set by nobody, and the result names who set it.
            message = f"no expert set a threshold of {detector}"
            raise UnknownIdentifierError(message)
        latest = changes[-1]
        return DetectionSetting(
            detector=detector,
            detection_threshold=latest.value,
            set_by=self._settings.author_of(latest.record),
            set_at=latest.made_at,
        )

    def get_download_outcome(
        self, ml_practitioner: PersonId, model_to_import: ModelToImport
    ) -> DownloadOutcome:
        """Returns how the weights download ended.

        The result says whether the download failed or arrived damaged, how much arrived and how
        much was expected.

        Use-case steps: UC-28 E7.1.

        Effects outside PACHA's files:
            The query asks the model source how the last download of the model ended; it changes
            nothing (UC-28 E7.1, S12 of D-1061).

        Args:
            ml_practitioner: A person with this identifier exists and holds the ML practitioner role
                (UC-28 pre).
            model_to_import: The contract states no precondition on this argument.

        Returns:
            Each field of the result and the data it comes from:
            download_fault: the fault of the last download of this model: DownloadFailed or
                FileDamaged.
            received: bytes that arrived.
            expected: bytes the source announced.
        """
        del ml_practitioner  # The local API offers the screen to an ML practitioner only (D-190).
        return self._ports.source.last_download(model_to_import)

    def get_evaluation(self, member: PersonId, evaluation: EvaluationId) -> EvaluationDetail:
        """Returns one evaluation with its figures and its verdict.

        The verdicts are the recommended one and the expert's, and a deleted evaluation is refused.
        Use-case steps: UC-39 V1.1.

        Args:
            member: A person with this identifier exists and holds the expert or the ML practitioner
                role (UC-39 pre).
            evaluation: The identifier names an evaluation that exists or was deleted (UC-39 V1.1,
                UC-39 E2).

        Returns:
            Each field of the result and the data it comes from:
            evaluation: e.id.
            measures: every measure at the stations the model trained on, at the validation stations
                of group 2 and at the unseen stations, as Review the evaluation shows them (UC-39
                V1.2, UC-24 main.2; C17.ghostRate, calibrationError, largestF1Drop,
                animalRecallPerSequence, seenAccuracy, unseenAccuracy).
            designs: e.level (C17.level) read as the designs that ran, each with its result.
            tests_not_run: the tests that e.level (C17.level) left out, such as the stress tests,
                listed as not run (UC-39 V1.2).
            minimum_test_tracks: e.f1MinimumTestTracks (C17, derived).
            categories_few_data: the categories whose test tracks (C15.testTracks) fall below
                e.f1MinimumTestTracks, listed apart as «muy pocos datos» (D-962, D-964).
            recommended_verdict: e.recommendedVerdict (C17.recommendedVerdict, derived).
            expert_verdict: the verdict of A145 with its value and reasons (C67.value, C67.reasons),
                the expert who gave it (A146) and when (C67.reviewedAt), empty before review.

        Raises:
            EvaluationDeleted: The practitioner deleted the evaluation after the actor chose it from
                the list (UC-39 E2, UC-32 V1).
        """
        raise NotImplementedError

    def get_evaluation_deletion(
        self, member: PersonId, evaluation: EvaluationId
    ) -> EvaluationDeletion:
        """Returns who deleted the evaluation and when, read from the record of its removal.

        Use-case steps: UC-39 E2.1.

        Args:
            member: A person with this identifier exists and holds the expert or the ML practitioner
                role (UC-39 pre).
            evaluation: The identifier names an evaluation that the practitioner deleted (UC-39
                E2.1, D-228).

        Returns:
            Each field of the result and the data it comes from:
            evaluation: the evaluation argument.
            deleted_by: the display name of the signer of the record of removal (envelope, D-580;
                PeopleView of BC1).
            deleted_at: when the record of removal was made (envelope, D-580).
        """
        raise NotImplementedError

    def get_evaluation_job_kit_offer(
        self,
        ml_practitioner: PersonId,
        model: ModelId,
        dataset_version: DatasetVersionId,
        level: EvaluationLevel | None,
    ) -> EvaluationJobKitOffer:
        """Returns the job kit that carries the evaluation to a high-performance computer (HPC).

        PACHA records the evaluation with the kit.

        Use-case steps: UC-32 V3.2.

        Args:
            ml_practitioner: A person with this identifier exists and holds the ML practitioner role
                (UC-32 pre).
            model: A model with this identifier exists, and its weights remain (UC-32 V3.2).
            dataset_version: A dataset version with this identifier exists (UC-32 V3.2).
            level: The contract states no precondition on this argument.

        Returns:
            Each field of the result and the data it comes from:
            evaluation: the evaluation that record_hpc_evaluation wrote (C17), as a summary.
            job_kit: the script for the HPC's job queue and whether the first sign-in is needed
                (D-477).
        """
        raise NotImplementedError

    def get_evaluation_options(
        self, ml_practitioner: PersonId, model: ModelId, dataset_version: DatasetVersionId
    ) -> EvaluationOptions:
        """Returns the levels and warnings that an evaluation of the model on the version offers.

        Use-case steps: UC-32 main.1, UC-32 E4.1.

        Args:
            ml_practitioner: A person with this identifier exists and holds the ML practitioner role
                (UC-32 pre).
            model: A model with this identifier exists, and its weights remain (UC-32 main.1, UC-32
                E4.1).
            dataset_version: A dataset version with this identifier exists (UC-32 main.1, UC-32
                E4.1).

        Returns:
            Each field of the result and the data it comes from:
            levels: the three levels of C17.level, each with its estimated duration from the
                measured speed of this computer and whether it needs a GPU.
            gpu_available: whether this computer has a GPU (BC7 view).
            has_test_stations: v.hasTestStations (C16, derived).
            can_be_accepted: false when the version holds back no station, since a model trained on
                it is never accepted (I-45; D-659).
            stress_tests_possible: true when the version and the model allow the two stress tests
                (C17.level).
        """
        raise NotImplementedError

    def get_evaluation_out_of_memory(
        self, ml_practitioner: PersonId, evaluation: EvaluationId
    ) -> EvaluationOutOfMemory:
        """Returns the training of the evaluation that ran out of memory.

        The result adds the smaller batch size that PACHA proposes.

        Use-case steps: UC-32 E13.1.

        Args:
            ml_practitioner: A person with this identifier exists and holds the ML practitioner role
                (UC-32 pre).
            evaluation: An evaluation with this identifier exists (UC-32 E13.1).

        Returns:
            Each field of the result and the data it comes from:
            evaluation_training: the id of the own run that stopped (A152).
            smaller_batch_size: a batch size smaller than t.batchSize (C14.batchSize), proposed by
                PACHA (UC-32 E13.1).
        """
        raise NotImplementedError

    def get_evaluation_review(self, expert: PersonId, evaluation: EvaluationId) -> EvaluationReview:
        """Returns the evaluation as the expert reviews it.

        The result gives the part each station played, the designs that ran, the scores, categories,
        measures and the recommended verdict.

        Use-case steps: UC-24 main.1.

        Args:
            expert: A person with this identifier exists and holds the expert role (UC-24 pre).
            evaluation: An evaluation with this identifier exists (UC-24 main.1).

        Returns:
            Each field of the result and the data it comes from:
            evaluation: e.id.
            model: e.model.id (A19).
            dataset_version: e.datasetVersion.id (A143).
            stations: the version's A170 placements (C76.group) with the models that learned each
                station (A212).
            designs: e.level (C17.level) read as the designs that ran.
            core_score: e.coreScore (C17.coreScore, derived).
            extended_score: the score of design B, derived from the predictions (A147).
            moved_media: A172 heldMedia whose stationWhenSaved differs from the medium's station now
                (A228).
            other_reviewer: the review notice of another expert (strike S13; D-488).
            headline_measures: C17.ghostRate, calibrationError, largestF1Drop,
                animalRecallPerSequence, seenAccuracy, unseenAccuracy.
            categories: precision, recall and F1 per category from the predictions (A147, C99).
            changed_test_tracks: e.labelsChangedToday (C17.labelsChangedToday, derived).
            recommended: e.recommendedVerdict (C17) with the judged targets (A151, C74.outcome).
            baseline_model: e.modelInUse.id (A142).
            baseline_replaced: true when the model in use of A142 is no longer the field's current
                model (A210).
            minimum_test_tracks: e.f1MinimumTestTracks (C17, derived).
            detection_threshold: e.detectionThreshold (C17.detectionThreshold).

        Raises:
            EvaluationNotFinished: The evaluation failed or has not finished (UC-24 E1, UC-32).
        """
        raise NotImplementedError

    def get_evaluation_status(self, expert: PersonId, evaluation: EvaluationId) -> EvaluationStatus:
        """Returns whether the evaluation is still running, and how far it has got.

        Use-case steps: UC-24 E1.1.

        Args:
            expert: A person with this identifier exists and holds the expert role (UC-24 pre).
            evaluation: An evaluation with this identifier exists (UC-24 E1.1).

        Returns:
            Each field of the result and the data it comes from:
            state: e.state (C17.state).
            progress: the shell's background work list (BC7 view, D-1059).
            estimated_end: the shell's background work list (BC7 view, D-1059).
            ran_by: e.ranBy.id (A144).
            failure_reason: e.stopReason (C17.stopReason).
        """
        raise NotImplementedError

    def get_evaluation_summary(
        self, ml_practitioner: PersonId, evaluation: EvaluationId
    ) -> EvaluationSummary | None:
        """Returns one evaluation as a summary, or nothing when it no longer exists.

        Use-case steps: UC-32 V1.2, UC-32 V2.2, UC-32 E12.1.

        Args:
            ml_practitioner: A person with this identifier exists and holds the ML practitioner role
                (UC-32 pre).
            evaluation: The identifier names an evaluation that exists or was removed (UC-32 V1.2,
                UC-32 V2.2, UC-32 E12.1).

        Returns:
            Each field of the result and the data it comes from:
            evaluation: e.id.
            model: e.model.id (A19).
            dataset_version: e.datasetVersion.id (A143).
            designs: e.level (C17.level) read as the designs that run.
            state: e.state (C17.state).
            stop_reason: e.stopReason (C17.stopReason) read as a StopReason, which adds
                WeightsDeleted, ResultsFailChecksums, NoRoomInLocalStore, CannotContinue and
                TrainingPackNotDownloaded to the catalog's nine values (UC-33 E12, E13; UC-29 E6;
                UC-32 E3; UC-33 E3; D-1096; C8 of D-1066, enumerations for fixed lists).
            stations: the version's A170 placements (C76.group): unseen, held-back apart, validation
                and training stations, with A212 for the stations the model may have seen.
            own_models: the count of the evaluation's own training runs (A152).
            estimated_duration: estimated from the measured speed of this computer (IFR-10; BC7
                view).
            model_in_use: e.modelInUse.id (A142).
            detector_in_use: e.detectorInUse.id (A244).
            offer_for_model_in_use: true when a model is in use for the job and has no evaluation on
                the version yet (A142, A19).
        """
        raise NotImplementedError

    def get_evaluation_verdict(
        self, ml_practitioner: PersonId, evaluation: EvaluationId
    ) -> VerdictRecord:
        """Returns the verdict on the evaluation, when it has one: its value, who gave it and when.

        Use-case steps: UC-32 E11.1.

        Args:
            ml_practitioner: A person with this identifier exists and holds the ML practitioner role
                (UC-32 pre).
            evaluation: An evaluation with this identifier exists (UC-32 E11.1).

        Returns:
            Each field of the result and the data it comes from:
            verdict: v.value (C67.value).
            reviewed_by: v.reviewedBy.id (A146).
            reviewed_at: v.reviewedAt (C67.reviewedAt).
        """
        raise NotImplementedError

    def get_experiment_series_plan(
        self, ml_practitioner: PersonId, series: ExperimentSeries
    ) -> ExperimentSeriesPlan:
        """Returns the runs that an experiment series would start.

        Each run comes with its check, and the result adds the estimated duration of all the runs.

        Use-case steps: UC-29 V7.1.

        Args:
            ml_practitioner: A person with this identifier exists and holds the ML practitioner role
                (UC-29 pre).
            series: The dataset version of the series exists (UC-29 V7.1).

        Returns:
            Each field of the result and the data it comes from:
            runs: one run for each share of training tracks or number of stations of the series,
                each with its check (UC-29 V7.1, V7.2).
            total_duration: the sum of the durations of the checks of the runs.
        """
        raise NotImplementedError

    def get_hardware_holder(self, member: PersonId) -> HardwareHolder:
        """Returns the task that holds the hardware of this computer.

        The task is a training run, an evaluation or an inference run.

        Use-case steps: UC-29 E2.1, UC-32 E2.1, UC-33 E8.1.

        Args:
            member: A person with this identifier exists (UC-29 pre).

        Returns:
            Each field of the result and the data it comes from:
            task_kind: the kind of the task in the shell's queue of heavy tasks that holds the
                hardware (BC7 view, D-1059).
            task: the run or evaluation that the task belongs to.
            ends_about: the task's estimated end (BC7 view, D-1059).
        """
        raise NotImplementedError

    def get_hardware_need(
        self, ml_practitioner: PersonId, model_to_import: ModelToImport
    ) -> HardwareNeed:
        """Returns the hardware that the model to import needs.

        The result adds how slowly the model would run on this computer.

        Use-case steps: UC-28 E4.1.

        Args:
            ml_practitioner: A person with this identifier exists and holds the ML practitioner role
                (UC-28 pre).
            model_to_import: The contract states no precondition on this argument.

        Returns:
            Each field of the result and the data it comes from:
            hardware: the hardware the declared model size and architecture need: a GPU, a processor
                or an HPC (UC-28 E4).
            slowdown: the speed on this computer compared with the hardware it needs (UC-28 E4.1).
        """
        del ml_practitioner  # The local API offers the screen to an ML practitioner only (D-190).
        return self._ports.hardware.need_of(model_to_import)

    def get_inference_job_kit_offer(
        self, member: PersonId, request: InferenceRequest
    ) -> InferenceJobKitOffer:
        """Returns the job kit that carries the inference run to a high-performance computer (HPC).

        PACHA records the run with the kit.

        Use-case steps: UC-33 V6.2.

        Args:
            member: A person with this identifier exists and holds the ML practitioner or the
                coordinator role (UC-33 pre).
            request: Every card, deployment, survey and batch that request.scope names exists, and a
                named model exists (UC-33 V6.2).

        Returns:
            Each field of the result and the data it comes from:
            inference_run: the run that record_hpc_inference_run wrote (C18), as a summary.
            job_kit: the script for the HPC's job queue and whether the first sign-in is needed
                (D-477).
        """
        del request  # The kit is that of the run the person sent last (UC-33 V6.2).
        return self._run_reports.job_kit_offer(member)

    def get_inference_options(self, member: PersonId) -> InferenceOptions:
        """Lists what an inference run may cover, which models it may use and which jobs they serve.

        Use-case steps: UC-33 main.1, UC-33 V1.1, UC-33 V2.1, UC-40 main.1.

        Args:
            member: A person with this identifier exists and holds the ML practitioner or the
                coordinator role (UC-33 pre, UC-40 pre).

        Returns:
            Each field of the result and the data it comes from:
            cards: every imported card: its label, its deployment (A54) and the days of its period
                (C36.period), an open period ending on the day of the card's last file; a card
                without a medium was never imported (CardView of BC5; UC-33 main.1, UC-40 main.1).
            deployments: every deployment that nobody deleted: its code, the code of its station and
                the surveys that group it, without a place or a field team (DeploymentView of BC4;
                UC-33 main.1, UC-40 main.1; D-354, D-672, D-675).
            batches: every annotation batch that nobody deleted, complete and cancelled ones
                included, with the cards of every sequence that it ever held (A231; BatchView of
                BC1, SequenceView of BC5; UC-33 V2.1, UC-40 main.1); a batch for coordinators only
                reaches only a coordinator (C7.coordinatorsOnly; D-1021).
            models: the rows of list_registered_models, in its order (UC-33 V1.1, UC-40 main.1).
            jobs: every observation field that a listed model serves or that has a model in use,
                with its current and its comparison model (A132, A210, A211; FieldView of BC1; UC-33
                V1.1); without the coordinator role, only the fields that every member may read
                (D-360).
        """
        roles = self._ports.people.roles_in_force(member)
        return self._run_options.offered_to(roles, self._listed_models(), self._store.job_choices())

    def get_inference_plan(self, member: PersonId, request: InferenceRequest) -> InferencePlan:
        """Returns what the inference run would cover and which models it would use.

        Use-case steps: UC-33 main.1, UC-33 V1.1, UC-33 V2.1, UC-33 E1.1, UC-33 E7.1.

        Preconditions:
            P3: Sequences that already carry the usual result of a model and version of the run are
                skipped: the plan counts only the sequences that lack it (UC-33 main.1, UC-33 E4,
                D-835).

        Args:
            member: A person with this identifier exists and holds the ML practitioner or the
                coordinator role (UC-33 pre).
            request: Every card, deployment, survey and batch that request.scope names exists, and a
                named model exists (UC-33 main.1, UC-33 V1.1, UC-33 V2.1).

        Returns:
            Each field of the result and the data it comes from:
            runs: one planned run per batch plus one for the rest of the scope: models with their
                roles (A210, A211, A18), every sequence chosen, sequences and media to classify,
                left-out media, each with its sequence, frame stride and estimated time (UC-33
                main.2, UC-33 V2.2).
            hardware: the hardware this computer gives the run (BC7 view).
            total_estimated_time: the sum of the estimated times of the runs.
            time_limit: the organisation's time limit for a run (BC2 view).
            over_time_limit: true when the estimated time passes the time limit (UC-33 E1).
            can_make_kit: true when jobKitRefusal is empty (UC-33 E11).

        Raises:
            NothingLeftToClassify: Every sequence of the selection already carries the usual result
                of every model of the run (UC-33 E9, UC-33 E7, D-835).
        """
        models = planned_models(self._store, self._ports.fields, request.named_model)
        planned = self._planned_runs(request, models, readable=_every_sequence)
        return self._run_plans.plan(member, planned, models)

    def get_inference_run(
        self, member: PersonId, inference_run: InferenceRunId
    ) -> InferenceRunSummary | None:
        """Returns one inference run as a summary, or nothing when it no longer exists.

        Use-case steps: UC-33 V3.2, UC-33 V7.2, UC-33 E10.1, UC-33 E13.1.

        Args:
            member: A person with this identifier exists and holds the ML practitioner or the
                coordinator role (UC-33 pre).
            inference_run: The identifier names a run that exists or was removed (UC-33 V3.2, UC-33
                V7.2, UC-33 E10.1, UC-33 E13.1).

        Returns:
            Each field of the result and the data it comes from:
            inference_run: r.id.
            state: r.state (C18.state).
            covers: the run's A139 cards, A137 deployments, A138 survey and A10 batch.
            models: the models of A18 (ModelUse).
            estimated_end: the shell's estimate for the run's task (BC7 view, D-1059).
            stop_reason: r.stopReason (C18.stopReason) read as a StopReason, which adds
                WeightsDeleted, ResultsFailChecksums, NoRoomInLocalStore and CannotContinue to the
                catalog's nine values (UC-33 E12, E13; UC-29 E6; UC-32 E3; UC-33 E3; C8 of D-1066,
                enumerations for fixed lists).
            started_by: r.startedBy.id (A141).
            computer: the computer that runs it (BC7 view, S12 Computer).
            queued_behind: the task before it in the queue of heavy tasks (BC7 view, D-1059).
            waiting_for_room: true when r.state is Waiting for room (C18.state).
        """
        del member  # The enforcement point admits only the roles of UC-33 (D-190).
        return self._run_reports.summary(inference_run)

    def get_interrupted_run_view(
        self, ml_practitioner: PersonId, training_run: TrainingRunId
    ) -> InterruptedRunView:
        """Returns the computer an interrupted run is on and why the run stopped.

        The result also gives the run's last good checkpoint and the acts this computer offers.

        Use-case steps: UC-30 E2.1.

        Preconditions:
            P3: The run is Interrupted (UC-30 E2).

        Args:
            ml_practitioner: A person with this identifier exists and holds the ML practitioner role
                (UC-30 pre).
            training_run: A training run with this identifier exists (UC-30 E2.1).

        Returns:
            Each field of the result and the data it comes from:
            computer: the computer the run is on (BC7 view, S12 Computer).
            stop_reason: r.stopReason (C14.stopReason).
            checkpoint_epoch: the last epoch of A155 epochs (C66.number).
            offered_acts: Retry and ResumeFromCheckpoint on the computer that holds the checkpoint,
                StartNewRunWithOtherSettings and EndRunFailed (UC-30 E2.1).
            repeated_crash: present when r.consecutiveCrashes (C14) reaches three (UC-29 E19).
            out_of_memory_proposal: present when the stop was an out-of-memory stop (UC-29 E20).
        """
        raise NotImplementedError

    def get_job_kit_offer(
        self, ml_practitioner: PersonId, configuration: TrainingRunConfiguration
    ) -> JobKitOffer:
        """Returns the job kit that carries the training run to a high-performance computer (HPC).

        The result adds the check of the run and the recorded run.

        Use-case steps: UC-29 V6.2.

        Args:
            ml_practitioner: A person with this identifier exists and holds the ML practitioner role
                (UC-29 pre).
            configuration: The dataset version, every learned field, the base model and the run it
                continues all exist (UC-29 V6.2).

        Returns:
            Each field of the result and the data it comes from:
            check: the check of the configuration, as get_training_run_check builds it.
            training_run: the run that record_hpc_training_run wrote (C14), as a summary.
            job_kit: the script for the HPC's job queue and whether the first sign-in is needed
                (D-477).
        """
        raise NotImplementedError

    def get_job_kit_refusal(self, member: PersonId, models: set[ModelId]) -> KitRefusal | None:
        """Returns why no job kit can be made.

        The person's account opens the coordinators' folder or the third folder, or a model is for
        local use only.

        Use-case steps: UC-33 E11.1, UC-29 V6.2, UC-32 V3.2, UC-33 V6.2.

        Args:
            member: A person with this identifier exists (UC-29 pre).
            models: Every model named exists (UC-29 V6.2, UC-32 V3.2, UC-33 V6.2, UC-33 E11.1).

        Returns:
            Each field of the result and the data it comes from:
            reason: AccountOpensCoordinatorsFolder or AccountOpensThirdFolder from the person's
                storage account (BC2 view; D-955), ModelForLocalUseOnly from C13.localUseOnly.
            licence: m.licence (C13.licence) of the model for local use only.
        """
        raise NotImplementedError

    def get_last_dataset_version(self, member: PersonId, line_name: str) -> DatasetVersionSummary:
        """Returns the newest dataset version of a line.

        Use-case steps: UC-08 main.5, UC-08 E8.2.

        Preconditions:
            P2: A line with this name exists (UC-08 main.5, UC-08 E8.2).

        Args:
            member: A person with this identifier exists (UC-08 pre).
            line_name: The contract states no precondition on this argument.

        Returns:
            Each field of the result and the data it comes from:
            version: v.id.
            line: v.line.name (C75.name, A167).
            number: v.number (C16.number).
            hash: v.hash (C16.hash).
            parent_version: v.parent.id (A168).
            author: v.generatedBy.id (A169).
            target_fields: the A171 fields whose CarriedField.isTarget is true.
            categories: v.categoryCounts(): counts per category from the version's answers (A23).
            split: v.splitPreview(): A170 placements, groups and order.
            agreement: CarriedField.agreement of each A171 field (C77.agreement).
            media_excluded: A246 excludedMedia with ExcludedMedium.reason (C115.reason).
            frames_per_second: v.framesPerSecond (C16.framesPerSecond).
            crops_per_track: v.cropsPerTrack (C16.cropsPerTrack).
            detectors: A240 detectorUses (C114).
            evidence_level: v.evidenceLevel (C16.evidenceLevel).
            no_test_at_new_place: not v.hasTestStations (C16.hasTestStations, derived).
        """
        version = self._reads.last_of(line_name)
        return self._reports.summary(version, member)

    def get_latest_evaluation(
        self, ml_practitioner: PersonId, model: ModelId, dataset_version: DatasetVersionId
    ) -> EvaluationSummary:
        """Returns the evaluation that the practitioner started last for the model and version.

        The result is a summary.

        Use-case steps: UC-32 main.2.

        Preconditions:
            P4: The practitioner started an evaluation of this model on this version; its state and
                stop reason report a failure after the start, a stop by shutdown and a training that
                ran out of memory (UC-32 main.2, UC-32 E3, UC-32 E12, UC-32 E13).

        Args:
            ml_practitioner: A person with this identifier exists and holds the ML practitioner role
                (UC-32 pre).
            model: A model with this identifier exists, and its weights remain (UC-32 main.2).
            dataset_version: A dataset version with this identifier exists (UC-32 main.2).

        Returns:
            Each field of the result and the data it comes from:
            evaluation: e.id.
            model: e.model.id (A19).
            dataset_version: e.datasetVersion.id (A143).
            designs: e.level (C17.level) read as the designs that run.
            state: e.state (C17.state).
            stop_reason: e.stopReason (C17.stopReason) read as a StopReason, which adds
                WeightsDeleted, ResultsFailChecksums, NoRoomInLocalStore, CannotContinue and
                TrainingPackNotDownloaded to the catalog's nine values (UC-33 E12, E13; UC-29 E6;
                UC-32 E3; UC-33 E3; D-1096; C8 of D-1066, enumerations for fixed lists).
            stations: the version's A170 placements (C76.group): unseen, held-back apart, validation
                and training stations, with A212 for the stations the model may have seen.
            own_models: the count of the evaluation's own training runs (A152).
            estimated_duration: estimated from the measured speed of this computer (IFR-10; BC7
                view).
            model_in_use: e.modelInUse.id (A142).
            detector_in_use: e.detectorInUse.id (A244).
            offer_for_model_in_use: true when a model is in use for the job and has no evaluation on
                the version yet (A142, A19).
        """
        raise NotImplementedError

    def get_latest_retraining_request(self, ml_practitioner: PersonId) -> RetrainingRequestSummary:
        """Returns the retraining request that the practitioner made last.

        The request comes with its state, scope entries and withdrawal.

        Use-case steps: UC-34 main.4.

        Preconditions:
            P2: The person made a retraining request (UC-34 main.4).

        Args:
            ml_practitioner: A person with this identifier exists and holds the ML practitioner role
                (UC-34 pre).

        Returns:
            Each field of the result and the data it comes from:
            request: r.id.
            state: r.state (C72.state, derived).
            made_by: r.madeBy.id (A159).
            made_at: r.madeAt (C72.madeAt).
            addressed_to: the coordinator and ML practitioner roles (D-845).
            summary_model: r.concerns.id (A161).
            model_change: the job's current model now, with who set it and when, when it differs
                from the summary's model (A210, A161).
            scopes: A162 scopes: C73 addedAt and reasons, A163 addedBy, A164 surveys, A165
                deployments, A166 targetFields, period (C73.period).
            withdrawal: the withdrawal of A225, with C100.withdrawnAt and C100.reason and its author
                (A160).
        """
        raise NotImplementedError

    def get_latest_training_run(self, ml_practitioner: PersonId) -> TrainingRunSummary:
        """Returns the training run that the practitioner started last.

        Use-case steps: UC-29 main.4, UC-29 E2.3.

        Preconditions:
            P2: The person started a run; its state and stop reason report any stop that happens
                after the start: a crash, an out-of-memory stop, media that went missing or were
                erased, an emptied bin (UC-29 main.4, UC-29 E2.3, UC-29 E3, UC-29 E5, UC-29 E11,
                UC-29 E20, UC-29 E21, UC-29 E23).

        Args:
            ml_practitioner: A person with this identifier exists and holds the ML practitioner role
                (UC-29 pre).

        Returns:
            Each field of the result and the data it comes from:
            training_run: r.id.
            dataset_version: r.datasetVersion.id (A21).
            state: r.state (C14.state).
            started_by: r.startedBy.id (A26).
            hardware: the hardware of the run's task (BC7 view, D-1059).
            computer: the computer that runs it (BC7 view, S12 Computer; D-924).
            queued_behind: the task before it in the queue of heavy tasks (BC7 view, D-1059).
            stop_reason: r.stopReason (C14.stopReason) read as a StopReason, which adds
                WeightsDeleted, ResultsFailChecksums, NoRoomInLocalStore, CannotContinue and
                TrainingPackNotDownloaded to the catalog's nine values (UC-33 E12, E13; UC-29 E6;
                UC-32 E3; UC-33 E3; D-1096; C8 of D-1066, enumerations for fixed lists).
            checkpoint_epoch: the number of the last epoch of A155 epochs (C66.number).
            checkpoint_kept_until: r.checkpointKeptUntil (C14.checkpointKeptUntil).
        """
        raise NotImplementedError

    def get_licence_restriction(
        self, ml_practitioner: PersonId, licence: str
    ) -> set[LicenceRestriction]:
        """Returns what the model's licence allows PACHA to do.

        The result says whether the licence forbids redistribution or commercial use, or is unknown.

        Use-case steps: UC-28 E3.1.

        Args:
            ml_practitioner: A person with this identifier exists and holds the ML practitioner role
                (UC-28 pre).
            licence: The contract states no precondition on this argument.

        Returns:
            Each field of the result and the data it comes from:
            value: the restrictions that the licence text carries: ForbidsRedistribution,
                ForbidsCommercialUse or Unknown (D-849).
        """
        del ml_practitioner  # The local API offers the screen to an ML practitioner only (D-190).
        return set(licence_restrictions(licence))

    def get_missing_evaluation_notice(
        self, expert: PersonId, model: ModelId
    ) -> MissingEvaluationNotice:
        """Returns why the model cannot be accepted.

        The model has no evaluation, or its evaluation is unfinished, failed, cancelled or reviewed
        as not worth accepting.

        Use-case steps: UC-25 E1.1.

        Args:
            expert: A person with this identifier exists and holds the expert role (UC-25 pre).
            model: A model with this identifier exists (UC-25 E1.1).

        Returns:
            Each field of the result and the data it comes from:
            reason: NoEvaluation when A19 is empty; otherwise derived from the latest evaluation's
                state (C17.state) and verdict (A145).
            evaluation: the latest evaluation's id (A19).
            state: the latest evaluation's state (C17.state).
        """
        raise NotImplementedError

    def get_model_comparison(self, expert: PersonId, job: ObservationFieldId) -> ModelComparison:
        """Returns the models that do the job, side by side, with a suggested trade-off.

        Each model comes with its size, state, timing, errors, measures and detection threshold.

        Use-case steps: UC-26 main.1.

        Args:
            expert: A person with this identifier exists and holds the expert role (UC-26 pre).
            job: A job, an observation field, with this identifier exists (UC-26 main.1).

        Returns:
            Each field of the result and the data it comes from:
            job: the parameter job.
            models: one row for each model of A132: size, state, timing, errors, measures, untested
                and threshold of a detector (C92.detectionThreshold).
            other_chooser: the choice notice of another expert (strike S13; D-488).
            suggestion: the model with fewer errors and its extra minutes, derived from the rows
                (D-818).
        """
        self._require_job(job)
        current = self._settings.choice_of(job).current
        listed = (self._store.facts(row.model) for row in self._listed_models())
        fit = [facts for facts in listed if may_do_the_job(facts, job)]
        minutes = self._ports.timing_log.minutes_per_1000({facts.id for facts in fit})
        rows = tuple(
            model_row(
                facts,
                self._comparisons.latest_evaluation(facts.id),
                current=current,
                minutes=minutes.get(facts.id),
                accepted=self._comparisons.was_accepted(facts.id),
            )
            for facts in fit
        )
        return ModelComparison(
            job=job,
            models=rows,
            other_chooser=self._comparisons.latest_other_chooser(job, expert),
            suggestion=suggested_trade_off(rows, {facts.id for facts in fit if _usable(facts)}),
        )

    def get_model_decision(self, expert: PersonId, model: ModelId) -> ModelDecisionView:
        """Returns the acceptance or rejection of the model and who made it.

        Use-case steps: UC-25 V1.2, UC-25 E3.1.

        Args:
            expert: A person with this identifier exists and holds the expert role (UC-25 pre).
            model: A model with this identifier exists (UC-25 V1.2, UC-25 E3.1).

        Returns:
            Each field of the result and the data it comes from:
            model: the parameter model.
            state: m.state (C13.state, derived).
            decided_by: d.decidedBy.id (A250).
            decided_at: d.decidedAt (C94.decidedAt).
            reasons: d.reasons (C96.reasons) for a rejection, empty for an acceptance.
            weights_may_be_deleted: true for a Rejected or Superseded model (I-78).
        """
        raise NotImplementedError

    def get_model_removal(self, ml_practitioner: PersonId, model: ModelId) -> ModelRemoval:
        """Returns the model that the deletion removed, with the size of its weights.

        Use-case steps: UC-28 V1.2, UC-29 V2.2.

        Preconditions:
            P3: The cloud store accepted the deletion, so the record of removal exists (UC-28 V1.2,
                UC-28 E10).

        Args:
            ml_practitioner: A person with this identifier exists and holds the ML practitioner role
                (UC-28 pre).
            model: A model with this identifier exists (UC-28 V1.2, UC-29 V2.2).

        Returns:
            Each field of the result and the data it comes from:
            model_name: the removed model's C13.name.
            model_version: the removed model's C13.version.
            model_size: the removed model's C13.modelSize.
            weights_size: the size of the weights file in the cloud store (BC2 view), in
                megabytes. Once a record says the file left, the view reads 0, so the result
                takes the bytes that record kept in space_freed (D-895).
        """
        del ml_practitioner  # The local API offers the screen to an ML practitioner only (D-190).
        removed = self._store.removed(model)
        kept = self._store.weights_freed(model)
        size = self._ports.cloud_files.file_size(model) if kept is None else kept
        return ModelRemoval(
            model_name=removed.name,
            model_version=removed.version,
            model_size=removed.model_size,
            weights_size=megabytes(size),
        )

    def get_model_state_notice(self, member: PersonId, model: ModelId) -> ModelStateNotice:
        """Returns why the model cannot be used for this act in its present state.

        Use-case steps: UC-26 E1.1, UC-27 E1.1.

        Args:
            member: A person with this identifier exists (UC-26 E1.1).
            model: A model with this identifier exists (UC-26 E1.1, UC-27 E1.1).

        Returns:
            Each field of the result and the data it comes from:
            model: the parameter model.
            state: m.state (C13.state, derived).
            weights_deleted: m.weightsRetired (C13.weightsRetired).
            imported_public: m.importedPublic (C13, derived).
        """
        del member  # Any identified member may read why a model may not be used (D-190).
        facts = self._store.facts(model)
        return ModelStateNotice(
            model=model,
            state=facts.state,
            weights_deleted=facts.weights_retired,
            imported_public=facts.imported_public,
        )

    def get_model_summary(
        self, ml_practitioner: PersonId, model_name: str, model_version: str, model_size: str
    ) -> ModelSummary:
        """Returns the model registered under the name, version and size.

        The result adds its provenance, licence, mapping and what it declared about the
        organisation's photos.

        Use-case steps: UC-28 main.2, UC-28 E2.1.

        Args:
            ml_practitioner: A person with this identifier exists and holds the ML practitioner role
                (UC-28 pre).
            model_name: The contract states no precondition on this argument.
            model_version: The contract states no precondition on this argument.
            model_size: The contract states no precondition on this argument.

        Returns:
            Each field of the result and the data it comes from:
            model: m.id.
            model_name: m.name (C13.name).
            model_version: m.version (C13.version).
            model_size: m.modelSize (C13.modelSize).
            state: m.state (C13.state, derived).
            registered_on: when the registration record was made (envelope, D-580).
            provenance: m.provenance (C13.provenance).
            licence: m.licence (C13.licence).
            local_use_only: m.localUseOnly (C13.localUseOnly).
            mapping: A134 mappedValue by model category.
            declared_training: m.learnedFromOwnPhotos (C13), m.declaredPart (C13) and A136
                declaredVersion.
            training_can_start: true when m.architecture is set, a trainable model
                (C13.architecture).
            detection_threshold: m.detectionThreshold (C92), empty for a classifier.
        """
        del ml_practitioner  # The local API offers the screen to an ML practitioner only (D-190).
        stored = self._store.summary(model_name, model_version, model_size)
        return ModelSummary(
            model=stored.id,
            model_name=stored.name,
            model_version=stored.version,
            model_size=stored.model_size,
            state=stored.state,
            registered_on=stored.registered_at.date(),
            provenance=stored.provenance,
            licence=stored.licence,
            local_use_only=stored.local_use_only,
            mapping=mapping_lines(stored.mapping),
            declared_training=declared_training(stored.declared),
            training_can_start=stored.trainable,
            detection_threshold=threshold_in_force(stored),
        )

    def get_out_of_memory_proposal(
        self, ml_practitioner: PersonId, training_run: TrainingRunId
    ) -> OutOfMemoryProposal:
        """Returns the smaller batch size that PACHA proposes after the run ran out of memory.

        The result adds the configuration that the run would continue with.

        Use-case steps: UC-29 E20.1.

        Args:
            ml_practitioner: A person with this identifier exists and holds the ML practitioner role
                (UC-29 pre).
            training_run: A training run with this identifier exists (UC-29 E20.1).

        Returns:
            Each field of the result and the data it comes from:
            training_run: the run that stopped, as a summary (C14).
            smaller_batch_size: a smaller batch size than r.batchSize (C14.batchSize), proposed by
                PACHA (UC-29 E20.1).
            configuration: the settings of the run with the smaller batch size.
        """
        raise NotImplementedError

    def get_queue_position(
        self, ml_practitioner: PersonId, training_run: TrainingRunId
    ) -> QueuePosition:
        """Returns the place of a queued run in the queue.

        The result gives the computer, the task that holds the hardware, the runs ahead and when the
        run should start.

        Use-case steps: UC-30 E3.1.

        Preconditions:
            P3: The run is Queued (UC-30 E3).

        Args:
            ml_practitioner: A person with this identifier exists and holds the ML practitioner role
                (UC-30 pre).
            training_run: A training run with this identifier exists (UC-30 E3.1).

        Returns:
            Each field of the result and the data it comes from:
            computer: the computer whose hardware the run waits for (BC7 view).
            holder: the task that holds the hardware (BC7 view, D-1059).
            runs_ahead: the runs ahead of it in the queue of heavy tasks (BC7 view, D-1059).
            should_start_about: the shell's estimate of when the hardware frees (BC7 view).
        """
        raise NotImplementedError

    def get_repeated_crash(
        self, ml_practitioner: PersonId, training_run: TrainingRunId
    ) -> RepeatedCrash:
        """Returns the crash that the run met more than once, with the likely causes.

        Use-case steps: UC-29 E19.1.

        Args:
            ml_practitioner: A person with this identifier exists and holds the ML practitioner role
                (UC-29 pre).
            training_run: A training run with this identifier exists (UC-29 E19.1).

        Returns:
            Each field of the result and the data it comes from:
            crashes: r.consecutiveCrashes (C14.consecutiveCrashes).
            likely_causes: GraphicsCardDriver, and BatchStrainsCardMemory when the batch size
                strains the card's memory (UC-29 E19.1).
        """
        raise NotImplementedError

    def get_rescored_evaluation(
        self, expert: PersonId, evaluation: EvaluationId
    ) -> RescoredEvaluation:
        """Returns the evaluation's scores before and after the changed labels are counted.

        Use-case steps: UC-24 V2.1, UC-25 E5.1.

        Args:
            expert: A person with this identifier exists and holds the expert role (UC-24 pre).
            evaluation: An evaluation with this identifier exists (UC-24 V2.1, UC-25 E5.1).

        Returns:
            Each field of the result and the data it comes from:
            evaluation: the parameter evaluation.
            changed_test_tracks: e.labelsChangedToday (C17, derived).
            original_categories: figures at the time of the evaluation, from the predictions it
                keeps (A147, D-829).
            rescored_categories: the same figures against today's answers, without running the model
                again (D-829, D-906, D-918).
            original_recommended: e.recommendedVerdict (C17) at the time of the evaluation.
            rescored_recommended: the recommended verdict recomputed against today's answers.
        """
        raise NotImplementedError

    def get_retraining_request(
        self, ml_practitioner: PersonId, retraining_request: RetrainingRequestId
    ) -> RetrainingRequestSummary:
        """Returns one retraining request with its scope entries and state.

        Use-case steps: UC-34 V3.2, UC-34 E2.3.

        Args:
            ml_practitioner: A person with this identifier exists and holds the ML practitioner role
                (UC-34 pre).
            retraining_request: A retraining request with this identifier exists (UC-34 V3.2, UC-34
                E2.3).

        Returns:
            Each field of the result and the data it comes from:
            request: r.id.
            state: r.state (C72.state, derived).
            made_by: r.madeBy.id (A159).
            made_at: r.madeAt (C72.madeAt).
            addressed_to: the coordinator and ML practitioner roles (D-845).
            summary_model: r.concerns.id (A161).
            model_change: the job's current model now, with who set it and when, when it differs
                from the summary's model (A210, A161).
            scopes: A162 scopes: C73 addedAt and reasons, A163 addedBy, A164 surveys, A165
                deployments, A166 targetFields, period (C73.period).
            withdrawal: the withdrawal of A225, with C100.withdrawnAt and C100.reason and its author
                (A160).
        """
        raise NotImplementedError

    def get_reviewed_evaluation(
        self, expert: PersonId, evaluation: EvaluationId
    ) -> ReviewedEvaluation:
        """Returns the evaluation with its verdict, reasons and reviewer.

        Use-case steps: UC-24 main.4, UC-24 E3.1.

        Args:
            expert: A person with this identifier exists and holds the expert role (UC-24 pre).
            evaluation: An evaluation with this identifier exists (UC-24 main.4, UC-24 E3.1).

        Returns:
            Each field of the result and the data it comes from:
            evaluation: the parameter evaluation.
            state: Reviewed when A145 holds a verdict, Unreviewed otherwise.
            verdict: v.value (C67.value).
            reasons: v.reasons (C67.reasons).
            reviewed_by: v.reviewedBy.id (A146).
            reviewed_at: v.reviewedAt (C67.reviewedAt).
        """
        raise NotImplementedError

    def get_room_for_run(self, member: PersonId, request: InferenceRequest) -> RoomForRun:
        """Returns whether this computer has room for the run.

        The result gives the media needed, the free room and the number of parts the run needs.

        Use-case steps: UC-33 E2.1.

        Args:
            member: A person with this identifier exists and holds the ML practitioner or the
                coordinator role (UC-33 pre).
            request: Every card, deployment, survey and batch that request.scope names exists, and a
                named model exists (UC-33 E2.1).

        Returns:
            Each field of the result and the data it comes from:
            media_needed: the size of the media the run reads (BC5 view).
            room_free: the free room of this computer's store (BC5 view).
            parts_needed: the number of parts that fit the free room (UC-33 E2.2).
        """
        del member  # The room is this computer's, whoever asks.
        return self._run_plans.room(request.scope)

    def get_run_comparison(
        self, ml_practitioner: PersonId, training_runs: set[TrainingRunId]
    ) -> RunComparison:
        """Returns the selected runs side by side.

        The result gives their settings and chosen epoch and, for each learned field, the figures of
        each run and the recommended runs.

        Use-case steps: UC-31 main.1.

        Args:
            ml_practitioner: A person with this identifier exists and holds the ML practitioner role
                (UC-31 pre).
            training_runs: Every training run named exists (UC-31 main.1).

        Returns:
            Each field of the result and the data it comes from:
            runs: each run: its settings (C14), its id and the number of its best epoch (A156,
                derived).
            field_blocks: for each learned field shared by the runs (A219): each run's accuracy and
                macro F1, the best run of each row, the recommended runs, ties and the categories
                left out (C66, C116, C15).

        Raises:
            RunsNotFinished: A selected run is not Finished (UC-31 E1, D-215).
            RunsOnDifferentVersions: The selected runs trained on different dataset versions (UC-31
                E2, D-122, D-823).
            RunsShareNoField: The selected runs share no learned field (UC-31 E3, D-122).
            RunsWithoutValidation: The runs' dataset version holds back no station (UC-31 E4,
                D-659).
        """
        raise NotImplementedError

    def get_sequences_without_result(
        self, expert: PersonId, scope: PrioritisationScope
    ) -> SequencesWithoutResult:
        """Returns the sequences of the scope that no model result covers.

        The result counts the sequences that lack a stored result of the current models, and names
        the deployments, cards and batches that hold them. Use-case steps: UC-20 E3.1.

        Args:
            expert: A person with this identifier exists and holds the expert role (UC-20 pre).
            scope: Every survey, station and deployment that the scope names exists (UC-20 main.1,
                UC-20 E3).

        Returns:
            Each field of the result and the data it comes from:
            count: uncovered->size().
            deployments: the deployments of the uncovered sequences (BC4 view).
            cards: the cards of the uncovered sequences (BC5 view).
            batches: the batches that hold any of them (BC1 view).
        """
        del expert  # The local API offers the screen to an expert (D-190).
        current = self._results.current_models(self._ports.fields.model_fields())
        detector = self._store.current_detector()
        boxes_of = None if detector is None else detector.id
        usual = {model: self._store.usual_results(model, boxes_of) for model in current}
        uncovered = lacking_usual_result(self._ports.sequences.in_scope(scope), usual)
        return SequencesWithoutResult(
            count=len(uncovered),
            deployments=frozenset(found.deployment for found in uncovered),
            cards=frozenset(found.card for found in uncovered),
            batches=self._ports.sequences.holding([found.sequence for found in uncovered]),
        )

    def get_threshold_figures(
        self,
        expert: PersonId,
        evaluation: EvaluationId,
        category: FieldValueId,
        threshold: float | None,
    ) -> ThresholdFigures:
        """Returns the precision, recall and coverage of a category at a threshold.

        Use-case steps: UC-25 main.3, UC-25 E2.2, UC-25 E7.2, UC-25 V8.1.

        Args:
            expert: A person with this identifier exists and holds the expert role (UC-25 pre).
            evaluation: An evaluation with this identifier exists (UC-25 main.3, UC-25 E2.2, UC-25
                E7.2).
            category: A category value with this identifier exists (UC-25 main.3, UC-25 E2.2).
            threshold: The contract states no precondition on this argument.

        Returns:
            Each field of the result and the data it comes from:
            category: the parameter category.
            threshold: the parameter threshold, or the recommended one when none is given (D-837).
            precision: from the predictions at the test stations (A147, C69.probability).
            recall: from the predictions at the test stations (A147, C69.probability).
            coverage: the share of the category's test tracks answered at the threshold (A147).
        """
        raise NotImplementedError

    def get_threshold_preview(
        self, expert: PersonId, detector: DetectorId, detection_threshold: float
    ) -> ThresholdPreview:
        """Returns how many unanswered sequences the new threshold would move.

        A sequence moves between nothing found and a detection, judged on the detector's stored
        results.

        Use-case steps: UC-26 V3.1.

        Args:
            expert: A person with this identifier exists and holds the expert role (UC-26 pre).
            detector: A detector with this identifier exists (UC-26 V3.1, UC-26 E7).
            detection_threshold: The contract states no precondition on this argument.

        Returns:
            Each field of the result and the data it comes from:
            detector: the parameter detector.
            detection_threshold: the parameter detection_threshold.
            moving_to_detection: unanswered sequences with a stored box at the new threshold and
                none at the old (A15, A17).
            moving_to_nothing_found: unanswered sequences with a stored box at the old threshold and
                none at the new.
            sequences_with_stored_result: unanswered sequences that hold a stored result of the
                detector (A140; UC-26 V3).

        Raises:
            ThresholdOutOfRange: The threshold lies below the lowest score the stored results keep,
                or above 1 (UC-26 E7).
        """
        del expert  # The local API offers the screen to an expert only (D-190).
        self._require_detector(detector)
        facts = self._store.facts(ModelId(detector))
        if not _is_kept_score(detection_threshold):
            raise ThresholdOutOfRange(_out_of_range(detection_threshold))
        views = self._ports.detector_results
        moves = count_moves(
            views.stored_results(detector),
            views.unanswered(),
            old=threshold_in_force(facts),
            new=detection_threshold,
        )
        return ThresholdPreview(
            detector=detector,
            detection_threshold=detection_threshold,
            moving_to_detection=moves.to_detection,
            moving_to_nothing_found=moves.to_nothing_found,
            # UC-26 V3 counts only the unanswered sequences that hold a stored result.
            sequences_with_stored_result=moves.with_result,
        )

    def get_training_dataset_version(self, expert: PersonId, model: ModelId) -> DatasetVersionId:
        """Returns the dataset version that the model was trained on.

        Use-case steps: UC-25 E4.1.

        Args:
            expert: A person with this identifier exists and holds the expert role (UC-25 pre).
            model: A model with this identifier exists (UC-25 E4.1).

        Returns:
            Each field of the result and the data it comes from:
            value: models[model].trainingRun.datasetVersion.id (A20, A21).
        """
        raise NotImplementedError

    def get_training_progress(
        self, ml_practitioner: PersonId, training_run: TrainingRunId
    ) -> TrainingProgress:
        """Returns how far a running training run has got.

        The result gives the epoch reached, the metrics so far and the estimated end, from the run's
        progress record.

        Use-case steps: UC-30 V2.1, UC-30 E1.1.

        Preconditions:
            P3: The run is Running or out on an HPC (UC-30 E1, UC-30 V2.1).

        Args:
            ml_practitioner: A person with this identifier exists and holds the ML practitioner role
                (UC-30 pre).
            training_run: A training run with this identifier exists (UC-30 V2.1, UC-30 E1.1).

        Returns:
            Each field of the result and the data it comes from:
            computer: the computer that runs it (BC7 view, S12 Computer).
            epoch_reached: the highest number of A155 epochs (C66.number).
            epochs_planned: r.maxEpochs (C14.maxEpochs).
            validation_macro_f1: the macro F1 of the last epoch (C116.macroF1, derived).
            estimated_end: the shell's estimate for the run's task (BC7 view, D-1059).
            record_written_at: when the progress record was written after the last epoch (D-924).
            no_news_since: the time of the last progress record while the run is silent (D-924).
        """
        raise NotImplementedError

    def get_training_room(
        self, ml_practitioner: PersonId, configuration: TrainingRunConfiguration
    ) -> TrainingRoom:
        """Returns whether this computer has room for the run.

        Use-case steps: UC-29 E6.1.

        Args:
            ml_practitioner: A person with this identifier exists and holds the ML practitioner role
                (UC-29 pre).
            configuration: The dataset version, every learned field, the base model and the run it
                continues all exist (UC-29 E6.1).

        Returns:
            Each field of the result and the data it comes from:
            media_size: the size of the version's media that this computer has still to receive (BC5
                view).
            checkpoint_size: the size of the single rolling checkpoint file (D-119).
            free_room: the free room of this computer's store (BC5 view).
        """
        raise NotImplementedError

    def get_training_run(
        self, ml_practitioner: PersonId, training_run: TrainingRunId
    ) -> TrainingRunSummary | None:
        """Returns one training run as a summary, or nothing when it no longer exists.

        Use-case steps: UC-29 V1.2, UC-29 V3.2, UC-29 V8.2, UC-29 E3.1, UC-29 E22.1, UC-29 E22.3,
        UC-29 E23.1.

        Args:
            ml_practitioner: A person with this identifier exists and holds the ML practitioner role
                (UC-29 pre).
            training_run: The identifier names a run that exists or was removed (UC-29 V1.2, UC-29
                V3.2, UC-29 V8.2, UC-29 E3.1, UC-29 E19, UC-29 E22.1, UC-29 E22.3, UC-29 E23.1).

        Returns:
            Each field of the result and the data it comes from:
            training_run: r.id.
            dataset_version: r.datasetVersion.id (A21).
            state: r.state (C14.state).
            started_by: r.startedBy.id (A26).
            hardware: the hardware of the run's task (BC7 view, D-1059).
            computer: the computer that runs it (BC7 view, S12 Computer; D-924).
            queued_behind: the task before it in the queue of heavy tasks (BC7 view, D-1059).
            stop_reason: r.stopReason (C14.stopReason) read as a StopReason, which adds
                WeightsDeleted, ResultsFailChecksums, NoRoomInLocalStore, CannotContinue and
                TrainingPackNotDownloaded to the catalog's nine values (UC-33 E12, E13; UC-29 E6;
                UC-32 E3; UC-33 E3; D-1096; C8 of D-1066, enumerations for fixed lists).
            checkpoint_epoch: the number of the last epoch of A155 epochs (C66.number).
            checkpoint_kept_until: r.checkpointKeptUntil (C14.checkpointKeptUntil).
        """
        raise NotImplementedError

    def get_training_run_check(
        self, ml_practitioner: PersonId, configuration: TrainingRunConfiguration
    ) -> TrainingRunCheck:
        """Returns what PACHA checks in the configuration before it starts the run.

        The check covers the hardware, estimated durations, crops per category, the split and its
        warnings.

        Use-case steps: UC-29 main.1, UC-29 E4.1, UC-29 E4.2, UC-29 E20.2.

        Args:
            ml_practitioner: A person with this identifier exists and holds the ML practitioner role
                (UC-29 pre).
            configuration: The dataset version, every learned field, the base model and the run it
                continues all exist (UC-29 main.1, UC-29 E4).

        Returns:
            Each field of the result and the data it comes from:
            hardware: the hardware this computer gives the run: a GPU, a processor or an HPC (BC7
                view).
            epoch_duration: estimated from the measured speed of this computer (IFR-10; BC7 view).
            total_duration: epoch_duration times the epochs the run may train (C14.maxEpochs).
            gpu_total_duration: the same estimate on a GPU, for a computer without one (UC-29 E4.1).
            minimum_crops: the organisation's minimum of training crops per category (BC2 view).
            category_crops: crops per category of the version's training stations (C76.group, A23).
            split: the version's A170 placements: held-back, validation (group 2) and training
                stations (C76.group).
            has_test_stations: v.hasTestStations (C16, derived).
            validation_epochs: the epochs chosen on the validation stations, and the run they come
                from (C66; A154).
            seen_stations: the stations the base model may have seen (A212).
            changed_labels: v.labelsChangedToday (C16, derived).
            unchecked_fields: the learned fields whose version has no check yet (C77).
            media_in_bin: the media of the version that sit in Papelera (BC5 view; UC-29 E23).

        Raises:
            TrainingConfigurationInvalid: The configuration is invalid (UC-29 E1).
            NoRoomForTrainingRun: The local store lacks room for the media still to receive and for
                the checkpoint (UC-29 E6).
            TrainingMediaMissing: Some media the run reads, those of groups 2 to 5, are missing from
                the cloud store, no longer match their fingerprints, or were marked lost (UC-29 E11,
                UC-10 E20).
            TrainingMediaErased: Some media the run reads were erased, marked borrado, or moved
                under retener (UC-29 E21).
        """
        raise NotImplementedError

    def get_training_run_deletion_refusal(
        self, ml_practitioner: PersonId, training_run: TrainingRunId
    ) -> RunDeletionRefusal:
        """Returns why the training run cannot be deleted.

        The run is not Failed, a later run continued from it, or a continuation is pending.

        Use-case steps: UC-29 E15.1.

        Args:
            ml_practitioner: A person with this identifier exists and holds the ML practitioner role
                (UC-29 pre).
            training_run: A training run with this identifier exists (UC-29 E15.1).

        Returns:
            Each field of the result and the data it comes from:
            deletion_reason: NotFailed when r.state is not Failed (C14.state), ContinuedByLaterRun
                or ContinuationPending from A154 continuations.
            other_run: the later or pending run of A154 continuations.
        """
        raise NotImplementedError

    def get_training_run_report(
        self, ml_practitioner: PersonId, training_run: TrainingRunId
    ) -> TrainingRunReport:
        """Returns the epochs, metrics and chosen checkpoint of a training run.

        The result adds its settings and split and, for a Failed run, why it failed.

        Use-case steps: UC-30 main.1, UC-30 V4.1.

        Preconditions:
            P3: The run is Finished or Failed; a run that is Running, Interrupted or waiting in the
                queue shows its progress, its interruption or its queue position through their own
                queries (UC-30 main.1, UC-30 E1, UC-30 E2, UC-30 E3).

        Args:
            ml_practitioner: A person with this identifier exists and holds the ML practitioner role
                (UC-30 pre).
            training_run: A training run with this identifier exists (UC-30 main.1, UC-30 V4.1).

        Returns:
            Each field of the result and the data it comes from:
            training_run: the parameter training_run.
            configuration: the run's settings: C14 attributes and A21, A219, A153 (C14).
            state: r.state (C14.state).
            duration: the length of r.period (C14.period), from start to end.
            split: the version's A170 placements: training, validation, held-back and not-unseen
                stations (C76.group, A212).
            epochs: A155 epochs: C66 losses and learning rate, C116 macro F1, C15 precision, recall
                and F1 per category.
            best_epoch: r.bestEpoch.number (A156, derived).
            stop_message: derived from the epochs and r.patience (C14.patience): where it stopped,
                the best epoch and the epochs without improvement (D-119).
            model: r.model.id (A20).
            compute_time: r.computeTime (C14.computeTime).
            latest_evaluation: the latest evaluation of r.model (A19): its id, macro F1 and unseen
                stations.
            chosen_epochs: the epochs the run chose on the validation stations, and the run they
                come from (C66; A154).
            computer: the computer that runs it (BC7 view, S12 Computer).
            continues: r.continuedFrom (A154) with the checkpoint epoch.
            failure: for a Failed run: r.stopReason (C14), the checkpoint's computer and
                r.checkpointKeptUntil (C14), A154 continuations.
        """
        raise NotImplementedError

    def get_training_series_check(
        self, ml_practitioner: PersonId, configurations: list[TrainingRunConfiguration]
    ) -> TrainingSeriesCheck:
        """Returns what PACHA checks in each configuration of a series of runs.

        The result adds the estimated duration of the whole series.

        Use-case steps: UC-29 V5.1.

        Args:
            ml_practitioner: A person with this identifier exists and holds the ML practitioner role
                (UC-29 pre).
            configurations: Every configuration names an existing dataset version, learned fields,
                base model and continued run (UC-29 V5.1).

        Returns:
            Each field of the result and the data it comes from:
            checks: checkOf(c) for each configuration, as get_training_run_check builds it.
            total_duration: the sum of the total durations of the checks (UC-29 V5.2).
        """
        raise NotImplementedError

    def get_weights_deletion(self, member: PersonId, model: ModelId) -> WeightsDeletion:
        """Returns the state of the model's weights deletion: asked, refused or done.

        Use-case steps: UC-27 main.4, UC-27 E3.1, UC-27 E4.1, UC-27 E5.1, UC-27 E5.2, UC-33 E12.1.

        Preconditions:
            P3: A deletion of the model's weights was asked, so its state is waiting for stamps,
                refused, retired or deleted for good (UC-27 main.4, UC-27 E3.1, UC-27 E4, UC-27 E5).

        Args:
            member: A person with this identifier exists and holds the expert, the ML practitioner
                or the coordinator role (UC-27 pre, UC-33 E12.1).
            model: A model with this identifier exists (UC-27 main.4, UC-33 E12.1).

        Returns:
            Each field of the result and the data it comes from:
            model: the parameter model.
            state: waiting while stamps or a witness are missing, WeightsRetired from
                C13.weightsRetired, FileDeletedForGood from the record of the file's removal,
                Refused from the arrival verdict.
            asked_by: the signer of the deletion record (envelope, D-580).
            asked_at: when the deletion record was made (envelope, D-580).
            space_freed: the size of the file removed from the cloud store.
            refusal_reason: the reason in the arrival verdict of the cloud store (D-370).
            deleted_at: when the cloud store accepted the deletion.
            deleted_by: the signer of the record that the file is gone.
        """
        raise NotImplementedError

    def get_weights_deletion_preview(
        self, member: PersonId, model: ModelId
    ) -> WeightsDeletionPreview:
        """Returns what deleting the model's weights would free and what it would block.

        The model's version, weights size, thresholds and metrics stay. Use-case steps: UC-27
        main.1.

        Args:
            member: A person with this identifier exists and holds the expert or the ML practitioner
                role (UC-27 pre).
            model: A model with this identifier exists (UC-27 main.1, UC-27 E1, UC-27 E2, UC-27 E3,
                UC-27 E6).

        Returns:
            Each field of the result and the data it comes from:
            model: the parameter model.
            version: m.version (C13.version).
            weights_size: the size of the weights file in the cloud store (BC2 view).
            thresholds: AcceptedCategory.threshold of each A135 category (C65.threshold), empty for
                a model never accepted.
            metrics: precision (C65.precision), recall and coverage of each category.

        Raises:
            ModelStateKeepsWeights: The model is Registered, Accepted or Current (UC-27 E1, D-851,
                I-78).
            ModelWeightsInUse: An inference run, an evaluation or a training run of the model is
                running, queued, interrupted or out on an HPC, or a configured training run takes it
                as its base (UC-27 E2).
            WeightsAlreadyDeleted: The model's weights are already retired, or a deletion of them
                waits for stamps or a witness (UC-27 E3, UC-27 E5).
            DetectorBoxesInUse: The model is a detector, and a current or accepted species model
                reads its boxes (UC-27 E6).
        """
        raise NotImplementedError

    def get_weights_room(
        self, ml_practitioner: PersonId, model_to_import: ModelToImport
    ) -> WeightsRoom:
        """Returns whether this computer has room for the model's weights.

        Use-case steps: UC-28 E6.1.

        Args:
            ml_practitioner: A person with this identifier exists and holds the ML practitioner role
                (UC-28 pre).
            model_to_import: The contract states no precondition on this argument.

        Returns:
            Each field of the result and the data it comes from:
            weights_size: the size of the declared model's weights file.
            free_room: the free room of this computer's store (BC5 view).
        """
        del ml_practitioner  # The local API offers the screen to an ML practitioner only (D-190).
        return WeightsRoom(
            weights_size=self._ports.source.weights_size(model_to_import),
            free_room=self._ports.room.free_room(),
        )

    def import_external_model(
        self,
        ml_practitioner: PersonId,
        declaration: ModelImportDeclaration,
        *,
        warning_confirmed: bool,
    ) -> None:
        """Registers a model from a public source or from a file.

        The record holds the declared name, version, size, provenance, licence, category mapping and
        what the model learned from the organisation's photos.

        Use-case steps: UC-28 main.1, UC-28 V2.1, UC-28 V3.1, UC-28 E3.2, UC-28 E4.2.

        Preconditions:
            P3: A classifier names the detector whose boxes it reads, and a detector names none
                (UC-28 V2.1).
            P4: When the licence forbids redistribution or commercial use or is unknown, she
                confirmed the warning (UC-28 E3, UC-28 E3.2, UC-28 E11).
            P5: When the model needs hardware this computer lacks, she confirmed the warning (UC-28
                E4, UC-28 E4.2, UC-28 E11).

        Postconditions:
            Q1: If declaration.model_kind = #Detector: a new detector exists.
            Q2: If declaration.model_kind = #Classifier: a new classifier exists.
            Q3: The model takes the declared name.
            Q4: The model takes the declared version.
            Q5: The model takes the declared size; each size is a model of its own.
            Q6: The model keeps where it comes from, as she stated it.
            Q7: If a public model: the model keeps its public source.
            Q8: The model keeps its licence.
            Q9: If the licence forbids redistribution or commercial use, or is unknown (UC-28 E3.2):
                the model is marked for local use only.
            Q10: If somebody knows (UC-28 V3.1): the model keeps whether it learned from the
                organisation's photos.
            Q11: If it learned from the organisation's photos: the model keeps which part of the
                declared version it learned from.
            Q12: The model belongs to the organisation.
            Q13: If the model is a classifier: the classifier names the detector whose boxes it
                reads.
            Q14: If it learned from the organisation's photos: the model names the dataset version
                it declares it learned from.
            Q15: Each category of the model maps to a value of its job.

        Effects outside PACHA's files:
            The core downloads a public model with requests, or reads the file, checks it is
            runnable and stores the weights in the organisation's folder (UC-28 main.1, UC-28 E7,
            S12 of D-1061). A download that fails after its tries, or a file that arrives
            damaged, registers nothing, and the local API answers that the model source is
            unavailable (B1; UC-28 E7).

        Arrival:
            The registration is an act judged on arrival like every other (D-370); the model's
            weights are the organisation's (UC-28 post).

        Records:
            Model (D-265, D-580).

        Args:
            ml_practitioner: A person with this identifier exists and holds the ML practitioner role
                (UC-28 pre).
            declaration: The job, the detector of a classifier, every mapped value, the declared
                dataset version and its stations all exist (UC-28 main.1, UC-28 V2.1, UC-28 V3.1,
                UC-28 E5).
            warning_confirmed: The contract states no precondition on this argument.

        Raises:
            ModelNotRunnable: The file is not a model PACHA can run (UC-28 E1).
            CategoryUnmapped: A category of the model has no mapped value (UC-28 E1, UC-28 E5).
            ModelAlreadyRegistered: A model with this name, version and size is already registered
                (UC-28 E2, Object-Oriented Analysis and Design for Information Systems, §12.7.1).
            NoRoomForModelWeights: The local store lacks room for the weights (UC-28 E6).
        """
        del warning_confirmed  # P4 and P5: the window asks before the call (UC-28 E3.1, E4.1).
        to_import = declaration.model_to_import
        source = self._ports.source
        if not source.check_runnable(to_import):
            message = f"{to_import.model_name} {to_import.model_version} is no model PACHA can run"
            raise ModelNotRunnable(message)
        unmapped = unmapped_categories(source.categories_of(to_import), declaration.mapping)
        if unmapped:
            message = f"no value of the job stands for {', '.join(unmapped)}"
            raise CategoryUnmapped(message)
        if self._store.same_name(
            to_import.model_name, to_import.model_version, to_import.model_size
        ):
            message = f"{to_import.model_name} {to_import.model_version} is registered already"
            raise ModelAlreadyRegistered(message)
        if source.weights_size(to_import) > self._ports.room.free_room():
            message = f"the store lacks room for the weights of {to_import.model_name}"
            raise NoRoomForModelWeights(message)
        body = new_model_body(declaration, self._ports.organisations.current())
        # The contract's outside effect stores the weights of a public model and of a chosen
        # file alike, so that every model's weights reach the organisation's folder (UC-28 post).
        # The folder takes the identifier of the new model, which the body already holds (S6 of
        # D-1061), so the body comes before the call that stores the weights.
        source.store_weights(to_import, body.id)
        self._ports.outbox.append(self._record(ml_practitioner, RecordType.MODEL, body.as_json()))

    def list_active_inference_runs(self, member: PersonId) -> list[InferenceRunSummary]:
        """Lists the inference runs that are waiting or running, each as a summary.

        Use-case steps: UC-33 main.4.

        Preconditions:
            P2: The state and stop reason of each run report a failure after the start, and a stop
                by a shutdown or a power cut (UC-33 main.4, UC-33 E3, UC-33 E10).

        Args:
            member: A person with this identifier exists and holds the ML practitioner or the
                coordinator role (UC-33 pre).

        Returns:
            Each field of the result and the data it comes from:
            inference_run: r.id.
            state: r.state (C18.state).
            covers: the run's A139 cards, A137 deployments, A138 survey and A10 batch.
            models: the models of A18 (ModelUse).
            estimated_end: the shell's estimate for the run's task (BC7 view, D-1059).
            stop_reason: r.stopReason (C18.stopReason) read as a StopReason, which adds
                WeightsDeleted, ResultsFailChecksums, NoRoomInLocalStore and CannotContinue to the
                catalog's nine values (UC-33 E12, E13; UC-29 E6; UC-32 E3; UC-33 E3; C8 of D-1066,
                enumerations for fixed lists).
            started_by: r.startedBy.id (A141).
            computer: the computer that runs it (BC7 view, S12 Computer).
            queued_behind: the task before it in the queue of heavy tasks (BC7 view, D-1059).
            waiting_for_room: true when r.state is Waiting for room (C18.state).
        """
        del member  # The enforcement point admits only the roles of UC-33 (D-190).
        return self._run_reports.active()

    def list_automation_withdrawals(
        self, expert: PersonId, model: ModelId
    ) -> set[AutomationWithdrawalView]:
        """Lists the automation withdrawals of the model.

        Each withdrawal comes with its category, who withdrew it, when and why.

        Use-case steps: UC-25 V7.2.

        Args:
            expert: A person with this identifier exists and holds the expert role (UC-25 pre).
            model: A model with this identifier exists (UC-25 V7.2).

        Returns:
            Each field of the result and the data it comes from:
            category: the name of the category of A217 acceptedCategory.
            withdrawn_by: w.withdrawnBy.id (A218).
            withdrawn_at: w.withdrawnAt (C97.withdrawnAt).
            reasons: w.reasons (C97.reasons).
        """
        raise NotImplementedError

    def list_begun_versions(
        self,
        member: PersonId,
        parent: DatasetVersionId,
        retraining_request: RetrainingRequestId | None,
    ) -> list[dtos.BegunVersion]:
        """Lists the versions already begun from the parent version.

        The screen can then warn when another begun version follows the same request.

        Use-case steps: UC-08 V4.1.

        Args:
            member: A person with this identifier exists (UC-08 pre).
            parent: A dataset version with this identifier exists (UC-08 V4.1, UC-08 E8).
            retraining_request: A retraining request with this identifier exists, when one is given
                (UC-08 V4.1, UC-08 E8).

        Returns:
            Each field of the result and the data it comes from:
            author: b.author: the person who began it (A169 when saved).
            began_at: b.began_at: when the record was written.
            parent_version: b.parent (A168).
            retraining_request: b.retraining_request (A174).
            version_name: the line name and next number the begun version would take (C16.name rule,
                C75.name).
        """
        del member  # The local API offers the screen to a coordinator or a practitioner (D-190).
        line = self._versions.line_of(parent)
        first = next_number(self._versions.numbers_of(line.id))
        return [
            dtos.BegunVersion(
                author=begun.author,
                began_at=begun.began_at,
                parent_version=parent,
                retraining_request=retraining_request,
                version_name=f"{line.name}-v{first + offset}",
            )
            for offset, begun in enumerate(self._versions.begun_from(parent, retraining_request))
        ]

    def list_blocking_runs(self, member: PersonId, model: ModelId) -> set[BlockingRun]:
        """Lists the runs that still need the model's weights.

        The runs are inference runs, evaluations, training runs and configured training runs that
        take the model as base.

        Use-case steps: UC-27 E2.1.

        Args:
            member: A person with this identifier exists and holds the expert or the ML practitioner
                role (UC-27 pre).
            model: A model with this identifier exists (UC-27 E2.1).

        Returns:
            Each field of the result and the data it comes from:
            run: the id of the inference run (A18), evaluation (A19, A142) or training run (A153).
            kind: the kind of run, ConfiguredTrainingRun for a training run in state Configured.
            state: the run's state (C18.state, C17.state or C14.state).
        """
        raise NotImplementedError

    def list_category_mappings(
        self, ml_practitioner: PersonId, model: ModelId
    ) -> list[CategoryMapping]:
        """Lists the field value that each category of the model stands for.

        Use-case steps: UC-28 V4.2.

        Args:
            ml_practitioner: A person with this identifier exists and holds the ML practitioner role
                (UC-28 pre).
            model: A model with this identifier exists (UC-28 V4.2).

        Returns:
            Each field of the result and the data it comes from:
            model_category: the qualifier of A134 (the model's own category).
            mapped_value: the FieldValue that A134 maps the category to.
        """
        del ml_practitioner  # The local API offers the screen to an ML practitioner only (D-190).
        return list(mapping_lines(self._store.facts(model).mapping))

    def list_category_proposals(
        self, member: PersonId, request: DatasetRequest
    ) -> list[DatasetCategoryProposal]:
        """Lists each category of a target field with fewer training crops than the minimum.

        Each category comes with the fix that PACHA proposes: merge it into its coarser rank, drop
        it, or cap the larger categories.

        Use-case steps: UC-08 V2.1.

        Args:
            member: A person with this identifier exists (UC-08 pre).
            request: Every survey, deployment, target field, parent version, retraining request and
                left-out medium that the request names exists (UC-08 V2.1, UC-08 main.1).

        Returns:
            Each field of the result and the data it comes from:
            category: c.category: field and value of the category.
            training_crops: c.trainingCrops: crops of the stations of groups 3 to 5 (C76.group).
            proposed_action: c.proposedAction(): merge into the coarser rank, drop or cap
                (C117.action).
            coarser_category: c.coarserCategory(): the category one rank up, for a merge (UC-08
                V2.1).
            merged_with: c.mergedWith(): the categories that join it in the merge.
        """
        del member  # The local API offers the screen to a coordinator or a practitioner (D-190).
        settings = self._ports.datasets.settings()
        draft = self._checked_draw(request)
        return propose_fixes(
            category_figures(draft, settings), draft.content, settings.minimum_training_crops
        )

    def list_comparison_candidates(self, expert: PersonId) -> list[ModelOffer]:
        """Lists the Accepted models that may serve as the comparison model.

        The current species model stays out of the list.

        Use-case steps: UC-26 V2.1.

        Args:
            expert: A person with this identifier exists and holds the expert role (UC-26 pre).

        Returns:
            Each field of the result and the data it comes from:
            model: m.id.
            model_size: m.modelSize (C13.modelSize).
        """
        species = self._ports.values.species_field()
        choice = self._settings.choice_of(species)
        # The list opens the choice of the comparison model, so the slot that it shows counts as
        # seen. A comparison model that another expert sets meanwhile then refuses this expert's
        # choice (UC-26 E6).
        self._shown.note_read(expert, (SettingKind.COMPARISON_MODEL, species), choice.comparison)
        return [
            ModelOffer(model=row.model, model_size=row.model_size or "")
            for row in self._listed_models()
            if may_be_compared(self._store.facts(row.model), species, choice.current)
        ]

    def list_configuration_problems(
        self, ml_practitioner: PersonId, configuration: TrainingRunConfiguration
    ) -> list[ConfigurationProblem]:
        """Lists the problems of the configuration.

        A problem is a detector as base of a species model, an architecture PACHA does not ship, a
        setting out of range, or a changed setting that the checkpoint fixes.

        Use-case steps: UC-29 E1.1.

        Args:
            ml_practitioner: A person with this identifier exists and holds the ML practitioner role
                (UC-29 pre).
            configuration: The dataset version, every learned field, the base model and the run it
                continues all exist (UC-29 E1.1).

        Returns:
            Each field of the result and the data it comes from:
            problem: DetectorBaseForSpeciesModel when the base model is a Detector (C92) and a
                learned field is the species field (A219), ArchitectureNotShipped, SettingOutOfRange
                or CheckpointSettingChanged.
            setting: the setting that the problem concerns: DatasetVersion, LearnedFields,
                BaseModel, Architecture, ModelSize or InputSize.
        """
        raise NotImplementedError

    def list_correction_groups(
        self,
        ml_practitioner: PersonId,
        model: ModelId,
        period: Period | None,
        grouping: CorrectionGrouping,
    ) -> list[CorrectionGroup]:
        """Lists the corrections of the model grouped by survey or by deployment.

        Each group comes with its proposals, corrections and correction rate.

        Use-case steps: UC-34 V2.1.

        Args:
            ml_practitioner: A person with this identifier exists and holds the ML practitioner role
                (UC-34 pre).
            model: A model with this identifier exists (UC-34 V2.1).
            period: The contract states no precondition on this argument.
            grouping: The contract states no precondition on this argument.

        Returns:
            Each field of the result and the data it comes from:
            grouping: the parameter grouping.
            survey: the survey of the group (BC4 view), for a grouping by survey.
            deployment: the deployment of the group (BC4 view), for a grouping by deployment.
            code: the code of the survey or deployment (BC4 view).
            proposals: proposals of the model in the group (BC1 views; A17).
            corrections: answers that differ from the proposals (BC1 views).
            correction_rate: corrections divided by proposals, empty without proposals (D-844).
        """
        raise NotImplementedError

    def list_dataset_version_categories(
        self, ml_practitioner: PersonId, dataset_version: DatasetVersionId
    ) -> list[FieldValueId]:
        """Lists the categories that the dataset version carries.

        Use-case steps: UC-32 E1.1.

        Args:
            ml_practitioner: A person with this identifier exists and holds the ML practitioner role
                (UC-32 pre).
            dataset_version: A dataset version with this identifier exists (UC-32 E1.1).

        Returns:
            Each field of the result and the data it comes from:
            value: the id of each category value of the version's target fields (A171, A23).
        """
        raise NotImplementedError

    def list_dataset_versions_no_longer_in_use(
        self,
        member: PersonId,
        survey: SurveyId | None,
        period: Period | None,
        target_field: ObservationFieldId | None,
    ) -> list[DatasetVersionReport]:
        """Lists the dataset versions that no model or package uses any more.

        The versions match the survey, period and target field given, and each comes as a full
        report. Use-case steps: UC-38 V3.1.

        Args:
            member: A person with this identifier exists and holds the ML practitioner or the
                coordinator role (UC-38 pre).
            survey: A survey, when given, exists (UC-38 V3.1).
            period: The contract states no precondition on this argument.
            target_field: A target field, an observation field, when given, exists (UC-38 V3.1).

        Returns:
            Each field of the result and the data it comes from:
            version: v.id (C16).
            name: v.name (C16.name, derived: the line and the number, such as andes-2026-v2).
            hash: v.hash (C16.hash).
            line: v.line.name (C75.name, A167).
            parent: v.parent.name (A168), empty for a version drawn afresh.
            replaces_line: the earlier line that the version's line replaces, when a fresh draw of
                test stations started the line (UC-38 main.2; D-631, D-643); no attribute of the
                conceptual model holds it.
            generated_on: the date of v.savedAt (C16.savedAt).
            generated_by: the display name of v.generatedBy (A169; PeopleView of BC1, D-1038).
            generated_by_role: the role of v.generatedBy, a coordinator or an ML practitioner (A169,
                D-553; PeopleView of BC1).
            request: the retraining request that v answers (A174) with its reason, empty when none
                (D-845).
            scope: the DatasetScope of v: its A173 surveys, its A245 deployments and
                C16.scopePeriod.
            target_fields: the names of the A171 fields whose CarriedField.isTarget is true
                (FieldView of BC1).
            other_fields: the names of the A171 fields whose CarriedField.isTarget is false, listed
                as not checked (FieldView of BC1).
            evidence_level: v.evidenceLevel (C16.evidenceLevel).
            detector: the detector of the A240 detector use (C114) and its threshold.
            media_showing_people: the count of the A172 held media that show people, when
                v.peopleMediaIncluded (C16.peopleMediaIncluded), else empty.
            categories: v.categoryCounts(): examples per category from the version's answers (A23).
            stations: the A170 placements (C76.group): the station, its locality as Part 1 allows
                for the reader's role (StationView of BC4), and its part, held back, validating or
                training (D-824).
            runs: the A21 training runs of v, each with the model it made (A20, C13.name) and that
                model's state.
            evaluations: the A143 evaluations of v, each with the model it judged (A19, C13.name).
            deletable: true when no training run, evaluation or package rests on v (UC-08 V1.1;
                D-216, D-527).
            deletion_blockers: the training runs, evaluations and packages that rest on v (UC-08
                V1.1; D-527).
            labels_changed: v.labelsChangedToday (C16.labelsChangedToday, derived).
            media_moved: the A172 held media whose station differs today from the station when v was
                saved (MediaView of BC5).
            restricted_fields: the A171 fields marked restricted after v was saved, by name only to
                readers the setting admits (D-553, D-955; FieldView of BC1).
            blanked_values: v.blankedValues (C16.blankedValues, derived).
            split_notes: v.splitNotes(): notes on the split from the A170 placements, C16.testShare,
                C16.minimumHeldBackStations and C16.hasTestStations.
            changes_from_parent: v.changesFrom(v.parent): the examples per category in the parent
                against v, empty without a parent.
            no_longer_in_use: v.noLongerInUse (C16.noLongerInUse, derived; D-561).
            absent_media: the counts of the A172 held media that await a restore, were marked lost,
                wait in the bin, were erased or were retained (MediaView of BC5, UC-38 V2.1), empty
                when none is absent.
        """
        return [
            self._reports.report(found, member)
            for found in self._reports.matching(survey, period, target_field)
            if self._reads.no_longer_in_use(found)
        ]

    def list_evaluations(
        self,
        member: PersonId,
        this_computer: ComputerKeyId,
        filter: EvaluationFilter,  # noqa: A002  # pylint: disable=redefined-builtin  # The catalog fixes this operation's parameters (S1 of D-1061).
        *,
        failed_included: bool,
    ) -> list[EvaluationRow]:
        """Lists the evaluations that match the filter, with their state and verdict.

        The failed evaluations join the list when asked.

        Use-case steps: UC-39 main.1, UC-39 V3.1.

        Args:
            member: A person with this identifier exists and holds the expert or the ML practitioner
                role (UC-39 pre).
            this_computer: The computer key names this computer (UC-39 main.2, UC-39 V2.1).
            filter: The model and the dataset version of the filter, when given, exist (UC-39
                main.1).
            failed_included: The contract states no precondition on this argument.

        Returns:
            Each field of the result and the data it comes from:
            evaluation: e.id.
            model: e.model.name (A19, C13.name) with its version.
            dataset_version: e.datasetVersion.name (A143, C16.name).
            date: the date of e.ranAt (C17.ranAt).
            runs_on: the place where it runs: the computer of the member who ran it (A144), named by
                that member, or a job kit sent to an HPC (TaskView of BC7, D-1059; UC-39 main.2).
            state: e.state (C17.state).
            progress: the progress of the evaluation's task while it runs (TaskView of BC7, D-1059),
                empty otherwise.
            retry_offered: true when e.state is Interrupted (C17.state), the member holds the ML
                practitioner role and this_computer is the computer that ran it (UC-39 V2.1; D-577).
            tests_ran: e.level (C17.level) read as the tests that ran: design A alone, designs A and
                B, or both with the two stress tests (D-855).
            main_figure: e.mainFigure(): the accuracy for a species model, the animal recall per
                sequence for a detector (C17.animalRecallPerSequence), otherwise the first headline
                measure of the review.
            figures: e.stationFigures(): the main figure at the stations the model trained on
                (C17.seenAccuracy), at the validation stations of group 2 and at the unseen stations
                (C17.unseenAccuracy), with group 2 apart (D-855, D-819).
            core_score: e.coreScore (C17.coreScore, derived).
            extended_score: e.extendedScore(): the score at all held-back stations of a version that
                extends an older one (D-630).
            no_test_at_new_place: not e.datasetVersion.hasTestStations (A143, C16.hasTestStations,
                derived; D-659, D-828).
            recommended_verdict: e.recommendedVerdict (C17.recommendedVerdict, derived), empty until
                it finishes.
            expert_verdict: e.verdict.value (A145, C67.value), empty before review.
            failure: e.stopReason (C17.stopReason) of a Failed evaluation, with no figures (UC-39
                V3.2; D-216).
        """
        raise NotImplementedError

    def list_evaluations_of_model(
        self, ml_practitioner: PersonId, model: ModelId, dataset_version: DatasetVersionId
    ) -> list[EvaluationOverview]:
        """Lists the evaluations of the model on the dataset version.

        Use-case steps: UC-32 E6.1.

        Args:
            ml_practitioner: A person with this identifier exists and holds the ML practitioner role
                (UC-32 pre).
            model: A model with this identifier exists, and its weights remain (UC-32 E6.1).
            dataset_version: A dataset version with this identifier exists (UC-32 E6.1).

        Returns:
            Each field of the result and the data it comes from:
            evaluation: e.id.
            designs: e.level (C17.level) read as the designs that run.
            state: e.state (C17.state).
            verdict: e.verdict.value (A145, C67.value), empty before review.
        """
        raise NotImplementedError

    def list_existing_results(
        self, member: PersonId, request: InferenceRequest
    ) -> list[ExistingResult]:
        """Lists the sequences of the request that already hold a result of the same model.

        Use-case steps: UC-33 E4.1, UC-33 E9.1.

        Args:
            member: A person with this identifier exists and holds the ML practitioner or the
                coordinator role (UC-33 pre).
            request: Every card, deployment, survey and batch that request.scope names exists, and a
                named model exists (UC-33 E4.1, UC-33 E9.1).

        Returns:
            Each field of the result and the data it comes from:
            sequence: the id of a sequence of the scope (BC5 view).
            model: the model of the plan whose usual result the sequence holds (A15, A17).
            made_at: when the proposals were made (envelope of the proposals' records, D-580).
        """
        del member  # The enforcement point admits only the roles of UC-33 (D-190).
        return self._run_plans.existing(
            request, planned_models(self._store, self._ports.fields, request.named_model)
        )

    def list_freed_weights(self, member: PersonId) -> set[FreedWeights]:
        """Lists the weight files that the last deletion freed, with the space each freed.

        Use-case steps: UC-27 V2.2.

        Args:
            member: A person with this identifier exists (UC-27 V2.2).

        Returns:
            Each field of the result and the data it comes from:
            model: the model of the record that its file is gone.
            space_freed: the size of the file removed from the cloud store.
        """
        raise NotImplementedError

    def list_inference_runs(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # The catalog fixes this operation's parameters (S1 of D-1061).
        self,
        member: PersonId,
        this_computer: ComputerKeyId,
        covered: RunCoverage | None,
        model: ModelId | None,
        period: Period | None,
        *,
        failed_included: bool,
    ) -> list[InferenceRunRow]:
        """Lists the inference runs that match the coverage, model and period.

        Each run comes with its models, outcome and counts, and the Failed runs join the list when
        asked.

        Use-case steps: UC-40 main.1, UC-40 V1.1.

        Args:
            member: A person with this identifier exists and holds the ML practitioner or the
                coordinator role (UC-40 pre).
            this_computer: The computer key names this computer (UC-40 main.2).
            covered: The card, deployments, survey and batches of the coverage, when given, exist
                (UC-40 main.1, UC-40 V1.1).
            model: A model, when given, exists (UC-40 main.1, UC-40 V1.1).
            period: The contract states no precondition on this argument.
            failed_included: The contract states no precondition on this argument.

        Returns:
            Each field of the result and the data it comes from:
            inference_run: r.id, which retry_inference_run takes (UC-40 main.2).
            name: the card for a run PACHA made after an import, otherwise the deployments, the
                survey or the batches the person chose (A139, A137, A138, A10; CardView,
                DeploymentView, SurveyView and BatchView; UC-40 main.2, D-856).
            covers: the cards, the deployments, the survey and the batch that the run covers (A139,
                A137, A138, A10; UC-40 main.2).
            started_by: the display name of r.startedBy (A141; PeopleView of BC1), empty for the run
                PACHA made after an import, which the screen shows as started by PACHA (UC-40
                main.2, D-856).
            models: the model uses of A18 (C71): each model's name and version (C13), its role
                current or comparison (C71.role), the «sin probar» mark as it was when the run was
                made (C71.untestedWhenRun) and, for the detector, the threshold of that time
                (C71.detectionThreshold; D-965).
            made_on: the date of the start of r.period (C18.period).
            duration: the end of r.period minus its start, for a Finished run only (C18.period;
                UC-40 main.2).
            progress: the progress of a run still going, an Interrupted one included, whenever the
                Desktop shell knows it, with its estimated end when there is one (TaskView of BC7,
                D-1059; UC-40 main.2), empty otherwise.
            sequences_with_proposals: the count of distinct sequences that hold a proposal this run
                wrote (A17).
            sequences_not_used: the count of the run's sequences (A140) whose result is not used
                because an earlier result of the same model version came first (UC-40 main.2,
                D-835).
            media_not_read: r.mediaNotRead (C18.mediaNotRead).
            state: r.state (C18.state).
            failure_reason: r.stopReason (C18.stopReason) of a Failed run, «cancelada» for a
                cancelled one (UC-40 V1.2; D-215, D-216).
            retry_offered: true when r.state is Interrupted (C18.state) and this_computer is the
                computer that ran it (UC-40 main.2; D-577).
            ran_on: the name of the computer that ran the run, empty on that computer itself
                (TaskView of BC7; UC-40 main.2, D-924).
        """
        del member  # The enforcement point admits only the roles of UC-40 (D-190).
        return self._run_reports.rows(
            this_computer, covered, model, period, failed_included=failed_included
        )

    def list_learned_fields(
        self, ml_practitioner: PersonId, training_runs: set[TrainingRunId]
    ) -> list[LearnedFields]:
        """Lists the fields that each selected run learned.

        Use-case steps: UC-31 E3.1.

        Args:
            ml_practitioner: A person with this identifier exists and holds the ML practitioner role
                (UC-31 pre).
            training_runs: Every training run named exists (UC-31 E3.1).

        Returns:
            Each field of the result and the data it comes from:
            training_run: the run named.
            fields: A219 learnedFields of the run.
        """
        raise NotImplementedError

    def list_model_timings(self, expert: PersonId, models: set[ModelId]) -> set[ModelTiming]:
        """Lists the measured time of each model per thousand media on this computer.

        Use-case steps: UC-26 E4.3.

        Args:
            expert: A person with this identifier exists and holds the expert role (UC-26 pre).
            models: Every model named exists (UC-26 E4.3).

        Returns:
            Each field of the result and the data it comes from:
            model: the model named.
            minutes_per1000_media: the measurement event of time_models for the model (IFR-10;
                D-1059).
        """
        del expert  # The local API offers the screen to an expert only (D-190).
        for model in models:
            self._store.facts(model)  # P2: an unknown model answers 404.
        minutes = self._ports.timing_log.minutes_per_1000(models)
        return {
            ModelTiming(model=model, minutes_per1000_media=value)
            for model, value in minutes.items()
        }

    def list_model_uses(self, ml_practitioner: PersonId, model: ModelId) -> list[ModelUseView]:
        """Lists what keeps the model from deletion.

        The model stays for an evaluation, a run, an acceptance, its place as the current model of a
        job, a classifier that reads its boxes, or a configured training run that takes it as its
        base.

        Use-case steps: UC-28 E9.1, UC-28 E10.1, UC-29 V2.1.

        Args:
            ml_practitioner: A person with this identifier exists and holds the ML practitioner role
                (UC-28 pre).
            model: A model with this identifier exists (UC-28 E9.1, UC-28 E10.1, UC-29 V2.1).

        Returns:
            Each field of the result and the data it comes from:
            use_kind: the kind of use: A19 evaluation, A18 run, A213 acceptance, A210 job, A133
                classifier or A153 configured run.
            since: when the record of the use was made (envelope, D-580).
            other_model: the classifier that reads the detector (A133).
            training_run: the configured training run that takes the model as base (A153).
            job: the job whose current model it is (A210).
        """
        del ml_practitioner  # The local API offers the screen to an ML practitioner only (D-190).
        self._store.model(model)  # P2: a removed or unknown model has no uses to list.
        return [
            ModelUseView(
                use_kind=use.kind,
                since=use.since,
                other_model=use.other_model,
                training_run=use.training_run,
                job=use.job,
            )
            for use in self._store.model_uses(model)
        ]

    def list_pending_retraining_requests(
        self, ml_practitioner: PersonId
    ) -> list[RetrainingRequestSummary]:
        """Lists the retraining requests that wait for an answer.

        Each request comes with its state, scope entries and withdrawal.

        Use-case steps: UC-34 E2.1, UC-34 V3.1.

        Args:
            ml_practitioner: A person with this identifier exists and holds the ML practitioner role
                (UC-34 pre).

        Returns:
            Each field of the result and the data it comes from:
            request: r.id.
            state: r.state (C72.state, derived).
            made_by: r.madeBy.id (A159).
            made_at: r.madeAt (C72.madeAt).
            addressed_to: the coordinator and ML practitioner roles (D-845).
            summary_model: r.concerns.id (A161).
            model_change: the job's current model now, with who set it and when, when it differs
                from the summary's model (A210, A161).
            scopes: A162 scopes: C73 addedAt and reasons, A163 addedBy, A164 surveys, A165
                deployments, A166 targetFields, period (C73.period).
            withdrawal: the withdrawal of A225, with C100.withdrawnAt and C100.reason and its author
                (A160).
        """
        raise NotImplementedError

    def list_precision_alerts(self, expert: PersonId) -> set[PrecisionAlert]:
        """Lists the accepted categories whose precision range fell below the alert line.

        The fall follows a change of the labels.

        Use-case steps: UC-25 E5.2.

        Args:
            expert: A person with this identifier exists and holds the expert role (UC-25 pre).

        Returns:
            Each field of the result and the data it comes from:
            model: a.model.id (A213).
            category: the automated category of A135.
            low_end_before: the low end of C65.precision when accepted.
            low_end_after: the low end of the precision after the evaluation is scored again
                (D-829).
        """
        raise NotImplementedError

    def list_proposed_category_mappings(
        self, ml_practitioner: PersonId, model_to_import: ModelToImport, job: ObservationFieldId
    ) -> list[CategoryMapping]:
        """Lists the field values that PACHA proposes for each category of the model to import.

        Use-case steps: UC-28 main.1.

        Effects outside PACHA's files:
            The query reads the categories of the model from its file or its public source; it
            changes nothing (UC-28 main.1, S12 of D-1061).

        Args:
            ml_practitioner: A person with this identifier exists and holds the ML practitioner role
                (UC-28 pre).
            model_to_import: The contract states no precondition on this argument.
            job: A job, an observation field, with this identifier exists (UC-28 main.1).

        Returns:
            Each field of the result and the data it comes from:
            model_category: the category the public source or the file declares.
            mapped_value: the value of the job's field whose name matches the category (BC1 view;
                UC-28 main.1).
        """
        del ml_practitioner  # The local API offers the screen to an ML practitioner only (D-190).
        return [
            CategoryMapping(model_category=category, mapped_value=value)
            for category, value in self._closest_values(model_to_import, job)
            if value is not None
        ]

    def list_public_models(self, ml_practitioner: PersonId) -> list[ModelToImport]:
        """Lists the public models that this version of PACHA can download.

        The module's table ships with the version, so the query reaches no network. Use-case steps:
        UC-28 main.1.

        Args:
            ml_practitioner: A person with this identifier exists and holds the ML practitioner role
                (UC-28 pre).

        Returns:
            Each field of the result and the data it comes from:
            public_source: the public source that the table names (D-920); rows come by source, then
                by name, version and size.
            weights_file: None, since PACHA downloads the weights from the public source.
            model_name: the model's name in the table.
            model_version: the model's version in the table.
            model_size: the model's size in the table; each size is a model of its own (D-818).
        """
        del ml_practitioner  # The local API offers the screen to an ML practitioner only (D-190).
        return sorted(self._ports.source.public_models(), key=public_order)

    def list_recomputed_proposals(
        self, annotator: PersonId, sequence: SequenceId
    ) -> list[RecomputedProposal]:
        """Lists the proposals the model made again for the sequence.

        The detector made the proposals at the annotator's request; each comes with the threshold
        and the input that produced it. Use-case steps: UC-02 V16.2.

        Args:
            annotator: A person with this identifier exists (UC-02 pre).
            sequence: A sequence with this identifier exists (UC-02 V16.2).

        Returns:
            Each field of the result and the data it comes from:
            proposal: o.asTrackProposalView(): track, field, value, probability and models of the
                proposal (A17, A15).
            detection_threshold: r.modelUse[detector].detectionThreshold (C71.detectionThreshold).
            input: r.usesBrighterCopy (C18.usesBrighterCopy): BrighterCopy when true, AsTaken
                otherwise.
        """
        return self._run_reports.recomputed(annotator, sequence)

    def list_registered_models(self, member: PersonId) -> list[RegisteredModelRow]:
        """Lists every model of the organisation, so that the actor selects one.

        Each model comes in any state, with its kind, jobs, origin and weights, and a model whose
        weights were retired keeps its row. Use-case steps: UC-27 main.1, UC-28 V1.1, UC-28 V4.1.

        Args:
            member: A person with this identifier exists and holds the expert or ML practitioner
                role (UC-27 pre, UC-28 pre).

        Returns:
            Each field of the result and the data it comes from:
            model: m.id; rows come Current first, then Accepted, Registered, Superseded and
                Rejected, and by name, version and size within a state, compared without case and
                accents; a model without a size comes before the sizes of its name and version
                (D-818).
            model_name: m.name (C13.name).
            model_version: m.version (C13.version).
            model_size: m.modelSize (C13.modelSize; D-818).
            model_kind: the class of m, Detector or Classifier (G5).
            jobs: the ids of m.jobs, the fields that its categories map to (A132, derived; D-852).
            state: m.state (C13.state, derived), as get_model_summary gives it.
            public_source: m.publicSource (C13.publicSource); None for a model from a file or
                trained here.
            trained_here: true when a training run of PACHA produced m (A20).
            dataset_version_name: the name of that run's dataset version (A21, C16.name); None for
                an imported model.
            weights_retired: m.weightsRetired (C13.weightsRetired; D-853).
            untested: m.untested (C13.untested, derived; D-851).
            local_use_only: m.localUseOnly (C13.localUseOnly; D-849).
        """
        del member  # The local API offers the screen to an expert or a practitioner (D-190).
        return self._listed_models()

    def list_retired_values_proposed(self, expert: PersonId, model: ModelId) -> set[FieldValueId]:
        """Lists the retired field values that the model's categories still propose.

        Use-case steps: UC-26 E3.1.

        Args:
            expert: A person with this identifier exists and holds the expert role (UC-26 pre).
            model: A model with this identifier exists (UC-26 E3.1).

        Returns:
            Each field of the result and the data it comes from:
            value: v.id of a value of A134 mappedValue whose FieldValue is retired (UC-43).
        """
        del expert  # The local API offers the screen to an expert only (D-190).
        facts = self._store.facts(model)
        return self._ports.retired_values.retired_among(set(facts.mapping.values()))

    def list_reviewed_evaluations(
        self, expert: PersonId, model: ModelId
    ) -> list[ReviewedEvaluationLine]:
        """Lists the evaluations of the model that carry a verdict.

        Each evaluation comes with its dataset version, verdict, recommended verdict and test
        stations.

        Use-case steps: UC-25 V3.1.

        Args:
            expert: A person with this identifier exists and holds the expert role (UC-25 pre).
            model: A model with this identifier exists (UC-25 V3.1).

        Returns:
            Each field of the result and the data it comes from:
            evaluation: e.id (A19).
            dataset_version: e.datasetVersion.id (A143).
            verdict: e.verdict.value (A145, C67.value).
            recommended: e.recommendedVerdict (C17, derived).
            test_stations: A170 placements of group 1 (C76.group).
        """
        raise NotImplementedError

    def list_runs_by_dataset_version(
        self, ml_practitioner: PersonId, training_runs: set[TrainingRunId]
    ) -> list[RunsOfVersion]:
        """Groups the selected runs by the dataset version they trained on.

        Use-case steps: UC-31 E2.1.

        Args:
            ml_practitioner: A person with this identifier exists and holds the ML practitioner role
                (UC-31 pre).
            training_runs: Every training run named exists (UC-31 E2.1).

        Returns:
            Each field of the result and the data it comes from:
            dataset_version: the version of A21 datasetVersion.
            runs: the selected runs that trained on it (A21).
        """
        raise NotImplementedError

    def list_runs_without_validation(
        self, ml_practitioner: PersonId, training_runs: set[TrainingRunId]
    ) -> list[TrainingRunId]:
        """Lists the selected runs that trained with no validation stations.

        Use-case steps: UC-31 E4.1.

        Args:
            ml_practitioner: A person with this identifier exists and holds the ML practitioner role
                (UC-31 pre).
            training_runs: Every training run named exists (UC-31 E4.1).

        Returns:
            Each field of the result and the data it comes from:
            value: the run whose C14.noValidation is true (derived: its version has no test
                stations).
        """
        raise NotImplementedError

    def list_species_minimums(self, expert: PersonId) -> set[SpeciesMinimumInForce]:
        """Lists the species minimums of test tracks in force.

        Each minimum comes with the value it replaces, its signer and the default.

        Use-case steps: UC-25 V6.2, UC-25 V6.1.

        Args:
            expert: A person with this identifier exists and holds the expert role (UC-25 pre).

        Returns:
            Each field of the result and the data it comes from:
            species: t.species.id (A224).
            minimum: t.line (C70.line).
            replaces: t.replaces.line (A222).
            signed_by: t.signedBy.id (A223).
            signed_at: t.signedAt (C70.signedAt).
            default: the organisation's default minimum for the F1 test.
        """
        raise NotImplementedError

    def list_species_models_not_evaluated_on(
        self, expert: PersonId, detector: DetectorId
    ) -> set[ModelId]:
        """Lists the species models that no evaluation has used with the detector.

        Use-case steps: UC-26 E5.1.

        Args:
            expert: A person with this identifier exists and holds the expert role (UC-26 pre).
            detector: A detector with this identifier exists (UC-26 E5.1).

        Returns:
            Each field of the result and the data it comes from:
            value: c.id of a species model with no evaluation that has the detector in use (A244
                detectorInUse).
        """
        del expert  # The local API offers the screen to an expert only (D-190).
        self._require_detector(detector)
        current = self._choice_in_use(self._ports.values.species_field()).current
        if current is None or self._settings.evaluated_on(current, ModelId(detector)):
            return set()
        return {current}

    def list_species_models_reading_boxes(
        self, member: PersonId, detector: DetectorId
    ) -> set[ModelId]:
        """Lists the species models that read the boxes of the detector.

        Use-case steps: UC-27 E6.1.

        Args:
            member: A person with this identifier exists and holds the expert or the ML practitioner
                role (UC-27 pre).
            detector: A detector with this identifier exists (UC-27 E6.1).

        Returns:
            Each field of the result and the data it comes from:
            value: c.id of a classifier that reads the detector (A133).
        """
        raise NotImplementedError

    def list_stations_not_unseen(
        self, ml_practitioner: PersonId, model: ModelId, dataset_version: DatasetVersionId
    ) -> list[SeenStation]:
        """Lists the test stations that the model saw during training.

        Each station comes with the reason and the model of the chain that saw it.

        Use-case steps: UC-32 E7.1, UC-32 E14.1.

        Args:
            ml_practitioner: A person with this identifier exists and holds the ML practitioner role
                (UC-32 pre).
            model: A model with this identifier exists, and its weights remain (UC-32 E7.1, UC-32
                E14.1).
            dataset_version: A dataset version with this identifier exists (UC-32 E7.1, UC-32
                E14.1).

        Returns:
            Each field of the result and the data it comes from:
            station: a held-back station of the version (A170, C76.group).
            reason: TrainedOn, ChoseEpochOn or MayHaveSeen, from the runs that made the model and
                its bases (A20, A153, A212; D-479).
            model: the model of the chain of bases that saw the station (A153).
        """
        raise NotImplementedError

    def list_training_runs(
        self, ml_practitioner: PersonId, states: set[TrainingRunState]
    ) -> list[TrainingRunSummary]:
        """Lists the training runs that are in one of the given states, each as a summary.

        Use-case steps: UC-29 V5.4, UC-30 main.1, UC-30 V4.1, UC-31 main.1.

        Args:
            ml_practitioner: A person with this identifier exists and holds the ML practitioner role
                (UC-29 pre).
            states: The contract states no precondition on this argument.

        Returns:
            Each field of the result and the data it comes from:
            training_run: r.id.
            dataset_version: r.datasetVersion.id (A21).
            state: r.state (C14.state).
            started_by: r.startedBy.id (A26).
            hardware: the hardware of the run's task (BC7 view, D-1059).
            computer: the computer that runs it (BC7 view, S12 Computer; D-924).
            queued_behind: the task before it in the queue of heavy tasks (BC7 view, D-1059).
            stop_reason: r.stopReason (C14.stopReason) read as a StopReason, which adds
                WeightsDeleted, ResultsFailChecksums, NoRoomInLocalStore, CannotContinue and
                TrainingPackNotDownloaded to the catalog's nine values (UC-33 E12, E13; UC-29 E6;
                UC-32 E3; UC-33 E3; D-1096; C8 of D-1066, enumerations for fixed lists).
            checkpoint_epoch: the number of the last epoch of A155 epochs (C66.number).
            checkpoint_kept_until: r.checkpointKeptUntil (C14.checkpointKeptUntil).
        """
        raise NotImplementedError

    def list_unfinished_runs(
        self, ml_practitioner: PersonId, training_runs: set[TrainingRunId]
    ) -> list[UnfinishedRun]:
        """Lists the selected runs that have not finished.

        Use-case steps: UC-31 E1.1.

        Args:
            ml_practitioner: A person with this identifier exists and holds the ML practitioner role
                (UC-31 pre).
            training_runs: Every training run named exists (UC-31 E1.1).

        Returns:
            Each field of the result and the data it comes from:
            training_run: the run named.
            state: its state (C14.state).
        """
        raise NotImplementedError

    def list_unmatched_categories(
        self, ml_practitioner: PersonId, model_to_import: ModelToImport, job: ObservationFieldId
    ) -> list[str]:
        """Lists the categories of the model that match no value of the job.

        Use-case steps: UC-28 E5.1.

        Effects outside PACHA's files:
            The query reads the categories of the model from its file or its public source; it
            changes nothing (UC-28 E5.1, S12 of D-1061).

        Args:
            ml_practitioner: A person with this identifier exists and holds the ML practitioner role
                (UC-28 pre).
            model_to_import: The contract states no precondition on this argument.
            job: A job, an observation field, with this identifier exists (UC-28 E5.1).

        Returns:
            Each field of the result and the data it comes from:
            value: a category the public source or the file declares that no value of the job's
                field matches.
        """
        del ml_practitioner  # The local API offers the screen to an ML practitioner only (D-190).
        return [
            category
            for category, value in self._closest_values(model_to_import, job)
            if value is None
        ]

    def list_unnamed_categories(
        self, ml_practitioner: PersonId, model: ModelId, dataset_version: DatasetVersionId
    ) -> list[FieldValueId]:
        """Lists the categories of the dataset version that the model does not name.

        Use-case steps: UC-32 V4.2.

        Args:
            ml_practitioner: A person with this identifier exists and holds the ML practitioner role
                (UC-32 pre).
            model: A model with this identifier exists, and its weights remain (UC-32 V4.2).
            dataset_version: A dataset version with this identifier exists (UC-32 V4.2).

        Returns:
            Each field of the result and the data it comes from:
            value: the id of a category of the version that no A134 mapping of the model names.
        """
        raise NotImplementedError

    def list_validation_failures(
        self, ml_practitioner: PersonId, declaration: ModelImportDeclaration
    ) -> list[ValidationFailure]:
        """Lists the checks that the declared model fails.

        A check fails on a file that PACHA cannot run, or on a category without a mapped value.

        Use-case steps: UC-28 E1.1.

        Effects outside PACHA's files:
            The query asks the model source whether the model file runs; it changes nothing (UC-28
            E1.1, S12 of D-1061).

        Args:
            ml_practitioner: A person with this identifier exists and holds the ML practitioner role
                (UC-28 pre).
            declaration: The job, the detector of a classifier, every mapped value, the declared
                dataset version and its stations all exist (UC-28 E1.1, UC-28 main.1).

        Returns:
            Each field of the result and the data it comes from:
            reason: NotRunnableModel when the file does not open as a model, CategoryUnmapped for a
                category without a mapped value.
            model_category: the category without a mapped value, empty for NotRunnableModel.
        """
        del ml_practitioner  # The local API offers the screen to an ML practitioner only (D-190).
        self._require_job(declaration.job)
        if declaration.detector is not None:
            self._require_detector(declaration.detector)
        to_import = declaration.model_to_import
        runnable = self._ports.source.check_runnable(to_import)
        return validation_failures(
            runnable=runnable,
            categories=self._ports.source.categories_of(to_import) if runnable else (),
            mapping=declaration.mapping,
        )

    def list_values_not_named(
        self, expert: PersonId, job: ObservationFieldId, model: ModelId
    ) -> set[FieldValueId]:
        """Lists the field values that the model's categories do not name.

        The expert thus sees what would stop being proposed.

        Use-case steps: UC-26 main.3, UC-26 V1.1.

        Args:
            expert: A person with this identifier exists and holds the expert role (UC-26 pre).
            job: A job, an observation field, with this identifier exists (UC-26 main.3, UC-26
                V1.1).
            model: A model with this identifier exists (UC-26 main.3, UC-26 V1.1).

        Returns:
            Each field of the result and the data it comes from:
            value: v.id of a value that the job's current model proposes (A134) and the selected
                model does not.
        """
        del expert  # The local API offers the screen to an expert only (D-190).
        self._require_job(job)
        selected = self._store.facts(model)
        current = self._choice_in_use(job).current
        if current is None:
            return set()
        proposed = self._store.facts(current).mapping.values()
        return set(proposed) - set(selected.mapping.values())

    def post_choice_notice(self, expert: PersonId, job: ObservationFieldId) -> None:
        """Posts the notice that the expert is choosing the model of the job.

        Another expert who opens the job reads her name and the time she started.

        The notice blocks nothing. Use-case steps: UC-26 main.1.

        Postconditions:
            Q1: A choice notice exists for the job, naming the expert and the time.

        Arrival:
            The notice reaches other computers when the shared folder carries it; it never blocks a
            choice (D-488; D-832; D-841).

        Records:
            ChoiceNotice (D-265, D-580, D-488).

        Args:
            expert: A person with this identifier exists and holds the expert role (UC-26 pre).
            job: A job, an observation field, with this identifier exists (UC-26 main.1).
        """
        self._require_job(job)
        body = ChoiceNoticeBody(
            id=uuid.uuid4(), expert=expert, job=job, since=self._ports.clock.now()
        )
        self._ports.outbox.append(
            self._record(expert, RecordType.CHOICE_NOTICE, body.model_dump(mode="json"))
        )
        self._show_settings(expert, job)

    def post_decision_notice(self, expert: PersonId, model: ModelId) -> None:
        """Posts the notice that the expert is deciding on the model.

        Another expert who opens the model reads her name and the time she started.

        The notice blocks nothing. Use-case steps: UC-25 main.1, UC-25 V8.1, UC-25 V3.2.

        Postconditions:
            Q1: A decision notice exists for the model, naming the expert and the time.

        Arrival:
            The notice reaches other computers when the shared folder carries it; it never blocks a
            decision (D-488; D-832; D-841).

        Records:
            DecisionNotice (D-265, D-580, D-488).

        Args:
            expert: A person with this identifier exists and holds the expert role (UC-25 pre).
            model: A model with this identifier exists (UC-25 main.1, UC-25 pre).
        """
        raise NotImplementedError

    def post_review_notice(self, expert: PersonId, evaluation: EvaluationId) -> None:
        """Posts the notice that the expert is reviewing the evaluation.

        Another expert who opens the evaluation reads her name and the time she started.

        The notice blocks nothing. Use-case steps: UC-24 main.1.

        Postconditions:
            Q1: A review notice exists for the evaluation, naming the expert and the time.

        Arrival:
            The notice reaches other computers when the shared folder carries it; it never blocks a
            verdict (D-488; D-832; D-841).

        Records:
            ReviewNotice (D-265, D-580, D-488).

        Args:
            expert: A person with this identifier exists and holds the expert role (UC-24 pre).
            evaluation: An evaluation with this identifier exists (UC-24 main.1, UC-24 pre).
        """
        raise NotImplementedError

    def queue_training_run(
        self, ml_practitioner: PersonId, configuration: TrainingRunConfiguration
    ) -> None:
        """Queues a training run until the hardware is free.

        Use-case steps: UC-29 E2.2.

        Preconditions:
            P3: The configuration is valid: a detector is no base of a species model, PACHA ships
                the architecture, every setting is in range, and a continued run changes no setting
                its checkpoint fixes (UC-29 E1, I-77).
            P4: Every medium the run reads is on this computer and verified, and the local store has
                room for the media still to receive and for the checkpoint (UC-29 E5, UC-29 E6,
                UC-29 E11, UC-29 E21).

        Postconditions:
            Q1: A new training run exists.
            Q2: The run keeps the most epochs it may train.
            Q3: The run keeps its learning rate.
            Q4: The run keeps the size of its base model, or the size chosen for a run from scratch.
            Q5: The run keeps its input size.
            Q6: The run keeps its training batch size.
            Q7: The run keeps the seed of its random draws.
            Q8: The run keeps the rule that draws its training tracks.
            Q9: If configuration.patience <> 10: the run keeps its patience.
            Q10: If configuration.base_model->isEmpty() (I-77): a run from scratch keeps its
                architecture.
            Q11: The run names the dataset version it trains on.
            Q12: The run names the person who started it.
            Q13: The run names the fields the model will learn.
            Q14: The run names the tracks of the version's training stations that it trains on.
            Q15: If configuration.base_model->notEmpty() (I-77): the run names its base model.
            Q16: If the run continues another: the run names the run it continues.
            Q17: The run is Queued.

        Arrival:
            The run record is an act judged on arrival like every other (D-370). The run starts by
            itself when the task before it ends, while PACHA is open (UC-29 E2.3; D-572; D-826).

        Records:
            TrainingRun (D-265, D-580).

        Args:
            ml_practitioner: A person with this identifier exists and holds the ML practitioner role
                (UC-29 pre).
            configuration: The dataset version, every learned field, the base model and the run it
                continues all exist (UC-29 E2.2).
        """
        raise NotImplementedError

    def recompute_proposals(
        self, annotator: PersonId, sequence: SequenceId, settings: RecomputeSettings
    ) -> None:
        """Asks the model to propose again for the sequence.

        The new proposal uses a lower detection threshold or a brighter copy of the media.

        The detector proposes again, with either setting or both, and the species model, the models
        of turned-on fields and the comparison model name the animals in its new boxes (UC-33 V1).
        The run serves the annotator alone. The run is a quick request, which the worker takes ahead
        of a long run, so it never waits Queued (S7 of D-1061; the contract's wording that it waits
        gives way to S7). The threshold of the run is the one she gave, else the detector's own
        (D-965). Use-case steps: UC-02 V16.1.

        Preconditions:
            P3: She holds an assignment, Issued or Being worked, on a batch that holds the sequence
                (UC-02 pre).

        Postconditions:
            Q1: A new inference run exists for the recompute.
            Q2: The run names the annotator who asked for it.
            Q3: The run uses the current detector, through a ModelUse that keeps its role, whether
                it was untested and the threshold of this recompute, and the classifiers that the
                plan of a run lists (UC-33 main.2).
            Q4: The run is marked as not using the usual settings, so everyone else and every figure
                keep the usual result.
            Q5: If settings.brighter_copy: the run reads the brighter copy of the media.

        Effects outside PACHA's files:
            When no run holds the hardware, the core sends a job sheet for the recompute to the
            models worker; otherwise the run waits Queued (UC-02 V16.2, D-835, D-255, D-1058).

        Arrival:
            The run record is an act judged on arrival like every other (D-370).

        Records:
            InferenceRun (D-265, D-580).

        Args:
            annotator: A person with this identifier exists (UC-02 pre).
            sequence: A sequence with this identifier exists (UC-02 V16.1).
            settings: The contract states no precondition on this argument.
        """
        detector, sequences = self._recompute_parts(sequence)
        # The threshold of the recompute is the one she gave, else the detector's own (D-965).
        threshold = (
            detector.detection_threshold
            if settings.detection_threshold is None
            else settings.detection_threshold
        )
        classifiers = (
            dataclasses.replace(use, sequences=tuple(sequences))
            for use in planned_models(self._store, self._ports.fields, None)
            if not use.detector
        )
        self._ports.runs.start(
            RunOrder(
                author=annotator,
                started_by=annotator,
                models=(
                    OrderedModel(
                        model=detector.id,
                        role=ModelUseRole.CURRENT,
                        untested=detector.untested,
                        detection_threshold=threshold,
                        detector=True,
                        sequences=tuple(sequences),
                    ),
                    *classifiers,
                ),
                recompute=True,
                brighter_copy=settings.brighter_copy,
            )
        )

    def _recompute_parts(self, sequence: SequenceId) -> tuple[ModelFacts, list[SequenceId]]:
        """Read the current detector and the sequence whose media this computer holds.

        She asks from the sequence that she annotates (P2 of recompute_proposals), so its media
        is on this computer, and the detector to run again is the current one (D-127). The
        contract names no exception for a store that lacks either, so the local API answers it
        with 404, as for a sequence that names nothing.

        Args:
            sequence: The sequence that she annotates.

        Returns:
            The current detector, and the sequence in the list that a run order takes.

        Raises:
            UnknownIdentifierError: When no detector is current, or when no medium of the
                sequence is on this computer.
        """
        detector = self._store.current_detector()
        if detector is None:
            message = "a recompute needs a current detector (D-127)"
            raise UnknownIdentifierError(message)
        sequences = self._ports.runs.readable([sequence])
        if not sequences:
            message = f"no medium of sequence {sequence} is on this computer"
            raise UnknownIdentifierError(message)
        return detector, sequences

    def record_hpc_evaluation(
        self,
        ml_practitioner: PersonId,
        model: ModelId,
        dataset_version: DatasetVersionId,
        level: EvaluationLevel | None,
    ) -> None:
        """Records an evaluation that will run on a high-performance computer (HPC).

        Use-case steps: UC-32 V3.1.

        Preconditions:
            P4: The model shares at least one category with the dataset version (UC-32 E1, UC-32
                V3.1).
            P5: PACHA does not refuse the kit: her account opens neither the coordinators' folder
                nor the third folder, and the model is not for local use only (UC-32 V3.1, UC-32
                V3.2, UC-33 E11).

        Postconditions:
            Q1: A new evaluation exists.
            Q2: The evaluation records when it was started.
            Q3: If a level is given: the evaluation records how far it goes.
            Q4: If the model is a detector: a detector's evaluation keeps the threshold it ran at.
            Q5: The evaluation is out on an HPC.
            Q6: The evaluation names its model.
            Q7: The evaluation names the dataset version.
            Q8: The evaluation names the person who started it.
            Q9: If a model is in use for the job and it is not this model: the evaluation names the
                model in use that it compares with.
            Q10: If the model is a classifier: a classifier's evaluation names the detector whose
                boxes it reads.

        Effects outside PACHA's files:
            The core writes the job kit, a script for the HPC's job queue, and shows it to her; no
            job sheet goes to the worker on this computer (UC-32 V3.2, D-477, D-1058).

        Arrival:
            The evaluation is recorded and signed by her before the kit leaves; when the figures
            arrive, PACHA matches them by identifier and checks their checksums (UC-32 V3.3; D-477;
            D-479).

        Records:
            Evaluation (D-265, D-580, D-477).

        Args:
            ml_practitioner: A person with this identifier exists and holds the ML practitioner role
                (UC-32 pre).
            model: A model with this identifier exists, and its weights remain (UC-32 V3.1).
            dataset_version: A dataset version with this identifier exists (UC-32 V3.1).
            level: The contract states no precondition on this argument.
        """
        raise NotImplementedError

    def record_hpc_inference_run(self, member: PersonId, request: InferenceRequest) -> None:
        """Records an inference run that will run on a high-performance computer (HPC).

        The job kit leaves only after this record. Use-case steps: UC-33 V6.1.

        Preconditions:
            P4: Without a named model, each job of the plan has a current model (UC-33 pre).
            P5: The plan holds a sequence that lacks the usual result of a model of the run, and a
                medium PACHA can read (UC-33 E7, UC-33 E9).
            P6: PACHA does not refuse the kit: her account opens neither the coordinators' folder
                nor the third folder, and no model of the plan is for local use only (UC-33 V6.1,
                UC-33 V6.2, UC-33 E11).

        Postconditions:
            Q1: One new inference run exists for each planned run.
            Q2: Each run names the person who started it.
            Q3: Each run uses each model of its plan, through a ModelUse that keeps the model's
                role, whether it was untested, and a detector's threshold at the start.
            Q4: If the scope names batches (UC-33 V2): a run planned for a batch names that batch.
            Q5: If the scope names no batch: a run without a batch names the cards, deployments or
                survey she chose.
            Q6: Each run is out on an HPC.

        Effects outside PACHA's files:
            The core writes the job kit, a script for the HPC's job queue that runs PACHA's own
            worker, and shows it to her; no job sheet goes to the worker on this computer (UC-33
            V6.2, UC-33 V6.3, D-477, D-1058).

        Arrival:
            The run is recorded and signed by her before the kit leaves; when the results arrive,
            the computer that signed the run matches them by identifier and checks their checksums
            (UC-33 V6.3; D-477; D-479).

        Records:
            InferenceRun (D-265, D-580, D-477).

        Args:
            member: A person with this identifier exists and holds the ML practitioner or the
                coordinator role (UC-33 pre).
            request: Every card, deployment, survey and batch that request.scope names exists (UC-33
                pre, UC-33 main.1). A named model, when given, is Accepted, or Superseded with its
                weights not retired (UC-33 pre, UC-33 V1.1).

        Raises:
            ModelWeightsDeleted: A model of the plan has its weights retired (UC-33 E12, UC-27).
        """
        raise NotImplementedError

    def record_hpc_training_run(
        self, ml_practitioner: PersonId, configuration: TrainingRunConfiguration
    ) -> None:
        """Records a training run that will run on a high-performance computer (HPC).

        Use-case steps: UC-29 V6.1.

        Preconditions:
            P3: The configuration is valid: a detector is no base of a species model, PACHA ships
                the architecture, every setting is in range, and a continued run changes no setting
                its checkpoint fixes (UC-29 E1, I-77).
            P4: PACHA does not refuse the kit: her account opens neither the coordinators' folder
                nor the third folder, and the base model is not for local use only (UC-29 V6.1,
                UC-29 V6.2, UC-33 E11).

        Postconditions:
            Q1: A new training run exists.
            Q2: The run keeps the most epochs it may train.
            Q3: The run keeps its learning rate.
            Q4: The run keeps the size of its base model, or the size chosen for a run from scratch.
            Q5: The run keeps its input size.
            Q6: The run keeps its training batch size.
            Q7: The run keeps the seed of its random draws.
            Q8: The run keeps the rule that draws its training tracks.
            Q9: If configuration.patience <> 10: the run keeps its patience.
            Q10: If configuration.base_model->isEmpty() (I-77): a run from scratch keeps its
                architecture.
            Q11: The run names the dataset version it trains on.
            Q12: The run names the person who started it.
            Q13: The run names the fields the model will learn.
            Q14: The run names the tracks of the version's training stations that it trains on.
            Q15: If configuration.base_model->notEmpty() (I-77): the run names its base model.
            Q16: If the run continues another: the run names the run it continues.
            Q17: The run is Running.
            Q18: If the run starts now: the run's period opens now and stays open while it runs.

        Effects outside PACHA's files:
            The core writes the job kit, a script for the HPC's job queue that runs PACHA's own
            worker, and shows it to her; no job sheet goes to the worker on this computer (UC-29
            V6.2, UC-29 V6.3, D-477, D-1058).

        Arrival:
            The run is recorded before the job kit leaves and signed by her; when the model arrives,
            the computer that signed the run matches it by identifier and checks its checksums
            (UC-29 V6.4; D-477; D-479).

        Records:
            TrainingRun (D-265, D-580, D-477).

        Args:
            ml_practitioner: A person with this identifier exists and holds the ML practitioner role
                (UC-29 pre).
            configuration: The dataset version, every learned field, the base model and the run it
                continues all exist (UC-29 V6.1).
        """
        raise NotImplementedError

    def record_verdict(
        self, expert: PersonId, evaluation: EvaluationId, verdict: VerdictValue, reasons: str
    ) -> None:
        """Creates the verdict on the evaluation, worth accepting or not, with the reasons.

        The expert signs and dates the verdict. Use-case steps: UC-24 main.3.

        Postconditions:
            Q1: A new verdict exists.
            Q2: The verdict is worth accepting or not worth accepting.
            Q3: The verdict keeps her reasons.
            Q4: The verdict records when she gave it.
            Q5: The verdict belongs to the evaluation.
            Q6: The verdict names the expert who gave it.

        Arrival:
            The first verdict to reach the cloud store stays; a later one stays only in the history,
            marked not counted, and no coordinator can count it (UC-24 E3.1; UC-24 E4.1; D-370;
            D-989).

        Records:
            Verdict (D-265, D-580).

        Args:
            expert: A person with this identifier exists and holds the expert role (UC-24 pre).
            evaluation: An evaluation with this identifier exists (UC-24 main.3, UC-24 pre).
            verdict: The contract states no precondition on this argument.
            reasons: The contract states no precondition on this argument.

        Raises:
            EvaluationAlreadyReviewed: Another expert's verdict on the evaluation reached the cloud
                store first (UC-24 E3, D-370, D-989).
            EvaluationDeleted: The practitioner deleted the evaluation while she read it (UC-24 E4,
                UC-32 V1).
        """
        raise NotImplementedError

    def reject_model(self, expert: PersonId, model: ModelId, reasons: str) -> None:
        """Creates the rejection of the model, with the reasons.

        The model's record stays, and its weights may be deleted. Use-case steps: UC-25 V1.1.

        Preconditions:
            P3: The model is Registered (UC-25 pre, UC-25 V1.1).

        Postconditions:
            Q1: A new rejection exists.
            Q2: The rejection records when it was made.
            Q3: The rejection keeps her reasons.
            Q4: The rejection names its model.
            Q5: The rejection names the expert who made it.

        Arrival:
            The first decision on the model to reach the cloud store stays (UC-25 E3.1; D-370).

        Records:
            Rejection (D-265, D-580).

        Args:
            expert: A person with this identifier exists and holds the expert role (UC-25 pre).
            model: A model with this identifier exists (UC-25 V1.1).
            reasons: The contract states no precondition on this argument.

        Raises:
            ModelAlreadyDecided: Another expert's decision on the model reached the cloud store
                first (UC-25 E3, D-841, D-370).
        """
        raise NotImplementedError

    def restart_evaluation_training(
        self,
        ml_practitioner: PersonId,
        evaluation: EvaluationId,
        own_run: TrainingRunId,
        batch_size: int,
    ) -> None:
        """Restarts the training run of the evaluation with a smaller batch size.

        The evaluation records that batch size with its figures.

        Use-case steps: UC-32 E13.2.

        Preconditions:
            P4: The batch size is smaller than the one that ran out of memory (UC-32 E13.1, UC-32
                E13.2).

        Postconditions:
            Q1: The training of the evaluation takes the smaller batch size.
            Q2: The training runs again.

        Effects outside PACHA's files:
            The core sends a job sheet for the training to the models worker (UC-32 E13.2, D-1058).

        Arrival:
            The evaluation trains that model again with the smaller batch size and nothing recorded
            earlier is recorded again (UC-32 E13.3).

        Records:
            TrainingRun state change (D-265, D-580).

        Args:
            ml_practitioner: A person with this identifier exists and holds the ML practitioner role
                (UC-32 pre).
            evaluation: An evaluation with this identifier exists (UC-32 E13.2).
            own_run: A training run with this identifier exists, and it belongs to the evaluation
                (UC-32 E13.2, A152).
            batch_size: The contract states no precondition on this argument.
        """
        raise NotImplementedError

    def retry_evaluation(
        self, ml_practitioner: PersonId, this_computer: ComputerKeyId, evaluation: EvaluationId
    ) -> None:
        """Continues an Interrupted evaluation from the last photo scored.

        Use-case steps: UC-32 E12.2, UC-39 V2.1.

        Preconditions:
            P4: The evaluation is Interrupted (UC-32 E12.1, UC-32 E12.2).

        Postconditions:
            Q1: The evaluation is Running again from the last photo scored.
            Q2: The reason of the earlier stop is cleared.

        Effects outside PACHA's files:
            The core sends a job sheet that names the last photo scored to the models worker (UC-32
            E12.2, D-828, D-577, D-1058).

        Arrival:
            The evaluation continues as recorded and nothing is recorded again (UC-32 E12.3; D-925).

        Records:
            Evaluation state change (D-265, D-580).

        Args:
            ml_practitioner: A person with this identifier exists and holds the ML practitioner role
                (UC-32 pre).
            this_computer: The computer key names this computer (UC-32 E12.2).
            evaluation: An evaluation with this identifier exists (UC-32 E12.2, UC-39 V2.1).
        """
        raise NotImplementedError

    def retry_inference_run(self, member: PersonId, inference_run: InferenceRunId) -> None:
        """Continues an Interrupted inference run from the last sequence it finished.

        The core gives the retried run back the boxes of the media that its journal holds, and the
        worker scores the media after the last of them (D-577). A retried run that finds another
        run holding the hardware waits Queued behind it (D-255).

        Use-case steps: UC-33 E10.2.

        Preconditions:
            P3: The run is Interrupted (UC-33 E10.1, UC-33 E10.2).

        Postconditions:
            Q1: The run is Running again from the last sequence it finished.
            Q2: The reason of the earlier stop is cleared.

        Effects outside PACHA's files:
            The core sends a job sheet that names the last sequence finished to the models worker
            and starts the worker (UC-33 E10.2, D-577, D-1058).

        Arrival:
            The run is an act judged on arrival like every other (D-370).

        Records:
            InferenceRun state change (D-265, D-580).

        Args:
            member: A person with this identifier exists and holds the ML practitioner or the
                coordinator role (UC-33 pre).
            inference_run: An inference run with this identifier exists (UC-33 E10.2).

        Raises:
            ValueError: The run is not Interrupted, which breaks P3 (UC-33 E10.1).
        """
        state = self._store.run_state(inference_run)
        if state is not InferenceRunState.INTERRUPTED:
            message = f"only an Interrupted run continues, and run {inference_run} is {state.value}"
            raise ValueError(message)
        self._ports.runs.retry(inference_run, member)

    def retry_training_run(self, ml_practitioner: PersonId, training_run: TrainingRunId) -> None:
        """Continues an Interrupted training run from its last good checkpoint.

        The run keeps the same settings.

        Use-case steps: UC-29 E3.2, UC-29 E19.2.

        Preconditions:
            P3: The run is Interrupted and this computer holds its checkpoint (UC-29 E3.2).

        Postconditions:
            Q1: The run is Running again from its last good checkpoint.
            Q2: The reason of the earlier stop is cleared.

        Effects outside PACHA's files:
            The core sends a job sheet that names the checkpoint to the models worker and starts the
            worker (UC-29 E3.2, D-577, D-1058).

        Arrival:
            When a queued run starts by itself, or she retries a run, PACHA first checks the
            version's media again (UC-29 main.4; E3.3).

        Records:
            TrainingRun state change (D-265, D-580).

        Args:
            ml_practitioner: A person with this identifier exists and holds the ML practitioner role
                (UC-29 pre).
            training_run: A training run with this identifier exists (UC-29 E3.2, UC-29 E19.2).

        Raises:
            CheckpointUnreadable: The checkpoint of the run is damaged or unreadable (UC-29 E3.3,
                UC-29 E18).
        """
        raise NotImplementedError

    def set_acceptance_targets(self, coordinator: PersonId, targets: set[TargetSetting]) -> None:
        """Creates a new version of the acceptance targets.

        Use-case steps: UC-25 V5.1.

        Preconditions:
            P2: No target is the ghosts target or the minimum of test tracks for F1, which a
                coordinator does not set here (UC-25 V5.1, UC-25 V6.1, D-474, the catalog's
                set_acceptance_targets).

        Postconditions:
            Q1: One new acceptance target version exists for each target she changed.
            Q2: The version names its kind.
            Q3: The version keeps the new line.
            Q4: The version records when she signed it.
            Q5: The version belongs to the organisation.
            Q6: The version names the coordinator who signed it.
            Q7: If a version of the kind was in force: the version replaces the version of the same
                kind in force.

        Arrival:
            Evaluations already run keep the targets they were judged on, and an acceptance records
            the targets in force when it is made (UC-25 V5.3).

        Records:
            AcceptanceTarget (D-265, D-580).

        Args:
            coordinator: A person with this identifier exists (UC-25 V5.1).
            targets: The contract states no precondition on this argument.

        Raises:
            SignerRoleNotAllowed: The person who signs holds no coordinator role in force (UC-25
                V5.2, D-190).
        """
        raise NotImplementedError

    def set_comparison_model(self, expert: PersonId, comparison_model: ModelId | None) -> None:
        """Sets the comparison model beside the current species model.

        Giving no model clears the comparison model.

        Use-case steps: UC-26 V2.3.

        Postconditions:
            Q1: If a model is given and none was set: the species model has a comparison model.
            Q2: If a model is given and one was set: the new comparison model replaces the one set
                before.
            Q3: If none is given and one was set: the species model has no comparison model.

        Arrival:
            The first change to reach the cloud store stays (UC-26 E6.1; D-841). A removed
            comparison model stops running; its recorded proposals stay (UC-26 V2.5).

        Records:
            ComparisonModel link of the species job (D-265, D-580, D-228).

        Args:
            expert: A person with this identifier exists and holds the expert role (UC-26 pre).
            comparison_model: A comparison model, when given, exists, is Accepted and is not the
                species field's current model (UC-26 V2.3, I-39, D-306).

        Raises:
            ComparisonSettingChanged: Another expert set the comparison model meanwhile (UC-26 E6,
                CE-5, D-832, D-841).
        """
        species = self._ports.values.species_field()
        choice = self._settings.choice_of(species)
        current, comparison = choice.current, choice.comparison
        setting = (SettingKind.COMPARISON_MODEL, species)
        if self._shown.changed_since(expert, setting, comparison):
            self._shown.note_read(expert, setting, comparison)
            message = f"the comparison model of {species} changed since {expert} saw it"
            raise ComparisonSettingChanged(message)
        if comparison_model is not None:
            self._require_comparable(self._store.facts(comparison_model), species, current)
        if comparison_model == comparison:
            self._shown.note_read(expert, setting, comparison)
            return
        body = ComparisonModelBody(job=species, comparison_model=comparison_model)
        change = self._record(
            expert,
            RecordType.COMPARISON_MODEL,
            body.model_dump(mode="json"),
            self._settings.comparison_head(species),
        )
        self._ports.outbox.append(change)
        self._shown.note_change(
            expert, setting, over=comparison, version=comparison_model, by=change.identifier
        )

    def set_current_model(
        self, expert: PersonId, job: ObservationFieldId, model: ModelId, *, warning_confirmed: bool
    ) -> None:
        """Makes the model the current one for the job and supersedes the earlier current model.

        PACHA prepares the new model for inference. Use-case steps: UC-26 main.5, UC-26 E3.2.

        Preconditions:
            P4: The model may do the job (UC-26 main.1, UC-26 main.2).
            P5: When the model proposes a value the organisation retired, she confirmed the warning
                (UC-26 E3, UC-26 E3.2).

        Postconditions:
            Q1: The model replaces the job's earlier current model.
            Q2: If the model was the job's comparison model (I-39; UC-26 V2.5): the comparison slot
                is empty when the model it held became current.

        Effects outside PACHA's files:
            The core prepares the new model for inference and runs it on every card imported from
            now on; runs in progress keep their model (UC-26 post, D-833, D-127).

        Arrival:
            The first change to reach the cloud store stays; hers stays only in the history, marked
            not counted (UC-26 E6.1; D-370; D-841).

        Records:
            CurrentModel link of the job (D-265, D-580, D-228).

        Args:
            expert: A person with this identifier exists and holds the expert role (UC-26 pre).
            job: A job, an observation field, with this identifier exists (UC-26 main.5).
            model: A model with this identifier exists (UC-26 main.5, UC-26 E3.2).
            warning_confirmed: The contract states no precondition on this argument.

        Raises:
            ModelNotUsable: The model is neither Accepted, nor Superseded with its weights, nor an
                imported public model that is Registered and never tested (UC-26 E1, D-851).
            CurrentModelChanged: Another expert made another model current for the job meanwhile
                (UC-26 E2, CE-5, D-832, D-841).
            DetectorBoxesNeverEvaluated: The model is a detector, and a current species model was
                never evaluated on its boxes (UC-26 E5, D-920).
        """
        # P5: the window shows the values that the organisation retired and asks the expert to
        # confirm before it calls (UC-26 E3), so the core has nothing left to check.
        del warning_confirmed
        self._require_job(job)
        facts = self._store.facts(model)
        choice = self._settings.choice_of(job)
        current = choice.current
        setting = (SettingKind.CURRENT_MODEL, job)
        if self._shown.changed_since(expert, setting, current):
            self._shown.note_read(expert, setting, current)
            message = f"the current model of {job} changed since {expert} saw it"
            raise CurrentModelChanged(message)
        if current == model:
            self._shown.note_read(expert, setting, current)
            return
        self._require_job_of(facts, job)
        if not _usable(facts):
            message = f"model {model} is {facts.state} and may not be put in use"
            raise ModelNotUsable(message)
        if facts.detector:
            self._require_evaluated_boxes(job, model)
            self._require_threshold(facts)
        body = CurrentModelBody(job=job, current_model=model)
        change = self._record(
            expert,
            RecordType.CURRENT_MODEL,
            body.model_dump(mode="json"),
            self._settings.current_head(job),
        )
        self._ports.outbox.append(change)
        self._shown.note_change(expert, setting, over=current, version=model, by=change.identifier)
        if choice.comparison == model:
            # The expert's own choice empties the slot that held the model (UC-26 V2.5), so
            # the next comparison counts from an empty slot.
            self._shown.note_change(
                expert,
                (SettingKind.COMPARISON_MODEL, job),
                over=model,
                version=None,
                by=change.identifier,
            )

    def set_detection_threshold(
        self, expert: PersonId, detector: DetectorId, detection_threshold: float
    ) -> None:
        """Sets the detection threshold of a detector.

        The preview first shows how many sequences would move.

        Use-case steps: UC-26 V3.3.

        Preconditions:
            P3: The threshold lies between the lowest score the stored results keep and 1 (UC-26 E7,
                UC-26 V3.1).

        Postconditions:
            Q1: The detector's threshold is the one she confirmed.

        Arrival:
            The first change to reach the cloud store stays (UC-26 E6.1; D-841). A sequence nobody
            has answered shows the detector's boxes at the new threshold (UC-26 V3.4).

        Records:
            Detector threshold (D-265, D-580, D-965).

        Args:
            expert: A person with this identifier exists and holds the expert role (UC-26 pre).
            detector: A detector with this identifier exists (UC-26 V3.3).
            detection_threshold: The contract states no precondition on this argument.

        Raises:
            DetectionThresholdChanged: Another expert set the detector's threshold meanwhile (UC-26
                E6, CE-5, D-832, D-841).
        """
        self._require_detector(detector)
        stored = self._store.facts(ModelId(detector)).detection_threshold
        setting = (SettingKind.DETECTION_THRESHOLD, detector)
        if self._shown.changed_since(expert, setting, stored):
            self._shown.note_read(expert, setting, stored)
            message = f"the threshold of {detector} changed since {expert} saw it"
            raise DetectionThresholdChanged(message)
        _require_kept_score(detection_threshold)
        # The record is written even for an unchanged value, since it names who confirmed it and
        # when (D-965).
        body = ThresholdBody(detector=detector, detection_threshold=detection_threshold)
        change = self._record(
            expert,
            RecordType.DETECTOR_THRESHOLD,
            body.model_dump(mode="json"),
            self._settings.threshold_head(detector),
        )
        self._ports.outbox.append(change)
        self._shown.note_change(
            expert, setting, over=stored, version=detection_threshold, by=change.identifier
        )

    def set_species_minimums(self, expert: PersonId, minimums: set[SpeciesMinimum]) -> None:
        """Raises the minimum of test tracks that the F1 drop needs to judge a category.

        The change covers one or more species, and PACHA creates a new, signed version for each.

        Use-case steps: UC-25 V6.1.

        Postconditions:
            Q1: One new target version exists for each species she raised.
            Q2: The version is a minimum of test tracks for the F1 test.
            Q3: The version keeps the minimum she set.
            Q4: The version records when she signed it.
            Q5: The version belongs to the organisation.
            Q6: The version names the expert who signed it.
            Q7: The version names its species.
            Q8: If a minimum of the species was in force: the version replaces the minimum of the
                species in force.

        Arrival:
            Evaluations already run keep the minimum they were judged on, and an acceptance records
            the minimum in force when it is made (UC-25 V6.3).

        Records:
            AcceptanceTarget (D-265, D-580).

        Args:
            expert: A person with this identifier exists (UC-25 pre).
            minimums: Every species named exists, and each minimum is higher than the one in force
                (UC-25 V6.1).

        Raises:
            SignerRoleNotAllowed: The person who signs holds no expert role in force (UC-25 V6.2,
                D-190).
        """
        raise NotImplementedError

    def start_evaluation(
        self,
        ml_practitioner: PersonId,
        model: ModelId,
        dataset_version: DatasetVersionId,
        level: EvaluationLevel | None,
        accepted_warnings: set[EvaluationWarning],
    ) -> None:
        """Creates an evaluation of the model on the dataset version at a level.

        The evaluation records the warnings that the practitioner accepts.

        Use-case steps: UC-32 main.1, UC-32 E4.2, UC-32 E6.2, UC-32 E7.2, UC-32 E14.2, UC-32 V4.1,
        UC-32 E2.1.

        Preconditions:
            P4: The model shares at least one category with the dataset version (UC-32 E1).
            P5: Each warning that applies to this model and version was accepted: no test at a new
                place, an evaluation of the model on the version already exists, held-back stations
                the model saw, or no held-back station unseen (UC-32 E4, UC-32 E4.2, UC-32 E6, UC-32
                E6.2, UC-32 E7, UC-32 E7.2, UC-32 E14, UC-32 E14.2).
            P6: No condition is put on the hardware: when another run holds it, the evaluation waits
                Queued and starts by itself (UC-32 E2, UC-32 E2.1, D-826).

        Postconditions:
            Q1: A new evaluation exists.
            Q2: The evaluation records when it was started.
            Q3: If a level is given: the evaluation records how far it goes.
            Q4: If the model is a detector: a detector's evaluation keeps the threshold it ran at.
            Q5: If no run holds the hardware, and the evaluation trains no run or this computer
                holds the training pack (D-1096): the evaluation is Running when the hardware is
                free and nothing it trains waits for the training pack.
            Q6: The evaluation names its model.
            Q7: The evaluation names the dataset version.
            Q8: The evaluation names the person who started it.
            Q9: If a model is in use for the job and it is not this model: the evaluation names the
                model in use that it compares with.
            Q10: If the model is a classifier: a classifier's evaluation names the detector whose
                boxes it reads.
            Q11: If another run holds the hardware (UC-32 E2.2; D-826), or the evaluation trains and
                this computer lacks the training pack (D-1096): the evaluation stays Queued behind
                the run that holds the hardware, or until the training pack is downloaded and its
                signature checks.

        Effects outside PACHA's files:
            When no run holds the hardware, the core sends a job sheet for the evaluation to the
            models worker and starts the worker; a queued evaluation starts by itself when the
            hardware is free and, if it trains, once the training pack's signature checks. A failed
            download of the pack ends it Failed with the stop reason TrainingPackNotDownloaded
            (D-1096).

        Arrival:
            The evaluation record is an act judged on arrival like every other (D-370).

        Records:
            Evaluation (D-265, D-580).

        Args:
            ml_practitioner: A person with this identifier exists and holds the ML practitioner role
                (UC-32 pre).
            model: A model with this identifier exists, and its weights remain (UC-32 main.1).
            dataset_version: A dataset version with this identifier exists (UC-32 main.1).
            level: The contract states no precondition on this argument.
            accepted_warnings: The contract states no precondition on this argument.

        Raises:
            EvaluationMediaMissing: Some media of the version are missing from the cloud store or no
                longer match their fingerprints (UC-32 E9, UC-10 E20).
            EvaluationMediaErased: Some media of the version were erased through Borrar el archivo
                or an emptied Papelera (UC-32 E15).
        """
        raise NotImplementedError

    def start_experiment_series(self, ml_practitioner: PersonId, series: ExperimentSeries) -> None:
        """Starts the runs of an experiment series.

        The runs take growing shares of a version's training tracks or growing numbers of its
        stations; the first runs, and the others queue behind it.

        Use-case steps: UC-29 V7.3.

        Preconditions:
            P3: Every run of the plan passes the configuration check (UC-29 V7.2, UC-29 E1).

        Postconditions:
            Q1: One new training run exists for each run of the plan.
            Q2: The run keeps the most epochs it may train.
            Q3: The run keeps its learning rate.
            Q4: The run keeps the size of its base model, or the size chosen for a run from scratch.
            Q5: The run keeps its input size.
            Q6: The run keeps its training batch size.
            Q7: The run keeps the seed of its random draws.
            Q8: The run keeps the rule that draws its training tracks.
            Q9: If p.configuration.patience <> 10: the run keeps its patience.
            Q10: If p.configuration.base_model->isEmpty() (I-77): a run from scratch keeps its
                architecture.
            Q11: The run names the dataset version it trains on.
            Q12: The run names the person who started it.
            Q13: The run names the fields the model will learn.
            Q14: The run names the tracks of the version's training stations that it trains on.
            Q15: If p.configuration.base_model->notEmpty() (I-77): the run names its base model.
            Q16: If the hardware is free: the first run is Running when the hardware is free and
                this computer holds the training pack, and the others are Queued behind it; without
                the pack every run is Queued (D-1096).
            Q17: If the hardware is free and this computer holds the training pack (D-1096): the
                first run's period opens now.

        Effects outside PACHA's files:
            When no run holds the hardware and this computer holds the training pack, the core sends
            a job sheet for the first run to the models worker; the other runs wait Queued. Without
            the pack, the first sheet goes once the pack's signature checks, and a failed download
            ends the runs Failed with the stop reason TrainingPackNotDownloaded (D-1096).

        Arrival:
            Each run records the version's fingerprint and its settings; the runs are queued as in
            V5 and each starts by itself when the run before it ends (UC-29 V7.2, V5.4).

        Records:
            TrainingRun (D-265, D-580).

        Args:
            ml_practitioner: A person with this identifier exists and holds the ML practitioner role
                (UC-29 pre).
            series: The dataset version of the series exists (UC-29 V7.3).
        """
        raise NotImplementedError

    def start_inference_run(self, member: PersonId, request: InferenceRequest) -> None:
        """Creates an inference run of the request, started by the person.

        The person starts the inference run that the plan showed: one run per batch, or one run over
        the cards, deployments or survey she chose. Use-case steps: UC-33 main.3, UC-33 E2.2.

        The plan gives each model of a part the sequences that lack its own usual result, and a
        part where no model lacks one gets no run (D-835, UC-33 E4.1). The first run holds the
        hardware, and the others wait Queued behind it in the order of the batches. The worker
        runs the detector, then the species model, the models of turned-on fields and the
        comparison model on the boxes of animals (D-306, D-852, D-980). Where only a classifier
        lacks a result, the detector reads the sequence again to give the classifier its boxes,
        and the run records only the classifier's proposals (D-835).

        Preconditions:
            P4: Without a named model, each job of the plan has a current model (UC-33 pre).
            P5: The plan holds a sequence that lacks the usual result of a model of the run, and a
                medium PACHA can read (UC-33 E7, UC-33 E9).

        Postconditions:
            Q1: One new inference run exists for each planned run.
            Q2: Each run names the person who started it.
            Q3: Each run uses each model of its plan, through a ModelUse that keeps the model's
                role, whether it was untested, and a detector's threshold at the start.
            Q4: If the scope names batches (UC-33 V2): a run planned for a batch names that batch.
            Q5: If the scope names no batch: a run without a batch names the cards, deployments or
                survey she chose.

        Effects outside PACHA's files:
            When no run holds the hardware, the core sends a job sheet for the first new run to the
            models worker and starts the worker; the other runs wait Queued (UC-33 V2.2, UC-33 E8,
            D-255, D-1058, S9 of D-1061).

        Arrival:
            The run record is an act judged on arrival like every other (D-370).

        Records:
            InferenceRun (D-265, D-580).

        Args:
            member: A person with this identifier exists and holds the ML practitioner or the
                coordinator role (UC-33 pre).
            request: Every card, deployment, survey and batch that request.scope names exists (UC-33
                pre, UC-33 main.1). A named model, when given, is Accepted, or Superseded with its
                weights not retired (UC-33 pre, UC-33 V1.1).

        Raises:
            ModelWeightsDeleted: A model of the plan has its weights retired (UC-33 E12, UC-27).
            ValueError: The plan holds no sequence to classify that PACHA can read, which breaks
                P5 (UC-33 E7, UC-33 E9). The screen starts only a plan that it showed, so the
                error is an InvalidInputError, which the local API answers as refused input (422).
        """
        models = planned_models(self._store, self._ports.fields, request.named_model)
        # Another computer may delete the weights after the plan was shown (UC-33 E12), so the
        # start reads each model's state again before it records anything (D-853, D-370).
        if any(self._store.weights_retired(use.model) for use in models):
            raise ModelWeightsDeleted
        planned = self._planned_runs(request, models, readable=self._ports.runs.readable)
        if not planned:
            argument = "request"
            message = "the plan holds no sequence to classify that PACHA can read (UC-33 E7, E9)"
            raise InvalidInputError(argument, message)
        for part, given in planned:
            self._ports.runs.start(
                RunOrder(
                    author=member,
                    started_by=member,
                    models=given,
                    batch=part.batch,
                    cards=request.scope.cards if part.batch is None else frozenset(),
                    deployments=request.scope.deployments if part.batch is None else frozenset(),
                    survey=request.scope.survey if part.batch is None else None,
                )
            )

    def start_training_run(
        self, ml_practitioner: PersonId, configuration: TrainingRunConfiguration
    ) -> None:
        """Starts the training run of the configuration on this computer, when the hardware is free.

        Use-case steps: UC-29 main.3, UC-29 V5.3.

        Preconditions:
            P3: The configuration is valid: a detector is no base of a species model, PACHA ships
                the architecture, every setting is in range, and a continued run changes no setting
                its checkpoint fixes (UC-29 E1, I-77).
            P4: Every medium the run reads is on this computer and verified, and the local store has
                room for the media still to receive and for the checkpoint (UC-29 E5, UC-29 E6,
                UC-29 E11, UC-29 E21).

        Postconditions:
            Q1: A new training run exists.
            Q2: The run keeps the most epochs it may train.
            Q3: The run keeps its learning rate.
            Q4: The run keeps the size of its base model, or the size chosen for a run from scratch.
            Q5: The run keeps its input size.
            Q6: The run keeps its training batch size.
            Q7: The run keeps the seed of its random draws.
            Q8: The run keeps the rule that draws its training tracks.
            Q9: If configuration.patience <> 10: the run keeps its patience.
            Q10: If configuration.base_model->isEmpty() (I-77): a run from scratch keeps its
                architecture.
            Q11: The run names the dataset version it trains on.
            Q12: The run names the person who started it.
            Q13: The run names the fields the model will learn.
            Q14: The run names the tracks of the version's training stations that it trains on.
            Q15: If configuration.base_model->notEmpty() (I-77): the run names its base model.
            Q16: If the run continues another: the run names the run it continues.
            Q17: If this computer holds the training pack (S5 of D-1061): the run is Running.
            Q18: If the run starts now, since this computer holds the training pack: the run's
                period opens now and stays open while it runs.
            Q19: If this computer lacks the training pack (S5 of D-1061; D-1096): without the
                training pack, the run is Queued until the pack is downloaded and its signature
                checks (D-1096).

        Effects outside PACHA's files:
            When this computer holds the training pack, the core sends a job sheet for the run to
            the models worker and starts the worker; the run trains on this computer. Without the
            pack, the core sends the sheet once the pack's signature checks, and a failed download
            ends the run Failed with the stop reason TrainingPackNotDownloaded; Models reads the
            download through the Desktop shell's TaskView (D-1079, D-1096).

        Arrival:
            The run record is an act judged on arrival like every other (D-370).

        Records:
            TrainingRun (D-265, D-580).

        Args:
            ml_practitioner: A person with this identifier exists and holds the ML practitioner role
                (UC-29 pre).
            configuration: The dataset version, every learned field, the base model and the run it
                continues all exist (UC-29 main.3, UC-29 V5.3).

        Raises:
            HardwareHeld: Another training run, evaluation or inference run holds the hardware of
                this computer (UC-29 E2, D-826, D-255).
        """
        raise NotImplementedError

    def time_models(self, expert: PersonId, models: set[ModelId]) -> None:
        """Times the models on a sample of the organisation's media on this computer.

        The comparison then shows each model's minutes per 1,000 media.

        Use-case steps: UC-26 E4.2.

        Postconditions:
            Q1: One timing exists for each model, with its minutes per 1,000 media on this computer.

        Effects outside PACHA's files:
            The core sends a job sheet with the fixed sample of media to the models worker for each
            model and reads the minutes back (UC-26 E4.1, UC-26 E4.2, D-1058).

        Records:
            ModelTiming (D-265, D-580, D-1059).

        Args:
            expert: A person with this identifier exists and holds the expert role (UC-26 pre).
            models: Every model named exists (UC-26 E4.2).
        """
        self._ports.timings.time(expert, sorted(models, key=str))

    def trigger_retraining(
        self,
        ml_practitioner: PersonId,
        summary: CorrectionSummary,
        scope: RetrainingScopeChoice,
        reasons: str,
    ) -> None:
        """Creates a retraining request with its scope and reasons.

        The scope names what the new dataset should cover, and the request starts Pendiente, signed
        by the ML practitioner. Use-case steps: UC-34 main.3, UC-34 E3.2.

        Postconditions:
            Q1: A new retraining request exists.
            Q2: The request records when it was made.
            Q3: The request keeps the period of the summary it rests on.
            Q4: The request names the person who made it.
            Q5: The request names the model of the summary.
            Q6: A new scope exists.
            Q7: The scope records when it was added.
            Q8: The scope keeps her reasons.
            Q9: If the scope names a period: the scope keeps the period she gave.
            Q10: The request holds the scope.
            Q11: The scope names the person who added it.
            Q12: If the scope names surveys: the scope names its surveys.
            Q13: If the scope names deployments: the scope names its deployments.
            Q14: The scope names the target fields the new dataset should cover.

        Arrival:
            The request counts like every other act, judged on arrival (D-370); it is addressed to
            the coordinators and the ML practitioners (UC-34 main.4; D-845).

        Records:
            RetrainingRequest (D-265, D-580, D-845).

        Args:
            ml_practitioner: A person with this identifier exists and holds the ML practitioner role
                (UC-34 pre).
            summary: The model of the correction summary exists (UC-34 main.3, UC-34 E3).
            scope: Every survey, deployment and target field of the scope exists (UC-34 main.3).
            reasons: The contract states no precondition on this argument.

        Raises:
            RetrainingRequestAlreadyPending: A retraining request is already pending (UC-34 E2,
                D-845).
        """
        raise NotImplementedError

    def update_category_mappings(
        self, ml_practitioner: PersonId, model: ModelId, mapping: set[CategoryMapping]
    ) -> None:
        """Sets which field value each category of the model stands for.

        The values belong to the model's job, and the change applies only to proposals made from
        then on. Use-case steps: UC-28 V4.1.

        Postconditions:
            Q1: Each category she changed stands for the value she chose.

        Arrival:
            The change is signed by her and dated; it applies to the proposals the model makes from
            then on, and earlier proposals keep their value (UC-28 V4.2).

        Records:
            CategoryMapping change (D-265, D-580).

        Args:
            ml_practitioner: A person with this identifier exists and holds the ML practitioner role
                (UC-28 pre).
            model: A model with this identifier exists (UC-28 V4.1).
            mapping: Every value named exists, and every category named is a category of the model
                (UC-28 V4.1).
        """
        latest, body = self._store.latest_record(model)
        changed = body.mapped_value | {line.model_category: line.mapped_value for line in mapping}
        # The new record carries the whole model and supersedes its latest record, so every
        # computer keeps the newest mapping, and earlier proposals keep theirs (UC-28 V4.2).
        new = body.model_copy(update={"mapped_value": dict(sorted(changed.items()))})
        record = self._record(ml_practitioner, RecordType.MODEL, new.as_json(), latest)
        self._ports.outbox.append(record)

    def withdraw_category_automation(
        self, expert: PersonId, model: ModelId, categories: set[FieldValueId], reasons: str
    ) -> None:
        """Creates a withdrawal of automation for the categories of an accepted model.

        The categories become suggestions for annotators. Use-case steps: UC-25 V7.1.

        Preconditions:
            P4: The model is Accepted, or Current after an acceptance (UC-25 pre, UC-25 V7).

        Postconditions:
            Q1: One withdrawal exists for each category.
            Q2: The withdrawal records when it was made.
            Q3: The withdrawal keeps her reasons.
            Q4: The withdrawal names the accepted category it ends the automation of.
            Q5: The withdrawal names the expert who made it.

        Arrival:
            The withdrawal is an act judged on arrival like every other (D-370).

        Records:
            AutomationWithdrawal (D-265, D-580).

        Args:
            expert: A person with this identifier exists and holds the expert role (UC-25 pre).
            model: A model with this identifier exists (UC-25 V7.1).
            categories: Each category named is an automated category of the model's acceptance
                (UC-25 V7.1).
            reasons: The contract states no precondition on this argument.
        """
        raise NotImplementedError

    def withdraw_retraining_request(
        self, ml_practitioner: PersonId, retraining_request: RetrainingRequestId, reason: str
    ) -> None:
        """Creates the withdrawal of a retraining request, with the reason.

        Only a pending request is withdrawn. Use-case steps: UC-34 V3.1.

        Postconditions:
            Q1: A new withdrawal exists.
            Q2: The withdrawal records when it was made.
            Q3: The withdrawal keeps her reason.
            Q4: The withdrawal names the person who made it.
            Q5: The withdrawal names the request it ends.

        Arrival:
            The withdrawal is an act judged on arrival like every other (D-370).

        Records:
            RequestWithdrawal (D-265, D-580, D-845).

        Args:
            ml_practitioner: A person with this identifier exists and holds the ML practitioner role
                (UC-34 pre).
            retraining_request: A retraining request with this identifier exists (UC-34 V3.1).
            reason: The contract states no precondition on this argument.

        Raises:
            RetrainingRequestNotPending: The request is no longer pending (UC-34 V3, UC-34 V3.1).
        """
        raise NotImplementedError

    def withdraw_training_run(self, ml_practitioner: PersonId, training_run: TrainingRunId) -> None:
        """Removes a training run that is configured or queued and has not started.

        The operation releases the checkpoint and the run it was to continue.

        PACHA removes the run as an attempt never used. Use-case steps: UC-29 V9.1.

        Postconditions:
            Q1: The training run is removed.

        Arrival:
            The removal is a record of removal; the continued run and its checkpoint are released
            and their seven days resume (UC-29 V9.2; D-228).

        Records:
            TrainingRun removal (D-265, D-580, D-228, D-216).

        Args:
            ml_practitioner: A person with this identifier exists and holds the ML practitioner role
                (UC-29 pre).
            training_run: A training run with this identifier exists (UC-29 V9.1).

        Raises:
            TrainingRunAlreadyStarted: The run is no longer configured or queued: it has started
                (UC-29 V9, D-216).
        """
        raise NotImplementedError

    def _find_review_notice(
        self, evaluation: EvaluationId, expert: PersonId
    ) -> ReviewNotice | None:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: end_review_notice 2.
        """
        raise NotImplementedError

    def _find_decision_notice(self, model: ModelId, expert: PersonId) -> DecisionNotice | None:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: end_decision_notice 2.
        """
        raise NotImplementedError

    def _find_version(self, dataset_version: DatasetVersionId) -> DatasetVersion:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: delete_dataset_version 2, generate_dataset_version 5, start_training_run
        4, queue_training_run 2, record_hpc_training_run 2, start_experiment_series 2 and
        get_dataset_export 2.
        """
        raise NotImplementedError

    def _draw_split(self, request: DatasetRequest) -> DatasetDraft:
        """Draw the held-back stations and the five groups of the request's scope.

        A version drawn afresh draws its stations in the random order that its scope, the
        settings and its line's number fix. A version that extends an older one keeps the older
        version's test stations and gives each new station its own draw (D-556, D-630). The
        preview and generate_dataset_version both call it, so the preview shows what is saved
        (UC-08 main.4).

        Steps that call it: generate_dataset_version 3, get_dataset_preview 5 and
        list_category_proposals 2.

        Args:
            request: The request.

        Returns:
            The draft: the split, the media and the answers that the version would hold.
        """
        settings = self._ports.datasets.settings()
        content = self._ports.datasets.content_of(request)
        if request.parent_version is None:
            scope = scope_key(request)
            seed = seed_of(scope, settings, self._versions.lines_on(scope) + 1)
            split = draw_split(content.stations, settings, seed)
        else:
            kept = self._versions.kept_split(request.parent_version)
            split = extend_split(content.stations, settings, kept)
        return draft_of(request, content, split)

    def _checked_draw(self, request: DatasetRequest) -> DatasetDraft:
        """Draw the request's split after checking that the parent version it extends exists.

        The preview and the proposals of fixes read the same draw that the version would save, so
        the screen shows what the confirmation records (UC-08 main.4).

        Args:
            request: The request.

        Returns:
            The draft.
        """
        if request.parent_version is not None:
            self._versions.version(request.parent_version)
        return self._draw_split(request)

    def _find_line_of(self, parent_version: DatasetVersionId | None) -> LineOfVersions:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: generate_dataset_version 7.
        """
        raise NotImplementedError

    def _line_for(
        self, request: DatasetRequest, line_name: str | None
    ) -> tuple[LineId, str, LineBody | None, StoredVersion | None]:
        """Find the line that a new version joins, or found the line that it starts (D-643).

        Args:
            request: The request.
            line_name: The name of the new line, for a version drawn afresh.

        Returns:
            The line's identifier and name, the new line to record when the version starts one,
            and the parent when it extends one, whose settings the version takes (Q11 to Q13).
        """
        parent = request.parent_version
        if parent is None:
            new_line = self._new_line(request, line_name)
            return new_line.id, new_line.name, new_line, None
        line = self._versions.line_of(parent)
        return line.id, line.name, None, self._versions.version(parent)

    def _new_line(self, request: DatasetRequest, line_name: str | None) -> LineBody:
        """Found the line of a version drawn afresh, under a name that no line of the folder has.

        The line's number among the lines drawn on the request's scope fixes the random order
        together with the scope and the settings, so a new line draws afresh and asking again
        inside one line gives the same draw (D-906, D-643).

        Args:
            request: The request, whose scope the line is drawn on.
            line_name: The name that the person gave (P4 of generate_dataset_version).

        Returns:
            The line, to be recorded.

        Raises:
            InvalidInputError: When the person gave no name, which breaks P4 and which the local
                API answers as an input that the screen should have refused (422).
            LineNameTaken: When another line of the organisation has the name (X1, C75).
        """
        if line_name is None:
            problem = "a version drawn afresh needs the name of its new line"
            raise InvalidInputError(_LINE_NAME_INPUT, problem)
        if self._versions.line_named(line_name) is not None:
            message = f"a line named {line_name} exists"
            raise LineNameTaken(message)
        scope = scope_key(request)
        return LineBody(
            id=LineId(uuid.uuid4()),
            name=line_name,
            organisation=self._ports.organisations.current(),
            scope=scope,
            number_on_scope=self._versions.lines_on(scope) + 1,
        )

    def _find_evaluation(self, evaluation: EvaluationId) -> Evaluation:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: record_verdict 2, accept_model 4, cancel_evaluation 2, delete_evaluation
        2, fail_evaluation 2, retry_evaluation 2, get_evaluation_review 2, get_evaluation_status 2
        and 5 more.
        """
        raise NotImplementedError

    def _find_removal(self, removed: EvaluationId | ModelId) -> RemovalRecord | None:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: record_verdict 4, get_deletion_notice 2, get_model_removal 2 and
        get_evaluation_deletion 2.
        """
        raise NotImplementedError

    def _find_model(self, model: ModelId | DetectorId) -> Model:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: accept_model 2, reject_model 2, set_current_model 2,
        set_detection_threshold 2, delete_model_weights 2, delete_model_weights 6, delete_model 2,
        update_category_mappings 2 and 6 more.
        """
        raise NotImplementedError

    def _find_targets_in_force(self) -> set[AcceptanceTarget]:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: accept_model 6, set_acceptance_targets 3 and get_acceptance_targets 2.
        """
        raise NotImplementedError

    def _find_species_minimums(self) -> set[AcceptanceTarget]:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: set_species_minimums 3 and list_species_minimums 2.
        """
        raise NotImplementedError

    def _find_prediction(self, label: PredictionId) -> Prediction:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: doubt_model_label 2.
        """
        raise NotImplementedError

    def _find_job_setting(self, job: ObservationFieldId) -> JobSetting:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: set_current_model 4, set_comparison_model 3, get_current_model 2,
        get_comparison_setting 3 and list_values_not_named 2.
        """
        raise NotImplementedError

    def _find_species_models_reading_boxes(self) -> set[Model]:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: set_current_model 6 and list_species_models_not_evaluated_on 2.
        """
        raise NotImplementedError

    def _find_retired_weights(self) -> set[Model]:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: delete_retired_weight_files 2.
        """
        raise NotImplementedError

    def _unmapped_categories(self, declaration: ModelImportDeclaration) -> list[str]:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: import_external_model 3 and list_validation_failures 3.
        """
        raise NotImplementedError

    def _find_model_by_name(
        self, model_name: str, model_version: str, model_size: str
    ) -> Model | None:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: import_external_model 4 and get_model_summary 2.
        """
        raise NotImplementedError

    def _find_run(self, training_run: TrainingRunId) -> TrainingRun:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: configure_training_run_from_checkpoint 2, retry_training_run 2,
        cancel_training_run 2, withdraw_training_run 2, delete_training_run 2,
        restart_evaluation_training 2 and get_queue_position 2.
        """
        raise NotImplementedError

    def _sheet_for(self, next_task: QueuedTask) -> JobSheet:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: cancel_training_run 11, cancel_evaluation 9 and cancel_inference_run 10.
        """
        raise NotImplementedError

    def _model_in_use_for(self, model: ModelId) -> Model | None:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: start_evaluation 7 and record_hpc_evaluation 3.
        """
        raise NotImplementedError

    def _detector_in_use_for(self, model: ModelId) -> Detector | None:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: start_evaluation 8 and record_hpc_evaluation 4.
        """
        raise NotImplementedError

    def _find_current_detector(self) -> Detector:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: recompute_proposals 2.
        """
        raise NotImplementedError

    def _plan_runs(self, member: PersonId, request: DatasetRequest) -> list[PlannedRun]:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: start_inference_run 2, record_hpc_inference_run 2 and get_inference_plan
        4.
        """
        raise NotImplementedError

    def _find_inference_run(self, inference_run: InferenceRunId) -> InferenceRun:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: cancel_inference_run 2 and retry_inference_run 2.
        """
        raise NotImplementedError

    def _find_pending_requests(self) -> set[RetrainingRequest]:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: trigger_retraining 2 and list_pending_retraining_requests 2.
        """
        raise NotImplementedError

    def _find_request(self, retraining_request: RetrainingRequestId | None) -> RetrainingRequest:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: add_scope_to_retraining_request 2 and withdraw_retraining_request 2.
        """
        raise NotImplementedError

    def _find_recomputes(self, annotator: PersonId, sequence: SequenceId) -> set[InferenceRun]:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: list_recomputed_proposals 2.
        """
        raise NotImplementedError

    def _find_acceptances_of(self, expert: PersonId) -> set[Acceptance]:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: list_precision_alerts 2.
        """
        raise NotImplementedError

    def _find_models_of_job(self, job: ObservationFieldId) -> set[Model]:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: get_model_comparison 2.
        """
        raise NotImplementedError

    def _find_stored_results(self, detector: DetectorId) -> set[BoxResult]:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: get_threshold_preview 2.
        """
        raise NotImplementedError

    def _count_moves(
        self, results: set[BoxResult], seqs: set[SequenceId], threshold: float | None
    ) -> ThresholdPreview:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: get_threshold_preview 4.
        """
        raise NotImplementedError

    def _find_accepted_models(self) -> set[Model]:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: list_comparison_candidates 2.
        """
        raise NotImplementedError

    def _find_deletion(self, model: ModelId) -> WeightsDeletionRecord | None:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: get_weights_deletion 2.
        """
        raise NotImplementedError

    def _find_files_gone(self) -> set[FileDeletedForGood]:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: list_freed_weights 2.
        """
        raise NotImplementedError

    def _hardware_needed(self, model_to_import: ModelToImport) -> HardwareNeed:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: get_hardware_need 2.
        """
        raise NotImplementedError

    def _licence_restrictions(self, licence: str | None) -> set[LicenceRestriction]:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: get_licence_restriction 2.
        """
        raise NotImplementedError

    def _weights_size(self, model_to_import: ModelToImport) -> float:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: get_weights_room 3.
        """
        raise NotImplementedError

    def _check_each(self, configurations: list[TrainingRunConfiguration]) -> list[TrainingRunCheck]:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: get_training_series_check 2.
        """
        raise NotImplementedError

    def _latest_run(self, person: PersonId) -> TrainingRun:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: get_job_kit_offer 2 and get_inference_job_kit_offer 2.
        """
        raise NotImplementedError

    def _local_use_only(self, models: set[ModelId]) -> set[Model]:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: get_job_kit_refusal 3.
        """
        raise NotImplementedError

    def _find_latest_run(self, ml_practitioner: PersonId) -> TrainingRun:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: get_latest_training_run 2.
        """
        raise NotImplementedError

    def _configuration_problems(
        self, configuration: TrainingRunConfiguration
    ) -> list[ConfigurationProblem]:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: list_configuration_problems 2.
        """
        raise NotImplementedError

    def _find_runs_in_states(self, states: set[TrainingRunState]) -> set[TrainingRun]:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: list_training_runs 2.
        """
        raise NotImplementedError

    def _evaluation_options(self, model: ModelId, version: DatasetVersionId) -> EvaluationOptions:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: get_evaluation_options 4.
        """
        raise NotImplementedError

    def _find_latest_evaluation(
        self, ml_practitioner: PersonId, model: ModelId, dataset_version: DatasetVersionId
    ) -> Evaluation:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: get_latest_evaluation 2 and get_evaluation_job_kit_offer 2.
        """
        raise NotImplementedError

    def _current_models_of_jobs(self, named_model: ModelId | None) -> set[Model]:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: get_inference_plan 3.
        """
        raise NotImplementedError

    def _find_active_runs(self) -> set[InferenceRun]:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: list_active_inference_runs 2.
        """
        raise NotImplementedError

    def _usual_results(
        self, sequences: set[SequenceId], models: set[ModelId]
    ) -> list[ExistingResult]:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: list_existing_results 3.
        """
        raise NotImplementedError

    def _group(
        self, rows: set[CorrectionRow], grouping: CorrectionGrouping
    ) -> list[CorrectionGroup]:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: list_correction_groups 3.
        """
        raise NotImplementedError

    def _find_latest_request(self, ml_practitioner: PersonId) -> RetrainingRequest:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: get_latest_retraining_request 2.
        """
        raise NotImplementedError

    def _find_evaluations(
        self,
        filter: EvaluationFilter,  # noqa: A002  # pylint: disable=redefined-builtin  # The class diagram fixes this method's parameters.
        *,
        failed_included: bool,
    ) -> set[Evaluation]:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: list_evaluations 3.
        """
        raise NotImplementedError

    def _find_runs(
        self,
        covered: RunCoverage | None,
        model: ModelId,
        period: Interval[dt.datetime] | None,
        *,
        failed_included: bool,
    ) -> set[InferenceRun]:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: list_inference_runs 2.
        """
        raise NotImplementedError

    def _find_failed_runs(
        self, covered: RunCoverage | None, model: ModelId, period: Interval[dt.datetime] | None
    ) -> set[InferenceRun]:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: count_failed_inference_runs 2.
        """
        raise NotImplementedError

    def _find_withdrawals(self, model: ModelId) -> set[AutomationWithdrawal]:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: list_automation_withdrawals 2.
        """
        raise NotImplementedError

    def _propose_fixes(self, draft: DatasetDraft, minimum: int) -> list[DatasetCategoryProposal]:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: list_category_proposals 3.
        """
        raise NotImplementedError

    def _holds_training_pack(self) -> bool:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: start_training_run 3, start_evaluation 5 and start_experiment_series 5.
        """
        raise NotImplementedError
